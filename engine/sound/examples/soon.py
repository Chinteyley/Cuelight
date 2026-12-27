"""Re-perform the isolated melody of Soon. Keep the rhythm section on the written grid."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage, signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audio import RATE, duck, edges, filter_audio, master, read, rms, samples, width, write
from score import ace


PARTS = {
    "line": "Bassoon and pizzicato violins in octaves, swung chamber music, wry and light",
    "tap": "A little wooden marimba melody under a bright glockenspiel, delicate staccato",
    "express": "Live French horns answered by heroic orchestral brass in octaves, forceful, cinematic",
    "food": "Lyrical solo cello, tender legato bow changes with restrained vibrato",
    "show": "Soaring live unison brass, bright stadium fanfare, tightly accented syncopation",
    "everyone": "A warm vibraphone doubling a clarinet, gentle jazz cadence resolving to G",
}


def chroma(x):
    # 125 ms windows, one comparison every sixteenth of a second. No time warping.
    f, _, z = signal.stft(x.mean(axis=1), RATE, nperseg=6000, noverlap=3000, nfft=24000)
    band = (f >= 90) & (f <= 2200)
    keys = np.round(69 + 12 * np.log2(f[band] / 440)).astype(int) % 12
    power = abs(z[band]) ** 2
    return np.sqrt(np.stack([power[keys == k].sum(axis=0) for k in range(12)]))


def fidelity(reference, take):
    x, y = chroma(reference), chroma(take)
    active = x.max(axis=0) > x.max() * .04
    x, y = x[:, active], y[:, active]
    hit = (x.argmax(axis=0) == y.argmax(axis=0)).mean()
    x -= x.mean(axis=0)
    y -= y.mean(axis=0)
    denom = np.linalg.norm(x, axis=0) * np.linalg.norm(y, axis=0)
    corr = ((x * y).sum(axis=0) / np.maximum(1e-12, denom)).mean()
    return {"chroma_r": round(float(corr), 3), "top_pc_agreement": round(float(hit), 3)}


def perform(guide, folder, name, seed, bpm):
    folder.mkdir(exist_ok=True)
    src = folder / "guide.wav"
    # Guard each side against VAE edge noise, without stretching across act boundaries.
    pad = samples(.4)
    x = np.pad(guide, ((pad, pad), (0, 0)))
    write(src, x * (.82 / abs(x).max()), "PCM_24")
    path = ace(dict(caption=PARTS[name] + ". Isolated melody only, no backing, no drums, no vocals.",
                    bpm=bpm, timesignature="4", seed=seed, duration=len(x) / RATE,
                    audio_cover_strength=.75, cover_noise_strength=.35), folder, src)
    raw = read(path)[pad:pad+len(guide)]
    if len(raw) != len(guide) or rms(raw) < 1e-5:
        raise ValueError(f"Invalid cover of {name}")
    return raw


def audience(film, n, surf):
    raw = film / "assets/sfx/raw"
    bed = np.zeros((n, 2), "f")
    for name, start, pan, level in (("applause", .2, -.5, .6), ("hurray", .5, .3, 1),
                                    ("applause", 6, .55, .55), ("hurray", 4, -.6, .7)):
        x = read(raw / f"{name}.flac")[samples(start):samples(start)+n]
        bed += x * np.sqrt([1-pan, 1+pan]) * level / rms(x)
    bed *= np.interp(np.arange(n), [0, samples(.8), surf-1, surf+samples(.12), n],
                     [1.3, .8, .7, 1.4, .9])[:, None]
    return edges(filter_audio(bed, 210, "highpass"), .004, .008)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("film", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--reuse", action="store_true", help="remix existing act takes")
    p.add_argument("--pilot", choices=PARTS)
    args = p.parse_args()
    film, out = args.film, args.out
    out.mkdir(parents=True, exist_ok=True)
    sheet = json.loads((film / "cues.resolved.json").read_text())
    parts = {name: read(film / "stems" / f"{name}.wav")
             for name in ("tune", "bass", "harmony", "drums", "effects")}
    tune = parts["tune"]
    fresh = np.zeros_like(tune)
    scores = {}
    for i, act in enumerate(sheet["acts"]):
        name = act["id"]
        if name == "hush":
            scores[name] = None
            continue
        if args.pilot and name != args.pilot:
            continue
        s = slice(samples(act["fromT"]), samples(act["toT"]))
        guide, folder = tune[s], out / name
        if args.reuse:
            raw = read(folder / "raw.wav")
        else:
            raw = perform(guide, folder, name, sheet["seed"] + i, sheet["bpm"])
            write(folder / "raw.wav", raw)
        # The guide determines the rests and articulation, not the pitches.
        env = ndimage.uniform_filter1d(np.mean(guide**2, axis=1), samples(.045))
        level = ndimage.uniform_filter1d(np.mean(raw**2, axis=1), samples(.045))
        raw_level = max(rms(raw), 1e-6)
        gain = np.sqrt(np.maximum(env, 0) / np.maximum(level, (.1 * raw_level)**2))
        fresh[s] = edges(raw * np.minimum(gain, 3 * rms(guide) / raw_level)[:, None], .003, .008)
        scores[name] = dict(raw=fidelity(guide, raw), delivered=fidelity(guide, fresh[s]))
        print(name, scores[name], flush=True)
    if args.pilot:
        return
    event = {e["id"]: e["sample"] for e in sheet["events"]}
    stop, resume = event["wake"], event["phones"]
    crowd = slice(event["drop"], stop)
    fx = parts["effects"]
    real = audience(film, stop - event["drop"], event["surf"] - event["drop"])
    fx[crowd] = real * (.88 * rms(fx[crowd]) / rms(real))
    backing = parts["harmony"] + parts["bass"] + parts["drums"]
    edges(backing[:stop], 0, .006)
    backing[stop:resume] = 0
    write(out / "tune.wav", fresh)
    score = width(fresh + backing, 1.02) * duck(fx, 1.5)
    write(out / "score.wav", score)
    write(out / "effects.wav", fx)
    levels = master(score + width(fx, 1.), out / "master.wav")
    (out / "levels.json").write_text(json.dumps(levels, indent=2))
    (out / "chroma.json").write_text(json.dumps(scores, indent=2))


if __name__ == "__main__":
    main()
