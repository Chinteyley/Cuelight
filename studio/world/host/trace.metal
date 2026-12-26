// The path tracer. One dispatch adds a few samples per pixel to the running sums; the denoiser
// (`denoise.metal`) turns the sums into a picture. Things hold still during a dispatch; a moving
// scene is several dispatches, each at its own moment while the shutter is open.
#include <metal_raytracing>
using namespace raytracing;

typedef instance_acceleration_structure Accel;
typedef intersector<triangle_data, instancing, world_space_data> Tracer;
typedef Tracer::result_type Hit;

constant uint WITH [[function_constant(0)]];
constant bool GLOWS = WITH & WITH_GLOW, AIMS = WITH & WITH_AIM, SHADES = WITH & WITH_SHADER;
constant bool FOG = WITH & WITH_FOG, AROUND = WITH & WITH_AROUND, DEEP = WITH & WITH_DEEP, RAINBOW = WITH & WITH_RAINBOW, SPOTS = WITH & WITH_SPOT, HDR = WITH & WITH_HDR, OVAL = WITH & WITH_OVAL;

struct MeshRef { const device Vertex *v; const device packed_uint3 *tri; const device Slot *slots; };
struct Pic { texture2d<float> t; };
struct Recipe { texture2d<float> color, slope, extra, coat; };

struct World {
    Accel accel;
    const device Item *items;
    const device Body *bodies;
    const device MeshRef *meshes;
    constant Lamp *lamps;
    constant Eye *eyes;
    const device Pic *pics;
    const device Recipe *recipes;
    constant Frame &f;
    const device Glow *glows;
    const device float *picks; // per body: how many samples look for its light
    const device float *dials; // what the film's shaders are given, `DIALS` for each
    const device Slot *cells;
    texture2d<float> around;
    texture3d<float> ahead, clouds; // how much fog lies in front of the camera, and how it clumps around it
};

constant float PI = M_PI_F;

// --- samples --------------------------------------------------------------------------------
// Sobol points ordered along a Morton curve and Owen-scrambled per dimension, so neighbouring
// pixels disagree evenly and the error that is left looks like fine blue noise, which the
// denoiser removes easily (Ahmed & Wonka 2020).

static uint hash2(uint a, uint b) {
    uint h = a * 0x9E3779B1u ^ (b + 0x7F4A7C15u) * 0x85EBCA77u;
    h ^= h >> 15; h *= 0x2C1B3C6Du; h ^= h >> 12; h *= 0x297A2D39u; h ^= h >> 15;
    return h;
}
static uint owen(uint x, uint seed) { // on reversed bits
    x ^= x * 0x3D20ADEAu; x += seed; x *= (seed >> 16) | 1; x ^= x * 0x05526C56u; x ^= x * 0x53A22864u;
    return x;
}
static uint shuffle(uint x, uint seed) { return reverse_bits(owen(reverse_bits(x), seed)); }
static uint sobol1(uint i) { // second dimension, already bit-reversed on the way out
    uint r = reverse_bits(i); // Pascal's triangle, folded in halves
    r ^= r << 16; r ^= (r & 0x00FF00FF) << 8; r ^= (r & 0x0F0F0F0F) << 4; r ^= (r & 0x33333333) << 2;
    return r ^ (r & 0x55555555) << 1;
}
static uint spread(uint x) {
    x &= 0xFFFF; x = (x | x << 8) & 0x00FF00FF; x = (x | x << 4) & 0x0F0F0F0F; x = (x | x << 2) & 0x33333333;
    return (x | x << 1) & 0x55555555;
}

struct Rand {
    uint index, seed, dim;
    float2 two() {
        uint h = hash2(seed, dim++);
        uint i = shuffle(index, h);
        uint x = reverse_bits(i), y = sobol1(i);
        x = reverse_bits(owen(reverse_bits(x), hash2(h, 1)));
        y = reverse_bits(owen(reverse_bits(y), hash2(h, 2)));
        return min(float2(x, y) * 0x1p-32f, 0.99999994f);
    }
};

// --- small maths ----------------------------------------------------------------------------

static void basis(float3 n, thread float3 &t, thread float3 &b) {
    float s = n.z >= 0 ? 1 : -1, a = -1 / (s + n.z), c = n.x * n.y * a;
    t = float3(1 + s * n.x * n.x * a, s * c, -s * n.x);
    b = float3(c, s + n.y * n.y * a, -n.y);
}
static float sq(float x) { return x * x; }
static float pow5(float x) { return x * x * x * x * x; }
static float2 disk(float2 u) {
    float2 p = 2 * u - 1;
    if (p.x == 0 && p.y == 0) return 0;
    float r, a;
    if (abs(p.x) > abs(p.y)) { r = p.x; a = PI / 4 * (p.y / p.x); } else { r = p.y; a = PI / 2 - PI / 4 * (p.x / p.y); }
    return r * float2(cos(a), sin(a));
}
static float hash31(float3 p) {
    uint3 q = uint3(int3(p));
    return float(hash2(hash2(q.x, q.y), q.z) >> 8) * 0x1p-24f;
}
static float noise3(float3 p) {
    float3 i = floor(p), f = p - i;
    f = f * f * (3 - 2 * f);
    float a = mix(mix(hash31(i), hash31(i + float3(1, 0, 0)), f.x), mix(hash31(i + float3(0, 1, 0)), hash31(i + float3(1, 1, 0)), f.x), f.y);
    float b = mix(mix(hash31(i + float3(0, 0, 1)), hash31(i + float3(1, 0, 1)), f.x), mix(hash31(i + float3(0, 1, 1)), hash31(i + float3(1, 1, 1)), f.x), f.y);
    return mix(a, b, f.z);
}

// --- surfaces -------------------------------------------------------------------------------

struct Surf {
    float3 p, on, ng, n, nc, t, b; // position (pushed off curved facets, and on the triangle), true, shading and coat normals, tangents
    float3 base, f0, fuzz, glow, absorb;
    float metal, ax, ay, rough, diffuse, coat, ca, coat_rough, coat_f0, fuzz_w, fuzz_r, trans, sss, ior;
    float2 uv;
    float3 deep;
    float film, prism;
    uint item, body;
    bool thin, back, catcher;
};

// The tint of one of a crowd.
static float3 tinted(uint c) { return (c & 0xFFFFFF) == 0xFFFFFF ? 1 : srgb_decode(unpack_unorm4x8_to_float(c).rgb); }

// Split-sum fit of how much GGX reflects in total (Karis): F0 * x + y.
static float2 env_fit(float rough, float nv) {
    float4 r = rough * float4(-1, -0.0275, -0.572, 0.022) + float4(1, 0.0425, 1.04, -0.04);
    float a = min(r.x * r.x, exp2(-9.28 * nv)) * r.x + r.y;
    return float2(-1.04, 1.04) * a + r.zw;
}

// What a clear film `nm` thick does to a surface that reflects `f0`: its two sides interfere, each colour
// at its own thickness (oil on water, a soap bubble, anodised titanium).
static float3 filmed(float c, float nm, float3 f0) {
    const float N = 1.33;
    float c1 = sqrt(1 - (1 - c * c) / (N * N)), top = sq((N - 1) / (N + 1)), a = sqrt(top + (1 - top) * pow5(1 - c));
    float3 r = sqrt(min(f0, 0.98)), n = (1 + r) / (1 - r), g = (n - N) / (n + N), b = sign(g) * sqrt(g * g + (1 - g * g) * pow5(1 - c1));
    float3 sum = 0;
    for (int k = -1; k <= 1; k++) {
        float3 w = cos(4 * PI * N * nm * c1 / (float3(610, 545, 455) + 28.0 * k));
        sum += (a * a + b * b + 2 * a * b * w) / (1 + a * a * b * b + 2 * a * b * w);
    }
    return saturate(sum / 3);
}

static float3 to_local(float3 v, thread const Surf &s) { return float3(dot(v, s.t), dot(v, s.b), dot(v, s.n)); }

static float ggx_d(float3 h, float ax, float ay) { float k = sq(h.x / ax) + sq(h.y / ay) + sq(h.z); return 1 / (PI * ax * ay * k * k); }
static float ggx_l(float3 v, float ax, float ay) { return (sqrt(1 + (sq(v.x * ax) + sq(v.y * ay)) / sq(v.z)) - 1) * 0.5; }

// Visible normals of an ellipsoid through its bounding cap (Dupuy & Benyoub 2023).
static float3 ggx_sample(float3 v, float ax, float ay, float2 u) {
    float3 w = normalize(float3(v.x * ax, v.y * ay, v.z));
    float a = 2 * PI * u.x, z = (1 - u.y) * (1 + w.z) - w.z, r = sqrt(saturate(1 - z * z));
    float3 h = float3(r * cos(a), r * sin(a), z) + w;
    return normalize(float3(h.x * ax, h.y * ay, max(h.z, 1e-6)));
}

struct Shares { float coat, spec, diff; float3 diff_albedo, spec_albedo; };

static Shares shares(thread const Surf &s, float3 v) {
    float nv = clamp(dot(s.n, v), 0.02, 1.0);
    float2 e = env_fit(s.rough, nv);
    float3 spec = s.f0 * e.x + e.y * saturate(luma(s.f0) * 25);
    float2 c = env_fit(s.coat_rough, nv);
    float coat = s.coat * (s.coat_f0 * c.x + c.y);
    float fuzz = s.fuzz_w * 0.35;
    float left = (1 - coat) * (1 - fuzz);
    Shares k;
    float3 body = s.base * (1 - s.metal) * (1 - s.trans);
    k.diff_albedo = (body * (1 - luma(spec) * (1 - s.metal)) * left + s.fuzz * fuzz);
    k.spec_albedo = spec * left + coat;
    float a = coat, b = luma(spec) * left, d = luma(k.diff_albedo);
    float sum = max(a + b + d, 1e-6);
    // Never starve a lobe that a light may still find.
    a = a > 0 ? max(a / sum, 0.1) : 0; b = b > 0 ? max(b / sum, 0.1) : 0; d = d > 0 ? max(d / sum, 0.1) : 0;
    sum = max(a + b + d, 1e-6);
    k.coat = a / sum; k.spec = b / sum; k.diff = d / sum;
    return k;
}

