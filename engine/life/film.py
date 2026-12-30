"""Frames of a film, or of a folder of 0000.png."""
import argparse
import subprocess
from pathlib import Path

import cv2


def read_png(p):
    im = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
    if im is None:
        raise SystemExit(f"{p}: not a whole picture")
    if im.dtype != "uint8":
        im = (im / 257).round().astype("uint8")
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    if im.shape[2] == 4:  # What is clear shows as middle grey, so that a changed outline is seen.
        k = im[..., 3:] / 255
        im = (im[..., :3] * k + 128 * (1 - k)).round().astype("uint8")
    return im


def pngs(path):
    """{number: file} for a folder of 0000.png, in order"""
    if not path.exists():
        raise SystemExit(f"{path} isn't there")
    files = sorted((int(p.stem), p) for p in path.glob("*.png") if p.stem.isdigit())
    if not files:
        raise SystemExit(f"{path}: no frames")
    for (n, one), (m, two) in zip(files, files[1:]):
        if n == m:
            raise SystemExit(f"{path}: {one.name} and {two.name} are both frame {n}")
    return dict(files)


def frames(path, pick=None):
    """(number, picture) for every frame, in order. From a folder only the ones that `pick` wants, because reading takes the time"""
    path, n = Path(path), None
    if not path.exists():
        raise SystemExit(f"{path} isn't there")
    if path.is_dir():
        for n, p in pngs(path).items():
            if pick is None or pick(n):
                yield n, read_png(p)
    else:
        film = cv2.VideoCapture(str(path))
        while (got := film.read())[0]:
            n = 0 if n is None else n + 1
            yield n, got[1]
        promised = film.get(cv2.CAP_PROP_FRAME_COUNT)
        if n is not None and n + 1 < promised:  # The count is only a guess in a .mkv or a film cut without saving it anew: ffmpeg knows.
            look = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-f", "null", "-"], capture_output=True, text=True)
            if look.returncode or look.stderr:
                raise SystemExit(f"{path}: only {n + 1} of {promised:.0f} frames can be read, the file is damaged")
    if n is None:
        raise SystemExit(f"{path}: no frames")


def rate(path):
    """Frames a second, or None for a folder and for a file that is no film"""
    fps = cv2.VideoCapture(str(path)).get(cv2.CAP_PROP_FPS) if Path(path).is_file() else 0
    return round(fps, 2) if fps > 0 else None


def asked(spec):
    """'120,130-136' as a set of numbers"""
    out = set()
    for part in filter(None, spec.split(",")):
        a, dash, b = part.partition("-")
        if dash and (not b or int(b) < int(a)):
            raise argparse.ArgumentTypeError(f"{part} is no range, write it like 130-136")
        out |= set(range(int(a), int(b or a) + 1))
    return out


def told(numbers):
    """{120, 130, 131, 132} as '120, 130-132'"""
    out = []
    for n in sorted(numbers):
        if out and out[-1][1] == n - 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(f"{a}-{b}" if b > a else str(a) for a, b in out)


def width(im, w):
    return cv2.resize(im, (w, round(im.shape[0] * w / im.shape[1])), interpolation=cv2.INTER_AREA)
