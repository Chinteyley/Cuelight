"""PULSE. Six ideas, thirty beats, 120 bpm. One cream ball starts everything: it pushes the pins, is squeezed
out of the O, sets the belts spinning, knocks the wall round, tops the town and trips the dominoes."""
from math import pi, radians
from pathlib import Path
import bpy
from stage import letters as L

FROM, TO, SIZE, SAMPLES = 0, 15, (1728, 1080), 32
FONT = Path(__file__).resolve().parents[3] / "films/soon-r1/assets/fonts/Quicksand_700Bold.ttf"
RED, LILAC, INK, CREAM = "ff411a", "b79cff", "1a1322", "fff1de"


def push(st):
    L.sky(st, 0, "ffb199", .42, back="e8351a")
    L.light(st, (-7,4,4.2), 1150, 2.5,5, (1,.95,.9))
    L.light(st, (6,-3,5), 420, 2,5, (.86,.8,1))
    w = L.word(st, "PUSH", FONT, height=2.05, weight=.04, tracking=.045)
    ball = L.ball(st, .34)
    hits = [(.5,-2.5,-1.65), (1,.1,-1.75), (2,2.5,-1.7)]
    L.pinboard(st, w, 0, lock=1.0, until=2.5, hits=hits, size=(14,10), step=.105, rise=.62, side=RED, top="fffaf0")
    L.hop(st, ball, [(-.1,(-4.6,-1.6,.34)), *((t,(x,y,.3),h) for (t,x,y),h in zip(hits,(.7,.9,2.2))), (2.6,(3.4,-3.4,.3),2.4)], radius=.34)
    L.fly(st, [(0,(-4.4,-4.6,1.15),(-2.4,-.6,.2),32), (.5,(-3.7,-4.7,1.5),(-1.9,-.9,.2),32,"io",4),
               (1.1,(-.9,-5.5,6.9),(0,-.15,.1),32,"io",-4), (1.95,(-.6,-5.3,7.2),(0,-.12,.1),32,"drift",-3),
               (2.14,(-.3,-4.7,6.5),(.05,-.1,.1),32,"out",0), (2.5,(.6,-2.2,3.0),(.6,-.1,.3),32,"in",9)], fstop=.22)


def arch(st, y, r, band, depth, mat):
    """A round gate: half a ring standing on two legs."""
    n = 48
    line = [(r,-3)] + [(r*L.cos(pi*i/n),r*L.sin(pi*i/n)) for i in range(n+1)] + [(-r,-3)]
    q = r-band
    line += [(-q,-3)] + [(q*L.cos(pi-pi*i/n),q*L.sin(pi-pi*i/n)) for i in range(n+1)] + [(q,-3)]
    root = L._obj(st, "Gate", pos=(0,y,0))
    L._outline(st, root, [line], depth, .035, mat)


def pop(st):
    L.sky(st, 2.5, "c9b3ff", .55)
    L.light(st, (-3.4,-4,4.6), 420, 2,3, (1,.95,.9))
    L.light(st, (4,-1.5,2.5), 160, .8,4, (1,.72,.6))
    L.light(st, (0,3.2,3.2), 190, 4,.8, (.9,.82,1), aim=(0,6,0))
    tints = [L.finish("Gate", c, rough=.55) for c in ("a184f5","8c6dea","ff411a","7656d6")]
    for i, m in enumerate(tints):
        arch(st, 1.3+.75*i, 1.75+.72*i, .62, .5, m)
    L._plate(st, None, "Wall", (0,5,2), (30,.1,16), 0, L.finish("Deep","5f40bd",rough=.8))
    floor = L._plate(st, None, "Floor", (0,0,-.89), (30,.1,20), 0, L.finish("Floor","a88bf8",rough=.42))
    floor.rotation_euler.x = pi/2
    red = L.finish("Foil", RED, metal=.15, rough=.24, coat=.8)
    w = L.word(st, "POP", FONT, height=1.5, weight=.03, tracking=.0, mat=red)
    L.perform(st, w, "inflate", 2.42, duration=1.25, hold=.05, seed=3)
    o = w.letters[1]
    skin = next(c for c in o.children if c.name.startswith("Skin"))
    L.burst(st, skin, 3.5, seed=4, force=2.6)
    L.confetti(st, 3.5, (o.location.x,-.1,.05), [L.finish("Paper",c,rough=.6) for c in (CREAM,RED,INK,"d9ccff")], count=420, size=.055, force=7, seed=2)
    # The ball drops into the hole of the O, is squeezed until the O gives way, and takes its place.
    ball = L.ball(st, .74)
    for f in range(61, 110):
        t = st.time(f)
        s = t-3.5
        k = .58 if s < 0 else .58+.42*L._spring(s,.42,7)
        drop = 9*max(0,3-t)**2-.10*L.exp(-7*max(0,t-3))*L.sin(max(0,t-3)*tau_(.26))
        squeeze = 0 if s > 0 or t < 3 else .09*((t-3)/.5)**2
        beat = .09*L.exp(-9*(t-4))*L.sin((t-4)*tau_(.3)) if t > 4 else 0
        L._key(st, ball, t, location=(o.location.x,-.02,drop+.02), scale=(k*(1-squeeze+beat),k,k*(1+squeeze-beat)))
    for i in (0,2):
        L.rock(st, w.letters[i], 3.5, .7, angle=(-15,0,15)[i], seconds=.95)
    for p,r,c in (((-2.5,-2.6,-.62),.3,CREAM), ((2.35,-2.9,-.5),.42,RED), ((1.55,-1.5,-.68),.17,INK), ((-1.7,-1.1,-.72),.13,RED)):
        L.ball(st, r, L.finish("Marble",c,rough=.22,coat=.6)).location = p
    L.fly(st, [(2.5,(-1.1,-4.3,-.35),(-.55,0,.1),35,"io",-6), (3.42,(-.2,-5.2,-.1),(0,0,.12),35,"io",0),
               (3.62,(.1,-5.95,.0),(0,0,.12),35,"out",0), (4.2,(.2,-5.8,.05),(0,0,.12),35,"drift",0),
               (4.5,(.05,-2.5,.05),(0,0,0),35,"in",10)], fstop=.35)