struct Scatter { float3 diff, spec; float pdf; };

// Everything the surface sends from `l` to `v`, times the cosine, and the chance of sampling `l`.
static Scatter scatter(thread const Surf &s, thread const Shares &k, float3 v, float3 l) {
    Scatter o = {0, 0, 0};
    float3 V = to_local(v, s), L = to_local(l, s);
    bool above = dot(l, s.ng) > 0;
    if (V.z <= 0) V = normalize(float3(V.xy, 0.01));
    if (!above) { // only thin things let light through, evenly
        if (!s.thin || s.sss <= 0) return o;
        float c = abs(dot(l, s.n));
        o.diff = k.diff_albedo * s.sss * 0.5 * c / PI;
        o.pdf = k.diff * s.sss * 0.5 * c / PI;
        return o;
    }
    float share = s.thin ? 1 - s.sss * 0.5 : 1;
    float3 h = normalize(v + l);
    float vh = saturate(dot(v, h)), f = pow5(1 - vh);
    float left = 1;
    if (s.coat > 0) {
        float nl = dot(s.nc, l), nv = max(dot(s.nc, v), 0.01), nh = saturate(dot(s.nc, h));
        if (nl > 0) {
            float a2 = sq(s.ca), q = nh * nh * (a2 - 1) + 1, d = a2 / (PI * q * q);
            float lv = sqrt(a2 + (1 - a2) * nv * nv), ll = sqrt(a2 + (1 - a2) * nl * nl);
            float F = s.coat * (s.coat_f0 + (1 - s.coat_f0) * f);
            o.spec += F * d * 0.5 * nl / (nl * lv + nv * ll);
            o.pdf += k.coat * d * 0.5 / (nv + lv);
            left = 1 - F;
        }
        float2 c = env_fit(s.coat_rough, nv);
        left *= 1 - 0.5 * s.coat * (s.coat_f0 * c.x + c.y);
    }
    if (L.z <= 0) return o;
    float fuzz = s.fuzz_w * 0.35;
    if (k.spec > 0) {
        float3 H = normalize(V + L);
        float d = ggx_d(H, s.ax, s.ay), lv = ggx_l(V, s.ax, s.ay), ll = ggx_l(L, s.ax, s.ay);
        float2 e = env_fit(s.rough, V.z);
        float whole = max(e.x + e.y, 0.2);
        float3 F = s.f0 + (saturate(luma(s.f0) * 25) - s.f0) * f;
        F *= 1 + s.f0 * (1 / whole - 1); // light that bounced between facets
        o.spec += F * d / (1 + lv + ll) / (4 * V.z) * left * (1 - fuzz);
        o.pdf += k.spec * d / (1 + lv) / (4 * V.z);
    }
    if (k.diff > 0) {
        // Fujii's Oren-Nayar: rough things look flatter and brighter at grazing angles.
        float a = 1 / (1 + (0.5 - 2 / (3 * PI)) * s.diffuse), sn = dot(v, l) - V.z * L.z;
        float t = sn > 0 ? max(V.z, L.z) : 1;
        float on = a * (1 + s.diffuse * sn / max(t, 1e-3));
        float2 e = env_fit(s.rough, V.z);
        float keep = 1 - luma(s.f0 * e.x + e.y * saturate(luma(s.f0) * 25)) * (1 - s.metal);
        float3 body = s.base * (1 - s.metal) * (1 - s.trans) * keep * left * (1 - fuzz) * max(on, 0.0);
        if (s.fuzz_w > 0) {
            float r = max(s.fuzz_r, 0.1), nh = saturate(dot(s.n, h)), inv = 1 / r;
            float d = (2 + inv) * pow(max(1 - nh * nh, 1e-4), inv * 0.5) / (2 * PI);
            body += s.fuzz * s.fuzz_w * d / (4 * (L.z + V.z - L.z * V.z)) * PI;
        }
        o.diff = body * share * L.z / PI;
        o.pdf += k.diff * share * L.z / PI;
    }
    return o;
}

static bool sample_scatter(thread const Surf &s, thread const Shares &k, float3 v, float3 u, thread float3 &l) {
    float3 V = to_local(v, s);
    if (V.z <= 0) V = normalize(float3(V.xy, 0.01));
    if (u.z < k.coat) {
        float3 t, b;
        basis(s.nc, t, b);
        float3 C = float3(dot(v, t), dot(v, b), max(dot(v, s.nc), 0.01));
        float3 h = ggx_sample(normalize(C), s.ca, s.ca, u.xy), r = reflect(-normalize(C), h);
        l = r.x * t + r.y * b + r.z * s.nc;
    } else if (u.z < k.coat + k.spec) {
        float3 h = ggx_sample(V, s.ax, s.ay, u.xy), r = reflect(-V, h);
        l = r.x * s.t + r.y * s.b + r.z * s.n;
    } else {
        float2 d = disk(u.xy);
        float z = sqrt(max(0.0, 1 - dot(d, d)));
        float part = (u.z - k.coat - k.spec) / max(k.diff, 1e-6);
        bool through = s.thin && part < s.sss * 0.5;
        l = d.x * s.t + d.y * s.b + (through ? -z : z) * s.n;
        return through ? dot(l, s.ng) < 0 : dot(l, s.ng) > 0;
    }
    return dot(l, s.ng) > 0;
}

// --- light sources --------------------------------------------------------------------------

struct Sph { float3 o, x, y, z; float z0, x0, y0, x1, y1, b0, b1, k, area; };

// A rectangle as seen from a point (Urena et al. 2013): sampling it evenly by solid angle keeps
// big soft lights nearly free of noise.
static Sph sph_quad(float3 at, float3 ex, float3 ey, float3 o) {
    Sph q;
    float lx = length(ex), ly = length(ey);
    q.o = o; q.x = ex / lx; q.y = ey / ly; q.z = cross(q.x, q.y);
    float3 d = at - ex - ey - o;
    q.z0 = dot(d, q.z);
    if (q.z0 > 0) { q.z = -q.z; q.z0 = -q.z0; }
    q.x0 = dot(d, q.x); q.y0 = dot(d, q.y); q.x1 = q.x0 + 2 * lx; q.y1 = q.y0 + 2 * ly;
    float3 v00 = {q.x0, q.y0, q.z0}, v01 = {q.x0, q.y1, q.z0}, v10 = {q.x1, q.y0, q.z0}, v11 = {q.x1, q.y1, q.z0};
    float3 n0 = normalize(cross(v00, v10)), n1 = normalize(cross(v10, v11)), n2 = normalize(cross(v11, v01)), n3 = normalize(cross(v01, v00));
    float g0 = acos(clamp(-dot(n0, n1), -1.0, 1.0)), g1 = acos(clamp(-dot(n1, n2), -1.0, 1.0));
    float g2 = acos(clamp(-dot(n2, n3), -1.0, 1.0)), g3 = acos(clamp(-dot(n3, n0), -1.0, 1.0));
    q.b0 = n0.z; q.b1 = n2.z; q.k = 2 * PI - g2 - g3; q.area = g0 + g1 - q.k;
    return q;
}
static float3 sph_sample(thread const Sph &q, float2 u) {
    float au = u.x * q.area + q.k, fu = (cos(au) * q.b0 - q.b1) / sin(au);
    float cu = clamp((fu > 0 ? 1.0 : -1.0) / sqrt(fu * fu + q.b0 * q.b0), -1.0, 1.0);
    float xu = clamp(-(cu * q.z0) / max(sqrt(1 - cu * cu), 1e-7), q.x0, q.x1);
    float d = sqrt(xu * xu + q.z0 * q.z0), h0 = q.y0 / sqrt(d * d + q.y0 * q.y0), h1 = q.y1 / sqrt(d * d + q.y1 * q.y1);
    float hv = h0 + u.y * (h1 - h0), hv2 = hv * hv, yv = hv2 < 1 - 1e-6 ? hv * d / sqrt(1 - hv2) : q.y1;
    return q.o + xu * q.x + yv * q.y + q.z0 * q.z;
}

constexpr sampler pics_smp(filter::linear, mip_filter::linear, address::clamp_to_edge, max_anisotropy(8));
constexpr sampler tile_smp(filter::linear, mip_filter::linear, address::repeat, max_anisotropy(8));

// What a rectangle sends out at (u, v) in -1..1. Real softboxes fade toward their edges, and that
// fade is most of what makes a reflection look like a photograph.
static float3 lamp_light(constant World &w, constant Lamp &l, float2 uv) {
    float3 c = l.color.rgb;
    if (l.more.x) {
        float2 st = uv * 0.5 + 0.5;
        float3 q = w.pics[l.more.x].t.sample(pics_smp, float2(st.x, 1 - st.y), level(4)).rgb;
        return c * view_inverse(srgb_decode(q)) * l.color.w;
    }
    float soft = l.ex.w;
    if (soft > 0) {
        float2 e = smoothstep(0.0, soft, 1 - abs(uv));
        c *= mix(0.18, 1.0, e.x * e.y);
    }
    return c;
}

// How much of a spot's light goes the way that a ray toward it, `d`, came from.
static float beam(constant Lamp &l, float3 d) {
    if (!SPOTS || uint(l.at.w) != LAMP_SPOT) return 1;
    return smoothstep(l.ey.w, mix(l.ey.w, 1.0, 0.35), -dot(d, l.ey.xyz));
}

