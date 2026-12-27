"""Lighting for two-metre sets. Colours are sRGB hex or linear RGB triples.

    lamps = light(st, "golden", subject=bear, backdrop=False)
    lamps["key"].data.energy *= .85
    road(st)
    city(st)
    quality(st, "final")

Light follows position, never the actor's turn. Use backdrop=False for a custom
set. EEVEE is the default. Cycles earns its time for glass behind glass, mirrors
reflecting off-screen action and interiors lit by bounce. Use a denoised pass.
"""
from math import cos, sin, pi, radians
from random import Random
import bpy
from mathutils import Vector
from .lens import height


def _rgb(color):
    if isinstance(color, str):
        return tuple(((v/255+.055)/1.055)**2.4 if v > 10 else v/3294.6
                     for v in bytes.fromhex(color.lstrip('#')))
    return tuple(color[:3])


def quality(st, level="final"):
    """EEVEE sample, shadow and volume budgets. Play and sheet use preview samples.

    Candy hero, M3 Pro, 1080×1350, motion blur and 16-bit PNG via draw,
    median of three frames: draft 0.83 s, final 1.35 s, hero 3.18 s.
    """
    s = st.scene
    samples, rays, steps, tile = {"draft": (8, 1, 32, '8'), "final": (32, 2, 64, '4'),
                                  "hero": (80, 4, 96, '2')}[level]
    st.samples = s.eevee.taa_render_samples = samples
    s.eevee.shadow_ray_count = rays
    s.eevee.volumetric_samples = steps
    s.eevee.volumetric_tile_size = tile
    s.eevee.use_volumetric_shadows = level != "draft"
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


def _grade(scene, name, saturation, glow):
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
    if name == "ink":
        edge = node("CompositorNodeFilter", 250, -200, Type="Sobel")
        link(source, edge.inputs[0])
        mix = node("ShaderNodeMix", 480)
        mix.data_type = 'RGBA'
        amount = node("ShaderNodeMath", 300, -410)
        amount.operation = 'MINIMUM'
        amount.inputs[1].default_value = .84
        link(edge.outputs[0], amount.inputs[0])
        link(amount.outputs[0], mix.inputs[0])
        link(source, mix.inputs[6])
        mix.inputs[7].default_value = (.022, .006, .053, 1)
        source = mix.outputs[2]
    grade = node("CompositorNodeHueSat", 700, Saturation=saturation)
    bloom = node("CompositorNodeGlare", 920, Type="Bloom", Threshold=1.35, Strength=glow, Size=.72)
    lens = node("CompositorNodeLensdist", 1140, Distortion=.002, Dispersion=.001, Fit=True)
    for n in (grade, bloom, lens, node("NodeGroupOutput", 1360)):
        link(source, n.inputs[0])
        if n.outputs:
            source = n.outputs[0]
    return effect


# Ambient, sweep, key (position, watts, width, colour), return, edge, saturation, bloom.
_PLANS = {
    "candy": ("b8d8f9", "38cddd", ((-3,-4,5), 480, 2.3, "fff0cd"), "ffd2ee", "ffad90", 1.18, .08),
    "golden": ("a18db8", "d76e52", ((-4,.6,3), 680, 1.1, "ffac59"), "ffdfcf", "ffcc72", 1.22, .19),
    "spot": ("11152b", "26203d", ((-.35,-1.6,5), 1450, .14, "fff1dc"), "cac6ff", "99ccff", 1.09, .12),
    "stadium": ("2c356a", "1e2145", ((3,-3,5), 520, 1.5, "e2fdff"), "b6dbff", "9affef", 1.17, .24),
    "neon": ("441d69", "211637", ((-3,-1,2.4), 350, 2, "ff3092"), "a2beff", "21faff", 1.21, .34),
    "window": ("d5cede", "d1b692", ((-3.5,-1,3.6), 520, 3.6, "ffead0"), "fff7ee", "cef0ff", 1.04, .14),
    "underwater": ("116898", "06899c", ((1,-1,5), 470, 1.7, "86fff7"), "cceaff", "51ebff", 1.16, .23),
    "storm": ("384a65", "293450", ((-4,-1,4), 360, 3.2, "b5d4ff"), "ddd6fb", "e9edff", 1.04, .16),
    "pop": ("ffecdf", "ff2854", ((0,-4,2), 330, 4.6, "fffbf3"), "ffefee", "fff59b", 1.34, .02),
    "ink": ("fbe1be", "ffc443", ((-3,-4,4), 560, .55, "fff5cf"), "feeeef", "ffad83", 1.21, .01),
    "white": ("ffffff", "ffffff", ((-3,-4,4), 340, 3.6, "fff9f1"), "e9edff", "ffffff", 1.12, .03),
    "black": ("090816", "080810", ((3,-3,3.8), 400, 2.8, "fff2ed"), "e9e8ff", "e7efff", 1.08, .055),
}
PLANS = tuple(_PLANS)


