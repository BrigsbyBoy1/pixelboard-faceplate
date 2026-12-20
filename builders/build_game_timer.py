#!/usr/bin/env python3
"""Pixel Board — game timer frame.

Renders the remaining gaming time at the panel's native 64x54:
- gold GAME TIMER header at scale 1, centered
- remaining minutes big at scale 6, centered (white, red at <=5)
- gold MIN LEFT at scale 1 under the number
- a thin gold progress bar along the bottom that drains with time
At zero it renders the TIME UP frame instead (red, scale 3).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_verge import F35  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

W, H = 64, 54
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GOLD = (255, 210, 0)
RED = (255, 48, 48)
DIM = (90, 90, 90)


def draw_text(d, x, y, s, scale, color, gap=1):
    """3x5-font text; unknown glyphs (e.g. apostrophes) draw as blanks."""
    cx = x
    for ch in s.upper():
        g = F35.get(ch)
        if g is not None:
            for r, row in enumerate(g):
                for c, bit in enumerate(row):
                    if bit == "1":
                        d.rectangle([cx + c * scale, y + r * scale,
                                     cx + c * scale + scale - 1,
                                     y + r * scale + scale - 1],
                                    fill=color)
        cx += 3 * scale + gap
    return cx


def text_width(s, scale, gap=1):
    return len(s) * (3 * scale + gap) - gap if s else 0


def centered(d, y, s, scale, color, gap=1):
    draw_text(d, (W - text_width(s, scale, gap)) // 2, y, s, scale,
              color, gap)


def render(remaining_minutes, total_minutes=60):
    img = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(img)
    centered(d, 2, "GAME TIMER", 1, GOLD)
    if remaining_minutes <= 0:
        centered(d, 16, "TIME", 3, RED, gap=2)
        centered(d, 34, "UP", 3, RED, gap=2)
        return img
    color = RED if remaining_minutes <= 5 else WHITE
    centered(d, 12, str(remaining_minutes), 6, color, gap=2)
    centered(d, 44, "MIN LEFT", 1, GOLD)
    frac = max(0.0, min(1.0, remaining_minutes / float(total_minutes)))
    d.rectangle([4, 50, 59, 52], outline=DIM)
    fill_w = int(round(54 * frac))
    if fill_w > 0:
        d.rectangle([5, 51, 4 + fill_w, 51], fill=GOLD)
    return img
