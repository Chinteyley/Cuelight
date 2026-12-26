// From noisy sums to a finished picture. Light is separated from surface colour first, so texture
// and type stay as sharp as the camera saw them, then smoothed in five widening passes that stop at
// edges and at anything the noise can't explain (after Dammertz 2010 and SVGF).

struct Pass { uint step; float samples; float strength; uint which; float lit; uint evened; };

static float3 share(float3 sum, float3 albedo) { return sum / max(albedo, 1e-4); }

kernel void prepare(uint2 px [[thread_position_in_grid]], constant Pass &p [[buffer(0)]],
                    texture2d<float> diff [[texture(0)]], texture2d<float> spec [[texture(1)]], texture2d<float> albedo [[texture(2)]],
                    texture2d<float> gloss [[texture(3)]], texture2d<float> normal [[texture(4)]], texture2d<float> rough [[texture(9)]], texture2d<float> clean [[texture(10)]], texture2d<float> seen [[texture(11)]], texture2d<float> shine [[texture(12)]],
                    texture2d<float, access::write> out_d [[texture(5)]], texture2d<float, access::write> out_s [[texture(6)]],
                    texture2d<float, access::write> guide [[texture(7)]], texture2d<float, access::write> depth [[texture(8)]]) {
    int2 size = int2(diff.get_width(), diff.get_height());
    float4 d = diff.read(px), s = spec.read(px), n = normal.read(px);
    float3 a = albedo.read(px).rgb, g = gloss.read(px).rgb;
    float3 dl = share(d.rgb, a), sl = share(s.rgb, g);

    // A pixel far brighter than all eight neighbours is luck, not light. Being merely the brightest is
    // allowed: trimming that would darken the whole picture.
    float top_d = 0, top_s = 0, sum_d = 0, sum_s = 0;
    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
        if (x == 0 && y == 0) continue;
        uint2 q = uint2(clamp(int2(px) + int2(x, y), 0, size - 1));
        float ld = luma(share(diff.read(q).rgb, albedo.read(q).rgb)), ls = luma(share(spec.read(q).rgb, gloss.read(q).rgb));
        top_d = max(top_d, ld); top_s = max(top_s, ls); sum_d += ld; sum_s += ls;
    }
    float kd = min(1.0, max3(1.5 * top_d, 0.5 * sum_d, 1e-4) / max(luma(dl), 1e-6)), ks = min(1.0, max3(1.5 * top_s, 0.5 * sum_s, 1e-4) / max(luma(sl), 1e-6));
    dl *= kd; sl *= ks;

    // Variance of the mean, in the same demodulated units.
    float N = p.lit;
    float ad = max(luma(a), 1e-4), as = max(luma(g), 1e-4);
    float md = luma(d.rgb) / N, ms = luma(s.rgb) / N;
    float vd = max(d.a / N - md * md, 0.0) / N * sq(N / ad) * kd * kd, vs = max(s.a / N - ms * ms, 0.0) / N * sq(N / as) * ks * ks;
    float len = length(n.xyz);
    // Seen, but no sample that gathers light landed here: leave it to the neighbours.
    if (len > 0 && albedo.read(px).a == 0) vd = vs = 1e4;
    out_d.write(float4(dl, vd), px);
    out_s.write(float4(sl, vs), px);
    guide.write(float4(len > 0 ? n.xyz / len : float3(0), rough.read(px).a / max(length(n.xyz), 1e-3)), px);
    // Beside the depth, how unsure the pixel is about what it shows: `comb` acts on it.
    float M = p.samples, mean = looks(seen.read(px), shine.read(px), clean.read(px), n) / M;
    depth.write(float4(n.w / M, sqrt(max(seen.read(px).a / M - mean * mean, 0.0) / M) / (abs(mean) + 0.05), 0, 0), px);
}

kernel void prepare_catcher(uint2 px [[thread_position_in_grid]], constant Pass &p [[buffer(0)]],
                            texture2d<float> sums [[texture(0)]], texture2d<float, access::write> out [[texture(1)]]) {
    float4 c = sums.read(px);
    float n = max(p.lit, 1.0), got = c.x / n, full = c.y / n, r = full > 0 ? got / full : 1;
    out.write(float4(got, full, 0, r * (1 - r) * full * full / (n * (p.evened ? c.w : 1)) + 1e-6), px);
}

