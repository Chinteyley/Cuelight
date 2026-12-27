"""Performances for the Stage bear, to call and then alter. Calls return the end time in seconds.

    from stage.moves import act, gait, dance, perform, alter, wait
    t = gait(a, "strut", "b1", [(0, 1), (0, 0)], tempo=120)
    t = act(a, "double_take", t, size=1.15, seed=3)
    t = dance(a, "disco", t, beats=8)
    t = perform(a, "Yes", t, exaggerate=1.2, twos=True)
    t = wait(a, t, t+1.5)
    alter(a, 2.1, 3.4, {"nod": -12, "hand_l": (0, 0, .1)}, face={"wide": 1})

ACTS, GAITS and DANCES list the choices. Speed 1 plays the authored timing,
size 1 plays full poses. A seed varies timing, strength and breathing. Use
mirror=True to switch the lead side. wait() keeps a pose alive between
moves, cut() moves him elsewhere for the next camera shot. All times are seconds or film cues.

A performance is a short score of poses. Every control moves from one to the next
with its own delay, wind-up and overshoot, and moves overlap where poses are close,
so nothing stops dead between them. It is written as a key on every frame, which is
why changes go through alter() rather than a single extra key in the middle.
"""
from math import atan2, ceil, cos, degrees, exp, floor, pi, radians, sin, tanh, tau
from pathlib import Path
from random import Random

from mathutils import Euler, Matrix, Vector


_FACES = {
    "": {}, "shut": dict(blink=1), "grin": dict(big_smile=1, happy=.85),
    "smile": dict(big_smile=.85), "oh": dict(small_o=1, wide=.95),
    "wide": dict(wide=.85), "hmm": dict(half=.68, flat=.6),
    "down": dict(frown=1, half=.45), "strain": dict(blink=.9, frown=.85),
    "sleep": dict(blink=1, small_o=.5), "yawn": dict(half=.85, yawn=1),
    "wink": {"blink.L": 1, "big_smile": 1}, "proud": dict(happy=.8, smile_bias=.9),
}
_CLEAR = {k: 0. for k in ("blink.L", "blink.R", "half.L", "half.R", "happy.L", "happy.R", "big_smile",
                          "wide", "small_o", "flat", "frown", "yawn", "smile_bias", "look_x", "look_y")}


def _face(name, eyes=0, lift=0):
    out = _CLEAR | {"look_x": eyes, "look_y": lift}
    for k, v in _FACES[name].items():
        out.update({k+".L": v, k+".R": v} if k in ("blink", "half", "happy") else {k: v})
    return out


def _pose(side=0, up=0, bend=0, lean=0, coil=0, left=(56,-14,-24), right=(-56,-14,-24), face="", *,
          roll=None, twist=None, fwd=0, tip=0, nod=0, tilt=0, head=0, squash=0, ears=0, eyes=0, lift=0,
          fl=(0,0,0), fr=(0,0,0), hl=0, hr=0, tl=0, tr=0, step=(0,0), turn=0, hop=None, gl=None, gr=None, bow=13):
    """A whole drawing. Centimetres and degrees. Hips oppose the shoulders unless told otherwise.

    left, right: paws from the chest. fl, fr: feet, hl.. heels, tl.. toes. step: the body's way across the
    floor from where the move began. hop=(cm, frames): airborne for that long before this pose lands.
    gl, gr: grips, open, fist, point or thumb. bow: the most his face may drop from the camera,
    since a big round head that bends shows nothing but skull.
    """
    def cm(v):
        return tuple(x/100 for x in v)

    return dict(side=side/100, up=up/100, fwd=fwd/100, tip=tip, roll=-side*.5 if roll is None else roll,
                twist=-coil*.36 if twist is None else twist, bend=bend, lean=lean, coil=coil,
                nod=min(nod, bow-bend-tip), tilt=tilt, head=head, squash=squash/100, head_squash=squash/250, ears=ears,
                hand_l=cm(left), hand_r=cm(right), foot_l=cm(fl), foot_r=cm(fr), heel_l=hl, heel_r=hr,
                toe_l=tl, toe_r=tr, face=_face(face, eyes, lift), step=(*cm(step), 0), spin=turn, hop=hop,
                grip_l=gl, grip_r=gr)


_REST = _pose(2, 0, 1, 0, -4, (56,-16,-24), (-58,-9,-23), tilt=2)

# Arrival: frames the move takes at 24 fps, how far it runs past the pose, how much it winds up.
_STYLES = {"slam": (3.4,.17,.05), "snap": (4.5,.12,.07), "hit": (6,.08,.05), "ease": (9,.025,.02),
           "slow": (17,0,0), "drift": (30,0,0), "spin": (13,.02,.03)}
# Frames each part trails the hips by, and how much looser it is.
_LAG = dict(up=(0,.9), squash=(-.3,1.7), side=(0,.7), fwd=(0,.7), tip=(0,.7), roll=(.2,.8), twist=(0,.8),
            bend=(.6,1), lean=(.7,1), coil=(.6,1.1), nod=(1.5,1.2), tilt=(1.9,1.35), head=(1.1,1),
            head_squash=(1,2), ears=(2.6,3.2), hand_l=(1.1,1.1), hand_r=(1.5,1.1), spin=(0,.2), step=(0,0),
            heel_l=(-.5,0), heel_r=(-.5,0), toe_l=(-.5,0), toe_r=(-.5,0))


def _travel(x, frames, over, wind):
    """0 to 1, arriving at x=0 with speed to spare, which then rings down. x in 24ths of a second."""
    if x <= -frames-4:
        return 0.
    if x < -frames:
        return -wind*sin(pi*(x+frames+4)/4)**2
    m = 2.1*over*frames
    if x < 0:
        w = 1+x/frames
        return w*w*(3-2*w) + m*(w**3-w*w)
    return 1 + m/frames*exp(-.27*x)*sin(.52*x)/.52


def _bell(x, frames):
    w = 1+x/frames
    return 4*w*(1-w) if 0 < w < 1 else 0.


def _previous(actor, t, key):
    f = actor.st.frame(t)
    return next((actor.keys[n][0][key] for n in sorted(actor.keys, reverse=True)
                 if n <= f+1e-6 and key in actor.keys[n][0]), actor.base[key])


def _entry(actor, t):
    """The pose a move starts from, feet and paws in the character's own frame."""
    p = {k: _previous(actor, t, k) for k in _LAG if k not in ("spin", "step")}
    place = Vector((*_previous(actor, t, "place"), 0))
    turn = Matrix.Rotation(radians(_previous(actor, t, "turn")), 3, "Z")
    for s in "lr":
        foot, hand = _previous(actor, t, "foot_"+s), p["hand_"+s]
        if foot[0] == "world":
            foot = tuple(turn.transposed() @ (Vector(foot[1:])-place) - actor.rest["foot."+s.upper()])
        p["foot_"+s] = foot
        if hand[0] == "world":
            p["hand_"+s] = _REST["hand_"+s]
    if isinstance(p["ears"], tuple):
        p["ears"] = sum(p["ears"])/2
    p.update({k: _previous(actor, t, k) for k in ("grip_l","grip_r")})
    return p | dict(face=_CLEAR | _previous(actor, t, "face"), spin=0., step=(0.,0.,0.)), place, turn


def _momentum(actor, t, now):
    """Speed at the join, per 24th of a second, so a chained move doesn't stop dead."""
    f = actor.st.frame(t)
    if not any(abs(n-f) < .5 for n in actor.keys) or not any(abs(n-f+1) < .5 for n in actor.keys):
        return {}
    before = _entry(actor, actor.st.time(f-1))[0]
    scale = actor.st.fps/24
    return {k: (Vector(now[k])-Vector(before[k]))*scale if isinstance(now[k], tuple) else (now[k]-before[k])*scale
            for k in _LAG if k not in ("spin", "step")}


_SYNC = dict.fromkeys(("hips","chest","head","hands","arms","feet","ears","face"), 0)
_NO_ARC = dict.fromkeys(("hand_l","hand_r","foot_l","foot_r"), (0,0,0)) | {"nod": 0}


def _frames(actor, start, end):
    """Whole frames of the shot in a range. Keys land on them, never between."""
    st = actor.st
    return range(ceil(st.frame(start)-1e-6), floor(st.frame(end)+1e-6)+1)


def _elapsed(st, frame, start, twos):
    # Hold the entire drawing for two output frames, even at a different playback speed.
    if twos:
        frame -= (frame-ceil(st.frame(start)-1e-6)) % 2
    return st.time(frame)-start


def _over_feet(actor, p, hips=True):
    """Keep his short legs able to follow. Out of reach, the floor would drag a planted foot along and the hips
    would drop to meet it. Hips come back to a standing foot, a foot in the air comes to the hips."""
    tilt = Euler([radians(p[k]) for k in ("tip","roll","twist")]).to_quaternion()
    place, turn = Vector((*p["place"],0)), Matrix.Rotation(radians(p["turn"]), 3, "Z")
    shift, feet = Vector((p["side"], -p["fwd"], 0)), {}
    for s in "lr":
        v, rest = p["foot_"+s], actor.rest["foot."+s.upper()]
        feet[s] = turn.transposed() @ (Vector(v[1:])-place)-rest if v[0] == "world" else Vector(v)
    joint = {s: tilt @ Vector((sign*.2,0,-.02)) - actor.rest["foot."+s.upper()] for s, sign in (("l",1), ("r",-1))}
    if hips:
        for _ in range(4):
            for s, foot in feet.items():
                gap = (shift+joint[s]-foot).xy
                far = gap.length
                if far > .15:
                    standing = 1-_smooth((foot.z-.02)/.06)
                    shift -= Vector((*gap,0)) * ((far-.15-.1*tanh((far-.15)/.1))/far*standing*.7)
        p["side"], p["fwd"] = shift.x, -shift.y
    for s, foot in feet.items():
        top = shift+joint[s]+Vector((0,0,.4+p["up"]))
        leg = foot-top
        if leg.length > .33 and foot.z > .01:
            foot = foot.lerp(top+leg*(.33/leg.length), _smooth((foot.z-.01)/.05))
            world = p["foot_"+s][0] == "world"
            p["foot_"+s] = ("world", *(place+turn@(foot+actor.rest["foot."+s.upper()]))) if world else tuple(foot)


