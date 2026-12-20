# The flash budget

The panel stores every picture in the same spot in flash, with no
wear leveling, and the flash's rated endurance is unknown. JSAUX's
own software redraws its clock about once a second; do the math on
that for a month and you'll understand this document.

So the bridge treats flash writes as a scarce resource:

- **Rolling budget: 10 writes per 10 minutes**, kept in a small
  SQLite database (`/var/lib/pixelboard/flash-budget.sqlite3` on the
  Pi). GIF pushes, brightness changes, animation picks, weather, and
  home all draw from it. Power and the firmware clock are free.
- **Reserve before, refund rarely.** The bridge reserves a budget
  entry *before* a possible write. An uncertain result keeps the
  charge; only a confirmed no-write redisplay gets a refund.
- **Change-only refresh.** If the picture didn't change, don't push.
  One looping multi-frame GIF is one write — a whole Sunday of games
  costs a handful of writes if you pack the cycle into a single GIF
  and only re-push when a score actually changes.
- **Change-only also means dedupe.** The bridge tracks the hash of
  what the panel holds and what it's showing, and skips a `/show`
  that would store the identical GIF again.
- **Budget exhaustion is an HTTP 429**, not a silent drop. Callers
  log it and wait for the next window.

Design rule of thumb: if a feature needs more than a couple of
writes per 10 minutes sustained, it doesn't belong on this panel.
