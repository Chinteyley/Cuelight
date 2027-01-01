// The quick preview. Triangles are rasterized straight into the picture at its full size, and lamps light them
// by formula, so a plain surface has no grain. What formulas can't know, which is shadows, the light other
// things give back, mirrors, glass and fog, comes from a few rays for every fourth pixel (`raster_light`),
// smoothed (`raster_calm`) and looked up. Nothing is blurred by movement or out of focus.

constant uint SHADES_BY = 4, GATHERS_BY = 4; // rays for each lamp's shadow, and for light from around

struct Placed { packed_float3 x, y, z, o; uint options, mask, offset, part; }; // Metal's own instance, as `placed` fills it in
struct Corner { float4 at [[position]]; uint body [[flat]]; };
struct Shown { float4 lit [[color(0)]], clean [[color(1)]], catcher [[color(2)]]; }; // as `finish` takes them, for one sample

vertex Corner raster_corner(uint n [[vertex_id]], uint body [[instance_id]], constant World &w [[buffer(0)]], const device Placed *placed [[buffer(1)]]) {
    Vertex a = w.meshes[w.items[w.bodies[body].item].refs.x].v[n];
    Placed m = placed[body];
    View eye = view_at(w, 0);
    float3 p = float3x3(float3(m.x), float3(m.y), float3(m.z)) * float3(a.px, a.py, a.pz) + float3(m.o) - eye.at;
    float2 at = float2(dot(p, eye.right) / w.f.size.z, dot(p, eye.up)) / eye.tan;
    return {float4(at, 1e-3, -dot(p, eye.back)), body}; // depth runs from 1 a millimetre away to 0 at infinity
}
vertex float4 raster_screen(uint n [[vertex_id]]) { return float4(n == 1 ? 3 : -1, n == 2 ? 3 : -1, 0, 1); }

// --- lamps by formula -------------------------------------------------------------------------

// What a lamp sends out on average.
static float3 lamp_mean(constant World &w, constant Lamp &l) {
    if (l.more.x) return l.color.rgb * view_inverse(srgb_decode(w.pics[l.more.x].t.sample(pics_smp, float2(0.5), level(20)).rgb)) * l.color.w;
    return uint(l.at.w) == LAMP_RECT ? l.color.rgb * mix(0.18, 1.0, sq(1 - 0.5 * min(l.ex.w, 1.0))) : l.color.rgb;
}

// The cosine to something round as wide as `s` (the sine of half its angle), less what is below the horizon.
static float above(float c, float s) { return c >= s ? c : sq(max(c + s, 0.0)) / max(4 * s, 1e-6); }

// How much of everything a surface facing `n` sees is this lamp, with nothing in between.
static float lamp_part(constant Lamp &l, float3 p, float3 n) {
    uint kind = uint(l.at.w);
    if (kind == LAMP_SUN) return 2 * (1 - l.ex.w) * above(dot(n, l.at.xyz), sqrt(max(1 - sq(l.ex.w), 0.0)));
    float3 to = l.at.xyz - p;
    float d2 = dot(to, to);
    if (kind != LAMP_RECT) return min(sq(l.ex.w) / d2, 1.0) * above(dot(n, to) / sqrt(d2), min(l.ex.w / sqrt(d2), 1.0)) * beam(l, to / sqrt(d2));
    if (dot(to, cross(l.ex.xyz, l.ey.xyz)) >= 0) return 0;
    float3 c[4] = {normalize(to - l.ex.xyz - l.ey.xyz), normalize(to + l.ex.xyz - l.ey.xyz), normalize(to + l.ex.xyz + l.ey.xyz), normalize(to - l.ex.xyz + l.ey.xyz)}, sum = 0;
    for (int k = 0; k < 4; k++) {
        float3 a = c[k], b = c[(k + 1) & 3], x = cross(a, b);
        float s = length(x);
        if (s > 1e-7) sum += x / s * atan2(s, dot(a, b));
    }
    sum /= 2 * PI;
    if (dot(sum, to) < 0) sum = -sum;
    float whole = length(sum); // as much as a ball of this sine squared would give
    return whole > 1e-9 ? whole * above(dot(sum, n) / whole, sqrt(whole)) : 0;
}

