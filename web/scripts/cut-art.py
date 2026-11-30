"""Cuts the illustrations out of the design brief (the owner's AIMKIN-style concept) into
transparent PNGs for the site: the hero scene, the three card pets and the doodles.

The background is the brief's paper colour (#FDFAF7); each pixel's alpha comes from how
far its colour is from that paper, with a soft ramp so the pencil lines keep their
anti-aliasing. Run once when the art changes:

    python web/scripts/cut-art.py <brief.png> web/public/art
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

PAPER = (253, 250, 247)
LO, HI = 6.0, 38.0  # colour distance: the anti-aliasing ramp at the edge of the art
OPEN = 16.0  # paper-like enough to be background, if connected to the border
SEAL = 2  # px: outline gaps up to about twice this are closed

# name: (left, top, right, bottom) in the 1536x1024 brief
CROPS = {
    "hero": (468, 82, 1536, 606),
    "pet-bunny": (68, 626, 196, 734),
    "pet-frog": (346, 636, 476, 734),
    "pet-cat": (606, 640, 744, 738),
    "doodle-castle": (0, 892, 150, 1012),
    "doodle-crosshair": (182, 912, 250, 980),
    "doodle-bullet": (306, 932, 378, 972),
    "doodle-star": (420, 924, 460, 966),
    "doodle-trophy": (508, 914, 588, 990),
    "doodle-aim-higher": (656, 908, 844, 998),
    "doodle-cat": (940, 916, 1100, 1002),
    "doodle-target": (1150, 918, 1232, 996),
    "doodle-bullet-2": (1320, 928, 1396, 978),
    "doodle-bush": (1404, 884, 1536, 1010),
    "doodle-spark": (1468, 646, 1516, 694),
    "logo-star": (60, 22, 108, 66),
}
# text and UI of the brief that overlap a crop: painted with paper before cutting
ERASE = {
    "hero": [(468, 170, 726, 362)],  # the end of "aim." and "limits."
}


def cut(src: Image.Image, box: tuple[int, int, int, int], erase: list[tuple[int, int, int, int]]) -> Image.Image:
    im = src.copy()
    if erase:
        d = ImageDraw.Draw(im)
        for r in erase:
            d.rectangle(r, fill=PAPER)
    im = im.crop(box)
    w, h = im.size
    rgb = np.asarray(im, dtype=np.float32)
    dist = np.sqrt(((rgb - np.array(PAPER, dtype=np.float32)) ** 2).sum(axis=2))
    ramp = np.clip((dist - LO) / (HI - LO), 0.0, 1.0)
    # Only the paper CONNECTED to the crop's border is background: the white fur inside
    # the bunny's and the cat's outlines is as light as the paper and must stay opaque.
    # the pencil outline has 1-2 px gaps the paper would leak through: seal them by
    # thickening the lines first, then give the outside back the pixels it lost
    lines = ndimage.binary_dilation(dist >= OPEN, iterations=SEAL)
    labels, _ = ndimage.label(~lines)
    edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    outside = ndimage.binary_dilation(np.isin(labels, edge[edge > 0]), iterations=SEAL) & (dist < OPEN)
    # soften the boundary: one pixel around the outside keeps the anti-aliasing ramp
    near = ndimage.binary_dilation(outside, iterations=1) & ~outside
    a = np.where(outside, 0.0, np.where(near, np.maximum(ramp, 0.35), 1.0))
    alpha = Image.fromarray((a * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(0.5))
    out = im.convert("RGBA")
    out.putalpha(alpha)
    return out.crop(out.getbbox() or (0, 0, w, h))


def main(argv: list[str]) -> int:
    src = Image.open(argv[0]).convert("RGB")
    dest = Path(argv[1])
    dest.mkdir(parents=True, exist_ok=True)
    for name, box in CROPS.items():
        art = cut(src, box, ERASE.get(name, []))
        art.save(dest / f"{name}.png", optimize=True)
        print(f"{name}: {art.size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
