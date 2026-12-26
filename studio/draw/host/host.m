// The native half of the renderer: Metal passes, still and sheet output, hardware video encoding.
// It has no opinion about films. Blood sends finished lists of quads; this draws them.
#import "host.h"
#import <AVFoundation/AVFoundation.h>
#import <CoreVideo/CoreVideo.h>
#import <ImageIO/ImageIO.h>
#import <MetalPerformanceShaders/MetalPerformanceShaders.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#import <VideoToolbox/VideoToolbox.h>

// The first ids belong to layers and surfaces drawn inside a frame; pictures follow.
enum { SLOTS = 128, IN_FLIGHT = 3 };
enum { CMD_DRAW = 1, CMD_LAYER_BEGIN, CMD_LAYER_END, CMD_BACKDROP, CMD_SURFACE_BEGIN, CMD_SURFACE_END, CMD_SHADER, CMD_MESH, CMD_SWARM, CMD_LOOK };

static const char shader_abi[] = {
#embed "abi.h"
    , 0};
static const char shader_prelude[] = {
#embed "prelude.metal"
    , 0};
static const char shader_draw[] = {
#embed "draw.metal"
    , 0};
static const char shader_motes[] = {
#embed "motes.metal"
    , 0};
static const char shader_look[] = {
#embed "look.metal"
    , 0};
static const char shader_master[] = {
#embed "master.metal"
    , 0};

typedef struct { id<MTLBuffer> buffer; NSUInteger offset; } Slice;

// What Blood calls the codecs (`film.blood`), and the curve of an HDR file.
enum { H264 = 0, HEVC, PRORES_4444, PRORES_422HQ };
enum { SDR = 0, HLG, PQ };

@implementation Studio {
    @public
    uint32_t _w, _h;     // device pixels
    float _scale;        // device pixels per canvas unit
    NSString *_error;
    id<MTLRenderPipelineState> _draw, _meshes, _swarms;
    NSMutableArray<id<MTLRenderPipelineState>> *_programs;
    NSMutableDictionary<NSString *, NSNumber *> *_programByText;
    NSMutableDictionary<NSString *, id<MTLComputePipelineState>> *_kernels;
    id<MTLLibrary> _library;
    NSMutableArray<id<MTLTexture>> *_images;
    NSMutableDictionary<NSString *, NSNumber *> *_imageByPath, *_lutByPath;
    NSMutableArray<id<MTLTexture>> *_luts;
    id<MTLTexture> _blank, _base, _sum, _final;
    id<MTLTexture> _plain;     // stands in for a LUT where there is none
    id<MTLTexture> _edges;     // four samples a pixel, only ever on the GPU's own tiles
    id<MTLBuffer> _motes;
    NSMutableDictionary<NSString *, NSMutableArray<id<MTLTexture>> *> *_free;
    NSMutableDictionary<NSString *, NSNumber *> *_lentAt;
    NSMutableArray<id<MTLTexture>> *_lent;
    NSMutableArray *_retired;
    id<MTLCommandBuffer> _cb;
    // One bump arena per frame in flight.
    id<MTLBuffer> _arena[IN_FLIGHT];
    NSUInteger _used;
    uint32_t _turn;
    dispatch_semaphore_t _slots;
    // Encoding
    AVAssetWriter *_writer;
    AVAssetWriterInput *_input;
    AVAssetWriterInputPixelBufferAdaptor *_adaptor;
    AVAssetReader *_reader;
    dispatch_group_t _sound;
    CVMetalTextureCacheRef _cache;
    CVPixelBufferRef _last;
    dispatch_queue_t _serial;
    CMTime _step;
    int64_t _frames;
    uint32_t _codec, _hdr;
    // Contact sheet
    id<MTLTexture> _sheet;
}

static Studio *shared;
+ (Studio *)shared { return shared; }

- (void)fail:(NSString *)message { @synchronized(self) { if (!_error) _error = message; } }

- (id<MTLTexture>)texture:(MTLPixelFormat)format width:(NSUInteger)w height:(NSUInteger)h usage:(MTLTextureUsage)usage mips:(bool)mips {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:w height:h mipmapped:mips];
    d.usage = usage;
    d.storageMode = MTLStorageModePrivate;
    return [_device newTextureWithDescriptor:d];
}

- (instancetype)initWithWidth:(uint32_t)w height:(uint32_t)h scale:(float)scale hdr:(uint32_t)hdr {
    self = [super init];
    _hdr = hdr;
    _device = MTLCreateSystemDefaultDevice();
    if (!_device) { _error = @"this Mac has no Metal device"; return self; }
    _queue = [_device newCommandQueue];
    _scale = scale;
    // 4:2:0 video needs even sides.
    _w = MAX(2, ((uint32_t)lroundf(w * scale) + 1) & ~1u);
    _h = MAX(2, ((uint32_t)lroundf(h * scale) + 1) & ~1u);
    _outlines = [[Outlines alloc] initWithDevice:_device];
    _images = [NSMutableArray new];
    _imageByPath = [NSMutableDictionary new];
    _lutByPath = [NSMutableDictionary new];
    _luts = [NSMutableArray new];
    _kernels = [NSMutableDictionary new];
    _programs = [NSMutableArray new];
    _programByText = [NSMutableDictionary new];
    _free = [NSMutableDictionary new];
    _lent = [NSMutableArray new];
    _lentAt = [NSMutableDictionary new];
    _retired = [NSMutableArray new];
    _slots = dispatch_semaphore_create(IN_FLIGHT);
    _serial = dispatch_queue_create("studio.encode", DISPATCH_QUEUE_SERIAL);

    NSString *wrong = nil;
    _library = [self compile:nil error:&wrong];
    if (!_library) { [self fail:[NSString stringWithFormat:@"shader: %@", wrong]]; return self; }
    _draw = [self pipeline:_library vertex:@"draw_vs" fragment:@"draw_fs" samples:1];
    MTLTextureUsage all = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite | MTLTextureUsageRenderTarget;
    _base = [self texture:MTLPixelFormatRGBA16Float width:_w height:_h usage:all mips:false];
    _final = _base;
    _blank = [self texture:MTLPixelFormatRGBA8Unorm width:1 height:1 usage:all mips:false];
    return self;
}

// The shaders build on open. `film` is a film's own programs and `error` what the compiler said of them.
- (id<MTLLibrary>)compile:(NSString *)film error:(NSString **)error {
    NSString *abi = [[NSString stringWithUTF8String:shader_abi] stringByReplacingOccurrencesOfString:@"#pragma once" withString:@""];
    // `fx` leans on two colour curves that the canvas's own shaders define first.
    NSString *source = [NSString stringWithFormat:@"%@\n#line 1 \"draw.metal\"\n%s\n#line 1 \"%@\"\n%@", abi, shader_draw, film ? @"film" : @"motes.metal",
        film ?: [NSString stringWithFormat:@"%s\n#line 1 \"look.metal\"\n%s\n#line 1 \"master.metal\"\n%s", shader_motes, shader_look, shader_master]];
    source = [source stringByReplacingOccurrencesOfString:@"#include \"prelude.metal\"" withString:[NSString stringWithFormat:@"#line 1 \"prelude.metal\"\n%s\n#line 1 \"draw.metal\"", shader_prelude]];
    MTLCompileOptions *o = [MTLCompileOptions new];
    o.languageVersion = MTLLanguageVersion3_2;
    if (_hdr) o.preprocessorMacros = @{@"HDR" : @1};
    NSError *e = nil;
    id<MTLLibrary> lib = [_device newLibraryWithSource:source options:o error:&e];
    if (!lib) *error = e.localizedDescription;
    return lib;
}

