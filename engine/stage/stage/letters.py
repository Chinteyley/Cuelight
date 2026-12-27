"""Objects for the stage: type, products and motion graphics. Metres, +Z up, fronts towards -Y.

    trace(st)                                        path traced, 3 s a frame
    with act(st, 0, 2.5):                            what is built inside exists only then
        w = word(st, "POP", font, weight=.03)
        perform(st, w, "inflate", 0.1)               durations include the hold
        fly(st, [(0, eye, target, 35), (1, eye, target, 50, "out")])

Performances: fall assemble inflate press tower unfold flap stand melt kick fly neon marquee.
Words that are more than an object: pinboard, wall, skyline, and band (a belt of type).
Use the Standard view and exposure 0 for exact screen colours; Khronos PBR Neutral for the rest.
A screen takes an image, a movie or a numbered sequence ('turn.####.png').
Type and SVG outlines run in isolated uv Python, so Blender needs no add-ons. SVG strokes must be filled paths.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import json
from math import asin, cos, sin, exp, pi, tau, radians, sqrt
import os
from pathlib import Path
import random
import re
import subprocess
import sys

if __name__ != "__main__":
    import bpy
    import numpy as np
    from bpy_extras.anim_utils import action_get_channelbag_for_slot
    from mathutils import Quaternion, Vector
    from mathutils.geometry import tessellate_polygon

# The helpers run with CPython, outside Blender. Pass data over stdin, never code.
def _vectors(path, text, axes, tracking):
    import uharfbuzz as hb
    from fontTools.pens.basePen import BasePen
    from fontTools.svgLib.path import SVGPath

    class Pen(BasePen):
        def __init__(self):
            super().__init__()
            self.paths = []

        def _moveTo(self, p):
            self.paths.append([p])

        def _lineTo(self, p):
            self.paths[-1].append(p)

        def _curveToOne(self, b, c, d):
            a = self.paths[-1][-1]
            for i in range(1, 17):
                u, v = i/16, 1-i/16
                self._lineTo(tuple(v**3*x+3*u*v*v*y+3*u*u*v*z+u**3*w for x,y,z,w in zip(a,b,c,d)))

    if text is None:
        pen = Pen()
        SVGPath(path, transform=(1,0,0,-1,0,0)).draw(pen)
        return [("Logo", pen.paths)]

    font = hb.Font(hb.Face(Path(path).read_bytes()))
    font.set_variations(axes)
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"liga": False, "clig": False})
    result, x = [], 0
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        pen = Pen()
        font.draw_glyph_with_pen(info.codepoint, pen)
        if pen.paths:
            result.append((text[info.cluster], [[(u+x+pos.x_offset, v+pos.y_offset) for u,v in line]
                                                for line in pen.paths]))
        x += pos.x_advance + tracking*font.face.upem
    return result


def _cut(paths, mode, amount):
    import shapely as geo

    def rings(shape):
        return [list(r.coords)[:-1] for p in geo.get_parts(shape) if p.geom_type == 'Polygon' and not p.is_empty
                for r in (p.exterior, *p.interiors)]

    shape = geo.GeometryCollection()
    for line in paths:
        if len(line) >= 3:
            shape = shape.symmetric_difference(geo.Polygon(line).buffer(0))
    shape = shape.simplify(.00028)
    if mode == 'weight':
        return rings(shape.buffer(amount))
    if mode == 'split':
        return [rings(p) for p in sorted(geo.get_parts(shape), key=lambda p: p.bounds[0])]
    if mode == 'cells':
        x0,z0,step,cols,rows,e = amount
        return [[[(x-x0-(i+.5)*step, z-z0-(j+.5)*step) for x,z in ring] for ring in
                 rings(shape.intersection(geo.box(x0+i*step+e,z0+j*step+e,x0+(i+1)*step-e,z0+(j+1)*step-e)))]
                for j in range(rows) for i in range(cols)]
    if mode == 'bevel':
        # Keep the type's ink bounds; clamp locally when the stem is very fine.
        while amount and (inset := shape.buffer(-amount)).area < .24*shape.area:
            amount /= 2
        return [rings(inset if amount else shape), amount]
    left,b,r,t = shape.bounds
    if mode == 'flap':
        return [rings(shape.intersection(geo.box(left,z,r,y))) for z,y in ((.009,t),(b,-.009))]
    if mode == 'tower':
        return [rings(shape.intersection(geo.box(left,b+(t-b)*i/amount,r,b+(t-b)*(i+1)/amount))) for i in range(amount)]
    step = sqrt(shape.area / amount)
    pieces = []
    for i in range(int((r-left)/step)+1):
        for j in range(int((t-b)/step)+1):
            x, z = left+i*step,b+j*step
            cell = shape.intersection(geo.box(x,z,x+step,z+step))
            if cell.area > step**2*.002:
                pieces.append(rings(cell))
    return pieces


def _label(path, font, text, width, height):
    """A white-on-black strip of the text, repeated as often as it fits."""
    from PIL import Image, ImageDraw, ImageFont
    Image.MAX_IMAGE_PIXELS = None
    face = ImageFont.truetype(font, round(height*.86))
    n = max(1,round(width/face.getlength(text)))
    strip = Image.new("L",(width,height))
    draw = ImageDraw.Draw(strip)
    for i in range(n):
        draw.text(((i+.5)*width/n,height*.5),text,255,face,anchor="mm")
    strip.save(path)


def _drop(boxes, frames, seed):
    import pymunk as pm
    rng = random.Random(seed)
    space = pm.Space()
    space.gravity = (0,-26)
    space.collision_slop = .001
    floor = pm.Segment(space.static_body, (-100,0),(100,0),0)
    floor.friction, floor.elasticity = .85, .51
    space.add(floor)
    bodies = []
    for x,z,w,h,rank in boxes:
        body = pm.Body(w*h,pm.moment_for_box(w*h,(w,h)))
        body.position = x+rng.uniform(-.08,.08), z*1.6+2.1+rank*1.35
        body.angle = rng.uniform(-.22,.22)
        shape = pm.Poly.create_box(body, (w,h))
        shape.friction, shape.elasticity = .74,.64
        space.add(body,shape)
        bodies.append(body)
    poses = []
    for f in range(frames+1):
        poses.append([(obj.position.x,obj.position.y,-obj.angle) for obj in bodies])
        for _ in range(10):
            space.step(1.35/(frames*10))
    return poses


if __name__ == "__main__":
    op, args = json.load(sys.stdin)
    if op == "outline":
        raw = _vectors(*args)
        print(json.dumps(raw))
    elif op == "fall":
        print(json.dumps(_drop(*args)))
    elif op == "label":
        print(json.dumps(_label(*args)))
    else:
        paths, amount = args
        print(json.dumps([_cut(g,op,amount) for g in paths]))
    sys.exit()


def trace(st, samples=48, bounces=5, look="Khronos PBR Neutral"):
    """Path traced on the GPU: real bounce light and reflections, about 3 s for 1728x1080."""
    # Left alone, Cycles takes half of the memory it thinks is free (11 GB was seen) and the whole Mac swaps.
    os.environ.setdefault("CYCLES_CONCURRENT_STATES_MAX", "4194304")
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = 'METAL'
    prefs.get_devices()
    r, c = st.scene.render, st.scene.cycles
    r.engine, c.device, c.samples, c.max_bounces = 'CYCLES', 'GPU', samples, bounces
    c.adaptive_threshold = .02      # denoised, .01 looks the same and takes several times as long
    c.use_denoising, c.denoiser, c.denoising_use_gpu = True, 'OPENIMAGEDENOISE', True
    c.sample_clamp_indirect, c.caustics_reflective = 4, False
    # Open the shutter on the frame, so that no exposure straddles a cut.
    r.motion_blur_position, r.motion_blur_shutter = 'START', .45
    st.scene.view_settings.view_transform = look


def finish(name, color, metal=0., rough=.32, glow=0., coat=0.):
    """Linear RGB or an sRGB hex string. Return a material for any of the builders."""
    if isinstance(color, str):
        color = tuple(((v / 255 + .055) / 1.055) ** 2.4 if v > 10 else v / 3294.6
                      for v in bytes.fromhex(color.lstrip("#")))
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF").inputs
    b["Base Color"].default_value = (*color, 1)
    b["Metallic"].default_value = metal
    b["Roughness"].default_value = rough
    b["Emission Color"].default_value = (*color, 1)
    b["Emission Strength"].default_value = glow
    b["Coat Weight"].default_value, b["Coat Roughness"].default_value = coat, .06
    return m


def light(st, pos, power, size, height, color=(1,1,1), aim=(0,0,0)):
    """A soft-box looking at aim."""
    data = bpy.data.lights.new("Soft-box", 'AREA')
    data.shape, data.size, data.size_y = 'RECTANGLE', size, height
    data.energy, data.color = power, color
    ob = _obj(st, "Soft-box", data, pos=pos)
    ob.visible_camera = False
    ob.rotation_euler = (Vector(aim)-Vector(pos)).to_track_quat('-Z','Y').to_euler()
    return ob


def _curves(owner):
    a = owner.animation_data
    bag = a and a.action and action_get_channelbag_for_slot(a.action, a.action_slot)
    return bag.fcurves if bag else []


def _rgb(color):
    """A hex colour as linear RGBA."""
    return finish("mix",color).node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value[:]


def sky(st, t, color, strength=1., back=None):
    """The world from t on: it lights with color, and the lens sees back. Changes on the frame, never in between."""
    tree = st.scene.world.node_tree
    seen = tree.nodes.get("Seen")
    if not seen:
        seen = tree.nodes.new("ShaderNodeBackground")
        seen.name = "Seen"
        mix = tree.nodes.new("ShaderNodeMixShader")
        tree.links.new(tree.nodes.new("ShaderNodeLightPath").outputs["Is Camera Ray"],mix.inputs[0])
        tree.links.new(tree.nodes["Background"].outputs[0],mix.inputs[1])
        tree.links.new(seen.outputs[0],mix.inputs[2])
        tree.links.new(mix.outputs[0],next(n for n in tree.nodes if n.type == 'OUTPUT_WORLD').inputs[0])
    lamp = tree.nodes["Background"].inputs
    _key(st, lamp[0], t, default_value=_rgb(color))
    _key(st, lamp[1], t, default_value=strength)
    _key(st, seen.inputs[0], t, default_value=_rgb(back or color))
    _key(st, seen.inputs[1], t, default_value=1. if back else strength)
    for c in _curves(tree):
        for k in c.keyframe_points:
            k.interpolation = 'CONSTANT'


@contextmanager
def act(st, start, end):
    """One idea of a reel. Everything built inside is drawn only between start and end,
    and the camera made inside takes over at start."""
    before = set(st.scene.objects)
    st.scene.camera = None
    yield
    a, b = round(st.frame(start)), round(st.frame(end))
    for ob in set(st.scene.objects) - before:
        own = next((c for c in _curves(ob) if c.data_path == "hide_render"), None)
        if own:
            points = [(k.co.x,k.co.y) for k in own.keyframe_points]
            inside = [(f,v) for f,v in points if a < f < b]
            first = next((v for f,v in reversed(points) if f <= a), points[0][1])
            ob.animation_data.action.fcurve_ensure_for_datablock(ob,"hide_render").keyframe_points.clear()
        elif ob.hide_render:
            continue
        else:
            first, inside = 0, []
        for f,v in [(a-1,1),(a,first),*inside,(b,1)]:
            ob.hide_render = bool(v)
            ob.keyframe_insert("hide_render",frame=f)
    if st.scene.camera:
        st.scene.timeline_markers.new(st.scene.camera.name,frame=a).camera = st.scene.camera


_EASE = {"io": lambda u: u**3*(u*(6*u-15)+10), "in": lambda u: u**3, "out": lambda u: 1-(1-u)**4,
         "drift": lambda u: u, "snap": lambda u: 1-exp(-7*u)*cos(5*u)*(1-u)}


def fly(st, keys, *, drift=(0,0,0), fstop=None, name="Camera"):
    """A camera from (time, eye, target, lens, ease into this key, roll). Ease: io in out drift snap.
    drift is a slow travel in metres a second under everything, so that a hold still breathes.
    It focuses on the target; fstop is in the scale of the set."""
    data = bpy.data.cameras.new(name)
    cam = st.scene.camera = _obj(st, name, data)
    data.clip_start, data.clip_end = .002, 200
    data.dof.use_dof = fstop is not None
    data.dof.aperture_fstop = fstop or 8
    last = None
    keys = [(st.at(k[0]),Vector(k[1]),Vector(k[2]),k[3],k[4] if len(k)>4 else "io",k[5] if len(k)>5 else 0) for k in keys]
    for f in range(round(st.frame(keys[0][0])), round(st.frame(keys[-1][0]))+2):
        t = st.time(f)
        i = max(1,min(len(keys)-1, sum(k[0] <= t for k in keys)))
        a, b = keys[i-1], keys[i]
        u = _EASE[b[4]](min(1,max(0,(t-a[0])/(b[0]-a[0]))))
        eye = a[1].lerp(b[1],u) + Vector(drift)*(t-keys[0][0])
        aim = a[2].lerp(b[2],u)
        rot = (aim-eye).to_track_quat('-Z','Y') @ Quaternion((0,0,1),radians(a[5]+(b[5]-a[5])*u))
        if last:
            rot.make_compatible(last)
        cam.rotation_mode, last = 'QUATERNION', rot
        _key(st,cam,t,location=eye,rotation_quaternion=rot)
        _key(st,data,t,lens=a[3]+(b[3]-a[3])*u)
        _key(st,data.dof,t,focus_distance=(aim-eye).length)
    return cam


def _spring(s, swing=.5, stiff=9.):
    """0 to 1 with an overshoot that dies out; s in seconds."""
    return 0. if s <= 0 else 1-exp(-stiff*s)*cos(s*tau/swing)


def snap(t, first, steps, *, swing=.5, stiff=8.):
    """Where a tuple of values is at t when it jumps to each (time, values) with a springy arrival."""
    now = first
    for when, goal in steps:
        k = _spring(t-when,swing,stiff)
        now = tuple(a+(b-a)*k for a,b in zip(now,goal))
    return now


def _book(st, ob, t, pages, every=1):
    """Play a mesh as a flip book: pages are vertex arrays, one per `every` frames."""
    for page in pages:
        ob.shape_key_add(name="Page",from_mix=False).data.foreach_set("co",np.asarray(page,np.float32).ravel())
    keys = ob.data.shape_keys
    keys.use_relative = False
    if t is not None:
        for i in (0,len(pages)-1):
            _key(st,keys,st.at(t)+i*every/st.fps,eval_time=10.*i)
        for c in _curves(keys):
            for k in c.keyframe_points:
                k.interpolation = 'LINEAR'
    return keys


def hop(st, ob, hits, *, radius, squash=.3):
    """Bounce ob through its contacts: (time, centre at the contact, height of the hop towards it).
    Exact parabolas; it stretches with speed and flattens on the contact."""
    hits = [(st.at(h[0]),Vector(h[1]),h[2] if len(h)>2 else None) for h in hits]
    for (t0,a,_),(t1,b,rise) in zip(hits,hits[1:]):
        gap = t1-t0
        rise = 3.2*gap*gap if rise is None else rise
        times = {t0,t1,*(st.time(f) for f in range(round(st.frame(t0)),round(st.frame(t1))+1) if t0 < st.time(f) < t1)}
        for t in sorted(times):
            u = (t-t0)/gap
            near = min(t-t0 if t0 > hits[0][0] else 9, t1-t)*st.fps
            flat = squash*max(0,1-near/1.6)
            tall = 0 if flat else min(.15,abs(1-2*u)*rise/gap*.012/radius)
            z = 1-flat+tall
            _key(st,ob,t,location=a.lerp(b,u)+Vector((0,0,4*rise*u*(1-u)-radius*flat)),scale=(1/sqrt(z),1/sqrt(z),z))
    _key(st,ob,hits[-1][0]+.1,location=hits[-1][1],scale=(1,1,1))
    return ob


def ball(st, radius=.2, mat=None):
    mesh = bpy.data.meshes.new("Ball")
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm,u_segments=64,v_segments=32,radius=radius)
    bm.to_mesh(mesh)
    bm.free()
    mesh.shade_smooth()
    return _obj(st,"Ball",mesh,mat=mat or finish("Pearl","fff3e2",rough=.25,coat=.6))


def _obj(st, name, data=None, parent=None, pos=(0, 0, 0), mat=None):
    ob = st.link(bpy.data.objects.new(name, data), parent)
    ob.location = pos
    if mat:
        data.materials.append(mat)
    return ob


def _mesh(name, verts, faces, edges=()):
    m = bpy.data.meshes.new(name)
    m.from_pydata(verts, edges, faces)
    m.update()
    return m


def _key(st, obj, t, **props):
    for k, v in props.items():
        setattr(obj, k, v)
        obj.keyframe_insert(k, frame=st.frame(t))


def _pose(st, ob, t, xyz, angles, scale=(1, 1, 1)):
    _key(st, ob, t, location=xyz, rotation_euler=tuple(map(radians, angles)), scale=scale)


def _rim(ob, width, segments=4):
    if width:
        b = ob.modifiers.new("Edge catch", 'BEVEL')
        b.width, b.segments, b.harden_normals = width, segments, True
        ob.modifiers.new("Flat faces", 'WEIGHTED_NORMAL')


def _plate(st, parent, name, pos, size, radius, mat, rim=0, crop=(0, 0, 1, 1)):
    """Rounded rectangle in the screen plane. A zero thickness is a pixel surface."""
    w, d, h = size
    n = 16 if radius else 0
    xy = []
    for j, (sx, sz) in enumerate(((1,1), (-1,1), (-1,-1), (1,-1))):
        for k in range(n + 1):
            a = (j + k/max(1, n))*pi/2
            p = (sx*(w/2-radius) + radius*cos(a), sz*(h/2-radius) + radius*sin(a))
            if not xy or min(abs(p[0]-x)+abs(p[1]-z) for x,z in (xy[-1],xy[0])) > 1e-9:
                xy.append(p)
    count = len(xy)
    verts = [(x, y, z) for y in ((-d/2, d/2) if d else (0,)) for x, z in xy]
    faces = [tuple(range(count))]
    if d:
        faces.append(tuple(reversed(range(count, 2*count))))
        for i in range(count):
            j = (i + 1) % count
            faces.append((i, i+count, j+count, j))
    mesh = _mesh(name, verts, faces)
    if not d:
        u, v, du, dv = crop
        uv = mesh.uv_layers.new()
        for i, (x, z) in enumerate(xy):
            uv.data[i].uv = (u + du*(x/w+.5), 1-v-dv*(.5-z/h))
    elif radius:
        for f in list(mesh.polygons)[2:]:
            f.use_smooth = True
    ob = _obj(st, name, mesh, parent, pos, mat)
    _rim(ob, rim)
    return ob


def _screen(st, path, start):
    path = st.path(path)
    token = re.search("#+", path.name)
    first = 1
    if token:
        files = sorted(path.parent.glob(re.sub("#", "[0-9]", path.name)))
        if not files:
            raise FileNotFoundError(path)
        st.inputs.update(files)
        path = files[0]
        first = int(path.name[slice(*token.span())])
    img = bpy.data.images.load(str(path), check_existing=not token)
    m = finish("OLED", (0, 0, 0), rough=.14)
    tree = m.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.extension = 'EXTEND'
    if token:
        img.source = 'SEQUENCE'
    if img.source in {'MOVIE', 'SEQUENCE'}:
        user = tex.image_user
        user.frame_start = round(start)
        user.frame_duration = len(files) if token else img.frame_duration
        user.frame_offset = first-1
        user.use_auto_refresh = True
    # Bound highlights even at glancing angles. The emission bypasses the rig.
    emit = tree.nodes.new("ShaderNodeEmission")
    mix = tree.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = .002
    tree.links.new(tex.outputs["Color"], emit.inputs["Color"])
    tree.links.new(emit.outputs[0], mix.inputs[1])
    tree.links.new(tree.nodes["Principled BSDF"].outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], tree.nodes["Material Output"].inputs["Surface"])
    return m


@dataclass
class Product:
    root: bpy.types.Object
    glass: bpy.types.Object
    width: float
    height: float


def phone(st, screen, *, at=(0, 0, 0), start=None, metal=None):
    """76 × 160 × 8.3 mm. Origin at handset centre."""
    root = _obj(st, "Phone", pos=at)
    shell = metal or finish("Satin titanium", "b9b4b8", .9, .38)
    trim = finish("Polished ring", "cfcdd2", .9, .3)
    black = finish("Ceramic", "0b0a10", 0, .3)
    # The band is one wide soft edge. A thin mirror line there only sparkles.
    _plate(st, root, "Band", (0,0,0), (.076,.0083,.160), .0124, shell, .0026)
    _plate(st, root, "Gasket", (0,-.00395,0), (.0738,.0006,.1578), .0114, black, .00028)
    mat = _screen(st, screen, 1 if start is None else st.frame(start))
    glass = _plate(st, root, "Display", (0,-.00440,0), (.071,0,.154), .0104, mat)
    _plate(st, root, "Sensor island", (0,-.00444,.0715), (.021,.00005,.006), .003, black)
    _plate(st, root, "Optic", (.007,-.00448,.0715), (.0033,0,.0033), .00165,
           finish("Sapphire", "17162d", .5, .12))
    for side, z, length in ((1,.011,.018), (-1,.043,.008), (-1,.026,.012), (-1,.010,.012)):
        button = _plate(st, root, "Key", (side*.0381,0,z), (.0034,.00086,length), .0016, shell, .00038)
        button.rotation_euler.z = pi/2
    _plate(st, root, "Back glass", (0,.0041,0), (.074,.0006,.158), .0116, shell, .00026)
    _plate(st, root, "Camera plate", (.015,.005,.056), (.035,.003,.036), .009, shell, .0009)
    for x, z in ((.022,.064), (.022,.048), (.008,.056)):
        _plate(st, root, "Ring", (x,.007,z), (.015,.003,.015), .0075, trim, .0005)
        _plate(st, root, "Lens", (x,.0085,z), (.0136,.0004,.0136), .0068, black, .00015)
    return Product(root, glass, .071, .154)


def laptop(st, screen, *, at=(0, 0, 0), start=None, metal=None, tilt=12):
    """14 inch notebook. Origin at hinge, rotate glass.parent to articulate the lid."""
    root = _obj(st, "Laptop", pos=at)
    shell = metal or finish("Aluminium", "99999e", .8, .29)
    black = finish("Keys", "18171c", .16)
    lid = _obj(st, "Lid", parent=root)
    lid.rotation_euler.x = radians(-tilt)
    _plate(st, lid, "Case", (0,0,.104), (.313,.004,.208), .008, shell, .0015)
    _plate(st, lid, "Bezel", (0,-.002,.104), (.312,.0006,.207), .0075, black, .00025)
    mat = _screen(st, screen, 1 if start is None else st.frame(start))
    glass = _plate(st, lid, "Display", (0,-.00231,.109), (.304,0,.190), .004, mat)
    for name, y, z, w, d, h, r, m in [
        ("Deck", -.108, -.005, .313,.011,.221,.011,shell),
        ("Hinge", 0, .001, .266,.006,.006,.002,black),
        ("Keyboard", -.072, .0005, .278,.001,.111,.005,black),
        ("Trackpad rim", -.169, .0005, .131,.0004,.083,.006,black),
        ("Trackpad", -.169, .00075, .130,.0003,.082,.006,shell)]:
        p = _plate(st, root, name, (0,y,z), (w,d,h), r, m, min(d*.4,.002))
        p.rotation_euler.x = pi/2
    keymat = finish("Keycaps", "333238")
    for row in range(6):
        widths = [1]*15 if row == 0 else [1.5]+[1]*12+[1.5] if row < 5 else [1]*4+[6]+[1]*5
        x = -.135
        for units in widths:
            p = _plate(st, root, "Key", (x+.009*units,-.027-.018*row,.0015),
                       (.018*units-.0016,.0016,.0164), .002, keymat, .00045)
            p.rotation_euler.x = pi/2
            x += .018*units
    return Product(root, glass, .304, .190)


def hero(st, product, move, t, duration=1.6, direction=1):
    """Land on the product's current pose. Angles are relative to that pose."""
    a, b = {
        "turn": ((14,-12,104), (.35,0,-.06)),
        "rise": ((-32,8,-18), (0,.12,-.92)),
        "swing": ((20,30,-67), (-.75,.24,.22)),
        "roll": ((-9,122,25), (.1,.55,.02)),
        "dive": ((-24,7,38), (0,-1.4,.36)),
    }[move]
    ob = product.root
    here = ob.location.copy()
    rot = ob.rotation_euler.copy()
    for u, amount, arc in ((0,1,0), (.13,1.04,.05), (.48,.20,.15), (.69,-.045,.028), (.88,0,0), (1,0,0)):
        delta = Vector((direction*b[0], b[1], b[2]))*amount + Vector((0,0,arc))
        _key(st, ob, st.at(t)+u*duration, location=here+delta*product.height,
             rotation_euler=tuple(r+radians(v)*amount*(direction if i else 1)
                                  for i,(r,v) in enumerate(zip(rot,a))))


