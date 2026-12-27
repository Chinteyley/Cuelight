"""Lighting and camera for the five set turnarounds."""
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "films/soon-r1/stage"))
import sets

FROM, TO, SAMPLES = 0, 1, 16


def key(st, obj, t, **values):
    for prop, value in values.items():
        setattr(obj, prop, value)
        obj.keyframe_insert(prop, frame=st.frame(t))


def camera(st, start, end, target, mm, sky, focus=None, aperture=1.8):
    data = bpy.data.cameras.new("Scout")
    st.scene.camera = cam = st.link(bpy.data.objects.new("Scout", data))
    data.lens = mm
    data.clip_start = .03
    if focus:
        data.dof.use_dof = True
        data.dof.focus_object = focus
        data.dof.aperture_fstop = aperture
    for t, pos in ((FROM,start),(TO,end)):
        key(st,cam,t, location=pos,rotation_euler=(Vector(target)-Vector(pos)).to_track_quat("-Z","Y").to_euler())
    st.scene.world.color = sets._rgb(sky)
    st.scene.view_settings.view_transform = "AgX"
    st.scene.view_settings.look = "AgX - Medium High Contrast"
    return cam

