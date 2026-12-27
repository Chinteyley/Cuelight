"""Objects for the stage. Metres, +Z up, fronts towards -Y. Durations include the hold.

Use Standard / exposure 0 for exact sRGB screen colour. A screen accepts a file or
a numbered sequence ('turn.####.png'). Type and SVG outlines run in isolated uv
Python so Blender needs no add-ons. Shape SVG strokes to filled paths first.
"""
from dataclasses import dataclass
import json
from math import cos, sin, pi, tau, radians, sqrt
from pathlib import Path
import random
import re
import subprocess
import sys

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
    if mode == 'bevel':
        # Keep the type's ink bounds; clamp locally when the stem is very fine.
        while amount and (inset := shape.buffer(-amount)).area < .24*shape.area:
            amount /= 2
        return [rings(inset if amount else shape), amount]
    l,b,r,t = shape.bounds
    if mode == 'flap':
        return [rings(shape.intersection(geo.box(l,z,r,y))) for z,y in ((.009,t),(b,-.009))]
    step = sqrt(shape.area / amount)
    pieces = []
    for i in range(int((r-l)/step)+1):
        for j in range(int((t-b)/step)+1):
            x, z = l+i*step,b+j*step
            cell = shape.intersection(geo.box(x,z,x+step,z+step))
            if cell.area > step**2*.002:
                pieces.append(rings(cell))
    return pieces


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
    else:
        paths, amount = args
        print(json.dumps([_cut(g,op,amount) for g in paths]))
    sys.exit()


import bpy
from mathutils import Vector


def finish(name, color, metal=0., rough=.32, glow=0.):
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
    return m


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


def _screen(path, start):
    path = Path(path)
    token = re.search("#+", path.name)
    first = 1
    if token:
        files = sorted(path.parent.glob(re.sub("#", "[0-9]", path.name)))
        if not files:
            raise FileNotFoundError(path)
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
    shell = metal or finish("Satin titanium", "969597", .82, .36)
    trim = finish("Diamond cut", "d8dbdf", .82, .31)
    black = finish("Ceramic", "080810", .24, .19)
    _plate(st, root, "Band", (0,0,0), (.076,.0083,.160), .0124, shell, .0016)
    _plate(st, root, "Chamfer", (0,-.00387,0), (.075,.00064,.159), .0121, trim, .00029)
    _plate(st, root, "Gasket", (0,-.00416,0), (.0744,.00046,.1584), .0119, black, .0002)
    mat = _screen(st.path(screen), 1 if start is None else st.frame(start))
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
    mat = _screen(st.path(screen), 1 if start is None else st.frame(start))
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


def lift(st, product, rects, t, duration=1.8, *, direction=1, return_at=None, underlay=None):
    """Lift crops of the live display. Rectangles are (left, top, width, height) in fractions."""
    cards = []
    w, h = product.width, product.height
    edge = finish("Porcelain edge", "d7d6db", .3)
    for i, (u,v,du,dv) in enumerate(rects):
        home = Vector(((u+du/2-.5)*w, -.00002, (.5-v-dv/2)*h))
        size = (w*du, 0, h*dv)
        radius = min(w*du, h*dv)*.085
        if underlay:
            # OLED ignores lights. A soft, art-directed occlusion falls across the
            # vacated pixels instead of letting the studio rig relight the UI.
            shade = underlay.copy()
            tree = shade.node_tree
            uv = tree.nodes.new("ShaderNodeTexCoord")
            distance = tree.nodes.new("ShaderNodeVectorMath")
            distance.operation = 'DISTANCE'
            distance.inputs[1].default_value = (.54,.5,0)
            tree.links.new(uv.outputs["UV"],distance.inputs[0])
            ramp = tree.nodes.new("ShaderNodeMapRange")
            ramp.inputs["From Max"].default_value = .5
            ramp.interpolation_type = 'SMOOTHSTEP'
            tree.links.new(distance.outputs["Value"],ramp.inputs[0])
            tree.links.new(ramp.outputs[0],tree.nodes["Principled BSDF"].inputs["Emission Strength"])
            _plate(st, product.glass, "Recess", (home.x, -.00001, home.z), size, 0, shade)
        card = _plate(st, product.glass, "Layer", home, size, radius, product.glass.data.materials[0], crop=(u,v,du,dv))
        _plate(st, card, "Edge", (0,.00129,0), (size[0],.00255,size[2]), radius, edge, .0007)
        rank = (i if direction > 0 else len(rects)-i-1)/len(rects)
        delay = rank**.8*.24
        tip = Vector((direction*(.36-.3*rank), -.84+.7*rank, (.5-v-dv/2)*.35+.15-.25*rank))*w
        keys = [(st.at(t)+(delay+s)*duration,k) for s,k in ((0,0),(.35,1.07),(.58,1))]
        if return_at is not None:
            keys.extend([(st.at(return_at)+s*duration,k) for s,k in ((0,1),(.08,1.04),(.34-delay*.3,0))])
        for time, k in keys:
            if underlay:
                _key(st,ramp.inputs["To Min"],time,default_value=1-.23*k)
            _key(st, card, time, location=home+tip*k, rotation_euler=(.03*k,0,-.29*k*direction))
        cards.append(card)
    return cards


