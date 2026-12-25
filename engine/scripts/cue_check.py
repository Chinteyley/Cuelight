# /// script
# requires-python = ">=3.12"
# dependencies = ["librosa"]
# ///
"""Check that each sound cue can be heard over the music without sitting on top of it.

    uv run cue_check.py --music audio/music.mp3 [--offset S] [--gain DB] FILE@SECONDS:GAIN_DB ...
    uv run cue_check.py --music audio/music.mp3 --timeline target/release/FILM [--signature key.wav] [--bed rain.wav]

A cue is written as the `timeline` command prints it: its file, its start in film seconds and
its gain. --offset is the music track's `.offset`, --gain its `gain_db`. With --timeline the
script asks the film itself (`FILM timeline --json`): every track but the music is a cue, read
from the music's folder, and the music's offset and gain come from its own tracks. A music edit
placed as several tracks of one file (`sound.md`, "Edit the track") is followed track by track,
so each cue is heard against the bar that plays under it in the film, with each placement's
fade curve, and a `.voice()` cue against the music ducked under it, judged only on being
heard: speech sits in front of the music, so it is never `over`. A cue is heard when its
loudest stretch rises over the music in a third-octave band from 200 Hz to 5 kHz, where a
phone speaker plays and a score leaves no gap a cue can only win in by measurement; a cue
with no music under it yet (on the hook's first frame) reads `alone`. It must also be heard
where it lands: in the 80 ms from its attack it rises over the music and beds in a phone band
too, else it reads `buried` (a cue whose loudest stretch is a tail can clear the music there
while its attack is masked). A `--lead` cue and a faded-in
one arrive on purpose and skip this. A cue whose energy above 8 kHz comes within 8 dB of the
music's whole level reads `harsh`: hiss over the score, however its phone bands compare. Exits 1 unless every
cue reads `clear`, `front` or `alone` and none is `late`.

Each cue also prints its attack: the first 5 ms window within 20 dB of the cue's loudest, as
the placement plays it (after its `.offset()`, gain and fade-in). A cue whose attack comes more than 2 frames
after its placement starts (at the film's rate with --timeline, else 60 fps) is `late`:
`.offset()` it past the lead-in. --lead names a cue file that
leads its move on purpose (a whoosh, a riser), which is not judged late.

--bed names a soundscape bed (`sound.md`, "Cues"): with --timeline its placements are part
of the score each cue is heard against, not cues themselves.

--signature names a cue file that is the film's sound signature (`treatment.md`): it plays at
the front of the mix, so up to 6 dB over the music reads `front` and passes; more is `over`.

This compares signal levels as a stand-in for hearing: a cue under the music in every band
is masked, and a cue louder than the music as a whole sits on top of it.
"""

import argparse
import json
import os
import subprocess
import sys

import librosa
import numpy as np

SR = 44100
CENTRES = 1000 * 2.0 ** (np.arange(-14, 13) / 3)  # third-octave bands, 40 Hz to 16 kHz
# The bands a phone speaker plays: a cue heard only at 40 Hz or 16 kHz is not heard on one.
PHONE = (CENTRES >= 198) & (CENTRES <= 8000)  # 17 bands, the 198 Hz band to the 8 kHz one
# A cue's body must win below 5 kHz: a score leaves the 6.3 and 8 kHz bands nearly empty, so a
# cue that wins only there is still masked by ear (think-fast-s2's tick and page, Nov 25 2026).
PRESENCE = (CENTRES >= 198) & (CENTRES <= 5100)  # 15 bands, 198 Hz to 5 kHz


def bands(x):
    """Energy in each third-octave band, in dB."""
    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x)), n=16384)) ** 2
    freqs = np.fft.rfftfreq(16384, 1 / SR)
    edges = [(c / 2 ** (1 / 6), c * 2 ** (1 / 6)) for c in CENTRES]
    return np.array(
        [
            10 * np.log10(spectrum[(freqs >= lo) & (freqs < hi)].sum() + 1e-12)
            for lo, hi in edges
        ]
    )


def body(cue):
    """The cue's loudest stretch, as long as the span holding 90% of its energy (20 to 200 ms)."""
    energy = np.cumsum(cue**2)
    span = np.searchsorted(energy, 0.95 * energy[-1]) - np.searchsorted(
        energy, 0.05 * energy[-1]
    )
    length = min(int(np.clip(span, 0.02 * SR, 0.2 * SR)), len(cue))
    windowed = energy[length - 1 :] - np.concatenate(
        ([0.0], energy[: len(cue) - length])
    )
    return int(windowed.argmax()), length


def attack(cue):
    """Seconds from the cue's first sample to its attack: the first 5 ms window within 20 dB
    of its loudest window. Breath or room noise before a voice or a hit sits further down."""
    win = int(0.005 * SR)
    n = len(cue) // win
    if not n:
        return 0.0
    rms = 10 * np.log10((cue[: n * win].reshape(n, win) ** 2).mean(axis=1) + 1e-12)
    return float(np.argmax(rms >= rms.max() - 20) * win / SR)


