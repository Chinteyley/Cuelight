"""A scene script's side of `farm`. Two calls take the place of its render loop:

    for f in frames.asked(spec):        # "0-40", "0-342/2,372-515", or "farm" to be told one frame at a time
        ...pose the scene for frame f, frame_set included...
        frames.draw(scene, folder, f)

`farm` sends the next frame to whichever Mac is free, with the mark the frame had last time. A frame whose scene
still has that mark is not drawn again.
"""
import hashlib, os, pathlib, struct, sys, time

import bpy
import numpy as np

job = None  # What farm asked for: the frame's last mark and the part of the picture to draw.
SKIP = {"rna_type", "name_full", "session_uid", "users", "tag", "is_evaluated", "original", "filepath",
        "select", "show_viewport", "is_editmode", "bound_box", "frame_current", "frame_current_final",
        "frame_subframe", "frame_float", "stamp_note_text", "is_updated", "is_updated_data",
        "border_min_x", "border_min_y", "border_max_x", "border_max_y", "use_border", "resolution_x",
        "resolution_y", "samples", "active", "is_dirty", "is_missing", "is_library_indirect", "threads"}


def span(text):
    for part in text.split(","):
        part, _, step = part.partition("/")
        a, _, b = part.partition("-")
        yield from range(int(a), int(b or a) + 1, int(step or 1))


def asked(text):
    global job
    if text != "farm":
        yield from span(text)
        return
    while True:
        tell("ready")
        line = sys.stdin.readline().split()
        if not line:
            return
        f, mark, *box = line
        job = mark, [float(v) for v in box]
        yield int(f)


def tell(words):
    """In one piece and on its own line, because Blender prints to the same place from other threads."""
    sys.stdout.flush()
    os.write(1, f"\nFARM {words}\n".encode())


def draw(scene, folder, f):
    r = scene.render
    if job:
        known, box = job
        now = mark(scene)
        if now == known:
            tell(f"same {f} {now}")
            return
        r.use_border = bool(box)
        r.use_crop_to_border = False
        if box:
            r.border_min_x, r.border_min_y, r.border_max_x, r.border_max_y = box
    began = time.time()
    r.filepath = f"{folder}/.{f:04d}-{os.getpid()}.png"  # Two Blenders may be on the same frame, and either may be stopped.
    bpy.ops.render.render(write_still=True)
    os.replace(bpy.path.abspath(r.filepath), f"{folder}/{f:04d}.png")
    if job:
        tell(f"done {f} {now} {time.time() - began:.2f}")
    else:
        print("SEC", f, round(time.time() - began, 2), flush=True)


def mark(scene):
    """A short name for everything that decides how this frame looks. Unsure means a new mark, so a new frame."""
    bpy.context.view_layer.update()  # A thing placed after frame_set still has its old matrix.
    h = hashlib.blake2b(digest_size=12)
    say = lambda *v: h.update(repr(v).encode())
    say(bpy.app.version, scene.frame_current)
    for part in (scene.render, scene.cycles, scene.eevee, scene.view_settings, scene.display_settings):
        plain(part, say)
    drawn = seen(bpy.data.objects)
    for o in drawn:
        say(o.name, o.type, o.parent and o.parent.name, o.data and o.data.name, [s.material and s.material.name for s in o.material_slots])
        h.update(struct.pack("16f", *(round(v, 5) for row in o.matrix_world for v in row)))
        for m in o.modifiers:
            plain(m, say)
            if m.type == "NODES":  # Its inputs can't be listed in every Blender, so it always counts as changed.
                say(time.time_ns())
        for c in o.constraints:
            plain(c, say)
        if o.pose:
            for b in o.pose.bones:
                h.update(np.array(b.matrix, "f").round(5).tobytes())
        moves(o, h)
    for m in sorted({o.data for o in drawn if o.type == "MESH"}, key=lambda m: m.name):
        say(m.name, len(m.vertices), len(m.polygons))
        co = np.empty(len(m.vertices) * 3, "f")
        m.vertices.foreach_get("co", co)
        h.update((co.round(5) + 0).tobytes())
        moves(m, h)
        if m.shape_keys:
            moves(m.shape_keys, h)
            say([round(k.value, 5) for k in m.shape_keys.key_blocks])
    shapes = {o.data for o in drawn if o.data and o.type != "MESH"}
    skins = {s.material for o in drawn for s in o.material_slots if s.material}
    for d in sorted(shapes, key=lambda d: (type(d).__name__, d.name)) + sorted(skins, key=lambda m: m.name) + [*bpy.data.worlds, *bpy.data.particles]:
        say(d.name)
        plain(d, say)
        moves(d, h)
        if getattr(d, "node_tree", None):
            nodes(d.node_tree, h, say)
    plain(scene.camera.data.dof, say)
    for i in bpy.data.images:
        if i.source != "VIEWER":  # Those are what was just drawn.
            plain(i, say)
            path = pathlib.Path(bpy.path.abspath(i.filepath))
            say(path.name, path.is_file() and (path.stat().st_size, int(path.stat().st_mtime)))
    for g in bpy.data.node_groups:
        nodes(g, h, say)
    return h.hexdigest()


