// A record: bands of music between smooth gaps. Finer than a pixel, a groove only shows as a softer shine.
static float gap(float r) {
    float g = 0;
    const float at[5] = {0.1035, 0.0905, 0.0790, 0.0668, 0.0585};
    for (int i = 0; i < 5; i++) g = max(g, 1 - smoothstep(0.0004, 0.0009, abs(r - at[i])));
    return max(g, max(smoothstep(0.1185, 0.1195, r), 1 - smoothstep(0.0555, 0.0565, r)));
}
void surface(thread Look &s, Spot p) {
    float r = length(p.p.xz), g = gap(r);
    // Loud and quiet passages
    float loud = noise(float3(r * 900, 1, 0)) * 0.6 + noise(float3(r * 2600, 5, 0)) * 0.4 * saturate(1.5 - p.size * 2600);
    s.color = hex(0x0E0E10) * (1 + 0.35 * loud * (1 - g));
    s.rough = mix(0.24 + 0.06 * loud, 0.12, g);
}
float bump(Spot p) {
    float r = length(p.p.xz);
    return 0.0000035 * sin(r * 6.2832 / 0.0007) * saturate(1.5 - p.size / 0.0003) * (1 - gap(r));
}
