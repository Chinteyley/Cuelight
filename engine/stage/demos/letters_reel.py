"""PULSE. Six cuts / thirty beats / 120 bpm."""
from math import radians
from pathlib import Path
import bpy
from mathutils import Vector
from stage import letters as L
from letters_phone import light

FROM, TO, SIZE, SAMPLES = 0, 15, (1728, 1080), 24
FONT = Path(__file__).resolve().parents[3] / "films/soon-r1/assets/fonts/Quicksand_700Bold.ttf"


def shot(st):
    st.scene.view_settings.view_transform = 'Standard'
    st.scene.world.color = (.12,.095,.14)
    light(st, (-3,-4,4), 510, 3.3,4, (1,.91,.8))
    light(st, (4,-1,2), 375, .85,4.8, (.85,.77,1))
    light(st, (-2,1,-2), 305, 3,.65, (1,.37,.27))
    light(st, (1,1.1,3), 450, 4,.45, (1,.9,.83))
    cam = st.link(bpy.data.objects.new("Camera",bpy.data.cameras.new("Studio")))
    st.scene.camera = cam
    cam.data.lens = 55
    cam.data.clip_end = 60
    ink = L.finish("Pitch","1d1625",.23,.32)
    red = L.finish("Signal","ff411a",.31,.205)
    lilac = L.finish("Lilac","ba9aff",.22,.255)
    bone = L.finish("Chalk","fff6e6",.07,.275)
    chrome = L.finish("Pearl","f1e1fd",.86,.18)
    def cut(start,end,keys,paint):
        for time,xyz,bank in keys:
            rot = (-Vector(xyz)).to_track_quat('-Z','Y').to_euler()
            rot.rotate_axis('Z',radians(bank))
            L._key(st,cam,time,location=xyz,rotation_euler=rot)
        if paint:
            L._plate(st,None,"Paper",(0,1.85,0),(34,.15,20),0,paint)
        for ob in set(st.scene.objects)-cast:
            if ob.data and not ob.hide_render:
                L._visibility(st,ob,start,True)
                L._visibility(st,ob,end,False)
        cast.update(st.scene.objects)

    cast = set(st.scene.objects)
    # A radial sweep becomes the counters of the next word.
    pins = L.field(st,0,size=12,n=65,seed=9,mat=red)
    pins.location.z = -1.15
    cut(0,2,[(0,(-1,-3,2.85),-32),(.63,(1,-4,3),-12),(.92,(1,-4.1,3.05),-11),
             (1.09,(1,-2.8,1.8),-8),(1.67,(1.5,-3.1,2),3),(1.96,(1.8,-2.6,1.6),7)],None)

    pop = L.word(st,"Pop!",FONT,mat=red,tracking=.065,depth=.33,bevel=.044)
    L.perform(st,pop,"inflate",1.87,duration=2.1,hold=.81,seed=3)
    for t,roll,scale in [(2,-15,.82),(2.94,4,.99),(3.04,7,1.09),(3.29,4,1),
                         (3.86,4,1),(4.06,-6,1.2),(4.32,-4,1.1),(4.8,-4,1.1),(4.96,-5,1.13)]:
        L._pose(st,pop.root,t,(0,0,0),(0,roll,-5),(scale,)*3)
    cut(2,5,[(2,(-1,-4,1),0),(2.96,(.8,-5.3,.22),0),(4,(.23,-5.24,.2),0),
             (4.77,(.23,-5.24,.2),0),(4.96,(.18,-4.66,.2),0)],lilac)

    for i,material in enumerate((chrome,lilac,red)):
        band = L.ribbon(st,5,size=1.1+i*.29,mat=material,period=2,seed=7)
        for t,rot in [(5,-19),(5.7,33),(5.95,39),(6.17,86),(6.67,105),(6.96,141)]:
            L._pose(st,band,t,(0,0,0),(12+i*5,rot+7*i,23-i*8))
    cut(5,7,[(5,(.3,-3.55,.2),12),(5.8,(-.5,-5.1,.8),0),(6.16,(-.25,-6.33,1),-6),
             (6.66,(.45,-6.05,.25),-11),(6.96,(.3,-3,.15),-17)],ink)

    split = L.word(st,"FLIP",FONT,mat=bone,tracking=.16)
    L.perform(st,split,"flap",6.82,duration=2,hold=.62,direction=-1)
    for row in (-1,1):
        for ob, paths in zip(split.letters,split.paths):
            w = L._bounds(paths)[2]+.13
            for side in (-1,1):
                L._plate(st,split.root,"Blank",(ob.location.x, .045,1.32*row+.31*side),
                         (w,.085,.606), .042, ink,.011)
    for t,angle in ((7,-14),(8,0),(8.8,0),(9.09,6),(9.36,4),(9.96,4)):
        L._pose(st,split.root,t,(0,0,0),(0,angle,0))
    cut(7,10,[(7,(-2,-4.5,1.55),0),(8.1,(.1,-6.42,.22),0),(8.82,(.1,-6.42,.22),0),
              (9.1,(1.65,-5.65,.45),0),(9.52,(1.1,-5.94,.41),0),(9.96,(.85,-6,.38),0)],red)

    ball = L.morph(st,10,size=.84,seed=4,mat=chrome)
    for t,rot in ((10,-45),(10.68,27),(11,65),(11.61,118),(11.96,137)):
        L._pose(st,ball,t,(0,0,0),(19,rot,rot*.73))
    L.field(st,10,size=15,at=(0,0,-1.93),n=43,grid=True,seed=2,period=2,mat=red)
    cut(10,12,[(10,(.2,-4.2,.6),-6),(10.66,(.5,-5.85,1),-2),(10.94,(.5,-5.7,1.12),0),
               (11.12,(.32,-4.53,1.1),3),(11.7,(-.08,-5.2,1.12),6),(11.96,(0,-5.2,1),6)],lilac)

    path = st.path(".build","stage",st.name,"mark.svg")
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg"><path d="M0,50 L24,50 37,12 55,71 64,38 74,50 100,50 100,63 69,63 59,93 39,51 34,63 0,63Z"/></svg>')
    mark = L.logo(st,path,at=(-1.43,0,0),height=.81,mat=red)
    L.reveal(st,mark,"hinge",11.9,duration=1.36,hold=.51,seed=5)
    title = L.word(st,"Pulse",FONT,at=(.67,0,0),height=.78,mat=bone,tracking=.006)
    L.perform(st,title,"press",12.26,duration=1.52,hold=.56,seed=2)
    for t,k,z in [(12,1,0),(13.85,1,0),(14.05,1.18,.08),(14.26,1,0)]:
        L._pose(st,mark.root,t,(-1.43,0,z),(0,0,0),(k,)*3)
    cut(12,15,[(12,(-1.65,-4.5,1.25),-10),(13,(.11,-7.23,-.08),1),
               (13.4,(0,-7.5,0),0),(13.86,(0,-7.5,0),0),(14.14,(0,-7.15,0),0),
               (14.43,(0,-7.24,0),0),(15,(0,-7.24,0),0)],ink)
