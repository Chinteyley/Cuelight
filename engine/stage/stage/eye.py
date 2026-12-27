"""Review the evaluated character, with IK, skin, spacing and the camera, without drawing a frame.

    cue-stage <film> <shot> curves     a ranked list, curves.json, curves.png

The limits below come from 80 CC0 clips (Quaternius) against joints of our old films, measured with this
same code. Acting clips: planted feet drift up to 1.3 mm per metre of height, old films 4 to 6. A wrist stays
under 50 degrees unless a hand carries the body. Outside fights arcs turn up to 57 degrees at speed, old films
73 and 77. Nobody pops. A good clip's quiet arm travels .15 of the busy one, the old wave's .12; its hips and head .1, the old .05.
They ask for a second look, they don't forbid.
"""
import json
import math
import subprocess
from itertools import groupby

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector


SLIDE = 3       # mm per metre of height
PAW = 12        # mm per metre the skin sits in a body, where the camera sees it enter
ARM = 6         # the same for the middle of the forearm
WRIST = 55      # degrees off the forearm
DEAD = .13      # travel of one arm against the other, over two seconds
STIFF = .08     # travel of hips and head against the busier arm
KINK, KINK_SPEED = 65, .6  # degrees, heights a second
FROZEN = .01    # heights a second over .9 s
EVEN = .12      # deviation of the speed over .7 s, against its mean

SIDES = {"L": "left", "R": "right"}
FACE = {"Head", "Nose", "Smile", "Mouth", "Tongue", "Eye", "Lid", "Brow", "Ear", "Crown curl", "Pin light"}
DOTS = {"hand.L": "#fb6340", "hand.R": "#178fdb", "head": "#ac66ec", "hips": "#10b396"}


def _norm(v):
    return np.linalg.norm(v, axis=-1)


def _runs(mask):
    for hit, frames in groupby(range(len(mask)), key=mask.__getitem__):
        if hit:
            indices = list(frames)
            yield indices[0], indices[-1] + 1


def _vertices(obj):
    verts = obj.data.vertices
    xyz = np.empty((len(verts), 3), dtype=np.float32)
    verts.foreach_get("co", xyz.ravel())
    world = np.asarray(obj.matrix_world, dtype=np.float32)
    return xyz @ world[:3, :3].T + world[:3, 3]


def _project(matrix, xyz):
    p = xyz @ matrix[:, :3].T + matrix[:, 3]
    return .5 + p[..., :2] * [.5, -.5] / np.maximum(p[..., 3:], 1e-6)


def _mask(points, w, h):
    """Fill scan lines between the outer projected vertices of one mesh part."""
    x, y = np.floor(points * (w, h)).astype(int).T
    keep = (y >= 0) & (y < h)
    left, right = np.full(h, w), np.full(h, -1)
    np.minimum.at(left, y[keep], x[keep])
    np.maximum.at(right, y[keep], x[keep])
    rows = np.flatnonzero(left <= right)
    mask = np.zeros((h, w), bool)
    if len(rows):
        yy = np.arange(rows[0], rows[-1]+1)
        xx = np.arange(w)
        mask[yy] = ((xx >= np.interp(yy, rows, left[rows])[:, None]) &
                    (xx <= np.interp(yy, rows, right[rows])[:, None]))
    return mask


AROUND = [Vector(v) for v in ((1,0,0), (-1,0,0), (0,1,0), (0,-1,0), (0,0,1), (0,0,-1))]


def _within(body, p):
    """Clothes are open shells: near a rim the closest face can't tell in from out. Most ways out must cross the skin."""
    out = 0
    for way in AROUND:
        hit, _, normal, _ = body.ray_cast(p, way)
        out += hit and normal.dot(way) > 0
    return out >= 4


