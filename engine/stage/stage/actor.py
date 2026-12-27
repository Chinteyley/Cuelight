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
slam (accelerate into impact), drift, overshoot, linear. late overrides delays
in seconds for hips, chest, head, arms, hands, feet, ears, face or any control.
Default lead: face 2 frames early, hips on time, chest, head, hands, ears follow.
arc is a midway offset per control (head in degrees, hand_l etc in metres), or
a number for both hands' vertical arc. Keys bake onto a.rig at finish, order 10.
a.bones maps control names to pose bones. a.st is the stage.

place=(x,y) world, turn positive towards +X. up, side (+X), fwd (-Y) shift
the hips. tip/roll/twist hips, bend/lean/coil spine, nod/tilt/head relative
head angles: positive forward/down, towards +X, around Z towards +X.
squash, head_squash are fractional height changes (negative compresses).
ears in degrees outward, one number or (L,R).
hand_l/r = paw centre relative to rest chest origin, follows chest rotation.
For the bear try (±.58,-.1,-.27) relaxed, (±.22,-.55,.01) on belly.
elbow_l/r = pole direction (x,y,z) or swivel degrees, wrist_l/r = (pitch,
roll,yaw) or twist degrees. foot_l/r = offset from rest ankle in actor axes,
heel_l/r lifts heel about toes, toe_l/r lifts toes about heel (degrees).
Hands and feet also take ("world",x,y,z). look = world point, Blender object
or None to release. face = rig face properties (blink.L/R, half.L/R, happy.L/R,
wide, look_x/y, big_smile, flat, frown, small_o, yawn, blush, brow_*); blink,
half, happy address both sides. smile_bias lifts one corner (-1..1).

