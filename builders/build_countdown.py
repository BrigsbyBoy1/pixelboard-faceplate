#!/usr/bin/env python3
"""Pixel Board — Christmas countdown frame builder.

Renders the countdown at the panel's native 64x54 resolution and writes
`countdown.png` (the file the Pi will push to the board) plus
`countdown-preview.png` (a board-style render for checking on a screen).

Usage:
    python3 build_countdown.py [--date YYYY-MM-DD] [--out DIR]

Days are counted to Dec 25 of the date's year. On Christmas Day itself
(and after, through the season) it draws a MERRY CHRISTMAS frame instead.
The panel wears on redraw-and-save cycles, so this frame is meant to be
regenerated and pushed once a day at midnight — never on a loop.
"""
import argparse
import datetime
import os
from PIL import Image, ImageDraw

W, H = 64, 54
BG = (10, 10, 12)

F57 = {
    '0': ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    '1': ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    '2': ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    '3': ["11111", "00010", "00100", "00010", "00001", "10001", "01110"],
    '4': ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    '5': ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    '6': ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    '7': ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    '8': ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    '9': ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    'D': ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'Y': ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    'S': ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    'M': ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'R': ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
}
F35 = {
    'T': ["111", "010", "010", "010", "010"], 'O': ["010", "101", "101", "101", "010"],
    'C': ["011", "100", "100", "100", "011"], 'H': ["101", "101", "111", "101", "101"],
    'R': ["110", "101", "110", "101", "101"], 'I': ["111", "010", "010", "010", "111"],
    'S': ["011", "100", "010", "001", "110"], 'M': ["101", "111", "111", "101", "101"],
    'A': ["010", "101", "111", "101", "101"], ' ': ["000", "000", "000", "000", "000"],
}

WHITE = (242, 242, 236)
GREEN = (28, 158, 70)
GREEN_D = (20, 120, 52)
GOLD = (255, 190, 60)
RED = (227, 24, 55)
BROWN = (122, 74, 32)
SNOW = (170, 175, 190)

SNOW_DOTS = [(30, 4), (45, 2), (56, 6), (60, 16), (29, 20), (58, 30), (33, 44),
             (52, 45), (4, 50), (24, 50), (61, 50), (40, 7), (26, 12), (59, 40)]


def draw_text(d, font, x, y, s, color, cw, scale=1):
    cx = x
    for ch in s:
        g = font[ch]
        for r, row in enumerate(g):
            for c, bit in enumerate(row):
                if bit == '1':
                    d.rectangle([cx + c * scale, y + r * scale,
                                 cx + c * scale + scale - 1, y + r * scale + scale - 1],
                                fill=color)
        cx += cw


def draw_tree(d, cx, top=9):
    """Tree with star, ornaments, trunk and stand. Rows top..top+25, trunk below."""
    for (x, y) in [(cx, top - 5), (cx, top - 4), (cx, top - 3),
                   (cx - 1, top - 4), (cx + 1, top - 4),
                   (cx - 1, top - 5), (cx + 1, top - 5),
                   (cx - 1, top - 3), (cx + 1, top - 3), (cx, top - 6)]:
        d.point((x, y), fill=GOLD)
    for i, y in enumerate(range(top, top + 26)):
        half = 1 + int(i * 0.42)
        col = GREEN if i % 2 == 0 else GREEN_D
        d.rectangle([cx - half, y, cx + half, y], fill=col)
    for (dx, dy), col in [((0, 4), RED), ((-4, 11), GOLD), ((4, 13), RED),
                          ((-6, 19), GOLD), ((0, 21), RED), ((6, 22), GOLD),
                          ((-3, 16), RED), ((3, 7), GOLD)]:
        d.point((cx + dx, top + dy), fill=col)
    d.rectangle([cx - 2, top + 26, cx + 2, top + 29], fill=BROWN)
    d.rectangle([cx - 5, top + 30, cx + 5, top + 32], fill=RED)


def build(today):
    christmas = datetime.date(today.year, 12, 25)
    days = (christmas - today).days
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    if days <= 0:
        draw_tree(d, 32, top=7)
        draw_text(d, F57, 17, 41, "MERRY", WHITE, 6)
        draw_text(d, F35, 14, 49, "CHRISTMAS", RED, 4)
        return img, days

    for (x, y) in SNOW_DOTS:
        d.point((x, y), fill=SNOW)
    draw_tree(d, 14)
    num = str(days)
    if len(num) == 1:
        draw_text(d, F57, 34, 11, num, WHITE, 0, scale=3)
    else:
        draw_text(d, F57, 28, 11, num, WHITE, 18, scale=3)
    label = "DAY" if days == 1 else "DAYS"
    lx = 31 if label == "DAYS" else 34
    draw_text(d, F57, lx, 36, label, GOLD, 6)
    draw_text(d, F35, 8, 47, "TO CHRISTMAS", RED, 4)
    return img, days


def board_preview(img):
    pitch, px, margin = 18, 14, 26
    gap = pitch - px
    bw = margin * 2 + W * pitch - gap
    bh = margin * 2 + H * pitch - gap
    board = Image.new("RGB", (bw, bh), (13, 13, 13))
    bd = ImageDraw.Draw(board)
    off = (23, 23, 26)
    pxs = img.load()
    for r in range(H):
        for c in range(W):
            col = pxs[c, r]
            fill = off if col == BG else col
            x = margin + c * pitch
            y = margin + r * pitch
            bd.rounded_rectangle([x, y, x + px - 1, y + px - 1], radius=3, fill=fill)
    return board


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="YYYY-MM-DD (default: today)")
    ap.add_argument("--out", default=os.path.dirname(os.path.abspath(__file__)))
    args = ap.parse_args()
    today = (datetime.date.fromisoformat(args.date) if args.date
             else datetime.date.today())
    img, days = build(today)
    native_path = os.path.join(args.out, "countdown.png")
    preview_path = os.path.join(args.out, "countdown-preview.png")
    img.save(native_path)
    board_preview(img).save(preview_path)
    print(f"date={today} days_to_christmas={days} -> {native_path}, {preview_path}")


if __name__ == "__main__":
    main()
