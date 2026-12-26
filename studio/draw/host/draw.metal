// Every 2D pixel comes through here. Colours stay sRGB-encoded while compositing, so opacity,
// gradients and text weight match what a browser draws. Light is only averaged in linear space
// (motion blur, `accumulate`), where averaging is physically right.
using namespace metal;

struct Tex { texture2d<float> t [[id(0)]]; };
struct Seg { float2 a, b; };

struct VOut {
    float4 pos [[position]];
    float2 p;
    uint id [[flat]];
};

static float srgb_to_linear(float c) { return c <= 0.04045 ? c / 12.92 : pow((c + 0.055) / 1.055, 2.4); }
static float linear_to_srgb(float c) { return c <= 0.0031308 ? c * 12.92 : 1.055 * pow(c, 1.0 / 2.4) - 0.055; }
static float3 to_linear(float3 c) { return float3(srgb_to_linear(c.r), srgb_to_linear(c.g), srgb_to_linear(c.b)); }
static float3 to_srgb(float3 c) { return float3(linear_to_srgb(c.r), linear_to_srgb(c.g), linear_to_srgb(c.b)); }

// A colour ends at white, unless the film is for an HDR screen and its 3D light goes on past it.
#ifdef HDR
static float3 lit(float3 c) { return max(c, 0.0); }
#else
static float3 lit(float3 c) { return saturate(c); }
#endif

#include "prelude.metal"

static float3 project(constant Inst &i, float2 p) {
    float3 q = float3(p, 1);
    return float3(dot(i.m0.xyz, q), dot(i.m1.xyz, q), dot(i.m2.xyz, q));
}

vertex VOut draw_vs(uint vid [[vertex_id]], uint iid [[instance_id]], constant Inst *insts [[buffer(0)]],
                    constant Globals &g [[buffer(1)]], const device Shape *shapes [[buffer(2)]]) {
    constant Inst &i = insts[iid];
    uint kind = i.refs.x & 255;
    float4 r = i.rect;
    if (kind == KIND_SHAPE) {
        float4 b = shapes[i.refs.z].bounds;
        r = float4(i.radii.xy + b.xy * i.radii.z, (b.zw - b.xy) * i.radii.z);
        if (r.z < 0) { r.x += r.z; r.z = -r.z; }
        if (r.w < 0) { r.y += r.w; r.w = -r.w; }
    }
    // Room for one pixel of antialiasing, measured where the quad is, plus the blur's reach.
    float2 c = r.xy + r.zw * 0.5;
    float3 o = project(i, c), dx = project(i, c + float2(1, 0)), dy = project(i, c + float2(0, 1));
    float2 q = o.xy / o.z;
    float sx = length(dx.xy / dx.z - q), sy = length(dy.xy / dy.z - q);
    float grow = 1.5 / max(min(sx, sy), 1e-4);
    grow = min(grow, max(r.z, r.w) + 1e4) + (kind == KIND_SHADOW || kind == KIND_SHAPE ? i.m1.w * 3 : 0);
    float2 uv = float2(vid & 1, vid >> 1);
    float2 p = r.xy - grow + uv * (r.zw + 2 * grow);
    float3 h = project(i, p);
    VOut v;
    v.pos = float4(h.x / g.size.x * 2 - h.z, h.z - h.y / g.size.y * 2, 0, h.z);
    v.p = p;
    v.id = iid;
    return v;
}

// --- coverage -------------------------------------------------------------------------------

static float corner(float2 q, float r, bool smooth) {
    if (!smooth) return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
    // Continuous corner: a superellipse that starts turning earlier than a circular arc.
    float2 m = max(q, 0.0);
    float n = 2.8;
    float l = max(m.x, m.y);
    float s = l > 0 ? l * pow(pow(m.x / l, n) + pow(m.y / l, n), 1 / n) : 0;
    return s + min(max(q.x, q.y), 0.0) - r;
}

