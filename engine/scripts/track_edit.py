# /// script
# requires-python = ">=3.12"
# dependencies = ["librosa"]
# ///
"""Plan a music edit on the track's bar lines, and score every join before anyone has to hear it.

    uv run track_edit.py music.mp3 --bar1 0.001 --bar 2.10526 --keep 6-9,86-89,101-104,131-
        [--allow BAR]

`--bar1` and `--bar` come from `track_map.py`'s `bar 1` and `tempo` lines. `--keep` lists the
bars to keep, in order, counted as `track_map.py` numbers them; `26` is one bar and `131-` runs to the end of the
file. Each join is scored by how much the bar after the cut sounds like the bar the original
would have played there:

    join     after bar 9 -> bar 86: harmony 0.95, timbre 0.96, level +7.4 dB   smooth

harmony is the cosine of the two bars' mean chroma, timbre of their mean MFCCs (bar 0 aside),
and level is the step in loudness across the cut. A join reads `smooth` with harmony 0.90 or
more and timbre 0.80 or more, `audible` otherwise, and `drop` when the bar after the cut opens
more than 4 dB under the bar before it: the section is cut off mid-phrase, not ended. A lift is
a choice (a louder section is how a drop lands); a fall belongs to the track, so keep the bars
across its own exit contiguous. A fall you mean (a declared release peak, or a cut straight
onto the final hit, whose attack carries it) is named with `--allow BAR`, the bar the join
lands on: its verdict reads `allowed fall` and does not fail the run.

The script writes no audio. The film plays the edit itself: one `AudioTrack` of the source per
kept range, placed from the same bar numbers (`sound.md`, "Edit the track"). The `keep` lines
say where each range lands in film seconds, and the `arc` line estimates the edit's shape from
the source's bar levels, so an edit can be judged before it is built.
"""

import argparse

import librosa
import numpy as np
from track_map import ending, level, loudness


def bars_of(spec, count):
    """`7-10,97-104,131-` to a list of (first, last) bar numbers, 1-based and inclusive."""
    ranges = []
    for part in spec.split(","):
        first, dash, last = part.partition("-")
        # `26` is one bar, `26-30` a range, `26-` bar 26 to the end of the file.
        ranges.append((int(first), int(last) if last else count if dash else int(first)))
    return ranges


def features(y, sr, starts, bar):
    """Mean chroma, mean MFCC, loudness (dB RMS) and first-beat loudness of every bar."""
    hop = 512
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop)
    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=20, hop_length=hop)[1:]
    rms = librosa.feature.rms(y=y, hop_length=hop)[0]
    def db(frames):
        return 20 * np.log10(max(float(np.sqrt(np.mean(frames**2))), 1e-9))

    rows = []
    for s in starts:
        a, b = int(s * sr / hop), int((s + bar) * sr / hop)
        if b <= a or b > chroma.shape[1]:
            rows.append(None)
            continue
        rows.append(
            (
                chroma[:, a:b].mean(axis=1),
                mfcc[:, a:b].mean(axis=1),
                db(rms[a:b]),
                db(rms[a : a + max((b - a) // 4, 1)]),
            )
        )
    return rows


def cosine(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("track")
    parser.add_argument("--bar1", type=float, required=True, help="start of bar 1, seconds")
    parser.add_argument("--bar", type=float, required=True, help="bar length, seconds")
    parser.add_argument("--keep", required=True, help="bars to keep, e.g. 6-9,86-89,101-104,131-")
    parser.add_argument("--allow", type=int, action="append", default=[], metavar="BAR",
                        help="a fall into this bar is intended (a release peak or the final hit)")
    args = parser.parse_args()

    y, sr = librosa.load(args.track, sr=22050, mono=True)
    length = len(y) / sr
    starts = np.arange(args.bar1, length, args.bar)
    count = len(starts)
    feats = features(y, sr, starts, args.bar)
    ranges = bars_of(args.keep, count)

    verdicts = []
    for (_, cut), (dest, _) in zip(ranges, ranges[1:]):
        expected, heard, before = feats[cut], feats[dest - 1], feats[cut - 1]
        if expected is None or heard is None or before is None:
            print(f"join     after bar {cut} -> bar {dest}: out of range")
            verdicts.append(False)
            continue
        harmony = cosine(expected[0], heard[0])
        timbre = cosine(expected[1], heard[1])
        step = heard[2] - before[2]
        # The cut is heard at the next bar's first beat, so a fall is read there.
        fall = heard[3] - before[2]
        verdict = (
            # A cut onto the final hit lands on its attack, whatever the harmony before it
            # (checked-twice-s5's bar 35 -> 44 at 0.26, which ears heard as a mild seam).
            f"allowed ({'harmony' if harmony < 0.90 else 'timbre'} change)" if (harmony < 0.90 or timbre < 0.80) and dest in args.allow
            else "audible" if harmony < 0.90 or timbre < 0.80
            else f"allowed fall ({fall:+.1f} dB into its first beat)" if fall < -4.0 and dest in args.allow
            else f"drop ({fall:+.1f} dB into its first beat)" if fall < -4.0
            else "smooth"
        )
        verdicts.append(verdict == "smooth" or verdict.startswith("allowed"))
        print(
            f"join     after bar {cut} -> bar {dest}: harmony {harmony:.2f}, timbre {timbre:.2f}, "
            f"level {step:+.1f} dB   {verdict}"
        )

    # The edit's own clock: where each kept range lands, and each kept bar's level in the source.
    loud = loudness(args.track)
    last_hit = ending(y, sr)[0]
    t, bars = 0.0, []
    for first, last in ranges:
        a = args.bar1 + (first - 1) * args.bar
        b = length if last >= count else args.bar1 + last * args.bar
        print(f"keep     bars {first}-{last} ({a:.3f}-{b:.3f} s of the file) at film {t:.3f} s")
        for k in range(first, min(last, count) + 1):
            s = args.bar1 + (k - 1) * args.bar
            if s < last_hit:
                bars.append((k, t + s - a, level(loud, s, min(s + args.bar, length))))
        t += b - a
    print(f"length   {t:.3f} s")

    # The same arc `track_map.py` prints, read off the source's bars in the edit's order. Levels
    # are against the edit's own mean, which stands in for its integrated loudness.
    body = [(k, at, lv) for k, at, lv in bars if lv is not None]
    if body:
        mean = 10 * np.log10(np.mean([10 ** (lv / 10) for _, _, lv in body]))
        opening = [lv for _, at, lv in body if at < 3.0] or [body[0][2]]
        loudest = max(body, key=lambda row: row[2])
        spread = max(lv for *_, lv in body) - min(lv for *_, lv in body)
        print(
            f"arc      (estimate) opens {10 * np.log10(np.mean([10 ** (lv / 10) for lv in opening])) - mean:+.1f} LU, "
            f"bars span {spread:.1f} LU, loudest bar {loudest[0]} (film {loudest[1]:.2f} s, {loudest[1] / t:.0%} through)"
        )
    raise SystemExit(0 if all(verdicts) else 1)


if __name__ == "__main__":
    main()
