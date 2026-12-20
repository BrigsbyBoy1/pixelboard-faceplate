#!/usr/bin/env python3
"""Pixel Board — NFL Sunday schedule cycle.

Same visual language as build_games_today.py: pure black, gold header
scale 1, full team names white scale 1 centered (away on the first
line, "AT <home>" on the second), gold divider, kickoff time +
channel gold scale 1 at the bottom.
One frame per game, packed into one cycling GIF (10s per frame) by
build_cycle_gif.py — one flash write for the whole slate.

The GAMES list below is EXAMPLE data. Swap in this week's slate
before game day; the format is (away, home, "kickoff + channel").
See examples/example_slate.txt.

Usage:
    python3 build_nfl_sunday.py
Writes nfl-sunday-cycle.gif in this directory.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_clock import draw_scaled, text_width  # noqa: E402
from build_cycle_gif import build as build_gif  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

W, H = 64, 54
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GOLD = (255, 210, 0)

HEADER = "NFL SUNDAY"
GAMES = [
    ("RIVER CITY", "PORTLAND", "1:00 PM FOX"),
    ("CAPITAL CITY", "BAY CITY", "1:00 PM CBS"),
    ("NORTHFIELD", "SOUTHGATE", "4:25 PM CBS"),
]


def render(team1, team2, bottom):
    # Full names at scale 1, centered: away on the first line,
    # "AT <home>" on the second.
    img = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(img)
    w = text_width(HEADER, 1, gap=1)
    draw_scaled(d, (W - w) // 2, 2, HEADER, 1, GOLD, gap=1)
    w = text_width(team1, 1, gap=1)
    draw_scaled(d, (W - w) // 2, 16, team1, 1, WHITE, gap=1)
    line2 = "AT " + team2
    w = text_width(line2, 1, gap=1)
    draw_scaled(d, (W - w) // 2, 28, line2, 1, WHITE, gap=1)
    d.line([(3, 44), (W - 4, 44)], fill=GOLD)
    w = text_width(bottom, 1, gap=1)
    draw_scaled(d, (W - w) // 2, 47, bottom, 1, GOLD, gap=1)
    return img


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    frames = []
    for i, g in enumerate(GAMES):
        p = os.path.join(here, f".nfl-frame-{i}.png")
        render(*g).save(p)
        frames.append(p)
    out = os.path.join(here, "nfl-sunday-cycle.gif")
    build_gif(out, frames, 10000)
    for p in frames:
        os.remove(p)
    print(f"nfl sunday cycle: {len(GAMES)} games -> {out}")


if __name__ == "__main__":
    main()