- (id<MTLRenderPipelineState>)pipeline:(id<MTLLibrary>)lib vertex:(NSString *)vertex fragment:(NSString *)name samples:(int)samples {
    MTLRenderPipelineDescriptor *d = [MTLRenderPipelineDescriptor new];
    d.vertexFunction = [lib newFunctionWithName:vertex];
    d.fragmentFunction = [lib newFunctionWithName:name];
    d.rasterSampleCount = samples;
    MTLRenderPipelineColorAttachmentDescriptor *to = d.colorAttachments[0];
    to.pixelFormat = MTLPixelFormatRGBA16Float;
    if (samples > 1) { // premultiplied over; one sample a pixel blends in the shader
        to.blendingEnabled = YES;
        to.destinationRGBBlendFactor = to.destinationAlphaBlendFactor = MTLBlendFactorOneMinusSourceAlpha;
    }
    NSError *e = nil;
    id<MTLRenderPipelineState> p = [_device newRenderPipelineStateWithDescriptor:d error:&e];
    if (!p) [self fail:[NSString stringWithFormat:@"pipeline %@: %@", name, e.localizedDescription]];
    return p;
}

- (void)kernel:(NSString *)name on:(id<MTLComputeCommandEncoder>)enc grid:(MTLSize)grid {
    id<MTLComputePipelineState> p = _kernels[name];
    if (!p) {
        NSError *e = nil;
        p = [_device newComputePipelineStateWithFunction:[_library newFunctionWithName:name] error:&e];
        if (!p) { [self fail:[NSString stringWithFormat:@"kernel %@: %@", name, e.localizedDescription]]; return; }
        _kernels[name] = p;
    }
    [enc setComputePipelineState:p];
    [enc dispatchThreads:grid threadsPerThreadgroup:MTLSizeMake(p.threadExecutionWidth, p.maxTotalThreadsPerThreadgroup / p.threadExecutionWidth, 1)];
}

// Where a shader's lines stand in the film: the file and how many lines come before its first, or
// nil when it isn't written there (the kit's own shaders). Runs in the film's folder.
- (NSString *)home:(NSArray<NSString *> *)lines before:(NSInteger *)before {
    NSCharacterSet *space = NSCharacterSet.whitespaceCharacterSet;
    NSInteger best = 0;
    NSString *home = nil;
    for (NSString *file in [NSFileManager.defaultManager enumeratorAtPath:@"scene"]) {
        if (![file hasSuffix:@".blood"]) continue;
        NSString *path = [@"scene" stringByAppendingPathComponent:file];
        NSArray<NSString *> *all = [[NSString stringWithContentsOfFile:path encoding:NSUTF8StringEncoding error:nil] componentsSeparatedByString:@"\n"];
        for (NSInteger at = 0; at < (NSInteger)all.count; at++) {
            NSInteger same = 0;
            for (NSUInteger k = 0; k < lines.count && at + k < all.count; k++) {
                NSString *a = [lines[k] stringByTrimmingCharactersInSet:space];
                if (a.length > 2 && [all[at + k] containsString:a]) same++;
            }
            if (same > best) { best = same; home = path; *before = at; }
        }
    }
    return home;
}

// The compiler's errors, each with the film's own file and line in front.
- (NSString *)explain:(NSString *)said source:(NSString *)source name:(NSString *)name {
    NSArray<NSString *> *lines = [source componentsSeparatedByString:@"\n"];
    NSInteger before = 0;
    NSString *home = [self home:lines before:&before];
    NSRegularExpression *form = [NSRegularExpression regularExpressionWithPattern:@"^film:(\\d+):\\d+: error: (.*)$" options:NSRegularExpressionAnchorsMatchLines error:nil];
    NSMutableArray *out = [NSMutableArray new];
    for (NSTextCheckingResult *m in [form matchesInString:said options:0 range:NSMakeRange(0, said.length)]) {
        NSInteger n = [said substringWithRange:[m rangeAtIndex:1]].integerValue;
        NSString *line = n >= 1 && n <= (NSInteger)lines.count ? [lines[n - 1] stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceCharacterSet] : @"";
        NSString *where = home ? [NSString stringWithFormat:@"%@:%ld", home, (long)(before + n)] : [NSString stringWithFormat:@"line %ld", (long)n];
        [out addObject:[NSString stringWithFormat:@"%@: shader %@: %@\n    %@", where, name, [said substringWithRange:[m rangeAtIndex:2]], line]];
        if (out.count == 4) break;
    }
    if (out.count) return [out componentsJoinedByString:@"\n"];
    NSString *where = home ? [NSString stringWithFormat:@"%@:%ld: ", home, (long)before + 1] : @"";
    if ([said containsString:[NSString stringWithFormat:@"undeclared identifier '%@'", name]]) return [NSString stringWithFormat:@"%@shader %@: there is no `float4 %@(Spot s)` in it", where, name, name];
    return [NSString stringWithFormat:@"%@shader %@: write it as `float4 %@(Spot s)`. The compiler said: %@", where, name, name, said];
}

// A film's own fragment function: `float4 name(Spot s)`, straight sRGB out. It fills any
// rectangle, inside the same clip, opacity and blend rules as everything else.
- (uint32_t)program:(NSString *)source name:(NSString *)name {
    // A scene asks for its shader again on every frame.
    NSString *key = [NSString stringWithFormat:@"%@\n%@", name, source];
    if (_programByText[key]) return _programByText[key].unsignedIntValue;
    NSString *wrap = [NSString stringWithFormat:@"%@\n#line 1 \"call\"\n"
        "fragment float4 %@_fs(VOut v [[stage_in]], float4 dst [[color(0)]], constant Inst *insts [[buffer(0)]], constant Globals &g [[buffer(1)]],"
        " const device Shape *shapes [[buffer(2)]], const device uint2 *bands [[buffer(3)]], const device Seg *segs [[buffer(4)]],"
        " constant Paint *paints [[buffer(5)]], constant Clip *clips [[buffer(6)]], constant Tex *tex [[buffer(7)]]) {\n"
        "  constant Inst &i = insts[v.id]; Coverage c = cover(v, i, shapes, bands, segs, clips);\n"
        "  Spot s = spot_of(v, i, paints, tex, g); float4 o = %@(s) * i.color; o.a *= c.cov;\n"
        "  return over((i.refs.x >> 16) & 255, dst, o); }\n", source, name, name];
    NSString *wrong = nil;
    id<MTLLibrary> lib = [self compile:wrap error:&wrong];
    if (!lib) [self fail:[self explain:wrong source:source name:name]];
    id<MTLRenderPipelineState> p = lib ? [self pipeline:lib vertex:@"draw_vs" fragment:[name stringByAppendingString:@"_fs"] samples:1] : nil;
    if (p) [_programs addObject:p];
    _programByText[key] = @(p ? _programs.count : 0);
    return _programByText[key].unsignedIntValue;
}

// --- pictures -------------------------------------------------------------------------------

- (uint32_t)addTexture:(id<MTLTexture>)texture {
    [_images addObject:texture];
    return SLOTS + (uint32_t)_images.count - 1;
}

- (void)replace:(uint32_t)texture with:(id<MTLTexture>)next {
    [_retired addObject:_images[texture - SLOTS]];
    _images[texture - SLOTS] = next;
}

- (uint32_t)addImage:(CGImageRef)image {
    size_t w = CGImageGetWidth(image), h = CGImageGetHeight(image);
    NSMutableData *px = [NSMutableData dataWithLength:w * h * 4];
    CGColorSpaceRef rgb = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGContextRef c = CGBitmapContextCreate(px.mutableBytes, w, h, 8, w * 4, rgb, (uint32_t)kCGImageAlphaPremultipliedLast | (uint32_t)kCGBitmapByteOrder32Big);
    CGContextSetBlendMode(c, kCGBlendModeCopy);
    CGContextDrawImage(c, CGRectMake(0, 0, w, h), image);
    CGContextRelease(c);
    CGColorSpaceRelease(rgb);
    id<MTLBuffer> staging = [_device newBufferWithBytes:px.bytes length:px.length options:MTLResourceStorageModeShared];
    id<MTLTexture> t = [self texture:MTLPixelFormatRGBA8Unorm width:w height:h usage:MTLTextureUsageShaderRead mips:true];
    id<MTLCommandBuffer> cb = [_queue commandBuffer];
    id<MTLBlitCommandEncoder> b = [cb blitCommandEncoder];
    [b copyFromBuffer:staging sourceOffset:0 sourceBytesPerRow:w * 4 sourceBytesPerImage:w * h * 4 sourceSize:MTLSizeMake(w, h, 1)
            toTexture:t destinationSlice:0 destinationLevel:0 destinationOrigin:MTLOriginMake(0, 0, 0)];
    if (t.mipmapLevelCount > 1) [b generateMipmapsForTexture:t];
    [b endEncoding];
    [cb commit];
    return [self addTexture:t];
}

