"""Cue-sized practical effects. fx.stars(st, "hit", place=(0,0,1), size=1.2, amount=9).

place is a world point, size a uniform multiplier, amount a count, palette a sequence
of sRGB hex colours. duration is in seconds. All motion is baked into the scene.
"""
from math import atan2, cos, sin, pi, tau, sqrt, ceil
from random import Random

import bpy
import bmesh
from mathutils import Vector

CANDY = ("ff505b", "ffbd19", "21deba", "8165fc", "ff86bd")
CREAM = ("fff2cb", "ffe6bd", "fff9e5")
GOLD = ("ffbd14", "fff175", "ff8123")
WATER = ("27d6ff", "66edff", "52a5ff")
GUESTS = ("f6e3c2", "e9b265", "b9bac4", "a77555")


def _key(obj, frame, **pose):
    for prop, value in pose.items():
        if prop == "scale" and isinstance(value, (int, float)):
            value = (value,) * 3
        setattr(obj, prop, value)
        obj.keyframe_insert(prop, frame=frame)


def _mesh(name, verts, faces, bevel=0):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    if bevel:
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=4, profile=.5, affect='EDGES')
        bm.to_mesh(mesh)
        bm.free()
    mesh.shade_smooth()
    return mesh


def _solid(outline, half, bevel):
    n = len(outline)
    verts = [(x, y, z) for z in (-half, half) for x, y in outline]
    faces = [tuple(reversed(range(n))), tuple(range(n, 2*n))]
    faces.extend((i, (i+1)%n, (i+1)%n+n, i+n) for i in range(n))
    return _mesh("Candy", verts, faces, bevel)


def _lathe(profile, n=32, deform=None):
    verts, faces = [], []
    for j, (radius, z) in enumerate(profile):
        for i in range(n):
            a = tau*i/n
            r, h = deform(a, radius, z) if deform else (radius, z)
            verts.append((cos(a)*r, sin(a)*r, h))
            if j:
                k, l = (j-1)*n+i, (j-1)*n+(i+1)%n
                faces.append((k, l, l+n, k+n))
    faces.extend([tuple(reversed(range(n))), tuple(range(len(verts)-n, len(verts)))])
    return _mesh("Turned", verts, faces)


def _rgba(hexcode):
    return tuple((v/255)**2.2 for v in bytes.fromhex(hexcode.lstrip('#'))) + (1,)


def _paint(hexcode, glow=0, metal=0, rough=.34):
    name = f"FX {hexcode} {glow} {metal} {rough}"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bs = mat.node_tree.nodes.get("Principled BSDF").inputs
    rgba = _rgba(hexcode)
    mat.diffuse_color = bs["Base Color"].default_value = rgba
    bs["Roughness"].default_value = rough
    bs["Metallic"].default_value = metal
    bs["Emission Color"].default_value = rgba
    bs["Emission Strength"].default_value = glow
    return mat


class _FX:
    def __init__(self, st, t, place=(0, 0, 0), size=1, palette=CANDY, amount=1, seed=0, duration=1):
        self.st, self.rng, self.palette, self.amount = st, Random(seed), palette, amount
        self.start, self.span = st.frame(t), duration*st.fps
        self.cache = {}
        self.root = st.link(bpy.data.objects.new("FX", None))
        self.root.location, self.root.scale = place, (size,)*3

    def at(self, u):
        return self.start + self.span*u

    def make(self, name, data=None, pos=(0, 0, 0), scale=1, parent=None):
        obj = self.st.link(bpy.data.objects.new(name, data), parent or self.root)
        obj.location = pos
        obj.scale = (scale,)*3 if isinstance(scale, (float, int)) else scale
        return obj

    def part(self, shape, color=None, *, glow=0, metal=0, rough=.34, **kwargs):
        color = color or self.rng.choice(self.palette)
        key = (shape, color, glow, metal, rough)
        if key not in self.cache:
            if shape == "ball":
                data = _lathe([(cos(i*pi/16), sin(i*pi/16)) for i in range(-8, 9)])
            elif shape == "box":
                data = _solid([(-1,-1), (1,-1), (1,1), (-1,1)], 1, .19)
            elif shape == "star":
                data = _solid([(cos(a*pi/5)*r, sin(a*pi/5)*r)
                               for a in range(10) for r in [1 if a%2 == 0 else .54]], .2, .095)
            else:
                data = shape.copy() if shape.materials else shape
                data.materials.clear()
            data.materials.append(_paint(color, glow, metal, rough))
            self.cache[key] = data
        return self.make(self.cache[key].name, self.cache[key], **kwargs)

    def line(self, points, radius, color, glow=0, parent=None, smooth=True):
        curve = bpy.data.curves.new("Ribbon", "CURVE")
        curve.dimensions, curve.bevel_depth, curve.bevel_resolution = '3D', radius, 3
        curve.use_fill_caps = True
        path = curve.splines.new('BEZIER' if smooth else 'POLY')
        if smooth:
            path.bezier_points.add(len(points)-1)
            for p, xyz in zip(path.bezier_points, points):
                p.co = xyz
                p.handle_left_type = p.handle_right_type = 'AUTO'
        else:
            path.points.add(len(points)-1)
            for p, xyz in zip(path.points, points):
                p.co = (*xyz, 1)
        curve.materials.append(_paint(color, glow))
        return self.make("Ribbon", curve, parent=parent)


