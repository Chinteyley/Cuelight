# /// script
# requires-python = ">=3.12"
# dependencies = ["librosa", "beat-this"]
# ///
"""Map a music track for a film: beat grid, bars, loudness arc and how it ends.

    uv run track_map.py audio/music.mp3 [--fit SECONDS] [--json]

Everything printed is an estimate from the signal. Tempo can read half or double, and the
bar line is a vote among a downbeat tracker's guesses, so confirm both on the waveform before
timing to them. The first run downloads that tracker's weights.
"""

import argparse
import json
import re
import subprocess

import librosa
import numpy as np

HOP = 256  # 11.6 ms at 22.05 kHz


def loudness(path):
    """Integrated LUFS, loudness range, true peak, and momentary loudness every 100 ms."""
    log = subprocess.run(
        [
            "ffmpeg",
            "-nostats",
            "-i",
            path,
            "-af",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    ).stderr
    rows = re.findall(r"t:\s*([\d.]+)\s+TARGET.*?M:\s*(\S+)", log)
    if not rows:
        raise SystemExit(f"ffmpeg could not read {path}")
    t = np.array([float(r[0]) for r in rows])
    m = np.array([float(r[1]) if r[1] not in ("-inf", "nan") else -120.0 for r in rows])
    summary = log[log.rfind("Summary:") :]

    def grab(pattern):
        return float(re.search(pattern, summary).group(1))

    return {
        "t": t,
        "m": m,
        "lufs": grab(r"I:\s*(-?[\d.]+) LUFS"),
        "lra": grab(r"LRA:\s*(-?[\d.]+) LU"),
        "peak": grab(r"Peak:\s*(-?[\d.]+) dBFS"),
    }


def level(loud, start, end):
    """Mean momentary loudness of a span, in LU against the whole track."""
    span = loud["m"][(loud["t"] >= start) & (loud["t"] < end)]
    if len(span) == 0 or span.max() < -70:
        return None
    return 10 * np.log10(np.mean(10 ** (span / 10))) - loud["lufs"]


def fit_line(index, times, tolerance):
    """Period and origin of evenly spaced events, dropping the ones off the line."""
    for _ in range(3):
        period, origin = np.polyfit(index, times, 1)
        keep = np.abs(times - (origin + index * period)) < tolerance
        if keep.sum() < 8:
            break
        index, times = index[keep], times[keep]
    scatter = float(np.median(np.abs(times - (origin + index * period))))
    return float(period), float(origin), len(times), scatter


def tracked(env, sr, body_end):
    """librosa's tracked beats, and a first beat period from a line through them."""
    _, frames = librosa.beat.beat_track(onset_envelope=env, sr=sr, hop_length=HOP)
    beats = librosa.frames_to_time(frames, sr=sr, hop_length=HOP)
    beats = beats[beats <= body_end]
    if len(beats) < 8:
        raise SystemExit("too few beats to fit a grid: is this track rhythmic?")
    # Number each beat by the median interval so a skipped beat does not bend the line.
    spacing = float(np.median(np.diff(beats)))
    index = np.round((beats - beats[0]) / spacing)
    return beats, fit_line(index, beats, 0.12 * spacing)[0]


def comb(env, sr, period, body_end):
    """How well a beat period fits: onset strength on its best-placed grid against the mean,
    and where that grid sits."""
    body = env[: int(body_end * sr / HOP)]
    slots = max(int(period / 0.012), 1)
    slot = (np.arange(len(body)) * HOP / sr % period / period * slots).astype(
        int
    ) % slots
    counts = np.maximum(np.bincount(slot, minlength=slots), 1)
    mean = np.bincount(slot, weights=body, minlength=slots) / counts
    best = int(mean.argmax())
    return float(mean[best] / body.mean()), (best + 0.5) / slots * period


def beat_grid(y, sr, env, beats, seed, body_end, model=None):
    """Beat period and phase near a seed period: a comb scan corrects the seed, then the
    tracked beats and the waveform's attacks sharpen the result. `model` is beat_this's
    beats, which settle the phase when the comb picks the off-beat."""
    # A tracker can wander by a percent or two over a track, so take the nearby period whose
    # grid collects the most onset strength.
    scan = seed * np.arange(0.96, 1.04, 0.0002)
    period = float(scan[int(np.argmax([comb(env, sr, p, body_end)[0] for p in scan]))])
    _, origin = comb(env, sr, period, body_end)
    # The scan steps by 0.02%. Where the tracked beats sit on its grid, a line through them
    # is finer.
    index = np.round((beats - origin) / period)
    near = np.abs(beats - (origin + index * period)) < 0.03
    if near.sum() >= 0.6 * len(beats):
        period, origin, _, _ = fit_line(index[near], beats[near], 0.03)
    # Off-beat hi-hats can out-score the kick in the comb, which puts the grid half a beat
    # late. beat_this hears the kick: when its beats sit nearer the half-beat than the beat,
    # move the grid onto them before the attacks are fitted.
    moved = ""
    if model is not None and len(model) >= 8:
        # Distances on the circle of one beat: a signed median cancels when beat_this's beats
        # straddle the half-beat.
        def off(o):
            return np.median(np.abs((model - o + period / 2) % period - period / 2))
        if off(origin + period / 2) < 0.5 * off(origin):
            origin += period / 2
            moved = "; moved half a beat onto beat_this's beats"

    # The onset detector reports a beat some 25 ms after its attack. The attack is the steepest
    # rise of a 1 ms level envelope near each grid point; the beats that share the commonest
    # offset from the grid are the ones the line is fitted through.
    step = sr // 1000
    power = np.convolve(y**2, np.ones(5 * step) / (5 * step), mode="same")[::step]
    rise = np.diff(10 * np.log10(np.maximum(power, 1e-12)), prepend=-120.0)
    rise = np.convolve(rise, np.ones(5) / 5, mode="same")
    t = np.arange(len(rise)) * step / sr
    reach = min(0.08, period / 4)
    index = np.arange(np.ceil((0.2 - origin) / period), (body_end - origin) / period)
    windows = [(t > g - reach) & (t < g + reach) for g in origin + index * period]
    attacks = np.array([t[w][rise[w].argmax()] for w in windows])
    offsets = attacks - (origin + index * period)
    counts, edges = np.histogram(offsets, bins=np.arange(-reach, reach + 0.01, 0.01))
    common = np.abs(offsets - (edges[counts.argmax()] + 0.005)) < 0.015
    if common.sum() >= max(16, 0.3 * len(index)):
        a_period, a_origin, kept, scatter = fit_line(
            index[common], attacks[common], 0.01
        )
        if scatter < 0.005:
            note = f"fit to {kept} attacks, scatter {scatter * 1000:.1f} ms{moved}"
            return a_period, a_origin % a_period, note
    note = f"attacks too soft to fit: the grid may sit 25 ms late{moved}"
    return period, origin % period, note


def model_beats(y, sr, body_end):
    """beat_this's beats and downbeats in the body, or the reason it could not run."""
    # Imported here so track_edit.py can borrow this module's loudness helpers without it.
    from beat_this.inference import Audio2Beats

    try:
        beats, downbeats = Audio2Beats(
            checkpoint_path="final0", device="cpu", dbn=False
        )(y, sr)
    except (OSError, RuntimeError) as error:
        return None, None, str(error)
    return beats[beats <= body_end], downbeats[downbeats <= body_end], None


def bar_votes(downbeats, period, phase):
    """How many downbeats fall on each of the grid's four beat phases."""
    return np.bincount(
        np.round((downbeats - phase) / period).astype(int) % 4, minlength=4
    )


def ending(y, sr):
    """Where the last hit lands, where the sound stops, and how it gets from one to the other."""
    step = sr // 1000
    power = np.convolve(y**2, np.ones(30 * step) / (30 * step), mode="same")[::step]
    db = 10 * np.log10(np.maximum(power, 1e-12))
    t = np.arange(len(db)) * step / sr
    body = float(np.percentile(db, 90))
    sound_end = float(t[np.where(db > body - 40)[0][-1]])
    # A hit is the level jumping 5 dB inside 30 ms while it is within 6 dB of the body. The
    # gate keeps flutter in a decaying tail from counting.
    hits = np.where((db[30:] - db[:-30] >= 5) & (db[30:] > body - 6))[0]
    last_hit = float(t[hits[-1] + 30]) if len(hits) else 0.0
    ring = sound_end - last_hit
    final = float(db[(t > sound_end - 0.5) & (t <= sound_end)].mean() - body)
    if ring < 1.0:
        return last_hit, sound_end, None, "the beat runs to the end: no ending"
    if final > -30 and len(y) / sr - sound_end < 0.3:
        # A ring-out cut short by a fade over its last second (`sound.md`, "End") is an ending.
        # Measured from the file's end: a quiet ring-out puts `sound_end` inside the fade.
        end = len(y) / sr
        before = float(db[(t > end - 1.1) & (t <= end - 0.9)].mean())
        tail = float(db[t > end - 0.1].mean())
        if before - tail >= 15:
            return last_hit, sound_end, ring, f"rings out {ring:.1f} s, faded over its last second"
        kind = f"holds {ring:.1f} s and is cut off still sounding: no ending"
        return last_hit, sound_end, None, kind
    return last_hit, sound_end, ring, f"rings out {ring:.1f} s"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("track")
    parser.add_argument(
        "--fit", type=float, metavar="SECONDS", help="runtime the film wants"
    )
    parser.add_argument("--json", action="store_true", help="print the map as one JSON object")
    args = parser.parse_args()

    loud = loudness(args.track)
    y, sr = librosa.load(args.track, sr=22050, mono=True)
    env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    last_hit, sound_end, ring, kind = ending(y, sr)

    # The two trackers can settle on different pulses. Half or double is one grid read at two
    # levels, which the BPM lane decides. Any other gap (160 BPM against 107) means one of them
    # is wrong, and the pulse to keep is the one whose grid the downbeats agree on.
    tracked_beats, first = tracked(env, sr, last_hit)
    seeds = [first]
    beats, downbeats, failure = model_beats(y, sr, last_hit)
    aside = ""
    if not failure and len(beats) >= 8:
        pulse = float(np.median(np.diff(beats)))
        ratio = pulse / seeds[0]
        if any(abs(ratio / octave - 1) < 0.04 for octave in (0.5, 2.0)):
            aside = f"; beat_this reads about {60 / pulse:.0f} BPM, the lane decides"
        elif abs(ratio - 1) > 0.04:
            seeds.append(pulse)
    grids = []
    for seed in seeds:
        period, phase, precision = beat_grid(
            y, sr, env, tracked_beats, seed, last_hit, None if failure else beats
        )
        votes = None if failure else bar_votes(downbeats, period, phase)
        share = votes.max() / votes.sum() if votes is not None and votes.sum() else 0.0
        grids.append((share, period, phase, precision, votes))
    kept = max(grids, key=lambda grid: grid[0])
    _, period, phase, precision, votes = kept
    for grid in grids:
        if grid is not kept:
            aside = f"; kept over {60 / grid[1]:.2f} BPM, where fewer downbeats agree"

    first_bar = phase if failure else phase + int(votes.argmax()) * period
    bar = 4 * period

    starts = np.arange(first_bar, sound_end, bar)
    levels = [level(loud, s, min(s + bar, sound_end)) for s in starts]
    body = [i for i, s in enumerate(starts) if s < last_hit and levels[i] is not None]
    loudest = max(body, key=lambda i: levels[i])
    rises = {i: levels[i] - levels[i - 1] for i in body if i - 1 in body}
    lift = max(rises, key=rises.get)
    opening = level(loud, starts[body[0]], starts[body[0]] + 3.0)
    spread = max(levels[i] for i in body) - min(levels[i] for i in body)
    # Keep the track's own ending: start on the bar line that leaves the wanted runtime.
    k = int(np.argmin(np.abs((sound_end - starts) - args.fit))) if args.fit else None

    if args.json:
        print(json.dumps({
            "track": args.track,
            "seconds": round(len(y) / sr, 2),
            "lufs": round(loud["lufs"], 1),
            "lra": round(loud["lra"], 1),
            "true_peak": round(loud["peak"], 1),
            "bpm": round(60 / period, 2),
            "beat": round(period, 5),
            "bar": round(bar, 5),
            "grid": {"phase": round(phase, 4), "precision": precision},
            "bar1": None if failure or not votes.sum() else round(first_bar, 4),
            "bar1_agree": None if failure or not votes.sum() else round(int(votes.max()) / int(votes.sum()), 2),
            "tempo_note": aside.removeprefix("; ") or None,
            "last_hit": round(last_hit, 2),
            "sound_end": round(sound_end, 2),
            "ring_out": None if ring is None else round(ring, 1),
            "ending": kind,
            "opens_lu": round(opening, 1),
            "spread_lu": round(spread, 1),
            "lift": {"bar": lift + 1, "start": round(starts[lift], 2), "lu": round(rises[lift], 1)},
            "loudest": {"bar": loudest + 1, "start": round(starts[loudest], 2),
                        "through": round(starts[loudest] / sound_end, 2)},
            "fit": None if k is None else {"bar": k + 1, "start": round(starts[k], 4),
                                           "runtime": round(sound_end - starts[k], 2)},
            "bars": [{"bar": i + 1, "start": round(s0, 4), "lu": round(v, 1)}
                     for i, (s0, v) in enumerate(zip(starts, levels)) if v is not None],
        }))
        return

    print(f"track    {args.track}  {len(y) / sr:.2f} s")
    print(
        f"levels   {loud['lufs']:.1f} LUFS, range {loud['lra']:.1f} LU, true peak {loud['peak']:.1f} dBTP"
    )
    print(
        f"tempo    {60 / period:.2f} BPM, beat {period:.5f} s, bar {bar:.5f} s (4/4 assumed{aside})"
    )
    print(f"grid     beats at {phase:.4f} s + n beats ({precision})")
    if failure or not votes.sum():
        print(
            f"bar 1    unknown, counted from the first beat: {failure and f'beat_this could not run ({failure})' or 'no downbeat fell on the grid'}"
        )
    else:
        print(
            f"bar 1    {first_bar:.4f} s ({votes.max()} of {votes.sum()} downbeats agree; under 80% is a guess)"
        )
    print(f"ending   last hit {last_hit:.2f} s, sound ends {sound_end:.2f} s: {kind}")

    print(
        f"arc      opens {opening:+.1f} LU, bars span {spread:.1f} LU, biggest lift {rises[lift]:+.1f} LU into "
        f"bar {lift + 1} ({starts[lift]:.2f} s), loudest bar {loudest + 1} ({starts[loudest]:.2f} s, "
        f"{starts[loudest] / sound_end:.0%} through)"
    )

    if args.fit:
        close = (
            f"last hit at {last_hit - starts[k]:.2f} s, ring-out to the end"
            if ring
            else "but this track has no ending"
        )
        print(
            f"fit      start at bar {k + 1} ({starts[k]:.4f} s): runtime {sound_end - starts[k]:.2f} s, {close}"
        )

    print("\n bar   start   LU vs track")
    for i, (start, value) in enumerate(zip(starts, levels)):
        if value is None:
            continue
        mark = " <- lift" if i == lift else " <- loudest" if i == loudest else ""
        tail = " (after the last hit)" if start + bar > last_hit else ""
        print(
            f"{i + 1:4d}  {start:6.2f}  {value:+6.1f}  {'#' * max(0, round(value + 18))}{mark}{tail}"
        )


if __name__ == "__main__":
    main()
