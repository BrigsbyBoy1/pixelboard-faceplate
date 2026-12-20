# Protocol notes

Everything here comes from the panel protocol documented in
[hodapp/pixel-faceplate](https://github.com/hodapp/pixel-faceplate)
(`PROTOCOL.md` there) — credit to that project for working it out.
This file is the short version, as implemented in `bridge/panel.py`.

- **Link:** CH340 USB-serial (VID 0x1a86, PID 0x7523), **1,000,000
  baud, 8N1**, no flow control. On macOS, pyserial needs the
  IOSSIOSPEED ioctl to reach that baud rate; on Linux it just works.
- **Framing:** every message is a `DY` frame:
  `44 59 | type | cmd | u16 BE payload length | payload | CRC-16/KERMIT`
  (poly 0x8408 reflected, init 0, no final XOR) over all preceding
  bytes, CRC sent big-endian.
- **Replies** mirror type/cmd; the first payload byte is a status:
  `01` = OK, `02` = already stored / session open, `00` = rejected.
- **Pictures** are GIF89a, 64x54, with a global palette. Upload is
  begin (`01 04`) → chunks (`02 02`, at most 498 data bytes each) →
  end (`01 0B`). There is exactly **one persistent GIF slot**, and
  every upload is a flash write — see `flash-budget.md`.
- **Free commands:** the firmware clock and power cost no flash
  writes. Brightness changes and animation picks save settings, so
  the bridge charges them against the budget. Weather and home may
  also write, so they are charged too.
- **One-shot push:** every frame gets exactly one attempt. No silent
  retries — a timeout, bad status, or short write raises an error and
  the caller decides. (The upstream notes describe a 3x retry in the
  vendor software; don't copy it. Retrying a half-finished upload can
  wear the upload buffer.)
- **NEVER send command byte 0x03** on any frame type. `01 03` looks
  like a firmware/download channel and could brick the panel.
  `panel.py` enforces this with an allowlist of (type, cmd) pairs,
  checked again on the final serialized bytes before anything is
  written.
- **Timing matters:** the vendor gaps are honoured — ~36 ms after a
  status-02 begin, ~40 ms between an end ACK and the next begin,
  ~190 ms stall after brightness. Replies are read against one
  monotonic deadline, with a bounded length.
