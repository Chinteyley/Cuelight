// What any film's shader can call, as `fx::name`. It lives in its own namespace so a film's own
// `noise` or `hash` never clashes with it. Distances are in the units of what is passed in, angles
// in radians, and colours sRGB, 0 to 1, unless a name says otherwise.
namespace fx {

constant float PI = 3.14159265358979, TAU = 6.28318530717959;

// --- chance: the same answer for the same cell on every frame and every machine -------------

static uint scramble(uint x) {
    x = x * 747796405u + 2891336453u;
    x = ((x >> ((x >> 28) + 4)) ^ x) * 277803737u;
    return (x >> 22) ^ x;
}
static uint cell(float x) { return scramble(uint(int(floor(x)))); }
static uint cell(float2 p) { return scramble(uint(int(floor(p.x))) + cell(p.y)); }
static uint cell(float3 p) { return scramble(uint(int(floor(p.x))) + cell(p.yz)); }
static float unit(uint x) { return float(x >> 8) * (1.0 / 16777216.0); }

// One number, 0 to 1, for the unit cell `p` lies in.
static float hash(float p) { return unit(cell(p)); }
static float hash(float2 p) { return unit(cell(p)); }
static float hash(float3 p) { return unit(cell(p)); }
// Two numbers for the cell.
static float2 hash2(float2 p) { uint h = cell(p); return float2(unit(h), unit(scramble(h + 1))); }
static float2 hash2(float3 p) { uint h = cell(p); return float2(unit(h), unit(scramble(h + 1))); }

// --- noise ----------------------------------------------------------------------------------

// Soft lumps about one unit across, 0 to 1.
static float noise(float2 p) {
    float2 i = floor(p), f = p - i;
    f = f * f * f * (f * (f * 6 - 15) + 10);
    return mix(mix(hash(i), hash(i + float2(1, 0)), f.x), mix(hash(i + float2(0, 1)), hash(i + 1), f.x), f.y);
}
static float noise(float3 p) {
    float k = floor(p.z), f = p.z - k;
    f = f * f * f * (f * (f * 6 - 15) + 10);
    // Far apart in y, two flat slices are as good as neighbouring layers.
    return mix(noise(p.xy + float2(0, k * 157.0)), noise(p.xy + float2(0, (k + 1) * 157.0)), f);
}

// Simplex noise with its slope in yz (2D) or yzw (3D): -1 to 1, no grid direction to see.
static float3 simplex_slope(float2 p) {
    const float F = 0.36602540378, G = 0.21132486541;
    float2 i = floor(p + (p.x + p.y) * F), a = p - i + (i.x + i.y) * G;
    float2 o = a.x > a.y ? float2(1, 0) : float2(0, 1);
    float2 at[3] = {a, a - o + G, a - 1 + 2 * G}, id[3] = {i, i + o, i + 1};
    float3 sum = 0;
    for (int k = 0; k < 3; k++) {
        float h = 0.5 - dot(at[k], at[k]);
        if (h <= 0) continue;
        float turn = hash(id[k]) * TAU;
        float2 g = float2(cos(turn), sin(turn));
        float h2 = h * h, h4 = h2 * h2, d = dot(g, at[k]);
        sum += float3(h4 * d, h4 * g - 8 * h2 * h * d * at[k]);
    }
    return sum * 99.2;
}
static float4 simplex_slope(float3 p) {
    float3 i = floor(p + dot(p, float3(1.0 / 3.0))), a = p - i + dot(i, float3(1.0 / 6.0));
    float3 g = step(a.yzx, a.xyz), l = 1 - g;
    float3 u = min(g, l.zxy), v = max(g, l.zxy);
    float3 at[4] = {a, a - u + 1.0 / 6.0, a - v + 1.0 / 3.0, a - 0.5}, id[4] = {i, i + u, i + v, i + 1};
    float4 sum = 0;
    for (int k = 0; k < 4; k++) {
        float h = 0.5 - dot(at[k], at[k]);
        if (h <= 0) continue;
        float2 r = hash2(id[k]);
        float z = r.x * 2 - 1, q = sqrt(max(1 - z * z, 0.0));
        float3 g = float3(q * cos(r.y * TAU), q * sin(r.y * TAU), z);
        float h2 = h * h, h4 = h2 * h2, d = dot(g, at[k]);
        sum += float4(h4 * d, h4 * g - 8 * h2 * h * d * at[k]);
    }
    return sum * 106.0;
}
static float simplex(float2 p) { return simplex_slope(p).x; }
// Pass time as z to make it churn in place: `fx::simplex(float3(s.p / 300, s.t * 0.2))`.
static float simplex(float3 p) { return simplex_slope(p).x; }

// Layers of simplex noise, each half as large and half as strong: clouds, stains, terrain. -1 to 1.
static float fbm(float2 p, int layers = 5) {
    float sum = 0, k = 0.5;
    for (int i = 0; i < layers; i++, k *= 0.5) { sum += k * simplex(p); p = float2(1.6 * p.x + 1.2 * p.y, 1.6 * p.y - 1.2 * p.x) + 17.3; }
    return sum;
}
static float fbm(float3 p, int layers = 5) {
    float sum = 0, k = 0.5;
    for (int i = 0; i < layers; i++, k *= 0.5) { sum += k * simplex(p); p = float3(1.6 * p.x + 1.2 * p.y, 1.6 * p.y - 1.2 * p.x, p.z * 1.3) + 17.3; }
    return sum;
}

// A flow that swirls and never piles up: move things along it for smoke, dust or ink. About -1 to 1.
static float2 curl(float2 p, float t = 0) {
    float4 n = simplex_slope(float3(p, t));
    return float2(n.z, -n.y) * 0.4;
}

// Cells around scattered points. `d` is the distance to the nearest point, `edge` to the nearest
// border, `id` tells the cells apart: `fx::hash(v.id)` gives each its own number.
struct Cell { float d, edge; float2 id; };
static Cell voronoi(float2 p, float loose = 1) {
    float2 i = floor(p), f = p - i, near = 0, home = 0;
    float best = 1e9;
    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
        float2 g = float2(x, y), r = g + 0.5 + (hash2(i + g) - 0.5) * loose - f;
        float d = dot(r, r);
        if (d < best) { best = d; near = r; home = g; }
    }
    float rim = 1e9;
    for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
        float2 g = home + float2(x, y), r = g + 0.5 + (hash2(i + g) - 0.5) * loose - f;
        if (dot(r - near, r - near) > 1e-5) rim = min(rim, dot(0.5 * (near + r), normalize(r - near)));
    }
    return {sqrt(best), rim, i + home};
}

