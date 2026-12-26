// Glaze that ran down and pooled, over raw clay. `p.p` is in metres on the object.
float edge(Spot p) {
    return p.p.y - 0.050 + 0.014 * fbm(float3(p.p.xz * 60, 0), p.size * 60) + 0.010 * noise(float3(p.p.xz * 25, 0));
}
void surface(thread Look &s, Spot p) {
    float glazed = smoothstep(0.0, max(p.size, 0.0006), edge(p));
    float cloud = fbm(p.p * 35, p.size * 35);
    float3 clay = hex(0xA9724C) * (1 + 0.25 * fbm(p.p * 300, p.size * 300));
    s.color = mix(clay, mix(hex(0x1F4E5F), hex(0x5E9A96), smoothstep(-0.2, 0.35, cloud)), glazed);
    s.rough = mix(0.85, 0.25, glazed);
    s.coat = glazed * p.u[0];
}
// The glaze is thicker than the clay under it.
float bump(Spot p) {
    return 0.0006 * smoothstep(-0.0005, 0.002, edge(p)) + 0.00006 * fbm(p.p * 500, p.size * 500);
}