static float rrect(float2 p, float4 rect, float4 radii, uint flags) {
    float2 hs = rect.zw * 0.5;
    float2 q = p - rect.xy - hs;
    if (flags & FLAG_ELLIPSE) {
        float2 n = q / hs;
        float k = length(n), kk = length(n / hs);
        return kk > 0 ? k * (k - 1) / kk : -min(hs.x, hs.y);
    }
    float r = q.x < 0 ? (q.y < 0 ? radii.x : radii.w) : (q.y < 0 ? radii.y : radii.z);
    bool smooth = flags & FLAG_SMOOTH;
    r = min(smooth ? r * 1.28 : r, min(hs.x, hs.y));
    return corner(abs(q) - hs + r, r, smooth);
}

static float edge(float d) {
    float w = length(float2(dfdx(d), dfdy(d)));
    return saturate(0.5 - d / max(w, 1e-6));
}

// Exact share of the pixel's box that a square-cornered rectangle covers, so hairlines stay even.
static float box(float2 p, float4 r, float2 foot) {
    float2 lo = max(p - foot * 0.5, r.xy), hi = min(p + foot * 0.5, r.xy + r.zw);
    float2 o = saturate((hi - lo) / foot);
    return o.x * o.y;
}

static float2 footprint(float2 p) {
    float2 x = dfdx(p), y = dfdy(p);
    return max(float2(length(float2(x.x, y.x)), length(float2(x.y, y.y))), 1e-7);
}

static float ramp_area(float t) { return t <= 0 ? 0 : t >= 1 ? t - 0.5 : t * t * 0.5; }

// Exact area of the pixel's box inside an outline (non-zero winding). Every edge adds the signed
// area to its right, one horizontal band at a time.
static float outline(const device Shape &s, const device uint2 *bands, const device Seg *segs, float2 p, float2 foot) {
    float y0 = p.y - foot.y * 0.5, y1 = p.y + foot.y * 0.5, right = p.x + foot.x * 0.5;
    if (y1 <= s.bounds.y || y0 >= s.bounds.w || right <= s.bounds.x) return 0;
    int n = int(s.meta.y);
    float bh = (s.bounds.w - s.bounds.y) / float(n);
    int b0 = clamp(int(floor((y0 - s.bounds.y) / bh)), 0, n - 1), b1 = clamp(int(floor((y1 - s.bounds.y) / bh)), 0, n - 1);
    float area = 0;
    for (int b = b0; b <= b1; b++) {
        float lo = b == 0 ? y0 : max(y0, s.bounds.y + float(b) * bh);
        float hi = b == n - 1 ? y1 : min(y1, s.bounds.y + float(b + 1) * bh);
        uint2 run = bands[s.meta.x + uint(b)];
        for (uint k = run.x; k < run.x + run.y; k++) {
            Seg e = segs[k];
            float ya = clamp(e.a.y, lo, hi), yb = clamp(e.b.y, lo, hi);
            float dy = yb - ya;
            if (dy == 0) continue;
            float slope = (e.b.x - e.a.x) / (e.b.y - e.a.y);
            float u = (right - (e.a.x + (ya - e.a.y) * slope)) / foot.x;
            float v = (right - (e.a.x + (yb - e.a.y) * slope)) / foot.x;
            float avg = abs(v - u) < 1e-4 ? saturate((u + v) * 0.5) : (ramp_area(v) - ramp_area(u)) / (v - u);
            area += dy * avg;
        }
    }
    return min(abs(area) / foot.y, 1.0);
}

static float2 erf2(float2 x) {
    float2 s = sign(x), a = abs(x);
    x = 1 + (0.278393 + (0.230389 + 0.078108 * (a * a)) * a) * a;
    x *= x;
    return s - s / (x * x);
}

