"""Draw a built shot. Only a complete, successfully encoded take replaces assets/stage/<shot>.mov."""
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import bpy


def _folder(st):
    out = st.film / ".build" / "stage" / st.name
    out.mkdir(parents=True, exist_ok=True)
    return out


def _one(st, frame, path):
    whole = int(frame // 1)
    st.scene.frame_set(whole, subframe=frame - whole)
    r = st.scene.render
    if r.use_stamp:
        r.stamp_note_text = f"{st.time(frame):.3f} s"
    r.filepath = str(path)
    if 'FINISHED' not in bpy.ops.render.render(write_still=True):
        raise SystemExit(f"stopped on frame {frame}")


def _quality(st, size, samples, preview=False):
    r = st.scene.render
    r.resolution_percentage = round(size * 100)
    st.scene.eevee.taa_render_samples = samples
    r.use_persistent_data = True
    if preview:
        r.use_motion_blur = False
    r.film_transparent = st.alpha
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGBA' if st.alpha else 'RGB'
    r.image_settings.color_depth = '8' if preview else '16'
    r.image_settings.compression = 15
    r.use_stamp = preview
    if preview:
        for name in dir(r):
            if name.startswith("use_stamp_"):
                setattr(r, name, name == "use_stamp_note")
        r.stamp_font_size = max(14, round(r.resolution_y * size / 20))
        r.stamp_foreground, r.stamp_background = (1, 1, 1, 1), (0, 0, 0, .75)


def still(st, a):
    _quality(st, a.size or 1, st.samples)
    st.scene.render.image_settings.color_depth = '8'  # stills are for looking at, and viewers posterise 16 bits
    for ref in a.times or [(st.start + st.end) / 2]:
        t = st.at(_ref(ref))
        path = _folder(st) / f"still-{t:.2f}.png"
        _one(st, st.frame(t), path)
        print("STILL", path)


def sheet(st, a):
    """Sample actual exposures. The TO boundary belongs to the next shot."""
    lo, hi, n = st.start, st.end, 24
    if len(a.times) == 1:
        n = int(a.times[0])
    elif len(a.times) == 3:
        lo, hi, n = st.at(_ref(a.times[0])), st.at(_ref(a.times[1])), int(a.times[2])
    elif a.times:
        raise SystemExit("sheet [n | from to n]")
    first, last = max(1, round(st.frame(lo))), min(st.scene.frame_end, round(st.frame(hi)))
    if n < 1 or first > last:
        raise SystemExit("empty sheet")
    _quality(st, a.size or 0.25, 12, preview=True)
    paths = []
    for i in range(n):
        path = _folder(st) / f"sheet-{i:03d}.png"
        _one(st, round(first + (last - first) * i / max(1, n - 1)), path)
        paths.append(path)
    columns = 8 if n > 12 else min(n, 6)
    out = _folder(st) / "sheet.png"
    subprocess.run(["magick", "montage", *map(str, paths), "-tile", f"{columns}x", "-geometry", "+2+2", str(out)], check=True)
    print("SHEET", out)
    for p in paths:
        p.unlink()


def _ref(x):
    try:
        return float(x)
    except ValueError:
        return x


def _digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _recipe(st):
    # Editing a key can change earlier in-betweens, shadows, reflections and simulations.
    # Only resume a take with identical inputs. Never infer equality from joint positions.
    deps = {st.source, Path(__file__).parents[1] / "run.py", st.film / "cues.resolved.json", *st.inputs}
    for mod in list(sys.modules.values()):
        if file := getattr(mod, "__file__", None):
            path = Path(file)
            if path.parent in (Path(__file__).parent, st.source.parent):
                deps.add(path)
    deps.update(Path(p) for p in bpy.utils.blend_paths(absolute=True, packed=False) if p)
    r = st.scene.render
    return [bpy.app.version_string, st.fps, st.samples, st.alpha, r.resolution_x, r.resolution_y,
            r.resolution_percentage, {str(p): _digest(p) for p in deps if p.is_file()}]


def _frames(st, a, folder, master=False):
    folder.mkdir(exist_ok=True)
    lo = max(1, round(st.frame(_ref(a.start)))) if a.start else 1
    hi = min(st.scene.frame_end, round(st.frame(_ref(a.end)))) if a.end else st.scene.frame_end
    if hi < lo:
        raise SystemExit("no frames in range")
    began = time.monotonic()
    drawn = 0
    if master:
        index = folder / "take.json"
        take = {"inputs": _recipe(st), "frames": {}}
        if index.exists() and not a.fresh:
            saved = json.loads(index.read_text())
            if saved["inputs"] == take["inputs"]:
                take = saved
    for f in range(lo, hi + 1):
        path = folder / f"{f:05d}.png"
        if master and path.name in take["frames"] and path.is_file() and take["frames"][path.name] == _digest(path):
            continue
        _one(st, f, path)
        drawn += 1
        if master:
            take["frames"][path.name] = _digest(path)
            temp = index.with_suffix(".tmp")
            temp.write_text(json.dumps(take))
            temp.replace(index)
    print(f"DREW {drawn} of {hi - lo + 1} frames in {time.monotonic() - began:.1f}s")
    return lo, hi


def _movie(st, folder, first, last, out, preview=False):
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = out.with_suffix(".part" + out.suffix)
    # Convert RGB with the same matrix AVFoundation will decode with. Tagging alone
    # leaves ffmpeg's default 601 coefficients baked into a nominally 709 movie.
    scale = "scale=out_color_matrix=bt709:out_range=tv"
    if st.alpha:
        # Studio samples premultiplied BGRA, while Blender writes straight PNG.
        scale = "format=gbrap16le,premultiply=inplace=1:planes=7," + scale
    if preview:
        scale += ",pad=ceil(iw/2)*2:ceil(ih/2)*2"
        codec, pixels = ["-c:v", "libx264", "-crf", "18"], "yuv420p"
    else:
        codec = ["-c:v", "prores_ks", "-profile:v", "4444"]
        pixels = "yuva444p10le" if st.alpha else "yuv444p10le"
    scale += f",format={pixels},setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-framerate", str(st.fps), "-start_number", str(first),
                    "-i", str(folder / "%05d.png"), "-frames:v", str(last - first + 1), "-vf", scale, *codec,
                    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", str(temp)], check=True)
    temp.replace(out)
    print("MOVIE", out)


def play(st, a):
    _quality(st, a.size or 0.5, 8, preview=True)
    folder = _folder(st) / "play"
    first, last = _frames(st, a, folder)
    _movie(st, folder, first, last, _folder(st) / "play.mp4", preview=True)
    for p in folder.glob("*.png"):
        p.unlink()


def render(st, a):
    _quality(st, a.size or 1, st.samples)
    folder = _folder(st) / "frames"
    first, last = _frames(st, a, folder, master=True)
    out = st.film / "assets" / "stage" / f"{st.name}.mov"
    if first != 1 or last != st.scene.frame_end:
        out = _folder(st) / "part.mov"
    _movie(st, folder, first, last, out)


def curves(st, a):
    from .eye import review
    review(st, _folder(st))
