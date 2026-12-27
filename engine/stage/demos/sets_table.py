"""Longing: he waits behind the board, the burger lands, his number comes up."""
from math import pi
from sets_demo import FROM, TO, SAMPLES, sets, camera, key
from stage import look


def shot(st):
    s = sets.table(st, burger=-3.1, seconds=4)
    s.board.location = (.5,-.05,.95)
    s.lamp.location.x = .12
    k = sets._Kit(st)
    a = st.actor("hero", place=(-.52,1.05))
    a.rig.parent = k.obj("Stool", (0,0,s.stool))
    a.key(0, dict(lean=-9, tilt=5, bend=8, nod=2, head=10, face=dict(wide=.8,small_o=.6,big_smile=0),
                  hand_l=("world",-.12,.5,.68), hand_r=("world",-.66,.46,.68)))
    a.key(.5, dict(lean=-13, tilt=11, bend=15, nod=-2, head=14, face=dict(wide=.35,small_o=0,big_smile=1)))
    for t, angle in ((.18,0),(.44,pi+.14),(.56,pi)):
        key(st,s.flip,t,rotation_euler=(angle,0,0))
    lamps = look.light(st,"golden",a,backdrop=False)
    lamps["key"].data.energy *= .1
    lamps["rim"].data.energy *= .45
    k.light("Bounce",(1.2,-2.6,2.2),(.5,0,1.2),1.6,60,"ffd9b0")
    camera(st,(.3,-3.75,1.4),(0,-3.4,1.36),(.02,.4,1.56),42,None,a.rig,2.8)
