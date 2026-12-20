#!/usr/bin/env python3
"""Pixel Board — movie marquee with the title block centered on the panel.

Same approved design as build_marquee.py (gold NOW SHOWING header, white
title, chasing bulb border) but the title lines are vertically centered in
the space between the header and the bottom border, instead of sitting at
the top. Use when the title is short enough that the top-anchored layout
leaves a big black void below it.

Usage:
    python3 build_marquee_centered.py --title "THE GRINCH|WHO STOLE|CHRISTMAS"
Writes <out> (default grinch-marquee-static.gif) plus frame A/B previews.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_marquee import (  # noqa: E402
    draw_centered, bulb_positions, text_width, GOLD, WHITE,
    BULB_ON, BULB_OFF, BLACK,
)
from build_cycle_gif import build as build_gif  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

W, H = 64, 54
HEADER_Y = 6
REGION_TOP = 13      # just below the header
REGION_BOTTOM = 49   # just above the bottom bulb row


def render(title_lines, phase):
    img = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(img)
    for i, (bx, by) in enumerate(bulb_positions(None)):
        color = BULB_ON if (i + phase) % 2 == 0 else BULB_OFF
        d.rectangle([bx, by, bx + 1, by + 1], fill=color)
    draw_centered(d, HEADER_Y, "NOW SHOWING", 1, 1, GOLD)
    # Title block: each scale-1 line is 5px tall on an 8px step.
    step = 8
    block_h = len(title_lines) * step - (step - 5)
    y = REGION_TOP + (REGION_BOTTOM - REGION_TOP - block_h) // 2
    for line in title_lines:
        draw_centered(d, y, line, 1, 1, WHITE)
        y += step
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", required=True)
    ap.add_argument("--out", default="grinch-marquee-static.gif")
    args = ap.parse_args()
    title = [s for s in args.title.split("|") if s]
    here = os.path.dirname(os.path.abspath(__file__))
    fa = os.path.join(here, "marquee-frame-a.png")
    fb = os.path.join(here, "marquee-frame-b.png")
    render(title, 0).save(fa)
    render(title, 1).save(fb)
    out = os.path.join(here, args.out)
    build_gif(out, [fa, fb], 600)
    print(f"centered marquee: {args.title} -> {out}")


if __name__ == "__main__":
    main()