// The lamp a ray runs into before `far`, if any.
static float lamp_hit(constant Lamp &l, float3 o, float3 d, thread float2 &uv, thread float &pdf) {
    uint kind = uint(l.at.w);
    if (kind == LAMP_SUN) {
        if (dot(d, l.at.xyz) < l.ex.w) return -1;
        pdf = 1 / (2 * PI * (1 - l.ex.w));
        uv = 0;
        return 1e9;
    }
    if (kind == LAMP_SPHERE || (SPOTS && kind == LAMP_SPOT)) {
        float3 q = l.at.xyz - o;
        float b = dot(q, d), c = dot(q, q) - sq(l.ex.w), h = b * b - c;
        if (h < 0 || c <= 0 || b < 0) return -1;
        pdf = 1 / (2 * PI * (1 - sqrt(max(0.0, 1 - sq(l.ex.w) / dot(q, q)))));
        uv = 0;
        return b - sqrt(h);
    }
    float3 n = cross(l.ex.xyz, l.ey.xyz);
    float dn = dot(d, n);
    if (dn >= 0) return -1;
    float t = dot(l.at.xyz - o, n) / dn;
    if (t <= 0) return -1;
    float3 q = o + t * d - l.at.xyz;
    uv = float2(dot(q, l.ex.xyz) / dot(l.ex.xyz, l.ex.xyz), dot(q, l.ey.xyz) / dot(l.ey.xyz, l.ey.xyz));
    if (abs(uv.x) > 1 || abs(uv.y) > 1) return -1;
    float a = sph_quad(l.at.xyz, l.ex.xyz, l.ey.xyz, o).area;
    // Far or edge-on rectangles lose precision as solid angles; use their area instead.
    pdf = a > 1e-3 ? 1 / a : t * t / max(-dn / length(n) * 4 * length(l.ex.xyz) * length(l.ey.xyz), 1e-9);
    return t;
}

struct Aim { float3 d; float far, pdf; float3 light; };

static Aim lamp_aim(constant World &w, constant Lamp &l, float3 p, float2 u) {
    Aim a = {0, 0, 0, 0};
    uint kind = uint(l.at.w);
    if (kind == LAMP_SUN || kind == LAMP_SPHERE || (SPOTS && kind == LAMP_SPOT)) {
        float3 axis = l.at.xyz;
        float cm = l.ex.w, dist = 1e9;
        if (kind != LAMP_SUN) {
            float3 q = l.at.xyz - p;
            float d2 = dot(q, q);
            if (d2 <= sq(l.ex.w)) return a;
            axis = q / sqrt(d2);
            cm = sqrt(1 - sq(l.ex.w) / d2);
            dist = sqrt(d2) - l.ex.w;
        }
        float z = 1 - u.x * (1 - cm), r = sqrt(max(0.0, 1 - z * z)), f = 2 * PI * u.y;
        float3 t, b;
        basis(axis, t, b);
        a.d = normalize(r * cos(f) * t + r * sin(f) * b + z * axis);
        a.far = dist; a.pdf = 1 / (2 * PI * (1 - cm)); a.light = l.color.rgb * beam(l, a.d);
        return a;
    }
    float3 n = cross(l.ex.xyz, l.ey.xyz);
    if (dot(p - l.at.xyz, n) <= 0) return a;
    Sph q = sph_quad(l.at.xyz, l.ex.xyz, l.ey.xyz, p);
    float2 uv = 2 * u - 1;
    float3 to;
    if (q.area > 1e-3) {
        to = sph_sample(q, u);
        float3 r = to - l.at.xyz;
        uv = clamp(float2(dot(r, l.ex.xyz) / dot(l.ex.xyz, l.ex.xyz), dot(r, l.ey.xyz) / dot(l.ey.xyz, l.ey.xyz)), -1.0, 1.0);
    } else to = l.at.xyz + uv.x * l.ex.xyz + uv.y * l.ey.xyz;
    float3 d = to - p;
    a.far = length(d);
    a.d = d / a.far;
    a.pdf = q.area > 1e-3 ? 1 / q.area : a.far * a.far / max(-dot(a.d, normalize(n)) * 4 * length(l.ex.xyz) * length(l.ey.xyz), 1e-9);
    a.light = lamp_light(w, l, uv);
    return a;
}

// A point on something that glows, chosen evenly over its surface.
static Aim glow_aim(constant World &w, const device Glow &g, float3 p, float2 u) {
    Aim a = {0, 0, 0, 0};
    const device MeshRef &m = w.meshes[g.refs.y];
    float at = u.x * float(g.refs.z);
    uint k = min(uint(at), g.refs.z - 1);
    at -= float(k);
    float keep = m.slots[k].keep;
    if (at < keep) at /= keep; else { at = (at - keep) / (1 - keep); k = m.slots[k].other; }
    uint3 tri = uint3(m.tri[k]);
    Vertex va = m.v[tri.x], vb = m.v[tri.y], vc = m.v[tri.z];
    float3 pa = {va.px, va.py, va.pz}, e1 = float3(vb.px, vb.py, vb.pz) - pa, e2 = float3(vc.px, vc.py, vc.pz) - pa;
    bool flip = (dot(cross(e1, e2), float3(va.nx, va.ny, va.nz)) < 0) != bool(g.refs.w & GLOW_FLIP);
    float3x3 M = float3x3(g.x.xyz, g.y.xyz, g.z.xyz);
    pa = M * pa + g.o.xyz; e1 = M * e1; e2 = M * e2;
    float r = sqrt(saturate(at)), b1 = r * (1 - u.y), b2 = r * u.y;
    float3 d = pa + b1 * e1 + b2 * e2 - p, n = cross(e1, e2);
    float d2 = dot(d, d), twice = length(n);
    if (d2 < 1e-12 || twice < 1e-16) return a;
    a.far = sqrt(d2);
    a.d = d / a.far;
    float c = -dot(a.d, n) / twice * (flip ? -1 : 1);
    if (g.refs.w & GLOW_BOTH) c = abs(c);
    if (c <= 1e-4) return a;
    a.pdf = m.slots[k].share * 2 / twice * d2 / c;
    a.light = g.light.rgb;
    const device Matter &q = w.items[g.refs.x].matter;
    if (SHADES && q.live.x) { // it may glow unevenly
        float b0 = 1 - b1 - b2;
        const device float *dials = w.dials + q.live.y;
        Spot at_ = {b0 * float3(va.px, va.py, va.pz) + b1 * float3(vb.px, vb.py, vb.pz) + b2 * float3(vc.px, vc.py, vc.pz),
                    normalize(b0 * float3(va.nx, va.ny, va.nz) + b1 * float3(vb.nx, vb.ny, vb.nz) + b2 * float3(vc.nx, vc.ny, vc.nz)),
                    pa + b1 * e1 + b2 * e2, b0 * float2(va.u, va.v) + b1 * float2(vb.u, vb.v) + b2 * float2(vc.u, vc.v), a.far * 0.02, dials[0], dials + 1, (g.refs.w >> 8) - q.live.z};
        if (w.items[g.refs.x].refs.w & ITEM_PRINTED) at_.uv = at_.p.xy;
        Look k = {q.base.rgb * tinted(w.bodies[g.refs.w >> 8].tint), q.spec.x, q.base.w, q.coat.x, a.light};
        // What the shader finds there when the thing is looked at, from pictures soft enough for a light
        float2 uv = at_.uv * q.uv.xy + q.uv.zw;
        if (q.maps.y) {
            const device Recipe &r = w.recipes[q.maps.y];
            float4 c4 = r.color.sample(tile_smp, uv, level(4)), x4 = r.extra.sample(tile_smp, uv, level(4));
            k.color *= c4.rgb * mix(1.0, x4.y, 0.6); k.rough = saturate(k.rough * c4.a * 2); k.metal *= x4.x;
        }
        if (q.maps.x) {
            float4 c4 = w.pics[q.maps.x].t.sample(tile_smp, uv, level(4));
            k.color = mix(k.color, srgb_decode(c4.a > 0 ? c4.rgb / c4.a : c4.rgb), c4.a);
        }
        if (q.maps.z) { float4 c4 = w.pics[q.maps.z].t.sample(tile_smp, uv, level(4)); k.rough *= c4.g; k.metal *= c4.b; }
        film_surface(q.live.x, k, at_);
        a.light = max(k.glow, 0.0);
    }
    return a;
}

// The chance `glow_aim` had of choosing the point a ray ran into.
static float glow_pdf(constant World &w, thread const Hit &h, float3 d) {
    const device MeshRef &m = w.meshes[w.items[w.bodies[h.instance_id].item].refs.x];
    uint3 tri = uint3(m.tri[h.primitive_id]);
    Vertex va = m.v[tri.x], vb = m.v[tri.y], vc = m.v[tri.z];
    float3 pa = {va.px, va.py, va.pz};
    float4x3 out = h.object_to_world_transform;
    float3x3 M = float3x3(out[0], out[1], out[2]);
    float3 n = cross(M * (float3(vb.px, vb.py, vb.pz) - pa), M * (float3(vc.px, vc.py, vc.pz) - pa));
    float twice = max(length(n), 1e-16);
    return m.slots[h.primitive_id].share * 2 / twice * sq(h.distance) / max(abs(dot(d, n)) / twice, 1e-4);
}

static float3 sky(constant Frame &f, float3 d) {
    float up = d.y, band = max(f.horizon.w, 0.02);
    float t = smoothstep(0.0, 1.0, saturate(up / band)), g = smoothstep(0.0, 1.0, saturate(-up / band));
    return mix(mix(f.horizon.rgb, f.sky.rgb, t), f.ground.rgb, g);
}

// Straight ahead of a camera that looks along -z is the middle of the picture.
static float2 around_uv(constant World &w, float3 d) {
    return float2(fract((atan2(d.x, -d.z) + w.f.around.x) / (2 * PI) + 0.5), acos(clamp(d.y, -1.0, 1.0)) / PI);
}
constexpr sampler around_smp(filter::linear, mip_filter::linear, s_address::repeat, t_address::clamp_to_edge);

// What is far away in direction `d`; `soft` from 0 to 1 blurs it.
static float3 far_light(constant World &w, float3 d, float soft) {
    if (!AROUND) return sky(w.f, d);
    return w.around.sample(around_smp, around_uv(w, d), level(soft * float(w.around.get_num_mip_levels()))).rgb * w.f.around.y;
}
static float around_pdf(constant World &w, float3 d) {
    float2 uv = around_uv(w, d);
    uint2 c = min(uint2(uv * float2(AROUND_W, AROUND_H)), uint2(AROUND_W - 1, AROUND_H - 1));
    float solid = 2 * PI / AROUND_W * (cos(PI * float(c.y) / AROUND_H) - cos(PI * float(c.y + 1) / AROUND_H));
    return w.cells[c.y * AROUND_W + c.x].share / solid;
}
// A direction to look for light in, the brighter the likelier.
static Aim around_aim(constant World &w, float2 u) {
    float at = u.x * float(AROUND_W * AROUND_H);
    uint k = min(uint(at), uint(AROUND_W * AROUND_H - 1));
    at -= float(k);
    float keep = w.cells[k].keep;
    if (at < keep) at /= keep; else { at = (at - keep) / (1 - keep); k = w.cells[k].other; }
    uint x = k % AROUND_W, y = k / AROUND_W;
    float top = cos(PI * float(y) / AROUND_H), low = cos(PI * float(y + 1) / AROUND_H), c = mix(top, low, u.y), r = sqrt(max(0.0, 1 - c * c));
    float a = 2 * PI * ((float(x) + at) / AROUND_W - 0.5) - w.f.around.x;
    Aim o;
    o.d = float3(r * sin(a), c, -r * cos(a));
    o.far = 1e9;
    o.pdf = w.cells[k].share / (2 * PI / AROUND_W * (top - low));
    o.light = far_light(w, o.d, 0);
    return o;
}

