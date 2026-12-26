// The grade of a whole film or one shot (`Canvas.look`). Light first (exposure, white balance), then
// the way a colourist works on a picture: lift, gamma, gain, contrast, saturation, a tint in the
// darks and lights, a LUT, and grain last. Black, white and strong colours are where a grade shows
// first, so contrast ends on both, and tints leave white and anything already colourful alone.

struct Develop {
    float4 light; // exposure and white balance, a multiplier for each colour; how much of the look
    float4 lift;  // for each colour; contrast
    float4 gamma; // one over it, for each colour; saturation
    float4 gain;  // for each colour; saturation of the darks
    float4 darks, lights; // a tint and its strength
    float4 more;  // saturation of the lights, grain, how much of the LUT, the frame the grain is for
};

// Even noise around 0, about one canvas unit wide, whatever the film is drawn at.
static float3 silver(float2 p, float frame) {
    float2 i = floor(p), f = p - i;
    float3 sum = 0;
    float whole = 0;
    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
        float2 c = i + float2(x, y), d = float2(x, y) + 0.5 - f, a = fx::hash2(float3(c, frame)), b = fx::hash2(float3(c + 4099, frame));
        float w = exp(-dot(d, d) * 1.6);
        sum += w * (float3(a.x, a.y, b.x) + float3(b.y, a.x, a.y) - 1); whole += w * w;
    }
    return sum / sqrt(whole);
}

kernel void look(texture2d<float> src [[texture(0)]], texture2d<float, access::write> dst [[texture(1)]], texture3d<float> lut [[texture(2)]],
                 constant Develop &g [[buffer(0)]], constant float &scale [[buffer(1)]], uint2 at [[thread_position_in_grid]]) {
    float4 c = src.read(at);
    if (c.a <= 0) { dst.write(c, at); return; }
    float3 was = c.rgb / c.a, v = to_srgb(max(to_linear(max(was, 0.0)) * g.light.rgb, 0.0));
    v = pow(max(v * g.gain.rgb + g.lift.rgb * (1 - v), 0.0), g.gamma.rgb);

    float3 q = fx::to_oklab(v);
    float x = saturate(q.x), past = q.x - x, k = g.lift.w;
    float y = mix(x, x * x * (3 - 2 * x), k) + past;
    // Colour goes with the light, or more contrast would look washed out in the lights and dirty in the darks.
    q.yz *= g.gamma.w * mix(1.0, y / max(q.x, 1e-3), 0.5);
    q.x = y;
    float dark = (1 - x) * (1 - x), high = x * x;
    q.yz *= 1 + (g.gain.w - 1) * dark + (g.more.x - 1) * high;
    float plain = 1 - smoothstep(0.03, 0.14, length(q.yz));
    q.yz += plain * (fx::to_oklab(g.darks.rgb).yz * g.darks.a * dark * smoothstep(0.0, 0.2, x) + fx::to_oklab(g.lights.rgb).yz * g.lights.a * 4 * high * (1 - x));
    v = fx::from_oklab(q);

    if (g.more.z > 0) {
        constexpr sampler s(filter::linear, address::clamp_to_edge);
        float n = lut.get_width();
        float3 in = saturate(v);
        // A LUT knows nothing above white, so what is there goes round it.
        v = mix(v, lut.sample(s, (in * (n - 1) + 0.5) / n).rgb + (v - in), g.more.z);
    }
    v = mix(was, v, g.light.w);
    if (g.more.y > 0) {
        // Strongest in the middle, a little in black, next to nothing in white. Mostly the same for each colour.
        float3 n = silver((float2(at) + 0.5) / scale, g.more.w);
        float l = saturate(fx::luma(v));
        v += g.more.y * mix(float3(n.x), n, 0.25) * mix(0.35, 1.0, smoothstep(0.0, 0.3, l)) * (1 - 0.85 * smoothstep(0.45, 1.0, l));
    }
    dst.write(float4(lit(v) * c.a, c.a), at);
}
