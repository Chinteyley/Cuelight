"""Editable performances for the Stage bear. Calls return the end time in seconds.

    from stage.moves import act, gait, dance, perform
    t = gait(a, "strut", "b1", [(0, 1), (0, 0)], tempo=120)
    t = act(a, "double_take", t, size=1.15, seed=3)
    t = dance(a, "disco", t, beats=8)
    t = perform(a, "Yes", t, exaggerate=1.2, twos=True)
    a.key(t + .25, {"nod": -12})

ACTS, GAITS and DANCES list the choices. Speed 1 plays the authored timing,
size 1 plays full poses. A seed varies the casting and timing. Use mirror=True
to explicitly switch the lead side. All times are seconds or film cues.
"""
from math import atan2, ceil, degrees, dist, radians, sin, tau
from pathlib import Path
from random import Random

from mathutils import Matrix, Vector


# Pose drawings in centimetres relative to the chest. Each drawing is complete
# so the second actor can enter it from a different move.
_FACES = {
    "": {}, "shut": dict(blink=1), "grin": dict(big_smile=1, happy=.85),
    "smile": dict(big_smile=.85), "oh": dict(small_o=1, wide=.95),
    "wide": dict(wide=.85), "hmm": dict(half=.68, flat=.6),
    "down": dict(frown=1, half=.45), "strain": dict(blink=.9, frown=.85),
    "sleep": dict(blink=1, small_o=.5), "yawn": dict(half=.85, yawn=1),
    "wink": {"blink.L": 1, "big_smile": 1}, "proud": dict(happy=.8, smile_bias=.9),
}
_CLEAR = dict.fromkeys(("blink", "half", "happy", "big_smile", "wide", "small_o", "flat",
                        "frown", "yawn", "smile_bias", "look_x", "look_y"), 0.)


def _pose(shift, bend, lean, coil, left, right, face="", *, nod=0, tilt=0, head=0,
          up=0, squash=0, ears=0, eyes=0, **extra):
    return dict(side=shift/100, up=up/100, roll=-shift*.54, twist=-coil*.36,
                bend=bend, lean=lean, coil=coil, nod=nod, tilt=tilt, head=head,
                hand_l=tuple(x/100 for x in left), hand_r=tuple(x/100 for x in right),
                face=_CLEAR | _FACES[face] | {"look_x": eyes}, squash=squash/100,
                head_squash=squash/250, ears=ears,
                **(dict(foot_l=(0,0,0), foot_r=(0,0,0), heel_l=0, heel_r=0,
                        toe_l=0, toe_r=0, fwd=0, tip=0) | extra))


_REST = _pose(2, 1, 0, -4, (56,-16,-24), (-59,-9,-22), tilt=2)
_DIP = _pose(-5, 17, -8, -16, (50,-35,-16), (-56,1,-23), "shut", nod=8, up=-8, squash=-10, ears=22)
_OPEN = _pose(5, -8, 8, 13, (76,-12,36), (-74,-20,18), "smile", nod=-7, tilt=-8, squash=7, ears=-12)
_LAND = _pose(4, 22, 8, 12, (60,-21,-22), (-66,-18,-18), "shut", up=-10, squash=-14, ears=24, nod=9)
_FLOAT = _pose(0, -9, -6, -16, (70,-23,42), (-78,-9,30), "oh", up=27, squash=7,
               foot_l=(.055,-.09,.34), foot_r=(-.06,.05,.29), toe_l=14, tilt=10, ears=-16)