// --- from a hit to a surface ----------------------------------------------------------------

// What the lens sees around a sample: the same ray through the pixel's middle and through its
// neighbours'. Pictures are filtered over exactly that patch, so small type needs no extra samples.
struct Patch { float3 mid, right, down; float blur; };

static Surf surface(constant World &w, thread const Hit &h, float3 o, float3 d, float spread, uint depth, thread const Patch *near_) {
    Surf s;
    s.body = h.instance_id;
    s.item = w.bodies[s.body].item;
    const device Item &it = w.items[s.item];
    const device Matter &m = it.matter;
    const device MeshRef &mesh = w.meshes[it.refs.x];
    uint3 tri = uint3(mesh.tri[h.primitive_id]);
    Vertex a = mesh.v[tri.x], b = mesh.v[tri.y], c = mesh.v[tri.z];
    float3 pa = {a.px, a.py, a.pz}, pb = {b.px, b.py, b.pz}, pc = {c.px, c.py, c.pz};
    float3 na = {a.nx, a.ny, a.nz}, nb = {b.nx, b.ny, b.nz}, nc = {c.nx, c.ny, c.nz};
    float2 ta = {a.u, a.v}, tb = {b.u, b.v}, tc = {c.u, c.v};
    float2 bc = h.triangle_barycentric_coord;
    float bz = 1 - bc.x - bc.y;
    float4x3 out = h.object_to_world_transform, in = h.world_to_object_transform;
    float3x3 nm = transpose(float3x3(in[0], in[1], in[2]));

    float3 po = pa * bz + pb * bc.x + pc * bc.y;
    float3 ng = cross(pb - pa, pc - pa);
    float3 no = na * bz + nb * bc.x + nc * bc.y;
    if (dot(ng, no) < 0) ng = -ng;
    bool printed = it.refs.w & ITEM_PRINTED; // straight onto the front, not wrapped around the edges
    s.uv = printed ? po.xy : ta * bz + tb * bc.x + tc * bc.y;

    s.ng = normalize(nm * ng);
    s.back = dot(s.ng, d) > 0;
    float side = s.back ? -1 : 1;
    s.ng *= side;
    s.n = normalize(nm * no) * side;
    // Push the point out to the curved surface the triangle stands for, so a round thing's own
    // facets don't shade it near the edge of its shadow (Hanika 2021).
    float3 ka = po - pa, kb = po - pb, kc = po - pc;
    ka -= min(0.0, dot(ka, na) * side) * side * na; kb -= min(0.0, dot(kb, nb) * side) * side * nb; kc -= min(0.0, dot(kc, nc) * side) * side * nc;
    float3 pushed = po + bz * ka + bc.x * kb + bc.y * kc;
    s.p = out * float4(pushed, 1);
    s.on = out * float4(po, 1);

    float3 e1 = pb - pa, e2 = pc - pa;
    float2 d1 = tb - ta, d2 = tc - ta;
    float det = d1.x * d2.y - d1.y * d2.x;
    float3 to = abs(det) > 1e-14 ? (e1 * d2.y - e2 * d1.y) / det : e1;
    float3 bo = abs(det) > 1e-14 ? (e2 * d1.x - e1 * d2.x) / det : e2;
    if (printed) { to = float3(1, 0, 0); bo = float3(0, 1, 0); }
    float3 T = float3x3(out[0], out[1], out[2]) * to, B = float3x3(out[0], out[1], out[2]) * bo;
    float metre = length(T); // world length of one uv unit
    float2 gx = 0, gy = 0, shift = 0;
    if (near_) {
        float tt = dot(T, T), tb_ = dot(T, B), bb = dot(B, B), e = max(tt * bb - tb_ * tb_, 1e-20), lead = dot(s.p - o, s.ng);
        #define UV_AT(dir) ({ float3 r_ = o + dir * (lead / min(dot(dir, s.ng), -1e-4)) - s.p; float x_ = dot(r_, T), y_ = dot(r_, B); float2((bb * x_ - tb_ * y_) / e, (tt * y_ - tb_ * x_) / e); })
        shift = UV_AT(near_->mid);
        gx = (UV_AT(near_->right) - shift) * near_->blur;
        gy = (UV_AT(near_->down) - shift) * near_->blur;
    }
    T = T - s.n * dot(T, s.n);
    if (dot(T, T) < 1e-12) basis(s.n, T, B); else { T = normalize(T); float3 q = cross(s.n, T); B = dot(q, B) < 0 ? -q : q; }

    float foot = spread / max(abs(dot(d, s.n)), 0.15); // size of the ray's footprint in metres

    float3 tint = tinted(w.bodies[s.body].tint);
    s.base = m.base.rgb * tint; s.metal = m.base.w;
    s.rough = m.spec.x; s.diffuse = m.spec.y; s.ior = m.spec.z;
    s.coat = m.coat.x; s.coat_rough = m.coat.y;
    s.fuzz = m.fuzz.rgb; s.fuzz_w = m.fuzz.w; s.fuzz_r = m.misc.x;
    s.sss = m.misc.y; s.trans = m.misc.z; s.glow = m.glow.rgb * tint; s.absorb = m.absorb.rgb;
    s.thin = it.refs.w & ITEM_THIN; s.catcher = it.refs.w & ITEM_CATCHER;
    s.nc = s.n;
    float2 uv = s.uv * m.uv.xy + m.uv.zw;
    float grow = max(abs(m.uv.x), 1e-9) / max(metre, 1e-9);

    if (m.maps.y) {
        const device Recipe &r = w.recipes[m.maps.y];
        float lod = log2(max(foot * grow * r.color.get_width(), 1e-6));
        float4 c4 = r.color.sample(tile_smp, uv, level(lod));
        float4 x4 = r.extra.sample(tile_smp, uv, level(lod));
        s.base *= c4.rgb; s.rough = saturate(s.rough * c4.a * 2);
        s.metal *= x4.x;
        s.base *= mix(1.0, x4.y, 0.6);
        s.coat_rough = saturate(s.coat_rough * x4.z * 2);
        s.fuzz_w *= x4.w > 0 ? x4.w : 1;
        float2 k = r.slope.sample(tile_smp, uv, level(lod)).xy * m.absorb.w;
        float2 kc4 = mix(k, r.coat.sample(tile_smp, uv, level(lod)).xy * m.absorb.w, saturate(m.coat.w));
        kc4 = r.coat.get_width() > 1 ? kc4 * m.coat.w : k * m.coat.w;
        float3 base_n = s.n;
        s.n = normalize(base_n - T * k.x - B * k.y);
        s.nc = normalize(base_n - T * kc4.x - B * kc4.y);
    }
    if (m.maps.x) {
        texture2d<float> t = w.pics[m.maps.x].t;
        float lod = log2(max(foot * grow * t.get_width(), 1e-6));
        float4 c4 = near_ ? t.sample(tile_smp, uv + shift * m.uv.xy, gradient2d(gx * m.uv.xy, gy * m.uv.xy)) : t.sample(tile_smp, uv, level(lod));
        s.base = mix(s.base, srgb_decode(c4.a > 0 ? c4.rgb / c4.a : c4.rgb), c4.a);
    }
    if (m.maps.z) { // glTF: roughness in green, metal in blue
        texture2d<float> t = w.pics[m.maps.z].t;
        float4 c4 = t.sample(tile_smp, uv, level(log2(max(foot * grow * t.get_width(), 1e-6))));
        s.rough *= c4.g; s.metal *= c4.b;
    }
    if (m.maps.w) {
        texture2d<float> t = w.pics[m.maps.w].t;
        float3 k = t.sample(tile_smp, uv, level(log2(max(foot * grow * t.get_width(), 1e-6)))).xyz * 2 - 1;
        s.n = normalize(s.n * max(k.z, 0.05) + T * k.x * m.absorb.w - B * k.y * m.absorb.w);
        s.nc = s.n;
    }
    if (SHADES && m.live.x) {
        const device float *u = w.dials + m.live.y;
        Spot q = {po, normalize(no), s.on, s.uv, foot, u[0], u + 1, s.body - m.live.z};
        Look k = {s.base, s.rough, s.metal, s.coat, s.glow};
        film_surface(m.live.x, k, q);
        s.base = max(k.color, 0.0); s.rough = saturate(k.rough); s.metal = saturate(k.metal); s.coat = saturate(k.coat); s.glow = max(k.glow, 0.0);
        if (depth < 2 && m.absorb.w != 0) {
            // How the height changes along two directions on the surface.
            float e = max(foot, 2e-5), h0 = film_bump(m.live.x, q), rise[2];
            float3 way[2];
            basis(s.n, way[0], way[1]);
            float3x3 back = float3x3(in[0], in[1], in[2]);
            float3 du = float3x3(out[0], out[1], out[2]) * to, dv = float3x3(out[0], out[1], out[2]) * bo;
            float uu = dot(du, du), uv_ = dot(du, dv), vv = dot(dv, dv), area = max(uu * vv - uv_ * uv_, 1e-24);
            for (int k = 0; k < 2; k++) {
                Spot r = q;
                float x = dot(way[k], du), y = dot(way[k], dv);
                r.p += back * way[k] * e; r.world += way[k] * e;
                r.uv += float2(vv * x - uv_ * y, uu * y - uv_ * x) / area * e;
                rise[k] = (film_bump(m.live.x, r) - h0) / e * m.absorb.w;
            }
            float3 k = way[0] * rise[0] + way[1] * rise[1];
            s.nc = normalize(s.nc - k * m.coat.w);
            s.n = normalize(s.n - k * side);
        }
    }
    if (m.more.x) {
        texture2d<float> t = w.pics[m.more.x].t;
        float lod = depth ? 4 : log2(max(foot * grow * t.get_width(), 1e-6)) - 0.5;
        float4 c4 = near_ ? t.sample(pics_smp, uv + shift, gradient2d(gx, gy)) : t.sample(pics_smp, uv, level(max(lod, 0.0)));
        // On an HDR screen its white must not glare, however bright the camera's exposure makes the rest.
        if (HDR && !depth) s.glow += view_hdr_inverse(srgb_decode(c4.rgb)) / max(w.f.size.w, 1.0) * m.glow.w;
        else s.glow += view_inverse(srgb_decode(c4.rgb)) * m.glow.w;
    }
    // Nothing real is evenly polished: handling and wear shift the roughness by a few per cent.
    float wear = m.misc.w;
    if (wear > 0 && depth < 2) {
        float3 q = po * 38 + 17.3;
        float k = noise3(q) * 0.55 + noise3(q * 2.7) * 0.3 + noise3(q * 7.9) * 0.15 - 0.5;
        s.rough *= 1 + wear * 0.9 * k;
        s.coat_rough = saturate(s.coat_rough + wear * 0.09 * max(k + 0.1, 0.0));
    }
    if (s.back && !s.thin && s.trans < 0.5) s.glow = 0;
    if (s.back && m.more.z) s.glow = 0;

    // Keep the shading normal on the viewer's side.
    float vn = -dot(d, s.n);
    if (vn < 0.02) s.n = normalize(s.n - d * (0.02 - vn));
    vn = -dot(d, s.nc);
    if (vn < 0.02) s.nc = normalize(s.nc - d * (0.02 - vn));
    s.t = normalize(T - s.n * dot(T, s.n));
    s.b = cross(s.n, s.t);

    float al = max(sq(saturate(s.rough)), 0.0012), an = m.tint.w;
    s.ax = al * sqrt(2 / (1 + sq(1 - abs(an))));
    s.ay = (1 - abs(an)) * s.ax;
    s.ay = max(s.ay, 0.0012);
    if (an < 0) { float q = s.ax; s.ax = s.ay; s.ay = q; }
    s.ca = max(sq(s.coat_rough), 0.0006);
    float r0 = sq((s.ior - 1) / (s.ior + 1)) * m.spec.w;
    s.f0 = mix(r0 * m.tint.rgb, s.base, s.metal);
    s.coat_f0 = sq((m.coat.z - 1) / (m.coat.z + 1));
    s.deep = DEEP ? m.deep.rgb : 0;
    s.film = RAINBOW ? m.deep.w : 0;
    s.prism = RAINBOW ? m.prism.x : 0;
    if (s.film > 0) s.f0 = filmed(clamp(-dot(d, s.n), 0.02, 1.0), s.film, s.f0);
    return s;
}