// Gaussian blur of an outline: every edge adds the blurred area to its right, exact for upright
// edges; a leaning one is taken in pieces shorter than the blur.
static float soft_outline(const device Shape &s, const device uint2 *bands, const device Seg *segs, float2 p, float2 sigma) {
    if (any(p + 3 * sigma <= s.bounds.xy) || any(p - 3 * sigma >= s.bounds.zw)) return 0;
    int n = int(s.meta.y);
    float bh = (s.bounds.w - s.bounds.y) / float(n);
    int b0 = clamp(int(floor((p.y - 3 * sigma.y - s.bounds.y) / bh)), 0, n - 1), b1 = clamp(int(floor((p.y + 3 * sigma.y - s.bounds.y) / bh)), 0, n - 1);
    float2 k = 0.70710678 / sigma;
    float area = 0;
    for (int b = b0; b <= b1; b++) {
        float lo = b == 0 ? -INFINITY : s.bounds.y + float(b) * bh, hi = b == n - 1 ? INFINITY : s.bounds.y + float(b + 1) * bh;
        uint2 run = bands[s.meta.x + uint(b)];
        for (uint j = run.x; j < run.x + run.y; j++) {
            Seg e = segs[j];
            float ya = clamp(e.a.y, lo, hi), yb = clamp(e.b.y, lo, hi);
            if (ya == yb) continue;
            float slope = (e.b.x - e.a.x) / (e.b.y - e.a.y);
            int cuts = clamp(int(ceil(2 * min(abs(yb - ya) / sigma.y, abs((yb - ya) * slope) / sigma.x))), 1, 16);
            float step = (yb - ya) / float(cuts);
            for (int c = 0; c < cuts; c++) {
                float y0 = ya + step * float(c), y1 = y0 + step;
                float x = e.a.x + ((y0 + y1) * 0.5 - e.a.y) * slope;
                float2 w = erf2((float2(y0, y1) - p.y) * k.y);
                area += (w.y - w.x) * (1 + erf2(float2(p.x - x) * k.x).x);
            }
        }
    }
    return min(abs(area) * 0.25, 1.0);
}

// Gaussian blur of a rounded rectangle: exact across x, integrated down y.
static float blurred(float2 p, float4 rect, float4 radii, float sigma) {
    float2 hs = rect.zw * 0.5, q = p - rect.xy - hs;
    float r = min(q.x < 0 ? (q.y < 0 ? radii.x : radii.w) : (q.y < 0 ? radii.y : radii.z), min(hs.x, hs.y));
    float lo = max(q.y - 3 * sigma, -hs.y), hi = min(q.y + 3 * sigma, hs.y);
    if (hi <= lo) return 0;
    const int N = 12;
    float step = (hi - lo) / N, sum = 0;
    for (int k = 0; k < N; k++) {
        float y = lo + (k + 0.5) * step;
        float d = min(hs.y - r - abs(y), 0.0);
        float w = hs.x - r + sqrt(max(r * r - d * d, 0.0));
        float2 e = 0.5 + 0.5 * erf2((q.x + float2(-w, w)) * (0.70710678 / sigma));
        float g = (y - q.y) / sigma;
        sum += (e.y - e.x) * exp(-0.5 * g * g) * step;
    }
    return saturate(sum * 0.39894228 / sigma);
}

// --- paint ----------------------------------------------------------------------------------

static float4 stops(constant Paint &g, float t) {
    int n = int(g.meta.y);
    float prev = g.pos[0][0];
    if (t <= prev) return g.col[0];
    for (int k = 1; k < n; k++) {
        float at = g.pos[k >> 2][k & 3];
        if (t <= at) {
            float u = at > prev ? (t - prev) / (at - prev) : 1;
            float4 a = g.col[k - 1], b = g.col[k];
            float al = mix(a.a, b.a, u);
            // Mix premultiplied so a fade to transparent never passes through grey.
            return al > 0 ? float4(mix(a.rgb * a.a, b.rgb * b.a, u) / al, al) : 0;
        }
        prev = at;
    }
    return g.col[n - 1];
}

