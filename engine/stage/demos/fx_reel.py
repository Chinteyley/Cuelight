"""Lucky Star. Twelve one-second cuts in the same candy-coloured amphitheatre."""
from math import pi
from stage import fx
from fx_set import studio, move, sky

FROM, TO = 0, 12
SIZE, SAMPLES = (1080,1080), 12


def shot(st):
    f = studio(st,"3262af")
    st.scene.render.motion_blur_shutter = .22
    sky(f,4.8)
    for r,z,c in ((2.46,-.12,"ff505b"),(2.31,-.05,"ffd953"),(2.19,0,"ff97ae")):
        f.part(fx._lathe([(r-.07,-.22),(r,-.17),(r,z-.04),(r-.02,z),(r-.07,z)],96),c,
               pos=(0,0,.22))
    hero = f.make("Lucky")
    f.part("star","ffc613",parent=hero,rough=.27).rotation_euler = (pi/2,-pi/10,0)
    for sign in (-1,1):
        eye = f.part("ball","381433",parent=hero,pos=(.205*sign,-.205,.047),scale=(.071,.053,.105))
        f.part("ball","fff8eb",parent=eye,pos=(-.28,-.92,.4),scale=.22,glow=1)
        f.part("ball","ff693c",parent=hero,pos=(.342*sign,-.201,-.071),scale=(.083,.024,.049))
    f.line([(-.089,-.215,-.066),(0,-.226,-.126),(.089,-.215,-.066)],.024,"4b1924",parent=hero)
    floor=(0,0,.225)
    middle=(0,0,1.2)
    def pose(t,x=0,z=1.21,r=.72,tilt=0,turn=0,squish=1):
        fx._key(hero,st.frame(t),location=(x,-.26,z),scale=(r/squish,r,r*squish),
                rotation_euler=(0,tilt,turn))

    # Hero takes the hit and rockets back up.
    pose(0,z=2.48,tilt=-.47)
    pose(.19,z=.87)
    pose(.235,z=.69,squish=.71)
    pose(.41,z=1.44,squish=1.17,tilt=.19)
    pose(.77,z=1.2,tilt=-.12)
    pose(.98,z=1.27)
    fx.dust(st,.19,place=floor,duration=.82)
    fx.crack(st,.19,place=floor,duration=.77)
    fx.shockwave(st,.19,place=floor)
    fx.speed_lines(st,.2,place=middle,size=.87)
    # Two banks of twisting paper.
    fx.confetti(st,.84,amount=105,duration=1.42)
    fx.stars(st,1.17,place=middle,size=.86,duration=.83)
    pose(1.34,z=1.57,r=.88,tilt=.28,turn=.42)
    pose(1.76,z=1.14,r=.74,tilt=-.24)
    pose(1.96,z=.92,r=.72)
    # Lift, then dive.
    fx.balloons(st,1.76,amount=17,duration=1.56,place=(0,1.12,0))
    pose(2.36,z=1.74,tilt=.32,turn=.71)
    pose(2.85,z=2.39,r=.47,tilt=-.21)
    pose(3.04,z=1.19,r=.51,tilt=.12)
    pose(3.13,z=.38,r=.28,squish=.6)
    pose(3.44,z=1.54,r=.72,squish=1.05,tilt=.24)
    pose(3.91,z=1.86,tilt=-.28)
    fx.splash(st,3.1,place=floor,size=1.16)
    # Into a wall of presents.
    fx.parcels(st,3.87,amount=19,place=floor,duration=1.27)
    pose(4.31,x=-.63,z=1.27,r=.49,turn=.74)
    pose(4.87,x=.33,z=1.3,r=.65,tilt=.49)
    pose(5,x=0,r=0)
    wall = fx.shatter(st,5.06,amount=48,place=floor,duration=.93)
    city = fx.city(st,6,place=floor,duration=.99)
    for obj,second in ((wall,5),(city,6)):
        for tick,k in ((-1,0),(0,1),(23,1),(24,0)):
            fx._key(obj,st.frame(second)+tick,scale=k)
    # Thunder, a blast, and the star is reborn.
    pose(6.11,r=0)
    pose(6.54,z=2.54,r=.49,tilt=-.13)
    pose(6.96,z=2.24,r=.37,tilt=.22)
    pose(7,z=.87,r=.54)
    fx.rain(st,6.92,place=floor,amount=58,duration=1.19)
    fx.lightning(st,7.24,place=floor,duration=.71)
    fx.sparks(st,7.48,place=middle)
    pose(7.56,z=.83,r=.62,squish=.84)
    pose(8,z=1.2,r=.21)
    fx.explosion(st,8,place=(0,0,.76),size=1.27)
    fx.smoke(st,8.26,place=middle,duration=.85)
    pose(8.19,r=0)
    pose(8.74,r=0)
    pose(9,z=.88,r=.51)
    fx.swirl(st,8.91,place=floor,duration=1.1)
    pose(9.64,z=1.76,r=.73,tilt=.26,turn=2*pi)
    pose(9.92,z=1.74,r=.65,turn=2*pi)
    # Dash, become a shower of gold.
    pose(10.14,x=-1.17,z=1.54,r=.4,tilt=-.44,turn=2*pi)
    pose(10.29,x=-.34,z=.64,r=.42,tilt=-.12,turn=2*pi)
    pose(10.49,x=1.19,z=1.55,r=.48,tilt=.6,turn=2*pi)
    pose(10.61,x=.54,z=2.29,r=.39,tilt=.34,turn=2*pi)
    pose(10.79,x=-.66,z=1.48,r=.54,tilt=-.23,turn=2*pi)
    pose(10.97,z=1.4,r=.77,turn=2*pi)
    fx.trail(st,10,target=hero,amount=4,palette=fx.GOLD,place=(0,.24,0))
    fx.coins(st,10.83,amount=108,height=2.51,duration=1.62,place=floor,onto=hero.children[0])
    pose(11.46,z=1.41,r=.64,tilt=.16,turn=2*pi)
    pose(11.94,z=1.31,r=.84,tilt=-.21,turn=2*pi)
    for second in range(12):
        sign = (-1)**second
        height = 3.33 if second in (0,5,6,11) else 1.86
        for dt, distance in ((0,4.72),(23/24,4.04)):
            move(st,second+dt,(sign*(1.1-dt*1.55),-distance,height-.54*dt),
                 (0,0,1.36 if second in (2,6,7) else 1.16),42,.09*sign*(1-dt*2))
