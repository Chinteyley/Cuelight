"""Six seconds on a toy boulevard: crane, lens on the tarmac, dolly zoom, orbit, landing."""
from stage import lens, look

FROM, TO, SIZE = 0, 6, (1920, 1080)


def _sprint(a):
    # Each foot owns three frames of the lane before take-off. A lifted foot rolls the hips; lean, tilt
    # and head take that out again, so the legs whirl under a face that can be read.
    contact = dict(foot_l=(0,-.15,0), foot_r=(0,.25,.23), hand_l=(.5,.31,-.24),
                   hand_r=(-.39,-.54,.14), bend=13, nod=-9, coil=11, twist=-6,
                   up=-.035, squash=-.045, ears=12, heel_r=24, heel_l=0, lean=-9, tilt=-5)
    flight = dict(foot_l=(0,.21,.13), foot_r=(0,-.26,.21), hand_l=(.41,-.47,.02),
                  hand_r=(-.58,.18,-.2), bend=9, nod=-6, coil=-7, twist=5,
                  up=.104, squash=.04, ears=-9, heel_r=0, heel_l=23, lean=-4, tilt=-3)
    for i in range(18):
        t = i/4
        side = "r" if i%2 else "l"
        for f, pose in ((0,contact),(2,contact | dict(up=-.07, squash=-.08, foot_r=(0,.04,.25))),
                        (4,flight)):
            p = a.mirror(pose) if i%2 else pose
            p = p | dict(place=(-5.4+2.4*(t+f/24),0),turn=90,head=(-17 if i<13 else -35)-p["coil"]-p["twist"],
                         face={"big_smile":.64,"blush":.72,"blink":1 if i==9 and f==2 else 0})
            a.key(t+f/24, p, "linear", late={"hands":.026,"head":.03})
        a.plant(side,t,t+3/24)
    a.key(4.5,dict(lean=0,tilt=0,place=(5.4,0),turn=68,head=-37,bend=21,up=-.09,squash=-.12,
                   foot_l=(0,0,0),foot_r=(0,.1,.09),heel_l=0,heel_r=0,
                   hand_l=(.63,.22,-.24),hand_r=(-.58,.3,-.22),face={"blink":1}),"slam")
    a.key(4.79,dict(place=(5.98,0),turn=24,head=-13,bend=-6,coil=-8,twist=4,up=.34,
                    squash=.08,ears=-16,foot_l=(.04,-.15,.35),foot_r=(-.04,.1,.42),
                    hand_l=(.74,-.22,.47),hand_r=(-.78,-.23,.28),face={"big_smile":1,"blink":0}),"snap")
    a.key(5.04,dict(place=(6.29,0),turn=11,head=-6,up=-.105,squash=-.14,ears=19,bend=20,
                    foot_l=(0,0,0),foot_r=(0,0,0),hand_l=(.51,-.36,-.18),hand_r=(-.52,-.26,-.25),
                    face={"blink":1}),"slam")
    a.key(5.32,dict(up=.02,squash=.02,bend=0,tilt=-11,nod=2,ears=-4,coil=4,
                    hand_l=(.72,-.22,.33),hand_r=(-.63,-.15,-.18),face={"blink":0}),"overshoot")
    a.key(5.86,dict(up=0,squash=0,tilt=-6,hand_l=(.64,-.24,.19),face={"blink.L":1}),"drift")


def shot(st):
    bear = st.actor("hero")
    _sprint(bear)
    look.quality(st)
    st.scene.render.motion_blur_shutter = .24  # four strides a second: longer smears his eyes
    lights = look.light(st, "candy", subject=bear, backdrop=False)
    lights["key"].location.x = 3
    look.sky(st, ("ffe9d2","bfe4ff","5fb2f5"), 0, 20, radius=48, around=360)
    look.clouds(st)
    look.road(st, length=70)
    town = look.city(st, length=52)
    # Close the far end of the avenue, for the long lens that looks along it.
    far = look.city(st, length=16, seed=21)
    far.location.x, far.rotation_euler.z = -17, 1.5708
    far.parent = town
    look.air(town, bear, "a4ccf2", near=2.6, far=12, most=.72)

    # From the rooftops down to his shoulder.
    c = lens.shot(st, bear, "wide", angle=34, side=14, lens=40, x=.4, aperture=2)
    c.crane(0, 1.3, -2.6).push(0, 1.3, 1.75)
    # On the tarmac in front of him, wide-angle: the feet come down beside the lens.
    c = lens.cut(st, 1.25, bear, angle=-24, side=52, lens=20, x=.43, y=.55, height=2.8, aperture=4)
    c.handheld(1.25, 2.25, 1.2).whip(2.1, 2.35, -46)
    c = lens.cut(st, 2.25, bear, size="medium", side=61, lens=80, angle=5, aperture=2.8, y=.6, height=2.3)
    c.dolly_zoom(2.25, 3.33, 32).handheld(2.25, 3.33)
    c = lens.cut(st, 3.33, bear, lens=30, side=-4, x=.4, angle=4, aperture=2)
    c.orbit(3.33, 4.83, 66).follow(.1).crane(3.33, 4.83, .5)
    c = lens.cut(st, 4.58, bear, lens=50, angle=-4, side=5, y=.43, height=2.19, aperture=2)
    c.shake(5.04, .6).crash(5.23, 5.62, 1.36).track(5.23, 5.62, (0,0,.22))
    # He drops so fast that a full shutter doubles his eyes: shorten it until he is down.
    st.later(lambda: _sharp(st, 4.9, 5.12), 60)


def _sharp(st, start, end):
    render, usual = st.scene.render, st.scene.render.motion_blur_shutter
    first, last = round(st.frame(start)), round(st.frame(end))
    for frame in range(first-1, last+2):
        render.motion_blur_shutter = .12 if first <= frame <= last else usual
        render.keyframe_insert("motion_blur_shutter", frame=frame)
