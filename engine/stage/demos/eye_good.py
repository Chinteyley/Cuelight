"""A greeting. Dip onto one hip, throw the arm wide, wave from the elbow, answer with the other arm, breathe."""
from stage import lens, look

FROM, TO = 0, 2.75


def shot(st):
    a = st.actor("hero", turn=-6)
    a.key(0, {"side": .02, "roll": -1, "coil": -4, "tilt": 2, "hand_l": (.6, -.16, -.22), "hand_r": (-.62, -.09, -.2)})
    a.key(.38, {"side": -.05, "up": -.07, "squash": -.08, "roll": 4, "bend": 13, "lean": -7, "coil": -14, "nod": 7,
                "hand_l": (.58, -.38, -.2), "hand_r": (-.64, .02, -.2), "ears": 18, "face": {"blink": 1}})
    out = {"side": .06, "up": 0, "squash": .05, "roll": -5, "bend": -6, "lean": 8, "coil": 11, "nod": -6, "tilt": -8,
           "hand_l": (.9, -.2, .3), "hand_r": (-.7, -.2, .02), "ears": -10, "face": {"blink": 0, "big_smile": 1}}
    a.key(.66, out, "snap")
    a.key(.86, {"hand_l": (.99, -.2, .12), "tilt": -5, "coil": 9})
    a.key(1.08, {"hand_l": (.9, -.2, .33), "tilt": -9, "coil": 12, "hand_r": (-.72, -.24, .06)})
    a.key(1.3, {"hand_l": (.99, -.2, .14), "tilt": -6, "coil": 10})
    a.key(1.72, {"side": .03, "roll": -2, "bend": 3, "lean": 2, "coil": 3, "nod": 2, "tilt": 4,
                 "hand_l": (.62, -.24, -.17), "hand_r": (-.63, -.13, -.2), "ears": 4, "face": {"happy": 1}})
    a.hold(1.72, TO)
    lens.shot(st, a, "full", side=-7, angle=3, x=.46)
    look.light(st, "candy", subject=a)
