// The native half of 3D: meshes and textures on the GPU, acceleration structures, and the passes
// that turn a scene into a picture. Blood describes the scene (`metal.blood`); nothing here knows
// what a laptop is.
#import <CoreText/CoreText.h>
#import <Foundation/Foundation.h>
#import <ImageIO/ImageIO.h>
#import <Metal/Metal.h>
#include <sys/time.h>
#include <stdatomic.h>
#include "world_abi.h"
#include "oidn.h"
#include "around.h"
#include "../../draw/host/prints.h"

// From the 2D host (`draw/host/host.h`).
void *studio_device(void);
void *studio_queue(void);
uint32_t studio_texture(uint32_t id, void *texture);
void studio_fail(const char *message);
void *studio_picture(uint32_t id);
struct Inst; struct Paint; struct Clip;
enum { INST_BYTES = 112, PAINT_BYTES = 192, CLIP_BYTES = 96 }; // `draw/host/abi.h`
uint32_t studio_bake(uint32_t into, uint32_t w, uint32_t h, const uint32_t *cmds, size_t ncmds, const struct Inst *, size_t ni, const struct Paint *, size_t np, const struct Clip *, size_t nc);

static const char shader_abi[] = {
#embed "world_abi.h"
    , 0};
static const char shader_look[] = {
#embed "look.metal"
    , 0};
static const char shader_film[] = {
#embed "film.metal"
    , 0};
static const char shader_trace[] = {
#embed "trace.metal"
    , 0};
static const char shader_raster[] = {
#embed "raster.metal"
    , 0};
static const char shader_change[] = {
#embed "change.metal"
    , 0};
static const char shader_denoise[] = {
#embed "denoise.metal"
    , 0};
static const char shader_lens[] = {
#embed "lens.metal"
    , 0};

typedef struct { uint64_t vertices, triangles, slots; } MeshRef;
typedef struct { MTLResourceID color, slope, extra, coat; } RecipeRef;
typedef struct { MTLResourceID accel; uint64_t items, bodies, meshes, lamps, eyes, pics, recipes, frame, glows, picks, dials, cells; MTLResourceID around, ahead, clouds; } WorldRef;
typedef struct { uint32_t step; float samples, strength; uint32_t which; float lit; } Pass;

// `seen` is the last render that wanted it; `kept` ones can't be made again, so they stay.
@interface Mesh3 : NSObject { @public Print print; id<MTLBuffer> v, t, slots; id<MTLAccelerationStructure> accel; double area; uint32_t seen; bool kept, borrowed; }
@end
@implementation Mesh3
@end

// Where a thing whose shape changes is put together, once for each moment of the shutter.
@interface Limb3 : NSObject { @public id<MTLBuffer> v, room; id<MTLAccelerationStructure> accel; MTLPrimitiveAccelerationStructureDescriptor *how; NSArray<Mesh3 *> *steps; }
@end
@implementation Limb3
@end

@interface Baked : NSObject { @public Print print; id<MTLTexture> color, slope, extra, coat; }
@end
@implementation Baked
@end

// One named shot: the picture the 2D film sees, and what it was last drawn from.
@interface Shot3 : NSObject { @public uint32_t picture, stamp, w, h; int64_t frame; NSData *drawn; bool ready; }
@end
@implementation Shot3
@end

static id<MTLDevice> device;
static id<MTLCommandQueue> queue;
static NSMutableDictionary<NSString *, id<MTLLibrary>> *libraries; // one per set of films' shaders
static NSMutableDictionary<NSString *, id<MTLComputePipelineState>> *pipes;
static NSMutableDictionary<NSString *, id<MTLRenderPipelineState>> *rasters; // the quick preview's
static NSMutableDictionary<NSNumber *, Mesh3 *> *meshes; // numbers are never used twice
static NSMutableArray<Limb3 *> *limbs;
static uint32_t mesh_count, renders;
static NSMutableDictionary<NSNumber *, NSNumber *> *mesh_by_key;
static NSMutableDictionary<NSData *, NSNumber *> *mesh_by_print;
static NSMutableArray<Baked *> *recipes;
static NSMutableDictionary<NSNumber *, NSNumber *> *recipe_by_key;
static NSMutableDictionary<NSString *, NSMutableArray<Shot3 *> *> *shots; // one for each size a name is drawn at in a frame
static NSMutableDictionary<NSString *, Shot3 *> *screens;
static NSMutableDictionary<NSNumber *, NSNumber *> *files;
static NSMutableDictionary<NSString *, id<MTLTexture>> *scratch;
static id<MTLCommandBuffer> last;
static uint32_t stamps;
static bool blank;
static _Atomic double gpu_seconds;
// Where the GPU's time goes, shown at the end when LAUNCH_TIMES is set.
static _Atomic double spent_tracing, spent_before, spent_denoising, spent_after;
static _Atomic long traced;
static void show_times(void) {
    double n = MAX(traced, 1);
    fprintf(stderr, "3D: %ld shots; each %.0f ms tracing, %.0f ms ready to denoise, %.0f ms denoising, %.0f ms finishing\n", (long)traced, spent_tracing / n * 1e3, spent_before / n * 1e3, spent_denoising / n * 1e3, spent_after / n * 1e3);
}
static NSString *denoiser = @"";

static void fail(NSString *m) { studio_fail(m.UTF8String); }
static NSString *text(const uint8_t *p, size_t n) { return [[NSString alloc] initWithBytes:p length:n encoding:NSUTF8StringEncoding] ?: @""; }
void studio_world_fail(const uint8_t *m, size_t n) { @autoreleasepool { fail(text(m, n)); } }

// A film's own material shader. Its functions go in a namespace of their own, so two files may both
// have a `surface`, and its line numbers stay its own.
@interface Film3 : NSObject {
@public NSString *path, *source; bool looks, bumps;
} @end
@implementation Film3 @end
static NSMutableArray<Film3 *> *films;
static NSMutableArray<Around3 *> *arounds;             // the painted ones first, then files
static NSMutableDictionary<NSString *, NSNumber *> *around_by_path;
// The files numbered in `ids`, always in the same order, whichever the scene asked for first.
static NSArray<Film3 *> *film_order(NSIndexSet *ids) {
    NSMutableArray<Film3 *> *all = [NSMutableArray new];
    [ids enumerateIndexesUsingBlock:^(NSUInteger k, BOOL *stop) { if (k <= films.count) [all addObject:films[k - 1]]; }];
    return [all sortedArrayUsingComparator:^(Film3 *a, Film3 *b) { return [a->path compare:b->path options:NSLiteralSearch]; }];
}
#include "prints.h"

static id<MTLLibrary> library_of(NSString *source, NSString *what) {
    MTLCompileOptions *o = [MTLCompileOptions new];
    o.languageVersion = MTLLanguageVersion3_2;
    NSError *e = nil;
    id<MTLLibrary> lib = [device newLibraryWithSource:source options:o error:&e];
    if (!lib) fail([NSString stringWithFormat:@"%@%@", what, e.localizedDescription]);
    return lib;
}

// The films' part of the shaders: the prelude, then the files numbered in `ids`, then who calls which.
static NSString *film_source(NSIndexSet *ids) {
    NSString *abi = [@(shader_abi) stringByReplacingOccurrencesOfString:@"#pragma once" withString:@""];
    NSMutableString *all = [NSMutableString stringWithFormat:@"%@\n#line 1 \"look.metal\"\n%s\n#line 1 \"film.metal\"\n%s\n", abi, shader_look, shader_film];
    NSMutableString *looks = [NSMutableString new], *bumps = [NSMutableString new];
    int k = 0; // its place in that order: the number it goes by is only this run's
    for (Film3 *f in film_order(ids)) {
        unsigned long id = [films indexOfObjectIdenticalTo:f] + 1;
        [all appendFormat:@"namespace film_%d {\n#line 1 \"%@\"\n%@\n}\n", ++k, f->path, f->source];
        if (f->looks) [looks appendFormat:@"    if (id == %lu) film_%d::surface(s, p);\n", id, k];
        if (f->bumps) [bumps appendFormat:@"    if (id == %lu) return film_%d::bump(p);\n", id, k];
    }
    [all appendFormat:@"#line 1 \"films\"\nstatic void film_surface(uint id, thread Look &s, Spot p) {\n%@}\nstatic float film_bump(uint id, Spot p) {\n%@    return 0;\n}\n", looks, bumps];
    return all;
}

static id<MTLLibrary> compile(NSIndexSet *ids) {
    return library_of([NSString stringWithFormat:@"%@\n#line 1 \"trace.metal\"\n%s\n#line 1 \"raster.metal\"\n%s\n#line 1 \"change.metal\"\n%s\n#line 1 \"denoise.metal\"\n%s\n#line 1 \"lens.metal\"\n%s\n", film_source(ids), shader_trace, shader_raster, shader_change, shader_denoise, shader_lens], @"3D shader: ");
}

// A film's shaders and surroundings may have been edited since the last render.
static void forget_files(void) {
    films = [NSMutableArray new];
    for (NSString *set in libraries.allKeys) if (set.length) [libraries removeObjectForKey:set];
    for (NSString *key in pipes.allKeys) if ([key componentsSeparatedByString:@" "].count > 2) [pipes removeObjectForKey:key];
    rasters = [NSMutableDictionary new];
    [arounds removeObjectsInRange:NSMakeRange(AROUND_PAINTED, arounds.count - AROUND_PAINTED)];
    around_by_path = [NSMutableDictionary new];
}

// Pictures belong to one render; meshes, materials and pipelines outlive it.
static bool wake(void) {
    id<MTLCommandQueue> now = (__bridge id<MTLCommandQueue>)studio_queue();
    if (now == queue && device) return true;
    queue = now;
    shots = [NSMutableDictionary new];
    screens = [NSMutableDictionary new];
    files = [NSMutableDictionary new];
    last = nil;
    if (device) { forget_files(); return true; }
    if (getenv("LAUNCH_TIMES")) atexit(show_times);
    device = (__bridge id<MTLDevice>)studio_device();
    if (!device.supportsRaytracing) { fail(@"this Mac's GPU has no ray tracing"); return false; }
    pipes = [NSMutableDictionary new];
    rasters = [NSMutableDictionary new];
    libraries = [NSMutableDictionary new];
    films = [NSMutableArray new];
    arounds = [NSMutableArray new];
    for (int k = 0; k < AROUND_PAINTED; k++) [arounds addObject:[Around3 new]];
    around_by_path = [NSMutableDictionary new];
    meshes = [NSMutableDictionary new];
    limbs = [NSMutableArray new];
    mesh_by_key = [NSMutableDictionary new];
    mesh_by_print = [NSMutableDictionary new];
    recipes = [NSMutableArray arrayWithObject:[Baked new]];
    recipe_by_key = [NSMutableDictionary new];
    scratch = [NSMutableDictionary new];
    return true;
}

static NSString *set_of(NSIndexSet *ids) {
    NSMutableString *set = [NSMutableString new];
    [ids enumerateIndexesUsingBlock:^(NSUInteger k, BOOL *stop) { [set appendFormat:@" %lu", (unsigned long)k]; }];
    return set;
}

// A shader function with only the parts in `with` (WITH_*), able to call the films' shaders in `ids`.
static id<MTLFunction> function_with(NSString *name, uint32_t with, NSIndexSet *ids, NSError **e) {
    NSString *set = set_of(ids);
    id<MTLLibrary> library = libraries[set] ?: compile(ids);
    if (!library) return nil;
    libraries[set] = library;
    MTLFunctionConstantValues *c = [MTLFunctionConstantValues new];
    [c setConstantValue:&with type:MTLDataTypeUInt atIndex:0];
    return [library newFunctionWithName:name constantValues:c error:e];
}