def _spectators(f, cast):
    """Freeze the owner's rig once. Split at the sleeve seams for independent arm timing."""
    with bpy.data.libraries.load(str(cast)) as (_, data):
        data.collections = ["hero"]
    group = data.collections[0]
    f.st.scene.collection.children.link(group)
    rig = next(o for o in group.objects if o.type == "ARMATURE")
    rig.scale = (1,)*3
    rig.pose.bones["face"]["big_smile"] = .82
    parts = {"body": [], "head": [], "L": [], "R": [], "paw.L": [], "paw.R": []}
    for o in group.objects:
        if o.type != "MESH":
            continue
        name = o.name.split("/")[-1]
        side = "body"
        if name.startswith("Sleeve."):
            side = name.split(".")[1]
        elif name.startswith(("Hand.", "Paw pads.")):
            side = "paw."+name.split(".")[1]
        if o.parent_type == "BONE":
            side = "head"
        parts[side].append(o)
        for mod in o.modifiers:
            if mod.type == 'SUBSURF':
                mod.show_viewport = False
        budget = 2200 if name.startswith("Head") else 280 if name.startswith(("Ear.", "Suit", "Overalls", "Eye.", "Nose", "Hand.")) else 115
        o.modifiers.new("Seats", 'DECIMATE').ratio = min(1, budget/len(o.data.polygons))
    graph = bpy.context.evaluated_depsgraph_get()
    samples = {}
    for side, objects in parts.items():
        bone = {"body":"root", "head":"head", "L":"upper_arm.L", "R":"upper_arm.R",
                "paw.L":"hand.L", "paw.R":"hand.R"}[side]
        origin = rig.pose.bones[bone].head.copy()
        verts, faces, paints, slots = [], [], [], []
        for o in objects:
            obj = o.evaluated_get(graph)
            me = obj.to_mesh()
            start = len(verts)
            verts.extend(obj.matrix_world @ v.co - origin for v in me.vertices)
            indices = []
            for mat in me.materials:
                if mat not in paints:
                    paints.append(mat)
                indices.append(paints.index(mat))
            for p in me.polygons:
                faces.append(tuple(start+i for i in p.vertices))
                slots.append(indices[p.material_index])
            obj.to_mesh_clear()
        if side[-1] in ("L","R"):
            # Align the sleeve with +Z so a long reach doesn't enlarge the paw.
            wrist = rig.pose.bones["hand."+side[-1]].head
            axis = wrist-rig.pose.bones["upper_arm."+side[-1]].head
            turn = axis.rotation_difference(Vector((0,0,1)))
            verts = [turn @ v for v in verts]
            if len(side)==1:
                verts = [(v.x,v.y,v.z/axis.length) for v in verts]
        mesh = _mesh("Cheer "+side, verts, faces)
        for mat in paints:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set("material_index", slots)
        samples[side] = (mesh, origin)
    f.st.scene.collection.children.unlink(group)
    for index,color in enumerate(f.palette):
        variant = {}
        for side, (mesh, origin) in samples.items():
            copy = mesh.copy()
            for i, mat in enumerate(copy.materials):
                if "/fur" in mat.name or "/face" in mat.name:
                    copy.materials[i] = _paint(color,rough=.57)
                elif "/suit" in mat.name:
                    copy.materials[i] = _paint(("258d76","2781d6","ff9820","2acc9a","8854ff")[index%5])
                elif "/shirt" in mat.name:
                    copy.materials[i] = _paint(("ceffce","a3dfff","ffe9c0","a8ffdf","ebc8ff")[index%5])
            variant[side] = (copy, origin)
        yield variant


def crowd(st, t, *, amount=240, duration=5, columns=16, mode="wave", carry=None,
          surf=None, cast=None, palette=GUESTS, **opts):
    """Cheer on the film beat. mode='part' opens an aisle. palette colours the fur.

    carry accepts a prop or a standing actor at the origin, turned face-up for
    the ride. surf is a sequence of local (x,y) marks, visited at equal intervals.
    """
    f = _FX(st, t, amount=amount, duration=duration, palette=palette, **opts)
    if cast is None:
        from .actor import CAST
        cast = CAST
    cast = st.path(cast)
    variants = list(_spectators(f, cast))
    rng = f.rng
    rows = ceil(amount/columns)
    stride = .965
    edge = (rows-1)*stride/2
    route = [Vector(p) for p in (surf or ((0,-edge),(0,edge)))]
    beat = st.clock.beat

    def path(u):
        p = u*(len(route)-1)
        j = min(int(p),len(route)-2)
        return route[j].lerp(route[j+1],p-j)

    def pump(u):
        return (.5+.5*cos(tau*u*duration/beat))**2

    if carry is not None:
        board = f.make("Surf")
        rider = getattr(carry,"rig",carry)
        rider.parent = board
        if rider.type == 'ARMATURE':
            back = f.make("Face up",pos=(0,-1,.43),parent=board)
            back.rotation_euler.x = -pi/2
            rider.parent = back
        for j in range(round(f.span)+1):
            u = j/round(f.span)
            p = path(u)
            _key(board,f.at(u),location=(*p,2.27+.14*pump(u)),
                 rotation_euler=(.065*sin(7*pi*u),.11*cos(9*pi*u),.24*sin(3*pi*u)))

    ticks = ceil(duration/beat*4)
    for i in range(amount):
        row, col = divmod(i, columns)
        variant = rng.choice(variants)
        x = (col-(columns-1)/2 + .47*(row%2-.5) + rng.uniform(-.07,.07))*1.265
        y = row*stride-edge + rng.uniform(-.115,.115)+.18*sin(.76*x+row*.26)
        size = rng.uniform(.84, 1.04)
        body = f.make("Fan", variant["body"][0], (x,y,0), size)
        mesh, neck = variant["head"]
        head = f.make("Look up", mesh, neck, parent=body)
        yaw = atan2(-x,y+edge+5)+rng.uniform(-.22,.22)
        nod, tilt = rng.uniform(-.47,-.25), rng.uniform(-.18,.18)
        crest = .13+.74*(col+.5)/columns+.012*y+rng.uniform(-.012,.012)
        delay = rng.uniform(-.07,.07)*beat/duration
        arms = []
        for s, sign in (("L",1), ("R",-1)):
            mesh, shoulder = variant[s]
            arm = f.make("Cheer", mesh, shoulder, parent=body)
            paw = f.make("Paw",variant["paw."+s][0],parent=body)
            arms.append((arm,paw,sign,rng.uniform(-.12,.12)))
        lift = rng.uniform(.43,.68)
        side = 1 if x>0 else -1
        for j in range(ticks+1):
            u = j*beat/(4*duration) if j<ticks else 1
            bounce = pump(u-delay)
            wave = .5+.5*cos(pi*min(1,abs(u-crest)*10))
            phase = u-(row+.5)/rows
            step = max(0,min(1,(phase+.21)*8,(.29-phase)*8)) if mode=="part" else 0
            delta = path(u)-Vector((x,y))
            support = max(0,min(1,(2-delta.length)*1.28)) if carry is not None else 0
            height = .12*bounce + lift*wave*(1-support)+.23*support
            lean = .065*sin(j*pi/4+tilt*9)
            _key(body,f.at(u),location=(x+step*side*1.35,y,height),
                 rotation_euler=(0,lean,yaw-.55*side*step))
            _key(head,f.at(u),rotation_euler=(nod-.2*wave-.19*support-.06*bounce,tilt-lean,.12*sin(j*.39)))
            for arm,paw,sign,late in arms:
                reach = min(1,bounce+.81*wave+.21+late)
                ray = Vector((sign*(.34-.085*reach+late*.3),-.49-.08*reach,.39+.55*reach))
                if support:
                    # Only the nearer paw crosses inwards. The outer one keeps cheering.
                    local_x = (delta.x*cos(yaw)+delta.y*sin(yaw))/size
                    contact = support*max(0,min(1,1.4-abs(local_x-sign*.54)))
                    ray.x += contact*max(-.32,min(.32,local_x-sign*.54))
                    ray.z += contact*((2.27+.14*pump(u)-height)/size-arm.location.z-.15-ray.z)
                rot = ray.to_track_quat('Z','Y').to_euler()
                _key(arm,f.at(u),rotation_euler=rot,scale=(1,1,ray.length))
                _key(paw,f.at(u),location=arm.location+ray,rotation_euler=rot)
    return f.root