// Straight-alpha colour of a paint at local point p.
static float4 paint_at(constant Paint &g, constant Tex *tex, float2 p, float2 dx, float2 dy) {
    uint kind = g.meta.x;
    if (kind == PAINT_LINEAR) {
        float2 d = g.geo.zw - g.geo.xy;
        return stops(g, dot(p - g.geo.xy, d) / max(dot(d, d), 1e-9));
    }
    if (kind == PAINT_RADIAL) return stops(g, length((p - g.geo.xy) / max(g.geo.zw, 1e-6)));
    if (kind == PAINT_CONIC) {
        float2 d = p - g.geo.xy;
        return stops(g, fract((atan2(d.y, d.x) - g.geo.z) / (2 * M_PI_F) + 1));
    }
    constexpr sampler smp(filter::linear, mip_filter::linear, address::clamp_to_edge, max_anisotropy(8));
    float4 c = tex[g.meta.z].t.sample(smp, (p - g.geo.xy) / g.geo.zw, gradient2d(dx / g.geo.zw, dy / g.geo.zw));
    return c.a > 0 && (g.meta.w & IMAGE_PREMULTIPLIED) ? float4(c.rgb / c.a, c.a) : c;
}

static float clip_at(constant Clip *clips, uint id, float2 dev, const device Shape *shapes, const device uint2 *bands,
                     const device Seg *segs) {
    float cov = 1;
    for (int guard = 0; id != 0 && guard < 16; guard++) {
        constant Clip &c = clips[id];
        float3 q = float3(dev, 1);
        float3 h = float3(dot(c.n0.xyz, q), dot(c.n1.xyz, q), dot(c.n2.xyz, q));
        float2 p = h.xy / h.z;
        cov *= c.meta.y & FLAG_OUTLINE ? outline(shapes[c.meta.z], bands, segs, p, footprint(p)) : edge(rrect(p, c.rect, c.radii, c.meta.y));
        id = c.meta.x;
    }
    return cov;
}

// --- blending: Apple GPUs can read the target back, so any mode is just arithmetic -----------

static float lum(float3 c) { return dot(c, float3(0.3, 0.59, 0.11)); }
static float3 set_lum(float3 c, float l) {
    c += l - lum(c);
    float n = min3(c.r, c.g, c.b), x = max3(c.r, c.g, c.b);
    if (n < 0) c = l + (c - l) * l / (l - n);
    if (x > 1) c = l + (c - l) * (1 - l) / (x - l);
    return c;
}

static float3 blend(uint mode, float3 b, float3 s) {
    switch (mode) {
        case 1: return b * s;                                                           // multiply
        case 2: return b + s - b * s;                                                   // screen
        case 3: return select(1 - 2 * (1 - b) * (1 - s), 2 * b * s, b <= 0.5);          // overlay
        case 4: return min(b, s);                                                       // darken
        case 5: return max(b, s);                                                       // lighten
        case 6: return select(1 - 2 * (1 - b) * (1 - s), 2 * b * s, s <= 0.5);          // hard light
        case 7: {                                                                       // soft light
            float3 d = select(sqrt(b), ((16 * b - 12) * b + 4) * b, b <= 0.25);
            return select(b + (2 * s - 1) * (d - b), b - (1 - 2 * s) * b * (1 - b), s <= 0.5);
        }
        case 8: return abs(b - s);                                                      // difference
        case 9: return set_lum(s, lum(b));                                              // colour
        case 10: return set_lum(b, lum(s));                                             // luminosity
    }
    return s;
}

// `src` is straight alpha, the target is premultiplied.
static float4 over(uint mode, float4 dst, float4 src) {
    if (mode == 11) return float4(dst.rgb + src.rgb * src.a, dst.a); // add light
    if (mode == 12) return dst * src.a;                              // keep only where drawn
    if (mode == 13) return dst * (1 - src.a);                        // erase
    float3 b = dst.a > 0 ? dst.rgb / dst.a : 0;
    float3 c = mode == 0 ? src.rgb : mix(src.rgb, blend(mode, saturate(b), saturate(src.rgb)), dst.a);
#ifdef HDR
    // Blending is about 0 to 1. What lies above white below goes through as white does.
    if (mode != 0) c += (b - saturate(b)) * blend(mode, 1, saturate(src.rgb)) * dst.a;
#endif
    return float4(c * src.a + dst.rgb * (1 - src.a), src.a + dst.a * (1 - src.a));
}

struct Coverage { float cov; float2 p, dx, dy; };

