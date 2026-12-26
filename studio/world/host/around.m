#import "around.h"
#import <CoreGraphics/CoreGraphics.h>
#import <ImageIO/ImageIO.h>

@implementation Around3 @end

void slots_fill(struct Slot *s, size_t n) {
    double sum = 0;
    for (size_t i = 0; i < n; i++) sum += s[i].share;
    NSMutableData *room = [NSMutableData dataWithLength:n * 4];
    uint32_t *list = room.mutableBytes;
    size_t small = 0, large = n;
    for (size_t i = 0; i < n; i++) {
        s[i].share = sum > 0 ? (float)(s[i].share / sum) : 1.0f / n;
        s[i].keep = s[i].share * n;
        s[i].other = (uint32_t)i;
        if (s[i].keep < 1) list[small++] = (uint32_t)i; else list[--large] = (uint32_t)i;
    }
    while (small > 0 && large < n) {
        uint32_t a = list[--small], b = list[large];
        s[a].other = b;
        s[b].keep -= 1 - s[a].keep;
        if (s[b].keep < 1) { large++; list[small++] = b; }
    }
    while (small > 0) s[list[--small]].keep = 1;
    while (large < n) s[list[large++]].keep = 1;
}

static float bright(const float *p) { return 0.2126f * p[0] + 0.7152f * p[1] + 0.0722f * p[2]; }

static Around3 *finish(float *px, size_t w, size_t h, id<MTLCommandQueue> queue) {
    Around3 *a = [Around3 new];
    a->cells = [queue.device newBufferWithLength:AROUND_W * AROUND_H * sizeof(struct Slot) options:MTLResourceStorageModeShared];
    struct Slot *s = a->cells.contents;
    double light = 0, area = 0;
    NSMutableData *halves = [NSMutableData dataWithLength:w * h * 8];
    __fp16 *q = halves.mutableBytes;
    for (size_t y = 0; y < h; y++) {
        double band = sin(M_PI * (y + 0.5) / h);
        for (size_t x = 0; x < w; x++) {
            float *p = px + (y * w + x) * 4;
            for (int c = 0; c < 3; c++) p[c] = isfinite(p[c]) ? MIN(MAX(p[c], 0), 65000) : 0;
            light += bright(p) * band; area += band;
            for (int c = 0; c < 3; c++) q[(y * w + x) * 4 + c] = p[c];
            q[(y * w + x) * 4 + 3] = 1;
            s[y * AROUND_H / h * AROUND_W + x * AROUND_W / w].share += bright(p) * band;
        }
    }
    Hash print = hash_new();
    hash_add(&print, (size_t[2]){w, h}, 2 * sizeof w);
    hash_add(&print, px, w * h * 16); // the light is worked out from these, finer than the picture
    a->print = hash_end(print);
    a->mean = (float)MAX(light / area, 1e-6);
    // No cell is so dark that it is never looked at: the picture is smoothed between them.
    float least = (float)(light / (AROUND_W * AROUND_H) * 0.05);
    for (size_t k = 0; k < AROUND_W * AROUND_H; k++) s[k].share += least * sinf((float)(M_PI * (k / AROUND_W + 0.5) / AROUND_H));
    slots_fill(s, AROUND_W * AROUND_H);

    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA16Float width:w height:h mipmapped:YES];
    a->picture = [queue.device newTextureWithDescriptor:d];
    [a->picture replaceRegion:MTLRegionMake2D(0, 0, w, h) mipmapLevel:0 withBytes:halves.bytes bytesPerRow:w * 8];
    id<MTLCommandBuffer> cb = [queue commandBuffer];
    id<MTLBlitCommandEncoder> b = [cb blitCommandEncoder];
    [b generateMipmapsForTexture:a->picture];
    [b endEncoding];
    [cb commit];
    return a;
}

Around3 *around_file(NSString *path, id<MTLCommandQueue> queue) {
    CGImageSourceRef src = CGImageSourceCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:path], (__bridge CFDictionaryRef)@{(id)kCGImageSourceShouldAllowFloat: @YES});
    CGImageRef image = src ? CGImageSourceCreateImageAtIndex(src, 0, (__bridge CFDictionaryRef)@{(id)kCGImageSourceShouldAllowFloat: @YES}) : NULL;
    if (src) CFRelease(src);
    if (!image) return nil;
    size_t w = MIN(CGImageGetWidth(image), 4096), h = MAX(CGImageGetHeight(image) * w / CGImageGetWidth(image), 1);
    NSMutableData *px = [NSMutableData dataWithLength:w * h * 16];
    CGColorSpaceRef linear = CGColorSpaceCreateWithName(kCGColorSpaceExtendedLinearSRGB);
    CGContextRef c = CGBitmapContextCreate(px.mutableBytes, w, h, 32, w * 16, linear, (uint32_t)kCGImageAlphaPremultipliedLast | kCGBitmapFloatComponents | kCGBitmapByteOrder32Host);
    if (c) CGContextDrawImage(c, CGRectMake(0, 0, w, h), image);
    CGContextRelease(c);
    CGColorSpaceRelease(linear);
    CGImageRelease(image);
    return finish(px.mutableBytes, w, h, queue);
}

// --- painted ones ---------------------------------------------------------------------------

