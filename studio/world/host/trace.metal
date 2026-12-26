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

struct MeshRef { const device Vertex *v; const device packed_uint3 *tri; const device Slot *slots; };
struct Pic { texture2d<float> t; };
struct Recipe { texture2d<float> color, slope, extra, coat; };

struct World {
    Accel accel;
    const device Item *items;
    const device MeshRef *meshes;
    constant Lamp *lamps;
    constant Eye *eyes;
    const device Pic *pics;
    const device Recipe *recipes;
    constant Frame &f;
    const device Glow *glows;
    const device float *picks; // per item: how many samples look for its light
    const device float *dials; // what the film's shaders are given, `DIALS` for each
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
    uint r = 0;
    for (uint v = 0x80000000u; i; i >>= 1, v ^= v >> 1) if (i & 1) r ^= v;
    return r;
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
    uint item;
    bool thin, back, catcher;
};

// Split-sum fit of how much GGX reflects in total (Karis): F0 * x + y.
static float2 env_fit(float rough, float nv) {
    float4 r = rough * float4(-1, -0.0275, -0.572, 0.022) + float4(1, 0.0425, 1.04, -0.04);
    float a = min(r.x * r.x, exp2(-9.28 * nv)) * r.x + r.y;
    return float2(-1.04, 1.04) * a + r.zw;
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

// The lamp a ray runs into before `far`, if any.
static float lamp_hit(constant Lamp &l, float3 o, float3 d, thread float2 &uv, thread float &pdf) {
    uint kind = uint(l.at.w);
    if (kind == LAMP_SUN) {
        if (dot(d, l.at.xyz) < l.ex.w) return -1;
        pdf = 1 / (2 * PI * (1 - l.ex.w));
        uv = 0;
        return 1e9;
    }
    if (kind == LAMP_SPHERE) {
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
    if (kind == LAMP_SUN || kind == LAMP_SPHERE) {
        float3 axis = l.at.xyz;
        float cm = l.ex.w, dist = 1e9;
        if (kind == LAMP_SPHERE) {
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
        a.far = dist; a.pdf = 1 / (2 * PI * (1 - cm)); a.light = l.color.rgb;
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
                    pa + b1 * e1 + b2 * e2, b0 * float2(va.u, va.v) + b1 * float2(vb.u, vb.v) + b2 * float2(vc.u, vc.v), a.far * 0.02, dials[0], dials + 1};
        Look k = {q.base.rgb, q.spec.x, q.base.w, q.coat.x, a.light};
        film_surface(q.live.x, k, at_);
        a.light = max(k.glow, 0.0);
    }
    return a;
}

// The chance `glow_aim` had of choosing the point a ray ran into.
static float glow_pdf(constant World &w, thread const Hit &h, float3 d) {
    const device MeshRef &m = w.meshes[w.items[h.instance_id].refs.x];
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

// --- from a hit to a surface ----------------------------------------------------------------

// What the lens sees around a sample: the same ray through the pixel's middle and through its
// neighbours'. Pictures are filtered over exactly that patch, so small type needs no extra samples.
struct Patch { float3 mid, right, down; float blur; };

static Surf surface(constant World &w, thread const Hit &h, float3 o, float3 d, float spread, uint depth, thread const Patch *near_) {
    Surf s;
    s.item = h.instance_id;
    const device Item &it = w.items[h.instance_id];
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

    s.base = m.base.rgb; s.metal = m.base.w;
    s.rough = m.spec.x; s.diffuse = m.spec.y; s.ior = m.spec.z;
    s.coat = m.coat.x; s.coat_rough = m.coat.y;
    s.fuzz = m.fuzz.rgb; s.fuzz_w = m.fuzz.w; s.fuzz_r = m.misc.x;
    s.sss = m.misc.y; s.trans = m.misc.z; s.glow = m.glow.rgb; s.absorb = m.absorb.rgb;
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
        Spot q = {po, normalize(no), s.on, s.uv, foot, u[0], u + 1};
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
        s.glow += view_inverse(srgb_decode(c4.rgb)) * m.glow.w;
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
        const device Matter &m = w.items[h.instance_id].matter;
        pass *= mix(float3(1), sqrt(m.base.rgb), 1.0) * 0.94;
        r.min_distance = h.distance + 2e-6;
        if (r.min_distance >= far) break;
    }
    return pass;
}

static float fresnel(float c, float eta) { // eta: outside over inside, along the ray
    float g = 1 - eta * eta * (1 - c * c);
    if (g <= 0) return 1;
    g = sqrt(g);
    float a = (eta * c - g) / (eta * c + g), b = (c - eta * g) / (c + eta * g);
    return 0.5 * (a * a + b * b);
}

// --- one frame's worth of light ---------------------------------------------------------------

struct Sums { float4 diff, spec, clean, albedo, gloss, normal, lit_albedo, lit_gloss; float2 catcher; float catch_cover, heft; };

static void path(constant World &w, uint2 px, uint n, thread Sums &z) {
    constant Frame &f = w.f;
    uint morton = spread(px.x) | spread(px.y) << 1;
    bool gather = n % f.pace.x == 0;
    Rand q = {morton * f.count.z + n, f.seed.x, 0};
    float2 u0 = q.two(), u1 = q.two(), u2 = q.two();
    // A Gaussian pixel: crisp, with no ringing on hard edges.
    float r = 0.47 * sqrt(-2 * log(1 - u0.x * 0.989));
    float2 at = float2(px) + 0.5 + r * float2(cos(2 * PI * u0.y), sin(2 * PI * u0.y));
    float time = f.ground.w + u2.x * f.back.w; // this dispatch's share of the shutter

    uint keys = f.count.y;
    float kt = time * float(keys - 1);
    uint k0 = min(uint(kt), keys - 1), k1 = min(k0 + 1, keys - 1);
    kt -= float(k0);
    float4 e0 = mix(w.eyes[k0].at, w.eyes[k1].at, kt), e1 = mix(w.eyes[k0].right, w.eyes[k1].right, kt);
    float4 e2 = mix(w.eyes[k0].up, w.eyes[k1].up, kt), e3 = mix(w.eyes[k0].back, w.eyes[k1].back, kt);
    float2 ndc = float2(at.x / f.size.x * 2 - 1, 1 - at.y / f.size.y * 2) * float2(f.size.z, 1) * e0.w;
    float3 dir = ndc.x * e1.xyz + ndc.y * e2.xyz - e3.xyz; // unit distance along the axis
    q = {morton * f.pace.y + n / f.pace.x, f.seed.x, 8};
    // Lamps are asked directly, so light by way of other things needs only half as many samples. The
    // whole neighbourhood takes the same ones, which keeps the GPU's lanes full.
    uint mine = n / f.pace.x;
    bool halve = f.pace.y > 1, follow = !halve || mine % 2 == 0;
    Rand bend = {morton * max(f.pace.y / 2, 1u) + (halve ? mine / 2 : mine), f.seed.x, follow ? 60u : 61u};
    float2 lens = disk(u1) * e1.w;
    float3 o = e0.xyz + lens.x * normalize(e1.xyz) + lens.y * normalize(e2.xyz);
    float3 d = normalize(e0.xyz + dir * e2.w - o);

    float cone = 2 * e0.w / f.size.y; // footprint per metre travelled
    float width = 0;
    float3 thr = 1, thr_d = 0, thr_s = 0; // after the first hit, split by how it left the surface
    float last = -1;                       // chance of the last bounce; below 0 lights count in full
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
        if (hit_lamp >= 0) {
            float weight = last < 0 ? 1 : last / (last + lamp_pdf);
            ADD(lamp_light(w, w.lamps[hit_lamp], lamp_uv) * weight);
            if (first) z.clean.a += 1;
            break;
        }
        if (h.type == intersection_type::none) {
            if (first) {
                if (f.seed.w & FRAME_SKY) z.clean += float4(sky(f, d), 1);
                z.normal.w += 1e3;
            } else ADD(sky(f, d));
            break;
        }

        width += cone * h.distance;
        // Out of focus, the lens blurs textures and screens anyway: start from a softer copy, for less noise.
        Patch patch;
        if (first) {
            float2 px1 = 2 / f.size.xy * float2(f.size.z, 1) * e0.w;
            float2 c = float2((float(px.x) + 0.5) * px1.x - f.size.z * e0.w, e0.w - (float(px.y) + 0.5) * px1.y);
            float3 mid = e0.xyz + (c.x * e1.xyz + c.y * e2.xyz - e3.xyz) * e2.w - o;
            patch = {mid, mid + e1.xyz * px1.x * e2.w, mid - e2.xyz * px1.y * e2.w, 1};
        }
        float haze = first ? 0.7 * e1.w * abs(h.distance * dot(d, -e3.xyz) - e2.w) / e2.w : 0;
        if (first) patch.blur = max(0.9, haze / width);
        Surf s = surface(w, h, o, d, max(width, haze), depth, first ? &patch : nullptr);
        float3 v = -d;
        if (any(inside > 0)) thr *= exp(-inside * h.distance);

        if (s.catcher) {
            if (!first) { // to everything else it is a mid-grey floor
                s.base = 0.3; s.metal = 0; s.trans = 0; s.coat = 0; s.fuzz_w = 0; s.glow = 0; s.f0 = 0;
            } else if (!gather) {
                z.catch_cover += 1;
                z.normal += float4(s.n, h.distance);
                return;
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
                float2 e = disk(ub);
                float3 l = e.x * s.t + e.y * s.b + sqrt(max(0.0, 1 - dot(e, e))) * s.n;
                float c = luma(sky(f, l));
                full += c;
                got += c * luma(reach(w, p, l, 1e6));
                z.catcher += float2(got, full);
                z.catch_cover += 1;
                z.normal += float4(s.n, h.distance);
                return;
            }
        }

        if (any(s.glow > 0)) {
            float weight = 1;
            uint which = w.items[s.item].matter.more.z;
            if (last >= 0 && which) {
                float2 uv; float pdf;
                if (lamp_hit(w.lamps[which - 1], o, d, uv, pdf) > 0) weight = last / (last + pdf);
            } else if (GLOWS && last >= 0 && w.picks[s.item] > 0) weight = last / (last + w.picks[s.item] * glow_pdf(w, h, d));
            ADD(s.glow * weight);
        }

        Shares k = shares(s, v);
        if (first) {
            z.clean.a += 1;
            z.albedo.rgb += k.diff_albedo;
            z.gloss += float4(s.trans > 0.5 ? float3(1) : k.spec_albedo, min(s.coat > 0.05 ? s.coat_rough : s.rough, s.rough));
            z.normal += float4(s.n, h.distance);
            bool clear = s.trans > 0.5;
            if (!gather && !clear) return;
            // What shows through glass has no guides to denoise it by, so there every sample gathers.
            float part = clear ? 1.0 / f.pace.x : 1;
            if (clear) { q = {morton * f.count.z + n, f.seed.x, 90}; ub = q.two(); ul = q.two(); uc = q.two(); thr *= part; z.heft = f.pace.x; }
            z.lit_albedo += float4(k.diff_albedo, 1) * part;
            z.lit_gloss += float4(clear ? float3(1) : k.spec_albedo, 0) * part;
        }

        // Clear things bend light instead of scattering it.
        if (s.trans > 0 && uc.x < s.trans * (1 - s.metal)) {
            float3 V = to_local(v, s);
            float3 m = ggx_sample(normalize(float3(V.xy, max(V.z, 0.01))), s.ax, s.ay, ub);
            float3 mw = normalize(m.x * s.t + m.y * s.b + m.z * s.n);
            float eta = s.back ? s.ior : 1 / s.ior;
            float c = saturate(dot(v, mw));
            float F = fresnel(c, s.thin ? 1 / s.ior : eta);
            if (s.thin) F = 2 * F / (1 + F);
            float3 color = 1;
            bool bounce = uc.y < F;
            float3 t = bounce || s.thin ? d : refract(d, mw, eta);
            if (dot(t, t) < 0.5) bounce = true;
            if (bounce) d = reflect(d, mw);
            else {
                d = normalize(t);
                if (!s.thin) inside = s.back ? float3(0) : s.absorb;
                color = s.thin ? s.base : sqrt(s.base);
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
        if (total > 0) {
            float3 from = dot(pick_d, s.ng) > 0 ? p : lift(s.p, -s.ng);
            float3 open = reach(w, from, pick_d, pick_far * 0.9999);
            if (any(open > 0)) {
                float3 g = open * total / pick_w;
                if (first) { z.diff.rgb += thr * pick_diff * g; z.spec.rgb += min(thr * pick_spec * g, limit * 8); }
                else ADD((pick_diff + pick_spec) * g);
            }
        }

        if (depth + 1 == f.count.w) { // stand in for all the light that would still follow
            if (!first) ADD((k.diff_albedo + k.spec_albedo) * sky(f, s.n) * 0.8);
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
        if (depth == 0 && wide && halve) { if (!follow) break; thr *= 2; }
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
}

// One number for what a sample saw. How much it varies within a pixel says how unsure its edge is.
static float looks(float4 albedo, float4 gloss, float4 clean, float4 normal) {
    return luma(albedo.rgb + gloss.rgb + clean.rgb) + 0.3 * clean.a + dot(normal.xyz, float3(0.2, 0.3, 0.25));
}

kernel void trace(uint2 px [[thread_position_in_grid]], constant World &w [[buffer(0)]],
                  texture2d_array<float, access::read_write> sums [[texture(0)]], texture2d<float, access::read_write> catcher [[texture(1)]]) {
    Sums z = {};
    float2 square = 0;
    float seen = 0;
    for (uint n = 0; n < w.f.seed.z; n++) {
        float3 d0 = z.diff.rgb, s0 = z.spec.rgb;
        float before = looks(z.albedo, z.gloss, z.clean, z.normal);
        z.heft = 1;
        path(w, px, w.f.seed.y + n, z);
        seen += sq(looks(z.albedo, z.gloss, z.clean, z.normal) - before);
        if (!all(isfinite(z.diff.rgb + z.spec.rgb))) { z.diff.rgb = d0; z.spec.rgb = s0; }
        square += z.heft * float2(sq(luma(z.diff.rgb - d0)), sq(luma(z.spec.rgb - s0)));
    }
    z.diff.a = square.x; z.spec.a = square.y; z.albedo.a = seen;
    bool start = w.f.seed.y == 0;
    float4 all_[8] = {z.diff, z.spec, z.clean, z.albedo, z.gloss, z.normal, z.lit_albedo, z.lit_gloss};
    for (uint k = 0; k < 8; k++) sums.write(start ? all_[k] : all_[k] + sums.read(px, k), px, k);
    if (w.f.seed.w & FRAME_CATCHER) {
        float4 c = float4(z.catcher, z.catch_cover, 0);
        catcher.write(start ? c : c + catcher.read(px), px);
    }
}