static float3 lift(float3 p, float3 n) {
    float e = 2e-6 + 6e-7 * max3(abs(p.x), abs(p.y), abs(p.z));
    return p + n * e * 4;
}

static Hit cast(constant World &w, ray r, uint mask, bool any) {
    Tracer t;
    t.assume_geometry_type(geometry_type::triangle);
    t.force_opacity(forced_opacity::opaque);
    t.accept_any_intersection(any);
    return t.intersect(r, w.accel, mask);
}

// How much light gets from p toward d. Glass tints it instead of blocking it.
static float3 reach(constant World &w, float3 p, float3 d, float far) {
    ray r(p, d, 0, far);
    if (cast(w, r, SEE_SHADOW, true).type != intersection_type::none) return 0;
    float3 pass = 1;
    if (!(w.f.seed.w & FRAME_GLASS)) return pass;
    for (int k = 0; k < 6; k++) {
        Hit h = cast(w, r, SEE_GLASS, false);
        if (h.type == intersection_type::none) break;
        Body b = w.bodies[h.instance_id];
        pass *= sqrt(w.items[b.item].matter.base.rgb * tinted(b.tint)) * 0.94;
        r.min_distance = h.distance + 2e-6;
        if (r.min_distance >= far) break;
    }
    return pass;
}

// --- fog ------------------------------------------------------------------------------------

// Clouds finer than `size`, in clumps, are left out.
static float clumps(constant Frame &f, float3 p, float size) { return mix(1.0, saturate(1 + 2.2 * fbm((p - f.cloud.xyz) * f.cloud.w, size)), f.mist.w); }
static float fog_level(constant Frame &f, float3 p) { return f.fog.w * exp(-max(p.y - f.mist.x, 0.0) * f.mist.y); }
static float fog_at(constant Frame &f, float3 p) { return fog_level(f, p) * (f.mist.w > 0 ? clumps(f, p, 0.1) : 1); }
static bool fog_even(constant Frame &f) { return f.mist.y == 0 && f.mist.w == 0; }

// The clumps in a box around the camera, as far as the fog reaches, without the finest wisps: those even
// out along a ray.
kernel void fog_clouds(uint3 at [[thread_position_in_grid]], constant World &w [[buffer(0)]], texture3d<float, access::write> out [[texture(0)]]) {
    float3 p = w.eyes[0].at.xyz + ((float3(at) + 0.5) / out.get_width() * 2 - 1) * w.f.around.z;
    out.write(clumps(w.f, p, 0.2), at);
}
constexpr sampler fog_smp(filter::linear, address::clamp_to_edge);

// How much of it lies along a ray. Even fog has an answer; clouds are felt out in a few places.
static float fog_along(constant World &w, float3 o, float3 d, float far, float jitter) {
    constant Frame &f = w.f;
    far = min(far, f.around.z);
    if (fog_even(f)) return f.fog.w * far;
    float sum = 0;
    const int STEPS = 5;
    for (int k = 0; k < STEPS; k++) {
        float3 p = o + d * far * (float(k) + jitter) / STEPS;
        sum += fog_level(f, p) * (f.mist.w > 0 ? w.clouds.sample(fog_smp, (p - w.eyes[0].at.xyz) / f.around.z * 0.5 + 0.5).x : 1);
    }
    return sum * far / STEPS;
}

struct View { float3 at, right, up, back; float tan, lens, focus; };
static View view_at(constant World &w, float time) {
    uint keys = w.f.count.y;
    float kt = time * float(keys - 1);
    uint k0 = min(uint(kt), keys - 1), k1 = min(k0 + 1, keys - 1);
    kt -= float(k0);
    float4 at = mix(w.eyes[k0].at, w.eyes[k1].at, kt), right = mix(w.eyes[k0].right, w.eyes[k1].right, kt);
    float4 up = mix(w.eyes[k0].up, w.eyes[k1].up, kt), back = mix(w.eyes[k0].back, w.eyes[k1].back, kt);
    return {at.xyz, right.xyz, up.xyz, back.xyz, at.w, right.w, up.w};
}

// Every sample looks through the same fog in front of the camera, so it is added up once for each dispatch:
// for a pixel in 8 x 8, at depths that lie closer together near the camera.
kernel void fog_ahead(uint2 px [[thread_position_in_grid]], constant World &w [[buffer(0)]], texture3d<float, access::write> out [[texture(0)]]) {
    constant Frame &f = w.f;
    View e = view_at(w, f.ground.w + 0.5 * f.back.w);
    float2 at = ((float2(px) + 0.5) / float2(out.get_width(), out.get_height()) * 2 - 1) * float2(f.size.z, -1) * e.tan;
    float3 d = normalize(at.x * e.right + at.y * e.up - e.back);
    float sum = 0, from = 0, off = fract(0.5 + 0.618034 * float(f.seed.y / max(f.seed.z, 1u))); // elsewhere each time
    uint n = out.get_depth();
    for (uint k = 0; k < n; k++) {
        float to = f.around.z * sq((float(k) + 0.5) / n);
        sum += (to - from) * fog_at(f, e.at + d * mix(from, to, off));
        from = to;
        out.write(sum, uint3(px, k));
    }
}
static float fog_ahead_of(constant World &w, float2 at, float far) {
    far = min(far, w.f.around.z);
    if (fog_even(w.f)) return w.f.fog.w * far;
    return w.ahead.sample(fog_smp, float3(at / w.f.size.xy, sqrt(far / w.f.around.z))).x;
}

static float onward(float g, float c) { return (1 - g * g) / (4 * PI * pow(max(1 + g * g - 2 * g * c, 1e-3), 1.5)); }

