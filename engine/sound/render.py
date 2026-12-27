"""Score and sound-design a resolved cue sheet, leaving the film untouched."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from audio import add, duck, edges, ffmpeg, filter_audio, harmonics, master, meter, read, samples, width, write
from effects import Design
from score import arrange, perform


def design(sheet, settings, film):
    d = Design(sheet["durationSec"], sheet.get("seed", 7))
    if room := settings.get("room"):
        d.layer("room", 0, length=sheet["durationSec"], **room)
    replacements = settings.get("events", {})
    for e in sheet["events"]:
        a = e.get("audio") or {}
        layers = replacements.get(e["id"])
        if layers is None:
            if a.get("file"):
                d.recording(film / a["file"], e["t"], a)
                continue
            name = a.get("sfx", "")
            if not name and a.get("hit") != "drop":
                continue
            kind = {"impact.boom": "impact", "cinema.hit": "impact", "whoosh.short": "whoosh",
                    "wood.knock": "impact wood", "ui.pop": "cartoon pop",
                    "switch.flip": "click switch", "confirm.chime": "ui confirmation",
                    "bell.strike": "bell", "": "impact"}.get(name, name.replace(".", " "))
            layers = [dict(kind=kind, gain=a.get("gain", .5), pan=a.get("pan", 0),
                           pitch=a.get("pitch", 1))]
        for layer in layers:
            d.layer(t=e["t"], **layer)
    return d


def mix(sheet, out, music, own_ending, settings, film):
    notes, drums = arrange(sheet, music, own_ending)
    d = design(sheet, settings, film)
    # A low, centered foundation and a little space around the foreground.
    music = width(harmonics(notes), 1.12)
    drums = width(drums, .86)
    fx = width(d.fx, 1.0)
    for delay, gain, pan in ((.018, .085, [.6, 1]), (.029, .06, [1, .6]), (.051, .04, [.8, 1])):
        add(d.room, filter_audio(fx, 4500, "lowpass") * gain * pan, samples(delay))
    music *= duck(fx, 4.5)
    drums *= duck(fx, 2.5)
    stems = dict(notes=music, drums=drums, effects=fx, room=width(d.room, 1.1))
    times = {e["id"]: e["t"] for e in sheet["events"]}
    silence = [(times.get(a, a), times.get(b, b)) for a, b in settings.get("silence", [])]
    for name, bus in stems.items():
        for start, end in silence:
            a, b = samples(start), samples(end)
            if name == "room" and settings.get("room_in_silence"):
                # A place doesn't stop when the music does.
                bus[a:b] *= settings["room_in_silence"]
                continue
            edges(bus[:a], 0, .012)
            bus[a:b] = 0
        edges(bus, .001, .2)
        write(out / (name + ".wav"), bus)
    write(out / "score.wav", music + drums)
    (out / "layers.json").write_text(json.dumps(d.log, indent=2))
    return master(sum(stems.values()), out / "master.wav", () if settings.get("room_in_silence") else silence,
                  sheet.get("masterTargetLufs", -14))


def picture(video, out):
    target = out / "picture.mp4"
    ffmpeg(["-i", video, "-i", out / "master.wav", "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", target])
    return meter(target)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sheet", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--design", type=Path)
    p.add_argument("--takes", type=int, default=4, help="performances to choose from, for each movement")
    p.add_argument("--video", type=Path)
    args = p.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    sheet = json.loads(args.sheet.read_text())
    settings = json.loads(args.design.read_text()) if args.design else {}
    music, own_ending = perform(sheet, settings.get("score"), out / "takes", args.takes)
    levels = {"wav": mix(sheet, out, music, own_ending, settings, args.sheet.resolve().parent)}
    if args.video:
        levels["aac"] = picture(args.video, out)
        if levels["aac"]["dBTP"] > -1 or not -16 <= levels["aac"]["LUFS"] <= -13:
            raise RuntimeError(f"AAC missed target: {levels['aac']}")
    print(json.dumps(levels, indent=2))
    (out / "levels.json").write_text(json.dumps(levels, indent=2))


if __name__ == "__main__":
    main()