def _shadow(st, glass, size, y, screen):
    """A soft dark plate for surfaces that give light and so can't take a real shadow. Returns
    (object, softness, darkness); softness is in metres. Nothing falls past the edge of the screen."""
    m = bpy.data.materials.new("Soft shadow")
    tree = m.node_tree
    tree.nodes.clear()
    def node(kind, *links, op=None):
        n = tree.nodes.new(kind)
        if op:
            n.operation = op
        for i,v in enumerate(links):
            if isinstance(v,bpy.types.NodeSocket):
                tree.links.new(v,n.inputs[i])
            elif v is not None:
                n.inputs[i].default_value = v
        return n
    big = 2.2
    uv = node("ShaderNodeTexCoord").outputs["UV"]
    xy = node("ShaderNodeSeparateXYZ",node("ShaderNodeVectorMath",uv,(.5,.5,0),op='SUBTRACT').outputs[0])
    away = [node("ShaderNodeMath",node("ShaderNodeMath",node("ShaderNodeMath",xy.outputs[i],op='ABSOLUTE').outputs[0],
                 big*size[i],op='MULTIPLY').outputs[0],size[i]/2,op='SUBTRACT').outputs[0] for i in (0,1)]
    soft = node("ShaderNodeValue")
    def ramp(d):
        r = node("ShaderNodeMapRange",d)
        r.interpolation_type = 'SMOOTHERSTEP'
        tree.links.new(node("ShaderNodeMath",soft.outputs[0],-1.,op='MULTIPLY').outputs[0],r.inputs["From Min"])
        tree.links.new(soft.outputs[0],r.inputs["From Max"])
        r.inputs["To Min"].default_value, r.inputs["To Max"].default_value = 1, 0
        return r.outputs[0]
    here = tree.nodes.new("ShaderNodeTexCoord")
    here.object = glass
    side = node("ShaderNodeSeparateXYZ",here.outputs["Object"])
    on = [node("ShaderNodeMath",node("ShaderNodeMath",side.outputs[i],op='ABSOLUTE').outputs[0],screen[i//2]/2,op='LESS_THAN').outputs[0] for i in (0,2)]
    shape = node("ShaderNodeMath",ramp(away[0]),ramp(away[1]),op='MULTIPLY').outputs[0]
    for edge in on:
        shape = node("ShaderNodeMath",shape,edge,op='MULTIPLY').outputs[0]
    dark = node("ShaderNodeMath",shape,0.,op='MULTIPLY')
    ink = node("ShaderNodeEmission",(.03,.015,.03,1),1.)
    mix = node("ShaderNodeMixShader",dark.outputs[0],node("ShaderNodeBsdfTransparent").outputs[0],ink.outputs[0])
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(mix.outputs[0],out.inputs[0])
    ob = _plate(st,glass,"Shadow",(0,y,0),(size[0]*big,0,size[1]*big),0,m)
    ob.visible_shadow = False
    return ob, soft.outputs[0], dark.inputs[1]


def lift(st, product, rects, t, *, to=None, under="f5f1e9", back=None, kicks=(), stagger=.09, thick=.0034, seconds=.9):
    """Interface cards leave the glass as slabs. rects: (left, top, width, height, corner), all in
    fractions of the screen (corner of its width). to: one (right, out, up, turn, tip) per card, metres
    from its place and degrees; by default a fan towards the lens. under: the colour they leave behind.
    At every one of kicks they jump a little further out. The slabs take the colour of their own edge.
    Each casts a shadow on the screen that widens as it leaves."""
    w, h = product.width, product.height
    paint = product.glass.data.materials[0]
    img = next(n.image for n in paint.node_tree.nodes if n.type == 'TEX_IMAGE')
    # Image.pixels has no ImageUser offset. Read the actual first file even if
    # the sequence starts at a number other than Blender's default frame.
    if img.source == 'SEQUENCE':
        img = bpy.data.images.load(img.filepath)
    px, py = img.size
    pixels = np.empty(px*py*4,np.float32)
    img.pixels.foreach_get(pixels)
    if img.source == 'FILE' and not img.users:
        bpy.data.images.remove(img)
    pixels = pixels.reshape(py,px,4)
    clear = finish("Cleared",(0,0,0),glow=1)
    clear.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = _rgb(under)
    clear.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0
    t, cards = st.at(t), []
    for i,(u,v,du,dv,corner) in enumerate(rects):
        size = (w*du, h*dv)
        home = Vector(((u+du/2-.5)*w, -.00006, (.5-v-dv/2)*h))
        right,out,up,turn,tip = to[i] if to else (.012*(-1)**i, .035+.03*i, .004, 0, 0)
        _plate(st, product.glass, "Cleared", home+Vector((0,.00004,0)), (size[0]*1.004,0,size[1]*1.01), corner*w, clear)
        floor = -.00003-.00002*i/len(rects)      # one plane for all would hide shadows where they cross
        shade, soft, dark = _shadow(st, product.glass, size, floor, (w,h))
        edge = pixels[int((1-v-dv/2)*py), int((u+.012)*px)][:3]
        body = finish("Card edge", "#%02x%02x%02x" % tuple(round(255*float(c)) for c in edge), rough=.45)
        card = _obj(st, "Card", parent=product.glass, pos=home)
        _plate(st, card, "Layer", (0,-.00001,0), (size[0],0,size[1]), corner*w, paint, crop=(u,v,du,dv))
        slab = _plate(st, card, "Slab", (0,thick/2+.00002,0), (size[0]+.0006,thick,size[1]+.0006), corner*w+.0003, body, .0009)
        begin = t+i*stagger
        away = st.at(back)+(len(rects)-1-i)*stagger*.6 if back is not None else None
        _visibility(st,slab,begin,True)
        if away is not None:
            _visibility(st,slab,away+seconds*.45,False)
        def out_at(s):
            if away is not None and s > away:
                return max(0,1-min(1,(s-away)/(seconds*.45))**2.4)
            jump = sum(.28*exp(-6*(s-k))*sin((s-k)*tau/.62) for k in map(st.at,kicks) if s > k)
            return _spring(s-begin,.84*seconds,5.2/seconds)+jump
        for f in range(round(st.frame(begin))-1, round(st.frame(max([begin,away or 0,*map(st.at,kicks)])+seconds*1.6))+1):
            s = st.time(f)
            k, late = out_at(s), out_at(s-.07)      # sideways follows the lift
            _key(st,card,s,location=home+Vector((right*late,-out*k,up*late)),
                 rotation_euler=(radians(tip)*late,0,radians(turn)*late))
            _key(st,shade,s,location=(home.x+right*late*.8+out*.10*k,floor,home.z+up*late*.8-out*.22*k))
            _key(st,soft,s,default_value=.0008+max(0,out*k)*.30)
            _key(st,dark,s,default_value=min(1,max(0,k)*6)*.34)
        cards.append(card)
    return cards


def through(st, product, camera, t, duration=1):
    """Dolly through a stationary screen, revealing the set behind at full bleed."""
    time = st.at(t)
    before = st.scene.frame_current, st.scene.frame_subframe
    f = st.frame(time)
    st.scene.frame_set(int(f), subframe=f%1)
    frame = product.glass.matrix_world.copy()
    axis = frame.to_quaternion() @ Vector((0,-1,0))
    look = (-axis).to_track_quat('-Z','Y')
    camera.data.clip_start = .0005
    quaternion = camera.rotation_mode == 'QUATERNION'
    rotation = 'rotation_quaternion' if quaternion else 'rotation_euler'
    start = getattr(camera,rotation).copy()
    if quaternion:
        look.make_compatible(start)
    else:
        look = look.to_euler(camera.rotation_mode,start)
    _key(st, camera, time, location=camera.location[:], **{rotation:start})
    for s, d in ((.4,.95),(.7,.15),(.8,.03),(1,-.85)):
        _key(st, camera, time+s*duration, location=frame.translation+axis*d*product.width,
             **{rotation:look})
    st.scene.frame_set(before[0],subframe=before[1])
    for ob in product.root.children_recursive:
        _key(st, ob, time+.8*duration-1/st.fps, hide_render=False)
        _key(st, ob, time+.8*duration, hide_render=True)


def _compute(op, *args):
    command = ["uv", "run", "--no-project"]
    deps = {"outline": ("uharfbuzz==0.57.0", "fonttools==4.69.1"), "fall": ("pymunk==7.4.0",), "label": ("pillow",)}
    for dep in deps.get(op, ("shapely==2.2.0",)):
        command.extend(("--with", dep))
    return json.loads(subprocess.check_output([*command,"python","-I",__file__],
                                              input=json.dumps([op,args]), text=True))


def _bounds(paths):
    xs, zs = zip(*(p for line in paths for p in line))
    return (min(xs)+max(xs))/2, (min(zs)+max(zs))/2, max(xs)-min(xs), max(zs)-min(zs)


def _outline(st, parent, paths, depth, bevel, mat, *, tube=False):
    data = bpy.data.curves.new("Outline", 'CURVE')
    data.dimensions = '3D' if tube else '2D'
    data.fill_mode = 'FULL' if tube else 'BOTH'
    data.extrude = max(0,depth/2-bevel)
    data.bevel_depth, data.bevel_resolution = bevel, 5
    for line in paths:
        s = data.splines.new('POLY')
        s.points.add(len(line)-1)
        s.points.foreach_set('co', [v for x,z in line for v in (x,z,0,1)])
        s.use_cyclic_u = s.use_smooth = True
    ob = _obj(st, parent.name+" • ink", data, parent, mat=mat)
    ob.rotation_euler.x = pi/2
    return ob


@dataclass
class Word:
    root: bpy.types.Object
    letters: list
    paths: list
    height: float
    width: float
    depth: float
    mat: bpy.types.Material


def word(st, text, font, *, at=(0,0,0), height=1, depth=.19, bevel=.018, tracking=0,
         axes=None, mat=None, weight=0, split=False):
    """Centre the ink on at, one pivot per shaped glyph. Depth, bevel and weight (makes the font
    fatter) in fractions of the line's height. Use newline for stacked lines, axes={'wght': 780}."""
    lines = [_compute("outline", str(st.path(font)), line, axes or {}, tracking)
             for line in (text.splitlines() if text is not None else [None])]
    bounds = [_bounds([line for _,paths in row for line in paths]) for row in lines]
    unit = height/max(b[3] for b in bounds)
    root = _obj(st, text or "Mark", pos=at)
    mat = mat or finish("Enamel", "faf5ed")
    letters, paths = [], []
    for j,(row,(xc,zc,_,_)) in enumerate(zip(lines,bounds)):
        if split:
            row = [("Part",part) for part in _compute("split",[row[0][1]],0)[0]]
        for name, contours in row:
            x,z,_,_ = _bounds(contours)
            pos = ((x-xc)*unit,0,(z-zc)*unit+((len(lines)-1)/2-j)*height*1.04)
            letters.append(_obj(st,name,parent=root,pos=pos))
            paths.append([[(unit*(u-x)/height,unit*(v-z)/height) for u,v in line] for line in contours])
    if weight:
        paths = _compute("weight",paths,weight)
    for ob,(outline,b) in zip(letters, _compute("bevel",paths,min(bevel,depth/2))):
        ink = _outline(st, ob, outline, depth, b, mat)
        ink.scale = (height,)*3
    return Word(root,letters,paths,height,max(b[2] for b in bounds)*unit,depth,mat)


def _ink(w):
    """The word as flat outlines in metres, for builders that make it out of something else."""
    for ob in w.letters:
        ob.children[0].hide_render = True
    return [[[(ob.location.x+u*w.height,ob.location.z+v*w.height) for u,v in line] for line in paths]
            for ob,paths in zip(w.letters,w.paths)]


def _inside(points, paths):
    """Even-odd: which points lie in the ink."""
    x, y = np.asarray(points,float).T
    odd = np.zeros(len(x),bool)
    for line in paths:
        for (x0,y0),(x1,y1) in zip(line,line[1:]+line[:1]):
            if y0 != y1:
                odd ^= ((y0 > y) != (y1 > y)) & (x < (x1-x0)*(y-y0)/(y1-y0)+x0)
    return odd


def _visibility(st, ob, at, visible):
    _key(st, ob, at-1/st.fps, hide_render=visible)
    _key(st, ob, at, hide_render=not visible)


def _fall(st, w, t, span, ranks, seed):
    n = max(2,round(st.fps*span))
    rest = [ob.location.copy()/w.height for ob in w.letters]
    sizes = [_bounds(p)[2:] for p in w.paths]
    base = min(p.z-h/2 for p,(_,h) in zip(rest,sizes))
    boxes = [(p.x,p.z-base,a,b,r) for p,(a,b),r in zip(rest,sizes,ranks)]
    for i,poses in enumerate(_compute("fall",boxes,n,seed)):
        # A short magnetic registration at the end preserves the exact typesetting.
        k = max(0,(i/n-.68)/.32)
        mix = k*k*(3-2*k)
        for ob,p,(x,z,angle) in zip(w.letters,rest,poses):
            loc = Vector((x,0,z+base)).lerp(p,mix)
            _key(st,ob,t+span*i/n,location=loc*w.height, rotation_euler=(0,angle*(1-mix),0))


def _pieces(st, w, t, span, ranks, rng, direction):
    count = max(16,round(310/len(w.letters)))
    for ob,rank,parts in zip(w.letters,ranks,_compute("assemble",w.paths,count)):
        _visibility(st, ob.children[0], t+span, True)
        for paths in parts:
            x,z,_,_ = _bounds(paths)
            pivot = _obj(st,"Tile",parent=ob)
            ink = _outline(st,pivot,[[(u-x,v-z) for u,v in p] for p in paths],w.depth,0,w.mat)
            ink.scale = (w.height,)*3
            _visibility(st,ink,t+span,False)
            home = Vector((x,0,z))
            offset = Vector((-direction*rng.uniform(.6,3),rng.uniform(-3,2),rng.uniform(-2,2)))
            twist = Vector([rng.uniform(-210,210) for _ in range(3)])
            delay = .27*rank+rng.uniform(0,.22)
            for u,k,s in ((0,1,.001),(.21,.76,.55),(.72,-.035,1),(1,0,1)):
                _pose(st,pivot,t+span*(delay+u*(.96-delay)),(home+offset*k)*w.height,twist*k,(s,)*3)


def _hinges(st, w, t, span, ranks, flap):
    black = finish("Bakelite","181521",.28,.28)
    for ob,rank,parts in zip(w.letters,ranks,_compute("flap",w.paths,0)):
        ob.children[0].hide_render = True
        for i,part in enumerate(parts):
            sign = 1-2*i
            pivot = _obj(st,"Fold",parent=ob)
            pivot.scale = (w.height,)*3
            if flap:
                width = _bounds(w.paths[w.letters.index(ob)])[2]+.13
                _plate(st,pivot,"Flap",(0,.045,sign*.31),(width,.085,.606),.042,black,.011)
            ink = _outline(st,pivot,part,.012 if flap else w.depth,.004,w.mat)
            ink.location.y = -.006 if flap else 0
            start = .32*rank+.135*i
            for u,k in ((0,1),(.17,1.04),(.69,-.058),(.86,.019),(1,0)):
                _key(st,pivot,t+span*(start+.54*u),rotation_euler=(sign*k*radians(174 if flap else 88),0,0))


def _lights(st, w, t, span, ranks, neon, rng):
    for ob,paths,rank in zip(w.letters,w.paths,ranks):
        hot = finish("Gas" if neon else "Bulbs","ff8d46",rough=.2)
        power = hot.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
        if neon:
            edge = _outline(st,ob,paths,0,.012,hot,tube=True)
            edge.scale = (w.height,)*3
            edge.location.y = -w.height*w.depth/2
        else:
            import bmesh
            bm = bmesh.new()
            for path in paths:
                gap = 0
                for a,b in zip(path,path[1:]+path[:1]):
                    delta = Vector(b)-Vector(a)
                    while gap < delta.length:
                        x,z = Vector(a)+delta.normalized()*gap
                        vs = bmesh.ops.create_icosphere(bm,subdivisions=2,radius=.019)["verts"]
                        bmesh.ops.translate(bm,verts=vs,vec=(x,-w.depth/2,z))
                        gap += .061
                    gap -= delta.length
            mesh = bpy.data.meshes.new("Chasers")
            bm.to_mesh(mesh)
            bm.free()
            _obj(st,"Marquee",mesh,ob,mat=hot).scale = (w.height,)*3
        for u,k in ((0,0),(.09,3),(.16,.04),(.24,1.5),(.28,.18),(.39,5),(.5,2.4)):
            _key(st,power,t+span*(.46*rank+u+rng.random()*.016),default_value=k)


def _skin(st, ob, voxel=.02, thin=None):
    """The letter as one even, closed mesh that can bend."""
    ink = ob.children[0]
    if thin:
        ink.data.extrude, ink.data.bevel_depth = thin, 0
    skin = _obj(st,"Skin",bpy.data.meshes.new_from_object(ink),ob)
    ink.hide_render = True
    m = skin.modifiers.new("Even",'REMESH')
    m.mode, m.voxel_size = 'VOXEL', voxel
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(skin.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    skin.modifiers.clear()
    skin.data = mesh
    if not mesh.materials:
        mesh.materials.append(ink.data.materials[0])
    mesh.shade_smooth()
    skin.rotation_euler, skin.scale = ink.rotation_euler, ink.scale
    return skin


def _melt(st, ob, t, length):
    skin = _skin(st,ob,.018)
    skin.modifiers.new("Soft",'SMOOTH').iterations = 3
    co = np.empty(len(skin.data.vertices)*3,np.float32)
    skin.data.vertices.foreach_get("co",co)
    x,y,z = (rest := co.reshape(-1,3)).T
    floor = y.min()
    pages = []
    for i in range(13):
        # Columns let go one after another, sink, then spread over the floor.
        k = np.clip(i/12*1.7-.7*(.5+.5*np.sin(9*x+2*np.sin(5*x))),0,1)
        k = k*k*(3-2*k)
        up = y-floor
        pages.append(np.stack([x*(1+.5*k*k), floor+up*(1-.93*k), z*(1+1.6*k*k)+.05*k*np.sin(14*x)],1))
    keys = _book(st,skin,None,[rest,*pages[1:]])
    for u,k in ((0,0),(.42,1),(.55,1),(.8,.07),(1,0)):
        _key(st,keys,t+length*u,eval_time=120*k)


def balloon(st, ob, *, pressure=12, shrink=-.3, voxel=.017, rough=None):
    """Blow a letter up like foil, once, with cloth. Returns the mesh; its shape_keys.eval_time runs
    from 0 (flat) through 100 (full) to 120 (about to burst)."""
    skin = _skin(st,ob,voxel,thin=.03)
    lab = bpy.data.scenes.new("Lab")
    lab.collection.objects.link(skin)
    c = skin.modifiers.new("Foil",'CLOTH')
    c.collision_settings.use_collision = False
    c.point_cache.frame_end = 40
    v = c.settings
    v.quality, v.mass, v.bending_stiffness = 6, .1, .05
    v.tension_stiffness = v.compression_stiffness = 15
    v.use_pressure, v.uniform_pressure_force, v.shrink_min = True, pressure, shrink
    v.effector_weights.gravity = 0
    pages = []
    for f in range(1,38):
        lab.frame_set(f)
        if f % 3 == 1:
            mesh = skin.evaluated_get(lab.view_layers[0].depsgraph).data
            co = np.empty(len(mesh.vertices)*3,np.float32)
            mesh.vertices.foreach_get("co",co)
            pages.append(co)
    skin.modifiers.clear()
    bpy.data.scenes.remove(lab)
    _book(st,skin,None,pages)
    s = skin.modifiers.new("Smooth",'SUBSURF')
    s.levels = s.render_levels = 1
    return skin


def _inflate(st, ob, t, length):
    keys = balloon(st,ob).data.shape_keys
    _key(st,keys,t,eval_time=0)
    for f in range(1,round(length*st.fps)):
        s = f/st.fps
        _key(st,keys,t+s,eval_time=min(120,100*_spring(s,.55,6)))
    _key(st,keys,t+length,eval_time=100)


def burst(st, skin, t, *, seed=0, count=34, force=3.2):
    """A balloon tears into curling shreds at t."""
    rng = np.random.default_rng(seed)
    mesh = skin.data
    blocks = mesh.shape_keys.key_blocks
    co = np.empty(len(mesh.vertices)*3,np.float32)
    blocks[-1].data.foreach_get("co",co)
    co = co.reshape(-1,3)
    seeds = co[rng.choice(len(co),count,replace=False)]
    polys = [tuple(p.vertices) for p in mesh.polygons]
    owner = [int(np.argmin(((co[list(p)].mean(0)-seeds)**2).sum(1))) for p in polys]
    faces, seen = [], {}
    for p,k in zip(polys,owner):
        faces.append([seen.setdefault((k,i),len(seen)) for i in p])
    order = list(seen)
    piece = np.array([k for k,_ in order])
    start = co[[i for _,i in order]]
    hearts = np.array([start[piece==k].mean(0) if (piece==k).any() else seeds[k] for k in range(count)])
    speed = hearts-co.mean(0)
    speed = speed/np.linalg.norm(speed,axis=1,keepdims=True)*rng.uniform(.6,1.4,(count,1))*force
    speed[:,2] += rng.uniform(.5,2.4,count)     # local z is towards the lens
    axis = rng.normal(size=(count,3))
    axis /= np.linalg.norm(axis,axis=1,keepdims=True)
    spin = rng.uniform(5,15,count)
    pages = []
    for f in range(round(st.fps*1.1)):
        s = f/st.fps
        gone = (1-exp(-3.2*s))/3.2
        a, n = (spin*gone)[piece][:,None], axis[piece]
        v = (start-hearts[piece])*max(.05,1-.55*s)
        v = v*np.cos(a)+np.cross(n,v)*np.sin(a)+n*(n*v).sum(1,keepdims=True)*(1-np.cos(a))
        move = hearts+speed*gone
        move[:,1] -= 2.6*s*s
        pages.append(v+move[piece])
    rag = _obj(st,"Shreds",_mesh("Shreds",start.tolist(),faces),skin.parent,mat=mesh.materials[0])
    rag.data.shade_smooth()
    rag.rotation_euler, rag.scale = skin.rotation_euler, skin.scale
    _book(st,rag,t,pages)
    _visibility(st,skin,t,False)
    _visibility(st,rag,t,True)
    return rag


def confetti(st, t, at, mats, *, count=180, size=.035, force=4., seed=0, seconds=2.):
    """Paper discs thrown from a point, dragged by the air, then drifting down."""
    rng = np.random.default_rng(seed)
    ring = np.array([(cos(tau*i/12),sin(tau*i/12),0) for i in range(12)])
    way = rng.normal(size=(count,3))
    way *= force*rng.uniform(.25,1,(count,1))/np.linalg.norm(way,axis=1,keepdims=True)
    way[:,2] += force*.25
    tilt, spin, big = rng.uniform(0,tau,(count,2)), rng.uniform(-9,9,(count,2)), size*rng.uniform(.45,1.2,count)
    pages = []
    for f in range(round(st.fps*seconds)):
        s = f/st.fps
        go = (1-exp(-3.4*s))/3.4
        a, b = (tilt+spin*s*(.35+.65*exp(-s))).T
        u = np.stack([np.cos(b),np.sin(b),0*b],1)
        v = np.stack([-np.sin(b)*np.cos(a),np.cos(b)*np.cos(a),np.sin(a)],1)
        c = way*go
        c[:,2] -= .55*s*s/(1+.6*s)
        c[:,0] += .05*np.sin(4*s+a)
        pages.append((c[:,None]+big[:,None,None]*(ring[None,:,:1]*u[:,None]+ring[None,:,1:2]*v[:,None])).reshape(-1,3))
    mesh = _mesh("Confetti",pages[0].tolist(),[range(12*i,12*i+12) for i in range(count)])
    for m in mats:
        mesh.materials.append(m)
    mesh.polygons.foreach_set("material_index",rng.integers(0,len(mats),count))
    ob = _obj(st,"Confetti",mesh,pos=at)
    _book(st,ob,t,pages)
    _visibility(st,ob,t,True)
    return ob


def _storeys(st, w, t, span, ranks, rng):
    """Slabs come down one on the other; every landing shakes what already stands."""
    floors = 5
    for ob,rank,parts in zip(w.letters,ranks,_compute("tower",w.paths,floors)):
        _visibility(st,ob.children[0],t+span,True)
        for i,paths in enumerate(parts):
            slab = _obj(st,"Storey",parent=ob)
            ink = _outline(st,slab,paths,w.depth,0,w.mat)
            ink.scale = (w.height,)*3
            _visibility(st,ink,t+span,False)
            land = [t+span*(.3*rank+.13*(j+1)) for j in range(floors)]
            side, twist = rng.uniform(-.12,.12), rng.uniform(-14,14)
            drop = span*.13
            for u,k in ((0,1),(.5,.75),(1,0)):
                _pose(st,slab,land[i]-drop*(1-u),Vector((side*k,0,2.6*k))*w.height,(0,twist*k,0))
            for j in range(i+1,floors):
                dip = -.018*(i+1)/(j+1)*w.height
                _pose(st,slab,land[j]+.04,(side*.05*w.height,0,dip),(0,twist*.05,0))
                _pose(st,slab,min(land[j]+.1,t+span),(0,0,0),(0,0,0))


def _stand(st, w, t, span, ranks):
    """Letters lying on their backs get up from the feet, like dominoes run backwards."""
    for ob,rank,paths in zip(w.letters,ranks,w.paths):
        home, foot = ob.location.copy(), _bounds(paths)[3]/2*w.height
        begin = t+span*.45*rank
        for f in range(round(st.frame(t)),round(st.frame(t+span))+1):
            s = st.time(f)-begin
            a = -pi/2*(1-_spring(s,.62,7.5)) if s > 0 else -pi/2
            a *= min(1,max(0,(t+span-st.time(f))/(.15*span)))
            up = Vector((0,-sin(a)*foot,(cos(a)-1)*foot+abs(sin(a))*w.depth*w.height/2))
            _pose(st,ob,st.time(f),home+up,(a*180/pi,0,0))


def perform(st, w, move, t, *, duration=2, hold=.72, seed=0, direction=1, previous=None):
    """Land by t+duration-hold. Anchor kick to the contact cue. For fly, supply
    the outgoing Word as previous. Direction +1 reads left to right, -1 reverses."""
    if not 0 <= hold < duration:
        raise ValueError("Reserve a hold shorter than the performance")
    rng, t, span = random.Random(seed), st.at(t), duration-hold
    ranks = [(i/max(1,len(w.letters)-1))**.81 for i in range(len(w.letters))]
    if direction < 0:
        ranks.reverse()
    if move == "fall":
        return _fall(st,w,t,span,ranks,seed)
    if move == "assemble":
        return _pieces(st,w,t,span,ranks,rng,direction)
    if move in ("flap","unfold"):
        return _hinges(st,w,t,span,ranks,move=="flap")
    if move == "tower":
        return _storeys(st,w,t,span,ranks,rng)
    if move == "stand":
        return _stand(st,w,t,span,ranks)
    if move in ("neon","marquee"):
        return _lights(st,w,t,span,ranks,move=="neon",rng)
    if move == "fly" and previous:
        for i,ob in enumerate(previous.letters):
            home = ob.location.copy()
            delay = (i if direction>0 else len(previous.letters)-i-1)/len(previous.letters)*.22
            for u,k in ((0,0),(.09,-.016),(.38,1)):
                _pose(st,ob,t+span*(delay+u),home+Vector((direction*k,-9*k,k))*previous.height,(0,20*k,63*k))
            for part in ob.children_recursive:
                _visibility(st,part,t+span*(delay+.38),False)
    for ob,rank,paths in zip(w.letters,ranks,w.paths):
        start = t+span*.29*rank
        length = span*(.71-rng.random()*.055)
        home = ob.location.copy()
        bottom = _bounds(paths)[3]/2
        d = direction
        wobble = rng.uniform(-1,1)
        if move == "melt":
            _melt(st,ob,start,length)
        if move == "inflate":
            _inflate(st,ob,start,length)
        # u, offset in letter heights, rotation in degrees, non-uniform scale
        if move == "press":
            poses = [(u,(0,0,bottom*(k-1)),(0,0,0),(1,1,k)) for u,k in
                     ((0,.001),(.16,.025),(.61,1.14),(.8,.975),(1,1))]
        elif move == "inflate":
            poses = [(0,(0,0,-bottom*.6),(-24,20*d,0),(.35,)*3),(.1,(0,0,-.05),(-16,-9*d,0),(.92,)*3),
                     (.35,(0,-.08,.1),(9,7*d,5*wobble),(1.05,)*3),(.62,(0,0,-.02),(-3,-3*d,0),(.99,)*3)]
        elif move == "kick":
            poses = [(0,(0,0,0),(0,0,0),(1,)*3),(.07,(.05*d,0,-.09),(0,8*d,0),(1.13,.96,.8)),
                     (.39,(1.3*d,-.8,1.2+wobble*.45),(42,175*d,80*d),(.94,)*3),
                     (.77,(.16*d,0,-.08),(0,352*d,0),(1.1,1,.84)),
                     (.91,(0,0,.065),(0,364*d,0),(1,)*3),(1,(0,0,0),(0,360*d,0),(1,)*3)]
        elif move == "fly":
            poses = [(0,(-d,.0,0),(0,0,0),(.001,)*3),
                     (.22,(-d,4,wobble),(33,-15*d,-81*d),(.45,)*3),
                     (.72,(.03*d,-.18,0),(0,0,7*d),(1.05,)*3)]
        elif move == "melt":
            poses = [(0,(0,0,0),(0,0,0),(1,)*3),(.42,(0,0,0),(0,0,0),(1,)*3),(.8,(0,0,.05),(0,0,0),(.95,1,1.08))]
        else:
            raise ValueError(f"Unknown performance {move}")
        if poses[-1][0] < 1:
            poses.append((1,(0,0,0),(0,0,0),(1,)*3))
        for u,offset,angles,scale in poses:
            _pose(st,ob,start+length*u,home+Vector(offset)*w.height,angles,scale)


class _Nodes:
    """Connect one geometry stream. Keep dimensions and materials editable."""
    def __init__(self, obj):
        tree = self.tree = bpy.data.node_groups.new(obj.name, 'GeometryNodeTree')
        obj.modifiers.new("Motion", 'NODES').node_group = tree
        for io in ("INPUT","OUTPUT"):
            tree.interface.new_socket(name="Geometry",in_out=io,socket_type='NodeSocketGeometry')
        self.geo = self.node("NodeGroupInput").outputs[0]

    def node(self, kind, **inputs):
        node = self.tree.nodes.new(kind)
        node.location.x = 220*(len(self.tree.nodes)-1)
        for name, value in inputs.items():
            if isinstance(value,bpy.types.NodeSocket):
                self.tree.links.new(value,node.inputs[name])
            else:
                node.inputs[name].default_value = value
        return node

    def end(self, socket):
        self.node("NodeGroupOutput",Geometry=socket)


def _wave(st, ob, t, period, amplitude, phase):
    """Two spatial quadratures give an exact, seekable periodic displacement."""
    ob.shape_key_add(name="Rest")
    for fn,weight in ((cos,"sin"),(sin,"cos")):
        key = ob.shape_key_add(name=weight)
        key.slider_min = -1
        for v,a in zip(key.data,phase):
            v.co.z += amplitude*fn(a)
        _cycle(st,key,t,period,weight+"(p)")


def _cycle(st,key,t,period,expression):
    phase = f"({tau/(period*st.fps)}*(frame-{st.frame(t)}))"
    key.driver_add("value").driver.expression = expression.replace("p",phase)


def field(st, t, *, at=(0,0,0), size=7, n=64, seed=0, direction=1, mat=None, period=None, grid=False):
    """Wave of n² pins, or a flowing wire grid. One loop every two beats by default."""
    rng = random.Random(seed)
    pts,phase,edges = [],[],[]
    step = size/n
    phi = rng.uniform(0,tau)
    for i in range(n):
        for j in range(n):
            x,y = i/n-.5,j/n-.5
            pts.append((x*size,y*size,0))
            phase.append(phi+direction*12*(x+y*.38+.23*cos(7*y+3*x+phi)) + rng.uniform(-.03,.03))
            k = i*n+j
            if grid and i:
                edges.append((k-n,k))
            if grid and j:
                edges.append((k-1,k))
    name = "Flow" if grid else "Equalizer"
    ob = _obj(st,name,_mesh(name,pts,[],edges),pos=at)
    _wave(st,ob,t,period or 2*st.clock.beat,size*.074,phase)
    g = _Nodes(ob)
    if grid:
        curve = g.node("GeometryNodeMeshToCurve", Mesh=g.geo)
        profile = g.node("GeometryNodeCurvePrimitiveCircle", Resolution=6, Radius=step*.037)
        solid = g.node("GeometryNodeCurveToMesh",Curve=curve.outputs[0],
                       **{"Profile Curve":profile.outputs[0]})
    else:
        pin = g.node("GeometryNodeMeshCylinder",Vertices=12,Radius=step*.39,Depth=size*.23)
        solid = g.node("GeometryNodeInstanceOnPoints", Points=g.geo,Instance=pin.outputs[0])
    paint = mat or finish("Signal", "ff471e", .36)
    if grid:
        g.end(g.node("GeometryNodeSetMaterial", Geometry=solid.outputs[0],Material=paint).outputs[0])
    else:
        tinted = g.node("GeometryNodeSetMaterial",Geometry=pin.outputs[0],Material=paint)
        g.tree.links.new(tinted.outputs[0],solid.inputs["Instance"])
        g.end(solid.outputs[0])
    return ob


def _pin(radius, length):
    """A turned pin with a soft shoulder, its top at z = 0."""
    n = 20
    rings = [(radius,-length),(radius,-.42*radius)] + [(radius*(.58+.42*cos(a)),-.42*radius*(1-sin(a)))
                                                      for a in (pi/8,pi/4,3*pi/8,pi/2)]
    verts = [(r*cos(tau*i/n),r*sin(tau*i/n),z) for r,z in rings for i in range(n)]
    faces = [(k*n+i,k*n+(i+1)%n,(k+1)*n+(i+1)%n,(k+1)*n+i) for k in range(len(rings)-1) for i in range(n)]
    mesh = _mesh("Pin",verts,[*faces,tuple(range((len(rings)-1)*n,len(rings)*n))])
    mesh.shade_smooth()
    return mesh


def _capped(name, side, top, low, high):
    """A pin whose head changes colour as it rises, if its point carries ink."""
    m = finish(name,side,rough=.42)
    tree, b = m.node_tree, m.node_tree.nodes["Principled BSDF"].inputs
    ink = tree.nodes.new("ShaderNodeAttribute")
    ink.attribute_type, ink.attribute_name = 'INSTANCER', "ink"
    place = tree.nodes.new("ShaderNodeSeparateXYZ")
    tree.links.new(tree.nodes.new("ShaderNodeObjectInfo").outputs["Location"],place.inputs[0])
    face = tree.nodes.new("ShaderNodeSeparateXYZ")
    tree.links.new(tree.nodes.new("ShaderNodeNewGeometry").outputs["Normal"],face.inputs[0])
    k = ink.outputs["Fac"]
    for socket,lo,hi in ((place.outputs["Z"],low,high),(face.outputs["Z"],.35,.45)):
        r = tree.nodes.new("ShaderNodeMapRange")
        tree.links.new(socket,r.inputs[0])
        r.inputs["From Min"].default_value, r.inputs["From Max"].default_value = lo, hi
        tree.links.new(k,r.inputs["To Max"])
        k = r.outputs[0]
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = 'RGBA'
    tree.links.new(k,mix.inputs["Factor"])
    mix.inputs[6].default_value = b["Base Color"].default_value
    mix.inputs[7].default_value = _rgb(top)
    tree.links.new(mix.outputs[2],b["Base Color"])
    return m


def pinboard(st, w, t, *, lock, until, hits=(), size=(9,6), step=.1, rise=.42, swell=.16, side="ff411a", top="fff3e2"):
    """A bed of pins on the floor under w. It rolls in waves, every hit (time, x, y) sends a ring through
    it, and at lock the word is pushed up out of it, outwards from the last hit."""
    paths = [line for letter in _ink(w) for line in letter]
    ox,oy,oz = w.root.location
    rows, cols = round(size[1]/step/.866), round(size[0]/step)
    xy = np.array([((i+.5*(j%2))*step-size[0]/2, j*step*.866-size[1]/2) for j in range(rows) for i in range(cols)])
    ink = _inside(xy,paths)
    x, y = xy.T
    start, t0, lock = round(st.frame(t)), st.at(t), st.at(lock)
    hits = [(st.at(a),b,c) for a,b,c in hits]
    hx,hy = next(((b,c) for a,b,c in reversed(hits) if a <= lock),(-size[0]/2,0))
    pages = []
    for f in range(start,round(st.frame(until))+2):
        s = st.time(f)
        calm = np.clip((s-lock+.35)/.4,0,1)
        # Never quite still: Cycles with persistent data loses instances that stop moving altogether.
        z = swell*(1-.95*calm)*(np.sin(2.1*x+1.3*y-5.2*(s-t0))+.6*np.sin(1.2*x-2.6*y+4.1*(s-t0)))
        for a,b,c in hits:
            if s > a:
                r, age = np.hypot(x-b,y-c), s-a
                z += .5*exp(-2.6*age)*np.exp(-((r-4.6*age)/.34)**2) - .5*exp(-7*age)*np.exp(-(r/.42)**2)
        age = np.clip(s-lock-np.hypot(x-hx,y-hy)/11,0,None)
        up = 1-np.exp(-9*age)*np.cos(age*tau/.42)
        z += np.where(ink,rise,-.12)*up
        pages.append(np.stack([x,y,z],1))
    ob = _obj(st,"Pinboard",_mesh("Pinboard",pages[0].tolist(),[]),pos=(ox,oy,oz))
    ob.data.attributes.new("ink",'FLOAT','POINT').data.foreach_set("value",ink.astype(np.float32))
    _book(st,ob,t0,pages)
    pin = _obj(st,"Pin",_pin(step*.44,1.6),mat=_capped("Lacquer",side,top,oz+rise*.3,oz+rise*.75))
    pin.hide_render = True
    g = _Nodes(ob)
    g.end(g.node("GeometryNodeInstanceOnPoints",Points=g.geo,
                 Instance=g.node("GeometryNodeObjectInfo",Object=pin).outputs["Geometry"]).outputs[0])
    return ob


def motifs(cols, rows, cell, *, seed=0, kinds="qdhl"):
    """Outlines for a wall: one shape per tile. q quarter disc, d disc, h half disc, l leaf, r ring."""
    rng = random.Random(seed)
    def arc(x,z,r,a,b,n=24):
        return [(x+r*cos(a+(b-a)*i/n),z+r*sin(a+(b-a)*i/n)) for i in range(n+1)]
    out = []
    for i in range(cols):
        for j in range(rows):
            x, z = (i-cols/2)*cell, (j-rows/2)*cell
            q, kind = rng.randrange(4), rng.choice(kinds)
            cx, cz = x+cell*(.03+.94*(q in (1,2))), z+cell*(.03+.94*(q in (2,3)))
            mx, mz, e = x+cell/2, z+cell/2, cell*.94
            if kind == "q":
                out.append([(cx,cz),*arc(cx,cz,e,q*pi/2,q*pi/2+pi/2)])
            elif kind == "d":
                out.append(arc(mx,mz,cell*.34,0,tau)[:-1])
            elif kind == "r":
                out += [arc(mx,mz,cell*.38,0,tau)[:-1],arc(mx,mz,cell*.2,0,tau)[:-1]]
            elif kind == "h":
                out.append(arc(mx-cell*.47*cos(q*pi/2),mz-cell*.47*sin(q*pi/2),cell*.47,q*pi/2-pi/2,q*pi/2+pi/2))
            else:
                a, b = ((x,z),(x+cell,z+cell)) if q%2 else ((x+cell,z),(x,z+cell))
                out.append(arc(*a,cell,*((0,pi/2) if q%2 else (pi/2,pi)))+arc(*b,cell,*((pi,3*pi/2) if q%2 else (3*pi/2,tau))))
    return out


def wall(st, faces, *, cols=14, rows=8, cell=.5, at=(0,0,0), gap=.035, depth=.09, body=None, flip=.42, speed=7., seed=0):
    """A wall of turning tiles. faces: (time, (x, z) where the turn starts, ground material, [(material, outlines)...]);
    outlines are in metres on the wall, such as motifs(...) or a word: (cream, ink_of(w)). The first face stands
    there from the beginning. Each later one turns in, tile by tile, away from its starting point."""
    rng = random.Random(seed)
    root = _obj(st,"Wall",pos=at)
    body = body or finish("Tile side","1d1625",rough=.4)
    x0, z0, r = -cols*cell/2, -rows*cell/2, (cell-gap)/2
    cuts = [[_compute("cells",[[line for line in paths]],(x0,z0,cell,cols,rows,gap/2+.012*cell))[0] for _,paths in face[3]] for face in faces]
    square = [(sx*r,sz*r) for sx,sz in ((-1,-1),(1,-1),(1,1),(-1,1))]
    for j in range(rows):
        for i in range(cols):
            x, z, n = x0+(i+.5)*cell, z0+(j+.5)*cell, j*cols+i
            tile = _plate(st,root,"Tile",(x,0,z),(cell-gap,depth,cell-gap),.03*cell,body,.012*cell)
            turns = [st.at(t)+sqrt((x-o[0])**2+(z-o[1])**2)/speed+rng.uniform(0,.03) for t,o,*_ in faces]
            for k,(t,_,ground,layers) in enumerate(faces):
                verts, tris, slots = [], [], []
                for m,rings in enumerate([[square],*(cuts[k][q][n] for q in range(len(layers)))]):
                    if not rings:
                        continue
                    base = len(verts)
                    verts += [(u,-depth/2-.0008-.0006*m,v) for ring in rings for u,v in ring]
                    new = [tuple(base+c for c in tri) for tri in tessellate_polygon([[(u,v,0) for u,v in ring] for ring in rings])]
                    tris += new
                    slots += [m]*len(new)
                mesh = _mesh("Face",verts,tris)
                for m in (ground,*(q for q,_ in layers)):
                    mesh.materials.append(m)
                mesh.polygons.foreach_set("material_index",slots)
                art = _obj(st,"Face",mesh,tile)
                art.rotation_euler.x = -pi*k
                if k > 1:
                    _visibility(st,art,turns[k],True)
                if k+2 < len(faces):
                    _visibility(st,art,turns[k+2],False)
                if k:
                    for u,a in ((0,k-1),(.14,k-1.05),(.56,k+.09),(.78,k-.03),(1,k)):
                        _key(st,tile,turns[k]+u*flip,rotation_euler=(pi*a,0,0))
    return root


def ink_of(w):
    """Hide the solid word and return its outlines in metres, for wall()."""
    return [line for letter in _ink(w) for line in letter]


def facade(name, wall, glass, floor=.11, bay=.09, lit=None):
    """Walls with rows of windows, a plain roof. Works on any upright shape."""
    m = finish(name,wall,rough=.6)
    tree, b = m.node_tree, m.node_tree.nodes["Principled BSDF"].inputs
    def math(op,a,c=0.):
        n = tree.nodes.new("ShaderNodeMath")
        n.operation = op
        for i,v in enumerate((a,c)):
            if isinstance(v,bpy.types.NodeSocket):
                tree.links.new(v,n.inputs[i])
            else:
                n.inputs[i].default_value = v
        return n.outputs[0]
    geo = tree.nodes.new("ShaderNodeNewGeometry")
    p, n = (tree.nodes.new("ShaderNodeSeparateXYZ") for _ in "pn")
    tree.links.new(geo.outputs["Position"],p.inputs[0])
    tree.links.new(geo.outputs["Normal"],n.inputs[0])
    along = math('ADD',math('MULTIPLY',p.outputs[0],math('ABSOLUTE',n.outputs[1])),math('MULTIPLY',p.outputs[1],math('ABSOLUTE',n.outputs[0])))
    u, v = math('DIVIDE',along,bay), math('DIVIDE',p.outputs[2],floor)
    pane = math('MULTIPLY',math('COMPARE',math('FRACT',u),.5),math('COMPARE',math('FRACT',v),.5))
    pane.node.inputs[0].links[0].from_node.inputs[2].default_value = .3
    pane.node.inputs[1].links[0].from_node.inputs[2].default_value = .32
    pane = math('MULTIPLY',pane,math('LESS_THAN',math('ABSOLUTE',n.outputs[2]),.4))
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = 'RGBA'
    tree.links.new(pane,mix.inputs["Factor"])
    mix.inputs[6].default_value = b["Base Color"].default_value
    mix.inputs[7].default_value = _rgb(glass)
    tree.links.new(mix.outputs[2],b["Base Color"])
    if lit:
        cell = tree.nodes.new("ShaderNodeCombineXYZ")
        tree.links.new(math('FLOOR',u),cell.inputs[0])
        tree.links.new(math('FLOOR',v),cell.inputs[1])
        noise = tree.nodes.new("ShaderNodeTexWhiteNoise")
        tree.links.new(cell.outputs[0],noise.inputs[0])
        tree.links.new(math('MULTIPLY',math('GREATER_THAN',noise.outputs["Value"],.86),math('MULTIPLY',pane,1.6)),b["Emission Strength"])
        b["Emission Color"].default_value = _rgb(lit)
    return m


def skyline(st, w, t, *, tall=2.2, size=(12,8), block=.62, street=.2, low=(.35,1.5), grow=.6, wave=6., letters_at=None,
            seed=0, city=None, tower=None, ground=None, origin=(0,0)):
    """Letters as big as buildings, lying on the ground plan of a town: a street among houses from below, a word
    from above. Houses shoot up from origin outwards; the letters follow at letters_at."""
    rng = random.Random(seed)
    paths = _ink(w)
    flat = [line for letter in paths for line in letter]
    city = city or finish("House","fff3e2",rough=.6)
    tower = tower or finish("Tower","ff411a",rough=.5)
    root = _obj(st,"Town",pos=w.root.location)
    if ground:
        _plate(st,root,"Ground",(0,0,-.02),(size[0]*4,.04,size[1]*4),0,ground).rotation_euler.x = pi/2
    edge = np.array([p for line in flat for p in line])
    pitch = block+street
    def shoot(ob, high, begin):
        for f in range(round(st.frame(begin)),round(st.frame(begin+grow*1.8))+1):
            s = st.time(f)-begin
            _key(st,ob,st.time(f),location=(ob.location.x,ob.location.y,high*(_spring(s,grow*.95,5/grow)-1)))
    nx, ny = round(size[0]/pitch), round(size[1]/pitch)
    for i in range(nx):
        for j in range(ny):
            x, y = (i-(nx-1)/2)*pitch, (j-(ny-1)/2)*pitch
            # A plot is cut into one, two or four houses; whatever touches a letter stays a square.
            split = rng.choice((1,1,2,2,4))
            for a in range(2 if split > 1 else 1):
                for b in range(2 if split == 4 else 1):
                    wx, wy = block/(2 if split > 1 else 1), block/(2 if split == 4 else 1)
                    px, py = x-block/2+wx*(a+.5), y-block/2+wy*(b+.5)
                    near = np.abs(edge-(px,py))
                    if ((near[:,0] < wx/2+street*.7) & (near[:,1] < wy/2+street*.7)).any() or _inside([(px,py)],flat)[0]:
                        continue
                    high = rng.uniform(*low)*(1 if rng.random() < .85 else 1.35)
                    house = _plate(st,root,"House",(px,py,0),(wx-.02,high,wy-.02),0,city,.008)
                    house.data.transform(Quaternion((1,0,0),pi/2).to_matrix().to_4x4())
                    house.data.transform(_up(high/2))
                    if rng.random() < .55:
                        hat = _plate(st,house,"Plant",(rng.uniform(-.1,.1)*wx,rng.uniform(-.1,.1)*wy,high),(wx*.4,.09,wy*.35),0,city,.006)
                        hat.data.transform(Quaternion((1,0,0),pi/2).to_matrix().to_4x4())
                    shoot(house,high+.1,st.at(t)+sqrt((px-origin[0])**2+(py-origin[1])**2)/wave+rng.uniform(0,.08))
    towers = []
    for k,letter in enumerate(paths):
        ob = _obj(st,"Tower",parent=root)
        solid = _outline(st,ob,letter,tall,.012,tower)
        solid.rotation_euler.x = 0
        solid.location.z = tall/2
        shoot(ob,tall+.05,st.at(t if letters_at is None else letters_at)+.07*k)
        towers.append(ob)
    return root, towers


def _up(z):
    from mathutils import Matrix
    return Matrix.Translation((0,0,z))


def band(st, t, text, font, *, at=(0,0,0), radius=1.5, width=.42, wave=.16, folds=2, turn=.25, seed=0, period=2,
         mat=None, ink="fff3e2", back=None):
    """A belt that carries a running text round whatever stands inside. It undulates, one loop per period,
    and turns `turn` rounds a second. mat: a hex colour for the outside, back: a material for the inside."""
    phi = random.Random(seed).uniform(0,tau)
    n = 144
    def strip(a):
        for i in range(n):
            u = i*tau/n
            for j in (-1,1):
                r = radius*(1+.05*sin(3*u+a+phi)) + j*width*.16*sin(folds*u+phi+a)
                yield (r*cos(u),r*sin(u),wave*radius*cos(folds*u+phi-a)+j*width/2)
    faces = [(i,(i+2)%(2*n),(i+3)%(2*n),i+1) for i in range(0,2*n,2)]
    mesh = _mesh("Belt",list(strip(0)),faces)
    uv = mesh.uv_layers.new(name="Run")
    for k in range(n):
        for c,(a,b) in enumerate(((k,0),(k+1,0),(k+1,1),(k,1))):
            uv.data[4*k+c].uv = (a/n,b)
    mesh.shade_smooth()
    path = st.film/".build"/"stage"/st.name/f"belt-{re.sub('[^A-Za-z0-9]','',text)}-{radius}-{width}.png"
    path.parent.mkdir(parents=True,exist_ok=True)
    _compute("label",str(path),str(st.path(font)),text,round(384*tau*radius/width),384)
    paint = finish("Belt",mat or "ff411a",rough=.34,coat=.3)
    tree, b = paint.node_tree, paint.node_tree.nodes["Principled BSDF"].inputs
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(path))
    tex.image.colorspace_settings.name = 'Non-Color'
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = 'RGBA'
    tree.links.new(tex.outputs[0],mix.inputs["Factor"])
    mix.inputs[6].default_value = b["Base Color"].default_value
    mix.inputs[7].default_value = _rgb(ink)
    tree.links.new(mix.outputs[2],b["Base Color"])
    ob = _obj(st,"Belt",mesh,pos=at,mat=paint)
    mesh.materials.append(back or finish("Lining","1d1625",rough=.4))
    ob.shape_key_add(name="Basis")
    for a,expr in ((pi,"(1-cos(p))/2"),(pi/2,"sin(p)")):
        k = ob.shape_key_add(name="Wave",from_mix=False)
        k.slider_min = -1
        for v,v0,v1 in zip(k.data,strip(a),strip(3*pi/2)):
            v.co = v0 if a == pi else v.co+(Vector(v0)-Vector(v1))*.5
        _cycle(st,k,t,period,expr)
    s = ob.modifiers.new("Gauge",'SOLIDIFY')
    s.thickness, s.offset, s.material_offset, s.material_offset_rim = radius*.014, -1, 1, 1
    ob.rotation_mode = 'XYZ'
    ob.driver_add("rotation_euler",2).driver.expression = f"{phi}+{turn*tau/st.fps}*(frame-{st.frame(t)})"
    return ob


def _surface(st,name,at,mat,verts,faces):
    mesh = _mesh(name,verts,faces)
    for f in mesh.polygons:
        f.use_smooth = True
    ob = _obj(st,name,mesh,pos=at,mat=mat)
    g = _Nodes(ob)
    sub = g.node("GeometryNodeSubdivisionSurface", Mesh=g.geo,Level=2)
    g.end(sub.outputs[0])
    ob.shape_key_add(name="Basis")
    return ob


def ribbon(st,t,*,at=(0,0,0),size=2,seed=0,direction=1,period=2,mat=None):
    """A continuous folded satin loop. Rotate the returned object for a new silhouette."""
    phi = random.Random(seed).uniform(0,tau)
    n = 96
    # Build the round-over into the profile. Angle-limited bevels change the
    # vertex count as the folds move, which disables Cycles motion blur.
    profile = [(-.22,-.012),(-.206,-.012),(.206,-.012),(.22,-.012),
               (.22,.012),(.206,.012),(-.206,.012),(-.22,.012)]
    def strip(a):
        for i in range(n):
            u = i*tau/n
            twist = 3*u+phi+a
            for x,y in profile:
                r = size*(.75+x*cos(twist)-y*sin(twist)+.14*sin(twist))
                yield (r*cos(u),size*(.24*cos(3*u-a)+x*sin(twist)+y*cos(twist)),r*sin(u))
    m = len(profile)
    faces = [(i*m+j,i*m+k,((i+1)%n)*m+k,((i+1)%n)*m+j)
             for i in range(n) for j in range(m) for k in [(j+1)%m]]
    mat = mat or finish("Foil","ff4222",.55,.22)
    ob = _surface(st,"Ribbon",at,mat,list(strip(0)),faces)
    for a,expr in ((pi,"(1-cos(p))/2"),(pi/2,"sin(p)")):
        k = ob.shape_key_add(name="Fold")
        k.slider_min = -1
        for v,v0,v1 in zip(k.data, strip(a),strip(3*pi/2)):
            if a == pi:
                v.co = v0
            else:
                v.co += (Vector(v0)-Vector(v1))*.5
        _cycle(st,k,t,direction*period,expr)
    return ob


def morph(st,t,*,at=(0,0,0),size=1,seed=0,direction=1,period=2,mat=None,steps=None):
    """Rounded cube to corrugated globe, looping; or snapping through steps: [(time, "cube"|"ribs"|"ball"), ...]."""
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm,subdivisions=4,radius=size)
    bm.verts.index_update()
    verts = [v.co.copy() for v in bm.verts]
    faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    ob = _surface(st,"Pulse",at,mat or finish("Glass bead","bba9ff",.42,.21),verts,faces)
    box = ob.shape_key_add(name="Squircle")
    ribs = ob.shape_key_add(name="Bellows")
    phi = random.Random(seed).random()*tau
    for i,v in enumerate(verts):
        box.data[i].co = v*size/sum(abs(x)**10 for x in v)**.1
        ribs.data[i].co = v*(1+.19*cos(17*v.z/size+phi+direction*v.x/size*3))
    if steps:
        steps = [(st.at(a),b) for a,b in steps]
        for f in range(round(st.frame(steps[0][0])),round(st.frame(steps[-1][0]+1))):
            now = {"cube":0.,"ribs":0.}
            for (a,shape),(_,was) in zip(steps,[steps[0],*steps]):
                k = 1. if a == steps[0][0] else _spring(st.time(f)-a,.42,8)
                now = {name: v+((name == shape)-v)*k for name,v in now.items()}
            for key,name in ((box,"cube"),(ribs,"ribs")):
                key.slider_min, key.slider_max = -1, 2
                _key(st,key,st.time(f),value=now[name])
        return ob
    _cycle(st,box,t,period,"((1+cos(p))/2)**3")
    _cycle(st,ribs,t,period,"((1-cos(p))/2)**3")
    return ob


def logo(st,path,*,at=(0,0,0),height=1,depth=.2,bevel=.014,mat=None,split=False):
    """Extrude filled SVG artwork with holes, centred on its visual bounds. split: every
    separate piece is an object of its own, left to right."""
    return word(st,None,path,at=at,height=height,depth=depth,bevel=bevel,mat=mat,split=split)


def reveal(st,mark,move,t,*,duration=1.5,hold=.5,seed=0,direction=1):
    """Logo treatments: 'cast' out of the floor, 'tiles' flying together, 'hinge' unfolding, 'stand' getting up."""
    return perform(st,mark,{"cast":"press","tiles":"assemble","hinge":"unfold","stand":"stand"}[move],
                   t,duration=duration,hold=hold,seed=seed,direction=direction)


def _along(points, step):
    """Points of a smooth curve through the given ones, evenly spaced, with their headings. Ends on the last."""
    p = np.asarray(points,float)
    p = np.vstack([2*p[0]-p[1],p,2*p[-1]-p[-2]])
    fine = []
    for a,b,c,d in zip(p,p[1:],p[2:],p[3:]):
        for u in np.linspace(0,1,60,endpoint=False):
            fine.append(b+.5*u*((c-a)+u*((2*a-5*b+4*c-d)+u*(3*b-3*c+d-a))))
    fine = np.array([*fine,p[-2]])
    run = np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(fine,axis=0),axis=1))])
    n = int(run[-1]/step)
    s = run[-1]-step*np.arange(n,-1,-1)
    out = np.stack([np.interp(s,run,fine[:,i]) for i in (0,1)],1)
    way = np.gradient(out,axis=0)
    return out, np.arctan2(way[:,1],way[:,0])