// Diffuse and glossy light in one go: they share the guides, and reading those is most of the work.
kernel void atrous(uint2 px [[thread_position_in_grid]], constant Pass &p [[buffer(0)]],
                   texture2d<float> in_d [[texture(0)]], texture2d<float> in_s [[texture(1)]],
                   texture2d<float, access::write> out_d [[texture(2)]], texture2d<float, access::write> out_s [[texture(3)]],
                   texture2d<float> guide [[texture(4)]], texture2d<float> depth [[texture(5)]]) {
    const float K[3] = {0.375, 0.25, 0.0625};
    int2 size = int2(in_d.get_width(), in_d.get_height()), at = int2(px);
    float4 d = in_d.read(px), s = in_s.read(px), g = guide.read(px);
    float z = depth.read(px).x;
    if (all(g.xyz == 0)) { out_d.write(d, px); out_s.write(s, px); return; }

    float2 var = 0;
    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
        // Wide on the first pass: a dark pixel must not trust its own few samples about how noisy it is.
        uint2 q = uint2(clamp(at + int2(x, y) * (p.step == 1 ? 3 : 1), 0, size - 1));
        var += (x ? 0.25 : 0.5) * (y ? 0.25 : 0.5) * float2(in_d.read(q).a, in_s.read(q).a);
    }
    float zx = depth.read(uint2(min(at.x + 1, size.x - 1), at.y)).x - z, zx0 = z - depth.read(uint2(max(at.x - 1, 0), at.y)).x;
    float zy = depth.read(uint2(at.x, min(at.y + 1, size.y - 1))).x - z, zy0 = z - depth.read(uint2(at.x, max(at.y - 1, 0))).x;
    float2 slope = float2(abs(zx) < abs(zx0) ? zx : zx0, abs(zy) < abs(zy0) ? zy : zy0);

    // Few samples are mostly a little dark and now and then very bright. Average before judging, or the
    // bright ones get left out and the picture sinks.
    float loose = p.step == 1 ? 5 : p.step == 2 ? 2.5 : 2;
    float2 l = float2(luma(d.rgb), luma(s.rgb)), noise = 1 / (p.strength * loose * sqrt(max(var, 0.0)) + 1e-5 + 0.002 * l);
    float2 sharp = {64, mix(256.0, 48.0, saturate(g.w * 2))};
    float2 whole = select(float2(0.140625), float2(1e-4), float2(d.a, s.a) > 5e3);
    float4 sum_d = d * float4(float3(whole.x), whole.x * whole.x), sum_s = s * float4(float3(whole.y), whole.y * whole.y);
    for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
        if (x == 0 && y == 0) continue;
        int2 o = int2(x, y) * int(p.step), qi = at + o;
        if (any(qi < 0) || any(qi >= size)) continue;
        uint2 q = uint2(qi);
        float4 gq = guide.read(q);
        float same = dot(g.xyz, gq.xyz);
        if (same < 0.8) continue;
        float slant = abs(dot(slope, float2(o)));
        float far = -abs(depth.read(q).x - z - dot(slope, float2(o))) / (slant * 0.5 + z * 0.0007 + 1e-6);
        if (far < -8) continue;
        float4 dq = in_d.read(q), sq_ = in_s.read(q);
        float2 e = far - abs(float2(luma(dq.rgb), luma(sq_.rgb)) - l) * noise + log2(same) * 0.6931 * sharp;
        e.y -= abs(gq.w - g.w) * 25;
        float2 w = K[abs(x)] * K[abs(y)] * exp(e);
        sum_d += dq * float4(float3(w.x), w.x * w.x);
        sum_s += sq_ * float4(float3(w.y), w.y * w.y);
        whole += w;
    }
    out_d.write(float4(sum_d.rgb / whole.x, sum_d.a / (whole.x * whole.x)), px);
    out_s.write(float4(sum_s.rgb / whole.y, sum_s.a / (whole.y * whole.y)), px);
}

