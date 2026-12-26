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

// Smooth noise, about -1 to 1, with features one unit wide.
static inline float noise(float3 p) {
    float3 i = floor(p), f = p - i, w = f * f * f * (f * (f * 6 - 15) + 10);
    float v[8];
    for (int k = 0; k < 8; k++) {
        float3 c = float3(k & 1, k >> 1 & 1, k >> 2);
        float z = 1 - 2 * chance(i + c), a = 2 * M_PI_F * chance(i + c + 0.5), r = sqrt(max(0.0, 1 - z * z));
        v[k] = dot(float3(r * cos(a), r * sin(a), z), f - c);
    }
    return 1.5 * mix(mix(mix(v[0], v[1], w.x), mix(v[2], v[3], w.x), w.y), mix(mix(v[4], v[5], w.x), mix(v[6], v[7], w.x), w.y), w.z);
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