def through(st, product, camera, t, duration=1):
    """Dolly through a stationary screen, revealing the set behind at full bleed."""
    bpy.context.view_layer.update()
    frame = product.glass.matrix_world
    axis = frame.to_quaternion() @ Vector((0,-1,0))
    look = (-axis).to_track_quat('-Z','Y').to_euler()
    start = camera.location.copy()
    time = st.at(t)
    camera.data.clip_start = .0005
    _key(st, camera, time, location=start, rotation_euler=camera.rotation_euler[:])
    for s, d in ((.4,.95),(.7,.15),(.8,.03),(1,-.85)):
        _key(st, camera, time+s*duration, location=frame.translation+axis*d*product.width,
             rotation_euler=look)
    for ob in product.root.children_recursive:
        _key(st, ob, time+.8*duration-1/st.fps, hide_render=False)
        _key(st, ob, time+.8*duration, hide_render=True)


def _compute(op, *args):
    command = ["uv", "run", "--no-project"]
    deps = {"outline": ("uharfbuzz==0.57.0", "fonttools==4.69.1"), "fall": ("pymunk==7.4.0",)}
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
         axes=None, mat=None):
    """Centre the ink on at, one pivot per shaped glyph. Depth and bevel in em-height
    fractions of the visible line. Use newline for stacked lines, axes={'wght': 780}."""
    lines = [_compute("outline", str(st.path(font)), line, axes or {}, tracking)
             for line in (text.splitlines() if text is not None else [None])]
    bounds = [_bounds([line for _,paths in row for line in paths]) for row in lines]
    unit = height/max(b[3] for b in bounds)
    root = _obj(st, text or "Mark", pos=at)
    mat = mat or finish("Enamel", "faf5ed")
    letters, paths = [], []
    for j,(row,(xc,zc,_,_)) in enumerate(zip(lines,bounds)):
        for name, contours in row:
            x,z,_,_ = _bounds(contours)
            pos = ((x-xc)*unit,0,(z-zc)*unit+((len(lines)-1)/2-j)*height*1.04)
            letters.append(_obj(st,name,parent=root,pos=pos))
            paths.append([[(unit*(u-x)/height,unit*(v-z)/height) for u,v in line] for line in contours])
    for ob,(outline,b) in zip(letters, _compute("bevel",paths,min(bevel,depth/2))):
        ink = _outline(st, ob, outline, depth, b, mat)
        ink.scale = (height,)*3
    return Word(root,letters,paths,height,max(b[2] for b in bounds)*unit,depth,mat)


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