def light(st, name="candy", subject=None, *, backdrop=True):
    """Build the plan, returning its lights, grade and optional sweep by name."""
    ambient, floor, key, bounce, rim, sat, bloom = _PLANS[name]
    s = st.scene
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    bg = s.world.node_tree.nodes["Background"].inputs
    bg["Color"].default_value = (*_rgb(ambient), 1)
    bg["Strength"].default_value = .42
    parts = {"grade": _grade(s, name, sat, bloom)}
    base = st.link(bpy.data.objects.new(name, None))
    obj = getattr(subject, "rig", subject)
    scale = height(subject)/2
    receivers = None
    if isinstance(obj, bpy.types.Object):
        follow = base.constraints.new('COPY_LOCATION')
        follow.target = obj
        if obj.type == 'ARMATURE' and 'root' in obj.pose.bones:
            follow.subtarget = 'root'
        else:
            follow.use_offset = True
            base.location.z = -scale
        receivers = bpy.data.collections.new(name+" subject")
        for part in [obj, *obj.children_recursive]:
            receivers.objects.link(part)
    elif obj is not None:
        base.location = obj
    def lamp(label, pos, power, width, color, target=(0,0,1), *, spot=0, linked=False):
        data = bpy.data.lights.new(label, 'SPOT' if spot else 'AREA')
        o = parts[label] = st.link(bpy.data.objects.new(label, data), base)
        o.location = Vector(pos)*scale
        o.rotation_euler = (Vector(target)-Vector(pos)).to_track_quat('-Z','Y').to_euler()
        data.energy, data.color = power*scale**2, _rgb(color)
        data.volume_factor = 1 if spot else .08
        if spot:
            data.spot_size, data.spot_blend = radians(spot), .42
            data.shadow_soft_size = width*scale
        else:
            data.shape, data.size = 'DISK', width*scale
        if linked:
            o.light_linking.receiver_collection = receivers
            data.use_shadow = False
        return o
    lamp("key", *key, spot=36 if name == "spot" else 0)
    lamp("fill", (.7,-3.4,1.75), 120 if name == "spot" else 170, 3, bounce, linked=True)
    if name != "spot":
        lamp("rim", (2.3,2.1,3.1), 510 if name in ("black","storm","neon") else 300, 1.8, rim)
    catch = lamp("catch", (-.62,-2,2.1), 12, .42, "ffffff", linked=True)
    catch.data.diffuse_factor = .08
    if name in ("stadium", "underwater", "spot", "storm"):
        if name in ("stadium", "underwater"):
            for i in (-1, 1):
                lamp(f"beam {i}", (i*2,1.4,3.4), 2200, .08, rim, (-i*.3,.7,0), spot=14)
        haze = bpy.data.materials.new("haze")
        tree = haze.node_tree
        node = tree.nodes.new("ShaderNodeVolumeScatter")
        node.inputs["Density"].default_value = (.085 if name == "underwater" else .042)/scale
        node.inputs["Anisotropy"].default_value = .34
        tree.nodes.remove(tree.nodes["Principled BSDF"])
        tree.links.new(node.outputs[0], tree.nodes["Material Output"].inputs["Volume"])
        fog = _box(st, "haze", (0,0,2.4), (12,7,5), haze)
        fog.parent, fog.location, fog.scale = base, fog.location*scale, (scale,)*3
        parts["haze"] = fog
    if backdrop:
        parts["sweep"] = _backdrop(st, name, floor)
        parts["sweep"].scale = (scale,)*3
        if obj is not None:
            parts["sweep"].location = obj.location if isinstance(obj, bpy.types.Object) else obj
    return parts


