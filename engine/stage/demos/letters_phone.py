"""Five seconds of product. One idea: the dial on the screen is also the room behind it.
The screen is an image sequence drawn at native size, so its own animation stays sharp in every angle."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
from math import cos, pi, sin

FROM, TO, SIZE, SAMPLES = 0, 5, (1080, 1350), 32
FONT = Path(__file__).resolve().parents[3] / "films/soon-r1/assets/fonts/Quicksand_700Bold.ttf"
if not FONT.exists():
    FONT = Path("/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf")
COUNT, FINS = 34, 90
RED, LILAC, INK, CREAM = "#ff411a", "#c3b0ff", "#1a1322", "#f7f0e4"


def artwork(folder, font):
    from PIL import Image, ImageDraw, ImageFont

    def page(n):
        k = 1-(1-n/(COUNT-1))**3
        img = Image.new("RGB", (1420,3080), CREAM)
        d = ImageDraw.Draw(img)

        def label(x, y, size, string, color=INK, anchor="lm"):
            d.text((x,y), string, color, font=ImageFont.truetype(font, size), anchor=anchor)

        label(152,115,58,"9:41")
        for i in range(4):
            d.rounded_rectangle((1090+i*20,130-i*10,1103+i*20,145), 4, INK)
        d.rounded_rectangle((1190,101,1270,144), 12, INK)
        label(76,373,190,"Pulse")
        d.ellipse((1190,293,1340,443), INK)
        d.rounded_rectangle((1236,362,1294,374), 6, CREAM)
        d.rounded_rectangle((1259,339,1271,397), 6, CREAM)
        d.rounded_rectangle((70,556,1350,1856), 114, RED)
        label(150,688,72,"Today")
        label(1270,688,72,"Goal 10,000",anchor="rm")
        # Drawn at three times the size: Pillow's thick lines have no smooth edge.
        big = Image.new("L", (3*1100,3*1100))
        off = Image.new("L", big.size)
        for i in range(90):
            a = pi*(.75+1.5*i/89)
            r = 505 if i%5 else 530
            ends = [(3*(550+s*cos(a)),3*(550+s*sin(a))) for s in (372,r)]
            pen = ImageDraw.Draw(big if i < 90*.84*k else off)
            pen.line(ends, 255, 45)
            for x,y in ends:
                pen.ellipse((x-22,y-22,x+22,y+22), 255)
        for layer, color in ((off,"#ff8e72"),(big,CREAM)):
            img.paste(color, (160,770), layer.resize((1100,1100), Image.LANCZOS))
        label(710,1290,300,f"{round(84*k)}%", CREAM, "mm")
        label(710,1478,72,f"{round(8420*k):,} steps", CREAM, "mm")
        for q,(y,title,value,fill) in enumerate([(1918,"Distance",f"{6.2*k:.1f} km",LILAC), (2400,"Active",f"{round(42*k)} min",INK)]):
            ink = CREAM if q else INK
            d.rounded_rectangle((70,y,1350,y+424), 94, fill)
            label(152,y+118,66,title,ink)
            label(146,y+272,132,value,ink)
            for i in range(13):
                h = 60+(110+50*cos(i*.5)+58*sin(i*1.14+q*2))*max(0,min(1,k*2-i/13))
                d.rounded_rectangle((770+i*38,y+330-h,794+i*38,y+330), 12, RED if i == 9 else ink)
        d.rounded_rectangle((470,2998,950,3016), 9, INK)
        img.save(f"{folder}/pulse.{n:03d}.png", compress_level=1)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(page, range(COUNT)))


def room(st):
    """A round recess in a lilac wall, and in it the dial: a fin for every line on the screen."""
    wall = L.finish("Wall", "a98cf5", rough=.62)
    for i in range(6):
        r = .235+.05*i
        ring = [[(r+.6)*c for c in p] for p in ((1,1),(-1,1),(-1,-1),(1,-1))] if i == 5 else \
               [((r+.05)*cos(2*pi*j/160),(r+.05)*sin(2*pi*j/160)) for j in range(160)]
        hole = [(r*cos(2*pi*j/160),r*sin(2*pi*j/160)) for j in range(160)]
        step = L._obj(st, "Step", pos=(0,.165-.028*i,0))
        L._outline(st, step, [ring,hole], .03, .003, wall)
    L._plate(st, None, "Back", (0,.2,0), (1,.02,1), 0, wall)
    paint = L.finish("Fin", "ffffff", rough=.38, coat=.3)
    info = paint.node_tree.nodes.new("ShaderNodeObjectInfo")
    paint.node_tree.links.new(info.outputs["Color"], paint.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    red, lilac = L._rgb(RED), L._rgb("b9a0ff")
    for i in range(FINS):
        a = pi*1.25-pi*1.5*i/(FINS-1)       # as on the screen: from lower left over the top
        long = .070 if i%5 else .084
        r = .128+long/2
        fin = L._plate(st, None, "Fin", (r*cos(a),.13,r*sin(a)), (long,.05,.0056), .0028, paint, .0012)
        fin.rotation_euler.y = -a
        on = i < FINS*.84
        lit = .30+.72*(1-(1-min(1,i/(FINS*.84)))**.45)
        fin.color = lilac
        L._key(st, fin, 0, color=lilac)
        if on:
            L._key(st, fin, lit, color=lilac)
            L._key(st, fin, lit+.08, color=red)
        for f in range(1, 122):
            t = st.time(f)
            y = .15-(.045*L._spring(t-lit,.5,8) if on else 0)
            for beat in (1.5,2.5,3.5,4.25):
                s = t-beat-.28*i/FINS
                y -= .034*sin(max(0,s)*2*pi/.55)*L.exp(-5*max(0,s))
            L._key(st, fin, t, location=(r*cos(a),y,r*sin(a)))


def screen_art(st):
    folder = st.path(".build", "stage", st.name)
    folder.mkdir(parents=True, exist_ok=True)
    changed = max(os.path.getmtime(__file__), FONT.stat().st_mtime)
    pages = [folder/f"pulse.{n:03d}.png" for n in range(COUNT)]
    if any(not p.exists() or p.stat().st_mtime < changed for p in pages):
        subprocess.run(["uv","run","--no-project","--with","pillow","python","-I",__file__,str(folder),str(FONT)], check=True)
    return pages


def shot(st):
    L.trace(st, SAMPLES, look="Standard")
    folder = screen_art(st)[0].parent
    L.sky(st, 0, "cdbcff", .30)
    L.light(st, (-.42,-.5,.5), 3.6, .3,.4, (1,.95,.9))
    L.light(st, (.55,-.12,.12), 1.5, .07,.6, (1,.86,.8))
    L.light(st, (-.5,-.05,-.2), .8, .08,.5, (.8,.75,1))
    L.light(st, (0,-.62,-.5), .8, .5,.2, (1,.8,.75))
    room(st)
    device = L.phone(st, folder/"pulse.###.png")
    for f in range(1, 122):
        t = st.time(f)
        pose = L.snap(t, (0,0,0), [(.46,(0,0,360)), (1.44,(0,0,366)), (2.94,(-3,4,364))], swing=.95, stiff=6.3)
        L._pose(st, device.root, t, (0,0,.002*sin(t*2)), pose)
    u, v = 1420, 3080
    L.lift(st, device, [(70/u,556/v,1280/u,1300/v,114/u), (70/u,1918/v,1280/u,424/v,94/u), (70/u,2400/v,1280/u,424/v,94/u)],
           1.48, kicks=(2.5,4), under=CREAM, to=[(.011,.030,-.011,0,0), (.018,.062,-.017,-4,0), (-.012,.092,-.030,5,0)], stagger=.07)
    L.fly(st, [(0,(-.055,-.105,-.03),(.004,0,.018),35,"io",-16), (.45,(-.03,-.15,-.01),(0,0,.01),35,"drift",-10),
               (1.0,(0,-.50,.0),(0,0,0),80,"out",0), (1.42,(0,-.49,.0),(0,0,0),80,"drift",0),
               (2.05,(-.27,-.33,.11),(.012,-.04,-.012),58,"io",6), (2.92,(-.215,-.355,.075),(.010,-.04,-.012),58,"drift",2),
               (3.55,(-.118,-.25,-.098),(-.0131,-.0608,-.024),42,"io",-13), (5,(-.082,-.245,-.080),(-.008,-.0601,-.0215),45,"drift",-8)], fstop=14)


if __name__ == "__main__":
    artwork(*sys.argv[1:])
else:
    from stage import letters as L
