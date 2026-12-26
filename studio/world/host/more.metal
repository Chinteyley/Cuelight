// Which pixels need more samples. A few are traced everywhere; this looks at what they found and lists
// the pixels that are still unsure, so the rest of the time goes where the picture needs it: outlines,
// type, glass, dim corners. Everything is judged as it will look on screen, after the tone curve.

struct More { float samples, lit, exposure, sure, light; uint steps, foggy, catches, hdr; };

static float shown(float l, constant More &m) { l *= m.exposure; return srgb_encode(m.hdr ? view_hdr(float3(l)) : view_transform(float3(l))).g; }

// How far off this pixel may be on screen: x from too little light gathered (squared, times 100), y from what it shows (outlines).
kernel void doubt(uint2 px [[thread_position_in_grid]], constant More &m [[buffer(0)]],
                  texture2d_array<float> sums [[texture(0)]], texture2d<float> fog [[texture(1)]], texture2d<float, access::write> out [[texture(2)]]) {
    float4 d = sums.read(px, 0), s = sums.read(px, 1), c = sums.read(px, 2), a = sums.read(px, 3), g = sums.read(px, 4), n = sums.read(px, 5);
    float4 f = m.foggy ? fog.read(px) : 0;
    float N = m.lit, M = m.samples;
    // Each kind of light keeps its own sum of squares
    float var = 0;
    for (float4 k : {d, s, f}) { float mean = luma(k.rgb) / N; var += max(k.a / N - mean * mean, 0.0) / N; }
    float light = luma(d.rgb + s.rgb + f.rgb) / N + luma(c.rgb) / M, off = sqrt(var);
    float x = (shown(light + off, m) - shown(max(light - off, 0.0), m)) * 0.5;
    // An outline: the samples saw different things. That share of the light is unsure too.
    float mean = looks(a, g, c, n) / M, rel = sqrt(max(a.a / M - mean * mean, 0.0) / M) / (abs(mean) + 0.05);
    float y = (shown(light * (1 + rel), m) - shown(light * max(1 - rel, 0.0), m)) * 0.5;
    out.write(float4(100 * x * x, y, 0, 0), px);
}

// Lists the pixels to go back to, by how many more they need: the first list gets as many again, the second three times as many.
kernel void ask_more(uint2 px [[thread_position_in_grid]], constant More &m [[buffer(0)]],
                     device atomic_uint *counts [[buffer(2)]], device uint *lists [[buffer(3)]],
                     texture2d<float> in [[texture(0)]], texture2d<float, access::write> had [[texture(1)]]) {
    int2 size = int2(in.get_width(), in.get_height());
    // Light is judged by the pixels around this one and over a tile of 16, never by the pixel itself: one lucky
    // bright sample would send its own pixel back to be averaged away, and the picture would sink.
    constexpr sampler smp(filter::linear, mip_filter::nearest, address::clamp_to_edge);
    float x = in.sample(smp, (float2(px) + 0.5) / float2(size), level(4)).x / 100, y = 0;
    float near = 0;
    for (int j = -2; j <= 2; j++) for (int i = -2; i <= 2; i++) if (i || j) near += in.read(uint2(clamp(int2(px) + int2(i, j), 0, size - 1))).x;
    x = max(x, near / 24 / 100);
    for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) y = max(y, in.read(uint2(clamp(int2(px) + int2(i, j), 0, size - 1))).y);
    float off = sqrt(m.light * m.light * x + y * y) / m.sure;
    // Twice as sure takes four times the samples
    uint k = off <= 1 ? 0 : min(uint(ceil(log2(off) * 2)), m.steps);
    had.write(float4(float(1u << k)), px);
    // Neighbours take their places together, so the rays that are traced side by side stay alike
    for (uint i = 0; i < m.steps; i++) {
        uint mine = k == i + 1, all_ = simd_sum(mine), at = simd_prefix_exclusive_sum(mine);
        if (all_ == 0) continue;
        uint from = simd_is_first() ? atomic_fetch_add_explicit(&counts[i * 4 + 3], all_, memory_order_relaxed) : 0;
        from = simd_broadcast_first(from);
        if (mine) lists[i * uint(size.x * size.y) + from + at] = px.x | px.y << 16;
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
    if (m.catches) catcher.write(catcher.read(px) / k, px);
}
