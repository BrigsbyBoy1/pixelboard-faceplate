#!/usr/bin/env python3
"""Pixel Board - multi-game score cycle GIF (the multi-game standard).

One GIF, one scoreboard frame per active game, each shown ~10 s, looping:
the panel bounces between the games on its own - one flash write per
refresh, no per-flip writes. This is the standard when tracking more
than one active game. Frame duration was 5 s at first; 10 s per frame
reads better, so that is the default.

Each frame uses the locked scoreboard look from build_scores.py (black,
red LIVE header, white abbreviations scale 2, gold scores scale 3, gold
divider, quarter/clock line scale 1). A game that went Final uses "F" as
its bottom line. A single game is just a one-frame GIF.

Usage:
    python3 build_scores_cycle.py [--out scores-cycle.gif] [--dur 10000] \
        [--leagues NCAAF,NFL] \
        "TTU 3 MIA 14 Q3 10:56" "CHI 14 BUF 9 HALF"
    Each spec: TEAM1 SCORE1 TEAM2 SCORE2 <bottom line...>
    --leagues takes one league per spec, in the same order (from the
    session state's sport field); a Final frame shows its league in white
    at the top right, and has no centered header. Live frames keep the
    red LIVE header.
    --possession takes one team abbreviation per spec, in the same order
    (empty = unknown, no dot): a live football frame draws a white dot
    after that team's abbreviation. Only pass a team when a source
    states possession — never guess.
Writes <out> (default scores-cycle.gif) and prints its path, frame count,
bytes and SHA-256. Validates with build_cycle_gif.validate (GIF89a, no
transparency flag).
"""
import argparse
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_scores import render  # noqa: E402
from build_cycle_gif import build, validate  # noqa: E402


def parse_spec(spec):
    parts = spec.split()
    if len(parts) < 5:
        raise ValueError(f"bad game spec {spec!r}: need T1 S1 T2 S2 CLOCK")
    t1, s1, t2, s2 = parts[0], int(parts[1]), parts[2], int(parts[3])
    bottom = " ".join(parts[4:])
    return t1, s1, t2, s2, bottom


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("specs", nargs="+")
    ap.add_argument("--out", default=None)
    ap.add_argument("--dur", type=int, default=10000)
    ap.add_argument("--leagues", default=None,
                    help="comma-separated, one league per spec, in order "
                         "(e.g. NCAAF,NFL)")
    ap.add_argument("--possession", default=None,
                    help="comma-separated, one team abbreviation per spec, "
                         "in order (empty = unknown, no dot)")
    args = ap.parse_args()
    leagues = args.leagues.split(",") if args.leagues else None
    if leagues is not None and len(leagues) != len(args.specs):
        raise ValueError("--leagues needs one league per game spec")
    poss = args.possession.split(",") if args.possession else None
    if poss is not None and len(poss) != len(args.specs):
        raise ValueError("--possession needs one entry per game spec")
    here = os.path.dirname(os.path.abspath(__file__))
    out = args.out or os.path.join(here, "scores-cycle.gif")
    frames = []
    for i, spec in enumerate(args.specs):
        t1, s1, t2, s2, bottom = parse_spec(spec)
        league = leagues[i] if leagues else None
        possession = poss[i] or None if poss else None
        img = render(t1, s1, t2, s2, bottom, league=league,
                     possession=possession)
        p = os.path.join(here, f"scores-cycle-f{i + 1}.png")
        img.save(p)
        frames.append(p)
        print(f"frame {i + 1}: {t1} {s1}, {t2} {s2} ({bottom}) -> {p}")
    build(out, frames, args.dur)
    validate(out)
    data = open(out, "rb").read()
    print(f"{out}: {len(data)} bytes, sha256 "
          f"{hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
