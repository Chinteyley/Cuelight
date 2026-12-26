// Which pixels need more samples. A few are traced everywhere; this looks at what they found and lists
// the pixels that are still unsure, so the rest of the time goes where the picture needs it: outlines,
// type, glass, dim corners. Everything is judged as it will look on screen, after the tone curve.

struct More { float samples, lit, exposure, sure, light, shade; uint foggy, catches, hdr; };

static float shown(float l, constant More &m) { l *= m.exposure; return srgb_encode(m.hdr ? view_hdr(float3(l)) : view_transform(float3(l))).g; }

// How far off this pixel may be: x on screen, from too little light or shadow gathered (squared, times 100); y the share
// of its light that is unsure because its samples saw different things (an outline), z that light, w how much it covers.
kernel void doubt(uint2 px [[thread_position_in_grid]], constant More &m [[buffer(0)]],
                  texture2d_array<float> sums [[texture(0)]], texture2d<float> fog [[texture(1)]], texture2d<float> catcher [[texture(2)]], texture2d<float, access::write> out [[texture(3)]]) {
    float4 d = sums.read(px, 0), s = sums.read(px, 1), c = sums.read(px, 2), a = sums.read(px, 3), g = sums.read(px, 4), n = sums.read(px, 5);
    float4 f = m.foggy ? fog.read(px) : 0;
    float N = m.lit, M = m.samples;
    // Each kind of light keeps its own sum of squares
    float var = 0;
    for (float4 k : {d, s, f}) { float mean = luma(k.rgb) / N; var += max(k.a / N - mean * mean, 0.0) / N; }
    float light = luma(d.rgb + s.rgb + f.rgb) / N + luma(c.rgb) / M, off = sqrt(var);
    float x = (shown(light + off, m) - shown(max(light - off, 0.0), m)) * 0.5, dark = 0;
    // The denoiser takes most of the grain away, so it counts for less. But light that only one sample in many finds
    // (a thin beam, a small thing in a mirror) it would take away as well.
    x *= mix(m.light, 1.0, smoothstep(0.7, 0.85, off / max(light, 1e-6)));
    // A shadow on nothing has no light of its own to be judged by, and what is black or clear neither
    if (m.catches) {
        float4 k = catcher.read(px);
        float got = k.x / N, full = k.y / N;
        if (full > 0) dark = sq(k.z / M / full) * max(k.w / N - got * got, 0.0) / N;
    }
    float cover = c.a / M, mean = looks(a, g, c, n) / M;
    out.write(float4(100 * (x * x + sq(m.shade) * dark), sqrt(max(a.a / M - mean * mean, 0.0) / M) / (abs(mean) + 0.05), min(light, 6e4),
                     sqrt(max(sums.read(px, 7).a / M - cover * cover, 0.0) / M)), px);
}

// How many rounds this pixel has to go back for: 0, 1 or all 3 others.
static uint wants(int2 px, int2 size, constant More &m, const device uchar *lights, texture2d<float> in) {
    // A pixel is judged by those around it and, for its light, over a tile of 16: never by itself. One lucky
    // bright sample would send its own pixel back to be averaged away, and the picture would sink.
    constexpr sampler smp(filter::linear, mip_filter::nearest, address::clamp_to_edge);
    float2 tile = in.sample(smp, (float2(px) + 0.5) / float2(size), level(4)).xz;
    float near = 0, light = tile.y;
    float2 edge = 0;
    for (int j = -2; j <= 2; j++) for (int i = -2; i <= 2; i++) if (i || j) {
        float4 v = in.read(uint2(clamp(px + int2(i, j), 0, size - 1)));
        near += v.x;
        light = max(light, v.z);
        if (abs(i) < 2 && abs(j) < 2) edge = max(edge, v.yw);
    }
    float x = max(tile.x, near / 24) / 100;
    float y = (shown(light * (1 + edge.x), m) - shown(light * max(1 - edge.x, 0.0), m)) * 0.5;
    float off = sqrt(x + y * y + edge.y * edge.y) / m.sure;
    // Twice as many samples are 1.4 times as sure. Beside something small that glows nobody can be sure.
    return lights[px.y * size.x + px.x] || off > 1.414 ? 3 : off > 1 ? 1 : 0;
}

// Lists the pixels to go back to, as 2 x 2s and which of the four: first those that get one more round, then those that get all.
kernel void ask_more(uint2 at [[thread_position_in_grid]], constant More &m [[buffer(0)]],
                     device atomic_uint *counts [[buffer(2)]], device uint *lists [[buffer(3)]], const device uchar *lights [[buffer(4)]],
                     texture2d<float> in [[texture(0)]], texture2d<float, access::write> had [[texture(1)]]) {
    uint2 size = uint2(in.get_width(), in.get_height()), two = (size + 1) / 2;
    uint which[2] = {0, 0};
    for (uint k = 0; k < 4; k++) {
        uint2 px = at * 2 + uint2(k % 2, k / 2);
        if (any(px >= size)) continue;
        uint more = wants(int2(px), int2(size), m, lights, in);
        had.write(float4(1 + more), px);
        if (more) which[more / 2] |= 1 << k;
    }
    // Neighbours take their places together, so the rays that are traced side by side stay alike
    for (uint i = 0; i < 2; i++) {
        uint mine = which[i] != 0, all_ = simd_sum(mine), before = simd_prefix_exclusive_sum(mine);
        if (all_ == 0) continue;
        uint from = simd_is_first() ? atomic_fetch_add_explicit(&counts[i * 4 + 3], all_, memory_order_relaxed) : 0;
        from = simd_broadcast_first(from);
        if (mine) lists[i * two.x * two.y + from + before] = at.x | at.y << 14 | which[i] << 28;
    }
}

// Threadgroups of 64 for each list, for the dispatches that follow.
kernel void count_more(uint2 at [[thread_position_in_grid]], device uint *counts [[buffer(2)]]) {
    uint k = at.x;
    counts[k * 4] = (counts[k * 4 + 3] + 63) / 64; counts[k * 4 + 1] = counts[k * 4 + 2] = 1;
}

// Makes every pixel's sums read as if it had had the first few samples only, with the certainty it really
// has, so nothing after this needs to know who got more.
kernel void even_out(uint2 px [[thread_position_in_grid]], constant More &m [[buffer(0)]],
                     texture2d_array<float, access::read_write> sums [[texture(0)]], texture2d<float, access::read_write> catcher [[texture(1)]],
                     texture2d<float, access::read_write> fog [[texture(2)]], texture2d<float> had [[texture(3)]]) {
    float k = had.read(px).x;
    if (m.catches) catcher.write(float4(catcher.read(px).xyz / k, k), px);
    if (k <= 1) return;
    float seen = looks(sums.read(px, 3) / k, sums.read(px, 4) / k, sums.read(px, 2) / k, sums.read(px, 5) / k);
    for (uint i = 0; i < 8; i++) {
        float4 v = sums.read(px, i) / k;
        float n = i == 3 ? m.samples : m.lit, mean = (i == 3 ? seen : luma(v.rgb)) / n;
        if (i < 2 || i == 3) v.a = n * (max(v.a / n - mean * mean, 0.0) / k + mean * mean);
        sums.write(v, px, i);
    }
    if (m.foggy) {
        float4 v = fog.read(px) / k;
        float mean = luma(v.rgb) / m.lit;
        fog.write(float4(v.rgb, m.lit * (max(v.a / m.lit - mean * mean, 0.0) / k + mean * mean)), px);
    }
}
