"""Play a finished composition again, act by act, and put recorded effects under it.
The tune, the harmony, the tempo and the rests stay as written; each act keeps the performance that measures best,
which may be the one it had."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audio import FILES, RATE, add, db, duck, edges, filter_audio, harmonics, master, read, rms, samples, width, write
from effects import find
from render import design
from score import ace, balance, chroma, judge, polish

PAD = 1.
LIVE = "live studio recording, instrumental film score"
# from, to, and who plays. Between them the written recording stays: a phone's chime, one held violin note, the rest.
ACTS = dict(
    line=(0, 5, "Playful waiting room jazz. Solo bassoon with pizzicato violins and upright bass, light swing, dry comic chamber music, " + LIVE),
    express=(7, 13, "Heroic action film score. French horns and trombones play a bold unison theme over driving staccato cellos and violins, "
                    "electric bass, big symphony orchestra in a large hall, " + LIVE),
    food=(13, 19, "Tender love theme. Expressive solo cello with natural vibrato and bow noise, warm string section, clarinet, vibraphone and "
                  "soft piano, chamber orchestra in a warm hall, " + LIVE),
    show=(21, 26, "Triumphant stadium anthem. Brass section and soaring violins in unison, choir, bright trumpets, big bass, euphoric finale, " + LIVE),
    everyone=(32, 36, "Warm gentle jazz ending. Vibraphone and clarinet melody, pizzicato strings, bassoon, soft piano, upright bass, " + LIVE))
# How much of the performance the guide decides, and how much of its sound is left at the start. Plain "cover" loses the tune.
WAYS = [dict(task_type="cover-nofsq", audio_cover_strength=faith, cover_noise_strength=sound)
        for faith, sound in ((1., .3), (1., 0.), (.6, 0.))]


def fidelity(a, b):
    """Mean correlation of the twelve note strengths, eighth of a second by eighth. Unrelated music gives about 0.3."""
    x, y = chroma(a, .125), chroma(b, .125)
    n = min(x.shape[1], y.shape[1])
    on = x[:, :n].max(axis=0) > x.max() * .05
    x, y = (c[:, :n][:, on] - c[:, :n][:, on].mean(axis=0) for c in (x, y))
    return float(((x * y).sum(axis=0) / np.maximum(1e-9, np.linalg.norm(x, axis=0) * np.linalg.norm(y, axis=0))).mean())


def follow(take, written):
    """The take with the written rests, led by its slow loudness. Its timing needs no help: the guide keeps it on the beat."""
    def loudness(x):
        p = (x ** 2).mean(axis=1)
        for _ in range(2):
            p = ndimage.uniform_filter1d(p, samples(.2))
        return np.sqrt(np.maximum(0, p)) / rms(x) + .02
    y = take * np.clip(loudness(written) / loudness(take), 0, 1.8)[:, None]
    return y * (rms(written) / rms(y))


def perform(written, drums, out, seed, takes):
    """Every way of playing each act, judged with the drums it plays to."""
    fresh, report = written.copy(), {}
    for name, (a, b, prompt) in ACTS.items():
        cut, pad, folder = slice(samples(a), samples(b)), samples(PAD), out / "takes" / name
        folder.mkdir(parents=True, exist_ok=True)
        old = written[cut]
        guide = np.pad(old, ((pad, pad), (0, 0)))
        write(folder / "guide.wav", guide * (.8 / abs(guide).max()), "PCM_24")
        rows = [dict(mix="as written", chroma_r=1.)]
        parts = [old]
        files = ace(dict(caption=prompt, bpm=120, timesignature="4", keyscale="", duration=len(guide) / RATE, seed=seed),
                    folder, takes, folder / "guide.wav", WAYS)
        for i, f in enumerate(files):
            y = follow(balance(polish(read(f)[pad:pad + len(old)])), old)
            mixes = [("new", y)]
            if fidelity(old, y) >= .8:
                # The recorded instruments of the original give it bite, as long as both play the same notes.
                mixes.append(("both", y * .8 + old * .5))
            for mix, z in mixes:
                z = z * (rms(old) / rms(z))
                rows.append(dict(mix=mix, take=f.name, **WAYS[i // takes], chroma_r=round(fidelity(old, z), 3)))
                parts.append(z)
        files = []
        for i, z in enumerate(parts):
            files.append(folder / f"heard-{i}.wav")
            write(files[-1], z + drums[cut])
        for row, ears in zip(rows, judge(files, prompt)):
            row.update(ears, total=round(ears["CE"] + .5 * ears["PQ"] + 4 * ears["live"] + row["chroma_r"], 3))
        # The tune has to survive, so it counts, and below 0.7 nothing else does.
        best = max((i for i, r in enumerate(rows) if r["chroma_r"] >= .7), key=lambda i: rows[i]["total"])
        fresh[cut] = edges(parts[best].copy(), .004, .012)
        report[name] = dict(picked=rows[best], written=rows[0], all=rows)
        print(name, json.dumps(rows[best]), "written:", rows[0]["total"], flush=True)
    return fresh, report


def loudest(x, n):
    """The stretch of a long recording where most is going on."""
    power = np.cumsum(np.concatenate(([0], (x ** 2).mean(axis=1))))
    return x[int((power[n:] - power[:-n]).argmax()):][:n].copy()


def crowd(film, seconds, surf):
    """Thousands of real people: they burst out on the drop, and again when he is carried."""
    n = samples(seconds)
    bed = np.zeros((n, 2), "f")
    raw = film / "assets/sfx/raw"
    stadium = [FILES / "fx" / find(q)["file"] for q in ("SAS019 stadium crowd cheer", "SAS029 stadium crowd cheer", "SAS006 stadium crowd cheer")]
    for path, pan, level, late in ((stadium[0], -.15, 1., 0), (stadium[1], .3, .8, .03), (stadium[2], 0, .7, .06),
                                   (raw / "hurray.flac", -.5, .45, .02), (raw / "applause.flac", .5, .35, .1)):
        x = loudest(read(path), n)
        add(bed, edges(x, .06, .01) * np.sqrt([1 - pan, 1 + pan]) * level / rms(x), samples(late))
    t = np.arange(n) / RATE
    bed *= np.interp(t, [0, .5, surf - .4, surf + .15, seconds], [1., .8, .7, 1.25, 1.])[:, None]
    return filter_audio(bed, 180, "highpass")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("film", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--takes", type=int, default=2, help="performances of each act in each of three ways")
    args = p.parse_args()
    film, out = args.film, args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    sheet = json.loads((film / "cues.resolved.json").read_text())
    tune, harmony, bass, drums = (read(film / "stems" / f"{n}.wav") for n in ("tune", "harmony", "bass", "drums"))
    written = tune + harmony + bass
    notes, report = perform(written, drums, out, sheet["seed"], args.takes)
    at = {e["id"]: e["t"] for e in sheet["events"]}
    stop, resume = samples(at["wake"]), samples(at["phones"])
    for bus in (notes, drums):
        edges(bus[:stop], 0, .006)
        bus[stop:resume] = 0

    # The ticks, pats and tuned bells were fine. The van, the bite and the crowd are made again from recordings.
    settings = json.loads(Path(__file__).with_name("soon-design.json").read_text())
    d = design(dict(sheet, events=[e for e in sheet["events"] if e["id"] in settings["events"]]), settings, film)
    kept = read(film / "stems/effects.wav")
    for a, b in (("fall", "dark"), ("bite", "bliss"), ("drop", "wake")):
        edges(kept[:samples(at[a])], 0, .01)
        kept[samples(at[a]):samples(at[b])] = 0
        edges(kept[samples(at[b]):], .01, 0)
    d.fx += kept
    people = crowd(film, at["wake"] - at["drop"], at["surf"] - at["drop"])
    add(d.fx, people * (.6 * rms(notes[samples(at["drop"]):stop]) / rms(people)), samples(at["drop"]))
    # He wakes, and there never was a crowd.
    edges(d.fx[samples(at["night"]):stop], 0, .006)

    fx = width(d.fx, 1.)
    stems = dict(notes=width(harmonics(notes), 1.1) * duck(fx, 2.5), drums=width(drums, .9) * duck(fx, 1.5),
                 effects=fx, room=width(d.room, 1.1))
    for name, x in stems.items():
        write(out / f"{name}.wav", edges(x, .001, .2))
    write(out / "score.wav", stems["notes"] + stems["drums"])
    levels = master(sum(stems.values()), out / "master.wav")
    for name, (a, b, _) in ACTS.items():
        s = slice(samples(a), samples(b))
        # How clearly the tune alone is heard in the band, before and now.
        report[name]["tune_r"] = [round(fidelity(tune[s], x[s]), 3) for x in (written, notes)]
    (out / "acts.json").write_text(json.dumps(report, indent=2))
    (out / "layers.json").write_text(json.dumps(d.log, indent=2))
    (out / "levels.json").write_text(json.dumps(levels, indent=2))
    print(json.dumps(levels), {k: (v["picked"]["chroma_r"], v["tune_r"]) for k, v in report.items()})


if __name__ == "__main__":
    main()