// Light the fog sends toward the eye, from one place along the ray. The place is picked by how much
// fog there is before it, or close to a lamp, where the light changes fastest. `at`: the place in the
// picture, for a ray straight from the camera.
static float3 fog_light(constant World &w, thread Rand &q, float3 o, float3 d, float far, bool straight, float2 at_) {
    constant Frame &f = w.f;
    far = min(far, f.around.z);
    float2 u = q.two(), v = q.two(), c = q.two();
    float thick = f.fog.w, all = 1 - exp(-thick * far);
    uint near_ = 0, glows = GLOWS ? min(f.pace.z, uint(GLOW_MOST)) : 0;
    for (uint i = 0; i < f.count.x; i++) near_ += uint(w.lamps[i].at.w) != LAMP_SUN;
    near_ += glows;
    #define FOCUS(i, at_) float3 at_; if (i < glows) at_ = w.glows[i].o.xyz; else { uint k_ = i - glows; for (uint j_ = 0; j_ < f.count.x; j_++) if (uint(w.lamps[j_].at.w) != LAMP_SUN && k_-- == 0) at_ = w.lamps[j_].at.xyz; }
    float t;
    if (near_ && u.y < 0.5) {
        uint pick = min(uint(u.y * 2 * near_), near_ - 1);
        FOCUS(pick, at)
        float mid = dot(at - o, d), off = max(length(at - o - d * mid), 1e-3), a = atan(-mid / off), b = atan((far - mid) / off);
        t = clamp(mid + off * tan(mix(a, b, u.x)), 0.0, far);
    } else t = -log(1 - u.x * all) / thick;
    float pdf = thick * exp(-thick * t) / all;
    if (near_) {
        float sum = 0;
        for (uint i = 0; i < near_; i++) {
            FOCUS(i, at)
            float mid = dot(at - o, d), off = max(length(at - o - d * mid), 1e-3), a = atan(-mid / off), b = atan((far - mid) / off);
            sum += off / ((b - a) * (off * off + sq(t - mid)));
        }
        pdf = 0.5 * pdf + 0.5 * sum / near_;
    }
    float3 p = o + d * t;
    float here = fog_at(f, p);
    if (here <= 0) return 0;

    float total = 0, roll = c.x, mine = 0, reach_ = 0;
    float3 light = 0, to = 0;
    #define OFFER(a, times) do { if (a.pdf > 0) { float3 l_ = a.light / (a.pdf * (times)) * onward(f.mist.z, dot(a.d, d)); float k_ = luma(l_); if (k_ > 0) { \
        total += k_; float chance_ = k_ / total; if (roll < chance_) { light = l_; to = a.d; reach_ = a.far; mine = k_; roll /= chance_; } else roll = (roll - chance_) / (1 - chance_); } } } while (0)
    for (uint i = 0; i < f.count.x; i++) { Aim a = lamp_aim(w, w.lamps[i], p, fract(v + float2(i * 0.7548777, i * 0.5698403))); OFFER(a, 1); }
    if (GLOWS) for (uint i = 0; i < glows; i++) {
        uint which = i;
        if (f.pace.z > GLOW_MOST) which = min(uint(fract(c.y + float(i) / GLOW_MOST) * f.pace.z), f.pace.z - 1);
        Aim a = glow_aim(w, w.glows[which], p, fract(v + float2((i + f.count.x) * 0.7548777, (i + f.count.x) * 0.5698403)));
        OFFER(a, f.pace.z > GLOW_MOST ? float(GLOW_MOST) / f.pace.z : 1);
    }
    Aim wide = {0, 1e9, 1 / (4 * PI), 0};
    if (AROUND) wide = around_aim(w, fract(v + 0.37));
    else { float2 e = fract(v + 0.37); float z = 1 - 2 * e.x, r = sqrt(max(0.0, 1 - z * z)); wide.d = float3(r * cos(2 * PI * e.y), z, r * sin(2 * PI * e.y)); wide.light = sky(f, wide.d); }
    OFFER(wide, 1);
    if (total <= 0) return 0;
    float3 open = reach(w, p, to, reach_ * 0.9999) * exp(-fog_along(w, p, to, reach_, c.y));
    return f.fog.rgb * here * exp(-(straight ? fog_ahead_of(w, at_, t) : fog_along(w, o, d, t, c.y))) * light * open * total / mine / pdf;
}

static float fresnel(float c, float eta) { // eta: outside over inside, along the ray
    float g = 1 - eta * eta * (1 - c * c);
    if (g <= 0) return 1;
    g = sqrt(g);
    float a = (eta * c - g) / (eta * c + g), b = (c - eta * g) / (c + eta * g);
    return 0.5 * (a * a + b * b);
}

// --- one frame's worth of light ---------------------------------------------------------------

struct Sums { float4 diff, spec, clean, albedo, gloss, normal, lit_albedo, lit_gloss; float3 catcher; float catch_cover, heft; float4 fog; };

// One of every few, alternately early and late among them, so what moves is lit over the whole shutter
static bool gathers(constant Frame &f, uint n) {
    uint mine = n / f.pace.x;
    return n == min(mine * f.pace.x + (f.pace.x > 1 ? 1 + mine % 2 : 0), f.count.z - 1);
}