static id<MTLComputePipelineState> pipeline_with(NSString *name, uint32_t with, NSIndexSet *ids) {
    NSString *key = with ? [NSString stringWithFormat:@"%@ %u%@", name, with, set_of(ids)] : name;
    id<MTLComputePipelineState> p = pipes[key];
    if (p) return p;
    NSError *e = nil;
    id<MTLFunction> f = function_with(name, with, ids, &e);
    if (f) p = [device newComputePipelineStateWithFunction:f error:&e];
    if (!p) { if (e) fail([NSString stringWithFormat:@"3D pipeline %@: %@", name, e.localizedDescription]); return nil; }
    pipes[key] = p;
    return p;
}
static id<MTLComputePipelineState> pipeline(NSString *name) { return pipeline_with(name, 0, [NSIndexSet indexSet]); }

static id<MTLTexture> plane(NSString *name, MTLPixelFormat format, NSUInteger w, NSUInteger h) {
    id<MTLTexture> t = scratch[name];
    if (t && t.width == w && t.height == h) return t;
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:w height:h mipmapped:NO];
    d.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
    d.storageMode = MTLStorageModePrivate;
    if ([@[ @"given", @"got" ] containsObject:name]) d.mipmapLevelCount = MIN(5, (NSUInteger)log2(MAX(w, h)) + 1); // down to tiles of 16 pixels
    if ([name isEqual:@"sums"]) { d.textureType = MTLTextureType2DArray; d.arrayLength = 8; }
    return scratch[name] = [device newTextureWithDescriptor:d];
}

static id<MTLTexture> volume(NSString *name, MTLPixelFormat format, NSUInteger w, NSUInteger h, NSUInteger deep) {
    id<MTLTexture> t = scratch[name];
    if (t && t.width == w && t.height == h && t.depth == deep) return t;
    MTLTextureDescriptor *d = [MTLTextureDescriptor new];
    d.textureType = MTLTextureType3D;
    d.pixelFormat = format;
    d.width = w; d.height = h; d.depth = deep;
    d.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
    d.storageMode = MTLStorageModePrivate;
    return scratch[name] = [device newTextureWithDescriptor:d];
}

// Reads and checks a film's shader once. Its number, or 0 after a failure.
uint32_t studio_world_shader(const uint8_t *path, size_t n) {
    @autoreleasepool {
        if (!wake()) return 0;
        NSString *p = text(path, n);
        for (NSUInteger k = 0; k < films.count; k++) if ([films[k]->path isEqual:p]) return films[k]->source ? (uint32_t)k + 1 : 0;
        Film3 *f = [Film3 new];
        f->path = p;
        [films addObject:f];
        NSString *source = [NSString stringWithContentsOfFile:p encoding:NSUTF8StringEncoding error:nil];
        if (!source) { fail([NSString stringWithFormat:@"can't read the shader %@", p]); return 0; }
        f->source = source;
        bool (^has)(NSString *) = ^bool(NSString *pattern) { return [source rangeOfString:pattern options:NSRegularExpressionSearch].location != NSNotFound; };
        f->looks = has(@"\\bvoid\\s+surface\\s*\\(");
        f->bumps = has(@"\\bfloat\\s+bump\\s*\\(");
        if (!f->looks && !f->bumps) { f->source = nil; fail([NSString stringWithFormat:@"%@ has neither \"void surface(thread Look &s, Spot p)\" nor \"float bump(Spot p)\"", p]); return 0; }
        // By itself first: a mistake shows up here, with the file's own name and line.
        NSString *call = @"kernel void try_it(device Look &s [[buffer(0)]], device Spot &p [[buffer(1)]]) { Look l = s; film_surface(1, l, p); l.rough += film_bump(1, p); s = l; }";
        if (!library_of([film_source([NSIndexSet indexSetWithIndex:films.count]) stringByAppendingString:call], @"")) { f->source = nil; return 0; }
        return (uint32_t)films.count;
    }
}

// A picture of the surroundings from a file. Its number, or 0 after a failure.
uint32_t studio_world_around(const uint8_t *path, size_t n) {
    @autoreleasepool {
        if (!wake()) return 0;
        NSString *p = text(path, n);
        if (around_by_path[p]) return around_by_path[p].unsignedIntValue;
        Around3 *a = around_file(p, queue);
        if (a) [arounds addObject:a]; else fail([NSString stringWithFormat:@"can't read the surroundings %@", p]);
        around_by_path[p] = @(a ? arounds.count : 0);
        return around_by_path[p].unsignedIntValue;
    }
}

// --- meshes ---------------------------------------------------------------------------------

uint32_t studio_world_mesh(uint64_t key) {
    @autoreleasepool {
        uint32_t id = wake() ? mesh_by_key[@(key)].unsignedIntValue : 0; // numbers start at 1
        if (id) meshes[@(id)]->seen = renders;
        return id;
    }
}

// Two that are the same get one number, so a thing whose shape has two numbers really changes.
static uint32_t enter(uint64_t key, Mesh3 *m) {
    m->print = mesh_print(m->v, m->t);
    NSData *print = [NSData dataWithBytes:&m->print length:sizeof m->print];
    NSNumber *same = mesh_by_print[print];
    if (same) {
        Mesh3 *known = meshes[same];
        known->seen = renders;
        known->kept = known->kept || m->kept;
        mesh_by_key[@(key)] = same;
        return same.unsignedIntValue;
    }
    m->seen = renders;
    mesh_by_print[print] = @(mesh_count + 1);
    meshes[@(++mesh_count)] = m;
    mesh_by_key[@(key)] = @(mesh_count);
    return mesh_count;
}

uint32_t studio_world_mesh_add(uint64_t key, const struct Vertex *v, size_t nv, const uint32_t *t, size_t nt, uint32_t kept) {
    @autoreleasepool {
        if (!wake() || nt < 3) return 0;
        Mesh3 *m = [Mesh3 new];
        m->v = [device newBufferWithBytes:v length:nv * sizeof *v options:MTLResourceStorageModeShared];
        m->t = [device newBufferWithBytes:t length:nt * 4 options:MTLResourceStorageModeShared];
        m->kept = kept;
        return enter(key, m);
    }
}

// The same triangles as mesh `like`, with their corners somewhere else.
uint32_t studio_world_mesh_moved(uint64_t key, const struct Vertex *v, size_t nv, uint32_t like) {
    @autoreleasepool {
        Mesh3 *from = meshes[@(like)];
        if (!from || nv * sizeof *v != from->v.length) return 0;
        Mesh3 *m = [Mesh3 new];
        m->v = [device newBufferWithBytes:v length:nv * sizeof *v options:MTLResourceStorageModeShared];
        m->t = from->t;
        m->borrowed = true;
        return enter(key, m);
    }
}

// Copies a mesh back out, as much as there is room for, and says how big it is.
void studio_world_mesh_read(uint32_t id, struct Vertex *v, size_t nv, uint32_t *t, size_t nt, uint32_t *verts, uint32_t *corners) {
    @autoreleasepool {
        Mesh3 *m = meshes[@(id)];
        *verts = (uint32_t)(m->v.length / sizeof *v);
        *corners = (uint32_t)(m->t.length / 4);
        if (nv) memcpy(v, m->v.contents, MIN(nv * sizeof *v, m->v.length));
        if (nt) memcpy(t, m->t.contents, MIN(nt * 4, m->t.length));
    }
}

static MTLPrimitiveAccelerationStructureDescriptor *triangles(id<MTLBuffer> v, id<MTLBuffer> t) {
    MTLAccelerationStructureTriangleGeometryDescriptor *g = [MTLAccelerationStructureTriangleGeometryDescriptor descriptor];
    g.vertexBuffer = v;
    g.vertexStride = sizeof(struct Vertex);
    g.vertexFormat = MTLAttributeFormatFloat3;
    g.indexBuffer = t;
    g.indexType = MTLIndexTypeUInt32;
    g.triangleCount = t.length / 12;
    g.opaque = YES;
    MTLPrimitiveAccelerationStructureDescriptor *d = [MTLPrimitiveAccelerationStructureDescriptor descriptor];
    d.geometryDescriptors = @[ g ];
    return d;
}

static id<MTLAccelerationStructure> accel_of(Mesh3 *m) {
    if (m->accel) return m->accel;
    MTLPrimitiveAccelerationStructureDescriptor *d = triangles(m->v, m->t);
    MTLAccelerationStructureSizes size = [device accelerationStructureSizesWithDescriptor:d];
    id<MTLAccelerationStructure> big = [device newAccelerationStructureWithSize:size.accelerationStructureSize];
    id<MTLBuffer> room = [device newBufferWithLength:MAX(size.buildScratchBufferSize, 16) options:MTLResourceStorageModePrivate];
    id<MTLBuffer> small = [device newBufferWithLength:8 options:MTLResourceStorageModeShared];
    id<MTLCommandBuffer> cb = [queue commandBuffer];
    id<MTLAccelerationStructureCommandEncoder> e = [cb accelerationStructureCommandEncoder];
    [e buildAccelerationStructure:big descriptor:d scratchBuffer:room scratchBufferOffset:0];
    [e writeCompactedAccelerationStructureSize:big toBuffer:small offset:0 sizeDataType:MTLDataTypeULong];
    [e endEncoding];
    [cb commit];
    [cb waitUntilCompleted];
    m->accel = [device newAccelerationStructureWithSize:*(uint64_t *)small.contents];
    cb = [queue commandBuffer];
    e = [cb accelerationStructureCommandEncoder];
    [e copyAndCompactAccelerationStructure:big toAccelerationStructure:m->accel];
    [e endEncoding];
    [cb commit];
    return m->accel;
}

// A shape that changes is a new mesh every frame. Past a budget the ones unused for longest go; anything
// that comes back later is made again.
static void tidy_meshes(void) {
    size_t held = 0;
    for (Mesh3 *m in meshes.allValues) held += m->v.length + (m->borrowed ? 0 : m->t.length) + m->accel.size;
    if (held < 192 << 20) return;
    NSArray<NSNumber *> *old = [meshes keysSortedByValueUsingComparator:^(Mesh3 *a, Mesh3 *b) { return a->seen < b->seen ? NSOrderedAscending : a->seen > b->seen ? NSOrderedDescending : NSOrderedSame; }];
    NSMutableSet<NSNumber *> *gone = [NSMutableSet new];
    for (NSNumber *id in old) {
        Mesh3 *m = meshes[id];
        if (m->seen + 1 >= renders || held < 128 << 20) break;
        if (m->kept) continue;
        held -= m->v.length + (m->borrowed ? 0 : m->t.length) + m->accel.size;
        [meshes removeObjectForKey:id];
        [gone addObject:id];
    }
    for (NSData *print in mesh_by_print.allKeys) if ([gone containsObject:mesh_by_print[print]]) [mesh_by_print removeObjectForKey:print];
    for (NSNumber *key in mesh_by_key.allKeys) if ([gone containsObject:mesh_by_key[key]]) [mesh_by_key removeObjectForKey:key];
}

static bool same_triangles(Mesh3 *a, Mesh3 *b) {
    return a->v.length == b->v.length && a->t.length == b->t.length && (a->t == b->t || memcmp(a->t.contents, b->t.contents, a->t.length) == 0);
}

// The odds of picking each triangle so that every bit of the surface is as likely (Vose's alias method).
static void weigh(Mesh3 *m) {
    if (m->slots) return;
    size_t n = m->t.length / 12;
    const struct Vertex *v = m->v.contents;
    const uint32_t *t = m->t.contents;
    m->slots = [device newBufferWithLength:n * sizeof(struct Slot) options:MTLResourceStorageModeShared];
    struct Slot *s = m->slots.contents;
    m->area = 0;
    for (size_t i = 0; i < n; i++) {
        const struct Vertex *a = v + t[i * 3], *b = v + t[i * 3 + 1], *c = v + t[i * 3 + 2];
        simd_float3 e = {b->px - a->px, b->py - a->py, b->pz - a->pz}, f = {c->px - a->px, c->py - a->py, c->pz - a->pz};
        s[i] = (struct Slot){1, simd_length(simd_cross(e, f)) * 0.5f, (uint32_t)i, 0};
        m->area += s[i].share;
    }
    slots_fill(s, n);
}