fields = {}


def plain(thing, say):
    """Its own numbers, switches and words, not what it points at."""
    kind = type(thing)
    if kind not in fields:
        fields[kind] = [p.identifier for p in thing.bl_rna.properties
                        if p.type in ("BOOLEAN", "INT", "FLOAT", "STRING", "ENUM") and p.identifier not in SKIP]
    out = []
    for name in fields[kind]:
        v = getattr(thing, name, None)
        out.append(round(v, 5) if isinstance(v, float) else v if isinstance(v, (int, str, set)) or v is None else tuple(v))
    say(kind.__name__, [sorted(v) if isinstance(v, set) else v for v in out])


def nodes(tree, h, say):
    moves(tree, h)
    for n in tree.nodes:
        say(n.bl_idname, n.name, n.mute)
        plain(n, say)
        for s in n.inputs:
            v = getattr(s, "default_value", None)
            say(round(v, 5) if isinstance(v, float) else v if isinstance(v, (int, str)) or v is None
                else tuple(v) if hasattr(v, "__len__") else getattr(v, "name", ""))
        if n.type == "VALTORGB":
            say([(round(e.position, 5), tuple(e.color)) for e in n.color_ramp.elements])
        for name in ("image", "object", "node_tree"):
            if getattr(n, name, None):
                say(getattr(n, name).name)
    say([(l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier) for l in tree.links])


def dark(light):
    return light.energy == 0 and not light.animation_data


def seen(objects):
    """What the picture shows, and hidden things that shape it, such as the cutter in a boolean or a bevel."""
    out = [o for o in objects if not o.hide_render and not (o.type == "LIGHT" and dark(o.data))]
    for o in out:  # Grows while it is read, so a cutter's own cutter counts too.
        trees = [s.material.node_tree for s in o.material_slots if s.material and s.material.node_tree]
        for m in (*o.modifiers, *o.constraints, *filter(None, [o.data]), *(n for t in trees for n in t.nodes if n.type == "TEX_COORD")):
            for p in m.bl_rna.properties:
                if p.type != "POINTER":
                    continue
                v = getattr(m, p.identifier)
                for other in [v] if isinstance(v, bpy.types.Object) else v.all_objects if isinstance(v, bpy.types.Collection) else ():
                    if other not in out:
                        out.append(other)
    return out


def moves(thing, h):
    """Its keys, because the blur reads the frames on both sides."""
    a = getattr(thing, "animation_data", None)
    if not a or not a.action:
        return
    from bpy_extras.anim_utils import action_get_channelbag_for_slot
    bag = action_get_channelbag_for_slot(a.action, a.action_slot)
    for c in bag.fcurves if bag else ():
        co = np.empty(len(c.keyframe_points) * 2, "f")
        c.keyframe_points.foreach_get("co", co)
        h.update(f"{c.data_path}{c.array_index}".encode() + co.round(5).tobytes())