// How much of a reflection toward `r` is this lamp; `blur` is how far, in radians, the surface spreads it.
static float lamp_lobe(constant Lamp &l, float3 p, float3 r, float blur, thread float2 &uv, thread float &far) {
    uv = 0; far = 1e9;
    if (uint(l.at.w) != LAMP_RECT) {
        bool sun = uint(l.at.w) == LAMP_SUN;
        float3 to = sun ? l.at.xyz : l.at.xyz - p;
        float dist = length(to), wide = sun ? acos(l.ex.w) : asin(min(l.ex.w / dist, 1.0)), off = acos(clamp(dot(r, to / dist), -1.0, 1.0)), whole = sq(wide) + sq(blur);
        if (!sun) far = dist;
        return mix(1 - smoothstep(0.95, 1.05, off / wide), exp(-sq(off) / whole) * sq(wide) / whole, saturate(2 * blur / wide)) * beam(l, to / dist);
    }
    float3 n = cross(l.ex.xyz, l.ey.xyz);
    float down = dot(r, n);
    if (down >= 0) return 0;
    far = dot(l.at.xyz - p, n) / down;
    if (far <= 0) return 0;
    float3 q = p + far * r - l.at.xyz;
    float2 half_ = float2(length(l.ex.xyz), length(l.ey.xyz)), at = float2(dot(q, l.ex.xyz), dot(q, l.ey.xyz)) / (half_ * half_);
    float2 soft = max(far * blur / half_, 1e-3);
    float2 part = saturate((1 - at) / soft * 0.5 + 0.5) - saturate((-1 - at) / soft * 0.5 + 0.5);
    uv = clamp(at, -1.0, 1.0);
    return part.x * part.y;
}
// The same with the wide skirt real surfaces have.
static float lamp_shine(constant Lamp &l, float3 p, float3 r, float blur, thread float2 &uv, thread float &far) {
    float2 uv_; float far_;
    return 0.65 * lamp_lobe(l, p, r, blur, uv, far) + (blur > 0.01 ? 0.35 * lamp_lobe(l, p, r, 3 * blur, uv_, far_) : 0.35 * lamp_lobe(l, p, r, blur, uv_, far_));
}
// The place on the lamp nearest to where a mirror would show it, from `p`.
static float3 nearest(constant Lamp &l, float3 p, float3 r) {
    if (uint(l.at.w) == LAMP_SUN) return l.at.xyz;
    float3 to = l.at.xyz - p, n = cross(l.ex.xyz, l.ey.xyz);
    if (uint(l.at.w) != LAMP_RECT) return to;
    float3 q = dot(to, n) / min(dot(r, n), -0.2 * length(n)) * r - to;
    return to + clamp(dot(q, l.ex.xyz) / length_squared(l.ex.xyz), -1.0, 1.0) * l.ex.xyz + clamp(dot(q, l.ey.xyz) / length_squared(l.ey.xyz), -1.0, 1.0) * l.ey.xyz;
}
// The distance within which, in radians, a mirror this rough finds most of what it reflects.
static float blur_of(float a) { return 2.2 * a; }

static uint morton(uint2 px) { return spread(px.x) | spread(px.y) << 1; }
// Through the picture at `at`, 0 to 1 and y down; one metre along the camera's axis.
static float3 way_at(constant World &w, View eye, float2 at) {
    float2 ndc = float2(at.x * 2 - 1, 1 - at.y * 2) * float2(w.f.size.z, 1) * eye.tan;
    return ndc.x * eye.right + ndc.y * eye.up - eye.back;
}

