"""Light, materials, worlds and grade for sets built round a two-metre character.

    lamps = light(st, "golden", subject=bear)          a whole picture: light, set, sky, air, grade
    light(st, "neon", bear, during=(2, 4))             only between two times, so a cut can change the world
    lamps = light(st, "candy", bear, backdrop=False)   light and grade only, for a set of your own
    lamps["key"].data.energy *= .85                    everything it made is returned by name
    lamps["front"].hide_render = True                  the out-of-focus things nearest the lens
    road(st); town = city(st); air(town, bear)         push a set back so that the character leads
    m = mat("candy", "ff5a7a")                         satin plush glass chrome candy wax clay screen emissive
    quality(st, "final")                               draft, final, hero

PLANS lists the names. Colours are sRGB hex or linear RGB triples. Lights follow the subject's
place, never its turn; the set stays where the subject starts. Sets face -Y and hold for a camera
within about 50 degrees of the front, "full" to "wide". "ink" redraws the subject's own materials.

The view transform is Filmic: AgX turned the overalls blue and the fur grey. Cool plans carry a
magenta lamp that only the overalls receive, because a cyan light has no red to make purple with.
EEVEE is the default. Cycles earns its time for glass behind glass and mirrors that show
off-screen action.
"""
from math import cos, sin, pi, radians
from random import Random
import bpy
from mathutils import Vector, Matrix
from .lens import height


def _rgb(color):
    if isinstance(color, str):
        return tuple(((v/255+.055)/1.055)**2.4 if v > 10 else v/3294.6
                     for v in bytes.fromhex(color.lstrip('#')))
    return tuple(color[:3])


def quality(st, level="final"):
    """EEVEE sample, shadow and volume budgets. Play and sheet use preview samples.

    Seconds a frame at 1080×1350 with motion blur, M3 Pro, while other Blenders ran beside it:
    candy .9 draft, 2.6 final, 6.7 hero; stadium 10 hero; underwater, the slowest plan, 1.5 draft,
    5 to 7 final, 28 to 50 hero. Keep hero for stills and for limbs that whirl.
    """
    s, st._level = st.scene, level
    samples, rays, steps, tile = {"draft": (8, 1, 32, '8'), "final": (40, 3, 64, '4'),
                                  "hero": (80, 4, 64, '4')}[level]
    st.samples = s.eevee.taa_render_samples = samples
    s.eevee.shadow_ray_count = rays
    s.eevee.volumetric_samples = steps
    s.eevee.volumetric_tile_size = tile
    s.eevee.use_raytracing = level != "draft"
    s.eevee.use_volumetric_shadows = level != "draft"
    # One step smears a fast limb along a straight line. More follow its arc, at the price of a render each.
    s.eevee.motion_blur_steps = 4 if level == "hero" else 1
    s.render.motion_blur_shutter = .42
    s.render.use_motion_blur = True


_FINISH = {
    "satin": (.32, {"Anisotropic": .6, "Sheen Weight": .28}),
    "plush": (.76, {"Sheen Weight": .85, "Sheen Roughness": .72}),
    "glass": (.045, {"Transmission Weight": 1., "IOR": 1.49}),
    "chrome": (.13, {"Metallic": 1.}),
    "candy": (.26, {"Coat Weight": .6, "Coat Roughness": .12}),
    "wax": (.37, {"Subsurface Weight": .48, "Subsurface Scale": .035}),
    "clay": (.68, {"Specular IOR Level": .27}),
    "screen": (.22, {"Coat Weight": .25}),
    "emissive": (.5, {"Specular IOR Level": 0.}),
}


def mat(finish, color="ffffff", *, strength=None, roughness=None):
    """A new editable material. Soft, object-space roughness variation survives motion."""
    rough, settings = _FINISH[finish]
    m = bpy.data.materials.new(finish)
    tree = m.node_tree
    bs = tree.nodes["Principled BSDF"].inputs
    tint = (*_rgb(color), 1.)
    m.diffuse_color = tint
    bs["Base Color"].default_value = tint
    for key, value in settings.items():
        bs[key].default_value = value
    if finish == "glass":
        m.use_raytrace_refraction = True
    if finish in ("screen", "emissive") or strength is not None:
        bs["Emission Color"].default_value = tint
        bs["Emission Strength"].default_value = (1.4 if finish == "screen" else 5.) if strength is None else strength
        if finish == "emissive":
            bs["Base Color"].default_value = (0,0,0,1)
    rough = rough if roughness is None else roughness
    bs["Roughness"].default_value = rough
    if finish not in ("screen", "emissive"):
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.location = (-740, 220)
        noise.inputs["Scale"].default_value = 20 if finish in ("plush","clay") else 5
        variation = tree.nodes.new("ShaderNodeMapRange")
        variation.location = (-470, 220)
        span = min(.07, rough*.35)
        variation.inputs["To Min"].default_value = rough-span
        variation.inputs["To Max"].default_value = rough+span
        tree.links.new(noise.outputs["Fac"], variation.inputs[0])
        tree.links.new(variation.outputs[0], bs["Roughness"])
    return m


# Shapes. All of them take the stage, a place, a material and a parent.

def _mesh(st, name, vertices, faces, material, parent=None, smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    if smooth:
        mesh.shade_smooth()
    return st.link(bpy.data.objects.new(name, mesh), parent)


def _soften(obj, width, segments=4):
    mod = obj.modifiers.new("soft edge", 'BEVEL')
    mod.width, mod.segments, mod.harden_normals = width, segments, True
    return obj


def _box(st, name, pos, size, material, bevel=0, parent=None):
    vertices = [(x*size[0]/2, y*size[1]/2, z*size[2]/2)
                for z in (-1,1) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))]
    faces = [(3,2,1,0), (4,5,6,7)] + [(i,(i+1)%4,(i+1)%4+4,i+4) for i in range(4)]
    obj = _mesh(st, name, vertices, faces, material, parent)
    obj.location = pos
    return _soften(obj, bevel) if bevel else obj


def _orb(rings=20, sides=32):
    vertices = [(sin(pi*j/rings)*cos(2*pi*i/sides), sin(pi*j/rings)*sin(2*pi*i/sides),
                 cos(pi*j/rings)) for j in range(rings+1) for i in range(sides)]
    faces = [(j+i,j+sides+i,j+sides+(i+1)%sides,j+(i+1)%sides)
             for j in range(0,rings*sides,sides) for i in range(sides)]
    return vertices, faces


def _ball(st, root, pos, size, material):
    obj = _mesh(st, "pearl", *(_orb(48, 96) if max(size) > .8 else _orb()), material, root, True)
    obj.location, obj.scale = pos, size
    return obj


def _swarm(st, name, places, material, parent, *, flat=False):
    """Hundreds of small things in one mesh: (position, size, rotation) of a ball, or of a flat chip."""
    template = ([(-1,0,-1),(1,0,-1),(1,0,1),(-1,0,1)], [(0,1,2,3)]) if flat else _orb(8, 12)
    vertices, faces = [], []
    for pos, size, turn in places:
        size = (size,)*3 if isinstance(size, (int,float)) else size
        m = Matrix.LocRotScale(Vector(pos), Matrix.Rotation(turn, 3, 'Y') @ Matrix.Rotation(turn*1.7, 3, 'X'),
                               Vector(size))
        n = len(vertices)
        vertices += [m @ Vector(v) for v in template[0]]
        faces += [tuple(n+i for i in f) for f in template[1]]
    return _mesh(st, name, vertices, faces, material, parent, not flat)


def _lathe(st, name, pos, profile, material, parent=None, sides=64):
    """Turn (radius, height) pairs round the vertical, from the bottom up."""
    vertices = [(r*cos(2*pi*i/sides), r*sin(2*pi*i/sides), z) for r,z in profile for i in range(sides)]
    faces = [(j*sides+i, j*sides+(i+1)%sides, (j+1)*sides+(i+1)%sides, (j+1)*sides+i)
             for j in range(len(profile)-1) for i in range(sides)]
    faces += [tuple(reversed(range(sides))), tuple(range(len(vertices)-sides, len(vertices)))]
    obj = _mesh(st, name, vertices, faces, material, parent)
    obj.data.shade_smooth()
    obj.data.set_sharp_from_angle(angle=radians(38))
    obj.location = pos
    return obj


def _slab(st, name, pos, outline, depth, material, parent=None, bevel=.02):
    """Extrude an outline drawn in (x, z)."""
    n = len(outline)
    vertices = [(x,y,z) for y in (-depth/2,depth/2) for x,z in outline]
    faces = [tuple(range(n)), tuple(reversed(range(n,2*n)))] + [(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)]
    obj = _mesh(st, name, vertices, faces, material, parent)
    obj.location = pos
    return _soften(obj, bevel, 3) if bevel else obj