// --- per-frame storage ----------------------------------------------------------------------

- (Slice)put:(const void *)bytes length:(NSUInteger)length {
    NSUInteger at = (_used + 255) & ~255ul, need = at + MAX(length, 16);
    if (!_arena[_turn] || need > _arena[_turn].length) {
        // The command buffer keeps the outgrown one alive until the GPU is done with it.
        _arena[_turn] = [_device newBufferWithLength:MAX(1 << 20, 2 * MAX(length, _arena[_turn].length)) options:MTLResourceStorageModeShared];
        at = 0;
        need = MAX(length, 16);
    }
    if (bytes && length) memcpy((uint8_t *)_arena[_turn].contents + at, bytes, length);
    _used = need;
    return (Slice){_arena[_turn], at};
}

- (id<MTLTexture>)borrow:(NSUInteger)w height:(NSUInteger)h mips:(bool)mips { return [self borrow:MTLPixelFormatRGBA16Float width:w height:h mips:mips]; }

- (id<MTLTexture>)borrow:(MTLPixelFormat)format width:(NSUInteger)w height:(NSUInteger)h mips:(bool)mips {
    NSString *key = [NSString stringWithFormat:@"%lux%lu%d.%lu", (unsigned long)w, (unsigned long)h, mips, (unsigned long)format];
    NSMutableArray *pool = _free[key];
    if (!pool) _free[key] = pool = [NSMutableArray new];
    _lentAt[key] = @(_epoch);
    id<MTLTexture> t = pool.lastObject;
    if (t) [pool removeLastObject];
    else {
        t = [self texture:format width:w height:h mips:mips
                    usage:MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite | MTLTextureUsageRenderTarget];
        t.label = key;
    }
    [_lent addObject:t];
    return t;
}

// Sheets of a size no recent frame asked for: a card that grew leaves one of every size it had.
- (void)forget {
    for (NSString *key in _free.allKeys) {
        if (_epoch - _lentAt[key].unsignedLongLongValue < 20) continue;
        [_retired addObjectsFromArray:_free[key]];
        [_free removeObjectForKey:key];
    }
}

- (id<MTLTexture>)texture:(MTLPixelFormat)f width:(NSUInteger)w height:(NSUInteger)h mips:(bool)m usage:(MTLTextureUsage)u {
    return [self texture:f width:w height:h usage:u mips:m];
}

// The GPU runs passes in order, so a texture can be lent again as soon as its list is encoded.
- (void)returnAll {
    for (id<MTLTexture> t in _lent) [_free[t.label] addObject:t];
    [_lent removeAllObjects];
}

// --- drawing one list -----------------------------------------------------------------------

typedef struct { id<MTLTexture> target; float w, h; } Target;

- (id<MTLRenderCommandEncoder>)pass:(Target)t clear:(bool)clear opaque:(bool)opaque {
    MTLRenderPassDescriptor *d = [MTLRenderPassDescriptor renderPassDescriptor];
    d.colorAttachments[0].texture = t.target;
    d.colorAttachments[0].loadAction = clear ? MTLLoadActionClear : MTLLoadActionLoad;
    d.colorAttachments[0].storeAction = MTLStoreActionStore;
    d.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, opaque ? 1 : 0);
    return [_cb renderCommandEncoderWithDescriptor:d];
}

- (void)blur:(id<MTLTexture>)src into:(id<MTLTexture>)dst sigma:(float)sigma clamp:(bool)clamp {
    MPSImageGaussianBlur *b = [[MPSImageGaussianBlur alloc] initWithDevice:_device sigma:MAX(sigma, 0.05f)];
    b.edgeMode = clamp ? MPSImageEdgeModeClamp : MPSImageEdgeModeZero;
    [b encodeToCommandBuffer:_cb sourceTexture:src destinationTexture:dst];
}

// The outside of a bent picture and its folds are smoothed on their own sheet, which the next draw
// puts down like a layer.
- (id<MTLTexture>)mesh:(const struct Paint *)q record:(Slice)record inst:(Slice)inst globals:(struct Globals)g face:(id<MTLTexture>)face back:(id<MTLTexture>)back {
    if (!_meshes) _meshes = [self pipeline:_library vertex:@"mesh_vs" fragment:@"mesh_fs" samples:4];
    NSUInteger w = (NSUInteger)g.size.x, h = (NSUInteger)g.size.y;
    if (_edges.width != w || _edges.height != h) {
        MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA16Float width:w height:h mipmapped:NO];
        d.textureType = MTLTextureType2DMultisample;
        d.sampleCount = 4;
        d.usage = MTLTextureUsageRenderTarget;
        d.storageMode = MTLStorageModeMemoryless;
        _edges = [_device newTextureWithDescriptor:d];
    }
    id<MTLTexture> out = [self borrow:w height:h mips:false];
    MTLRenderPassDescriptor *d = [MTLRenderPassDescriptor renderPassDescriptor];
    d.colorAttachments[0].texture = _edges;
    d.colorAttachments[0].resolveTexture = out;
    d.colorAttachments[0].loadAction = MTLLoadActionClear;
    d.colorAttachments[0].storeAction = MTLStoreActionMultisampleResolve;
    d.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 0);
    id<MTLRenderCommandEncoder> e = [_cb renderCommandEncoderWithDescriptor:d];
    [e setRenderPipelineState:_meshes];
    [e setFrontFacingWinding:MTLWindingClockwise];
    [e setVertexBuffer:inst.buffer offset:inst.offset atIndex:0];
    [e setVertexBytes:&g length:sizeof g atIndex:1];
    [e setVertexBuffer:record.buffer offset:record.offset atIndex:2];
    [e setFragmentBuffer:inst.buffer offset:inst.offset atIndex:0];
    [e setFragmentBuffer:record.buffer offset:record.offset atIndex:2];
    [e setFragmentTexture:face atIndex:0];
    [e setFragmentTexture:back atIndex:1];
    [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:(NSUInteger)(q->geo.x * q->geo.y) * 6];
    [e endEncoding];
    return out;
}

// Where a picture's ink lies, as a pyramid of sums.
- (id<MTLTexture>)ink:(id<MTLTexture>)picture {
    id<MTLTexture> map = [self borrow:MTLPixelFormatR16Float width:512 height:512 mips:true];
    id<MTLComputeCommandEncoder> c = [_cb computeCommandEncoder];
    [c setTexture:picture atIndex:0];
    [c setTexture:map atIndex:1];
    [self kernel:@"ink" on:c grid:MTLSizeMake(512, 512, 1)];
    [c endEncoding];
    id<MTLBlitCommandEncoder> b = [_cb blitCommandEncoder];
    [b generateMipmapsForTexture:map];
    [b endEncoding];
    return map;
}

// Works out where every particle of one swarm is. They are drawn from `_motes` right after.
- (void)place:(Slice)record count:(NSUInteger)count globals:(struct Globals)g a:(id<MTLTexture>)a b:(id<MTLTexture>)b inkA:(bool)ia inkB:(bool)ib {
    id<MTLTexture> ma = ia ? [self ink:a] : _blank, mb = ib ? [self ink:b] : _blank;
    if (_motes.length < count * 48) {
        if (_motes) [_retired addObject:_motes];
        _motes = [_device newBufferWithLength:count * 48 options:MTLResourceStorageModePrivate];
    }
    id<MTLComputeCommandEncoder> c = [_cb computeCommandEncoder];
    [c setBuffer:record.buffer offset:record.offset atIndex:0];
    [c setBytes:&g length:sizeof g atIndex:1];
    [c setBuffer:_motes offset:0 atIndex:2];
    [c setTexture:a atIndex:0];
    [c setTexture:b atIndex:1];
    [c setTexture:ma atIndex:2];
    [c setTexture:mb atIndex:3];
    [self kernel:@"motes" on:c grid:MTLSizeMake(count, 1, 1)];
    [c endEncoding];
}

