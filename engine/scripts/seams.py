# /// script
# requires-python = ">=3.12"
# dependencies = ["librosa", "numpy", "pillow"]
# ///
"""Seam analyzer: what carries the eye and ear across every cut.

Usage:
  uv run seams.py <video.mp4> [--cues cues.resolved.json] [--bpm N] [--sheet seams.png] [--json seams.json]

Works on a finished film (QA) or on someone else's reference edit (study). For every hard cut
detected in the decoded video it reports:
  beat    cut frame relative to the nearest beat (negative = the cut lands early, so the action
          after it hits the beat). Grid from --cues/--bpm, else estimated from the audio.
  focal   how far the focal mass (high-contrast edges) jumps across the cut, % of the frame
          diagonal. Under ~8% reads as a match cut: the eye stays where it was.
  pan     global translation speed/direction just before vs just after the cut (phase
          correlation). Matching speed carries motion through the cut.
  sound   nearest strong audio onset relative to the cut (negative = sound leads picture).
  bridge  whether the audio carries through the cut or dips (a hard stop reads as the film
          being cut off).
With --cues, every declared act boundary that is not a hard cut gets the same read as a `soft`
join (its settled states either side). It also lists holds (>= 0.8 s of near-still picture) and shot-length stats, and writes a seam
contact sheet (last frame before | first frame after, per cut) for a muted visual read.

Informational only: it never fails a film. Taste calls stay with the editor (references/editing.md).
"""
import argparse
import json
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

import librosa
import numpy as np
from PIL import Image, ImageDraw, ImageFont

AW = 160  # analysis width (px)
SR = 48000


def probe(video: Path):
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,r_frame_rate", "-of", "json", str(video)],
        capture_output=True, text=True, check=True,
    )
    s = json.loads(p.stdout)["streams"][0]
    return int(s["width"]), int(s["height"]), Fraction(s["r_frame_rate"])


def crop_filter(crop):
    if not crop:
        return ""
    x, y, w, h = crop
    return f"crop=iw*{w}:ih*{h}:iw*{x}:ih*{y},"


def decode_gray(video: Path, w: int, h: int, rate: Fraction, crop):
    ah = max(2, round(h * AW / w) // 2 * 2)
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(video), "-vf",
         f"fps={rate},{crop_filter(crop)}scale={AW}:{ah},format=gray", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True, check=True,
    )
    raw = np.frombuffer(p.stdout, dtype=np.uint8)
    n = len(raw) // (AW * ah)
    return raw[: n * AW * ah].reshape(n, ah, AW).astype(np.float32) / 255.0


def decode_audio(video: Path):
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True,
    )
    if p.returncode != 0 or not p.stdout:
        return None
    return np.frombuffer(p.stdout, dtype=np.float32)


def detect_cuts(frames: np.ndarray, fps: float):
    """Hard cuts: most of an 8x8 cell grid loses its structure at once, far above its neighbourhood.

    Per-cell correlation, so a light change (flash, dim, grade) on the same shot is not a cut, and
    cell-based, so a static overlay or caption bar cannot hide one. Returns the cut frames (first
    frame of the new shot) and the per-frame mean abs diff (motion)."""
    n = len(frames)
    motion = np.zeros(n, dtype=np.float32)
    changed = np.zeros(n, dtype=np.float32)
    if n > 1:
        motion[1:] = np.abs(frames[1:] - frames[:-1]).mean(axis=(1, 2))
        changed[1:] = cell_change(frames[:-1], frames[1:])
    rad = max(4, int(round(fps * 0.25)))
    cuts = []
    for i in range(1, n):
        lo, hi = max(1, i - rad), min(n, i + rad + 1)
        neigh = np.concatenate([changed[lo:i], changed[i + 1:hi]])
        base = float(np.median(neigh)) if len(neigh) else 0.0
        if changed[i] >= 0.35 and changed[i] >= base + 0.25 and changed[i] == changed[lo:hi].max():
            # A fast pan or scroll decorrelates cells too: undo the global shift and re-test.
            p = pan(frames[i - 1], frames[i])
            if p and max(abs(p[0]), abs(p[1])) >= 2:
                moved = np.roll(frames[i - 1], (round(p[1]), round(p[0])), axis=(0, 1))
                if cell_change(moved[None], frames[i][None])[0] < 0.35:
                    continue
            if not cuts or i - cuts[-1] >= 6:
                cuts.append(i)
    return cuts, motion


