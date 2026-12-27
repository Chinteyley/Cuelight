"""Secondary motion for the cast. Call after keying, before Stage.finish().

Distances are metres. Wind is a world-space Blender force vector. Cloth uses
the shot's in-memory point cache, so a fresh build can render any frame.
"""
from math import ceil, cos, exp, pi, sin, sqrt, tanh

import re

import bpy
import numpy as np
from mathutils import Matrix, Vector


def _parts(rig):
    return {re.sub(r"\.\d+$", "", o.name.split("/")[-1]): o for o in rig.children
            if o.type == "MESH" and not o.hide_render and not o.modifiers.get("Fabric")}


def _follow(points, fps, frequency, damping, limit):
    """Base-excited spring in world space. An impulse from the change in
    velocity, then free decay. Always take at least eight steps per cycle."""
    x, v, previous = Vector(), Vector(), Vector()
    w = 2 * pi * frequency
    steps = max(4, ceil(12 * frequency / fps))
    h = 1 / (steps * fps)
    yield Vector()
    for a, b in zip(points, points[1:]):
        velocity = (b - a) * fps
        v -= velocity - previous
        previous = velocity
        for _ in range(steps):
            v -= (x * (w * w) + v * (2 * damping * w)) * h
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


def _stretch(st, parts, path, scale, amount):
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
    last, axis, strain = Vector(), Vector((0, 0, 1)), 0
    for i, p in enumerate(path):
        f = st.scene.frame_start + i
        velocity = (p - path[max(i - 1, 0)]) * st.fps
        # Brake along the incoming trajectory, stretch along the outgoing one.
        travel = last if last.length > velocity.length else velocity
        if travel.length > .12:
            axis = travel.normalized()
        acceleration = (velocity - last).dot(axis) * st.fps
        target = .105 * tanh(acceleration / 45 + velocity.length_squared / 35)
        strain += (target - strain) * (1 - exp(-32 / st.fps))
        along = exp(strain * amount)
        across = 1 / sqrt(along)
        box.location = p * scale
        box.keyframe_insert("location", frame=f)
        for point in cage.points:
            q = point.co
            point.co_deform = q * across + axis * ((along - across) * axis.dot(q))
            point.keyframe_insert("co_deform", frame=f)
        last = velocity


def alive(actor, amount=1):
    """Bake overlap on the evaluated performance, leaving the rig keys intact."""
    if amount:
        actor.st.later(lambda: _bake(actor.st, actor.rig, amount), 30)


def _bake(st, rig, amount):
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
    for f in range(first, scene.frame_end + 1):
        scene.frame_set(f)
        evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        for name, (bone, pivot) in probes.items():
            b = evaluated.pose.bones[bone]
            m = evaluated.matrix_world @ b.matrix @ b.bone.matrix_local.inverted()
            paths[name].append((m @ Vector(pivot)) / scale)
            rotations[name].append(m.to_quaternion().inverted())

    def lag(name, hz, damp, limit, gain):
        motion = _follow(paths[name], st.fps, hz, damp, limit)
        return [(q @ d) * (gain * amount) for q, d in zip(rotations[name], motion)]

    belly = lag("belly", 4.1, .55, .095, .44)
    cheeks = lag("cheeks", 4.8, .57, .08, .34)
    curl = lag("curl", 3.15, .37, .16, .75)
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
        ear = lag("ear" + side, 3.35, .41, .155, .67)
        paw = lag("paw" + side, 5, .58, .09, .29)
        for name, obj in parts.items():
            if obj.parent_bone == "ear." + side:
                x, y, z = _coords(obj).T
                mask = np.clip((z - 1.58 + .4 * (abs(x) - .4)) / .37, 0, 1)
                _soft(obj, mask, ear, first)
            elif name in ("Hand." + side, "Paw pads." + side):
                _soft(obj, np.clip((.58 - _coords(obj)[:, 2]) / .25, 0, 1), paw, first)
    _stretch(st, parts, paths["hips"], scale, amount)
    scene.frame_set(first)


def _on_bone(obj, actor, bone):
    obj.parent = actor.rig
    obj.parent_type, obj.parent_bone = "BONE", bone
    b = actor.rig.data.bones[bone]
    obj.matrix_parent_inverse = (b.matrix_local @ Matrix.Translation((0, b.length, 0))).inverted()