def _off_cheeks(p):
    """Paws stay within an arm's length and outside the big head, wherever it is tilted."""
    head = Euler([radians(p[k]) for k in ("nod","tilt","head")]).to_matrix()
    centre = Vector((0,0,.3)) + head @ Vector((0,-.03,.39))
    for s, sign in (("l",1), ("r",-1)):
        paw, shoulder = Vector(p["hand_"+s]), Vector((.27*sign,.045,.12))
        for _ in range(5):
            arm = paw-shoulder
            if arm.length > .62:
                paw = shoulder+arm*(.62/arm.length)
            local = head.transposed() @ (paw-centre)
            deep = sum((x/r)**2 for x, r in zip(local, (.815,.71,.645)))**.5
            if .01 < deep < 1:
                paw = centre + head @ (local/deep)
        p["hand_"+s] = tuple(paw)


def _emit(actor, frame, pose):
    actor.key(actor.st.time(frame), pose, "linear", late=_SYNC, arc=_NO_ARC)


def _breathe(p, x, phase, amount=1.):
    """Nobody alive is ever completely still."""
    a = sin(x*tau/58+phase)*amount
    p["bend"] -= .8*a
    p["squash"] += .007*a
    p["tilt"] += .9*sin(x*tau/83+phase*2)*amount
    p["side"] += .004*sin(x*tau/97+phase)*amount
    for s, d in (("l",1), ("r",-1)):
        h = p["hand_"+s]
        p["hand_"+s] = (h[0]+.006*d*a, h[1], h[2]+.007*sin(x*tau/58+phase-.7)*amount)


def _play(actor, start, score, end, *, size, speed, seed, twos=False, pulse=None):
    """Perform a score of (frame, pose, style) and key it on every frame up to end."""
    rng = Random(seed)
    base, place, facing = _entry(actor, start)
    speeds = _momentum(actor, start, base)
    angle = _previous(actor, start, "turn")
    origin = _previous(actor, start, "place")
    phase = rng.uniform(0, tau)
    channels = {k: [] for k in _LAG}
    feet, faces, hops, grips = {"l": [], "r": []}, [], [], [(-99, base)]
    before, last = base, 0
    for frame, pose, style in score:
        if pose == "blink":
            faces.append((frame, "blink", None, 0))
            continue
        # Never vary the feet, or he shuffles between two poses on the same spot.
        pose = _scale(pose, size*rng.uniform(.96,1.04), size)
        frames, over, wind = _STYLES[style]
        if style == "drift":
            frames = max(4, frame-last)
        # A move can't start before the one it leaves has had its moment.
        frames = min(frames, max(2.5, 1.15*(frame-last)))
        for k, track in channels.items():
            lag, loose = _LAG[k]
            a, b = before[k], pose[k]
            if a == b:
                continue
            vector = isinstance(a, tuple)
            delta = Vector(b)-Vector(a) if vector else b-a
            arc = None
            if k.startswith("hand_"):
                lag += rng.uniform(-.35,.35)
                sign = 1 if k[-1] == "l" else -1
                arc = Vector((.15*sign,-.12,.1))*delta.length
            elif k == "up":
                # Weight passes from foot to foot through bent knees.
                arc = -min(.06, .24*abs(pose["side"]-before["side"]))
            track.append((frame+lag, frames, over*loose, wind if k not in ("spin","step") else 0, delta, arc))
        gone = {s: (Vector(pose["foot_"+s])+Vector(pose["step"]))-(Vector(before["foot_"+s])+Vector(before["step"]))
                for s in "lr"}
        both = all(g.xy.length > .025 for g in gone.values()) and not pose["hop"]
        lead = "l" if pose["side"]+pose["step"][0] > before["side"]+before["step"][0] else "r"
        for s, delta in gone.items():
            if delta.length > .001:
                grounded = max(before["foot_"+s][2], pose["foot_"+s][2]) < .02
                rise = min(.09, .5*delta.xy.length) if grounded and not pose["hop"] else 0
                hurry = -3.5 if both and s == lead else -.6
                feet[s].append((frame+hurry, min(6,max(4,frames)), delta, rise))
        faces.append((frame-(2 if style in ("slam","snap","hit") else 0), before["face"], pose["face"],
                      5 if style in ("ease","slow","drift") else 2.5))
        if abs(pose["head"]+pose["coil"]-before["head"]-before["coil"]) > 38:
            faces.append((frame-frames*.45, "blink", None, 0))
        grips.append((frame-min(frames,8)*.45, pose))
        if pose["hop"]:
            hops.append((frame, *pose["hop"]))
        before, last = pose, frame
    for f in _frames(actor, start, end):
        x = _elapsed(actor.st, f, start, twos)*24*speed
        p = {}
        for k, track in channels.items():
            v = Vector(base[k]) if isinstance(base[k], tuple) else base[k]
            if k in speeds:
                v = v + speeds[k]*(x*exp(-x/2.2))
            for at, frames, over, wind, delta, arc in track:
                v = v + delta*_travel(x-at, frames, over, wind)
                if arc is not None:
                    v = v + arc*_bell(x-at, frames)
            p[k] = tuple(v) if isinstance(base[k], tuple) else v
        step = Vector(p.pop("step"))
        for s, track in feet.items():
            v = Vector(base["foot_"+s])
            for at, frames, delta, rise in track:
                w = min(1., max(0., 1+(x-at)/frames))
                # Up, across, down. A foot that travels while it touches the floor is skating.
                v += Vector((*delta.xy*_smooth((w-.15)/.7), rise*sin(pi*w)))
                v.z += delta.z*_smooth(w*1.4 if delta.z > 0 else (w-.28)/.72)
            v -= step
            p["foot_"+s] = (v.x, v.y, max(0., v.z))
        face = base["face"]
        blink = 0.
        for at, old, new, frames in faces:
            if old == "blink":
                blink = max(blink, 1-abs(x-at)/2.6)
                continue
            w = min(1., max(0., 1+(x-at)/frames))
            if w > 0:
                face = {k: face.get(k,0)*(1-w)+v*w for k,v in (face | new).items()}
        for s in ("L","R"):
            face = face | {"blink."+s: max(face.get("blink."+s,0), blink)}
        p["face"] = face
        shape = next(q for at, q in reversed(grips) if x >= at)
        p["grip_l"], p["grip_r"] = shape["grip_l"], shape["grip_r"]
        for landing, height, airtime in hops:
            u = 1+(x-landing)/airtime
            if 0 < u < 1:
                rise = height/100*size*(1-abs(2*u-1)**2.2)
                p["up"] += rise
                p["squash"] += .07*abs(2*u-1)
                for s in "lr":
                    foot = p["foot_"+s]
                    p["foot_"+s] = (*foot[:2], foot[2]+rise)
            elif u >= 1:
                y = x-landing
                p["squash"] -= .13*exp(-.42*y)*sin(min(pi/2,y*1.1))*cos(.45*y)
        if pulse:
            # The groove. Knees give on every beat, whatever the pose.
            amount, period = pulse
            b = (x % period)/period
            give = exp(-4*b)*(1-exp(-26*b))*amount*size
            p["up"] -= give
            p["squash"] -= .8*give
            p["nod"] += 90*give
        _breathe(p, x, phase)
        p["place"] = tuple((Vector((*origin,0)) + facing @ step).xy)
        p["turn"] = angle + p.pop("spin")
        _over_feet(actor, p)
        _off_cheeks(p)
        _emit(actor, f, p)
    return end


def _scale(pose, size, feet=None):
    out = {}
    for key, value in pose.items():
        if key in ("face", "spin", "step", "hop", "grip_l", "grip_r"):
            out[key] = value
        elif isinstance(value, tuple):
            rest = _REST[key] if key.startswith("hand_") else (0,0,0)
            by = feet if feet and key.startswith("foot_") else size
            out[key] = tuple(a + (b-a)*by for a,b in zip(rest, value))
        else:
            out[key] = value * size
    return out


def _flip(actor, pose):
    step, spin, hop = pose["step"], pose["spin"], pose["hop"]
    out = actor.mirror({k: v for k,v in pose.items() if k not in ("step","spin","hop")})
    return out | dict(step=(-step[0],*step[1:]), spin=-spin, hop=hop)


def alter(actor, start, end, offsets, *, face=None, fade=.17):
    """Add offsets to every pose keyed in a range, and mix in a face, fading at both ends."""
    st = actor.st
    a, b, ramp = st.frame(start), st.frame(end), fade*st.fps
    for f in _frames(actor, start, end):
        w = min(1., (f-a)/ramp if ramp else 1, (b-f)/ramp if ramp else 1)
        w = w*w*(3-2*w)
        change = {}
        for k, v in offsets.items():
            now = _previous(actor, st.time(f), k)
            if isinstance(now, tuple) and now[0] == "world":
                v = Matrix.Rotation(radians(_previous(actor, st.time(f), "turn")), 3, "Z") @ Vector(v)
                change[k] = ("world", *(n+d*w for n,d in zip(now[1:], v)))
            elif isinstance(now, tuple):
                change[k] = tuple(n+d*w for n,d in zip(now, v if isinstance(v, (tuple,list)) else (v,)*len(now)))
            else:
                change[k] = now+v*w
        if face:
            now = _previous(actor, st.time(f), "face")
            pairs = {q: v for k,v in face.items()
                     for q in ((k+".L",k+".R") if k in ("blink","half","happy") else (k,))}
            change["face"] = {k: now.get(k,0)*(1-w)+v*w for k,v in pairs.items()}
        _emit(actor, f, change)