# Frame, drawing, arrival. A long interval between similar drawings is a moving hold.
ACTS = {
    "double_take": [
        (5, _pose(-3, 4,-5,8,(55,-19,-23),(-59,-8,-21), head=23, eyes=.9)),
        (12,_pose(-5,3,-6,-9,(56,-14,-20),(-54,-28,-18),"hmm", head=-17, tilt=6)),
        (15,_DIP,"slam"),
        (19,_pose(7,-12,16,26,(68,-24,3),(-41,-50,5),"oh", head=29, tilt=-13, squash=9, eyes=1),"snap"),
        (30,_pose(6,-6,12,22,(65,-23,-5),(-44,-47,1),"wide",head=26,tilt=-9,eyes=.8),"drift")],
    "startled_jump": [(5,_DIP), (10,_FLOAT,"snap"), (12,_FLOAT | {"ears": 9}),
                      (17,_LAND,"slam"), (22,_OPEN,"snap"), (31,_REST)],
    "slow_realisation": [
        (8,_pose(-5,9,-10,7,(55,-19,-20),(-53,-31,-16),"hmm",tilt=14,eyes=-.8)),
        (24,_pose(-6,12,-8,11,(53,-22,-18),(-38,-55,9),"hmm",nod=5,tilt=16,eyes=.2),"drift"),
        (28,_DIP), (33,_pose(4,-7,9,16,(69,-24,23),(-48,-39,-7),"oh",tilt=-8,squash=6),"snap"),
        (48,_pose(6,-4,10,13,(64,-25,19),(-51,-32,-8),"smile",tilt=-12),"drift")],
    "shrug": [(6,_DIP), (11,_pose(-6,-4,5,-15,(71,-26,19),(-69,-34,28),"hmm",tilt=16,ears=16),"snap"),
              (21,_pose(-5,-2,4,-11,(69,-28,13),(-71,-29,23),"hmm",tilt=13,eyes=.6)), (30,_REST)],
    "facepalm": [
        (7,_pose(4,-6,8,14,(69,-28,19),(-52,-27,-21),"hmm",nod=-7,eyes=.7)),
        (12,_pose(-6,8,-12,-14,(24,-66,58),(-66,-10,-16),"shut",nod=9,tilt=6,up=-4,squash=-5),"slam"),
        (17,_pose(-6,5,-10,-10,(21,-65,53),(-59,6,-24),"shut",nod=7,tilt=10)),
        (32,_pose(-5,14,-6,-6,(25,-64,43),(-55,-15,-28),"down",nod=12,tilt=7),"drift"), (41,_REST)],
    "laugh": [(5,_DIP), (10,_OPEN | {"face":_CLEAR | _FACES["grin"]},"snap"),
              (15,_pose(6,21,10,-13,(25,-55,-9),(-36,-51,-11),"grin",up=-6,squash=-9),"slam"),
              (19,_pose(4,-13,9,15,(48,-46,4),(-55,-41,12),"grin",nod=-9,squash=7),"snap"),
              (24,_pose(-5,17,-12,9,(31,-54,-4),(-26,-55,-7),"grin",up=-5,squash=-6)),
              (28,_pose(-4,-8,-7,-11,(54,-33,4),(-42,-47,2),"grin",tilt=12),"snap"),(39,_REST)],
    "sulk": [(6,_OPEN), (11,_pose(-8,15,-14,-25,(4,-59,0),(-13,-58,16),"down",head=30,up=-6,squash=-7),"slam"),
             (17,_pose(-7,9,-10,-20,(9,-57,1),(-19,-56,15),"down",head=35,tilt=-8)),
             (35,_pose(-8,13,-11,-19,(13,-55,-2),(-16,-58,13),"down",head=32,nod=8,eyes=.9),"drift")],
    "proud_chest": [(6,_DIP),(12,_OPEN,"snap"),
                    (17,_pose(8,-14,6,20,(53,-29,-16),(-54,-25,-14),"proud",nod=-10,tilt=-10,squash=8)),
                    (33,_pose(7,-9,4,17,(54,-28,-18),(-52,-32,-15),"smile",nod=-8,tilt=-7,squash=4),"drift")],
    "bored_sway": [(9,_pose(7,8,9,-14,(58,-12,-23),(-52,-29,-23),"hmm",tilt=-15,eyes=.8)),
                   (24,_pose(-8,10,-12,17,(55,-23,-24),(-60,2,-25),"hmm",tilt=17,eyes=-.9),"drift"),
                   (29,_pose(-7,11,-9,12,(57,-19,-24),(-58,-11,-25),"shut",tilt=11)),(43,_REST)],
    "sleepy_nod": [(12,_pose(-4,-5,-7,8,(55,-25,-18),(-60,-14,-22),"yawn",nod=-12,tilt=13)),
                   (22,_pose(-6,6,-6,-7,(58,-12,-22),(-55,-21,-27),"sleep",nod=13,tilt=10)),
                   (26,_pose(-5,16,-9,-13,(53,-27,-22),(-52,-29,-24),"sleep",nod=22,up=-6,squash=-6),"slam"),
                   (30,_OPEN | {"face": _CLEAR | _FACES["wide"]},"snap"),(42,_REST)],
    "cheer": [(5,_DIP), (10,_OPEN,"snap"),
              (14,_pose(-6,-5,-11,-18,(66,-29,11),(-71,-18,49),"grin",tilt=14,heel_l=12)),
              (18,_DIP), (23,_FLOAT | {"face":_CLEAR | _FACES["grin"]},"snap"), (29,_LAND,"slam"), (37,_OPEN)],
    "point": [(6,_pose(-6,7,-10,-18,(32,-53,5),(-58,-13,-24),eyes=1)),
              (10,_pose(9,0,19,27,(87,-18,18),(-53,-29,-14),"wide",head=20,tilt=-15,eyes=.9),"snap"),
              (21,_pose(7,3,14,22,(83,-14,14),(-54,-25,-18),"smile",head=17,tilt=-10,eyes=.75)), (30,_REST)],
    "wave": [(5,_DIP), (10,_OPEN,"snap"),
             (14,_pose(-7,1,-13,-13,(53,-44,48),(-68,-11,-13),"smile",tilt=15,heel_l=8)),
             (18,_pose(6,-5,12,12,(80,-14,29),(-50,-34,-17),"grin",tilt=-13)),
             (22,_pose(-5,1,-10,-9,(55,-41,47),(-65,-14,-11),"smile",tilt=12)),
             (26,_pose(5,-4,10,9,(78,-15,31),(-52,-30,-15),"smile",tilt=-10)), (36,_REST)],
    "peek": [(6,_DIP),(13,_pose(10,3,30,19,(53,-31,3),(-22,-54,-9),"wide",tilt=9,head=15,eyes=1),"snap"),
             (22,_pose(11,2,34,16,(51,-34,6),(-24,-55,-5),"smile",tilt=12,head=9,eyes=.8),"drift"),
             (26,_DIP,"snap"),(34,_REST)],
    "catch": [(7,_pose(-4,-5,-6,12,(57,-41,14),(-54,-48,9),"wide",nod=-12)),
              (11,_pose(5,12,9,21,(20,-64,11),(-20,-64,8),"oh",nod=-7),"slam"),
              (15,_pose(-8,-16,-13,-18,(19,-54,6),(-20,-54,4),"shut",up=-6,squash=-9),"snap"),
              (26,_pose(-4,5,-6,-13,(20,-56,0),(-20,-56,-2),"smile",nod=14))],
    "throw": [(9,_pose(8,-9,14,39,(62,25,27),(-50,-51,5),"wide",head=-30)),
              (14,_pose(-7,6,-14,-36,(36,-63,21),(-67,22,-7),"oh",head=21,heel_l=14),"slam"),
              (18,_pose(-8,24,-17,-42,(6,-58,-9),(-71,11,-12),"shut",nod=5,up=-6,squash=-6),"snap"),
              (29,_REST)],
    "push": [(7,_pose(-5,-9,-8,-17,(29,-52,3),(-32,-51,6),"wide")),
             (12,_pose(5,19,11,13,(32,-62,19),(-31,-63,16),"strain",heel_r=12,up=-7,squash=-9),"slam"),
             (23,_pose(7,27,12,11,(29,-68,21),(-29,-68,20),"strain",heel_r=16,nod=-17),"drift"),
             (27,_LAND,"snap"), (38,_REST)],
    "lift": [(8,_pose(4,30,9,12,(27,-54,-20),(-26,-54,-19),"hmm",up=-10,squash=-12)),
             (16,_pose(-5,33,-9,-13,(27,-56,-18),(-26,-56,-18),"strain",up=-12,squash=-15),"drift"),
             (22,_pose(-6,-16,-8,-15,(26,-58,14),(-26,-58,10),"oh",squash=10),"snap"),
             (26,_pose(5,8,11,13,(26,-57,1),(-26,-57,-2),"strain",up=-6,squash=-9),"slam"),
             (37,_pose(3,-7,5,9,(26,-58,6),(-26,-58,4),"smile",nod=10))],
    "land": [(4,_FLOAT), (10,_LAND,"slam"), (15,_OPEN,"snap"), (25,_REST)],
    "trip": [(5,_pose(6,4,9,-16,(62,1,-21),(-55,-33,-9),foot_r=(0,-.15,.06))),
             (9,_pose(8,31,15,21,(74,-23,11),(-70,-31,19),"oh",nod=-16,foot_r=(0,.15,.16),heel_l=9),"slam"),
             (13,_pose(-6,-15,-18,-22,(66,-34,41),(-76,-18,-5),"wide",tilt=14,foot_l=(0,-.15,.12)),"snap"),
             (18,_LAND,"slam"), (30,_REST)],
}


