"""Peak-locked sound design with measured recordings and generated sub harmonics."""
import json
import math
import re
from functools import cache

import numpy as np
from scipy import signal

from audio import FILES, INSTRUMENTS, RATE, add, edges, peak, read, samples, stereo
from score import recorded

BANK = FILES / "fx"


@cache
def index():
    rows = json.loads((BANK / "index.json").read_text())
    # The studio's recorded band brought small sounds of its own.
    for name in "paper page coins card key latch switch slide snap pop crash swell chimes flexatone slapstick tick ocean".split():
        for path in sorted((INSTRUMENTS / name).glob("*.wav")):
            x = read(path)
            f, p = signal.welch(x.sum(axis=1), RATE, nperseg=min(4096, len(x)))
            rows.append(dict(file=str(path), source=f"instruments/{name}/{path.name}",
                             tags=dict(swell="cymbal swell riser", crash="cymbal crash").get(name, name),
                             length=round(len(x) / RATE, 3), peak=peak(x), weight=round(float(p[f < 240].sum() / p.sum()), 4),
                             brightness=round(float(p @ f / p.sum()))))
    return rows


def rank(query, length):
    words = set(re.findall("[a-z0-9]+", query.lower()))

    def score(row):
        tags = set(row["tags"].split())
        detail = set(re.findall("[a-z0-9]+", row["source"].split("/")[-1].lower()))
        match = 4 * len(words & tags) + 2 * len((words - tags) & detail)
        weight = ("heavy" in words) - ("light" in words)
        treble = ("bright" in words) - bool(words & {"soft", "dark"})
        timing = min(3, abs(math.log2(row["length"] / length))) if length else 0
        return match + weight * row["weight"] + treble * min(1, row["brightness"] / 5000) - timing

    return sorted(index(), key=score, reverse=True)


def find(query, length=None):
    """The best recording for the words. The nearest thing to nothing is refused, not played."""
    row = rank(query, length)[0]
    kinds = set(re.findall("[a-z0-9]+", query.lower())) - set("heavy light soft bright dark fast slow small big medium".split())
    if kinds and not kinds & set(re.findall("[a-z0-9]+", (row["tags"] + " " + row["source"].split("/")[-1]).lower())):
        raise LookupError(f"No recording for {query!r}. Tags: " + ", ".join(sorted({w for r in index() for w in r["tags"].split()})))
    return row


def clip(row, rate=1.):
    x = read(BANK / row["file"])
    if rate != 1:
        x = signal.resample_poly(x, 1000, round(rate * 1000), axis=0)
    return x


def sub(seconds=.8):
    t = np.arange(samples(seconds)) / RATE
    phase = 2 * np.pi * (48 * t + 3.6 * (1 - np.exp(-35 * t)))
    # Harmonics keep the knock audible below the phone speaker's passband.
    tone = np.tanh(2 * np.sin(phase)) + .16 * np.sin(6 * phase)
    return stereo((tone * np.exp(-7 * t))[:, None])