# Drawings shared by several scores.
_DIP = _pose(-4,-9,20,-8,-12,(52,-34,-22),(-62,4,-20),"shut",nod=4,squash=-11,ears=20)
_STAR = _pose(0,2,-6,0,0,(80,-10,72),(-80,-10,72),"grin",nod=-3,fl=(23,0,8),fr=(-23,0,8),tl=9,tr=9,
              squash=8,ears=-16)
_SUMO = _pose(0,-13,22,0,0,(56,-44,-16),(-56,-44,-16),"grin",nod=-22,fl=(16,0,0),fr=(-16,0,0),squash=-9,ears=16)
_FLOOR = _pose(-3,-12,24,-6,0,(55,-44,-25),(-51,-49,-25),"wide",tip=4,nod=-30,fl=(13,0,0),fr=(-13,0,0),
               squash=-9,ears=26)

# Frame at 24 fps, drawing, arrival. The next line starts from wherever the last one has got to.
ACTS = {
    "double_take": [
        (7, _pose(-6,0,4,-6,10,(56,-14,-24),(-58,-6,-22),head=30,tilt=5,eyes=.9),"ease"),
        (16,_pose(-7,-1,5,-8,-6,(56,-14,-24),(-55,-20,-22),"hmm",head=-14,tilt=8),"ease"),
        (24,_pose(-5,-14,24,-10,-14,(50,-40,-18),(-54,-34,-18),"shut",nod=14,head=-10,squash=-16,ears=26),"hit"),
        (28,_pose(14,8,-14,20,16,(82,-22,34),(-60,-36,30),"oh",head=2,tilt=-14,nod=-8,squash=13,ears=-22,eyes=1,
                  fr=(-5,6,0),hr=26),"snap"),
        (46,_pose(10,2,-4,15,14,(74,-28,12),(-52,-44,10),"wide",head=8,tilt=-9,squash=4,eyes=1,fr=(-5,6,0),hr=12),"drift")],
    "startled_jump": [
        (4, _pose(0,-12,16,0,0,(48,-40,-10),(-48,-40,-10),"wide",nod=-14,squash=-15,ears=20),"snap"),
        (9, _pose(-4,4,-16,-10,-14,(86,-16,56),(-82,-22,64),"oh",tilt=12,nod=-6,fl=(14,-16,16),fr=(-16,4,8),tl=24,
                  squash=12,ears=-26,step=(0,12)),"snap"),
        (14,_pose(4,-15,24,4,6,(62,-34,0),(-62,-34,4),"oh",nod=-6,squash=-18,ears=24,step=(0,20),hop=(40,10)),"slam"),
        (21,_pose(8,-4,2,14,14,(28,-58,22),(-24,-58,26),"wide",tilt=-10,head=8,nod=-6,step=(0,20)),"hit"),
        (32,_pose(10,-5,6,18,8,(30,-58,18),(-22,-58,20),"wide",tilt=-14,head=-10,step=(0,20)),"drift"),
        (43,_REST | {"step": (0,.2,0)},"ease")],
    "slow_realisation": [
        (11,_pose(-10,-3,8,-16,8,(54,-16,-24),(-30,-54,24),"hmm",tilt=18,nod=-4,eyes=-.8,lift=.7),"ease"),
        (28,_pose(-8,-2,6,-12,-6,(54,-18,-24),(-28,-55,26),"hmm",tilt=12,nod=-6,eyes=.7,lift=.8),"slow"),
        (36,_pose(-6,-4,12,-8,0,(54,-24,-22),(-34,-54,16),"",tilt=4,nod=4,eyes=0,squash=-6),"ease"),
        (47,_pose(0,4,-8,0,0,(52,-34,-8),(-50,-40,0),"wide",nod=-6,squash=7,ears=-10),"slow"),
        (52,_pose(3,6,-15,5,0,(47,-42,44),(-47,-42,46),"oh",nod=-7,tilt=-5,squash=12,ears=-20,hl=16,hr=16),"snap"),
        (68,_pose(4,1,-7,7,3,(49,-41,38),(-49,-41,40),"oh",nod=-4,tilt=-9,squash=5,ears=-8),"drift")],
    "shrug": [
        (7, _pose(0,-9,16,0,0,(52,-36,-24),(-52,-36,-24),"shut",nod=6,squash=-9,ears=14),"ease"),
        (13,_pose(-12,4,-8,18,-10,(80,-24,24),(-82,-24,34),"hmm",roll=12,tilt=20,nod=-4,squash=-7,ears=26,eyes=-.3),"snap"),
        (30,_pose(-10,2,-5,15,-8,(82,-22,18),(-83,-22,28),"hmm",roll=10,tilt=17,squash=-4,ears=20,eyes=.4),"drift"),
        (36,_pose(-2,-6,12,0,-4,(60,-20,-22),(-62,-16,-20),"shut",nod=6,squash=-6,ears=8),"hit"),
        (46,_REST,"ease")],
    "facepalm": [
        (9, _pose(8,5,-14,10,12,(76,-22,20),(-70,-18,10),"hmm",nod=-10,tilt=-8,squash=6,lift=.9),"ease"),
        (15,_pose(-6,-10,20,-12,-16,(35,-57,55),(-62,-4,-20),"shut",nod=22,tilt=16,head=12,bow=37,squash=-11,ears=22),"slam"),
        (23,_pose(-7,-7,16,-12,-10,(35,-57,56),(-60,-8,-24),"shut",nod=22,tilt=15,head=14,bow=34,squash=-6,ears=20),"ease"),
        (30,_pose(-7,-8,17,-12,-14,(34,-58,53),(-60,-8,-24),"shut",nod=19,tilt=13,head=7,bow=32,squash=-7,ears=20),"ease"),
        (42,_pose(-6,-11,24,-9,-8,(32,-60,38),(-56,-24,-30),"down",nod=16,tilt=8,bow=28,squash=-10,ears=26),"slow"),
        (54,_pose(-3,-7,16,-3,-3,(52,-28,-28),(-54,-26,-28),"down",nod=8,tilt=4,squash=-6,ears=22),"ease")],
    "laugh": [
        (6, _pose(-3,-9,18,-5,-8,(42,-50,-10),(-44,-48,-10),"shut",nod=8,squash=-11),"ease"),
        (11,_pose(8,5,-22,12,12,(52,-42,-8),(-62,-34,30),"grin",nod=-18,tilt=-10,squash=10,ears=-14),"snap"),
        (16,_pose(4,-13,30,8,-10,(30,-60,-22),(-36,-60,-34),"grin",nod=-12,tilt=-6,squash=-12,ears=20),"hit"),
        (21,_pose(-6,3,-18,-12,-10,(40,-54,-6),(-46,-50,-8),"grin",nod=-18,tilt=10,squash=8,ears=-10),"hit"),
        (26,_pose(-8,-14,32,-12,10,(36,-58,-32),(-28,-62,-20),"grin",nod=-10,tilt=10,squash=-12,ears=20,
                  fr=(0,-10,16),tr=14),"hit"),
        (30,_pose(-6,-12,30,-10,8,(36,-58,-34),(-28,-62,-20),"grin",nod=-14,tilt=8,squash=-14,ears=18),"slam"),
        (37,_pose(3,1,-13,8,4,(34,-58,-6),(-40,-46,44),"grin",nod=-12,tilt=-10,squash=6,ears=-8),"ease"),
        (52,_pose(2,-1,-2,5,2,(36,-56,-14),(-52,-30,-18),"smile",tilt=-8,squash=2),"slow")],
    "sulk": [
        (7, _pose(6,6,-14,6,16,(68,-16,8),(-66,-10,4),"hmm",nod=-14,squash=10,fl=(4,-14,20),tl=16),"ease"),
        (12,_pose(-7,-9,14,-12,-24,(-2,-60,4),(-14,-60,18),"down",head=-34,nod=10,tilt=-8,squash=-13,ears=26),"slam"),
        (26,_pose(-8,-6,10,-13,-22,(0,-60,5),(-14,-60,19),"down",head=-36,nod=8,tilt=-9,squash=-6,ears=24),"drift"),
        (32,_pose(-6,-6,11,-10,-18,(0,-60,4),(-14,-60,18),"down",head=-14,nod=10,tilt=-4,squash=-6,ears=20,eyes=1),"ease"),
        (43,_pose(-7,-5,8,-14,-26,(0,-59,8),(-14,-59,22),"shut",head=-40,nod=-6,tilt=-12,squash=5,ears=10),"hit"),
        (56,_pose(-7,-9,14,-13,-24,(-1,-60,2),(-14,-60,16),"down",head=-38,nod=9,tilt=-10,squash=-9,ears=26),"ease")],
    "proud_chest": [
        (7, _pose(0,-10,20,0,0,(50,-34,-26),(-50,-34,-26),"shut",nod=8,squash=-12,ears=16),"ease"),
        (14,_pose(0,8,-24,0,8,(58,2,-14),(-58,2,-14),"proud",gl="fist",gr="fist",nod=-10,tilt=-5,squash=14,ears=-14,hl=24,hr=24),"snap"),
        (20,_pose(5,1,-19,8,12,(57,0,-17),(-57,0,-17),"proud",gl="fist",gr="fist",nod=-7,tilt=-9,squash=7,ears=-6),"hit"),
        (34,_pose(-5,2,-20,-8,-12,(57,0,-17),(-57,0,-17),"proud",gl="fist",gr="fist",nod=-8,tilt=9,squash=8,ears=-6),"slow"),
        (48,_pose(4,1,-18,7,8,(57,0,-18),(-57,0,-18),"smile",gl="fist",gr="fist",nod=-6,tilt=-7,squash=6),"slow")],
    "bored_sway": [
        (15,_pose(15,-4,12,-22,-8,(50,-26,-32),(-50,-26,-32),"hmm",roll=12,tilt=-20,head=10,eyes=.7,lift=.6,ears=12),"slow"),
        (36,_pose(-15,-4,12,22,8,(50,-26,-32),(-50,-26,-32),"hmm",roll=-12,tilt=20,head=-8,eyes=-.8,lift=.5,ears=12),"slow"),
        (46,_pose(-10,3,-6,14,4,(56,-18,-22),(-56,-18,-22),"shut",roll=-8,tilt=12,nod=-10,squash=8),"ease"),
        (54,_pose(-8,-9,22,8,0,(48,-38,-34),(-48,-38,-34),"down",roll=-5,tilt=9,nod=12,squash=-10,ears=22),"ease"),
        (68,_pose(-5,-6,14,6,0,(52,-28,-30),(-52,-26,-30),"hmm",tilt=8,nod=6,squash=-5,ears=16),"slow")],
    "sleepy_nod": [
        (13,_pose(6,4,-16,12,10,(76,-16,62),(-34,-54,40),"yawn",nod=-14,tilt=-12,squash=11,ears=16),"slow"),
        (24,_pose(3,-4,8,5,2,(52,-24,-28),(-54,-20,-28),"hmm",nod=4,tilt=6,ears=14),"ease"),
        (40,_pose(-8,-8,20,-16,-6,(48,-34,-34),(-52,-26,-32),"sleep",nod=24,bow=24,tilt=18,squash=-8,ears=26),"slow"),
        (45,_pose(2,5,-13,4,0,(68,-30,16),(-68,-30,16),"wide",nod=-10,squash=11,ears=-20),"snap"),
        (54,_pose(0,-2,5,0,0,(54,-22,-26),(-54,-20,-26),"hmm",nod=2,tilt=-3,ears=10),"ease"),
        (72,_pose(8,-8,20,16,5,(50,-30,-34),(-48,-34,-34),"sleep",nod=24,bow=24,tilt=-18,squash=-8,ears=26),"slow")],
    "cheer": [
        (6, _FLOOR,"ease"),
        (11,_STAR,"snap"),
        (16,_SUMO | _pose(0,-17,24,0,0,(60,-34,-10),(-60,-34,-10),"grin",nod=-20,squash=-16,fl=(15,0,0),fr=(-15,0,0),
                          ears=20,hop=(44,10)),"slam"),
        (22,_pose(-4,4,-12,-14,-22,(36,-56,10),(-70,-14,84),"grin",gr="fist",gl="fist",roll=10,tilt=12,nod=-8,squash=8,fl=(6,-20,26),
                  fr=(-6,0,8),tl=18,ears=-12),"snap"),
        (27,_pose(-2,-15,22,-4,-6,(56,-36,-14),(-62,-28,4),"grin",nod=-18,squash=-15,fl=(6,0,0),fr=(-6,0,0),
                  ears=18,hop=(28,8)),"slam"),
        (34,_pose(3,6,-18,4,0,(80,-8,66),(-80,-8,70),"grin",nod=-14,tilt=-6,squash=10,fl=(6,0,0),fr=(-6,0,0),
                  hl=20,hr=20,ears=-10),"snap"),
        (48,_pose(2,1,-12,6,4,(80,-10,56),(-80,-10,60),"smile",nod=-8,tilt=-8,squash=4,fl=(6,0,0),fr=(-6,0,0)),"drift")],
    "point": [
        (8, _pose(-16,-8,10,-20,-28,(4,-62,10),(-60,6,-12),"hmm",tilt=10,head=20,squash=-8,eyes=1),"ease"),
        (13,_pose(18,-8,0,26,30,(94,-16,20),(-66,4,-4),"wide",roll=4,head=0,tilt=-18,fl=(24,0,0),fr=(-10,0,0),hr=26,gl="point",
                  squash=5,ears=-14,eyes=1),"snap"),
        (18,_pose(12,-6,2,20,22,(82,-22,14),(-62,0,-8),"smile",roll=4,head=-16,tilt=-12,fl=(24,0,0),fr=(-10,0,0),hr=16,gl="point",
                  eyes=-.3),"ease"),
        (23,_pose(18,-9,0,27,31,(95,-15,20),(-66,4,-4),"smile",roll=4,head=0,tilt=-18,fl=(24,0,0),fr=(-10,0,0),hr=26,gl="point",
                  squash=4,eyes=1),"snap"),
        (38,_pose(15,-7,1,23,28,(92,-16,17),(-64,2,-8),"smile",roll=4,head=2,tilt=-15,fl=(24,0,0),fr=(-10,0,0),hr=20,gl="point",
                  eyes=.8),"drift")],
    "wave": [
        (6, _pose(4,-9,18,4,8,(48,-44,-18),(-60,-8,-20),"shut",nod=6,squash=-10,ears=16),"ease"),
        (12,_pose(-12,6,-10,-20,-6,(68,-18,86),(-66,-10,-12),"grin",roll=10,tilt=8,nod=-6,squash=9,hr=14,ears=-10,
                  fl=(4,-2,8)),"snap"),
        (17,_pose(10,0,-6,16,8,(92,-10,50),(-56,-22,-22),"grin",roll=-10,tilt=-15,squash=1,hr=10),"hit"),
        (22,_pose(-11,4,-8,-18,-6,(62,-22,86),(-68,-6,-10),"grin",roll=10,tilt=12,nod=-4,squash=6,hl=14),"hit"),
        (27,_pose(10,0,-6,16,8,(92,-10,50),(-56,-22,-22),"smile",roll=-10,tilt=-15,squash=1,hr=10),"hit"),
        (32,_pose(-9,3,-7,-15,-5,(64,-22,82),(-66,-8,-14),"smile",roll=8,tilt=11,nod=-4,squash=5,hl=10),"hit"),
        (44,_REST | {"face": _face("smile")},"ease")],
    "peek": [
        (8, _pose(-12,-12,16,-12,-10,(42,-48,-10),(-44,-48,-6),"hmm",nod=-6,tilt=6,squash=-13,ears=22,eyes=1),"ease"),
        (15,_pose(20,2,0,36,12,(50,-40,14),(-30,-54,2),"wide",roll=8,tilt=10,head=12,fr=(-8,0,14),tr=10,squash=6,
                  ears=-12,eyes=1),"hit"),
        (30,_pose(23,1,2,40,14,(52,-38,16),(-30,-54,4),"wide",roll=10,tilt=-8,head=16,fr=(-10,0,16),tr=12,squash=4,
                  eyes=1),"drift"),
        (35,_pose(-14,-13,18,-16,-12,(40,-50,2),(-42,-50,8),"shut",nod=0,tilt=8,squash=-14,ears=24),"snap"),
        (46,_pose(-10,-8,10,-10,-6,(34,-56,20),(-34,-56,22),"grin",nod=-4,tilt=10,squash=-6,ears=10),"ease")],
    "catch": [
        (9, _pose(0,3,-14,0,0,(46,-46,56),(-46,-46,56),"wide",nod=-16,squash=8,hl=16,hr=16,lift=1,ears=-8),"ease"),
        (15,_pose(0,-13,26,0,6,(20,-64,-4),(-20,-64,-6),"shut",nod=6,squash=-18,ears=26,fl=(8,0,0),fr=(-8,0,0),
                  step=(0,14),hop=(5,4)),"slam"),
        (20,_pose(-8,2,-18,-14,-10,(20,-62,2),(-20,-62,0),"oh",nod=-10,tilt=12,squash=4,fl=(10,-6,18),fr=(-6,0,0),
                  step=(0,18)),"hit"),
        (27,_pose(6,-6,8,8,6,(20,-62,-2),(-20,-62,-4),"wide",nod=0,tilt=-8,squash=-6,step=(0,16)),"hit"),
        (40,_pose(3,2,-8,5,4,(20,-62,8),(-20,-62,6),"smile",nod=14,tilt=-7,squash=5,step=(0,16)),"ease")],
    "throw": [
        (8, _pose(6,-7,14,6,10,(26,-58,0),(-24,-58,0),"hmm",nod=-8,squash=-8),"ease"),
        (17,_pose(-14,6,-14,-22,-36,(66,-40,34),(-66,40,44),"strain",gr="fist",roll=8,twist=-24,nod=-6,tilt=14,head=30,squash=8,
                  fl=(8,-20,40),tl=20),"ease"),
        (22,_pose(8,-10,34,12,40,(58,24,-10),(-34,-72,10),"oh",roll=-4,twist=20,nod=-26,head=-24,tilt=-6,squash=-8,
                  fl=(6,-24,0),fr=(-4,6,0),hr=32,step=(0,-14)),"slam"),
        (27,_pose(10,-8,46,14,44,(66,34,8),(10,-66,-36),"wide",twist=22,nod=-34,head=-26,squash=-6,
                  fl=(6,-24,0),fr=(-8,20,26),hr=30,step=(0,-20)),"hit"),
        (37,_pose(6,-4,10,8,14,(60,-10,-18),(-40,-44,-16),"wide",nod=-14,head=-10,fl=(4,-24,0),fr=(-2,-20,0),step=(0,-22)),"ease"),
        (50,_REST | {"step": (0,-.22,0)},"ease")],
    "push": [
        (7, _pose(0,-6,8,0,0,(34,-58,10),(-34,-58,10),"hmm",nod=-6,fl=(0,-10,0),fr=(0,14,0),hr=10),"ease"),
        (13,_pose(0,-13,38,0,0,(32,-66,30),(-32,-66,30),"strain",tip=16,nod=-26,squash=-8,fl=(0,-4,0),fr=(0,24,0),hr=26,
                  ears=20,step=(0,-4)),"hit"),
        (24,_pose(5,-14,41,5,5,(32,-66,30),(-32,-66,30),"strain",tip=18,nod=-22,tilt=-8,squash=-11,fl=(0,-4,0),
                  fr=(0,24,0),hr=30,ears=22,step=(0,-6)),"drift"),
        (31,_pose(-5,-12,39,-5,-5,(32,-66,30),(-32,-66,30),"strain",tip=18,nod=-28,tilt=8,squash=-6,fl=(0,20,0),
                  fr=(0,4,0),hl=28,ears=20,step=(0,-18)),"hit"),
        (41,_pose(5,-13,41,5,5,(32,-66,30),(-32,-66,30),"strain",tip=18,nod=-24,tilt=-8,squash=-10,fl=(0,2,0),
                  fr=(0,24,0),hr=28,ears=20,step=(0,-32)),"hit"),
        (53,_pose(0,-9,22,0,0,(46,-46,-30),(-46,-46,-30),"yawn",nod=8,squash=-10,ears=26,step=(0,-32)),"ease"),
        (66,_REST | {"step": (0,-.32,0)},"ease")],
    "lift": [
        (10,_pose(0,-21,36,0,0,(28,-64,-40),(-28,-64,-40),"hmm",tip=8,nod=-22,fl=(12,0,0),fr=(-12,0,0),squash=-12,ears=14),"ease"),
        (22,_pose(4,-17,30,6,4,(28,-64,-36),(-28,-64,-36),"strain",tip=10,nod=-14,tilt=-8,fl=(12,0,0),fr=(-12,0,0),squash=4,ears=26),"slow"),
        (28,_pose(0,-20,38,0,0,(28,-64,-40),(-28,-64,-40),"shut",tip=10,nod=-8,fl=(12,0,0),fr=(-12,0,0),squash=-18,ears=26),"ease"),
        (34,_pose(0,0,-16,0,0,(32,-60,20),(-32,-60,20),"strain",nod=-4,fl=(12,0,0),fr=(-12,0,0),squash=10,ears=-6),"hit"),
        (41,_pose(-8,2,-10,-12,-4,(60,-26,82),(-60,-26,82),"oh",tilt=8,nod=-8,fl=(14,-4,16),fr=(-12,0,0),squash=8),"hit"),
        (49,_pose(9,-4,-8,14,4,(60,-26,80),(-60,-26,80),"wide",tilt=-8,nod=-6,fl=(14,0,0),fr=(-13,-4,14),squash=-6),"hit"),
        (57,_pose(-3,-3,-8,-4,-2,(60,-26,81),(-60,-26,81),"wide",tilt=4,nod=-6,fl=(14,0,0),fr=(-13,0,0),squash=-3),"hit"),
        (70,_pose(0,2,-10,0,0,(60,-26,83),(-60,-26,83),"smile",nod=-8,fl=(14,0,0),fr=(-13,0,0),squash=4),"slow")],
    "land": [
        (5, _pose(0,-14,22,0,0,(46,14,-10),(-46,14,-10),"hmm",nod=-14,squash=-14),"ease"),
        (11,_pose(0,6,-10,0,0,(82,-4,66),(-82,-4,60),"wide",fl=(10,-14,22),fr=(-10,6,14),squash=10,ears=-20,step=(0,-12)),"snap"),
        (18,_pose(-6,-21,40,-10,-14,(20,-66,-46),(-78,24,24),"hmm",tip=10,nod=-18,fl=(18,4,0),fr=(-20,0,0),squash=-20,
                  ears=24,step=(0,-24),hop=(52,13)),"slam"),
        (30,_pose(-6,-19,37,-9,-13,(20,-66,-44),(-79,22,28),"hmm",tip=10,nod=-30,fl=(18,4,0),fr=(-20,0,0),squash=-13,
                  ears=10,step=(0,-24)),"drift"),
        (37,_pose(4,4,-14,6,8,(70,-12,8),(-70,-12,8),"smile",nod=-8,tilt=-6,squash=9,fl=(6,0,0),fr=(-6,0,0),step=(0,-24)),"hit"),
        (50,_REST | {"step": (0,-.24,0), "face": _face("smile")},"ease")],
    "trip": [
        (6, _pose(8,2,0,6,14,(48,-30,-18),(-60,14,-18),"smile",fr=(-2,4,12),tilt=-6,nod=-8),"ease"),
        (11,_pose(8,4,44,14,16,(78,-34,30),(-78,-24,42),"oh",tip=20,nod=-30,tilt=-8,fl=(0,20,0),hl=34,fr=(0,10,30),
                  squash=8,ears=-24,step=(0,-20)),"snap"),
        (16,_pose(-8,-2,24,-18,-20,(80,10,52),(-70,-30,-4),"wide",tip=10,nod=-20,tilt=14,fl=(6,20,26),fr=(-4,-12,0),
                  step=(0,-36)),"hit"),
        (21,_pose(6,-13,30,14,18,(66,-36,-10),(-78,16,46),"wide",nod=-20,tilt=-12,fl=(8,-12,0),fr=(-6,8,12),squash=-14,
                  ears=22,step=(0,-46)),"hit"),
        (27,_pose(0,3,-12,-4,-4,(70,-24,10),(-70,-24,10),"wide",nod=-4,squash=9,step=(0,-50)),"hit"),
        (36,_pose(-4,-3,6,-6,-10,(54,-20,-24),(-58,-8,-20),"hmm",head=-34,tilt=4,eyes=-1,step=(0,-50)),"ease"),
        (45,_pose(4,-2,4,6,10,(54,-20,-24),(-58,-8,-20),"hmm",head=34,tilt=-4,eyes=1,step=(0,-50)),"ease"),
        (57,_pose(5,2,-14,7,8,(57,0,-17),(-57,0,-17),"proud",nod=-8,tilt=-8,squash=5,step=(0,-50)),"ease")],
}


