"""Facts about a finished film: holds where nothing lives, cuts, silences, and the frames either side of every cut.

It measures time, which reviewers (people skimming, and models most of all) miss. It doesn't measure taste:
a chosen hold and a forgotten one look the same here, so look before cutting.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

W = 216
DEAD_SHARE = .001      # under this share of pixels changing, a frame is dead
DEAD_RUN = 20          # frames
SILENT_DB = -45


def probe(film):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate", "-of", "json", film],
                         capture_output=True, text=True, check=True).stdout
    s = json.loads(out)["streams"][0]
    n, d = map(int, s["r_frame_rate"].split("/"))
    return s["width"], s["height"], n / d


def frames(film, h):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", film, "-vf", f"scale={W}:{h}:flags=area",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    size = W * h * 3
    while len(buf := p.stdout.read(size)) == size:
        yield np.frombuffer(buf, np.uint8).reshape(h, W, 3)


def runs(mask, least):
    """Stretches of True at least `least` long, as (first, last)."""
    edge = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return [(int(a), int(b) - 1) for a, b in zip(edge[::2], edge[1::2]) if b - a >= least]


def loudness(film, fps, count):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", film, "-vn", "-ac", "1", "-ar", "48000", "-f", "f32le", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, np.float32)
    if not len(a):
        return None
    hop = 48000 / fps
    db = [20 * np.log10(np.sqrt(np.mean(a[int(i * hop):int((i + 1) * hop)] ** 2)) + 1e-9)
          for i in range(min(count, int(len(a) / hop)))]
    return np.array(db)


def main():
    film = sys.argv[1]
    out = Path(sys.argv[2] if len(sys.argv) > 2 else Path(film).with_suffix("").as_posix() + "-life")
    out.mkdir(parents=True, exist_ok=True)
    w, h0, fps = probe(film)
    h = round(W * h0 / w / 2) * 2
    keep, moved, level, cut_score = [], [0.], [], [0.]
    prev = None
    for f in frames(film, h):
        keep.append(f)
        level.append(f.std())
        if prev is not None:
            d = np.abs(f.astype(int) - prev).max(2)
            moved.append(float((d > 12).mean()))
            # a cut changes most of the picture's coarse layout, which fast motion inside a shot rarely does
            a, b = (np.asarray(Image.fromarray(x).resize((12, 15), Image.BOX)).astype(int) for x in (f, prev))
            cut_score.append(float((np.abs(a - b).max(2) > 40).mean()))
        prev = f
    moved, cut_score, count = np.array(moved), np.array(cut_score), len(keep)

    cuts = [i for i in range(1, count) if cut_score[i] > .45 and cut_score[i] == cut_score[max(0, i - 4):i + 5].max()]
    dead = runs(moved[1:] < DEAD_SHARE, DEAD_RUN)
    dead = [(a + 1, b + 1) for a, b in dead]
    empty = [c for c in cuts for c in (c - 1, c) if level[c] < 12]
    db = loudness(film, fps, count)
    holes = [] if db is None else [(a, b) for a, b in runs(db < SILENT_DB, 4)]

    print(f"{film}: {count} frames, {count / fps:.1f} s")
    print(f"dead frames: {(moved[1:] < DEAD_SHARE).mean():.0%} of the film")
    print("holds where nothing lives (over 20 frames):", ", ".join(f"{a}-{b}" for a, b in dead) or "none")
    gaps = np.diff([0, *cuts, count])
    print(f"cuts: {len(cuts)}; shots {gaps.min()}-{gaps.max()} frames, middle {int(np.median(gaps))}")
    same = [cuts[i - 1] if i else 0 for i in range(len(gaps) - 3) if len(set(gaps[i:i + 4])) == 1]
    print("four equal shots in a row from:", ", ".join(map(str, same)) or "none")
    print("nearly blank first or last frames:", ", ".join(map(str, sorted(set(empty)))) or "none")
    if db is not None:
        print("true silences (under -45 dB):", ", ".join(f"{a}-{b}" for a, b in holes) or "none")
        steps = np.array([db[i:i + 6].max() - db[max(0, i - 6):i].max() for i in range(6, len(db) - 6)])
        print("biggest jumps in sound:", ", ".join(f"{int(i) + 6} (+{steps[i]:.0f} dB)" for i in best(steps, 5)))
    print("posters:", posters(keep, cuts, h, out / "posters.png"))


def best(v, n):
    v, picked = v.copy(), []
    for _ in range(n):
        i = int(v.argmax())
        picked.append(i)
        v[max(0, i - 30):i + 31] = -1e9
    return sorted(picked)


def posters(keep, cuts, h, path):
    """Every cut as last frame | first frame. Each has to work as a still, and the eye shouldn't have to travel."""
    pairs = [(c - 1, c) for c in cuts] + [(len(keep) - 1, 0)]
    cols, gap = 5, 10
    rows = -(-len(pairs) // cols)
    sheet = Image.new("RGB", (cols * (2 * W + gap), rows * (h + 22)), "#808080")
    pen = ImageDraw.Draw(sheet)
    for k, pair in enumerate(pairs):
        x, y = k % cols * (2 * W + gap), k // cols * (h + 22)
        for j, f in enumerate(pair):
            sheet.paste(Image.fromarray(keep[f]), (x + j * W, y + 18))
            pen.text((x + j * W + 4, y + 3), f"{f}{' loop' if k == len(pairs) - 1 else ''}", fill="white")
    sheet.save(path)
    return path


main()