// How dull the surface is: 0 shows one clear reflection, 1 only its surroundings at large.
static float dull_of(thread const Surf &s) { return s.coat > 0.05 ? 0 : smoothstep(0.1, 0.35, sqrt(s.ax * s.ay)); }

constexpr sampler glide_(filter::linear, address::clamp_to_edge);

// --- what rays find, for every fourth pixel -----------------------------------------------------

static void plain_floor(thread Surf &s) { s.base = 0.3; s.metal = s.trans = s.coat = s.fuzz_w = 0; s.glow = 0; s.f0 = 0; } // a catcher, to everything but the camera

// Something a ray ran into, lit by the one lamp that matters, more or less, and its shadow. Without `glows`
// it leaves out light that whoever asks has counted already, and its shine is spread, or a few rays would find it as spots.
[[gnu::noinline]] static float3 met(constant World &w, thread const Hit &h, float3 o, float3 d, float spread, float2 u, float roll, bool glows) {
    Surf s = surface(w, h, o, d, spread, 2, nullptr);
    if (s.catcher) plain_floor(s);
    if (!glows && GLOWS && w.picks[h.instance_id] > 0) s.glow = 0;
    Shares k = shares(s, -d);
    float3 p = lift(s.p, s.ng), r = reflect(d, s.n), light = 0;
    float total = 0;
    uint which = 0;
    for (uint i = 0; i < w.f.count.x; i++) {
        constant Lamp &l = w.lamps[i];
        if (l.more.y == s.item + 1) continue;
        float2 uv; float far;
        float3 c = lamp_mean(w, l) * (k.diff_albedo * lamp_part(l, p, s.n) + k.spec_albedo * lamp_shine(l, p, r, max(blur_of(s.ax), glows ? 0.0 : 0.6), uv, far));
        float x = luma(c);
        if (x <= 0) continue;
        total += x;
        float chance = x / total;
        if (roll < chance) { light = c / x; which = i; roll /= chance; } else roll = (roll - chance) / (1 - chance);
    }
    if (total > 0) {
        Aim a = lamp_aim(w, w.lamps[which], p, u);
        light *= total * (a.pdf > 0 ? reach(w, p, a.d, a.far * 0.9999) : 0);
    }
    return s.glow + light + k.diff_albedo * far_light(w, s.n, 0.75) * 0.8 + k.spec_albedo * far_light(w, r, s.rough);
}

// What a mirror shows; `open`: whether lamps show in it too, which are drawn by formula.
static float4 mirrored(constant World &w, float3 o, float3 d, float blur, float spread, float2 u, float roll) {
    Hit h = cast(w, ray(o, d, 0, 1e6), SEE_LIGHT, false);
    if (h.type == intersection_type::none) return float4(far_light(w, d, blur * 0.5), 1);
    float open = 1;
    for (uint i = 0; i < w.f.count.x; i++) {
        float2 uv; float pdf, far = w.lamps[i].more.y ? -1 : lamp_hit(w.lamps[i], o, d, uv, pdf);
        if (far > h.distance) open = 0;
    }
    return float4(met(w, h, o, d, spread, u, roll, true), open);
}

