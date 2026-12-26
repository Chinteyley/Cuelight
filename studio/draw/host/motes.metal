// Tens of thousands of particles. A kernel works out where each one is when the shutter opens and
// when it closes, from its number and the time alone; each is then drawn as the streak between.
struct Mote { float4 path; float4 look; float4 color; }; // from, to; size, turn, softness, 0; straight sRGB

// How much ink there is in each place, for `ink_place` to walk down.
kernel void ink(texture2d<float> src [[texture(0)]], texture2d<float, access::write> dst [[texture(1)]], uint2 at [[thread_position_in_grid]]) {
    float n = dst.get_width();
    dst.write(src.sample(spot_clamp, (float2(at) + 0.5) / n, gradient2d(float2(1 / n, 0), float2(0, 1 / n))).a, at);
}

// Bends an even spread of points `u` so it lies on a picture's ink, denser where there is more.
// Neighbours stay neighbours, so two pictures given the same `u` pair up sensibly.
static float2 ink_place(texture2d<float> map, float2 u) {
    uint2 at = 0;
    for (int l = int(map.get_num_mip_levels()) - 2; l >= 0; l--) {
        at *= 2;
        float a = map.read(at, l).r, b = map.read(at + uint2(1, 0), l).r, c = map.read(at + uint2(0, 1), l).r, d = map.read(at + 1, l).r;
        float x = (a + c) / max(a + b + c + d, 1e-9);
        bool right = u.x >= x;
        u.x = right ? (u.x - x) / max(1 - x, 1e-6) : u.x / x;
        float y = right ? b / max(b + d, 1e-9) : a / max(a + c, 1e-9);
        bool low = u.y >= y;
        u.y = low ? (u.y - y) / max(1 - y, 1e-6) : u.y / y;
        at += uint2(right, low);
    }
    return (float2(at) + saturate(u)) / float(map.get_width());
}

// A picture with nothing in it has nowhere to put anything.
static bool bare(texture2d<float> map) { return map.read(uint2(0), map.get_num_mip_levels() - 1).r <= 0; }

// The colour there. Just past an edge there is none, and it comes from the ink beside it.
static float4 ink_tone(texture2d<float> face, float2 uv) {
    float4 c = face.sample(spot_clamp, uv, level(0));
    for (int l = 1; l < 5 && c.a < 0.3; l++) c = face.sample(spot_clamp, uv, level(l));
    return fx::straight(c);
}

// Even and never in rows: each next point steps by the plastic number's powers.
static float2 spread(uint n, float seed) { return fract(float2(0.7548776662, 0.5698402910) * float(n % 65536) + float2(0.31, 0.77) * float(n / 65536) + fx::hash2(float2(seed, 5))); }

struct Swarm {
    constant Paint &q;
    constant float *d;
    texture2d<float> a, b, ink_a, ink_b;
};

// --- thrown from somewhere ------------------------------------------------------------------

struct Flight { float2 p, v; float age, life; };

static float2 thrown(constant float *d, float2 p, float2 v, float age, float born) {
    float k = d[14], e1 = k > 1e-3 ? (1 - exp(-k * age)) / k : age, e2 = k > 1e-3 ? (age - e1) / k : age * age * 0.5;
    float2 push = float2(d[27], d[28]);
    float2 at = p + v * e1 + float2(0, d[13]) * e2 + push * (age - e1);
    if (d[15] == 0) return at;
    // The swirling air carries it along its way, more as it slows to the air's own speed.
    const int N = 6;
    float2 off = 0;
    for (int n = 0; n < N; n++) {
        float s = (n + 0.5) / N * age;
        float f1 = k > 1e-3 ? (1 - exp(-k * s)) / k : s, f2 = k > 1e-3 ? (s - f1) / k : s * s * 0.5;
        float2 here = p + v * f1 + float2(0, d[13]) * f2 + push * (s - f1) + off;
        float held = k > 1e-3 ? 1 - exp(-k * s) : 1;
        off += fx::curl(here / d[16], (born + s) * d[17] + 13.7) * d[15] * held * age / N;
    }
    return at + off;
}