static Coverage cover(VOut v, constant Inst &i, const device Shape *shapes, const device uint2 *bands,
                      const device Seg *segs, constant Clip *clips) {
    uint kind = i.refs.x & 255, flags = (i.refs.x >> 8) & 255;
    Coverage c;
    c.p = v.p;
    c.dx = dfdx(v.p);
    c.dy = dfdy(v.p);
    float2 foot = footprint(v.p);
    if (kind == KIND_SHAPE) {
        float s = i.radii.z;
        c.cov = i.m1.w > 0 ? soft_outline(shapes[i.refs.z], bands, segs, (v.p - i.radii.xy) / s, max(i.m1.w, foot * 0.29) / abs(s))
                           : outline(shapes[i.refs.z], bands, segs, (v.p - i.radii.xy) / s, foot / abs(s));
    } else if (kind == KIND_SHADOW) {
        float sigma = max(i.m1.w, max(foot.x, foot.y) * 0.4);
        c.cov = blurred(v.p, i.rect, i.radii, sigma);
    } else {
        float d = rrect(v.p, i.rect, i.radii, flags);
        bool square = all(i.radii == 0) && !(flags & FLAG_ELLIPSE);
        if (kind == KIND_INSET) {
            float sigma = max(i.m1.w, max(foot.x, foot.y) * 0.4);
            // `m2.w` keeps the inner shadow's y offset.
            float4 hole = float4(i.rect.x, i.rect.y + i.m2.w, i.rect.zw);
            c.cov = edge(d) * (1 - blurred(v.p, hole, i.radii, sigma));
        } else if (i.m2.w > 0) {
            float w = i.m2.w;
            float4 in = float4(i.rect.xy + w, i.rect.zw - 2 * w);
            float inner = any(in.zw <= 0) ? 0 : square ? box(v.p, in, foot) : edge(rrect(v.p, in, max(i.radii - w, 0.0), flags));
            c.cov = max((square ? box(v.p, i.rect, foot) : edge(d)) - inner, 0.0);
        } else {
            c.cov = square ? box(v.p, i.rect, foot) : edge(d);
        }
    }
    c.cov *= i.m0.w * clip_at(clips, i.refs.w, v.pos.xy, shapes, bands, segs);
    return c;
}

fragment float4 draw_fs(VOut v [[stage_in]], float4 dst [[color(0)]], constant Inst *insts [[buffer(0)]],
                        const device Shape *shapes [[buffer(2)]], const device uint2 *bands [[buffer(3)]],
                        const device Seg *segs [[buffer(4)]], constant Paint *paints [[buffer(5)]],
                        constant Clip *clips [[buffer(6)]], constant Tex *tex [[buffer(7)]]) {
    constant Inst &i = insts[v.id];
    Coverage c = cover(v, i, shapes, bands, segs, clips);
    float4 col = i.color;
    if (i.refs.y != 0) {
        float4 g = paint_at(paints[i.refs.y], tex, c.p, c.dx, c.dy);
        col = (paints[i.refs.y].meta.w & IMAGE_MASK) ? float4(col.rgb, col.a * g.a) : col * g;
    }
    col.a *= c.cov;
    return over((i.refs.x >> 16) & 255, dst, col);
}

// --- a film's own shaders ---------------------------------------------------------------------

constexpr sampler spot_clamp(filter::linear, mip_filter::linear, address::clamp_to_edge, max_anisotropy(8));
constexpr sampler spot_mirror(filter::linear, mip_filter::linear, address::mirrored_repeat, max_anisotropy(8));
constexpr sampler spot_along(filter::linear, mip_filter::linear, address::mirrored_repeat, max_anisotropy(16));