def _swipe(f, obj, start, length, tail=.46):
    """Grow from the leading tip, then chase it with the trailing tip."""
    path = obj.data
    _key(path, f.at(start), bevel_factor_end=0.)
    _key(path, f.at(start+length*(1-tail)), bevel_factor_end=1.)
    _key(path, f.at(start+length*tail), bevel_factor_start=0.)
    _key(path, f.at(start+length), bevel_factor_start=1.)


def burger(st, t, *, duration=4, amount=56,
           palette=("ed872c","72c51c","73311e","ffbf05","ed2b19","fff4c7"), **opts):
    """Brioche, lettuce, patty, cheddar, tomato, mayo. amount counts sesame seeds."""
    f = _FX(st,t,palette=palette,amount=amount,duration=duration,**opts)
    bun, green, beef, cheese, red, mayo = (palette[i%len(palette)] for i in range(6))
    bottom, leaf, patty, melt, tomato, sauce, top = layers = [
        f.make(name) for name in ("Base","Lettuce","Grill","Cheddar","Tomato","Sauce","Crown")]
    f.part(_lathe([(.62,0),(.86,.01),(.95,.046),(1,.14),(.998,.225),(.97,.27),(.85,.29)],64),
           bun, parent=bottom)
    for i in range(2):
        def frill(a,r,z):
            wave = sin(11*a+2*i)+.51*sin(19*a-i)+.32*cos(26*a)
            return r*(1+.046*wave), z+r**4*(.039*wave+.022*i)
        f.part(_lathe([(.2,0),(.88,0),(1.06,.013),(1.08,.042),(1.06,.075),(.85,.1),(.2,.1)],
                      160,frill), green if i else "589921",parent=leaf)
    def sear(a,r,z):
        bumps = .022*sin(13*a+5*z)+.018*cos(23*a-11*z)+.008*sin(42*a+15*z)
        return r*(1+bumps), z+.37*bumps
    f.part(_lathe([(.75,0),(.9,.006),(.985,.035),(1.018,.105),(1.01,.18),
                   (.982,.23),(.87,.27)],144,sear),beef,rough=.56,parent=patty)
    def drape(a,r,z):
        radius = r/(cos(a)**14+sin(a)**14)**(1/14)
        return radius, z-5.2*max(0,radius-.984)**2
    f.part(_lathe([(.45,0),(.67,0),(.74,0),(.8,0),(.86,0),(.902,.01),(.91,.042),
                   (.897,.07),(.85,.08),(.82,.08),(.79,.08),(.76,.08),(.73,.08),(.69,.08),(.62,.08)],
                  128,drape),cheese,parent=melt,rough=.25)
    for a in (-1.45,.66,2.75):
        f.part(_lathe([(.42,0),(.512,0),(.556,.039),(.55,.122),(.505,.158),(.25,.16)],56),
               red,pos=(.46*cos(a),.46*sin(a),0),parent=tomato,rough=.23)
    def drip(a,r,z):
        return r+.024*cos(13*a), z-max(0,-cos(7*a))**6*max(0,1-z*7)*.114
    f.part(_lathe([(.6,.012),(.906,0),(.967,.03),(.967,.085),(.93,.116),(.84,.13)],120,drip),
           mayo,parent=sauce)
    f.part(_lathe([(.61,0),(.89,.007),(.983,.038),(1.014,.093),(1.01,.17)]+
                  [(cos(i*pi/40),.17+.5*sin(i*pi/40)) for i in range(1,21)],88),bun,parent=top)
    for i in range(amount):
        a = i*2.39996+f.rng.uniform(-.16,.16)
        r = .91*sqrt((i+.4)/amount)
        seed = f.part("ball",mayo,pos=(r*cos(a),r*sin(a),.17+.50*sqrt(1-r*r)+.009),
                      scale=(.029,.061,.018),parent=top)
        rot = Vector((r*cos(a),r*sin(a),2*sqrt(1-r*r))).to_track_quat('Z','Y').to_euler()
        rot.rotate_axis('Z',f.rng.uniform(0,pi))
        seed.rotation_euler = rot
    # Each landing compresses everything underneath. Heights add up so the seams stay shut.
    levels = (0,.268,.36,.61,.677,.81,.899)
    landings = (5,18,31,40,49,56,68)
    for i, (obj, z, hit) in enumerate(zip(layers, levels, landings)):
        sign = (-1)**i
        spin = .35 if obj == melt else f.rng.uniform(-.22,.22)
        for tick, h, tilt in ((-14,4,.56),(-7,2.72,.33),(-3,1.29,.17),(-1,.46,.068)):
            _key(obj,f.at((hit+tick)/96),location=(tilt*sign*.6,0,z+h),scale=1,
                 rotation_euler=(.5*tilt,tilt*sign,spin+tilt*1.3))
        for j in range(i,len(layers)):
            weight = (1,.55,1,.37,.64,.36,1.08)[j]
            for tick, compression in ((0,0),(1,.175),(3,-.055),(5,.018),(7,0)):
                c = compression*weight
                _key(obj,f.at((landings[j]+tick)/96),location=(0,0,z*(1-c)),
                     rotation_euler=(0,0,spin),scale=(1+c*.44,1+c*.44,1-c))
    for i in range(3):
        start = (.769,.722,.811)[i]
        for j in range(5):
            puff = f.part("ball","fff3ce",glow=.45,rough=.86)
            x = .44*(i-1)+(.062,-.052,0,.09,.15)[j]
            r = (.068,.103,.122,.06,.034)[j]
            for u,k in ((0,0),(.22,.78),(.54,1),(.84,.56),(1,0)):
                _key(puff,f.at(start+.014*j+.18*u),scale=(k*r,k*r,k*r*1.22),
                     location=(x+.084*sin(5*u+i),.06,1.51+.87*u+.053*j))
    return f.root