def cell_change(a: np.ndarray, b: np.ndarray):
    """Fraction of 8x8 cells whose structure decorrelates between a[k] and b[k]. Flat cells never
    count: a flat field cannot tell a cut from a grade."""
    n, hh, ww = a.shape
    ch, cw = hh // 8, ww // 8
    def cells(f):
        c = f[:, : ch * 8, : cw * 8].reshape(n, 8, ch, 8, cw).transpose(0, 1, 3, 2, 4).reshape(n, 64, -1)
        z = c - c.mean(axis=2, keepdims=True)
        return z, np.sqrt((z * z).mean(axis=2))
    za, sa = cells(a)
    zb, sb = cells(b)
    corr = (za * zb).mean(axis=2) / (sa * sb + 1e-6)
    textured = (sa >= 0.02) | (sb >= 0.02)
    return (textured & (corr < 0.5)).mean(axis=1)


def focal_point(f: np.ndarray):
    gy, gx = np.gradient(f)
    g = np.hypot(gx, gy)
    thr = np.percentile(g, 92)
    m = np.where(g >= thr, g, 0.0)
    s = m.sum()
    if s < 1e-6:
        return None
    ys, xs = np.mgrid[0 : f.shape[0], 0 : f.shape[1]]
    return float((xs * m).sum() / s), float((ys * m).sum() / s)


def pan(a: np.ndarray, b: np.ndarray):
    """Global translation b relative to a in px/frame (analysis scale) via phase correlation."""
    win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    fa, fb = np.fft.fft2(a * win), np.fft.fft2(b * win)
    r = fa * np.conj(fb)
    r /= np.abs(r) + 1e-9
    c = np.fft.ifft2(r).real
    peak = float(c.max())
    if peak < 0.08:
        return None
    dy, dx = np.unravel_index(int(np.argmax(c)), c.shape)
    if dy > a.shape[0] // 2:
        dy -= a.shape[0]
    if dx > a.shape[1] // 2:
        dx -= a.shape[1]
    return float(-dx), float(-dy)


def frame_envs(y: np.ndarray, fps: float, n: int):
    hop = 256
    onset = librosa.onset.onset_strength(y=y, sr=SR, hop_length=hop)
    rms = librosa.feature.rms(y=y, hop_length=hop)[0]
    t_env = np.arange(len(onset)) * hop / SR
    t_fr = np.arange(n) / fps
    on = np.interp(t_fr, t_env, onset / (onset.max() + 1e-9))
    rm = np.interp(t_fr, np.arange(len(rms)) * hop / SR, rms)
    return on, rm


def beat_grid(args, y, fps: float):
    if args.cues:
        c = json.loads(Path(args.cues).read_text())
        return float(c["bpm"]), float(c.get("offsetSec", 0.0)), "cues"
    if args.bpm:
        return float(args.bpm), 0.0, "given"
    if y is None:
        return None, 0.0, "none"
    tempo, beats = librosa.beat.beat_track(y=y, sr=SR, units="time")
    bpm = float(np.atleast_1d(tempo)[0])
    if bpm <= 0 or len(beats) < 4:
        return None, 0.0, "none"
    period = 60.0 / bpm
    phase = float(np.median(np.mod(beats, period)))
    return bpm, phase, "estimated"


def beat_offset(frame: int, fps: float, bpm, phase):
    if not bpm:
        return None
    period_f = 60.0 / bpm * fps
    rel = (frame - phase * fps) % period_f
    return int(round(rel if rel <= period_f / 2 else rel - period_f))