def act(actor, name, at, *, size=1, speed=1, seed=0, mirror=False, twos=False):
    """Play one piece of acting from whatever pose he is in. The last drawing stays, breathing."""
    start = actor.st.at(at)
    speed *= Random(seed+.5).uniform(.96,1.05)
    score = [(f, _flip(actor, p) if mirror else p, s) for f,p,s in ACTS[name]]
    return _play(actor, start, score, start+(score[-1][0]+9)/(24*speed), size=size, speed=speed, seed=seed, twos=twos)


def wait(actor, at, until, *, size=1, seed=0):
    """Stay in the pose he is in, alive: he breathes, blinks and shifts his weight a little. Joins two moves."""
    start, end = actor.st.at(at), actor.st.at(until)
    pose, *_ = _entry(actor, start)
    rng, score, x, way = Random(seed), [], 0, 1
    while x < (end-start)*24:
        x += rng.uniform(22,38)
        way = -way
        d = way*size*rng.uniform(.6,1.2)
        score.append((x, pose | dict(hop=None, side=pose["side"]+.012*d, roll=pose["roll"]-1.2*d, lean=pose["lean"]+1.5*d,
                                     tilt=pose["tilt"]+2.5*d, head=pose["head"]+3*d,
                                     face=pose["face"] | {"blink.L": 0., "blink.R": 0.}), "slow"))
        score.append((x+rng.uniform(2,9), "blink", ""))
    return _play(actor, start, score, end, size=1, speed=1, seed=seed)


