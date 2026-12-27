"""Last light over the rooftops."""
from random import Random
import bpy
from mathutils import Vector
from stage import flesh, look

FROM, TO = 0, 5
SIZE = (1920, 1080)


def skyline(st):
    rng = Random(17)
    sky = look.mat("emissive", "ffffff", strength=1.6)
    nodes, link = sky.node_tree.nodes, sky.node_tree.links.new
    xyz = nodes.new("ShaderNodeSeparateXYZ")
    ramp = nodes.new("ShaderNodeValToRGB")
    link(nodes.new("ShaderNodeTexCoord").outputs["Generated"], xyz.inputs[0])
    link(xyz.outputs["Z"], ramp.inputs[0])
    link(ramp.outputs[0], nodes["Principled BSDF"].inputs["Emission Color"])
    stops = ramp.color_ramp.elements
    stops[0].color, stops[1].color = (.96,.15,.075,1), (.028,.04,.25,1)
    for at, color in [(.39,(1,.33,.12)), (.46,(1,.58,.26)), (.53,(.91,.17,.23)), (.65,(.18,.065,.26))]:
        stops.new(at).color = (*color,1)
    look._box(st, "Afterglow", (0,32,3), (130,.3,72), sky)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=2.65, location=(-8.1,24,3.9))
    sun = bpy.context.object
    sun.data.materials.append(look.mat("emissive","ffdc91",strength=5))
    lights = [look.mat("emissive", c, strength=3) for c in ("ff9a4a", "fd715f", "82beff")]
    for depth, tone, haze in [(19,"c37486",.92), (13,"835681",.7), (8,"433762",.5), (4,"222042",.3)]:
        wall = look.mat("clay",tone,strength=haze)
        for i in range(-10,11):
            x = i * depth * .165 + rng.uniform(-.25,.25)
            width = rng.uniform(.09,.19)*depth
            z = rng.uniform(-1,.18*depth) + .13*abs(x)
            y = depth + rng.random()*.7
            look._box(st,"Tower",(x,y,z-5),(width,.85,10),wall)
            if rng.random() < .55:
                look._box(st,"Crown",(x,y,z+.13),(width*.68,.55,.26),wall)
                look._box(st,"Aerial",(x,y,z+.43),(.025,.025,.6),wall)
                look._box(st,"Beacon",(x,y,z+.74),(.045,.045,.05),lights[1])
            if depth < 19:
                for j in range(4):
                    for k in range(4):
                        if rng.random() < .43:
                            look._box(st,"Window",(x+width*(k-1.5)*.21,y-.43,z-.22-j*.28),
                                      (.11*width,.02,.092),rng.choice(lights))
    roof = look.mat("clay","35324d",roughness=.45)
    edge = look.mat("candy","4e4360")
    look._box(st,"Roof",(0,-.8,-.16),(8,4,.32),roof,.055)
    look._box(st,"Parapet",(0,1.14,.048),(8,.16,.12),edge,.025)
    look._box(st,"Running light",(0,1.046,.056),(8,.02,.018),lights[0])
    for i in range(-4,5):
        look._box(st,"Seam",(i*.88,-.83,.001),(.008,3.75,.002),edge)


WIND = (-4.6, .2, 1.6)


