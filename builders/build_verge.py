#!/usr/bin/env python3
"""Pixel Board — shared pixel font and preview helpers, plus a Verge
headline frame builder.

F35 is the 3x5 pixel font every builder in this folder uses, and
board_preview() renders a panel frame at 10x with a bezel so you can
eyeball it on a big screen.

The Verge builder renders a top headline big, plus a second headline
smaller, at the panel's native 64x54, and writes
`verge-headline-native.png` plus `verge-headline-preview.png`.
The headlines below are placeholders — fetch the current ones from
the public RSS feed (https://www.theverge.com/rss/index.xml) or
just edit the strings. For live news frames, build_news.py is the
one that fetches feeds itself.
"""
import os
from PIL import Image, ImageDraw

W, H = 64, 54
BG = (10, 10, 12)
WHITE = (242, 242, 236)
LAV = (178, 178, 205)
PURPLE = (108, 0, 255)
PURPLE_D = (70, 0, 165)

HEADLINE_BIG = "YOUR TOP HEADLINE GOES HERE, EDIT ME"
HEADLINE_SMALL = "SECOND HEADLINE, SHORTER"

F35 = {
    'A': ["010", "101", "111", "101", "101"], 'B': ["110", "101", "110", "101", "110"],
    'C': ["011", "100", "100", "100", "011"], 'D': ["110", "101", "101", "101", "110"],
    'E': ["111", "100", "110", "100", "111"], 'F': ["111", "100", "110", "100", "100"],
    'G': ["011", "100", "101", "101", "011"], 'H': ["101", "101", "111", "101", "101"],
    'I': ["111", "010", "010", "010", "111"], 'J': ["001", "001", "001", "101", "010"],
    'K': ["101", "101", "110", "101", "101"], 'L': ["100", "100", "100", "100", "111"],
    'M': ["101", "111", "101", "101", "101"], 'N': ["101", "111", "111", "101", "101"],
    'O': ["010", "101", "101", "101", "010"], 'P': ["110", "101", "110", "100", "100"],
    'Q': ["010", "101", "101", "010", "001"], 'R': ["110", "101", "110", "101", "101"],
    'S': ["011", "100", "010", "001", "110"], 'T': ["111", "010", "010", "010", "010"],
    'U': ["101", "101", "101", "101", "111"], 'V': ["101", "101", "101", "101", "010"],
    'W': ["101", "101", "111", "111", "101"], 'X': ["101", "101", "010", "101", "101"],
    'Y': ["101", "101", "010", "010", "010"], 'Z': ["111", "001", "010", "100", "111"],
    '0': ["111", "101", "101", "101", "111"], '1': ["010", "110", "010", "010", "111"],
    '2': ["110", "001", "010", "100", "111"], '3': ["110", "001", "010", "001", "110"],
    '4': ["101", "101", "111", "001", "001"], '5': ["111", "100", "110", "001", "110"],
    '6': ["011", "100", "110", "101", "010"], '7': ["111", "001", "010", "010", "010"],
    '8': ["010", "101", "010", "101", "010"], '9': ["010", "101", "011", "001", "110"],
    ' ': ["000", "000", "000", "000", "000"], ':': ["000", "010", "000", "010", "000"],
    '+': ["000", "010", "111", "010", "000"], '.': ["000", "000", "000", "000", "010"],
    '-': ["000", "000", "111", "000", "000"], "'": ["010", "010", "000", "000", "000"],
    '&': ["010", "101", "010", "101", "011"], '!': ["010", "010", "010", "000", "010"],
    '?': ["110", "001", "010", "000", "010"], '/': ["001", "001", "010", "100", "100"],
}


def draw_text(d, x, y, s, color):
    cx = x
    for ch in s.upper():
        g = F35[ch]
        for r, row in enumerate(g):
            for c, bit in enumerate(row):
                if bit == '1':
                    d.point((cx + c, y + r), fill=color)
        cx += 4


def wrap(s, width=16):
    lines, cur = [], ""
    for word in s.split():
        trial = word if not cur else cur + " " + word
        if len(trial) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def build():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # Verge label band
    d.rectangle([0, 0, W - 1, 7], fill=PURPLE)
    draw_text(d, 2, 1, "THE VERGE", WHITE)
    # Big headline
    y = 10
    for line in wrap(HEADLINE_BIG):
        draw_text(d, 2, y, line, WHITE)
        y += 6
    # Divider + smaller headline
    d.line([2, 41, W - 3, 41], fill=PURPLE_D)
    y = 43
    for line in wrap(HEADLINE_SMALL):
        draw_text(d, 2, y, line, LAV)
        y += 6
    return img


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
    out = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    img = build()
    native_path = os.path.join(out, "verge-headline-native.png")
    preview_path = os.path.join(out, "verge-headline-preview.png")
    img.save(native_path)
    board_preview(img).save(preview_path)
    print(f"big lines: {wrap(HEADLINE_BIG)}")
    print(f"small lines: {wrap(HEADLINE_SMALL)}")
    print(f"-> {native_path}, {preview_path}")


if __name__ == "__main__":
    main()
