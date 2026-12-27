"""Scarf, flag and cable in one wind. He looks round, hops and stops dead."""
import bpy
from mathutils import Vector
from stage import flesh, look

FROM, TO = 0, 3
SIZE = (1920, 1080)
WIND = (4.5, 1.2, .8)


def shot(st):
    look.light(st, "candy", backdrop=False)
    look.cyclorama(st, "7cc7ee")
    a = st.actor("hero", turn=-20)
    ground = (0, 0, 0)
    a.key(0, dict(turn=-28, head=-18, tilt=4))
    a.key(.55, dict(up=-.15, bend=16, hand_l=(.5, .2, -.2), hand_r=(-.5, .2, -.2), face={"blink": 1}))
    a.key(.8, dict(up=.4, turn=12, foot_l=(0, 0, .45), foot_r=(0, 0, .42), bend=-4,
                   hand_l=(.72, -.1, .3), hand_r=(-.72, -.1, .3), face={"blink": 0, "big_smile": 1}))
    a.key(1.1, dict(up=0, turn=25, foot_l=ground, foot_r=ground), "slam")
    a.key(1.2, dict(up=-.16, bend=18, nod=6, hand_l=(.55, -.2, -.25), hand_r=(-.55, -.2, -.25)))
    a.key(1.6, dict(up=0, bend=0, nod=-3, head=6, tilt=-5), "overshoot")
    a.hold(1.7, 3)
    flesh.alive(a, wind=WIND)
    flesh.scarf(a, wind=WIND)
    white = look.mat("candy", "fff4e4")
    for x, h in ((-2.1, 2.75), (1.55, 2.75)):
        bpy.ops.mesh.primitive_cylinder_add(radius=.03, depth=h, location=(x, .7, h / 2))
        bpy.context.object.data.materials.append(white)
    flesh.flag(st, (1.58, .7, 2.7), width=1.25, height=.8, wind=WIND, color=look.mat("satin", "ff5a4e"))
    flesh.rope(st, (-2.1, .7, 2.7), (1.55, .7, 2.7), sag=.28, wind=WIND)
    cam = st.link(bpy.data.objects.new("Wide", bpy.data.cameras.new("Wide")))
    cam.data.lens = 45
    cam.location = (.15, -7.2, 1.25)
    cam.rotation_euler = (Vector((.3, 0, 1.38)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    st.scene.camera = cam