def landing(a):
    def pose(f, x, elevation, left, right, style="ease", **p):
        a.key(f/24, dict(place=(x,0), up=elevation, foot_l=left, foot_r=right, **p), style)

    # One foot ahead, the other trailing on its toes. Nearly in profile, the
    # near paw leading, so that the cape flies clear of him behind.
    left, right = (.06,.22,0), (-.07,-.2,0)
    pose(0,-1.75,1.55,(0,.34,1.7),(0,.1,1.6),turn=58, tip=30, bend=14, nod=-26, head=-14, tilt=-6,
         hand_r=(-.5,-.5,-.02), hand_l=(.6,.3,.1), heel_r=30, heel_l=48, face={"brow_down":.85,"flat":.4})
    pose(11,-.86,1.72,(0,.24,1.9),(0,-.1,1.86),"linear",tip=14, bend=8, turn=60, nod=-8,
         hand_r=(-.56,-.44,.04), hand_l=(.72,.2,.2))
    pose(20,-.1,.98,(0,.2,1.1),(0,-.24,1.02),"linear",turn=58,tip=-4,bend=2,nod=8,head=-20,
         hand_r=(-.78,-.12,.1), hand_l=(.76,.06,.3),heel_r=0,heel_l=20)
    pose(25,.3,0,left,right,"linear",turn=52,tip=6,bend=14,nod=0,head=-26,heel_l=26,
         hand_r=("world",.62,-.88,.5), hand_l=(.72,.1,.24), face={"blink":1})
    down = ("world",.74,-.6,.147)
    pose(27,.36,-.2,left,right,"linear",tip=24,bend=32,lean=-10,coil=12,turn=55,nod=-14,head=-44,tilt=2,heel_l=42,
         hand_r=down, grip_r="fist", hand_l=(.6,.36,.3))
    # Held: eight frames of nothing but cloth and ears. Then the eyes come up first.
    pose(29,.36,-.17,left,right,bend=28,nod=-19,hand_l=(.6,.4,.34))
    pose(39,.36,-.17,left,right,nod=-21)
    pose(45,.36,-.16,left,right,nod=-38,head=-44,tilt=5,face={"blink":0,"look_y":.2,"flat":0})
    pose(52,.36,-.17,left,right,bend=33)
    fist = dict(hand_l=(.5,-.2,-.3), hand_r=(-.5,-.2,-.3), elbow_l=(1,.5,0), elbow_r=(-1,.5,0),
                grip_l="fist", grip_r="fist")
    stand = (.03,-.05,0), (-.05,.05,0)
    pose(66,.36,.0,*stand,"overshoot",turn=38,tip=-5,bend=-9,coil=4,nod=-3,head=2,tilt=0,lean=0,heel_l=0,
         **fist, face={"look_y":0,"brow_down":.35})
    pose(82,.36,0,*stand,bend=-7,nod=-2)
    pose(92,.36,0,*stand,"snap",head=-26,tilt=-5,nod=-5,coil=0,
         face={"look_x":-.1,"big_smile":.75,"brow_down":0,"happy":0})
    a.hold(4.2,5)


def shot(st):
    a = st.actor("hero")
    landing(a)
    flesh.alive(a, wind=WIND)
    flesh.cape(a, wind=WIND, color=look.mat("satin","df102a"))
    lamps = look.light(st,"golden",backdrop=False)
    lamps["key"].data.color, lamps["key"].data.energy = (1,.36,.13), 900
    st.scene.view_settings.exposure = -.35
    skyline(st)
    cam = st.link(bpy.data.objects.new("Arrival",bpy.data.cameras.new("Arrival")))
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_fstop = 2
    st.scene.camera = cam
    # Down with him, still while he holds, then low and round as he stands up into the sky.
    for f, lens, pos, focus in [
        (0,40,(-1.9,-6.3,1.5),(-1.65,0,2.35)), (15,40,(-1.2,-6.1,1.1),(-.6,0,2.2)),
        (21,40,(-.95,-5.8,.76),(-.1,0,1.72)), (25,40,(-.75,-5.6,.55),(0,0,1.0)), (27,42,(-.7,-5.4,.36),(0,0,.74)),
        (29,43,(-.7,-5.4,.46),(0,0,.89)), (32,43,(-.69,-5.4,.41),(0,0,.83)),
        (50,43,(-.62,-5.25,.4),(0,0,.86)), (74,29,(.35,-4.2,.2),(-.2,0,1.3)),
        (120,29,(.7,-4,.17),(-.22,0,1.36))]:
        cam.location, cam.data.lens = pos, lens
        aim = Vector(focus)-cam.location
        cam.rotation_euler = aim.to_track_quat("-Z","Y").to_euler()
        cam.data.dof.focus_distance = (Vector((.36,-.3,1))-cam.location).length
        cam.keyframe_insert("location",frame=f+1)
        cam.keyframe_insert("rotation_euler",frame=f+1)
        cam.data.keyframe_insert("lens",frame=f+1)
        cam.data.dof.keyframe_insert("focus_distance",frame=f+1)