def tau_(period):
    return 2*pi/period


def twist(st):
    L.sky(st, 4.5, "8a6fc0", .5, back="24153c")
    L.light(st, (-3,-6,4), 1100, 3,4, (1,.93,.86))
    L.light(st, (4.5,1,1), 420, .7,5, (.72,.58,1))
    L.light(st, (0,3,-4), 260, 4,1, (1,.35,.2))
    L.morph(st, 4.5, size=.82, mat=L.finish("Pearl",CREAM,rough=.24,coat=.6), seed=4,
            steps=[(4.5,"ball"),(5,"cube"),(5.5,"ribs"),(6,"ball")]).name = "Heart"
    heart = bpy.data.objects["Heart"]
    for f in range(109, 158):
        t = st.time(f)
        spins = sum(L._spring(t-b,.5,8) for b in (5,5.5,6))
        L._key(st, heart, t, rotation_euler=(.35+.5*spins,.3*t,.8*spins+.4*t))
    belts = [(1.34,.40,"TWIST ",CREAM,INK,LILAC,.3,((12,-14),(-38,20),(24,34),(-16,12))),
             (1.98,.50,"TWIST ",RED,CREAM,INK,-.2,((-24,18),(30,-26),(-14,-30),(13,-15))),
             (2.8,.62,"TWIST ",LILAC,INK,RED,.14,((30,26),(-20,-34),(36,14),(-25,9)))]
    for i,(r,width,text,out,ink,lining,turn,tilts) in enumerate(belts):
        hub = L._obj(st, "Gimbal")
        b = L.band(st, 4.5, text, FONT, radius=r, width=width, wave=.055, turn=turn, seed=i, mat=out, ink=ink,
                   back=L.finish("Lining",lining,rough=.35,coat=.3))
        b.parent = hub
        for f in range(109, 158):
            t = st.time(f)
            a, c = L.snap(t, tilts[0], [(beat+.035*i,tilt) for beat,tilt in zip((5,5.5,6),tilts[1:])])
            L._key(st, hub, t, rotation_euler=(radians(a),radians(c),0))
    far = L.band(st, 4.5, "TWIST ", FONT, radius=11, width=3.6, wave=.12, turn=-.05, seed=5, mat="33205c", ink="4a2f80",
                 back=L.finish("Far","2e1c54",rough=.6))
    far.parent = L._obj(st, "Tilt")
    far.parent.rotation_euler = (radians(24),radians(-28),0)
    L.fly(st, [(4.5,(.25,-1.75,.45),(0,0,.1),24,"io",-14), (5.05,(.7,-4.3,.75),(0,0,0),28,"out",-6),
               (5.5,(.75,-4.5,.8),(0,0,0),28,"drift",-5), (5.95,(-.5,-6.2,.75),(0,0,0),32,"io",5),
               (6.3,(-.5,-6.0,.72),(0,0,0),32,"drift",4), (6.5,(-.2,-4,.3),(0,0,0),32,"in",-4)], fstop=.4)