// Light from around: what glows and what a few rays find, and in `a` how much of the lamps' light gets here.
// For a catcher: that light, the same with nothing in the way, and nothing.
static float4 around_here(constant World &w, thread const Surf &s, uint at) {
    float3 p = lift(s.p, s.ng), sum = 0, full = 0;
    float got = 0, due = 0, through_ = s.thin ? s.sss * 0.5 : 0;
    for (uint i = 0; i < w.f.count.x; i++) {
        constant Lamp &l = w.lamps[i];
        if (l.more.y == s.item + 1) continue;
        bool over = through_ > 0 && lamp_part(l, p, s.n) < lamp_part(l, p, -s.n); // lit from behind, through paper or a leaf
        float3 n = over ? -s.n : s.n, ng = over ? -s.ng : s.ng, from = over ? lift(s.p, -s.ng) : p;
        float part = lamp_part(l, p, n) * luma(lamp_mean(w, l)) * (over ? through_ : 1 - through_), open = 0, all_ = 0;
        if (part <= 1e-6) continue;
        for (uint k = 0; k < SHADES_BY; k++) {
            Rand q = {at * SHADES_BY + k, w.f.seed.x, 20 + i};
            Aim a = lamp_aim(w, l, p, q.two());
            float c = dot(a.d, n);
            if (a.pdf <= 0 || c <= 0) continue;
            all_ += c;
            if (dot(a.d, ng) > 0) open += c * luma(reach(w, from, a.d, a.far * 0.9999));
        }
        due += part;
        if (all_ > 0) got += part * open / all_;
    }
    if (GLOWS) for (uint i = 0; i < min(w.f.pace.z, uint(GLOW_MOST)); i++) for (uint n = 0; n < SHADES_BY; n++) {
        Rand q = {at * SHADES_BY + n, w.f.seed.x, 60 + i};
        uint which = i;
        float times = 1.0 / SHADES_BY;
        if (w.f.pace.z > GLOW_MOST) { which = min(uint((float(i) + q.two().x) / GLOW_MOST * w.f.pace.z), w.f.pace.z - 1); times *= float(w.f.pace.z) / GLOW_MOST; }
        Aim a = glow_aim(w, w.glows[which], p, q.two());
        float c = dot(a.d, s.n);
        if (a.pdf <= 0) continue;
        if (DEEP && any(s.deep > 0)) sum += a.light * min(1 / (a.pdf * 4 * PI), 1.0) * times * exp(-a.far / max(5 * s.deep, 1e-6)); // through the wax, from wherever it is
        if (c <= 0 || dot(a.d, s.ng) <= 0) continue;
        float3 light = a.light * min(c / (a.pdf * PI), 1.0) * times;
        full += light;
        sum += light * reach(w, p, a.d, a.far * 0.9999);
    }
    for (uint n = 0; n < GATHERS_BY; n++) {
        Rand q = {at * GATHERS_BY + n, w.f.seed.x, 90};
        float2 e = disk(q.two()), u = q.two();
        float3 d = e.x * s.t + e.y * s.b + sqrt(max(0.0, 1 - dot(e, e))) * s.n, sky_ = far_light(w, d, 0.4) / GATHERS_BY;
        full += sky_;
        if (dot(d, s.ng) <= 0) continue;
        Hit h = cast(w, ray(p, d, 0, 1e6), SEE_LIGHT, false);
        sum += h.type == intersection_type::none ? sky_ : met(w, h, p, d, h.distance * 0.3, u, q.two().x, false) / GATHERS_BY;
    }
    if (s.catcher) return float4(luma(sum) + got, luma(full) + due, 0, 1);
    return float4(sum, due > 0 ? got / due : 1);
}

// What the lamps give a surface that faces `n`, with nothing in the way; `r` is where it mirrors, as blurred as `blur` says.
struct Lamps { float3 soft, shine; };
static Lamps lamps_on(constant World &w, thread const Surf &s, float3 r, float blur, float open) {
    Lamps z = {0, 0};
    float first = 1e9, clear = 1; // the nearest lamp mirrored so far, and how much is still to see past them
    float through_ = s.thin ? s.sss * 0.5 : 0;
    for (uint i = 0; i < w.f.count.x; i++) {
        constant Lamp &l = w.lamps[i];
        if (l.more.y == s.item + 1) continue;
        float3 c = lamp_mean(w, l);
        z.soft += c * (lamp_part(l, s.p, s.n) * (1 - through_) + (through_ > 0 ? lamp_part(l, s.p, -s.n) * through_ : 0));
        float2 uv; float far, part = l.more.y ? 0 : lamp_shine(l, s.p, r, blur, uv, far) * open;
        if (part <= 0) continue;
        c = mix(lamp_light(w, l, uv), c, saturate(blur * 4)) * part;
        z.shine = far < first ? z.shine * (1 - part) + c : z.shine + clear * c;
        first = min(first, far); clear *= 1 - part;
    }
    return z;
}