static Mote emit(thread const Swarm &w, uint n, float t0, float t1) {
    constant float *d = w.d;
    float seed = w.q.geo.y, total = w.q.geo.z;
    Mote none = {0, 0, 0};
    float until = d[6], longest = d[7], period = max(min(until, longest), 1e-6);
    float phase = fract((float(n) + 0.5) * 0.61803398875) * period;
    float turn = until > 0 ? floor((t0 - phase) / period) : 0;
    if (until <= longest) turn = 0;
    float born = until > 0 ? phase + turn * period : 0;
    if (t0 < born || born > until || turn < 0) return none;
    float3 id = float3(n, turn, seed);
    float2 r1 = fx::hash2(id), r2 = fx::hash2(id + float3(0, 0, 91)), r3 = fx::hash2(id + float3(0, 0, 177));
    float life = longest * (1 - d[8] * r1.x), age = t0 - born;
    if (age >= life) return none;
    float x = age / life;

    // Where it starts
    float2 u = until > longest ? fract(spread(n, seed) + turn * float2(0.618034, 0.414214)) : spread(n, seed), p;
    float4 box = float4(d[0], d[1], d[2], d[3]), tone = 1;
    int kind = int(d[4]);
    if (kind == 3 && bare(w.ink_a)) return none;
    float outward = d[11];
    if (kind == 0) p = mix(box.xy, box.zw, u.x);
    else if (kind == 1) {
        float a = u.x * fx::TAU, r = sqrt(mix(d[5] * d[5], 1.0, u.y));
        p = box.xy + box.zw * (0.5 + 0.5 * r * float2(cos(a), sin(a)));
    } else {
        float2 at = kind == 3 ? ink_place(w.ink_a, u) : u;
        p = box.xy + box.zw * at;
        if (kind == 3 && d[26] > 0) tone = ink_tone(w.a, at);
    }
    // Which way it goes
    float a = outward + (r1.y - 0.5) * d[12];
    float2 v = d[9] * (1 - d[10] * r2.x) * float2(cos(a), sin(a));

    float2 from = thrown(d, p, v, age, born), to = thrown(d, p, v, max(age + t1 - t0, 0.0), born);
    float grown = mix(1.0, d[19], x) * (d[21] > 0 ? smoothstep(0, d[21], x) : 1);
    float4 c = tone * stops(w.q, x);
    c.a *= d[22] > 0 ? 1 - smoothstep(1 - d[22], 1, x) : 1;
    return {float4(from, to), float4(d[18] * grown * (1 - d[20] * r2.y), (r3.x + (r3.y - 0.5) * d[24] * age / fx::TAU) * (d[24] == 0 ? 0 : fx::TAU), d[23], 0), c};
}

// --- one picture into another ------------------------------------------------------------------

struct Way { float2 p; float share; };

// `from` and `to` are places, `q` runs 0 to 1. With only one end known the other is wherever the
// air takes it.
static float2 drifted(constant float *d, float2 a, float2 b, float q, float luck, float2 stray, float seconds) {
    int ends = int(d[8]);
    float2 way = float2(d[14], d[15]), at;
    float loose;
    if (ends == 3) { at = mix(a, b, fx::ease(q)); at.y -= d[18] * length(b - a) * 4 * q * (1 - q) * (0.4 + luck); loose = pow(sin(fx::PI * saturate(q)), 1.5); }
    // Off slowly, then with the air; or the same thing backwards.
    else if (ends == 1) { loose = q * q * (1.6 - 0.6 * q); at = a + way * loose * (0.35 + 1.1 * luck); }
    else { float r = 1 - q; loose = r * r * (1.6 - 0.6 * r); at = b - way * loose * (0.35 + 1.1 * luck); }
    float2 f = fx::curl(at / d[12], seconds * 0.35 + 3.1) + 0.45 * fx::curl(at / d[12] * 2.7 + 9.0, seconds * 0.6);
    return at + loose * d[11] * (f + 0.35 * stray);
}

