#!/usr/bin/env python3
"""Pixel Board — live scoreboard frame (two teams).

The locked design:
- pure black background; the league sits in white at the top right
  PERMANENTLY — live or Final (e.g. NFL, NCAAF)
- while the game is live, red LIVE sits at the top left, above the team
  names
- once the game is Final the red LIVE comes off and there is no centered
  header at all — the bottom line already says F / F OT / F 2OT, so a
  FINAL header is redundant
- possession dot (football only, live frames): a
  WHITE 3x3 dot right after the abbreviation of the team that has the
  ball, vertically centered on that team's row. Shown only when
  possession is known from a source that states it — never guessed,
  and never on a Final frame
- team abbreviations white scale 2, left; scores gold scale 3, right
- gold divider line; quarter/game-clock line gold scale 1 at bottom
The bottom line carries the game clock as of the fetch (e.g. "Q3 0:57")
— a snapshot, not a live ticking clock.

Usage:
    python3 build_scores.py ALA 27 CIN 17 "Q3 0:57" [--out DIR]
    (away team first in the argument order is NOT assumed; pass the
    teams in the order they should appear top to bottom.)
Writes scores-ala-cin.png and scores-preview.png when the teams are
ALA/CIN; otherwise scores-<team1>-<team2>.png.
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
RED = (255, 0, 0)
GOLD = (255, 210, 0)


def render(team1, score1, team2, score2, bottom, league=None,
           possession=None):
    img = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(img)
    # Header: the league stays top-right permanently (white, scale 1).
    # Live: red LIVE at the top left, above the team names. Final: no
    # LIVE and no centered header — the bottom line already says F /
    # F OT / F 2OT.
    final = bottom == "F" or bottom.startswith("F ")
    if league:
        w = text_width(league, 1, gap=1)
        draw_scaled(d, W - 3 - w, 2, league, 1, WHITE, gap=1)
    if not final:
        draw_scaled(d, 3, 2, "LIVE", 1, RED, gap=1)
    # Team rows: abbrev white scale 2 at x=3; score gold scale 3 right
    for row, (team, score) in enumerate(((team1, score1), (team2, score2))):
        y = 9 + row * 18
        draw_scaled(d, 3, y, team, 2, WHITE, gap=2)
        # Possession dot: white 3x3 right after the abbreviation of the
        # team with the ball (football only; live frames only; only
        # when possession is known — the caller passes the abbrev).
        if not final and possession == team:
            tw = text_width(team, 2, gap=2)
            d.rectangle([3 + tw + 3, y + 4, 3 + tw + 5, y + 6], fill=WHITE)
        sw = text_width(str(score), 3, gap=1)
        draw_scaled(d, W - 3 - sw, y, str(score), 3, GOLD, gap=1)
    # Gold divider
    d.line([(3, 44), (W - 4, 44)], fill=GOLD)
    # Bottom line: quarter/game clock, gold, scale 1, centered, y=47
    w = text_width(bottom, 1, gap=1)
    draw_scaled(d, (W - w) // 2, 47, bottom, 1, GOLD, gap=1)
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("team1")
    ap.add_argument("score1", type=int)
    ap.add_argument("team2")
    ap.add_argument("score2", type=int)
    ap.add_argument("bottom", help='e.g. "Q3 0:57" or "Q4" or "FINAL"')
    ap.add_argument("--league", default=None,
                    help='e.g. NFL — shown white at the top right, '
                         'live or Final')
    ap.add_argument("--possession", default=None,
                    help='team abbreviation with the ball, e.g. MIA — '
                         'draws a white dot after its name; live '
                         'football frames only, and only when known')
    ap.add_argument("--out", default=os.path.dirname(
        os.path.abspath(__file__)))
    args = ap.parse_args()

    img = render(args.team1, args.score1, args.team2, args.score2,
                 args.bottom, league=args.league,
                 possession=args.possession)
    slug = f"scores-{args.team1.lower()}-{args.team2.lower()}"
    native = os.path.join(args.out, slug + ".png")
    preview = os.path.join(args.out, "scores-preview.png")
    img.save(native)
    board_preview(img).save(preview)
    print(f"scores: {args.team1} {args.score1}, {args.team2} "
          f"{args.score2} ({args.bottom}) -> {native}")


if __name__ == "__main__":
    main()