// A surface that isn't clear, from the light around it and what it mirrors.
static float3 lit_by(constant World &w, thread const Surf &s, float3 d, float4 light, float4 seen) {
    Shares k = shares(s, -d);
    float a = sqrt(s.ax * s.ay), dull = dull_of(s);
    float3 r = reflect(d, s.n);
    Lamps own = lamps_on(w, s, r, blur_of(a), 1);
    own.shine *= 0.65;
    float3 skirt = 0;
    for (uint i = 0; i < w.f.count.x; i++) { // the wide skirt a real reflection has, from the lamp's nearest place
        constant Lamp &l = w.lamps[i];
        if (l.more.y == s.item + 1) continue;
        float3 to = normalize(nearest(l, s.p, r));
        skirt += lamp_mean(w, l) * min(lamp_part(l, s.p, to) * PI * scatter(s, k, -d, to).spec, 0.35 * k.spec_albedo);
    }
    float3 body = k.spec_albedo, c = k.diff_albedo * (light.rgb + own.soft * light.a);
    if (s.coat > 0) {
        float2 e = env_fit(s.coat_rough, saturate(-dot(d, s.nc)));
        float coat = s.coat * (s.coat_f0 * e.x + e.y);
        body = max(body - coat, 0.0);
        c += coat * (seen.rgb + lamps_on(w, s, reflect(d, s.nc), blur_of(s.ca), seen.a).shine);
    }
    return c + body * mix(seen.rgb, light.rgb, dull) + (body * own.shine + skirt) * mix(seen.a, light.a, dull);
}

// Through glass until something else shows, with what the first side mirrors.
static float3 through(constant World &w, Surf s, float3 d, uint at, float cone, float gone) {
    float3 sum = 0, left = 1, inside = 0;
    for (uint n = 0; n < 8; n++) {
        Rand q = {at, w.f.seed.x, 110 + 4 * n};
        float2 u = q.two(), v = q.two();
        float eta = s.back ? s.ior : 1 / s.ior, c = saturate(-dot(d, s.n)), f = fresnel(c, s.thin ? 1 / s.ior : eta);
        if (s.thin) f = 2 * f / (1 + f);
        float3 t = s.thin ? d : refract(d, s.n, eta), back = f;
        if (RAINBOW && s.film > 0 && f < 1) back = filmed(max(c, 0.02), s.film, s.thin ? 0 : sq((s.ior - 1) / (s.ior + 1)));
        if (n < 2 && (s.thin || !s.back)) {
            float3 r = reflect(d, s.n);
            float4 seen = mirrored(w, lift(s.p, s.ng), r, blur_of(s.ax), gone * cone, u, v.x);
            sum += left * back * (seen.rgb + lamps_on(w, s, r, blur_of(s.ax), seen.a).shine);
        }
        if (dot(t, t) < 0.5) t = reflect(d, s.n);
        else {
            left *= (1 - back) * (s.thin ? s.base : sqrt(s.base));
            if (!s.thin) inside = s.back ? float3(0) : s.absorb;
        }
        d = normalize(t);
        float3 o = dot(d, s.ng) > 0 ? lift(s.p, s.ng) : lift(s.on, -s.ng);
        Hit h = cast(w, ray(o, d, 0, 1e6), SEE_LIGHT | SEE_GLASS, false);
        bool none = h.type == intersection_type::none;
        for (uint i = 0; i < w.f.count.x; i++) {
            float2 uv; float pdf;
            float far = w.lamps[i].more.y ? -1 : lamp_hit(w.lamps[i], o, d, uv, pdf);
            if (far > 0 && (none || far < h.distance)) return sum + left * lamp_light(w, w.lamps[i], uv) * beam(w.lamps[i], d);
        }
        if (none) return sum + left * far_light(w, d, 0);
        if (any(inside > 0)) left *= exp(-inside * h.distance);
        gone += h.distance;
        if (!(w.items[w.bodies[h.instance_id].item].refs.z & SEE_GLASS)) {
            if (n > 2) return sum + left * met(w, h, o, d, gone * cone, v, u.x, true);
            s = surface(w, h, o, d, gone * cone, 1, nullptr);
            if (s.catcher) plain_floor(s);
            s.catcher = false;
            float4 light = around_here(w, s, at);
            return sum + left * (s.glow + lit_by(w, s, d, light, float4(light.rgb, light.a)));
        }
        s = surface(w, h, o, d, gone * cone, 1, nullptr);
    }
    return sum;
}

