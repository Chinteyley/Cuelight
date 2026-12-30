"""What a repair really changed: every stretch of frames that differs, how much and where.

The picture is looked at in tiles, 16 across. A frame differs when in one of them more than 2% of the dots changed
clearly (--over), or all of it got lighter or darker by more than 2 of 255. Frames that changed by less are named too,
look at those yourself. Compare drawn frames: saving a film changes dots, and smears a repair over the frames beside it.
Ends with exit code 1 when a frame is missing, or, with --allow, when anything else differs.
"""
import argparse
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from film import asked, frames, pngs, rate, read_png, told, width

SPOT, SHIFT = .02, 2


def pairs(new, old, only_new, only_old):
    """(number, new, old) for every frame both have. The rest go into the two sets."""
    a, b = next(new, None), next(old, None)
    while a or b:
        if b is None or a and a[0] < b[0]:
            only_new.add(a[0])
            a = next(new, None)
        elif a is None or b[0] < a[0]:
            only_old.add(b[0])
            b = next(old, None)
        else:
            yield a[0], a[1], b[1]
            a, b = next(new, None), next(old, None)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("new", type=Path)
    p.add_argument("old", type=Path)
    p.add_argument("--allow", type=asked, help="frames that may differ, like 100-160,300")
    p.add_argument("--out", type=Path, help="old, new and the difference in red, for the worst frame of each stretch (changed.jpg beside the new film)")
    p.add_argument("--over", type=int, default=24, help="a dot changed clearly when it differs by more than this, of 255")
    a = p.parse_args()
    a.out = a.out or a.new.resolve().with_name("changed.jpg")
    speeds = rate(a.new), rate(a.old)
    if None not in speeds and speeds[0] != speeds[1]:
        raise SystemExit(f"{a.new} has {speeds[0]} frames a second, {a.old} {speeds[1]}")

    def judge(n, new, was):
        if was.shape != new.shape:
            raise SystemExit(f"frame {n}: {new.shape[1]}x{new.shape[0]} against {was.shape[1]}x{was.shape[0]}")
        high, wide = new.shape[:2]
        grid = 16, max(1, round(16 * high / wide))
        apart = cv2.absdiff(new, was).max(2)
        if not apart.any():
            return n, "same", None
        dots = apart > a.over
        spots = cv2.resize(dots.astype(np.float32), grid, interpolation=cv2.INTER_AREA)
        light = np.abs(cv2.resize(new.astype(np.float32), grid, interpolation=cv2.INTER_AREA)
                       - cv2.resize(was.astype(np.float32), grid, interpolation=cv2.INTER_AREA)).max(2)
        tiles = (spots > SPOT) | (light > SHIFT)
        if not tiles.any():
            return n, "faint", None
        y, x = np.nonzero(tiles)
        box = np.array([x.min() * wide // grid[0], y.min() * high // grid[1], (x.max() + 1) * wide // grid[0], (y.max() + 1) * high // grid[1]])
        much = spots.mean() + light.mean() / 255
        red = new // 3
        red[..., 2] = cv2.max(red[..., 2], cv2.multiply(apart, 10))
        row = np.hstack([width(i, 360) for i in (was, new, red)])
        return n, "diff", (much, dots.mean(), light.max(), box, row)

    runs, have, faint, only_new, only_old = [], set(), set(), set(), set()

    def fold(items):
        for n, kind, info in items:
            have.add(n)
            if kind == "same":
                continue
            if kind == "faint":
                faint.add(n)
                continue
            much, share, lmax, box, row = info
            if not runs or runs[-1]["to"] != n - 1:
                runs.append({"from": n, "much": -1, "share": 0, "light": 0, "box": box})
            r = runs[-1]
            r["to"], r["share"], r["light"] = n, max(r["share"], share), max(r["light"], lmax)
            r["box"] = np.r_[np.minimum(r["box"][:2], box[:2]), np.maximum(r["box"][2:], box[2:])]
            if much > r["much"]:
                r["much"], r["worst"], r["row"] = much, n, row

    if a.new.is_dir() and a.old.is_dir():
        new_map, old_map = pngs(a.new), pngs(a.old)
        only_new |= new_map.keys() - old_map.keys()
        only_old |= old_map.keys() - new_map.keys()
        common = sorted(new_map.keys() & old_map.keys())
        with ThreadPoolExecutor(min(8, os.cpu_count() or 4)) as pool:
            fold(pool.map(lambda n: judge(n, read_png(new_map[n]), read_png(old_map[n])), common))
    else:
        fold(judge(n, new, was) for n, new, was in pairs(frames(a.new), frames(a.old), only_new, only_old))

    differ = {n for r in runs for n in range(r["from"], r["to"] + 1)}
    print(f"{len(have)} frames compared, {len(differ)} differ, {len(faint)} by less than counts here (in no tile more than {SPOT:.0%} of the dots over {a.over} of 255 apart, or its light by more than {SHIFT})")
    if faint:
        print(f"by less: {told(faint)}")
    for r in runs:
        print(f"{r['from']}-{r['to']}: up to {r['share']:.2%} of the dots, light up to {r['light']:.0f} of 255 in one place, inside x {r['box'][0]}-{r['box'][2]}, y {r['box'][1]}-{r['box'][3]}, worst {r['worst']}")
    if runs:
        for r in runs:
            cv2.putText(r["row"], str(r["worst"]), (6, 26), 0, .8, (0, 0, 255), 2, cv2.LINE_AA)
        rows = [r["row"] for r in sorted(runs, key=lambda r: -r["much"])[:12]]
        rows += [np.zeros_like(rows[0])] * (len(rows) % 2)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        if a.out.suffix not in (".jpg", ".png") or not cv2.imwrite(str(a.out), np.vstack([np.hstack(rows[i:i + 2]) for i in range(0, len(rows), 2)])):
            raise SystemExit(f"{a.out}: can't write a picture there, name a .jpg")
        print(f"old, new, difference{f' (the 12 biggest of {len(runs)})' if len(runs) > 12 else ''}: {a.out}")

    wrong = [f"missing in {path}: {told(gone)}" for path, gone in ((a.new, only_old), (a.old, only_new)) if gone]
    every = have | only_new | only_old
    if holes := set(range(min(every), max(every) + 1)) - every:
        wrong.append(f"missing in both: {told(holes)}")
    if a.allow is not None and differ - a.allow:
        wrong.append(f"changed outside --allow: {told(differ - a.allow)}" + (" (a saved film smears a change over the frames beside it, compare the drawn frames)" if any(speeds) else ""))
    if wrong:
        raise SystemExit("\n".join(wrong))


main()