class Design:
    def __init__(self, seconds, seed):
        self.fx = np.zeros((samples(seconds), 2), "f")
        self.room = np.zeros_like(self.fx)
        self.rng = np.random.default_rng(seed)
        self.used = {}
        self.log = []

    def choose(self, query, length, variants=1):
        find(query, length)
        rows = rank(query, length)
        if query.startswith("footstep "):
            matches = [r for r in rows if r["tags"] == query]
            if matches:
                rows = matches
        variants = min(variants, len(rows))
        recent = self.used.setdefault(query, [])
        row = next((r for r in rows[:variants] if r["file"] not in recent), rows[0])
        recent.append(row["file"])
        if len(recent) >= variants:
            recent.pop(0)
        return row

    def recording(self, path, t, audio):
        x = read(path)
        pitch = audio.get("pitch", 1)
        if pitch != 1:
            x = signal.resample_poly(x, 1000, round(1000 * pitch), axis=0)
        pan = audio.get("pan", 0)
        x *= np.sqrt([1 - pan, 1 + pan]) * audio.get("gain", 1.)
        if "hitSec" in audio:
            at = samples(audio["hitSec"] / pitch)
        elif audio.get("align") == "start":
            at = 0
        elif audio.get("align") == "peak":
            at = peak(x)
        else:
            at = int(np.argmax(abs(x).max(axis=1) >= .1 * abs(x).max()))
        start = samples(t) - at
        add(self.fx, x, start)
        self.log.append(dict(source=path.name, cue=t, start=start, align=at))

    def place(self, t, x, gain, pan=0., name="", before=.04, after=None, decay=0):
        # Re-measure after pitching, filtering and trimming. A peak half way
        # through a reel shouldn't import all its previous takes.
        i = peak(x)
        x = x[max(0, i - samples(before)):i + samples(after) if after else None].copy()
        x *= np.sqrt([1 - pan, 1 + pan])
        edges(x, min(.003, peak(x) / RATE), .015)
        if decay:
            tail = x[peak(x):]
            tail *= np.exp(-np.arange(len(tail)) / samples(decay))[:, None]
        x *= gain / max(1e-7, np.max(abs(x)))
        start = samples(t) - peak(x)
        add(self.fx, x, start)
        self.log.append(dict(source=name, cue=t, start=start, peak=peak(x), gain=gain))

    def layer(self, kind, t, gain=.6, *, pan=0., length=.4, surface=None,
              speed=None, pitch=1., decay=0, key=91):
        def hit(query, level, rate=1., lag=0., variants=1, before=.035, after=length, fall=decay):
            row = self.choose(query, after, variants)
            self.place(t + lag, clip(row, rate * pitch), gain * level, pan,
                       row["source"], before, after, fall)
        if kind == "impact":
            hit("impact metal heavy", .53, 1.1, variants=4, after=.15)
            hit("impact soft heavy landing", .82, .76, variants=4)
            self.place(t, sub(), gain * .78, name="sub")
            hit("boom trailer", .4, .91, variants=3, after=2.8, fall=.82)
            hit("debris drop", .26, 1.18, .065, variants=3, after=.85)
        elif kind == "step":
            hit("footstep " + (surface or "wood"), 1., self.rng.uniform(.89, 1.08), variants=4)
            hit("cloth", .22, 1.16, -.025, variants=4)
        elif kind == "bell":
            # The one effect with a note in it: `key` is what it rings, so it can agree with the music.
            self.place(t, recorded("glock", key + 12 * math.log2(pitch)), gain, pan, "instruments/glock", decay=decay)
        elif kind == "whoosh":
            row = self.choose("whoosh organic airy", length, 3)
            x = clip(row)
            # Speed samples are equally spaced over the move. Integrating
            # playback rate bends pitch through acceleration and braking.
            v = np.array(speed if speed is not None else [0, .35, 1, .48, 0])
            if not v.any():
                return
            v = np.abs(v) / max(1e-6, np.max(abs(v)))
            curve = np.interp(np.linspace(0, len(v) - 1, samples(length)), np.arange(len(v)), v)
            pos = np.cumsum((.45 + curve * .88) * pitch)
            pos += row["peak"] - pos[curve.argmax()]
            y = np.stack([np.interp(pos, np.arange(len(x)), ch, left=0, right=0) for ch in x.T], 1)
            self.place(t, y * curve[:, None], gain, pan, row["source"], length)
        elif kind == "riser":
            row = find("trailer riser", length)
            x = clip(row)
            # The crest is the cut. Leave the following frame empty.
            n = samples(length)
            end = row["peak"] + 1
            x = signal.resample(x[max(0, end - n):end], n, axis=0)
            x *= np.linspace(0, 1, n)[:, None] ** 1.5
            edges(x, .02, .003)
            add(self.fx, x * gain / np.max(abs(x)), samples(t) - n)
            self.log.append(dict(source=row["source"], start=samples(t)-n, end=samples(t)))
        elif kind == "room":
            row = next(r for r in rank("ambience " + (surface or "room tone"), None)
                       if "ambience" in r["tags"])
            x = clip(row)
            n = samples(length)
            overlap = min(samples(.35), len(x) // 4)
            edges(x, overlap / RATE, overlap / RATE)
            bed = np.zeros((n, 2), "f")
            for start in range(0, n, len(x) - overlap):
                add(bed, x, start)
            add(self.room, edges(bed, .02, .2) * gain / np.max(abs(bed)), samples(t))
            self.log.append(dict(source=row["source"], start=samples(t), end=samples(t)+n))
        else:
            hit(kind, 1.)
