"""Pose a character in metres and degrees. Faces -Y, +X is left.
Cast uses native bone units (eyes 1.33 m, top of curl 2.02 m).

    a = st.actor("hero", place=(0, 0), turn=15)
    a.key(0, {"hand_l": (.58, -.15, -.22), "face": {"wide": .2}})
    a.key(.4, {"bend": 15, "hand_l": (.48, -.48, .17)}, "snap",
          late={"hands": .08}, arc={"hand_l": (.12, 0, .04), "head": -5})
    a.plant("r", 0, .8)
    a.hold(.4, 1.6)

a.key(time, pose, arrive="ease", late=None, arc=None) carries omitted values
forward, including individual face properties. Arrivals: ease, snap (settle),
slam (accelerate into impact), drift, overshoot, linear, and through: a
breakdown he passes at speed without stopping (the next key: ease, drift or
through). late overrides delays in seconds for hips, chest, head, arms, hands,
feet, ears, face or any control. Default lead: face 2 frames early, hips on
time, chest, head, hands, ears follow. arc is a midway offset per control
(head in degrees, hand_l etc in metres), or a number for both hands' vertical
arc. Keys bake onto a.rig at finish, order 10. a.bones maps control names to
pose bones. a.st is the stage.

place=(x,y) world, turn positive towards +X. up, side (+X), fwd (-Y) shift
the hips. tip/roll/twist hips, bend/lean/coil spine, nod/tilt/head relative
head angles: positive forward/down, towards +X, around Z towards +X.
squash, head_squash are fractional height changes (negative compresses).
ears in degrees outward, one number or (L,R).
Crouch: up down to -.25, the trousers bulge and the belly settles by itself.
Sit on the floor: up=-.235, tip=-6, foot_l/r=(+-.05,-.24,0), toe_l/r=30.

hand_l/r = paw centre relative to rest chest origin, follows chest rotation.
Left out, the arms hang close as at rest: about (+-.59,-.08,-.34). On the
belly (+-.22,-.55,.01). Keep them close; hold them out only for a reason.
The paw continues the forearm and its palm turns by itself: back to the body
when hanging, to the front when raised, down when pushed out. palm_l/r =
(x,y,z) faces it elsewhere, in chest axes, (0,-1,0) to the front; None lets go.
wrist_l/r = (bend to the palm, to the thumb, twist), or twist alone. It bends
40 degrees, 22 to the palm when closed, 22 to the thumb.
grip_l/r = "relaxed", "open", "fist", "point", "thumb", or a part of one:
{"fist": .5}; None spreads the paw as the arm goes up or right out.
elbow_l/r = pole direction (x,y,z) or swivel degrees.
foot_l/r = offset from rest ankle in actor axes, heel_l/r lifts heel
about toes, toe_l/r lifts toes about heel (degrees).
Hands and feet also take ("world",x,y,z). look = world point, Blender object
or None to release. face = rig face properties (blink.L/R, half.L/R, happy.L/R,
wide, look_x/y, big_smile, flat, frown, small_o, yawn, blush, brow_*); blink,
half, happy address both sides. smile_bias lifts one corner (-1..1).

a.hold(start,end) breathes, drifts and blinks.
a.plant("l"|"r",start,end,on=None) pins the foot where it is at start, in the
world or riding on a moving object.
a.lock("l"|"r",start,end,target,offset=(0,0,0)) pins a paw, palm inwards, to an
object (offset in its local axes) or to his own "head", "chest" or "hips"
(offset from that bone's rest origin: cheek +-.62,-.4,.2 from the head, mouth
+-.13,-.62,.1 with nod 12, waist +-.5,-.1,.15 from the hips).
a.balance("l"|"r",pose) returns a pose weighted over one foot. mirror(pose)
or a.mirror(pose) reflects a pose across X. For other FK rigs use
st.actor("Rig", file="...blend", mapping={"hips":"Pelvis", "thigh.L":...})
with a Z-up, -Y facing rest pose, applied transforms and two-bone limbs.
"""
from math import atan2, cos, degrees, pi, radians, sin, sqrt, tanh
from pathlib import Path
import bpy
from mathutils import Euler, Matrix, Quaternion, Vector


CAST = Path("/tmp/cl/ms/cast/cast.blend")
SIDES = {"l": 1, "r": -1}
PALM = Vector((-.868, 0, -.497))  # where a left palm faces at rest, on a rig that doesn't say
GROUPS = {
    "hips": "place turn up side fwd tip roll twist squash",
    "chest": "bend lean coil",
    "head": "nod tilt head head_squash look",
    "arms": "elbow_l elbow_r",
    "hands": "hand_l hand_r wrist_l wrist_r palm_l palm_r grip_l grip_r",
    "feet": "foot_l foot_r heel_l heel_r toe_l toe_r",
    "ears": "ears",
    "face": "face",
}
GRIPS = "open", "fist", "point", "thumb"
GROUP = {key: group for group, keys in GROUPS.items() for key in keys.split()}


