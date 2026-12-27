"""Secondary motion for the cast. Call after keying, before Stage.finish().

    WIND = (-4, 2, .5)
    flesh.alive(bear, wind=WIND)
    flesh.cape(bear, wind=WIND)
    flesh.scarf(bear)
    flesh.flag(st, (2, 1, 3), wind=WIND)
    flesh.rope(st, (-2, 0, 2), (2, 0, 2.4), sag=.3)
    flesh.cloth(obj, wind=WIND, pins=[0, 1, 2], st=st)

Distances are metres. Wind is a world vector in metres a second: 2 stirs, 5
fills a cape, 10 is a gale. One gust drives everything given the same wind.
Cloth uses the shot's in-memory point cache and settles for a second before
the first frame, so any frame can be drawn alone. `color` is linear RGB or a
material, look.mat("satin", "df102a"). The cape, scarf and flag return the cloth.
"""
import re
from math import ceil, cos, exp, pi, radians, sin, sqrt, tanh

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector


def _parts(rig):
    return {re.sub(r"\.\d+$", "", o.name.split("/")[-1]): o for o in rig.children
            if o.type == "MESH" and not o.hide_render and not o.modifiers.get("Fabric")}


def _gust(t):
    """How strong the wind blows at a second: a slow swell that never repeats."""
    return 1 + .22 * sin(2.6 * t + .6) + .1 * sin(5.9 * t)


def _follow(points, fps, frequency, damping, limit, wind=Vector()):
    """Base-excited spring in world space. An impulse from the change in
    velocity, then free decay. Always take at least eight steps per cycle."""
    w = 2 * pi * frequency
    lean = wind * .013
    x, v, previous = lean * _gust(0), Vector(), Vector()
    steps = max(4, ceil(12 * frequency / fps))
    h = 1 / (steps * fps)
    yield x.copy()
    for i, (a, b) in enumerate(zip(points, points[1:]), 1):
        velocity = (b - a) * fps
        v -= velocity - previous
        previous = velocity
        # The flutter rides on the gust, faster than the swell and small.
        rest = lean * (_gust(i / fps) + .3 * sin(17 * i / fps) * sin(4.3 * i / fps))
        for _ in range(steps):
            v -= ((x - rest) * (w * w) + v * (2 * damping * w)) * h
            x += v * h
        yield x.normalized() * (limit * tanh(x.length / limit))


def _coords(obj):
    data = np.empty((len(obj.data.vertices), 3), dtype=np.float32)
    obj.data.vertices.foreach_get("co", data.ravel())
    return data


def _soft(obj, weight, offsets, first, bulge=0):
    """Three additive shapes in rest space. Keep painted features and
    accessories attached by giving them the same deformation field."""
    xyz = _coords(obj)
    if not obj.data.shape_keys:
        obj.shape_key_add(name="Basis")
    for axis in range(3):
        key = obj.shape_key_add(name="Follow " + "XYZ"[axis], from_mix=False)
        key.slider_min = -1
        delta = np.zeros_like(xyz)
        delta[:, axis] = 1
        if axis == 2 and bulge:
            delta[:, :2] = -bulge * xyz[:, :2]
        key.data.foreach_set("co", (xyz + weight[:, None] * delta).ravel())
        for f, offset in enumerate(offsets, first):
            key.value = offset[axis]
            key.keyframe_insert("value", frame=f)


