#!/usr/bin/env python3
"""Build a looping multi-frame GIF for the Pixel Board from 64x54 PNG frames.

Packs one frame per source into a single GIF (one flash write for the whole
cycle) with a shared palette.

Encoder lessons (read the installed Pillow 10.2.0
GifImagePlugin.py before changing this):
- Pillow's multi-frame GIF writer DELTA-CROPS later frames and, when
  "optimize" is on, fills unchanged pixels with a fresh transparency index.
  "optimize" defaults to True when no palette is passed to save(), so a
  plain save() produced cropped frames with a transparency flag and tiny
  4-entry local palettes — the bridge rejected it with HTTP 400
  "GIF transparent index outside image palette".
- Passing optimize=False skips the transparency fill entirely. Frames may
  still be delta-cropped (valid GIF; the bridge accepted the first news
  cycle, which was cropped the same way), but with no transparency flag the
  bridge has nothing to reject.
- ffmpeg's palettegen/paletteuse output was ALSO rejected by the bridge
  ("GIF LZW ended early or has trailing data"), so Pillow is the encoder
  for this file.

Usage:
    python3 build_cycle_gif.py <out.gif> <duration_ms> <frame1.png> [frame2.png ...]
"""
import struct
import sys

from PIL import Image


def build(out_path, frame_paths, duration_ms=10000):
    frames = [Image.open(p).convert("RGB") for p in frame_paths]
    w, h = frames[0].size
    stack = Image.new("RGB", (w, h * len(frames)))
    for i, f in enumerate(frames):
        stack.paste(f, (0, i * h))
    pal = stack.quantize(colors=256)
    q = []
    for f in frames:
        img = f.quantize(palette=pal)
        img.info.pop("transparency", None)
        q.append(img)
    # optimize=False is the whole point: no delta transparency fill.
    q[0].save(out_path, save_all=True, append_images=q[1:],
              duration=duration_ms, loop=0, optimize=False)
    return out_path


def validate(path):
    """Parse the GIF: no Graphics Control Extension may set the
    transparency flag. Frames may be delta-cropped (valid GIF)."""
    data = open(path, "rb").read()
    if data[:6] not in (b"GIF89a", b"GIF87a"):
        raise ValueError(f"{path}: not a GIF")
    packed = data[10]
    gct_flag = packed >> 7
    gct_size = 2 ** ((packed & 7) + 1) if gct_flag else 0
    pos = 13 + (3 * gct_size if gct_flag else 0)
    frames = 0
    while pos < len(data):
        b = data[pos]
        if b == 0x21:
            label = data[pos + 1]
            if label == 0xF9:
                if data[pos + 3] & 0x01:
                    raise ValueError(
                        f"{path}: frame {frames} carries a transparency flag")
                pos += 8
            else:
                pos += 2
                while data[pos] != 0:
                    pos += 1 + data[pos]
                pos += 1
        elif b == 0x2C:
            x, y, w, h, ip = struct.unpack_from("<HHHHB", data, pos + 1)
            lct = ip >> 7
            lsize = 2 ** ((ip & 7) + 1) if lct else 0
            frames += 1
            pos += 10 + (3 * lsize if lct else 0)
            pos += 1
            while data[pos] != 0:
                pos += 1 + data[pos]
            pos += 1
        elif b == 0x3B:
            break
        else:
            raise ValueError(f"{path}: unknown block {b:#x} at {pos}")
    print(f"{path}: {frames} frames, no transparency flag, {len(data)} bytes")
    return True


if __name__ == "__main__":
    out = sys.argv[1]
    duration = int(sys.argv[2])
    build(out, sys.argv[3:], duration)
    validate(out)