static Mote dust(thread const Swarm &w, uint n, float t0, float t1) {
    constant float *d = w.d;
    int ends = int(d[8]);
    if (((ends & 1) && bare(w.ink_a)) || ((ends & 2) && bare(w.ink_b))) return {0, 0, 0};
    float seed = w.q.geo.y;
    float4 ra = float4(d[0], d[1], d[2], d[3]), rb = float4(d[4], d[5], d[6], d[7]);
    float2 u = spread(n, seed), luck = fx::hash2(float2(n, seed)), stray = fx::hash2(float2(n, seed + 31)) * 2 - 1;
    float2 ua = 0, ub = 0;
    float4 ca = 0, cb = 0;
    float leaves = d[10] * luck.y * 0.5, lands = d[9] + d[10] * luck.y;
    if (ends & 1) { ua = ink_place(w.ink_a, u); ca = ink_tone(w.a, ua); leaves = d[10] * fx::front(ua * ra.zw, ra.zw, d[16], d[17], d[19], seed); }
    if (ends & 2) { ub = ink_place(w.ink_b, u); cb = ink_tone(w.b, ub); lands = d[9] + d[10] * fx::front(ub * rb.zw, rb.zw, d[16], d[17], d[19], seed); }
    if (ends == 1) lands = leaves + d[9] * (0.7 + 0.3 * luck.y);
    if (ends == 2) leaves = lands - d[9] * (0.7 + 0.3 * luck.y);
    Mote none = {0, 0, 0};
    if (t0 < leaves || t0 > lands) return none;
    float length_ = lands - leaves, q = (t0 - leaves) / length_, q1 = saturate((t1 - leaves) / length_);
    float2 a = ra.xy + ua * ra.zw, b = rb.xy + ub * rb.zw;
    float2 from = drifted(d, a, b, q, luck.x, stray, t0), to = drifted(d, a, b, q1, luck.x, stray, t1);
    float4 c = ends == 1 ? ca : ends == 2 ? cb : float4(fx::mix_ok(ca.rgb, cb.rgb, fx::ease(q)), mix(ca.a, cb.a, q));
    // Full strength where it touches a picture, thinning where it is lost in the air.
    c.a = ends == 1 ? 1 - smoothstep(0.45, 1.0, q) : ends == 2 ? smoothstep(0.0, 0.55, q) : 1;
    float near = ends == 1 ? 1 - q : ends == 2 ? q : 1;
    return {float4(from, to), float4(d[13] * (0.65 + 0.7 * luck.x) * mix(0.55, 1.0, near), 0, 0, 0), c};
}

kernel void motes(constant Paint &q [[buffer(0)]], constant Globals &g [[buffer(1)]], device Mote *out [[buffer(2)]],
                  texture2d<float> a [[texture(0)]], texture2d<float> b [[texture(1)]], texture2d<float> ink_a [[texture(2)]],
                  texture2d<float> ink_b [[texture(3)]], uint n [[thread_position_in_grid]]) {
    Swarm w = {q, (constant float *)(&q + 1) + 4 * q.meta.z, a, b, ink_a, ink_b};
    // A frame of several instants has each stand for its own slice of the shutter, around its middle.
    float open = g.size.w, t0 = q.geo.x - (g.seed.z > 1 ? open * 0.5 : 0);
    out[n] = q.geo.w < 1 ? emit(w, n, t0, t0 + open) : dust(w, n, t0, t0 + open);
}

struct MoteOut {
    float4 pos [[position]];
    float2 q [[center_no_perspective]];
    float reach [[flat]], r [[flat]], soft [[flat]], turn [[flat]];
    float2 along [[flat]];
    float4 color [[flat]];
};