// Where two surfaces share a pixel (outlines, seams, anything out of focus) the passes above find no
// neighbour to agree with. But what the pixel is made of is known exactly: how much of which colour,
// facing where, how far. So learn from the 7x7 around it how light follows from those, and read off
// the answer (first-order regression, after Bitterli 2016).
constant int TRAITS = 10;
kernel void mend(uint2 px [[thread_position_in_grid]], constant Pass &p [[buffer(0)]],
                 texture2d<float> d [[texture(0)]], texture2d<float> s [[texture(1)]], texture2d<float> albedo [[texture(2)]],
                 texture2d<float> gloss [[texture(3)]], texture2d<float> normal [[texture(4)]], texture2d<float> clean [[texture(5)]],
                 texture2d<float> lit_albedo [[texture(6)]], texture2d<float> lit_gloss [[texture(7)]], texture2d<float, access::write> out [[texture(8)]]) {
    int2 size = int2(d.get_width(), d.get_height()), at = int2(px);
    float N = p.samples;
    #define LIGHT(q, da, sa) (da.rgb * albedo.read(q).rgb + sa.rgb * gloss.read(q).rgb) / N
    #define TRAITS_OF(q, f) { float4 a_ = albedo.read(q) / N, g_ = gloss.read(q) / N, n_ = normal.read(q) / N; \
        f[1] = n_.x; f[2] = n_.y; f[3] = n_.z; f[4] = 0.3 / max(n_.w, 1e-3) * near; f[5] = a_.r; f[6] = a_.g; f[7] = a_.b; f[8] = luma(g_.rgb); f[9] = clean.read(q).a / N; }
    float4 d0 = d.read(px), s0 = s.read(px);
    float3 mine = LIGHT(px, d0, s0);
    float near = max(normal.read(px).w / N, 1e-3);
    float ad = luma(albedo.read(px).rgb) / N, as = luma(gloss.read(px).rgb) / N;
    float left = d0.a * ad * ad + s0.a * as * as; // variance the passes could not remove
    float l = luma(mine);
    // The samples that gathered light may have seen the pixel a little differently from the rest.
    #define MISSED(q, e) (sq((luma(albedo.read(q).rgb) / N - luma(lit_albedo.read(q).rgb) / p.lit) * e.x) + sq((luma(gloss.read(q).rgb) / N - luma(lit_gloss.read(q).rgb) / p.lit) * e.y))
    float2 most = 0;
    for (int y = -2; y <= 2; y += 2) for (int x = -2; x <= 2; x += 2) {
        uint2 q = uint2(clamp(at + int2(x, y), 0, size - 1));
        most = max(most, float2(luma(d.read(q).rgb), luma(s.read(q).rgb)));
    }
    left += MISSED(px, most);
    if (p.strength <= 0 || left < sq(0.004 * l + 2e-5)) { out.write(float4(mine, 0), px); return; }

    float A[TRAITS][TRAITS] = {}, f0[TRAITS], f[TRAITS];
    float3 B[TRAITS] = {}, lo = 1e9, hi = 0;
    TRAITS_OF(px, f0);
    for (int y = -3; y <= 3; y++) for (int x = -3; x <= 3; x++) {
        int2 qi = at + int2(x, y);
        if (any(qi < 0) || any(qi >= size)) continue;
        uint2 q = uint2(qi);
        float4 dq = d.read(q), sq_ = s.read(q);
        // What the gathering samples saw, against what they gathered: a consistent pair to learn from.
        float3 la = lit_albedo.read(q).rgb / p.lit, lg = lit_gloss.read(q).rgb / p.lit;
        float3 lq = dq.rgb * la + sq_.rgb * lg;
        float v = dq.a * sq(luma(albedo.read(q).rgb) / N) + sq_.a * sq(luma(gloss.read(q).rgb) / N);
        float w = exp(-float(x * x + y * y) / 9) / (1 + v / sq(0.01 * luma(lq) + 1e-4));
        TRAITS_OF(q, f);
        f[5] = la.r; f[6] = la.g; f[7] = la.b; f[8] = luma(lg);
        f[0] = 1;
        for (int i = 1; i < TRAITS; i++) f[i] -= f0[i];
        for (int i = 0; i < TRAITS; i++) {
            for (int j = 0; j <= i; j++) A[i][j] += w * f[i] * f[j];
            B[i] += w * f[i] * lq;
        }
        lo = min(lo, lq); hi = max(hi, lq);
    }
    for (int i = 1; i < TRAITS; i++) A[i][i] += 2e-4 * A[0][0];
    A[0][0] += 1e-6;
    // Cholesky, then solve for the constant: every trait was measured from this pixel's own.
    for (int i = 0; i < TRAITS; i++) for (int j = 0; j <= i; j++) {
        float sum = A[i][j];
        for (int k = 0; k < j; k++) sum -= A[i][k] * A[j][k];
        A[i][j] = i == j ? sqrt(max(sum, 1e-9)) : sum / A[j][j];
    }
    for (int i = 0; i < TRAITS; i++) { for (int k = 0; k < i; k++) B[i] -= A[i][k] * B[k]; B[i] /= A[i][i]; }
    for (int i = TRAITS - 1; i >= 0; i--) { for (int k = i + 1; k < TRAITS; k++) B[i] -= A[k][i] * B[k]; B[i] /= A[i][i]; }
    float3 told = clamp(B[0], lo, hi);
    out.write(float4(mix(mine, told, saturate(left / sq(0.01 * l + 1e-4))), 0), px);
}

