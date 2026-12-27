"""Shared confectionery studio and camera marks for the three effects shorts."""
import bpy
from mathutils import Vector
from stage import fx


def studio(st, floor, power=1):
    st.scene.world.color = (.5, .56, .72)
    st.scene.view_settings.view_transform = "Khronos PBR Neutral"
    f = fx._FX(st, st.start)
    f.part("box", floor, pos=(0,0,-.2), scale=(80,80,.2))
    for xyz, watts, width, rgb in [
        ((-4,-5,7), 890, 4, (1,.87,.77)), ((3,3,5), 1050, 3, (1,.9,.75)),
        ((4,-3,4), 390, 4, (.67,.83,1)),
    ]:
        light = bpy.data.lights.new("Silk", 'AREA')
        light.energy, light.shape, light.size, light.color = watts*power**2, 'DISK', width*power, rgb
        obj = st.link(bpy.data.objects.new("Silk", light))
        obj.location = Vector(xyz)*power
        obj.rotation_euler = (-obj.location).to_track_quat('-Z','Y').to_euler()
    cam = st.link(bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera")))
    st.scene.camera = cam
    return f


def move(st, t, xyz, target, lens=48, roll=0):
    cam = st.scene.camera
    rot = (Vector(target)-Vector(xyz)).to_track_quat('-Z','Y').to_euler()
    rot.rotate_axis('Z', roll)
    fx._key(cam, st.frame(t), location=xyz, rotation_euler=rot)
    fx._key(cam.data, st.frame(t), lens=lens)


def sky(f, depth, scale=1):
    horizon = f.make("Sky",pos=(0,depth,0),scale=scale)
    f.part("box","3459bc",pos=(0,1,4),scale=(22,.25,12),glow=.33,parent=horizon)
    for i in range(-6,7):
        x = i*2.72
        f.part("ball","608ff9",pos=(x,0,-.31),scale=(2.6,.72,f.rng.uniform(1,2.1)),parent=horizon)
        bank = f.make("Cloud",pos=(x+.6,-.35,f.rng.uniform(2.28,4.54)),
                      scale=f.rng.uniform(.65,1.23),parent=horizon)
        for dx,z,r in ((-.47,0,.28),(-.13,.14,.42),(.27,.07,.32),(.57,-.03,.2)):
            f.part("ball","d9f5ff",pos=(dx,0,z),scale=(1.18*r,r,r),rough=.68,parent=bank)
        f.part("star","ffd44d",pos=(x-1,-.36,f.rng.uniform(1.76,3.35)),scale=.14,
               parent=horizon,glow=.6).rotation_euler=(1.55,i,.09*i)
