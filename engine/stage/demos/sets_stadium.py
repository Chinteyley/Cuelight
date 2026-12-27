from math import sin, pi
from sets_demo import FROM, TO, SAMPLES, sets, camera, key
from stage import look


def shot(st):
    s = sets.stadium(st)
    k = sets._Kit(st)
    k.box("B stage",(0,-15,.806),(5.811,4.72,1.72),"211935",.19)
    k.box("Strip",(0,-17.364,1.46),(5.48,.076,.061),("ff48df",4))
    hero = st.actor("hero")
    hero.rig.parent = k.obj("On the catwalk",(0,-16.74,1.666))
    hero.key(0, dict(hand_l=(.62,-.14,.17), hand_r=(-.56,-.11,.17), tilt=8, face=dict(big_smile=1)))
    hero.key(.65, dict(hand_l=(.46,-.11,.45), hand_r=(-.64,-.14,.12), tilt=-9,
                       lean=-11, nod=-12, face=dict(happy=.74)))
    for i,head in enumerate(s.fixtures):
        for t in (0,.5,1):
            key(st,head,t,rotation_euler=(-1.09,.57*sin(i+pi*t),0))
    k.light("Follow spot",(-2,-19,4.89),(0,-16.74,2.48),2,431,"ffe8ee")
    k.light("Edge",(1,-15,3.82),(0,-16.74,2.48),2,450,"46faff")
    look._grade(st.scene,"Concert",1.14,.27)
    camera(st,(-.331,-19.7,1.916),(.573,-23.17,2.267),(0,-16.74,3.24),26,"221347")

