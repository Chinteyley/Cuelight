"""Twelve performances. Three at a time, four bars."""
from math import pi

import bpy
from stage import lens, look, moves

FROM, TO = 0, 8
SIZE = 1800, 865


def _label(st, title, x, beat):
    data = bpy.data.curves.new(title, "FONT")
    data.body = title.upper().replace("_", " ")
    data.align_x, data.align_y = "CENTER", "CENTER"
    data.size = .165
    data.materials.append(look.mat("emissive", "fff4dc", strength=1))
    label = st.link(bpy.data.objects.new(title, data))
    label.location, label.rotation_euler.x = (x, 0, 2.58), pi/2
    for f, size in ((0,0),(1,1),(48,1),(49,0)):
        label.scale = (size,)*3
        label.keyframe_insert("scale", frame=48*beat+f)


def shot(st):
    for i, (role, x) in enumerate((("guest-1", -2.15), ("hero", 0), ("guest-3", 2.15))):
        a = st.actor(role, place=(x,0), turn=-x*4)
        for bar, choices in enumerate((("double_take","startled_jump","facepalm"),
                                       ("strut","skip","sneak"),
                                       ("wave","laugh","throw"),
                                       ("CMU_13_17","Dance_Loop","OverhandThrow"))):
            t, name = bar*2, choices[i]
            _label(st, ("Boxing" if i == 0 else "Dance" if i == 1 else "Pitch") if bar == 3 else name, x, bar)
            if bar == 1:
                length = (.88,1.08,.72)[i]
                end = moves.gait(a, name, t, [(x-.19, length*.65), (x+.19, -.13)], tempo=152, seed=i)
            elif bar == 3:
                end = moves.perform(a, name, t, speed=(1,.61,.82)[i], duration=1.64,
                                    offset=3 if i == 0 else 0, seed=i, twos=i == 0)
            else:
                end = moves.act(a, name, t, speed=.94, seed=i)
            if end < t+1.7:
                a.hold(end,t+1.7)
            if bar < 3:
                a.key(t+1.96, {"place": (x,0), "turn": -x*4})
    look.light(st, "black")
    lens.shot(st, (0,0,-.02), height=2.48, lens=85, angle=2, aperture=None)
