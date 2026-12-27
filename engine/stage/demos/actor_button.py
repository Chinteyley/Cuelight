"""DON'T. He strolls in, reads the sign, checks that nobody is looking, and jumps on it anyway.

Silent, just under nine seconds, keyed pose to pose in frames of 24 a second. Everything he does
is a drawing in _act(): the numbers are the pose, the word after it is how he arrives there.
"""
from math import cos, exp, pi, radians, sin

import bpy
from stage import flesh, lens, look

FROM, TO = 0, 8.8
SAMPLES = 32
X = .70                      # the button stands here
TOP = .335                   # its cap, and how far it goes down
DOWN = .185
HIT = 158
BUTTON, SIGN = (X, -.75, .45), (X, -.5, 2.25)  # cheated to the front, so his face stays ours


def _keys(obj, path, poses, index=-1):
    for f, value in poses:
        if index < 0:
            setattr(obj, path, value)
        else:
            getattr(obj, path)[index] = value
        obj.keyframe_insert(path, index=index, frame=f+1)


def _set(st):
    """The button and the sign over it. Returns the cap, which he rides down."""
    red, cream = look.mat("candy", "ff1c08"), look.mat("candy", "fff3dc")
    ink, brass = look.mat("candy", "2a1440"), look.mat("candy", "ffb52e")
    look._lathe(st, "base", (X, 0, 0), [(.585, 0), (.62, .03), (.62, .11), (.585, .155), (.55, .165)], cream)
    look._lathe(st, "collar", (X, 0, 0), [(.545, .12), (.545, .185), (.525, .2), (.49, .2), (.48, .17)], brass)
    r, edge = .455, .075
    round_ = [(r-edge+edge*sin(a), TOP-edge*.8+edge*.8*cos(a)) for a in (pi/2*(1-i/8) for i in range(9))]
    cap = look._lathe(st, "cap", (X, 0, 0), [(r, .02), *round_, (.2, TOP+.006), (.02, TOP+.008)], red, sides=96)
    _keys(cap, "location", [(0, 0), (HIT, 0), (HIT+2, DOWN-TOP-.02), (HIT+5, DOWN-TOP+.015), (HIT+8, DOWN-TOP)], 2)

    # The sign hangs on one nail, so the blow can knock it.
    look._tube(st, "post", [(X, .86, 0), (X, .86, 2.78)], .032, cream)
    nail = st.link(bpy.data.objects.new("nail", None))
    nail.location = (X, .8, 2.76)
    look._box(st, "board", (0, 0, -.22), (1.16, .07, .46), ink, .05, nail)
    look._box(st, "face", (0, -.03, -.22), (1.07, .05, .37), cream, .04, nail)
    line = bpy.data.curves.new("DON'T", "FONT")
    line.body, line.align_x, line.align_y = "DON'T", "CENTER", "CENTER"
    line.font = bpy.data.fonts.load("/System/Library/Fonts/Supplemental/Arial Black.ttf")
    line.size, line.extrude, line.bevel_depth = .32, .01, .004
    line.materials.append(red)
    text = st.link(bpy.data.objects.new("DON'T", line), nail)
    text.location, text.rotation_euler.x = (0, -.066, -.215), pi/2
    for f in range(HIT, st.scene.frame_end):
        t = (f-HIT)/24
        nail.rotation_euler.y = radians(-7*(1-exp(-6*t)) + 13*exp(-3.2*t)*sin(15*t))
        nail.keyframe_insert("rotation_euler", index=1, frame=f+1)
    nail.rotation_euler.y = 0
    nail.keyframe_insert("rotation_euler", index=1, frame=1)
    return cap