def _stretch(st, parts, path, paws, floor, scale, amount):
    # One affine deformation after skinning keeps the eyes, mouth and ears
    # exactly on the head, even along an oblique line of travel.
    cage = bpy.data.lattices.new("Impact")
    cage.interpolation_type_u = cage.interpolation_type_v = cage.interpolation_type_w = "KEY_LINEAR"
    box = st.link(bpy.data.objects.new("Impact", cage))
    box.scale = (4 * scale,) * 3
    for name, obj in parts.items():
        if name == "Turn-ups":
            continue
        mod = obj.modifiers.new("Impact", "LATTICE")
        mod.object = box
        if name in ("Suit", "Overalls"):
            # Fade away below the hips so planted soles never slide.
            group = obj.vertex_groups.new(name="Above hips")
            weights = np.rint(32 * np.clip((_coords(obj)[:, 2] - .22) / .32, 0, 1))
            for i in np.unique(weights):
                group.add(np.flatnonzero(weights == i).tolist(), i / 32, "REPLACE")
            mod.vertex_group = group.name
    last, axis, strain, rate = Vector(), Vector((0, 0, 1)), 0, 0
    for i, p in enumerate(path):
        f = st.scene.frame_start + i
        velocity = (p - path[max(i - 1, 0)]) * st.fps
        # Brake along the incoming trajectory, stretch along the outgoing one.
        travel = last if last.length > velocity.length else velocity
        if travel.length > .12:
            axis = travel.normalized()
        acceleration = (velocity - last).dot(axis) * st.fps
        target = .15 * tanh(acceleration / 45 + velocity.length_squared / 35)
        # Give with the blow, spring back a little past his own shape, settle.
        for _ in range(8):
            rate += ((target - strain) * 34**2 - rate * (2 * .5 * 34)) / (8 * st.fps)
            strain += rate / (8 * st.fps)
        # A paw on the floor stays there: a longer body would push it through.
        near = min(paw[i].z - floor for paw in paws)
        room = min(1, max(0, (near - .2) / .25)) if strain > 0 else 1
        along = exp(strain * amount * room)
        across = 1 / sqrt(along)
        box.location = p * scale
        box.keyframe_insert("location", frame=f)
        for point in cage.points:
            q = point.co
            point.co_deform = q * across + axis * ((along - across) * axis.dot(q))
            point.keyframe_insert("co_deform", frame=f)
        last = velocity


def alive(actor, amount=1, wind=(0, 0, 0)):
    """Bake overlap on the finished performance. Ears swing on their own bones."""
    if amount:
        actor.st.later(lambda: _bake(actor.st, actor.rig, amount, Vector(wind)), 30)


def _bake(st, rig, amount, wind):
    parts = _parts(rig)
    first, scene = st.scene.frame_start, st.scene
    scale = rig.matrix_world.to_scale().x
    # Probe away from the bone axes so a turn in place also drives the springs.
    probes = {"hips": ("hips", (0, 0, .4)), "belly": ("spine", (0, -.32, .53)),
              "cheeks": ("head", (0, -.44, 1.17)), "curl": ("head", (0, -.12, 2))}
    for side, sign in zip("LR", (1, -1)):
        probes["ear" + side] = ("ear." + side, (.54 * sign, 0, 1.9))
        probes["paw" + side] = ("hand." + side, (.58 * sign, -.05, .37))
        probes["button" + side] = ("chest", (.16 * sign, -.37, .72))
    paths = {name: [] for name in probes}
    rotations = {name: [] for name in probes}
    acted = {side: [] for side in "LR"}
    for f in range(first, scene.frame_end + 1):
        scene.frame_set(f)
        evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        for name, (bone, pivot) in probes.items():
            b = evaluated.pose.bones[bone]
            m = evaluated.matrix_world @ b.matrix @ b.bone.matrix_local.inverted()
            paths[name].append((m @ Vector(pivot)) / scale)
            rotations[name].append(m.to_quaternion().inverted())
        for side in "LR":
            acted[side].append(rig.pose.bones["ear." + side].matrix_basis.to_quaternion())

    def lag(name, hz, damp, limit, gain, air=Vector()):
        motion = _follow(paths[name], st.fps, hz, damp, limit, air)
        return [(q @ d) * (gain * amount) for q, d in zip(rotations[name], motion)]

    belly = lag("belly", 3.6, .42, .1, .55)
    cheeks = lag("cheeks", 4.2, .45, .09, .45)
    curl = lag("curl", 2.7, .25, .15, .6, wind)
    # It bends, it doesn't stretch: what swings out comes down.
    curl = [Vector((d.x, d.y, .25 * d.z - d.xy.length_squared / .3)) for d in curl]
    for name, obj in parts.items():
        x, y, z = _coords(obj).T
        if name == "Head":
            mask = np.clip((abs(x) - .29) / .15, 0, 1) * np.exp(-((z - 1.18) / .17)**2)
            _soft(obj, mask, cheeks, first, .9)
        elif name == "Crown curl":
            _soft(obj, np.clip((z - 1.83) / .19, 0, 1)**1.6, curl, first)
        elif name in ("Suit", "Overalls", "Pocket", "Heart pocket", "Strap.L", "Strap.R", "Button.L", "Button.R"):
            mask = np.exp(-((z - .56) / .22)**2) * np.clip((.15 - y) / .38, 0, 1)
            _soft(obj, mask, belly, first, 1.2)
        else:
            continue
        if name.startswith(("Button.", "Strap.")):
            play = lag("button" + name[-1], 4.6, .45, .08, .115)
            _soft(obj, np.clip((1 - z) / .27, 0, 1), play, first)
    for side in "LR":
        _flop(rig, "ear." + side, acted[side], lag("ear" + side, 2.9, .26, .2, 1, wind), first)
        ear = lag("ear" + side, 2.3, .3, .16, .34, wind)
        paw = lag("paw" + side, 5, .58, .09, .29)
        for name, obj in parts.items():
            if obj.parent_bone == "ear." + side:
                x, y, z = _coords(obj).T
                mask = np.clip((z - 1.58 + .4 * (abs(x) - .4)) / .37, 0, 1)
                _soft(obj, mask, ear, first)
            elif name in ("Hand." + side, "Paw pads." + side):
                _soft(obj, np.clip((.58 - _coords(obj)[:, 2]) / .25, 0, 1), paw, first)
    _stretch(st, parts, paths["hips"], (paths["pawL"], paths["pawR"]),
             rig.matrix_world.translation.z / scale, scale, amount)
    scene.frame_set(first)