- (void)drawInto:(id<MTLTexture>)base cmds:(const uint32_t *)cmds count:(size_t)ncmds insts:(Slice)insts paints:(Slice)paints
           clips:(Slice)clips globals:(struct Globals)globals opaque:(bool)opaque {
    id<MTLTexture> slot[SLOTS] = {nil};
    __strong id<MTLTexture> *slots = slot; // a block can't hold an array
    NSUInteger ntex = SLOTS + _images.count;
    Slice table = [self put:NULL length:ntex * sizeof(MTLResourceID)];
    Target stack[32] = {{base, globals.size.x, globals.size.y}};
    int depth = 0;
    __block id<MTLRenderCommandEncoder> enc = nil;
    bool fresh = true;
    size_t at = 0;
    const float *f = (const float *)cmds;

    #define OPEN() do { if (!enc) { enc = [self pass:stack[depth] clear:fresh opaque:opaque && depth == 0]; fresh = false; } } while (0)
    #define SHUT() do { if (enc) { [enc endEncoding]; enc = nil; } } while (0)

    // Lists hold picture ids; passes that aren't drawn from the table need the pictures themselves.
    id<MTLTexture> (^picture)(uint32_t) = ^id<MTLTexture>(uint32_t id_) {
        id<MTLTexture> t = id_ < SLOTS ? slots[id_] : id_ - SLOTS < self->_images.count ? self->_images[id_ - SLOTS] : nil;
        return t ?: self->_blank;
    };
    const struct Paint *records = (const struct Paint *)((uint8_t *)paints.buffer.contents + paints.offset);

    OPEN();
    while (at < ncmds) {
        uint32_t cmd = cmds[at];
        if ((cmd == CMD_LAYER_BEGIN || cmd == CMD_SURFACE_BEGIN || cmd == CMD_BACKDROP || cmd == CMD_MESH) && cmds[at + 1] >= SLOTS) {
            [self fail:[NSString stringWithFormat:@"one frame uses more than %d layers, surfaces and backdrops", SLOTS - 1]];
            SHUT();
            return;
        }
        switch (cmds[at]) {
            case CMD_SHADER:
            case CMD_DRAW: {
                bool program = cmds[at] == CMD_SHADER;
                uint32_t which = program ? cmds[at + 1] : 0;
                if (program) at++;
                OPEN();
                struct Globals g = globals;
                g.size.x = stack[depth].w;
                g.size.y = stack[depth].h;
                [enc setRenderPipelineState:program ? _programs[which - 1] : _draw];
                [enc setVertexBuffer:insts.buffer offset:insts.offset atIndex:0];
                [enc setVertexBytes:&g length:sizeof g atIndex:1];
                [enc setVertexBuffer:_outlines.shapes offset:0 atIndex:2];
                [enc setFragmentBuffer:insts.buffer offset:insts.offset atIndex:0];
                [enc setFragmentBytes:&g length:sizeof g atIndex:1];
                [enc setFragmentBuffer:_outlines.shapes offset:0 atIndex:2];
                [enc setFragmentBuffer:_outlines.bands offset:0 atIndex:3];
                [enc setFragmentBuffer:_outlines.segs offset:0 atIndex:4];
                [enc setFragmentBuffer:paints.buffer offset:paints.offset atIndex:5];
                [enc setFragmentBuffer:clips.buffer offset:clips.offset atIndex:6];
                [enc setFragmentBuffer:table.buffer offset:table.offset atIndex:7];
                for (int k = 0; k < SLOTS; k++) if (slot[k]) [enc useResource:slot[k] usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
                if (_images.count) {
                    __unsafe_unretained id<MTLResource> list[256];
                    for (NSUInteger k = 0; k < _images.count; k += 256) {
                        NSUInteger n = MIN(256, _images.count - k);
                        [_images getObjects:(__unsafe_unretained id *)(void *)list range:NSMakeRange(k, n)];
                        [enc useResources:list count:n usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
                    }
                }
                [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4 instanceCount:cmds[at + 2] baseInstance:cmds[at + 1]];
                at += 3;
                break;
            }
            case CMD_LAYER_BEGIN:
            case CMD_SURFACE_BEGIN: {
                bool surface = cmds[at] == CMD_SURFACE_BEGIN;
                OPEN(); // a layer that starts before anything is drawn still needs its parent cleared
                SHUT();
                if (depth == 31) { [self fail:@"layers are nested more than 31 deep"]; return; }
                float w = surface ? f[at + 2] : stack[depth].w, h = surface ? f[at + 3] : stack[depth].h;
                stack[++depth] = (Target){[self borrow:(NSUInteger)w height:(NSUInteger)h mips:surface], w, h};
                fresh = true;
                OPEN();
                at += surface ? 4 : 2;
                break;
            }
            case CMD_LAYER_END: {
                SHUT();
                id<MTLTexture> t = stack[depth--].target;
                float sigma = f[at + 2];
                bool graded = f[at + 3] != 1 || f[at + 4] != 1 || f[at + 5] != 1 || f[at + 9] != 0;
                if (sigma > 0.05f) {
                    id<MTLTexture> b = [self borrow:t.width height:t.height mips:false];
                    [self blur:t into:b sigma:sigma clamp:false];
                    t = b;
                }
                if (graded) {
                    id<MTLTexture> b = [self borrow:t.width height:t.height mips:false];
                    id<MTLComputeCommandEncoder> c = [_cb computeCommandEncoder];
                    float v[8] = {f[at + 3], f[at + 4], f[at + 5], 0, f[at + 6], f[at + 7], f[at + 8], f[at + 9]};
                    [c setBytes:v length:sizeof v atIndex:0];
                    [c setTexture:t atIndex:0];
                    [c setTexture:b atIndex:1];
                    [self kernel:@"grade" on:c grid:MTLSizeMake(t.width, t.height, 1)];
                    [c endEncoding];
                    t = b;
                }
                slot[cmds[at + 1]] = t;
                at += 10;
                break;
            }
            case CMD_LOOK: { // slot, LUT, the 28 numbers of `Develop`
                SHUT();
                id<MTLTexture> t = stack[depth--].target, b = [self borrow:t.width height:t.height mips:false];
                uint32_t lut = cmds[at + 2];
                if (!_plain) {
                    MTLTextureDescriptor *d = [MTLTextureDescriptor new];
                    d.textureType = MTLTextureType3D;
                    _plain = [_device newTextureWithDescriptor:d];
                }
                id<MTLComputeCommandEncoder> c = [_cb computeCommandEncoder];
                [c setBytes:f + at + 3 length:28 * 4 atIndex:0];
                float scale = globals.size.z;
                [c setBytes:&scale length:4 atIndex:1];
                [c setTexture:t atIndex:0];
                [c setTexture:b atIndex:1];
                [c setTexture:lut ? _luts[lut - 1] : _plain atIndex:2];
                [self kernel:@"look" on:c grid:MTLSizeMake(t.width, t.height, 1)];
                [c endEncoding];
                slot[cmds[at + 1]] = b;
                at += 31;
                break;
            }
            case CMD_SURFACE_END: {
                SHUT();
                id<MTLTexture> t = stack[depth--].target;
                if (t.mipmapLevelCount > 1) {
                    id<MTLBlitCommandEncoder> b = [_cb blitCommandEncoder];
                    [b generateMipmapsForTexture:t];
                    [b endEncoding];
                }
                slot[cmds[at + 1]] = t;
                at += 2;
                break;
            }
            case CMD_BACKDROP: {
                OPEN();
                SHUT();
                id<MTLTexture> b = [self borrow:stack[depth].target.width height:stack[depth].target.height mips:false];
                if (f[at + 2] > 0) [self blur:stack[depth].target into:b sigma:f[at + 2] clamp:true];
                else {
                    id<MTLBlitCommandEncoder> copy = [_cb blitCommandEncoder];
                    [copy copyFromTexture:stack[depth].target sourceSlice:0 sourceLevel:0 toTexture:b destinationSlice:0 destinationLevel:0 sliceCount:1 levelCount:1];
                    [copy endEncoding];
                }
                slot[cmds[at + 1]] = b;
                at += 3;
                break;
            }
            case CMD_MESH: { // slot, inst, record
                OPEN();
                SHUT();
                struct Globals g = globals;
                g.size.x = stack[depth].w;
                g.size.y = stack[depth].h;
                const struct Paint *q = records + cmds[at + 3];
                Slice inst = {insts.buffer, insts.offset + cmds[at + 2] * sizeof(struct Inst)};
                Slice record = {paints.buffer, paints.offset + cmds[at + 3] * sizeof(struct Paint)};
                slot[cmds[at + 1]] = [self mesh:q record:record inst:inst globals:g face:picture(q->meta.y) back:picture(q->meta.z)];
                at += 4;
                break;
            }
            case CMD_SWARM: { // inst, record
                OPEN();
                SHUT();
                struct Globals g = globals;
                g.size.x = stack[depth].w;
                g.size.y = stack[depth].h;
                const struct Paint *q = records + cmds[at + 2];
                const float *ids = (const float *)(q + 1), *d = ids + 4 * q->meta.z;
                NSUInteger count = (NSUInteger)q->geo.z, inst = insts.offset + cmds[at + 1] * sizeof(struct Inst);
                id<MTLTexture> a = q->meta.z > 0 ? picture((uint32_t)ids[0]) : _blank, b = q->meta.z > 1 ? picture((uint32_t)ids[4]) : _blank;
                bool dust = q->geo.w > 0;
                int ends = dust ? (int)d[8] : d[4] == 3 ? 1 : 0, sprite = dust ? 0 : (int)d[25];
                [self place:(Slice){paints.buffer, paints.offset + cmds[at + 2] * sizeof(struct Paint)} count:count globals:g a:a b:b inkA:ends & 1 inkB:ends & 2];
                OPEN();
                if (!_swarms) _swarms = [self pipeline:_library vertex:@"motes_vs" fragment:@"motes_fs" samples:1];
                [enc setRenderPipelineState:_swarms];
                [enc setVertexBuffer:_motes offset:0 atIndex:0];
                [enc setVertexBytes:&g length:sizeof g atIndex:1];
                [enc setVertexBuffer:insts.buffer offset:inst atIndex:2];
                [enc setFragmentBytes:&g length:sizeof g atIndex:1];
                [enc setFragmentBuffer:insts.buffer offset:inst atIndex:2];
                [enc setFragmentBuffer:_outlines.shapes offset:0 atIndex:3];
                [enc setFragmentBuffer:_outlines.bands offset:0 atIndex:4];
                [enc setFragmentBuffer:_outlines.segs offset:0 atIndex:5];
                [enc setFragmentBuffer:clips.buffer offset:clips.offset atIndex:6];
                [enc setFragmentBytes:&sprite length:sizeof sprite atIndex:7];
                [enc setFragmentTexture:sprite == 2 ? b : a atIndex:0];
                [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4 instanceCount:count];
                at += 3;
                break;
            }
            default: [self fail:[NSString stringWithFormat:@"unknown drawing command %u", cmds[at]]]; SHUT(); return;
        }
    }
    SHUT();
    MTLResourceID *ids = (MTLResourceID *)((uint8_t *)table.buffer.contents + table.offset);
    for (NSUInteger k = 0; k < SLOTS; k++) ids[k] = (slot[k] ?: _blank).gpuResourceID;
    for (NSUInteger k = 0; k < _images.count; k++) ids[SLOTS + k] = _images[k].gpuResourceID;
    [self returnAll];
}

- (void)begin {
    dispatch_semaphore_wait(_slots, DISPATCH_TIME_FOREVER);
    _turn = (_turn + 1) % IN_FLIGHT;
    _used = 0;
    _cb = [_queue commandBuffer];
}

// A new frame is about to be described. Pictures replaced while describing the last one can go, once
// the GPU has finished what it was already given; `cue check` describes frames and draws none.
- (void)turn {
    _epoch++;
    [self forget];
    if (_cb || !_retired.count) return;
    [self begin];
    [self commit:nil];
}

- (void)tally:(float)weight first:(bool)first last:(bool)last {
    if (first && last) { _final = _base; return; }
    MTLTextureUsage u = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
    if (!_sum) _sum = [self texture:MTLPixelFormatRGBA32Float width:_w height:_h usage:u mips:false];
    id<MTLComputeCommandEncoder> c = [_cb computeCommandEncoder];
    struct { float w; uint32_t first; } t = {weight, first};
    [c setBytes:&t length:sizeof t atIndex:0];
    [c setTexture:_base atIndex:0];
    [c setTexture:_sum atIndex:1];
    [self kernel:@"accumulate" on:c grid:MTLSizeMake(_w, _h, 1)];
    [c endEncoding];
    if (!last) return;
    c = [_cb computeCommandEncoder];
    [c setTexture:_sum atIndex:0];
    [c setTexture:_base atIndex:1];
    [self kernel:@"resolve" on:c grid:MTLSizeMake(_w, _h, 1)];
    [c endEncoding];
    _final = _base;
}

- (void)commit:(void (^)(void))then {
    id<MTLCommandBuffer> cb = _cb;
    _cb = nil;
    dispatch_semaphore_t slots = _slots;
    NSArray *retired = [_retired copy];
    [_retired removeAllObjects];
    [cb commit];
    dispatch_async(_serial, ^{
        [cb waitUntilCompleted];
        (void)retired;
        if (cb.error) [self fail:[NSString stringWithFormat:@"GPU: %@", cb.error.localizedDescription]];
        if (then) then();
        dispatch_semaphore_signal(slots);
    });
}

// --- video ----------------------------------------------------------------------------------

// 24 and 4 bytes, big-endian (HEVC annex D): a 1000-nit P3 screen, and how bright the brightest pixel may be.
// How bright a whole frame gets isn't known before the film is drawn, and 0 says so.
static NSData *mastering(void) {
    uint16_t xy[8] = {13250, 34500, 7500, 3000, 34000, 16000, 15635, 16450}; // green, blue, red, white; in 1/50000
    uint32_t nits[2] = {1000 * 10000, 1};                                    // most and least, in 1/10000
    for (int k = 0; k < 8; k++) xy[k] = CFSwapInt16HostToBig(xy[k]);
    for (int k = 0; k < 2; k++) nits[k] = CFSwapInt32HostToBig(nits[k]);
    NSMutableData *d = [NSMutableData dataWithBytes:xy length:sizeof xy];
    [d appendBytes:nits length:sizeof nits];
    return d;
}
static NSData *brightest(void) {
    uint16_t v[2] = {CFSwapInt16HostToBig(1000), 0};
    return [NSData dataWithBytes:v length:sizeof v];
}

- (bool)record:(NSString *)path codec:(uint32_t)codec quality:(float)quality fps:(uint32_t)num per:(uint32_t)den
         sound:(NSString *)sound from:(double)from length:(double)length {
    NSURL *url = [NSURL fileURLWithPath:path];
    [NSFileManager.defaultManager removeItemAtURL:url error:nil];
    NSError *e = nil;
    _codec = codec;
    bool prores = codec >= PRORES_4444;
    _writer = [AVAssetWriter assetWriterWithURL:url fileType:prores ? AVFileTypeQuickTimeMovie : AVFileTypeMPEG4 error:&e];
    if (!_writer) { [self fail:[NSString stringWithFormat:@"can't write %@: %@", path, e.localizedDescription]]; return false; }
    _writer.shouldOptimizeForNetworkUse = !prores;
    NSString *kind[] = {AVVideoCodecTypeH264, AVVideoCodecTypeHEVC, AVVideoCodecTypeAppleProRes4444, AVVideoCodecTypeAppleProRes422HQ};
    NSMutableDictionary *s = [@{AVVideoCodecKey : kind[codec], AVVideoWidthKey : @(_w), AVVideoHeightKey : @(_h)} mutableCopy];
    if (!prores) {
        // ProRes takes its colours from each frame (`tag:`): with ten bits or more the writer refuses them here.
        s[AVVideoColorPropertiesKey] = @{
            AVVideoColorPrimariesKey : _hdr ? AVVideoColorPrimaries_ITU_R_2020 : AVVideoColorPrimaries_ITU_R_709_2,
            AVVideoTransferFunctionKey : _hdr == HLG ? AVVideoTransferFunction_ITU_R_2100_HLG : _hdr == PQ ? AVVideoTransferFunction_SMPTE_ST_2084_PQ : AVVideoTransferFunction_ITU_R_709_2,
            AVVideoYCbCrMatrixKey : _hdr ? AVVideoYCbCrMatrix_ITU_R_2020 : AVVideoYCbCrMatrix_ITU_R_709_2,
        };
        NSMutableDictionary *c = [@{
            AVVideoQualityKey : @(quality),
            AVVideoExpectedSourceFrameRateKey : @((double)num / den),
            AVVideoMaxKeyFrameIntervalDurationKey : @2,
        } mutableCopy];
        if (codec == H264) {
            c[AVVideoProfileLevelKey] = AVVideoProfileLevelH264HighAutoLevel;
            c[AVVideoH264EntropyModeKey] = AVVideoH264EntropyModeCABAC;
        } else c[AVVideoProfileLevelKey] = (__bridge NSString *)kVTProfileLevel_HEVC_Main10_AutoLevel;
        if (_hdr == PQ) {
            c[(__bridge NSString *)kVTCompressionPropertyKey_MasteringDisplayColorVolume] = mastering();
            c[(__bridge NSString *)kVTCompressionPropertyKey_ContentLightLevelInfo] = brightest();
        }
        // Or the encoder adds Dolby Vision data of its own to HLG, and screens that know it change the picture.
        if (_hdr == HLG) c[(__bridge NSString *)kVTCompressionPropertyKey_HDRMetadataInsertionMode] = (__bridge NSString *)kVTHDRMetadataInsertionMode_None;
        s[AVVideoCompressionPropertiesKey] = c;
    }
    _input = [AVAssetWriterInput assetWriterInputWithMediaType:AVMediaTypeVideo outputSettings:s];
    _input.expectsMediaDataInRealTime = NO;
    _input.mediaTimeScale = (CMTimeScale)num;
    OSType pixels[] = {kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange, kCVPixelFormatType_420YpCbCr10BiPlanarVideoRange, kCVPixelFormatType_4444AYpCbCr16, kCVPixelFormatType_422YpCbCr16BiPlanarVideoRange};
    _adaptor = [AVAssetWriterInputPixelBufferAdaptor assetWriterInputPixelBufferAdaptorWithAssetWriterInput:_input sourcePixelBufferAttributes:@{
        (id)kCVPixelBufferPixelFormatTypeKey : @(pixels[codec]),
        (id)kCVPixelBufferWidthKey : @(_w), (id)kCVPixelBufferHeightKey : @(_h),
        (id)kCVPixelBufferMetalCompatibilityKey : @YES, (id)kCVPixelBufferIOSurfacePropertiesKey : @{},
    }];
    [_writer addInput:_input];
    AVAssetWriterInput *ear = sound.length ? [self listen:sound from:from length:length] : nil;
    if (sound.length && !ear) return false;
    if (![_writer startWriting]) { [self fail:[NSString stringWithFormat:@"encoder: %@", _writer.error.localizedDescription]]; return false; }
    [_writer startSessionAtSourceTime:kCMTimeZero];
    if (ear) [self feed:ear from:from];
    CVMetalTextureCacheCreate(NULL, NULL, _device, (__bridge CFDictionaryRef)@{(id)kCVMetalTextureUsage : @(MTLTextureUsageShaderWrite)}, &_cache);
    _step = CMTimeMake(den, (int32_t)num);
    _frames = 0;
    return true;
}

// Says what the numbers in a ProRes frame mean; the file is tagged from it.
- (void)tag:(CVPixelBufferRef)px {
    CVBufferSetAttachment(px, kCVImageBufferColorPrimariesKey, _hdr ? kCVImageBufferColorPrimaries_ITU_R_2020 : kCVImageBufferColorPrimaries_ITU_R_709_2, kCVAttachmentMode_ShouldPropagate);
    CVBufferSetAttachment(px, kCVImageBufferTransferFunctionKey, _hdr == HLG ? kCVImageBufferTransferFunction_ITU_R_2100_HLG : _hdr == PQ ? kCVImageBufferTransferFunction_SMPTE_ST_2084_PQ : kCVImageBufferTransferFunction_ITU_R_709_2, kCVAttachmentMode_ShouldPropagate);
    CVBufferSetAttachment(px, kCVImageBufferYCbCrMatrixKey, _hdr ? kCVImageBufferYCbCrMatrix_ITU_R_2020 : kCVImageBufferYCbCrMatrix_ITU_R_709_2, kCVAttachmentMode_ShouldPropagate);
    if (_hdr != PQ) return;
    CVBufferSetAttachment(px, kCVImageBufferMasteringDisplayColorVolumeKey, (__bridge CFDataRef)mastering(), kCVAttachmentMode_ShouldPropagate);
    CVBufferSetAttachment(px, kCVImageBufferContentLightLevelInfoKey, (__bridge CFDataRef)brightest(), kCVAttachmentMode_ShouldPropagate);
}

// Opens the soundtrack as the film's audio track: AAC, from `from` seconds in.
- (AVAssetWriterInput *)listen:(NSString *)path from:(double)from length:(double)length {
    AVURLAsset *asset = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:path] options:nil];
    __block AVAssetTrack *track = nil;
    dispatch_semaphore_t got = dispatch_semaphore_create(0);
    [asset loadTracksWithMediaType:AVMediaTypeAudio completionHandler:^(NSArray<AVAssetTrack *> *t, NSError *e) { track = t.firstObject; dispatch_semaphore_signal(got); }];
    dispatch_semaphore_wait(got, DISPATCH_TIME_FOREVER);
    _reader = track ? [AVAssetReader assetReaderWithAsset:asset error:nil] : nil;
    if (!_reader) { [self fail:[NSString stringWithFormat:@"can't read the sound file %@", path]]; return nil; }
    [_reader addOutput:[AVAssetReaderTrackOutput assetReaderTrackOutputWithTrack:track outputSettings:@{
        AVFormatIDKey : @(kAudioFormatLinearPCM), AVSampleRateKey : @48000, AVNumberOfChannelsKey : @2,
        AVLinearPCMBitDepthKey : @32, AVLinearPCMIsFloatKey : @YES, AVLinearPCMIsNonInterleaved : @NO, AVLinearPCMIsBigEndianKey : @NO,
    }]];
    _reader.timeRange = CMTimeRangeMake(CMTimeMakeWithSeconds(from, 48000), CMTimeMakeWithSeconds(length, 48000));
    AVAssetWriterInput *ear = [AVAssetWriterInput assetWriterInputWithMediaType:AVMediaTypeAudio outputSettings:@{
        AVFormatIDKey : @(kAudioFormatMPEG4AAC), AVSampleRateKey : @48000, AVNumberOfChannelsKey : @2, AVEncoderBitRateKey : @256000,
    }];
    ear.expectsMediaDataInRealTime = NO;
    [_writer addInput:ear];
    return ear;
}

