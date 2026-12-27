"""Identical keys. On the right only, a second pass for weight and overlap."""
from math import radians
import bpy
from stage import flesh, look

FROM, TO = 0, 4
SIZE = (1680, 1000)


def leap(a, x):
    def key(f, dx, up, left, right, style="ease", **pose):
        a.key(f/24, dict(place=(x+dx, 0), up=up, foot_l=left, foot_r=right, **pose), style)

    ground = (0, 0, 0)
    key(0, -.43, 0, ground, ground, turn=25, head=-28, tilt=-7, face={"look_x": .7})
    key(8, -.43, -.07, ground, ground, bend=9, nod=-18, head=9, tilt=3,
        hand_r=(-.48, -.35, -.18), hand_l=(.58, .12, -.2))
    for i in range(3):
        stride = dict(foot_l=(0, -.14, 0), foot_r=(0, .14, .105),
                      hand_r=(-.42, -.48, -.04), hand_l=(.54, .24, -.18), coil=9)
        p = a.mirror(stride) if i % 2 else stride
        a.key((13+i*5)/24, dict(place=(x-.34+i*.12, -.14*i), up=-.035, bend=15, nod=-14,
                                  turn=42, head=-13, **p), "linear", arc={"up": .065, "foot_l": (0,0,.06),
                                                                         "foot_r": (0,0,.06)})
    key(29, -.05, -.17, ground, ground, "slam", bend=26, coil=-9, nod=-7,
        hand_r=(-.56,.29,-.14), hand_l=(.52,.32,-.21), face={"blink": 1})
    key(32, 0, .12, (0,0,.14), (0,.05,.13), "slam", bend=3, nod=-22, turn=27, coil=0,
        hand_l=(.7,-.18,.14), hand_r=(-.68,-.23,.08), face={"blink": 0, "wide": 1, "small_o": .85})
    key(39, .18, .7, (.08,-.16,.77), (-.05,.15,.84), "linear", bend=-5, lean=-7, turn=3,
        tilt=8, nod=-5, hand_l=(.73,-.12,.45), hand_r=(-.77,-.17,.32), face={"big_smile": 1, "small_o": 0})
    key(42, .25, .74, (.1,-.12,.84), (-.06,.16,.88), turn=-8, tilt=3)
    key(51, .37, 0, ground, ground, "slam", bend=3, nod=7, lean=0,
        hand_l=(.73,-.1,.05), hand_r=(-.7,-.23,-.04), face={"wide": 0, "big_smile": 0})
    key(53, .37, -.16, ground, ground, bend=20, nod=11, tilt=-6, face={"blink": 1},
        hand_l=(.52,-.3,-.35), hand_r=(-.49,-.35,-.3))
    key(61, .37, 0, ground, ground, "overshoot", bend=0, nod=-8, tilt=5, head=19,
        hand_l=(.62,-.15,-.16), hand_r=(-.58,-.24,-.15), face={"blink": 0, "look_x": 0})
    key(73, .37, -.025, ground, ground, head=-26, tilt=-8, nod=4, coil=-8, face={"look_x": -.65})
    key(81, .37, 0, ground, ground, "snap", head=10, tilt=6, nod=-5, coil=3,
        hand_l=(.52,-.43,.03), hand_r=(-.68,-.25,.08), face={"happy": 1, "big_smile": 1})
    a.hold(3.5, 4)


def shot(st):
    look.light(st, "window", backdrop=False)
    st.scene.view_settings.exposure = -.55
    look.cyclorama(st, "98c2d1")
    cam = st.link(bpy.data.objects.new("Pair", bpy.data.cameras.new("Pair")))
    cam.data.type, cam.data.ortho_scale = "ORTHO", 5.94
    cam.location, cam.rotation_euler.x = (0,-10,2.67), radians(82)
    st.scene.camera = cam
    for x, label in [(-1.37, "KEYS"), (1.37, "KEYS   +   ALIVE")]:
        a = st.actor("hero")
        leap(a, x)
        if x > 0:
            flesh.alive(a)
        font = bpy.data.curves.new(label, "FONT")
        font.body, font.size, font.align_x, font.space_character = label, .13, "CENTER", 1.25
        font.materials.append(look.mat("clay", "193952"))
        title = st.link(bpy.data.objects.new(label, font), cam)
        title.location = (x, -1.61, -3)
