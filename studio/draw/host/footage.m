// Video as pictures. Frames are decoded forward by the media engine and mipmapped, so a tall screen
// recording stays sharp when it is shown small.
#import "host.h"
#import <AVFoundation/AVFoundation.h>

// One decoded frame, and the last film frame it was handed out for.
typedef struct { double from, until; uint32_t id, stamp; uint64_t lent; } Shown;

@interface Clip : NSObject {
    @public
    AVAssetTrack *track;
    AVAsset *asset;
    AVAssetReader *reader;
    AVAssetReaderTrackOutput *output;
    CMSampleBufferRef ahead; // decoded, not due yet
    Shown *kept;
    int count, newest;
    uint32_t shown;
    double end;
    size_t w, h;    // as it is meant to be seen
    struct { simd_float2 x, y, o; } back;
    bool turned;
}
@end
@implementation Clip
- (void)dealloc { if (ahead) CFRelease(ahead); free(kept); }
@end

static NSMutableDictionary<NSString *, Clip *> *clips;
static CVMetalTextureCacheRef cache;

static double starts(CMSampleBufferRef s) { return CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(s)); }

// Phones store video lying on its side with a note on how to turn it. Works out the shown size and
// where each shown pixel is stored.
static void orient(Clip *c) {
    CGSize s = c->track.naturalSize;
    CGAffineTransform t = c->track.preferredTransform;
    CGRect r = CGRectApplyAffineTransform(CGRectMake(0, 0, s.width, s.height), t);
    CGAffineTransform back = CGAffineTransformInvert(CGAffineTransformConcat(t, CGAffineTransformMakeTranslation(-r.origin.x, -r.origin.y)));
    c->turned = !(t.a == 1 && t.b == 0 && t.c == 0 && t.d == 1);
    c->w = (size_t)llround(r.size.width);
    c->h = (size_t)llround(r.size.height);
    c->back.x = simd_make_float2(back.a, back.b);
    c->back.y = simd_make_float2(back.c, back.d);
    c->back.o = simd_make_float2(back.tx, back.ty);
}

// Somewhere to put a frame. One the film is about to draw stays as it is, however many it needs at once.
static Shown *room(Clip *c, uint64_t epoch) {
    for (int n = 1; n <= c->count; n++) {
        int k = (c->newest + n) % c->count;
        if (c->kept[k].lent != epoch) { c->newest = k; return &c->kept[k]; }
    }
    int before = c->count;
    c->count = before ? before * 2 : 6;
    c->kept = realloc(c->kept, (size_t)c->count * sizeof *c->kept);
    for (int k = before; k < c->count; k++) c->kept[k] = (Shown){INFINITY, -INFINITY, 0, 0, 0};
    c->newest = before;
    return &c->kept[before];
}

static bool seek(Clip *c, double t) {
    if (c->ahead) { CFRelease(c->ahead); c->ahead = NULL; }
    c->reader = [AVAssetReader assetReaderWithAsset:c->asset error:nil];
    c->output = [AVAssetReaderTrackOutput assetReaderTrackOutputWithTrack:c->track outputSettings:@{
        (id)kCVPixelBufferPixelFormatTypeKey : @(kCVPixelFormatType_32BGRA), (id)kCVPixelBufferMetalCompatibilityKey : @YES}];
    c->output.alwaysCopiesSampleData = NO;
    [c->reader addOutput:c->output];
    // Start a little early so the frame already showing at `t` is included.
    c->reader.timeRange = CMTimeRangeMake(CMTimeMakeWithSeconds(MAX(0, t - 0.25), 60000), kCMTimePositiveInfinity);
    if (![c->reader startReading]) return false;
    c->ahead = [c->output copyNextSampleBuffer];
    return c->ahead != NULL;
}

