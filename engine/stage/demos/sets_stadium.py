"""The drop: a very small bear in front of very large letters."""
from math import sin, pi
from sets_demo import FROM, TO, SAMPLES, sets, camera, key
from stage import fx, look


def shot(st):
    s = sets.stadium(st)
    k = sets._Kit(st)
    hero = st.actor("hero",place=s.performer[:2])
    hero.rig.parent = k.obj("On the B stage",(0,0,s.performer[2]))
    hero.key(0, dict(hand_l=(.5,-.12,-.2), hand_r=(-.5,-.12,-.2), nod=10, tilt=8, face=dict(big_smile=1)))
    hero.key(.45, dict(hand_l=(.55,-.11,.62), hand_r=(-.66,-.14,.4), tilt=-9, up=.02, roll=5,
                       lean=-9, bend=-10, nod=-14, face=dict(happy=1)),"overshoot")
    for i,head in enumerate(s.fixtures):
        rest = head.rotation_euler.copy()
        for t in (0,.5,1):
            key(st,head,t,rotation_euler=(rest.x+.1*sin(2*i+pi*t),rest.y+.22*sin(i+pi*t),0))
    fans = fx.crowd(st,0,amount=112,columns=16,duration=2,place=(0,-14.6,0))
    fans.rotation_euler.z = pi
    k.light("Edge",(-1.8,-5.2,4.6),(0,-7.4,3),1.4,260,"46faff")
    look._grade(st.scene,"Concert",1.14,.22)
    pos, target, lens = s.cams["drop"]
    camera(st,(.6,-18.5,2.3),pos,target,lens,None)