def flip(st):
    L.sky(st, 6.5, "ffd9c2", .55, back="1a1322")
    L.light(st, (-5,-3,4), 560, 1.4,4, (1,.95,.88))
    L.light(st, (5,-4,-1), 230, 2,4, (.8,.7,1))
    red, lilac, ink, cream = (L.finish(n,c,rough=.5) for n,c in (("R",RED),("L",LILAC),("I",INK),("C",CREAM)))
    n, m, cell = 18, 10, .5
    w = L.word(st, "FLIP", FONT, height=1.98, weight=.05, tracking=.16)
    word = L.ink_of(w)
    edge = [p for i,p in enumerate(L.motifs(n,m,cell,seed=9,kinds="qh")) if not (2 <= i//m <= n-3 and 2 <= i%m <= m-3)]
    L.wall(st, [(6.5,(0,0),lilac,[(ink,L.motifs(n,m,cell,seed=1,kinds="q"))]),
                (7,(-1.5,.3),cream,[(red,L.motifs(n,m,cell,seed=5,kinds="qh"))]),
                (7.5,(1.6,-.5),ink,[(lilac,L.motifs(n,m,cell,seed=3,kinds="ql"))]),
                (8,(0,0),red,[(ink,edge),(cream,word)])], cols=n, rows=m, cell=cell, body=ink, flip=.4, speed=9)
    ball = L.ball(st, .26)
    path = [(6.42,(-3.05,-1.75,-1.05)), (7,(-1.5,-.3,.3)), (7.24,(.2,-1.9,.5)), (7.5,(1.6,-.3,-.5)), (7.74,(.9,-2,.35)),
            (8,(0,-.3,0)), (8.5,(1.2,-7.5,-.9))]
    for (t,p),nxt in zip(path,[*path[1:],None]):
        near = p[1] == -.3
        L._key(st, ball, t, location=p, scale=(1.18,.66,1.18) if near else (1,1,1))
        if near:
            L._key(st, ball, t+.07, scale=(.95,1.12,.95))
            L._key(st, ball, t-.05, scale=(.95,1.12,.95))
    for c in L._curves(ball):
        for k in c.keyframe_points:
            if c.data_path == "location":
                k.interpolation = 'LINEAR'
    L.fly(st, [(6.5,(-3.9,-2.1,-1.5),(-.9,0,.3),24,"io",-9), (7,(-3.4,-2.9,-1.1),(-.6,0,.2),24,"io",-7),
               (7.5,(2.6,-3.6,-1.3),(.5,0,0),24,"io",6), (8.05,(1.0,-7.3,-.55),(0,0,0),30,"io",0),
               (8.5,(.85,-7.15,-.47),(0,0,0),30,"drift",0), (8.66,(.6,-6.6,-.36),(0,0,0),30,"out",0),
               (9,(.5,-6.4,-.28),(0,0,0),30,"drift",1)])


def rise(st):
    L.sky(st, 9, "b9a4ff", .62, back="c9b6ff")
    sun = L._obj(st, "Sun", bpy.data.lights.new("Sun",'SUN'))
    sun.data.energy, sun.data.color, sun.data.angle = 3.4, (1,.9,.78), .02
    sun.rotation_euler = (radians(38),radians(-40),0)
    w = L.word(st, "RISE", FONT, height=3.3, weight=.05, tracking=.09)
    house = L.facade("House", CREAM, "7a5fd0", floor=.13, bay=.1)
    tower = L.facade("Tower", RED, INK, floor=.13, bay=.1, lit="ffd9a0")
    _, towers = L.skyline(st, w, 8.55, tall=2.4, size=(17,14), block=.62, street=.28, low=(.4,1.25), grow=.45, wave=10,
                          letters_at=9.5, city=house, tower=tower, ground=L.finish("Street","a68cf2",rough=.8), origin=(-3.4,-4), seed=6)
    ball = L.ball(st, .3)
    xs = [ob.location.x for ob in w.letters]
    L.hop(st, ball, [(9.9,(xs[0]-3,-1.5,2.8)), (10.5,(xs[0]-.45,.2,2.8),2.2), (10.75,(xs[1],.2,2.8),.8), (11,(xs[2],.2,2.8),.8),
                     (11.25,(xs[3]-.4,.1,2.8),.8), (11.6,(xs[3]+2,-1,2.8),1)], radius=.3)
    # Every roof gives under the ball.
    for ob, hit in zip(towers, (10.5,10.75,11,11.25)):
        for f in range(round(st.frame(hit)), 277):
            s = st.time(f)-hit
            L._key(st, ob, st.time(f), location=(0,0,-.05-.75*L.exp(-6*s)*L.sin(s*tau_(.42))))
    L.fly(st, [(9,(-1.35,-6.6,.2),(-1.3,0,.62),17,"io",-9), (9.72,(-1.33,-2.75,.24),(-1.25,-.6,1.55),17,"io",5),
               (10.42,(.75,-3.5,12.3),(0,-.02,1),31,"io",0), (10.95,(.35,-3.5,11.9),(0,-.02,1),31,"drift",2),
               (11.12,(.2,-3.35,11.4),(0,0,1),31,"out",4), (11.5,(.1,-3.3,11.2),(0,0,1),31,"drift",6)])


def end(st):
    L.sky(st, 11.5, "ffc6b0", .5)
    L.light(st, (-3,-4,4), 420, 1.6,2, (1,.95,.88), aim=(0,0,0))
    L.light(st, (4,1.6,3), 170, .8,4, (1,.75,.62))
    L.light(st, (0,5,3.6), 260, 5,1, (1,.8,.7), aim=(0,9,1))
    red = L.finish("Set", RED, rough=.85)
    red.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = .15
    L._plate(st, None, "Floor", (0,4,-.05), (120,.1,60), 0, red).rotation_euler.x = pi/2
    L._plate(st, None, "Wall", (0,14,4), (120,.1,30), 0, red)
    cream, ink = L.finish("Cream","fffaf0",rough=.3,glow=.14,coat=.4), L.finish("Ink",INK,rough=.3,coat=.4)
    lilac = L.finish("Lilac",LILAC,rough=.3,coat=.4)
    svg = st.path(".build","stage",st.name,"mark.svg")
    svg.parent.mkdir(exist_ok=True, parents=True)
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><rect x="0" y="34" width="20" height="66" rx="10"/>'
                   '<rect x="30" y="0" width="20" height="100" rx="10"/><rect x="60" y="48" width="20" height="52" rx="10"/></svg>')
    mark = L.logo(st, svg, at=(-1.62,0,.5), height=1, depth=.2, bevel=.05, mat=cream, split=True)
    name = L.word(st, "Pulse", FONT, at=(.72,0,.42), height=.84, depth=.24, bevel=.03, weight=.02, mat=cream)
    x = -1.62-mark.width/2
    tiles, hit = L.dominoes(st, [(1.2,-4.6),(-.6,-3.5),(-3.4,-3.3),(-4.7,-1.7),(-3.6,-.2),(x,0)], 11.72, seconds=1.28, height=.56, thick=.11,
                            wide=.3, gap=.235, mats=[lilac,cream,ink])
    for i,(ob,p) in enumerate(zip(mark.letters,mark.paths)):
        L.rock(st, ob, hit+.06*i, L._bounds(p)[3]/2, angle=(17,13,9)[i], seconds=.85)
    # At the end the mark plays its last two beats.
    for i,ob in enumerate(mark.letters):
        foot = L._bounds(mark.paths[i])[3]/2
        for f in range(round(st.frame(14)), 361):
            s = st.time(f)-14-.05*i
            k = sum(.2*L.sin((s-b)*tau_(.36))*L.exp(-6.5*(s-b)) for b in (0,.5) if s > b)
            L._key(st, ob, st.time(f), location=(ob.location.x,0,foot*(1+k)-.5), scale=(1-k*.4,1,1+k))
    L.perform(st, name, "stand", 13.12, duration=1.88, hold=1.05)
    # The ball knocks the first tile over, and comes back as the dot of the mark.
    ball = L.ball(st, .145)
    dot = (-1.62+mark.width/2+.19,0,.145)
    L.hop(st, ball, [(11.4,(2.1,-5.0,.13)), (11.72,(1.36,-4.68,.3),.25), (12.0,(2.0,-4.9,.13),.1)], radius=.145)
    L.hop(st, ball, [(13.0,(-.2,2.6,1.6)), (13.5,dot,1.5), (13.78,dot,.34), (14,dot,.1)], radius=.145)
    L.fly(st, [(11.5,(2.1,-5.7,.55),(.9,-4.3,.25),30,"io",-5), (11.8,(1.3,-5.7,.6),(.2,-4,.2),30,"io",-4),
               (12.75,(-3.3,-5.0,1.05),(-3.6,-1,.25),30,"io",5), (13.05,(-2.4,-4.6,.75),(-1.9,-.1,.42),34,"io",2),
               (13.7,(.1,-6.75,1.25),(-.1,0,.44),45,"io",0), (15,(.3,-6.35,1.15),(-.1,0,.44),45,"drift",0)], fstop=.5)


ACTS = [(push,0,2.5),(pop,2.5,4.5),(twist,4.5,6.5),(flip,6.5,9),(rise,9,11.5),(end,11.5,15)]


def shot(st, only=None):
    L.trace(st, SAMPLES)
    for build, a, b in ACTS:
        if not only or build.__name__ in only:
            with L.act(st, a, b):
                build(st)
