// The one layout shared by Blood (`metal.blood`), the host (`world.m`) and the shaders
// (`trace.metal`, `denoise.metal`). Rows of 16 bytes, so there is no padding to disagree about.
#pragma once
#ifdef __METAL_VERSION__
#include <metal_stdlib>
typedef metal::float4 v4;
typedef metal::uint4 u4;
typedef uint uint32_t;
#else
#include <simd/simd.h>
typedef simd_float4 v4;
typedef simd_uint4 u4;
#endif

struct Matter {
    v4 base;   // linear rgb, metallic
    v4 spec;   // roughness, diffuse roughness, ior, specular weight
    v4 tint;   // specular tint, anisotropy
    v4 coat;   // weight, roughness, ior, how much of the bump it follows
    v4 fuzz;   // rgb, weight
    v4 misc;   // fuzz roughness, subsurface, transmission, wear (roughness variation)
    v4 glow;   // emitted linear rgb, strength of the glow picture
    v4 absorb; // absorption per metre, bump strength
    v4 uv;     // scale x, y, offset x, y
    u4 maps;   // colour picture, recipe (0: none), roughness+metal picture, normal picture
    u4 more;   // glow picture, flags, light index + 1, _
    u4 live;   // the film's own shader, its first number, its first body, _
    v4 deep;   // how far each colour of light wanders inside in metres (0: not at all), thin film in nanometres
    v4 prism;  // how much more blue bends than red, _, _, _
};

struct Item {
    u4 refs; // mesh, first transform key, visibility mask, flags
    struct Matter matter;
};

// One place a thing stands in, and a tint over its colour (sRGB, red lowest).
struct Body { uint32_t item, tint; };

struct Lamp {
    v4 at;    // centre (sun: direction to it), kind
    v4 ex;    // half edge, softness of the border (sun: cosine of its radius; ball and spot: radius)
    v4 ey;    // half edge (spot: where it points), cosine of the spot's edge
    v4 color; // radiance, strength of its picture
    u4 more;  // picture, item + 1, seen by the camera, _
};

struct Eye {
    v4 at;    // position, tangent of half the vertical field
    v4 right; // axis, aperture radius
    v4 up;    // axis, focus distance
    v4 back;  // axis, turn of the surroundings in radians
};

struct Frame {
    v4 size;    // w, h, aspect, exposure multiplier
    u4 count;   // lamps, keys, samples in total, bounces
    u4 seed;    // seed, first sample, samples now, flags
    v4 sky;     // zenith rgb, limit on indirect light
    v4 horizon; // rgb, height of the horizon band
    v4 ground;  // rgb, when this dispatch starts within the shutter
    v4 back;    // backdrop colour as it should look on screen, how much of the shutter it covers
    u4 pace;    // one sample in this many gathers light, the others only look; how many do; glowing things to look for, bounces in a hundred aimed at them
    v4 fog;     // colour, density per metre
    v4 mist;    // height it is full up to, how much it thins per metre above, how much light keeps going forward, how cloudy
    v4 cloud;   // how far the clouds have drifted, one over their size
    v4 around;  // picture of the surroundings: turn in radians, multiplier; how far the fog reaches, _
    u4 place;   // which picture that is, the size asked for (a draft is drawn smaller), `round_of`
    v4 veil;    // the lens: share of the light it scatters, light back from the film, streak, how much narrower than high its opening is
    v4 rim;     // in the corners: how much darker, how far the colours part, how soft; 1 if there is a lens at all
};

// A thing that gives off light without being a lamp, at one place it stands.
struct Glow {
    v4 x, y, z, o; // axes and origin; x.w: how many samples look for it, y.w: running share of all the light
    v4 light;      // what it gives off
    u4 refs;       // item, mesh, triangles, flags and from bit 8 its body
};
// One triangle's odds in an alias table: this one below `keep`, else `other`. `share` is its part of the area.
struct Slot { float keep, share; uint32_t other, _; };

struct Vertex { float px, py, pz, nx, ny, nz, u, v; };

// Which of four rounds sample `n` belongs to. Each round has one sample of every four, spread over the pixel, the
// shutter and the light like all of them are. Of those that gather light (`gathers` in `trace.metal`) only every other
// follows it further and counts double, so a round is right by itself only if it has as many of either: in a multiple of
// 64 samples each has.
static inline uint32_t round_of(uint32_t n) { uint32_t four = n / 4; return (n - 1 - four % 2 + four - four / 4) % 4; }
enum { ROUND_ALL = 15, ROUND_START = 16 }; // `Frame.place.w`: a bit for each round to trace now, and whether they are the first
// The rounds that pixel `k` of a 2 x 2 has when the first has `rounds`: others, so what only some moments of the shutter
// show isn't missed by all four, and what is left of that looks like grain.
static inline uint32_t turned(uint32_t rounds, uint32_t k) { rounds &= ROUND_ALL; return (rounds << k | rounds >> (4 - k)) & ROUND_ALL; }

enum { ITEM_CATCHER = 1, ITEM_THIN = 2, ITEM_PRINTED = 4 };
enum { FRAME_OPAQUE = 1, FRAME_SKY = 2, FRAME_CATCHER = 4, FRAME_GLASS = 8, FRAME_HDR = 16 };
enum { LAMP_RECT = 0, LAMP_SUN = 1, LAMP_SPHERE = 2, LAMP_SPOT = 3 };
enum { SEE_CAMERA = 1, SEE_LIGHT = 2, SEE_SHADOW = 4, SEE_GLASS = 8, SEE_DEEP = 16 };
enum { GLOW_BOTH = 1, GLOW_FLIP = 2, GLOW_MOST = 8 };
// Parts of the tracer few shots need. Each set is compiled by itself, so the others don't pay for it.
enum { WITH_GLOW = 1, WITH_AIM = 2, WITH_SHADER = 4, WITH_FOG = 8, WITH_AROUND = 16, WITH_DEEP = 32, WITH_RAINBOW = 64, WITH_SPOT = 128, WITH_HDR = 256, WITH_OVAL = 512 };
enum { AROUND_W = 256, AROUND_H = 128 }; // cells the surroundings are divided into, to look for light in the brightest
enum { DIALS = 33 }; // what a film's shader is given: seconds, then its 32 numbers