def dust(st,t,*,amount=19,palette=CREAM,**opts):
    """A low rolling ring. Set amount to 1–4 for a footfall."""
    f = _FX(st,t,palette=palette,**opts)
    for i in range(amount):
        a = tau*(i+f.rng.uniform(-.24,.24))/amount
        radius = f.rng.uniform(.84,1.32)
        r = f.rng.uniform(.14,.32)
        end = f.rng.uniform(.53,1)
        for dx, dy, k in ((0,0,1),(.15,.05,.63),(-.12,-.06,.58)):
            cloud = f.part("ball",rough=.72)
            for u, d, s, h in ((-.01,0,0,0),(.06,.42,.85,.36),(.22,.77,1,.64),(.52,.96,.59,.86),(1,1.18,0,1.7)):
                _key(cloud,f.at(u*end),scale=(s*r*k*1.24,s*r*k,s*r*k),
                     location=(d*radius*cos(a)+dx,d*radius*sin(a)+dy,h*r*k))
    return f.root


def shockwave(st,t,*,amount=2,palette=CREAM,duration=.6,**opts):
    f = _FX(st,t,palette=palette,duration=duration,**opts)
    for i in range(amount):
        ring = f.line([(cos(j*tau/32),sin(j*tau/32),0) for j in range(32)],.045,f.rng.choice(palette),1)
        ring.data.splines[0].use_cyclic_u = True
        ring.location.z = .063
        for u,d,r in ((0,0,.08),(.13,.78,.072),(.4,1.35,.03),(.8,1.68,0)):
            _key(ring,f.at(u+i*.28/amount),scale=(d,d,1))
            _key(ring.data,f.at(u+i*.28/amount),bevel_depth=r)
    return f.root


def crack(st,t,*,amount=8,palette=("602636","853334"),duration=.85,**opts):
    f = _FX(st,t,palette=palette,duration=duration,**opts)
    for i in range(amount):
        a = tau*i/amount
        points = [(0,0,.009)]
        for j in range(1,7):
            r = j*f.rng.uniform(.188,.221)
            b = a+f.rng.uniform(-.21,.21)
            points.append((r*cos(b),r*sin(b),.009))
        line = f.line(points,.029,f.rng.choice(palette),smooth=False)
        for j,p in enumerate(line.data.splines[0].points):
            p.radius = 1.38-.22*j
        _swipe(f,line,0,1,.92)
    return f.root


def _burst(f, amount, shape):
    rng = f.rng
    for i in range(amount):
        a = tau*(i+rng.random())/amount
        obj = f.part(shape, glow=.24 if shape=="star" else 1.4,metal=.12)
        h = rng.uniform(.09,.215)
        dy = rng.uniform(-.58,.58)
        life = rng.uniform(.55,1)
        far = rng.uniform(1.18,1.85)
        spin = rng.uniform(-4,4)
        for u, radius, width in ((-.01,.1,0),(.08,.42,1.14),(.27,.71,1),(.62,.91,.62),(1,1,0)):
            pos = (far*radius*cos(a),dy*radius,far*radius*sin(a)-.55*u*u)
            if shape=="star":
                scale, rot = h*width, (pi/2,u*spin,a*.16)
            else:
                scale, rot = (h*width*.14,h*width*.14,h*width*1.56),(0,pi/2-a,0)
            _key(obj,f.at(u*life),location=pos,scale=scale,rotation_euler=rot)
    return f.root


def stars(st,t,*,amount=13,palette=GOLD,**opts):
    return _burst(_FX(st,t,palette=palette,**opts),amount,"star")


def sparks(st,t,*,amount=26,palette=GOLD,duration=.57,**opts):
    return _burst(_FX(st,t,palette=palette,duration=duration,**opts),amount,"ball")


def speed_lines(st,t,*,amount=18,palette=CREAM,duration=.38,**opts):
    """Radial action lines in the XZ plane. Rotate the returned empty to face the lens."""
    f = _FX(st,t,palette=palette,duration=duration,**opts)
    for i in range(amount):
        a = tau*(i+f.rng.random())/amount
        r = f.rng.uniform(.64,1.15)
        ray = f.line([(d*cos(a),0,d*sin(a)) for d in (r,1.8,2.85)],.026,f.rng.choice(palette),1)
        ray.data.splines[0].bezier_points[0].radius = .04
        _swipe(f,ray,f.rng.random()*.24,.76,.52)
    return f.root


