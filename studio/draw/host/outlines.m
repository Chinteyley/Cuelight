// Turns any CGPath (a glyph, an SVG path, a stroked line) into line segments sorted into
// horizontal bands, which the shader integrates exactly. No atlas, so type stays sharp at any zoom.
#import "host.h"

typedef struct { Seg *items; size_t count, cap; simd_float2 start, at; float tolerance; } Flat;

static void flat_line(Flat *f, simd_float2 to) {
    if (f->at.y != to.y || f->at.x != to.x) {
        if (f->count == f->cap) {
            f->cap = f->cap ? f->cap * 2 : 128;
            f->items = realloc(f->items, f->cap * sizeof(Seg));
        }
        f->items[f->count++] = (Seg){f->at, to};
    }
    f->at = to;
}

static simd_float2 vec(CGPoint p) { return simd_make_float2((float)p.x, (float)p.y); }

static void flat_visit(void *ctx, const CGPathElement *e) {
    Flat *f = ctx;
    switch (e->type) {
        case kCGPathElementMoveToPoint:
            flat_line(f, f->start);
            f->start = f->at = vec(e->points[0]);
            break;
        case kCGPathElementAddLineToPoint: flat_line(f, vec(e->points[0])); break;
        case kCGPathElementAddQuadCurveToPoint: {
            simd_float2 a = f->at, b = vec(e->points[0]), c = vec(e->points[1]);
            float bend = simd_length(a - 2 * b + c);
            int n = MAX(1, MIN(64, (int)ceilf(sqrtf(bend / (4 * f->tolerance)))));
            for (int k = 1; k <= n; k++) {
                float t = (float)k / n, u = 1 - t;
                flat_line(f, k == n ? c : u * u * a + 2 * u * t * b + t * t * c);
            }
            break;
        }
        case kCGPathElementAddCurveToPoint: {
            simd_float2 a = f->at, b = vec(e->points[0]), c = vec(e->points[1]), d = vec(e->points[2]);
            float bend = MAX(simd_length(a - 2 * b + c), simd_length(b - 2 * c + d));
            int n = MAX(1, MIN(96, (int)ceilf(sqrtf(0.75f * bend / f->tolerance))));
            for (int k = 1; k <= n; k++) {
                float t = (float)k / n, u = 1 - t;
                flat_line(f, k == n ? d : u * u * u * a + 3 * u * u * t * b + 3 * u * t * t * c + t * t * t * d);
            }
            break;
        }
        case kCGPathElementCloseSubpath: flat_line(f, f->start); break;
    }
}

@implementation Outlines {
    id<MTLDevice> _device;
    NSUInteger _shapeCount, _bandCount, _segCount;
    // Per shape: the last frame that named it, its segments, and whether its place is taken.
    NSMutableData *_marks;
    NSMutableIndexSet *_gone;
    NSUInteger _limit;
}

typedef struct { uint64_t used; uint32_t segs, live; Print print; } Mark;
- (Mark *)mark:(uint32_t)index { return (Mark *)_marks.mutableBytes + index; }
- (void)keep:(uint32_t)index { if (index < _shapeCount) [self mark:index]->used = Studio.shared.epoch; }
- (bool)has:(uint32_t)index { return index < _shapeCount && [self mark:index]->live; }
- (Print)print:(uint32_t)index { return [self has:index] ? [self mark:index]->print : (Print){0, 0}; }

- (instancetype)initWithDevice:(id<MTLDevice>)device {
    self = [super init];
    _device = device;
    _shapes = [device newBufferWithLength:4096 * sizeof(struct Shape) options:MTLResourceStorageModeShared];
    _bands = [device newBufferWithLength:1 << 20 options:MTLResourceStorageModeShared];
    _segs = [device newBufferWithLength:4 << 20 options:MTLResourceStorageModeShared];
    _marks = [NSMutableData new];
    _gone = [NSMutableIndexSet new];
    _limit = 1 << 20; // segments: 16 MB
    return self;
}

// A grown buffer replaces the old one; frames already submitted keep the old one alive.
- (id<MTLBuffer>)grow:(id<MTLBuffer>)buffer used:(NSUInteger)used need:(NSUInteger)need {
    if (need <= buffer.length) return buffer;
    id<MTLBuffer> next = [_device newBufferWithLength:MAX(need, buffer.length * 2) options:MTLResourceStorageModeShared];
    memcpy(next.contents, buffer.contents, used);
    return next;
}

- (struct Shape)shape:(uint32_t)index { return ((struct Shape *)_shapes.contents)[index]; }

