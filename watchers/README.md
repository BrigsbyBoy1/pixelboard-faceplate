# Watchers (optional)

The bridge and builders are the product. The watchers are the
automation layer — small scripts, run by cron or a scheduler, that
decide *when* to push. Ship none of them and drive the board by hand
with curl; add them when you want the board to look after itself.

## view_watch.py — age-out + fallback

Enforces the house rule: nothing stays up longer than 10 minutes.
It polls the bridge's `/health`, classifies the active frame (clock
and countdown are exempt — the clock *is* the fallback), records when
each new view was first seen, and pushes a fresh clock frame when a
view ages out. One flash write per fallback, at most.

    */2 * * * * cd /path/to/repo && python3 watchers/view_watch.py

Set `PIXELBOARD_BRIDGE` if your bridge isn't at
`http://127.0.0.1:8642`.

## The follow-lights pattern (bring your own)

The original setup also mirrors the room: when the overhead lights
come on, the panel wakes and its brightness tracks theirs; lights
off, panel off. That logic depends entirely on your light system, so
it isn't shipped as code — the pattern is:

1. Poll your lights (a Hue bridge, Home Assistant, whatever you run).
2. POST `/power` and `/brightness` to the Pixel Board bridge to match.
3. Fail safe: if the lights can't be read, leave the panel alone.

A config for such a watcher looks like:

```json
{
  "bridge_url": "http://<your-pi-address>:8642",
  "lights": {
    "system": "hue",
    "bridge_ip": "<your-light-bridge-ip>",
    "api_key_file": "lights-api-key.txt",
    "room": "Basement",
    "follow": ["Ceiling 1", "Ceiling 2"]
  }
}
```

Keep the API key file out of git. (It is in `.gitignore` here on
purpose.)

## The score-refresh pattern

Live scores work the same way: a job wakes every ~5 minutes, fetches
scores from your source of choice, and re-pushes the cycle GIF *only
if something changed* — an unchanged re-push still costs a flash
write. Finals stay in the cycle for an hour, then roll off; the cycle
never empties. See `docs/flash-budget.md` for why change-only pushes
matter.