def _tube(st, name, points, radius, material, parent=None, *, closed=False, taper=False):
    curve = bpy.data.curves.new(name, 'CURVE')
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution, curve.use_fill_caps = '3D', radius, 6, True
    line = curve.splines.new('POLY')
    line.points.add(len(points)-1)
    for i, (p, q) in enumerate(zip(line.points, points)):
        p.co = (*q, 1)
        if taper:
            p.radius = 1-.93*(i/(len(points)-1))**1.6
    line.use_cyclic_u, line.use_smooth = closed, True
    curve.materials.append(material)
    return st.link(bpy.data.objects.new(name, curve), parent)


def _drape(st, name, pos, width, drop, material, parent=None, folds=9, depth=.07, gather=1.):
    """Hanging cloth from its top centre. gather pinches it at two thirds."""
    nx, nz = folds*14, 24
    vertices = []
    for j in range(nz+1):
        v = j/nz
        pinch = 1-(1-gather)*sin(pi*min(1, v*.75 if v < .667 else .5+(v-.667)*.75))**2
        for i in range(nx+1):
            u = i/nx
            vertices.append(((u-.5)*width*pinch, depth*(.6+.4*v)*sin(2*pi*folds*u+.8*sin(5*u)), -v*drop))
    faces = [(j*(nx+1)+i, (j+1)*(nx+1)+i, (j+1)*(nx+1)+i+1, j*(nx+1)+i+1) for j in range(nz) for i in range(nx)]
    obj = _mesh(st, name, vertices, faces, material, parent, True)
    obj.location = pos
    return obj


def _ripples(size, cell, gap, rng):
    """Voronoi plates with a gap between them: light that falls through draws the web under water."""
    n = int(size/cell)
    seeds = {(i,j): Vector(((i+rng.uniform(.1,.9))*cell-size/2, (j+rng.uniform(.1,.9))*cell-size/2))
             for i in range(n) for j in range(n)}
    vertices, faces = [], []
    for (i,j), p in seeds.items():
        plate = [p+Vector(c)*cell*2 for c in ((-1,-1),(1,-1),(1,1),(-1,1))]
        for di in range(-2,3):
            for dj in range(-2,3):
                q = seeds.get((i+di,j+dj))
                if q is None or q is p:
                    continue
                # Keep the side of the bisector that is nearer to p, less half the gap.
                away = (q-p).normalized()
                edge = away.dot((p+q)/2)-gap/2
                kept = []
                for a, b in zip(plate, plate[1:]+plate[:1]):
                    da, db = away.dot(a)-edge, away.dot(b)-edge
                    if da <= 0:
                        kept.append(a)
                    if da*db < 0:
                        kept.append(a.lerp(b, da/(da-db)))
                plate = kept
        if len(plate) > 2:
            # Cutting the corners twice makes the cells round, as the bright lines swell where they meet.
            for _ in range(2):
                plate = [a.lerp(b, u) for a, b in zip(plate, plate[1:]+plate[:1]) for u in (.25,.75)]
            faces.append(tuple(range(len(vertices), len(vertices)+len(plate))))
            vertices += [(v.x,v.y,0) for v in plate]
    return vertices, faces


def _heart(size, n=48):
    return [(size*.0588*16*sin(a)**3, size*.0588*(13*cos(a)-5*cos(2*a)-2*cos(3*a)-cos(4*a)+2))
            for a in (2*pi*i/n for i in range(n))]


def _arch(radius, squash=1., n=48, z=0.):
    return [(radius*cos(pi*i/n), 0, z+squash*radius*sin(pi*i/n)) for i in range(n+1)]


def _bank(st, pos, size, material, parent, rng, puffs=7):
    """One cumulus: a flat-bottomed heap of balls, biggest in the middle."""
    places = []
    for i in range(puffs):
        u = 2*i/(puffs-1)-1
        r = size*(.24+.3*(1-u*u))*rng.uniform(.85,1.15)
        places.append(((pos[0]+u*size, pos[1]+rng.uniform(-.1,.1)*size, pos[2]+r*.55), (r,r*.7,r*.85), 0))
    return _swarm(st, "cloud", places, material, parent)


def _gradient(name, stops, low, high, *, strength=1., axis="Z"):
    """An unlit wash of colour from low to high along an object's own axis."""
    m = bpy.data.materials.new(name)
    tree = m.node_tree
    new, link = tree.nodes.new, tree.links.new
    tree.nodes.remove(tree.nodes["Principled BSDF"])
    split, place, ramp = new("ShaderNodeSeparateXYZ"), new("ShaderNodeMapRange"), new("ShaderNodeValToRGB")
    glow = new("ShaderNodeEmission")
    glow.inputs["Strength"].default_value = strength
    place.inputs["From Min"].default_value, place.inputs["From Max"].default_value = low, high
    ramp.color_ramp.interpolation = 'EASE'
    points = ramp.color_ramp.elements
    while len(points) < len(stops):
        points.new(.5)
    for i, color in enumerate(stops):
        points[i].position = i/(len(stops)-1)
        points[i].color = (*_rgb(color), 1)
    link(new("ShaderNodeTexCoord").outputs["Object"], split.inputs[0])
    link(split.outputs[axis], place.inputs[0])
    link(place.outputs[0], ramp.inputs[0])
    link(ramp.outputs[0], glow.inputs[0])
    link(glow.outputs[0], tree.nodes["Material Output"].inputs[0])
    return m


def sky(st, stops, low=0., high=7., strength=1., radius=14, around=230):
    """A drum of colour behind everything, from low to high in metres. around=360 closes it."""
    n = 96
    ring = [(radius*sin(a), radius*cos(a)) for a in (radians(around*(i/n-.5)) for i in range(n+1))]
    lid = [tuple(range(n+1, 2*n+2))]
    return _mesh(st, "sky", [(x,y,z) for z in (-4,radius*1.3) for x,y in ring],
                 [(i,i+1,i+n+2,i+n+1) for i in range(n)] + lid, _gradient("sky", stops, low, high, strength=strength))


def air(root, subject, color="bcd3f2", near=2.5, far=14, most=.8):
    """Aerial perspective: everything under root fades to color with its distance from the subject.

    Measured from him, not from the lens, so a long lens and a wide one keep the same depth.
    Give the new objects' materials once: a second call on the same set fades it twice.
    """
    obj = getattr(subject, "rig", subject)
    centre = bpy.data.objects.new("air", None)
    bpy.context.scene.collection.objects.link(centre)
    if obj.type == 'ARMATURE':
        follow = centre.constraints.new('COPY_LOCATION')
        follow.target, follow.subtarget = obj, 'root'
    else:
        centre.parent = obj
    materials = {s.material for o in root.children_recursive for s in o.material_slots if s.material}
    for m in materials:
        tree = m.node_tree
        new, link = tree.nodes.new, tree.links.new
        out = tree.nodes["Material Output"].inputs["Surface"]
        where, far_off = new("ShaderNodeTexCoord"), new("ShaderNodeVectorMath")
        where.object, far_off.operation = centre, 'LENGTH'
        fade, veil, mix = new("ShaderNodeMapRange"), new("ShaderNodeEmission"), new("ShaderNodeMixShader")
        fade.interpolation_type = 'SMOOTHSTEP'
        fade.inputs["From Min"].default_value, fade.inputs["From Max"].default_value = near, far
        fade.inputs["To Max"].default_value = most
        # Filmic shows 1.0 as light grey. Air this bright reads as the colour that was asked for.
        veil.inputs[0].default_value, veil.inputs[1].default_value = (*_rgb(color), 1), 1.4
        link(where.outputs["Object"], far_off.inputs[0])
        link(far_off.outputs["Value"], fade.inputs[0])
        link(fade.outputs[0], mix.inputs[0])
        link(out.links[0].from_socket, mix.inputs[1])
        link(veil.outputs[0], mix.inputs[2])
        link(mix.outputs[0], out)
    return centre


WARM = .55