def _scale(pose, size):
    out = {}
    for key, value in pose.items():
        if key == "face":
            out[key] = value
        elif isinstance(value, tuple):
            rest = _REST[key] if key.startswith("hand_") else (0,0,0)
            out[key] = tuple(a + (b-a)*size for a,b in zip(rest, value))
        else:
            out[key] = value * size
    return out


def act(actor, name, at, *, size=1, speed=1, seed=0, mirror=False):
    """Play one reaction, entering from the preceding key. The final drawing stays."""
    start = actor.st.at(at)
    actor.key(start, {})
    rng = Random(seed)
    size *= rng.uniform(.94, 1.06)
    for frame, pose, *style in ACTS[name]:
        t = start + (frame + rng.uniform(-.45,.45))/(24*speed)
        actor.key(t, _scale(actor.mirror(pose) if mirror else pose, size), *style)
    return t


# Two beats make a call, two more answer on the other side.
_LOW = _pose(-7, 32,-18,-23,(17,-58,-14),(-65,-16,-14),"hmm",
             nod=-19,up=-13,squash=-16,ears=23)
_LINE = _pose(-13,-4,-26,9,(89,0,15),(-73,-17,53),"smile",tilt=10,head=-9,
              foot_l=(.17,-.04,.22),toe_l=13,squash=6)
