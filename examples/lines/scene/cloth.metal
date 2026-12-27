// Book cloth: a plain weave, rubbed pale where hands and shelves have touched the edges.
// u0..u2 half the size of the thing (0 for no rubbing), u3 how much, u4 threads to a metre
static float weave(Spot p) {
    float2 q = p.uv * p.u[4];
    float seen = saturate(1.6 - 1.5 * p.size * p.u[4]);
    float over = step(0.5, fract((floor(q.x) + floor(q.y)) * 0.5));
    float2 f = abs(fract(q) - 0.5);
    return seen * (mix(1 - 4 * f.x * f.x, 1 - 4 * f.y * f.y, over) - 0.6);
}
void surface(thread Look &s, Spot p) {
    float2 q = p.uv * p.u[4];
    float slub = noise(float3(q.x * 0.05, q.y * 0.9, 1)) + noise(float3(q.x * 0.9, q.y * 0.05, 5));
    s.color *= 1 + 0.16 * weave(p) + 0.05 * slub * saturate(2 - p.size * p.u[4]) + 0.05 * fbm(p.p * 30, p.size * 30);
    if (p.u[0] > 0) {
        float3 d = float3(p.u[0], p.u[1], p.u[2]) - abs(p.p);
        // Near two faces at once is an edge
        float lo = min(d.x, min(d.y, d.z)), hi = max(d.x, max(d.y, d.z)), mid = d.x + d.y + d.z - lo - hi;
        float rub = (1 - smoothstep(0.0, 0.0019, mid + 0.0006 * noise(p.p * 260))) + 0.8 * (1 - smoothstep(0.0, 0.011, hi + 0.003 * noise(p.p * 120))) * (1 - smoothstep(0.0, 0.006, mid));
        s.color = mix(s.color, mix(s.color, hex(0xD9CDB6), 0.42), saturate(rub * p.u[3]));
    }
}
float bump(Spot p) { return 0.00006 * weave(p); }
