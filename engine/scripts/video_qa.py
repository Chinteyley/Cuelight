# /// script
# requires-python = ">=3.12"
# ///
"""Engine-agnostic QA gate for rendered videos (HTML5 Canvas/WebGL or fframes).

    uv run video_qa.py path/to/out.mp4 [--fps 60] [--width 1080] [--height 1080] [--frames 1680]
                                       [--strip out/qa-strip.png] [--tiles 12] [--cols 4]
                                       [--fframes] [--silent] [--long]

Enforces technical delivery invariants (H.264 High, yuv420p, constant frame-rate PTS cadence,
explicit color tags, faststart moov order, full decode, AAC stereo, A/V start+end sync,
-16 to -13 LUFS, <= -1.0 dBTP) and exports two decoded 393 px phone-width contact strips:
  - <strip-stem>-hook.png : exact 0.00 s, 0.25 s, 0.50 s, 1.00 s frames (thumb-stop check)
  - <strip>               : Frame 0 through last frame evenly sampled, timestamps printed
"""
import argparse
import json
import math
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def parse_fps(stream):
    for key in ("avg_frame_rate", "r_frame_rate"):
        raw = stream.get(key, "")
        if "/" in raw:
            num, den = raw.split("/", 1)
            if float(den) > 0:
                return float(num) / float(den)
        elif raw:
            val = float(raw)
            if val > 0:
                return val
    return 0.0


def video_frame_pts(video):
    """Return sorted presentation timestamps (seconds) for every video packet."""
    p = run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "packet=pts_time",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video),
    ])
    if p.returncode != 0:
        return None
    pts = []
    for line in p.stdout.splitlines():
        s = line.strip()
        if not s or s == "N/A":
            continue
        try:
            pts.append(float(s))
        except ValueError:
            continue
    return sorted(pts) if pts else None


def check_cfr_cadence(pts, expected_fps):
    """Verify constant frame-rate cadence (cumulative & consecutive intervals). Returns (ok, max_err_ms, worst_idx)."""
    if not pts or expected_fps <= 0:
        return False, 0.0, 0
    step = 1.0 / expected_fps
    t0 = pts[0]
    max_cum = 0.0
    worst_cum = 0
    for i, t in enumerate(pts):
        err = abs((t - t0) - i * step)
        if err > max_cum:
            max_cum = err
            worst_cum = i
    max_dt = 0.0
    worst_dt = 0
    for i in range(1, len(pts)):
        err = abs((pts[i] - pts[i - 1]) - step)
        if err > max_dt:
            max_dt = err
            worst_dt = i
    dt_tol = max(0.002, 0.15 * step)
    cum_tol = max(0.003, 0.5 * step)
    if max_dt > dt_tol:
        return False, max_dt * 1000.0, worst_dt
    if max_cum > cum_tol:
        return False, max_cum * 1000.0, worst_cum
    return True, max(max_dt, max_cum) * 1000.0, worst_dt


def check_faststart(video):
    """Return True if the MP4 moov atom appears before mdat (+faststart)."""
    try:
        with open(video, "rb") as f:
            pos = 0
            size = video.stat().st_size
            moov_pos, mdat_pos = None, None
            while pos + 8 <= size:
                f.seek(pos)
                hdr = f.read(8)
                if len(hdr) < 8:
                    break
                atom_size, atom_type = struct.unpack(">I4s", hdr)
                if atom_size == 1:
                    ext = f.read(8)
                    if len(ext) < 8:
                        break
                    atom_size = struct.unpack(">Q", ext)[0]
                elif atom_size == 0:
                    atom_size = size - pos
                if atom_type == b"moov" and moov_pos is None:
                    moov_pos = pos
                elif atom_type == b"mdat" and mdat_pos is None:
                    mdat_pos = pos
                if atom_size < 8:
                    break
                pos += atom_size
            if moov_pos is not None and mdat_pos is not None:
                return moov_pos < mdat_pos
    except OSError:
        return None
    return None


def parse_ebur128_summary(stderr_text):
    idx = stderr_text.rfind("Summary:")
    if idx < 0:
        return None, None
    summary = stderr_text[idx:]
    i_m = re.search(r"Integrated loudness:\s*\n\s*I:\s*(-?[\d.]+)\s*LUFS", summary)
    p_m = re.search(r"True peak:\s*\n\s*Peak:\s*(-?[\d.]+)\s*dBFS", summary)
    if not i_m or not p_m:
        return None, None
    lufs, tp = float(i_m.group(1)), float(p_m.group(1))
    if not (math.isfinite(lufs) and math.isfinite(tp)):
        return None, None
    return lufs, tp