def cut(actor, at, place, turn=0):
    """Between two camera shots: from this frame on he stands somewhere else, at rest."""
    st = actor.st
    f = round(st.frame(at))
    _emit(actor, f-1, {})
    _emit(actor, f, {k: v for k,v in _REST.items() if k not in ("step","spin","hop")} | dict(place=tuple(place), turn=turn))
    return st.time(f)


# Eight counts, danced on the beat of the film. (count, drawing, arrival), a hit on every count.
_POINT = _pose(17,1,-6,-30,18,(80,-10,78),(-48,-20,-26),"grin",roll=22,tilt=-12,head=14,fr=(-3,0,0),hl=10,
               squash=6,ears=-10,gl="point")
_CROSS = _pose(-12,-9,20,20,-26,(25,-61,-4),(-74,8,10),"smile",roll=-14,tilt=10,head=6,nod=-25,fr=(-3,0,0),
               squash=-9,ears=16)
_KICK = _pose(-13,5,0,-19,10,(80,-14,16),(-72,-20,42),"wide",roll=-18,tilt=16,fl=(40,-8,34),tl=24,squash=7,ears=-14)
_PUMP = _pose(7,6,-10,-16,-20,(40,-58,0),(-68,-14,86),"grin",roll=14,tilt=-10,nod=-6,fl=(8,-24,32),tl=12,
              fr=(-5,0,0),squash=9,ears=-14,gl="fist",gr="fist")
_HIP = _pose(23,-2,0,-36,-22,(-2,-62,-4),(-92,-8,28),"smile",roll=28,tilt=-20,head=-10,fl=(10,0,0),fr=(-3,0,0),
             hr=18,squash=-2,ears=12)
_SCOOP = _pose(-8,-12,23,-21,19,(53,-50,-23),(-23,-65,-13),"oh",nod=-31,tilt=-10,fl=(13,0,0),fr=(-13,0,0),
               squash=-9,ears=22)
_FREEZE = _pose(-13,3,-4,-23,0,(84,4,34),(-76,-14,52),"wink",roll=-21,tilt=9,head=8,fl=(39,-6,25),tl=23,squash=7,
                ears=-10)
_LUNGE = _pose(14,-13,-6,30,0,(86,-6,56),(-86,-6,-12),"grin",roll=6,tilt=-20,fl=(23,0,0),fr=(-15,0,0),hr=24,
               squash=2,ears=-8)
