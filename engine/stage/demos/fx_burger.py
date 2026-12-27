"""A short order."""
from math import cos, sin, tau
from stage import fx
from fx_set import studio, move

FROM, TO = 0, 4
SIZE, SAMPLES = (1080,1080), 24


def shot(st):
    f = studio(st, "f09730")
    f.part("box", "f79428", pos=(0,4,4),scale=(15,.15,7),glow=.32)
    for i in range(-12,13):
        f.part("box", "ffb33b", pos=(1.2*i,3.8,3),scale=(.3,.02,7),glow=.25).rotation_euler.y=.24
    f.part(fx._lathe([(.53,0),(1.27,.012),(1.56,.123),(1.59,.174),(1.55,.207),(1.37,.17),
                      (1.18,.106),(.72,.106)],96), "fff7df")
    for i in range(42):
        a=tau*i/42
        f.part("box","e63c2a",pos=(1.484*cos(a),1.484*sin(a),.198),scale=(.056,.051,.009)).rotation_euler=(0,-.24,a)
    fx.burger(st, 0, place=(0,0,.106))
    move(st,0,(-2,-3.24,3.62),(0,0,1.09),45,-.16)
    move(st,.54,(-1.45,-3.17,1.73),(0,0,.57),50,-.07)
    move(st,1.26,(0,-3.77,1.01),(0,0,.86),50,.04)
    move(st,2.35,(1.7,-3.26,1.52),(0,0,1.05),48,.09)
    move(st,2.82,(1.29,-3.99,1.45),(0,0,.98),44,.025)
    move(st,2.93,(1.19,-4,1.36),(0,0,.86),44,.013)
    move(st,4,(-.56,-4.13,1.93),(0,0,1.04),48,-.045)
