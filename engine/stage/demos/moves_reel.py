"""Twelve performances, three at a time, three seconds each. The captured one hands over to a keyed one."""
from math import cos, pi, sin

import bpy
from stage import lens, look, moves

FROM, TO = 0, 12
SIZE = 1920, 1000
PAGE = 3
CAST = ("guest-1", -2.05), ("hero", 0), ("guest-3", 2.05)
PAGES = (("double_take", "startled_jump", "facepalm"),
         ("sneak", "strut", "panic_run"),
         ("laugh", "cheer", "peek"),
         ("OverhandThrow", "lift", "shrug"))


def _label(st, title, x, page):
    data = bpy.data.curves.new(title, "FONT")
    data.body, data.size = title.replace("_", " "), .19
    data.align_x = "CENTER"
    data.materials.append(look.mat("clay", "271747"))
    label = st.link(bpy.data.objects.new(title, data))
    label.location, label.rotation_euler.x = (x, -1.22, .01), 1.4
    for f, hidden in ((0, True), (page*PAGE*24+1, False), ((page+1)*PAGE*24+1, True)):
        label.hide_render = hidden
        label.keyframe_insert("hide_render", frame=f)


def shot(st):
    for i, (role, x) in enumerate(CAST):
        a = st.actor(role, place=(x, 0), turn=-x*5)
        for page, names in enumerate(PAGES):
            t, name = page*PAGE, names[i]
            _label(st, "captured throw" if name in moves.clips() else name, x, page)
            if name in moves.GAITS:
                path = [(x-.39, .59), (x-.19, .25), (x, -.2)]
                if name == "panic_run":
                    path = [(x+.03-.45*cos(k*pi/8), .1-.45*sin(k*pi/8)) for k in range(17)]
                t = moves.cut(a, t, path[0], 40)
                t = moves.gait(a, name, t, path, seed=i, tempo=105 if name == "sneak" else None)
            else:
                # He peeks towards the others, from further out.
                peek = name == "peek"
                t = moves.cut(a, t, (x+.25*peek, 0), -x*5) if page else t
                play = moves.act if name in moves.ACTS else moves.perform
                t = play(a, name, t+.1, seed=i, mirror=peek)
                if name in moves.clips():
                    t = moves.act(a, "proud_chest", t-.5, seed=i)
            if t < (page+1)*PAGE:
                moves.wait(a, t, (page+1)*PAGE-1/24, seed=i)
    look.light(st, "candy", backdrop=False)
    look.cyclorama(st, "9fdcf2")
    lens.shot(st, (0,0,0), height=2.76, lens=60, angle=4, y=.47, aperture=None)
