#!/usr/bin/env python3
"""Pixel Board — snowed-on Christmas countdown (static).

The scene AFTER the snowfall: no more flakes in the air, snow settled
on the tree, a drift at its base, a dusting on the ground. Same
countdown as build_countdown.py, rendered from the dot-free base in
build_countdown_snow.py, then the settled snow is drawn on top.

One static frame, one flash write — same cost as the plain countdown.

Usage:
    python3 build_countdown_snowed.py [--date YYYY-MM-DD] [--out DIR]
"""
import argparse
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_countdown as bc
from build_countdown_snow import base_frame

W, H = 64, 54

# Tree in the base frame: cx=14, top=9, rows top..top+25, trunk 35-38,
# stand 39-41 (red). DAYS is at y=36, x=31+, TO CHRISTMAS at y=47.
TREE_CX, TREE_TOP = 14, 9


def add_settled_snow(d):
    """Snow that has landed: caps on the tree, a drift at its base,
    a dusting on the ground."""
    # White cap on the tip, dust on the branch ends of the upper rows.
    for i in range(0, 9):
        y = TREE_TOP + i
        half = 1 + int(i * 0.42)
        if i == 0:
            d.rectangle([TREE_CX - half, y, TREE_CX + half, y],
                        fill=bc.WHITE)
        else:
            d.point((TREE_CX - half, y), fill=bc.WHITE)
            d.point((TREE_CX + half, y), fill=bc.WHITE)
    # Drift mounded under the tree's stand.
    d.rectangle([8, 42, 20, 42], fill=bc.WHITE)
    d.rectangle([10, 43, 18, 43], fill=bc.WHITE)
    # Dusting on the ground.
    for x in (2, 6, 24, 33, 47, 56, 61):
        d.point((x, 52), fill=bc.SNOW)
    for x in (12, 38, 51):
        d.point((x, 53), fill=bc.SNOW)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="YYYY-MM-DD (default: today)")
    ap.add_argument("--out", default=os.path.dirname(os.path.abspath(__file__)))
    args = ap.parse_args()
    today = (datetime.date.fromisoformat(args.date) if args.date
             else datetime.date.today())
    img, days = base_frame(today)
    from PIL import ImageDraw
    add_settled_snow(ImageDraw.Draw(img))
    native_path = os.path.join(args.out, "countdown-snowed.png")
    preview_path = os.path.join(args.out, "countdown-snowed-preview.png")
    img.save(native_path)
    bc.board_preview(img).save(preview_path)
    print(f"date={today} days_to_christmas={days} -> "
          f"{native_path}, {preview_path}")


if __name__ == "__main__":
    main()
