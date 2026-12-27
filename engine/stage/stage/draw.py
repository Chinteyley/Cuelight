"""Draws a built shot. Everything lands in <film>/.build/stage/<shot>/; a finished clip in assets/stage/."""
import subprocess, time
import bpy


def _folder(st):
    out = st.film / ".build" / "stage" / st.name
    out.mkdir(parents=True, exist_ok=True)
    return out


def _one(st, frame, path):
    whole = int(frame // 1)
    st.scene.frame_set(whole, subframe=frame - whole)
    st.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def _quality(st, size, samples, blur):
    st.scene.render.resolution_percentage = round(size * 100)
    st.scene.eevee.taa_render_samples = samples
    st.scene.render.use_motion_blur = blur


def still(st, a):
    _quality(st, a.size or 1, st.samples, True)
    for ref in a.times or [(st.start + st.end) / 2]:
        try:
            ref = float(ref)
        except ValueError:
            pass
        t = st.at(ref)
        path = _folder(st) / f"still-{t:.2f}.png"
        _one(st, st.frame(t), path)
        print("STILL", path)


def _sheet(paths, out, columns):
    rows = -(-len(paths) // columns)
    subprocess.run(["magick", "montage", *map(str, paths), "-tile", f"{columns}x{rows}", "-geometry", "+2+2", str(out)], check=True)
    print("SHEET", out)


def sheet(st, a):
    """`sheet 24` draws 24 moments evenly; `sheet 1.5 2.5 12` draws 12 between two times."""
    lo, hi, n = st.start, st.end, 24
    if len(a.times) == 1:
        n = int(a.times[0])
    elif len(a.times) == 3:
        lo, hi, n = st.at(_ref(a.times[0])), st.at(_ref(a.times[1])), int(a.times[2])
    _quality(st, a.size or 0.25, 12, False)
    paths = []
    for i in range(n):
        path = _folder(st) / f"sheet-{i:03d}.png"
        _one(st, st.frame(lo + (hi - lo) * i / max(1, n - 1)) if n > 1 else st.frame(lo), path)
        paths.append(path)
    _sheet(paths, _folder(st) / "sheet.png", 8 if n > 12 else max(1, min(n, 6)))
    for p in paths:
        p.unlink()


def _ref(x):
    try:
        return float(x)
    except ValueError:
        return x


def _frames(st, a, folder, keep):
    folder.mkdir(exist_ok=True)
    lo = max(1, round(st.frame(_ref(a.start)))) if a.start else 1
    hi = min(st.scene.frame_end, round(st.frame(_ref(a.end)))) if a.end else st.scene.frame_end
    began = time.time()
    for f in range(lo, hi + 1):
        path = folder / f"{f:05d}.png"
        if not (keep and path.exists()):
            _one(st, f, path)
    print(f"DREW {hi - lo + 1} frames in {time.time() - began:.1f}s")
    return lo


def _movie(st, folder, first, out, *how):
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(st.fps), "-start_number", str(first),
                    "-i", str(folder / "%05d.png"), "-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2", *how, str(out)], check=True)
    print("MOVIE", out)


def play(st, a):
    """A quick look at the motion, half size, no blur."""
    _quality(st, a.size or 0.5, 8, False)
    folder = _folder(st) / "play"
    first = _frames(st, a, folder, False)
    _movie(st, folder, first, _folder(st) / "play.mp4", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p")
    for p in folder.iterdir():
        p.unlink()


def render(st, a):
    """Every frame at full quality. Frames already drawn are kept unless --fresh."""
    _quality(st, a.size or 1, st.samples, True)
    folder = _folder(st) / "frames"
    first = _frames(st, a, folder, not a.fresh)
    _movie(st, folder, first, st.film / "assets" / "stage" / f"{st.name}.mp4",
           "-c:v", "libx264", "-crf", "12", "-preset", "slow", "-pix_fmt", "yuv420p",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709")


def curves(st, a):
    raise SystemExit("curves: not built yet")
