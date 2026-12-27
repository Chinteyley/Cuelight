"""Generate performances, keep the best by measurement, and cut them to the picture on their own beats."""
import hashlib
import json
import math
import re
import subprocess
from functools import cache
from pathlib import Path

import numpy as np
from scipy import ndimage, signal

from audio import FILES, INSTRUMENTS, RATE, add, db, edges, filter_audio, read, rms, samples, stretch, write

MODEL = "acestep-v15-xl-turbo-Q5_K_M.gguf"
GPU = Path("/tmp/cuelight-bench/gpu.lock")  # shared by everything that renders on this Mac
NOTES = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
KEYS = dict(major=[6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88],
            minor=[6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def ace(request, folder, takes, guide=None, ways=({},)):
    """Takes of one piece. With a `guide`, that music is played again, `takes` times in each of the `ways`.
    The same request in the same folder is not played twice."""
    if not 1 <= takes <= 9:
        raise ValueError("The generator plays 1 to 9 takes at once")
    folder.mkdir(parents=True, exist_ok=True)
    request = dict(request, lyrics="[Instrumental]", vocal_language="unknown", output_format="wav24",
                   inference_steps=8, lm_seed=request["seed"], synth_model=MODEL)
    if guide is None:
        request["lm_batch_size"] = takes
        files = [folder / f"request{i}0.wav" for i in range(takes)]
    else:
        request.update(task_type="cover", synth_batch_size=takes, guide=hashlib.sha256(guide.read_bytes()).hexdigest())
        files = [folder / f"request{w}{i}.wav" for w in range(len(ways)) for i in range(takes)]
    path, text = folder / "request.json", json.dumps([dict(request, **w) for w in ways], indent=2)
    if path.exists() and path.read_text() == text and all(f.exists() for f in files):
        return files
    plans = [folder / f"request{i}.json" for i in range(takes if guide is None else len(ways))]
    for plan, way in zip(plans, ways):
        plan.write_text(json.dumps(dict(request, **way), indent=2))
    GPU.parent.mkdir(exist_ok=True)

    def run(tool, *args):
        # The model is in memory only while this process holds the lock.
        with (folder / f"{tool}.log").open("w") as log:
            subprocess.run(["lockf", "-k", GPU, FILES / "ace/build" / tool, "--models", FILES / "models", *args],
                           check=True, stdout=log, stderr=log)
    if guide is None:
        plan = folder / "plan.json"
        plan.write_text(json.dumps(request, indent=2))
        run("ace-lm", "--max-seq", "4096", "--request", plan)
        for i, p in enumerate(plans):
            (folder / f"plan{i}.json").replace(p)
    # Requests played together share the first one's strengths, so each way is a run of its own.
    for batch in [plans] if guide is None else [[p] for p in plans]:
        run("ace-synth", "--vae-chunk", "256", "--vae-overlap", "32", *(["--src-audio", guide] if guide else []), "--request", *batch)
    path.write_text(text)
    return files


def grid(x, beat, meter):
    """The take's own beat length and first downbeat, within 8% of the tempo it was asked for."""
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
        return float(power.max() / (flux.mean() + 1e-9)), float(period), float(power.argmax() * .005)
    strength, period, phase = max(scan(p) for p in beat * np.arange(.92, 1.081, .001))
    if strength < 1.5:
        return beat, 0., strength
    pulse = np.interp(np.arange(phase, t[-1], period), t, flux)
    first = np.argmax([pulse[i::meter].mean() for i in range(meter)])
    return period, float(phase + first * period), strength


def chroma(x, hop):
    """How much of each of the twelve notes sounds, every `hop` seconds."""
    n = samples(hop)
    f, _, z = signal.stft(x.mean(axis=1), RATE, nperseg=max(2 * n, 8192), noverlap=max(2 * n, 8192) - n)
    band = (f >= 60) & (f <= 2200)
    keys = np.round(69 + 12 * np.log2(f[band] / 440)).astype(int) % 12
    power = abs(z[band]) ** 2
    return np.sqrt(np.stack([power[keys == k].sum(axis=0) for k in range(12)]))


def parse_key(sheet):
    key = sheet.get("score", {}).get("key") or sheet.get("treatment", {}).get("key", "")
    match = re.match(r"([A-G])([b#]?)", key)
    if not match:
        return None
    note, accidental = match.groups()
    root = (NOTES[note] + (accidental == "#") - (accidental == "b")) % 12
    return root, "minor" if "minor" in key.lower() or key.endswith("m") else "major"


def tonic(sheet):
    key = parse_key(sheet)
    if not key:
        return []
    root = 48 + key[0]
    return [root, root + 7, root + 12, root + 12 + (3 if key[1] == "minor" else 4)]


def ring(x):
    """Percent of 8-16 kHz that whistles above its neighbours. A real band with cymbals has about 2."""
    f, _, z = signal.stft(x.mean(axis=1), RATE, nperseg=2048, noverlap=1024)
    power = (abs(z) ** 2).sum(axis=0)
    mag = np.log(abs(z[(f > 8000) & (f < 16000)][:, power > power.max() * 1e-4]) + 1e-9)
    above = mag - ndimage.median_filter(mag, (25, 1))
    return float((ndimage.uniform_filter1d(above, 5, axis=1) > 1.1).mean() * 100)


def polish(x):
    """Press whistling lines above 6 kHz down into the noise around them: generated cymbals ring like metal."""
    out = []
    for ch in x.T:
        f, _, z = signal.stft(ch, RATE, nperseg=2048, noverlap=1536)
        hi = f > 6000
        mag = np.log(abs(z[hi]) + 1e-9)
        base = ndimage.median_filter(mag, (31, 1))
        held = ndimage.uniform_filter1d(mag - base, 9, axis=1)
        z[hi] *= np.exp(-np.maximum(0, held - .9))
        out.append(signal.istft(z, RATE, nperseg=2048, noverlap=1536)[1][:len(x)])
    return np.stack(out, axis=1).astype("f")


def balance(x, target=(-7, -7.5, -7.5, -7, -9, -11.5, -16, -21, -28)):
    """Most of the way to a tonal balance, in dB an octave from 62 Hz up: by default that of recorded bands and
    finished film scores, since takes come out dark and heavy."""
    centers = 62.5 * 2. ** np.arange(9)
    f, p = signal.welch(x.mean(axis=1), RATE, nperseg=8192)
    have = np.array([10 * np.log10(p[(f >= c / 2 ** .5) & (f < c * 2 ** .5)].sum() + 1e-12) for c in centers])
    have -= 10 * np.log10((10 ** (have / 10)).sum())
    gain = np.clip(.8 * (np.array(target) - have), -10, 10)
    hz = np.geomspace(20, RATE / 2, 200)
    curve = db(np.interp(np.log2(hz), np.log2(centers), gain))
    taps = signal.firwin2(4097, np.concatenate(([0], hz)), np.concatenate((curve[:1], curve)), fs=RATE)
    y = signal.fftconvolve(x, taps[:, None], axes=0)[2048:2048 + len(x)].astype("f")
    return y * (rms(x) / rms(y))


def movements(sheet, briefs):
    """Runs of acts that share one performance. The music turns after a rest or where the energy leaps."""
    acts = sheet["acts"]
    if briefs:
        starts = {b["from"]: b for b in briefs}
    else:
        treatment, starts, last = sheet.get("treatment", {}), {}, None
        brief = treatment.get("musicBrief", sheet.get("score", {}).get("style", "orchestral music")).rstrip(".")
        for a in acts:
            e = a["energy"]
            if e > .12 and (last is None or e - last >= .35):
                mood = ("sparse, delicate, few instruments" if e < .5 else "gathering, building"
                        if e < .8 else "the full ensemble at its loudest, triumphant")
                starts[a["id"]] = dict(prompt=f"{brief}. {mood}. Live acoustic recording, instrumental film score",
                                       theme=bool(starts))
            last = e if e > .12 else None
    out = []
    for a in acts:
        if a["id"] in starts:
            out.append(dict(starts[a["id"]], name=a["id"], acts=[]))
        if a["energy"] > .12 and out:
            out[-1]["acts"].append(a)
    return out


class Take:
    def __init__(self, path, beat, meter):
        x = read(path)
        self.path, self.beat = path, beat
        period, phase, self.pulse = grid(x, beat, meter)
        self.bpm = 60 / period
        x = stretch(x[samples(phase):], period / beat)
        self.x = x * (.12 / rms(x))
        self.n = int(len(self.x) / samples(beat))
        beats = self.x[:self.n * samples(beat)].reshape(self.n, -1)
        self.level = 20 * np.log10(np.sqrt((beats ** 2).mean(axis=1)) + 1e-5)
        c = chroma(self.x, beat / 2)[:, 1::2][:, :self.n]
        self.chroma = (c / np.maximum(1e-9, np.linalg.norm(c, axis=0))).T
        self.end = self.ending()

    def ending(self):
        """Seconds of the last stroke, if the piece closes by itself and rings out."""
        hop = samples(.01)
        env = np.sqrt((self.x[:len(self.x) // hop * hop].reshape(-1, hop * 2) ** 2).mean(axis=1))
        env = ndimage.maximum_filter1d(env, 5)
        loud = np.flatnonzero(env > .35 * np.percentile(env, 90))[-1]
        rise = np.maximum(0, np.log(env[4:] + 1e-4) - np.log(env[:-4] + 1e-4))
        window = rise[max(0, loud - 160):loud]
        if len(window) < 40 or window.max() < .5 or loud * .01 > len(self.x) / RATE - .5:
            return None
        return (max(0, loud - 160) + int(window.argmax()) + 2) * .01

    def key(self, key):
        if not key:
            return 0.
        return float(np.corrcoef(np.roll(KEYS[key[1]], key[0]), self.chroma[:self.n].mean(axis=0))[0, 1])

    def cut(self, acts, start, stop, end, meter):
        """The stretch of the take that follows the acts, with its last stroke on `end` if there is one."""
        beat = self.beat
        n = math.ceil((stop - start) / beat - 1e-6)
        want = np.array([next((a["energy"] for a in acts if a["fromT"] <= start + (i + .5) * beat < a["toT"]),
                              acts[-1]["energy"]) for i in range(n)])
        if end is not None:
            n_end = (end - start) / beat
        floor = np.percentile(self.level, 90) - 20

        def cost(source):
            level = self.level[source]
            body = slice(None) if end is None else slice(0, max(1, round(n_end)))
            level, w = level[body], want[body]
            c = float(np.sqrt(np.mean((level - level.mean() - 14 * (w - w.mean())) ** 2)) / 6)
            c += 2 * float((level < floor).mean())
            return c + (max(0, level.mean() - level[0]) / 6 if w[0] >= .8 else 0)

        best = (np.inf, None)
        for bar in range(0, self.n - 1, meter):
            if end is None or self.end is None:
                if bar + n <= self.n:
                    c = cost(np.arange(bar, bar + n)) + (.8 if end is not None else 0)
                    best = min(best, (c, (bar * beat, None, None)), key=lambda b: b[0])
                continue
            # Begin on a downbeat, and move once to the approach to the take's own last stroke.
            tail = self.end - n_end * beat
            t0 = tail / beat
            for j in range(1, max(2, round(n_end) - 1)):
                k = round(t0 + j)
                if not 0 < k < self.n or bar + j >= self.n:
                    continue
                if abs(bar - t0) < .15:
                    c = 0.
                else:
                    # What follows the seam should be what would have followed it, and so before it.
                    c = 1.5 * (1 - float(self.chroma[bar + j] @ self.chroma[k]))
                    c += 1.5 * (1 - float(self.chroma[bar + j - 1] @ self.chroma[k - 1]))
                    c += abs(self.level[bar + j] - self.level[k]) / 6 + (0 if j % meter == 0 else .15)
                source = np.concatenate((np.arange(bar, bar + j), np.arange(k, k + n - j)))
                c += cost(np.minimum(source, self.n - 1))
                best = min(best, (c, (bar * beat, j * beat, tail + j * beat)), key=lambda b: b[0])
        c, edit = best
        if edit is None:
            raise ValueError(f"{self.path} is too short for {stop - start:.1f} s")
        size, (first, seam, second) = samples(stop - start), edit
        y = np.zeros((size, 2), "f")
        if seam is None:
            add(y, self.x[samples(first):samples(first) + size], 0)
        else:
            # The new stroke itself hides the join, so change over in the 12 ms before it.
            j, fade = samples(seam) - samples(.004), samples(.012)
            a = self.x[samples(first):samples(first) + j].copy()
            b = self.x[samples(second) - samples(.004) - fade:][:size - j + fade].copy()
            add(y, edges(a, 0, fade / RATE), 0)
            add(y, edges(b, fade / RATE, 0), j - fade)
        return y, dict(cost=round(float(c), 3), source=first, seam=seam, resumes=second, own_ending=seam is not None)


def table():
    """Which recording plays which key and how loud, from the studio's own measured list."""
    rows, name = {}, None
    text = (Path(__file__).resolve().parents[2] / "studio/audio/takes.blood").read_text()
    for line in text.splitlines():
        line = line.split()
        if line[:1] == ["@"]:
            name = line[1].split("|")[0]
            rows[name] = []
        elif name and len(line) >= 9 and line[0].isdigit():
            rows[name].append((int(line[0]), int(line[1]), float(line[2]), float(line[3])))
    return rows


@cache
def recorded(name, key, force=1.):
    rows = cache(table)()[name]
    layer = round(force * max(r[1] for r in rows))
    i = min(range(len(rows)), key=lambda i: (abs(rows[i][0] - key) if key else 0, abs(rows[i][1] - layer)))
    path = next(iter((INSTRUMENTS / name).glob(f"*-{i}.wav")), None)
    if path is None:
        raise FileNotFoundError("Run `cue instruments` for the recorded accents")
    x = read(path) * db(rows[i][3])
    if key:
        x = signal.resample_poly(x, 1000, round(1000 * 2 ** ((key - rows[i][0] - rows[i][2] / 100) / 12)), axis=0)
    return x[max(0, np.argmax(abs(x).max(axis=1) > .15 * abs(x).max()) - 48):]


def strike(bus, at, chord, seconds, gain, band=False):
    """One recorded chord: a grand piano, or brass, kick and crash where the whole band plays."""
    if not chord or at >= len(bus):
        return
    parts = [("piano", k, 1.) for k in chord]
    if band:
        parts = ([("trombone-stab", k - 12, 1.) for k in chord[:2]] + [("trumpet-stab", k + 12, .8) for k in chord]
                 + [("kick", 0, 1.), ("crash", 0, .5)] + [("piano", k, .5) for k in chord])
    x = np.zeros((min(samples(seconds), len(bus) - at), 2), "f")
    for name, key, level in parts:
        y = recorded(name, key)
        add(x, y * (level / abs(y).max()), 0)
    add(bus, edges(x, .0005, min(seconds * .45, .65)) * (gain / abs(x).max()), at)


def split(x):
    """Complementary median masks: percussive and sustained estimates that add up to the music."""
    parts = []
    for ch in x.T:
        _, _, z = signal.stft(ch, RATE, nperseg=2048, noverlap=1536)
        mag = np.abs(z)
        drums = ndimage.median_filter(mag, (15, 1)) ** 2
        notes = ndimage.median_filter(mag, (1, 15)) ** 2
        parts.append(signal.istft(z * drums / (drums + notes + 1e-15), RATE, nperseg=2048, noverlap=1536)[1][:len(x)])
    p = np.stack(parts, axis=1)
    return x - p, p


def judge(files, words):
    command = ["uv", "run", "-q", "--no-project", "--python", "3.12", "--with", "audiobox-aesthetics", "--with",
               "onnxruntime", "--with", "transformers", "--with", "soundfile", "--with", "scipy",
               "python", "-I", Path(__file__).with_name("judge.py"), "-w", words, *files]
    out = subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout
    return [json.loads(line) for line in out.splitlines() if line.startswith("{")]


def perform(sheet, briefs, out, takes):
    """The music for the whole film, each movement by its best take, and why it was the best."""
    beat, meter = 60 / sheet["bpm"], sheet.get("beatsPerBar", 4)
    key, seed = parse_key(sheet), sheet.get("seed", 7)
    parts = movements(sheet, briefs)
    longest = max(p["acts"][-1]["toT"] - p["acts"][0]["fromT"] for p in parts)
    base = dict(bpm=round(sheet["bpm"]), timesignature=str(meter), seed=seed,
                duration=math.ceil(max(20, longest + 4 * meter * beat)),
                keyscale=sheet.get("score", {}).get("key") or sheet.get("treatment", {}).get("key", ""))
    music, report, guide = np.zeros((samples(sheet["durationSec"]), 2), "f"), [], None
    end = next((e["t"] for e in sheet["events"] if e["id"] == "end"), None)
    for i, part in enumerate(parts):
        acts, folder = part["acts"], out / part["name"]
        start, stop = acts[0]["fromT"], acts[-1]["toT"]
        cover = {}
        if part.get("theme") and guide:
            # The first movement's tune again, in this movement's dress.
            cover = dict(audio_cover_strength=part.get("faith", .5))
        files = ace(dict(base, caption=part["prompt"], **cover), folder, part.get("takes", takes), guide if cover else None)
        rows = []
        for f in files:
            take = Take(f, beat, meter)
            y, edit = take.cut(acts, start, stop, end if i == len(parts) - 1 else None, meter)
            whistle = ring(y)
            write(folder / f"cut-{f.stem}.wav", balance(polish(y)))
            rows.append(dict(take=f.name, bpm=round(take.bpm, 1), pulse=round(take.pulse, 2),
                             key=round(take.key(key), 2), ring=round(whistle, 2), **edit))
        for row, ears in zip(rows, judge([folder / f"cut-{f.stem}.wav" for f in files], part["prompt"])):
            row.update(ears)
            # Ears first; then the key, the shape of the picture, the pulse and the whistle.
            row["total"] = round(row["CE"] + .5 * row["PQ"] + 4 * row["live"] + 1.5 * row["key"] - row["cost"]
                                 + min(1, row["pulse"] / 3) - .15 * max(0, row["ring"] - 2), 3)
        pick = max(rows, key=lambda r: r["total"])
        if part.get("use") is not None:
            pick = rows[part["use"]]
        add(music, read(folder / f"cut-{Path(pick['take']).stem}.wav"), samples(start))
        guide = guide or folder / pick["take"]
        report.append(dict(movement=part["name"], prompt=part["prompt"], picked=pick["take"], takes=rows))
        print(part["name"], json.dumps(pick), flush=True)
    (out / "takes.json").write_text(json.dumps(report, indent=2))
    return music, pick["own_ending"]


def arrange(sheet, music, own_ending):
    """Levels, stops and struck chords. Returns sustained and percussive stems."""
    beat, n = 60 / sheet["bpm"], len(music)
    gain = np.zeros(n, "f")
    acts = sheet["acts"]
    for i, a in enumerate(acts):
        s = slice(samples(a["fromT"]), samples(a["toT"]))
        if a["energy"] <= .12:
            continue
        gain[s] = db(-12 * (1 - a["energy"]))
        before = acts[i - 1]["energy"] if i else 0
        if .12 < before < a["energy"] < before + .35:
            # A gathering, not a step.
            m = min(samples(4 * beat), s.stop - s.start)
            gain[s.start:s.start + m] = np.linspace(db(-12 * (1 - before)), gain[s.start], m)
        elif before > a["energy"]:
            # The last chord falls by itself; don't pull it down as well.
            gain[s] = db(-12 * (1 - before))
        if i + 1 < len(acts) and acts[i + 1]["energy"] <= .12:
            m = samples(.025)
            gain[s.stop - m:s.stop] *= np.linspace(1, 0, m)
    notes, drums = split(music * gain[:, None])
    for bus in (notes, drums):
        bus[gain == 0] = 0
    events, chord = sheet.get("events", []), tonic(sheet)

    def loud(t):
        return next((a["energy"] >= .8 for a in acts if a["fromT"] <= t < a["toT"]), False)
    end = next((e["t"] for e in events if e["id"] == "end"), None)
    if end is not None and not own_ending:
        # No take closed by itself: stop the band and leave a recorded chord ringing.
        i = samples(end)
        for bus in (notes, drums):
            m = min(n, i + samples(.04))
            edges(bus[:m], 0, .04)
            bus[m:] = 0
        strike(notes, i, chord, sheet["durationSec"] - end, .46, loud(end - beat))
    for e in events:
        a = e.get("audio") or {}
        if a.get("hit") in ("stab", "accent", "drop"):
            keys = a.get("hitMidi") or chord
            strike(notes, samples(e["t"]), keys[-1:] if a["hit"] == "accent" else keys, beat * .93,
                   .3 * a.get("hitGain", 1), loud(e["t"]) and a["hit"] != "accent")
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
    return notes, drums
