"""Cameras for Stage. Angles in degrees from the front (-Y), positive side towards +X.

    c = shot(st, bear, "full", angle=-6, side=20, lens=48, x=1/3)
    c.push(0, 1, 1.35).orbit(0, 1, -30).shake(.8)
    cut(st, 1, bear, size="medium", side=-40).pull(1, 1.5, prop, bear)

Times are film cues or seconds. Moves compose, distances are in metres, zoom and
push are magnifications. Coordinates x and y run from bottom left to top right.
An actor is framed from the feet, a mesh from its centre, a point from the floor
(pass height for a point or a custom rig). .camera is a Blender object. Film
moves bake after acting, with a frame of handles either side of each edit.
"""
from math import cos, sin, radians, exp, pi
import bpy
from mathutils import Vector, Quaternion


# Frame height in subject heights, centre of interest, its screen height.
_SIZES = {"wide": (2.65, .5, .42), "poster": (1.5, .5, .47), "full": (1.29, .5, .49),
          "medium": (.94, .69, .58), "close": (.69, .71, .55),
          "detail": (.39, .71, .56)}


def _object(subject):
    return getattr(subject, "rig", subject)


def _root(obj):
    if obj.type == 'ARMATURE':
        return obj.pose.bones.get("root")


def _point(subject, eyes=False):
    obj = _object(subject)
    if not isinstance(obj, bpy.types.Object):
        return Vector(obj)
    if eyes and obj.type == 'ARMATURE' and 'eye.L' in obj.pose.bones:
        bones = obj.pose.bones
        return obj.matrix_world @ ((bones["eye.L"].tail + bones["eye.R"].tail) / 2)
    root = _root(obj)
    return obj.matrix_world @ root.head if root else obj.matrix_world.translation.copy()


def height(subject):
    """Rest height, independent of animated squash and strides."""
    obj = _object(subject)
    if not isinstance(obj, bpy.types.Object):
        return 2.
    if obj.type == 'ARMATURE' and 'eye.L' in obj.data.bones:
        return obj.data.bones['eye.L'].tail_local.z * obj.scale.z / .708
    bpy.context.view_layer.update()
    return obj.dimensions.z or 2.


def _spline(points, t):
    v = min(t, 1 - 1e-9) * (len(points) - 1)
    i, u = int(v), v - int(v)
    a, b, c, d = (points[min(max(k, 0), len(points)-1)] for k in range(i-1, i+3))
    return b + .5*u*((c-a) + u*((2*a-5*b+4*c-d) + u*(3*b-3*c+d-a)))


def _base(subject, h):
    obj = _object(subject)
    origin = _point(obj)
    if isinstance(obj, bpy.types.Object) and obj.type != 'ARMATURE':
        origin.z -= h/2
    return origin


def _projection(cam, base, height):
    """Projected centre and height in sensor heights, including camera shift."""
    def screen(z):
        v = cam.rotation_euler.to_quaternion().inverted() @ (base+Vector((0,0,z))-cam.location)
        return v.xy*(-cam.data.lens/(36*v.z))
    bottom, top = screen(0), screen(height)
    center = (top+bottom)*.5 - Vector((cam.data.shift_x, cam.data.shift_y))
    return center, top.y-bottom.y