def _act(a, cap):
    def pose(f, arrive="ease", late=None, arc=None, **p):
        a.key(f/24, p, arrive, late=late, arc=arc)

    def hold(f, g):
        a.hold(f/24, g/24)

    # The stroll: nose in the air, eyes shut, four steps of eight frames towards the button.
    turn = 47
    way = sin(radians(66)), -cos(radians(66))
    side = cos(radians(turn)), sin(radians(turn))
    stop, step = (-.64, .02), .31

    def on(s, along, lift=0.):
        """The world point of a foot `along` metres short of where he stops."""
        w = .185*(1 if s == "l" else -1)
        return "world", stop[0]+way[0]*along+side[0]*w, stop[1]+way[1]*along+side[1]*w, .08+lift

    def body(along):
        return stop[0]+way[0]*along, stop[1]+way[1]*along

    a.key(0, dict(turn=turn, face={"happy": 1, "big_smile": .25, "blush": 1.2}))
    for i in range(4):
        f, front, back, m = 8*i, *("lr" if i % 2 else "rl"), (1 if i % 2 else -1)
        x = -step*(4-i)
        # Contact: heel first, the far arm forward, shoulders against the hips.
        contact = {"place": body(x), "up": -.022, "tip": 1, "roll": 2*m, "twist": -9*m, "bend": -9, "lean": -2*m,
                   "coil": 19*m, "nod": -7, "tilt": 5*m, "head": -8*m, "foot_"+front: on(front, x+step/2),
                   "foot_"+back: on(back, x-step/2), "toe_"+front: 22, "heel_"+back: 14, "toe_"+back: 0,
                   "heel_"+front: 0, "hand_"+back: ((.5, -.45, -.11) if back == "l" else (-.5, -.45, -.11)),
                   "hand_"+front: ((.58, .27, -.24) if front == "l" else (-.58, .27, -.24))}
        pose(f, "through", **contact)
        pose(f+2, "through", place=body(x+step*.27), up=-.052, squash=-.035, roll=-3*m, nod=-3,
             **{"toe_"+front: 0, "heel_"+back: 38})
        pose(f+5, "through", place=body(x+step*.66), up=.034, squash=.03, roll=-5*m, lean=4*m, twist=0, coil=0,
             nod=-10, tilt=-2*m, **{"foot_"+back: on(back, x+step*.62, .125), "heel_"+back: 10})
        a.plant(front, f/24, (f+8)/24)

    # One foot is still in the air when he sees it.
    pose(32, "ease", place=body(-.06), up=.0, squash=0, roll=-5, twist=-6, bend=-3, lean=3, coil=10, nod=2, tilt=4,
         head=3, foot_l=on("l", -.16), foot_r=on("r", .06, .085), heel_r=0, toe_r=12, toe_l=0, heel_l=0,
         hand_l=(.58, .08, -.3), hand_r=(-.54, -.36, -.16), look=BUTTON,
         face={"happy": 0, "big_smile": 0, "wide": .35, "blush": 1})
    a.plant("l", 24/24, 146/24)
    hold(32, 39)
    # The take: down into himself, then up on his toes.
    pose(42, "snap", up=-.105, squash=-.09, head_squash=-.07, roll=0, twist=0, tip=3, bend=9, lean=0, coil=0, nod=-2,
         tilt=0, head=0, foot_r=on("r", .03), toe_r=0, hand_l=(.58, -.28, -.25), hand_r=(-.62, -.24, -.29), ears=(24, 24),
         face={"blink": 1, "wide": 0})
    pose(46, "overshoot", up=.075, squash=.1, head_squash=.07, tip=-9, bend=-13, nod=-14, heel_l=20, heel_r=20,
         hand_l=(.62, .09, -.25), hand_r=(-.68, -.12, -.16), ears=(-10, -10), grip_l="open", grip_r="open",
         face={"blink": 0, "wide": 1, "small_o": .9})
    hold(46, 53)
    # He reads the sign, a paw at his chin.
    pose(60, "ease", up=-.012, squash=0, head_squash=0, tip=-3, roll=5, side=.03, bend=-4, lean=-7, coil=5, nod=-3,
         tilt=13, heel_l=0, heel_r=0, hand_r=(-.34, -.52, .28), hand_l=(.59, -.04, -.33), ears=(4, 0), look=SIGN,
         grip_r="relaxed", grip_l="relaxed", late={"hand_r": .1},
         face={"wide": .25, "small_o": 0, "flat": .7, "brow_up.L": .8, "brow_down.R": .5})
    hold(60, 66)
    # From the word to the thing itself.
    pose(70, "snap", look=BUTTON, nod=4, tilt=9, lean=-2, bend=3, up=-.03, hand_r=(-.38, -.53, .14), face={"wide": .5, "brow_down.R": .2})
    hold(70, 75)

    # Anybody there? Away from us first, then along the wall, and there we are.
    pose(78, "snap", look=None, turn=32, up=-.05, roll=-4, side=-.02, tip=4, bend=9, lean=5, coil=-24, head=-36, nod=-9,
         tilt=-6, hand_r=(-.58, -.1, -.33), hand_l=(.55, -.22, -.3), grip_r="relaxed", ears=(10, 16),
         face={"wide": .1, "small_o": 0, "flat": 1, "look_x": -1, "brow_up.L": .2, "brow_down.R": 0,
               "half": .22})
    hold(78, 84)
    pose(89, "snap", arc={"nod": 9}, coil=6, head=10, roll=4, lean=-4, tilt=7, nod=-7, hand_l=(.59, -.1, -.33), hand_r=(-.55, -.22, -.3),
         face={"look_x": 1})
    hold(89, 94)
    pose(99, "snap", arc={"nod": 7}, turn=20, coil=-6, head=4, roll=0, lean=0, side=0, tip=0, bend=2, tilt=0, nod=0,
         up=-.01, hand_l=(.6, -.08, -.33), hand_r=(-.6, -.08, -.33), ears=(-6, -6),
         face={"look_x": 0, "half": 0, "wide": .75, "flat": 1, "brow_up.L": .5, "brow_up.R": .5})
    hold(99, 109)
    # Who, me? Paws behind him, up on his toes, whistling at the ceiling, an eye on the button.
    pose(116, "overshoot", up=.035, heel_l=14, heel_r=14, tip=-5, roll=5, side=.03, bend=-9, lean=-9, coil=-6, head=0,
         nod=-17, tilt=15, hand_l=(.42, .47, -.2), hand_r=(-.42, .47, -.2), ears=(2, 2),
         face={"wide": 0, "flat": 0, "small_o": .85, "look_x": -.5, "look_y": .9, "brow_up.L": 1, "brow_up.R": 1,
               "blush": 1.7})
    pose(124, "ease", up=-.01, heel_l=0, heel_r=0, roll=-5, side=-.02, lean=7, tilt=-11, head=-6, nod=-13)
    pose(129, "snap", nod=0, tilt=-13, head=16, coil=4, face={"look_x": 1, "look_y": -.75, "small_o": 0, "half": .4,
         "smile_bias": .9, "brow_up.L": .9, "brow_up.R": 0, "brow_down.R": .7})
    hold(129, 134)

    # The wind-up, the leap, the landing.
    pose(140, "ease", turn=48, place=(-.70, .02), up=-.175, fwd=-.05, side=0, tip=9, roll=-3, bend=13, lean=-5,
         coil=-13, nod=-26, tilt=-4, head=8, squash=-.08, head_squash=-.05, hand_l=(.52, .45, .08),
         hand_r=(-.6, .42, .02), grip_l="fist", grip_r="fist", ears=(20, 26),
         face={"look_x": .5, "look_y": -.3, "half": 0, "smile_bias": 0, "big_smile": .55, "brow_up.L": 0,
               "brow_down.L": .9, "brow_down.R": .9})
    hold(140, 145)
    pose(148, "slam", place=(-.52, .01), up=.13, fwd=.06, tip=12, bend=-9, lean=4, coil=6, nod=-14, head=4, squash=.16,
         head_squash=.07, heel_l=42, heel_r=42, hand_l=(.7, -.34, .3), hand_r=(-.74, -.2, .3), grip_l="open",
         grip_r="open", ears=(26, 30), face={"big_smile": 1, "brow_down.L": 0, "brow_down.R": 0, "happy": 1})
    a.plant("r", 42/24, 146/24)
    # In the air he is all joy: up through the arc, a tuck at the top, legs down to meet the button.
    pose(151, "through", place=(-.18, 0), up=.62, turn=28, tip=3, bend=-12, lean=5, coil=4, nod=-9, head=0, tilt=6,
         squash=.09, head_squash=.02, fwd=0, heel_l=38, heel_r=30, foot_l=(.02, .03, .4), foot_r=(-.02, .12, .46),
         hand_l=(.8, -.18, .36), hand_r=(-.82, -.12, .3))
    pose(154, "through", place=(.27, 0), up=.83, turn=12, tip=-4, bend=6, lean=-4, coil=0, nod=6, tilt=-5, squash=-.02,
         heel_l=0, heel_r=0, toe_l=18, toe_r=10, foot_l=(.07, -.16, .92), foot_r=(-.05, -.06, .86),
         hand_l=(.82, -.14, .3), hand_r=(-.84, -.14, .33), ears=(-14, -14))
    pose(HIT, "linear", arc={"up": .09, "foot_l": (0,0,.1), "foot_r": (0,0,.1)}, place=(X, 0), up=TOP+.03, turn=0, tip=3, bend=4, lean=0, nod=8, tilt=0, squash=.06, toe_l=0, toe_r=0,
         late={"face": .05}, foot_l=(0, 0, TOP+.008), foot_r=(0, 0, TOP+.008), hand_l=(.8, -.14, .36), hand_r=(-.8, -.14, .36))
    end = 8.8
    a.plant("l", HIT/24, end, on=cap)
    a.plant("r", HIT/24, end, on=cap)
    pose(HIT+3, "ease", up=.03, tip=8, bend=20, nod=13, squash=-.17, head_squash=-.14, ears=(36, 38),
         hand_l=(.67, -.26, -.34), hand_r=(-.67, -.2, -.34), grip_l="fist", grip_r="fist", late={"face": 0, "hands": .033},
         face={"happy": 0, "big_smile": 0, "blink": 1, "flat": 1, "blush": 1})
    pose(HIT+8, "overshoot", up=.215, tip=-3, bend=-3, nod=-2, tilt=-3, squash=.05, head_squash=.03, ears=(-8, -4),
         hand_l=(.66, -.14, -.23), hand_r=(-.67, -.12, -.25))
    # He waits for it, eyes screwed shut, paws braced.
    pose(HIT+14, "ease", up=.165, tip=2, bend=5, nod=7, tilt=2, lean=2, squash=-.03, head_squash=0, ears=(18, 14),
         hand_l=(.645, -.09, -.31), hand_r=(-.65, -.08, -.31), face={"brow_down.L": .6, "brow_down.R": .6})
    hold(HIT+14, HIT+25)
    # Nothing. One eye. The other. Down at the button.
    pose(HIT+28, "snap", tilt=8, nod=4, lean=-2, ears=(-4, 12), face={"blink.L": 0, "wide": .15, "brow_down.L": 0,
         "brow_up.L": .8, "look_x": .3, "look_y": -.5})
    # And then, slowly, us.
    pose(HIT+35, "ease", tilt=3, nod=17, head=4, ears=(8, 8), hand_l=(.645, -.09, -.31), hand_r=(-.65, -.08, -.31),
         grip_l="relaxed", grip_r="relaxed", face={"blink": 0, "brow_down.R": 0, "look_x": 0, "look_y": -.9})
    pose(HIT+46, "ease", up=.185, squash=0, tip=0, bend=0, nod=-4, tilt=-7, head=-6, lean=-3, ears=(0, 6),
         late={"face": 0}, face={"look_y": 0, "wide": .3, "brow_up.L": .5, "brow_up.R": .5})
    hold(HIT+46, end*24)


def shot(st):
    a = st.actor("hero")
    _act(a, _set(st))
    flesh.alive(a, amount=.56)
    look.light(st, "candy", subject=(0, 0, 0), backdrop=False)
    look.cyclorama(st, "4fd6cf")
    st.scene.render.motion_blur_shutter = .28
    wide = dict(height=2.84, angle=3, lens=62, y=.455, aperture=None)
    lens.shot(st, (-.08, 0, 0), **wide)
    lens.cut(st, 75/24, (-.62, 0, 0), height=2.17, size="medium", angle=2, side=19, lens=70, aperture=None).push(75/24, 125/24, 1.07)
    c = lens.cut(st, 126/24, (-.08, 0, 0), **wide)
    c.track(148/24, (HIT+5)/24, (X*.66, 0, 0)).shake(HIT/24, .8)
    c.track((HIT+27)/24, 8.7, (X*.38, 0, .4)).push((HIT+27)/24, 8.7, 1.62)
