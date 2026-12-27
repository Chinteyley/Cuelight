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
    lights = [look.mat("emissive", c, strength=3) for c in ("ffb955", "fd715f", "82beff")]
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


def landing(a):
    def pose(f, x, elevation, left, right, style="ease", **p):
        a.key(f/24, dict(place=(x,0), up=elevation, foot_l=left, foot_r=right, **p), style)

    left, right = (.035,-.055,0), (-.05,.06,0)
    pose(0,-1.44,1.35,(0,-.14,1.45),(0,.13,1.49),turn=54, bend=10, nod=3, tilt=-8,
         hand_l=(.57,-.3,.26), hand_r=(-.63,.21,-.1), face={"brow_down":.85,"look_y":-.7})
    pose(11,-.65,1.47,(0,-.16,1.6),(0,.17,1.59),"linear",turn=48, bend=7, head=-18, nod=12,
         hand_l=(.73,-.12,.33), hand_r=(-.65,.18,.14))
    pose(20,.03,.94,(0,-.13,1.01),(0,.15,1.09),"linear",turn=47,bend=4,nod=15,
         hand_l=(.74,-.1,.26), hand_r=(-.77,-.06,.19))
    pose(26,.39,0,left,right,"linear",turn=42,bend=8,lean=-3,head=-12,nod=6,
         hand_l=(.69,-.16,-.06), hand_r=(-.62,-.35,-.16), face={"blink":1})
    pose(28,.39,-.145,left,right,"linear",bend=32,tip=5,lean=-11,coil=-17,nod=16,
         hand_l=(.63,.13,-.13), hand_r=(-.36,-.51,-.17))
    pose(34,.39,-.12,left,right,face={"blink":.12},bend=22,tip=0,nod=11,lean=-7,
         hand_r=(-.45,-.45,-.31),hand_l=(.61,.16,-.2))
    pose(41,.39,-.12,left,right,head=1,nod=-11, face={"blink":0,"look_y":.6,"look_x":.6})
    pose(58,.39,-.015,left,right,"overshoot",bend=-4,lean=3,coil=5,nod=-6,head=-13,tilt=3,
         hand_l=(.55,-.21,-.12),hand_r=(-.56,-.25,-.14),face={"look_y":.2,"brow_down":.25})
    pose(70,.39,-.02,left,right,bend=-2,head=-8,nod=-6,face={"look_x":.1})
    pose(80,.39,-.02,left,right,"snap",head=-45,tilt=-7,nod=2,coil=-6,
         face={"look_x":-.45,"big_smile":.3,"brow_down":0})
    pose(93,.39,0,left,right,head=-21,tilt=5,nod=-8,lean=1,coil=-3,
         hand_l=(.53,-.23,-.09),hand_r=(-.53,-.26,-.06),face={"look_x":.35,"big_smile":.85})
    a.hold(4,5)


def shot(st):
    a = st.actor("hero")
    landing(a)
    flesh.alive(a)
    cape = flesh.cape(a, length=1.58, width=1.65, wind=(-845,360,380))
    cape.data.materials[0] = look.mat("satin","df102a")
    look.light(st,"golden",backdrop=False)
    st.scene.view_settings.exposure = -.65
    skyline(st)
    cam = st.link(bpy.data.objects.new("Arrival",bpy.data.cameras.new("Arrival")))
    cam.data.lens = 44
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_fstop = 1.5
    st.scene.camera = cam
    for f, pos, focus in [
        (0,(-2.2,-6.3,1.35),(-1.5,0,2.28)), (15,(-1.25,-6.25,1.08),(-.48,0,2.13)),
        (26,(-.85,-5.95,.64),(.02,0,1.06)), (28,(-.77,-5.83,.52),(.02,0,.82)),
        (33,(-.68,-5.75,.59),(.02,0,.99)), (59,(-.23,-5.48,.55),(.03,0,1.07)),
        (94,(.56,-4.45,.62),(.19,0,1.19)), (120,(.92,-3.85,.78),(.23,0,1.29))]:
        cam.location = pos
        aim = Vector(focus)-cam.location
        cam.rotation_euler = aim.to_track_quat("-Z","Y").to_euler()
        cam.data.dof.focus_distance = aim.length-.28
        cam.keyframe_insert("location",frame=f+1)
        cam.keyframe_insert("rotation_euler",frame=f+1)
        cam.data.dof.keyframe_insert("focus_distance",frame=f+1)
