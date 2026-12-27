"""The end of the line, and he has seen how long it is."""
from sets_demo import FROM, TO, SAMPLES, sets, camera
from stage import look


def shot(st):
    s = sets.shop(st)
    hero = st.actor("hero",s.queue[3],160)
    hero.key(0,dict(side=.08,roll=-5,head=-20,tilt=-12,hand_l=(.5,-.12,-.24),hand_r=(-.5,-.12,-.24)))
    hero.key(.5,dict(turn=42,side=0,roll=0,head=-6,tilt=7,nod=3,bend=6,hand_l=(.46,-.16,-.3),hand_r=(-.46,-.16,-.3),
                     face={"half":.62,"flat":1}),"snap")
    for i in range(3):
        a = st.actor(f"guest-{i+1}",s.queue[i],177-i*8)
        a.key(0,dict(head=(12,-24,6)[i],tilt=(0,10,-8)[i],hand_l=(.52,-.1,-.27),hand_r=(-.52,-.1,-.27)))
    sets._Kit(st).light("Face",(2.6,-7.6,2.5),(0,-3.9,1.4),1.8,150,"ffe6cf")
    look._grade(st.scene,"Shop",1.18,.08)
    pos, target, lens = s.cams["behind"]
    camera(st,(3.05,-9.35,1.85),pos,target,lens,None)
