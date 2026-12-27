"""What our old films did: a paw through the bib, then on a broken wrist, a dead arm, skating feet, a frozen pose."""
from math import radians
from mathutils import Quaternion
from stage import lens, look

FROM, TO = 0, 3


def shot(st):
    a = st.actor("hero")
    a._clear = lambda point, radius=0: point  # the actor would keep the paw out of the belly
    a.key(0, {"hand_r": (-.62, -.05, -.22)})
    a.key(.8, {"place": (.16, 0), "hand_r": (-.24, -.29, -.07)}, "linear")
    a.key(1.3, {"hand_r": (-.16, -.31, -.08)}, "linear")
    a.key(1.38, {"hand_r": (-.73, -.05, .25)}, "linear")

    def snap_wrist():  # and its wrist within nature
        hand = a.bones["hand.R"]
        for frame in range(round(st.frame(1.6)), st.scene.frame_end + 1):
            hand.rotation_quaternion = Quaternion((1, 0, 0), radians(85))
            hand.keyframe_insert("rotation_quaternion", frame=frame)

    st.later(snap_wrist, 15)
    lens.shot(st, (0, 0, 0), "wide", height=2)
    look.light(st, "candy")
