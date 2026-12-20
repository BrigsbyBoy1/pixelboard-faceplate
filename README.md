# Pixel Board — an agent-managed everything board

A spare JSAUX Pixel Matrix faceplate (64×54 RGB) and a Raspberry Pi,
run end-to-end by an AI agent. Scores, a clock, countdowns, movie
marquees, timers, delivery alerts — whatever the room needs, in
64×54 pixels.

**Demo:** the 41-second hype cut, `hype-video-v2.mp4`, tours the
score cycle, the snowy countdown, the marquee, and the game timer.
(It's a binary, so it travels with the announcement post and the
release rather than in git.)

## What "agent-managed" means

There's no app, no dashboard, no remote. An AI agent runs the board,
and you run the agent by talking to it:

- "Put the game up" — it fetches the score, renders the frame,
  pushes it, and keeps it fresh every five minutes until the game is
  final, overtime included.
- It watches delivery mail and raises a package alert on its own.
- The rules (nothing stays up over 10 minutes; the board follows the
  room lights) were stated once, in plain English, and the agent
  wrote them down and installed them.

The panel is just the glass. The agent is the remote, the scheduler,
and the one who remembers to check the score. Any agent (or script,
or cron job) that can make an HTTP POST can drive it — the bridge
doesn't care who its client is.

## What it can show

- **Live score cycles** — one frame per game, 10 seconds each, in a
  single looping GIF (one flash write per refresh, not per flip).
  Finals read `F`, `F OT`, `F 2OT`; a white dot marks possession.
- **Schedules** — the day's slate before kickoff, full team names.
- **A clock you can stand to look at** — pure black, big white
  12-hour time, cyan AM/PM, gold date. (The firmware clock is a blue
  gradient. Hard no.)
- **Countdowns** — days to a date, with an animated snowfall variant
  that settles into a snowed-on still.
- **Movie marquees** — gold NOW SHOWING, chasing bulbs, the title.
- **A game timer** — big minutes left, red under five, TIME UP at
  zero.
- **A package alert** — a box, AT THE DOOR, held until cleared.
- **News** — the top story only. The panel is tiny; it has opinions.

## Hardware

- JSAUX Pixel Matrix faceplate (64×54 RGB, not the e-ink one)
- Raspberry Pi 5 (2 GB is plenty), Raspberry Pi OS Lite, official
  27 W supply
- A short USB cable (the panel appears as `/dev/ttyUSB0`, CH340)
- A free afternoon

Power note: start at brightness 60 or below and avoid full-white
frames — a bright frame can brown out a USB-A port. Details in
`docs/hardware.md`.

## Quick start

1. Flash Raspberry Pi OS Lite (64-bit), boot, get the Pi on your LAN.
2. Plug the panel into a USB-A port on the Pi.
3. Clone this repo onto the Pi.
4. `pip install -r bridge/requirements.txt` (pyserial, Pillow).
5. Copy `bridge/` to `~/pixelboard` on the Pi, install
   `bridge/pixelboard.service` with systemd, and start it. The bridge
   listens on port 8642.
6. Smoke test: `curl http://<your-pi>:8642/health`, then push a frame
   with `examples/push_example.sh`.
7. Render something real: `python3 builders/build_clock.py`, push
   the result. Then, optionally, add the watchers (see
   `watchers/README.md`).

## How it works

The panel talks serial over USB (CH340, 1,000,000 baud) using `DY`
frames with a CRC-16/KERMIT — the protocol worked out by
[hodapp/pixel-faceplate](https://github.com/hodapp/pixel-faceplate),
linked below. A small HTTP bridge on the Pi owns the serial port and
takes finished frames:

- `POST /show` — a 64×54 GIF89a (or a PNG, converted for you)
- `POST /clock`, `/power`, `/brightness`, `/anim`, `/weather`, `/home`
- `GET /health` — what's stored, what's showing, budget state

Everything you see is a GIF rendered by the little Python scripts in
`builders/` — scoreboards, the clock, the countdown, the marquee —
packed by `build_cycle_gif.py`, because plain image tools emit
GIF87a and the panel rejects those.

## The rules that keep it alive

- **Flash budget: 10 writes per rolling 10 minutes**, enforced by
  the bridge. Every push, brightness change, and animation pick
  counts. Design around it. (`docs/flash-budget.md`)
- **Never send command 0x03.** Possibly a firmware channel,
  possibly a brick. It stays unsent, and `panel.py` allowlists every
  command to prove it. (`docs/protocol-notes.md`)
- **Change-only pushes.** If the picture didn't change, don't push.
- **Brightness ≤ 60 to start**, no full-white frames. (`docs/hardware.md`)

## Status

Beta. Developed against one early-run panel (firmware 1.2) in one
basement. Different firmware runs may behave differently — testers
with a panel in a drawer are genuinely welcome.

## Credit

The serial protocol — framing, commands, the flash behaviour, the
0x03 warning — comes from
[hodapp/pixel-faceplate](https://github.com/hodapp/pixel-faceplate)
by Eli Hodapp, used under its BSD-3-Clause license. This project
stands on that work; the bridge's `panel.py` is an independent
implementation of the protocol it documents. The panel hardware is
JSAUX's. The bad clock opinions are ours.

## License

BSD-3-Clause — see `LICENSE`. The upstream protocol project is also
BSD-3-Clause; see `NOTICE`.
