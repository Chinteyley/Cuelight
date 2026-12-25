# /// script
# requires-python = ">=3.12"
# dependencies = ["librosa", "matplotlib", "numpy", "scipy", "pillow"]
# ///
"""Decoded-MP4 Audio-Visual Sync Verifier for Launch Studio.

Usage:
  uv run av_sync.py <out.mp4> <cues.resolved.json> [--report av-report.png] [--stems .build/stems]

Checks actual decoded MP4 audio transients and decoded MP4 frame-to-frame visual motion
against every declared cue in cues.resolved.json:
  1. Declared audio cues: audible onset peak within tolerance frames (PASS/FAIL)
  2. Declared visual cues: visual motion step/peak within tolerance frames (PASS/FAIL)
  3. Orphan loud audio transients not aligned to any cue or beat grid (WARN)
  4. Section energy match: busy audio over static video (WARN)
  5. Writes av-report.png visual diagnostic plot.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import librosa
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def decode_audio_mono(mp4: Path, sr: int) -> np.ndarray:
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(mp4),
        "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
    ]
    p = subprocess.run(cmd, capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype=np.float32)


def decode_visual_motion(mp4: Path, width: int = 240) -> tuple[np.ndarray, int]:
    # Decode downsampled grayscale frames and compute per-frame L1 delta
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height",
            "-of", "csv=p=0", str(mp4),
        ],
        capture_output=True, text=True, check=True,
    )
    w_in, h_in = [int(v) for v in probe.stdout.strip().splitlines()[0].split(",")[:2]]
    h = max(2, int(round(h_in * (width / w_in))) // 2 * 2)
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(mp4),
        "-vf", f"scale={width}:{h},format=gray",
        "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ]
    p = subprocess.run(cmd, capture_output=True, check=True)
    raw = np.frombuffer(p.stdout, dtype=np.uint8)
    frame_bytes = width * h
    n_frames = len(raw) // frame_bytes
    frames8 = raw[: n_frames * frame_bytes].reshape((n_frames, h, width))
    decode_visual_motion.frames8 = frames8
    decode_visual_motion.src_size = (w_in, h_in)
    frames = frames8.astype(np.float32) / 255.0

    motion = np.zeros(n_frames, dtype=np.float32)
    if n_frames > 1:
        diffs = np.abs(frames[1:] - frames[:-1])
        # Combine mean delta + 98th percentile local delta so small crisp events (cursor clicks, word slams) pop cleanly
        mean_d = diffs.mean(axis=(1, 2))
        p98_d = np.percentile(diffs.reshape(n_frames - 1, -1), 98.5, axis=1)
        motion[1:] = mean_d * 0.5 + p98_d * 0.5
        decode_visual_motion.mean_d = np.concatenate([[0.0], mean_d])
    return motion, n_frames


def compute_audio_envelopes(y: np.ndarray, sr: int, fps: int, n_frames: int):
    spf = sr // fps
    # Frame-aligned RMS
    rms = np.zeros(n_frames, dtype=np.float32)
    for f in range(n_frames):
        seg = y[f * spf : (f + 1) * spf]
        if len(seg) > 0:
            rms[f] = float(np.sqrt(np.mean(seg * seg)))
    # Frame-aligned onset strength (hop_length = spf = exact 1 video frame!)
    onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=spf, aggregate=np.median)
    if len(onset_env) < n_frames:
        onset_env = np.pad(onset_env, (0, n_frames - len(onset_env)))
    else:
        onset_env = onset_env[:n_frames]

    # High-frequency transient strength (300 Hz - 10 kHz) for crisp foley/clicks
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=spf))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=1024)
    band = S[(freqs >= 250) & (freqs <= 10000), :]
    flux = np.maximum(0.0, np.diff(np.log1p(band * 20.0), axis=1, prepend=0.0)).mean(axis=0)
    if len(flux) < n_frames:
        flux = np.pad(flux, (0, n_frames - len(flux)))
    else:
        flux = flux[:n_frames]

    # Combine normalized onset envelopes
    o_norm = onset_env / (np.max(onset_env) + 1e-8)
    f_norm = flux / (np.max(flux) + 1e-8)
    combined = 0.5 * o_norm + 0.5 * f_norm
    return rms, combined


def find_nearest_onset(curve: np.ndarray, target: int, search_rad: int = 10, thresh_ratio: float = 0.04):
    """Find earliest strong attack/peak near target frame using local-neighborhood SNR. Returns (best_frame, delta, strength)."""
    n = len(curve)
    lo = max(0, target - search_rad)
    hi = min(n - 1, target + search_rad)
    win = curve[lo : hi + 1]
    if len(win) == 0:
        return None, None, 0.0
    local_max = float(np.max(win))
    # Wide neighborhood (+/- 45 frames) baseline so quiet acts with real dynamic range still resolve cleanly
    bg_lo = max(0, target - 45)
    bg_hi = min(n, target + 45)
    local_bg = float(np.median(curve[bg_lo:bg_hi]) + 1e-6)
    global_max = float(np.max(curve) + 1e-8)
    if local_max < max(thresh_ratio * global_max, local_bg * 2.2):
        return None, None, local_max

    # Prefer local maxima above 45% of local_max closest to target, then backtrack to rising edge
    peaks = []
    for i in range(len(win)):
        v = win[i]
        left = win[i - 1] if i > 0 else -1
        right = win[i + 1] if i + 1 < len(win) else -1
        if v >= left and v >= right and v >= local_max * 0.45:
            peaks.append((abs((lo + i) - target), lo + i, float(v)))
    if not peaks:
        idx = int(np.argmax(win))
        best_f = lo + idx
        strength = float(win[idx])
    else:
        peaks.sort(key=lambda x: (x[0], -x[2]))
        _, best_f, strength = peaks[0]

    # Backtrack 1-2 frames if the rising attack began right before the peak
    attack_f = best_f
    while attack_f > lo and curve[attack_f - 1] >= strength * 0.42 and curve[attack_f - 1] > local_bg * 1.8:
        attack_f -= 1
    # Pick whichever of attack_f or best_f is closer to target if within 2 frames of each other
    chosen = attack_f if abs(attack_f - target) <= abs(best_f - target) else best_f
    return chosen, chosen - target, strength


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mp4")
    ap.add_argument("cues_resolved")
    ap.add_argument("--report", default="")
    ap.add_argument("--stems", default="")
    ap.add_argument("--strict", action="store_true", help="Fail on audio/visual drift > tolerance")
    ap.add_argument("--audio-only", action="store_true", help="Check audio cues only (pre-render: soundtrack muxed over a blank picture)")
    args = ap.parse_args()

    mp4 = Path(args.mp4)
    cues_path = Path(args.cues_resolved)
    cues = json.loads(cues_path.read_text())

    fps = int(cues["fps"])
    sr = int(cues["sampleRate"])
    bpm = float(cues["bpm"])
    beat_frames = (60.0 / bpm) * fps

    y = decode_audio_mono(mp4, sr)
    vis_motion, n_frames = decode_visual_motion(mp4)
    rms, audio_onset = compute_audio_envelopes(y, sr, fps, n_frames)

    # Optional isolated foley stem for sharper ground-truth transient verification
    foley_onset = None
    foley_rms = None
    yf = yv = None
    stems_dir = Path(args.stems) if args.stems else cues_path.parent / ".build" / "stems"
    foley_wav = stems_dir / "foley.wav"
    if foley_wav.exists():
        yf = decode_audio_mono(foley_wav, sr)
        foley_rms, foley_onset = compute_audio_envelopes(yf, sr, fps, n_frames)
    # Voice lines (and audio files on the voice bus) are checked against their own stem
    voice_onset = None
    voice_rms = None
    voice_wav = stems_dir / "voice.wav"
    if voice_wav.exists():
        yv = decode_audio_mono(voice_wav, sr)
        if float(np.max(np.abs(yv))) > 1e-4:
            voice_rms, voice_onset = compute_audio_envelopes(yv, sr, fps, n_frames)
    # Spoken words are off-grid by nature: no orphan flags inside a voice line
    voice_spans = [(int(e["frame"]), int(e.get("endFrame", e["frame"]))) for e in cues.get("events", [])
                   if (e.get("audio") or {}).get("voice") or (e.get("audio") or {}).get("bus") == "voice"]

    # Normalize visual motion + compute visual acceleration (sharp changes/cuts/starts)
    vis_norm = vis_motion / (float(np.max(vis_motion)) + 1e-8)
    vis_accel = np.maximum(0.0, np.diff(vis_norm, prepend=vis_norm[0]))
    vis_onset = 0.55 * vis_norm + 0.45 * (vis_accel / (float(np.max(vis_accel)) + 1e-8))

    fails = 0
    warns = 0
    rows = []

    print(f"AV-SYNC QA: {mp4.name} ({n_frames} frames @ {fps}fps, {bpm} BPM)")
    print("-" * 86)
    print(f"{'CUE ID':<22} {'EXP F':>6} {'AUD Δ':>7} {'VIS Δ':>7} {'TOL':>4} {'STATUS':<10} NOTE")
    print("-" * 86)

    cued_audio_frames = []
    cue_spans = []
    lead_audio_frames = []
    for ev in cues.get("events", []):
        cid = ev["id"]
        exp_f = int(ev["frame"])
        sync = ev.get("sync", {})
        tol = int(sync.get("toleranceFrames", 2))
        chk_a = bool(sync.get("checkAudio", ev.get("audio") is not None))
        chk_v = bool(sync.get("checkVisual", ev.get("visual") is not None)) and not args.audio_only
        is_lead = bool(sync.get("lead", False))
        au = ev.get("audio") or {}
        is_voice = bool(au.get("voice") or au.get("bus") == "voice")
        if ev.get("audio") is not None:
            cued_audio_frames.append(exp_f)
            a_ = ev["audio"]
            burst = (int(a_.get("count") or 6) * int(a_.get("stepFrames") or 4)) if a_.get("sfx") == "key.burst" else 0
            span_end = exp_f + max(4, int(ev.get("durFrames") or 0), burst)
            # A file may hit before its frame (align peak / hitSec) and ring after it
            cue_spans.append((exp_f - (60 if a_.get("file") else 4), span_end + (60 if a_.get("file") else 0)))
            if is_lead:
                lead_audio_frames.append(exp_f)

        aud_d_str = "-"
        vis_d_str = "-"
        notes = []
        ev_fail = False
        ev_warn = False

        if not chk_a and not chk_v:
            rows.append((cid, exp_f, "-", "-", "SKIP"))
            print(f"{cid:<22} {exp_f:>6d} {'-':>7} {'-':>7} ±{tol:<3d} {'SKIP':<10} unchecked")
            continue

        if chk_a:
            # Primary gate: decoded MP4 audio MUST contain audible energy/onset (never overridden by stem!)
            af, ad, a_str = find_nearest_onset(audio_onset, exp_f, search_rad=18)
            sf, sd = None, None
            if is_lead and foley_rms is not None:
                # For lead-in whooshes/risers, verify the energy CREST peaks right on exp_f (not 19f late!)
                lo_r, hi_r = max(0, exp_f - 14), min(n_frames - 1, exp_f + 14)
                win_r = foley_rms[lo_r : hi_r + 1]
                if len(win_r) and float(np.max(win_r)) > 1e-4:
                    crest_f = lo_r + int(np.argmax(win_r))
                    sf, sd = crest_f, crest_f - exp_f
            elif is_voice and voice_rms is not None:
                # Speech often opens on a soft consonant, so its flux peak is the first vowel.
                # Time the line by where its energy first rises (-20 dB under the line's peak).
                # Search after the previous line (even one that overlaps this frame), and use the
                # same onset rule `launch voice` placed it by: about -30 dB under the line's peak
                prev_end = max([b for a, b in voice_spans if a < exp_f] + [0])
                lo_v, hi_v = max(0, exp_f - 18, min(prev_end + 1, exp_f)), min(n_frames, exp_f + 90)
                seg = voice_rms[lo_v:hi_v]
                if len(seg) and float(np.max(seg)) > 1e-5:
                    first = int(np.argmax(seg >= 0.03 * float(np.max(seg))))
                    sf, sd = lo_v + first, lo_v + first - exp_f
            elif foley_onset is not None:
                sf, sd, _ = find_nearest_onset(foley_onset, exp_f, search_rad=18, thresh_ratio=0.025)

            if is_voice and voice_rms is not None:
                # Speech is timed on its own stem (the nearest mix onset is usually a drum); the MP4
                # only has to carry it audibly: mix energy over the first words, not silence.
                if sf is None:
                    aud_d_str = "MISS"
                    ev_fail = True
                    notes.append("voice line silent in its stem")
                else:
                    aud_d_str = f"{sd:+d}f"
                    seg_mix = rms[sf : min(n_frames, sf + 30)]
                    if abs(sd) > max(tol, 2):
                        ev_fail = True
                        notes.append(f"voice starts {sd:+d}f off its frame")
                    elif not len(seg_mix) or float(np.mean(seg_mix)) < 0.05 * float(np.max(rms)):
                        ev_fail = True
                        notes.append("voice not audible in the MP4 mix")
            elif af is None:
                aud_d_str = "MISS"
                ev_fail = True
                if sf is not None and abs(sd) <= tol:
                    notes.append(f"missing/masked in MP4 mix (stem at {sd:+d}f)")
                else:
                    notes.append("no audible onset in MP4")
            elif is_lead:
                # Rising-edge onset of a whoosh/riser legitimately leads by up to 9 frames; crest must hit exp_f
                if ad < -10 or ad > tol + 1:
                    aud_d_str = f"{ad:+d}f"
                    ev_fail = True
                    notes.append(f"lead-in onset off ({ad:+d}f)")
                elif foley_rms is not None:
                    if sf is None or abs(sd) > tol:
                        aud_d_str = "MISS" if sf is None else f"{sd:+d}f"
                        ev_fail = True
                        notes.append(f"whoosh/riser crest off ({aud_d_str})")
                    else:
                        aud_d_str = f"{sd:+d}f"
                else:
                    aud_d_str = f"{ad:+d}f"
            else:
                aud_d_str = f"{ad:+d}f"
                if abs(ad) > (max(tol, 3) if is_voice else tol):
                    if sf is not None and abs(sd) <= tol:
                        # On time in its stem; the nearest strong mix onset is a louder neighbour. It
                        # passes when the mix still rises at the cue frame (audible), else it's masked.
                        lo_m, hi_m = max(0, exp_f - tol), min(n_frames, exp_f + tol + 1)
                        bg = float(np.median(audio_onset[max(0, exp_f - 45):exp_f + 45])) + 1e-6
                        if float(np.max(audio_onset[lo_m:hi_m])) >= 2.0 * bg:
                            aud_d_str = f"{sd:+d}f"
                            notes.append(f"heard on time (a louder sound sits {ad:+d}f away)")
                        else:
                            ev_fail = True
                            notes.append(f"masked: on time in the foley stem but not audible in the mix — raise the cue or thin the score under it")
                    else:
                        ev_fail = True
                        notes.append(f"MP4 audio off by {ad:+d}f ({ad * 1000 / fps:+.0f}ms)")
                # Cross-check foley stem so a cue shifted by a whole beat cannot hide behind a kick drum
                if not ev_fail and (voice_onset if is_voice else foley_onset) is not None:
                    if sf is None or abs(sd) > tol + 1:
                        ev_fail = True
                        s_info = "MISS" if sf is None else f"{sd:+d}f"
                        notes.append(f"{'voice' if is_voice else 'foley'} stem mismatch ({s_info}; MP4 matched background beat)")

        # Presence: the cue's own sound must actually be IN the shipped mix, not just something on
        # the same beat (drums land on the same frames). Project the mix onto the stem over the cue's
        # first 10 frames: the stem shows up at roughly the master gain when present, ~0 when absent.
        if chk_a and not ev_fail:
            stem = yv if is_voice else yf
            at_f = sf if sf is not None else exp_f
            if stem is not None:
                spf_ = sr // fps
                a0, a1 = at_f * spf_, min(len(stem), len(y), (at_f + 10) * spf_)
                # First difference = a gentle high-pass, so the master's low-end phase shifts don't hide it.
                # Search ±10 ms of lag: the master's limiter delays the mix a few ms, and at high
                # frequencies even 4 ms of offset decorrelates a sound that is plainly there.
                lag = int(0.010 * sr)
                b0, b1 = max(0, a0 - lag), min(len(y), a1 + lag)
                sw, mw = np.diff(stem[a0:a1]), np.diff(y[b0:b1])
                e = float(np.dot(sw, sw))
                if e > 1e-8 and len(mw) >= len(sw):
                    g = float(np.correlate(mw, sw, mode="valid").max()) / e
                    if g < 0.15:
                        ev_fail = True
                        notes.append(f"absent from the MP4 mix (stem present, mix carries {g:.2f}x of it) — something else is passing for it")

        if chk_v:
            vis_target = 1 if exp_f == 0 else exp_f
            # A cut nudged early just before this event owns the motion before it: look forward only
            early_cut = any(exp_f - 10 <= int(o["frame"]) < exp_f and int(o.get("nudgeFrames") or 0) < 0 and o.get("visual")
                            for o in cues.get("events", []) if o["id"] != cid)
            bbox = (ev.get("visual") or {}).get("bbox")
            if bbox and len(bbox) == 4:
                # Judge a small hit where it happens: motion inside its own box, not the whole frame
                f8 = decode_visual_motion.frames8
                sw, sh = decode_visual_motion.src_size
                bx, by, bw, bh = [float(v) for v in bbox]
                if max(bx, by, bw, bh) > 1.0:  # given in film pixels
                    bx, bw, by, bh = bx / sw, bw / sw, by / sh, bh / sh
                H8, W8 = f8.shape[1:]
                x0, x1 = int(bx * W8), max(int(bx * W8) + 2, int((bx + bw) * W8))
                y0, y1 = int(by * H8), max(int(by * H8) + 2, int((by + bh) * H8))
                reg = f8[:, y0:y1, x0:x1].astype(np.float32) / 255.0
                loc = np.zeros(len(reg), dtype=np.float32)
                loc[1:] = np.abs(reg[1:] - reg[:-1]).mean(axis=(1, 2))
                loc = loc / (float(np.max(loc)) + 1e-8)
                vf, vd, v_str = find_nearest_onset(loc, vis_target, search_rad=18, thresh_ratio=0.05)
            elif early_cut:
                lo_c = max(0, vis_target - tol)
                vf, vd, v_str = find_nearest_onset(np.concatenate([np.zeros(lo_c), vis_onset[lo_c:]]), vis_target, search_rad=18, thresh_ratio=0.05)
            else:
                vf, vd, v_str = find_nearest_onset(vis_onset, vis_target, search_rad=18, thresh_ratio=0.05)
            if vf is None:
                vis_d_str = "MISS"
                ev_warn = True
                notes.append("low visual delta")
            else:
                vis_d_str = f"{vd:+d}f"
                # Visual morphs/springs may visibly peak 1-2 frames after trigger; fail only beyond tol + 2
                if abs(vd) > tol + 2:
                    ev_fail = True
                    notes.append(f"visual off by {vd:+d}f ({vd * 1000 / fps:+.0f}ms)")
                elif abs(vd) > tol:
                    ev_warn = True
                    notes.append(f"visual soft ({vd:+d}f)")

        if ev_fail:
            status = "FAIL"
            fails += 1
        elif ev_warn:
            status = "WARN"
            warns += 1
        else:
            status = "PASS"

        rows.append((cid, exp_f, aud_d_str, vis_d_str, status))
        print(f"{cid:<22} {exp_f:>6d} {aud_d_str:>7} {vis_d_str:>7} ±{tol:<3d} {status:<10} {', '.join(notes)}")

    # Check 3: Orphan loud audio transients in the mix: not near any cue, the beat, the (swung)
    # off-beat, or — when the score plays sixteenths (broken drums, a fitted track) — a sixteenth.
    orphan_curve = audio_onset
    score = cues.get("score") or {}
    swing_f = float(score.get("swingFrames") or 0)
    sixteenths = bool(score.get("track")) or any(s.get("drums") == "broken" for s in score.get("sections", []))
    peak_thresh = max(0.42, float(np.median(orphan_curve)) * 3.5)
    orphan_frames = []
    for f in range(3, n_frames - 3):
        v = orphan_curve[f]
        if any(a - 3 <= f <= b + 3 for a, b in voice_spans):
            continue
        if v >= peak_thresh and v >= orphan_curve[f - 1] and v >= orphan_curve[f + 1]:
            near_cue = any(a <= f <= b for a, b in cue_spans) or any(cf - 10 <= f <= cf + 4 for cf in lead_audio_frames)
            ph = (f - float(cues.get("offsetSec") or 0) * fps) % beat_frames
            grid_pts = [0.0, beat_frames, round(beat_frames * 0.5) + swing_f]
            if sixteenths:
                grid_pts += [beat_frames * 0.25, beat_frames * 0.75 + swing_f * 0.5]
            near_grid = min(abs(ph - g) for g in grid_pts) <= 2.5
            if not near_cue and not near_grid:
                if not orphan_frames or f - orphan_frames[-1] > 12:
                    orphan_frames.append(f)

    if orphan_frames:
        warns += len(orphan_frames)
        print("-" * 86)
        for of in orphan_frames:
            print(f"WARN  orphan off-grid audio transient at frame {of} ({of / fps:.2f}s)")

    # Check 4: Section energy correlation (audio RMS vs visual motion per act)
    rms_max = float(np.max(rms) + 1e-8)
    vis_max = float(np.max(vis_motion) + 1e-8)
    if cues.get("acts") and not args.audio_only:
        print("-" * 86)
        print("ACT ENERGY MATCH:")
        for act in cues["acts"]:
            f0 = max(0, int(act["fromFrame"]))
            f1 = min(n_frames, int(act["toFrame"]))
            if f1 <= f0 + 2:
                continue
            a_rms = float(np.mean(rms[f0:f1])) / rms_max
            v_eng = float(np.mean(vis_motion[f0:f1])) / vis_max
            flag = ""
            still = float(np.mean(decode_visual_motion.mean_d[f0:f1] < 0.004))
            act_db = 20 * np.log10(float(np.mean(rms[f0:f1])) + 1e-9)
            film_db = 20 * np.log10(float(np.mean(rms)) + 1e-9)
            is_last = act is cues["acts"][-1]  # the lockup holds still on purpose
            if not is_last and ((a_rms > 0.40 and v_eng < 0.06) or (still > 0.8 and act_db > film_db - 6)):
                warns += 1
                flag = f"  <-- WARN: score plays over a still picture ({still:.0%} of the act near-still) — fine for a deliberate reading hold, otherwise give the eye something to inspect"
            print(f"  {act['id']:<16} [{f0/fps:5.2f}s–{f1/fps:5.2f}s]  audio_rms={a_rms:.2f}  vis_motion={v_eng:.2f}{flag}")

    # Check 4b: Phone balance — energy under 120 Hz (which phone speakers barely play) against the
    # 250 Hz–5 kHz band they do. A sub-heavy mix passes loudness and still sounds empty on a phone.
    spec = np.abs(librosa.stft(y[:: 2], n_fft=4096, hop_length=2048)) ** 2
    fr = librosa.fft_frequencies(sr=sr // 2, n_fft=4096)
    low = float(spec[fr < 120].sum()) + 1e-12
    mid = float(spec[(fr >= 250) & (fr <= 5000)].sum()) + 1e-12
    bal = 10 * np.log10(low / mid)
    print("-" * 86)
    print(f"PHONE BALANCE: sub (<120 Hz) is {bal:+.1f} dB against the phone band (250 Hz–5 kHz)"
          + ("  <-- WARN: the low end carries the mix; a phone will play it thin — lower the sub/bass or lift the mids" if bal > 6 else ""))
    if bal > 6:
        warns += 1

    # Check 4c: The first second — the feed autoplays from frame 0, so the film must speak at once,
    # and a hard first sample (a cut-in mid-waveform) clicks on every loop of the feed player
    peak = float(np.abs(y).max()) + 1e-12
    first_db = 20 * np.log10(float(np.abs(y[: int(0.5 * sr)]).max()) / peak + 1e-12)
    # A click is a jump at the very start (first 0.2 ms), not a fast attack on frame 0
    click = float(np.abs(y[: max(1, int(0.0002 * sr))]).max()) / peak
    print(f"FIRST SECOND: loudest sound in the first 0.5 s is {first_db:+.1f} dB under the film's peak; first 0.2 ms reach {click:.2f}x of it"
          + ("  <-- WARN: near-silent open — the hook needs a sound on frame 0 (a muted autoplay still shows motion, an unmuted one hears nothing)" if first_db < -30 else "")
          + ("  <-- WARN: the very first samples start hot — a click on every loop; fade in 5 ms or start the sound on a zero crossing" if click > 0.1 else ""))
    warns += (first_db < -30) + (click > 0.1)

    # Check 5: The payoff (treatment.payoff) — the music lifts or breathes into it, the picture arrives on it
    tr = cues.get("treatment") or {}
    pay = next((e for e in cues.get("events", []) if e["id"] == tr.get("payoff")), None)
    if pay:
        pf = int(pay["frame"])
        bar = int(round(beat_frames * int(cues.get("beatsPerBar") or 4)))
        # Judge the score itself (drums + bass + music stems), so a loud impact or narration on the
        # payoff can't stand in for the music doing its job
        score_rms = rms
        stem_parts = [stems_dir / f"{k}.wav" for k in ("drums", "bass", "music")]
        if all(p.exists() for p in stem_parts):
            ysum = sum(decode_audio_mono(p, sr) for p in stem_parts)
            score_rms, _ = compute_audio_envelopes(ysum, sr, fps, n_frames)
        def db(a, b):
            seg = score_rms[max(0, a):min(n_frames, b)]
            return 20 * np.log10(float(np.mean(seg)) + 1e-9) if len(seg) else -120.0
        def lift_at(f):
            return db(f, f + bar) - db(f - bar, f)
        def breath_at(f):
            # A one-beat breath, or a whole-bar drop, before the payoff
            beat_b = db(f - int(beat_frames), f) - db(f - bar, f - int(beat_frames))
            bar_b = db(f - bar, f) - db(f - 2 * bar, f - bar)
            return min(beat_b, bar_b)
        def arrive_at(f):
            w = vis_norm[max(0, f - 3):f + 4]
            return float(np.max(w)) if len(w) else 0.0
        lift, breath, arrive_raw = lift_at(pf), breath_at(pf), arrive_at(pf)
        arrive = arrive_raw / (float(np.median(vis_norm)) + 1e-6)
        # Rank the payoff against every other downbeat: the peak has to stand out from the film's
        # ordinary bars, not just clear an absolute bar a still film's tiny median makes easy
        downs = [int(round(k * bar)) for k in range(1, int(n_frames / bar)) if abs(int(round(k * bar)) - pf) > bar // 2]
        def pct(vals, x):
            return 100.0 * sum(1 for v in vals if v < x) / max(1, len(vals))
        lift_rank = pct([lift_at(f) for f in downs], lift)
        arrive_rank = pct([arrive_at(f) for f in downs], arrive_raw)
        shape = tr.get("payoffShape") or "lift"
        # lift: the score rises into it (or breathes just before); release: it drops 3 dB+ out of
        # the build onto the payoff; hold: the score is free to hold — only the picture must arrive
        heard = {"lift": (lift >= 1.5 and lift_rank >= 80) or breath <= -4.0, "release": lift <= -3.0, "hold": True}.get(shape, True)
        seen = args.audio_only or (arrive >= 2.0 and arrive_rank >= 80)
        print("-" * 86)
        print(f"PAYOFF {pay['id']} ({shape}) @ {pf / fps:.2f}s: score {lift:+.1f} dB across it, "
              f"breath before {breath:+.1f} dB, picture change {arrive:.1f}x median (lift ranks above {lift_rank:.0f}% of downbeats, arrival above {arrive_rank:.0f}%)"
              + ("" if heard and seen else "  <-- WARN: " + ", ".join(x for x, ok in ((f"the score doesn't {shape} into it", heard), ("no visible arrival", seen)) if not ok)))
        if not (heard and seen):
            warns += 1

    # Check 6: Every score section change and act change shows on the picture
    p80_v = float(np.percentile(vis_norm, 80)) + 1e-6
    quiet = []
    bounds = [(int(s["fromFrame"]), f"section {s.get('drums', '')}") for s in (cues.get("score") or {}).get("sections", [])]
    bounds += [(int(a["fromFrame"]), f"act {a['id']}") for a in cues.get("acts", [])]
    last_act_from = int(cues["acts"][-1]["fromFrame"]) if cues.get("acts") else n_frames
    for bf, label in ([] if args.audio_only else sorted(set(bounds))):
        # The closing act holds its lockup on purpose: a ring-out section there needn't move the picture
        if bf <= 0 or bf >= n_frames - 3 or bf > last_act_from:
            continue
        # From 10 frames early (a nudged cut) to 6 after; a change reaching the film's top fifth
        if float(np.max(vis_norm[max(0, bf - 10):bf + 7])) < p80_v:
            quiet.append((bf, label))
    for bf, label in quiet:
        warns += 1
        print(f"WARN  {label} changes at {bf / fps:.2f}s but the picture doesn't (music moves, image holds)")

    # Write diagnostic chart
    report_path = Path(args.report) if args.report else mp4.with_name("av-report.png")
    t_ax = np.arange(n_frames) / fps
    fig, axes = plt.subplots(3, 1, figsize=(13, 6.8), sharex=True, dpi=140)
    fig.patch.set_facecolor("#0B0E14")
    for ax in axes:
        ax.set_facecolor("#111622")
        ax.tick_params(colors="#CBD5E1", labelsize=8)
        for sp in ax.spines.values():
            sp.set_color("#263043")

    # Panel 1: Waveform
    t_wav = np.linspace(0, len(y) / sr, len(y))
    step = max(1, len(y) // 16000)
    axes[0].plot(t_wav[::step], y[::step], color="#38BDF8", linewidth=0.55, alpha=0.85)
    axes[0].set_ylabel("Audio", color="#E2E8F0", fontsize=9)
    axes[0].set_title(f"AV-Sync Report — {mp4.name} | {fails} FAIL, {warns} WARN", color="#F8FAFC", fontsize=11, pad=8)

    # Panel 2: Audio Onset Strength
    axes[1].fill_between(t_ax, audio_onset, color="#F59E0B", alpha=0.35)
    axes[1].plot(t_ax, audio_onset, color="#FBBF24", linewidth=1.0)
    axes[1].set_ylabel("Audio Onsets", color="#E2E8F0", fontsize=9)

    # Panel 3: Decoded Visual Motion
    axes[2].fill_between(t_ax, vis_norm, color="#10B981", alpha=0.32)
    axes[2].plot(t_ax, vis_norm, color="#34D399", linewidth=1.0)
    axes[2].set_ylabel("Visual Motion", color="#E2E8F0", fontsize=9)
    axes[2].set_xlabel("Time (seconds)", color="#E2E8F0", fontsize=9)

    # Overlay cue markers (stagger label heights when cues sit within 0.6s)
    color_map = {"PASS": "#10B981", "WARN": "#F59E0B", "FAIL": "#F43F5E", "SKIP": "#64748B"}
    last_ct = -10.0
    stagger = 0
    for cid, exp_f, aud_d, vis_d, st in rows:
        ct = exp_f / fps
        col = color_map[st]
        for ax in axes:
            ax.axvline(ct, color=col, linestyle="--", linewidth=0.85, alpha=0.75 if st != "SKIP" else 0.35)
        if st != "SKIP":
            if ct - last_ct < 0.65:
                stagger = (stagger + 1) % 2
            else:
                stagger = 0
            y_pos = 0.96 if stagger == 0 else 0.56
            axes[1].text(ct + 0.04, y_pos, f"{cid}\nA:{aud_d} V:{vis_d}", color=col, fontsize=6.0,
                         va="top", ha="left", rotation=90, transform=axes[1].get_xaxis_transform())
            last_ct = ct

    for of in orphan_frames:
        axes[1].axvline(of / fps, color="#FB7185", linestyle=":", linewidth=1.1, alpha=0.9)

    plt.tight_layout()
    fig.savefig(report_path, facecolor=fig.get_facecolor())
    plt.close(fig)

    checked = sum(1 for r in rows if r[4] != "SKIP")
    skipped = sum(1 for r in rows if r[4] == "SKIP")
    print("-" * 86)
    print(f"SUMMARY: {fails} FAIL, {warns} WARN ({checked} checked, {skipped} skipped) | report -> {report_path}")
    if fails > 0 or (args.strict and warns > 0):
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