def _flutter(f,amount,kind):
    rng = f.rng
    for i in range(amount):
        x,y = rng.uniform(-2,2),rng.uniform(-1.3,1.3)
        phase, speed = rng.random()*tau,rng.uniform(7,14)
        start = rng.random()*.49
        scale = {"snow":(.038,)*3,"petal":(.059,.107,.024),"paper":(.039,.088,.008)}[kind]
        obj = f.part("box" if kind=="paper" else "ball")
        for j in range(21):
            u = j/20
            a = phase+u*speed
            flap = sin(a)
            # As the strip goes edge-on it drops faster, then sails sideways broadside.
            h = 3.48*(1-u)+.07*(sin(2*a)-sin(2*phase))
            pos = (x+.24*flap+.49*u,y+.16*cos(a),h)
            k = min(1,j,20-j)
            _key(obj,f.at(start+.51*u),location=pos,scale=tuple(k*s for s in scale),
                 rotation_euler=(1.36*cos(a),.72*flap,phase+u*4))
    return f.root


def confetti(st,t,*,amount=94,duration=2,**opts):
    return _flutter(_FX(st,t,duration=duration,**opts),amount,"paper")


def petals(st,t,*,amount=40,duration=2.7,palette=("ff4268","ffa4b0","ffdfdc"),**opts):
    return _flutter(_FX(st,t,duration=duration,palette=palette,**opts),amount,"petal")


def snow(st,t,*,amount=120,duration=3,palette=("ffffff","d8faff"),**opts):
    return _flutter(_FX(st,t,duration=duration,palette=palette,**opts),amount,"snow")


def balloons(st,t,*,amount=12,duration=2,**opts):
    f = _FX(st,t,duration=duration,**opts)
    rng = f.rng
    latex = _lathe([(cos(i*pi/32)*(1+.19*sin(i*pi/32)),1.25*sin(i*pi/32)) for i in range(-16,17)])
    for i in range(amount):
        balloon = f.make("Helium")
        col = rng.choice(f.palette)
        f.part(latex,col,parent=balloon,rough=.21)
        f.part("ball",col,pos=(0,0,-1.28),scale=(.13,.13,.15),parent=balloon)
        f.line([(0,0,-1.34),(.17,0,-2.2),(-.14,0,-3.2),(.12,0,-4.2)],.022,"fff6e4",parent=balloon)
        x,y = rng.uniform(-1.86,1.86),rng.uniform(-1.3,1.3)
        start,scale = rng.random()*.39,rng.uniform(.21,.38)
        for j in range(11):
            u=j/10
            _key(balloon,f.at(start+.61*u),location=(x+.18*sin(7*u+i),y,.04+3.9*u),
                 scale=min(1,j,10-j)*scale,rotation_euler=(.1*sin(9*u),.17*cos(7*u+i),0))
    return f.root


def parcels(st,t,*,amount=18,duration=1.5,**opts):
    f = _FX(st,t,duration=duration,**opts)
    rng = f.rng
    for i in range(amount):
        pack = f.make("Special delivery")
        f.part("box",parent=pack)
        for dims in ((.148,1.01,1.013),(1.01,.148,1.017)):
            f.part("box","fff6d3",parent=pack,scale=dims)
        for sign in (-1,1):
            f.line([(0,0,1.07),(.42*sign,0,1.48),(.58*sign,0,1.23),(0,0,1.07)],.075,"fff6d3",parent=pack)
        x,y = rng.uniform(-1.91,1.91),rng.uniform(-1.19,1.29)
        start,scale = rng.random()*.48,rng.uniform(.13,.33)
        for u,z,spin in ((0,4,1),(.21,2.95,.55),(.31,1.4,.23),(.36,0,0),(.407,.36,-.16),(.47,0,0),(.52,0,0)):
            _key(pack,f.at(start+u),scale=0 if u in (0,.52) else scale,
                 location=(x+spin,y,z+scale),rotation_euler=(spin*2,spin,i+spin*3))
    return f.root


def _colliders(f, onto, frames):
    """Sample animation after contacts and acting. Use rounded hulls on the rig, never its render mesh."""
    if onto is None:
        return []
    st = f.st
    rig = getattr(onto, "rig", onto)
    shapes = []
    if rig.type == 'ARMATURE':
        for bone,center,radii in (
            ("head",(0,.41,0),(.632,.48,.54)),
            ("chest",(0,-.04,0),(.43,.32,.37)),
            ("hips",(0,0,0),(.41,.3,.35)),
            ("hand.L",(0,.09,0),(.143,.17,.13)),
            ("hand.R",(0,.09,0),(.143,.17,.13)),
        ):
            mesh = _lathe([(cos(i*pi/12),sin(i*pi/12)) for i in range(-6,7)],20)
            for v in mesh.vertices:
                v.co = Vector(center)+v.co*Vector(radii)
            shapes.append((mesh,bone,[]))
    else:
        shapes.append((rig.data,None,[]))
    previous = st.scene.frame_current
    for i in range(frames):
        frame = f.start+i
        st.scene.frame_set(int(frame),subframe=frame-int(frame))
        local = f.root.matrix_world.inverted() @ rig.matrix_world
        for mesh,bone,track in shapes:
            track.append((local @ rig.pose.bones[bone].matrix if bone else local).decompose())
    st.scene.frame_set(previous)
    return shapes


