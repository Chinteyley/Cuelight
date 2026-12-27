from sets_demo import FROM, TO, SAMPLES, sets, camera, key


def driver(st, v):
    a = st.actor("hero")
    a.rig.parent = v.seat
    a.key(0, dict(hand_l=(.34,-.51,-.15), hand_r=(-.34,-.51,-.15), nod=6, head=12,
                  foot_l=(0,-.19,.05), foot_r=(0,-.21,.06), face=dict(big_smile=.84)))
    a.key(.87, dict(head=34, tilt=8, face=dict(wide=.6,big_smile=1)))
    return a


def shot(st):
    v = sets.van(st)
    driver(st,v)
    k = sets._Kit(st)
    k.box("Apricot",(0,0,-.1),(80,80,.2),"f38d56")
    for t, y, rise, tilt in ((0,1.5,0,0),(.36,0,-.077,.46),(.5,-.08,.038,-.26),
                             (.65,0,-.021,.12),(.85,0,0,0)):
        key(st,v.root,t,location=(0,y,0))
        key(st,v.body,t,location=(0,0,.83+rise),rotation_euler=(rise*.64,0,0))
        for wheel in v.wheels:
            key(st,wheel,t,rotation_euler=((1.5-y)/.413,0,0))
        for knuckle in v.steer:
            key(st,knuckle,t,rotation_euler=(0,0,-tilt*.57))
        key(st,v.antenna,t,rotation_euler=(tilt,0,0))
    for t,x,y in ((.4,1.089,.936),(.49,1.23,1.02),(.81,1.23,2.45)):
        key(st,v.slide,t,location=(x,y,.786))
    k.light("Sun",(-3,1,5),(0,0,1.5),3,1400,"ffb865")
    k.light("Softbox",(3,-5,4),(0,-1,1.5),4,940,"fff1eb")
    k.light("Cabin",(-1,-3,1.8),(0,-.7,1.7),1.3,64,"fff5d9")
    camera(st,(3.78,-8.12,2.42),(7.31,-4.6,2.76),(0,0,1.43),47,"ffdee3",v.body,4)

