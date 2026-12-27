"""DON'T. A silent eight-second take, on ones at 24 fps."""
from math import pi, sin, cos
import bpy
from mathutils import Vector

FROM, TO = 0, 8
SAMPLES = 24
X = .59


def _set(st):
    def paint(name, color, gloss=.38, metal=0):
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (*color, 1)
        bsdf.inputs["Roughness"].default_value = gloss
        bsdf.inputs["Metallic"].default_value = metal
        return mat

    scarlet = paint("Cherry red", (.95,.009,.018), .21)
    cream = paint("Enamel", (1,.88,.63))
    ink = paint("Petrol", (.009,.029,.046), .25)
    brass = paint("Anodized gold", (.95,.44,.048), .26, .55)
    stage = paint("Lagoon", (.019,.21,.237), .66)

    def prop(loc, size, mat, bevel=0):
        if len(size)==2:
            bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=size[0], depth=size[1], location=loc)
        else:
            bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
            bpy.context.object.dimensions = size
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        obj = bpy.context.object
        obj.data.materials.append(mat)
        if bevel:
            mod = obj.modifiers.new("Round", "BEVEL")
            mod.width, mod.segments = bevel, 6
            obj.modifiers.new("Normals", "WEIGHTED_NORMAL")
        return obj

    # Seamless sweep.
    section = [(-15,0)] + [(1.2+2*sin(i*pi/48), 2-2*cos(i*pi/48)) for i in range(25)] + [(3.2,12)]
    mesh = bpy.data.meshes.new("Cove")
    mesh.from_pydata([(x,y,z) for y,z in section for x in (-16,16)], [],
                     [(i,i+1,i+3,i+2) for i in range(0,len(section)*2-2,2)])
    mesh.materials.append(stage)
    st.link(bpy.data.objects.new("Cyclorama", mesh))
    for p in mesh.polygons:
        p.use_smooth=True

    prop((X,0,.064),(.522,.128),ink,.035)
    prop((X,0,.114),(.515,.044),brass,.016)
    prop((X,0,.139),(.467,.03),ink,.012)
    cap = prop((X,0,.213),(.414,.226),scarlet,.067)
    for f,z in [(0,.213),(136,.213),(138,.102),(141,.124),(145,.11)]:
        cap.location.z = z
        cap.keyframe_insert("location",frame=f+1)

    prop((X,.94,.61),(.04,1.22),ink,.008)
    prop((X,.94,1.235),(.988,.104,.51),ink,.052)
    prop((X,.89,1.235),(.924,.058,.45),cream,.029)
    line = bpy.data.curves.new("Prohibition","FONT")
    line.body, line.align_x, line.align_y = "DON'T","CENTER","CENTER"
    line.font = bpy.data.fonts.load("/System/Library/Fonts/Supplemental/Arial Black.ttf")
    line.size, line.extrude = .305,.004
    line.materials.append(ink)
    text = st.link(bpy.data.objects.new("DON'T",line))
    text.location, text.rotation_euler.x = (X,.855,1.241),pi/2

    for name,loc,watts,size,col in [
        ("Softbox",(-3,-4,5.5),610,4,(1,.85,.67)),
        ("Fill",(3.5,-2,2.3),235,3,(.63,.84,1)),
        ("Rim",(.6,1.6,3.7),560,2,(1,.84,.63)),
    ]:
        light = st.link(bpy.data.objects.new(name,bpy.data.lights.new(name,"AREA")))
        light.location = loc
        light.rotation_euler = (Vector((0,0,1))-light.location).to_track_quat("-Z","Y").to_euler()
        light.data.energy,light.data.size,light.data.color = watts,size,col
    st.scene.world.color = (.1,.16,.2)