def _mesh(st, name, vertices, faces, material, parent=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    return st.link(bpy.data.objects.new(name, mesh), parent)


def _box(st, name, pos, size, material, bevel=0, parent=None):
    vertices = [(x*size[0]/2, y*size[1]/2, z*size[2]/2)
                for z in (-1,1) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))]
    faces = [(3,2,1,0), (4,5,6,7)] + [(i,(i+1)%4,(i+1)%4+4,i+4) for i in range(4)]
    obj = _mesh(st, name, vertices, faces, material, parent)
    obj.location = pos
    if bevel:
        mod = obj.modifiers.new("soft edge", 'BEVEL')
        mod.width, mod.segments = bevel, 4
        mod.harden_normals = True
    return obj


def cyclorama(st, color="64b8ff", *, material=None):
    path = [(-30,0)] + [(3+2*sin(i*pi/40), 2-2*cos(i*pi/40)) for i in range(21)] + [(5,20)]
    sweep = _mesh(st, "sweep", [(x,y,z) for y,z in path for x in (-40,40)],
                  [(i,i+1,i+3,i+2) for i in range(0,len(path)*2-2,2)], material or mat("clay", color))
    for p in sweep.data.polygons:
        p.use_smooth = True
    return sweep


def _backdrop(st, name, floor):
    wet = name in ("neon", "storm")
    surface = mat("candy" if wet else "clay", floor, roughness=.16 if wet else .65,
                  strength={"white":2.5, "candy":.19, "pop":.45, "ink":.45}.get(name, 0))
    sweep = cyclorama(st, material=surface)
    if name == "black":
        surface.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0
    if name in ("neon","storm"):
        _rain(st,sweep,"69afff" if name == "storm" else "ed91ff")
    if name == "neon":
        for side, c in ((-1,"ff0e70"),(1,"19e8ff")):
            tube = mat("emissive",c,strength=9)
            for x in (1.02,1.17,1.5,1.65):
                _box(st,"tube",(side*x,2.3,1.2),(.035,.03,3.5),tube,parent=sweep).rotation_euler.y = side*.25
    elif name == "stadium":
        lamps = mat("emissive","c8faff",strength=13)
        for side in (-1,1):
            for i in range(6):
                for j in range(2):
                    _ball(st,sweep,(side*(.95+i*.12),2.6,1.98+j*.13-i*.035),(.047,)*3,lamps)
    elif name == "window":
        sky = mat("emissive","fff2d9",strength=3.5)
        for i in range(3):
            for j in range(3):
                _box(st,"pane",(-1.8+i*.87,3.4,.85+j*.92),(.81,.1,.86),sky,.02,sweep)
        _box(st,"sill",(-.93,3.3,.34),(2.72,.5,.14),mat("clay","fff6d9"),.03,sweep)
    elif name == "golden":
        _ball(st,sweep,(-.88,3.4,1.52),(.76,.08,.76),mat("emissive","ffbd61",strength=6))

    elif name == "underwater":
        bubble = mat("glass","c6ffff",roughness=.02)
        rng = Random(33)
        for _ in range(43):
            r = rng.uniform(.015,.084)
            _ball(st,sweep,(rng.choice((-1,1))*rng.uniform(.69,1.75),rng.uniform(.35,2.4),
                            rng.uniform(.12,2.5)),(r,)*3,bubble)
    elif name == "pop":
        _box(st,"split",(1.35,2.6,1.8),(3,.08,6),mat("emissive","ffcc1d",strength=1.2),
             parent=sweep).rotation_euler.y = -.52
    elif name == "candy":
        for x,y,z,r,c in ((-1.39,1,.46,.49,"ff7289"),(-.94,1.1,.18,.18,"ffc51b"),
                          (1.38,1.65,.35,.4,"ffa526"),(1.15,-.26,.26,.26,"ff7cae"),
                          (-1.02,-.62,.16,.16,"ffce46")):
            _ball(st,sweep,(x,y,z),(r,)*3,mat("candy",c))
    return sweep


