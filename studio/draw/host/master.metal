// The last step for a master file: ten bits a channel or more, in Rec.709 or as HDR in Rec.2020.
// H.264 has its own (`to_nv12`), for posting.

// Reference white, 1.0 on the canvas, is 203 nits (ITU-R BT.2408): paper, text and interface sit there,
// and only light kept from a 3D shot goes past it, up to the 1000 nits of a mastering screen.
constant float WHITE_NITS = 203, PEAK_NITS = 1000;
enum { CURVE_SDR = 0, CURVE_HLG = 1, CURVE_PQ = 2 };

struct Master {
    uint curve;
    uint rows;  // of pixels that share one chroma sample: 2 for 4:2:0, 1 for 4:2:2
    float step; // one code value of the file in 16-bit ones: 64 for ten bits, 16 for twelve
};

// A canvas colour as the file's own R'G'B'.
static float3 signal(float3 c, uint curve) {
    if (curve == CURVE_SDR) return saturate(c);
    c = to_linear(max(c, 0.0));
    float3 nits = float3(dot(c, float3(0.627404, 0.329283, 0.043313)), dot(c, float3(0.069097, 0.919540, 0.011362)), dot(c, float3(0.016391, 0.088013, 0.895595)));
    nits = min(nits * WHITE_NITS, PEAK_NITS);
    if (curve == CURVE_PQ) { // SMPTE ST 2084
        float3 p = pow(nits / 10000, 0.1593017578125);
        return pow((0.8359375 + 18.8515625 * p) / (1 + 18.6875 * p), 78.84375);
    }
    // BT.2100 HLG is what a camera saw, not what a screen shows: undo the 1.2 gamma of a 1000-nit screen first.
    float3 e = nits / PEAK_NITS;
    float y = dot(e, float3(0.2627, 0.6780, 0.0593));
    e *= y > 0 ? pow(y, -0.2 / 1.2) : 0;
    return saturate(select(0.17883277 * log(max(12 * e - 0.28466892, 1e-6)) + 0.55991073, sqrt(3 * e), e <= 1.0 / 12));
}

static float3 weights(uint curve) { return curve == CURVE_SDR ? float3(0.2126, 0.7152, 0.0722) : float3(0.2627, 0.6780, 0.0593); }
static float2 chroma_of(float3 c, float l, uint curve) { return float2(c.b - l, c.r - l) / (curve == CURVE_SDR ? float2(1.8556, 1.5748) : float2(1.8814, 1.4746)); }

// Video range in 16 bits, rounded to what the file holds with the same still noise `to_nv12` uses.
static float2 code(float2 v, float zero, float range, float step, uint2 at) {
    return floor((zero + range * v) / step + 0.5 + dither(at) * 0.5) * step / 65535;
}

// Two planes, chroma on the left: 4:2:0 for HEVC, 4:2:2 for ProRes 422.
kernel void to_planes(texture2d<float> src [[texture(0)]], texture2d<float, access::write> luma [[texture(1)]], texture2d<float, access::write> chroma [[texture(2)]],
                      constant Master &m [[buffer(0)]], uint2 at [[thread_position_in_grid]]) {
    uint2 b = at * uint2(2, m.rows), last = uint2(src.get_width() - 1, src.get_height() - 1);
    float3 sum = 0;
    for (uint y = 0; y < m.rows; y++) {
        for (uint x = 0; x < 2; x++) {
            uint2 q = min(b + uint2(x, y), last);
            float3 c = signal(src.read(q).rgb, m.curve);
            luma.write(code(dot(c, weights(m.curve)), 4096, 56064, m.step, q).x, q);
            sum += c * (x == 0 ? 0.5 : 0.25);
        }
        sum += signal(src.read(uint2(b.x > 0 ? b.x - 1 : 0, min(b.y + y, last.y))).rgb, m.curve) * 0.25;
    }
    sum /= m.rows;
    chroma.write(float4(code(chroma_of(sum, dot(sum, weights(m.curve)), m.curve), 32768, 57344, m.step, at), 0, 0), at);
}

// Every pixel its own colour and alpha, for ProRes 4444: A Y Cb Cr. The colour isn't scaled by its alpha.
kernel void to_ayuv(texture2d<float> src [[texture(0)]], texture2d<float, access::write> dst [[texture(1)]], constant Master &m [[buffer(0)]], uint2 at [[thread_position_in_grid]]) {
    float4 c = src.read(at);
    float3 v = signal(c.a > 0 ? c.rgb / c.a : 0, m.curve);
    float l = dot(v, weights(m.curve));
    dst.write(float4(saturate(c.a), code(l, 4096, 56064, m.step, at).x, code(chroma_of(v, l, m.curve), 32768, 57344, m.step, at)), at);
}