def mirror(pose):
    result = {}
    for key, value in pose.items():
        if key.endswith(("_l", "_r", ".L", ".R")):
            key = key[:-1] + {"l":"r", "r":"l", "L":"R", "R":"L"}[key[-1]]
        if key == "face":
            value = mirror(value)
        elif key in ("turn", "side", "roll", "twist", "lean", "coil", "tilt", "head", "look_x", "smile_bias"):
            value = -value
        elif key == "ears" and isinstance(value, (list, tuple)):
            value = value[::-1]
        elif key in ("place", "look") or key.startswith(("hand_", "foot_", "elbow_", "palm_")):
            if isinstance(value, (tuple, list, Vector)):
                value = ("world", -value[1], *value[2:]) if value[0] == "world" else (-value[0], *value[1:])
        result[key] = value
    return result


def _spacing(style, t):
    if style in ("ease", "through"):
        return t*t*(3-2*t)
    if style == "snap":
        return 1-(1-t)**4 + .055*sin(pi*t)**3
    if style == "overshoot":
        return 1+(t-1)**2*(2.8*t-1)
    if style == "slam":
        return t**2.7
    if style == "drift":
        return t + .035*sin(2*pi*t)
    if style == "linear":
        return t
    raise ValueError(f"unknown arrival {style}")


def _soft(deg, limit):
    edge = .78 * limit
    if abs(deg) <= edge:
        return deg
    return (1 if deg > 0 else -1) * (edge + .22*limit*tanh((abs(deg)-edge)/(.22*limit)))


def _rotation(pitch=0, roll=0, yaw=0):
    return Euler(tuple(map(radians, (pitch, roll, yaw)))).to_quaternion()


def _load(st, name, file):
    path = Path(file) if file else CAST
    if not file and not path.exists():
        path, name = Path("/tmp/cl/ms/blend/g.blend"), "Bear rig"
    st.path(path)
    with bpy.data.libraries.load(str(path)) as (src, dst):
        if name in src.collections:
            dst.collections = [name]
        else:
            names = list(src.objects)
            dst.objects = names.copy()
    if dst.collections:
        collection = dst.collections[0]
        st.scene.collection.children.link(collection)
        rig = next(o for o in collection.all_objects if o.type == "ARMATURE")
    else:
        rig = dst.objects[names.index(name)]
        for obj in [rig, *rig.children_recursive]:
            st.link(obj)
    rig.scale = (1, 1, 1)
    return rig


def _mix(a, b, u):
    if isinstance(a, (tuple, list, Vector)):
        return tuple(x+(y-x)*u for x, y in zip(a, b))
    return a+(b-a)*u


def _point(target):
    return target.matrix_world.translation if isinstance(target, bpy.types.Object) else Vector(target)


def _trousers(rig):
    # A plush cuff has no knee crease. Give the entire ring one moving frame,
    # then blend the fabric above it into the pelvis instead of folding a shin.
    view = bpy.context.view_layer
    old = view.objects.active
    view.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for side, sign in SIDES.items():
        b = rig.data.edit_bones.new("cuff."+side.upper())
        b.head, b.tail = (sign*.213,.004,.08), (sign*.213,.004,.28)
    bpy.ops.object.mode_set(mode="OBJECT")
    view.objects.active = old
    for obj in rig.children:
        name = obj.name.split("/")[-1].split(".")[0]
        if name not in {"Overalls","Suit","Turn-ups"}:
            continue
        groups = obj.vertex_groups
        cuffs = [groups.new(name="cuff."+s) for s in "LR"]
        for v in obj.data.vertices:
            x,y,z = v.co
            if z > .57:
                continue
            ring = name=="Turn-ups"
            # Even spacing up the leg: an eased one lets the middle overtake the hem in a crouch.
            t = min(1.,max(0.,(.57-z)/.37))
            weight = 1 if ring else .75*t+.25*_spacing("ease", t)
            side = 1 if ring else _spacing("ease",min(1.,abs(x)/.095))
            for g in [vg.group for vg in v.groups]:
                groups[g].remove([v.index])
            if z < .16 and name=="Suit":
                sole = _spacing("ease", min(1.,(.16-z)/.065))
                groups["foot.L" if x>0 else "foot.R"].add([v.index], sole, "REPLACE")
            else:
                sole = 0.
            if weight<1:
                groups["hips"].add([v.index],1-weight,"REPLACE")
            for j,group in enumerate(cuffs):
                blend = .5+.5*side*(1 if (j==0)==(x>0) else -1)
                if blend:
                    group.add([v.index],blend*(weight-sole),"REPLACE")


def _folds(rig):
    """Where the cloth goes when a leg shortens: out all round on a standing leg, over the knee on a lifted one."""
    result = {s: [] for s in SIDES}
    for obj in rig.children:
        if obj.name.split("/")[-1].split(".")[0] not in {"Overalls", "Suit"}:
            continue
        if not obj.data.shape_keys:
            obj.shape_key_add(name="rest", from_mix=False)
        for s, sign in SIDES.items():
            fold, knee = (obj.shape_key_add(name=n+s.upper(), from_mix=False) for n in ("Fold.", "Knee."))
            for v, w in zip(fold.data, knee.data):
                x,y,z = v.co
                if .17 < z < .56:
                    side = _spacing("ease", max(0, min(1, .5+sign*x/.2)))
                    bell = side * sin(pi*((z-.17)/.39)**.6)**2
                    v.co += Vector((x,y,0)).normalized() * .09 * bell
                    front = _spacing("ease", max(0, min(1, .5-y/.3)))
                    w.co += Vector((0,-.1*front-.13*(1-front),.03*front)) * bell
            result[s].append((fold, knee))
    return result


