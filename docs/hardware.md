# Hardware notes

- **Panel:** JSAUX Pixel Matrix faceplate (the 64x54 RGB one, not the
  e-ink one), firmware 1.2 on the unit this was developed against.
  Early-run units may behave slightly differently.
- **Computer:** Raspberry Pi 5 (2 GB is plenty) running Raspberry Pi
  OS Lite, on the same LAN as whatever drives it. The bridge listens
  on port 8642.
- **Connection:** the panel plugs into a USB-A port on the Pi and
  appears as `/dev/ttyUSB0` (CH340). A short braided right-angle
  cable keeps the Pi hidden behind the panel.
- **Power is the gotcha.** The panel is powered over the same USB.
  USB-C on the Pi is power-in; its USB-A ports share roughly 1.6 A
  downstream. A bright, mostly-white frame at high brightness can
  brown out a USB-A port. Start at brightness 60 or below, avoid
  full-white frames, and use the official 27 W Pi supply.
- **One GIF slot.** The panel holds exactly one stored GIF and
  re-shows it on power-up. There is no playlist on the device; the
  cycling happens inside a single multi-frame GIF.
- **The firmware's built-ins exist** (clock, weather, animations,
  test patterns) and cost no flash writes, but their looks are fixed
  — the firmware clock is a dark-blue gradient and the weather screen
  is Chinese + Celsius. This project renders its own frames instead.
