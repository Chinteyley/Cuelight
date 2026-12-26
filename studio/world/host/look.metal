// How linear light becomes a picture: exposure, then a filmic curve whose highlights roll off to
// white slowly. It is exactly invertible, so a laptop's screen can show the colours it was given.
using namespace metal;

constant float CURVE_A = 1.25, CURVE_K = 0.5505, CURVE_S = 1.0247, DESATURATE = 0.10;

static inline float luma(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }
static inline float3 srgb_encode(float3 c) { return select(1.055 * pow(max(c, 0.0), 1.0 / 2.4) - 0.055, c * 12.92, c <= 0.0031308); }
static inline float3 srgb_decode(float3 c) { return select(pow((max(c, 0.0) + 0.055) / 1.055, 2.4), c / 12.92, c <= 0.04045); }

static inline float3 view_transform(float3 c) {
    c = max(c, 0.0);
    c = mix(c, float3(luma(c)), DESATURATE);
    float3 p = pow(c, CURVE_A);
    c = CURVE_S * p / (p + CURVE_K);
    float l = luma(c);
    return saturate((c - l * DESATURATE) / (1 - DESATURATE));
}

// For an HDR screen: the same curve as far as a light grey, then a slower one towards 1000 nits, so a
// highlight keeps the light the other gives up at white. 1 is reference white, 203 nits.
constant float HDR_FROM = 0.75, HDR_AT = 1.38530, HDR_SLOPE = 0.18141, HDR_REST = 1000.0 / 203 - HDR_FROM;

static inline float3 view_hdr(float3 c) {
    c = max(c, 0.0);
    c = mix(c, float3(luma(c)), DESATURATE);
    float3 p = pow(c, CURVE_A), past = max(c - HDR_AT, 0.0) * HDR_SLOPE;
    c = select(HDR_FROM + past / (1 + past / HDR_REST), CURVE_S * p / (p + CURVE_K), c <= HDR_AT);
    float l = luma(c);
    return max((c - l * DESATURATE) / (1 - DESATURATE), 0.0);
}

// A display's own colours, given back exactly: its white is paper white, not a highlight.
static inline float3 view_hdr_inverse(float3 c) {
    c = mix(c, float3(luma(c)), DESATURATE);
    float3 past = max(c - HDR_FROM, 0.0);
    past /= 1 - past / HDR_REST;
    c = select(HDR_AT + past / HDR_SLOPE, pow(CURVE_K * min(c, HDR_FROM) / (CURVE_S - min(c, HDR_FROM)), 1 / CURVE_A), c <= HDR_FROM);
    float l = luma(c);
    return max((c - l * DESATURATE) / (1 - DESATURATE), 0.0);
}

static inline float3 view_inverse(float3 c) {
    c = mix(c, float3(luma(c)), DESATURATE);
    c = clamp(c, 0.0, 0.985);
    c = pow(CURVE_K * c / (CURVE_S - c), 1 / CURVE_A);
    float l = luma(c);
    return max((c - l * DESATURATE) / (1 - DESATURATE), 0.0);
}