// What a shader gets for each pixel of the rectangle it fills. It returns plain sRGB and alpha.
//
// Pictures come back with their colour already scaled by alpha, so sums and mixes are right at
// soft edges; finish with `fx::straight(sum)`. `uv` runs 0 to 1 over a picture, `lod` 0 is sharp
// and each step after halves its detail.
struct Spot {
    float2 p;                  // from the rectangle's top left, in canvas units
    float2 size;               // the rectangle, in canvas units
    constant float4 *u;        // the 32 numbers it was called with, by fours
    texture2d<float> image;    // the first picture
    float2 uv;                 // p / size
    float t;                   // the seconds it was called with
    float px;                  // one pixel of the film, in canvas units
    float2 pixel;              // the pixel itself, for grain and dither
    float open;                // how long the shutter is open, in seconds; 0 when nothing blurs
    int count, pictures;       // how many numbers `data` holds, how many pictures there are
    constant float *data;
    constant Tex *own_tex;    // what is behind these two differs from run to run: see `shader_print`
    constant float4 *own_ids;
    float2 screen, dx, dy;

    // Number `k` of `u`.
    float num(int k) const { return u[k >> 2][k & 3]; }
    texture2d<float> picture(int k) const { return own_tex[k < pictures ? uint(own_ids[k].x) : 0].t; }
    // Its size in canvas units.
    float2 size_of(int k) const { return k < pictures ? own_ids[k].zw : 1; }
    // Outside the picture its edge goes on for ever.
    float4 at(int k, float2 uv) const { return picture(k).sample(spot_clamp, uv); }
    float4 at(int k, float2 uv, float lod) const { return picture(k).sample(spot_clamp, uv, level(lod)); }
    // Outside the picture it is mirrored.
    float4 mirror(int k, float2 uv) const { return picture(k).sample(spot_mirror, uv); }
    float4 mirror(int k, float2 uv, float lod) const { return picture(k).sample(spot_mirror, uv, level(lod)); }
    // Outside the picture there is nothing, and its edge is smooth.
    float4 cut(int k, float2 uv) const { return at(k, uv) * box(uv, float4(0, 0, 1, 1), max(fwidth(uv), 1e-6)); }
    // As light, for averaging: blurs of bright things stay bright. End with `unlight`.
    float4 light(int k, float2 uv, float lod = 0) const { return to_light(mirror(k, uv, lod)); }
    // The light along a short line, `step` long in `uv`: a blur made of these has no gaps between its
    // steps and stays sharp across them. Each reaches a little into the next.
    float4 along(int k, float2 uv, float2 step) const {
        float2 room = max(size_of(k), 1e-6), d = step * 1.6 * room;
        float len = length(d);
        if (len < px * 0.5) return light(k, uv);
        float2 side = float2(-d.y, d.x) / len * px / room;
        return to_light(picture(k).sample(spot_along, uv, gradient2d(step * 1.6, side)));
    }
    static float4 to_light(float4 c) { return c.a > 0 ? float4(to_linear(lit(c.rgb / c.a)) * c.a, c.a) : 0; }
    static float4 unlight(float4 sum) { return sum.a > 0 ? float4(to_srgb(lit(sum.rgb / sum.a)), sum.a) : 0; }
    // A picture from `c.behind()`, right here or `off` canvas units away.
    float4 behind(int k, float2 off = 0, float lod = 0) const {
        float det = dx.x * dy.y - dx.y * dy.x;
        float2 q = float2(off.x * dy.y - off.y * dy.x, off.y * dx.x - off.x * dx.y) / (abs(det) > 1e-12 ? det : 1);
        return at(k, screen + q / float2(picture(k).get_width(), picture(k).get_height()), lod);
    }
};

static Spot spot_of(VOut v, constant Inst &i, constant Paint *paints, constant Tex *tex, constant Globals &g) {
    constant Paint &q = paints[i.refs.y];
    float2 p = v.p - i.rect.xy, foot = footprint(v.p);
    int pictures = int(q.geo.w);
    constant float4 *rest = (constant float4 *)(&q + 1);
    Spot s;
    s.p = p; s.size = i.rect.zw; s.u = q.col; s.image = tex[q.meta.z].t; s.uv = p / i.rect.zw;
    s.t = q.geo.x; s.px = max(foot.x, foot.y); s.pixel = v.pos.xy; s.open = g.size.w;
    s.count = int(q.geo.z); s.pictures = pictures; s.own_ids = rest; s.data = (constant float *)(rest + pictures); s.own_tex = tex;
    s.screen = v.pos.xy / g.size.xy; s.dx = dfdx(v.p); s.dy = dfdy(v.p);
    return s;
}

