"""Generate a continuous performance, then cut on the source bars to the picture."""
import fcntl
import json
import math
import re
import subprocess
from functools import cache

import numpy as np
from scipy import ndimage, signal

from audio import FILES, INSTRUMENTS, RATE, add, db, edges, filter_audio, read, rms, samples, stretch


def ace(request, folder, guide=None):
    # The planner and renderer are separate processes. Neither keeps GPU memory.
    folder.mkdir(parents=True, exist_ok=True)
    with (FILES / "ace.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = folder / "request.json"
        request.update(output_format="wav24", inference_steps=8, lm_seed=request["seed"],
                       vocal_language="unknown", lyrics="[Instrumental]")
        if guide is not None:
            request.update(task_type="cover-nofsq")
        path.write_text(json.dumps(request, indent=2))
        flags = ["--models", FILES / "models"]
        binaries = FILES / "ace" / "build"
        if guide is None:
            subprocess.run([binaries / "ace-lm", *flags, "--max-seq", "2048",
                            "--request", path], check=True)
            path = folder / "request0.json"
        else:
            flags += ["--src-audio", guide, "--ref-audio", guide]
        subprocess.run([binaries / "ace-synth", *flags, "--vae-chunk", "256",
                        "--vae-overlap", "32", "--request", path], check=True)
        return path.with_name(path.stem + "0.wav")


def plan(sheet):
    treatment = sheet.get("treatment", {})
    score = sheet.get("score", {})
    brief = treatment.get("musicBrief", score.get("style", "orchestral music"))
    energy = ["rest" if a["energy"] <= .12 else "delicate" if a["energy"] < .5
              else "building" if a["energy"] < .8 else "fortissimo" for a in sheet["acts"]]
    prompt = f"Original instrumental film score, {brief.rstrip('.')}. {', then '.join(energy)}. Final resolved chord and natural decay."
    bar = sheet.get("beatsPerBar", 4)
    seconds = 60 * bar / sheet["bpm"]
    return dict(caption=prompt, bpm=round(sheet["bpm"]), timesignature=str(bar),
                keyscale=score.get("key") or treatment.get("key", ""),
                duration=math.ceil(max(20, sheet["durationSec"] * 1.08 + 4 * seconds)),
                seed=sheet.get("seed", 7))


def grid(x, beat, meter):
    # Fold spectral attacks modulo the beat. Prefer kicks to half-beat hats.
    f, _, z = signal.stft(x.mean(axis=1), RATE, nperseg=1536, noverlap=1296)
    rise = np.maximum(0, np.diff(np.abs(z), axis=1))
    flux = rise.sum(axis=0) + 3 * rise[f < 180].sum(axis=0)
    flux = ndimage.gaussian_filter1d(flux, 2)
    t = (np.arange(len(flux)) + .5) * .005
    def scan(period):
        # Every candidate must explain the whole take, not a partial bin at its edge.
        times = np.arange(int(t[-1] / period))[:, None] * period + np.arange(0, period, .005)
        power = np.interp(times, t, flux).mean(axis=0)
        strength = float(power.max() / (flux.mean() + 1e-9))
        return strength, float(period), float(power.argmax() * .005)
    strength, period, phase = max(scan(p) for p in beat * np.arange(.92, 1.081, .001))
    if strength < 1.5:
        return beat, 0., strength
    pulse = np.interp(np.arange(phase, t[-1], period), t, flux)
    first = np.argmax([pulse[i::meter].sum() for i in range(meter)])
    return period, float(phase + first * period), strength


def split(x):
    """Complementary median masks. These are percussive and sustained estimates."""
    parts = []
    for ch in x.T:
        _, _, z = signal.stft(ch, RATE, nperseg=2048, noverlap=1536)
        mag = np.abs(z)
        drums = ndimage.median_filter(mag, (15, 1)) ** 2
        notes = ndimage.median_filter(mag, (1, 15)) ** 2
        _, y = signal.istft(z * drums / (drums + notes + 1e-15), RATE,
                            nperseg=2048, noverlap=1536)
        parts.append(y[:len(x)])
    p = np.stack(parts, axis=1)
    return x - p, p


def tonic(sheet):
    key = sheet.get("score", {}).get("key") or sheet.get("treatment", {}).get("key", "")
    match = re.match(r"([A-G])([b#]?)", key)
    if not match:
        return []
    note, accidental = match.groups()
    semitone = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
    root = 48 + semitone[note] + (accidental == "#") - (accidental == "b")
    third = 3 if "minor" in key.lower() or key.endswith("m") else 4
    return [root, root + 7, root + 12, root + 12 + third]


@cache
def piano(key):
    # The MF layer of the studio's measured Splendid Grand, not a repeated synth grain.
    keys = [43, 47, 50, 53, 56, 59, 62, 65, 69, 72, 76, 79]
    i = min(range(len(keys)), key=lambda i: abs(keys[i] - key))
    path = INSTRUMENTS / "piano" / f"grand-e3342054-{4*i+2}.wav"
    if not path.exists():
        raise FileNotFoundError("Run `cue instruments` for recorded accents and endings")
    x = signal.resample_poly(read(path), 1000, round(1000 * 2 ** ((key - keys[i]) / 12)), axis=0)
    onset = np.argmax(np.max(abs(x), axis=1) > .15 * abs(x).max())
    return x[onset:] / abs(x).max()


def strike(bus, at, chord, seconds, gain):
    if not chord:
        return
    n = min(samples(seconds), len(bus) - at)
    if n <= 0:
        return
    x = np.zeros((n, 2), "f")
    for key in chord:
        add(x, piano(key), 0)
    add(bus, edges(x, .0005, min(seconds * .45, .65)) * (gain / abs(x).max()), at)


def arrange(sheet, take, out):
    beat = 60 / sheet["bpm"]
    meter = sheet.get("beatsPerBar", 4)
    period, phase, confidence = grid(take, beat, meter)
    take = stretch(take[samples(phase):], period / beat)
    take *= .12 / rms(take)
    bar = beat * meter
    n = samples(sheet["durationSec"])
    music = np.zeros((n, 2), "f")
    edits = []
    skip = 0
    for a in sheet["acts"]:
        start, end = samples(a["fromT"]), samples(a["toT"])
        size, energy = end - start, a["energy"]
        if energy <= .12:
            continue
        # Keep phrases in order. A lift can skip quiet bars, leaving room for later acts.
        last = len(take) - (n - start)
        cursor = start + skip
        choices = [cursor + samples(i * bar) for i in range(3)
                   if cursor + samples(i * bar) <= last] or [cursor]
        def cost(i):
            level = rms(take[i:i + size])
            return abs(level - .18 * energy) + .013 * (i - cursor) / samples(bar)
        pos = min(choices, key=cost)
        phrase = take[pos:pos + size].copy()
        if len(phrase) < size:
            raise ValueError("Take too short for cue sheet after stretching")
        phrase *= min(3., .125 / rms(phrase)) * db(-12 * (1 - energy))
        add(music, edges(phrase, .002, .025), start)
        edits.append(dict(act=a["id"], source=pos / RATE, at=a["fromT"], energy=energy))
        skip = pos - start
    notes, drums = split(music)
    for a in sheet["acts"]:
        s = slice(samples(a["fromT"]), samples(a["toT"]))
        drums[s] *= np.clip((a["energy"] - .3) * 1.6, 0, 1)
        if a["energy"] <= .12:
            notes[s] = 0
    events = sheet.get("events", [])
    chord = tonic(sheet)
    stop = next((e["t"] for e in events if e["id"] == "end"), sheet["durationSec"] - beat)
    i = max(0, samples(stop))
    if i and i < n:
        for bus in (notes, drums):
            cut = min(n, i + samples(.04 if chord else .32))
            edges(bus[:cut], 0, (cut - i) / RATE)
            bus[cut:] = 0
        strike(notes, i, chord, (n-i) / RATE, .46)
    for e in events:
        a = e.get("audio") or {}
        hit = a.get("hit")
        if hit in ("stab", "accent", "drop"):
            keys = a.get("hitMidi") or chord
            strike(notes, samples(e["t"]), keys[-1:] if hit == "accent" else keys,
                   beat * .93, .32 * a.get("hitGain", 1))
    for span in sheet.get("score", {}).get("dynamics", []):
        for bus in (notes, drums):
            x = bus[samples(span["fromT"]):samples(span["toT"])]
            y = filter_audio(x, span["lowpassHz"], "lowpass") if span.get("lowpassHz") else x
            x += edges(y * db(span.get("gainDb", 0)) - x, .008, .008)
    for e in events:
        if (e.get("audio") or {}).get("hit") == "drop":
            i = samples(e["t"])
            for bus in (notes, drums):
                start = max(0, i - samples(beat))
                edges(bus[:start], 0, .012)
                bus[start:i] = 0
    (out / "edit.json").write_text(json.dumps(dict(bpm=60 / period, phase=phase,
        strength=confidence, edits=edits), indent=2))
    return notes, drums