static float step_(float a, float b, float x) { float t = MIN(MAX((x - a) / (b - a), 0), 1); return t * t * (3 - 2 * t); }

// How much of a soft-edged panel shows in direction `d`. It hangs at heading `a` (0 behind the camera, 90
// to the right) and height `e`, `w` by `h`, all in degrees. (u, v) is where on it, -1 to 1.
static float panel(simd_float3 d, float a, float e, float w, float h, float soft, float *u, float *v) {
    float r = (float)M_PI / 180;
    simd_float3 z = {sinf(a * r) * cosf(e * r), sinf(e * r), cosf(a * r) * cosf(e * r)};
    simd_float3 x = simd_normalize(simd_cross((simd_float3){0, 1, 0}, z)), y = simd_cross(z, x);
    float k = simd_dot(d, z);
    if (k <= 0.01f) return 0;
    *u = simd_dot(d, x) / k / tanf(w * 0.5f * r); *v = simd_dot(d, y) / k / tanf(h * 0.5f * r);
    return step_(1, 1 - soft, fabsf(*u)) * step_(1, 1 - soft, fabsf(*v));
}

static simd_float3 paint(uint32_t which, simd_float3 d) {
    float u = 0, v = 0, up = d.y;
    if (which == AROUND_STUDIO) { // a dark room, a big key on the left, a tall strip behind on the right
        simd_float3 c = simd_mix((simd_float3){0.10f, 0.10f, 0.105f}, (simd_float3){0.16f, 0.16f, 0.165f}, (simd_float3)(step_(-0.2f, 1, up)));
        c += (simd_float3){5.2f, 5.1f, 4.9f} * panel(d, -52, 42, 62, 46, 0.35f, &u, &v);
        c += (simd_float3){4.0f, 4.1f, 4.3f} * panel(d, 118, 22, 15, 66, 0.4f, &u, &v);
        return c + (simd_float3){0.7f, 0.7f, 0.7f} * panel(d, 40, 25, 70, 50, 0.8f, &u, &v);
    }
    if (which == AROUND_WINDOW) { // a pale room by day: tall window on the left, light on the far wall and floor
        simd_float3 wall = {0.50f, 0.47f, 0.42f}, floor_ = {0.24f, 0.17f, 0.11f}, ceiling = {0.62f, 0.60f, 0.56f};
        simd_float3 c = simd_mix(simd_mix(floor_, wall, (simd_float3)(step_(-0.34f, -0.30f, up))), ceiling, (simd_float3)(step_(0.62f, 0.66f, up)));
        c *= 0.75f + 0.5f * step_(-0.9f, 0.9f, simd_dot(d, simd_normalize((simd_float3){1, -0.1f, 0.2f}))); // lit by the window opposite
        float in = panel(d, -78, 14, 58, 62, 0.03f, &u, &v);
        if (in > 0) {
            float bars = step_(0.025f, 0.04f, fabsf(u)) * step_(0.02f, 0.032f, fabsf(v - 0.33f)) * step_(0.02f, 0.032f, fabsf(v + 0.33f));
            simd_float3 sky = simd_mix((simd_float3){7.5f, 8.2f, 9.0f}, (simd_float3){5.0f, 7.0f, 10.0f}, (simd_float3)(step_(-1, 1, v)));
            c = simd_mix(c, simd_mix((simd_float3){0.8f, 0.78f, 0.74f}, sky, (simd_float3)(bars)), (simd_float3)(in));
        }
        return c;
    }
    // Dusk outdoors: warm along the horizon, warmest where the sun went down behind on the right.
    float r = (float)M_PI / 180, side = simd_dot(simd_normalize((simd_float3){d.x, 1e-4f, d.z}), (simd_float3){sinf(130 * r), 0, cosf(130 * r)});
    float near_ = 0.5f + 0.5f * side;
    if (up < 0) return simd_mix((simd_float3){0.30f, 0.24f, 0.20f}, (simd_float3){0.13f, 0.12f, 0.13f}, (simd_float3)(step_(0, 0.35f, -up)));
    simd_float3 low = simd_mix((simd_float3){0.75f, 0.62f, 0.66f}, (simd_float3){3.4f, 1.75f, 0.85f}, (simd_float3)(near_ * near_ * near_));
    simd_float3 c = simd_mix(low, (simd_float3){0.55f, 0.62f, 0.82f}, (simd_float3)(step_(0, 0.30f, up)));
    return simd_mix(c, (simd_float3){0.20f, 0.30f, 0.56f}, (simd_float3)(step_(0.15f, 0.95f, up)));
}

Around3 *around_painted(uint32_t which, id<MTLCommandQueue> queue) {
    const size_t w = 1024, h = 512;
    NSMutableData *px = [NSMutableData dataWithLength:w * h * 16];
    float *p = px.mutableBytes;
    for (size_t y = 0; y < h; y++) for (size_t x = 0; x < w; x++, p += 4) {
        float a = (float)(2 * M_PI * ((x + 0.5) / w - 0.5)), e = (float)(M_PI * (y + 0.5) / h);
        simd_float3 c = paint(which, (simd_float3){sinf(e) * sinf(a), cosf(e), -sinf(e) * cosf(a)});
        p[0] = c.x; p[1] = c.y; p[2] = c.z; p[3] = 1;
    }
    return finish(px.mutableBytes, w, h, queue);
}