def _smirk(rig):
    # The lip edge and underlying muzzle need the same displacement or the lip floats.
    for obj in rig.children:
        if obj.name.split("/")[-1].split(".")[0] not in {"Head", "Smile", "Mouth", "Tongue"}:
            continue
        shape = obj.shape_key_add(name="Smile bias", from_mix=False)
        shape.slider_min = -1
        for v in shape.data:
            x,y,z = v.co
            if abs(x)<.23 and y<-.32 and abs(z-1.14)<.125:
                falloff = max(0, min(1,(.23-abs(x))/.1,(.125-abs(z-1.14))/.065))
                v.co.z += .024 * (x/.12) * falloff
        yield shape


def _paw(rig, bone):
    """How far the middle of the left paw lies from its wrist, measured on the mesh."""
    mesh = next(o for o in rig.children if o.name.split("/")[-1].split(".")[:2] == ["Hand", "L"])
    along = (bone.tail_local-bone.head_local).normalized()
    bpy.context.view_layer.update()
    into = rig.matrix_world.inverted() @ mesh.matrix_world
    return max((into@v.co-bone.head_local).dot(along) for v in mesh.data.vertices)/2


def _position(p):
    return Vector((*p["place"], 0)), _rotation(yaw=p["turn"])


class Actor:
    mirror = staticmethod(mirror)

    def __init__(self, st, name, place, turn, file, mapping):
        self.st, self.name = st, name
        self.rig = rig = _load(st, name, file)
        self.folds = {}
        if file is None:
            _trousers(rig)
            self.folds = _folds(rig)
        self.bones = bones = {p.name: p for p in rig.pose.bones}
        bones.update({k: bones[v] for k,v in (mapping or {}).items()})
        self.rest = {k:b.bone.head_local.copy() for k,b in bones.items()}
        self.bear = file is None
        self.keys, self.holds, self.plants, self.locks = {}, [], [], []
        self.base = dict.fromkeys(GROUP, 0.)
        self.base.update(place=place, turn=turn, look=None, ears=(0,0), face={},
                         palm_l=None, palm_r=None, grip_l=None, grip_r=None)
        rig.rotation_mode = "XYZ"
        rig.location = (*place, 0)
        rig.rotation_euler.z = radians(turn)
        for b in bones.values():
            for constraint in b.constraints:
                # The cast keeps the limits on its wrists; _arm stays inside them.
                if constraint.type in ("IK", "COPY_ROTATION") or constraint.type == "LIMIT_ROTATION" and not (
                        self.bear and b.name.startswith("hand.")):
                    constraint.mute = True
            if "ik" in b:
                b["ik"] = 0.
        # hand_l and hand_r place the middle of the paw; on another rig they place the wrist.
        self.paw = _paw(rig, bones["hand.L"].bone) if self.bear else 0
        for s in SIDES:
            end = "." + s.upper()
            self.base["foot_"+s] = (0,0,0)
            bone = bones["hand"+end].bone
            along = (bone.tail_local-bone.head_local).normalized()
            self.base["hand_"+s] = tuple(self.rest["hand"+end]+along*self.paw-self.rest["chest"])
            for part in ("thigh", "shin", "foot", "upper_arm", "forearm", "hand"):
                bones[part+end].bone.inherit_scale = "NONE"
        if "face" in bones:
            self.base["face"] = dict(bones["face"].items())
        self.delays = dict(look=-2, chest=.6, head=1., arms=1.3, hands=1.8, ears=2.2, face=-2.)
        st.later(self._bake, order=10)

    def key(self, t, pose, arrive="ease", late=None, arc=None):
        if unknown := pose.keys()-GROUP.keys():
            raise ValueError(f"unknown pose controls {unknown}")
        pose = pose.copy()
        if "face" in pose:
            face = {}
            for k,v in pose["face"].items():
                if k in ("blink", "happy", "half", "brow_up", "brow_down"):
                    face[k+".L"] = face[k+".R"] = v
                else:
                    face[k] = v
            pose["face"] = face
        if isinstance(pose.get("ears"), (float,int)):
            pose["ears"] = (pose["ears"],)*2
        if isinstance(arc, (int,float)):
            arc = {"hand_"+s: (0,0,arc) for s in SIDES}
        frame = self.st.frame(t)
        if frame in self.keys:
            prev = self.keys[frame][0]
            pose = prev | pose | {"face": prev.get("face", {}) | pose.get("face", {})}
        self.keys[frame] = pose, arrive, late or {}, arc or {}
        return self

    def hold(self, start, end):
        self.holds.append((self.st.frame(start), self.st.frame(end)))
        for t in (start, end):
            self.keys.setdefault(self.st.frame(t), ({}, "ease", {}, {}))
        return self

    def plant(self, side, start, end, on=None):
        self.plants.append((side.lower(), self.st.frame(start), self.st.frame(end), on))
        return self

    def lock(self, side, start, end, target, offset=(0,0,0)):
        self.locks.append((side.lower(), self.st.frame(start), self.st.frame(end), target, Vector(offset)))
        return self

    def balance(self, side, pose):
        s = side.lower()
        p = self.base | pose
        value = p["foot_"+s]
        if value[0] == "world":
            place, facing = _position(p)
            foot = facing.inverted() @ (Vector(value[1:])-place)
        else:
            foot = self.rest["foot."+s.upper()] + Vector(value)
        return pose | {"side": foot.x - .42*sin(radians(p["roll"]+.6*p["lean"])),
                       "fwd": -foot.y - .42*sin(radians(p["tip"]+.6*p["bend"]))}

    def _tracks(self):
        tracks = {k: [] for k in self.base}
        p = self.base
        self.smile = list(_smirk(self.rig)) if self.bear and any(
            "smile_bias" in p.get("face", {}) for p,*_ in self.keys.values()) else []
        self.blinks = []
        last = None
        for frame, (delta, style, late, arc) in sorted(self.keys.items()):
            q = p | delta | {"face": p["face"] | delta.get("face", {})}
            rotation = sum(q[k]-p[k] for k in ("head", "turn", "coil", "twist"))
            if last is not None and abs(rotation)>32 and (not self.blinks or frame-self.blinks[-1]>10):
                self.blinks.append(last+max(1,round((frame-last)*(.23 if style=="snap" else .48))))
            for k, track in tracks.items():
                group = GROUP[k]
                lag = late.get(k, late.get(group))
                delay = self.delays.get(group, 0) if lag is None else lag*self.st.fps
                when = frame + delay
                if track:
                    when = max(track[-1][0]+.01, when)
                track.append((when, q[k], style, arc.get(k)))
            p, last = q, frame
        self.tracks = tracks
        for start, end in self.holds:
            if end-start > .85*self.st.fps:
                self.blinks.append(start + .65*(end-start))

    def _sample(self, k, f):
        track = self.tracks[k]
        choice = k.startswith(("palm_", "grip_"))
        if not track:
            return (None, None, 1) if choice else self.base[k]
        t0, a, before, _ = track[0]
        if f <= t0:
            return (a,a,1) if choice else a
        for i, (t1, b, style, arc) in enumerate(track[1:], 1):
            if f >= t1:
                t0, a, before = t1, b, style
                continue
            t = (f-t0)/(t1-t0)
            u = _spacing(style, t)
            if choice:
                return a, b, u
            carry = None
            if before == "through" and style in ("ease", "drift", "through"):
                carry = self._speed(track, i-1, (t1-t0)*t*(1-t)**2, carry)
            if style == "through":
                carry = self._speed(track, i, (t0-t1)*t*t*(1-t), carry)
            if a == b and arc is None and carry is None and k != "nod":
                return a
            if k == "face":
                return {n: _mix(a.get(n,0),v,u) for n,v in b.items()}
            if k == "look":
                # A saccade takes about two frames. The head follows the new fixation.
                return b if f >= min(t0+1, t1) else a
            if k.startswith(("hand_", "foot_")):
                return a,b,u,arc,carry
            if k.startswith(("elbow_", "wrist_")) and type(a) != type(b) and not (isinstance(a,(int,float)) and isinstance(b,(int,float))):
                return a if u < .5 else b
            value = _mix(a,b,u)
            if k=="nod" and arc is None:
                arc = min(5, abs(self._sample("head",t1)-self._sample("head",t0))*.085)
            if arc is not None:
                value = value + arc*4*u*(1-u) if isinstance(value, (int,float)) else tuple(Vector(value)+Vector(arc)*(4*u*(1-u)))
            if carry is not None:
                value = value+carry if isinstance(value, (int,float)) else tuple(x+y for x,y in zip(value,carry))
            return value
        return (a,a,1) if choice else a

    def _speed(self, track, i, amount, carry):
        """What the pace of travel through breakdown i adds, on top of `carry`."""
        if not 0 < i < len(track)-1:
            return carry
        (t0,a,*_), (t1,b,*_) = track[i-1], track[i+1]
        if isinstance(a, (int,float)) and isinstance(b, (int,float)):
            return (carry or 0) + (b-a)/(t1-t0)*amount
        if not (isinstance(a, (tuple,list)) and isinstance(b, (tuple,list)) and len(a)==len(b)==len(track[i][1])):
            return carry
        if a[0] == "world":
            a, b = a[1:], b[1:]
        return tuple(c + (y-x)/(t1-t0)*amount for x,y,c in zip(a, b, carry or (0,)*len(a)))

    def _pose(self, f):
        p = {k:self._sample(k,f) for k in GROUP}
        p["face"] = p["face"].copy()
        for start, end in self.holds:
            if start < f < end:
                # He breathes and his weight wanders. Both fade in and out, so neither edge shows.
                t, whole = (f-start)/self.st.fps, (end-start)/self.st.fps
                fade = min(.45, whole/2)
                fade = _spacing("ease", min(1, t/fade, (whole-t)/fade))
                breath = fade*(1-cos(2*pi*t/max(1.6, min(whole, 2.4))))/2
                drift = fade*sin(2*pi*t/max(2.6, 1.7*whole))
                p["bend"] -= 1.3*breath
                p["up"] += .005*breath
                p["squash"] += .012*breath
                p["nod"] += .8*breath
                p["lean"] += .9*drift
                p["tilt"] += 1.3*drift
                p["side"] += .006*drift
        for shape in self.smile:
            self._write(shape, "value", p["face"].get("smile_bias", 0))
        for blink in self.blinks:
            dt = (f-blink)*24/self.st.fps
            for side in "LR":
                amount = max(0, 1 - abs(dt)/(1.5 if dt<0 else 2.7))
                k = "blink."+side
                # Eyes that are shut with joy have nothing to blink.
                p["face"][k] = max(p["face"].get(k,0), _spacing("ease", amount)*(1-min(1, max(0, p["face"].get("happy."+side, 0)))))
                dt -= .17
        return p

    def _write(self, obj, prop, value):
        setattr(obj, prop, value)
        obj.keyframe_insert(data_path=prop, frame=self.frame)

    def _prop(self, bone, key, value):
        if key in bone:
            bone[key] = float(value)
            bone.keyframe_insert(data_path=f'["{key}"]', frame=self.frame)

    def _bone(self, name, rotation, stretch=1, shift=None):
        """Rotate in armature axes. Evaluate the hierarchy once, without scene updates."""
        bone = self.bones[name]
        rest = bone.bone.matrix_local
        basis = rest.to_quaternion()
        q = basis.inverted() @ rotation @ basis
        if name in self.previous and q.dot(self.previous[name]) < 0:
            q.negate()
        self.previous[name] = q
        bone.rotation_mode = "QUATERNION"
        self._write(bone, "rotation_quaternion", q)
        if shift is not None:
            self._write(bone, "location", basis.inverted() @ shift)
        if "squash" in bone:
            self._prop(bone, "squash", stretch-1)
            bone.scale = (stretch**-.5, stretch, stretch**-.5)
        elif "reach" in bone:
            self._prop(bone, "reach", (stretch-1)/.47316405)
            bone.scale.y = stretch
        elif name.startswith(("thigh.", "shin.", "forearm.", "upper_arm.")):
            if self.bear and name.startswith("forearm."):
                bone.scale.y = stretch
            else:
                self._write(bone, "scale", (1,stretch,1))
        parent = bone.parent
        kwargs = {}
        if parent:
            kwargs = dict(parent_matrix=self._parent_pose(parent),
                          parent_matrix_local=parent.bone.matrix_local)
        mat = bone.bone.convert_local_to_pose(bone.matrix_basis, rest, **kwargs)
        self.matrices[bone.name] = mat
        deform = mat @ rest.inverted()
        self.deform[name] = deform
        return deform

    def _parent_pose(self, bone):
        # A mapped skeleton can have extra spine or shoulder bones between controls.
        if bone.name in self.matrices:
            return self.matrices[bone.name]
        if not bone.parent:
            return bone.bone.matrix_local
        return self._parent_pose(bone.parent) @ bone.parent.bone.matrix_local.inverted() @ bone.bone.matrix_local

    def _origin(self, name):
        parent = self.bones[name].parent
        if parent is None:
            return self.rest[name].copy()
        return self._parent_pose(parent) @ parent.bone.matrix_local.inverted() @ self.rest[name]

    def _target(self, value, local, s=None):
        def convert(v):
            if v[0] == "world":
                return self.turn.inverted() @ (Vector(v[1:])-self.place)
            return local(Vector(v))
        if len(value) == 3 or value[0] == "world":
            return convert(value)
        a,b,u,arc,carry = value
        start, end = convert(a), convert(b)
        target = start.lerp(end,u)
        if carry is not None:
            on = ("world", *(x+y for x,y in zip(a[1:],carry))) if a[0]=="world" else tuple(x+y for x,y in zip(a,carry))
            target += convert(on)-start
        if arc is None:
            arc = (.13*SIDES[s],-.09,.11) if s else (0,0,0)
            arc = Vector(arc)*(end-start).length
        return target + Vector(arc)*(4*u*(1-u))

    def _foot(self, p, s):
        rest = self.rest["foot."+s.upper()]
        target = self._target(p["foot_"+s], lambda v: rest+v)
        yaw = Quaternion()
        for side, start, end, on in self.plants:
            if side == s and start <= self.frame <= end:
                ground = on.matrix_world if on else Matrix.Identity(4)
                if (s,start) not in self.anchors:
                    self.anchors[s,start] = ground.inverted() @ (self.place+self.turn@target), ground.to_quaternion().inverted() @ self.turn
                pin, facing = self.anchors[s,start]
                pin, facing = ground @ pin, ground.to_quaternion() @ facing
                self.slack[s] = self.frame, pin-(self.place+self.turn@target), self.turn.inverted()@facing
                target = self.turn.inverted() @ (pin-self.place)
                yaw = self.turn.inverted() @ facing
                break
        else:
            if s in self.slack:
                since, gap, facing = self.slack[s]
                rest_of = _spacing("ease", max(0, 1-(self.frame-since)/4))
                target = target + self.turn.inverted()@gap*rest_of
                yaw = yaw.slerp(facing, rest_of)
        pitch = p["heel_"+s]-p["toe_"+s]
        pivot = Vector((0, (-.23 if pitch>0 else .17)-rest.y, -rest.z))
        roll = _rotation(pitch)
        return target + yaw @ (pivot-roll@pivot), yaw @ roll

    def _length(self, name):
        return self.bones[name].bone.length

    def _joint(self, start, target, pole, a, b, sharpest):
        """The knee or elbow between start and target, and the target it can really reach."""
        ray = target-start
        axis = ray.normalized()
        near = sqrt(a*a+b*b-2*a*b*cos(radians(sharpest)))
        reach = max(near, min(ray.length, a+b))
        along = (a*a-b*b+reach*reach)/(2*reach)
        height = sqrt(max(0, a*a-along*along))
        normal = (pole-pole.dot(axis)*axis).normalized()
        return start+axis*along, normal*height, axis, start+axis*reach

    def _leg(self, end, target, hip, rotation):
        first, second = "thigh"+end, "shin"+end
        start = self._origin(first)
        upper = self.rest[second]-self.rest[first]
        lower = self.rest["foot"+end]-self.rest[second]
        length = (target-start).length
        stretch = min(1.17, max(1., length/(upper.length+lower.length)))
        a, b = upper.length*stretch, lower.length*stretch
        a = min(a, length+b-.004)
        centre, out, _, tip = self._joint(start, target, Vector((.24 if end==".L" else -.24,-1,0)), a, b, 0)
        joint = centre+out
        top = (hip@upper).rotation_difference(joint-start)@hip
        low = (hip@lower).rotation_difference(tip-joint)@hip
        self._bone(first, hip.inverted()@top, a/upper.length)
        self._bone(second, top.inverted()@low, stretch)
        self._bone("foot"+end, low.inverted()@rotation)

    def _clear(self, point, radius=0):
        """Project a paw or sleeve out of the animated belly, bib and cheeks."""
        for key, mid, radii in (("hips",(0,-.034,.51),(.59,.56,.51)),
                                ("chest",(0,0,.74),(.51,.51,.38)),
                                ("head",(0,-.03,1.4),(.755,.65,.585))):
            m = self.deform[key]
            local = m.inverted() @ point - Vector(mid)
            d = sqrt(sum((x/(r+radius))**2 for x,r in zip(local,radii)))
            if d < 1:
                if d < .01:
                    local.y = -1
                    d = 1/(radii[1]+radius)
                point = m @ (Vector(mid) + local/d)
        return point

    def _paw(self, p, s):
        chest = self.deform["chest"]
        centre = chest @ self.rest["chest"]
        target = self._target(p["hand_"+s], lambda v: centre+chest.to_quaternion()@v, s)
        for side,start,finish,obj,offset in self.locks:
            if s == side and start<=self.frame<=finish:
                if isinstance(obj,str):
                    centre = (self.bones[obj].bone.tail_local-self.rest[obj])/2
                    target, middle = (self.deform[obj] @ (self.rest[obj]+v) for v in (offset, centre))
                else:
                    target, middle = (self.turn.inverted() @ (obj.matrix_world @ v-self.place) for v in (offset, Vector()))
                self.held[s] = middle-target
        return self._clear(target) if self.bear else target

    def _arm(self, p, s, sign, target):
        end = "."+s.upper()
        parent = self.deform["chest"].to_quaternion()
        clavicle = "clavicle"+end
        if clavicle in self.bones:
            swing = Quaternion()
            if self.bear:
                origin = self._origin(clavicle)
                ray = target-origin
                towards = (parent@Vector((sign,0,0))).rotation_difference(ray)
                swing = Quaternion().slerp(towards, min(.46, max(0, (ray.length-.48)*2.3)))
            self._bone(clavicle,parent.inverted()@swing@parent)
            parent = swing@parent
        first, second, hand = "upper_arm"+end, "forearm"+end, "hand"+end
        start = self._origin(first)
        pole = p["elbow_"+s]
        if isinstance(pole,(int,float)):
            axis = (target-start).normalized()
            pole = Quaternion(axis,radians(sign*pole)) @ self.deform["chest"].to_quaternion() @ Vector((sign*.8,.62,-.75))
        else:
            pole = parent @ Vector(pole)
        upper = self.rest[second]-self.rest[first]
        lower = self.rest[hand]-self.rest[second]
        way = (self.bones[hand].bone.tail_local-self.rest[hand]).normalized()
        # Our cast has the palm on the hand bone's X.
        inside = sign*self.bones[hand].bone.matrix_local.to_3x3().col[0] if self.bear else PALM*Vector((sign,1,1))
        inside = (inside-inside.dot(way)*way).normalized()
        wrist = p["wrist_"+s]
        if isinstance(wrist,(int,float)):
            wrist = 0,0,wrist
        shape = self._shape(p["grip_"+s], target)
        # Shut fingers would go into the cuff.
        shut = min(1, max(0, sum(shape.values())-shape["open"])) if wrist[0] > 0 else 0
        flex = Quaternion(way.cross(inside), radians(_soft(wrist[0],40-18*shut)))
        thumb = Quaternion(inside*sign, radians(_soft(wrist[1],22)))
        turned = Quaternion(way, radians(sign*wrist[2]))
        bend = thumb @ flex @ turned
        grip = way*self.paw
        held = lower.normalized()*lower.length+bend@grip
        stretch = min(1.17, max(1., (target-start).length/(upper.length+held.length)))
        a, b = upper.length*stretch, held.length+lower.length*(stretch-1)
        centre, out, axis, target = self._joint(start, target, pole, a, b, 58 if self.bear else 0)
        joint = centre+out
        if self.bear:
            for _ in range(3):
                mid = joint.lerp(target,.45)
                push = self._clear(joint,-.03)-joint + 2*(self._clear(mid,-.025)-mid)
                if push.length < .001:
                    break
                out = (out+push-axis*push.dot(axis)).normalized()*out.length
                joint = centre+out
        # The paw goes on where the forearm points; a bent wrist moves the forearm, never the paw.
        along = (target-joint).normalized()
        for _ in range(6):
            aim = self._facing(p, s, sign, along, target, way, inside)
            along = (target-joint-aim@bend@grip).normalized()
        aim = self._facing(p, s, sign, along, target, way, inside, True)
        top = (parent@upper).rotation_difference(joint-start)@parent
        low = (parent@lower).rotation_difference(along)@parent
        now, want = low@inside, aim@turned@inside
        now, want = now-now.dot(along)*along, want-want.dot(along)*along
        twist = atan2(now.cross(want).dot(along), now.dot(want))
        last = self.twists.get(s, 0)
        self.twists[s] = twist = twist+2*pi*round((last-twist)/(2*pi))
        low = Quaternion(along, twist-min(1.48, max(-1.48, .5*twist)))@low
        self._bone(first,parent.inverted()@top,a/upper.length)
        self._bone(second,top.inverted()@low,stretch)
        self._bone(hand,low.inverted()@aim@bend)
        if "open" in self.bones[hand]:
            for name, amount in shape.items():
                self._prop(self.bones[hand], name, amount)

    def _facing(self, p, s, sign, along, target, way, inside, settle=False):
        """Turn a paw that points along `along` so its palm faces the natural way, or where the pose says."""
        chest = self.deform["chest"].to_quaternion()
        d = chest.inverted()@along
        # Hanging: to the body. Raised: to the front. Pushed forward or out: down. Across the front: to himself.
        auto = Vector()
        for size, face in ((-d.z,(-.75*sign,.6,-.1)), (d.z,(-.15*sign,-1,0)), (-d.y,(-.75*sign,0,-.65)), (d.y,(-sign,0,-.3)),
                           (sign*d.x,(0,-.55,-.8)), (-sign*d.x,(0,.9,-.45))):
            auto += max(0,size)**2*Vector(face)
        if s in self.held:
            # Round what he holds.
            auto = chest.inverted()@self.held[s]
        a, b, u = p["palm_"+s]
        a, b = (Vector(v).normalized() if v is not None else auto.normalized() for v in (a,b))
        face = chest@a.lerp(b,min(1,max(0,u)))
        if s in self.palms:
            face = face.lerp(chest@self.palms[s], .3)
        if settle:
            self.palms[s] = chest.inverted()@face
        face = face-face.dot(along)*along
        if face.length < .02:
            face = chest@Vector((-sign,0,0))
            face = face-face.dot(along)*along
        face.normalize()
        rest = Matrix((way, inside, way.cross(inside))).transposed()
        now = Matrix((along, face, along.cross(face))).transposed()
        return (now@rest.transposed()).to_quaternion()

    def _shape(self, value, target):
        """How much of each hand shape, between two values of grip_l or grip_r."""
        a, b, u = value
        local = self.deform["chest"].inverted()@target-self.rest["chest"]
        # Left alone, a paw spreads as the arm goes up or right out.
        spread = _spacing("ease", max(0,min(1,max((local.z-.02)/.3, (abs(local.x)-.66)/.16))))
        a, b = ({"open": spread} if v is None else {v: 1} if isinstance(v, str) else v for v in (a,b))
        return {name: _mix(a.get(name,0), b.get(name,0), min(1.1,max(-.1,u))) for name in GRIPS}

    def _body(self, p):
        feet = {s:self._foot(p,s) for s in SIDES}
        lift = feet["l"][0].z - feet["r"][0].z
        roll = p["roll"] - _soft(46*lift,6) if self.bear else p["roll"]
        hip = _rotation(_soft(p["tip"],45),_soft(roll,40),_soft(p["twist"],55))
        shift = Vector((p["side"],-p["fwd"],p["up"]))
        if self.bear:
            shift.z += min(.062, abs(lift)*.32)
        # A deep crouch settles the belly too, or the trousers fold up like a telescope.
        drop = (feet["l"][0].z+feet["r"][0].z)/2-self.rest["foot.L"].z-shift.z if self.bear else 0
        if self.bear:
            # Short legs stop folding; what is left of a squat goes into the body. Sitting back is free.
            under = max(0, 1-sum(abs(f.y-shift.y) for f,_ in feet.values())/2/.2)
            deep = max(0,drop-.13)*under
            shift.z += .75*deep
            drop += 1.2*deep
        height = 1+_soft(p["squash"]-.7*max(0,drop-.06),.24)
        for s,(foot,_) in feet.items():
            end = "."+s.upper()
            delta = self.rest["thigh"+end]-self.rest["hips"]
            delta.z *= height
            hip_to_foot = self.rest["hips"]+shift+hip@delta-foot
            limit = 1.12*(self._length("thigh"+end)+self._length("shin"+end))
            shift.z -= max(0,hip_to_foot.z-sqrt(max(.001,limit**2-hip_to_foot.xy.length_squared)))
        self._bone("hips",hip,height,shift)
        low = min(f.z for f,_ in feet.values())
        for s,(target, rotation) in feet.items():
            end = "."+s.upper()
            if self.bear:
                # A foot held clear of the other one hangs from its leg and turns with it.
                axis = self._origin("thigh"+end)-target
                length = axis.length/(self.rest["thigh"+end]-self.rest["foot"+end]).length
                swing = Vector((0,0,1)).rotation_difference(axis)
                lifted = _spacing("ease", max(0,min(1,(target.z-low-.05)/.13)))
                follow = lifted*_spacing("ease", max(0,min(1,(length-.2)/.5)))
                # Keep a planted foot rigid even on stairs or a rotating platform.
                if s not in self.slack or self.slack[s][0] != self.frame:
                    rotation = Quaternion().slerp(swing, .45*follow) @ rotation
            self._leg(end, target, hip, rotation)
            if self.bear:
                short = _soft(max(0,1-length)/.55, 1)
                for fold, knee in self.folds[s]:
                    self._write(fold, "value", short*(1-lifted))
                    self._write(knee, "value", short*lifted)
                ankle = self._origin("foot"+end)
                # A leg that sticks out, as in sitting, takes its cuff with it.
                out = degrees(swing.rotation_difference(Quaternion()).angle)
                cuff = rotation.slerp(swing, .36+max(.4*follow, .2*_spacing("ease", max(0,min(1,(out-35)/35)))))
                self._bone("cuff"+end,cuff,shift=ankle-self.rest["cuff"+end])
        spine = _rotation(_soft(p["bend"],65),_soft(p["lean"],55),_soft(p["coil"],75))
        half = Quaternion().slerp(spine,.5)
        self._bone("spine",half)
        chest = self._bone("chest",half)
        nod, turn = p["nod"], p["head"]
        if p["look"] is not None:
            point = self.turn.inverted() @ (_point(p["look"])-self.place)
            d = chest.to_quaternion().inverted() @ (point-chest@Vector((0,0,1.33)))
            aim = Vector((degrees(atan2(d.x,-d.y))*.8, -degrees(atan2(d.z,d.xy.length))*.73))
        else:
            aim = Vector((0,0))
        if self.gaze is None:
            self.gaze = aim
        turn += self.gaze.x
        nod += self.gaze.y
        self.gaze = self.gaze.lerp(aim, min(1., 8/self.st.fps))
        head = _rotation(_soft(nod,58),_soft(p["tilt"],50),_soft(turn,85))
        neck = Quaternion().slerp(head,.32) if "neck" in self.bones else Quaternion()
        if "neck" in self.bones:
            self._bone("neck",neck)
        deform = self._bone("head",neck.inverted()@head,1+_soft(p["head_squash"],.2))
        if p["look"] is not None:
            d = deform.inverted() @ point - Vector((0,0,1.33))
            p["face"].update(look_x=_soft(atan2(d.x,-d.y)*3,1), look_y=_soft(atan2(d.z,d.xy.length)*3,1))
        paws = {s:self._paw(p,s) for s in SIDES}
        gap = paws["l"]-paws["r"]
        if self.bear and gap.length < .285:
            normal = gap.normalized() if gap.length>.001 else chest.to_quaternion() @ Vector((1,0,0))
            for s,sign in SIDES.items():
                paws[s] = self._clear(paws[s]+normal*(sign*.5*(.285-gap.length)))
        for s,sign in SIDES.items():
            self._arm(p,s,sign,paws[s])
            ear = "ear."+s.upper()
            if ear in self.bones:
                self._bone(ear,_rotation(roll=sign*p["ears"][0 if sign>0 else 1]))
        if "face" in self.bones:
            for k,v in p["face"].items():
                self._prop(self.bones["face"],k,v)

    def _bake(self):
        self._tracks()
        self.previous, self.anchors, self.slack, self.palms, self.twists, self.gaze = {}, {}, {}, {}, {}, None
        scene = self.st.scene
        current = scene.frame_current
        animated = any(isinstance(o,bpy.types.Object) for _,_,_,o,_ in self.locks) or any(
            on for *_,on in self.plants) or any(
            isinstance(p.get("look"),bpy.types.Object) for p,*_ in self.keys.values())
        for self.frame in range(1,scene.frame_end+1):
            if animated:
                scene.frame_set(self.frame)
            self.matrices, self.deform, self.held = {}, {}, {}
            p = self._pose(self.frame)
            self.place,self.turn = _position(p)
            self._write(self.rig, "location", self.place)
            self._write(self.rig, "rotation_euler", (0,0,radians(p["turn"])))
            self._body(p)
        scene.frame_set(current)