// Hands sound over whenever the file is ready for more, next to the picture that goes with it.
- (void)feed:(AVAssetWriterInput *)ear from:(double)from {
    AVAssetReader *reader = _reader;
    AVAssetReaderOutput *source = reader.outputs[0];
    CMTime start = CMTimeMakeWithSeconds(from, 48000);
    dispatch_group_t group = _sound = dispatch_group_create();
    __block bool over = false;
    dispatch_group_enter(group);
    [reader startReading];
    [ear requestMediaDataWhenReadyOnQueue:dispatch_queue_create("studio.sound", DISPATCH_QUEUE_SERIAL) usingBlock:^{
        while (!over && ear.readyForMoreMediaData) {
            CMSampleBufferRef b = [source copyNextSampleBuffer], moved = NULL;
            if (b) {
                CMSampleTimingInfo t;
                CMSampleBufferGetSampleTimingInfo(b, 0, &t);
                t.presentationTimeStamp = CMTimeSubtract(t.presentationTimeStamp, start);
                CMSampleBufferCreateCopyWithNewTiming(NULL, b, 1, &t, &moved);
                CFRelease(b);
            }
            bool kept = moved && [ear appendSampleBuffer:moved];
            if (moved) CFRelease(moved);
            if (!kept) {
                if (reader.status == AVAssetReaderStatusFailed) [self fail:[NSString stringWithFormat:@"sound: %@", reader.error.localizedDescription]];
                over = true;
                [ear markAsFinished];
                dispatch_group_leave(group);
            }
        }
    }];
}