// --- materials baked from recipes -----------------------------------------------------------

uint32_t studio_world_recipe(uint64_t key) {
    @autoreleasepool { return wake() ? recipe_by_key[@(key)].unsignedIntValue : 0; }
}

static id<MTLTexture> tile(MTLPixelFormat format, uint32_t n, const void *px, uint32_t bytes, id<MTLCommandBuffer> cb) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:n height:n mipmapped:n > 1];
    d.usage = MTLTextureUsageShaderRead;
    id<MTLTexture> t = [device newTextureWithDescriptor:d];
    [t replaceRegion:MTLRegionMake2D(0, 0, n, n) mipmapLevel:0 withBytes:px bytesPerRow:n * bytes];
    if (n > 1) {
        id<MTLBlitCommandEncoder> b = [cb blitCommandEncoder];
        [b generateMipmapsForTexture:t];
        [b endEncoding];
    }
    return t;
}

// `texels` holds 12 floats each: rgb, roughness, height slope x y, metal, occlusion, coat roughness,
// fuzz, coat slope x y.
uint32_t studio_world_recipe_add(uint64_t key, uint32_t n, const float *texels, size_t count) {
    @autoreleasepool {
        if (!wake() || count < (size_t)n * n * 12) return 0;
        size_t area = (size_t)n * n;
        NSMutableData *color = [NSMutableData dataWithLength:area * 8], *slope = [NSMutableData dataWithLength:area * 4];
        NSMutableData *extra = [NSMutableData dataWithLength:area * 4], *coat = [NSMutableData dataWithLength:area * 4];
        __fp16 *c = color.mutableBytes, *s = slope.mutableBytes, *k = coat.mutableBytes;
        uint8_t *x = extra.mutableBytes;
        for (size_t i = 0; i < area; i++) {
            const float *q = texels + i * 12;
            for (int j = 0; j < 4; j++) c[i * 4 + j] = (__fp16)q[j];
            for (int j = 0; j < 2; j++) { s[i * 2 + j] = (__fp16)q[4 + j]; k[i * 2 + j] = (__fp16)q[10 + j]; }
            for (int j = 0; j < 4; j++) x[i * 4 + j] = (uint8_t)lrintf(MAX(0, MIN(1, q[6 + j])) * 255);
        }
        id<MTLCommandBuffer> cb = [queue commandBuffer];
        Baked *b = [Baked new];
        b->print = print_of(texels, area * 48);
        b->color = tile(MTLPixelFormatRGBA16Float, n, color.bytes, 8, cb);
        b->slope = tile(MTLPixelFormatRG16Float, n, slope.bytes, 4, cb);
        b->extra = tile(MTLPixelFormatRGBA8Unorm, n, extra.bytes, 4, cb);
        b->coat = tile(MTLPixelFormatRG16Float, n, coat.bytes, 4, cb);
        [cb commit];
        [recipes addObject:b];
        recipe_by_key[@(key)] = @(recipes.count - 1);
        return (uint32_t)recipes.count - 1;
    }
}

// --- pictures inside model files ------------------------------------------------------------

uint32_t studio_world_file(uint64_t key, const uint8_t *bytes, size_t n) {
    @autoreleasepool {
        if (!wake()) return 0;
        NSNumber *hit = files[@(key)];
        if (hit || n == 0) return hit.unsignedIntValue; // no bytes: only asking whether it is loaded
        NSData *data = [NSData dataWithBytes:bytes length:n];
        CGImageSourceRef src = CGImageSourceCreateWithData((__bridge CFDataRef)data, NULL);
        CGImageRef image = src ? CGImageSourceCreateImageAtIndex(src, 0, NULL) : NULL;
        if (src) CFRelease(src);
        if (!image) { fail(@"a picture inside the model file can't be read"); return 0; }
        size_t w = CGImageGetWidth(image), h = CGImageGetHeight(image);
        NSMutableData *px = [NSMutableData dataWithLength:w * h * 4];
        CGColorSpaceRef space = CGImageGetColorSpace(image); // no conversion: normals and roughness are numbers
        bool rgb = space && CGColorSpaceGetModel(space) == kCGColorSpaceModelRGB;
        CGColorSpaceRef mine = rgb ? CGColorSpaceRetain(space) : CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        CGContextRef c = CGBitmapContextCreate(px.mutableBytes, w, h, 8, w * 4, mine, (uint32_t)kCGImageAlphaPremultipliedLast);
        CGContextSetBlendMode(c, kCGBlendModeCopy);
        CGContextDrawImage(c, CGRectMake(0, 0, w, h), image);
        CGContextRelease(c);
        CGColorSpaceRelease(mine);
        CGImageRelease(image);
        MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:w height:h mipmapped:YES];
        id<MTLTexture> t = [device newTextureWithDescriptor:d];
        [t replaceRegion:MTLRegionMake2D(0, 0, w, h) mipmapLevel:0 withBytes:px.bytes bytesPerRow:w * 4];
        id<MTLCommandBuffer> cb = [queue commandBuffer];
        id<MTLBlitCommandEncoder> b = [cb blitCommandEncoder];
        [b generateMipmapsForTexture:t];
        [b endEncoding];
        [cb commit];
        uint32_t made = studio_texture(0, (__bridge void *)t);
        files[@(key)] = @(made);
        Hash print = hash_new();
        hash_add(&print, (size_t[2]){w, h}, 2 * sizeof w);
        hash_add(&print, px.bytes, px.length);
        Print seen = hash_end(print);
        studio_picture_is(made, (uint64_t *)&seen);
        return made;
    }
}

// --- shots ----------------------------------------------------------------------------------

// Draws a 2D list for a display in the scene. The same list as last time is the same picture.
uint32_t studio_world_paint(const uint8_t *name, size_t nn, uint32_t w, uint32_t h, const uint32_t *cmds, size_t ncmds, const void *insts, size_t ni,
                            const void *paints, size_t np, const void *clips, size_t nc, uint32_t *stamp) {
    @autoreleasepool {
        *stamp = 0;
        if (!wake()) return 0;
        NSString *key = text(name, nn);
        Shot3 *s = screens[key];
        if (!s) screens[key] = s = [Shot3 new];
        NSMutableData *drawn = [NSMutableData dataWithBytes:cmds length:ncmds * 4];
        [drawn appendBytes:insts length:ni * INST_BYTES];
        [drawn appendBytes:paints length:np * PAINT_BYTES];
        [drawn appendBytes:clips length:nc * CLIP_BYTES];
        if (!s->ready || s->w != w || s->h != h || ![s->drawn isEqualToData:drawn]) {
            // `cue check` wants what is wrong with a screen, not what is on it: the same list, on a speck
            s->picture = studio_bake(s->picture, blank ? 2 : w, blank ? 2 : h, cmds, ncmds, insts, ni, paints, np, clips, nc);
            s->stamp = ++stamps;
            s->w = w;
            s->h = h;
            s->drawn = drawn;
            s->ready = true;
        }
        *stamp = s->stamp;
        return s->picture;
    }
}

// The shot of this name and size. One whose size changes from frame to frame keeps using the same picture.
static Shot3 *shot_of(NSString *name, int64_t frame, uint32_t w, uint32_t h) {
    NSMutableArray<Shot3 *> *all = shots[name];
    if (!all) shots[name] = all = [NSMutableArray new];
    for (Shot3 *s in all) if (s->w == w && s->h == h) return s;
    for (Shot3 *s in all) if (s->frame != frame) return s;
    Shot3 *s = [Shot3 new];
    s->frame = -1;
    [all addObject:s];
    return s;
}

// 1 when this shot already has its picture for `frame`.
uint32_t studio_world_held(const uint8_t *name, size_t n, int64_t frame, uint32_t w, uint32_t h, uint32_t *picture, uint32_t *stamp) {
    @autoreleasepool {
        if (!wake()) return 0;
        Shot3 *s = shot_of(text(name, n), frame, w, h);
        if (!s->ready || s->frame != frame || s->w != w || s->h != h) return 0;
        *picture = s->picture;
        *stamp = s->stamp;
        return 1;
    }
}

static id<MTLBuffer> shared_bytes(const void *p, size_t n) {
    id<MTLBuffer> b = [device newBufferWithLength:MAX(n, 16) options:MTLResourceStorageModeShared];
    if (n) memcpy(b.contents, p, n);
    return b;
}

static void run(id<MTLCommandBuffer> cb, NSString *name, NSArray<id<MTLTexture>> *tex, const void *a, size_t na, const void *b, size_t nb, NSUInteger w, NSUInteger h) {
    id<MTLComputePipelineState> p = pipeline(name);
    if (!p) return;
    id<MTLComputeCommandEncoder> e = [cb computeCommandEncoder];
    [e setComputePipelineState:p];
    if (na) [e setBytes:a length:na atIndex:0];
    if (nb) [e setBytes:b length:nb atIndex:1];
    for (NSUInteger k = 0; k < tex.count; k++) [e setTexture:tex[k] atIndex:k];
    [e dispatchThreads:MTLSizeMake(w, h, 1) threadsPerThreadgroup:MTLSizeMake(p.threadExecutionWidth, p.maxTotalThreadsPerThreadgroup / p.threadExecutionWidth, 1)];
    [e endEncoding];
}

// The same with buffers from index 2 on.
static void run_buffers(id<MTLCommandBuffer> cb, NSString *name, NSArray<id<MTLTexture>> *tex, NSArray<id<MTLBuffer>> *bufs, const void *a, size_t na, uint32_t w, uint32_t h) {
    id<MTLComputePipelineState> p = pipeline(name);
    if (!p) return;
    uint32_t size[2] = {w, h};
    id<MTLComputeCommandEncoder> e = [cb computeCommandEncoder];
    [e setComputePipelineState:p];
    if (na) [e setBytes:a length:na atIndex:0];
    [e setBytes:size length:8 atIndex:1];
    for (NSUInteger k = 0; k < bufs.count; k++) [e setBuffer:bufs[k] offset:0 atIndex:k + 2];
    for (NSUInteger k = 0; k < tex.count; k++) [e setTexture:tex[k] atIndex:k];
    [e dispatchThreads:MTLSizeMake(w, h, 1) threadsPerThreadgroup:MTLSizeMake(8, 8, 1)];
    [e endEncoding];
}

static float at_time(const float *steps, size_t stride, uint32_t keys, float t) {
    float k = t * (float)(keys - 1);
    uint32_t a = MIN((uint32_t)k, keys - 1), b = MIN(a + 1, keys - 1);
    return steps[a * stride] + (steps[b * stride] - steps[a * stride]) * (k - (float)a);
}

// Everything in its place at time `t` of the shutter, 0 to 1. `part` says which of `parts` a thing is.
static MTLInstanceAccelerationStructureDescriptor *placed(NSArray *parts, const uint32_t *part, const struct Item *items, const struct Body *bodies, size_t nb, const float *moves, uint32_t keys, float t) {
    id<MTLBuffer> list = [device newBufferWithLength:nb * sizeof(MTLAccelerationStructureInstanceDescriptor) options:MTLResourceStorageModeShared];
    MTLAccelerationStructureInstanceDescriptor *q = list.contents;
    float k = t * (float)(keys - 1);
    uint32_t a = MIN((uint32_t)k, keys - 1), b = MIN(a + 1, keys - 1);
    k -= (float)a;
    for (size_t i = 0; i < nb; i++) {
        const struct Item *it = items + bodies[i].item;
        q[i] = (MTLAccelerationStructureInstanceDescriptor){
            .options = MTLAccelerationStructureInstanceOptionOpaque | MTLAccelerationStructureInstanceOptionDisableTriangleCulling,
            .mask = it->refs.z, .accelerationStructureIndex = part[bodies[i].item]};
        const float *x = moves + (i * keys + a) * 12, *y = moves + (i * keys + b) * 12;
        float *to = (float *)&q[i].transformationMatrix;
        for (int c = 0; c < 12; c++) to[c] = x[c] + (y[c] - x[c]) * k;
    }
    MTLInstanceAccelerationStructureDescriptor *d = [MTLInstanceAccelerationStructureDescriptor descriptor];
    d.instancedAccelerationStructures = parts;
    d.instanceCount = nb;
    d.instanceDescriptorBuffer = list;
    return d;
}

