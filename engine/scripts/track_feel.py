# /// script
# requires-python = ">=3.12"
# dependencies = ["librosa", "numpy"]
# ///
"""What a fitted music track actually does, for the picture to follow.

Usage: uv run track_feel.py <track.wav> <out.json> [--duration SECONDS]

Writes beats, accents (the strongest onsets, at least a quarter second apart) and turns (where the
track's loudness changes section: novelty peaks of a smoothed loudness curve), all in film seconds.
Scenes read them as Cue.accents()/Cue.accentAt(t) and Cue.section(t) when the score is a track.
"""
import argparse
import json

import librosa
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("track")
ap.add_argument("out")
ap.add_argument("--duration", type=float, default=0.0)
a = ap.parse_args()

y, sr = librosa.load(a.track, sr=22050, mono=True)
if a.duration:
    y = y[: int(a.duration * sr)]
hop = 256
env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
_, beats = librosa.beat.beat_track(onset_envelope=env, sr=sr, hop_length=hop, units="time")
peaks = librosa.util.peak_pick(env, pre_max=6, post_max=6, pre_avg=20, post_avg=20, delta=float(np.std(env)) * 0.8, wait=int(0.25 * sr / hop))
order = sorted(peaks, key=lambda p: -env[p])[: max(4, int(len(y) / sr * 1.5))]
accents = sorted((round(float(p * hop / sr), 3), round(float(env[p] / (env.max() + 1e-9)), 3)) for p in order)
rms = librosa.feature.rms(y=y, hop_length=hop)[0]
db = 20 * np.log10(rms + 1e-6)
w = int(1.0 * sr / hop)
smooth = np.convolve(db, np.ones(w) / w, mode="same")
nov = np.abs(np.convolve(smooth, np.concatenate([np.ones(w), -np.ones(w)]) / w, mode="same"))
tp = librosa.util.peak_pick(nov, pre_max=w, post_max=w, pre_avg=w, post_avg=w, delta=1.5, wait=int(2.0 * sr / hop))
dur = len(y) / sr
turns = [{"t": round(float(p * hop / sr), 3), "db": round(float(smooth[min(len(smooth) - 1, p + w // 2)] - smooth[max(0, p - w // 2)]), 1)}
         for p in tp if 0.75 < p * hop / sr < dur - 0.75]  # the track's own start and end aren't turns
json.dump({"beats": [round(float(b), 3) for b in beats], "accents": [{"t": t, "strength": s} for t, s in accents], "turns": turns}, open(a.out, "w"))
print(f"track feel: {len(beats)} beats, {len(accents)} accents, {len(turns)} section turns -> {a.out}")