// Runs on the serial queue, so frames reach the encoder in order.
- (void)append:(CVPixelBufferRef)px at:(int64_t)n {
    while (!_input.readyForMoreMediaData && _writer.status == AVAssetWriterStatusWriting) usleep(200);
    if (![_adaptor appendPixelBuffer:px withPresentationTime:CMTimeMultiply(_step, (int32_t)n)])
        [self fail:[NSString stringWithFormat:@"encoder stopped at frame %lld: %@", n, _writer.error.localizedDescription]];
}

- (void)encode {
    CVPixelBufferRef px = NULL;
    CVPixelBufferPoolCreatePixelBuffer(NULL, _adaptor.pixelBufferPool, &px);
    if (!px) { [self fail:@"the encoder has no frame buffers left"]; [self commit:nil]; return; }
    CVMetalTextureRef a = NULL, b = NULL;
    id<MTLComputeCommandEncoder> c = [_cb computeCommandEncoder];
    [c setTexture:_final atIndex:0];
    // Twelve bits is the most ProRes 4444 keeps.
    struct { uint32_t curve, rows; float step; } m = {_hdr, _codec == PRORES_422HQ ? 1 : 2, _codec == PRORES_4444 ? 16 : 64};
    [c setBytes:&m length:sizeof m atIndex:0];
    if (_codec == PRORES_4444) {
        CVMetalTextureCacheCreateTextureFromImage(NULL, _cache, px, NULL, MTLPixelFormatRGBA16Unorm, _w, _h, 0, &a);
        [c setTexture:CVMetalTextureGetTexture(a) atIndex:1];
        [self kernel:@"to_ayuv" on:c grid:MTLSizeMake(_w, _h, 1)];
    } else {
        bool eight = _codec == H264;
        NSUInteger ch = _h / m.rows;
        CVMetalTextureCacheCreateTextureFromImage(NULL, _cache, px, NULL, eight ? MTLPixelFormatR8Unorm : MTLPixelFormatR16Unorm, _w, _h, 0, &a);
        CVMetalTextureCacheCreateTextureFromImage(NULL, _cache, px, NULL, eight ? MTLPixelFormatRG8Unorm : MTLPixelFormatRG16Unorm, _w / 2, ch, 1, &b);
        [c setTexture:CVMetalTextureGetTexture(a) atIndex:1];
        [c setTexture:CVMetalTextureGetTexture(b) atIndex:2];
        [self kernel:eight ? @"to_nv12" : @"to_planes" on:c grid:MTLSizeMake(_w / 2, ch, 1)];
    }
    [c endEncoding];
    if (_codec >= PRORES_4444) [self tag:px];
    if (_last) CVPixelBufferRelease(_last);
    _last = CVPixelBufferRetain(px);
    int64_t n = _frames++;
    [self commit:^{
        [self append:px at:n];
        CVPixelBufferRelease(px);
        if (a) CFRelease(a);
        if (b) CFRelease(b);
    }];
}