def _melt(st, ob, t, length):
    ink = ob.children[0]
    mesh = bpy.data.meshes.new_from_object(ink)
    skin = _obj(st,"Wax",mesh,ob)
    skin.rotation_euler,skin.scale = ink.rotation_euler,ink.scale
    ink.hide_render = True
    skin.shape_key_add(name="Dry")
    key = skin.shape_key_add(name="Molten")
    floor = min(v.co.y for v in mesh.vertices)
    for v in key.data:
        x,y,z = v.co
        drip = .5+.5*cos(21*x+2*sin(9*x))
        v.co = (x*1.24, floor+(y-floor)*.21-.2*drip, z*1.8+.13*drip)
    for u,k in ((0,0),(.16,.04),(.52,1),(.62,.98),(.9,0)):
        _key(st,key,t+length*u,value=k)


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
            data = ob.children[0].data
            for u,k in ((0,data.bevel_depth),(.48,data.bevel_depth+.054),(.76,data.bevel_depth+.018),(1,data.bevel_depth+.027)):
                _key(st,data,start+length*u,bevel_depth=k)
        # u, offset in letter heights, rotation in degrees, non-uniform scale
        if move in ("press","tower"):
            tower = move == "tower"
            poses = [(u,(0,0,bottom*(k-1)),(0,0,0),(1,1,k)) for u,k in
                     ((0,.001),(.16,.025),(.61,1.035 if tower else 1.14),(.8,.975),(1,1))]
        elif move == "inflate":
            poses = [(0,(0,0,-.3),(0,25*d,60*d),(.001,)*3),
                     (.35,(-.07*d,-.12,.18),(15,-14*d,16*wobble),(.87,1.4,1.3)),
                     (.55,(.06*d,.04,-.025),(-5,8*d,0),(1.08,.84,.91)),
                     (.76,(-.015*d,0,.037),(0,-4*d,0),(.98,1.1,1.04))]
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
            poses = [(0,(0,0,0),(0,0,0),(1,)*3),(.9,(0,0,.04),(0,0,0),(.95,1,1.07))]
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
    def strip(a):
        for i in range(n):
            u = i*tau/n
            twist = 3*u+phi+a
            for j in (-1,1):
                radius = size*(.75+j*.22*cos(twist)+.14*sin(3*u+phi+a))
                yield (radius*cos(u),size*(.24*cos(3*u-a)+j*.22*sin(twist)),radius*sin(u))
    faces = [(i,i+1,(i+3)%(2*n),(i+2)%(2*n)) for i in range(0,2*n,2)]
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
    ob.modifiers.new("Gauge","SOLIDIFY").thickness = size*.025
    _rim(ob,size*.011)
    return ob


def morph(st,t,*,at=(0,0,0),size=1,seed=0,direction=1,period=2,mat=None):
    """Rounded cube to corrugated globe. All key shapes share the same closed topology."""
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
    _cycle(st,box,t,period,"((1+cos(p))/2)**3")
    _cycle(st,ribs,t,period,"((1-cos(p))/2)**3")
    return ob


def logo(st,path,*,at=(0,0,0),height=1,depth=.2,bevel=.014,mat=None):
    """Extrude filled SVG artwork with holes, centred on its visual bounds."""
    return word(st,None,path,at=at,height=height,depth=depth,bevel=bevel,mat=mat)


def reveal(st,mark,move,t,*,duration=1.5,hold=.5,seed=0,direction=1):
    """Three logo treatments: 'cast', 'tiles', 'hinge'."""
    return perform(st,mark,{"cast":"press","tiles":"assemble","hinge":"unfold"}[move],
                   t,duration=duration,hold=hold,seed=seed,direction=direction)


def domino(st,mark,t,*,duration=3,hold=.7,seed=0,direction=1,count=26,mat=None):
    """A run approaching the mark from the side. The last tile trips the logo."""
    rng = random.Random(seed)
    h = mark.height*.53
    paint = mat or finish("Domino","ff4926",.28)
    run = _obj(st,"Chain",pos=mark.root.location)
    span = duration-hold
    for i in range(count):
        x = -direction*(mark.width/2 + h*(.62+.44*(count-1-i)))
        hinge = _obj(st,"Toe",parent=run,pos=(x,0,-mark.height/2))
        _plate(st,hinge,"Domino",(-direction*h*.065,0,h/2),(.13*h,.56*h,h),.036*h,paint,.023*h)
        delay = .68*(i/count)**.82
        for u,angle in ((0,0),(.085,28),(.17,72+rng.uniform(-1,1)),(.21,64)):
            _key(st,hinge,st.at(t)+span*(u+delay),rotation_euler=(0,direction*radians(angle),0))
    reveal(st,mark,"cast",st.at(t)+.74*span,duration=.26*span+hold,hold=hold,seed=seed,direction=direction)
    return run