def landing(cue, under):
    """The cue against what plays under it, in dB, in its best phone band and 20 ms window of
    the 80 ms from its attack, and that band's centre. Both start at the attack."""
    win = int(0.02 * SR)
    margins = [np.where(PHONE, bands(cue[i : i + win]) - bands(under[i : i + win]), -np.inf) for i in range(0, 4 * win, win)]
    best = max(margins, key=np.max)
    return float(best.max()), float(CENTRES[best.argmax()])


def curve(kind, t):
    """fframes' FadeCurve gain for fade progress t in 0..1."""
    t = np.clip(t, 0, 1)
    if kind == "linear":
        return t
    if kind == "s_curve":
        return (1 - np.cos(t * np.pi)) / 2
    if kind == "exponential":
        return np.where(t > 0, 10 ** (-60 * (1 - t) / 20), 0.0)
    return np.sin(t * np.pi / 2)


def played(music, segments, t0, length):
    """The music the film plays for `length` samples from film second `t0`: every placement
    sounding there, with its fades, so a cue across a join hears both sides."""
    times = t0 + np.arange(length) / SR
    out = np.zeros(length)
    for begin, end, offset, gain, fade_in, fade_out, kind in segments:
        live = (times >= begin) & (times < end)
        if not live.any():
            continue
        at = times[live]
        index = ((at - begin + offset) * SR).astype(int)
        part = np.where(index < len(music), music[np.minimum(index, len(music) - 1)], 0.0)
        if fade_in:
            part *= curve(kind, (at - begin) / fade_in)
        if fade_out:
            part *= curve(kind, (end - at) / fade_out)
        out[live] += part * 10 ** (gain / 20)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--music", required=True)
    parser.add_argument(
        "--offset", type=float, default=0.0, help="seconds of the music skipped"
    )
    parser.add_argument("--gain", type=float, default=0.0, help="music gain in dB")
    parser.add_argument("--timeline", metavar="FILM", help="read every cue from this film binary's timeline")
    parser.add_argument("--signature", action="append", default=[], metavar="FILE",
                        help="a sound-signature cue file, allowed up to 6 dB over the music")
    parser.add_argument("--bed", action="append", default=[], metavar="FILE",
                        help="a soundscape bed: with --timeline, mixed under every cue instead of judged")
    parser.add_argument("--lead", action="append", default=[], metavar="FILE",
                        help="a cue that leads its move on purpose, so its attack is not judged late")
    parser.add_argument("cues", nargs="*", metavar="FILE@SECONDS:GAIN_DB")
    args = parser.parse_args()
    if args.bed and not args.timeline:
        parser.error("--bed needs --timeline: the bed's placements come from the film's timeline")
    # (file, film second, gain, offset into the file, length played or None, voice, fade in,
    # fade out, fade curve) of each cue.
    cues = []
    for spec in args.cues:
        path, _, placement = spec.rpartition("@")
        at, _, gain = placement.partition(":")
        cues.append((path, float(at), float(gain or 0), 0.0, None, False, 0.0, 0.0, "equal_power"))
    # (film start, film end, file offset, gain, fade in, fade out, fade curve) of each placement
    # of the music.
    segments = [(0.0, float("inf"), args.offset, args.gain, 0.0, 0.0, "equal_power")]
    duck = 0.0  # dB the music drops under a `.voice()` cue
    fps = 60
    beds = []  # (audio, placements) of each --bed, read from the timeline
    if args.timeline:
        timeline = json.loads(subprocess.run([args.timeline, "timeline", "--json"], capture_output=True,
                                             text=True, check=True).stdout)
        tracks, fps = timeline["audio"], timeline["fps"]
        folder = os.path.dirname(args.music)
        name = os.path.basename(args.music)
        def placements(file):
            return [
                (t["start_seconds"], t["end_seconds"], t["mix"]["offset"], t["mix"]["gain_db"],
                 t["mix"]["fade_in"], t["mix"]["fade_out"], t["mix"].get("fade_curve", "equal_power"))
                for t in tracks if t["file"] == file
            ]

        segments = placements(name) or segments
        ducks = [t["mix"]["duck"] for t in tracks if t["file"] == name and t["mix"].get("duck")]
        duck = ducks[0]["depth_db"] if ducks else 0.0
        beds = []
        for bed in {os.path.basename(b) for b in args.bed}:
            if not placements(bed):
                parser.error(f"--bed {bed}: no track of that file in the film's timeline")
            beds.append((librosa.load(os.path.join(folder, bed), sr=SR, mono=True)[0], placements(bed)))
        for track in tracks:
            if track["file"] != name and track["file"] not in {os.path.basename(b) for b in args.bed}:
                # Judge only what the placement plays: its `.offset()` skips the file's lead-in.
                cues.append((os.path.join(folder, track["file"]), track["start_seconds"], track["mix"]["gain_db"],
                             track["mix"]["offset"], track["end_seconds"] - track["start_seconds"],
                             track["mix"].get("voice", False), track["mix"]["fade_in"], track["mix"]["fade_out"],
                             track["mix"].get("fade_curve", "equal_power")))
    if not cues:
        parser.error("no cues: list them, or pass --timeline")
    signature = {os.path.basename(f) for f in args.signature}
    lead = {os.path.basename(f) for f in args.lead}

    music, _ = librosa.load(args.music, sr=SR, mono=True)
    failed = False
    for path, at, gain, offset, played_for, voice, fade_in, fade_out, kind in cues:
        cue, _ = librosa.load(path, sr=SR, mono=True)
        cue = cue[int(offset * SR) : None if played_for is None else int((offset + played_for) * SR)]
        if not len(cue):
            failed = True
            print(f"empty  {path} at {at:.2f} s: the placement plays nothing (offset {offset:g} s past the file's end)")
            continue
        cue = cue * 10 ** (gain / 20)
        if fade_in:
            cue = cue * curve(kind, np.arange(len(cue)) / SR / fade_in)
        if fade_out and played_for:
            # As played: a fade that starts early takes the cue's tail, its late transient too.
            cue = cue * curve(kind, (played_for - np.arange(len(cue)) / SR) / fade_out)
        start, length = body(cue)
        heard = cue[start : start + length]
        # The duck is judged at its depth: the cue's loudest stretch sits inside the voice.
        under = played(music, segments, float(at) + start / SR, length) * 10 ** ((duck if voice else 0) / 20)
        silent = 10 * np.log10((under**2).mean() + 1e-12) < -60
        for bed, placed in beds:
            under = under + played(bed, placed, float(at) + start / SR, length)
        if len(under) < length:
            under = np.pad(under, (0, length - len(under)))
        margin = np.where(PRESENCE, bands(heard) - bands(under), -np.inf)
        best = int(margin.argmax())
        overall = 10 * np.log10((heard**2).sum() + 1e-12) - 10 * np.log10(
            (under**2).sum() + 1e-12
        )
        # Energy above 8 kHz, as dB of the music under it: a phone band can read heard while
        # the rest is hiss (think-fast-s2's pen, 95% above 8 kHz, sprayed over the strings).
        power = np.abs(np.fft.rfft(heard)) ** 2
        hiss = overall + 10 * np.log10(power[np.fft.rfftfreq(len(heard), 1 / SR) > 8000].sum() / (power.sum() + 1e-12) + 1e-12)
        if margin[best] <= 0 or 10 * np.log10((heard**2).mean() + 1e-12) < -45:
            # Under the music in every band a phone plays, or too quiet to hear on its own.
            verdict = "buried"
        elif silent:
            # No music plays under it yet (a cue on the hook's first frame, over a bed at
            # most): heard, with no score for it to sit on top of.
            verdict = "alone"
        elif voice:
            # Speech belongs in front of the ducked music: it is judged on being heard, and
            # its level on the rendered mix (`levels`), not on a cue's ceiling.
            verdict = "clear"
        elif hiss > -8 and not silent:
            verdict = "harsh"
        elif overall > 0 and os.path.basename(path) in signature and overall <= 6:
            verdict = "front"
        elif overall > 0:
            verdict = "over"
        else:
            verdict = "clear"
        lag = attack(cue)
        # A cue is heard where it lands: an attack that leaves the mix flat is masked there,
        # however its loudest stretch compares. A lead and a fade-in arrive on purpose.
        onset = None
        if verdict in ("clear", "front", "over") and not fade_in and os.path.basename(path) not in lead:
            start, span = int(lag * SR), int(0.08 * SR)
            under = played(music, segments, float(at) + lag, span) * 10 ** ((duck if voice else 0) / 20)
            for bed, placed in beds:
                under = under + played(bed, placed, float(at) + lag, span)
            onset = landing(np.pad(cue[start : start + span], (0, max(0, span - len(cue) + start))), under)
            if onset[0] <= 0:
                verdict = "buried"
        late = round(lag * fps) > 2 and os.path.basename(path) not in lead
        failed |= verdict not in ("clear", "front", "alone") or late
        print(
            f"{verdict:6s} {path} at {float(at):.2f} s: {margin[best]:+.0f} dB against the {'score' if beds else 'music'} at "
            f"{CENTRES[best]:.0f} Hz, above it in {(margin > 0).sum()} of the {PRESENCE.sum()} bands from 200 Hz to 5 kHz, "
            f"{overall:+.0f} dB overall, {hiss:+.0f} dB above 8 kHz; attack {lag * 1000:.0f} ms in"
            + ("" if onset is None else f", {onset[0]:+.0f} dB at {onset[1]:.0f} Hz in the 80 ms from its attack")
        )
        if late:
            print(f"late   {path} at {float(at):.2f} s: its attack comes {lag * 1000:.0f} ms after the placement starts "
                  f"(2 frames at most, {2000 / fps:.0f} ms): .offset() it {offset + lag:.3f} s into the file, or name a deliberate lead with --lead")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