class Shot:
    def __init__(self, st, subject, size, angle, side, lens, x, y, h, aperture):
        self.st, self.subject, self.h = st, subject, h or height(subject)
        self.start, self.end = st.scene.frame_start, st.scene.frame_end
        self.field, self.center, default_y = _SIZES[size]
        self.angle, self.side, self.mm = angle, side, lens
        self.x, self.y = x, default_y if y is None else y
        self.moves, self.lag, self.match = [], 0, None
        data = bpy.data.cameras.new(size)
        data.sensor_fit, data.sensor_height = 'VERTICAL', 36
        data.clip_start = .01
        data.dof.use_dof = bool(aperture)
        if aperture:
            data.dof.aperture_fstop = aperture
            data.dof.aperture_blades = 8
        self.camera = st.link(bpy.data.objects.new(size, data))
        st.later(self._bake, 55)

    def _move(self, kind, start, end, amount):
        a, b = self.st.at(start), self.st.at(end)
        if b <= a:
            raise ValueError(f"{kind} must end after it starts")
        self.moves.append((kind, a, b, amount))
        return self

    def push(self, a, b, scale=1.5):
        return self._move('push', a, b, scale)

    def crane(self, a, b, rise=1):
        return self._move('crane', a, b, rise)

    def orbit(self, a, b, degrees=90):
        return self._move('orbit', a, b, degrees)

    def dolly_zoom(self, a, b, lens=28):
        return self._move('dolly', a, b, lens)

    def whip(self, a, b, degrees=80):
        return self._move('whip', a, b, degrees)

    def track(self, a, b, offset):
        """Truck by a world vector in addition to following the subject."""
        return self._move('track', a, b, Vector(offset))

    def follow(self, delay=.14):
        """Lag in seconds. Zero rides exactly alongside the performer."""
        self.lag = delay
        return self

    def handheld(self, a, b, strength=1):
        return self._move('hand', a, b, strength)

    def crash(self, a, b, scale=2):
        return self._move('crash', a, b, scale)

    def fly(self, a, b, points):
        return self._move('fly', a, b, list(map(Vector, points)))

    def pull(self, a, b, source, target):
        """Rack focus between objects, world points or distances in metres."""
        self.camera.data.dof.use_dof = True
        return self._move('pull', a, b, (source, target))

    def shake(self, at, strength=1, duration=.35):
        return self._move('shake', at, self.st.at(at)+duration, strength)

    def _bake(self):
        s, cam, h = self.st.scene, self.camera, self.h
        data = cam.data
        obj = _object(self.subject)
        last, smooth, follow = s.frame_current, None, None
        zoom, shift = 1., Vector((0., 0.))
        if self.match:
            s.frame_set(self.start-1)
            old = self.match
            outgoing, span = _projection(old.camera, _base(old.subject, old.h), old.h)
        for f in range(self.start if self.match else self.start-1, self.end+2):
            s.frame_set(f)
            t = self.st.time(f)
            origin = _base(obj, h)
            if smooth is None:
                smooth, follow = origin.copy(), origin.copy()
            # Two exponential stages give a soft stop without overshooting.
            k = 1-exp(-2/(self.lag*self.st.fps)) if self.lag else 1.
            smooth = smooth.lerp(origin, k)
            follow = follow.lerp(smooth, k)
            aim = follow + Vector((0, 0, self.center*h))
            eye = _point(obj, True) if isinstance(obj, bpy.types.Object) else aim
            side, pitch = radians(self.side), radians(self.angle)
            mm = distance = self.mm
            rise = pan = roll = 0.
            route = focus = None
            for kind, a, b, value in self.moves:
                u = min(1., max(0., (t-a)/(b-a)))
                ease = u*u*(3-2*u)
                if kind == 'orbit':
                    side += radians(value)*ease
                elif kind == 'push':
                    distance /= value**ease
                elif kind == 'crane':
                    rise += value*ease
                elif kind == 'dolly':
                    ratio = (value/self.mm)**ease
                    mm *= ratio
                    distance *= ratio
                elif kind == 'crash':
                    mm *= 1 + (value-1)*(1 + (u-1)**2*(2.7*u-1))
                elif kind == 'whip':
                    pan += radians(value)*ease
                elif kind == 'track':
                    aim += value*ease
                elif kind == 'fly':
                    route = _spline(value, ease)
                elif kind == 'pull' and (t >= a or focus is None):
                    focus = (*value, ease)
                elif kind == 'hand':
                    w = sin(pi*u)*value
                    aim += h*w*Vector((.011*sin(5*t), .006*sin(4*t), .009*cos(6*t)))
                    roll += w*(.009*sin(4*t)+.002*sin(17*t))
                elif kind == 'shake' and a <= t < b:
                    w = value*exp(-4*u)*(1-u)
                    aim += h*w*Vector((.026*sin(33*u), 0, .045*cos(26*u)))
                    roll += .044*w*cos(23*u)
            axis = Vector((sin(side)*cos(pitch), -cos(side)*cos(pitch), sin(pitch)))
            cam.location = route if route is not None else aim + axis*(h*self.field*distance/36)
            cam.location.z += rise
            forward = (aim-cam.location).normalized()
            q = Quaternion((0,0,1), pan) @ forward.to_track_quat('-Z','Y') @ Quaternion((0,0,1), roll)
            cam.rotation_euler = q.to_euler('XYZ', cam.rotation_euler)
            data.lens = mm
            data.shift_x = (.5-self.x)*self.st.size[0]/self.st.size[1]
            data.shift_y = .5-self.y
            if self.match and f == self.start:
                zoom = span/_projection(cam, origin, h)[1]
                data.lens *= zoom
                shift = _projection(cam, origin, h)[0]-outgoing
                data.lens = mm
            data.lens *= zoom
            data.shift_x += shift.x
            data.shift_y += shift.y

            def depth(target):
                if isinstance(target, (float, int)):
                    return target
                return (_point(target, True)-cam.location).dot(forward)
            data.dof.focus_distance = max(.01, depth(eye))
            if focus:
                near, far, u = focus
                data.dof.focus_distance = max(.01, depth(near)*(1-u)+depth(far)*u)
            for block, paths in ((cam, ('location','rotation_euler')),
                                 (data, ('lens','dof.focus_distance'))):
                for path in paths:
                    block.keyframe_insert(path, frame=f)
        s.frame_set(last)


def shot(st, subject, size="full", angle=0, side=0, lens=55, *, x=.5, y=None,
         height=None, aperture=5.6):
    """Start the first camera. Set aperture=None to disable depth of field."""
    cam = Shot(st, subject, size, angle, side, lens, x, y, height, aperture)
    st.scene.camera = cam.camera
    st._shot = cam
    return cam


def cut(st, t, subject=None, *, match=False, **framing):
    """Append in time order. A match inherits the outgoing framing at the edit."""
    old = st._shot
    f = round(st.frame(t))
    if not old.start < f <= st.scene.frame_end:
        raise ValueError("cuts must follow the previous camera and fall inside the shot")
    s = st.scene
    if old.start == s.frame_start:
        s.timeline_markers.new("Open", frame=old.start).camera = old.camera
    old.end = f-1
    cam = shot(st, old.subject if subject is None else subject, **framing)
    cam.start = f
    s.timeline_markers.new(cam.camera.name, frame=f).camera = cam.camera
    s.camera = old.camera
    if match:
        cam.match = old
        cam.center, cam.x, cam.y = old.center, old.x, old.y
        cam.field = old.field
    if old.start == s.frame_start:
        st.later(lambda: _shutter(st), 54)
    return cam


def _shutter(st):
    # Union the closed exposures first, including single-frame inserts.
    render = st.scene.render
    shutter = render.motion_blur_shutter
    closed = {frame for marker in st.scene.timeline_markers
              if marker.camera and marker.frame > st.scene.frame_start
              for frame in (marker.frame-1, marker.frame)}
    for frame in sorted({f+i for f in closed for i in (-1,0,1)}):
        render.motion_blur_shutter = 0 if frame in closed else shutter
        render.keyframe_insert("motion_blur_shutter", frame=frame)
