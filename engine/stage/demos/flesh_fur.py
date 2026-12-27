"""Matched light and poses. Smooth on the left, short hair curves on the right."""
from math import radians
import bpy
from stage import flesh, look

FROM, TO = 0, 1
SIZE = (1920, 900)


def shot(st):
    look.light(st, "window", backdrop=False)
    st.scene.view_settings.exposure = -.55
    look.cyclorama(st, "516481")
    cam = st.link(bpy.data.objects.new("Details", bpy.data.cameras.new("Details")))
    cam.data.type, cam.data.ortho_scale = "ORTHO", 3.14
    cam.location, cam.rotation_euler.x = (0,-6,1.34), radians(90)
    st.scene.camera = cam
    for side in (-1, 1):
        a = st.actor("hero", place=(side * .78, 0))
        a.key(0, dict(head=9, tilt=-6, nod=-4, face={"big_smile": .54, "blush": 1.2}))
        if side == 1:
            flesh.fur(a)