kernel void raster_light(uint2 px [[thread_position_in_grid]], constant World &w [[buffer(0)]],
                         texture2d<float, access::write> light [[texture(0)]], texture2d<float, access::write> seen [[texture(1)]],
                         texture2d<float, access::write> guide [[texture(2)]], texture2d<float, access::write> mist [[texture(3)]]) {
    View eye = view_at(w, 0);
    float2 at = (float2(px) + 0.5) / float2(light.get_width(), light.get_height());
    float3 way = way_at(w, eye, at), d = normalize(way);
    uint m = morton(px);
    Hit h = cast(w, ray(eye.at, d, 0, 1e6), SEE_CAMERA, false);
    bool none = h.type == intersection_type::none;
    if (FOG) {
        Rand q = {m, w.f.seed.x, 150};
        mist.write(float4(fog_light(w, q, eye.at, d, min(none ? 1e9 : h.distance, w.f.around.z), true, at * w.f.size.xy), 0), px);
    }
    if (none) { light.write(float4(0), px); seen.write(float4(0), px); guide.write(float4(0), px); return; }
    float cone = 2 * eye.tan / light.get_height();
    Surf s = surface(w, h, eye.at, d, cone * h.distance, 0, nullptr);
    float4 z = 0, r = 0;
    if (s.trans > 0.5) r = float4(through(w, s, d, m, cone, h.distance), 1);
    else {
        z = around_here(w, s, m);
        if (!s.catcher && dull_of(s) < 1) {
            Rand q = {m, w.f.seed.x, 100};
            float2 u = q.two(), v = q.two(), e = q.two();
            bool coat = s.coat > 0.05;
            float3 to = reflect(d, coat ? s.nc : s.n), x, y;
            basis(to, x, y);
            float2 off = disk(e);
            float part = min(length_squared(off), 0.97);
            off *= tan(min(2 * atan((coat ? s.ca : sqrt(s.ax * s.ay)) * sqrt(part / (1 - part))), 1.2)) / max(sqrt(part), 1e-4);
            to = normalize(to + off.x * x + off.y * y);
            r = dot(to, s.ng) > 0 ? mirrored(w, lift(s.p, s.ng), to, 0, cone * h.distance, v, u.x) : float4(z.rgb, 0);
        }
    }
    if (!all(isfinite(z))) z = 0;
    if (!all(isfinite(r))) r = 0;
    light.write(z, px);
    seen.write(r, px);
    guide.write(float4(s.ng * (1 + blur_of(s.coat > 0.05 ? s.ca : sqrt(s.ax * s.ay))), h.distance / length(way)), px); // longer where its mirror blurs more
}

// --- smoothed and looked up -------------------------------------------------------------------

// Whether two places belong to one surface: they face the same way and lie in one plane. `from` and `to` are as seen from the camera.
static float alike(float3 n, float3 from, float4 guide, float3 to) {
    return guide.w > 0 ? pow(saturate(dot(n, normalize(guide.xyz))), 16) * exp(-abs(dot(n, to * guide.w - from)) / (0.004 * length(from))) : 0;
}

