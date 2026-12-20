#!/usr/bin/env python3
"""Pixel Board — snowy Christmas countdown (animated loop).

Renders the same countdown frame as build_countdown.py, but with snowflakes
falling across 12 frames, packed into one looping GIF via build_cycle_gif.

One flash write for the whole animation: the panel loops it from memory,
nothing writes again while it plays. 12 frames x 300 ms = 3.6 s loop.

Usage:
    python3 build_countdown_snow.py [--date YYYY-MM-DD] [--out DIR]
"""
import argparse
import datetime
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_countdown as bc
from build_cycle_gif import build as build_cycle, validate

W, H = 64, 54
FRAMES = 12
DURATION_MS = 300

# Flakes: (x0, y0, speed px/frame, bright). Fixed seed so the loop is stable.
_rng = random.Random(1234)
FLAKES = []
for _ in range(22):
    FLAKES.append((_rng.randrange(W), _rng.randrange(H),
                   2 if _rng.random() < 0.25 else 1,
                   _rng.random() < 0.30))


def base_frame(today):
    """Countdown frame without the static snow dots (they would freeze)."""
    from PIL import Image, ImageDraw
    christmas = datetime.date(today.year, 12, 25)
    days = (christmas - today).days
    img = Image.new("RGB", (W, H), bc.BG)
    d = ImageDraw.Draw(img)
    if days <= 0:
        bc.draw_tree(d, 32, top=7)
        bc.draw_text(d, bc.F57, 17, 41, "MERRY", bc.WHITE, 6)
        bc.draw_text(d, bc.F35, 14, 49, "CHRISTMAS", bc.RED, 4)
        return img, days
    bc.draw_tree(d, 14)
    num = str(days)
    if len(num) == 1:
        bc.draw_text(d, bc.F57, 34, 11, num, bc.WHITE, 0, scale=3)
    else:
        bc.draw_text(d, bc.F57, 28, 11, num, bc.WHITE, 18, scale=3)
    label = "DAY" if days == 1 else "DAYS"
    lx = 31 if label == "DAYS" else 34
    bc.draw_text(d, bc.F57, lx, 36, label, bc.GOLD, 6)
    bc.draw_text(d, bc.F35, 8, 47, "TO CHRISTMAS", bc.RED, 4)
    return img, days


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="YYYY-MM-DD (default: today)")
    ap.add_argument("--out", default=os.path.dirname(os.path.abspath(__file__)))
    args = ap.parse_args()
    today = (datetime.date.fromisoformat(args.date) if args.date
             else datetime.date.today())
    frame_dir = os.path.join(args.out, "_snow_frames")
    os.makedirs(frame_dir, exist_ok=True)
    paths = []
    for f in range(FRAMES):
        img, days = base_frame(today)
        from PIL import ImageDraw
        d = ImageDraw.Draw(img)
        for (x0, y0, speed, bright) in FLAKES:
            y = (y0 + speed * f) % H
            # gentle sideways drift: one pixel right every 4 frames
            x = (x0 + f // 4) % W
            d.point((x, y), fill=bc.WHITE if bright else bc.SNOW)
        p = os.path.join(frame_dir, f"frame-{f:02d}.png")
        img.save(p)
        paths.append(p)
    out = os.path.join(args.out, "countdown-snow.gif")
    build_cycle(out, paths, DURATION_MS)
    validate(out)
    print(f"date={today} days_to_christmas={days} frames={FRAMES} "
          f"duration_ms={DURATION_MS} -> {out}")


if __name__ == "__main__":
    main()