def _flop(rig, name, acted, swing, first):
    """Swing a whole ear about its root on top of the acting. The ear's tip
    lags a little more by its shape keys, which makes the whip."""
    bone = rig.pose.bones[name]
    sign = 1 if name.endswith("L") else -1
    basis = bone.bone.matrix_local.to_quaternion()
    bone.rotation_mode = "QUATERNION"
    for f, (q, d) in enumerate(zip(acted, swing), first):
        # Falling folds the ears up and in, landing slaps them down and out.
        turn = Euler((-2.4 * d.y, 2.4 * d.x - 2.2 * sign * d.z, 0)).to_quaternion()
        bone.rotation_quaternion = basis.inverted() @ turn @ basis @ q
        bone.keyframe_insert("rotation_quaternion", frame=f)


def _on_bone(obj, actor, bone):
    obj.parent = actor.rig
    obj.parent_type, obj.parent_bone = "BONE", bone
    b = actor.rig.data.bones[bone]
    obj.matrix_parent_inverse = (b.matrix_local @ Matrix.Translation((0, b.length, 0))).inverted()


def _colliders(actor):
    # Smooth proxies avoid catching the hem on the seams of the overalls.
    for bone, center, size in [
        ("head", (0, -.022, 1.4), (.65, .54, .47)),
        ("spine", (0, -.02, .53), (.45, .385, .44)),
        *[("upper_arm." + s, (.36 * d, .01, .75), (.17, .14, .17)) for s, d in zip("LR", (1, -1))],
        *[("forearm." + s, (.47 * d, -.02, .6), (.14, .13, .16)) for s, d in zip("LR", (1, -1))],
        *[("hand." + s, (.56 * d, -.05, .42), (.15, .15, .17)) for s, d in zip("LR", (1, -1))],
    ]:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10)
        obj = bpy.context.object
        obj.name = "Cloth collision " + bone
        obj.hide_render, obj.display_type = True, "WIRE"
        obj.location, obj.scale = center, size
        _on_bone(obj, actor, bone)
        _solid(obj)


def _solid(obj):
    obj.modifiers.new("Contact", "COLLISION")
    obj.collision.thickness_outer = .012
    obj.collision.cloth_friction = 3


