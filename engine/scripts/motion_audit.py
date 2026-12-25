# /// script
# dependencies = ["opencv-python-headless", "numpy"]
# ///
"""Diagnostic optical-flow audit for screen-recording camera motion.

Dense optical flow between consecutive frames (downscaled to 480 wide, scaled to 1920 px and
normalized to a 60 fps equivalent step) measures global frame motion (75th-percentile flow),
so a cursor or value ticking inside a held screen stays low while pans and zooms stand out.
Use on screen-recording demos (not intentional Canvas shatter/particle scenes).

    uv run motion_audit.py film.mp4 [--fast 12] [--still 1.5]
"""
import argparse
import sys

import cv2
import numpy as np

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("video")
ap.add_argument("--fast", type=float, default=12.0, help="px per frame (60 fps equiv at 1920 wide)")
ap.add_argument("--still", type=float, default=1.5, help="below this a frame counts as held camera")
a = ap.parse_args()

cap = cv2.VideoCapture(a.video)
if not cap.isOpened():
    print(f"motion_audit: could not open {a.video}", file=sys.stderr)
    sys.exit(2)

fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
# Normalize flow magnitude to 1920 wide and 60 fps equivalent per-frame velocity
k = (1920.0 / 480.0) * (fps / 60.0)
prev = None
mags = []
while True:
    ok, fr = cap.read()
    if not ok:
        break
    g = cv2.cvtColor(cv2.resize(fr, (480, max(1, int(480 * fr.shape[0] / fr.shape[1])))), cv2.COLOR_BGR2GRAY)
    if prev is not None:
        flow = cv2.calcOpticalFlowFarneback(prev, g, None, 0.5, 3, 21, 3, 5, 1.1, 0)
        mags.append(float(np.percentile(np.linalg.norm(flow, axis=2), 75)) * k)
    prev = g
cap.release()

if not mags:
    print("motion_audit: fewer than 2 frames; nothing to measure", file=sys.stderr)
    sys.exit(1)

m = np.array(mags)
t = np.arange(len(m)) / fps
fast = m > a.fast
held = m < a.still
print(f"frames {len(m)}  fps {fps:.2f}  duration {len(m)/fps:.2f}s")
print(f"peak {m.max():.1f} px/frame (60fps eq) at {t[m.argmax()]:.2f}s   median {np.median(m):.2f}")
print(f"above {a.fast} px/frame: {fast.mean()*100:.1f}% of runtime   held (<{a.still}): {held.mean()*100:.1f}%")

runs, i = [], 0
while i < len(m):
    if fast[i]:
        j = i
        while j < len(m) and fast[j]:
            j += 1
        runs.append((t[i], t[j - 1], m[i:j].max()))
        i = j
    else:
        i += 1
for s, e, pk in runs:
    if e - s >= 0.05:
        print(f"  fast {s:6.2f}-{e:6.2f}s  peak {pk:5.1f}")

sec = int(len(m) / fps) + 1
print("per second (p75 mean):", " ".join(f"{m[int(i*fps):int((i+1)*fps)].mean():.0f}" for i in range(sec) if int(i*fps) < len(m)))