def holds(motion: np.ndarray, fps: float, cuts):
    """Runs of near-still picture >= 0.8 s (motion under 0.4% mean abs diff)."""
    still = motion < 0.004
    cut_set = set(cuts)
    out, start = [], None
    for i, s in enumerate(still):
        if s and i not in cut_set:
            start = i if start is None else start
        else:
            if start is not None and (i - start) / fps >= 0.8:
                out.append((start, i))
            start = None
    if start is not None and (len(still) - start) / fps >= 0.8:
        out.append((start, len(still)))
    return out


def extract_full(video: Path, rate: Fraction, idxs, tile_w: int, crop):
    if not idxs:
        return {}
    uniq = sorted(set(idxs))
    sel = "+".join(f"eq(n\\,{n})" for n in uniq)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={rate},{crop_filter(crop)}select='{sel}',scale={tile_w}:-2",
             "-fps_mode", "passthrough", str(tmp / "f%04d.png")],
            check=True,
        )
        files = sorted(tmp.glob("f*.png"))
        return {n: Image.open(f).convert("RGB").copy() for n, f in zip(uniq, files)}


def font(size: int):
    for p in ("/System/Library/Fonts/SFNSMono.ttf", "/System/Library/Fonts/Menlo.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default()


def contact_sheet(rows, imgs, out: Path, tile_w: int):
    if not rows:
        return
    th = next(iter(imgs.values())).height
    pad, label_h, per_row = 10, 72, 2
    cell_w = tile_w * 2 + 4
    n_rows = (len(rows) + per_row - 1) // per_row
    W = pad + per_row * (cell_w + pad)
    H = pad + n_rows * (th + label_h + pad)
    sheet = Image.new("RGB", (W, H), (11, 11, 15))
    d = ImageDraw.Draw(sheet)
    f1, f2 = font(15), font(13)
    for k, r in enumerate(rows):
        x = pad + (k % per_row) * (cell_w + pad)
        y = pad + (k // per_row) * (th + label_h + pad)
        b, a = imgs.get(r["before"]), imgs.get(r["after"])
        if b:
            sheet.paste(b, (x, y))
        if a:
            sheet.paste(a, (x + tile_w + 4, y))
        d.text((x, y + th + 4), f"#{k + 1}  {r['t']:.2f}s  f{r['before']}|f{r['after']}", fill=(248, 250, 252), font=f1)
        d.text((x, y + th + 26), r["label"], fill=(253, 224, 71), font=f2)
        d.text((x, y + th + 46), r["detail"], fill=(203, 213, 225), font=f2)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--cues", default="", help="cues.resolved.json: beat grid + declared acts")
    ap.add_argument("--bpm", type=float, default=0.0, help="Beat grid for a reference with a known tempo")
    ap.add_argument("--sheet", default="", help="Seam contact sheet PNG")
    ap.add_argument("--json", default="", help="Machine-readable report")
    ap.add_argument("--tile-w", type=int, default=240)
    ap.add_argument("--max-cuts", type=int, default=40)
    ap.add_argument("--stems", default="", help="Stems dir: judge sound leads on foley+voice (QA), not on the score's own hats")
    ap.add_argument("--crop", default="", help="x,y,w,h fractions: analyze only this region (a reference with an overlay)")
    args = ap.parse_args()

    video = Path(args.video)
    w, h, rate = probe(video)
    crop = tuple(float(v) for v in args.crop.split(",")) if args.crop else None
    if crop:
        w, h = round(w * crop[2]), round(h * crop[3])
    fps = float(rate)
    frames = decode_gray(video, w, h, rate, crop)
    n = len(frames)
    cuts, motion = detect_cuts(frames, fps)
    y = decode_audio(video)
    on, rm = frame_envs(y, fps, n) if y is not None else (None, None)
    # Sound that leads a cut is a cue (foley/voice). With stems, read leads there so an off-beat hat
    # in the score never counts as "leading"; without them (a reference), skip onsets on the grid.
    lead_on = None
    if args.stems:
        parts = []
        for name in ("foley.wav", "voice.wav"):
            f = Path(args.stems) / name
            if f.exists():
                ys = decode_audio(f)
                if ys is not None and float(np.max(np.abs(ys))) > 1e-4:
                    parts.append(ys[: len(y)] if y is not None else ys)
        if parts:
            m = max(len(x) for x in parts)
            lead_on, _ = frame_envs(sum(np.pad(x, (0, m - len(x))) for x in parts), fps, n)
    S = fps / 60.0  # frame windows below are written for 60 fps
    bpm, phase, grid_src = beat_grid(args, y, fps)
    diag = float(np.hypot(*frames.shape[1:]))
    scale = w / AW

    acts = []
    if args.cues:
        acts = json.loads(Path(args.cues).read_text()).get("acts", [])

    def seam(c, before, after, kind):
        """One join: `c` is where it happens, `before`/`after` the frames either side of it."""
        r = {"frame": c, "t": round(c / fps, 3), "kind": kind, "before": before, "after": after}
        tags, det = ([] if kind == "cut" else [kind]), []

        bo = beat_offset(c, fps, bpm, phase)
        r["beatOffsetFrames"] = bo
        if bo is not None:
            det.append(f"beat {bo:+d}f")
            if -round(8 * S) <= bo <= -1:
                tags.append("early")
            elif bo == 0:
                tags.append("on-beat")

        fb, fa = focal_point(frames[before]), focal_point(frames[after])
        if fb and fa:
            shift = float(np.hypot(fa[0] - fb[0], fa[1] - fb[1])) / diag * 100
            r["focalShiftPct"] = round(shift, 1)
            det.append(f"focal {shift:.0f}%")
            if shift < 8:
                tags.append("match")

        pb = pan(frames[before - 2], frames[before]) if before >= 2 else None
        pa = pan(frames[after], frames[after + 2]) if after + 2 < n else None
        def spd(p):
            return None if p is None else float(np.hypot(*p)) / 2 * scale
        sb, sa = spd(pb), spd(pa)
        r["panBefore"], r["panAfter"] = sb, sa
        if sb is not None and sa is not None and max(sb, sa) > 1.5:
            same_dir = (pb[0] * pa[0] + pb[1] * pa[1]) > 0
            ratio = min(sb, sa) / max(sb, sa)
            det.append(f"pan {sb:.0f}->{sa:.0f}px/f")
            if same_dir and ratio >= 0.6:
                tags.append("carried-motion")

        if on is not None:
            src = lead_on if lead_on is not None else on
            lo, hi = max(0, c - round(15 * S)), min(n, c + round(7 * S))
            seg = src[lo:hi]
            k = int(np.argmax(seg))
            if seg[k] >= max(0.25, 3 * float(np.median(src))):
                lead = lo + k - c
                on_grid = lead_on is None and bpm and beat_offset(lo + k, fps, bpm, phase) is not None and \
                    min(abs(beat_offset(lo + k, fps, bpm, phase)), abs(beat_offset(lo + k + round(30 / bpm * fps), fps, bpm, phase))) <= 1
                r["soundOffsetFrames"] = lead
                det.append(f"sound {lead:+d}f")
                if lead <= -round(2 * S) and not on_grid:
                    tags.append("sound-leads")
            around = rm[max(0, c - round(20 * S)) : min(n, c + round(20 * S))]
            ref = float(np.mean(around)) + 1e-9
            # A gap is a sustained hole (≥ 4 frames at 60 fps under -12 dB), not a sidechain dip
            win = rm[max(0, c - round(6 * S)) : min(n, c + round(6 * S))]
            below = 20 * np.log10((win + 1e-9) / ref) < -12
            run_len, best = 0, 0
            for b_ in below:
                run_len = run_len + 1 if b_ else 0
                best = max(best, run_len)
            drop_db = 20 * np.log10((float(win.min()) + 1e-9) / ref)
            r["audioDipDb"] = round(drop_db, 1)
            if ref > 1e-4:
                if best >= max(2, round(4 * S)):
                    tags.append("audio-gap")
                    det.append(f"dip {drop_db:.0f}dB")
                elif drop_db > -6:
                    tags.append("bridged")

        # A cut nudged up to 8 frames early still opens its act
        act = next((a["id"] for a in acts if -2 <= int(a["fromFrame"]) - c <= 10), None)
        if act:
            r["act"] = act
            tags.append(f"act:{act}")
        r["tags"] = tags
        r["label"] = " ".join(tags) or "plain"
        r["detail"] = "  ".join(det)
        return r

    rows = [seam(c, c - 1, c, "cut") for c in cuts[: args.max_cuts]]
    # Declared act boundaries with no hard cut are soft joins (dissolve, morph, camera move) that
    # start on the boundary: compare the frame before it with the state half a second in.
    for a in acts:
        b = int(a["fromFrame"])
        # Same window as the act association above: a cut up to 10 frames early opens this act
        if 0 < b < n and not any(-2 <= b - c <= 10 for c in cuts):
            nxt = min([int(x["fromFrame"]) for x in acts if int(x["fromFrame"]) > b] + [n])
            rows.append(seam(b, max(0, b - 2), min(nxt - 1, b + round(fps * 0.5)), "soft"))
    rows.sort(key=lambda r: r["frame"])

    hl = holds(motion, fps, cuts)
    shots = np.diff([0] + cuts + [n]) / fps

    print(f"SEAMS: {video.name} ({n} frames @ {fps:.3g} fps, {n / fps:.1f}s)")
    if bpm:
        print(f"beat grid: {bpm:.1f} BPM ({grid_src})")
    print(f"cuts: {len(cuts)} ({len(cuts) / (n / fps) * 60:.0f}/min) · shot median {np.median(shots):.2f}s · "
          f"min {shots.min():.2f}s · max {shots.max():.2f}s")
    print("-" * 92)
    print(f"{'#':>3} {'TIME':>7} {'FRAME':>6}  {'TAGS':<44} DETAIL")
    for k, r in enumerate(rows):
        print(f"{k + 1:>3} {r['t']:>6.2f}s {r['frame']:>6d}  {r['label']:<44} {r['detail']}")
    if len(cuts) > args.max_cuts:
        print(f"... {len(cuts) - args.max_cuts} more cuts not listed (--max-cuts)")
    print("-" * 92)
    for a, b in hl:
        print(f"hold  {a / fps:6.2f}s–{b / fps:6.2f}s  ({(b - a) / fps:.2f}s near-still)")

    if rows:
        def share(tag):
            return sum(1 for r in rows if tag in r["tags"]) / len(rows) * 100
        print(f"summary: early {share('early'):.0f}% · on-beat {share('on-beat'):.0f}% · match {share('match'):.0f}% · "
              f"carried-motion {share('carried-motion'):.0f}% · sound-leads {share('sound-leads'):.0f}% · "
              f"bridged {share('bridged'):.0f}% · audio-gap {share('audio-gap'):.0f}%")

    if args.sheet:
        need = [i for r in rows for i in (r["before"], r["after"])]
        imgs = extract_full(video, rate, need, args.tile_w, crop)
        contact_sheet(rows, imgs, Path(args.sheet), args.tile_w)
        print(f"sheet -> {args.sheet}")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps({
            "video": str(video), "fps": fps, "frames": n, "bpm": bpm, "grid": grid_src,
            "cutCount": len(cuts), "cuts": rows, "holds": [{"from": a / fps, "to": b / fps} for a, b in hl],
            "shotSeconds": [round(float(s), 3) for s in shots],
        }, indent=2) + "\n")
        print(f"json  -> {args.json}")
    sys.exit(0)


if __name__ == "__main__":
    main()