def cloth(obj, wind, pins, *, actor=None, st=None, soft=1, weight=1):
    """Pin vertex indices (or a vertex group name) and bake Blender cloth.
    With an actor or stage, defer until acting and overlap have finished.
    Without either, bake immediately on the current scene. Less `soft` makes
    broader folds, less `weight` falls slower and flies higher."""
    if actor:
        st = actor.st
        if not any(o.name.startswith("Cloth collision ") for o in actor.rig.children):
            _colliders(actor)
    scene = bpy.context.scene
    if not isinstance(pins, str):
        group = obj.vertex_groups.new(name="Pins")
        group.add(list(pins), 1, "REPLACE")
        pins = group.name
    mod = obj.modifiers.new("Fabric", "CLOTH")
    mod.show_viewport = False
    settings = mod.settings
    settings.vertex_group_mass = pins
    settings.quality = 12
    # Heavy and stiff for its size: limp cloth crumples on a figure this small,
    # and only broad folds read in a feed.
    settings.mass = .3
    settings.air_damping = 1
    settings.tension_stiffness = settings.compression_stiffness = 30
    settings.shear_stiffness = 20
    settings.bending_stiffness = 8 / soft
    settings.effector_weights.gravity = weight
    mod.collision_settings.distance_min = .009
    mod.collision_settings.collision_quality = 5
    # A private effector collection keeps two flags from doubling the wind.
    fields = bpy.data.collections.new(obj.name + " wind")
    scene.collection.children.link(fields)
    settings.effector_weights.collection = fields
    velocity = Vector(wind)
    if velocity.length:
        bpy.ops.object.effector_add(type="WIND")
        fan = bpy.context.object
        fields.objects.link(fan)
        fan.rotation_euler = velocity.to_track_quat("Z", "Y").to_euler()
        fan.field.flow = 1
        fps = scene.render.fps
        for f in range(scene.frame_start - fps, scene.frame_end + 1, 3):
            fan.field.strength = 600 * velocity.length * _gust((f - scene.frame_start) / fps)
            fan.field.keyframe_insert("strength", frame=f)
    cache = mod.point_cache
    cache.frame_start, cache.frame_end = scene.frame_start - scene.render.fps, scene.frame_end

    def bake():
        mod.show_viewport = True
        scene.frame_set(cache.frame_start)
        with bpy.context.temp_override(scene=scene, active_object=obj, object=obj, point_cache=cache):
            bpy.ops.ptcache.bake(bake=True)
        if not cache.is_baked:
            raise RuntimeError(f"Cloth did not bake on {obj.name}")
        scene.frame_set(scene.frame_start)

    if st:
        st.later(bake, 31)
    else:
        bake()
    return obj


def _fabric(st, name, nx, ny, surface, color):
    mesh = bpy.data.meshes.new(name)
    verts = [surface(i / nx, j / ny) for j in range(ny + 1) for i in range(nx + 1)]
    faces = [(k, k+1, k+nx+2, k+nx+1) for k in range(ny*(nx+1)) if k % (nx+1) != nx]
    mesh.from_pydata(verts, [], faces)
    mesh.shade_smooth()
    obj = st.link(bpy.data.objects.new(name, mesh))
    if not isinstance(color, bpy.types.Material):
        mat = bpy.data.materials.new(name)
        mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (*color, 1)
        color = mat
    mesh.materials.append(color)
    return obj


def _finish(obj, thickness=.007):
    sub = obj.modifiers.new("Round folds", "SUBSURF")
    sub.levels = sub.render_levels = 2
    obj.modifiers.new("Hem", "SOLIDIFY").thickness = thickness
    return obj


def _collar(angle, grow=1):
    """The line round his neck, from the throat (180) to the nape (0)."""
    return Vector((.318 * grow * sin(angle), .238 * grow * cos(angle), .925 + .045 * cos(angle)))


def cape(actor, length=1.1, width=1.7, wind=(-4.5, 1.2, 1), color=(.72, .012, .03), floor=0):
    """Tied round the neck with a rolled collar and a knot at the throat,
    down to the ankles. `width` is the hem, `floor` what it lies on."""
    st = actor.st
    spread = width / 2 / .62

    def surface(u, v):
        # Straight behind the shoulders, so the arms start outside the cloth.
        side = (2 * u - 1) * (radians(82) * (1 - v) + spread * v)
        top = _collar(side)
        out = min(1, v * 3)
        flare = .2 * out + .12 * v
        pleat = .028 * v * cos(u * 8 * pi)
        d = Vector((sin(side), cos(side) + .35 * out, 0)).normalized()
        return top + d * (flare + pleat) - Vector((0, 0, length * v * .97))

    obj = _fabric(st, "Cape", 30, 26, surface, color)
    _on_bone(obj, actor, "chest")
    cloth(obj, wind, range(31), actor=actor, soft=.3, weight=.55)
    ring = [_collar(2 * pi * i / 48) for i in range(48)]
    roll = _band("Cape collar", ring, .043)
    _on_bone(roll, actor, "chest")
    roll.data.materials.append(obj.active_material)
    knot = _knot(actor)
    knot.data.materials.append(obj.active_material)
    bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, floor))
    ground = bpy.context.object
    ground.name, ground.hide_render = "Cloth floor", True
    _solid(ground)
    return _finish(obj)


