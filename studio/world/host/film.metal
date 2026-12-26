// What a film's own material shader is given, and the helpers it may use. A film writes any of these
// in a file of its own and names it with `world.shader`:
//
//     void  surface(thread Look &s, Spot p)   changes what the material already is
//     float bump(Spot p)                      height of the surface in metres, for shading only
//
// Both see the thing before it was placed, so a pattern sticks to it. Pure functions of `p` only.

struct Spot {
    float3 p;     // in the thing's own space, metres
    float3 n;     // which way it faces there
    float3 world; // where that is in the scene
    float2 uv;    // the shape's texture coordinates, metres on most shapes
    float size;   // how wide a pixel is here, in metres: detail finer than this only flickers
    float t;      // seconds, from `world.shader`
    const device float *u; // the numbers it was given, u[0] to u[31]
    uint id;      // which one of a crowd this is, from 0
};

struct Look {
    float3 color; // linear light; `hex(0xE5482D)` turns a designer's colour into it
    float rough;  // 0 mirror, 0.55 matte plastic, 1 chalk
    float metal;
    float coat;   // clear layer on top, 0 to 1
    float3 glow;  // light it gives off; 1 is a white card under a level-1 light
};

static inline float3 hex(uint c) { return srgb_decode(float3(c >> 16 & 255, c >> 8 & 255, c & 255) / 255); }

// 0 to 1, the same every time for the same input.
static inline float chance(float3 p) {
    uint3 q = as_type<uint3>(p + 0.0) * uint3(0x9E3779B1u, 0x85EBCA77u, 0xC2B2AE3Du);
    uint h = q.x ^ (q.y << 11 | q.y >> 21) ^ (q.z << 22 | q.z >> 10);
    h ^= h >> 15; h *= 0x2C1B3C6Du; h ^= h >> 12; h *= 0x297A2D39u; h ^= h >> 15;
    return float(h >> 8) * 0x1p-24f;
}

// Smooth noise, about -1 to 1, with features one unit wide: a random slope at each corner of a cube, blended.
// `chance` at the corners, and half a unit further, taken apart so the eight share their work.
static inline float noise(float3 p) {
    float3 i = floor(p), f = p - i, w = f * f * f * (f * (f * 6 - 15) + 10);
    uint4 h[4];
    for (int k = 0; k < 2; k++) {
        float3 at = i + 0.5 * k;
        uint2 x = as_type<uint2>(at.x + float2(0, 1) + 0.0) * 0x9E3779B1u, y = as_type<uint2>(at.y + float2(0, 1) + 0.0) * 0x85EBCA77u, z = as_type<uint2>(at.z + float2(0, 1) + 0.0) * 0xC2B2AE3Du;
        uint4 xy = x.xyxy ^ rotate(y, uint2(11)).xxyy;
        z = rotate(z, uint2(22));
        h[k * 2] = xy ^ z.x; h[k * 2 + 1] = xy ^ z.y;
    }
    for (int k = 0; k < 4; k++) { h[k] ^= h[k] >> 15; h[k] *= 0x2C1B3C6Du; h[k] ^= h[k] >> 12; h[k] *= 0x297A2D39u; h[k] ^= h[k] >> 15; }
    float4 v[2];
    for (int k = 0; k < 2; k++) {
        float4 z = 1 - 2 * (float4(h[k] >> 8) * 0x1p-24f), a = 2 * M_PI_F * (float4(h[k + 2] >> 8) * 0x1p-24f), r = sqrt(max(0.0, 1 - z * z));
        v[k] = r * (cos(a) * (f.x - float4(0, 1, 0, 1)) + sin(a) * (f.y - float4(0, 0, 1, 1))) + z * (f.z - k);
    }
    float4 u = mix(v[0], v[1], w.z);
    float2 t = mix(u.xy, u.zw, w.y);
    return 1.5 * mix(t.x, t.y, w.x);
}

// Noise on noise, each layer twice as fine and half as strong. Layers finer than `size` fade out, so
// it stays calm from far away: `fbm(p.p * 40, p.size * 40)`.
static inline float fbm(float3 p, float size) {
    float sum = 0, part = 0.5;
    for (int k = 0; k < 8; k++, part *= 0.5, size *= 2, p = float3(p.y, p.z, p.x) * 2.02 + 7.7) {
        float seen = saturate(2 - 3 * size);
        if (seen <= 0) break;
        sum += part * seen * noise(p);
    }
    return sum;
}

// Cells scattered one to a unit cube: distance to the nearest middle, how far it is ahead of the next
// (0 on the border), and the cell's own number 0 to 1.
static inline float3 cells(float3 p) {
    float3 i = floor(p), f = p - i;
    float a = 9, b = 9, id = 0;
    for (int z = -1; z <= 1; z++) for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
        float3 c = float3(x, y, z), q = i + c;
        float d = length(c + float3(chance(q), chance(q + 0.25), chance(q + 0.5)) - f);
        if (d < a) { b = a; a = d; id = chance(q + 0.75); } else b = min(b, d);
    }
    return float3(a, b - a, id);
}

// 1 on a line `width` wide around x = 0, with an edge as soft as a pixel.
static inline float stripe(float x, float width, float size) { return saturate((width * 0.5 - abs(x)) / max(size, 1e-9) + 0.5); }
