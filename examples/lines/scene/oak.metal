// Oak, cut out of trees: rings in space, so the top, the edge and the end of a board belong together.
// u0 stave width in metres, u1 seed, u2 which way the grain runs (0 x, 1 y, 2 z), u3 board length (0 endless), u4 how dark
struct Cut { float ring, late, seam, own; float3 q; };
static Cut cut_at(Spot p) {
    float3 q = p.u[2] < 0.5 ? p.p : p.u[2] < 1.5 ? p.p.yxz : p.p.zyx;
    float w = p.u[0], row = floor(q.z / w + 0.5), seed = p.u[1];
    float z = q.z - row * w, seam = w * 0.5 - abs(z);
    float col = 0;
    if (p.u[3] > 0) {
        float at = q.x / p.u[3] + chance(float3(row, seed, 1.5));
        col = floor(at);
        seam = min(seam, (0.5 - abs(at - col - 0.5)) * p.u[3]);
    }
    float3 k = float3(row, col, seed);
    float a = chance(k), b = chance(k + 0.31), c = chance(k + 0.67);
    float x = q.x + 3.7 * a + 9.1 * b;
    // Where the heart of the tree lay, seen from this board: it wanders, and that draws the arches
    float2 heart = float2(-(0.050 + 0.110 * a) + (c - 0.5) * 0.05 * x, (b - 0.5) * w * 1.5) + float2(0.006, 0.016) * float2(noise(float3(x * 1.7, a * 9, 0)), noise(float3(x * 1.1, 4, b * 9)));
    float r = length(float2(q.y, z) - heart) + 0.0011 * noise(float3(x * 6, q.y * 30, z * 30)) + 0.0004 * noise(float3(x * 24, q.y * 200, z * 200));
    float turn = r / (0.0026 + 0.0016 * c) + 0.7 * noise(float3(r * 90, a * 7, 0)), f = fract(turn);
    float soft = saturate(1.6 - 1.4 * p.size / 0.0026);
    Cut o;
    o.ring = turn; o.own = a; o.seam = seam; o.q = float3(x, q.y, z);
    o.late = mix(0.42, smoothstep(0.15, 0.85, f) * (1 - smoothstep(0.90, 1.0, f)), soft);
    return o;
}
void surface(thread Look &s, Spot p) {
    Cut c = cut_at(p);
    float3 q = c.q;
    float fibre = fbm(q * float3(9, 230, 230), p.size * 230);
    float cloud = noise(q * float3(1.3, 9, 9));
    float pore = smoothstep(0.25, 0.6, noise(q * float3(42, 750, 750))) * saturate(1.5 - p.size * 700) * (1 - 0.7 * c.late);
    float3 pale = hex(0xC6A47C), deep = hex(0x8E6B49);
    float3 wood = mix(pale, deep, 0.62 * c.late + 0.50 * fibre + 0.22 * cloud);
    wood *= 1 + 0.34 * (c.own - 0.5);
    wood = mix(wood, wood * float3(1.05, 0.98, 0.88), chance(float3(c.own, 3, 1)));
    wood *= 1 - 0.45 * pore;
    wood *= 1 - 0.55 * (1 - smoothstep(0.0, max(0.0007, p.size * 0.7), c.seam)) * saturate(0.0014 / p.size);
    s.color = wood * (1 - p.u[4]);
    s.rough += 0.05 * c.late + 0.12 * pore - 0.05 * cloud;
}
float bump(Spot p) {
    Cut c = cut_at(p);
    float pore = smoothstep(0.25, 0.6, noise(c.q * float3(42, 750, 750))) * saturate(1.5 - p.size * 700);
    return -0.00005 * pore - 0.00012 * (1 - smoothstep(0.0, 0.0009, c.seam)) + 0.000012 * c.late;
}