def _ball(st, root, pos, size, material):
    rings, sides = 20, 32
    vertices = [(sin(pi*j/rings)*cos(2*pi*i/sides), sin(pi*j/rings)*sin(2*pi*i/sides),
                 cos(pi*j/rings)) for j in range(rings+1) for i in range(sides)]
    faces = [(j+i,j+sides+i,j+sides+(i+1)%sides,j+(i+1)%sides)
             for j in range(0,rings*sides,sides) for i in range(sides)]
    obj = _mesh(st,"pearl",vertices,faces,material,root)
    for p in obj.data.polygons:
        p.use_smooth = True
    obj.location, obj.scale = pos, size
    return obj


def clouds(st, seed=5):
    """Layered banks along +Y. Move the returned parent to place the horizon."""
    root = st.link(bpy.data.objects.new("clouds",None))
    rng = Random(seed)
    for y, count, tint in ((11, 11, "ffdada"), (6, 7, "fffbec"), (3, 4, "fff2ec")):
        material = mat("plush",tint,strength=.53)
        for i in range(count):
            x, z = (i-(count-1)/2)*2.9, rng.uniform(.1,1.1)+y*.23
            for dx,r in ((-.52,.38),(0,.65),(.56,.43)):
                _ball(st,root,(x+dx,y,z),(r,.65*r,.75*r),material)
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
    """Toy skyline, nearer shopfronts and passing foreground bollards."""
    root = st.link(bpy.data.objects.new("city",None))
    rng = Random(seed)
    windows = mat("screen","ffefbb",strength=1.8)
    colors = [mat("candy",c,strength=.14) for c in ("fc6868","6d57d6","ffb135","26c5c5","ff94af")]
    for y, step, low, high in ((9,2.8,4.5,9),(5.8,2,2.4,5),(3.5,1.55,.7,2.8)):
        n = int(length/step/2)
        for i in range(-n,n+1):
            x, h = step*i, rng.uniform(low,high)
            m = rng.choice(colors)
            _box(st,"block",(x,y,h/2),(step-.05,step*.8,h),m,.15,root)
            _box(st,"cap",(x,y,h),(step,.85*step,.23),rng.choice(colors),.09,root)
            for z in range(1,int(h*1.9),2):
                for side in (-1,1):
                    _box(st,"window",(x+side*.22*step,y-step*.4,z*.5),(.23*step,.11,.33),windows,.055,root)
    for i in range(-int(length/5),int(length/5)+1):
        x = i*2.5
        _box(st,"post",(x,-2.3,.32),(.26,.26,.64),colors[0],.07,root)
        _ball(st,root,(x,-2.3,.68),(.16,)*3,windows)
    return root


def _rain(st, root, color):
    rng = Random(91)
    verts = []
    for _ in range(180):
        x,y,z = rng.uniform(-3,3),rng.uniform(.75,3),rng.uniform(0,2)
        d = rng.uniform(.05,.23)
        for offset in (0,2,4):
            h = z+offset
            verts += [(x,y,h),(x+.006,y,h),(x+d*.31+.004,y,h+d),(x+d*.31,y,h+d)]
    drops = _mesh(st,"rain",verts,[(i,i+1,i+2,i+3) for i in range(0,len(verts),4)],
                  mat("emissive",color,strength=1.3),root)
    for f in range(1,st.scene.frame_end+2):
        phase = ((f-1)*5.5/st.fps)%2
        drops.location = (0,0,-phase)
        drops.keyframe_insert("location",frame=f)
