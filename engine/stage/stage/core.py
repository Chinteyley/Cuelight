"""The stage a shot is built on: the film's clock, the scene, and the order things are finished in.

Time is always the film's own seconds (or a cue: "tap.1", "tap.1+0.2", "tap.1-3f"), never Blender frames.
"""
import json, math, re
from pathlib import Path
import bpy


class Clock:
    """Reads a film's cue sheet. A film without one (a demo) has plain seconds only."""

    def __init__(self, film):
        sheet = film / "cues.resolved.json"
        self.sheet = json.loads(sheet.read_text()) if sheet.exists() else {}
        self.beat = self.sheet.get("beatSec", 0.5)
        self.fps = self.sheet.get("fps", 60)
        self.names = {e["id"]: e["frame"] / self.fps for e in self.sheet.get("events", [])}
        for act in self.sheet.get("acts", []):
            self.names.setdefault(act["id"], act["fromFrame"] / self.fps)
        if self.sheet:
            self.names.setdefault("end", self.sheet["totalFrames"] / self.fps)

    def at(self, ref):
        if isinstance(ref, (int, float)):
            return float(ref)
        m = re.fullmatch(r"\s*(.+?)\s*(?:([+-])\s*([\d.]+)(f?))?\s*", ref)
        name, sign, amount, frames = m.groups()
        if name in self.names:
            t = self.names[name]
        elif re.fullmatch(r"b[\d.]+", name):
            t = self.sheet.get("offsetSec", 0) + float(name[1:]) * self.beat
        else:
            raise SystemExit(f'no cue "{name}"; the film has: {", ".join(self.names) or "none"}')
        if sign:
            t += (1 if sign == "+" else -1) * float(amount) / (self.fps if frames else 1)
        return t


class Stage:
    def __init__(self, film, name, module):
        self.film, self.name = film, name
        self.source = Path(module.__file__)
        self.inputs = set()
        self.clock = Clock(film)
        self.start, self.end = self.at(module.FROM), self.at(module.TO)
        # 24 a second is what character animation is timed for; 60 shows every in-between and floats.
        self.fps = getattr(module, "FPS", 24)
        self.size = getattr(module, "SIZE", (1080, 1350))
        self.samples = getattr(module, "SAMPLES", 48)
        self.alpha = getattr(module, "ALPHA", False)
        if self.end <= self.start:
            raise SystemExit(f"{name}: TO must follow FROM")
        self._last = []

        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.scene = s = bpy.context.scene
        s.render.engine = "BLENDER_EEVEE"
        s.render.fps = self.fps
        s.render.use_motion_blur = True
        s.render.resolution_x, s.render.resolution_y = self.size
        s.frame_start = 1
        # Include every exposure that starts before TO, even a partial last one.
        s.frame_end = max(1, math.ceil((self.end - self.start) * self.fps - 1e-7))
        s.world = bpy.data.worlds.new("world")

    def at(self, ref):
        """Seconds of the film for a cue or a number."""
        return self.clock.at(ref)

    def frame(self, ref):
        """The Blender frame (a float: keys may sit between frames) for a time of the film."""
        return (self.at(ref) - self.start) * self.fps + 1

    def time(self, frame):
        return self.start + (frame - 1) / self.fps

    def path(self, *parts):
        """A file of the film."""
        path = self.film.joinpath(*parts)
        self.inputs.add(path)
        return path

    def link(self, obj, parent=None):
        self.scene.collection.objects.link(obj)
        if parent:
            obj.parent = parent
        return obj

    def later(self, work, order=0):
        """Runs `work()` after the whole shot is described: baking, overlap, contact fixes. Lowest order first."""
        self._last.append((order, len(self._last), work))

    def finish(self):
        for _, _, work in sorted(self._last, key=lambda x: x[:2]):
            work()
        if not self.scene.camera:
            raise SystemExit(f"shot {self.name} has no camera")

    def actor(self, name, place=(0, 0), turn=0, *, file=None, mapping=None):
        """Load a performer. See stage.actor for pose controls."""
        from .actor import Actor
        return Actor(self, name, place, turn, file, mapping)