def _knot(actor):
    """A soft knot at the throat with its two short ends."""
    mesh, form = bpy.data.meshes.new("Cape knot"), bmesh.new()
    throat = _collar(pi, 1.12)
    for place, size, roll in (((0, -.01, 0), (.062, .045, .052), 0),
                              ((.052, .004, -.082), (.034, .02, .085), 28), ((-.052, .004, -.082), (.034, .02, .085), -28)):
        lie = Euler((radians(-16), radians(-roll), 0)).to_matrix().to_4x4()
        where = Matrix.Translation(throat + Vector(place)) @ lie @ Matrix.Diagonal((*size, 1))
        bmesh.ops.create_uvsphere(form, u_segments=24, v_segments=14, radius=1, matrix=where)
    form.to_mesh(mesh)
    form.free()
    mesh.shade_smooth()
    knot = bpy.data.objects.new("Cape knot", mesh)
    actor.st.scene.collection.objects.link(knot)
    _on_bone(knot, actor, "chest")
    return knot


def _band(name, ring, radius):
    """A closed roll of cloth through the points."""
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution = "3D", radius, 6
    line = curve.splines.new("POLY")
    line.points.add(len(ring) - 1)
    line.points.foreach_set("co", [c for p in ring for c in (*p, 1)])
    line.use_cyclic_u = True
    source = bpy.data.objects.new(name, curve)
    mesh = bpy.data.meshes.new_from_object(source)
    bpy.data.objects.remove(source)
    mesh.shade_smooth()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def scarf(actor, length=.95, width=.17, wind=(3, 2, .5), color=(1, .12, .025)):
    """A thick wrap and a loose end that leaves it beside the throat."""
    wrap = _band("Neck wrap", [_collar(2 * pi * i / 40, 1.04) for i in range(40)], .07)
    _on_bone(wrap, actor, "chest")
    side = radians(125)

    def surface(u, v):
        across = Vector((-cos(side), -sin(side), 0)) * ((u - .5) * width)
        out = Vector((sin(side), cos(side), 0)) * (.075 + .05 * min(1, 4 * v))
        return _collar(side, 1.04) + across + out - Vector((0, 0, length * v))

    tail = _fabric(actor.st, "Scarf", 4, 24, surface, color)
    _on_bone(tail, actor, "chest")
    cloth(tail, wind, range(5), actor=actor)
    wrap.data.materials.append(tail.active_material)
    return _finish(tail, .02)


def flag(st, at, width=1.5, height=.85, wind=(5, -1, .5), color=(.72, .012, .03)):
    """Fly from a vertical hoist with its top at the world point at."""
    x, y, z = at
    obj = _fabric(st, "Flag", 24, 12, lambda u, v: (x+width*u, y+.04*u*sin(10*u+4*v), z-height*v), color)
    cloth(obj, wind, range(0, 25*13, 25), st=st, soft=4)
    return _finish(obj)


def rope(st, start, end, sag=.2, radius=.016, wind=(0, 0, 0), color=(.055, .025, .014)):
    """A suspended cable between world points, simulated as a narrow ribbon."""
    a, b = Vector(start), Vector(end)
    side = (b-a).to_track_quat("Z", "Y") @ Vector((radius, 0, 0))
    def strand(u, v):
        return a.lerp(b, v) + (2*u-1)*side - Vector((0, 0, 4*sag*v*(1-v)))
    obj = _fabric(st, "Cable", 1, 32, strand, color)
    cloth(obj, wind, (0, 1, 64, 65), st=st)
    solid = obj.modifiers.new("Diameter", "SOLIDIFY")
    solid.thickness, solid.offset = 2*radius, 0
    sub = obj.modifiers.new("Round", "SUBSURF")
    sub.levels = sub.render_levels = 2
    return obj


