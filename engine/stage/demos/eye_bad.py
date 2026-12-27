"""One paw goes through the bib, the other never acts. Both feet skate, then the pose freezes."""
from stage import lens, look

FROM, TO = 0, 3


def shot(st):
    a = st.actor("hero")
    a.key(0, {"hand_r": (-.62, -.05, -.22)})
    a.key(.8, {"place": (.16, 0), "hand_r": (-.24, -.29, -.07)}, "linear")
    a.key(1.3, {"hand_r": (-.16, -.31, -.08)}, "linear")
    a.key(1.38, {"hand_r": (-.73, -.05, .25)}, "linear")
    lens.shot(st, (0, 0, 0), "wide", height=2)
    look.light(st, "candy")