def build_exact_strip(video, frame_indices, cols, tile_w, out_path):
    uniq = sorted(set(frame_indices))
    if not uniq:
        return False, "no frames selected"
    sel = "+".join(f"eq(n\\,{n})" for n in uniq)
    rows = max(1, (len(uniq) + cols - 1) // cols)
    vf = (
        f"select='{sel}',setpts=N/FRAME_RATE/TB,"
        f"scale={tile_w}:-2,tile={cols}x{rows}:padding=8:margin=8:color=0x0b0b0f"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    p = run([
        "ffmpeg", "-y", "-v", "error", "-i", str(video),
        "-fps_mode", "passthrough", "-frames:v", "1", "-vf", vf, str(out_path),
    ])
    if p.returncode != 0 or not out_path.exists():
        return False, p.stderr.strip() or f"ffmpeg exited {p.returncode}"
    return True, f"{len(uniq)} tiles @ {tile_w}px"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", help="Path to rendered MP4")
    ap.add_argument("--fps", type=float, default=60.0, help="Expected constant video fps (default: 60)")
    ap.add_argument("--width", type=int, default=0, help="Expected width in px (optional)")
    ap.add_argument("--height", type=int, default=0, help="Expected height in px (optional)")
    ap.add_argument("--frames", type=int, default=0, help="Expected exact frame count (optional)")
    ap.add_argument("--strip", default="", help="Output path for full contact strip PNG")
    ap.add_argument("--tiles", type=int, default=12, help="Number of tiles in full strip (default: 12)")
    ap.add_argument("--cols", type=int, default=4, help="Columns in contact strip (default: 4)")
    ap.add_argument("--tile-w", type=int, default=393, help="Tile width in px (default: 393, phone width)")
    ap.add_argument("--fframes", action="store_true", help="Expect fframes smpte170m color space (and relax faststart/44.1kHz)")
    ap.add_argument("--silent", action="store_true", help="Allow a film with intentionally no audio stream")
    ap.add_argument("--long", action="store_true", help="Suppress >38 s social-feed pacing warning")
    args = ap.parse_args()

    video = Path(args.video).resolve()
    if not video.exists():
        print(f"FAIL  file     not found: {video}", file=sys.stderr)
        sys.exit(2)

    fails = 0
    warns = 0

    def emit(level, tag, msg):
        nonlocal fails, warns
        if level == "FAIL":
            fails += 1
        elif level == "WARN":
            warns += 1
        print(f"{level:5} {tag:8} {msg}")

    strip_path = Path(args.strip).resolve() if args.strip else video.with_name("qa-strip.png")
    hook_path = strip_path.with_name(f"{strip_path.stem}-hook{strip_path.suffix}")

    # 1. Stream metadata via ffprobe
    p = run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(video),
    ])
    if p.returncode != 0:
        emit("FAIL", "probe", p.stderr.strip() or "ffprobe failed")
        sys.exit(1)

    info = json.loads(p.stdout)
    fmt = info.get("format", {})
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)

    dur = float(fmt.get("duration") or 0)
    size_mb = float(fmt.get("size") or 0) / (1024 * 1024)
    total_frames = 0
    fps = 0.0
    pts = None

    if not v:
        emit("FAIL", "video", "no video stream")
    else:
        w, h = int(v.get("width", 0)), int(v.get("height", 0))
        pix = v.get("pix_fmt", "")
        codec = v.get("codec_name", "")
        profile = v.get("profile", "")
        fps = parse_fps(v)
        v_dur = float(v.get("duration") or dur)
        pts = video_frame_pts(video)
        nb_str = v.get("nb_frames")
        total_frames = len(pts) if pts else (int(nb_str) if (nb_str and nb_str.isdigit()) else round(v_dur * (fps or args.fps)))

        v_errs = []
        if codec != "h264":
            v_errs.append(f"codec={codec} (want h264)")
        if profile != "High":
            v_errs.append(f"profile={profile or 'unset'} (want High)")
        if pix != "yuv420p":
            v_errs.append(f"pix_fmt={pix} (want yuv420p)")
        if fps <= 0 or abs(fps - args.fps) > 0.05:
            v_errs.append(f"fps={fps:.2f} (want {args.fps:g})")
        if pts:
            cfr_ok, drift_ms, worst_i = check_cfr_cadence(pts, args.fps)
            if not cfr_ok:
                v_errs.append(f"VFR/cadence drift {drift_ms:.1f}ms at frame {worst_i} (expected constant {args.fps:g} fps)")
        else:
            v_errs.append("could not read video packet PTS to verify constant frame rate")
        if args.width and w != args.width:
            v_errs.append(f"width={w} (want {args.width})")
        if args.height and h != args.height:
            v_errs.append(f"height={h} (want {args.height})")
        if args.frames and total_frames != args.frames:
            v_errs.append(f"frames={total_frames} (want {args.frames})")
        if not args.fframes:
            fs = check_faststart(video)
            if fs is False:
                v_errs.append("moov atom after mdat (missing -movflags +faststart)")
            elif fs is None:
                v_errs.append("unverifiable MP4 container (missing moov/mdat atoms for +faststart check)")

        if v_errs:
            emit("FAIL", "video", f"{'; '.join(v_errs)} ({w}x{h}, {v_dur:.2f}s, {size_mb:.1f} MB)")
        else:
            emit("ok", "video", f"h264 High {w}x{h} CFR {fps:.2f}fps yuv420p · {total_frames} frames ({v_dur:.2f}s) · {size_mb:.1f} MB")

        # Color tags check (prevents silent BT.601 -> BT.709 brand hue shifts)
        cs = v.get("color_space", "")
        cp = v.get("color_primaries", "")
        ct = v.get("color_transfer", "")
        cr = v.get("color_range", "")
        if args.fframes:
            ok_col = (cs == "smpte170m" and cr == "tv")
            emit("ok" if ok_col else "FAIL", "color", f"space={cs or 'unset'} range={cr or 'unset'} (fframes expects smpte170m/tv)")
        else:
            ok_col = (cs == "bt709" and cp == "bt709" and ct == "bt709" and cr == "tv")
            emit(
                "ok" if ok_col else "FAIL",
                "color",
                f"space={cs or 'unset'} primaries={cp or 'unset'} transfer={ct or 'unset'} range={cr or 'unset'} (want bt709/bt709/bt709/tv)",
            )

        if not args.long and v_dur > 38.0:
            emit("WARN", "pacing", f"{v_dur:.1f}s runtime exceeds 18–38 s feed target (pass --long if deep walkthrough requested)")

    # 2. Full stream decode integrity
    dec = run(["ffmpeg", "-v", "error", "-i", str(video), "-f", "null", "-"])
    if dec.returncode != 0 or dec.stderr.strip():
        emit("FAIL", "decode", dec.stderr.strip() or f"ffmpeg decode exited {dec.returncode}")
    else:
        emit("ok", "decode", "full stream decoded with zero errors")

    # 3. Opening 0.65s black/freeze diagnostic
    if v and total_frames > 0:
        hook_chk = run([
            "ffmpeg", "-t", "0.65", "-i", str(video),
            "-vf", "blackdetect=d=0.25:pix_th=0.08,freezedetect=n=0.003:d=0.50",
            "-an", "-f", "null", "-",
        ])
        if hook_chk.returncode != 0:
            emit("WARN", "hook", f"opening diagnostic failed (exit {hook_chk.returncode}); inspect {hook_path.name} by eye")
        elif "black_start:" in hook_chk.stderr:
            emit("WARN", "hook", f"black frame stretch detected in opening 0.65 s (check {hook_path.name})")
        elif "freeze_start:" in hook_chk.stderr:
            emit("WARN", "hook", f"frozen opening >= 0.50 s detected (hook should move by 0.5 s; check {hook_path.name})")
        else:
            emit("ok", "hook", "opening 0.65 s has visible non-black motion")

    # 4. Audio stream, A/V start & end synchronization, and EBU R128 loudness + true peak
    if not a:
        emit("ok" if args.silent else "FAIL", "audio", "no audio stream" + (" (--silent)" if args.silent else " (pass --silent only for intentionally silent films)"))
    else:
        acodec = a.get("codec_name", "")
        sr = int(a.get("sample_rate") or 0)
        ch = int(a.get("channels") or 0)
        v_start = float(v.get("start_time") or 0.0) if v else 0.0
        a_start = float(a.get("start_time") or 0.0)
        v_dur = float(v.get("duration") or dur) if v else dur
        a_dur = float(a.get("duration") or dur)
        v_end = v_start + v_dur
        a_end = a_start + a_dur

        start_diff = abs(a_start - v_start)
        end_diff = abs(a_end - v_end)
        # Allow up to 45 ms start offset for AAC priming, catch noticeable late audio
        start_tol = 0.045
        end_tol = max(0.05, 1.5 / (fps if fps > 0 else args.fps))

        a_errs = []
        if acodec != "aac":
            a_errs.append(f"codec={acodec} (want aac)")
        allowed_sr = (44100, 48000) if args.fframes else (48000,)
        if sr not in allowed_sr:
            a_errs.append(f"sample_rate={sr} (want {'/'.join(map(str, allowed_sr))})")
        if ch != 2:
            a_errs.append(f"channels={ch} (want 2 stereo)")
        if start_diff > start_tol:
            a_errs.append(f"audio start offset: video={v_start:.3f}s audio={a_start:.3f}s (diff {start_diff*1000:.0f}ms > {start_tol*1000:.0f}ms)")
        if end_diff > end_tol:
            a_errs.append(f"A/V end mismatch: video_end={v_end:.3f}s audio_end={a_end:.3f}s (diff {end_diff*1000:.0f}ms > {end_tol*1000:.0f}ms)")

        eb = run(["ffmpeg", "-i", str(video), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"])
        lufs, tp = parse_ebur128_summary(eb.stderr) if eb.returncode == 0 else (None, None)
        if eb.returncode != 0 or lufs is None or tp is None:
            a_errs.append("could not measure EBU R128 integrated loudness / true peak")
        else:
            if not (-16.0 <= lufs <= -13.0):
                a_errs.append(f"integrated={lufs:.1f} LUFS (want -16.0 to -13.0 LUFS)")
            if tp > -1.0:
                a_errs.append(f"true_peak={tp:+.1f} dBTP (want <= -1.0 dBTP)")

        if a_errs:
            emit("FAIL", "audio", "; ".join(a_errs))
        else:
            emit("ok", "audio", f"aac {sr}Hz stereo · {lufs:.1f} LUFS · true peak {tp:+.1f} dBTP · sync start={start_diff*1000:.0f}ms end={end_diff*1000:.0f}ms")

    # 5. Decoded contact strips (exact frame 0..1s hook strip + exact frame 0..end full strip)
    if v and total_frames > 0:
        eff_fps = fps if fps > 0 else args.fps
        last_idx = total_frames - 1

        def fmt_time(idx):
            t_val = (pts[idx] - pts[0]) if (pts and idx < len(pts)) else (idx / eff_fps if eff_fps > 0 else 0.0)
            return f"f{idx} ({t_val:.2f}s)"

        hook_times = [0.0, 0.25, 0.50, 1.00]
        if pts:
            hook_frames = [min(range(len(pts)), key=lambda i: abs((pts[i] - pts[0]) - t)) for t in hook_times]
        else:
            hook_frames = [min(last_idx, int(round(t * eff_fps))) for t in hook_times]

        ok_h, msg_h = build_exact_strip(video, hook_frames, 4, args.tile_w, hook_path)
        if ok_h:
            labels = ", ".join(fmt_time(n) for n in sorted(set(hook_frames)))
            emit("ok", "hook-img", f"saved {hook_path} ({msg_h}: {labels})")
        else:
            emit("FAIL", "hook-img", msg_h)

        n_tiles = max(2, min(args.tiles, total_frames))
        full_frames = [round(i * last_idx / (n_tiles - 1)) for i in range(n_tiles)]
        ok_s, msg_s = build_exact_strip(video, full_frames, args.cols, args.tile_w, strip_path)
        if ok_s:
            labels = ", ".join(fmt_time(n) for n in sorted(set(full_frames)))
            emit("ok", "strip", f"saved {strip_path} ({msg_s})")
            print(f"      tiles    {labels}")
        else:
            emit("FAIL", "strip", msg_s)

        # Feed strip: the same tiles after X's low rung (a 4:5 upload is served at 480x600 @ 950 kbps,
        # among others; bitrate scales by pixel count for other aspects). Grain, hairlines and small
        # type that turn to mush here are gone for anyone scrolling on a weak connection.
        feed_path = strip_path.with_name(f"{strip_path.stem}-feed{strip_path.suffix}")
        fw = 480
        fh = max(2, round(fw * h / w) // 2 * 2) if w and h else 600
        kbps = max(250, round(950 * fw * fh / (480 * 600)))
        with tempfile.TemporaryDirectory() as td:
            feed_mp4 = Path(td) / "feed.mp4"
            enc = run([
                "ffmpeg", "-y", "-v", "error", "-i", str(video), "-an", "-vf", f"scale={fw}:{fh}",
                "-c:v", "libx264", "-preset", "veryfast", "-b:v", f"{kbps}k", "-maxrate", f"{kbps}k",
                "-bufsize", f"{kbps * 2}k", str(feed_mp4),
            ])
            ok_f, msg_f = (False, enc.stderr.strip()) if enc.returncode != 0 else \
                build_exact_strip(feed_mp4, full_frames, args.cols, args.tile_w, feed_path)
        if ok_f:
            emit("ok", "feed-img", f"saved {feed_path} ({fw}x{fh} @ {kbps} kbps, X's low rung)")
        else:
            emit("WARN", "feed-img", f"feed strip failed: {msg_f}")

    print(f"\nsummary: {fails} FAIL, {warns} WARN")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