_M = "mirror"
DANCES = {
    # Hip out and point at the ceiling, wipe the floor with it. Twice, change sides, jump, lunge.
    "disco": [
        (.45, _CROSS,"ease"), (1, _POINT,"snap"), (2, _CROSS,"hit"), (3, _POINT,"snap"), (4, _CROSS,"hit"),
        (5, _POINT,"snap",_M), (6, _CROSS,"hit",_M), (6.5, _FLOOR,"hit"), (7, _STAR,"snap"),
        (7.45, _LUNGE | {"hop": (44,10.5)},"slam"), (8, _LUNGE,"ease")],
    # Kick it out, stamp it down. Fists up, touch the floor, fly.
    "stomp": [
        (.4, _pose(6,-13,20,8,-8,(48,-46,-12),(-46,-48,-8),"hmm",nod=-12,squash=-11),"ease"),
        (1, _KICK,"snap"), (2, _SUMO,"slam"), (3, _KICK,"snap",_M), (4, _SUMO,"slam"),
        (5, _PUMP,"snap"), (6, _PUMP,"snap",_M), (6.5, _FLOOR,"hit"), (7, _STAR,"snap"),
        (7.45, _SUMO | {"hop": (50,11)},"slam"), (8, _SUMO | {"up": -.15, "nod": -30},"ease")],
    # Hips left, right, and one two three. Scoop it off the floor, throw it up, once round, freeze.
    "scoop": [
        (.4, _pose(-8,-9,8,14,12,(60,-28,-4),(-54,-34,-8),"hmm",tilt=8,squash=-7),"ease"),
        (1, _HIP,"hit"), (2, _HIP,"hit",_M), (3, _HIP,"hit"), (3.5, _HIP,"snap",_M), (4, _HIP,"snap"),
        (5, _SCOOP,"hit"), (5.5, _SCOOP,"hit",_M),
        (6, _pose(0,7,-20,0,0,(78,-6,72),(-78,-6,72),"grin",nod=-14,hl=24,hr=24,squash=12,ears=-14),"snap"),
        (6.4, _pose(-4,-12,14,-6,-30,(24,-60,-6),(-30,-56,0),"hmm",twist=-44,nod=-6,squash=-10),"hit"),
        (7.3, _pose(0,2,-6,0,20,(40,-50,16),(-40,-50,16),"shut",squash=8,turn=360,hop=(20,13.5)),"spin"),
        (7.75, _FREEZE | {"spin": 360},"snap"), (8, _FREEZE | {"spin": 360},"ease")],
}


def dance(actor, name, at, *, beats=8, skip=0, size=1, speed=1, seed=0, mirror=False, twos=False, bounce=.03):
    """Counts of eight on the film's clock, changing sides on every repeat. Knees give on each beat.

    skip starts further into the eight, so beats=4, skip=4 is the second half of a dance.
    """
    st = actor.st
    start, beat = st.at(at), st.clock.beat/speed
    if not 0 <= skip < 8 or beats <= 0:
        raise ValueError("skip must be within the first eight counts, beats must be positive")
    score, turned = [], 0
    for bar in range(ceil((beats+skip)/8)):
        for count, pose, style, *other in DANCES[name]:
            count += 8*bar-skip
            if not .3 < count < beats+.01:
                continue
            if bool(other) ^ mirror ^ bool(bar % 2):
                pose = _flip(actor, pose)
            score.append((count*12, pose | {"spin": pose["spin"]+turned}, style))
        if score:
            turned = score[-1][1]["spin"]
    return _play(actor, start, score, start+beats*beat, size=size, speed=.5/beat, seed=seed, twos=twos,
                 pulse=(bounce, 12))



# Metres per step, steps a minute, toe clearance, flight height, dip per step, share of the time on the ground.
# Then four drawings of a left step, contact, down, passing, up. The right step is their mirror image.
GAITS = {
    "stroll": (.33,116,.1,0,.022,1.16,
        _pose(2,0,3,5,14,(60,12,-20),(-48,-40,-8),"smile",tilt=-4),
        _pose(9,-3,6,10,10,(60,6,-24),(-52,-32,-18),"smile",tilt=-8,nod=3,squash=-4,ears=6),
        _pose(11,1,0,12,-2,(58,-12,-24),(-57,-16,-24),"smile",tilt=-9,squash=2),
        _pose(5,3,-2,4,-10,(54,-28,-16),(-59,0,-22),"smile",tilt=-2,nod=-3,squash=4,ears=-5)),
    "strut": (.37,112,.18,0,.03,1.12,
        _pose(6,0,-13,10,26,(68,20,0),(-34,-58,22),"proud",nod=-9,tilt=-10),
        _pose(17,-4,-8,22,20,(68,12,-14),(-42,-52,4),"proud",roll=-16,nod=-6,tilt=-17,squash=-7,ears=8),
        _pose(19,3,-14,22,-4,(60,-16,-16),(-62,-14,-12),"proud",roll=-20,nod=-9,tilt=-15,squash=6),
        _pose(8,6,-17,6,-20,(44,-48,10),(-66,10,-8),"proud",nod=-12,tilt=-2,squash=10,ears=-8)),
    "sneak": (.3,76,.24,0,.03,1.2,
        _pose(0,-9,26,8,16,(44,-52,10),(-30,-60,24),"hmm",nod=-22,tilt=-4,squash=-6,eyes=-.8),
        _pose(9,-13,30,14,12,(48,-48,4),(-34,-58,14),"hmm",nod=-22,tilt=-8,squash=-11,ears=16,eyes=-.8),
        _pose(13,-6,20,16,-4,(38,-54,32),(-40,-52,30),"wide",nod=-20,tilt=-14,squash=0,eyes=.8,ears=-6),
        _pose(8,-3,18,8,-14,(32,-58,36),(-44,-52,22),"wide",nod=-20,tilt=-8,squash=5,eyes=.8,ears=-12)),
    "tired_drag": (.2,84,.03,0,.03,1.3,
        _pose(2,-6,24,8,10,(50,-36,-36),(-48,-42,-34),"down",nod=12,tilt=-8,squash=-6,ears=24),
        _pose(11,-10,28,20,8,(48,-38,-38),(-52,-34,-38),"sleep",nod=18,tilt=-16,squash=-11,ears=28),
        _pose(12,-6,22,22,0,(54,-28,-36),(-46,-40,-36),"down",nod=14,tilt=-18,squash=-6,ears=24),
        _pose(6,-3,16,12,-8,(54,-24,-34),(-48,-36,-34),"yawn",nod=2,tilt=-10,squash=0,ears=20)),
    "run": (.52,190,.22,.1,.05,.62,
        _pose(2,-1,20,6,26,(64,30,2),(-28,-62,26),"grin",nod=-20,tilt=-5,squash=0,gl="fist",gr="fist"),
        _pose(6,-9,27,9,16,(66,18,-14),(-40,-54,4),"grin",nod=-20,tilt=-8,squash=-12,ears=20,gl="fist",gr="fist"),
        _pose(6,0,22,6,-6,(56,-22,-10),(-60,-6,-10),"grin",nod=-20,tilt=-4,squash=3,gl="fist",gr="fist"),
        _pose(3,4,15,2,-24,(34,-58,22),(-66,24,2),"grin",nod=-18,tilt=2,squash=9,ears=-14,gl="fist",gr="fist")),
    "panic_run": (.46,240,.26,.13,.05,.6,
        _pose(3,-1,-4,12,24,(80,-4,64),(-60,-36,70),"oh",nod=-6,tilt=-14,squash=2,ears=-10),
        _pose(8,-9,4,16,14,(84,-8,44),(-70,-28,50),"oh",nod=-10,tilt=-16,squash=-13,ears=14),
        _pose(8,1,-6,10,-6,(76,-20,60),(-80,-12,54),"wide",nod=-6,tilt=-4,squash=5,ears=-10),
        _pose(3,5,-12,0,-22,(60,-36,78),(-82,-2,66),"oh",nod=-4,tilt=8,squash=12,ears=-22)),
    "skip": (.42,132,.3,.2,.05,.62,
        _pose(3,0,2,8,20,(70,14,0),(-46,-48,16),"smile",nod=-8,tilt=-10),
        _pose(8,-10,16,12,12,(66,8,-18),(-58,-26,-14),"smile",nod=-10,tilt=-12,squash=-12,ears=20),
        _pose(8,4,-10,14,-10,(52,-40,40),(-80,-4,20),"grin",nod=-10,tilt=-14,squash=8,ears=-10),
        _pose(4,8,-16,10,-22,(46,-46,74),(-84,4,30),"grin",nod=-12,tilt=-10,squash=12,ears=-20)),
    "tiptoe": (.16,176,.12,0,.012,1.1,
        _pose(2,5,-8,6,10,(48,-44,20),(-44,-48,30),"wide",nod=8,tilt=-5,squash=6,eyes=.7),
        _pose(6,4,-6,9,8,(48,-44,16),(-46,-46,24),"wide",nod=9,tilt=-8,squash=3,eyes=.7),
        _pose(8,7,-9,10,0,(46,-46,26),(-46,-46,24),"oh",nod=7,tilt=-9,squash=8,eyes=0),
        _pose(4,8,-10,4,-8,(44,-48,30),(-48,-44,18),"oh",nod=7,tilt=-2,squash=10,eyes=-.7)),
}


def _catmull(values, u):
    """Around a closed loop, one unit per value."""
    n = len(values)
    i, w = floor(u), u-floor(u)
    a, b, c, d = (values[(i+k) % n] for k in (-1,0,1,2))
    return b + ((c-a) + ((2*a-5*b+4*c-d) + (3*b-3*c+d-a)*w)*w)*(.5*w)


def _blend(a, b, w):
    if isinstance(a, dict):
        return {k: a.get(k,0)*(1-w)+v*w for k,v in b.items()}
    return tuple(x+(y-x)*w for x,y in zip(a,b)) if isinstance(a, tuple) else a+(b-a)*w


def _smooth(u):
    u = min(1., max(0., u))
    return u*u*(3-2*u)


