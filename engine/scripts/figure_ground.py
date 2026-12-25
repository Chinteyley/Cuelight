# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "pillow", "scipy"]
# ///
"""Measure a hero frame against model.md's size and figure-and-ground checks.

    uv run figure_ground.py frame.png mask.png [--portrait]

`mask.png` is the object alone, white on black, at the frame's size: the alpha of the
`three_d` render with the floor hidden (`model.md`'s `mask.pgm`), the SDF shader's coverage
drawn on black, or a render of the object in flat white. Prints the object's share of the frame width (height with
--portrait) and the mean luma of the object against a 40 px ring of ground round it, and
exits 1 when the share is under 60% or the difference under 0.25.
"""

import argparse
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation

parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
parser.add_argument("frame")
parser.add_argument("mask")
parser.add_argument("--portrait", action="store_true", help="measure the share of the height")
args = parser.parse_args()

frame = np.asarray(Image.open(args.frame).convert("RGB")).astype(float) / 255
mask = np.asarray(Image.open(args.mask).convert("L").resize(frame.shape[1::-1])) > 127
if not mask.any():
    sys.exit("the mask is empty")
luma = frame @ np.array([0.299, 0.587, 0.114])  # BT.601, as fframes tags its encode
ring = binary_dilation(mask, iterations=40) & ~mask
axis = 1 if args.portrait else 0
span = np.nonzero(mask.any(axis=axis))[0]
share = (span.max() - span.min() + 1) / mask.shape[1 - axis]
obj, ground = luma[mask].mean(), luma[ring].mean()
size_ok, sep_ok = share >= 0.60, abs(obj - ground) >= 0.25
print(f"{'ok' if size_ok else 'FAIL':5} size    {share:.0%} of the frame's {'height' if args.portrait else 'width'} (60% at least)")
print(f"{'ok' if sep_ok else 'FAIL':5} figure  object {obj:.3f}, ground ring {ground:.3f}: {abs(obj - ground):.3f} apart (0.25 at least)")
sys.exit(0 if size_ok and sep_ok else 1)