// --- bent pictures ----------------------------------------------------------------------------

// A grid of (x, y, height, light), one more each way than it has cells, then the cells in the
// order they are painted, farthest first.
struct MeshOut { float4 pos [[position]]; float2 uv; float light; };

vertex MeshOut mesh_vs(uint vid [[vertex_id]], constant Inst &i [[buffer(0)]], constant Globals &g [[buffer(1)]], constant Paint &q [[buffer(2)]]) {
    constant float4 *grid = (constant float4 *)(&q + 1);
    int cols = int(q.geo.x), rows = int(q.geo.y);
    int cell = int(((constant float *)(grid + (cols + 1) * (rows + 1)))[vid / 6]);
    const int2 corner[6] = {int2(0, 0), int2(1, 0), int2(0, 1), int2(0, 1), int2(1, 0), int2(1, 1)};
    int2 n = int2(cell % cols, cell / cols) + corner[vid % 6], last = int2(cols, rows);
    float4 a = grid[n.y * (cols + 1) + n.x];
    float2 p = a.xy, uv = float2(n) / float2(last);
    // The rim reaches a little past the picture, so its edge can be antialiased like any other.
    float3 h = project(i, p);
    float2 dev = h.xy / h.z, out = 0;
    for (int k = 0; k < 2; k++) {
        if (n[k] != 0 && n[k] != last[k]) continue;
        int2 m = n;
        m[k] += n[k] == 0 ? 1 : -1;
        float3 e = project(i, grid[m.y * (cols + 1) + m.x].xy);
        float2 d = dev - e.xy / e.z;
        float reach = 1.5 / max(length(d), 1.5);
        out += d * reach;
        uv[k] += (n[k] == 0 ? -1 : 1) * reach / float(last[k]);
    }
    dev += out;
    MeshOut o;
    o.pos = float4(dev.x / g.size.x * 2 - 1, 1 - dev.y / g.size.y * 2, 0, 1);
    o.uv = uv;
    o.light = a.w;
    return o;
}

fragment float4 mesh_fs(MeshOut v [[stage_in]], bool front [[front_facing]], constant Inst &i [[buffer(0)]], constant Paint &q [[buffer(2)]],
                        texture2d<float> face [[texture(0)]], texture2d<float> back [[texture(1)]]) {
    // A picture hung mirrored on purpose has its front to us too.
    bool flipped = i.m0.x * i.m1.y - i.m0.y * i.m1.x < 0;
    bool turned = front == flipped;
    // Paper shows its own print through; another picture on the back reads the right way round.
    float2 uv = turned && q.meta.y != q.meta.z ? float2(1 - v.uv.x, v.uv.y) : v.uv;
    float4 c = turned ? back.sample(spot_clamp, uv) : face.sample(spot_clamp, uv);
    if (turned) c = float4(mix(c.rgb, float3(c.a), q.geo.z), c.a);
    float2 foot = max(float2(length(float2(dfdx(v.uv.x), dfdy(v.uv.x))), length(float2(dfdx(v.uv.y), dfdy(v.uv.y)))), 1e-7);
    c.rgb = v.light <= 1 ? c.rgb * v.light : mix(c.rgb, float3(c.a), saturate(v.light - 1));
    return c * box(v.uv, float4(0, 0, 1, 1), foot);
}

// --- after drawing --------------------------------------------------------------------------

struct Tally { float weight; uint first; };

kernel void accumulate(texture2d<float> src [[texture(0)]], texture2d<float, access::read_write> sum [[texture(1)]],
                       constant Tally &t [[buffer(0)]], uint2 at [[thread_position_in_grid]]) {
    float4 c = src.read(at);
    // Only a colour that isn't scaled by its alpha can turn into light.
    float4 l = float4(c.a > 0 ? to_linear(lit(c.rgb / c.a)) * c.a : 0, c.a) * t.weight;
    sum.write(t.first ? l : sum.read(at) + l, at);
}

