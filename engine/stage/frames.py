"""A scene script's side of `farm`. Two calls take the place of its render loop:

    for f in frames.asked(spec):        # "0-40", "0-342/2,372-515", or "farm" to be told one frame at a time
        ...pose the scene for frame f, frame_set included...
        frames.draw(scene, folder, f)

`farm` sends the next frame to whichever Mac is free, with the mark the frame had last time. A frame whose scene
still has that mark is not drawn again.
"""
import hashlib, marshal, operator, os, pathlib, re, struct, sys, time, zlib

import bpy
import numpy as np

job = None  # What farm asked for: the frame's last mark and the part of the picture to draw.
last = 0  # Samples of the frame drawn before.
other = None  # Folder, width and samples when farm wants others than this Blender was started with.
sizes = {}  # By scene: the picture's size as the script made it, and as it was set here.
SKIP = {"rna_type", "name_full", "session_uid", "persistent_uid", "users", "tag", "is_evaluated", "original", "filepath", "filepath_raw",
        "select", "show_viewport", "is_editmode", "bound_box", "frame_current", "frame_current_final",
        "frame_subframe", "frame_float", "stamp_note_text", "is_updated", "is_updated_data", "use_crop_to_border",
        "border_min_x", "border_min_y", "border_max_x", "border_max_y", "use_border", "execution_time", "resolution_x", "resolution_y", "samples",
        "active", "is_dirty", "is_missing", "is_library_indirect", "threads", "has_data", "bindcode"}
# Read in another way below, or nothing a picture shows. With the kind of thing in front, only there.
ASIDE = {"pixels", "packed_file", "packed_files", "render_slots", "animation_data", "preview", "asset_data", "library",
         "library_weak_reference", "override_library", "depsgraph", "objects", "all_objects", "active_layer_collection",
         "collection_objects", "collection_children", "vertices", "edges", "loops", "polygons", "loop_triangles",
         "loop_triangle_polygons", "uv_layers", "color_attributes", "vertex_colors", "vertex_normals", "polygon_normals",
         "corner_normals", "texture_paint_images", "texture_paint_slots", "edit_bones", "collections", "collections_all",
         "parent", "node", "nodes", "links", "view_center", "particle_system", "color_srgb",
         "Object.dimensions", "Object.matrix_local", "Bone.children", "FCurve.group", "Keyframe.co_ui",
         *(f"{kind}.{name}" for kind in ("Image", "UDIMTile") for name in ("size", "resolution", "depth", "channels", "is_float", "frame_duration"))}
BLANK = {"EMPTY", "CAMERA", "ARMATURE", "LATTICE", "SPEAKER"}
# Modifiers whose result comes from somewhere a script can't read in full, so they always count as changed.
UNSURE = {"NODES", "CLOTH", "SOFT_BODY", "FLUID", "PARTICLE_SYSTEM", "DYNAMIC_PAINT", "MULTIRES"}


def span(text):
    for part in text.split(","):
        part, _, step = part.partition("/")
        a, _, b = part.partition("-")
        yield from range(int(a), int(b or a) + 1, int(step or 1))


def rest():
    """Turns modifiers off outside the render, which has its own copy of the scene. Otherwise every frame_set works them
    out a second time for nobody. Things with a simulation keep all of theirs, because the render takes over what was
    worked out here."""
    for o in bpy.data.objects:
        if any(m.type in UNSURE | {"COLLISION", "SURFACE"} for m in o.modifiers):
            continue
        for m in o.modifiers:
            if m.show_viewport and m.type != "ARMATURE":
                m.show_viewport = False


def fit(scene):
    """Gives the picture the size that farm wants, in the shape the script gave it, once or on every frame."""
    r = scene.render
    full, ours = sizes.get(scene.name, (None, None))
    if (r.resolution_x, r.resolution_y) != ours:
        full = r.resolution_x, r.resolution_y
    share = other[1] / int(sys.argv[-3])
    ours = full if share == 1 else tuple(round(n * share / 2) * 2 for n in full)
    sizes[scene.name] = full, ours
    r.resolution_x, r.resolution_y = ours


def asked(text):
    """Measure shapes before the loop: in it, an evaluated mesh comes without most of its modifiers."""
    global job, other
    if bpy.app.background:
        rest()
    if text != "farm":
        yield from span(text)
        return
    while True:
        tell("ready")
        while True:
            line = sys.stdin.readline().rstrip("\n")
            if not line:
                return
            if not line.startswith("SET "):
                break
            _, size, samples, folder = line.split(" ", 3)
            other = folder, int(size), int(samples)
        f, mark, *box = line.split()
        job = mark, [float(v) for v in box]
        if other:
            fit(bpy.context.scene)  # Before the script poses the frame, because it may look at the size.
        yield int(f)


