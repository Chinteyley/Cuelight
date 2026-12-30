"""Big stills of a film, three a page, for somebody who looks for flaws the way a viewer does who pauses."""
import argparse
from pathlib import Path

import cv2
import numpy as np

from film import asked, frames, rate, told, width

WIDE = 660


def step(text):
    if int(text) < 1:
        raise ValueError
    return int(text)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("film", help="a film, or a folder of 0000.png")
    p.add_argument("out", type=Path, help="a new folder for the pages")
    p.add_argument("--every", type=step, help="every how many frames (half a second of a film, every picture of a folder)")
    p.add_argument("--also", type=asked, default=set(), help="more frames, like 120,130-136: held poses, and those around each contact")
    a = p.parse_args()
    every = a.every or max(1, round((rate(a.film) or 2) / 2))
    if any(a.out.glob("[0-9]*.jpg")):
        raise SystemExit(f"{a.out} holds the pages of an earlier look, name another folder")
    a.out.mkdir(parents=True, exist_ok=True)
    page, pages, seen, size = [], 0, set(), None

    def write():
        nonlocal pages
        blank = [np.zeros_like(page[0][1])] * (3 - len(page))
        cv2.imwrite(str(a.out / f"{page[0][0]:04d}.jpg"), np.hstack([im for _, im in page] + blank), [1, 92])
        pages += 1
        page.clear()

    for n, im in frames(a.film, pick=lambda n: not (n % every) or n in a.also):
        if n % every and n not in a.also:
            continue
        seen.add(n)
        size = im.shape
        im = width(im, min(WIDE, size[1]))
        cv2.putText(im, str(n), (8, 30), 0, 1, (0, 0, 255), 2, cv2.LINE_AA)
        page.append((n, im))
        if len(page) == 3:
            write()
    if page:
        write()
    if pages:
        print(f"{len(seen)} stills on {pages} pages in {a.out}, named after their first frame; {size[1]}x{size[0]}, shown {min(WIDE, size[1])} wide")
    if a.also - seen or not pages:
        raise SystemExit(f"not in {a.film}: {told(a.also - seen) or f'any frame at --every {every}'}")


main()