// Puts a changing thing together as it is at time `t`.
static void shape_at(id<MTLCommandBuffer> cb, Limb3 *l, float t) {
    float k = t * (float)(l->steps.count - 1);
    NSUInteger a = MIN((NSUInteger)k, l->steps.count - 1), b = MIN(a + 1, l->steps.count - 1);
    k -= (float)a;
    id<MTLComputePipelineState> p = pipeline(@"between_shapes");
    if (!p) return;
    id<MTLComputeCommandEncoder> e = [cb computeCommandEncoder];
    [e setComputePipelineState:p];
    [e setBuffer:l->steps[a]->v offset:0 atIndex:0];
    [e setBuffer:l->steps[b]->v offset:0 atIndex:1];
    [e setBuffer:l->v offset:0 atIndex:2];
    [e setBytes:&k length:4 atIndex:3];
    [e dispatchThreads:MTLSizeMake(l->v.length / sizeof(struct Vertex), 1, 1) threadsPerThreadgroup:MTLSizeMake(p.threadExecutionWidth, 1, 1)];
    [e endEncoding];
}

// Limb number `n`, with room for these steps.
static Limb3 *limb(NSUInteger n, NSArray<Mesh3 *> *steps) {
    if (n == limbs.count) [limbs addObject:[Limb3 new]];
    Limb3 *l = limbs[n];
    l->steps = steps;
    if (l->v.length != steps[0]->v.length) l->v = [device newBufferWithLength:steps[0]->v.length options:MTLResourceStorageModePrivate];
    l->how = triangles(l->v, steps[0]->t);
    l->how.usage = MTLAccelerationStructureUsageRefit;
    MTLAccelerationStructureSizes size = [device accelerationStructureSizesWithDescriptor:l->how];
    if (l->accel.size < size.accelerationStructureSize) l->accel = [device newAccelerationStructureWithSize:size.accelerationStructureSize];
    size_t room = MAX(MAX(size.buildScratchBufferSize, size.refitScratchBufferSize), 16);
    if (l->room.length < room) l->room = [device newBufferWithLength:room options:MTLResourceStorageModePrivate];
    return l;
}

// The lamps at time `t`: a turning screen carries its light along.
static id<MTLBuffer> between(const struct Lamp *lamps, size_t nl, uint32_t keys, float t) {
    id<MTLBuffer> b = shared_bytes(lamps, nl * sizeof *lamps);
    struct Lamp *q = b.contents;
    for (size_t i = 0; i < nl; i++) for (int c = 0; c < 12; c++) // at, ex, ey
        ((float *)&q[i])[c] = at_time((const float *)(lamps + i) + c, nl * sizeof *lamps / 4, keys, t);
    // Halfway between two directions is a shorter one
    for (size_t i = 0; i < nl; i++) {
        v4 *way = q[i].at.w == LAMP_SPOT ? &q[i].ey : q[i].at.w == LAMP_SUN ? &q[i].at : NULL;
        if (way && simd_length(way->xyz) > 1e-6f) way->xyz = simd_normalize(way->xyz);
    }
    return b;
}

// Roughly how much light the lamps and the sky give, in the units `glowing` adds up.
static double lit_by_lamps(const struct Lamp *lamps, size_t nl, const struct Frame *f) {
    const simd_float3 eye = {0.2126f, 0.7152f, 0.0722f};
    double sum = simd_dot(f->sky.xyz, eye);
    for (size_t i = 0; i < nl; i++) {
        const struct Lamp *l = &lamps[i];
        if (l->more.y) continue;
        double size = l->at.w == LAMP_RECT ? 4 * simd_length(simd_cross(l->ex.xyz, l->ey.xyz)) : l->at.w >= LAMP_SPHERE ? 4 * M_PI * l->ex.w * l->ex.w * (l->at.w == LAMP_SPOT ? (1 - l->ey.w) / 2 : 1) : 2 * M_PI * (1 - l->ex.w);
        sum += size * simd_dot(l->color.xyz, eye);
    }
    return sum;
}

static float tint_of(uint32_t tint, int c) {
    float x = (float)(tint >> (8 * c) & 255) / 255;
    return x <= 0.04045f ? x / 12.92f : powf((x + 0.055f) / 1.055f, 2.4f);
}

// Everything that glows without being a lamp, where it is at time `t`, and per body how many samples look for it.
static size_t glowing(const struct Item *items, const struct Body *bodies, size_t nb, const float *moves, uint32_t keys, float t, __strong id<MTLBuffer> *list, __strong id<MTLBuffer> *picks, double *light) {
    NSMutableData *all = [NSMutableData new];
    NSMutableData *per = [NSMutableData dataWithLength:MAX(nb, 1) * 4];
    double sum = 0;
    for (size_t i = 0; i < nb; i++) {
        const struct Item *it = items + bodies[i].item;
        const struct Matter *m = &it->matter;
        if (simd_reduce_max(m->glow.xyz) <= 0 || m->more.z || !(it->refs.z & SEE_LIGHT)) continue;
        Mesh3 *mesh = meshes[@(it->refs.x)];
        weigh(mesh);
        // Its mesh is filled in by the caller, who knows where that is in this frame's list.
        struct Glow g = {.light = m->glow, .refs = {bodies[i].item, 0, (uint32_t)(mesh->t.length / 12), (it->refs.w & ITEM_THIN ? GLOW_BOTH : 0) | (uint32_t)(i << 8)}};
        for (int c = 0; c < 3; c++) g.light[c] *= tint_of(bodies[i].tint, c);
        float level = simd_dot(g.light.xyz, (simd_float3){0.2126f, 0.7152f, 0.0722f});
        float at[12];
        for (int c = 0; c < 12; c++) at[c] = at_time(moves + i * keys * 12 + c, 12, keys, t);
        g.x.xyz = (simd_float3){at[0], at[1], at[2]}; g.y.xyz = (simd_float3){at[3], at[4], at[5]};
        g.z.xyz = (simd_float3){at[6], at[7], at[8]}; g.o.xyz = (simd_float3){at[9], at[10], at[11]};
        float size = simd_determinant(simd_matrix(g.x.xyz, g.y.xyz, g.z.xyz));
        if (size < 0) g.refs.w |= GLOW_FLIP;
        sum += level * mesh->area * cbrt((double)size * size);
        g.y.w = (float)sum;
        [all appendBytes:&g length:sizeof g];
    }
    size_t n = all.length / sizeof(struct Glow);
    struct Glow *g = all.mutableBytes;
    float before = 0;
    for (size_t k = 0; k < n; k++) {
        float mine = (g[k].y.w - before) / (float)sum;
        before = g[k].y.w;
        g[k].y.w = k + 1 == n ? 1 : before / (float)sum;
        g[k].x.w = n > GLOW_MOST ? GLOW_MOST * mine : 1;
        ((float *)per.mutableBytes)[g[k].refs.w >> 8] = g[k].x.w;
    }
    if (light) *light = sum;
    *list = shared_bytes(all.bytes, all.length);
    *picks = shared_bytes(per.bytes, per.length);
    return n;
}

// `finish`, seen through a lens (`lens.metal`).
static void through_lens(id<MTLCommandBuffer> cb, const struct Frame *f, const Pass *p, id<MTLTexture> lit, id<MTLTexture> clean, id<MTLTexture> shade, id<MTLTexture> sums, id<MTLTexture> out) {
    enum { MOST = 12 };
    NSUInteger w = out.width, h = out.height;
    MTLPixelFormat half = MTLPixelFormatRGBA16Float;
    id<MTLTexture> size[MOST] = {plane(@"light", half, w, h)};
    run(cb, @"lens_light", @[ lit, clean, size[0] ], f, sizeof *f, p, sizeof *p, w, h);
    int last_ = 0, finest = MAX(1, 1 + (int)lround(log2(h / 1350.0))); // a master twice the size glows as wide
    while (last_ + 1 < MOST && MIN(w, h) >> (last_ + 1) >= 6) {
        float white = last_ ? 0 : 8.1f * MAX(f->size.w, 1); // `view_inverse` of white, exposed
        last_++;
        size[last_] = plane([NSString stringWithFormat:@"light%d", last_], half, w >> last_, h >> last_);
        run(cb, @"lens_down", @[ size[last_ - 1], size[last_] ], &white, sizeof white, NULL, 0, w >> last_, h >> last_);
    }
    finest = MIN(finest, last_);
    id<MTLTexture> bloom = size[last_], close = size[MIN(finest + 2, last_)], streak = close;
    for (int k = last_ - 1; k >= finest; k--) {
        id<MTLTexture> sum = plane([NSString stringWithFormat:@"glow%d", k], half, w >> k, h >> k);
        run(cb, @"lens_up", @[ size[k], bloom, sum ], NULL, 0, NULL, 0, w >> k, h >> k);
        bloom = sum;
    }
    if (f->veil.z > 0) for (uint32_t step = 1, k = 0; step <= 16; step *= 2, k ^= 1) {
        id<MTLTexture> next = plane(k ? @"streak1" : @"streak0", half, close.width, close.height);
        run(cb, @"lens_streak", @[ streak, next ], &step, sizeof step, NULL, 0, close.width, close.height);
        streak = next;
    }
    struct Frame g = *f;
    g.rim.w = f->veil.x;             // what is taken from the picture
    g.veil.x /= last_ - finest + 1; // and given back: `bloom` is a sum of that many
    run(cb, @"lens_finish", @[ size[0], bloom, close, streak, shade, sums, out ], &g, sizeof g, p, sizeof *p, w, h);
}

// --- the quick preview ----------------------------------------------------------------------

enum { RASTER_SAMPLES = 4, RASTER_PLANES = 3, RASTER_CALMS = 4 }; // planes: `struct Shown` in `raster.metal`

// What draws the things, or what is behind them.
static id<MTLRenderPipelineState> raster_with(bool things, uint32_t with, NSIndexSet *ids) {
    NSString *key = [NSString stringWithFormat:@"%d %u%@", things, with, set_of(ids)];
    if (rasters[key]) return rasters[key];
    MTLRenderPipelineDescriptor *d = [MTLRenderPipelineDescriptor new];
    NSError *e = nil;
    d.vertexFunction = function_with(things ? @"raster_corner" : @"raster_screen", with, ids, &e);
    d.fragmentFunction = function_with(things ? @"raster_thing" : @"raster_behind", with, ids, &e);
    d.rasterSampleCount = RASTER_SAMPLES;
    for (int k = 0; k < RASTER_PLANES; k++) d.colorAttachments[k].pixelFormat = MTLPixelFormatRGBA16Float;
    d.depthAttachmentPixelFormat = MTLPixelFormatDepth32Float;
    id<MTLRenderPipelineState> p = d.fragmentFunction ? [device newRenderPipelineStateWithDescriptor:d error:&e] : nil;
    if (!p) { if (e) fail([NSString stringWithFormat:@"3D preview: %@", e.localizedDescription]); return nil; }
    return rasters[key] = p;
}

static id<MTLTexture> raster_plane(NSString *name, MTLPixelFormat format, NSUInteger w, NSUInteger h, bool kept) {
    id<MTLTexture> t = scratch[name];
    if (t && t.width == w && t.height == h) return t;
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:w height:h mipmapped:NO];
    d.usage = MTLTextureUsageRenderTarget | (kept ? MTLTextureUsageShaderRead : 0);
    d.storageMode = kept ? MTLStorageModePrivate : MTLStorageModeMemoryless;
    if (!kept) { d.textureType = MTLTextureType2DMultisample; d.sampleCount = RASTER_SAMPLES; }
    return scratch[name] = [device newTextureWithDescriptor:d];
}