// --- shapes: the distance from `p` to the edge, negative inside ------------------------------

static float circle(float2 p, float r) { return length(p) - r; }
static float box(float2 p, float2 half_size, float r = 0) {
    float2 q = abs(p) - half_size + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}
static float segment(float2 p, float2 a, float2 b) {
    float2 q = p - a, d = b - a;
    return length(q - d * saturate(dot(q, d) / max(dot(d, d), 1e-9)));
}
static float ellipse(float2 p, float2 r) {
    float k = length(p / r), g = length(p / (r * r));
    return g > 0 ? k * (k - 1) / g : -min(r.x, r.y);
}
// `n` equal sides, a corner pointing up; `r` reaches the corners.
static float polygon(float2 p, float r, float n) {
    float a = atan2(p.x, -p.y), step = TAU / n;
    float b = a - step * floor(a / step) - step * 0.5;
    float2 q = length(p) * float2(sin(b), cos(b));
    float half_side = r * sin(step * 0.5);
    q -= float2(clamp(q.x, -half_side, half_side), r * cos(step * 0.5));
    return length(q) * sign(q.y);
}
// `n` points of length `r` with notches at `inner`.
static float star(float2 p, float r, float inner, float n) {
    float step = TAU / n, a = atan2(p.x, -p.y);
    a = abs(a - step * floor(a / step + 0.5));
    float2 q = length(p) * float2(sin(a), cos(a)), tip = float2(0, r), dent = inner * float2(sin(step * 0.5), cos(step * 0.5));
    float2 e = dent - tip, w = q - tip;
    float2 off = w - e * saturate(dot(w, e) / dot(e, e));
    return length(off) * sign(e.x * w.y - e.y * w.x);
}

static float both(float a, float b) { return max(a, b); }
static float without(float a, float b) { return max(a, -b); }
// Together; with `k`, melted into each other over that distance.
static float join(float a, float b, float k = 0) {
    float h = k > 0 ? max(k - abs(a - b), 0.0) / k : 0;
    return min(a, b) - h * h * k * 0.25;
}

// How much of the pixel a shape covers, and a line of width `w` along its edge: use as alpha.
static float fill(float d) { return saturate(0.5 - d / max(length(float2(dfdx(d), dfdy(d))), 1e-6)); }
static float line(float d, float w) { return fill(abs(d) - w * 0.5); }

// --- space and numbers ----------------------------------------------------------------------

