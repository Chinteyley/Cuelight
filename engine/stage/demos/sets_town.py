from sets_demo import FROM, TO, SAMPLES, sets, camera, key
from sets_van import driver


def shot(st):
    t = sets.town(st)
    v = sets.van(st)
    driver(st,v)
    k = sets._Kit(st)
    for time, x, turn in ((0,26.83,-1.18),(.54,24.48,-1.08),(.67,24.61,-1.07)):
        key(st,v.root,time,location=(x,-6.72,0),rotation_euler=(0,0,turn))
        for wheel in v.wheels:
            key(st,wheel,time,rotation_euler=((26.83-x)/.413,0,0))
    for time,angle in ((0,.19),(.53,-.53),(.71,.27),(.85,-.13),(1,0)):
        key(st,v.antenna,time,rotation_euler=(angle,0,0))
    for door,side in zip(v.rear,(-1,1)):
        key(st,door,.62,rotation_euler=(0,0,0))
        key(st,door,.92,rotation_euler=(0,0,-side*1.9))
    guest = st.actor("guest-1",place=(27.03,-7.68),turn=-45)
    guest.key(0,dict(head=-24,hand_r=(-.54,-.22,.14)))
    guest.key(.83,dict(hand_l=(.35,-.48,.07),hand_r=(-.32,-.45,.1),lean=-12))
    k.light("Shop spill",(25,-10.5,4),(25,-5,1.2),6,690,"ffe6bd")
    camera(st,(22.51,-16,1.89),t.camera,(25,-4,2.89),33,"ffac78")