vertex MoteOut motes_vs(uint vid [[vertex_id]], uint n [[instance_id]], const device Mote *motes [[buffer(0)]],
                        constant Globals &g [[buffer(1)]], constant Inst &i [[buffer(2)]]) {
    const device Mote &m = motes[n];
    MoteOut o;
    o.pos = float4(-2, -2, 0, 1);
    o.q = 0; o.reach = o.r = o.soft = o.turn = 0; o.along = float2(1, 0); o.color = 0;
    if (m.look.x <= 0 || m.color.a <= 0) return o;
    float3 a = project(i, m.path.xy), b = project(i, m.path.zw), e = project(i, m.path.xy + float2(m.look.x * 0.5, 0));
    if (a.z <= 0 || b.z <= 0) return o;
    float2 p = a.xy / a.z, q = b.xy / b.z, d = q - p;
    float len = length(d), r = length(e.xy / e.z - p);
    // Smaller than a pixel: keep the pixel and let less of it show.
    float shown = max(r, 0.6);
    o.along = len > 1e-3 ? d / len : float2(1, 0);
    // A turned sprite's corner reaches farther than its side.
    float room = shown * 1.42 + 1;
    float2 k = float2(vid & 1 ? len + room : -room, vid >> 1 ? room : -room);
    float2 dev = p + o.along * k.x + float2(-o.along.y, o.along.x) * k.y;
    o.pos = float4(dev.x / g.size.x * 2 - 1, 1 - dev.y / g.size.y * 2, 0, 1);
    o.q = k; o.reach = len; o.r = shown; o.soft = m.look.z; o.turn = m.look.y;
    o.color = float4(m.color.rgb, m.color.a * (r / shown) * (r / shown));
    return o;
}

// Straight alpha. `share` is the part of the time the mote is over the pixel.
fragment float4 motes_fs(MoteOut v [[stage_in]], float4 dst [[color(0)]], constant Globals &g [[buffer(1)]], constant Inst &i [[buffer(2)]],
                         const device Shape *shapes [[buffer(3)]], const device uint2 *bands [[buffer(4)]], const device Seg *segs [[buffer(5)]],
                         constant Clip *clips [[buffer(6)]], constant int &sprite [[buffer(7)]], texture2d<float> face [[texture(0)]]) {
    float share = 0;
    float4 c = v.color * i.color;
    if (sprite || v.soft > 0) {
        int steps = clamp(int(ceil(v.reach / max(v.r * 0.5, 1.0))), 1, 16);
        float4 sum = 0;
        for (int k = 0; k < steps; k++) {
            float2 q = v.q - float2(v.reach * (steps == 1 ? 0.5 : (k + 0.5) / steps), 0);
            if (sprite) {
                q = fx::turn(float2(v.along.x * q.x - v.along.y * q.y, v.along.y * q.x + v.along.x * q.y), -v.turn);
                float2 uv = q / (2 * v.r) + 0.5;
                float2 in = saturate((0.5 - abs(uv - 0.5)) * 2 * v.r + 0.5);
                sum += face.sample(spot_clamp, uv, gradient2d(float2(0.5 / v.r, 0), float2(0, 0.5 / v.r))) * in.x * in.y;
            } else sum.a += pow(saturate(1 - dot(q, q) / (v.r * v.r)), 0.35 + 2.4 * v.soft);
        }
        sum /= steps;
        share = 1;
        c = sprite ? c * fx::straight(sum) : float4(c.rgb, c.a * sum.a);
    } else {
        // How long a disc sliding from 0 to `reach` covers this pixel: the chord it passes with.
        float y = abs(v.q.y), h = sqrt(max(v.r * v.r - y * y, 0.0));
        share = saturate((min(v.q.x + h, v.reach + 0.5) - max(v.q.x - h, -0.5)) / (v.reach + 1)) * saturate(v.r + 0.5 - y);
    }
    if (share * c.a <= 0) return dst;
    c.a *= i.m0.w * clip_at(clips, i.refs.w, v.pos.xy, shapes, bands, segs);
    uint mode = (i.refs.x >> 16) & 255;
    float4 still = over(mode, dst, float4(c.rgb, c.a * share));
    float moving = saturate(v.reach - 0.5);
    if (moving <= 0 || share >= 1) return still;
    // Time is averaged as light, like the rest of the motion blur.
    float4 whole = Spot::to_light(over(mode, dst, c));
    return mix(still, [](float4 s) { float4 q = Spot::unlight(s); return float4(q.rgb * q.a, q.a); }(mix(Spot::to_light(dst), whole, share)), moving);
}