- (void)repeat {
    CVPixelBufferRef px = CVPixelBufferRetain(_last);
    int64_t n = _frames++;
    dispatch_async(_serial, ^{ [self append:px at:n]; CVPixelBufferRelease(px); });
}

- (void)drain { dispatch_sync(_serial, ^{}); }

- (void)finish {
    [self drain];
    if (!_writer) return;
    [_input markAsFinished];
    if (_sound) dispatch_group_wait(_sound, DISPATCH_TIME_FOREVER);
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    [_writer endSessionAtSourceTime:CMTimeMultiply(_step, (int32_t)_frames)];
    [_writer finishWritingWithCompletionHandler:^{ dispatch_semaphore_signal(done); }];
    dispatch_semaphore_wait(done, DISPATCH_TIME_FOREVER);
    if (_writer.status != AVAssetWriterStatusCompleted) [self fail:[NSString stringWithFormat:@"encoder: %@", _writer.error.localizedDescription]];
    if (_last) { CVPixelBufferRelease(_last); _last = NULL; }
    if (_cache) { CFRelease(_cache); _cache = NULL; }
    _writer = nil;
}

// --- stills ---------------------------------------------------------------------------------

- (void)save:(id<MTLTexture>)t to:(NSString *)path {
    NSUInteger w = t.width, h = t.height;
    id<MTLBuffer> out = [_device newBufferWithLength:w * h * 4 options:MTLResourceStorageModeShared];
    id<MTLBlitCommandEncoder> b = [_cb blitCommandEncoder];
    [b copyFromTexture:t sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0) sourceSize:MTLSizeMake(w, h, 1)
              toBuffer:out destinationOffset:0 destinationBytesPerRow:w * 4 destinationBytesPerImage:w * h * 4];
    [b endEncoding];
    [self commit:^{
        CGColorSpaceRef rgb = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        CGDataProviderRef p = CGDataProviderCreateWithData(NULL, out.contents, w * h * 4, NULL);
        CGImageRef image = CGImageCreate(w, h, 8, 32, w * 4, rgb, (uint32_t)kCGImageAlphaLast, p, NULL, false, kCGRenderingIntentDefault);
        CGImageDestinationRef d = CGImageDestinationCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:path], (__bridge CFStringRef)UTTypePNG.identifier, 1, NULL);
        if (d) {
            CGImageDestinationAddImage(d, image, NULL);
            if (!CGImageDestinationFinalize(d)) [self fail:[NSString stringWithFormat:@"can't write %@", path]];
            CFRelease(d);
        } else [self fail:[NSString stringWithFormat:@"can't write %@", path]];
        CGImageRelease(image);
        CGDataProviderRelease(p);
        CGColorSpaceRelease(rgb);
    }];
    [self drain];
}

- (void)stamp:(id<MTLTexture>)dst x:(uint32_t)x y:(uint32_t)y {
    id<MTLComputeCommandEncoder> c = [_cb computeCommandEncoder];
    simd_uint2 o = {x, y};
    [c setBytes:&o length:sizeof o atIndex:0];
    [c setTexture:_final atIndex:0];
    [c setTexture:dst atIndex:1];
    [self kernel:@"to_rgba8" on:c grid:MTLSizeMake(_w, _h, 1)];
    [c endEncoding];
}
@end

// --- the C surface Blood binds --------------------------------------------------------------

void studio_type_reset(void);
void studio_footage_reset(void);

static NSString *text(const uint8_t *p, size_t n) {
    return [[NSString alloc] initWithBytes:p length:n encoding:NSUTF8StringEncoding] ?: @"";
}

// `hdr` is the curve of the file to come: 1 HLG, 2 PQ. Only then is light above white kept.
uint32_t studio_open(uint32_t w, uint32_t h, float scale, uint32_t hdr) {
    @autoreleasepool {
        shared = [[Studio alloc] initWithWidth:w height:h scale:scale hdr:hdr];
        return shared->_error == nil;
    }
}

void studio_close(void) {
    @autoreleasepool {
        if (shared) [shared finish];
        studio_type_reset();
        studio_footage_reset();
        shared = nil;
    }
}

uint32_t studio_width(void) { return shared->_w; }
uint32_t studio_height(void) { return shared->_h; }
float studio_scale(void) { return shared ? shared->_scale : 1; }
uint32_t studio_hdr(void) { return shared ? shared->_hdr : 0; }

// Copies the first failure, if any. Later calls keep running so one bad asset reports once.
size_t studio_error(uint8_t *out, size_t room) {
    @autoreleasepool {
        NSData *d = [shared->_error dataUsingEncoding:NSUTF8StringEncoding];
        size_t n = MIN(d.length, room);
        if (n) memcpy(out, d.bytes, n);
        return n;
    }
}