// Light from around is smoothed widely, shadows only where they agree, or they would lose their edges, and
// mirrors as widely as the surface blurs them. Where a surface is too small to have neighbours, anything as far away will do.
kernel void raster_calm(uint2 px [[thread_position_in_grid]], constant World &w [[buffer(0)]], constant int &step [[buffer(1)]],
                        texture2d<float> light [[texture(0)]], texture2d<float> seen [[texture(1)]], texture2d<float> guide [[texture(2)]], texture2d<float> mist [[texture(3)]],
                        texture2d<float, access::write> light_out [[texture(4)]], texture2d<float, access::write> seen_out [[texture(5)]], texture2d<float, access::write> mist_out [[texture(6)]]) {
    const float K[3] = {0.375, 0.25, 0.0625};
    View eye = view_at(w, 0);
    float2 size = float2(light.get_width(), light.get_height());
    float4 g = guide.read(px), a = 0, loose = 0, mine = light.read(px), shows = seen.read(px), b = 0;
    float3 from = way_at(w, eye, (float2(px) + 0.5) / size) * g.w, c = 0;
    float whole = 0, whole_loose = 0, whole_a = 0, whole_b = 0, shade = 0, tone = luma(shows.rgb), blur = max(length(g.xyz) - 1, 0.0);
    float3 n = normalize(g.xyz);
    for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
        uint2 q = uint2(clamp(int2(px) + int2(x, y) * step, 0, int2(size) - 1));
        float k = K[abs(x)] * K[abs(y)];
        if (FOG) c += k * mist.read(q).rgb;
        if (g.w <= 0) continue;
        float4 l = light.read(q), m = seen.read(q), o = guide.read(q);
        float near_ = k * exp(-abs(o.w - g.w) / (0.02 * g.w));
        k *= alike(n, from, o, way_at(w, eye, (float2(q) + 0.5) / size));
        a += k * l; whole += k;
        loose += near_ * l; whole_loose += near_;
        float lit = step > 1 ? k * exp(-sq((l.a - mine.a) / 0.12)) : k;
        shade += lit * l.a; whole_a += lit;
        float same = k * exp(-3 * abs(luma(m.rgb) - tone) / (tone + 0.02) * (step == 1 && blur > 0.005 ? 0 : saturate(1 - 8 * blur))) * (step > 2 * int(1 + 20 * blur) && (x || y) ? 0 : 1);
        b += same * m; whole_b += same;
    }
    if (FOG) mist_out.write(float4(c, 0), px);
    if (g.w <= 0) { light_out.write(mine, px); seen_out.write(shows, px); return; }
    a = mix(loose / whole_loose, a / max(whole, 1e-6), smoothstep(0.15, 0.4, whole));
    if (whole > 0.3) a.a = shade / whole_a;
    light_out.write(a, px);
    seen_out.write(b / max(whole_b, 1e-6), px);
}

// --- the picture ------------------------------------------------------------------------------

// Lamps the camera may see, and fog, over what is `far` away.
static void in_front(constant World &w, thread Shown &z, float3 from, float2 px, float3 d, float far, texture2d<float> mist) {
    for (uint i = 0; i < w.f.count.x; i++) {
        float2 uv; float pdf;
        float t = w.lamps[i].more.z && !w.lamps[i].more.y ? lamp_hit(w.lamps[i], from, d, uv, pdf) : -1;
        if (t > 0 && t < far) { far = t; z = {float4(0), float4(lamp_light(w, w.lamps[i], uv) * beam(w.lamps[i], d), 1), float4(0)}; }
    }
    if (!FOG) return;
    float left = exp(-fog_ahead_of(w, px, min(far, w.f.around.z)));
    bool solid = z.clean.a > 0;
    z.lit *= left; z.catcher.z *= left;
    z.clean = float4(z.clean.rgb * left + mist.sample(glide_, px / w.f.size.xy).rgb, solid ? 1 : 1 - left);
}