def gait(actor, name, at, path, *, tempo=None, size=1, speed=1, seed=0, mirror=False, twos=False):
    """Walk a floor polyline with the feet planted, from where he stands. tempo is steps a minute (each gait has its own).

    Pass tempo=60/st.clock.beat to step on the beat. He turns into the path by himself, but give
    tight corners a few extra points. Returns when both feet are down.
    """
    stride, usual, lift, flight, dip, ground, *drawings = GAITS[name]
    rng = Random(seed)
    st, step_time = actor.st, 60/((tempo or usual)*speed)
    start = st.at(at)
    base, place, _ = _entry(actor, start)
    points = []
    for point in path:
        v = Vector((*point, 0))
        if not points or points[-1] != v:
            points.append(v)
    if not points or (points[0]-place).length > .02:
        points.insert(0, place)
    marks = [0.]
    for a, b in zip(points, points[1:]):
        marks.append(marks[-1]+(b-a).length)
    length = marks[-1]
    if not length:
        raise ValueError("a gait needs a path with some length")

    def along(s):
        s = min(length, max(0, s))
        i = max(0, next(i for i, m in enumerate(marks[1:]) if s <= m+1e-9))
        return points[i].lerp(points[i+1], (s-marks[i])/(marks[i+1]-marks[i]))

    def heading(s):
        s = min(length-.01, max(.01, s))
        d = along(s+.22)-along(s-.22)
        return degrees(atan2(d.x, -d.y))

    n = max(1, round(length/(stride*size)))
    # A foot lands on every whole count. The last one closes the stance.
    landings = [0.] + [length*k/n for k in range(1,n+1)] + [length]
    def reach(k):
        return landings[min(max(k,0), n+1)]
    first = 0 if mirror else 1
    def side(k):
        return "l" if (k+first) % 2 == 0 else "r"

    cycle = [_scale(d, size*rng.uniform(.97,1.03)) for d in drawings]
    cycle += [_flip(actor, d) for d in cycle]
    late = {"nod": .1, "tilt": .14, "head": .08, "hand_l": .1+rng.uniform(-.03,.03), "hand_r": .1+rng.uniform(-.03,.03),
            "ears": .2, "bend": .04, "lean": .05, "coil": .04, "head_squash": .05}
    initial = _previous(actor, start, "turn")
    angles, angle = [], initial
    for i in range(0, 4*(n+2)+1):
        angle += (heading((i/4-.5)*length/n)-angle+180) % 360-180
        angles.append(angle)

    def turned(k):
        k = min(max(k,0), n+1.)*4
        i = min(int(k), len(angles)-2)
        a = angles[i]+(angles[i+1]-angles[i])*(k-i)
        return initial+(a-initial)*_smooth(k/1.1)

    def ankle(s, foot, facing):
        return along(s) + Matrix.Rotation(radians(facing), 3, "Z") @ actor.rest["foot."+foot.upper()]

    total = n+1.75
    end = start+total*step_time
    held = {}
    for f in _frames(actor, start, end):
        k = _elapsed(st, f, start, twos)/step_time
        i = min(int(k), n+1)
        w = k-i
        # Halfway between the feet at every landing, and never stopping in between.
        s0, s1 = ((reach(j)+reach(j-1))/2 for j in (i, i+1))
        before, after = ((reach(j)+reach(j-1))/2 for j in (i-1, i+2))
        s = _hermite(s0, s1, (s1-before)/2, (after-s0)/2, w) if 0 <= k < n+1 else length
        facing = turned(k)
        body = along(s)
        if k < 1:
            body = body.lerp(place, (1-_smooth(k))) if (place-points[0]).length > .001 else body
        p = {}
        going = _smooth(k/.9)*_smooth((n+1.35-k)/1.1)
        lead = 0 if side(i) == "l" else 4
        for key in _LAG:
            if key in ("step", "spin"):
                continue
            u = 4*(k-late.get(key,0)-i) + lead
            values = [d[key] for d in cycle]
            if isinstance(values[0], tuple):
                v = tuple(_catmull([q[c] for q in values], u) for c in range(3))
            else:
                v = _catmull(values, u)
            calm = base[key] if k < n/2 else _REST[key]
            p[key] = _blend(calm, v, going)
        drawing = cycle[(int(4*w)+lead) % 8]
        p["face"] = drawing["face"]
        p["grip_l"], p["grip_r"] = (drawing[g] if going > .3 else None for g in ("grip_l","grip_r"))
        # Knees give after each landing. Runners leave the floor before the next.
        p["up"] -= dip*size*going*sin(pi*min(1,w/.42))**2
        air = max(0., (w-ground)/(1-ground)) if ground < 1 and 0 < i < n else 0.
        # A quick step has no time for a high flight. Higher than this he jitters.
        hop = 4*air*(1-air)*min(flight*size, 6*((1-ground)*step_time)**2)
        p["up"] += hop
        # He leans back before the first step and settles after the last.
        p["bend"] += 5*size*(_bell(k-.55,.5)-1.4*_bell(k-n-1.5,.75))
        p["up"] -= .035*size*(_bell(k-.6,.6)+_bell(k-n-1.6,.6))
        for foot in "lr":
            mine = [j for j in range(-1,n+2) if side(j) == foot]
            j = max(q for q in mine if q <= k+1e-9 or q < 1)
            there = max(j,0)
            leave = min(j+ground, j+1.9) if j > 0 else max(0, ground-1)+(1 if side(1) != foot else 0)
            following = next((q for q in mine if q > max(k,0)), None)
            flat = 13*(name == "tiptoe")*going
            origin = ankle(reach(there), foot, turned(there)) if j > 0 else _standing(actor, base, place, initial, foot)
            heel = toe = 0.
            spot = origin
            if following is None or k <= leave:
                off = _smooth((k-leave+.35)/.35) if following is not None else 0
                heel = (30 if name != "tired_drag" else 8)*size*off
                since = k-j
                if j > 0 and since < .14 and name not in ("tiptoe","tired_drag"):
                    toe = 22*size*(1-since/.14)
                held.setdefault((foot,there), []).append(f)
            else:
                u = (k-leave)/(following-leave)
                target = ankle(reach(following), foot, turned(following))
                forward = u*u*(3-2*u)*.55+u*.45
                spot = origin.lerp(target, forward)
                spot.z += lift*size*sin(pi*u**.85)**1.2 + hop
                heel = (34 if ground < 1 else 26)*size*max(0,1-u/.45)*(name != "tired_drag")
                toe = 22*size*_smooth((u-.55)/.4)*(name not in ("tiptoe","tired_drag"))
            p["foot_"+foot] = ("world", *spot)
            p["heel_"+foot], p["toe_"+foot] = heel+flat, toe
        _breathe(p, k*step_time*24, seed*1.7, 1-going)
        p["place"], p["turn"] = (body.x, body.y), facing
        _over_feet(actor, p, hips=False)
        _off_cheeks(p)
        _emit(actor, f, p)
    for (foot, _), frames in held.items():
        if len(frames) > 1:
            actor.plant(foot, st.time(frames[0]), st.time(frames[-1]))
    return end


def _hermite(a, b, da, db, w):
    return a + w*(da + w*(3*(b-a)-2*da-db + w*(2*(a-b)+da+db)))


def _standing(actor, base, place, turn, foot):
    """Where a foot stood before the first step."""
    spot = actor.rest["foot."+foot.upper()] + Vector(base["foot_"+foot])
    return place + Matrix.Rotation(radians(turn), 3, "Z") @ spot


_FILES = Path(__file__).resolve().parents[1] / "library/files/moves"
# Single aiming poses, and takes that need a body which folds in half.
_UNFIT = ("Pistol_Aim_", "Roll", "Swim_", "Slide_", "LayToIdle", "Death01")


def clips():
    """The clip names accepted by perform."""
    return sorted(p.stem for p in _FILES.glob("*.npz") if not p.stem.startswith(_UNFIT))


def _soften(np, values, width):
    """Capture noise off, without moving the ends."""
    if len(values) < 4 or not width:
        return values
    r = ceil(width*3)
    kernel = np.exp(-.5*(np.arange(-r, r+1)/width)**2)
    padded = np.concatenate([2*values[:1]-values[1:r+1][::-1] if len(values) > r else np.repeat(values[:1], r, 0), values,
                             2*values[-1:]-values[-r-1:-1][::-1] if len(values) > r else np.repeat(values[-1:], r, 0)])
    return np.stack([np.convolve(c, kernel/kernel.sum(), "valid") for c in padded.T], 1)