def dominoes(st, points, t, *, seconds=1.5, height=.5, thick=.1, wide=.26, gap=.23, mats=None, floor=0.):
    """A row of dominoes along a curve (x, y), knocked over from its first point. Every tile leans on the next
    one's real position, so nothing passes through anything. The run speeds up. Whatever it ends on stands at the
    last point, and the last tile comes to rest against it. Returns (tiles, time of that contact)."""
    spots, turn = _along(points,gap)
    spots, turn = spots[:-1], turn[:-1]
    n, t = len(spots), st.at(t)
    mats = mats or [finish("Domino","ff411a",rough=.3,coat=.3)]
    tiles = []
    for i,(xy,a) in enumerate(zip(spots,turn)):
        toe = _obj(st,"Domino",pos=(*xy,floor))
        toe.rotation_euler.z = a
        # The pivot is the front foot; it falls towards its own +X.
        _plate(st,toe,"Tile",(-thick/2,0,height/2),(thick,wide,height),.0,mats[i*len(mats)//n],.09*thick)
        tiles.append(toe)
    touch = asin((gap-thick)/height)
    first, last = round(st.frame(t)), round(st.frame(t+seconds+.8))
    for f in range(first,last+1):
        s = max(0,(st.time(f)-t)/seconds)
        head = n*(.55*s+.45*s*s)            # it gathers speed
        lean = 0.
        for i in reversed(range(n)):
            if head <= i:
                lean = 0.
            elif i == n-1:
                lean = touch*min(1,head-i)**1.7
            elif head < i+1:
                lean = touch*(head-i)**1.7
            else:
                lean = min(pi/2,lean+asin(max(-1,min(1,(gap*cos(lean)-thick)/height))))
            if head > i-1:
                _key(st,tiles[i],st.time(f),rotation_euler=(0,lean,turn[i]))
    return tiles, t+seconds


def rock(st, ob, t, foot, *, angle=13, seconds=.9, axis=1):
    """Something standing takes a knock, tips away and rocks back on its feet. foot: height of its centre."""
    home = ob.location.copy()
    for f in range(round(st.frame(t)),round(st.frame(st.at(t)+seconds))+1):
        s = st.time(f)-st.at(t)
        a = radians(angle)*sin(s*tau/.46)*exp(-5.5*s)*min(1,(seconds-s)*6)
        rot = [0,0,0]
        rot[axis] = a
        _key(st,ob,st.time(f),location=home+Vector((sin(a)*foot,0,(cos(a)-1)*foot)),rotation_euler=rot)


def domino(st, mark, t, *, path=None, duration=3, hold=.7, height=None, mats=None, move="rock"):
    """A chain that ends on the mark. path: (x, y) points up to the mark's side, by default an S from the left.
    'rock': the pieces standing there take the knock; or any reveal(): 'cast', 'tiles', 'hinge', 'stand'."""
    x,y,z = mark.root.location
    h = height or mark.height*.62
    left = x-mark.width/2
    path = path or [(left-6*h,y+3.4*h),(left-3.6*h,y-1.1*h),(left-1.5*h,y+.1*h),(left,y)]
    span = duration-hold
    tiles, end = dominoes(st,path,t,seconds=span*.68,height=h,thick=h*.2,wide=h*.52,gap=h*.46,mats=mats,floor=z-mark.height/2)
    if move == "rock":
        for i,(ob,p) in enumerate(zip(mark.letters,mark.paths)):
            rock(st,ob,end+.07*i,_bounds(p)[3]/2*mark.height,angle=13/(1+.7*i),seconds=span*.3)
    else:
        reveal(st,mark,move,end-.02,duration=span*.32+hold,hold=hold)
    return tiles, end
