"""sheet 12 compares one pose. See look_turntable for the rotation."""
from stage import lens, look

FROM, TO = 0, 6


def shot(st, turn=False):
    a = st.actor("hero", turn=10)
    a.key(0, dict(tilt=-7, head=-6, hand_l=(.71,-.19,.24), hand_r=(-.56,-.1,-.25),
                  face={"big_smile":.62,"blush":.74}))
    if turn:
        a.key(TO, {"turn":370}, arrive="linear")
    look.quality(st, "final")
    lens.shot(st, a, angle=5, lens=65)
    for i, name in enumerate(look.PLANS):
        before = set(st.scene.objects)
        parts = look.light(st, name, a)
        start, end = st.frame(i/2), st.frame((i+1)/2)
        bg = st.scene.world.node_tree.nodes["Background"].inputs["Color"]
        for f in (start,end-1):
            bg.keyframe_insert("default_value", frame=f)
        items = set(st.scene.objects)-before
        grade = parts["grade"]
        for f, on in ((start-1,False),(start,True),(end,False)):
            for obj in items:
                obj.hide_render = not on
                obj.keyframe_insert("hide_render",frame=f)
            grade.enable_for_render = on
            grade.keyframe_insert("enable_for_render",frame=f)
