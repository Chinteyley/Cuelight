// A rubber balloon with the sun behind it: what goes in on one side comes out red on the other.
// u0..u2 toward the sun in the balloon's own space, u3 how much sun, u4..u6 toward the lamp, u7 how much of that
void surface(thread Look &s, Spot p) {
    float neck = 1 - smoothstep(-0.150, -0.085, p.p.y), crown = smoothstep(0.128, 0.141, p.p.y);
    // Stretched thin it is bright; at the neck and the crown the rubber is thick and dark
    s.color = mix(s.color, s.color * float3(0.62, 0.45, 0.45), saturate(neck + 0.45 * crown));
    float3 sun = float3(p.u[0], p.u[1], p.u[2]);
    float lee = saturate(0.55 - 0.75 * dot(normalize(p.n), sun));
    s.glow = float3(1.0, 0.045, 0.030) * p.u[3] * lee * lee * (1 - 0.7 * neck);
    // A lamp is near and shines through both skins: brightest where it goes in, never quite dark
    float side = 0.5 + 0.5 * dot(normalize(p.n), float3(p.u[4], p.u[5], p.u[6]));
    s.glow += float3(1.0, 0.040, 0.022) * p.u[7] * (0.20 + 0.80 * side * side);
}