kernel void finish(uint2 px [[thread_position_in_grid]], constant Frame &f [[buffer(0)]], constant Pass &p [[buffer(1)]],
                   texture2d<float> lit [[texture(0)]], texture2d<float> clean [[texture(1)]], texture2d<float> shade [[texture(2)]],
                   texture2d<float> sums [[texture(3)]], texture2d<float, access::write> out [[texture(4)]]) {
    float N = p.samples;
    float4 c = clean.read(px) / N;
    float3 light = c.rgb + lit.read(px).rgb;
    float a = saturate(c.a), dark = 0;
    if (f.seed.w & FRAME_CATCHER) {
        float4 k = shade.read(px);
        // Where no gathering sample landed there is no answer, which is not the same as darkness.
        dark = k.y > 1e-5 ? sums.read(px).z / N * saturate(1 - k.x / k.y) : 0;
    }
    float3 rgb = a > 0 ? srgb_encode(f.seed.w & FRAME_HDR ? view_hdr(light / a * f.size.w) : view_transform(light / a * f.size.w)) : 0;
    float4 o = float4(rgb * a, saturate(a + dark));
    // A flat background is a screen colour, not light: it goes behind the finished picture.
    if (f.seed.w & FRAME_OPAQUE) o = float4(o.rgb + f.back.rgb * (1 - o.a), 1);
    out.write(o, px);
}