def _simulate(f, coins, onto, height):
    # A private world lets multiple pours start at unrelated cues without stepping the film's physics.
    frames = round(f.span)+1
    shapes = _colliders(f,onto,frames)
    sim = bpy.data.scenes.new("Coin tray")
    sim.render.fps = f.st.fps
    sim.frame_end = frames
    sim.gravity.z = -16
    layer = sim.view_layers[0]
    base = _solid([(-12,-12),(12,-12),(12,12),(-12,12)],.1,0)
    def proxy(data):
        obj = bpy.data.objects.new("Collider",data)
        sim.collection.objects.link(obj)
        return obj
    plane = proxy(base)
    plane.location.z = -.1
    passive = [plane]
    for mesh,_,track in shapes:
        obj = proxy(mesh)
        obj.rotation_mode = 'QUATERNION'
        for i,(loc,rot,scale) in enumerate(track):
            _key(obj,i+1,location=loc,rotation_quaternion=rot,scale=scale)
        passive.append(obj)
    active = []
    rng = f.rng
    for i,coin in enumerate(coins):
        obj = proxy(coin.data)
        x,y,z = i%6, (i//6)%6, i//36
        obj.location = ((x-2.5)*.265+rng.uniform(-.02,.02),(y-2.5)*.265+rng.uniform(-.02,.02),
                        height+z*.32+rng.uniform(0,.08))
        obj.rotation_euler = (rng.uniform(-1,1),rng.uniform(-1,1),rng.random()*tau)
        active.append(obj)
    poses = []
    with bpy.context.temp_override(scene=sim,view_layer=layer):
        layer.update()
        for batch,kind in ((passive,'PASSIVE'),(active,'ACTIVE')):
            with bpy.context.temp_override(selected_objects=batch,active_object=batch[0],object=batch[0]):
                bpy.ops.rigidbody.objects_add(type=kind)
            for obj in batch:
                rb = obj.rigid_body
                rb.collision_shape = 'CYLINDER' if kind=='ACTIVE' else 'BOX' if obj==plane else 'CONVEX_HULL'
                rb.use_margin,rb.collision_margin = True,.002
                rb.friction,rb.restitution = .34,.42
                rb.kinematic = kind=='PASSIVE' and obj!=plane
        sim.rigidbody_world.substeps_per_frame = 12
        sim.rigidbody_world.point_cache.frame_end = frames
        for frame in range(1,frames+1):
            sim.frame_set(frame)
            poses.append([(obj.evaluated_get(layer.depsgraph).matrix_world.translation.copy(),
                           obj.evaluated_get(layer.depsgraph).matrix_world.to_quaternion()) for obj in active])
    bpy.data.batch_remove(ids=[sim,*active,*passive,base])
    for i,coin in enumerate(coins):
        coin.rotation_mode = 'QUATERNION'
        _key(coin,f.start-1,scale=0)
        _key(coin,f.start,scale=1)
        previous = None
        for j,pose in enumerate(poses):
            loc,rot = pose[i]
            if previous and previous.dot(rot)<0:
                rot.negate()
            previous = rot
            _key(coin,f.start+j,location=loc,rotation_quaternion=rot)
        _key(coin,f.at(.91),scale=1)
        _key(coin,f.at(1),scale=0)


def coins(st,t,*,amount=200,palette=("ffac09","ffcf2e"),duration=2.5,onto=None,height=3.1,**opts):
    """Bullet bake onto a stage actor or convex mesh. place is the centre of the catching floor."""
    f = _FX(st,t,palette=palette,duration=duration,**opts)
    disc = _lathe([(.072,-.018),(.078,-.023),(.097,-.023),(.104,-.015),(.104,.015),
                   (.097,.023),(.078,.023),(.072,.018)],28)
    pile = []
    for _ in range(amount):
        coin = f.part(disc,metal=.59,rough=.24)
        f.part("star","fff185",metal=.45,scale=(.063,.063,.11),parent=coin)
        pile.append(coin)
    st.later(lambda: _simulate(f,pile,onto,height),40)
    return f.root


def lightning(st,t,*,amount=3,palette=("fffef2","54d8ff"),duration=.55,**opts):
    f = _FX(st,t,palette=palette,duration=duration,**opts)
    for i in range(amount):
        points = [(f.rng.uniform(-.42,.42),0,3.4-j*.33) for j in range(10)]+[(0,0,0)]
        fork = points[4:5]+[(.55,0,1.58),(.39,0,1.31),(1,0,.66)]
        for path,r,col in ((points,.058,palette[0]),(fork,.026,palette[-1])):
            bolt = f.line(path,r,col,4,smooth=False)
            for u,k in ((0,0),(.16,1),(.49,.92),(.72,0)):
                _key(bolt.data,f.at((i+u)/amount),bevel_depth=r*k)
    return f.root


def _comet(f,path,width,color,start,lag):
    """Bake a sliding window of the path, so the tapered end follows the tip in time, not distance."""
    # Blender does not recalculate automatic Bézier handles when evaluating keyed coordinates.
    n = 16
    line = f.line([path[0]]*(n+1),width,color,1.9,smooth=False)
    spline = line.data.splines[0]
    spline.type = 'NURBS'
    spline.order_u, spline.use_endpoint_u = 4, True
    points = spline.points
    for j,p in enumerate(points):
        p.radius = (j/n)**.86*(.43 if j==n else 1)
    last = len(path)-1
    for i in range(last+lag+1):
        for j,p in enumerate(points):
            t = min(last,max(0,i-lag*(1-j/n)))
            k = min(last-1,int(t))
            _key(p,start+i,co=(*path[k].lerp(path[k+1],t-k),1))
        _key(line.data,start+i,bevel_depth=width*min(1,i/2,(last+lag-i)/lag))


def swirl(st,t,*,amount=3,palette=("ffae0b","fff3a2","ff628f"),duration=1.25,**opts):
    f = _FX(st,t,palette=palette,duration=duration,**opts)
    n = max(2,round(f.span*.77))
    glint = _solid([(cos(i*pi/4)*r,sin(i*pi/4)*r) for i in range(8)
                    for r in [1 if i%2==0 else .29]],.09,.045)
    for i in range(amount):
        phase = i*tau/amount
        points = []
        for j in range(n+1):
            u = j/n
            a = phase+u*9.8
            r = .43+.91*sin(u*pi)
            points.append(Vector((r*cos(a),r*sin(a),2.73*u)))
        _comet(f,points,.061,palette[i%len(palette)],f.start,max(2,round(f.span*.23)))
        for j in range(1,n):
            size = f.rng.uniform(.025,.068) if j%3 else .164
            obj = f.part(glint if not j%3 else "ball",glow=2.2)
            drift = Vector((f.rng.uniform(-.31,.31),-.1,f.rng.uniform(.22,.57)))
            for delta,k in ((-.04,0),(.024,1),(.095,.68),(.2,0)):
                _key(obj,f.start+j+delta*f.span,location=points[j]+drift*(delta*5),
                     scale=(k*size,k*size*1.35,k*size),rotation_euler=(1.57,delta*6,0))
    return f.root


def trail(st,t,*,target,amount=3,palette=WATER,duration=1,**opts):
    """Trace a moving object's world-space path. place offsets the trail from its centre."""
    f = _FX(st,t,duration=duration,**opts)
    def trace():
        frames = max(1,round(f.span))
        previous = st.scene.frame_current
        path = []
        for i in range(frames+1):
            frame = f.start+i
            st.scene.frame_set(int(frame),subframe=frame-int(frame))
            path.append(target.matrix_world.translation.copy()/f.root.scale.x)
        st.scene.frame_set(previous)
        for i in range(amount):
            phase = tau*i/amount
            arc = [p+Vector((.05*sin(j*.4+phase),.12*cos(j*.4+phase),.15*sin(j*.4+phase)))
                   for j,p in enumerate(path)]
            _comet(f,arc,.085/(1+.46*i),palette[i%len(palette)],f.start,
                   max(2,round(st.fps*(.39-.13*i/amount))))
    st.later(trace,40)
    return f.root


def _toon(palette):
    """A fixed illustrated key keeps the hot edge readable even in a dark set."""
    mat = bpy.data.materials.new("Cel")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    normal = nodes.new("ShaderNodeNewGeometry")
    dot = nodes.new("ShaderNodeVectorMath")
    dot.operation = 'DOT_PRODUCT'
    dot.inputs[1].default_value = (-.43,-.48,.76)
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = 'CONSTANT'
    stops = ramp.color_ramp.elements
    stops[0].color = _rgba(palette[0])
    stops[1].position = .83
    stops[1].color = _rgba(palette[-1])
    for i,color in enumerate(palette[1:-1],1):
        stops.new(.83*i/(len(palette)-1)).color = _rgba(color)
    shader = nodes.new("ShaderNodeEmission")
    links.new(normal.outputs["Normal"],dot.inputs[0])
    links.new(dot.outputs["Value"],ramp.inputs[0])
    links.new(ramp.outputs[0],shader.inputs[0])
    links.new(shader.outputs[0],nodes.get("Material Output").inputs[0])
    return mat


def _plume(f,amount,burst=False,smoke=False):
    rng = f.rng
    def billow(a,r,z):
        return r*(1+.13*sin(5*a+z*2)*r),z+.09*r*r*cos(4*a)
    cloud = _lathe([(cos(i*pi/20),sin(i*pi/20)) for i in range(-10,11)],40,billow)
    cloud.materials.append(_toon(f.palette))
    for i in range(amount):
        a = i*2.39996+rng.uniform(-.16,.16)
        large = i%4==0
        r = rng.uniform(.32,.52) if large else rng.uniform(.056,.23)
        if burst:
            direction = Vector((cos(a),rng.uniform(-.56,.56),.42+.76*sin(a)))
            end = direction*(rng.uniform(.49,.88) if large else rng.uniform(.85,1.44))
            start = rng.uniform(0,.045)
            life = rng.uniform(.58,.92)
        else:
            spread = rng.uniform(.4,1.23) if smoke else rng.uniform(.13,.49)
            end = Vector((spread*cos(a),spread*sin(a),rng.uniform(.92,2.11)))
            start = rng.uniform(0,.35 if smoke else .56)
            life = rng.uniform(.44,1-start)
            r *= .78
        puff = f.make("Billow",cloud)
        for u,k,d in ((0,0,0),(.105,.86,.53),(.25,1,.78),(.48,.82,.94),(.69,.39,1.04),(1,0,1.16)):
            pos = end*d
            if not burst:
                pos.z = end.z*u
                pos.x += .23*sin(u*5+a)
            pos.z += .38*u*u
            stretch = 1 if burst or smoke else 1.5+u
            _key(puff,f.at(start+u*life),location=pos,scale=(k*r,k*r,k*r*stretch),
                 rotation_euler=(u*.69,a+u if burst else .21*sin(a+u*5),a+u*1.6))
    return f.root


def fire(st,t,*,amount=38,palette=("f83717","ff8215","ffdf2d","fff4c1"),**opts):
    return _plume(_FX(st,t,palette=palette,**opts),amount)


def smoke(st,t,*,amount=34,palette=("57416d","9884ae","ddc9d5","fff0da"),duration=1.5,**opts):
    return _plume(_FX(st,t,palette=palette,duration=duration,**opts),amount,smoke=True)


def explosion(st,t,*,amount=44,palette=("dc2817","ff6016","ffb51e","fff080"),**opts):
    f = _FX(st,t,palette=palette,**opts)
    outline = [(cos(i*pi/13)*r,sin(i*pi/13)*r) for i in range(26)
               for r in [f.rng.uniform(.81,1.26) if i%2==0 else .42]]
    flare = f.part(_solid(outline,.04,.014),palette[-1],glow=1.3,pos=(0,.13,.31))
    for u,k in ((0,0),(.06,1.34),(.13,1.04),(.27,0)):
        _key(flare,f.at(u),scale=k,rotation_euler=(pi/2,u*1.4,0))
    _plume(f,amount,burst=True)
    return _burst(f,amount//2,"ball")


def _drops(f,amount,start,origin,radius,life):
    for i in range(amount):
        a = tau*(i+f.rng.random())/amount
        rise = radius*f.rng.uniform(.45,1.26)
        r = radius*f.rng.uniform(.047,.098)
        obj = f.part("ball",rough=.18)
        for u in (0,.19,.45,.73,1):
            d = radius*(.31+u*1.13)
            h = rise*4*u*(1-u)
            k = 0 if u in (0,1) else r
            _key(obj,f.at(start+u*life),location=(origin[0]+d*cos(a),origin[1]+d*sin(a),h),
                 scale=(k,k,k*(1+abs(u-.5)*3)),rotation_euler=(0,1.33*u,a))


def rain(st,t,*,amount=90,palette=WATER,duration=1.6,**opts):
    f = _FX(st,t,palette=palette,duration=duration,**opts)
    for i in range(amount):
        x,y = f.rng.uniform(-2,2),f.rng.uniform(-1.6,1.6)
        start = f.rng.random()*.73
        obj = f.part("ball",rough=.18)
        for u,h,k in ((0,3.8,0),(.026,3.1,1),(.13,.18,1),(.14,0,0)):
            _key(obj,f.at(start+u),location=(x+.15*h,y,h),rotation_euler=(0,.15,0),
                 scale=(.019*k,.019*k,.194*k))
        _drops(f,3,start+.133,(x,y),.138,.125)
    return f.root


def splash(st,t,*,amount=25,palette=WATER,duration=.84,**opts):
    f = _FX(st,t,palette=palette,duration=duration,**opts)
    def crown(a,r,z):
        return r*(1+.055*sin(9*a)), z*(1+.31*cos(9*a)+.13*sin(17*a))
    crest = f.part(_lathe([(.57,.01),(.61,.25),(.81,.6),(.89,.73),(.88,.79),
                           (.83,.81),(.74,.7),(.51,.28),(.38,.04)],128,crown),rough=.17)
    for u,r,h in ((0,0,0),(.14,.79,.97),(.29,1,1),(.62,1.28,.18),(.73,1.31,0),(1,0,0)):
        _key(crest,f.at(u),scale=(r,r,h))
    _drops(f,amount,.07,(0,0),1,.87)
    return f.root


def pour(st,t,*,amount=16,palette=WATER,duration=1.5,**opts):
    f = _FX(st,t,palette=palette,duration=duration,**opts)
    stream = f.line([(-.67,0,2.9),(-.34,0,2.58),(-.11,0,1.66),(0,0,.045)],.137,palette[0])
    _swipe(f,stream,0,.84,.81)
    pool = f.part("ball",palette[0],rough=.17)
    for u,r,h in ((.135,0,0),(.24,.43,.18),(.8,1.16,.17),(.91,1.31,.09),(1,0,0)):
        _key(pool,f.at(u),scale=(r,r,h))
    for j in range(amount):
        _drops(f,1,.14+.55*j/amount,(0,0),.57,.29)
    return f.root


def stretch(st,t,*,amount=4,palette=("ffb006","ffc326"),duration=1.6,**opts):
    """Pull a sticky ribbon up from place. The waist narrows, snaps, then recoils."""
    f = _FX(st,t,palette=palette,duration=duration,**opts)
    pool = f.part("ball",palette[0],rough=.17)
    for u,r in ((0,0),(.08,.79),(.7,.73),(.93,.88),(1,0)):
        _key(pool,f.at(u),scale=(r,r*.76,.21*r))
    for i in range(amount):
        x = (i-(amount-1)/2)*1.18/amount
        strand = _lathe([(.23,0),(.19,.03),(.115,.09),(.076,.2),(.058,.39),(.052,.57),
                         (.064,.79),(.1,.92),(.14,.96),(.151,.99),(.11,1.019),(.046,1.03)])
        obj = f.part(strand,rough=.16)
        snap = f.rng.uniform(.56,.77)
        for u,k,h in ((0,0,0),(.1,1.32,.31),(.29,1,.86),(snap,.61,2.11),
                      (snap+.035,.43,1.81),(snap+.17,1.29,.18),(1,0,0)):
            _key(obj,f.at(u),location=(x,0,0),scale=(k,k,h),rotation_euler=(0,.18*u,0))
    return f.root


def shatter(st,t,*,amount=48,mask=None,duration=1.6,**opts):
    """Break and rebuild a brick wall. A row mask like ('111','101','111') cuts a letter."""
    f = _FX(st,t,duration=duration,**opts)
    if mask is None:
        cols = ceil(sqrt(amount*1.5))
        mask = ["1"*min(cols,amount-j) for j in range(0,amount,cols)]
    width = max(map(len,mask))
    unit = 2.65/width
    for j,row in enumerate(reversed(mask)):
        for i,bit in enumerate(row):
            if bit in '0. ':
                continue
            pos = Vector(((i-(width-1)/2)*unit,0,(j+.5)*unit))
            obj = f.part("box",f.palette[j%len(f.palette)],scale=(unit*.478,)*3)
            spread = Vector((pos.x*f.rng.uniform(.63,1.22),f.rng.uniform(-1.44,1.44),0))
            lift = f.rng.uniform(.41,1.71)
            spin = Vector([f.rng.uniform(-5,5) for _ in range(3)])
            delay = .1*j/len(mask)
            for u,d,h in ((0,0,0),(.08,.41,.54),(.26,.79,1),(.46,1,.27),
                          (.56,1.04,.39),(.78,.1,.13),(.82,0,0),(.857,.019,.035),(.89,0,0)):
                _key(obj,f.at(u+delay),location=pos+d*spread+Vector((0,0,lift*h)),
                     rotation_euler=spin*d)
    return f.root


def city(st,t,*,amount=21,duration=1.4,**opts):
    f = _FX(st,t,duration=duration,**opts)
    cols = ceil(sqrt(amount*2))
    for i in range(amount):
        j,k = divmod(i,cols)
        x = (k-(cols-1)/2)*.48
        base = f.make("Block",pos=(x,j*.55,0))
        h = f.rng.uniform(.47,1.21)+.38*j
        f.part("box",parent=base,pos=(0,0,h/2),scale=(.212,.22,h/2))
        f.part("box",f.palette[i%len(f.palette)],parent=base,pos=(0,0,h),scale=(.169,.17,.084))
        for row in range(int(h/.22)):
            for side in (-1,1):
                f.part("box","fff0ae",glow=.62,parent=base,pos=(side*.094,-.222,.116+.205*row),
                       scale=(.044,.009,.054))
        start = .22*abs(x)+j*.081+f.rng.random()*.08
        for u,z in ((0,0),(.155,1.16),(.23,.92),(.32,1)):
            _key(base,f.at(start+u),scale=(1,1,z))
    return f.root
