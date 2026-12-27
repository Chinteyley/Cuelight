"""Sixteen beats at 120 BPM. Point, scoop, stomp, turn and freeze."""
from stage import lens, look, moves

FROM, TO = 0, 8
SIZE = 1728, 810


def shot(st):
    for i, (role, x) in enumerate((("hero", 0), ("guest-1", -2.09), ("guest-3", 2.09))):
        a = st.actor(role, place=(x, .52 if i else 0), turn=-x*5)
        for bar, name in enumerate(("disco", "scoop", "stomp", "disco")):
            moves.dance(a, name, f"b{4*bar}", seed=7*bar+i, size=.9 if i else 1,
                        mirror=(i == 2) ^ (bar == 3), spin=bar == 3)
    lamps = look.light(st, "neon")
    lamps["key"].data.energy = 120
    lamps["fill"].data.color = (1, .76, .61)
    lamps["fill"].data.energy = 245
    lamps["rim"].data.color = (1, .45, .12)
    wide = dict(height=2.36, angle=4, lens=54, aperture=None)
    lens.shot(st, (0,0,-.11), side=-4, **wide).orbit(0, 2, 8)
    lens.cut(st, 2, (0,0,-.03), height=2.31, side=7, angle=9, aperture=None).orbit(2, 4, -14)
    lens.cut(st, 4, (0,0,-.06), side=-4, **wide).orbit(4, 8, 8)
