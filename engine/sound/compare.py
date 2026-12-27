"""Loudness-matched A/Bs, band measurements and spectrograms for finished renders."""
import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from PIL import Image, ImageDraw
from scipy import signal

from audio import RATE, db, ffmpeg, filter_audio, meter, read, rms, samples, write


def inspect(path, title):
    x = read(path)
    levels = meter(path)
    x *= db(-16 - levels["LUFS"])
    mono = x.mean(axis=1)
    phone = filter_audio(mono, [280, 6400], "bandpass")
    f, _, z = signal.stft(mono, RATE, nperseg=2048, noverlap=1568)
    mag = abs(z)
    p = (mag ** 2).sum(axis=1)
    p /= p.sum()
    bands = (30, 120, 300, 2000, 6000, 12000, 20000)
    balance = [round(float(10 * np.log10(p[(f >= a) & (f < b)].sum() + 1e-12)), 1)
               for a, b in zip(bands, bands[1:])]
    top = mag[(f > 8000) & (f < 16000)]
    active = top[:, np.max(top, axis=0) > .0003] + 1e-10
    flatness = np.exp(np.mean(np.log(active), axis=0)) / active.mean(axis=0)
    def level(a):
        return round(float(20 * np.log10(rms(a) / rms(x))), 2)
    window = samples(.4)
    blocks = x[:len(x) // window * window].reshape(-1, window, 2)
    worst = min((level(b.mean(axis=1)) - level(b) for b in blocks if rms(b) > .01 * rms(x)), default=0)
    stats = dict(**levels, mono_loss_db=level(mono), worst_active_mono_db=round(worst, 2),
                 phone_loss_db=level(phone), bands_db=balance,
                 high_flatness=round(float(np.median(flatness)), 3) if flatness.size else None)
    # Fixed dBFS palette and log-frequency axis across all sources.
    a = np.clip((20 * np.log10(mag + 1e-9) + 92) / 74, 0, 1)
    hz = np.geomspace(20000, 40, 180)
    image = a[np.searchsorted(f, hz)]
    palette = np.array([[7, 12, 27], [23, 49, 92], [61, 138, 154],
                        [250, 180, 80], [255, 250, 209]])
    rgb = np.stack([np.interp(image, np.linspace(0, 1, 5), c) for c in palette.T], axis=2)
    panel = Image.new("RGB", (1250, 252), (7, 12, 27))
    panel.paste(Image.fromarray(rgb.astype("uint8")).resize((1150, 180)), (72, 46))
    draw = ImageDraw.Draw(panel)
    draw.text((12, 8), title, fill="white", font_size=20)
    label = f'{levels["LUFS"]} LUFS     {levels["dBTP"]} dBTP      Band power (dB)    ' + "    ".join(map(str, balance))
    draw.text((385, 10), label, fill="#b8d7ec", font_size=16)
    for h in (16000, 8000, 2000, 300, 60):
        y = 46 + int(np.argmin(abs(hz - h)))
        draw.text((9, y-7), str(h), fill="#ccdae5", font_size=13)
    for s in range(0, int(len(mono) / RATE) + 1, 2):
        draw.text((72 + s * RATE / len(mono) * 1150, 228), f"{s}s", fill="#ccdae5", font_size=13)
    return stats, panel


def compare(folder, files):
    data = {}
    sheet = Image.new("RGB", (1250, 252 * len(files) + 40), (7, 12, 27))
    for i, (name, path) in enumerate(files):
        data[name], panel = inspect(path, name)
        sheet.paste(panel, (0, 252 * i))
    ImageDraw.Draw(sheet).text((12, sheet.height - 32),
        "All plots at -16 LUFS    |    Hz    30-120    120-300    300-2k    2-6k    6-12k    12-20k    |    Colour scale from -92 to -18 dBFS",
        fill="#b8d7ec", font_size=16)
    sheet.save(folder / "comparison.png")
    (folder / "comparison.json").write_text(json.dumps(data, indent=2))


def ab(folder, original):
    a, b = map(read, (original, folder / "master.wav"))
    if abs(len(a) - len(b)) > samples(.05):
        raise ValueError("A/B needs equal duration inputs")
    a = np.pad(a[:len(b)], ((0, max(0, len(b)-len(a))), (0, 0)))
    ma, mb = meter(original), meter(folder / "master.wav")
    # Use gain alone so dynamics and tonal balance are preserved.
    target = min(-14, *(m["LUFS"] - m["dBTP"] - 2 for m in (ma, mb)))
    pair = np.concatenate((a * db(target - ma["LUFS"]), b * db(target - mb["LUFS"])))
    write(folder / "AB.wav", pair, "PCM_24")
    if (folder / "picture.mp4").exists():
        # Looping a file with AAC would slip the second picture by one priming packet.
        with TemporaryDirectory(dir=folder) as tmp:
            video = Path(tmp) / "video.mp4"
            ffmpeg(["-i", folder / "picture.mp4", "-an", "-c:v", "copy", video])
            ffmpeg(["-stream_loop", "1", "-i", video, "-i", folder / "AB.wav",
                    "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "320k", folder / "AB.mp4"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--original", type=Path)
    p.add_argument("--reference", type=Path, action="append", default=[])
    args = p.parse_args()
    folder = args.folder
    paths = [("Master", folder / "master.wav")]
    if args.original:
        original = folder / "original.wav"
        ffmpeg(["-i", args.original, "-vn", "-ar", "48000", "-ac", "2", "-c:a", "pcm_f32le", original])
        ab(folder, original)
        paths.insert(0, ("Original", original))
    if (folder / "score.wav").exists():
        paths.append(("Score", folder / "score.wav"))
    for path in args.reference:
        paths.append((path.parent.parent.parent.name + " / " + path.stem, path))
    compare(folder, paths)
    x = read(folder / "master.wav")
    mono = filter_audio(x.mean(axis=1), [280, 6400], "bandpass")
    write(folder / "phone.wav", mono, "PCM_24")