uint32_t studio_image(const uint8_t *path, size_t n, uint32_t *w, uint32_t *h) {
    @autoreleasepool {
        NSString *p = text(path, n);
        NSNumber *hit = shared->_imageByPath[p];
        if (!hit) {
            CGImageSourceRef s = CGImageSourceCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:p], NULL);
            CGImageRef image = s ? CGImageSourceCreateImageAtIndex(s, 0, NULL) : NULL;
            if (s) CFRelease(s);
            if (!image) { [shared fail:[NSString stringWithFormat:@"can't read the picture %@", p]]; *w = *h = 1; return 0; }
            hit = @([shared addImage:image]);
            shared->_imageByPath[p] = hit;
            CGImageRelease(image);
        }
        id<MTLTexture> t = shared->_images[hit.unsignedIntValue - SLOTS];
        *w = (uint32_t)t.width;
        *h = (uint32_t)t.height;
        return hit.unsignedIntValue;
    }
}

// A `.cube` file's number, or 0 after a failure.
id<MTLTexture> lut_read(NSString *path, id<MTLDevice> device, NSString **wrong);
uint32_t studio_lut(const uint8_t *path, size_t n) {
    @autoreleasepool {
        NSString *p = text(path, n), *wrong = nil;
        if (shared->_lutByPath[p]) return shared->_lutByPath[p].unsignedIntValue;
        id<MTLTexture> t = lut_read(p, shared.device, &wrong);
        if (t) [shared->_luts addObject:t]; else [shared fail:wrong];
        shared->_lutByPath[p] = @(t ? shared->_luts.count : 0);
        return shared->_lutByPath[p].unsignedIntValue;
    }
}

uint32_t studio_program(const uint8_t *source, size_t ns, const uint8_t *name, size_t nn) {
    @autoreleasepool { return [shared program:text(source, ns) name:text(name, nn)]; }
}

void *studio_device(void) { return (__bridge void *)shared.device; }
void *studio_queue(void) { return (__bridge void *)shared.queue; }
void studio_fail(const char *message) { @autoreleasepool { [shared fail:@(message)]; } }
uint32_t studio_texture(uint32_t which, void *texture) {
    @autoreleasepool {
        if (which == 0) return [shared addTexture:(__bridge id<MTLTexture>)texture];
        [shared replace:which with:(__bridge id<MTLTexture>)texture];
        return which;
    }
}

void *studio_picture(uint32_t which) {
    return which >= SLOTS && which - SLOTS < shared->_images.count ? (__bridge void *)shared->_images[which - SLOTS] : NULL;
}

// Draws a list right now instead of with the frame, for a picture that native code reads while the
// scene is still being described (a laptop's screen in a 3D shot). `into` 0 makes a new picture.
uint32_t studio_bake(uint32_t into, uint32_t w, uint32_t h, const uint32_t *cmds, size_t ncmds, const struct Inst *insts, size_t ni,
                     const struct Paint *paints, size_t np, const struct Clip *clips, size_t nc) {
    @autoreleasepool {
        // Its own command buffer and arena: this may run while a frame is being described, or between two.
        id<MTLCommandBuffer> frame = shared->_cb;
        id<MTLBuffer> arena = shared->_arena[shared->_turn];
        NSUInteger used = shared->_used;
        shared->_cb = [shared.queue commandBuffer];
        shared->_arena[shared->_turn] = nil;
        shared->_used = 0;
        id<MTLTexture> t = [shared texture:MTLPixelFormatRGBA16Float width:w height:h mips:true
                                     usage:MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite | MTLTextureUsageRenderTarget];
        Slice i = [shared put:insts length:ni * sizeof *insts];
        Slice p = [shared put:paints length:np * sizeof *paints];
        Slice c = [shared put:clips length:nc * sizeof *clips];
        struct Globals g = {{w, h, MAX(shared->_scale, 1), 0}, {0, 0, 1, 0}}; // `world.screen` draws them finer too
        [shared drawInto:t cmds:cmds count:ncmds insts:i paints:p clips:c globals:g opaque:true];
        if (t.mipmapLevelCount > 1) {
            id<MTLBlitCommandEncoder> b = [shared->_cb blitCommandEncoder];
            [b generateMipmapsForTexture:t];
            [b endEncoding];
        }
        [shared->_cb commit];
        shared->_cb = frame;
        shared->_arena[shared->_turn] = arena;
        shared->_used = used;
        return studio_texture(into, (__bridge void *)t);
    }
}

void studio_turn(void) { @autoreleasepool { [shared turn]; } }
void studio_begin(void) { @autoreleasepool { [shared begin]; } }

// One list is one instant. Several per frame, with weights that sum to 1, make motion blur.
void studio_draw(const uint32_t *cmds, size_t ncmds, const struct Inst *insts, size_t ni, const struct Paint *paints, size_t np,
                 const struct Clip *clips, size_t nc, float weight, uint32_t which, uint32_t of, uint32_t frame, float open, uint32_t opaque) {
    @autoreleasepool {
        Slice i = [shared put:insts length:ni * sizeof *insts];
        Slice p = [shared put:paints length:np * sizeof *paints];
        Slice c = [shared put:clips length:nc * sizeof *clips];
        struct Globals g = {{shared->_w, shared->_h, shared->_scale, open / of}, {frame, which, of, 0}};
        [shared drawInto:shared->_base cmds:cmds count:ncmds insts:i paints:p clips:c globals:g opaque:opaque != 0];
        [shared tally:weight first:which == 0 last:which + 1 == of];
    }
}

uint32_t studio_record(const uint8_t *path, size_t n, uint32_t codec, float quality, uint32_t num, uint32_t den,
                       const uint8_t *sound, size_t ns, double from, double length) {
    @autoreleasepool { return [shared record:text(path, n) codec:codec quality:quality fps:num per:den sound:text(sound, ns) from:from length:length]; }
}
void studio_encode(void) { @autoreleasepool { [shared encode]; } }
void studio_repeat(void) { @autoreleasepool { [shared repeat]; } }
void studio_finish(void) { @autoreleasepool { [shared finish]; } }

void studio_still(const uint8_t *path, size_t n) {
    @autoreleasepool {
        id<MTLTexture> t = [shared texture:MTLPixelFormatRGBA8Unorm width:shared->_w height:shared->_h
                                     usage:MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite mips:false];
        [shared stamp:t x:0 y:0];
        [shared save:t to:text(path, n)];
    }
}

void studio_sheet(uint32_t w, uint32_t h) {
    @autoreleasepool {
        shared->_sheet = [shared texture:MTLPixelFormatRGBA8Unorm width:w height:h
                                   usage:MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite | MTLTextureUsageRenderTarget mips:false];
        id<MTLCommandBuffer> cb = [shared.queue commandBuffer];
        MTLRenderPassDescriptor *d = [MTLRenderPassDescriptor renderPassDescriptor];
        d.colorAttachments[0].texture = shared->_sheet;
        d.colorAttachments[0].loadAction = MTLLoadActionClear;
        d.colorAttachments[0].storeAction = MTLStoreActionStore;
        d.colorAttachments[0].clearColor = MTLClearColorMake(0.07, 0.07, 0.08, 1);
        [[cb renderCommandEncoderWithDescriptor:d] endEncoding];
        [cb commit];
    }
}
void studio_sheet_put(uint32_t x, uint32_t y) {
    @autoreleasepool { [shared stamp:shared->_sheet x:x y:y]; [shared commit:nil]; }
}
void studio_sheet_save(const uint8_t *path, size_t n) {
    @autoreleasepool { [shared begin]; [shared save:shared->_sheet to:text(path, n)]; shared->_sheet = nil; }
}

uint32_t studio_same(const uint32_t *a, size_t na, const uint32_t *b, size_t nb, const struct Inst *ia, size_t nia, const struct Inst *ib, size_t nib,
                     const struct Paint *pa, size_t npa, const struct Paint *pb, size_t npb, const struct Clip *ca, size_t nca, const struct Clip *cb, size_t ncb) {
    return na == nb && nia == nib && npa == npb && nca == ncb && !memcmp(a, b, na * 4) && !memcmp(ia, ib, nia * sizeof *ia)
        && !memcmp(pa, pb, npa * sizeof *pa) && !memcmp(ca, cb, nca * sizeof *ca);
}
