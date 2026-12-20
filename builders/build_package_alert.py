#!/usr/bin/env python3
"""Pixel Board — package alert frame (native 64x54).

Drawn at the panel's native resolution, with the palette sampled
from the original design render:
- "PACKAGE" in gold-orange (255, 190, 60), F35 scale 2, top
- a tan cardboard box, centered: light lid (228, 190, 130), body
  (198, 148, 88), seam/tape shading (172, 124, 70), dark base edge
  (110, 74, 36), pale sparkles at its sides
- "AT THE DOOR" in white, F35 scale 1, bottom
- pure black background, like the other frames

The alert is pushed by a delivery watch when a "delivered" email
lands, and the view watcher holds it — exempt from the 10-minute
rule — until it is cleared.

Usage:
    python3 build_package_alert.py [--out DIR]
Writes package-alert.png and package-alert-preview.png.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_clock import draw_scaled, text_width  # noqa: E402
from build_verge import board_preview  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

W, H = 64, 54
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GOLD_ORANGE = (255, 190, 60)
BOX = (198, 148, 88)
BOX_LIGHT = (228, 190, 130)
BOX_MID = (172, 124, 70)
BOX_DARK = (110, 74, 36)
SPARKLE = (255, 238, 190)


def sparkle(d, cx, cy):
    pts = [(0, 0), (0, -1), (0, 1), (0, -2), (0, 2), (-1, 0), (1, 0),
           (-2, -1), (2, -1), (-2, 1), (2, 1)]
    for dx, dy in pts:
        d.point((cx + dx, cy + dy), fill=SPARKLE)


def render():
    img = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(img)
    # PACKAGE header, gold-orange, scale 2, centered, y=2
    w = text_width("PACKAGE", 2, gap=1)
    draw_scaled(d, (W - w) // 2, 2, "PACKAGE", 2, GOLD_ORANGE, gap=1)
    # Box: x 18..45, y 16..39
    d.rectangle([18, 16, 45, 39], fill=BOX)
    d.rectangle([18, 16, 45, 18], fill=BOX_LIGHT)      # lid top face
    d.rectangle([30, 16, 33, 39], fill=BOX_LIGHT)      # center tape
    d.line([(18, 20), (45, 20)], fill=BOX_DARK)        # lid seam
    d.rectangle([30, 20, 33, 20], fill=BOX_MID)        # tape over seam
    d.rectangle([18, 37, 45, 38], fill=BOX_MID)        # shaded base
    d.rectangle([18, 39, 45, 39], fill=BOX_DARK)       # bottom edge
    # Sparkles at the box's sides
    for cx, cy in ((9, 22), (9, 34), (54, 22), (54, 34)):
        sparkle(d, cx, cy)
    # AT THE DOOR, white, scale 1, centered, y=46
    w = text_width("AT THE DOOR", 1, gap=1)
    draw_scaled(d, (W - w) // 2, 46, "AT THE DOOR", 1, WHITE, gap=1)
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=os.path.dirname(os.path.abspath(__file__)))
    args = ap.parse_args()
    img = render()
    path = os.path.join(args.out, "package-alert.png")
    img.save(path)
    preview = os.path.join(args.out, "package-alert-preview.png")
    board_preview(img).save(preview)
    print(f"package alert: {path} (+ preview {preview})")


if __name__ == "__main__":
    main()