def tell(words):
    """In one piece and on its own line, because Blender prints to the same place from other threads."""
    sys.stdout.flush()
    os.write(1, f"\nFARM {words}\n".encode())


def draw(scene, folder, f):
    global last
    r, own = scene.render, scene.cycles.samples
    if other:
        folder, _, samples = other
        fit(scene)
        scene.cycles.samples = max(1, round(own * samples / float(sys.argv[-2])))
    if job:
        known, box = job
        if known == ".":
            now = "."
        else:
            now = mark(scene)
            if now == known:
                scene.cycles.samples = own
                tell(f"same {f} {now}")
                return
        r.use_border = bool(box)
        r.use_crop_to_border = False
        if box:
            r.border_min_x, r.border_min_y, r.border_max_x, r.border_max_y = box
    began = time.time()
    r.filepath = f"{folder}/.{f:04d}-{os.getpid()}.png"  # Two Blenders may be on the same frame, and either may be stopped.
    # Cycles never lowers the samples of a scene it keeps, and then lays the grain out for too many. So a frame with fewer starts afresh.
    keep, r.use_persistent_data = r.use_persistent_data, r.use_persistent_data and scene.cycles.samples >= last
    last = scene.cycles.samples
    bpy.ops.render.render(write_still=True)
    r.use_persistent_data = keep
    scene.cycles.samples = own
    os.replace(bpy.path.abspath(r.filepath), f"{folder}/{f:04d}.png")
    if job:
        tell(f"done {f} {now} {time.time() - began:.2f}")
    else:
        print("SEC", f, round(time.time() - began, 2), flush=True)


def mark(scene):
    """A short name for everything that decides how this frame looks. Unsure means a new mark, so a new frame."""
    bpy.context.view_layer.update()  # A thing placed after frame_set still has its old matrix.
    look = Look()
    look.words += bpy.app.version_string, scene.frame_float
    asked = other[2] if other else float(sys.argv[-2])  # A final has more pixels and maybe samples than its draft, and still the same mark.
    look.numbers += round(scene.render.resolution_y / scene.render.resolution_x, 2), scene.cycles.samples / asked
    for part in (scene.render, scene.cycles, scene.cycles_curves, scene.eevee, scene.view_settings, scene.display_settings, *scene.view_layers):
        look.dig(part)
    look.moves(scene)
    for thing in (scene, *scene.view_layers):
        look.extra(thing)
    for thing in (scene.camera, scene.world, scene.compositing_node_group, scene.background_set, *seen(bpy.data.objects)):
        look.link(thing)
    if scene.sequence_editor and len(scene.sequence_editor.strips):
        look.unsure()
    return look.done()


def seen(objects):
    """What can show by itself. An empty's place is in the things it carries, and one that carries only hidden things may stand anywhere."""
    return [o for o in objects if not o.hide_render and (o.type not in BLANK or o.is_instancer) and not (o.type == "LIGHT" and dark(o.data))]


def dark(light):
    return light.energy == 0 and not light.animation_data


