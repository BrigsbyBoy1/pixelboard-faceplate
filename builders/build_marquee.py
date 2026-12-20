#!/usr/bin/env python3
"""Pixel Board — movie marquee frame (approved design).

Bulb border with chasing bulbs (2-frame GIF), gold NOW SHOWING header,
white title lines, gold subtitle lines. One GIF = one flash write.

NOTE: the locked marquee look is the centered variant —
build_marquee_centered.py (title block vertically centered under the
header, balanced lines). This builder's top-anchored layout is retained
for reference only; new marquees go through the centered builder.

Usage:
    python3 build_marquee.py --title "HOME|ALONE 2" --subtitle "LOST IN|NEW YORK"
    Lines are separated by |. Title is white at scale 2 (drops to
    scale 1 if a line would not fit); subtitle is gold at scale 1.
Writes marquee.png (frame A preview) and marquee.gif.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_verge import F35  # noqa: E402
from build_cycle_gif import build as build_gif  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

W, H = 64, 54
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GOLD = (255, 210, 0)
BULB_ON = (255, 190, 0)
BULB_OFF = (110, 65, 0)


def text_width(s, scale, gap):
    return len(s) * (3 * scale + gap) - gap


def draw_text(d, x, y, s, scale, gap, color):
    cx = x
    for ch in s.upper():
        g = F35[ch]
        for r, row in enumerate(g):
            for c, bit in enumerate(row):
                if bit == "1":
                    d.rectangle([cx + c * scale, y + r * scale,
                                 cx + c * scale + scale - 1,
                                 y + r * scale + scale - 1], fill=color)
        cx += 3 * scale + gap


def draw_centered(d, y, s, scale, gap, color):
    w = text_width(s, scale, gap)
    draw_text(d, (W - w) // 2, y, s, scale, gap, color)


def bulb_positions(side_gap_y=None):
    pos = []
    for x in range(2, 62, 4):
        pos.append((x, 2))
        pos.append((x, 51))
    for y in range(6, 51, 4):
        if side_gap_y is not None and y == side_gap_y:
            continue  # leave a clean break where a full-width line crosses
        pos.append((2, y))
        pos.append((61, y))
    return pos


def render(title_lines, subtitle_lines, phase):
    img = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(img)
    y = 13
    for line in title_lines:
        scale = 2 if text_width(line, 2, 2) <= 56 else 1
        y += 13 if scale == 2 else 8
    sub_y = max(y + 1, 39)
    full_width_sub = any(text_width(s, 1, 1) > 56 for s in subtitle_lines)
    for i, (bx, by) in enumerate(bulb_positions(42 if full_width_sub else None)):
        color = BULB_ON if (i + phase) % 2 == 0 else BULB_OFF
        d.rectangle([bx, by, bx + 1, by + 1], fill=color)
    draw_centered(d, 6, "NOW SHOWING", 1, 1, GOLD)
    y = 13
    for line in title_lines:
        scale = 2 if text_width(line, 2, 2) <= 56 else 1
        draw_centered(d, y, line, scale, 2 if scale == 2 else 1, WHITE)
        y += 13 if scale == 2 else 8
    y = sub_y
    for line in subtitle_lines:
        draw_centered(d, y, line, 1, 1, GOLD)
        y += 6
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", required=True)
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--out", default="marquee.gif")
    args = ap.parse_args()
    title = [s for s in args.title.split("|") if s]
    subtitle = [s for s in args.subtitle.split("|") if s]
    here = os.path.dirname(os.path.abspath(__file__))
    fa = os.path.join(here, "marquee-frame-a.png")
    fb = os.path.join(here, "marquee-frame-b.png")
    render(title, subtitle, 0).save(fa)
    render(title, subtitle, 1).save(fb)
    out = os.path.join(here, args.out)
    build_gif(out, [fa, fb], 600)
    print("marquee:", args.title, "/", args.subtitle, "->", out)


if __name__ == "__main__":
    main()
