"""48 kHz stereo throughout, floating point until delivery."""
import json
import os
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
    stats = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn",
                            "-af", "loudnorm=I=-14:TP=-1:print_format=json", "-f", "null", "-"],
                           stderr=subprocess.PIPE, text=True, check=True).stderr
    data = json.loads(stats[stats.rindex("{"):stats.rindex("}")+1])
    return {k: float(data["input_" + v]) for k, v in
            (("LUFS", "i"), ("dBTP", "tp"), ("LRA", "lra"))}


def width(x, amount):
    mid = x.mean(axis=1, keepdims=True)
    side = filter_audio(x[:, :1] - mid, 145, "highpass")
    # Keep bass centered and the side below the mid even on wide source recordings.
    side *= min(amount, .85 * rms(mid) / rms(side))
    return np.hstack((mid + side, mid - side))


def duck(trigger, depth):
    top = ndimage.maximum_filter1d(abs(trigger).max(axis=1), samples(.045))
    smooth = ndimage.uniform_filter1d(top, samples(.105), origin=samples(.033))
    return db(-depth * np.minimum(1, smooth[:, None] / .35))


def master(x, path, silence=()):
    x = filter_audio(x, 30, "highpass")
    for a, b in silence:
        x[samples(a):samples(b)] = 0
    if rms(x) < 1e-6:
        raise ValueError("Empty mix")
    x = 1.6 * np.tanh(x * (.13 / rms(x)) / 1.6)
    # Linked gain keeps the stereo image fixed. A 5 ms lookahead catches
    # attacks; short release lets the next stroke through.
    top = ndimage.maximum_filter1d(abs(x).max(axis=1), samples(.09), origin=samples(.04))
    ceiling = db(-2.2)
    gain = 1.
    for _ in range(6):
        reduction = np.minimum(1., ceiling / np.maximum(1e-8, gain * top))
        attack = ndimage.uniform_filter1d(reduction, samples(.008))
        release = ndimage.uniform_filter1d(reduction, samples(.055), origin=samples(.027))
        envelope = np.minimum(attack, release)
        y = x * (gain * envelope[:, None])
        write(path, y, "PCM_24")
        m = meter(path)
        if abs(m["LUFS"] + 14) < .12 and m["dBTP"] <= -1.5:
            return m
        gain *= db(-14 - m["LUFS"])
        ceiling *= db(min(0, -1.6 - m["dBTP"]))
    raise RuntimeError(f"Master missed target: {m}")
