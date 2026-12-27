"""The reverse from the counter, plus camera and key helpers for the five set demos."""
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
    if sky:
        sets.sky(st, sky)
    st.scene.view_settings.view_transform = "AgX"
    st.scene.view_settings.look = "AgX - Medium High Contrast"
    return cam


def shot(st):
    shop = sets.shop(st)
    hero = st.actor("hero", shop.queue[-1], turn=180)
    hero.key(0, dict(hand_l=(.72,-.1,.34), hand_r=(-.72,-.1,.34), nod=-14,
                     foot_l=(.05,-.3,.24), tilt=5, face=dict(blink=1, big_smile=1)))
    hero.key(.65, dict(tilt=-7, nod=0, face={"blink.L":0, "big_smile":.12}), "snap")
    for i, x in enumerate((-1.05,1.15,-1.5,1.6)):
        guest = st.actor(f"guest-{i+1}", (x,shop.queue[i][1]-.22*(i+1)), turn=20 if x < 0 else -20)
        guest.key(0,dict(hand_l=(.5,-.12,-.25), hand_r=(-.5,-.12,-.25)))
    pos, target, lens = shop.cams["counter"]
    camera(st,pos,(.29,1.35,1.82),target,lens,None)