- (bool)sweepBefore:(uint64_t)epoch {
    if (_segCount < _limit) return false;
    // Frames already submitted hold the old buffers, so the living move into new ones.
    id<MTLBuffer> shapes = [_device newBufferWithLength:_shapes.length options:MTLResourceStorageModeShared];
    id<MTLBuffer> bands = [_device newBufferWithLength:_bands.length options:MTLResourceStorageModeShared];
    id<MTLBuffer> segs = [_device newBufferWithLength:_segs.length options:MTLResourceStorageModeShared];
    NSUInteger band = 0, seg = 0;
    for (uint32_t k = 0; k < _shapeCount; k++) {
        Mark *m = [self mark:k];
        if (!m->live) continue;
        if (k && m->used < epoch) { *m = (Mark){0}; [_gone addIndex:k]; continue; }
        struct Shape s = [self shape:k];
        simd_uint2 *from = (simd_uint2 *)_bands.contents + s.meta.x, *to = (simd_uint2 *)bands.contents + band;
        if (s.meta.y) {
            uint32_t first = from[0].x;
            memcpy((Seg *)segs.contents + seg, (Seg *)_segs.contents + first, m->segs * sizeof(Seg));
            for (uint32_t b = 0; b < s.meta.y; b++) to[b] = simd_make_uint2((uint32_t)seg + from[b].x - first, from[b].y);
        }
        s.meta.x = (uint32_t)band;
        band += s.meta.y;
        seg += m->segs;
        ((struct Shape *)shapes.contents)[k] = s;
    }
    _shapes = shapes; _bands = bands; _segs = segs;
    _bandCount = band; _segCount = seg;
    _limit = MAX(1 << 20, 2 * seg);
    return true;
}

- (uint32_t)add:(CGPathRef)path tolerance:(float)tolerance {
    Flat f = {.tolerance = MAX(tolerance, 1e-6f)};
    CGPathApply(path, &f, flat_visit);
    flat_line(&f, f.start);

    simd_float2 lo = {INFINITY, INFINITY}, hi = {-INFINITY, -INFINITY};
    for (size_t k = 0; k < f.count; k++) {
        lo = simd_min(lo, simd_min(f.items[k].a, f.items[k].b));
        hi = simd_max(hi, simd_max(f.items[k].a, f.items[k].b));
    }
    struct Shape s = {0};
    float height = hi.y - lo.y;
    uint32_t nbands = 0, segs = 0;
    if (f.count && height > 0) {
        nbands = (uint32_t)MAX(1, MIN(256, (int)(f.count / 3)));
        float bh = height / nbands;
        uint32_t *count = calloc(nbands + 1, sizeof(uint32_t));
        size_t total = 0;
        for (int pass = 0; pass < 2; pass++) {
            if (pass == 1) {
                _bands = [self grow:_bands used:_bandCount * 8 need:(_bandCount + nbands) * 8];
                _segs = [self grow:_segs used:_segCount * sizeof(Seg) need:(_segCount + total) * sizeof(Seg)];
                simd_uint2 *b = (simd_uint2 *)_bands.contents + _bandCount;
                uint32_t at = (uint32_t)_segCount;
                for (uint32_t k = 0; k < nbands; k++) {
                    b[k] = simd_make_uint2(at, count[k]);
                    at += count[k];
                    count[k] = 0;
                }
            }
            for (size_t k = 0; k < f.count; k++) {
                float ya = MIN(f.items[k].a.y, f.items[k].b.y), yb = MAX(f.items[k].a.y, f.items[k].b.y);
                if (ya == yb) continue;
                int b0 = MAX(0, MIN((int)nbands - 1, (int)floorf((ya - lo.y) / bh - 1e-3f)));
                int b1 = MAX(0, MIN((int)nbands - 1, (int)floorf((yb - lo.y) / bh + 1e-3f)));
                for (int b = b0; b <= b1; b++) {
                    if (pass == 1) {
                        uint32_t first = ((simd_uint2 *)_bands.contents)[_bandCount + b].x;
                        ((Seg *)_segs.contents)[first + count[b]] = f.items[k];
                    } else total++;
                    count[b]++;
                }
            }
        }
        free(count);
        s.meta = simd_make_uint4((uint32_t)_bandCount, nbands, 0, 0);
        s.bounds = simd_make_float4(lo.x, lo.y, hi.x, hi.y);
        _bandCount += nbands;
        _segCount += total;
        segs = (uint32_t)total;
    }
    Print print = print_of(f.items, f.count * sizeof(Seg));
    free(f.items);
    uint32_t id = (uint32_t)_shapeCount;
    if (_gone.count) {
        id = (uint32_t)_gone.firstIndex;
        [_gone removeIndex:id];
    } else {
        _shapes = [self grow:_shapes used:_shapeCount * sizeof(struct Shape) need:(_shapeCount + 1) * sizeof(struct Shape)];
        _shapeCount++;
        _marks.length = _shapeCount * sizeof(Mark);
    }
    ((struct Shape *)_shapes.contents)[id] = s;
    *[self mark:id] = (Mark){Studio.shared.epoch, segs, 1, print};
    return id;
}
@end