static float2 turn(float2 p, float a) { float c = cos(a), s = sin(a); return float2(c * p.x - s * p.y, s * p.x + c * p.y); }
// Where `x` lies between `a` and `b`, 0 to 1.
static float ramp(float x, float a, float b) { return saturate((x - a) / (b - a)); }
static float ease(float x) { x = saturate(x); return x * x * x * (x * (x * 6 - 15) + 10); }

// When a front that runs along `angle` reaches a place, 0 to 1. `rough` 0 is a straight edge, 1 is
// all noise, in lumps `lump` units across. Compare it with a value that goes from 0 to 1 and a
// picture dissolves; `p` and `size` as in `Spot`.
static float front(float2 p, float2 size, float angle, float rough, float lump, float seed) {
    float2 d = float2(cos(angle), sin(angle));
    float along = 0.5 + dot(p - size * 0.5, d) / max(dot(size, abs(d)), 1e-6);
    float n = 0.5 + 0.72 * (0.62 * simplex(p / lump + seed * 7.31) + 0.27 * simplex(p / lump * 2.7 + seed * 3.17) + 0.11 * simplex(p / lump * 7.9));
    return saturate(mix(along, saturate(n), rough));
}

// --- colour ---------------------------------------------------------------------------------

static float luma(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }
// Light, for anything that adds or averages it, and back.
static float3 linear(float3 c) { return ::to_linear(max(c, 0.0)); }
static float3 srgb(float3 c) { return ::to_srgb(max(c, 0.0)); }

static float3 to_oklab(float3 c) {
    c = linear(c);
    float3 q = float3(dot(c, float3(0.4122214708, 0.5363325363, 0.0514459929)), dot(c, float3(0.2119034982, 0.6806995451, 0.1073969566)),
                      dot(c, float3(0.0883024619, 0.2817188376, 0.6299787005)));
    q = pow(max(q, 0.0), 1.0 / 3.0);
    return float3(dot(q, float3(0.2104542553, 0.7936177850, -0.0040720468)), dot(q, float3(1.9779984951, -2.4285922050, 0.4505937099)),
                  dot(q, float3(0.0259040371, 0.7827717662, -0.8086757660)));
}
static float3 from_oklab(float3 c) {
    float3 q = float3(c.x + 0.3963377774 * c.y + 0.2158037573 * c.z, c.x - 0.1055613458 * c.y - 0.0638541728 * c.z, c.x - 0.0894841775 * c.y - 1.2914855480 * c.z);
    q = q * q * q;
    return srgb(float3(dot(q, float3(4.0767416621, -3.3077115913, 0.2309699292)), dot(q, float3(-1.2684380046, 2.6097574011, -0.3413193965)),
                       dot(q, float3(-0.0041960863, -0.7034186147, 1.7076147010))));
}
// The mix an eye expects: blue to yellow without mud between.
static float3 mix_ok(float3 a, float3 b, float t) { return from_oklab(mix(to_oklab(a), to_oklab(b), t)); }
// Lightness 0 to 1, strength 0 to about 0.3, hue as an angle.
static float3 oklch(float l, float strength, float hue) { return from_oklab(float3(l, strength * cos(hue), strength * sin(hue))); }
static float3 hsv(float h, float s, float v) { return v * mix(float3(1), saturate(abs(fract(h + float3(0, 2.0 / 3.0, 1.0 / 3.0)) * 6 - 3) - 1), s); }

// Pictures hold colour already scaled by its alpha. Sum and mix samples as they come, then divide
// once at the end: a shader returns plain colour and alpha.
static float4 straight(float4 c) { return c.a > 0 ? float4(c.rgb / c.a, c.a) : 0; }
static float4 over(float4 top, float4 under) { return top + under * (1 - top.a); }

// --- patterns of thresholds, by device pixel -----------------------------------------------

// Fine even grain, 0 to 1: jitter the steps of a blur with it.
static float grain(float2 pixel) { return fract(52.9829189 * fract(dot(floor(pixel), float2(0.06711056, 0.00583715)))); }
// The 8 by 8 ordered pattern, 0 to 1.
static float bayer(float2 cell_) {
    uint2 p = uint2(int2(floor(cell_))) & 7u;
    uint x = p.x ^ p.y, y = p.y, v = 0;
    for (uint k = 0; k < 3; k++) v |= (((x >> k) & 1) << (5 - 2 * k)) | (((y >> k) & 1) << (4 - 2 * k));
    return (float(v) + 0.5) / 64;
}
// Add to a colour to hide the steps between 8-bit values. Films are dithered on the way out, so
// only a shader that rounds colours itself needs it.
static float dither(float2 pixel) { return (grain(pixel) + grain(pixel.yx + 47.0) - 1) / 255; }

} // namespace fx
