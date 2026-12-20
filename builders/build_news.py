#!/usr/bin/env python3
"""Pixel Board — news mode headline frames (Verge / CNN / ESPN / BBC).

The Pi downloads each source's public headline list (RSS/Atom), reads the
first title, and renders the top story only at the panel's native 64x54.
No browser, no login, no AI involved. The panel is too small for a
second headline — top story only, full frame.

Usage:
    python3 build_news.py [verge|cnn|espn|bbc|all] [--out DIR]
    python3 build_news.py --offline-test [--out DIR]   # parser+render check

Feed notes:
- Verge: https://www.theverge.com/rss/index.xml (public Atom feed)
- BBC:   https://feeds.bbci.co.uk/news/rss.xml (top stories)
- ESPN:  https://www.espn.com/espn/rss/news (top headlines)
- CNN:   CNN's own rss.cnn.com feeds are FROZEN (newest item May 2023).
         Use a Google News site feed instead; titles arrive with a
         " - CNN" suffix, which this script strips.

Change-only: a frame PNG is only rewritten when its headlines change,
so the panel push step can key off file mtime/hash and spare panel storage.
"""
import argparse
import hashlib
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_verge import F35, board_preview, draw_text, wrap  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

W, H = 64, 54
BG = (10, 10, 12)
WHITE = (242, 242, 236)
DIM = (178, 178, 205)

SOURCES = {
    "verge": {
        "label": "THE VERGE",
        "band": (108, 0, 255),
        "divider": (70, 0, 165),
        "url": "https://www.theverge.com/rss/index.xml",
        "strip_suffix": None,
    },
    "cnn": {
        "label": "CNN",
        "band": (204, 0, 0),
        "divider": (120, 0, 0),
        # CNN's own RSS is frozen at May 2023; Google News site feed instead.
        "url": "https://news.google.com/rss/search"
               "?q=when:24h+site:cnn.com&hl=en-US&gl=US&ceid=US:en",
        "strip_suffix": " - CNN",
    },
    "espn": {
        "label": "ESPN",
        "band": (18, 18, 18),
        "divider": (214, 0, 42),
        "url": "https://www.espn.com/espn/rss/news",
        "strip_suffix": None,
    },
    "bbc": {
        "label": "BBC NEWS",
        "band": (140, 0, 0),
        "divider": (90, 0, 0),
        "url": "https://feeds.bbci.co.uk/news/rss.xml",
        "strip_suffix": None,
    },
}

# Offline fixture: proves the parser + renderer without the network.
OFFLINE_XML = {
    "verge": """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
      <title>The Verge</title>
      <entry><title>Sample tech headline for layout testing only</title></entry>
      <entry><title>Second sample headline</title></entry></feed>""",
    "cnn": """<?xml version="1.0"?><rss version="2.0"><channel><title>CNN</title>
      <item><title>Sample news headline for layout testing only - CNN</title></item>
      <item><title>Second sample headline - CNN</title></item>
      </channel></rss>""",
    "espn": """<?xml version="1.0"?><rss version="2.0"><channel><title>ESPN</title>
      <item><title>Sample sports headline for layout testing only</title></item>
      <item><title>Second sample headline</title></item>
      </channel></rss>""",
    "bbc": """<?xml version="1.0"?><rss version="2.0"><channel><title>BBC</title>
      <item><title>Sample world headline for layout testing only</title></item>
      <item><title>Second sample headline</title></item>
      </channel></rss>""",
}


def parse_titles(xml_bytes, limit=2):
    """First `limit` item/entry titles from an RSS or Atom document."""
    root = ET.fromstring(xml_bytes)
    titles = []
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag in ("item", "entry"):
            for child in el:
                if child.tag.rsplit("}", 1)[-1] == "title" and child.text:
                    titles.append(child.text.strip())
                    break
        if len(titles) >= limit:
            break
    return titles


def sanitize(text, strip_suffix=None):
    if strip_suffix and text.endswith(strip_suffix):
        text = text[: -len(strip_suffix)]
    text = (text.replace("\u2019", "'").replace("\u2018", "'")
                .replace("\u201c", "").replace("\u201d", "")
                .replace("\u2014", "-").replace("\u2013", "-")
                .replace("$", "").replace("%", " PCT"))
    text = "".join(ch for ch in text.upper() if ch in F35)
    return re.sub(r"\s+", " ", text).strip()


def fit(text, max_lines, width=16):
    """Trim to whole words that fit in max_lines wrapped lines."""
    lines = wrap(text, width)
    if len(lines) <= max_lines:
        return text
    return " ".join(lines[:max_lines])


def render(source, big, small):
    cfg = SOURCES[source]
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W - 1, 7], fill=cfg["band"])
    if source == "espn":  # black band needs a red underline to read as ESPN
        d.line([0, 7, W - 1, 7], fill=cfg["divider"])
    draw_text(d, 2, 1, cfg["label"], WHITE)
    y = 10
    for line in wrap(fit(big, 7)):
        draw_text(d, 2, y, line, WHITE)
        y += 6
    return img


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "PixelBoard/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def build(source, out_dir, offline=False):
    cfg = SOURCES[source]
    xml = OFFLINE_XML[source].encode() if offline else fetch(cfg["url"])
    titles = parse_titles(xml, limit=2)
    if len(titles) < 2:
        raise ValueError(f"{source}: feed returned {len(titles)} titles")
    big = sanitize(titles[0], cfg["strip_suffix"])
    small = sanitize(titles[1], cfg["strip_suffix"])
    img = render(source, big, small)

    os.makedirs(out_dir, exist_ok=True)
    native = os.path.join(out_dir, f"{source}-headline-native.png")
    preview = os.path.join(out_dir, f"{source}-headline-preview.png")
    digest = hashlib.md5(img.tobytes()).hexdigest()
    hash_path = native + ".md5"
    if os.path.exists(hash_path) and open(hash_path).read().strip() == digest:
        print(f"{source}: unchanged, not rewritten")
        return native, preview, False
    img.save(native)
    board_preview(img).save(preview)
    with open(hash_path, "w") as f:
        f.write(digest)
    print(f"{source}: {big!r} / {small!r} -> {native}")
    return native, preview, True


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", nargs="?", default="all",
                    choices=[*SOURCES, "all"])
    ap.add_argument("--out", default=os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--offline-test", action="store_true",
                    help="render from built-in sample feeds, no network")
    args = ap.parse_args()
    names = list(SOURCES) if args.source == "all" else [args.source]
    for name in names:
        build(name, args.out, offline=args.offline_test)


if __name__ == "__main__":
    main()
