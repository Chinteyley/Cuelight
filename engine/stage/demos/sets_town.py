"""Arrival: it slides in sideways under SEND IT., the rear doors fly open."""
from sets_demo import FROM, TO, SAMPLES, sets, camera, key
from sets_van import driver
from stage import look


def shot(st):
    t = sets.town(st)
    v = sets.van(st)
    driver(st,v,68)
    k = sets._Kit(st)
    for time, x, turn in ((0,26.9,-1.48),(.54,23.7,-1.2),(.67,23.85,-1.24)):
        key(st,v.root,time,location=(x,-6.6,0),rotation_euler=(0,0,turn))
        for wheel in v.wheels:
            key(st,wheel,time,rotation_euler=((26.9-x)/.413,0,0))
    for time,angle in ((0,.19),(.53,-.53),(.71,.27),(.85,-.13),(1,0)):
        key(st,v.antenna,time,rotation_euler=(angle,0,0))
    for door,side in zip(v.rear,(-1,1)):
        key(st,door,.62,rotation_euler=(0,0,0))
        key(st,door,.92,rotation_euler=(0,0,-side*1.9))
    guest = st.actor("guest-1",place=t.receiver,turn=-52)
    guest.key(0,dict(head=-24,hand_l=(.5,-.12,-.24),hand_r=(-.54,-.22,.14)))
    guest.key(.83,dict(hand_l=(.35,-.48,.07),hand_r=(-.32,-.45,.1),lean=-12,face=dict(big_smile=1)))
    k.light("Shop spill",(25,-9.5,4.4),(25,-4,1.2),5,420,"ffe6bd")
    look._grade(st.scene,"Sunset",1.05,.12)
    pos, target, lens = t.cams["arrival"]
    camera(st,(20.6,-21.4,3.6),pos,target,lens,None)