kernel void resolve(texture2d<float> sum [[texture(0)]], texture2d<float, access::write> dst [[texture(1)]],
                    uint2 at [[thread_position_in_grid]]) {
    float4 c = sum.read(at);
    float a = saturate(c.a);
    dst.write(float4(c.a > 0 ? to_srgb(lit(c.rgb / c.a)) * a : 0, a), at);
}

// Triangular noise of one code value, fixed to the pixel: it hides banding in slow gradients and
// stays still, so it costs the encoder nothing on held frames.
static float dither(uint2 at) {
    float2 p = float2(at);
    float a = fract(52.9829189 * fract(dot(p, float2(0.06711056, 0.00583715))));
    float b = fract(52.9829189 * fract(dot(p + 47.0, float2(0.00583715, 0.06711056))));
    return a - b;
}

// Copies a video frame the way up it was meant to be seen. `back` maps a shown pixel to a stored one.
struct Turn { float2 x, y, o; };
kernel void upright(texture2d<float, access::read> src [[texture(0)]], texture2d<float, access::write> dst [[texture(1)]],
                    constant Turn &back [[buffer(0)]], uint2 at [[thread_position_in_grid]]) {
    float2 p = float2(at) + 0.5, last = float2(src.get_width() - 1, src.get_height() - 1);
    dst.write(src.read(uint2(clamp(floor(back.x * p.x + back.y * p.y + back.o), 0.0, last))), at);
}

// BT.709, video range, 4:2:0 with left-sited chroma. The values stay sRGB-encoded although the file
// says BT.709: browsers and phones show such a file with the sRGB curve, so this is what looks right.
kernel void to_nv12(texture2d<float> src [[texture(0)]], texture2d<float, access::write> luma [[texture(1)]],
                    texture2d<float, access::write> chroma [[texture(2)]], uint2 at [[thread_position_in_grid]]) {
    const float3 Y = float3(0.2126, 0.7152, 0.0722);
    uint2 b = at * 2, last = uint2(src.get_width() - 1, src.get_height() - 1);
    float3 sum = 0;
    for (uint y = 0; y < 2; y++) {
        for (uint x = 0; x < 2; x++) {
            uint2 q = min(b + uint2(x, y), last);
            float3 c = saturate(src.read(q).rgb);
            luma.write((16 + 219 * dot(c, Y) + dither(q) * 0.5) / 255, q);
            sum += c * (x == 0 ? 0.25 : 0.125);
        }
        sum += saturate(src.read(uint2(b.x > 0 ? b.x - 1 : 0, min(b.y + y, last.y))).rgb) * 0.125;
    }
    float l = dot(sum, Y);
    float2 uv = float2((sum.b - l) / 1.8556, (sum.r - l) / 1.5748);
    chroma.write(float4((128 + 224 * uv + dither(at) * 0.5) / 255, 0, 0), at);
}

kernel void to_rgba8(texture2d<float> src [[texture(0)]], texture2d<float, access::write> dst [[texture(1)]],
                     constant uint2 &origin [[buffer(0)]], uint2 at [[thread_position_in_grid]]) {
    float4 c = src.read(at);
    float3 rgb = c.a > 0 ? c.rgb / c.a : 0;
    dst.write(float4(saturate(rgb + (c.a >= 1 ? dither(at) * 0.5 / 255 : 0)), c.a), at + origin);
}

// Colour work on a finished layer: saturation, brightness, contrast, tint.
struct Grade { float4 a; float4 tint; };
kernel void grade(texture2d<float> src [[texture(0)]], texture2d<float, access::write> dst [[texture(1)]],
                  constant Grade &g [[buffer(0)]], uint2 at [[thread_position_in_grid]]) {
    float4 c = src.read(at);
    float3 s = c.a > 0 ? c.rgb / c.a : 0;
    s = mix(float3(dot(s, float3(0.2126, 0.7152, 0.0722))), s, g.a.x);
    s = (s * g.a.y - 0.5) * g.a.z + 0.5;
    s = mix(s, g.tint.rgb, g.tint.a);
    dst.write(float4(lit(s) * c.a, c.a), at);
}
