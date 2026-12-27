"""It pulls up, dips on its springs, the heart overshoots and the side door runs back."""
from sets_demo import FROM, TO, SAMPLES, sets, camera, key
from stage import look


def driver(st, v, head=30):
    a = st.actor("hero")
    a.rig.parent = v.seat
    a.key(0, dict(up=-.1, hand_l=(.25,-.5,-.13), hand_r=(-.25,-.5,-.13), nod=4, head=8,
                  foot_l=(.03,-.4,.12), foot_r=(-.03,-.4,.12), face=dict(big_smile=.84)))
    a.key(.8, dict(head=head, tilt=9, lean=6, face=dict(wide=.4,big_smile=1)))
    return a


def shot(st):
    v = sets.van(st)
    a = driver(st,v,4)
    k = sets._Kit(st)
    k.disc("Turntable",(0,0,-.2),40,.4,"ff9d5e")
    k.disc("Lot",(0,0,-.03),3.5,.08,"ffd08a",edge=.03)
    sets.sky(st,"ff9a5c","ffc266","ffd074","ffb865","ff9160",light=.85,cast="d9bce0",bright=1.3)
    for t, y, rise, tilt in ((0,1.5,0,0),(.36,0,-.077,.46),(.5,-.08,.038,-.26),
                             (.65,0,-.021,.12),(.85,0,0,0)):
        key(st,v.root,t,location=(0,y,0))
        key(st,v.body,t,location=(0,0,.78+rise),rotation_euler=(rise*.64,0,0))
        for wheel in v.wheels:
            key(st,wheel,t,rotation_euler=((1.5-y)/.413,0,0))
        for knuckle in v.steer:
            key(st,knuckle,t,rotation_euler=(0,0,.32-tilt*.4))
        key(st,v.antenna,t,rotation_euler=(tilt,0,0))
    for t,x,y in ((.4,1.115,.91),(.49,1.24,1.0),(.81,1.24,2.4)):
        key(st,v.slide,t,location=(x,y,.94))
    k.light("Sun",(-5,-3,6),(0,0,1.2),2,2100,"ffd3a0")
    k.light("Softbox",(6,-5,3.5),(0,-.5,1.4),4,620,"ffe3d6")
    k.light("Edge",(3,6,4),(0,0,1.4),2,900,"ff8fb0")
    k.light("Cabin",(.2,-3.4,2.7),(0,-.7,1.9),.8,55,"fff0dc")
    look._grade(st.scene,"Sunset",1.16,.12)
    pos, target, lens = v.cams["three_quarter"]
    camera(st,(3.2,-8.0,1.5),pos,target,lens,None,a.rig,8)