// What the preview needs rays for, in a smaller picture: light from around and how much of the lamps' gets
// there, mirrors and glass, which way things face and how far they are, and fog.
static NSArray<id<MTLTexture>> *raster_rays(id<MTLCommandBuffer> cb, id<MTLComputePipelineState> find, id<MTLComputePipelineState> calm, const WorldRef *world, NSArray<id<MTLResource>> *used, NSUInteger w, NSUInteger h) {
    MTLPixelFormat half = MTLPixelFormatRGBA16Float;
    id<MTLTexture> t[2][4], guide = plane(@"ray_guide", half, w, h);
    for (int k = 0; k < 2; k++) for (int i = 0; i < 4; i++) t[k][i] = i == 2 ? guide : plane([NSString stringWithFormat:@"ray%d%d", k, i], half, w, h);
    MTLSize all = MTLSizeMake(w, h, 1), group = MTLSizeMake(8, 8, 1);
    id<MTLComputeCommandEncoder> e = [cb computeCommandEncoder];
    for (id<MTLResource> x in used) [e useResource:x usage:MTLResourceUsageRead];
    [e setBytes:world length:sizeof *world atIndex:0];
    [e setComputePipelineState:find];
    [e setTextures:t[0] withRange:NSMakeRange(0, 4)];
    [e dispatchThreads:all threadsPerThreadgroup:group];
    [e setComputePipelineState:calm];
    for (int k = 0; k < RASTER_CALMS; k++) {
        int step = 1 << k;
        [e memoryBarrierWithScope:MTLBarrierScopeTextures];
        [e setBytes:&step length:sizeof step atIndex:1];
        for (int i = 0, at = 4; i < 4; i++) {
            [e setTexture:t[k & 1][i] atIndex:i];
            if (i != 2) [e setTexture:t[~k & 1][i] atIndex:at++];
        }
        [e dispatchThreads:all threadsPerThreadgroup:group];
    }
    [e endEncoding];
    return [NSArray arrayWithObjects:t[RASTER_CALMS & 1] count:4];
}

// Draws everything the camera sees into `to`, `RASTER_PLANES` pictures: light, what shines by itself, and catchers.
// `placed_` is where each body stands, `sorts` the shot's meshes.
static void rasterize(id<MTLCommandBuffer> cb, id<MTLRenderPipelineState> behind, id<MTLRenderPipelineState> things, NSArray<id<MTLTexture>> *to, const WorldRef *world, NSArray<id<MTLResource>> *used,
                      NSArray<id<MTLTexture>> *rays, id<MTLBuffer> placed_, const struct Item *items, const struct Body *bodies, size_t nb, const uint32_t *which, NSArray<Mesh3 *> *sorts) {
    NSUInteger w = to[0].width, h = to[0].height;
    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor new];
    for (int k = 0; k < RASTER_PLANES; k++) {
        MTLRenderPassColorAttachmentDescriptor *a = pass.colorAttachments[k];
        a.texture = raster_plane([NSString stringWithFormat:@"many%d", k], MTLPixelFormatRGBA16Float, w, h, false);
        a.resolveTexture = to[k];
        a.loadAction = MTLLoadActionClear;
        a.storeAction = MTLStoreActionMultisampleResolve;
    }
    pass.depthAttachment.texture = raster_plane(@"many_deep", MTLPixelFormatDepth32Float, w, h, false);
    pass.depthAttachment.loadAction = MTLLoadActionClear;
    pass.depthAttachment.clearDepth = 0; // as far as it goes
    pass.depthAttachment.storeAction = MTLStoreActionDontCare;
    static id<MTLDepthStencilState> nearer;
    if (!nearer) {
        MTLDepthStencilDescriptor *d = [MTLDepthStencilDescriptor new];
        d.depthCompareFunction = MTLCompareFunctionGreater;
        d.depthWriteEnabled = YES;
        nearer = [device newDepthStencilStateWithDescriptor:d];
    }
    id<MTLRenderCommandEncoder> e = [cb renderCommandEncoderWithDescriptor:pass];
    for (id<MTLResource> x in used) [e useResource:x usage:MTLResourceUsageRead stages:MTLRenderStageVertex | MTLRenderStageFragment];
    [e setVertexBytes:world length:sizeof *world atIndex:0];
    [e setFragmentBytes:world length:sizeof *world atIndex:0];
    [e setVertexBuffer:placed_ offset:0 atIndex:1];
    [e setFragmentBuffer:placed_ offset:0 atIndex:1];
    for (NSUInteger k = 0; k < rays.count; k++) [e setFragmentTexture:rays[k] atIndex:k];
    [e setRenderPipelineState:behind];
    [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [e setRenderPipelineState:things];
    [e setDepthStencilState:nearer];
    for (size_t i = 0, next; i < nb; i = next) { // a thing's bodies follow each other
        uint32_t item = bodies[i].item;
        for (next = i + 1; next < nb && bodies[next].item == item;) next++;
        if (!(items[item].refs.z & SEE_CAMERA)) continue;
        id<MTLBuffer> t = sorts[which[item]]->t;
        [e drawIndexedPrimitives:MTLPrimitiveTypeTriangle indexCount:t.length / 4 indexType:MTLIndexTypeUInt32 indexBuffer:t indexBufferOffset:0 instanceCount:next - i baseVertex:0 baseInstance:i];
    }
    [e endEncoding];
}

