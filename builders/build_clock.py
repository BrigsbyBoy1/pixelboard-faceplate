#!/usr/bin/env python3
"""Pixel Board — custom 12-hour clock frame.

The locked clock look: this is the clock. The panel's
built-in clock (dark-blue gradient, hard to read) is rejected — never
route "show the clock" to POST /clock.

Renders the current local time at the panel's native 64x54, matching the
the design:
- pure black background (dark blue renders poorly on this panel)
- time in white, chunky digits
- AM/PM in cyan at scale 2, centered (y0=27)
- date M/D in gold at scale 2, centered (y0=42)
12-hour time, never 24-hour.

Fix pass v2 (M4): the v1 builder drew the time at a fixed scale 4 from
x=6. A two-digit hour ("12:59") is 5 glyphs = 64 px wide at that scale,
so starting at x=6 pushed the last glyph 6 px past the right edge and
it was clipped. The time is now laid out dynamically: the largest
scale whose measured width fits the canvas with at least 1 px margin
on each side is chosen and the text is centered. Single-digit hours
keep the exact v3 geometry (scale 4, x0=6, y0=5); two-digit hours
drop to scale 3, centered.

Usage:
    python3 build_clock.py [--out DIR] [--time HH:MM] [--ampm AM|PM] [--date M/D]
    Defaults: now, in the machine's local timezone (America/New_York).
Writes clock-12h.png and clock-12h-preview.png.
"""
import argparse
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_verge import F35, board_preview  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

W, H = 64, 54
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
CYAN = (0, 255, 255)
GOLD = (255, 210, 0)

TIME_GAP = 1
TIME_SCALES = (4, 3, 2)      # tried largest first
TIME_MARGIN = 1              # minimum clear pixels on each side
TIME_BAND_H = 20             # the v3 scale-4 time band is 20 px tall


def draw_scaled(d, x, y, s, scale, color, gap=1):
    """Draw 3x5-font text with each font pixel as a scale x scale block.

    Advance per glyph is 3*scale + gap: the time uses gap 1, the
    AM/PM and date lines use gap 2 at scale 2, matching the v3 frame's
    measured geometry.
    """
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
    return cx


def text_width(s, scale, gap=1):
    return len(s) * (3 * scale + gap) - gap if s else 0


def time_layout(time_s):
    """(scale, x0, y0, width) for the time string, fitted to the canvas.

    Picks the largest scale in TIME_SCALES whose measured width leaves
    at least TIME_MARGIN clear pixels on both sides, centers the text
    horizontally, and centers it vertically inside the v3 time band
    (rows 5..24). Raises ValueError if nothing fits (cannot happen for
    real 12-hour times: "12:59" at scale 2 is 33 px wide).
    """
    for scale in TIME_SCALES:
        w = text_width(time_s, scale, gap=TIME_GAP)
        if w <= W - 2 * TIME_MARGIN:
            x0 = (W - w) // 2
            y0 = 5 + (TIME_BAND_H - 5 * scale) // 2
            return scale, x0, y0, w
    raise ValueError(f"time string {time_s!r} does not fit the panel")


def render(time_s, ampm, date_s):
    img = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(img)
    scale, x0, y0, _ = time_layout(time_s)
    draw_scaled(d, x0, y0, time_s, scale, WHITE, gap=TIME_GAP)
    w = text_width(ampm, 2, gap=2)
    draw_scaled(d, (W - w) // 2, 27, ampm, 2, CYAN, gap=2)
    w = text_width(date_s, 2, gap=2)
    draw_scaled(d, (W - w) // 2, 42, date_s, 2, GOLD, gap=2)
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=os.path.dirname(
        os.path.abspath(__file__)))
    ap.add_argument("--time", default=None, help="HH:MM (12-hour, no AM/PM)")
    ap.add_argument("--ampm", default=None, choices=["AM", "PM"])
    ap.add_argument("--date", default=None, help="M/D")
    args = ap.parse_args()

    now = datetime.now()
    time_s = args.time or f"{now.hour % 12 or 12}:{now.minute:02d}"
    ampm = args.ampm or ("PM" if now.hour >= 12 else "AM")
    date_s = args.date or f"{now.month}/{now.day}"

    img = render(time_s, ampm, date_s)
    native = os.path.join(args.out, "clock-12h.png")
    preview = os.path.join(args.out, "clock-12h-preview.png")
    img.save(native)
    board_preview(img).save(preview)
    print(f"clock: {time_s} {ampm} {date_s} -> {native}")


if __name__ == "__main__":
    main()