a.hold(start,end) breathes, drifts and blinks. a.plant("l"|"r",start,end)
pins the foot at start in world space. a.lock("l"|"r",start,end,target,
offset=(0,0,0)) pins a paw to an object or own bone name in its local frame.
a.balance("l"|"r",pose) returns a pose weighted over one foot. mirror(pose)
or a.mirror(pose) reflects a pose across X. For other FK rigs use
st.actor("Rig", file="...blend", mapping={"hips":"Pelvis", "thigh.L":...})
with a Z-up, -Y facing rest pose, applied transforms and two-bone limbs.
"""
from math import atan2, degrees, radians, sin, pi, sqrt, tanh
from pathlib import Path
import bpy
from mathutils import Vector, Euler, Quaternion


CAST = Path("/tmp/cl/ms/cast/cast.blend")
SIDES = {"l": 1, "r": -1}
GROUPS = {
    "hips": "place turn up side fwd tip roll twist squash",
    "chest": "bend lean coil",
    "head": "nod tilt head head_squash look",
    "arms": "elbow_l elbow_r",
    "hands": "hand_l hand_r wrist_l wrist_r",
    "feet": "foot_l foot_r heel_l heel_r toe_l toe_r",
    "ears": "ears",
    "face": "face",
}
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
        elif key.startswith("wrist_") and not isinstance(value, (int, float)):
            value = value[0], -value[1], -value[2]
        elif key in ("place", "look") or key.startswith(("hand_", "foot_", "elbow_")):
            if isinstance(value, (tuple, list, Vector)):
                value = ("world", -value[1], *value[2:]) if value[0] == "world" else (-value[0], *value[1:])
        result[key] = value
    return result


def _spacing(style, t):
    if style == "ease":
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
            if z > .48:
                continue
            ring = name=="Turn-ups"
            if name=="Suit" and z < .095:
                continue
            weight = 1 if ring else _spacing("ease", min(1.,max(0.,(.48-z)/.285)))
            side = 1 if ring else _spacing("ease",min(1.,abs(x)/.095))
            for g in [vg.group for vg in v.groups]:
                groups[g].remove([v.index])
            if z < .16 and name=="Suit":
                sole = _spacing("ease", (.16-z)/.065)
                groups["foot.L" if x>0 else "foot.R"].add([v.index], sole, "REPLACE")
            else:
                sole = 0.
            if weight<1:
                groups["hips"].add([v.index],1-weight,"REPLACE")
            for j,group in enumerate(cuffs):
                blend = .5+.5*side*(1 if (j==0)==(x>0) else -1)
                if blend:
                    group.add([v.index],blend*(weight-sole),"REPLACE")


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


def _position(p):
    return Vector((*p["place"], 0)), _rotation(yaw=p["turn"])


class Actor:
    mirror = staticmethod(mirror)

    def __init__(self, st, name, place, turn, file, mapping):
        self.st, self.name = st, name
        self.rig = rig = _load(st, name, file)
        if file is None:
            _trousers(rig)
        self.bones = bones = {p.name: p for p in rig.pose.bones}
        bones.update({k: bones[v] for k,v in (mapping or {}).items()})
        self.rest = {k:b.bone.head_local.copy() for k,b in bones.items()}
        self.bear = file is None
        self.keys, self.holds, self.plants, self.locks = {}, [], [], []
        self.base = dict.fromkeys(GROUP, 0.)
        self.base.update(place=place, turn=turn, look=None, ears=(0,0), face={})
        rig.location = (*place, 0)
        rig.rotation_euler.z = radians(turn)
        for b in bones.values():
            for constraint in b.constraints:
                if constraint.type in ("LIMIT_ROTATION", "IK", "COPY_ROTATION"):
                    constraint.mute = True
            if "ik" in b:
                b["ik"] = 0.
        for s, sign in SIDES.items():
            end = "." + s.upper()
            self.base["foot_"+s] = (0,0,0)
            self.base["hand_"+s] = (sign*.584,-.107,-.245) if self.bear else tuple(self.rest["hand"+end]-self.rest["chest"])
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

    def plant(self, side, start, end):
        self.plants.append((side.lower(), self.st.frame(start), self.st.frame(end)))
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
        if not track:
            return self.base[k]
        t0, a, *_ = track[0]
        if f <= t0:
            return a
        for t1, b, style, arc in track[1:]:
            if f >= t1:
                t0, a = t1,b
                continue
            if a == b and arc is None and k != "nod":
                return a
            t = (f-t0)/(t1-t0)
            u = _spacing(style, t)
            if k == "face":
                return {n: _mix(a.get(n,0),v,u) for n,v in b.items()}
            if k == "look":
                # A saccade takes about two frames. The head follows the new fixation.
                return b if f >= min(t0+1, t1) else a
            if k.startswith(("hand_", "foot_")):
                return a,b,u,arc
            if k.startswith(("elbow_", "wrist_")) and type(a) != type(b) and not (isinstance(a,(int,float)) and isinstance(b,(int,float))):
                return a if u < .5 else b
            value = _mix(a,b,u)
            if k=="nod" and arc is None:
                arc = min(5, abs(self._sample("head",t1)-self._sample("head",t0))*.085)
            if arc is not None:
                value = value + arc*4*u*(1-u) if isinstance(value, (int,float)) else tuple(Vector(value)+Vector(arc)*(4*u*(1-u)))
            return value
        return a

    def _pose(self, f):
        p = {k:self._sample(k,f) for k in GROUP}
        p["face"] = p["face"].copy()
        for start, end in self.holds:
            if start < f < end:
                t = (f-start)/(end-start)
                rise = sin(pi*t)**2
                p["bend"] -= 1.15*rise
                p["tilt"] += .8*rise
                p["up"] += .004*rise
                p["squash"] += .009*rise
        for shape in self.smile:
            self._write(shape, "value", p["face"].get("smile_bias", 0))
        for blink in self.blinks:
            dt = (f-blink)*24/self.st.fps
            for side in "LR":
                amount = max(0, 1 - abs(dt)/(1.5 if dt<0 else 2.7))
                k = "blink."+side
                p["face"][k] = max(p["face"].get(k,0), _spacing("ease", amount))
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
            kwargs = dict(parent_matrix=self.matrices.get(parent.name, parent.bone.matrix_local),
                          parent_matrix_local=parent.bone.matrix_local)
        mat = bone.bone.convert_local_to_pose(bone.matrix_basis, rest, **kwargs)
        self.matrices[bone.name] = mat
        deform = mat @ rest.inverted()
        self.deform[name] = deform
        return deform

    def _origin(self, name):
        b = self.bones[name]
        parent = b.parent
        if parent is None or parent.name not in self.matrices:
            return self.rest[name].copy()
        return self.matrices[parent.name] @ parent.bone.matrix_local.inverted() @ self.rest[name]

    def _target(self, value, local, s=None):
        def convert(v):
            if v[0] == "world":
                return self.turn.inverted() @ (Vector(v[1:])-self.place)
            return local(Vector(v))
        if len(value) == 3 or value[0] == "world":
            return convert(value)
        a,b,u,arc = value
        start, end = convert(a), convert(b)
        target = start.lerp(end,u)
        if arc is None:
            arc = (.13*SIDES[s],-.09,.11) if s else (0,0,0)
            arc = Vector(arc)*(end-start).length
        return target + Vector(arc)*(4*u*(1-u))

    def _foot(self, p, s):
        rest = self.rest["foot."+s.upper()]
        target = self._target(p["foot_"+s], lambda v: rest+v)
        yaw = Quaternion()
        for side, start, end in self.plants:
            if side == s and start <= self.frame <= end:
                if (s,start) not in self.anchors:
                    self.anchors[s,start] = self.place+self.turn@target, self.turn
                pin, facing = self.anchors[s,start]
                target = self.turn.inverted() @ (pin-self.place)
                yaw = self.turn.inverted() @ facing
        pitch = p["heel_"+s]-p["toe_"+s]
        pivot = Vector((0, -.23 if pitch>0 else .17, -rest.z))
        roll = _rotation(pitch)
        return target + yaw @ (pivot-roll@pivot), yaw @ roll

    def _length(self, name):
        return self.bones[name].bone.length

    def _chain(self, first, second, tip, target, pole, parent, rotation, palm=None):
        """Solve to the paw centre, including wrist rotation, not just the wrist."""
        start = self._origin(first)
        ray = target-start
        axis = ray.normalized()
        upper = self.rest[second]-self.rest[first]
        lower = self.rest[tip]-self.rest[second]
        grip = rotation@palm if palm is not None else Vector()
        stretch = min(1.17,max(1., (ray.length-grip.length)/(upper.length+lower.length)))
        for _ in range(2):
            bottom = lower*stretch+grip
            stretch = min(1.17, max(1.,stretch + (ray.length-bottom.length-upper.length*stretch)/(upper.length+lower.length)))
        bottom = lower*stretch+grip
        a,b = upper.length*stretch,bottom.length
        reach = max(.001,min(ray.length,a+b))
        a = min(a, reach+b-.004)
        along = (a*a-b*b+reach*reach)/(2*reach)
        height = sqrt(max(0, a*a-along*along))
        centre = start + axis*along
        normal = (pole-pole.dot(axis)*axis).normalized()
        joint = centre+normal*height
        if self.bear and palm is not None:
            for _ in range(3):
                mid = joint.lerp(target,.53)
                push = self._clear(joint,-.03)-joint + 2*(self._clear(mid,-.025)-mid)
                if push.length < .001:
                    break
                normal = (normal*height+push-axis*push.dot(axis)).normalized()
                joint = centre+normal*height
        top_rot = (parent@upper).rotation_difference(joint-start)@parent
        low_rot = (parent@bottom).rotation_difference(start+axis*reach-joint)@parent
        self._bone(first,parent.inverted()@top_rot,a/upper.length)
        self._bone(second,top_rot.inverted()@low_rot,stretch)
        self._bone(tip,rotation if palm is not None else low_rot.inverted()@rotation)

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
                    target = self.matrices[self.bones[obj].name] @ offset
                else:
                    target = self.turn.inverted() @ (obj.matrix_world @ offset-self.place)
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
        pole = p["elbow_"+s]
        if isinstance(pole,(int,float)):
            axis = (target-self._origin("upper_arm"+end)).normalized()
            pole = Quaternion(axis,radians(sign*pole)) @ self.deform["chest"].to_quaternion() @ Vector((sign*.8,.8,-.6))
        else:
            pole = parent @ Vector(pole)
        wrist = p["wrist_"+s]
        if isinstance(wrist,(int,float)):
            wrist = (0,sign*wrist,0)
        palm = Vector((sign*.029,-.02,-.052)) if self.bear else Vector()
        self._chain("upper_arm"+end,"forearm"+end,"hand"+end,target,pole,parent,
                    _rotation(*wrist), palm)

    def _body(self, p):
        feet = {s:self._foot(p,s) for s in SIDES}
        lift = feet["l"][0].z - feet["r"][0].z
        roll = p["roll"] - _soft(92*lift,18) if self.bear else p["roll"]
        hip = _rotation(_soft(p["tip"],45),_soft(roll,40),_soft(p["twist"],55))
        shift = Vector((p["side"],-p["fwd"],p["up"]))
        if self.bear:
            shift.z += min(.062, abs(lift)*.32)
        height = 1+_soft(p["squash"],.22)
        for s,(foot,_) in feet.items():
            end = "."+s.upper()
            delta = self.rest["thigh"+end]-self.rest["hips"]
            delta.z *= height
            hip_to_foot = self.rest["hips"]+shift+hip@delta-foot
            limit = 1.12*(self._length("thigh"+end)+self._length("shin"+end))
            shift.z -= max(0,hip_to_foot.z-sqrt(max(.001,limit**2-hip_to_foot.xy.length_squared)))
        self._bone("hips",hip,height,shift)
        for s,(target, rotation) in feet.items():
            end = "."+s.upper()
            pole = Vector((.24*SIDES[s],-1,0))
            self._chain("thigh"+end,"shin"+end,"foot"+end,target,pole,hip,rotation)
            if self.bear:
                ankle = self._origin("foot"+end)
                axis = self._origin("thigh"+end)-ankle
                swing = Vector((0,0,1)).rotation_difference(axis)
                cuff = rotation.slerp(swing, .36)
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
        self.previous, self.anchors, self.gaze = {}, {}, None
        scene = self.st.scene
        current = scene.frame_current
        animated = any(isinstance(o,bpy.types.Object) for _,_,_,o,_ in self.locks) or any(
            isinstance(p.get("look"),bpy.types.Object) for p,*_ in self.keys.values())
        for self.frame in range(1,scene.frame_end+1):
            if animated:
                scene.frame_set(self.frame)
            self.matrices, self.deform = {}, {}
            p = self._pose(self.frame)
            self.place,self.turn = _position(p)
            self._write(self.rig, "location", self.place)
            self._write(self.rig, "rotation_euler", (0,0,radians(p["turn"])))
            self._body(p)
        scene.frame_set(current)