static void upload(Clip *c, CMSampleBufferRef s, double until) {
    CVPixelBufferRef px = CMSampleBufferGetImageBuffer(s);
    if (!px) return;
    Studio *studio = Studio.shared;
    if (!cache) CVMetalTextureCacheCreate(NULL, NULL, studio.device, NULL, &cache);
    size_t w = CVPixelBufferGetWidth(px), h = CVPixelBufferGetHeight(px);
    if (!c->turned) { c->w = w; c->h = h; }
    CVMetalTextureRef view = NULL;
    CVMetalTextureCacheCreateTextureFromImage(NULL, cache, px, NULL, MTLPixelFormatBGRA8Unorm, w, h, 0, &view);
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:c->w height:c->h mipmapped:YES];
    d.storageMode = MTLStorageModePrivate;
    d.usage = MTLTextureUsageShaderRead | (c->turned ? MTLTextureUsageShaderWrite : 0);
    id<MTLTexture> t = [studio.device newTextureWithDescriptor:d];
    id<MTLCommandBuffer> cb = [studio.queue commandBuffer];
    if (c->turned) {
        id<MTLComputeCommandEncoder> e = [cb computeCommandEncoder];
        [e setTexture:CVMetalTextureGetTexture(view) atIndex:0];
        [e setTexture:t atIndex:1];
        [e setBytes:&c->back length:sizeof c->back atIndex:0];
        [studio kernel:@"upright" on:e grid:MTLSizeMake(c->w, c->h, 1)];
        [e endEncoding];
    }
    id<MTLBlitCommandEncoder> b = [cb blitCommandEncoder];
    if (!c->turned)
        [b copyFromTexture:CVMetalTextureGetTexture(view) sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0) sourceSize:MTLSizeMake(w, h, 1)
                 toTexture:t destinationSlice:0 destinationLevel:0 destinationOrigin:MTLOriginMake(0, 0, 0)];
    if (t.mipmapLevelCount > 1) [b generateMipmapsForTexture:t];
    [b endEncoding];
    // What was decoded, not which file it came from: that may be another one next time.
    Hash print = hash_new();
    hash_add(&print, (size_t[2]){w, h}, 2 * sizeof w);
    hash_add(&print, &c->back, sizeof c->back);
    CVPixelBufferLockBaseAddress(px, kCVPixelBufferLock_ReadOnly);
    for (size_t y = 0; y < h; y++) hash_add(&print, (uint8_t *)CVPixelBufferGetBaseAddress(px) + y * CVPixelBufferGetBytesPerRow(px), w * 4);
    CVPixelBufferUnlockBaseAddress(px, kCVPixelBufferLock_ReadOnly);
    CVPixelBufferRetain(px);
    [cb addCompletedHandler:^(id<MTLCommandBuffer> done) { (void)done; CFRelease(view); CVPixelBufferRelease(px); }];
    [cb commit];
    Shown *k = room(c, studio.epoch);
    if (k->id) [studio replace:k->id with:t];
    else k->id = [studio addTexture:t];
    [studio picture:k->id is:hash_end(print)];
    k->from = starts(s);
    k->until = until;
    k->stamp = ++c->shown;
}

static uint32_t hand(Clip *c, int k, uint32_t *w, uint32_t *h, uint32_t *stamp) {
    c->kept[k].lent = Studio.shared.epoch;
    *w = (uint32_t)c->w;
    *h = (uint32_t)c->h;
    *stamp = c->kept[k].stamp;
    return c->kept[k].id;
}

uint32_t studio_footage(const uint8_t *path, size_t n, double t, uint32_t *w, uint32_t *h, uint32_t *stamp) {
    @autoreleasepool {
        NSString *p = [[NSString alloc] initWithBytes:path length:n encoding:NSUTF8StringEncoding] ?: @"";
        *w = *h = 1;
        if (!clips) clips = [NSMutableDictionary new];
        Clip *c = clips[p];
        if (!c) {
            c = clips[p] = [Clip new];
            c->asset = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:p] options:@{AVURLAssetPreferPreciseDurationAndTimingKey : @YES}];
            #pragma clang diagnostic push
            #pragma clang diagnostic ignored "-Wdeprecated-declarations"
            c->track = [c->asset tracksWithMediaType:AVMediaTypeVideo].firstObject; // local file: nothing to wait for
            #pragma clang diagnostic pop
            c->end = CMTimeGetSeconds(CMTimeRangeGetEnd(c->track.timeRange));
            c->newest = -1;
            if (c->track) orient(c);
        }
        if (!c->track) { [Studio.shared fail:[NSString stringWithFormat:@"can't read the video %@", p]]; return 0; }
        // Before the start and past the end, the first and last frames hold.
        t = MAX(0, MIN(t, c->end - 1e-4));
        for (int pass = 0; pass < 2; pass++) {
            for (int k = 0; k < c->count; k++)
                if (t >= c->kept[k].from - 1e-6 && t < c->kept[k].until - 1e-6) return hand(c, k, w, h, stamp);
            if (!c->ahead || starts(c->ahead) > t + 1e-6 || starts(c->ahead) < t - 2) if (!seek(c, t)) break;
            while (c->ahead) {
                CMSampleBufferRef next = [c->output copyNextSampleBuffer];
                double until = next ? starts(next) : INFINITY;
                bool due = until > t + 1e-6;
                if (due) upload(c, c->ahead, until);
                CFRelease(c->ahead);
                c->ahead = next;
                if (due) break;
            }
        }
        // A file whose first frame starts late: show that frame.
        if (c->newest >= 0) return hand(c, c->newest, w, h, stamp);
        [Studio.shared fail:[NSString stringWithFormat:@"can't decode %@ at %.2f s", p, t]];
        return 0;
    }
}

void studio_footage_reset(void) {
    clips = nil;
    if (cache) CFRelease(cache);
    cache = NULL;
}