def _inside(points, bodies, skin, seen):
    """How deep points sit in a body, in mm, which one, and whether the camera sees where the limb enters it.

    A paw resting behind a cheek is normal on a plush figure. The line where it goes in, in plain view, isn't.
    """
    def gaps(points, body, low, high):
        world, inverse = body.matrix_world, body.matrix_world.inverted()
        near = points[((points >= low - .03) & (points <= high + .03)).all(1)]
        for vertex in near[::max(1, len(near)//96)]:
            v = Vector(vertex)
            p = inverse @ v
            ok, q, normal, _ = body.closest_point_on_mesh(p)
            if ok:
                inside = (p-q).dot(normal) < 0 and _within(body, p)
                yield (v - world @ q).length * (-1 if inside else 1), v
    deepest, part, where = 0., "", None
    for name, *body in bodies:
        gap = -min((g for g, _ in gaps(points, *body)), default=0)
        if gap > deepest:
            deepest, part, where = gap, name, body
    if deepest < .012:
        return deepest*1000, part, False
    seam = [v for g, v in gaps(skin, *where) if 0 < g < .03]
    return deepest*1000, part, any(seen(v) for v in seam[::max(1, len(seam)//12)])


def _support(scene, graph, ankle, own, origins):
    """How far what a foot stands on has moved since the start, so that riding a van isn't sliding."""
    at, down = ankle.copy(), Vector((0,0,-1))
    for _ in range(6):
        hit, where, _, _, obj, _ = scene.ray_cast(graph, at, down, distance=.4)
        if not hit:
            break
        if obj.original not in own:
            now = obj.matrix_world.normalized()
            return now @ origins.setdefault(obj.name, now.inverted())
        at = where + down*.002
    return Matrix()


def _clear(obj):
    """Haze and light cones are meshes too, but nobody would say they cover a face."""
    return any(n.type.startswith(("VOLUME", "PRINCIPLED_VOLUME", "BSDF_TRANSPARENT", "BSDF_GLASS"))
               for slot in obj.material_slots if slot.material for n in slot.material.node_tree.nodes)


def _sample(scene, rig, own, origins, parts, w, h):
    graph = bpy.context.evaluated_depsgraph_get()
    cam = scene.camera.evaluated_get(graph)
    view = cam.matrix_world.normalized().inverted()
    r = scene.render
    matrix = np.asarray(cam.calc_matrix_camera(graph, x=r.resolution_x, y=r.resolution_y,
                        scale_x=r.pixel_aspect_x, scale_y=r.pixel_aspect_y) @ view)
    actor = rig.evaluated_get(graph)
    bones, world = actor.pose.bones, actor.matrix_world
    def point(name, u=0.):
        b = bones[name]
        return world @ b.head.lerp(b.tail, u)
    p = {key: point(key) for key in ("hips", "chest")}
    p["head"] = point("head", .65)
    for s in SIDES:
        for bone in ("thigh", "foot", "upper_arm", "forearm"):
            p[f"{bone}.{s}"] = point(f"{bone}.{s}")
        p["hand."+s] = point("hand."+s, .35)
        p["toe."+s] = point("foot."+s, 1)
        under = _support(scene, graph, p["foot."+s], own, origins).inverted()
        for bone in ("foot", "toe"):
            p[f"{bone}_on.{s}"] = under @ p[f"{bone}.{s}"]
    uv = {key: _project(matrix, np.asarray(p[key])) for key in DOTS}
    eye = cam.matrix_world.translation
    def blocker(at, slack):
        """What stands between the lens and a point, if anything drawn does."""
        ray = at - eye
        hit, _, _, _, obj, _ = scene.ray_cast(graph, eye, ray.normalized(), distance=ray.length-slack)
        return obj if hit and obj.visible_camera and not obj.hide_render and not _clear(obj) else None
    bodies, limbs, paws = [], {}, {}
    silhouette = np.zeros((h, w), bool)
    masks = {}
    for name, original in parts.items():
        obj = original.evaluated_get(graph)
        if obj.hide_render or not len(obj.data.vertices):
            continue
        xyz = _vertices(obj)
        if name in ("Overalls", "Suit", "Head"):
            bodies.append(("head" if name == "Head" else "belly", obj, xyz.min(0), xyz.max(0)))
        mask = _mask(_project(matrix, xyz), w, h)
        if name.startswith(("Hand.", "Sleeve.")):
            limbs[name], masks[name] = xyz, mask
            if name.startswith("Hand."):
                paws[name[-1]] = obj, xyz
        else:
            silhouette |= mask
    depth, readable, wrist = {}, {}, {}
    for key, xyz in limbs.items():
        kind, side = key.split(".")
        others = bodies
        if kind == "Hand":
            mask = masks[key]
            readable[side] = np.sum(mask & ~silhouette) / max(1, mask.sum())
            # At rest every paw of the cast continues its forearm within a degree.
            start = np.array(world @ bones["hand."+side].head)
            fore, paw = start - p["forearm."+side], xyz.mean(0) - start
            wrist[side] = math.degrees(math.acos(np.clip(fore@paw / (_norm(fore)*_norm(paw)), -1, 1)))
            if side == "L" and "R" in paws:
                obj, skin = paws["R"]
                others = [*bodies, ("the other paw", obj, skin.min(0), skin.max(0))]
            points = xyz
        else:
            # Sleeves fold and rest against the body all the time. It looks wrong once the forearm's own
            # middle is swallowed; the half near the elbow may tuck under the cheek or the armpit.
            elbow, end = np.array(p["forearm."+side]), np.array(world @ bones["hand."+side].head)
            points = np.linspace(elbow + (end-elbow)*.4, end, 5)
        depth[key] = _inside(points, others, xyz, lambda v: not blocker(v, .035))
    for mask in masks.values():
        silhouette |= mask

    face = bones.get("face", {})
    head = bones["head"]
    turn = (world @ head.matrix @ head.bone.matrix_local.inverted()).to_quaternion()
    at = p["head"]
    forward = turn @ Vector((0,-1,0))
    to_cam = (eye-at).normalized()
    # The bear's face maps radians of gaze to the look controls at 3 units/radian.
    x, y = face.get("look_x", 0)/3, face.get("look_y", 0)/3
    gaze = turn @ Vector((math.tan(x), -1, math.tan(y))).normalized()
    miss = math.degrees(gaze.angle(to_cam))
    if miss > 25:
        # Looking near a thing reads as looking at it, a button is smaller than the error of an eye.
        side = gaze.orthogonal().normalized()
        for i in range(9):
            ray = gaze if not i else (gaze + .16*(Quaternion(gaze, i*math.pi/4) @ side)).normalized()
            hit, _, _, _, obj, _ = scene.ray_cast(graph, at + ray*.62, ray, distance=12.)
            if hit and obj.original not in own and obj.dimensions.length < 8:
                miss = 0.
                break
    cover = blocker(at + forward*.7, .02) if forward.dot(to_cam) > .15 else None
    cover = cover.name.split("/")[-1] if cover else ""
    if cover.startswith(("Hand.", "Sleeve.")):
        cover = "a paw"
    elif cover.split(".")[0] in FACE:
        cover = ""
    margin = {k: min(*v, *(1-v)) for k, v in uv.items()}
    # A paw well out of frame is a crop. Half a paw on the border is a mistake.
    edge = min(margin["head"], *(abs(margin["hand."+s]) for s in SIDES))
    return dict(points=p, uv=uv, mask=silhouette, inside=depth, readable=readable,
                fill=silhouette.mean(), edge=edge, face=forward.dot(to_cam), miss=miss, gaze=gaze,
                cover=cover, wrist=wrist,
                hip_rest=(actor.data.bones["hips"].head_local.z-actor.data.bones["foot.L"].head_local.z)*world.to_scale().z,
                expression=np.array([face.get(k, 0) for k in ("blink.L", "blink.R", "big_smile", "look_x", "look_y", "small_o")]))


def _takes(frames):
    """A figure that is somewhere else a frame later was moved behind a cut. Each stretch is judged alone."""
    hips = np.array([f["points"]["hips"] for f in frames])
    size = np.median(_norm(np.array([f["points"]["head"] for f in frames]) - hips))*2.1
    jumps = np.flatnonzero(_norm(np.diff(hips, axis=0)) > .3*size) + 1
    return [t for t in zip([0, *jumps], [*jumps, len(frames)]) if t[1] > t[0]]


def _path(points):
    """Distance covered up to each frame."""
    return np.concatenate([[0], np.cumsum(_norm(np.diff(points, axis=0)))])


def _review(st, name, frames, lead=True, first=0):
    fps, n = st.fps, len(frames)
    p = {k: np.array([f["points"][k] for f in frames]) for k in frames[0]["points"]}
    def series(k):
        return np.array([f[k] for f in frames])
    height = np.median(_norm(p["head"] - p["hips"])) * 2.1
    metrics, notes = {}, []

    def note(kind, score, mask, seconds, text, values=None, side=None):
        """One note for each stretch where mask holds. `values` fills {:.0f} with the stretch's worst."""
        mask = np.asarray(mask).copy()
        for i, j in list(_runs(~mask)):
            if i and j < len(mask) and j-i <= fps*.13:
                mask[i:j] = True
        for i, j in _runs(mask):
            if j-i < fps*seconds:
                continue
            worst = 0 if values is None else float(np.max(values[i:j]))
            notes.append(dict(actor=name, start=round(st.time(first+i+1), 3), end=round(min(st.end, st.time(first+j+1)), 3),
                              score=score, value=round(worst, 1), side=side, text=text, kind=kind))

    # Contacts.
    floor = min(p["foot."+s][:,2].min() for s in SIDES)
    feet = []
    for s, side in SIDES.items():
        foot, toe = p["foot."+s], p["toe."+s]
        feet.append((foot + toe) / 2)
        flat = (foot[:,2] < floor+.009*height) & (toe[:,2] < toe[:,2].min()+.006*height)
        slid, moving = np.zeros(n), np.zeros(n, bool)
        for i, j in _runs(flat):
            if j-i < .16*fps:
                continue
            # A foot may swivel about its heel or its toes.
            drift = min((p[k+s][i:j] for k in ("foot_on.", "toe_on.")), key=lambda v: _norm(v-v[0]).max())
            slid[i:j] = _norm(drift-drift[0]).max()*1000
            step = np.append(_norm(np.diff(drift, axis=0)), 0)
            moving[i:j] = step > .15*step.max()
        metrics[side+"_slide_mm"] = slid.max()
        note("slide", 9, moving & (slid > SLIDE*height), 0, "{side} planted foot slides {value:.0f} mm", slid, side)
        for mesh, part, limit in (("Hand.", "paw", PAW), ("Sleeve.", "forearm", ARM)):
            depths = [f["inside"].get(mesh+s, (0, "", False)) for f in frames]
            mm = np.array([d if visible else 0 for d, _, visible in depths])
            metrics[f"{side}_{part}_inside_mm"] = max(d for d, *_ in depths)
            metrics[f"{side}_{part}_inside_seen_mm"] = mm.max()
            for body in {d[1] for d in depths if d[1]}:
                here = np.array([d[1] == body for d in depths])
                note("inside", 10+mm.max()/100, here & (mm > limit*height), 0, "{side} "+part+" {value:.0f} mm inside "+body, mm*here, side)
        bend = np.array([f["wrist"].get(s, 0) for f in frames])
        metrics[side+"_wrist_deg"] = bend.max()
        note("wrist", 9.5, bend > WRIST, .08, "{side} paw {value:.0f}° off its forearm", bend, side)

    # Approximate the support polygon by the segment between insteps plus a sole radius.
    a, b = feet
    com = .45*p["hips"] + .25*p["chest"] + .30*p["head"]
    ab, ac = (b-a)[:,:2], (com-a)[:,:2]
    t = ((ac*ab).sum(1) / np.maximum((ab*ab).sum(1), 1e-8)).clip(0, 1)
    outside = _norm(ac - t[:,None]*ab) - .085*height
    standing = (np.maximum(p["foot.L"][:,2], p["foot.R"][:,2]) < floor+.006*height) & (p["hips"][:,2]-floor > .7*series("hip_rest"))
    metrics["outside_mm"] = np.maximum(0, outside*standing).max()*1000
    note("balance", 7, standing & (outside > .012*height), .25, "weight {value:.0f} mm outside the feet", outside*1000)

    # What the camera gets.
    fill, edge, face, miss = map(series, ("fill", "edge", "face", "miss"))
    read = np.array([max(f["readable"].values(), default=1.) for f in frames])
    metrics.update(frame_share=np.median(fill), edge_margin=edge.min(), readable_paw=np.mean(read > .25),
                   face_hidden=np.mean(face < .15), gaze_miss_deg=np.median(miss))
    if lead:
        travel = np.gradient(p["hips"], axis=0)*fps/height if n > 1 else np.zeros((n, 3))
        speed = _norm(travel)
        ahead = (speed > .15) & ((travel*series("gaze")).sum(1) > .75*speed)
        note("small", 4, fill < .055, .6, "small figure, under {value:.1f}% of the frame", fill*100)
        note("paws lost", 5, read < .25, .8, "both paws lost against the body")
        note("face", 6, face < .15, .6, "face turned away from the camera")
        note("gaze", 3, (miss > 25) & (face >= .15) & ~ahead, 1, "eyes on nothing, {value:.0f}° off the lens", miss)
        note("edge", 6, (edge < .035) & (fill < .5), .2, "head or a paw cut by the frame edge")
        covers = series("cover")
        for thing in set(covers) - {""}:
            note("covered", 6, covers == thing, .4, f"face covered by {thing}")
    if n < 3:
        return metrics, notes

    # Acting. Arms are judged from the shoulder, so a walk doesn't count as a gesture.
    across = p["upper_arm.L"] - p["upper_arm.R"]
    yaw = np.arctan2(across[:,1], across[:,0])
    arms = []
    for s in SIDES:
        x, y, z = ((p["hand."+s] - p["upper_arm."+s]) / height).T
        arms.append(np.stack([x*np.cos(yaw)+y*np.sin(yaw), y*np.cos(yaw)-x*np.sin(yaw), z], axis=1))
    w = min(n-1, round(2*fps))
    arm = np.array([(q := _path(v))[w:]-q[:-w] for v in arms])
    body = sum((q := _path(p[k]/height))[w:]-q[:-w] for k in ("hips", "head"))
    ratio = arm.min(0) / np.maximum(arm.max(0), 1e-6)
    metrics.update(arm_travel_ratio=ratio.min(), body_travel_ratio=(body/np.maximum(arm.max(0), .24)).min())
    def spread(windows):
        out = np.zeros(n, bool)
        for i in np.flatnonzero(windows):
            out[i:i+w+1] = True
        return out
    if n > .65*fps:
        for k, side in enumerate(SIDES.values()):
            note("dead arm", 8, spread((arm.max(0) > .24) & (arm.argmin(0) == k) & (ratio < DEAD)), 0,
                 "{side} arm dead while the other acts", side=side)
        note("dead body", 8, spread((arm.max(0) > .5) & (body < STIFF*arm.max(0))), 0, "only the arms act, hips and head are still")
    twin = _norm(arms[0]*[-1,1,1]-arms[1])
    moving = np.minimum(*(np.append(_norm(np.diff(v, axis=0)), 0) for v in arms))*fps
    window = min(n, round(.65*fps))
    busy = np.convolve(moving, np.ones(window)/window, "same") > .15
    metrics["twinned"] = np.mean((twin < .025) & busy)
    note("twins", 6, (twin < .025) & busy, .5, "arms mirror each other")
    def bank(v):
        return np.degrees(np.arctan2(v[:,2], _norm(v[:,:2])))
    hip, shoulder = bank(p["thigh.L"]-p["thigh.R"]), bank(across)
    metrics["opposition"] = np.mean((hip*shoulder < 0) & (abs(hip-shoulder) > 2))
    metrics["hip_shoulder_deg"] = abs(hip-shoulder).max()
    if n >= 1.25*fps and arm.max() > .35:
        note("parallel", 4, np.full(n, abs(hip-shoulder).max() < 1), 0, "hips and shoulders never oppose")

    # Spacing and arcs.
    speed, kinks, pops = np.zeros(n-1), 0, 0
    for key, label in zip(DOTS, ("left paw", "right paw", "head", "hips")):
        delta = np.diff(p[key], axis=0)/height
        step = _norm(delta)
        speed = np.maximum(speed, step*fps)
        if n < 6:
            continue
        cos = (delta[:-1]*delta[1:]).sum(1)/np.maximum(step[:-1]*step[1:], 1e-9)
        # A reversal is fine if it slows down first. A corner taken at speed isn't.
        near = np.max([np.pad(step, 3)[i:i+n-1] for i in range(7)], axis=0)
        slowest = np.minimum(step[:-1], step[1:])
        fast = (slowest*fps > KINK_SPEED) & (slowest > .5*np.minimum(near[:-1], near[1:]))
        kink = np.pad(np.degrees(np.arccos(cos.clip(-1, 1)))*fast, 1)
        pop = np.pad(step[1:-1] - 3*np.maximum(step[:-2], step[2:]), 1)
        kinks, pops = max(kinks, kink.max()), max(pops, pop.max())
        note("arc", 7, kink > KINK, 0, label+" arc breaks by {value:.0f}°", kink)
        note("pop", 8, pop > .065, 0, label+" pops {value:.0f} mm in one frame", step*height*1000)
    metrics.update(kink_deg=kinks, pop=pops)
    alive = np.maximum(speed, _norm(np.diff(series("expression"), axis=0))*fps*.05)
    held = speed < .09
    length = round(.9*fps)
    if len(alive) >= length:
        still = np.lib.stride_tricks.sliding_window_view(alive, length).mean(1)
        metrics["stillest_heights_s"] = still.min()
        frozen = np.zeros(n, bool)
        for i in np.flatnonzero(still < FROZEN):
            frozen[i:i+length+1] = True
        note("frozen", 6, frozen, 0, "frozen, not even a breath")
    metrics.update(held=held.mean(), peak_heights_s=speed.max())
    # Acting in place wants a drawing the eye can rest on.
    unsettled = np.ones(n, bool)
    for i, j in _runs(held):
        if j-i >= .09*fps:
            unsettled[i:j+1] = False
    far = _norm(p["hips"][-1]-p["hips"][0]) > .3*height
    if speed.max() > .2 and not far:
        note("restless", 4, unsettled, 2.5, "no pose settles")
    length = round(.7*fps)
    if len(speed) >= length and not far:
        windows = np.lib.stride_tricks.sliding_window_view(speed, length)
        cv = windows.std(1) / np.maximum(windows.mean(1), 1e-6)
        metrics["evenest_cv"] = cv[windows.mean(1) > .12].min(initial=1)
        even = np.zeros(n, bool)
        for i in np.flatnonzero((windows.mean(1) > .12) & (cv < EVEN)):
            even[i:i+length+1] = True
        note("even", 5, even, 0, "even spacing, floats")
    return {k: round(float(v), 4) for k, v in metrics.items()}, notes


def _say(note, side=None, value=None):
    """The words of a note, for one side or both."""
    text = note["text"].format(side=side or note["side"], value=value or note["value"])
    if text.startswith("both"):
        for one, many in ((" paw ", " paws "), ("orearm ", "orearms "), (" arm ", " arms "), (" foot slides", " feet slide"), ("its forearm", "their forearms")):
            text = text.replace(one, many)
    return text


def _merge(notes):
    """Both sides doing the same thing at the same time is one problem."""
    out = []
    for m in sorted(notes, key=lambda m: -m["score"]):
        twin = next((o for o in out if (o["text"], o["actor"]) == (m["text"], m["actor"])
                     and m["side"] and o["side"] not in (m["side"], "both")
                     and min(o["end"], m["end"]) - max(o["start"], m["start"]) > .5*(m["end"]-m["start"])), None)
        if twin:
            twin.update(side="both", start=min(twin["start"], m["start"]), end=max(twin["end"], m["end"]),
                        value=max(twin["value"], m["value"]))
        else:
            out.append(dict(m))
    for m in out:
        m["message"] = _say(m)
    return out


def _when(m):
    return f"{m['start']:.2f}" if m["end"]-m["start"] < .13 else f"{m['start']:.1f}-{m['end']:.1f}"


def _lines(notes, names):
    """One line for each kind of fault: the worst, then when else it happens."""
    kinds = {}
    for m in notes:
        kinds.setdefault((m["actor"], m["kind"]), []).append(m)
    for (actor, _), same in kinds.items():
        worst, *rest = sorted(same, key=lambda m: -m["value"])
        times = [m for m in sorted(rest, key=lambda m: m["start"]) if m["start"] > worst["end"] or m["end"] < worst["start"]]
        times = list(dict.fromkeys(map(_when, times)))
        also = f"  (also {', '.join(times[:3])}{f' and {len(times)-3} more' if len(times) > 3 else ''})" if times else ""
        yield f"{_when(worst)} s  " + (actor+"  " if names > 1 else "") + worst["message"] + also


def _strip(rows, path, notes):
    """Silhouettes with one dot per frame on each arc, and the faults under them on the same clock."""
    width, height, columns = 224, 264, 6
    count = min(18, max(6, round(max(map(len, rows.values()))/18/columns)*columns))
    commands, y = ["font '/System/Library/Fonts/Helvetica.ttc' font-size 15"], 0
    def words(x, y, text, col="#20283a"):
        clean = text.replace("'", "").replace("%", "%%")
        commands.append(f"fill '{col}' stroke none text {x:.0f},{y:.0f} '{clean}'")
    for name, frames in rows.items():
        words(12, y+22, name)
        for j, (key, col) in enumerate(DOTS.items()):
            words(850+j*125, y+22, key, col)
        y += 30
        for cell, group in enumerate(np.array_split(np.arange(len(frames)), count)):
            if not len(group):
                continue
            frame = frames[group[len(group)//2]]
            h, w = frame["mask"].shape
            ox, oy = cell % columns*width + (width-w)//2, y + cell//columns*height
            commands.append(f"fill '#e8ecf2' stroke none rectangle {ox},{oy} {ox+w},{oy+h}")
            commands.append("fill '#273041'")
            for yy, line in enumerate(frame["mask"]):
                for i, j in _runs(line):
                    commands.append(f"rectangle {ox+i},{oy+yy} {ox+j-1},{oy+yy}")
            words(ox, oy+h+13, f"{frame['time']:.2f} s")
            for key, col in DOTS.items():
                dots = np.array([frames[i]["uv"][key] for i in group])
                dots = dots[((dots > 0) & (dots < 1)).all(1)]*(w, h) + (ox, oy)
                if len(dots) > 1:
                    commands.append(f"fill none stroke '{col}' polyline " + " ".join(f"{u:.1f},{v:.1f}" for u, v in dots))
                commands.append(f"fill '{col}' stroke none")
                commands += [f"circle {u:.1f},{v:.1f} {u+2:.1f},{v:.1f}" for u, v in dots]
        y += math.ceil(count/columns)*height
        start, end = frames[0]["time"], frames[-1]["time"]
        scale = (width*columns-24)/max(.001, end-start)
        for m in [m for m in notes if m["actor"] == name][:8]:
            x = 12 + (m["start"]-start)*scale
            to = max(x+3, 12 + min(m["end"]-start, end-start)*scale)
            commands.append(f"fill '#e5484d' stroke none rectangle {x:.0f},{y} {to:.0f},{y+4}")
            words(min(x, width*columns-380), y+19, f"{_when(m)} s  {m['message']}")
            y += 27
        y += 12
    subprocess.run(["magick", "-size", f"{width*columns}x{y}", "xc:white", "-draw", "@-", str(path)],
                   input="\n".join(commands), text=True, check=True)


def review(st, out):
    actors = {}
    for rig in st.scene.objects:
        if rig.type != "ARMATURE" or "hand.L" not in rig.pose.bones:
            continue
        parts = {}
        for obj in rig.children_recursive:
            name = obj.name.split("/")[-1]
            if name[-4:-3] == "." and name[-3:].isdigit():
                name = name[:-4]
            if obj.type == "MESH" and name.startswith(("Hand.", "Sleeve.", "Head", "Overalls", "Suit", "Ear.", "Crown")):
                parts[name] = obj
        actors[rig] = parts
    if not actors:
        raise SystemExit("curves needs a character with a Stage rig")
    aspect = st.size[0]/st.size[1]
    h = round(min(250,216/aspect))
    rows = {a.name: [] for a in actors}
    origins = {}
    for f in range(1, st.scene.frame_end+1):
        st.scene.frame_set(f)
        for actor, parts in actors.items():
            sample = _sample(st.scene, actor, {actor, *actor.children_recursive}, origins, parts, round(h*aspect), h)
            sample["time"] = st.time(f)
            rows[actor.name].append(sample)
    # Extras in a crowd are judged for how they move, only the biggest figure for how it's framed.
    size = {name: np.median([f["fill"] for f in frames]) for name, frames in rows.items()}
    report, issues = {}, []
    for name, frames in rows.items():
        report[name] = []
        for i, j in _takes(frames):
            metrics, notes = _review(st, name, frames[i:j], size[name] == max(size.values()), i)
            report[name].append({"from": round(st.time(i+1), 3), "to": round(st.time(j+1), 3)} | metrics)
            issues += _merge(notes)
    issues.sort(key=lambda m: -m["score"])
    plain = [{k: m[k] for k in ("actor", "kind", "start", "end", "score", "value", "message")} for m in issues]
    (out/"curves.json").write_text(json.dumps(dict(fps=st.fps, actors=report, issues=plain), indent=2)+"\n")
    _strip(rows, out/"curves.png", issues)
    lines = list(_lines(issues, len(rows)))
    print(f"{st.name}: {len(lines)} to look at, {out/'curves.png'}" if lines else f"{st.name}: clean")
    for line in lines[:8]:
        print("  "+line)
    if len(lines) > 8:
        print(f"  {len(lines)-8} more in curves.json")