_STAR = _pose(0,-5,8,-9,(76,-15,57),(-84,-7,36),"grin",up=38,tilt=-14,
              foot_l=(.17,-.07,.46),foot_r=(-.14,.04,.41),squash=7,ears=-14)
DANCES = {
    "disco": [
        (.4, _LOW),
        (.91,_pose(-13,-6,29,19,(68,-22,64),(-55,-28,-17),"smile",tilt=-12,
                   head=-16,heel_l=19,squash=7),"slam"),
        (1.26,_pose(-11,-3,25,15,(77,-17,56),(-59,-23,-16),"wink",tilt=-14,heel_l=15),"snap"),
        (1.59,_pose(8,18,20,-29,(2,-60,-11),(-76,-6,8),"grin",tilt=-14,up=-7,squash=-10),"slam"),
        (2,   _LINE,"snap")],
    "stomp": [
        (.34, _LOW),
        (.73, _pose(-13,-8,-19,-26,(81,-14,41),(-27,-59,15),"wide",tilt=21,
                    foot_l=(.07,-.23,.26),toe_l=14),"snap"),
        (1,   _pose(6,31,16,19,(59,-24,-18),(-73,-8,-11),"grin",nod=-13,
                    up=-13,squash=-17,ears=26),"slam"),
        (1.44,_STAR,"snap"),
        (1.63,_STAR | {"ears": 10, "up": .36}),
        (2,   _LAND,"slam")],
    "scoop": [
        (.31,_pose(-9,22,-24,26,(59,-34,-17),(-28,-56,-15),"hmm",head=-15,
                   nod=-14,up=-10,squash=-12)),
        (.77,_pose(9,7,20,33,(83,-19,11),(3,-61,9),"smile",head=-15,tilt=-12),"drift"),
        (1,  _pose(13,-8,25,18,(71,-22,58),(-34,-56,36),"grin",tilt=-17,
                   foot_r=(-.16,0,.17),squash=6),"slam"),
        (1.4,_pose(7,-4,9,-14,(85,-12,31),(-84,-13,22),"smile",tilt=-9,heel_r=7),"snap"),
        (1.75,_pose(-5,24,-14,-21,(14,-60,4),(-20,-58,6),"grin",up=-9,squash=-13),"slam"),
        (2,  _pose(-3,7,-8,-13,(44,-46,-4),(-51,-39,5),"smile",tilt=8),"snap")],
}


