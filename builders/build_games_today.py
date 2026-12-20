#!/usr/bin/env python3
"""Pixel Board — today's games schedule cycle.

One frame per game in the scoreboard's visual language (build_scores.py):
pure black, gold header scale 1, team abbreviations white scale 2 left,
seed/rank gold scale 2 right (where the score goes once the game is live),
gold divider, kickoff time + channel gold scale 1 at the bottom.
Frames are packed into one cycling GIF by build_cycle_gif.py — one flash
write for the whole slate.

Usage:
    python3 build_games_today.py
Writes games-today-cycle.gif in this directory (10s per frame).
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

HEADER = "GAME DAY"
# Example slate — (team1, seed/rank, team2, seed/rank, kickoff + channel)
GAMES = [
    ("AAA", "11", "BBB", "6", "12:00 PM ABC"),
    ("CCC", "12", "DDD", "5", "3:30 PM TNT"),
    ("EEE", "10", "FFF", "7", "7:30 PM TNT"),
]


def render(team1, rank1, team2, rank2, bottom):
    img = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(img)
    w = text_width(HEADER, 1, gap=1)
    draw_scaled(d, (W - w) // 2, 2, HEADER, 1, GOLD, gap=1)
    for row, (team, rank) in enumerate(((team1, rank1), (team2, rank2))):
        y = 9 + row * 18
        draw_scaled(d, 3, y, team, 2, WHITE, gap=2)
        rw = text_width(rank, 2, gap=2)
        draw_scaled(d, W - 3 - rw, y, rank, 2, GOLD, gap=2)
    d.line([(3, 44), (W - 4, 44)], fill=GOLD)
    w = text_width(bottom, 1, gap=1)
    draw_scaled(d, (W - w) // 2, 47, bottom, 1, GOLD, gap=1)
    return img


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    frames = []
    for i, g in enumerate(GAMES):
        p = os.path.join(here, f".games-frame-{i}.png")
        render(*g).save(p)
        frames.append(p)
    out = os.path.join(here, "games-today-cycle.gif")
    build_gif(out, frames, 10000)
    for p in frames:
        os.remove(p)
    print(f"games cycle: {len(GAMES)} games -> {out}")


if __name__ == "__main__":
    main()
