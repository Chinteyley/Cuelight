// What a real lens and a strip of film do to light, before the view transform turns it into a picture.
// It gets the denoised light, where a lamp is still many times brighter than paper, so nothing has
// to guess what counts as a highlight. `finish` in `denoise.metal` does the same job without a lens.

constexpr sampler glide(filter::linear, address::clamp_to_edge);
constant float LENS_MOST = 60; // times paper white; more would only let one lamp fog the whole frame

kernel void lens_light(uint2 px [[thread_position_in_grid]], constant Frame &f [[buffer(0)]], constant Pass &p [[buffer(1)]],
                       texture2d<float> lit [[texture(0)]], texture2d<float> clean [[texture(1)]], texture2d<float, access::write> out [[texture(2)]]) {
    float4 c = clean.read(px) / p.samples;
    out.write(float4((c.rgb + lit.read(px).rgb) * f.size.w, saturate(c.a)), px);
}

// Halves a picture, wide enough that small lights don't flicker as they move (after Jimenez 2014). The
// first time, a pixel far brighter than its neighbours counts for less: a glint is not a lamp.
// `white` is then the light a display's white is drawn with, many times paper so that the view transform
// gives it back exactly. Up to there things scatter what they look like, or black type on a laptop in
// the shot would turn grey; only light past it scatters in full.
kernel void lens_down(uint2 px [[thread_position_in_grid]], constant float &white [[buffer(0)]],
                      texture2d<float> in [[texture(0)]], texture2d<float, access::write> out [[texture(1)]]) {
    float2 at = (float2(px) + 0.5) / float2(out.get_width(), out.get_height()), one = 1 / float2(in.get_width(), in.get_height());
    float3 sum = 0;
    float whole = 0;
    for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
        if ((x + y) & 1) continue;
        float3 c = in.sample(glide, at + float2(x, y) * one).rgb;
        float w = (abs(x) == 1 ? 0.125 : 0.03125 * (x == 0 ? 2 : 1) * (y == 0 ? 2 : 1));
        if (white > 0) {
            float m = max3(c.r, c.g, c.b), p = pow(max(m, 0.0), CURVE_A), much = min(CURVE_S * p / (p + CURVE_K) + max(m - white, 0.0), LENS_MOST);
            c *= much / max(m, 1e-3); w /= 1 + much;
        }
        sum += c * w; whole += w;
    }
    out.write(float4(sum / whole, 0), px);
}

// Adds each size to the next finer one. The same share for each doubling is light that falls off with
// the square of the distance, as glare in a lens does.
kernel void lens_up(uint2 px [[thread_position_in_grid]], texture2d<float> fine [[texture(0)]], texture2d<float> wide [[texture(1)]], texture2d<float, access::write> out [[texture(2)]]) {
    float2 at = (float2(px) + 0.5) / float2(out.get_width(), out.get_height()), one = 1 / float2(wide.get_width(), wide.get_height());
    float3 sum = 0;
    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) sum += wide.sample(glide, at + float2(x, y) * one).rgb * (x ? 0.25 : 0.5) * (y ? 0.25 : 0.5);
    out.write(float4(fine.read(px).rgb + sum, 0), px);
}

// The line an anamorphic lens draws through a lamp: only what is well above white, drawn out sideways.
// Twice as far each time, so it fades evenly. The first time also softens its upper and lower edge.
kernel void lens_streak(uint2 px [[thread_position_in_grid]], constant uint &step [[buffer(0)]], texture2d<float> in [[texture(0)]], texture2d<float, access::write> out [[texture(1)]]) {
    const float near[4] = {20, 15, 6, 1};
    int2 last = int2(in.get_width(), in.get_height()) - 1;
    int tall = step == 1 ? 3 : 0;
    float3 sum = 0;
    float whole = 0;
    for (int y = -tall; y <= tall; y++) for (int x = -3; x <= 3; x++) {
        float3 c = in.read(uint2(clamp(int2(px) + int2(x * int(step), y), 0, last))).rgb;
        // A flame sixty times white draws a line little stronger than a lamp twenty times white.
        if (step == 1) { float l = luma(c), over = max(l - 4, 0.0); c *= over / ((1 + over / 6) * max(l, 1e-3)); }
        float w = near[abs(x)] * near[abs(y)];
        sum += c * w; whole += w;
    }
    out.write(float4(sum / whole, 0), px);
}

kernel void lens_finish(uint2 px [[thread_position_in_grid]], constant Frame &f [[buffer(0)]], constant Pass &p [[buffer(1)]],
                        texture2d<float> light [[texture(0)]], texture2d<float> bloom [[texture(1)]], texture2d<float> close [[texture(2)]], texture2d<float> streak [[texture(3)]],
                        texture2d<float> shade [[texture(4)]], texture2d<float> sums [[texture(5)]], texture2d<float, access::write> out [[texture(6)]]) {
    float2 size = float2(light.get_width(), light.get_height()), at = float2(px) + 0.5, from = at - size / 2;
    float far = length(size) / 2, r2 = dot(from, from) / (far * far); // 1 in the corners

    // Towards the corners each colour is drawn a little larger than the next, and less sharp.
    float2 fringe = from * r2 * f.rim.y;
    float soft = r2 * f.rim.z * far;
    float4 own = light.read(px);
    if (length(fringe) + soft > 0.05) {
        float3 sum = 0, whole = 0;
        float a = 0;
        for (int k = 0; k < 8; k++) {
            float t = (k + 0.5) / 4 - 1, turn = k * 2.399963;
            float4 c = light.sample(glide, (at + fringe * t + soft * sqrt((k * 5 % 8 + 0.5) / 8) * float2(cos(turn), sin(turn))) / size);
            float3 w = float3(max(-t, 0.0), 1 - abs(t), max(t, 0.0));
            sum += c.rgb * w; whole += w; a += c.a / 8;
        }
        own = float4(sum / whole, a);
    }

    // Light that went astray in the glass is taken from where it was going. Film adds some of its own:
    // strong light goes through, comes back off the base, and mostly the red layer sees it.
    float2 uv = at / size;
    float3 glow = bloom.sample(glide, uv).rgb * f.veil.x + streak.sample(glide, uv).rgb * float3(0.45, 0.7, 1) * f.veil.z;
    float3 back = close.sample(glide, uv).rgb;
    glow += max(back - own.rgb, 0.0) * smoothstep(0.8, 3.0, luma(back)) * float3(1, 0.28, 0.05) * f.veil.y; // paper is not strong light
    float fall = 1 / ((1 + f.rim.x * r2) * (1 + f.rim.x * r2));
    #define SHOWN(c) srgb_encode(f.seed.w & FRAME_HDR ? view_hdr(c) : view_transform(c))
    float a = own.a, dark = 0;
    if (f.seed.w & FRAME_CATCHER) {
        float4 k = shade.read(px);
        dark = k.y > 1e-5 ? sums.read(px).z / p.samples * saturate(1 - k.x / k.y) : 0;
    }
    float3 rgb = a > 1e-4 ? SHOWN((own.rgb * (1 - f.rim.w) / a + glow) * fall) : 0;
    // Beside the things there is no light of the shot's own, only the page: the glow lies over it.
    float3 spill = SHOWN(glow * fall);
    float cover = saturate(a + dark);
    float4 o = float4(rgb * a + spill * (1 - a), cover + (1 - cover) * saturate(max3(spill.r, spill.g, spill.b)));
    if (f.seed.w & FRAME_OPAQUE) o = float4(o.rgb + f.back.rgb * (1 - o.a), 1);
    out.write(o, px);
}
