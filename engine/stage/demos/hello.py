"""The smallest shot: proves the stage runs."""
import bpy
FROM, TO = 0, 1

def shot(st):
    bpy.ops.mesh.primitive_uv_sphere_add(); ball = bpy.context.object
    for f, z in ((0, 0), (0.5, 1.5), (1, 0)):
        ball.location.z = z; ball.keyframe_insert("location", frame=st.frame(f))
    cam = st.link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    cam.location = (0, -10, 1); cam.rotation_euler = (1.5708, 0, 0); st.scene.camera = cam
    st.link(bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))).rotation_euler = (0.8, 0, 0.5)