// `dials` holds what the films' shaders are given, `keys` rows of `DIALS` for each thing that has one.
// A thing may stand in many places: `bodies` lists them all, thing by thing, and `moves` holds `keys`
// rows-of-12 object-to-world matrices for each. `shapes` is each thing's mesh per key, `lamps` the whole list per key.
void studio_world_render(const uint8_t *name, size_t nn, int64_t frame, const struct Item *items, size_t ni, const struct Body *bodies, size_t nb, const uint32_t *shapes, size_t ns, const float *moves, size_t nm,
                         const float *dials, size_t nd, const struct Lamp *lamps, size_t all, const struct Eye *eyes, size_t ne, const struct Frame *f,
                         float strength, uint32_t *picture, uint32_t *stamp) {
    @autoreleasepool {
        *picture = *stamp = 0;
        if (!wake() || ni == 0) return;
        uint32_t w = (uint32_t)f->size.x, h = (uint32_t)f->size.y, keys = f->count.y;
        size_t nl = all / keys;
        NSString *key = text(name, nn);
        Shot3 *s = shot_of(key, frame, f->place.y, f->place.z);

        // The same world as last time is the same picture.
        NSMutableData *drawn = [NSMutableData dataWithBytes:items length:ni * sizeof *items];
        [drawn appendBytes:bodies length:nb * sizeof *bodies];
        [drawn appendBytes:shapes length:ns * 4];
        [drawn appendBytes:moves length:nm * 4];
        [drawn appendBytes:dials length:nd * 4];
        [drawn appendBytes:lamps length:all * sizeof *lamps];
        [drawn appendBytes:eyes length:ne * sizeof *eyes];
        [drawn appendBytes:f length:sizeof *f];
        [drawn appendBytes:&strength length:sizeof strength];
        const char *whose = getenv("LAUNCH_DENOISER");
        bool raster = f->seed.w & FRAME_RASTER;
        if (raster) strength = 0; // it has no grain to take out
        // Not worth its time on a draft's few samples, and lost in a picture of a few pixels.
        bool trained = !blank && strength > 0 && f->count.z >= 16 && MIN(w, h) >= 16 && !(whose && !strcmp(whose, "own")) && oidn_ready(device, queue);
        if (strength > 0) denoiser = trained ? oidn_name() : @"Cuelight's own denoiser";
        bool moving = false;
        for (size_t i = 0; i < ns && !moving; i++) moving = shapes[i] != shapes[i / keys * keys];
        for (size_t i = 0; i < nb && !moving; i++)
            for (uint32_t k = 1; k < keys && !moving; k++) moving = memcmp(moves + i * keys * 12, moves + (i * keys + k) * 12, 48) != 0;
        for (uint32_t k = 1; k < keys && !moving; k++) moving = memcmp(lamps, lamps + k * nl, nl * sizeof *lamps) != 0;
        for (size_t i = 0; i + DIALS < nd && !moving; i += DIALS) moving = i / DIALS % keys + 1 < keys && memcmp(dials + i, dials + i + DIALS, DIALS * 4) != 0;
        for (uint32_t k = 1; k < keys && !moving; k++) moving = f->place.x && eyes[k].back.w != eyes[0].back.w;
        // Fog that isn't the same everywhere is added up once for each moment, from where the camera is then.
        bool uneven = f->fog.w > 0 && (f->mist.y != 0 || f->mist.w > 0);
        for (uint32_t k = 1; k < keys && !moving; k++) moving = uneven && memcmp(eyes, eyes + k, sizeof *eyes) != 0;
        NSMutableIndexSet *shading = [NSMutableIndexSet new];
        for (size_t i = 0; i < ni; i++) if (items[i].matter.live.x) [shading addIndex:items[i].matter.live.x];
        Print print = shot_print(drawn, ni, nb, ns, nm, nd, all, ne, shading, moving, trained ? oidn_print() : print_of("own", 3));
        bool empty = blank || studio_dry();
        if (s->ready && [s->drawn isEqualToData:drawn]) { s->frame = frame; *picture = s->picture; *stamp = s->stamp; return; }

        id<MTLBuffer> b_glows, b_picks;
        double given = 0;
        size_t glows = glowing(items, bodies, nb, moves, keys, 0, &b_glows, &b_picks, &given);
        // Bounces are aimed at what glows only where it matters: beside strong lamps they are better spent elsewhere.
        uint32_t aim = glows ? (uint32_t)(50 * MIN(MAX(given / MAX(lit_by_lamps(lamps, nl, f), 1e-9) - 0.002, 0) / 0.008, 1)) : 0;
        Around3 *around = f->place.x ? arounds[f->place.x - 1] : nil;
        if (around && !around->picture) arounds[f->place.x - 1] = around = around_painted(f->place.x, queue);
        uint32_t extra = (around ? WITH_AROUND : 0) | (f->fog.w > 0 ? WITH_FOG : 0) | (f->seed.w & FRAME_HDR ? WITH_HDR : 0) | (f->veil.w > 0 ? WITH_OVAL : 0);
        for (size_t i = 0; i < ni; i++) {
            const struct Matter *m = &items[i].matter;
            if (simd_reduce_max(m->deep.xyz) > 0) extra |= WITH_DEEP;
            if (m->deep.w > 0 || m->prism.x > 0) extra |= WITH_RAINBOW;
        }
        for (size_t i = 0; i < nl; i++) if (lamps[i].at.w == LAMP_SPOT) extra |= WITH_SPOT;
        uint32_t with = extra | (glows ? WITH_GLOW : 0) | (aim && !raster ? WITH_AIM : 0) | (shading.count ? WITH_SHADER : 0);
        bool dry = studio_dry();
        id<MTLComputePipelineState> trace = dry || raster ? nil : pipeline_with(@"trace", with, shading);
        id<MTLRenderPipelineState> behind = dry || !raster ? nil : raster_with(false, with, shading), things = behind ? raster_with(true, with, shading) : nil;
        id<MTLComputePipelineState> by_rays = things ? pipeline_with(@"raster_light", with, shading) : nil, calm = by_rays ? pipeline_with(@"raster_calm", with, shading) : nil;
        if (!dry && !trace && !calm) return;
        id<MTLComputePipelineState> look_ahead = nil, puff = nil;
        if (!dry && f->fog.w > 0) {
            look_ahead = pipeline(@"fog_ahead"); puff = pipeline(@"fog_clouds");
            if (!look_ahead || !puff) return;
        }
        [last waitUntilCompleted]; // the sums are shared between frames, and so is this Mac
        oidn_settle();

        // --- shapes: the ones this shot uses, each in one place in the list
        renders++;
        NSMutableArray<Mesh3 *> *sorts = [NSMutableArray new];
        NSMutableArray<Limb3 *> *changing = [NSMutableArray new];
        NSMutableDictionary<NSNumber *, NSNumber *> *sort_of = [NSMutableDictionary new];
        NSMutableData *which_ = [NSMutableData dataWithLength:ni * 4];
        uint32_t *which = which_.mutableBytes; // a changing thing counts from the end of `sorts`
        for (size_t i = 0; i < ni; i++) {
            NSMutableArray<Mesh3 *> *steps = [NSMutableArray new];
            bool changes = false;
            for (uint32_t k = 0; k < keys; k++) {
                Mesh3 *m = meshes[@(shapes[i * keys + k])];
                m->seen = renders;
                [steps addObject:m];
                changes = changes || (m != steps[0] && same_triangles(m, steps[0]));
            }
            for (uint32_t k = 1; k < keys && changes; k++) changes = same_triangles(steps[k], steps[0]);
            if (changes && !empty) { which[i] = ~(uint32_t)changing.count; [changing addObject:limb(changing.count, steps)]; continue; }
            NSNumber *id = @(shapes[i * keys]);
            if (!sort_of[id]) { sort_of[id] = @(sorts.count); [sorts addObject:steps[0]]; }
            which[i] = sort_of[id].unsignedIntValue;
        }
        while (limbs.count > changing.count) [limbs removeLastObject];
        tidy_meshes();
        for (size_t i = 0; i < ni; i++) if ((int32_t)which[i] < 0) which[i] = (uint32_t)sorts.count + ~which[i];

        // --- what it is made of
        id<MTLBuffer> b_items = shared_bytes(items, ni * sizeof *items), b_eyes = shared_bytes(eyes, ne * sizeof *eyes), b_bodies = shared_bytes(bodies, nb * sizeof *bodies);
        struct Item *own = b_items.contents;
        for (size_t i = 0; i < ni; i++) own[i].refs.x = which[i];
        for (size_t i = nb; i-- > 0;) own[bodies[i].item].matter.live.z = (uint32_t)i;
        id<MTLBuffer> b_meshes = [device newBufferWithLength:(sorts.count + changing.count) * sizeof(MeshRef) options:MTLResourceStorageModeShared];
        MeshRef *mr = b_meshes.contents;
        NSMutableArray<id<MTLResource>> *used = [NSMutableArray new];
        NSMutableArray<id<MTLAccelerationStructure>> *parts = [NSMutableArray new];
        for (Mesh3 *m in sorts) {
            if (!empty) [parts addObject:accel_of(m)];
            *mr++ = (MeshRef){m->v.gpuAddress, m->t.gpuAddress, m->slots.gpuAddress};
            if (m->slots) [used addObject:m->slots];
            [used addObjectsFromArray:@[ m->v, m->t ]];
        }
        for (Limb3 *l in changing) {
            Mesh3 *m = l->steps[0];
            [parts addObject:l->accel];
            *mr++ = (MeshRef){l->v.gpuAddress, m->t.gpuAddress, m->slots.gpuAddress};
            if (m->slots) [used addObject:m->slots];
            [used addObjectsFromArray:@[ l->v, m->t ]];
        }
        [used addObjectsFromArray:parts];
        uint32_t most = 0;
        NSMutableSet<NSNumber *> *want = [NSMutableSet new];
        #define WANT(i) do { uint32_t i_ = (i); if (i_) { [want addObject:@(i_)]; most = MAX(most, i_); } } while (0)
        for (size_t i = 0; i < ni; i++) { WANT(items[i].matter.maps.x); WANT(items[i].matter.maps.z); WANT(items[i].matter.maps.w); WANT(items[i].matter.more.x); }
        for (size_t i = 0; i < nl; i++) WANT(lamps[i].more.x);
        id<MTLBuffer> b_pics = [device newBufferWithLength:(most + 1) * 8 options:MTLResourceStorageModeShared];
        for (NSNumber *n in want) {
            id<MTLTexture> t = (__bridge id<MTLTexture>)studio_picture(n.unsignedIntValue);
            if (!t) { fail([NSString stringWithFormat:@"shot \"%@\" uses a picture that isn't finished yet: draw it with world.screen, not Canvas.surface", key]); return; }
            ((MTLResourceID *)b_pics.contents)[n.unsignedIntValue] = t.gpuResourceID;
            [used addObject:t];
        }
        id<MTLBuffer> b_recipes = [device newBufferWithLength:recipes.count * sizeof(RecipeRef) options:MTLResourceStorageModeShared];
        for (NSUInteger k = 1; k < recipes.count; k++) {
            Baked *b = recipes[k];
            ((RecipeRef *)b_recipes.contents)[k] = (RecipeRef){b->color.gpuResourceID, b->slope.gpuResourceID, b->extra.gpuResourceID, b->coat.gpuResourceID};
            [used addObjectsFromArray:@[ b->color, b->slope, b->extra, b->coat ]];
        }
        [used addObjectsFromArray:@[ b_items, b_bodies, b_eyes, b_meshes, b_pics, b_recipes ]];
        if (around) [used addObjectsFromArray:@[ around->picture, around->cells ]];

        if (empty) {
            MTLTextureDescriptor *bd = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA16Float width:1 height:1 mipmapped:NO];
            s->picture = studio_texture(s->picture, (__bridge void *)[device newTextureWithDescriptor:bd]);
            studio_picture_is(s->picture, (uint64_t *)&print);
            s->stamp = ++stamps;
            s->w = f->place.y;
            s->h = f->place.z;
            s->frame = frame;
            s->drawn = drawn;
            s->ready = true;
            *picture = s->picture;
            *stamp = s->stamp;
            return;
        }

        // --- light
        uint32_t tw = raster ? 1 : w, th = raster ? 1 : h; // the preview has nothing to add up or to clean
        id<MTLTexture> sums = plane(@"sums", MTLPixelFormatRGBA32Float, tw, th), part[8];
        for (NSUInteger k = 0; k < 8; k++)
            part[k] = [sums newTextureViewWithPixelFormat:MTLPixelFormatRGBA32Float textureType:MTLTextureType2D levels:NSMakeRange(0, 1) slices:NSMakeRange(k, 1)];
        id<MTLTexture> diff = part[0], spec = part[1], clean = part[2], albedo = part[3], gloss = part[4], normal = part[5], lit_albedo = part[6], lit_gloss = part[7];
        bool catches = f->seed.w & FRAME_CATCHER && !raster;
        id<MTLTexture> catcher = plane(@"catcher", MTLPixelFormatRGBA32Float, catches ? w : 1, catches ? h : 1);

        bool foggy = extra & WITH_FOG && !raster;
        id<MTLTexture> fog = plane(@"fog", MTLPixelFormatRGBA32Float, foggy ? w : 1, foggy ? h : 1);

        id<MTLTexture> ahead = uneven ? volume(@"ahead", MTLPixelFormatR16Float, (w + 7) / 8, (h + 7) / 8, 64) : nil;
        // Six cells to the smallest clump that matters, if there is room.
        NSUInteger fine = MIN(MAX((NSUInteger)ceilf(12 * f->around.z * f->cloud.w), 16), 160);
        id<MTLTexture> clouds = uneven ? volume(@"clouds", MTLPixelFormatR8Unorm, fine, fine, fine) : nil;

        // While the shutter is open a moving scene is drawn at up to 16 moments, one per dispatch,
        // or more when there would be over 32 samples in each: `trace` marks them in 32 bits.
        uint32_t total = raster ? 1 : f->count.z, turns = moving ? MAX(MIN(total, 16), (total + 31) / 32) : MAX((total + f->seed.z - 1) / f->seed.z, 1);
        // Everything is put in place again for each, in the same room, so a build never overlaps with tracing
        // (that slows the tracing down several times).
        id<MTLAccelerationStructure> top = nil;
        id<MTLBuffer> room = nil, where = nil;
        NSArray<id<MTLTexture>> *shown = nil;
        if (raster) shown = @[ raster_plane(@"shown0", MTLPixelFormatRGBA16Float, w, h, true), raster_plane(@"shown1", MTLPixelFormatRGBA16Float, w, h, true), raster_plane(@"shown2", MTLPixelFormatRGBA16Float, w, h, true) ];
        for (uint32_t turn = 0; turn < turns; turn++) {
            // One submission each, so the display and other apps get their time on the GPU.
            id<MTLCommandBuffer> cb = [queue commandBuffer];
            if (moving || turn == 0) {
                float t = moving ? (turn + 0.5f) / turns : 0;
                MTLInstanceAccelerationStructureDescriptor *d = placed(parts, which, items, bodies, nb, moves, keys, t);
                where = d.instanceDescriptorBuffer;
                if (!top) {
                    MTLAccelerationStructureSizes size = [device accelerationStructureSizesWithDescriptor:d];
                    top = [device newAccelerationStructureWithSize:size.accelerationStructureSize];
                    room = [device newBufferWithLength:MAX(size.buildScratchBufferSize, 16) options:MTLResourceStorageModePrivate];
                }
                for (Limb3 *l in changing) shape_at(cb, l, t);
                id<MTLAccelerationStructureCommandEncoder> e = [cb accelerationStructureCommandEncoder];
                for (Limb3 *l in changing) {
                    if (turn == 0) [e buildAccelerationStructure:l->accel descriptor:l->how scratchBuffer:l->room scratchBufferOffset:0];
                    else [e refitAccelerationStructure:l->accel descriptor:l->how destination:nil scratchBuffer:l->room scratchBufferOffset:0];
                }
                [e endEncoding];
                e = [cb accelerationStructureCommandEncoder];
                for (id<MTLAccelerationStructure> m in parts) [e useResource:m usage:MTLResourceUsageRead];
                [e buildAccelerationStructure:top descriptor:d scratchBuffer:room scratchBufferOffset:0];
                [e endEncoding];
            }
            id<MTLBuffer> b_lamps = between(lamps, nl, keys, moving ? (turn + 0.5f) / turns : 0);
            if (glows && moving) glowing(items, bodies, nb, moves, keys, (turn + 0.5f) / turns, &b_glows, &b_picks, NULL);
            for (size_t k = 0; k < glows; k++) { struct Glow *g = (struct Glow *)b_glows.contents + k; g->refs.y = which[g->refs.x]; }
            id<MTLBuffer> now_glows = b_glows, now_picks = b_picks, b_dials = [device newBufferWithLength:MAX(nd / keys, 1) * 4 options:MTLResourceStorageModeShared];
            for (size_t i = 0; i < nd / keys; i++) ((float *)b_dials.contents)[i] = at_time(dials + i / DIALS * keys * DIALS + i % DIALS, DIALS, keys, moving ? (turn + 0.5f) / turns : 0);
            struct Frame g = *f;
            g.pace.z = (uint32_t)glows;
            g.pace.w = aim;
            if (around) g.around.y = f->around.y / around->mean;
            if (moving) g.around.x = at_time((const float *)&eyes[0].back + 3, sizeof *eyes / 4, keys, (turn + 0.5f) / turns);
            g.seed.y = total * turn / turns;
            g.seed.z = total * (turn + 1) / turns - g.seed.y;
            g.ground.w = moving ? (float)turn / turns : 0;
            g.back.w = moving ? 1.0f / turns : 1;
            id<MTLBuffer> b_frame = shared_bytes(&g, sizeof g);
            WorldRef r = {top.gpuResourceID, b_items.gpuAddress, b_bodies.gpuAddress, b_meshes.gpuAddress, b_lamps.gpuAddress, b_eyes.gpuAddress, b_pics.gpuAddress, b_recipes.gpuAddress, b_frame.gpuAddress, now_glows.gpuAddress, now_picks.gpuAddress, b_dials.gpuAddress, around ? around->cells.gpuAddress : 0, around ? around->picture.gpuResourceID : (MTLResourceID){0}, ahead.gpuResourceID, clouds.gpuResourceID};
            id<MTLComputeCommandEncoder> e = [cb computeCommandEncoder];
            [e setBytes:&r length:sizeof r atIndex:0];
            if (uneven) {
                for (id<MTLResource> x in @[ b_frame, b_eyes ]) [e useResource:x usage:MTLResourceUsageRead];
                if (turn == 0 && f->mist.w > 0) {
                    [e setComputePipelineState:puff];
                    [e setTexture:clouds atIndex:0];
                    [e dispatchThreads:MTLSizeMake(fine, fine, fine) threadsPerThreadgroup:MTLSizeMake(8, 8, 8)];
                }
                [e setComputePipelineState:look_ahead];
                [e setTexture:ahead atIndex:0];
                [e dispatchThreads:MTLSizeMake(ahead.width, ahead.height, 1) threadsPerThreadgroup:MTLSizeMake(8, 8, 1)];
                [e memoryBarrierWithScope:MTLBarrierScopeTextures];
                for (id<MTLResource> x in @[ ahead, clouds ]) [e useResource:x usage:MTLResourceUsageRead];
            }
            if (!raster) {
                [e setComputePipelineState:trace];
                [e setTexture:sums atIndex:0];
                [e setTexture:catcher atIndex:1];
                [e setTexture:fog atIndex:2];
                for (id<MTLResource> x in used) [e useResource:x usage:MTLResourceUsageRead];
                for (id<MTLResource> x in @[ top, b_frame, b_lamps, now_glows, now_picks, b_dials ]) [e useResource:x usage:MTLResourceUsageRead];
                [e dispatchThreads:MTLSizeMake(w, h, 1) threadsPerThreadgroup:MTLSizeMake(8, 8, 1)];
            }
            [e endEncoding];
            if (raster) {
                NSMutableArray<id<MTLResource>> *now = [used mutableCopy];
                [now addObjectsFromArray:@[ top, b_frame, b_lamps, now_glows, now_picks, b_dials ]];
                if (uneven) [now addObjectsFromArray:@[ ahead, clouds ]];
                NSArray<id<MTLTexture>> *rays = raster_rays(cb, by_rays, calm, &r, now, (w + 1) / 2, (h + 1) / 2);
                rasterize(cb, behind, things, shown, &r, now, rays, where, items, bodies, nb, which, sorts);
            }
            [cb addCompletedHandler:^(id<MTLCommandBuffer> done) {
                (void)used; (void)b_frame; (void)top; (void)b_lamps; (void)now_glows; (void)now_picks; (void)b_dials;
                atomic_fetch_add(&gpu_seconds, done.GPUEndTime - done.GPUStartTime);
                atomic_fetch_add(&spent_tracing, done.GPUEndTime - done.GPUStartTime);
                if (done.error) fail([NSString stringWithFormat:@"3D: %@", done.error.localizedDescription]);
            }];
            [cb commit];
        }

        // --- picture
        id<MTLCommandBuffer> cb = [queue commandBuffer];
        MTLPixelFormat half = MTLPixelFormatRGBA16Float;
        id<MTLTexture> guide = plane(@"guide", half, tw, th), depth = plane(@"depth", MTLPixelFormatRG32Float, tw, th);
        id<MTLTexture> dp[2] = {plane(@"d0", half, tw, th), plane(@"d1", half, tw, th)}, sp[2] = {plane(@"s0", half, tw, th), plane(@"s1", half, tw, th)};
        id<MTLTexture> cp[2] = {catcher, catcher}, spare = nil;
        Pass p = {1, total, strength, foggy, f->pace.y};
        id<MTLTexture> lit = raster ? shown[0] : plane(@"lit", half, w, h);
        if (!raster) run(cb, @"prepare", @[ diff, spec, lit_albedo, lit_gloss, normal, dp[0], sp[0], guide, depth, gloss, clean, albedo, gloss ], &p, sizeof p, NULL, 0, w, h);
        if (catches) {
            cp[0] = plane(@"c0", half, w, h);
            cp[1] = plane(@"c1", half, w, h);
            spare = plane(@"spare", half, w, h);
            run(cb, @"prepare_catcher", @[ catcher, cp[0] ], &p, sizeof p, NULL, 0, w, h);
        }
        int turn = 0;
        if (strength > 0 && (!trained || catches)) for (uint32_t step = 1; step <= 16; step *= 2, turn ^= 1) {
            p.step = step;
            run(cb, @"atrous", @[ dp[turn], sp[turn], dp[turn ^ 1], sp[turn ^ 1], guide, depth ], &p, sizeof p, NULL, 0, w, h);
            if (catches) run(cb, @"atrous", @[ cp[turn], cp[turn], cp[turn ^ 1], spare, guide, depth ], &p, sizeof p, NULL, 0, w, h);
        }
        if (trained) {
            NSArray<id<MTLBuffer>> *b = oidn_pages(w, h);
            id<MTLTexture> given = plane(@"given", half, w, h), got = plane(@"got", half, w, h), owed = plane(@"owed", half, MAX(w >> 4, 1), MAX(h >> 4, 1));
            run_buffers(cb, @"hand_over", @[ diff, spec, albedo, gloss, lit_albedo, lit_gloss, normal, fog, given ], b, &p, sizeof p, w, h);
            id<MTLCommandBuffer> before = cb;
            [cb commit];
            NSString *wrong = oidn_run(w, h);
            if (wrong) fail(wrong);
            cb = [queue commandBuffer];
            // What it spends between the two is ours to count.
            [cb addCompletedHandler:^(id<MTLCommandBuffer> done) {
                double ready = before.GPUEndTime - before.GPUStartTime, own = MAX(done.GPUStartTime - before.GPUEndTime, 0);
                atomic_fetch_add(&gpu_seconds, ready + own);
                atomic_fetch_add(&spent_before, ready);
                atomic_fetch_add(&spent_denoising, own);
            }];
            run_buffers(cb, @"unpack", @[ got ], @[ b[0] ], NULL, 0, w, h);
            id<MTLBlitCommandEncoder> small = [cb blitCommandEncoder];
            [small generateMipmapsForTexture:given];
            [small generateMipmapsForTexture:got];
            [small endEncoding];
            run(cb, @"owed", @[ given, got, owed ], NULL, 0, NULL, 0, owed.width, owed.height);
            run(cb, @"take_back", @[ got, owed, lit ], NULL, 0, NULL, 0, w, h);
        } else if (!raster) run(cb, @"mend", @[ dp[turn], sp[turn], albedo, gloss, normal, clean, lit_albedo, lit_gloss, lit ], &p, sizeof p, NULL, 0, w, h);
        if (foggy && !trained) {
            id<MTLTexture> clouds[2] = {plane(@"f0", half, w, h), plane(@"f1", half, w, h)}, from = fog;
            if (strength > 0) for (uint32_t step = 1, k = 0; step <= 16; step *= 2, k ^= 1) {
                p.step = step;
                run(cb, @"settle", @[ from, clouds[k] ], &p, sizeof p, NULL, 0, w, h);
                from = clouds[k];
            }
            run(cb, @"add_fog", @[ lit, from ], &p, sizeof p, NULL, 0, w, h);
        }
        MTLTextureDescriptor *od = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:half width:w height:h mipmapped:YES];
        od.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
        od.storageMode = MTLStorageModePrivate;
        id<MTLTexture> out = [device newTextureWithDescriptor:od], plain = raster ? out : plane(@"plain", half, w, h);
        if (raster) { clean = shown[1]; cp[0] = catcher = shown[2]; }
        if (f->rim.w) through_lens(cb, f, &p, lit, clean, cp[turn], catcher, plain);
        else run(cb, @"finish", @[ lit, clean, cp[turn], catcher, plain ], f, sizeof *f, &p, sizeof p, w, h);
        if (!raster) run(cb, @"comb", @[ plain, depth, out ], &p, sizeof p, NULL, 0, w, h);
        id<MTLBlitCommandEncoder> b = [cb blitCommandEncoder];
        [b generateMipmapsForTexture:out];
        [b endEncoding];
        [cb addCompletedHandler:^(id<MTLCommandBuffer> done) {
            atomic_fetch_add(&gpu_seconds, done.GPUEndTime - done.GPUStartTime);
            atomic_fetch_add(&spent_after, done.GPUEndTime - done.GPUStartTime);
            atomic_fetch_add(&traced, 1);
        }];
        [cb commit];
        last = cb;

        s->picture = studio_texture(s->picture, (__bridge void *)out);
        studio_picture_is(s->picture, (uint64_t *)&print);
        s->stamp = ++stamps;
        s->w = f->place.y;
        s->h = f->place.z;
        s->frame = frame;
        s->drawn = drawn;
        s->ready = true;
        *picture = s->picture;
        *stamp = s->stamp;
    }
}

