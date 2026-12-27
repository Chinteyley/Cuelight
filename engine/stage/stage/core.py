"""The stage a shot is built on: the film's clock, the scene, and the order things are finished in.

Time is always the film's own seconds (or a cue: "tap.1", "tap.1+0.2", "tap.1-3f"), never Blender frames.
"""
import json, re
import bpy


class Clock:
    """Reads a film's cue sheet. A film without one (a demo) has plain seconds only."""

    def __init__(self, film):
        sheet = film / "cues.resolved.json"
        self.sheet = json.loads(sheet.read_text()) if sheet.exists() else {}
        self.beat = self.sheet.get("beatSec", 0.5)
        self.names = {e["id"]: e["t"] for e in self.sheet.get("events", [])}
        for act in self.sheet.get("acts", []):
            self.names.setdefault(act["id"], act["fromT"])

    def at(self, ref):
        if isinstance(ref, (int, float)):
            return float(ref)
        m = re.fullmatch(r"\s*(.+?)\s*(?:([+-])\s*([\d.]+)(f?))?\s*", ref)
        name, sign, amount, frames = m.groups()
        if re.fullmatch(r"b[\d.]+", name) and name not in self.names:
            t = float(name[1:]) * self.beat
        elif name in self.names:
            t = self.names[name]
        else:
            raise SystemExit(f'no cue "{name}"; the film has: {", ".join(self.names) or "none"}')
        if sign:
            t += (1 if sign == "+" else -1) * float(amount) / (60 if frames else 1)
        return t


class Stage:
    def __init__(self, film, name, module):
        self.film, self.name = film, name
        self.clock = Clock(film)
        self.start, self.end = self.at(module.FROM), self.at(module.TO)
        # 24 a second is what character animation is timed for; 60 shows every in-between and floats.
        self.fps = getattr(module, "FPS", 24)
        self.size = getattr(module, "SIZE", (1080, 1350))
        self.samples = getattr(module, "SAMPLES", 48)
        self._last = []

        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.scene = s = bpy.context.scene
        s.render.engine = "BLENDER_EEVEE"
        s.render.fps = self.fps
        s.render.resolution_x, s.render.resolution_y = self.size
        s.frame_start = 1
        s.frame_end = max(1, round((self.end - self.start) * self.fps))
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
        return self.film.joinpath(*parts)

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