// Hands the light to a trained denoiser and takes it back. What the camera sees directly (`clean`: screens,
// lamps, sky) has no noise in it and stays out, so type on a display is never touched.
kernel void hand_over(uint2 px [[thread_position_in_grid]], constant Pass &p [[buffer(0)]], constant uint2 &size [[buffer(1)]],
                      device half4 *color [[buffer(2)]], device half4 *albedo [[buffer(3)]], device half4 *normal [[buffer(4)]],
                      texture2d<float> diff [[texture(0)]], texture2d<float> spec [[texture(1)]], texture2d<float> seen [[texture(2)]],
                      texture2d<float> shine [[texture(3)]], texture2d<float> lit_albedo [[texture(4)]], texture2d<float> lit_gloss [[texture(5)]], texture2d<float> facing [[texture(6)]], texture2d<float> fog [[texture(7)]],
                      texture2d<float, access::write> given [[texture(8)]]) {
    float3 a = seen.read(px).rgb / p.samples, g = shine.read(px).rgb / p.samples, n = facing.read(px).xyz;
    // Few samples gather light and all of them look, so the light is spread over what all of them saw.
    // A pixel none of the gathering ones landed on borrows from around it.
    float3 d = 0, s = 0;
    float whole = 0;
    for (int r = 0; r <= 2 && whole == 0; r++) for (int y = -r; y <= r; y++) for (int x = -r; x <= r; x++) {
        uint2 q = uint2(clamp(int2(px) + int2(x, y), 0, int2(size) - 1));
        float4 la = lit_albedo.read(q);
        if (la.a == 0) continue;
        d += share(diff.read(q).rgb, la.rgb); s += share(spec.read(q).rgb, lit_gloss.read(q).rgb); whole += 1;
    }
    if (whole > 0) { d /= whole; s /= whole; }
    uint at = px.y * size.x + px.x;
    float3 light = clamp(d * a + s * g + (p.which ? fog.read(px).rgb / p.lit : 0), 0.0, 65000.0);
    color[at] = half4(half3(light), 1);
    // How unsure it is, for `owed`
    float unsure = 0, N = p.lit;
    for (float4 k : {diff.read(px), spec.read(px), p.which ? fog.read(px) : float4(0)}) { float mean = luma(k.rgb) / N; unsure += max(k.a / N - mean * mean, 0.0) / N; }
    given.write(float4(light, min(unsure * 100, 60000.0)), px);
    albedo[at] = half4(half3(saturate(a + g)), 0);
    normal[at] = half4(half3(n / max(length(n), 1e-3) * (any(n != 0) ? 1.0 : 0.0)), 0);
}
// The denoiser takes rare bright samples for mistakes, so a place lit mostly by them (wax, mist, a dim corner)
// comes back too dark. Over a wide area the light that went in is right: `owed` compares the two in tiles of
// 16 pixels, and `take_back` returns the difference, up to a quarter. Never less than there is: where few samples meet a
// thin thing, what went in is the one that is too dark.
kernel void owed(uint2 px [[thread_position_in_grid]], texture2d<float> given [[texture(0)]], texture2d<float> got [[texture(1)]], texture2d<float, access::write> out [[texture(2)]]) {
    uint small = min(4u, given.get_num_mip_levels() - 1);
    int2 most = int2(given.get_width(small), given.get_height(small)) - 1;
    float3 a = 1e-5, b = 1e-5;
    float unsure = 0;
    for (int y = -5; y <= 5; y++) for (int x = -5; x <= 5; x++) {
        uint2 q = uint2(clamp(int2(px) + int2(x, y), 0, most));
        float w = exp(-float(x * x + y * y) / 8);
        float4 g = given.read(q, small);
        a += w * g.rgb; b += w * got.read(q, small).rgb; unsure += w * w * g.a;
    }
    // One stray bright sample isn't light that is owed: only what stands clear of the noise is returned
    float off = sqrt(unsure / 100 / float(1u << (2 * small))), sure = saturate(1 - 1.5 * off / max(abs(luma(a) - luma(b)), 1e-9));
    out.write(float4(clamp(mix(float3(1), a / b, sure), 1.0, 1.25), 0), px);
}
kernel void unpack(uint2 px [[thread_position_in_grid]], constant uint2 &size [[buffer(1)]], device const half4 *color [[buffer(2)]], texture2d<float, access::write> out [[texture(0)]]) {
    out.write(float4(max(float3(color[px.y * size.x + px.x].rgb), 0.0), 0), px);
}
kernel void take_back(uint2 px [[thread_position_in_grid]], texture2d<float> got [[texture(0)]], texture2d<float> owed [[texture(1)]], texture2d<float, access::write> out [[texture(2)]]) {
    constexpr sampler smp(filter::linear, address::clamp_to_edge);
    out.write(float4(got.read(px).rgb * owed.sample(smp, (float2(px) + 0.5) / 16 / float2(owed.get_width(), owed.get_height())).rgb, 0), px);
}