// How shots are drawn from now on: 1 for small, grainy ones, 2 for the rasterized preview, 3 for final ones again.
// Answers 1, 2 or 0 for final; `set` 0 only asks.
uint32_t studio_world_rough(uint32_t set) {
    static uint32_t rough;
    if (set) rough = set % 3;
    return rough;
}

// How many samples a shot gets: as many as it asks for, or LAUNCH_SAMPLES, for judging a picture against a slow, clean one.
uint32_t studio_world_samples(uint32_t asked) {
    const char *all = getenv("LAUNCH_SAMPLES");
    return all && atoi(all) > 0 ? (uint32_t)atoi(all) : asked;
}

// The film's shutter. Below 0 only asks for it.
double studio_world_shutter(double set) {
    static double share = 0.5;
    if (set >= 0) share = set;
    return share;
}

// Checks every shot from now on and draws none of them.
void studio_world_blank(void) { blank = true; }

// What took the grain out of the last shot; empty before the first. Returns the length.
size_t studio_world_denoiser(uint8_t *out, size_t room) {
    const char *s = denoiser.UTF8String;
    size_t n = strlen(s);
    memcpy(out, s, MIN(n, room));
    return n;
}

// Seconds the GPU spent since the last call, and bytes it holds; waits for the work to finish.
void studio_world_cost(double *seconds, double *bytes) {
    [last waitUntilCompleted];
    *seconds = atomic_exchange(&gpu_seconds, 0);
    *bytes = (double)device.currentAllocatedSize; // 0 until something 3D wakes the engine
}

// --- outlines -------------------------------------------------------------------------------

typedef struct { NSMutableData *points, *ends; CGPoint start, at; double tolerance; } Loops;

static void add_point(Loops *l, CGPoint p) {
    float q[2] = {(float)p.x, (float)p.y};
    [l->points appendBytes:q length:8];
    l->at = p;
}
static void shut(Loops *l) {
    uint32_t n = (uint32_t)(l->points.length / 8), before = l->ends.length ? ((uint32_t *)l->ends.mutableBytes)[l->ends.length / 4 - 1] : 0;
    if (n - before >= 3) [l->ends appendBytes:&n length:4];
    else l->points.length = before * 8;
}
static void visit(void *ctx, const CGPathElement *e) {
    Loops *l = ctx;
    CGPoint a = l->at, *q = e->points;
    switch (e->type) {
        case kCGPathElementMoveToPoint: shut(l); add_point(l, q[0]); l->start = q[0]; break;
        case kCGPathElementAddLineToPoint: add_point(l, q[0]); break;
        case kCGPathElementAddQuadCurveToPoint: {
            double bend = hypot(a.x - 2 * q[0].x + q[1].x, a.y - 2 * q[0].y + q[1].y);
            int n = MAX(2, MIN(64, (int)ceil(sqrt(bend / (4 * l->tolerance)))));
            for (int k = 1; k <= n; k++) {
                double t = (double)k / n, u = 1 - t;
                add_point(l, CGPointMake(u * u * a.x + 2 * u * t * q[0].x + t * t * q[1].x, u * u * a.y + 2 * u * t * q[0].y + t * t * q[1].y));
            }
            break;
        }
        case kCGPathElementAddCurveToPoint: {
            double bend = MAX(hypot(a.x - 2 * q[0].x + q[1].x, a.y - 2 * q[0].y + q[1].y), hypot(q[0].x - 2 * q[1].x + q[2].x, q[0].y - 2 * q[1].y + q[2].y));
            int n = MAX(2, MIN(96, (int)ceil(sqrt(0.75 * bend / l->tolerance))));
            for (int k = 1; k <= n; k++) {
                double t = (double)k / n, u = 1 - t, b0 = u * u * u, b1 = 3 * u * u * t, b2 = 3 * u * t * t, b3 = t * t * t;
                add_point(l, CGPointMake(b0 * a.x + b1 * q[0].x + b2 * q[1].x + b3 * q[2].x, b0 * a.y + b1 * q[0].y + b2 * q[1].y + b3 * q[2].y));
            }
            break;
        }
        case kCGPathElementCloseSubpath: shut(l); break;
    }
}

