"""The four reviewers' pictures, each in a folder of its own so one can't see what another is told.

Two strips of the frame reader have three frames in reversed order. `key.json` says which, and which side of
each rival pair is ours. It is written beside the folders: keep it to yourself.
"""
import argparse
import json
import random
from pathlib import Path

import cv2
import numpy as np


def load(film, h):
    c, out = cv2.VideoCapture(str(film)), []
    while (got := c.read())[0]:
        f = got[1]
        out.append(cv2.resize(f, (round(f.shape[1] * h / f.shape[0]), h), interpolation=cv2.INTER_AREA))
    if not out:
        raise SystemExit(f"{film}: no frames")
    return out


def sheet(frames, cols, labels=None, h=None):
    rows, bar = [], 18 if labels else 0
    for k in range(0, len(frames), cols):
        row = []
        for j in range(k, k + cols):
            f = frames[min(j, len(frames) - 1)]
            if h:
                f = cv2.resize(f, (round(f.shape[1] * h / f.shape[0]), h), interpolation=cv2.INTER_AREA)
            cell = np.full((f.shape[0] + bar, f.shape[1] + 4, 3), 40, np.uint8)
            if j < len(frames):
                cell[bar:, :-4] = f
                if labels:
                    cv2.putText(cell, str(labels[j]), (3, 13), 0, .42, (255, 255, 255), 1, cv2.LINE_AA)
            row.append(cell)
        rows.append(np.hstack(row))
    return np.vstack(rows)


def shots(film):
    small = [cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (40, 50)).astype(float) for f in film]
    cuts = [0]
    for i in range(1, len(film)):
        if abs(small[i] - small[i - 1]).mean() > 28 and i - cuts[-1] >= 5:
            cuts.append(i)
    return list(zip(cuts, [*cuts[1:], len(film)]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("film", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--hits", required=True, help="frames where something is touched, with commas")
    p.add_argument("--rival", type=Path, help="a film the owner loves")
    p.add_argument("--beats", default="", help="name:from-to:from-to, ours then theirs, with commas")
    a = p.parse_args()
    ours, key = load(a.film, 500), {}
    n = len(ours)
    for name in ("stranger", "frames", "keeper", "rival"):
        (a.out / name).mkdir(parents=True, exist_ok=True)

    seen = list(range(5, n, max(1, n // 120)))
    for i in range(0, len(seen), 60):
        q = seen[i:i + 60]
        cv2.imwrite(str(a.out / f"stranger/sheet-{i // 60 + 1}.png"), sheet([ours[f] for f in q], 12, q, 210))

    hits = [int(h) for h in a.hits.split(",")]
    key["reversed"] = sorted(random.sample(hits, min(2, len(hits))))
    for h in hits:
        q = [min(n - 1, max(0, h - 4 + i)) for i in range(12)]
        strip = [ours[f] for f in q]
        if h in key["reversed"]:
            strip[5], strip[7] = strip[7], strip[5]
        cv2.imwrite(str(a.out / f"frames/hit-{h:05d}.png"), sheet(strip, 6, q, 420))

    rows = [[round(x + (y - 1 - x) * k / 5) for k in range(6)] for x, y in shots(ours)]
    for i in range(0, len(rows), 8):
        q = sum(rows[i:i + 8], [])
        cv2.imwrite(str(a.out / f"keeper/shots-{i // 8 + 1:02d}.png"), sheet([ours[f] for f in q], 6, q, 300))

    if a.rival:
        theirs = load(a.rival, 375)
        for i, beat in enumerate(filter(None, a.beats.split(",")), 1):
            name, x, y = beat.split(":")
            sides = []
            for film, span in ((ours, x), (theirs, y)):
                lo, hi = map(int, span.split("-"))
                sides.append(sheet([film[f] for f in np.linspace(lo, hi, 12).round().astype(int)], 6, h=375))
            first = random.random() < .5
            for r in (1, 2):   # the second round has the sides swapped: a pick that follows the side is no pick
                mine = "X" if first ^ (r == 2) else "Y"
                key[f"round{r}-{i} {name}"] = mine
                for side in "XY":
                    cv2.imwrite(str(a.out / f"rival/round{r}-{i}-{side}.png"), sides[side != mine])
    (a.out / "key.json").write_text(json.dumps(key, indent=2))
    print(f"{a.out}: {len(hits)} hits, {len(rows)} shots, {len(key) - 1} rival pairs. Don't show anyone key.json")


main()