fragment Shown raster_behind(float4 at [[position]], constant World &w [[buffer(0)]], texture2d<float> mist [[texture(3)]]) {
    View eye = view_at(w, 0);
    float3 d = normalize(way_at(w, eye, at.xy / w.f.size.xy));
    Shown z = {float4(0), w.f.seed.w & FRAME_SKY ? float4(far_light(w, d, 0), 1) : float4(0), float4(0)};
    in_front(w, z, eye.at, at.xy, d, 1e9, mist);
    return z;
}

fragment Shown raster_thing(Corner c [[stage_in]], uint tri [[primitive_id]], float3 in_ [[barycentric_coord]],
                            constant World &w [[buffer(0)]], const device Placed *placed [[buffer(1)]],
                            texture2d<float> light [[texture(0)]], texture2d<float> seen [[texture(1)]], texture2d<float> guide [[texture(2)]], texture2d<float> mist [[texture(3)]]) {
    in_ = saturate(in_); // at an outline the pixel's middle may lie beside the triangle
    in_ /= in_.x + in_.y + in_.z;
    Placed m = placed[c.body];
    float3x3 turn = float3x3(float3(m.x), float3(m.y), float3(m.z));
    float3 a = cross(turn[1], turn[2]), b = cross(turn[2], turn[0]), e = cross(turn[0], turn[1]);
    float3x3 back = transpose(float3x3(a, b, e)) * (1 / dot(turn[0], a));
    const device MeshRef &mesh = w.meshes[w.items[w.bodies[c.body].item].refs.x];
    uint3 t = uint3(mesh.tri[tri]);
    #define AT(k) float3(mesh.v[t[k]].px, mesh.v[t[k]].py, mesh.v[t[k]].pz)
    View eye = view_at(w, 0);
    float3 from = turn * (AT(0) * in_.x + AT(1) * in_.y + AT(2) * in_.z) + float3(m.o) - eye.at;
    Hit h;
    h.type = intersection_type::triangle;
    h.distance = length(from);
    h.instance_id = c.body;
    h.primitive_id = tri;
    h.triangle_barycentric_coord = in_.yz;
    h.object_to_world_transform = float4x3(turn[0], turn[1], turn[2], float3(m.o));
    h.world_to_object_transform = float4x3(back[0], back[1], back[2], -(back * float3(m.o)));
    float3 d = from / h.distance, to = way_at(w, eye, c.at.xy / w.f.size.xy);
    float2 px = 2 / w.f.size.xy * float2(w.f.size.z, 1) * eye.tan;
    Patch patch = {to, to + eye.right * px.x, to - eye.up * px.y, 0.9};
    Surf s = surface(w, h, eye.at, d, px.y * h.distance, 0, &patch);

    float2 size = float2(light.get_width(), light.get_height()), at = c.at.xy / w.f.size.xy * size - 0.5, part = fract(at);
    float4 near_ = 0, shows = 0;
    float whole = 0;
    for (int k = 0; k < 4; k++) {
        int2 o = int2(k & 1, k >> 1);
        uint2 q = uint2(clamp(int2(floor(at)) + o, 0, int2(size) - 1));
        float2 f = select(1 - part, part, o == 1);
        float x = f.x * f.y * (alike(s.ng, from, guide.read(q), way_at(w, eye, (float2(q) + 0.5) / size)) + 1e-4);
        near_ += x * light.read(q); shows += x * seen.read(q); whole += x;
    }
    near_ /= whole; shows /= whole;

    Shown z = {float4(0), float4(s.glow, 1), float4(0)};
    if (s.catcher) { z.clean = 0; z.catcher = float4(near_.xy, 1, 0); }
    else z.lit.rgb = s.trans > 0.5 ? shows.rgb : lit_by(w, s, d, near_, shows);
    if (!all(isfinite(z.lit.rgb))) z.lit = 0;
    in_front(w, z, eye.at, c.at.xy, d, h.distance, mist);
    return z;
}
