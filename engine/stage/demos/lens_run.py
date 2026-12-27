"""Six seconds on a toy boulevard. Crane, foot chase, dolly zoom, orbit, landing."""
from stage import lens, look

FROM, TO, SIZE = 0, 6, (1920, 1080)


def _sprint(a):
    # Each foot owns three frames of the lane before take-off.
    contact = dict(foot_l=(0,-.15,0), foot_r=(0,.25,.23), hand_l=(.5,.31,-.24),
                   hand_r=(-.39,-.54,.14), bend=13, nod=-9, coil=11, twist=-6,
                   up=-.035, squash=-.045, ears=12, heel_r=24, heel_l=0)
    flight = dict(foot_l=(0,.21,.13), foot_r=(0,-.26,.21), hand_l=(.41,-.47,.02),
                  hand_r=(-.58,.18,-.2), bend=9, nod=-6, coil=-7, twist=5,
                  up=.104, squash=.04, ears=-9, heel_r=0, heel_l=23)
    for i in range(18):
        t = i/4
        side = "r" if i%2 else "l"
        for f, pose in ((0,contact),(2,contact | dict(up=-.07, squash=-.08, foot_r=(0,.04,.25))),
                        (4,flight)):
            p = a.mirror(pose) if i%2 else pose
            p = p | dict(place=(-5.4+2.4*(t+f/24),0),turn=90,head=-17 if i<13 else -35,
                         face={"big_smile":.64,"blush":.72,"blink":1 if i==9 and f==2 else 0})
            a.key(t+f/24, p, "linear", late={"hands":.026,"head":.03})
        a.plant(side,t,t+3/24)
    a.key(4.5,dict(place=(5.4,0),turn=68,head=-37,bend=21,up=-.09,squash=-.12,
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
    lights = look.light(st,"candy",subject=bear,backdrop=False)
    lights["key"].location.x = 3
    sky = st.scene.world.node_tree.nodes["Background"].inputs
    sky["Color"].default_value = (.16,.62,1.,1.)
    sky["Strength"].default_value = .58
    look.road(st)
    look.city(st, length=44)
    clouds = look.clouds(st)
    clouds.location.z = 1.54
    # Close the far end of the avenue in the long-lens shot.
    skyline = look.city(st,length=16,seed=21)
    skyline.location.x, skyline.rotation_euler.z = -14, 1.5708
    c = lens.shot(st,bear,"wide",angle=36,side=14,lens=42,x=.38,aperture=2.2)
    c.crane(0,1.3,-3.1).push(0,1.3,1.61)
    c = lens.cut(st,1.25,bear,height=1.06,angle=-8,side=19,lens=43,x=.39,y=.59,aperture=2.4)
    c.handheld(1.25,2.25,1.3).whip(2.08,2.33,-42)
    c = lens.cut(st,2.25,bear,size="medium",side=61,lens=76,angle=6,aperture=2.8,y=.515)
    c.dolly_zoom(2.25,3.33,31).handheld(2.25,3.33)
    c = lens.cut(st,3.33,bear,lens=42,side=1,x=.4,angle=4,aperture=2)
    c.orbit(3.33,4.83,64).follow(.1).crane(3.33,4.83,.54)
    c = lens.cut(st,4.75,bear,lens=50,angle=-4,side=5,y=.43,height=2.19,aperture=2.8)
    c.shake(5.04,.6).crash(5.23,5.62,1.36).track(5.23,5.62,(0,0,.22))
