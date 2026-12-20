#!/usr/bin/env python3
"""Pixel Board — view watcher: the 10-minute rule enforcer.

Rule: NOTHING stays up for longer than 10 minutes. Any view that has
been displayed for 10 minutes falls back to the custom clock.

How it decides what is up — the bridge /health's active_gif_sha256,
classified:
- firmware clock (display_mode == "clock") -> leave it (idle fallback).
- custom clock frame for now or the last 15 minutes -> leave it.
- today's Christmas countdown frame -> leave it (standing favorite).
- anything else -> a "view": its first sighting is recorded in the
  state file; on later runs, if it has been up >= 10 minutes, push a
  fresh clock frame and verify it via /health.

Exemptions are deliberate: the clock IS the fallback; the countdown is
the standing favorite; a held alert frame (e.g. the package alert) can
be added to EXEMPT_HASHES. A stale clock (older than 15 minutes) is
refreshed the same way — one write.

Flash cost: one write per fallback, at most. A 429 or a bridge error
is logged and skipped; the next run tries again. No retries.

Run it from cron every couple of minutes, e.g.:
    */2 * * * * cd /path/to/repo && python3 watchers/view_watch.py

Set PIXELBOARD_BRIDGE to your bridge URL (default http://127.0.0.1:8642).
The builders are imported from ../builders relative to this file.
"""
import argparse
import datetime
import hashlib
import io
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "..", "builders"))
from build_clock import render as render_clock  # noqa: E402
from build_countdown import build as build_countdown  # noqa: E402

BRIDGE = os.environ.get("PIXELBOARD_BRIDGE", "http://127.0.0.1:8642")
LIMIT_SECONDS = 600  # 10 minutes
CLOCK_OFFSETS = (0, 1, 2, 3, 5, 10, 15)  # minutes back to recognise a clock
EXEMPT_HASHES = set()  # package-alert hash goes here when it is built


def png_to_gif(png: bytes) -> bytes:
    """Mirror of bridge.py's png_to_gif (same Pillow calls, same order)."""
    from PIL import Image
    with Image.open(io.BytesIO(png), formats=("PNG",)) as img:
        if img.format != "PNG" or img.size != (64, 54):
            raise ValueError(f"need a 64x54 PNG, got {img.format} {img.size}")
        img.verify()
    with Image.open(io.BytesIO(png), formats=("PNG",)) as img:
        img.load()
        rgb = img.convert("RGB")
    out = io.BytesIO()
    rgb.convert("P", palette=Image.ADAPTIVE).save(out, format="GIF")
    data = out.getvalue()
    if data[:6] == b"GIF87a":
        data = b"GIF89a" + data[6:]
    if data[:6] != b"GIF89a":
        raise ValueError("PNG conversion did not produce a GIF89a")
    return data


def gif_hash_for_png(png: bytes) -> str:
    return hashlib.sha256(png_to_gif(png)).hexdigest()


def clock_png(moment: datetime.datetime) -> bytes:
    time_s = f"{moment.hour % 12 or 12}:{moment.minute:02d}"
    ampm = "PM" if moment.hour >= 12 else "AM"
    date_s = f"{moment.month}/{moment.day}"
    buf = io.BytesIO()
    render_clock(time_s, ampm, date_s).save(buf, format="PNG")
    return buf.getvalue()


def countdown_gif_hash(today: datetime.date) -> str:
    img, _ = build_countdown(today)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return gif_hash_for_png(buf.getvalue())


def read_state(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError, AttributeError):
        return None


def write_state(path, digest, moment):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"gif_sha256": digest,
                   "first_seen": moment.isoformat()}, f)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bridge", default=BRIDGE)
    ap.add_argument("--state", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), ".view-state.json"))
    ap.add_argument("--dry-run", action="store_true",
                    help="render and report the decision, do not push")
    args = ap.parse_args()

    now = datetime.datetime.now()
    try:
        with urllib.request.urlopen(args.bridge + "/health", timeout=10) as resp:
            health = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"bridge /health unreachable ({e}); skipping this run")
        return 0
    active = health.get("active_gif_sha256")
    if active is None:
        print("bridge reports no active frame; nothing to enforce")
        return 0
    if health.get("display_mode") == "clock":
        print("firmware clock is up (idle fallback); leaving it")
        return 0
    if active in EXEMPT_HASHES:
        print(f"active {active[:12]}... is an exempt view; leaving it")
        return 0

    for off in CLOCK_OFFSETS:
        if gif_hash_for_png(clock_png(
                now - datetime.timedelta(minutes=off))) == active:
            print(f"custom clock displayed (matched {off} min back); "
                  "leaving it")
            return 0
    if countdown_gif_hash(now.date()) == active:
        print("Christmas countdown displayed (standing favorite); "
              "leaving it")
        return 0

    state = read_state(args.state)
    if not state or state.get("gif_sha256") != active:
        write_state(args.state, active, now)
        print(f"new view {active[:12]}... recorded at {now:%H:%M:%S}; "
              "its 10 minutes start now")
        return 0
    first_seen = datetime.datetime.fromisoformat(state["first_seen"])
    age = (now - first_seen).total_seconds()
    if age < LIMIT_SECONDS:
        print(f"view {active[:12]}... up {int(age // 60)} min "
              f"{int(age % 60)} s, within 10 minutes; leaving it")
        return 0

    print(f"view {active[:12]}... up {int(age // 60)} min; falling back "
          "to the clock")
    png = clock_png(now)
    digest = gif_hash_for_png(png)
    if args.dry_run:
        print(f"dry run: would push clock {digest[:12]}...")
        return 0
    req = urllib.request.Request(
        args.bridge + "/show", data=png, method="POST",
        headers={"Content-Type": "image/png"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8", "replace")
            print(f"bridge HTTP {resp.status}: {body}")
    except urllib.error.HTTPError as e:
        print(f"bridge HTTP {e.code}: "
              f"{e.read().decode('utf-8', 'replace')}; skipping this run")
        return 0
    except Exception as e:
        print(f"push failed ({e}); skipping this run")
        return 0
    try:
        with urllib.request.urlopen(args.bridge + "/health", timeout=10) as resp:
            health = json.loads(resp.read().decode("utf-8"))
        if health.get("active_gif_sha256") == digest:
            print(f"verified: clock {digest[:12]}... is now active")
        else:
            print("warning: /health active hash does not match the "
                  f"pushed clock {digest[:12]}...")
    except Exception as e:
        print(f"could not verify via /health ({e})")
    write_state(args.state, digest, now)
    return 0


if __name__ == "__main__":
    sys.exit(main())
