from sets_demo import FROM, TO, SAMPLES, sets, camera


def shot(st):
    s = sets.shop(st)
    k = sets._Kit(st)
    k.light("Bay window",(3,-4.5,4.1),(0,-2,1.1),4,644,"fff4e5")
    k.light("Dairy",(-2,.3,3.6),(0,-2,1),3,392,"ebddff")
    k.light("Marquee",(-1,-2,4.5),(0,2.2,2.6),2.5,238,"fff0cb")
    hero = st.actor("hero",s.queue[2],148)
    hero.key(0,dict(head=32,tilt=8,hand_l=(.46,-.18,-.2)))
    hero.key(.78,dict(head=92,lean=24,coil=42,tilt=14,face=dict(wide=.83,small_o=.5)))
    for i in range(2):
        a = st.actor(f"guest-{i+1}",s.queue[i],177-i*8)
        a.key(0,dict(head=15-i*32,tilt=i*12))
    camera(st,s.behind,(1.47,-8.31,1.33),(0,-.5,1.58),55,"cfc4fb")

