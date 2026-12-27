"""Sixteen beats at 120. Disco together, a stamping match, then once round and freeze."""
from stage import lens, look, moves

FROM, TO = 0, 8
SIZE = 1920, 1080


def shot(st):
    hero = st.actor("hero", place=(0, -.4))
    pals = [st.actor("guest-1", place=(-1.8, .35), turn=10), st.actor("guest-3", place=(1.8, .35), turn=-10)]
    t = moves.dance(hero, "disco", 0)
    t = moves.dance(hero, "stomp", t, beats=4)
    moves.dance(hero, "scoop", t, beats=4, skip=4, size=1.05)
    for i, pal in enumerate(pals):
        side = dict(seed=5+i, size=.88, mirror=i == 1)
        t = moves.dance(pal, "disco", 0, **side)
        # They are down while he is up.
        t = moves.dance(pal, "stomp", t, beats=4, skip=1, **side)
        # They mirror each other until the end, where all three lean the same way.
        moves.dance(pal, "scoop", t, beats=4, skip=4, seed=5+i, size=.88)
    lamps = look.light(st, "candy", hero)
    # The dancers need the floor that the sweets stand on.
    lamps["set"].location.y += 1.5
    for sweet in lamps["front"]:
        sweet.hide_render = True
    wide = dict(size="full", height=2.49, angle=2, lens=48, aperture=None)
    lens.shot(st, (0,-.2,0), **wide).push(0, 3.4, 1.035)
    lens.cut(st, "b8", (0,-.3,0), size="full", height=2.48, angle=1, side=-4, lens=40, aperture=None).orbit("b8", "b12", 8)
    lens.cut(st, "b12", (-.28,-.2,0), **wide).push("b14.6", "b15.7", 1.01)