def _retarget(np, actor, clip, data):
    """The take in the bear's proportions, 30 poses a second: heading, path, angles, paws and world feet."""
    cmu = clip.startswith("CMU")
    leg = sum(actor.bones[k+".L"].bone.length for k in ("thigh","shin"))
    scale = leg/(15.74 if cmu else .8)
    count = len(data["pelvis"])
    ground = min(data["foot_"+s][:,2].min() for s in "lr")
    angles, paws = [], {"l": [], "r": []}
    previous = 0.
    for i in range(count):
        hip, chest, head = (Matrix(data[k+"_rot"][i]) for k in ("pelvis","spine_03","Head"))
        # Facing goes to the floor, so a pirouette turns the whole bear and not his waist.
        ahead = hip @ Vector((0,-1,0))
        yaw = degrees(atan2(ahead.x, -ahead.y)) if ahead.xy.length > .35 else previous
        previous += (yaw-previous+180) % 360-180
        level = Matrix.Rotation(radians(-previous), 3, "Z") @ hip
        tip, roll, _ = map(degrees, level.to_euler("XYZ"))
        bend, lean, coil = map(degrees, (hip.transposed() @ chest).to_euler("XYZ"))
        nod, tilt, turn = map(degrees, (chest.transposed() @ head).to_euler("XYZ"))
        # The library's mannequin stands with a permanent stoop.
        angles.append((previous, tip*.63, roll*.8, (bend-(0 if cmu else 13))*.8, lean*.9, coil*.9,
                       nod*.85, tilt, turn*.9))
        for s, sign in (("l",1), ("r",-1)):
            arm = Vector(data["hand_"+s][i])-Vector(data["upperarm_"+s][i])
            paws[s].append(chest.transposed() @ arm*(scale*2.2) + Vector((sign*.315,-.085,.14)))
    angles = _soften(np, np.array(angles), 1.2)
    path = data["pelvis"]*scale
    feet = {s: data["foot_"+s]*scale for s in "lr"}
    if clip.startswith(("Walk_", "Jog_", "Sprint_Loop", "Crouch_Fwd", "Zombie_Walk")):
        # Cycles made on the spot. The standing foot sweeps back exactly as fast as he should travel.
        both = np.stack([feet["l"], feet["r"]])
        nearest = both[:,:,2].argmin(0)
        sweep = np.diff(both[:,:,1], axis=1)[nearest[1:], np.arange(count-1)]
        gone = np.concatenate([[0], np.cumsum(np.maximum(0, sweep))])
        for track in (path, *feet.values()):
            track[:,1] -= gone
    for s, sign in (("l",1), ("r",-1)):
        # His ankles sit wider apart than a man's, whichever way he faces.
        a = np.radians(angles[:,0])
        feet[s] = feet[s] + np.stack([np.cos(a), np.sin(a), 0*a], 1)*sign*(abs(actor.rest["foot.L"].x)-.045)
        feet[s][:,2] = np.maximum(0, feet[s][:,2]-ground*scale-.008)
        # Wherever a foot is low and slow it stands still. Swings absorb the difference.
        speed = np.linalg.norm(np.gradient(feet[s][:,:2], axis=0), axis=1)*30 if count > 2 else np.zeros(count)
        down = (feet[s][:,2] < .022) & (speed < .42)
        fix, known = np.zeros((count,3)), []
        i = 0
        while i < count:
            j = i
            while j < count and down[j] == down[i]:
                j += 1
            if down[i] and j-i > 2:
                spot = np.median(feet[s][i:j], 0)*[1,1,0]
                fix[i:j] = spot-feet[s][i:j]
                known.extend(range(i,j))
            i = j
        if known:
            for c in range(3):
                fix[:,c] = np.interp(np.arange(count), known, fix[known,c])
            feet[s] = feet[s]+fix
            # People barely clear the floor when they shift a foot. At his size that reads as skating.
            for a, b in zip(known, known[1:]):
                if b-a > 1:
                    away = np.linalg.norm(feet[s][b,:2]-feet[s][a,:2])
                    up = min(.07, .5*away)*np.sin(np.linspace(0, pi, b-a+1))
                    feet[s][a:b+1,2] = np.maximum(feet[s][a:b+1,2], up)
        if count > 2:
            # The same for lunges, which the capture skims across the floor.
            speed = np.linalg.norm(np.gradient(feet[s][:,:2], axis=0), axis=1)*30
            feet[s][:,2] = np.maximum(feet[s][:,2], _soften(np, np.minimum(.06, .08*np.maximum(0, speed-.2))[:,None], .8)[:,0])
        paws[s] = _soften(np, np.array(paws[s]), 1.)
    height = _soften(np, (path[:,2:]-ground*scale)-.31, 1.)[:,0]
    return angles, _soften(np, path[:,:2], 1.2), np.maximum(-.15, height), paws, feet


def perform(actor, clip, at, *, speed=1, size=1, seed=0, exaggerate=1.25, twos=False,
            blend=.2, offset=0, duration=None, mirror=False, settle=True):
    """Put one library take on the bear, from the pose and place he is in. Clips are listed by clips().

    exaggerate pushes the poses past the capture, holds the extremes and hurries what lies between.
    1 is the plain take. offset and duration trim the source in seconds. blend is the way in, and with
    settle he comes to rest afterwards. Faces are yours: alter(a, t0, t1, {}, face={...}).
    """
    import numpy as np
    if clip not in clips():
        raise ValueError(f"no clip {clip!r}, see library/SOURCES.md and moves.clips()")
    file = _FILES / (clip + ".npz")
    st, rng = actor.st, Random(seed)
    st.inputs.add(file)
    with np.load(file, allow_pickle=False) as src:
        data = {k: np.array(v, float) for k,v in src.items()}
    lo = round(offset*30)
    hi = min(len(data["pelvis"]), lo+round(duration*30)+1 if duration is not None else len(data["pelvis"]))
    if lo < 0 or hi-lo < 3 or speed <= 0:
        raise ValueError("empty clip range or invalid speed")
    angles, path, height, paws, feet = _retarget(np, actor, clip, {k: v[lo:hi] for k,v in data.items()})
    count = hi-lo
    start = st.at(at)
    base, place, _ = _entry(actor, start)
    initial = _previous(actor, start, "turn")
    push = size*(1+(exaggerate-1)*rng.uniform(.9,1.1))
    # Animators hold a pose and hurry the change. Give time to the still parts, take it from the fast ones.
    pace = np.linalg.norm(np.gradient(np.concatenate([paws["l"], paws["r"], angles[:,1:]/90], 1), axis=0), axis=1)
    pace = _soften(np, pace[:,None], 1.5)[:,0].clip(0)
    cost = (pace+.35*pace.mean()+1e-6)**-min(.8, max(0, 2*(exaggerate-1)))
    cost = cost.clip(.6*np.median(cost), 1.7*np.median(cost))
    clock = np.concatenate([[0], np.cumsum((cost[1:]+cost[:-1])/2)])
    clock *= (count-1)/clock[-1]
    # Away from his own average as well as from rest, so a quiet take still has contrast.
    contrast = 1+(push-1)*1.6
    middle = angles.mean(0)
    middle[0] = 0
    strong = middle*push+(angles-middle)*contrast
    strong[:,0] = angles[:,0]-angles[0,0]
    # A man bows from the waist and keeps his face. With this head the same bow is a ball on the floor.
    waist = strong[:,1]+strong[:,3]
    kept = np.where(waist > 24, 24+20*np.tanh((waist-24)/40), waist)
    strong[:,1] -= (waist-kept)*.5
    strong[:,3] -= (waist-kept)*.5
    look = kept+strong[:,6]
    strong[:,6] -= np.where(look > 14, look-14-14*np.tanh((look-14)/28), 0)
    spin = Matrix.Rotation(radians(initial-angles[0,0]), 3, "Z")
    origin = np.array([*path[0], 0])
    length = (count-1)/(30*speed)
    phase = rng.uniform(0, tau)
    blink = rng.uniform(.5, 1.6)

    def at_time(track, x):
        x = min(count-1., max(0., x))
        i = min(int(x), count-2)
        return track[i]+(track[i+1]-track[i])*(x-i)

    for f in _frames(actor, start, start+length):
        now = _elapsed(st, f, start, twos)
        x = float(np.interp(now*30*speed, clock, np.arange(count)))
        a, late, early = (at_time(strong, x-d) for d in (0,1.3,-1))
        p = dict(tip=a[1], roll=a[2], twist=0., bend=a[3], lean=a[4], coil=a[5],
                 nod=late[6], tilt=late[7], head=early[8], side=0., fwd=0., head_squash=0.)
        rise = at_time(height, x)
        fall = (at_time(height, x+1)-at_time(height, x-1))*15
        p["up"] = rise*push
        p["squash"] = max(-.14, min(.12, .09*fall+.5*min(0, rise)))*push
        p["ears"] = max(-24, min(30, -26*(at_time(height, x-1)-at_time(height, x-3.5))*12))
        turn = initial+a[0]
        body = spin @ (Vector((*at_time(path, x), 0))-Vector(origin))
        for s, sign in (("l",1), ("r",-1)):
            foot = spin @ Vector(at_time(feet[s], x)-origin) - body
            local = Matrix.Rotation(radians(-turn), 3, "Z") @ foot
            rest = actor.rest["foot."+s.upper()]
            p["foot_"+s] = (local.x-rest.x, local.y-rest.y, max(0., local.z))
            p["heel_"+s], p["toe_"+s] = min(28, 180*local.z), 0.
            reach = Vector(at_time(paws[s], x-.6))
            reach = Vector(_REST["hand_"+s]) + (reach-Vector(_REST["hand_"+s]))*push
            px, py, pz = reach
            # Round the belly and the cheeks, never through them.
            if abs(px) < .5 and py < .05:
                py = min(py, -(.56**2-px*px)**.5)
            elif py >= .05:
                px = sign*max(.53, sign*px)
            p["hand_"+s] = (px, py, pz)
        blink_gap = abs((now-blink+1.35) % 2.7-1.35)
        p["face"] = base["face"] | {"blink."+s: max(0, 1-blink_gap*24/2.6) for s in "LR"}
        if mirror:
            p = actor.mirror(p)
            body.x, turn = -body.x, 2*initial-turn
            # Mirrored about the way he faces, not about the world.
            body = Matrix.Rotation(radians(2*initial), 3, "Z") @ body
        # The pose he came from dies away inside the take. Feet that have to move are picked up.
        w = _smooth(now/blend) if blend else 1.
        if w < 1:
            for k in _LAG:
                if k in p and k in base:
                    p[k] = _blend(base[k], p[k], w)
            for s in "lr":
                moved = (Vector(p["foot_"+s])-Vector(base["foot_"+s])).xy.length
                x, y, z = _blend(base["foot_"+s], p["foot_"+s], w)
                p["foot_"+s] = (x, y, z+min(.06, moved)*4*w*(1-w))
        p["place"], p["turn"] = tuple((place+body).xy), turn
        _breathe(p, now*24, phase, .4)
        _over_feet(actor, p)
        _off_cheeks(p)
        _emit(actor, f, p)
    end = start+length
    if settle:
        return _play(actor, end, [(9, _REST, "ease")], end+14/24, size=1, speed=1, seed=seed, twos=twos)
    return end