def _camera(st):
    cam = st.link(bpy.data.objects.new("Dolly",bpy.data.cameras.new("Dolly")))
    st.scene.camera = cam
    cam.data.lens = 55
    for f,x,z,dist in [(0,-.27,1,4.8),(32,-.08,.96,4.68),(46,-.07,.98,4.6),
                       (62,-.66,1.295,2.69),(90,-.62,1.31,2.65),(113,-.06,.97,4.62),
                       (121,-.07,.91,4.68),(129,.09,1.37,5.05),(136,.33,1.1,4.84),
                       (138,.39,.91,4.8),(141,.44,1.07,4.72),(147,.49,1.03,4.61),
                       (156,.51,1.05,4.54),(190,.53,1.49,2.64)]:
        cam.location = (x,-dist,z+.62)
        cam.rotation_euler = (Vector((x,0,z))-cam.location).to_track_quat("-Z","Y").to_euler()
        cam.keyframe_insert("location",frame=f+1)
        cam.keyframe_insert("rotation_euler",frame=f+1)


def shot(st):
    _set(st)
    _camera(st)
    a = st.actor("hero")
    def pose(f, style="ease", arc=None, **p):
        a.key(f/24,p,style,arc=arc)
    def hold(start,end):
        a.hold(start/24,end/24)
    def foot(x,y,z=0):
        return ("world",x,y,.08+z)

    # The approach. Opposite arm, hip and ear on each step.
    pose(0,place=(-1.46,.12),turn=59,tip=4,roll=5,coil=12,head=-7,nod=-9,
         hand_l=(.54,-.39,-.18),hand_r=(-.54,.17,-.22),ears=(9,-3),
         foot_l=foot(-1.48,.31),foot_r=foot(-1.43,-.06))
    pose(8,"linear",place=(-1.15,.11),turn=54,up=-.035,roll=-4,coil=-14,tilt=5,nod=-6,
         hand_r=(-.54,-.36,-.19),hand_l=(.55,.15,-.24),ears=(-5,6),
         foot_l=foot(-.94,.26),foot_r=foot(-1.43,-.06),arc={"foot_l":(0,0,.107)})
    pose(16,"linear",place=(-.87,.08),turn=49,up=-.018,roll=5,coil=9,nod=-11,tilt=-5,
         hand_l=(.53,-.37,-.19),hand_r=(-.54,.14,-.25),ears=(7,-5),
         foot_r=foot(-.82,-.107),arc={"foot_r":(0,0,.122)})
    pose(24,place=(-.604,.058),turn=32,up=-.066,tip=8,roll=-3,coil=-8,nod=0,head=17,
         hand_l=(.55,.07,-.25),hand_r=(-.53,-.36,-.18),ears=(10,2),
         foot_l=foot(-.39,.17),arc={"foot_l":(0,0,.116)},face={"flat":.65,"look_x":.8})
    a.plant("r",0,8/24)
    a.plant("l",8/24,16/24)
    a.plant("r",16/24,124/24)
    a.plant("l",24/24,124/24)

    # Read the sign, trace it down to the switch. Is anyone looking?
    pose(31,"overshoot",place=(-.60,.05),turn=32,up=.01,tip=-6,roll=-4,coil=7,head=17,
         nod=5,tilt=-8,hand_l=(.64,-.23,-.13),hand_r=(-.62,-.2,-.12),
         face={"wide":1,"small_o":.87,"flat":0,"look_x":.25})
    hold(31,39)
    pose(45,"snap",tip=2,bend=13,lean=3,tilt=6,nod=14,head=11,up=-.046,ears=(8,14),
         hand_l=(.53,-.39,-.13),hand_r=(-.59,-.24,-.21),face={"look_y":-.76,"wide":.48})
    hold(45,52)
    pose(59,"snap",tip=-2,roll=3,bend=0,lean=-6,coil=-17,head=-16,nod=-7,tilt=-9,up=-.02,
         hand_l=(.45,-.43,-.09),hand_r=(-.59,-.11,-.24),face={"look_x":0,"look_y":0,
         "small_o":0,"flat":1,"wide":.2,"brow_up.R":.95,"half.L":.24})
    hold(59,71)
    pose(78,"overshoot",tip=-4,lean=1,coil=-23,head=-20,nod=-10,tilt=12,up=.015,roll=0,
         hand_l=(.49,.31,-.14),hand_r=(-.49,.32,-.19),ears=(-12,8),
         face={"brow_up.R":0,"half.L":0,"wide":0,"flat":0,"happy":1,"big_smile":.75,"blush":1.6})
    hold(78,89)
    pose(96,"snap",lean=7,coil=1,head=7,nod=9,tilt=-7,tip=3,up=-.02,
         hand_l=(.47,-.43,-.08),hand_r=(-.52,.23,-.14),face={"happy":0,"big_smile":0,
         "look_x":.94,"look_y":-.9,"half.R":.62,"smile_bias":.85})
    pose(108,"drift",up=-.067,bend=11,lean=6,coil=12,head=14,nod=10,tilt=6,
         hand_l=(.36,-.55,.01),hand_r=(-.65,.1,-.13),face={"half.R":.2,"brow_down.L":.6})

    # Coil, stretch, tuck, hit. The switch has three frames of travel.
    pose(116,"slam",up=-.144,fwd=-.047,tip=8,roll=-3,bend=18,lean=-7,coil=-17,head=18,
         nod=-12,tilt=-4,squash=-.115,head_squash=-.05,hand_l=(.63,.33,-.01),hand_r=(-.6,.34,-.07),
         face={"blink":1,"flat":1,"smile_bias":0,"look_x":0,"look_y":0,"half.R":0})
    hold(116,120)
    pose(124,"slam",place=(-.54,.04),up=.146,fwd=.03,tip=4,roll=6,bend=-7,lean=8,coil=11,
         nod=-13,head=-5,squash=.134,head_squash=.06,hand_l=(.63,-.35,.19),hand_r=(-.63,-.31,.21),
         foot_l=(-.01,.02,0),foot_r=(-.07,-.06,0),heel_l=26,heel_r=26,ears=(18,21),face={"blink":0,"big_smile":1,"flat":0,"brow_down.L":0})
    pose(130,"linear",arc={"up":.144,"foot_l":(0,0,.14),"foot_r":(0,0,.15)},
         place=(.025,.015),turn=14,up=.79,fwd=0,tip=-6,roll=8,bend=-4,lean=-8,
         coil=-12,head=5,nod=18,tilt=-9,squash=.03,head_squash=0,heel_l=0,heel_r=0,
         foot_l=(.08,-.08,.926),foot_r=(-.08,.05,.797),hand_l=(.774,-.17,.3),hand_r=(-.8,-.12,.21),
         face={"happy":1,"blush":1.85})
    pose(136,"linear",arc={"up":.144,"foot_l":(0,0,.14),"foot_r":(0,0,.15)},
         place=(X,0),turn=0,up=.326,tip=3,roll=0,bend=5,lean=0,coil=0,head=0,
         nod=9,tilt=0,squash=.03,foot_l=(0,0,.326),foot_r=(0,0,.326),
         hand_l=(.8,-.07,.11),hand_r=(-.76,-.08,.26))
    pose(138,"slam",up=.076,tip=5,bend=20,nod=15,squash=-.18,head_squash=-.17,ears=(30,32),
         foot_l=(0,0,.215),foot_r=(0,0,.215),hand_l=(.58,-.27,-.24),hand_r=(-.6,-.3,-.24),
         face={"big_smile":0,"happy":0,"blink":1,"flat":1})
    pose(143,"overshoot",up=.223,tip=-3,bend=4,nod=6,tilt=-4,squash=.04,head_squash=.02,ears=(-7,0),
         foot_l=(0,0,.223),foot_r=(0,0,.223),hand_l=(.67,-.24,-.15),hand_r=(-.68,-.12,-.21))
    pose(150,up=.184,bend=8,tip=2,nod=18,tilt=3,squash=0,head_squash=0,ears=(12,9),
         hand_l=(.56,-.21,-.22),hand_r=(-.64,-.09,-.21),face={"blink":0,"look_y":-.81,"blush":1})
    hold(150,164)
    pose(169,"snap",face={"look_y":.91,"brow_up.L":.69,"wide":.19})
    pose(188,up=.209,tip=-2,bend=0,nod=-5,tilt=-9,head=5,lean=-4,coil=-4,ears=(2,11),
         hand_l=(.53,-.25,-.237),hand_r=(-.46,-.4,-.115),face={"look_y":0,"wide":.5,"brow_up.L":.38,"small_o":.76,"smile_bias":0,"flat":0})
    hold(188,192)
