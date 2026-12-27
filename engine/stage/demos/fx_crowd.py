"""Stadium wave."""
from stage import fx
from fx_set import studio, move, sky

FROM, TO = 0, 5
SIZE, SAMPLES = (1080, 1080), 12


def shot(st):
    f = studio(st, "414388", 3.8)
    st.scene.render.motion_blur_shutter = .16
    sky(f,12,2.15)
    hero = st.actor("hero")
    hero.key(0, {"face":{"big_smile":1,"happy":.52},"hand_l":(.67,-.24,.16),"hand_r":(-.62,-.23,.1)})
    for i in range(1,11):
        sign = (-1)**i
        hero.key(i*.5, {"tilt":sign*10,"coil":sign*9,"foot_l":(0,-.13*sign,.05),
                        "hand_l":(.61,-.28,.21+sign*.16),"hand_r":(-.63,-.23,.22-sign*.16)})
    fx.crowd(st, 0, amount=288, columns=16, carry=hero, surf=((-1,-6.5),(1,0),(-.7,6.2)))
    for i in range(6):
        fx.confetti(st, -.68+.76*i, place=(0,3*i-8,1.48), size=1.55, duration=2.7, amount=28, seed=i)
    move(st, 0, (-3.8,-10.5,3.95), (-1,-7,2.12), 38, -.09)
    move(st, 1.45, (1,-8,6.2), (0,-3,2.25), 30, .12)
    move(st, 2.8, (3,-3.3,10.2), (0,1,2.1), 25, .2)
    move(st, 4.1, (-1,.7,6.9), (0,4,2.45), 37, -.12)
    move(st, 5, (-1.15,4.65,6.74), (-.65,6.14,2.85), 47, -.04)