// Lit fog, for the studio's own denoiser. It has no edges of its own, so it is only kept from
// spreading across jumps the noise can't explain.
kernel void settle(uint2 px [[thread_position_in_grid]], constant Pass &p [[buffer(0)]], texture2d<float> in [[texture(0)]], texture2d<float, access::write> out [[texture(1)]]) {
    const float K[3] = {0.375, 0.25, 0.0625};
    int2 size = int2(in.get_width(), in.get_height());
    #define FOG_AT(q) ({ float4 c_ = in.read(q); if (p.step == 1) { c_.rgb /= p.lit; float m_ = luma(c_.rgb); c_.a = max(c_.a / p.lit - m_ * m_, 0.0) / p.lit; } c_; })
    float4 c = FOG_AT(px), sum = 0;
    float whole = 0, var = 0;
    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) var += (x ? 0.25 : 0.5) * (y ? 0.25 : 0.5) * FOG_AT(uint2(clamp(int2(px) + int2(x, y) * 2, 0, size - 1))).a;
    for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
        float4 q = FOG_AT(uint2(clamp(int2(px) + int2(x, y) * int(p.step), 0, size - 1)));
        float w = K[abs(x)] * K[abs(y)] * exp(-abs(luma(q.rgb) - luma(c.rgb)) / (5 * sqrt(var) + 1e-4));
        sum += q * float4(float3(w), w * w); whole += w;
    }
    out.write(float4(sum.rgb / whole, sum.a / (whole * whole)), px);
}
kernel void add_fog(uint2 px [[thread_position_in_grid]], constant Pass &p [[buffer(0)]], texture2d<float, access::read_write> lit [[texture(0)]], texture2d<float> fog [[texture(1)]]) {
    lit.write(float4(lit.read(px).rgb + fog.read(px).rgb / (p.strength > 0 ? 1 : p.lit), 0), px);
}

// Outlines come from a limited number of samples too, so they arrive slightly frayed. Where a pixel
// is unsure, average along the edge, never across it.
kernel void comb(uint2 px [[thread_position_in_grid]], constant Pass &p [[buffer(0)]],
                 texture2d<float> in [[texture(0)]], texture2d<float> depth [[texture(1)]], texture2d<float, access::write> out [[texture(2)]]) {
    float4 c = in.read(px);
    // A pixel whose samples all happened to agree is as unsure as the ones beside it.
    float unsure = 0;
    for (int k = 0; k < 5; k++) unsure = max(unsure, depth.read(uint2(clamp(int2(px) + int2(k == 1 ? 1 : k == 2 ? -1 : 0, k == 3 ? 1 : k == 4 ? -1 : 0), 0, int2(in.get_width(), in.get_height()) - 1))).y);
    if (p.strength <= 0 || unsure < 0.004) { out.write(c, px); return; }
    constexpr sampler smp(filter::linear, address::clamp_to_edge);
    float2 size = float2(in.get_width(), in.get_height()), at = float2(px) + 0.5;
    int2 most = int2(size) - 1;
    float xx = 0, xy = 0, yy = 0;
    #define TONE(x, y) dot(in.read(uint2(clamp(int2(px) + int2(x, y), 0, most))), float4(0.3, 0.59, 0.11, 0.5))
    float v[7][7];
    for (int y = 0; y < 7; y++) for (int x = 0; x < 7; x++) v[y][x] = TONE(x - 3, y - 3);
    for (int y = 1; y < 6; y++) for (int x = 1; x < 6; x++) {
        float gx = v[y - 1][x + 1] + 2 * v[y][x + 1] + v[y + 1][x + 1] - v[y - 1][x - 1] - 2 * v[y][x - 1] - v[y + 1][x - 1];
        float gy = v[y + 1][x - 1] + 2 * v[y + 1][x] + v[y + 1][x + 1] - v[y - 1][x - 1] - 2 * v[y - 1][x] - v[y - 1][x + 1];
        xx += gx * gx; xy += gx * gy; yy += gy * gy;
    }
    float gap = sqrt(sq(xx - yy) + 4 * xy * xy), straight = gap / max(xx + yy, 1e-6);
    float a = 0.5 * atan2(2 * xy, xx - yy); // across the edge
    float2 along = float2(-sin(a), cos(a)) / size;
    float4 sum = c * 0.2;
    float whole = 0.2;
    for (int k = 1; k <= 3; k++) {
        float w = k == 1 ? 0.18 : k == 2 ? 0.13 : 0.07;
        sum += w * (in.sample(smp, at / size + along * float(k)) + in.sample(smp, at / size - along * float(k)));
        whole += 2 * w;
    }
    out.write(mix(c, sum / whole, saturate(unsure * 40) * smoothstep(0.5, 0.85, straight)), px);
}