def fur(actor, length=.009):
    """Short plush on white parts. Fixed roots on the deformed mesh avoid
    popping during squash. Leave the muzzle, lids, pink ears and clothes bare."""
    parts = _parts(actor.rig)
    material = parts["Hand.L"].active_material
    for name, obj in parts.items():
        if name not in ("Head", "Ear.L", "Ear.R", "Hand.L", "Hand.R", "Suit"):
            continue
        xyz = _coords(obj)
        x, y, z = xyz.T
        mask = np.ones(len(x), dtype=np.float32)
        if name == "Head":
            mask = np.clip((y + .34) / .31, 0, 1)
            mask = np.maximum(mask, np.clip((z - 1.57) / .29, 0, 1))
        elif name.startswith("Ear"):
            mask = np.clip((y + .062) / .1, 0, 1)
        elif name == "Suit":
            mask[:] = 0
            for face in obj.data.polygons:
                if obj.data.materials[face.material_index] == material:
                    mask[list(face.vertices)] = 1
        obj.data.attributes.new("plush", "FLOAT", "POINT").data.foreach_set("value", mask)
        _pile(obj, material, length / actor.rig.scale.x, 1 if name in ("Head", "Suit") else 0)


def _pile(obj, material, length, level):
    tree = bpy.data.node_groups.new("Plush", "GeometryNodeTree")
    for direction in ("INPUT", "OUTPUT"):
        tree.interface.new_socket(name="Geometry", in_out=direction, socket_type="NodeSocketGeometry")
    node, link = tree.nodes.new, tree.links.new
    info = node("GeometryNodeObjectInfo")
    info.inputs["Object"].default_value = obj
    source = info.outputs["Geometry"]
    subdivide = node("GeometryNodeSubdivideMesh")
    link(source, subdivide.inputs["Mesh"])
    subdivide.inputs["Level"].default_value = level
    weight = node("GeometryNodeInputNamedAttribute")
    weight.data_type = "FLOAT"
    weight.inputs["Name"].default_value = "plush"
    align = node("FunctionNodeAlignRotationToVector")
    align.axis = "Z"
    link(node("GeometryNodeInputNormal").outputs[0], align.inputs["Vector"])
    hair = node("GeometryNodeCurvePrimitiveLine")
    hair.inputs["End"].default_value = (length*.45, length*.45, length)
    radius = node("ShaderNodeMath")
    radius.operation = "MULTIPLY_ADD"
    link(node("GeometryNodeSplineParameter").outputs[0], radius.inputs[0])
    radius.inputs[1].default_value = -length*.072
    radius.inputs[2].default_value = length*.076
    taper = node("GeometryNodeSetCurveRadius")
    link(hair.outputs[0], taper.inputs["Curve"])
    link(radius.outputs[0], taper.inputs["Radius"])
    paint = node("GeometryNodeSetMaterial")
    paint.inputs["Material"].default_value = material
    link(taper.outputs[0], paint.inputs["Geometry"])
    scatter = node("GeometryNodeInstanceOnPoints")
    link(subdivide.outputs[0], scatter.inputs["Points"])
    link(weight.outputs[0], scatter.inputs["Selection"])
    link(paint.outputs[0], scatter.inputs["Instance"])
    link(align.outputs[0], scatter.inputs["Rotation"])
    variation = node("FunctionNodeRandomValue")
    variation.data_type = "FLOAT_VECTOR"
    variation.inputs[0].default_value = (-1, -1, .35)
    variation.inputs[1].default_value = (1, 1, 1.15)
    size = node("ShaderNodeVectorMath")
    size.operation = "SCALE"
    link(variation.outputs[0], size.inputs[0])
    link(weight.outputs[0], size.inputs["Scale"])
    link(size.outputs[0], scatter.inputs["Scale"])
    realize = node("GeometryNodeRealizeInstances")
    link(scatter.outputs[0], realize.inputs["Geometry"])
    link(realize.outputs[0], node("NodeGroupOutput").inputs[0])
    coat = bpy.data.objects.new("Plush", bpy.data.hair_curves.new("Plush"))
    bpy.context.scene.collection.objects.link(coat)
    coat.parent = obj
    coat.data.materials.append(material)
    coat.modifiers.new("Plush", "NODES").node_group = tree