// Follows sample `n`. One that only looks (`LOOK`) is compiled by itself, without all that light needs.
// It answers true, having added nothing, when it meets something clear: that takes a full one.
template <bool LOOK> static bool path(constant World &w, uint2 px, uint n, thread Sums &z) {
    constant Frame &f = w.f;
    uint morton = spread(px.x) | spread(px.y) << 1, mine = n / f.pace.x;
    bool gather = !LOOK && gathers(f, n);
    Rand q = {morton * f.count.z + n, f.seed.x, 0};
    float2 u0 = q.two(), u1 = q.two(), u2 = q.two();
    // A Gaussian pixel: crisp, with no ringing on hard edges.
    float r = 0.47 * sqrt(-2 * log(1 - u0.x * 0.989));
    float2 at = float2(px) + 0.5 + r * float2(cos(2 * PI * u0.y), sin(2 * PI * u0.y));
    float time = f.ground.w + u2.x * f.back.w; // this dispatch's share of the shutter

    View eye = view_at(w, time);
    float2 ndc = float2(at.x / f.size.x * 2 - 1, 1 - at.y / f.size.y * 2) * float2(f.size.z, 1) * eye.tan;
    float3 dir = ndc.x * eye.right + ndc.y * eye.up - eye.back; // unit distance along the axis
    q = {morton * f.pace.y + mine, f.seed.x, 8};
    // Lamps are asked directly, so light by way of other things needs only half as many samples. The
    // whole neighbourhood takes the same ones, which keeps the GPU's lanes full.
    bool halve = f.pace.y > 1, follow = !halve || mine % 2 == 0;
    Rand bend = {morton * max(f.pace.y / 2, 1u) + (halve ? mine / 2 : mine), f.seed.x, follow ? 60u : 61u};
    float2 lens = disk(u1) * eye.lens;
    if (OVAL) lens.x *= 1 - f.veil.w; // an anamorphic lens's opening is an oval
    float3 o = eye.at + lens.x * normalize(eye.right) + lens.y * normalize(eye.up);
    float3 d = normalize(eye.at + dir * eye.focus - o);

    float cone = 2 * eye.tan / f.size.y; // footprint per metre travelled
    float width = 0;
    float air = 1, gone = 0;               // how much of what is seen gets through the fog; metres travelled
    bool clear = true;                     // only glass so far
    float3 thr = 1, thr_d = 0, thr_s = 0; // after the first hit, split by how it left the surface
    float last = -1;                       // chance of the last bounce; below 0 lights count in full
    float hue = -1;                        // where in the rainbow, once glass has split the light
    float aimed = 0, sought = 0;           // share of bounces aimed at what glows, and how far this one's target is
    bool first = true, soft = false;
    float3 inside = 0;
    uint mask = SEE_CAMERA;
    float limit = f.sky.w;

    uint through = 0; // clear surfaces crossed; the first few are free, or a drinking glass would use up every bounce
    for (uint depth = 0; depth < f.count.w; depth++) {
        float2 ub = first ? bend.two() : q.two(), ul = q.two(), uc = q.two();
        // After a soft bounce glass stops bending light; `reach` treats it the same way.
        ray r4(o, d, 0, 1e6);
        uint see = first ? SEE_CAMERA : soft ? SEE_LIGHT : (SEE_LIGHT | SEE_GLASS);
        (void)mask;
        Hit h = cast(w, r4, see, false);
        float far = h.type == intersection_type::none ? 1e9 : h.distance;
        if (AIMS && aimed > 0) {
            if (sought > 0 && abs(far - sought) > sought * 1e-3) break; // something else is in the way: that is the other bounces' to find
            // Two ways led here; divide by the chance of either.
            float blind = last * (1 - aimed);
            last = blind;
            if (h.type != intersection_type::none && w.picks[h.instance_id] > 0) last += aimed * w.picks[h.instance_id] / min(float(f.pace.z), float(GLOW_MOST)) * glow_pdf(w, h, d);
            thr /= last;
            aimed = 0;
        }

        #define ADD(L) do { float3 c_ = (L); if (first) { z.clean.rgb += thr * c_; } else { float m_ = max3(c_.r * thr.r, c_.g * thr.g, c_.b * thr.b); \
            float cap_ = depth > 1 ? limit : limit * 4; if (m_ > cap_) c_ *= cap_ / m_; z.diff.rgb += thr_d * thr * c_; z.spec.rgb += thr_s * thr * c_; } } while (0)

        // Lamps stand in the way of bounced rays; the camera only sees them when asked to.
        int hit_lamp = -1;
        float2 lamp_uv = 0;
        float lamp_pdf = 0;
        for (uint k = 0; k < f.count.x; k++) {
            constant Lamp &l = w.lamps[k];
            if (l.more.y || (first && !l.more.z)) continue;
            float2 uv; float pdf;
            float t = lamp_hit(l, o, d, uv, pdf);
            if (t > 0 && t < far) { far = t; hit_lamp = int(k); lamp_uv = uv; lamp_pdf = pdf; }
        }
        if (FOG && !soft) { // on the way to the camera; light that has bounced is close to home
            float end = hit_lamp >= 0 ? far : h.type == intersection_type::none ? 1e9 : h.distance, foggy = min(end, max(f.around.z - gone, 0.0));
            gone += end;
            Rand mist = {q.index, f.seed.x, 120 + 4 * through};
            if (!LOOK && clear && foggy > 0) { // behind glass every sample gathers
                if (gather || !first) { float3 c_ = thr * fog_light(w, mist, o, d, foggy, first, at); float l_ = luma(c_); z.fog += float4(c_, l_ * l_); }
            }
            float left = exp(-(first ? fog_ahead_of(w, at, foggy) : fog_along(w, o, d, foggy, mist.two().x)));
            thr *= left;
            if (first) air *= left;
            if (first && end > 1e8 && !(f.seed.w & FRAME_SKY)) z.clean.a += 1 - left;
        }
        if (hit_lamp >= 0) {
            float weight = last < 0 ? 1 : last / (last + lamp_pdf);
            ADD(lamp_light(w, w.lamps[hit_lamp], lamp_uv) * beam(w.lamps[hit_lamp], d) * weight);
            if (first) z.clean.a += 1;
            break;
        }
        if (h.type == intersection_type::none) {
            if (first) {
                if (f.seed.w & FRAME_SKY) z.clean += float4(thr * far_light(w, d, 0), 1);
                z.normal.w += 1e3;
            } else {
                float3 far_ = far_light(w, d, soft ? 0.25 : 0);
                if (AROUND && last >= 0) far_ *= last / (last + around_pdf(w, d));
                ADD(far_);
            }
            break;
        }

        width += cone * h.distance;
        // Out of focus, the lens blurs textures and screens anyway: start from a softer copy, for less noise.
        Patch patch;
        if (first) {
            float2 px1 = 2 / f.size.xy * float2(f.size.z, 1) * eye.tan;
            float2 c = float2((float(px.x) + 0.5) * px1.x - f.size.z * eye.tan, eye.tan - (float(px.y) + 0.5) * px1.y);
            float3 mid = eye.at + (c.x * eye.right + c.y * eye.up - eye.back) * eye.focus - o;
            patch = {mid, mid + eye.right * px1.x * eye.focus, mid - eye.up * px1.y * eye.focus, 1};
        }
        float haze = first ? 0.7 * eye.lens * abs(h.distance * dot(d, -eye.back) - eye.focus) / eye.focus : 0;
        if (first) patch.blur = max(0.9, haze / width);
        Surf s = surface(w, h, o, d, max(width, haze), depth, first ? &patch : nullptr);
        float3 v = -d;
        if (any(inside > 0)) thr *= exp(-inside * h.distance);

        if (s.catcher) {
            if (!first) { // to everything else it is a mid-grey floor
                s.base = 0.3; s.metal = 0; s.trans = 0; s.coat = 0; s.fuzz_w = 0; s.glow = 0; s.f0 = 0;
            } else if (!gather) {
                z.catch_cover += air;
                z.clean.a += 1 - air;
                z.normal += float4(s.n, h.distance);
                return false;
            } else {
                // Light that would arrive, and light that does. Their ratio is the shadow.
                float3 p = lift(s.p, s.ng);
                float full = 0, got = 0;
                for (uint k = 0; k < f.count.x; k++) {
                    if (w.lamps[k].more.y) continue;
                    Aim a = lamp_aim(w, w.lamps[k], p, fract(ul + float2(k * 0.7548777, k * 0.5698403)));
                    if (a.pdf <= 0) continue;
                    float c = luma(a.light) * saturate(dot(a.d, s.n)) / a.pdf / PI;
                    if (c <= 0) continue;
                    full += c;
                    got += c * luma(reach(w, p, a.d, a.far * 0.9999));
                }
                if (GLOWS) for (uint i = 0; i < min(f.pace.z, uint(GLOW_MOST)); i++) {
                    uint which = i;
                    float times = 1;
                    if (f.pace.z > GLOW_MOST) { which = min(uint(fract(uc.x + float(i) / GLOW_MOST) * f.pace.z), f.pace.z - 1); times = float(f.pace.z) / GLOW_MOST; }
                    Aim a = glow_aim(w, w.glows[which], p, fract(ul + float2((i + f.count.x) * 0.7548777, (i + f.count.x) * 0.5698403)));
                    if (a.pdf <= 0) continue;
                    float c = luma(a.light) * saturate(dot(a.d, s.n)) / a.pdf / PI * times;
                    if (c <= 0) continue;
                    full += c;
                    got += c * luma(reach(w, p, a.d, a.far * 0.9999));
                }
                float2 e = disk(ub);
                float3 l = e.x * s.t + e.y * s.b + sqrt(max(0.0, 1 - dot(e, e))) * s.n;
                float c = luma(far_light(w, l, 0.4));
                full += c;
                got += c * luma(reach(w, p, l, 1e6));
                z.catcher += float3(got, full, got * got);
                z.catch_cover += air;
                z.clean.a += 1 - air;
                z.normal += float4(s.n, h.distance);
                return false;
            }
        }

        if (LOOK && s.trans > 0.5) return true;
        if (any(s.glow > 0)) {
            float weight = 1;
            uint which = w.items[s.item].matter.more.z;
            if (last >= 0 && which) {
                float2 uv; float pdf;
                if (lamp_hit(w.lamps[which - 1], o, d, uv, pdf) > 0) weight = last / (last + pdf);
            } else if (GLOWS && last >= 0 && w.picks[s.body] > 0) weight = last / (last + w.picks[s.body] * glow_pdf(w, h, d));
            ADD(s.glow * weight);
        }

        Shares k = shares(s, v);
        if (first) {
            z.clean.a += 1;
            z.albedo.rgb += k.diff_albedo;
            z.gloss += float4(s.trans > 0.5 ? float3(1) : k.spec_albedo, min(s.coat > 0.05 ? s.coat_rough : s.rough, s.rough));
            z.normal += float4(s.n, h.distance);
            bool clear = s.trans > 0.5;
            if (LOOK || (!gather && !clear)) return false;
            // What shows through glass has no guides to denoise it by, so there every sample gathers.
            float part = clear ? 1.0 / f.pace.x : 1;
            if (clear) { q = {morton * f.count.z + n, f.seed.x, 90}; ub = q.two(); ul = q.two(); uc = q.two(); thr *= part; z.heft = f.pace.x; }
            z.lit_albedo += float4(k.diff_albedo, 1) * part;
            z.lit_gloss += float4(clear ? float3(1) : k.spec_albedo, 0) * part;
        }

        // Light that goes in wanders until it comes out somewhere else, and is lit from there. (Random walk
        // after Chiang et al. 2016.)
        if (DEEP && max3(s.deep.r, s.deep.g, s.deep.b) > 0 && depth < 2 && k.diff > 0) {
            Rand r = {q.index, f.seed.x, 200 + 100 * depth};
            if (r.two().x >= k.diff) { thr /= 1 - k.diff; s.base = 0; k = shares(s, v); }
            else {
                float3 A = min(k.diff_albedo / max((1 - luma(k.spec_albedo)), 0.1), 0.99), keep = 1 - exp(-5.09406 * A + 2.61188 * A * A - 4.31805 * A * A * A);
                float3 way = 1.9 - A + 3.5 * (A - 0.8) * (A - 0.8), thick = 1 / max(s.deep * way, 1e-7), left = 1;
                float2 e = disk(r.two());
                d = normalize(e.x * s.t + e.y * s.b - sqrt(max(0.0, 1 - dot(e, e))) * s.n);
                if (dot(d, s.ng) > -0.01) d = -s.ng;
                o = lift(s.on, -s.ng);
                bool out = false;
                for (int n = 0; n < 64 && !out; n++) {
                    float3 odds = left * keep / max(dot(left * keep, float3(1)), 1e-9);
                    float2 x = r.two(), y = r.two();
                    float by = x.x < odds.r ? thick.r : x.x < odds.r + odds.g ? thick.g : thick.b, t = -log(1 - x.y) / by;
                    h = cast(w, ray(o, d, 0, t), SEE_DEEP, false);
                    out = h.type != intersection_type::none;
                    float3 pass = exp(-thick * (out ? h.distance : t));
                    if (out) left *= pass / max(dot(odds, pass), 1e-12);
                    else {
                        left *= keep * thick * pass / max(dot(odds, thick * pass), 1e-12);
                        o += d * t;
                        float z_ = 1 - 2 * y.x, w_ = sqrt(max(0.0, 1 - z_ * z_));
                        d = float3(w_ * cos(2 * PI * y.y), w_ * sin(2 * PI * y.y), z_);
                        float go = min(max3(left.r, left.g, left.b), 1.0);
                        if (n > 6) { if (r.two().x > go) break; left /= go; }
                    }
                }
                if (!out) return false;
                thr *= left * (1 - luma(k.spec_albedo)) / k.diff;
                s = surface(w, h, o, d, width, 2, nullptr);
                if (s.back) { s.ng = -s.ng; s.n = -s.n; s.p = s.on; }
                basis(s.n, s.t, s.b);
                s.nc = s.n; s.base = 1; s.f0 = 0; s.metal = s.trans = s.coat = s.fuzz_w = s.sss = 0; s.glow = 0; s.diffuse = 0;
                v = s.n;
                k = {0, 0, 1, float3(1), float3(0)};
            }
        }

        // Clear things bend light instead of scattering it.
        if (s.trans > 0 && uc.x < s.trans * (1 - s.metal)) {
            float3 V = to_local(v, s);
            float3 m = ggx_sample(normalize(float3(V.xy, max(V.z, 0.01))), s.ax, s.ay, ub);
            float3 mw = normalize(m.x * s.t + m.y * s.b + m.z * s.n);
            float ior = s.ior;
            if (RAINBOW && s.prism > 0 && !s.thin) {
                // From the first bend on, a ray is of one colour.
                if (hue < 0) { hue = q.two().x; thr *= max(0.0, 1 - abs(2 * hue - float3(0, 1, 2))) * float3(4, 2, 4); }
                ior += s.prism * (hue - 0.5);
            }
            float eta = s.back ? ior : 1 / ior;
            float c = saturate(dot(v, mw));
            float F = fresnel(c, s.thin ? 1 / s.ior : eta);
            if (s.thin) F = 2 * F / (1 + F);
            float3 color = 1, sheen = 1;
            if (RAINBOW && s.film > 0 && F < 1) {
                sheen = filmed(max(c, 0.02), s.film, s.thin ? 0 : sq((ior - 1) / (ior + 1))); // a thin thing is all film: air behind it
                F = clamp(luma(sheen), 0.02, 0.98);
            }
            bool bounce = uc.y < F;
            float3 t = bounce || s.thin ? d : refract(d, mw, eta);
            if (dot(t, t) < 0.5) bounce = true;
            if (bounce) { d = reflect(d, mw); if (RAINBOW && s.film > 0 && uc.y < F) color = sheen / F; }
            else {
                d = normalize(t);
                if (!s.thin) inside = s.back ? float3(0) : s.absorb;
                color = s.thin ? s.base : sqrt(s.base);
                if (RAINBOW && s.film > 0) color *= (1 - sheen) / (1 - F);
            }
            // Going through starts on the triangle itself: from the curve it stands for, the ray would
            // meet the same triangle again and count as having gone in twice.
            bool up = dot(d, s.ng) > 0;
            o = up ? lift(s.p, s.ng) : lift(s.on, -s.ng);
            thr *= color;
            if (first) { thr_s = 1; thr_d = 0; first = false; }
            last = -1;
            if (through++ < 10) depth--;
            continue;
        }

        clear = false;
        float3 p = lift(s.p, s.ng);

        // Ask every lamp what it would add, then follow one shadow ray in proportion.
        float total = 0;
        float3 pick_d = 0, pick_diff = 0, pick_spec = 0;
        float pick_far = 0, pick_w = 0, roll = uc.x;
        if (s.trans > 0) roll = q.two().x;
        float share_ = AIMS && depth == 0 ? 0.01 * float(f.pace.w) * (k.diff + (s.rough > 0.25 ? k.spec : 0)) : 0; // of the bounces to come, how many head for what glows
        for (uint i = 0; i < f.count.x; i++) {
            constant Lamp &l = w.lamps[i];
            if (l.more.y == s.item + 1) continue;
            Aim a = lamp_aim(w, l, p, fract(ul + float2(i * 0.7548777, i * 0.5698403)));
            if (a.pdf <= 0) continue;
            #define ASK(a, times, also) do { \
            Scatter e = scatter(s, k, v, a.d); \
            if (e.pdf <= 0) break; \
            float3 light = a.light / (a.pdf * (times + also) + e.pdf * (1 - share_)); /* light/pdf, times its share against bounced rays */ \
            float3 dd = e.diff * light, ss = e.spec * light; \
            float ww = luma(dd + ss); \
            if (ww <= 0) break; \
            total += ww; \
            float chance = ww / total; \
            if (roll < chance) { pick_d = a.d; pick_far = a.far; pick_diff = dd; pick_spec = ss; pick_w = ww; roll /= chance; } \
            else roll = (roll - chance) / (1 - chance); } while (0)
            ASK(a, 1, 0);
        }
        if (GLOWS) for (uint i = 0; i < min(f.pace.z, uint(GLOW_MOST)); i++) {
            float2 u = fract(ul + float2((i + f.count.x) * 0.7548777, (i + f.count.x) * 0.5698403));
            uint which = i;
            if (f.pace.z > GLOW_MOST) { // too many to ask each: the brighter, the more often
                float at = (float(i) + fract(uc.x * 7.13 + uc.y)) / GLOW_MOST;
                uint lo = 0, hi = f.pace.z - 1;
                while (lo < hi) { uint mid = (lo + hi) / 2; if (w.glows[mid].y.w < at) lo = mid + 1; else hi = mid; }
                which = lo;
            }
            const device Glow &g = w.glows[which];
            Aim a = glow_aim(w, g, p, u);
            if (a.pdf > 0) ASK(a, g.x.w, share_ * g.x.w / min(float(f.pace.z), float(GLOW_MOST)));
        }
        if (AROUND) { Aim a = around_aim(w, fract(ul + float2(0.31, 0.73))); ASK(a, 1, 0); }
        if (total > 0) {
            float3 from = dot(pick_d, s.ng) > 0 ? p : lift(s.p, -s.ng);
            float3 open = reach(w, from, pick_d, pick_far * 0.9999);
            if (FOG) open *= exp(-fog_along(w, from, pick_d, pick_far, uc.y));
            if (any(open > 0)) {
                float3 g = open * total / pick_w;
                if (first) { z.diff.rgb += thr * pick_diff * g; z.spec.rgb += min(thr * pick_spec * g, limit * 8); }
                else ADD((pick_diff + pick_spec) * g);
            }
        }

        if (depth + 1 == f.count.w) { // stand in for all the light that would still follow
            if (!first) ADD((k.diff_albedo + k.spec_albedo) * far_light(w, s.n, 0.75) * 0.8);
            break;
        }
        float3 l;
        float pick = s.trans > 0 ? q.two().x : uc.y;
        bool seek = false;
        if (AIMS && share_ > 0) {
            float2 which = q.two(), u = q.two();
            if (which.x < share_) {
                uint n = f.pace.z, lo = min(uint(which.y * n), n - 1), hi = n - 1;
                if (n > GLOW_MOST) for (lo = 0; lo < hi;) { uint mid = (lo + hi) / 2; if (w.glows[mid].y.w < which.y) lo = mid + 1; else hi = mid; }
                Aim a = glow_aim(w, w.glows[lo], p, u);
                if (a.pdf <= 0) break;
                l = a.d; sought = a.far; seek = true;
            } else sought = 0;
            aimed = share_;
        }
        if (!seek && !sample_scatter(s, k, v, float3(ub, pick), l)) break;
        Scatter e = scatter(s, k, v, l);
        if (e.pdf <= 1e-9) break;
        if (AIMS && share_ > 0) { e.diff *= e.pdf; e.spec *= e.pdf; } // the chance is known once it lands
        if (first) { thr_d = e.diff / e.pdf; thr_s = e.spec / e.pdf; first = false; }
        else thr *= (e.diff + e.spec) / e.pdf;
        last = e.pdf;
        bool wide = seek || s.rough > 0.25 || pick >= k.coat + k.spec;
        if (depth == 0 && wide && halve) { if (!follow) break; thr *= z.heft > 1 ? float(f.count.z) / float(f.count.z / 8 * 4 + min(f.count.z % 8, 4u)) : float(f.pace.y) / float((f.pace.y + 1) / 2); }
        if (wide) soft = true;
        cone = max(cone, wide ? 0.12 : s.rough * 0.25);
        o = dot(l, s.ng) > 0 ? p : lift(s.p, -s.ng);
        d = l;
        if (depth >= 1) {
            float keep = clamp(max3(thr.r, thr.g, thr.b) * max(luma(thr_d + thr_s), 0.2) * 0.8, 0.05, 0.95);
            if (q.two().x > keep) break;
            thr /= keep;
        }
    }
    return false;
}

