// Lime plaster put on by hand: long shallow strokes of a trowel, and a colour that isn't quite even.
static float strokes(Spot p) {
    float3 q = p.p + 0.05 * noise(p.p * 3.1);
    float lay = noise(float3(q.x * 5 + q.y * 3.5, q.y * 13 - q.x * 4, 2)) + 0.6 * noise(float3(q.x * 9 - q.y * 7, q.y * 17 + q.x * 8, 7));
    return lay + 0.35 * fbm(q * 34, p.size * 34);
}
void surface(thread Look &s, Spot p) {
    float cloud = fbm(p.p * 2.3 + 11, p.size * 2.3), lay = strokes(p);
    s.color *= 1 + 0.050 * cloud + 0.014 * lay;
    s.color *= mix(float3(1), float3(1.012, 1.0, 0.982), cloud);
}
float bump(Spot p) { return 0.00050 * strokes(p) + 0.000030 * fbm(p.p * 420, p.size * 420); }