def _colliders(actor):
    # Smooth proxies avoid catching the hem on the seams of the overalls.
    for bone, center, size in [
        ("head", (0, -.022, 1.4), (.65, .54, .47)),
        ("spine", (0, -.02, .57), (.46, .405, .49)),
        *[("upper_arm." + s, (.39 * d, .02, .73), (.21, .18, .22)) for s, d in zip("LR", (1, -1))],
        *[("hand." + s, (.56 * d, -.05, .42), (.16, .15, .18)) for s, d in zip("LR", (1, -1))],
    ]:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10)
        obj = bpy.context.object
        obj.name = "Cloth collision " + bone
        obj.hide_render, obj.display_type = True, "WIRE"
        obj.location, obj.scale = center, size
        _on_bone(obj, actor, bone)
        obj.modifiers.new("Contact", "COLLISION")
        obj.collision.thickness_outer = .012
        obj.collision.cloth_friction = 3


def cloth(obj, wind, pins, *, actor=None, st=None):
    """Pin vertex indices (or a vertex group name) and bake Blender cloth.
    With an actor or stage, defer until acting and overlap have finished.
    Without either, bake immediately on the current scene."""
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
    settings.mass = .045
    settings.air_damping = 2
    settings.tension_stiffness = settings.compression_stiffness = 55
    settings.shear_stiffness = 24
    settings.bending_stiffness = .22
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
        fan.field.strength = velocity.length
        fan.field.flow = 1
    cache = mod.point_cache
    cache.frame_start, cache.frame_end = scene.frame_start, scene.frame_end

    def bake():
        mod.show_viewport = True
        scene.frame_set(scene.frame_start)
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
    mat = bpy.data.materials.new(name)
    mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (*color, 1)
    mesh.materials.append(mat)
    return obj


def _finish(obj, thickness=.007):
    sub = obj.modifiers.new("Round folds", "SUBSURF")
    sub.levels = sub.render_levels = 2
    obj.modifiers.new("Hem", "SOLIDIFY").thickness = thickness
    return obj


def _tail(actor, name, length, width, wind, color):
    scale = actor.rig.scale.x
    narrow = name == "Scarf"
    nx = 4 if narrow else 16

    def surface(u, v):
        x = (u - .5) * ((width / scale) if narrow else (.56 * (1-v) + width / scale * v))
        y = .31 + .91 * v * length / scale - .75 * x*x * (1-v)
        z = .86 - .4 * v * length / scale + (.018 + v*.045)*cos(u*6*pi)
        return x + (.18 if narrow else 0), y, z

    obj = _fabric(actor.st, name, nx, 22, surface, color)
    _on_bone(obj, actor, "chest")
    cloth(obj, wind, range(nx+1), actor=actor)
    return _finish(obj)


def cape(actor, length=1.12, width=1.1, wind=(-350, 180, 80), color=(.72, .012, .03)):
    """A pleated cape fastened across the shoulder blades."""
    return _tail(actor, "Cape", length, width, wind, color)


def scarf(actor, length=.95, width=.15, wind=(230, 160, 65), color=(1, .12, .025)):
    """A close-fitting neck wrap and a loose end."""
    bpy.ops.mesh.primitive_torus_add(major_radius=.315, minor_radius=.086, major_segments=48)
    wrap = bpy.context.object
    wrap.name = "Neck wrap"
    _on_bone(wrap, actor, "chest")
    wrap.location.z, wrap.scale.y = .9, .97
    wrap.data.shade_smooth()
    tail = _tail(actor, "Scarf", length, width, wind, color)
    wrap.data.materials.append(tail.active_material)
    return tail


def flag(st, at, width=1.5, height=.85, wind=(400, -75, 60), color=(.72, .012, .03)):
    """Fly from a vertical hoist with its top at the world point at."""
    x, y, z = at
    obj = _fabric(st, "Flag", 24, 12, lambda u, v: (x+width*u, y+.04*u*sin(10*u+4*v), z-height*v), color)
    cloth(obj, wind, range(0, 25*13, 25), st=st)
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
