"""Every performance side by side, then the laptop, the hero moves, a pull through the screen and the solids.
A reference, not a film: cue-stage demos letters_kit sheet 0 2 6"""
import bpy
from stage import letters as L
from letters_reel import FONT, RED, LILAC, CREAM

FROM, TO, SIZE, SAMPLES = 0, 9, (1728, 1080), 24
MOVES = "fall assemble inflate press tower unfold flap stand melt kick neon marquee fly".split()


def type_wall(st):
    L.sky(st, 0, "d8caff", .5, back="6f55c8")
    L.light(st, (-6,-8,7), 1500, 4,4)
    paint = [L.finish("Paint",c,rough=.35,coat=.3) for c in (RED,CREAM)]
    for i, move in enumerate(MOVES):
        at = ((i%5-2)*3.1,0,(1-i//5)*2.5)
        w = L.word(st, "Up\nGo" if move == "fall" else "Pop", FONT, at=at, height=.8 if move == "fall" else 1.1, weight=.02, mat=paint[i%2])
        old = None
        if move == "fly":
            old = L.word(st, "Bye", FONT, at=at, height=1.1, weight=.02, mat=paint[1])
        L.perform(st, w, move, .1, seed=2, previous=old)
    L.fly(st, [(0,(0,-17,.5),(0,0,0),38), (2.5,(0,-17,.5),(0,0,0),38)])


def product(st):
    L.sky(st, 2.5, "d8caff", .5, back="a98cf5")
    L.light(st, (-.5,-.6,.7), 7, .3,.5)
    L.light(st, (.7,-.1,.3), 2, .1,.6, (1,.85,.8))
    shot = st.path(".build","stage","letters_phone","pulse.033.png")
    for i, move in enumerate(("turn","rise","swing","roll","dive")):
        p = L.phone(st, shot, at=(-.22+.11*i,0,.09))
        L.hero(st, p, move, 2.6+.08*i, 1.3)
    L.fly(st, [(2.5,(0,-.75,.13),(0,0,.09),50), (4.5,(0,-.72,.13),(0,0,.09),50,"drift")])


def view(st, t):
    """What the laptop shows: the set behind it, as seen from where the laptop stands."""
    path = st.path(".build","stage",st.name,"view.png")
    data = bpy.data.cameras.new("View")
    data.lens = 42
    eye = L._obj(st, "View", data, pos=(0,0,.11))
    eye.rotation_euler.x = L.pi/2
    r = st.scene.render
    was = r.resolution_x, r.resolution_y, r.filepath
    r.resolution_x, r.resolution_y, r.filepath, st.scene.camera = 1920, 1200, str(path), eye
    st.scene.frame_set(round(st.frame(t)))
    bpy.ops.render.render(write_still=True)
    r.resolution_x, r.resolution_y, r.filepath = was
    return path


def portal(st):
    L.sky(st, 4.5, "d8caff", .6, back="b79cff")
    L.light(st, (-.6,-.8,.9), 12, .4,.5)
    L.light(st, (-3,2,5), 700, 2,2, aim=(0,6,1))
    L.field(st, 4.5, size=9, at=(0,7,-2.1), mat=L.finish("Pins",RED,coat=.3))
    L.ribbon(st, 4.5, at=(0,6,1), size=1.3, mat=L.finish("Satin",CREAM,rough=.25,coat=.4))
    mac = L.laptop(st, view(st, 4.5), at=(0,0,0))
    cam = L.fly(st, [(4.5,(-.32,-.8,.34),(0,0,.09),42), (5.2,(-.1,-.7,.2),(0,0,.09),42)])
    cam.animation_data_clear()
    cam.rotation_mode = 'XYZ'
    cam.location = (-.28,-.72,.3)
    cam.rotation_euler = (L.Vector((0,0,.09))-cam.location).to_track_quat('-Z','Y').to_euler()
    L.through(st, mac, cam, 4.8, 1.2)


def solids(st):
    L.sky(st, 6.5, "d8caff", .5, back="24153c")
    L.light(st, (-4,-5,5), 700, 3,3)
    L.morph(st, 6.5, at=(-2.1,0,.6), size=.8, mat=L.finish("Pearl",CREAM,rough=.25,coat=.5))
    L.field(st, 6.5, at=(0,2,-1.3), size=11, grid=True, mat=L.finish("Wire",LILAC))
    svg = st.path(".build","stage","letters_reel","mark.svg")
    for i, move in enumerate(("cast","tiles","hinge")):
        L.reveal(st, L.logo(st, svg, at=(-.2+1.2*i,0,1.1), height=.8, mat=L.finish("Mark",RED,coat=.3)), move, 6.6)
    mark = L.logo(st, svg, at=(2,-.6,-.3), height=.9, split=True, mat=L.finish("Mark",CREAM,coat=.3))
    L.domino(st, mark, 6.6, duration=2.2, hold=.5, mats=[L.finish("Tile",c,coat=.3) for c in (LILAC,RED)])
    L.fly(st, [(6.5,(0,-7.6,1.5),(0,0,.2),38), (9,(0,-7.4,1.5),(0,0,.2),38,"drift")])


def shot(st, only=None):
    L.trace(st, SAMPLES)
    for build, a, b in ((type_wall,0,2.5),(product,2.5,4.5),(portal,4.5,6.5),(solids,6.5,9)):
        if not only or build.__name__ in only:
            with L.act(st, a, b):
                build(st)
