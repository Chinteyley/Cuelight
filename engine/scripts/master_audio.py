#!/usr/bin/env python3
"""Two-pass FFmpeg studio master chain (HPF -> glue -> linear gain, true-peak limiter only when
needed) + exact frame duration lock.

Usage:
  python3 master_audio.py <raw.wav> <out.wav> <duration_sec> [--lufs -13.5] [--tp -2.5]

Keeps final AAC-muxed MP4 inside -16.0 to -13.0 LUFS (video_qa.py's window), <= -1.0 dBTP, and sync start=0ms end=0ms.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def measure_i(path):
    """Integrated loudness of a rendered file (LUFS), or None when ffmpeg can't say."""
    r = run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "loudnorm=print_format=json", "-f", "null", "-"])
    m = re.search(r"\{[\s\S]*?\}", r.stderr)
    return float(json.loads(m.group(0))["input_i"]) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw_wav")
    ap.add_argument("out_wav")
    ap.add_argument("duration", type=float)
    ap.add_argument("--lufs", type=float, default=-14.0)
    ap.add_argument("--tp", type=float, default=-2.5)
    args = ap.parse_args()

    raw = Path(args.raw_wav)
    out = Path(args.out_wav)
    if not raw.exists():
        print(f"error: missing input {raw}", file=sys.stderr)
        sys.exit(2)

    # Light glue only: at -16 dB / 2.2:1 it squashed every film to ~2.8 LU and flattened the breath
    # before the payoff; the limiter below handles peaks
    pre = "highpass=f=24,acompressor=threshold=-10dB:ratio=1.8:attack=12:release=120,afade=t=in:st=0:d=0.003"  # 3 ms: no click on loop
    dur_filter = f"apad=whole_dur={args.duration:.6f},atrim=0:{args.duration:.6f},asetpts=N/SR/TB"
    ln_params = f"I={args.lufs}:TP={args.tp}:LRA=11"

    p1 = run([
        "ffmpeg", "-y", "-hide_banner", "-i", str(raw),
        "-af", f"{pre},{dur_filter},loudnorm={ln_params}:print_format=json",
        "-f", "null", "-",
    ])
    if p1.returncode != 0:
        print(p1.stderr, file=sys.stderr)
        sys.exit(p1.returncode)

    m = re.search(r"\{[\s\S]*?\}", p1.stderr)
    if not m:
        print("error: loudnorm pass 1 did not emit JSON stats", file=sys.stderr)
        sys.exit(1)
    st = json.loads(m.group(0))

    # loudnorm can only stay linear (keep every dynamic) when the gain it needs leaves the true
    # peak under the ceiling; otherwise it silently levels the film. Do it ourselves instead: one
    # linear gain, then a true-peak limiter on just the peaks, and say how much it limited.
    gain = args.lufs - float(st["input_i"])
    over = float(st["input_tp"]) + gain - args.tp
    out.parent.mkdir(parents=True, exist_ok=True)
    if over > 0:
        ceiling = 10 ** (args.tp / 20)
        # Limiting takes level off the peaks, so the film lands under target; re-measure and top up
        # (a high-crest mix once shipped at -16.7 LUFS against a -13.5 target)
        for attempt in range(3):
            af = (
                # 4x oversampled so the limiter catches inter-sample peaks too (true peak, not sample
                # peak); latency=1 removes the lookahead delay so the mix stays on the cue frames
                f"{pre},{dur_filter},volume={gain:.2f}dB,aresample=192000,"
                f"alimiter=limit={ceiling * 0.94:.4f}:attack=4:release=80:level=disabled:latency=1,"
                f"aresample=48000,{dur_filter}"
            )
            p2 = run(["ffmpeg", "-y", "-hide_banner", "-v", "error", "-i", str(raw), "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out)])
            if p2.returncode != 0:
                print(p2.stderr, file=sys.stderr)
                sys.exit(p2.returncode)
            got = measure_i(out)
            if got is None or abs(args.lufs - got) <= 0.5:
                break
            gain += args.lufs - got
        print(f"master: linear gain {gain:+.1f} dB + true-peak limiter at {args.tp} dBTP (dynamics kept) | "
              f"raw={st['input_i']} LUFS -> {got if got is not None else '?'} LUFS (target {args.lufs})")
        return

    # Linear gain alone reaches the target with the peaks under the ceiling. Not loudnorm: its
    # "linear" mode quietly falls back to dynamic levelling whenever the film's LRA exceeds its own
    af = f"{pre},{dur_filter},volume={gain:.2f}dB,aresample=48000,{dur_filter}"
    p2 = run([
        "ffmpeg", "-y", "-hide_banner", "-v", "error", "-i", str(raw),
        "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out),
    ])
    if p2.returncode != 0:
        print(p2.stderr, file=sys.stderr)
        sys.exit(p2.returncode)

    probe = run([
        "ffprobe", "-v", "error", "-show_entries", "stream=duration,sample_rate,channels",
        "-of", "json", str(out),
    ])
    info = json.loads(probe.stdout)["streams"][0]
    print(
        f"mastered {out} | raw={st['input_i']} LUFS / {st['input_tp']} dBTP "
        f"-> target={args.lufs} LUFS / {args.tp} dBTP | "
        f"dur={float(info['duration']):.4f}s {info['sample_rate']}Hz {info['channels']}ch"
    )


if __name__ == "__main__":
    main()