// One number for what a sample saw. How much it varies within a pixel says how unsure its edge is.
static float looks(float4 albedo, float4 gloss, float4 clean, float4 normal) {
    return luma(albedo.rgb + gloss.rgb + clean.rgb) + 0.3 * clean.a + dot(normal.xyz, float3(0.2, 0.3, 0.25));
}

static void add_samples(uint2 px, uint rounds, constant World &w, texture2d_array<float, access::read_write> sums, texture2d<float, access::read_write> catcher, texture2d<float, access::read_write> fog) {
    Sums z = {};
    float2 square = 0;
    float seen = 0, cover = 0;
    uint full = 0; // which of these, 32 at most, take more than a look
    for (uint n = 0; n < w.f.seed.z; n++) {
        if (!(rounds >> round_of(w.f.seed.y + n) & 1)) continue; // another time, or never
        float before = looks(z.albedo, z.gloss, z.clean, z.normal), covered = z.clean.a;
        if (gathers(w.f, w.f.seed.y + n) || path<true>(w, px, w.f.seed.y + n, z)) full |= 1u << n;
        else { seen += sq(looks(z.albedo, z.gloss, z.clean, z.normal) - before); cover += sq(z.clean.a - covered); }
    }
    for (; full; full &= full - 1) {
        float3 d0 = z.diff.rgb, s0 = z.spec.rgb;
        float before = looks(z.albedo, z.gloss, z.clean, z.normal), covered = z.clean.a;
        z.heft = 1;
        path<false>(w, px, w.f.seed.y + ctz(full), z);
        seen += sq(looks(z.albedo, z.gloss, z.clean, z.normal) - before);
        cover += sq(z.clean.a - covered);
        if (!all(isfinite(z.diff.rgb + z.spec.rgb))) { z.diff.rgb = d0; z.spec.rgb = s0; }
        square += z.heft * float2(sq(luma(z.diff.rgb - d0)), sq(luma(z.spec.rgb - s0)));
    }
    z.diff.a = square.x; z.spec.a = square.y; z.albedo.a = seen; z.lit_gloss.a = cover;
    bool start = w.f.place.w & ROUND_START;
    float4 all_[8] = {z.diff, z.spec, z.clean, z.albedo, z.gloss, z.normal, z.lit_albedo, z.lit_gloss};
    // Samples that only look leave half of them alone
    for (uint k = 0; k < 8; k++) if (start || any(all_[k] != 0)) sums.write(start ? all_[k] : all_[k] + sums.read(px, k), px, k);
    if (FOG) fog.write(start ? z.fog : z.fog + fog.read(px), px);
    if (w.f.seed.w & FRAME_CATCHER) {
        float4 c = float4(z.catcher.xy, z.catch_cover, z.catcher.z);
        catcher.write(start ? c : c + catcher.read(px), px);
    }
}

// The same for some of the four pixels of a 2 x 2. Which rounds they have first differs between them (see `turned`). One
// thread takes all four, one after the other, so those that are traced side by side do the same.
static void add_to_four(uint2 at, uint which, constant World &w, texture2d_array<float, access::read_write> sums, texture2d<float, access::read_write> catcher, texture2d<float, access::read_write> fog) {
    for (uint k = 0; k < 4; k++) {
        uint2 px = at * 2 + uint2(k % 2, k / 2);
        if (which >> k & 1 && px.x < sums.get_width() && px.y < sums.get_height()) add_samples(px, turned(w.f.place.w, k), w, sums, catcher, fog);
    }
}

kernel void trace(uint2 px [[thread_position_in_grid]], constant World &w [[buffer(0)]],
                  texture2d_array<float, access::read_write> sums [[texture(0)]], texture2d<float, access::read_write> catcher [[texture(1)]],
                  texture2d<float, access::read_write> fog [[texture(2)]]) {
    add_samples(px, ROUND_ALL, w, sums, catcher, fog);
}

// One round for every pixel: a thread for each 2 x 2.
kernel void trace_first(uint2 at [[thread_position_in_grid]], constant World &w [[buffer(0)]],
                        texture2d_array<float, access::read_write> sums [[texture(0)]], texture2d<float, access::read_write> catcher [[texture(1)]],
                        texture2d<float, access::read_write> fog [[texture(2)]]) {
    add_to_four(at, 15, w, sums, catcher, fog);
}

// More samples for the pixels in a list only (`more.metal` writes it).
kernel void trace_more(uint i [[thread_position_in_grid]], constant World &w [[buffer(0)]], const device uint *list [[buffer(1)]], constant uint &count [[buffer(2)]],
                       texture2d_array<float, access::read_write> sums [[texture(0)]], texture2d<float, access::read_write> catcher [[texture(1)]],
                       texture2d<float, access::read_write> fog [[texture(2)]]) {
    if (i < count) add_to_four(uint2(list[i] & 0x3FFF, list[i] >> 14 & 0x3FFF), list[i] >> 28, w, sums, catcher, fog);
}