static NSData *kept_points, *kept_ends;

// Merges overlaps, flattens curves, and keeps the loops for `studio_world_loops` to copy out.
static void keep(CGPathRef path, bool even_odd, double tolerance) {
    CGPathRef clean = CGPathCreateCopyByNormalizing(path, even_odd);
    Loops l = {[NSMutableData new], [NSMutableData new], {0, 0}, {0, 0}, tolerance};
    CGPathApply(clean, &l, visit);
    shut(&l);
    CGPathRelease(clean);
    kept_points = l.points;
    kept_ends = l.ends;
}

// Letters as outlines, y up, first baseline at 0. `spec` is `family|weight|italic|tracking`.
void studio_world_letters(const uint8_t *spec, size_t ns, const uint8_t *s, size_t n, float size, float tolerance, uint32_t *points, uint32_t *ends) {
    @autoreleasepool {
        // A scene asks for the same letters on every frame, and finding a font takes most of a millisecond.
        static NSMutableDictionary<NSString *, NSArray<NSData *> *> *known;
        if (!known || known.count > 500) known = [NSMutableDictionary new];
        NSString *key = [NSString stringWithFormat:@"%@|%a|%a|%@", text(spec, ns), size, tolerance, text(s, n)];
        NSArray<NSData *> *hit = known[key];
        if (hit) {
            kept_points = hit[0]; kept_ends = hit[1];
            *points = (uint32_t)(kept_points.length / 4);
            *ends = (uint32_t)(kept_ends.length / 4);
            return;
        }
        NSArray<NSString *> *part = [text(spec, ns) componentsSeparatedByString:@"|"];
        NSString *family = part[0];
        double weight = part[1].doubleValue;
        CTFontRef base = [family isEqual:@"system"] ? CTFontCreateUIFontForLanguage(kCTFontUIFontSystem, size, NULL)
            : [family isEqual:@"mono"] ? CTFontCreateUIFontForLanguage(kCTFontUIFontUserFixedPitch, size, NULL)
            : CTFontCreateWithName((__bridge CFStringRef)family, size, NULL);
        NSString *got = CFBridgingRelease(CTFontCopyFamilyName(base)), *ps = CFBridgingRelease(CTFontCopyPostScriptName(base));
        bool found = [family isEqual:@"system"] || [family isEqual:@"mono"] || ![got caseInsensitiveCompare:family] || ![ps caseInsensitiveCompare:family];
        if (!found)
            fail([NSString stringWithFormat:@"font \"%@\" isn't installed (got \"%@\")", family, got]);
        NSMutableDictionary *attrs = [NSMutableDictionary new];
        bool variable = false;
        for (NSDictionary *axis in (NSArray *)CFBridgingRelease(CTFontCopyVariationAxes(base)))
            if ([axis[(id)kCTFontVariationAxisIdentifierKey] unsignedIntValue] == 'wght') variable = true;
        if (variable) attrs[(id)kCTFontVariationAttribute] = @{@((uint32_t)'wght') : @(weight)};
        static const double ct[] = {-0.8, -0.6, -0.4, 0, 0.23, 0.3, 0.4, 0.56, 0.62};
        NSMutableDictionary *traits = [NSMutableDictionary new];
        if (!variable) traits[(id)kCTFontWeightTrait] = @(ct[MAX(0, MIN(8, (int)lrint(weight / 100) - 1))]);
        if ([part[2] isEqual:@"1"]) traits[(id)kCTFontSymbolicTrait] = @(kCTFontTraitItalic);
        if (traits.count) {
            attrs[(id)kCTFontTraitsAttribute] = traits;
            if (![family isEqual:@"system"] && ![family isEqual:@"mono"]) attrs[(id)kCTFontFamilyNameAttribute] = got;
        }
        CTFontDescriptorRef now = CTFontCopyFontDescriptor(base);
        CTFontDescriptorRef d = attrs[(id)kCTFontFamilyNameAttribute] ? CTFontDescriptorCreateWithAttributes((__bridge CFDictionaryRef)attrs)
                                                                     : CTFontDescriptorCreateCopyWithAttributes(now, (__bridge CFDictionaryRef)attrs);
        CTFontRef font = CTFontCreateWithFontDescriptor(d, size, NULL);
        NSMutableDictionary *as = [@{(id)kCTFontAttributeName : (__bridge id)font} mutableCopy];
        // Zero would switch the font's own kerning off
        if (part[3].doubleValue != 0) as[(id)kCTKernAttributeName] = @(part[3].doubleValue * size);
        NSAttributedString *rich = [[NSAttributedString alloc] initWithString:text(s, n) attributes:as];
        CTLineRef line = CTLineCreateWithAttributedString((__bridge CFAttributedStringRef)rich);
        CGMutablePathRef all = CGPathCreateMutable();
        for (id item in (__bridge NSArray *)CTLineGetGlyphRuns(line)) {
            CTRunRef run = (__bridge CTRunRef)item;
            CTFontRef used = CFDictionaryGetValue(CTRunGetAttributes(run), kCTFontAttributeName);
            for (CFIndex k = 0; k < CTRunGetGlyphCount(run); k++) {
                CGGlyph g; CGPoint at;
                CTRunGetGlyphs(run, CFRangeMake(k, 1), &g);
                CTRunGetPositions(run, CFRangeMake(k, 1), &at);
                CGPathRef p = CTFontCreatePathForGlyph(used, g, NULL);
                if (!p) continue;
                CGAffineTransform m = CGAffineTransformMakeTranslation(at.x, at.y);
                CGPathAddPath(all, &m, p);
                CGPathRelease(p);
            }
        }
        keep(all, false, tolerance);
        CGPathRelease(all);
        CFRelease(line); CFRelease(font); CFRelease(d); CFRelease(now); CFRelease(base);
        if (found) known[key] = @[ kept_points, kept_ends ];
        *points = (uint32_t)(kept_points.length / 4);
        *ends = (uint32_t)(kept_ends.length / 4);
    }
}

// Path data (`M L Q C Z` and their points) as outlines.
void studio_world_trace(const uint8_t *verbs, size_t nv, const float *xy, size_t np, uint32_t even_odd, float tolerance, uint32_t *points, uint32_t *ends) {
    @autoreleasepool {
        CGMutablePathRef m = CGPathCreateMutable();
        size_t at = 0;
        for (size_t k = 0; k < nv; k++) {
            size_t need = verbs[k] == 'C' ? 6 : verbs[k] == 'Q' ? 4 : verbs[k] == 'Z' ? 0 : 2;
            if (at + need > np) break;
            const float *q = xy + at;
            at += need;
            switch (verbs[k]) {
                case 'M': CGPathMoveToPoint(m, NULL, q[0], q[1]); break;
                case 'L': CGPathAddLineToPoint(m, NULL, q[0], q[1]); break;
                case 'Q': CGPathAddQuadCurveToPoint(m, NULL, q[0], q[1], q[2], q[3]); break;
                case 'C': CGPathAddCurveToPoint(m, NULL, q[0], q[1], q[2], q[3], q[4], q[5]); break;
                case 'Z': CGPathCloseSubpath(m); break;
            }
        }
        keep(m, even_odd != 0, tolerance);
        CGPathRelease(m);
        *points = (uint32_t)(kept_points.length / 4);
        *ends = (uint32_t)(kept_ends.length / 4);
    }
}

void studio_world_loops(float *points, size_t np, uint32_t *ends, size_t ne) {
    memcpy(points, kept_points.bytes, MIN(np * 4, kept_points.length));
    memcpy(ends, kept_ends.bytes, MIN(ne * 4, kept_ends.length));
}

// Copies a file (a model) from byte `from` into `out`, as much as fits. Returns how much there is.
size_t studio_world_read(const uint8_t *path, size_t n, uint64_t from, uint8_t *out, size_t room) {
    @autoreleasepool {
        static NSMutableDictionary<NSString *, NSData *> *open;
        if (!open) open = [NSMutableDictionary new];
        NSString *p = text(path, n);
        NSData *d = open[p] ?: (open[p] = [NSData dataWithContentsOfFile:p options:NSDataReadingMappedIfSafe error:nil]);
        if (!d) { fail([NSString stringWithFormat:@"can't read the model %@", p]); return 0; }
        size_t left = d.length > from ? d.length - from : 0;
        memcpy(out, (const uint8_t *)d.bytes + from, MIN(room, left));
        return left;
    }
}

// --- records of simulations -----------------------------------------------------------------

// One file each beside the film, oldest thrown away when they get too many.
static NSString *const records = @".build/soft";
static NSString *record(uint64_t key) { return [NSString stringWithFormat:@"%@/%016llx", records, key]; }
static double asked; // when a record wasn't there and had to be worked out

// Copies a record out, as much as fits, and says how many numbers it has. 0 if there is none.
size_t studio_world_kept(uint64_t key, uint64_t *out, size_t room) {
    @autoreleasepool {
        NSString *p = record(key);
        NSData *d = [NSData dataWithContentsOfFile:p options:NSDataReadingMappedIfSafe error:nil];
        size_t n = d.length / 8;
        if (n) memcpy(out, d.bytes, MIN(room, n) * 8);
        if (n) utimes(p.fileSystemRepresentation, NULL);
        else {
            asked = CFAbsoluteTimeGetCurrent();
            fprintf(stderr, "working out how something soft moves; it is kept for next time\n");
        }
        return n;
    }
}

void studio_world_keep(uint64_t key, const uint64_t *words, size_t n) {
    @autoreleasepool {
        fprintf(stderr, "worked out in %.1f s\n", CFAbsoluteTimeGetCurrent() - asked);
        NSFileManager *files_ = NSFileManager.defaultManager;
        [files_ createDirectoryAtPath:records withIntermediateDirectories:YES attributes:nil error:nil];
        // Without a record the film is still right, only slower to start: a full disk is no reason to stop
        if (![[NSData dataWithBytesNoCopy:(void *)words length:n * 8 freeWhenDone:NO] writeToFile:record(key) options:NSDataWritingAtomic error:nil]) return;
        NSMutableArray<NSURL *> *all = [[files_ contentsOfDirectoryAtURL:[NSURL fileURLWithPath:records] includingPropertiesForKeys:@[ NSURLContentModificationDateKey, NSURLFileSizeKey ] options:0 error:nil] mutableCopy];
        NSDate *(^when)(NSURL *) = ^(NSURL *u) { NSDate *d = nil; [u getResourceValue:&d forKey:NSURLContentModificationDateKey error:nil]; return d ?: NSDate.distantPast; };
        [all sortUsingComparator:^(NSURL *a, NSURL *b) { return [when(b) compare:when(a)]; }];
        uint64_t sum = 0;
        for (NSURL *u in all) {
            NSNumber *size = nil;
            [u getResourceValue:&size forKey:NSURLFileSizeKey error:nil];
            sum += size.unsignedLongLongValue;
            if (sum > 2000000000ull && ![u.lastPathComponent isEqual:record(key).lastPathComponent]) [files_ removeItemAtURL:u error:nil];
        }
    }
}
