"""A five-second product insert. The screen artwork is made at native resolution."""
import subprocess
import sys
from math import radians


FROM, TO, SIZE, SAMPLES = 0, 5, (1080, 1350), 24


def artwork(path):
    from PIL import Image, ImageDraw, ImageFont
    from math import cos, sin, pi
    img = Image.new("RGB", (1420, 3080), "#f5f1e9")
    d = ImageDraw.Draw(img)
    ink, red = "#1b1718", "#ff4926"
    family = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"

    def label(x, y, size, string, color=ink, anchor="lm"):
        d.text((x,y), string, color, font=ImageFont.truetype(family, size), anchor=anchor)

    label(152,115,52,"9:41")
    for i in range(4):
        d.rounded_rectangle((1090+i*20,130-i*10,1103+i*20,145), 4, ink)
    d.rounded_rectangle((1190,101,1270,144), 12, ink)
    label(76,373,168,"Pulse")
    d.ellipse((1190,293,1340,443),ink)
    label(1266,365,108,"+", "white", "mm")
    d.rounded_rectangle((70,556,1350,1856),114,red)
    label(150,688,64,"Daily goal")
    for i in range(100):
        a = pi*(.75+1.5*i/99)
        r = 496 if i%5 else 516
        d.line([(710+s*cos(a),1320+s*sin(a)) for s in (362,r)],
               ink if i<84 else "#ff9477", 12)
    label(704,1260,240,"84%", ink, "mm")
    label(710,1430,54,"8,420 steps", ink, "mm")
    for y,title,value,fill in [(1918,"Distance","6.2 km","#d1c5ff"), (2400,"Active","42 min","#fffdf8")]:
        d.rounded_rectangle((70,y,1350,y+424),94,fill)
        label(152,y+114,56,title)
        label(144,y+270,112,value)
        for i in range(17):
            h = 100+50*cos(i*.5)+68*sin(i*1.14+y)
            d.rounded_rectangle((770+i*29,y+314-h,789+i*29,y+315),9,ink)
    d.rounded_rectangle((470,2998,950,3016),9,ink)
    img.save(path)


def light(st, pos, power, size, height, color):
    data = bpy.data.lights.new("Strip", 'AREA')
    data.shape, data.size, data.size_y = 'RECTANGLE', size, height
    data.energy, data.color = power, color
    ob = st.link(bpy.data.objects.new("Strip", data))
    ob.location = pos
    ob.rotation_euler = (-Vector(pos)).to_track_quat('-Z','Y').to_euler()


def shot(st):
    path = st.path(".build", "stage", st.name, "pulse.png")
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["uv","run","--no-project","--with","pillow","python","-I",__file__,str(path)], check=True)
    st.scene.view_settings.view_transform = 'Standard'
    st.scene.world.color = (.115,.094,.11)
    light(st, (-.17,-.11,.19), .65, .15,.4, (1,.87,.76))
    light(st, (.14,.12,.08), 1.22,.13,.32, (.82,.86,1))
    light(st, (-.22,.05,-.12), .6,.056,.45, (1,.29,.13))
    # Stepped iris behind the phone, milled from one block of lilac.
    lavender = L.finish("Iris", "9375ec", rough=.65, glow=.18)
    for i in range(8):
        r = .34-.034*i
        L._plate(st, None, "Iris", (-.061,.28-.021*i,.032),
                 (2*r,.023,2*r),r,lavender,.006)
    halo = st.link(bpy.data.objects.new("Halo", bpy.data.lights.new("Halo",'POINT')))
    halo.data.color, halo.data.energy = (.63,.43,1), .27
    halo.location = (.096,.062,.052)
    device = L.phone(st, path)
    cam = st.link(bpy.data.objects.new("Camera", bpy.data.cameras.new("Portrait")))
    st.scene.camera = cam
    cam.data.lens, cam.data.clip_start = 74, .001
    cam.rotation_euler.x = radians(90)
    for t,x,y,z in [(0,.018,-.142,.038),(.72,0,-.405,.005),(1.18,0,-.443,0),
                    (1.55,0,-.437,0),(2.4,.019,-.502,.001),(3.12,.019,-.499,.001),
                    (3.95,0,-.440,0),(4.38,0,-.454,0),(5,0,-.440,0)]:
        L._key(st,cam,t,location=(x,y,z))
    for t,angles in [(0,(14,-27,58)),(.36,(10,-19,41)),(.94,(-6,9,-13)),(1.42,(-4,6,-7)),
                     (1.64,(-3,5,-5)),(2.36,(10,-13,42)),(2.88,(7,-10,37)),
                     (3.27,(7,-10,37)),(3.94,(-10,22,-32)),(4.43,(-8,16,-23)),(5,(-8,16,-23))]:
        L._pose(st, device.root, t, (0,0,0), angles)
    paper = L.finish("Paper", "f5f1e9", glow=1)
    paper.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0,0,0,1)
    paper.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0
    L.lift(st, device, [(70/1420,y/3080,1280/1420,424/3080) for y in (1918,2400)],
           1.57, 1.48, return_at=3.13, underlay=paper)


if __name__ == "__main__":
    artwork(sys.argv[1])
else:
    import bpy
    from mathutils import Vector
    from stage import letters as L
