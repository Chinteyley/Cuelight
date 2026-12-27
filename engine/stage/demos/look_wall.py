"""Every lighting plan on the same bear in the same pose, half a second each.

sheet 12 is the wall. look_turntable turns him once through all of them."""
from stage import lens, look

FROM, TO = 0, 6

POSE = dict(tilt=-7, head=-6, roll=3, side=.03, bend=-3, lean=3, coil=6, ears=5,
            hand_l=(.66,-.27,.33), hand_r=(-.55,-.16,-.27), foot_r=(-.03,-.04,0),
            face={"big_smile":.75, "blush":.7})


def one(st, name, during=None, a=None):
    """One plan on its own, for a still."""
    if a is None:
        a = st.actor("hero", turn=8)
        a.key(0, POSE)
        lens.shot(st, a, "poster", angle=4, lens=58, aperture=2.8)
    return look.light(st, name, a, during=during)


def shot(st, turn=False):
    look.quality(st, "final")
    a = st.actor("hero", turn=8)
    a.key(0, POSE)
    if turn:
        a.key(TO, {"turn":368}, arrive="linear")
    lens.shot(st, a, "poster", angle=4, lens=58, aperture=2.8)
    step = (TO-FROM)/len(look.PLANS)
    for i, name in enumerate(look.PLANS):
        one(st, name, (i*step, (i+1)*step), a)
