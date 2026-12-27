"""A greeting. Settle onto one hip, dip, open the arms, answer and breathe."""
from stage import lens, look, moves

FROM, TO = 0, 2.25


def shot(st):
    a = st.actor("hero", turn=-6)
    end = moves.act(a, "wave", .2)
    a.hold(end, TO)
    lens.shot(st, a, "full", side=-7, angle=3)
    look.light(st, "candy", subject=a)
