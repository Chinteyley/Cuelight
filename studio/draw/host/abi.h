// The one layout shared by Blood (`canvas.blood`), this host and the shaders (`draw.metal`).
// Every struct is plain 16-byte rows, so there is no padding to disagree about.
#pragma once
#ifdef __METAL_VERSION__
#include <metal_stdlib>
typedef metal::float4 v4;
typedef metal::uint4 u4;
#else
#include <simd/simd.h>
typedef simd_float4 v4;
typedef simd_uint4 u4;
#endif

// One drawn quad. `m0..m2` rows map local (x, y, 1) to device pixels (x', y', w').
struct Inst {
    v4 m0;    // w: opacity
    v4 m1;    // w: blur sigma, local units
    v4 m2;    // w: stroke width, local units (0 fills)
    v4 rect;  // x, y, w, h
    v4 radii; // tl, tr, br, bl; a glyph or path keeps origin x, origin y, scale here
    v4 color; // straight sRGB, multiplies the paint
    u4 refs;  // kind | flags << 8 | blend << 16, paint, shape, clip
};

// Gradient or picture. Index 0 is reserved for "solid".
struct Paint {
    v4 geo;    // linear: x0 y0 x1 y1; radial: cx cy rx ry; conic: cx cy angle 0; image: x y w h of the picture in local space
    u4 meta;   // kind, stop count, texture, flags
    v4 pos[2]; // stop offsets
    v4 col[8]; // straight sRGB stops
};

// A rounded rectangle or an outline in its own space, tested per pixel. `n0..n2` rows map device to local.
struct Clip {
    v4 n0, n1, n2;
    v4 rect;
    v4 radii;
    u4 meta; // parent clip, flags, shape
};

struct Shape {
    v4 bounds; // x0, y0, x1, y1
    u4 meta;   // first band, band count, _, _
};

struct Globals {
    v4 size; // device w, h, canvas scale, seconds of shutter this instant stands for
    v4 seed; // frame, sub, _, _
};

enum { KIND_RECT = 0, KIND_SHADOW = 1, KIND_SHAPE = 2, KIND_INSET = 3 };
enum { FLAG_SMOOTH = 1, FLAG_ELLIPSE = 2, FLAG_OUTLINE = 4 };
enum { PAINT_LINEAR = 1, PAINT_RADIAL = 2, PAINT_CONIC = 3, PAINT_IMAGE = 4 };
// Records longer than one Paint: a head, then plain numbers in the Paints after it, 48 to each. Kept
// in the same table, so everything that carries or compares a list carries these too. `meta.w` is how
// many Paints follow. A record's pictures come before its numbers: id, stamp, width, height.
//   PROGRAM geo: seconds, how far it has moved, numbers in `data`, pictures
//   MESH    geo: columns, rows, white over the back, pixels to the unit; meta.y: picture, meta.z: back picture
//   SWARM   geo: seconds, seed, count, rule; meta.y: colour stops, meta.z: pictures
enum { PAINT_PROGRAM = 5, PAINT_MESH = 6, PAINT_SWARM = 7 };
enum { IMAGE_PREMULTIPLIED = 1, IMAGE_MASK = 2 };