class Look:
    """Reads a scene into one short name: every thing it is given, and every thing those lead to, such as a material,
    its pictures, or the hidden cutter in a boolean. Numbers and words are gathered first, because text is slow."""

    def __init__(self):
        self.hash, self.numbers, self.words = hashlib.blake2b(digest_size=12), [], []
        self.things, self.met, self.parts, self.pulled = [], {}, set(), set()

    def done(self):
        for thing in self.things:  # Grows while it is read.
            self.read(thing)
        place = {o: i for i, o in enumerate(bpy.data.objects)}
        self.table(bpy.data.objects, [place[o] for o in self.things if isinstance(o, bpy.types.Object)])
        self.bulk(np.array(self.numbers, "d"))
        self.hash.update(marshal.dumps(self.words, 2))
        return self.hash.hexdigest()

    def bulk(self, a):
        self.hash.update(struct.pack("qI", a.size, zlib.crc32(a)))

    def unsure(self):
        self.numbers.append(time.time_ns())

    def link(self, thing):
        """Only an object goes by its name, which some materials read. The others get another one each time a scene makes them again."""
        self.words.append(thing and self.met.setdefault(thing, len(self.met)))
        if thing and len(self.met) > len(self.things):
            self.things.append(thing)

    def read(self, thing):
        if isinstance(thing, bpy.types.Object):
            return self.object(thing)
        if isinstance(thing, bpy.types.Scene) or getattr(thing, "source", "") == "VIEWER":  # That is what was just drawn.
            return
        self.dig(thing)
        self.moves(thing)
        self.extra(thing)
        if isinstance(thing, bpy.types.NodeTree):
            self.tree(thing)
        elif isinstance(thing, bpy.types.Collection):
            self.words += sorted(o.name for o in thing.objects if not o.hide_render)

    def own(self, thing):
        """Its own numbers and words. Gives back the names of its parts."""
        kind = type(thing)
        numbers, words, rows, flags, parts = kinds.get(kind) or shape(kind)
        self.words.append(kind.__name__)
        self.numbers += numbers(thing)
        self.words += words(thing)
        for name in rows:
            row = getattr(thing, name)[:]
            for v in row if row and hasattr(row[0], "__len__") else (row,):
                self.numbers.extend(v)
        for name in flags:
            self.words += sorted(getattr(thing, name))
        return parts

    def dig(self, thing):
        """Its own numbers and words, those of its parts, and what it points at."""
        for name in self.own(thing):
            v = getattr(thing, name)
            if name == "filepath":
                self.file(thing, v)
            elif name == "dof" and not v.use_dof:  # The last shot's focus is still in there.
                self.words.append(None)
            elif v is None or isinstance(v, bpy.types.ID):
                self.link(v)
                if isinstance(v, bpy.types.Collection) and isinstance(thing, (bpy.types.Modifier, bpy.types.ParticleSettings)):
                    for o in v.all_objects:
                        self.link(o)
            elif name == "attributes":
                for a in v:
                    if not a.name.startswith((".select", ".hide", ".uv_select", ".pn")):
                        self.words += a.name, a.domain, a.data_type
                        self.many(a.data, {"INT8": "b", "INT16_2D": "h"}.get(a.data_type))
                if isinstance(thing, bpy.types.Mesh):
                    self.words += *(u.active_render for u in thing.uv_layers), thing.color_attributes.render_color_index
            elif isinstance(v, bpy.types.bpy_prop_collection):
                self.many(v)
            else:
                self.words.append(getattr(v, "name", None))
                if v not in self.parts:  # Some lead back to where they came from.
                    self.parts.add(v)
                    self.dig(v)

    def many(self, things, code=None):
        """A list of parts, at once if they are of one kind and only numbers, such as the points of a rope."""
        self.numbers.append(len(things))
        if not len(things):
            return
        kind = type(things[0])
        if kind.__base__ is bpy.types.bpy_struct:
            _, words, _, flags, parts = kinds.get(kind) or shape(kind)
            if not flags and not parts and words is nothing:
                return self.table(things, code=code)
        for v in things:
            if v is None or isinstance(v, bpy.types.ID):
                self.link(v)
            else:
                self.dig(v)

    def table(self, things, rows=slice(None), code=None):
        """The numbers of many things of one kind, one property after the other."""
        n = len(things)
        full = rows == slice(None)
        for name, kind, width in columns(type(things[0])) if n else ():
            a = np.empty(n * width, code or kind)
            things.foreach_get(name, a)
            if not full:
                a = a.reshape(n, width)[rows]
            if name in ("co", "matrix_world", "matrix"):
                np.round(a, 5, out=a)
                a += 0
            self.bulk(a)

    def object(self, o):
        self.words += o.name, o.type, o.lightgroup, o.parent and o.parent.name, o.parent_bone
        self.link(o.data)
        for slot in o.material_slots:
            self.words.append(slot.link)
            self.link(slot.material)
        self.link(o.instance_collection)
        self.dig(o.cycles)
        self.extra(o)
        lit = o.light_linking
        for c in (lit.receiver_collection, lit.blocker_collection):
            self.link(c)
            if c:
                self.words += sorted((x.name, m.light_linking.link_state) for x, m in zip(c.objects, c.collection_objects) if not x.hide_render)
                self.words += [m.light_linking.link_state for m in c.collection_children]
        for m in o.modifiers:
            if m.show_render:
                self.dig(m)
                if m.type in UNSURE:
                    self.unsure()
        for p in o.particle_systems:
            self.words += p.name, p.seed
            self.link(p.settings)
        if o.pose:
            self.table(o.pose.bones)
        if o.type == "MESH" and o.vertex_groups:
            self.words += [g.name for g in o.vertex_groups]
            self.words.append([[(g.group, g.weight) for g in v.groups] for v in o.data.vertices])
        self.pull(o)

    def pull(self, o):
        """The keys of a thing and of what carries or steers it, shown or not, because the blur reads the frames on both sides."""
        while o and o not in self.pulled:
            self.pulled.add(o)
            self.moves(o)
            self.moves(o.data)
            if o.parent_type.startswith("VERTEX"):
                self.link(o.parent)  # Carried by its surface, so by its shape too.
            for c in (*o.constraints, *(c for b in (o.pose.bones if o.pose else ()) for c in b.constraints)):
                self.own(c)
                for t in (c, *getattr(c, "targets", ())):
                    target = getattr(t, "target", None)
                    if target and target.type == "MESH" and (c.type == "SHRINKWRAP" or getattr(t, "subtarget", "")):
                        self.link(target)
                    self.pull(target)
            o = o.parent

    def tree(self, tree):
        for n in tree.nodes:
            self.words += n.bl_idname, n.name, n.mute
            self.dig(n)
            for s in (*n.inputs, *n.outputs):  # A Value node keeps its number on the way out.
                v = getattr(s, "default_value", None)
                if isinstance(v, (int, float)):
                    self.numbers.append(v)
                elif hasattr(v, "__len__") and not isinstance(v, str):
                    self.numbers.extend(v)
                elif isinstance(v, bpy.types.ID):
                    self.link(v)
                else:
                    self.words.append(v)
        self.words += [(l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier, l.is_muted) for l in tree.links]

    def moves(self, thing):
        a = getattr(thing, "animation_data", None)
        if not a:
            return
        self.words += a.action_blend_type, a.action_extrapolation, a.action_influence, a.use_nla
        self.curves(a.action, a.action_slot)
        for track in a.nla_tracks:
            self.dig(track)
            for strip in track.strips:
                self.curves(strip.action, strip.action_slot)
        self.many(a.drivers)

    def curves(self, action, slot):
        if action:
            from bpy_extras.anim_utils import action_get_channelbag_for_slot
            bag = action_get_channelbag_for_slot(action, slot)
            for c in bag.fcurves if bag else ():
                self.dig(c)
                self.words.append(bool(c.group and c.group.mute))

    def file(self, thing, name):
        """A file by name, size and date. What is in a picture is read only if no file vouches for it."""
        path = pathlib.Path(bpy.path.abspath(name, library=thing.id_data.library))
        files = [path]
        if path.name and (getattr(thing, "source", "") in ("SEQUENCE", "TILED") or getattr(thing, "is_sequence", False)):
            files = sorted(path.parent.glob(re.sub(r"<UDIM>|\d+(?=\D*$)", "*", path.name)))
        there = [(f.name, f.stat().st_size, int(f.stat().st_mtime)) for f in files if f.is_file()]
        self.words += path.name, there
        dirty = getattr(thing, "is_dirty", False)
        if getattr(thing, "packed_file", None) and not dirty:
            self.bulk(np.frombuffer(thing.packed_file.data, "u1"))
        elif isinstance(thing, bpy.types.Image) and (dirty or not there):
            px = np.empty(len(thing.pixels), "f")
            thing.pixels.foreach_get(px)
            self.bulk(px)

    def extra(self, thing):
        """What a scene script wrote on the thing itself, for its materials to read."""
        for key in thing.keys():
            v = thing[key]
            self.words += key, v if isinstance(v, (int, float, str)) else repr(v.to_list() if hasattr(v, "to_list") else v.to_dict() if hasattr(v, "to_dict") else v)


