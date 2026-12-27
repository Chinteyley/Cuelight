from math import pi
from sets_demo import FROM, TO, SAMPLES, sets, camera, key


def shot(st):
    s = sets.table(st)
    k = sets._Kit(st)
    a = st.actor("hero", place=(-.49,1.22))
    a.rig.parent = k.obj("High stool", (0,0,.41))
    a.key(0, dict(lean=-16, tilt=6, nod=5, face=dict(wide=.95,small_o=.8), hand_r=(-.46,-.38,.16)))
    a.key(.86, dict(lean=-25, head=12, tilt=16, face=dict(big_smile=.75,small_o=0)))
    for t, angle in ((.18,0),(.48,pi+.14),(.6,pi)):
        key(st,s.flip,t,rotation_euler=(angle,0,0))
    k.light("Firelight",(-1,2.5,2.95),(0,.8,1.4),1.5,182,"ff8028")
    k.light("Bounce",(1.8,-1.4,1.8),(0,0,1.4),1.5,46,"ffbf8c")
    camera(st,(.76,-4.4,1.94),(.12,-3.9,1.68),(0,.3,1.46),47,"502333",s.layers[5],2.2)

