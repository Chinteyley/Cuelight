"""Turns a rigged character in a .blend into a .glb that `world.puppet` can pose.

    blender -b mascot.blend -P studio/tools/rig.py -- mascot.glb [most levels of subdivision]

The .blend is not changed. Subdivision and other modifiers are applied to the body and to every shape key, and
constraints, drivers and actions are left out: the film's code does the posing. A material keeps its plain values
and pictures; one that is mixed from nodes is named below, because its colour has to be baked to a picture first.
A shape key that a left and a right part share, such as `blink` on Eye.L and Eye.R, becomes `blink.L` and `blink.R`.
"""
import sys

import bpy
import numpy as np

if "--" not in sys.argv:
    sys.exit(__doc__)
args = sys.argv[sys.argv.index("--") + 1:]
if not args:
    sys.exit(__doc__)
out, most = args[0], int(args[1]) if len(args) > 1 else 6
rigs = [o for o in bpy.data.objects if o.type == "ARMATURE"]
if len(rigs) != 1:
    sys.exit(f"needs one armature, found {len(rigs)}: {', '.join(o.name for o in rigs)}")
rig = rigs[0]


def still(x):
    if x and x.animation_data:
        x.animation_data_clear()


still(rig)
for b in rig.pose.bones:
    for c in list(b.constraints):
        b.constraints.remove(c)
    b.matrix_basis.identity()


def points(me):
    a = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", a)
    return a


def as_shown(o):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    return bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)


triangles, mixed = 0, set()
for o in [o for o in bpy.data.objects if o.type == "MESH" and o.visible_get()]:
    if o.data.users > 1:
        o.data = o.data.copy()  # parts that share a mesh, such as two eyes, each get their own
    still(o), still(o.data), still(o.data.shape_keys)
    if o.data.shape_keys and not o.data.shape_keys.use_relative:
        sys.exit(f"{o.name}: its shape keys are absolute; tick Relative in Blender first, .glb has no other kind")
    bends = [m.name for m in o.modifiers if m.type == "ARMATURE"]
    for m in bends:
        o.modifiers.remove(o.modifiers[m])
    for m in o.modifiers:
        if m.type == "SUBSURF":
            m.levels = min(m.levels, most)
    side = o.name[-2:] if o.name[-2:] in (".L", ".R") else ""
    blocks = o.data.shape_keys.key_blocks[1:] if o.data.shape_keys else []
    keys = [(k.name, k.value) for k in blocks]
    for k in blocks:
        k.value = 0
    base, shapes = as_shown(o), []
    for name, value in keys:
        o.data.shape_keys.key_blocks[name].value = 1
        shown = as_shown(o)
        if len(shown.vertices) != len(base.vertices):
            sys.exit(f"{o.name}: a modifier changes the number of corners with the shape key {name!r}; apply it by hand")
        shapes.append((name, value, points(shown)))
        bpy.data.meshes.remove(shown)
        o.data.shape_keys.key_blocks[name].value = 0
    if keys:
        o.shape_key_clear()
    o.modifiers.clear()
    o.data = base
    if bends:
        o.modifiers.new("Armature", "ARMATURE").object = rig
    if shapes:
        o.shape_key_add(name="rest", from_mix=False)
        for name, value, co in shapes:
            k = o.shape_key_add(name=name if name.endswith(side) else name + side, from_mix=False)
            k.data.foreach_set("co", co)
            k.value = value
    base.calc_loop_triangles()
    triangles += len(base.loop_triangles)
    for m in base.materials:
        for n in m.node_tree.nodes if m and m.node_tree else []:
            colour = n.inputs["Base Color"] if n.type == "BSDF_PRINCIPLED" else None
            if colour and colour.is_linked and colour.links[0].from_node.type != "TEX_IMAGE":
                mixed.add(m.name)

bpy.ops.export_scene.gltf(
    filepath=out, export_format="GLB", use_visible=True, export_animations=False, export_yup=True,
    export_skins=True, export_def_bones=False, export_morph=True, export_morph_normal=True, export_try_sparse_sk=True,
)
print(f"bones: {', '.join(b.name for b in rig.data.bones)}")
print("shape keys:", ", ".join(sorted({k.name for o in bpy.data.objects if o.type == 'MESH' and o.data.shape_keys for k in o.data.shape_keys.key_blocks[1:]})) or "none")
if mixed:
    print(f"mixed from nodes, so they come out plain until baked to a picture: {', '.join(sorted(mixed))}")
print(f"{triangles} triangles. Under 200,000 keeps a render quick.")
