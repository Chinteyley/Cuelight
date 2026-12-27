// A block of paper: leaves at the sides, and lines of print on its open face when u0 is 1.
void surface(thread Look &s, Spot p) {
    if (abs(p.n.y) < 0.6) {
        float leaf = noise(float3(p.p.x * 3, p.p.y * 2600, p.p.z * 3)) * saturate(1.5 - p.size * 1300) + 0.5 * noise(float3(p.p.x * 6, p.p.y * 700, p.p.z * 6));
        s.color *= 0.93 + 0.13 * leaf;
    } else if (p.u[0] > 0) {
        float2 half_ = float2(p.u[1], p.u[2]) - float2(0.016, 0.022);
        float row = p.p.z / 0.0062, i = floor(row), y = abs(fract(row) - 0.5) * 0.0062;
        float x = p.p.x + 0.0002 * i;
        float word = smoothstep(-0.55, -0.35, noise(float3(x * 190, i * 7.3, 3))) * (0.72 + 0.28 * noise(float3(x * 900, i, 9)));
        float end = half_.x * (chance(float3(i, 2, 2)) < 0.16 ? 0.35 : 1.0);
        float ink = word * (1 - smoothstep(0.0008, 0.0014, y)) * step(abs(p.p.z), half_.y) * step(-half_.x, p.p.x) * step(p.p.x, end);
        s.color *= 1 - 0.62 * ink;
    }
}