kinds, tables = {}, {}
nothing = lambda thing: ()


def left(kind):
    """The properties of this kind of thing that are read. A node's place and colour in the editor aren't."""
    drop = SKIP | ASIDE | ({p.identifier for p in bpy.types.Node.bl_rna.properties} if issubclass(kind, bpy.types.Node) else set())
    drop |= {"name"} if issubclass(kind, bpy.types.ID) else set()
    return [p for p in kind.bl_rna.properties if p.identifier not in drop and f"{kind.__name__}.{p.identifier}" not in ASIDE]


def shape(kind):
    """How to read this kind of thing: (numbers, words, rows of numbers, sets of words, parts)."""
    number = lambda p: p.type in ("BOOLEAN", "INT", "FLOAT")
    names = lambda test: [p.identifier for p in left(kind) if test(p)]
    file = ["filepath"] if "filepath" in kind.bl_rna.properties and kind is not bpy.types.RenderSettings else []
    kinds[kind] = (together(names(lambda p: number(p) and not p.is_array)),
                   together(names(lambda p: p.type == "STRING" or p.type == "ENUM" and not p.is_enum_flag)),
                   names(lambda p: number(p) and p.is_array), names(lambda p: p.type == "ENUM" and p.is_enum_flag),
                   names(lambda p: p.type in ("POINTER", "COLLECTION")) + file)
    return kinds[kind]


def together(names):
    if len(names) > 1:
        return operator.attrgetter(*names)
    return (lambda thing: (getattr(thing, names[0]),)) if names else nothing


def columns(kind):
    if kind not in tables:
        tables[kind] = [(p.identifier, {"BOOLEAN": "?", "FLOAT": "f"}.get(p.type, "i"), max(1, getattr(p, "array_length", 0))) for p in left(kind)
                        if p.type in ("BOOLEAN", "INT", "FLOAT") or p.type == "ENUM" and not p.is_enum_flag]
    return tables[kind]
