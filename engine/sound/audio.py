"""48 kHz stereo throughout, floating point until delivery."""
import json
import os
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import ndimage, signal

RATE = 48000
FILES = Path(__file__).resolve().parent / "files"
INSTRUMENTS = Path(os.getenv("LAUNCH_CACHE", Path.home() / "Library/Caches/launch-studio")) / "instruments"


def samples(seconds):
    return round(seconds * RATE)


def db(level):
    return 10 ** (level / 20)


def rms(x):
    return np.sqrt(np.mean(x * x) + 1e-12)


def peak(x):
    return int(np.argmax(np.max(np.abs(x), axis=1)))


def stereo(x):
    return np.broadcast_to(x, (len(x), 2)).copy()


def read(path):
    x, rate = sf.read(path, dtype="float32", always_2d=True)
    if rate != RATE:
        x = signal.resample_poly(x, RATE, rate, axis=0)
    return stereo(x)


def write(path, x, subtype="FLOAT"):
    sf.write(path, x, RATE, subtype=subtype)


def filter_audio(x, hz, mode):
    sos = signal.butter(2, hz, mode, fs=RATE, output="sos")
    return signal.sosfilt(sos, x, axis=0).astype("f")


def edges(x, attack=.003, release=.02):
    for y, seconds in ((x, attack), (x[::-1], release)):
        n = min(samples(seconds), len(y))
        y[:n] *= np.linspace(0, 1, n)[:, None]
    return x


def add(bus, x, start):
    a, b = max(0, start), min(len(bus), start + len(x))
    if a < b:
        bus[a:b] += x[a - start:b - start]


def ffmpeg(args, data=None):
    return subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args],
                          input=data, stdout=subprocess.PIPE, check=True).stdout


def stretch(x, factor):
    if abs(factor - 1) < .001:
        return x
    raw = ffmpeg(["-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-",
                  "-af", f"atempo={factor}", "-f", "f32le", "-"], x.astype("<f4").tobytes())
    return np.frombuffer(raw, "<f4").reshape(-1, 2).copy()


def meter(path):
    """Loudness over the whole file. `loudnorm` reports short films up to 1 dB too loud, `ebur128` doesn't."""
    stats = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn",
                            "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
                           stderr=subprocess.PIPE, text=True, check=True).stderr
    stats = stats[stats.rindex("Summary:"):]
    return {k: float(re.search(rf"\b{v}:\s+(-?[\d.]+)", stats)[1]) for k, v in
            (("LUFS", "I"), ("dBTP", "Peak"), ("LRA", "LRA"))}


def width(x, amount):
    mid = x.mean(axis=1, keepdims=True)
    side = filter_audio(x[:, :1] - mid, 145, "highpass")
    # Keep bass centered and the side below the mid even on wide source recordings.
    side *= min(amount, .85 * rms(mid) / rms(side))
    return np.hstack((mid + side, mid - side))


def harmonics(x):
    """Bass a phone can't play, heard through its overtones."""
    low = filter_audio(x.mean(axis=1, keepdims=True), 130, "lowpass")
    warm = filter_audio(np.tanh(low * (1.6 / (3 * rms(low)))) * 3 * rms(low) / 1.6, 180, "highpass")
    return x + .7 * warm


def duck(trigger, depth):
    top = ndimage.maximum_filter1d(abs(trigger).max(axis=1), samples(.045))
    smooth = ndimage.uniform_filter1d(top, samples(.105), origin=samples(.033))
    return db(-depth * np.minimum(1, smooth[:, None] / .35))


def master(x, path, silence=(), target=-14):
    x = filter_audio(x, 30, "highpass")
    for a, b in silence:
        x[samples(a):samples(b)] = 0
    if rms(x) < 1e-6:
        raise ValueError("Empty mix")
    x = x * (.13 / rms(x))
    ceiling, gain = db(-2.2), 1.
    for _ in range(14):
        # Loudness comes from rounding the peaks first, then from a limiter. Linked gain keeps
        # the stereo image fixed, and a 5 ms lookahead catches what the curve let through.
        y = 1.1 * np.tanh(x * gain / 1.1)
        top = ndimage.maximum_filter1d(abs(y).max(axis=1), samples(.09), origin=samples(.04))
        reduction = np.minimum(1., ceiling / np.maximum(1e-8, top))
        attack = ndimage.uniform_filter1d(reduction, samples(.008))
        release = ndimage.uniform_filter1d(reduction, samples(.055), origin=samples(.027))
        y *= np.minimum(attack, release)[:, None]
        write(path, y, "PCM_24")
        m = meter(path)
        if abs(m["LUFS"] - target) < .12 and m["dBTP"] <= -1.5:
            return m
        gain *= db(target - m["LUFS"])
        ceiling *= db(min(0, -1.6 - m["dBTP"]))
    raise RuntimeError(f"Master missed target: {m}")