def _previous(actor, t, key):
    f = actor.st.frame(t)
    return next((actor.keys[n][0][key] for n in sorted(actor.keys, reverse=True)
                 if n <= f and key in actor.keys[n][0]), actor.base[key])


def dance(actor, name, at, *, beats=4, size=1, speed=1, seed=0, mirror=False, spin=False):
    """Call and response on the film clock. Spin replaces the last two beats."""
    if beats <= 0 or beats % 2:
        raise ValueError("a dance phrase is two beats")
    start, beat = actor.st.at(at), actor.st.clock.beat/speed
    actor.key(start, {})
    rng = Random(seed)
    for i in range(beats//2):
        strength = size * rng.uniform(.95,1.04)
        phrase = DANCES[name]
        if spin and i == beats//2-1:
            angle = _previous(actor, start + 2*i*beat, "turn")
            sign = -1 if mirror else 1
            phrase = [(.32,_LOW,"ease",angle),
                      (.55,_OPEN | dict(up=.21, foot_l=(0,0,.24), foot_r=(0,0,.21)),"linear",angle+sign*53),
                      (.86,_STAR,"linear",angle+sign*186),
                      (1.16,_OPEN | dict(up=.18, foot_l=(0,0,.19), foot_r=(0,0,.23)),"linear",angle+sign*317),
                      (1.35,_LAND,"slam",angle+sign*360),
                      (1.65,_LINE,"snap",angle+sign*360), (2,_LINE,"ease",angle+sign*360)]
        for offset, pose, *options in phrase:
            drawing = actor.mirror(pose) if mirror ^ bool(i%2) else pose
            swing = 0 if offset % 1 == 0 else rng.uniform(-.035,.035)
            p = _scale(drawing, strength)
            if len(options) == 2:
                p["turn"] = options.pop()
            actor.key(start + (2*i + offset + swing)*beat, p, *options,
                      late={"hands": .07*beat, "head": .06*beat, "face": -.08*beat})
    return start + beats*beat


# Metres per step, toe clearance, flight height, contact and passing drawings.
# At contact the left foot and the opposite arm lead.
GAITS = {
    "stroll": (.23,.08,0,
        _pose(4,6,6,17,(59,12,-21),(-51,-37,-11),nod=-4,tilt=-5,up=-4),
        _pose(8,2,9,1,(59,-7,-21),(-58,-16,-21),tilt=-6,squash=3)),
    "strut": (.26,.15,0,
        _pose(7,-8,8,29,(60,19,-11),(-45,-51,9),"proud",nod=-9,tilt=-10,up=-4),
        _pose(11,-11,-8,-5,(56,-22,-18),(-55,-31,-12),"smile",nod=-6,tilt=11,squash=7)),
    "sneak": (.19,.14,0,
        _pose(5,22,8,18,(61,-28,12),(-37,-57,24),"hmm",nod=-17,up=-10,squash=-8,eyes=-.6),
        _pose(9,15,15,-4,(53,-42,18),(-54,-39,8),"wide",nod=-11,up=-6,tilt=-12,eyes=.7)),
    "tired_drag": (.18,.025,0,
        _pose(6,20,13,10,(53,-21,-24),(-51,-30,-24),"down",nod=9,tilt=6,up=-7,squash=-7),
        _pose(9,13,9,-3,(57,-12,-24),(-55,-19,-24),"hmm",nod=12,tilt=-7,up=-4)),
    "run": (.34,.17,.09,
        _pose(4,19,7,29,(59,28,-8),(-41,-52,21),nod=-14,up=-6,squash=-7),
        _pose(6,13,6,-7,(61,-14,-18),(-56,-32,1),nod=-9,tilt=-6,squash=4)),
    "panic_run": (.33,.21,.13,
        _pose(4,22,16,31,(69,16,34),(-43,-56,28),"oh",nod=-14,tilt=-11,up=-6,squash=-9),
        _pose(5,9,7,-12,(76,-14,49),(-73,-17,31),"wide",nod=-11,tilt=9,squash=6)),
    "skip": (.29,.19,.18,
        _pose(6,12,12,23,(58,18,-14),(-52,-39,12),"smile",nod=-7,tilt=-9,up=-6,squash=-9),
        _pose(9,-7,18,-13,(75,-14,44),(-79,-12,9),"grin",tilt=-14,squash=6)),
    "tiptoe": (.15,.09,0,
        _pose(4,-4,7,13,(58,-27,-2),(-46,-46,11),"wide",nod=7,up=-2,eyes=.6),
        _pose(8,-9,10,-3,(53,-36,6),(-59,-28,1),"hmm",nod=9,tilt=-9,up=4,squash=5)),
}


def _nearest(angle, previous):
    return previous + (angle-previous+180) % 360 - 180


def gait(actor, name, at, path, *, tempo=None, size=1, speed=1, seed=0, mirror=False):
    """Follow a floor polyline at tempo steps/minute (default one per film beat).

    Returns the end of the weight transfer onto both feet. Begin facing the
    first segment. Round tight corners with extra path points.
    """
    stride, lift, flight, contact, passing = GAITS[name]
    duration = (60/tempo if tempo else actor.st.clock.beat)/speed
    start = actor.st.at(at)
    rng = Random(seed)
    positions = [Vector(path[0])]
    for a,b in zip(path, path[1:]):
        count = ceil(dist(a,b)/(stride*size))
        positions.extend(Vector(a).lerp(Vector(b), j/count) for j in range(1,count+1))
    n = len(positions)-1
    if not n:
        raise ValueError("a gait needs a nonzero path")
    facing = []
    angle = _previous(actor, start, "turn")
    for i in range(n+1):
        dx,dy = positions[min(n,i+1)]-positions[max(0,i-1)]
        angle = _nearest(degrees(atan2(dx,-dy)), angle)
        facing.append(angle)

    def ankle(i, side):
        # Strike ahead of the hips so the loaded ankle passes underneath them.
        x,y = positions[i] if i in (0,n) else positions[i].lerp(positions[i+1], .43)
        turn = Matrix.Rotation(radians(facing[i]), 3, "Z")
        return Vector((x,y,0)) + turn @ actor.rest["foot."+side.upper()]

    actor.key(start, _REST | dict(place=tuple(positions[0]), turn=facing[0]))
    actor.key(start+.28*duration, _scale(_DIP, size*.5))
    for i in range(n):
        t = start + (i+.28)*duration
        left = bool(i%2) == mirror
        stance, swing = ("l","r") if left else ("r","l")
        planted = ankle(i, stance)
        takeoff, landing = ankle(max(0,i-1), swing), ankle(i+1,swing)
        release = .61 if flight else 1
        # Begin the pin on touchdown, including fractional-frame contacts.
        actor.plant(stance, t, t+duration*release)
        strength = size*rng.uniform(.95,1.05)
        for phase, draw, progress, rise in ((.16,contact,.06,.36),(.51,passing,.48,1),
                                             (.8,passing,.89,.62),(1,contact,1,0)):
            swapped = left if phase == 1 else not left
            p = _scale(actor.mirror(draw) if swapped else draw, strength)
            p["place"] = tuple(positions[i].lerp(positions[i+1],phase))
            p["turn"] = facing[i] + phase*(facing[i+1]-facing[i])
            air = flight*size if phase == .8 else 0
            p["up"] += air
            back = planted.copy()
            back.z += air
            front = takeoff.lerp(landing,progress)
            front.z += lift*size*rise + air
            p["foot_"+stance] = ("world", *back)
            p["foot_"+swing] = ("world", *front)
            p["heel_"+stance] = 14 if name == "tiptoe" else (9 if phase == .8 and flight else 0)
            p["toe_"+swing] = 10 if phase == .8 and name != "tired_drag" else 0
            actor.key(t+phase*duration, p, "slam" if phase == 1 else "linear",
                      arc={"foot_l":(0,0,0), "foot_r":(0,0,0)})
    touchdown = start + (n+.28)*duration
    end = touchdown + .62*duration
    actor.plant(swing, touchdown, end)
    closing = _scale(passing if left else actor.mirror(passing), .6)
    trailing = planted.lerp(ankle(n,stance), .53)
    trailing.z += .55*lift
    closing["foot_"+stance] = ("world", *trailing)
    closing["foot_"+swing] = ("world", *landing)
    actor.key(touchdown+.29*duration, closing)
    actor.key(end, _REST, "ease", arc=_NO_ARC)
    return end


_FILES = Path(__file__).resolve().parents[1] / "library/files/moves"
_SYNC = dict.fromkeys(("hips","chest","head","hands","arms","feet","ears","face"), 0)
_NO_ARC = dict.fromkeys(("hand_l","hand_r","foot_l","foot_r"), (0,0,0)) | {"nod": 0}


def clips():
    """The exact clip names accepted by perform."""
    return sorted(p.stem for p in _FILES.glob("*.npz"))


def _angles(matrix):
    return tuple(map(degrees, matrix.to_euler("XYZ")))


def _retarget(actor, data, index, strength, cmu, scale, floor):
    # Strip the parent's world orientation only after solving the source hierarchy.
    # The UAL mannequin has a permanent forward pitch at chest and neck.
    hip = Matrix(data["pelvis_rot"][index])
    chest = Matrix(data["spine_03_rot"][index])
    head = Matrix(data["Head_rot"][index])
    tip, roll, twist = _angles(hip)
    bend, lean, coil = _angles(hip.transposed() @ chest)
    nod, tilt, turn = _angles(chest.transposed() @ head)
    pelvis = Vector(data["pelvis"][index])
    height = (pelvis.z-floor)*scale
    p = dict(tip=tip*.63, roll=roll*.75, twist=twist*.74,
             bend=(bend-(0 if cmu else 13))*.78, lean=lean*.87, coil=coil,
             nod=nod, tilt=tilt, head=turn, up=max(-.14, height-.31),
             side=0, fwd=0, squash=0, head_squash=0, ears=0)
    for side, sign in (("l",1),("r",-1)):
        foot = Vector(data["foot_"+side][index])
        # Preserve the bear's stance width. Its ankles sit twice as far apart as a human's.
        offset = (foot-pelvis)*scale
        lift = max(0, (foot.z-floor)*scale-.008)
        p["foot_"+side] = (offset.x-sign*.04, offset.y, lift)
        p["heel_"+side] = p["toe_"+side] = 0
        wrist = Vector(data["hand_"+side][index])
        shoulder = Vector(data["upperarm_"+side][index])
        reach = chest.transposed() @ (wrist-shoulder) * (scale*2.2)
        x, y, z = reach + Vector((sign*.315,-.085,.14))
        # Lead with the palm round the belly before crossing the centre line.
        if abs(x)<.54 and y<.05:
            y = min(y, -(.57**2 - x*x)**.5)
        elif y >= .05:
            x = sign*max(.53, sign*x)
        p["hand_"+side] = (x,y,z)
    return _scale(p, strength)


def perform(actor, clip, at, *, speed=1, size=1, seed=0, exaggerate=1.18,
            twos=False, blend=.16, offset=0, duration=None, mirror=False):
    """Retarget one library take. Offset and duration trim the source in seconds.

    Blend adds handles before and after the capture and restores the incoming
    drawing at the new position. Set blend=0 to link adjacent captures directly.
    Facial acting is independent. Use exaggerate=1 for source spacing.
    """
    import numpy as np
    if clip not in clips():
        raise ValueError(f"Missing clip {clip!r}. See library/SOURCES.md and moves.clips()")
    path = _FILES / (clip + ".npz")
    actor.st.inputs.add(path)
    with np.load(path, allow_pickle=False) as src:
        data = dict(src)
    start, fps = actor.st.at(at), actor.st.fps
    lo = round(offset*30)
    hi = len(data["pelvis"])-1
    if duration is not None:
        hi = min(hi, lo+round(duration*30))
    if lo < 0 or lo >= hi or speed <= 0:
        raise ValueError("empty clip range or invalid speed")
    frames = max(1,round((hi-lo)*fps/(30*speed)))
    leg = sum(actor.bones[k+".L"].bone.length for k in ("thigh","shin"))
    cmu = clip == "CMU_13_17"
    scale = leg/(15.74 if cmu else .8)
    floor = min(data["foot_"+s][:,2].min() for s in "lr")
    strength = size*exaggerate*Random(seed).uniform(.97,1.03)
    place = Vector(_previous(actor, start, "place"))
    rotation = Matrix.Rotation(radians(_previous(actor, start, "turn")), 2)
    # Recover travel for in-place cycles from the backwards sweep of the supporting ankle.
    travel = np.zeros(hi+1)
    if clip.startswith(("Walk_", "Jog_", "Sprint_Loop", "Crouch_Fwd", "Zombie_Walk")):
        feet = np.stack([data["foot_"+s][:hi+1] for s in "lr"])
        nearest = feet[:,:,2].argmin(axis=0)
        velocity = np.diff(feet[:,:,1],axis=1)[nearest[1:], np.arange(hi)]
        travel[1:] = np.cumsum(np.maximum(0,velocity))
    if blend:
        actor.key(start,{})
    stance = {}
    for frame in range(frames+1):
        # Sharpen the transition between each pair of drawings, holding the extremes.
        u = (frame - frame%2 if twos and frame < frames else frame)/frames
        segments = max(1,round((hi-lo)/10))
        u -= min(.85,max(0,exaggerate-1))*sin(tau*segments*u)/(tau*segments)
        j = min(hi,lo+round(u*(hi-lo)))
        t = start + blend + frame/fps
        p = _retarget(actor, data, j, strength, cmu, scale, floor)
        if mirror:
            p = actor.mirror(p)
        if frame == 0 and blend:
            restore = {k:_previous(actor, start, k) for k in p}
        delta = data["pelvis"][j,:2]-data["pelvis"][lo,:2]
        delta[1] -= travel[j]-travel[lo]
        if mirror:
            delta[0] *= -1
        p["place"] = tuple(place + rotation @ Vector(delta)*scale)
        for s in "lr":
            low = p["foot_"+s][2] <= .014
            if low:
                p["foot_"+s] = (*p["foot_"+s][:2],0)
                stance.setdefault(s,t)
            if s in stance and (not low or frame==frames):
                end = t if low else t-1/fps
                begin = stance.pop(s)
                if end > begin:
                    actor.plant(s,begin,end)
        actor.key(t,p,"linear",late=_SYNC,arc=_NO_ARC)
    if blend:
        actor.key(t+blend,restore,late=_SYNC)
    return t+blend