def _grade(scene, name, saturation, glow, vignette=.0):
    tree = bpy.data.node_groups.new(name, "CompositorNodeTree")
    effect = scene.compositor_effects.new(name)
    effect.node_group = tree
    tree.interface.new_socket(name="Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    def node(kind, x, y=0, **values):
        n = tree.nodes.new(kind)
        n.location = (x, y)
        for key, v in values.items():
            n.inputs[key].default_value = v
        return n
    link = tree.links.new
    source = node("CompositorNodeRLayers", 0).outputs["Image"]
    if vignette:
        where, off = node("CompositorNodeImageCoordinates", 200, -200), node("ShaderNodeVectorMath", 380, -200)
        off.operation = 'LENGTH'
        dim, mix = node("ShaderNodeMapRange", 560, -200), node("ShaderNodeMix", 560)
        dim.interpolation_type = 'SMOOTHSTEP'
        for key, v in (("From Min",.55),("From Max",1.35),("To Min",0),("To Max",vignette)):
            dim.inputs[key].default_value = v
        mix.data_type, mix.blend_type = 'RGBA', 'MULTIPLY'
        mix.inputs[7].default_value = (.04, .02, .09, 1)
        link(source, where.inputs[0])
        link(where.outputs["Uniform"], off.inputs[0])
        link(off.outputs["Value"], dim.inputs[0])
        link(dim.outputs[0], mix.inputs[0])
        link(source, mix.inputs[6])
        source = mix.outputs[2]
    # Filmic turns bright coral into beige, long before it touches violet: push the warm hues
    # towards red and give them back their colour.
    warm = node("CompositorNodeHueCorrect", 650)
    curve = warm.mapping.curves[1]
    for p, y in zip(curve.points, (WARM, WARM, .53, .5, .5, .5, .5, .5, .5)):
        p.location.y = y
    curve.points[-1].location.y = .53
    for p, y in zip(warm.mapping.curves[0].points, (.487, .491, .499)):
        p.location.y = y
    warm.mapping.curves[0].points[-1].location.y = .487
    warm.mapping.update()
    grade = node("CompositorNodeHueSat", 760, Saturation=saturation)
    bloom = node("CompositorNodeGlare", 940, Type="Bloom", Threshold=1.6, Strength=glow, Size=.72)
    lens = node("CompositorNodeLensdist", 1140, Distortion=.002, Dispersion=.001, Fit=True)
    for n in (warm, grade, bloom, lens, node("NodeGroupOutput", 1360)):
        link(source, n.inputs[0])
        if n.outputs:
            source = n.outputs[0]
    return effect


class _Kit:
    """What a plan builds with: lamps that ride with the subject, and a set that stays put."""

    def __init__(self, st, name, subject, backdrop):
        self.st, self.backdrop, self.rng = st, backdrop, Random(name)
        self.obj = obj = getattr(subject, "rig", subject)
        self.scale = scale = height(subject)/2
        self.base = base = st.link(bpy.data.objects.new(name, None))
        self.root = st.link(bpy.data.objects.new(name+" set", None))
        self.root.scale = (scale,)*3
        self.parts = {"set": self.root}
        self.body, self.suit = [], []
        if isinstance(obj, bpy.types.Object):
            follow = base.constraints.new('COPY_LOCATION')
            follow.target = obj
            self.root.location = obj.location
            if obj.type == 'ARMATURE' and 'root' in obj.pose.bones:
                follow.subtarget = 'root'
            else:
                follow.use_offset = True
                base.location.z = -scale
                self.root.location.z -= scale
            self.body = [obj, *obj.children_recursive]
            self.suit = [o for o in self.body if o.type == 'MESH' and o.material_slots
                         and o.material_slots[0].name.split("/")[-1] in ("suit", "accent")]
        elif obj is not None:
            base.location = self.root.location = obj

    def lamp(self, label, pos, power, width, color, target=(0,0,1.1), *, spot=0, only=None, haze=0., blend=.35):
        """only=objects makes a shadowless lamp that touches nothing else."""
        data = bpy.data.lights.new(label, 'SPOT' if spot else 'AREA')
        o = self.parts[label] = self.st.link(bpy.data.objects.new(label, data), self.base)
        o.location = Vector(pos)*self.scale
        o.rotation_euler = (Vector(target)-Vector(pos)).to_track_quat('-Z','Y').to_euler()
        data.energy, data.color = power*self.scale**2, _rgb(color)
        data.volume_factor = haze
        if spot:
            data.spot_size, data.spot_blend = radians(spot), blend
            data.shadow_soft_size = width*self.scale
        else:
            data.shape, data.size = 'DISK', width*self.scale
        if only is not None:
            group = o.light_linking.receiver_collection = bpy.data.collections.new(label+" only")
            for part in only:
                group.objects.link(part)
            data.use_shadow = False
        return o

    def fill(self, power, color, pos=(.7,-3.4,1.75)):
        """Keeps the shadow side of the face readable, and puts a glint in the eyes."""
        self.lamp("fill", pos, power, 3, color, only=self.body)
        self.lamp("catch", (-.62,-2,2.1), 12, .42, "ffffff", only=self.body).data.diffuse_factor = .08

    def purple(self, power=90, color="ff6684"):
        """Red for the overalls and hearts alone, where the light of the plan has none."""
        if self.suit:
            self.lamp("purple", (-.4,-3,1.5), power, 2.4, color, (0,0,.6), only=self.suit)

    def haze(self, density, pos=(0,0,2.4), size=(12,7,5), color="ffffff"):
        m = bpy.data.materials.new("haze")
        tree = m.node_tree
        node = tree.nodes.new("ShaderNodeVolumeScatter")
        node.inputs["Color"].default_value = (*_rgb(color), 1)
        node.inputs["Density"].default_value = density/self.scale
        node.inputs["Anisotropy"].default_value = .34
        tree.nodes.remove(tree.nodes["Principled BSDF"])
        tree.links.new(node.outputs[0], tree.nodes["Material Output"].inputs["Volume"])
        self.parts["haze"] = fog = _box(self.st, "haze", Vector(pos)*self.scale, size, m, parent=self.base)
        fog.scale = (self.scale,)*3

    # The set. Same shapes as above, already on this stage and under this root.
    def box(self, pos, size, material, bevel=0, name="block"):
        return _box(self.st, name, pos, size, material, bevel, self.root)

    def ball(self, pos, size, material):
        return _ball(self.st, self.root, pos, (size,)*3 if isinstance(size, (int,float)) else size, material)

    def swarm(self, places, material, **how):
        return _swarm(self.st, "swarm", places, material, self.root, **how)

    def lathe(self, pos, profile, material):
        return _lathe(self.st, "turned", pos, profile, material, self.root)

    def slab(self, pos, outline, depth, material, bevel=.02):
        return _slab(self.st, "slab", pos, outline, depth, material, self.root, bevel)

    def tube(self, points, radius, material, **how):
        return _tube(self.st, "tube", points, radius, material, self.root, **how)

    def drape(self, pos, width, drop, material, **how):
        return _drape(self.st, "drape", pos, width, drop, material, self.root, **how)

    def bank(self, pos, size, material):
        return _bank(self.st, pos, size, material, self.root, self.rng)

    def ground(self, material, z=0., back=14):
        return self.box((0, back/2-15, z-.05), (80, back+30, .1), material, name="ground")

    def sky(self, *how, **more):
        self.parts["sky"] = drum = sky(self.st, *how, **more)
        drum.parent = self.root

    def front(self, *objects):
        """The things nearest the lens, under one parent so that a cut can hide them."""
        for o in objects:
            self.parts.setdefault("front", []).append(o)

    def rain(self, color, strength=1.3, slant=.31, near=.75, count=220):
        rng, verts = self.rng, []
        for _ in range(count):
            x, y, z = rng.uniform(-4,4), rng.uniform(near,4), rng.uniform(0,2)
            d = rng.uniform(.06,.26)
            for h in (z, z+2, z+4, z+6):
                x += 2*slant
                verts += [(x,y,h),(x+.007,y,h),(x+d*slant+.005,y,h+d),(x+d*slant,y,h+d)]
        drops = _mesh(self.st, "rain", verts, [(i,i+1,i+2,i+3) for i in range(0,len(verts),4)],
                      mat("emissive", color, strength=strength), self.root)
        # The pattern repeats every two metres: fall that far in whole frames, then jump between exposures.
        cycle = max(2, round(self.st.fps*2/7))
        for f in range(1, self.st.scene.frame_end+2, cycle):
            for step in (0, cycle-.5):
                fallen = 2*step/cycle
                drops.location = (-fallen*slant, 0, -fallen)
                drops.keyframe_insert("location", frame=f+step)
        for curve in drops.animation_data.action.layers[0].strips[0].channelbags[0].fcurves:
            for key in curve.keyframe_points:
                key.interpolation = 'LINEAR'


# Sets to walk through. Put them behind him with air().

def cyclorama(st, color="64b8ff", *, material=None):
    path = [(-30,0)] + [(3+2*sin(i*pi/40), 2-2*cos(i*pi/40)) for i in range(21)] + [(5,20)]
    sweep = _mesh(st, "sweep", [(x,y,z) for y,z in path for x in (-40,40)],
                  [(i,i+1,i+3,i+2) for i in range(0,len(path)*2-2,2)], material or mat("clay", color))
    for p in sweep.data.polygons:
        p.use_smooth = True
    return sweep


def clouds(st, seed=5, count=16):
    """Fair-weather cumulus round the horizon. Move or scale the returned parent."""
    root = st.link(bpy.data.objects.new("clouds", None))
    rng = Random(seed)
    white = mat("clay", "fff7f0", strength=.55)
    for i in range(count):
        a, far = radians(360*i/count+rng.uniform(-8,8)), rng.uniform(24,31)
        cloud = _bank(st, (0,0,0), rng.uniform(1.9,3.6), white, root, rng, puffs=rng.choice((5,7)))
        cloud.location, cloud.rotation_euler.z = (far*sin(a), far*cos(a), rng.uniform(5,12)), -a
    return root


def stage(st, color="5c36ba", radius=1.55):
    """Round rostrum, luminous piping and a recessed foot. Deck at zero."""
    root = st.link(bpy.data.objects.new("rostrum",None))
    for r, z, depth, m in ((1,-.07,.14,mat("satin",color)),(.98,-.155,.03,mat("emissive","ffe3ad")),
                           (.92,-.25,.16,mat("candy",color))):
        ring = [(r*radius*cos(i*pi/48),r*radius*sin(i*pi/48)) for i in range(96)]
        deck = _mesh(st, "deck", [(x,y,z+dz) for dz in (-depth/2,depth/2) for x,y in ring],
                     [tuple(reversed(range(96))),tuple(range(96,192))] +
                     [(i,(i+1)%96,(i+1)%96+96,i+96) for i in range(96)],m,root)
        mod = deck.modifiers.new("rolled lip", 'BEVEL')
        mod.width, mod.segments = .012, 3
    return root


def road(st, length=40, color="494078"):
    """East-west road. The lane at y=0 is free of markings."""
    root = st.link(bpy.data.objects.new("boulevard",None))
    _box(st,"road",(0,0,-.1),(length,5,.2),mat("clay",color),parent=root)
    paint, curb = mat("clay","ffe798",strength=.28), mat("clay","ffb684")
    for side in (-1,1):
        _box(st,"footpath",(0,2.5*side,.025),(length,.8,.15),curb,.04,root)
        _box(st,"edge",(0,1.88*side,.002),(length,.07,.004),paint,parent=root)
        for i in range(-int(length/3),int(length/3)+1):
            _box(st,"stripe",(i*1.5,1.38*side,.003),(.86,.11,.006),paint,.002,root)
    return root


def city(st, length=32, seed=7):
    """Toy street along X: shops at y=3.5, houses and towers behind, trees and lamps on the near kerb."""
    root = st.link(bpy.data.objects.new("city", None))
    rng = Random(seed)
    windows, glass = mat("screen","ffe7a8",strength=1.1), mat("satin","8fd6ea",roughness=.18)
    colors = [mat("clay",c,roughness=.6) for c in ("ff7d70","8b78ea","ffbb55","48c8c0","ff9fb8","f6ead6")]
    trim, leaf, bark = mat("clay","fff3e2"), mat("clay","58b87a"), mat("clay","9a6248")
    def wall(x, y, w, d, h, last):
        m = rng.choice([c for c in colors if c != last])
        _box(st,"block",(x,y,h/2),(w-.05,d,h),m,.12,root)
        _box(st,"cap",(x,y,h),(w,d+.08,.2),trim if rng.random() < .5 else rng.choice(colors),.07,root)
        return m
    last = None
    for y, step, low, high in ((9.5,2.9,5,9.5),(6.2,2.1,2.9,5.2)):
        n = int(length/step/2)
        for i in range(-n,n+1):
            h = rng.uniform(low,high)
            last = wall(step*i, y, step, step*.8, h, last)
            for z in range(2, int(h*1.6)):
                for side in (-1,1):
                    _box(st,"window",(step*(i+side*.22),y-step*.4,z*.6),(.2*step,.08,.34),
                         windows if rng.random() < .35 else glass,.03,root)
    n = int(length/2/2)
    for i in range(-n,n+1):
        x, w, h, front = 2*i, 2, rng.uniform(1.7,2.7), 2.95
        last = wall(x, 3.7, w, 1.5, h, last)
        shade = rng.choice([c for c in colors if c != last])
        _box(st,"shop window",(x-.3,front,.62),(1,.08,.78),windows,.03,root)
        _box(st,"door",(x+.58,front,.48),(.42,.08,.96),shade,.03,root)
        for j in range(6):
            stripe = _box(st,"awning",(x-.75+.3*j,front-.2,1.27),(.3,.5,.05),trim if j%2 else shade,.02,root)
            stripe.rotation_euler.x = radians(24)
        if h > 2.1:
            for side in (-1,1):
                _box(st,"window",(x+side*.45,front,1.85),(.42,.08,.36),glass,.03,root)
    for i in range(-int(length/5),int(length/5)+1):
        x = i*2.5
        if i%2:
            _lathe(st,"tree",(x,2.55,0),[(.05,0),(.045,.75)],bark,root)
            _swarm(st,"crown",[((x+a*.2,2.55+b*.12,c),r,0) for a,b,c,r in ((0,0,1.05,.38),(-1,1,.86,.27),(1,-1,.9,.28),(.3,1,1.32,.25))],leaf,root)
        else:
            _lathe(st,"lamp",(x,-2.35,0),[(.09,0),(.07,.1),(.025,.16),(.022,1.25),(.06,1.3)],colors[1],root)
            _ball(st,root,(x,-2.35,1.4),(.12,)*3,windows)
    return root


# The plans. Each one lights the subject first, then builds its own small world.

def _candy(k):
    """Sweets studio: big soft key, pink bounce, everything glossy and round."""
    k.lamp("key", (-3,-4,5), 620, 2.3, "fff3dc")
    k.lamp("rim", (2.6,2,3.2), 420, 1.6, "ffb0c8")
    k.fill(110, "ffd9ee")
    if not k.backdrop:
        return
    rng = k.rng
    k.sky(("35d3dc","5fe3e2","a5f3e6"), 0, 8, .8)
    k.ground(mat("clay", "35d3dc", roughness=.42))
    for r, c in ((2.08,"ff6a68"),(1.79,"fff1dd"),(1.5,"ffb52e"),(1.21,"ff8fb8")):
        k.tube([(x,2.3,z) for x,_,z in _arch(r, 1.12, z=.7)] , .143, mat("candy", c))
        for side in (-1,1):
            k.tube([(side*r,2.3,0),(side*r,2.3,.7)], .143, mat("candy", c))
    for x, y, h, r, c, d in ((-1.62,1.2,2.05,.42,"ff4f78","ffe9ee"),(1.72,1.5,1.62,.36,"7a4bf0","f1e6ff"),
                             (-2.35,2.9,2.9,.5,"ffb01f","fff3cf")):
        k.tube([(x,y,0),(x,y,h)], .035, mat("candy", "fffaf0"))
        disc = k.lathe((x,y+.07,h), [(.72*r,-.07),(.94*r,-.05),(r,0),(.94*r,.05),(.72*r,.07)], mat("candy", c))
        disc.rotation_euler.x = pi/2
        k.tube([(x+r*.85*(i/90)*cos(i/7.5), y-.012, h+r*.85*(i/90)*sin(i/7.5)) for i in range(91)],
               r*.07, mat("candy", d))
    drop = [(0,0),(.93,0),(1,.09),(.96,.3),(.8,.75),(.6,1.02),(.35,1.17),(.02,1.2)]
    for x, y, s, c in ((-1.2,.55,.3,"ff7f3f"),(1.3,.5,.36,"ff4f78"),(1.02,1.05,.24,"ffd02e"),
                       (-.86,1.15,.22,"9a63ff"),(1.95,.9,.3,"37b6ff")):
        k.lathe((x,y,0), [(r*s,z*s) for r,z in drop], mat("wax", c))
    k.front(k.ball((-.88,-1.75,.16), .25, mat("candy","ff3f6c")), k.ball((.95,-1.6,.12), .2, mat("candy","ffb21a")))
    for c in ("ff4f78","ffd02e","fffaf0","7a4bf0"):
        k.swarm([((rng.uniform(-2.4,2.4), rng.uniform(-1.6,2), .022), (.022,.022,.07), rng.uniform(0,3))
                 for _ in range(26)], mat("candy", c))


def _golden(k):
    """The last ten minutes of sun: behind him, low, with long shadows towards the lens."""
    k.lamp("key", (-3.4,3.2,2.5), 1500, .5, "ffb45e")
    k.lamp("shape", (-3.3,-2.6,2.7), 300, 1.6, "ffc188")
    k.lamp("rim", (2.8,2.4,2.6), 420, 1.2, "ff7d6a")
    k.fill(105, "e6c9ff")
    if not k.backdrop:
        return
    rng = k.rng
    k.sky(("ffe0a0","ffb27c","f3928c","ae78bd","6457b0"), .4, 8.4, 1.15)
    k.ball((-1.55,12.4,2.35), (1.25,.1,1.25), mat("emissive","ffd27a",strength=6))
    k.ground(mat("clay","c4a062",roughness=.8))
    for x, y, w, h, c in ((-4,11,5,2,"dc8c78"),(4.5,11.4,6,2.7,"c9777f"),(-5,8,4.4,1.45,"ac6377"),(4.4,7.6,4,1.7,"9b5871"),
                          (-3.8,5.2,2.7,.75,"7d4a68"),(3.9,4.9,2.8,.9,"704462")):
        k.ball((x,y,-.05), (w,1.4,h), mat("clay", c))
    leaf = mat("clay","5a3560")
    for x, y, h in ((-2.25,4.1,1.6),(-1.75,4.5,1.15),(2.35,4,1.75),(2.9,4.3,1.2),(3.5,6.6,2.6),(-3.6,6.8,2.7)):
        k.lathe((x,y,.2), [(.03*h,0),(.03*h,.2*h),(.21*h,.21*h),(.15*h,.5*h),(.2*h,.5*h),(.09*h,.8*h),(.13*h,.8*h),(0.004,1.2*h)], leaf)
    for x, y, z, s in ((1.7,12,4.7,1.5),(-2.8,12.5,5.6,1.3),(3.6,12.6,3.4,1)):
        k.bank((x,y,z), s, mat("emissive","ffb08a",strength=1.25))
    blades = []
    for _ in range(420):
        x, y = rng.uniform(-3.2,3.2), rng.uniform(-2.3,3.4)
        if abs(x) > .72+.1*y:
            blades.append(((x,y,.05), (.009,.009,rng.uniform(.06,.17)), rng.uniform(-.3,.3)))
    k.swarm(blades, mat("clay","ffc46b",roughness=.6))
    k.swarm([((rng.uniform(-2,2),rng.uniform(-1.5,3),rng.uniform(.2,3)), rng.uniform(.005,.011), 0) for _ in range(60)],
            mat("emissive","ffdf9c",strength=5))


def _spot(k):
    """One lamp in the flies. A lit side, a dark side, a hard pool on the boards."""
    k.lamp("key", (-2.1,-3.1,4.9), 6500, .1, "fff0d2", (0,0,.85), spot=27, haze=0, blend=.14)
    k.lamp("cone", (-.5,1.1,5.6), 3000, .05, "ffeccb", (0,.35,0), spot=26, haze=7, blend=.2)
    k.lamp("rim", (2.2,2.2,2.6), 330, .8, "7d8cff", only=k.body)
    k.fill(13, "b9b4ff")
    if not k.backdrop:
        return
    rng = k.rng
    k.haze(.03, (0,.8,2.7), (9,6,5.6))
    k.ground(mat("satin","5a3040",roughness=.42))
    seam = mat("clay","1c0d16")
    for i in range(-14,15):
        k.box((i*.32,0,.001), (.012,12,.003), seam)
    curtain = k.drape((0,2.7,5.4), 11, 5.45, mat("plush","c21a48"), folds=22, depth=.13)
    k.lamp("curtain", (0,.3,1.5), 60, 2.5, "ff4a66", (0,2.7,1.4), only=[curtain])
    for i in range(-3,4):
        k.lathe((i*.42,-1.28,0), [(.1,0),(.1,.03),(.075,.05),(.02,.06)], mat("chrome","ffbf62"))
        k.ball((i*.42,-1.28,.085), .036, mat("emissive","ffb45a",strength=2.6))
    k.swarm([((rng.gauss(-.5,.55),rng.uniform(-1,1.2),rng.uniform(.2,3.6)), rng.uniform(.003,.008), 0) for _ in range(90)],
            mat("emissive","fff0d2",strength=1.6))


def _stadium(k):
    """Main stage: he stands in crossing beams, with a sea of phones behind."""
    k.lamp("key", (-2.6,-3.4,4.2), 520, 1.1, "fff4ea")
    k.lamp("rim left", (-2.6,2.3,3), 800, .9, "31d9ff")
    k.lamp("rim right", (2.6,2.3,3), 800, .9, "ff4fc0")
    k.fill(55, "c9d2ff")
    k.purple(50)
    for i, (x, tx, c) in enumerate(((-2.7,-.2,"39e2ff"),(-1.75,-1.5,"8d7bff"),(-.7,.9,"ff5cc8"),(.7,-.9,"39e2ff"),
                                    (1.75,1.5,"ff5cc8"),(2.7,.2,"8d7bff"))):
        k.lamp(f"beam {i}", (x,3.6,3.3), 2600, .05, c, (tx,1.4,0), spot=9, haze=14, blend=.6)
    if not k.backdrop:
        return
    rng = k.rng
    k.haze(.06, (0,4.4,2.2), (14,6,6))
    k.sky(("2b1d78","1a1250","0a0828"), 0, 7, .8)
    k.ground(mat("candy","1b1a52",roughness=.2), z=-.33)
    stage(k.st, "4a35c9", 1.5).parent = k.root
    steel = mat("chrome","8f96c8")
    for z in (3.45,3.8):
        k.tube([(-5,3.75,z),(5,3.75,z)], .035, steel)
    for i in range(-10,10):
        k.tube([(i*.5,3.75,3.45),(i*.5+.25,3.75,3.8),(i*.5+.5,3.75,3.45)], .018, steel)
    for x in (-2.7,-1.75,-.7,.7,1.75,2.7):
        k.ball((x,3.55,3.36), (.1,.1,.08), mat("emissive","eefcff",strength=14))
    for side in (-1,1):
        for i in range(5):
            for j in range(3):
                k.ball((side*(1.5+i*.2),4.6,2.2+j*.2), .06, mat("emissive","fff2d8",strength=11))
    fans, phones = [], []
    for row in range(9):
        for i in range(-13,14):
            x, y, z = (i+.5*(row%2))*.42+rng.uniform(-.07,.07), 3.4+row*.62, -.1+row*.13+rng.uniform(-.05,.05)
            fans.append(((x,y,z), (.17,.15,.19), 0))
            fans += [((x+s*.13,y,z+.16), .06, 0) for s in (-1,1)]
            if rng.random() < .22:
                phones.append(((x+.15,y-.1,z+.36), rng.uniform(.018,.035), 0))
    k.swarm(fans, mat("clay","4a3cc0"))
    k.swarm(phones, mat("emissive","e6f4ff",strength=9))


def _neon(k):
    """A wet street after midnight. Pink from one side, cyan from the other, white in the middle."""
    k.lamp("key", (-2.7,-1.6,2.5), 520, 1.3, "ff4fa3")
    k.lamp("rim", (2.5,.5,2.6), 620, 1.2, "2fe3ff")
    k.lamp("front", (.3,-4,3), 200, 1.6, "ffe9f4")
    k.fill(40, "d8c6ff")
    k.purple(120)
    if not k.backdrop:
        return
    rng = k.rng
    k.sky(("5a1f8f","2a1160","0c0726"), 0, 6, .7)
    k.ground(mat("candy","1d1338",roughness=.1))
    k.haze(.022, (0,5,2), (12,8,6), "c9b0ff")
    walls = [mat("clay",c) for c in ("2b1a57","331c5e","22184e")]
    glow = [mat("emissive",c,strength=2.2) for c in ("ffb04f","ff6fae","57d8ff")]
    for side in (-1,1):
        for i, (y, w, h) in enumerate(((2.5,1.3,3.6),(4.3,1.6,5.2),(6.4,1.5,4.2),(8.6,1.9,6.5))):
            x = side*(2.45-.12*i)
            k.box((x+side*.4,y,h/2), (1.6,w,h), walls[i%3], .04)
            for z in range(1,int(h/.62)):
                for j in (-1,1):
                    if rng.random() < .55:
                        k.box((x-side*.41,y+j*w*.24,z*.62), (.03,w*.27,.3), rng.choice(glow), .01)
    k.box((0,11,2), (2.4,.4,7), walls[0])
    pink, cyan, gold = (mat("emissive",c,strength=s) for c,s in (("ff2f8a",7),("20dcff",6),("ffb52e",6)))
    k.tube([(-1.42+x,2.15,2.35+z) for x,z in _heart(.62)], .026, pink, closed=True)
    k.tube([(-1.42+x,2.17,2.39+z) for x,z in _heart(.42)], .018, gold, closed=True)
    k.tube([(1.25,2.2,2.95),(1.72,2.2,2.95),(1.72,2.2,1.35),(1.25,2.2,1.35)], .025, cyan, closed=True)
    for j, z in enumerate((2.68,2.36,2.04,1.7)):
        k.tube([(1.485+.13*cos(a),2.2,z+.1*sin(a)) for a in (2*pi*i/24 for i in range(20 if j%2 else 24))], .017, (pink,gold)[j%2],
               closed=not j%2)
    k.tube([(-1.95,3.4,.95),(-1.05,3.4,.95),(-1.25,3.4,1.12)], .024, cyan)
    k.tube([(-1.05,3.4,.95),(-1.25,3.4,.78)], .024, cyan)
    for r, c in ((.5,gold),(.38,pink)):
        k.tube([(.95+r*cos(a),6.2,3.55+r*sin(a)) for a in (2*pi*i/48 for i in range(48))], .035, c, closed=True)
    k.swarm([((rng.uniform(-3,3),rng.uniform(6,10.5),rng.uniform(.3,1.6)), rng.uniform(.03,.07), 0) for _ in range(36)],
            mat("emissive","ff9a5c",strength=5))
    k.rain("c7b2ff", .8)


def _window(k):
    """Seven in the morning. Sun through the panes on one side, a sage room on the other."""
    k.lamp("key", (-3.4,-1.5,3.1), 760, 1.7, "ffd9a6")
    k.lamp("rim", (-1.9,2.5,2.9), 520, .8, "fff0d4")
    k.lamp("edge", (2.7,1.7,2.4), 160, 1, "bfe3ff")
    k.fill(42, "cfe0ff")
    if not k.backdrop:
        return
    wall, white = mat("clay","6f9c92",roughness=.8), mat("satin","fff8ea")
    k.ground(mat("satin","8f5a34",roughness=.4))
    seam = mat("clay","55301c")
    for i in range(-10,11):
        k.box((i*.4,0,.001), (.012,7,.003), seam)
    y, left, right, low, high = 3.2, -2.45, -.35, .95, 3.25
    k.box(((left-6)/2,y,2.5), (left+6,.16,5), wall)
    k.box(((right+6)/2,y,2.5), (6-right,.16,5), wall)
    k.box(((left+right)/2,y,low/2), (right-left,.16,low), wall)
    k.box(((left+right)/2,y,(high+5)/2), (right-left,.16,5-high), wall)
    k.box((0,y-.1,.09), (12,.06,.18), white, .015)
    k.sky(("ffe6b0","fff4d8","a9dcff"), .8, 6, 3)
    k.ball((-2.7,7.5,0), (2.4,.6,1.75), mat("emissive","b7d99a",strength=1.1))
    k.ball((.2,8.2,0), (2.4,.6,1.45), mat("emissive","9ccf9f",strength=1.1))
    for i in range(3):
        k.box((left+(right-left)*i/2,y,(low+high)/2), (.07,.13,high-low+.07), white, .012)
    for i in range(3):
        k.box(((left+right)/2,y,low+(high-low)*i/2), (right-left+.07,.13,.07), white, .012)
    k.box(((left+right)/2,y-.2,low-.06), (right-left+.36,.42,.07), white, .02)
    linen = mat("plush","fff0dc",strength=.22)
    for x, w in ((left-.12,.75),(right+.16,.75)):
        k.drape((x,y-.27,3.5), w, 3.3, linen, folds=6, gather=.55)
    k.tube([(left-.75,y-.27,3.53),(right+.75,y-.27,3.53)], .028, mat("chrome","e0a458"))
    # Sun on the floor and the far wall. It never touches him, he has his own key.
    for i in range(2):
        for j in range(2):
            patch = [(0,0),(.62,0),(.62,.62),(0,.62)]
            k.slab((.62+i*.7,y-.092,1.45+j*.7), [(a+.22*b,b) for a,b in patch], .004, mat("clay","b9cf9f",strength=.5), 0)
    wood = mat("satin","c98a52")
    k.box((1.68,y-.3,1.2), (1.5,.36,.06), wood, .015)
    for x, w, h, c in ((1.12,.09,.36,"ff7a59"),(1.22,.08,.42,"5b46c9"),(1.31,.1,.33,"ffc04d"),(1.42,.07,.4,"e8e0d0")):
        k.box((x,y-.3,1.23+h/2), (w,.26,h), mat("clay",c), .01)
    k.lathe((1.95,y-.3,1.23), [(.09,0),(.13,.02),(.15,.2),(.13,.22),(.11,.2)], mat("clay","f3e6d6"))
    leaf = mat("satin","3f8f5c")
    def plant(x, yy, z, s, n):
        out = []
        for i in range(n):
            a, lean = i*2.4, .35+.5*(i%3)/2
            out.append(k.tube([(x+s*u*lean*cos(a), yy+s*u*lean*sin(a), z+s*(u-.45*lean*u*u)) for u in (j/10 for j in range(11))],
                              .055*s, leaf, taper=True))
        return out
    plant(1.95, y-.3, 1.42, .5, 11)
    k.lathe((1.75,1.75,0), [(.2,0),(.27,.03),(.33,.5),(.3,.53),(.27,.5)], mat("clay","ff8d6b"))
    plant(1.75, 1.75, .5, 1.35, 15)
    k.lathe((0,.05,.002), [(1.2,0),(1.23,.012),(1.2,.026)], mat("clay","b56a5a"))
    k.lathe((0,.05,.004), [(1.02,0),(1.02,.028)], mat("clay","dcab78"))
    k.front(*plant(-.98, -1.9, -.05, .85, 11))
    rng = k.rng
    k.swarm([((rng.uniform(-1.8,1.4),rng.uniform(-1,2.4),rng.uniform(.4,2.8)), rng.uniform(.003,.007), 0) for _ in range(50)],
            mat("emissive","fff1cf",strength=2.5))


def _underwater(k):
    """Sun from the surface, broken by the waves, over a reef."""
    k.lamp("key", (-1.2,-1.8,5.4), 800, .6, "d6fff4", spot=60)
    k.lamp("rim", (2.4,2,3.4), 620, 1.2, "3fe6ff")
    k.lamp("bounce", (-2.6,-1,.5), 90, 2, "4fd8c8")
    k.fill(38, "c4f2ff")
    k.purple(85)
    for i, (x, tx) in enumerate(((-2.1,-1.3),(-1.1,-.75),(.2,.5),(1.2,1.5),(2.2,2.6))):
        k.lamp(f"beam {i}", (x,3,5.4), 1000, .05, "a8fff0", (tx,2.2,0), spot=8, haze=12, blend=.8)
    # A drifting sheet of plates under a small far lamp: moving ripples on him and on the sand.
    # It hangs above every other lamp, or it would cut up their light too.
    k.lamp("ripples", (-1.9,-4.6,12), 9000, .055, "d8fff2", (0,0,.6), spot=28)
    sheet = _mesh(k.st, "ripple", *_ripples(8, .19, .042, k.rng), mat("clay", "000000"), k.base)
    sheet.scale, sheet.visible_camera = (k.scale,)*3, False
    seconds = k.st.scene.frame_end/k.st.fps
    for f, far in ((1,0), (k.st.scene.frame_end+1,seconds*.11)):
        sheet.location = Vector((far-.8, -far*.6-2.2, 7.2))*k.scale
        sheet.rotation_euler.z = far*.12
        sheet.keyframe_insert("location", frame=f)
        sheet.keyframe_insert("rotation_euler", frame=f)
    k.parts["ripple"] = sheet
    if not k.backdrop:
        return
    rng = k.rng
    k.haze(.07, (0,4.2,3), (14,5.5,7), "7ff0ff")
    k.sky(("0a5f9a","0a86b8","2cc4d4","b5fff0"), -.5, 7.5, .8)
    k.ground(mat("clay","6fc7b8",roughness=.85))
    for x, y, r, h in ((-3.2,5,1.5,1.5),(3.4,5.4,1.8,2.1),(-2.2,3,.8,.55),(2.3,2.9,.9,.7)):
        k.ball((x,y,0), (r,r*.7,h), mat("clay","2d7f9d",roughness=.9))
    def coral(x, y, s, color, n=7):
        m = mat("wax", color)
        for i in range(n):
            a = -1.05+2.1*i/(n-1)
            h = s*(1-.3*abs(a))
            k.tube([(x+h*u*sin(a)*(1.1-.35*u), y+.12*s*sin(i*2.1)*u, h*u) for u in (j/8 for j in range(9))], .075*s, m)
            k.ball((x+h*sin(a)*.75, y+.12*s*sin(i*2.1), h), .1*s, m)
    coral(-1.45,1.25,.85,"ff6f7d")
    coral(1.62,1.5,1.05,"ff9a4a")
    coral(1.12,.6,.42,"ff5fa8",5)
    coral(-1.95,2.3,1.3,"a26bff")
    for x, y, h in ((-1.08,1.9,2.2),(-2.5,1.7,2.9),(1.35,2.5,2.7),(2.25,2,3.2),(2.55,2.3,2.4),(-1.6,2.7,3.1)):
        k.tube([(x+.13*h*u*sin(4.6*u+x*3), y, h*u) for u in (j/24 for j in range(25))], .07, mat("wax","3fd08a"), taper=True)
    def fish(x, y, z, s, color, way=1):
        body = mat("candy", color)
        k.ball((x,y,z), (.17*s,.07*s,.115*s), body)
        k.slab((x-way*.2*s,y,z), [(way*.06*s,0),(-way*.09*s,.1*s),(-way*.055*s,0),(-way*.09*s,-.1*s)], .02*s, body, .004)
        k.ball((x+way*.09*s,y-.058*s,z+.025*s), .021*s, mat("candy","0c0a18"))
    fish(-1.42,1.1,2.25,1.15,"ffb52e")
    fish(-1.05,1.7,2.62,.85,"ff7a4a")
    fish(1.35,1.3,2.5,1.25,"ff5f8f",-1)
    fish(1.75,2.1,2.05,.9,"ffd24a",-1)
    for i in range(9):
        fish(-.5+.28*i+.1*sin(i*3), 6.5, 3.6+.22*sin(i*1.9), .8, "2f8fb8")
    pearl = mat("candy","bff8ff",strength=.25)
    pearl.surface_render_method = 'BLENDED'
    pearl.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = .22
    k.swarm([((c+.09*sin(i*2.3),y,.4+i*.27+.1*sin(i)), rng.uniform(.018,.062), 0) for c,y in ((-.98,.3),(1.08,.1),(1.9,1.2))
             for i in range(12)], pearl)
    k.front(k.ball((.98,-2.2,.1), .09, pearl))


def _storm(k):
    """Hard cold light on one side, one warm lamp on the other, and the sky coming down."""
    # Dimmer in the gloss than on the fur, or it greys the eye it faces.
    k.lamp("key", (3.1,-1.5,3.3), 900, .6, "cfe0ff").data.specular_factor = .25
    k.lamp("rim", (-2.3,1.7,2.1), 720, .5, "ff9440")
    k.lamp("sky rim", (1.5,3,3.8), 520, 1, "9db8ff")
    k.fill(16, "8fa0e8")
    k.purple(34)
    if not k.backdrop:
        return
    rng = k.rng
    k.sky(("6d7fb0","3a4478","1c1f47","0d0e26"), .3, 6.5, .75)
    k.ground(mat("candy","39406a",roughness=.17))
    k.haze(.03, (0,5,2.4), (14,7,6.4), "a9b8ff")
    dark, lit = mat("plush","39427a",strength=.05), mat("plush","7b8cd0",strength=.16)
    for x, y, z, s, m in ((-2.6,8.5,4.1,2.1,dark),(2.9,8.2,4.5,2.2,dark),(.3,9.5,5.1,2.4,dark),(-1.1,10,3.9,1.4,lit),(2.2,10.5,3.5,1.5,lit)):
        k.bank((x,y,z), s, m)
    bolt = [(x+.95,9.2,z) for x,z in ((1.75,5.2),(1.5,4.62),(1.62,4.45),(1.3,3.7),(1.55,3.5),(1.36,2.95),(1.5,2.8),(1.18,1.9),(1.3,1.8),(1.1,.9))]
    white = mat("emissive","e8efff",strength=16)
    k.tube(bolt, .045, white, taper=True)
    k.tube([bolt[3],(1.95,9.2,3.25),(2.05,9.2,3.1),(1.62,9.2,2.5)], .022, white, taper=True)
    for x, y, w, h in ((-4.2,9.5,3.2,1.9),(4.6,9.8,3.6,2.3),(-1.2,11,3.4,1.2)):
        k.ball((x,y,-.1), (w,1.2,h), mat("clay","262c56"))
    iron = mat("satin","1d1c33")
    x, y = -1.32, 1.35
    k.lathe((x,y,0), [(.15,0),(.13,.08),(.05,.14),(.035,.3),(.032,2.2),(.09,2.24),(.12,2.28)], iron)
    k.lathe((x,y,2.28), [(.09,0),(.15,.34)], mat("emissive","ffa648",strength=7))
    k.lathe((x,y,2.62), [(.21,0),(.2,.03),(.06,.17),(.02,.24)], iron)
    # Trees bent by the wind.
    bark = mat("clay","232548")
    for x, y, s in ((2.35,3.6,1.5),(3.1,4.6,2),(-2.7,4.4,1.8)):
        k.tube([(x-.32*s*u*u,y,s*1.5*u) for u in (i/12 for i in range(13))], .06*s, bark, taper=True)
        for i in range(7):
            u = .45+.08*i
            px, pz = x-.32*s*u*u, s*1.5*u
            k.tube([(px-.5*s*v*(1.15-u*.6), y, pz+.2*s*sin(2.6*v)*(1.1-u)) for v in (j/8 for j in range(9))], .034*s, bark, taper=True)
    k.rain("a9c4ff", 1.1, slant=.42, near=-1.4, count=260)
    ring = mat("clay","8fa8e8",strength=.35)
    for _ in range(26):
        x, y, r = rng.uniform(-2.4,2.4), rng.uniform(-1.5,2.6), rng.uniform(.035,.1)
        k.tube([(x+r*cos(a),y+r*sin(a),.002) for a in (2*pi*i/24 for i in range(24))], .003, ring, closed=True)


def _pop(k):
    """A silkscreen poster: two flat colours, one hard shadow, dots."""
    k.lamp("key", (-2.7,-4.6,4.4), 1050, .06, "fff6ea")
    k.fill(150, "ffeef2")
    if not k.backdrop:
        return
    red, yellow, white = (mat("clay",c,strength=s,roughness=.9) for c,s in (("ff3f4e",.42),("ffcf1a",.5),("fff6e6",.55)))
    y = 1.5
    k.ground(red)
    k.box((0,y+.15,4), (60,.1,8.2), red, name="wall")
    k.slab((0,y+.07,0), [(-1.7,0),(9,0),(9,8),(2.6,8)], .05, yellow, 0)
    disc = k.lathe((.05,y,1.32), [(1.13,-.02),(1.13,.02)], white)
    disc.rotation_euler.x = pi/2
    dots = []
    for i in range(16):
        for j in range(18):
            x, z = 1.02+i*.13+.065*(j%2), .1+j*.115
            r = .062*(1-.055*j)-.02*max(0,1.25-x)
            if r > .008:
                dots.append((x,z,r))
    verts, faces = [], []
    for x, z, r in dots:
        n = len(verts)
        verts += [(x+r*cos(2*pi*a/20), y+.035, z+r*sin(2*pi*a/20)) for a in range(20)]
        faces.append(tuple(range(n,n+20)))
    _mesh(k.st, "dots", verts, faces, red, k.root)
    for a, r0, r1 in ((2.25,1.28,1.62),(2.0,1.28,1.5),(2.5,1.28,1.5)):
        k.tube([(.05+r*cos(a),y-.02,1.32+r*sin(a)) for r in (r0,r1)], .035, white)


INK = "1b1030"


def _toon(material, shade="b7a6ea", threshold=.32):
    """Swap a painted surface for two flat fills. Returns the socket that fades it in."""
    tree = material.node_tree
    new, link = tree.nodes.new, tree.links.new
    principled = tree.nodes["Principled BSDF"].inputs["Base Color"]
    out = tree.nodes["Material Output"].inputs["Surface"]
    lit, read, step = new("ShaderNodeBsdfDiffuse"), new("ShaderNodeShaderToRGB"), new("ShaderNodeMath")
    lit.inputs[0].default_value = (1,1,1,1)
    step.operation, step.inputs[1].default_value = 'GREATER_THAN', threshold
    fill, flat, mix = new("ShaderNodeMix"), new("ShaderNodeEmission"), new("ShaderNodeMixShader")
    dark = new("ShaderNodeMix")
    dark.data_type = fill.data_type = 'RGBA'
    dark.blend_type, dark.inputs[0].default_value = 'MULTIPLY', 1
    dark.inputs[7].default_value = (*_rgb(shade), 1)
    # Filmic needs 2.2 to show paper white, which would bleach a strong colour.
    r, g, b = principled.default_value[:3]
    flat.inputs[1].default_value = 2.2 if principled.links else 2.2-.75*(1-min(r,g,b)/max(r,g,b,.01))
    for target in (dark.inputs[6], fill.inputs[7]):
        if principled.links:
            link(principled.links[0].from_socket, target)
        else:
            target.default_value = principled.default_value
    link(lit.outputs[0], read.inputs[0])
    link(read.outputs[0], step.inputs[0])
    link(step.outputs[0], fill.inputs[0])
    link(dark.outputs[2], fill.inputs[6])
    link(fill.outputs[2], flat.inputs[0])
    link(out.links[0].from_socket, mix.inputs[1])
    link(flat.outputs[0], mix.inputs[2])
    link(mix.outputs[0], out)
    mix.inputs[0].default_value = 1
    return mix.inputs[0]


def _outline(objects, width):
    """An even ink line: the same mesh a little larger, inside out, seen only from behind."""
    line = mat("emissive", INK, strength=1)
    line.use_backface_culling = line.use_backface_culling_shadow = True
    shells = []
    for o in objects:
        # A material slot of its own; the offset below lands every face on it.
        o.data.materials.append(line)
        shell = o.modifiers.new("ink", 'SOLIDIFY')
        shell.thickness, shell.offset, shell.use_flip_normals = width, 1, True
        shell.use_rim, shell.material_offset = False, len(o.data.materials)
        # In the crook of a bent sleeve the folds lie closer than the line is wide: thin it there or it breaks through.
        fold = [o.vertex_groups[g].index for side in "LR" for g in ("upper_arm."+side,"forearm."+side) if g in o.vertex_groups]
        if fold:
            thin = o.vertex_groups.new(name="ink")
            for v in o.data.vertices:
                weight = {g.group: g.weight for g in v.groups}
                thin.add([v.index], 1-.8*min(1, 4*weight.get(fold[0],0)*weight.get(fold[1],0)), "REPLACE")
            shell.vertex_group = thin.name
        shells.append(shell)
    return shells


def _ink(k):
    """Drawn, not lit: flat fills, one step of shadow, one even line."""
    k.lamp("key", (-3,-4,4.6), 1500, .02, "ffffff")
    drawn, seen = [], set()
    skins = [o for o in k.body if o.type == 'MESH' and not o.hide_render]
    for o in skins:
        for s in o.material_slots:
            if s.material and s.material.name not in seen:
                seen.add(s.material.name)
                small = s.material.name.split("/")[-1] in ("eye","light","nose","mouth","line","tongue","brow","accent","button")
                drawn.append(_toon(s.material, threshold=-1 if small else .2))
    bold = [o for o in skins if o.name.split("/")[-1].split(".")[0] not in
            ("Mouth","Tongue","Smile","Pin light","Lid","Eye","Brow","Nose","Button","Ear heart","Paw pads","Heart pocket")]
    k.parts["toon"], k.parts["lines"] = drawn, _outline(bold, .017*k.scale)
    if not k.backdrop:
        return
    def flat(color, threshold=.2):
        m = mat("clay", color)
        _toon(m, "e2b39a", threshold)
        return m
    before = set(k.st.scene.objects)
    k.sky(("ffeccb","ffeccb"), strength=2.2)
    k.ball((.55,9,3.1), (1.9,.05,1.9), flat("ff8a5c", -1))
    for x, y, w, h, c in ((-3.4,7,3.2,1.9,"7fc9b8"),(3.6,7.4,3.4,2.3,"5fb0b5"),(.4,8,4,1.1,"9ad6c0")):
        k.ball((x,y,-.1), (w,.6,h), flat(c))
    for x, y, z, s in ((-2.3,6,3.6,.85),(2.6,6.4,4.35,.7)):
        k.bank((x,y,z), s, flat("fffaf0"))
    for x, y, h in ((-1.75,3.2,1.5),(1.95,3.4,1.75),(2.6,4.3,1.35)):
        k.lathe((x,y,0), [(.06,0),(.06,.35*h)], flat("a0603f"))
        k.ball((x,y,.68*h), (.36*h,.3*h,.42*h), flat("3f9d7a"))
    k.front(k.ball((-1,-1.9,-.05), (.3,.2,.22), flat("3f9d7a")), k.ball((1.02,-1.7,-.08), (.36,.2,.24), flat("3f9d7a")))
    drawn_set = [o for o in set(k.st.scene.objects)-before if o.type == 'MESH' and o.name != "sky"]
    for o in sorted(drawn_set, key=lambda o: o.name):
        # A cloud is a mesh of its own at the origin; everything else stands where it is.
        _outline([o], .014+.0035*max(0, (o.data.vertices[0].co+o.location).y))
    k.ground(flat("ffd584"))


def _white(k):
    """Product white. The page is a tint, his fur is the only true white on it."""
    k.lamp("key", (-3,-3.6,4.6), 1300, 1.5, "fffaf2")
    k.lamp("rim", (2.6,2.4,3.2), 260, 1.3, "ffffff")
    k.fill(38, "cfd0ff")
    if not k.backdrop:
        return
    page = mat("clay","e4e1f6",roughness=.75,strength=.75)
    sweep = cyclorama(k.st, material=page)
    sweep.parent, sweep.location.z = k.root, -.14
    k.lathe((0,0,-.14), [(1.02,0),(1.05,.03),(1.05,.11),(1.02,.14)], mat("satin","f4f1ff",roughness=.3))
    disc = k.lathe((0,3.2,1.55), [(1.62,-.03),(1.65,0),(1.62,.03)], mat("clay","b1a8ee",strength=.7))
    disc.rotation_euler.x = pi/2


def _black(k):
    """Product black. Two strip lights draw him, a ring of light stands behind."""
    k.lamp("key", (-2.4,-3.6,3.6), 420, 1.4, "fff3ea")
    k.lamp("rim left", (-2.4,1.7,1.9), 760, .7, "f3ecff")
    k.lamp("rim right", (2.4,1.7,1.9), 760, .7, "d9ccff")
    k.fill(26, "c8bcff")
    if not k.backdrop:
        return
    k.ground(mat("candy","0b0a14",roughness=.12))
    k.sky(("1d1740","0c0a1e","050409"), 0, 5, .8)
    k.tube([(1.5*cos(a),2.4,1.45+1.5*sin(a)) for a in (2*pi*i/96 for i in range(96))], .028, mat("emissive","a98bff",strength=8), closed=True)
    k.lamp("halo", (0,2,1.4), 130, 1.6, "8f6bff", (0,6,1.4))


# Ambient colour and strength, saturation, bloom, vignette, exposure.
_PLANS = {
    "candy": (_candy, "bfeaff", .5, 1.04, .06, .15, 0.),
    "golden": (_golden, "b48fd0", .42, 1.05, .2, .35, 0.),
    "spot": (_spot, "1b1838", .22, 1.02, .14, .55, 0.),
    "stadium": (_stadium, "2c2a78", .4, 1.04, .22, .5, 0.),
    "neon": (_neon, "3a1f70", .4, 1.04, .26, .5, 0.),
    "window": (_window, "c9d8d8", .4, 1.02, .1, .3, 0.),
    "underwater": (_underwater, "1489b0", .36, 1.04, .18, .4, 0.),
    "storm": (_storm, "3a4680", .34, 1.02, .2, .55, 0.),
    "pop": (_pop, "fff0ea", .5, 1.08, .0, .0, 0.),
    "ink": (_ink, "ffffff", .08, 1., .0, .0, 0.),
    "white": (_white, "f0eeff", .4, 1.02, .03, .12, 0.),
    "black": (_black, "14102a", .3, 1.03, .16, .4, 0.),
}
PLANS = tuple(_PLANS)


def light(st, name="candy", subject=None, *, backdrop=True, during=None):
    """Build a plan. Returns its lamps, "set", "sky", "front", "haze", "grade" by name."""
    s = st.scene
    before = set(s.objects)
    plan, ambient, strength, saturation, bloom, vignette, exposure = _PLANS[name]
    k = _Kit(st, name, subject, backdrop)
    plan(k)
    k.parts["grade"] = grade = _grade(s, name, saturation, bloom, vignette)
    view = s.view_settings
    view.view_transform, view.look = "Filmic", "Medium High Contrast"
    view.exposure = exposure
    s.eevee.use_raytracing = getattr(st, "_level", "final") != "draft"
    bg = s.world.node_tree.nodes["Background"].inputs
    bg["Color"].default_value, bg["Strength"].default_value = (*_rgb(ambient), 1), strength
    if during:
        start, end = (round(st.frame(t)) for t in during)
        # Both ends hold the same value, so nothing slides inside the span.
        for f in (start, end-1):
            for block, path in ((bg["Color"],"default_value"),(bg["Strength"],"default_value"),(view,"exposure")):
                block.keyframe_insert(path, frame=f)
        switches = [(o, "hide_render", True) for o in set(s.objects)-before]
        switches += [(grade, "enable_for_render", False)]
        switches += [(line, "show_render", False) for line in k.parts.get("lines", ())]
        switches += [(socket, "default_value", 0.) for socket in k.parts.get("toon", ())]
        for block, path, off in switches:
            on = type(off)(not off)
            for f, value in ((start-1,off),(start,on),(end-1,on),(end,off)):
                setattr(block, path, value)
                block.keyframe_insert(path, frame=f)
    return k.parts
