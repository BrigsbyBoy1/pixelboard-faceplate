#!/usr/bin/env python3
"""Pixel Board — JSAUX Pixel Matrix panel driver.

Talks to the spare JSAUX Pixel Matrix panel (64x54 RGB) over its CH340
USB-serial link, implementing the protocol documented in PROTOCOL.md of
https://github.com/hodapp/pixel-faceplate (verified against a real panel).

Protocol summary:
  - 1,000,000 baud, 8N1, no flow control. CH340 VID 0x1a86, PID 0x7523.
  - Frame: "DY" (44 59) | type | cmd | u16 BE payload length | payload |
    CRC-16/KERMIT (poly 0x8408 reflected, init 0, no final XOR) over all
    preceding bytes, sent big-endian.
  - Replies mirror type/cmd; first payload byte is a status:
    01 = OK, 02 = already stored / session open, 00 = rejected.
  - Arbitrary pictures are GIF89a, 64x54, global palette, uploaded with
    begin (01 04) -> chunks (02 02, <=498 data bytes each) -> end (01 0B).
    There is ONE persistent GIF slot and every upload is a flash write,
    so callers must only push when the picture actually changed.
  - The firmware clock and power commands are free of flash writes.
    Brightness changes and animation picks save settings. Picking an
    animation clears the stored GIF record. Weather and home may also
    cost writes, so the bridge reserves budget for them.

HARD RULES (do not relax):
  - Command byte 0x03 is NEVER sent, on any frame type. PROTOCOL.md
    flags 01 03 as a possible firmware/download channel that could
    brick the panel. _command() checks an allowlist of (type, cmd)
    pairs AND the final serialized bytes before anything is written.
  - No silent retries. Every frame gets exactly one attempt; a timeout,
    a bad status, a corrupt reply or a short write raises PanelError
    and the caller decides what to do. An interruption before End can
    wear the upload buffer while preserving the live GIF. A lost End
    acknowledgement leaves the displayed picture unknown.

Robustness pass (from a code review):
per-command accepted statuses, corrupt replies surface as PanelError,
vendor timing gaps honoured (36 ms after a status-02 begin, ~40 ms
between an end ACK and the next begin, ~190 ms brightness stall),
finite write timeout + short-write detection, one monotonic deadline
per reply, bounded reply length, full GIF structural validation with
a size cap, and fail-closed port selection (no /dev/ttyUSB0 guess).

Usage:
    python3 panel.py push image.gif
    python3 panel.py clock
    python3 panel.py brightness 60
    python3 panel.py power on|off
    python3 panel.py anim 0..3
    python3 panel.py weather CONDITION TEMP_C
    python3 panel.py home          # back to the power-up screen
    (--port /dev/ttyUSB0 to override port auto-detection — required
     when auto-detection finds zero or several CH340 devices)
"""
import argparse
import struct
import sys
import time
import zlib

MAGIC = b"DY"
TYPE_CONTROL = 0x01
TYPE_DATA = 0x02

CMD_POWER = 0x01
CMD_BRIGHTNESS = 0x02
# CMD 0x03 intentionally absent — see hard rules above.
CMD_GIF_BEGIN = 0x04
CMD_CLOCK = 0x05
CMD_GIF_END = 0x0B
CMD_WEATHER = 0x20
CMD_ANIMATION = 0x21
CMD_POWERUP_SCREEN = 0x22
CMD_FACTORY = 0xF0
CMD_GIF_CHUNK = 0x02  # on TYPE_DATA

STATUS_REJECTED = 0x00
STATUS_OK = 0x01
STATUS_ALREADY_STORED = 0x02

CHUNK_DATA_MAX = 498
PANEL_W, PANEL_H = 64, 54
CH340_VID, CH340_PID = 0x1A86, 0x7523
BAUD = 1_000_000

# Conservative GIF size cap. The panel's flash map puts the upload
# buffer 200 KiB above the live-GIF region (PROTOCOL.md flash notes),
# so a real GIF must stay well under that; 100 KiB is generous for a
# 64x54 frame and keeps the chunk sequence number (<= 206) far inside
# its u16 field.
MAX_GIF_BYTES = 100 * 1024

# Replies carry a 1-byte status payload. Anything claiming a bigger
# payload is garbage on the wire; refuse to read it.
MAX_REPLY_PAYLOAD = 512

# The ONLY (type, cmd) pairs this driver will ever emit. Checked in
# _command() against the values AND against the final serialized frame
# bytes; command byte 0x03 is additionally rejected categorically.
ALLOWED_COMMANDS = frozenset({
    (TYPE_CONTROL, CMD_POWER),
    (TYPE_CONTROL, CMD_BRIGHTNESS),
    (TYPE_CONTROL, CMD_GIF_BEGIN),
    (TYPE_CONTROL, CMD_CLOCK),
    (TYPE_CONTROL, CMD_GIF_END),
    (TYPE_CONTROL, CMD_WEATHER),
    (TYPE_CONTROL, CMD_ANIMATION),
    (TYPE_CONTROL, CMD_POWERUP_SCREEN),
    (TYPE_CONTROL, CMD_FACTORY),
    (TYPE_DATA, CMD_GIF_CHUNK),
})

# Accepted reply status bytes per command. Anything else — including
# 00 (rejected) and undocumented values — raises PanelError. Brightness
# and factory commands never get a reply, so they are absent here.
ACCEPTED_STATUSES = {
    (TYPE_CONTROL, CMD_GIF_BEGIN): frozenset({STATUS_OK, STATUS_ALREADY_STORED}),
    (TYPE_DATA, CMD_GIF_CHUNK): frozenset({STATUS_OK}),
    (TYPE_CONTROL, CMD_GIF_END): frozenset({STATUS_OK}),
    (TYPE_CONTROL, CMD_CLOCK): frozenset({STATUS_OK}),
    (TYPE_CONTROL, CMD_WEATHER): frozenset({STATUS_OK}),
    (TYPE_CONTROL, CMD_ANIMATION): frozenset({STATUS_OK}),
    (TYPE_CONTROL, CMD_POWER): frozenset({STATUS_OK}),
    (TYPE_CONTROL, CMD_POWERUP_SCREEN): frozenset({STATUS_OK}),
}

# Vendor timing gaps (PROTOCOL.md): settle after a status-02 begin
# before sending end; gap between an end ACK and the next begin; the
# panel stalls ~190 ms while saving a brightness change.
GAP_AFTER_BEGIN_STORED_S = 0.036
GAP_AFTER_END_S = 0.040
BRIGHTNESS_STALL_S = 0.190


class PanelError(Exception):
    """A panel command timed out, was rejected, or got a bad reply.
    Raised once, no retry."""


def crc16_kermit(data: bytes) -> int:
    """CRC-16/KERMIT: poly 0x8408 reflected, init 0, no final XOR."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc


def encode_frame(ftype: int, cmd: int, payload: bytes = b"") -> bytes:
    body = MAGIC + bytes([ftype, cmd]) + struct.pack(">H", len(payload)) + payload
    return body + struct.pack(">H", crc16_kermit(body))


def decode_frame(data: bytes):
    """Parse one complete frame -> (type, cmd, payload). Raises ValueError."""
    if len(data) < 8 or data[:2] != MAGIC:
        raise ValueError("not a DY frame")
    ftype, cmd = data[2], data[3]
    (length,) = struct.unpack(">H", data[4:6])
    if len(data) != 6 + length + 2:
        raise ValueError(f"frame length mismatch: header says {length} payload bytes")
    body, crc_bytes = data[:-2], data[-2:]
    (crc_seen,) = struct.unpack(">H", crc_bytes)
    if crc16_kermit(body) != crc_seen:
        raise ValueError("CRC mismatch")
    return ftype, cmd, data[6:6 + length]


# Even a very small GIF can repeat tiny frames thousands of times. Bound
# the total decode work to 256 * 64 * 54 pixels, one frame at a time.
MAX_GIF_FRAMES = 256


def _sub_blocks(gif: bytes, pos: int):
    """Join a chain of GIF data sub-blocks, bounded by MAX_GIF_BYTES."""
    data = bytearray()
    while True:
        if pos >= len(gif):
            raise ValueError("GIF truncated inside data sub-blocks")
        n = gif[pos]
        pos += 1
        if n == 0:
            return data, pos
        if pos + n > len(gif):
            raise ValueError("GIF truncated inside data sub-blocks")
        data.extend(gif[pos:pos + n])
        pos += n


def _check_lzw(data, minimum, pixels, colors):
    """Decode the index stream without retaining a rendered canvas."""
    if not 2 <= minimum <= 8:
        raise ValueError("GIF LZW minimum code size must be 2..8")
    clear = 1 << minimum
    end = clear + 1
    literals = [bytes([i]) for i in range(clear)] + [None, None]
    width = minimum + 1
    table = None
    bit = 0
    while bit + width <= 8 * len(data):
        # GIF packs codes least significant bit first. A 12-bit code
        # starting mid-byte can span at most three bytes.
        offset, shift = divmod(bit, 8)
        word = int.from_bytes(data[offset:offset + 3], "little")
        code = (word >> shift) & ((1 << width) - 1)
        bit += width
        if code == clear:
            table = literals.copy()
            width = minimum + 1
            previous = b""
            continue
        if table is None:
            raise ValueError("GIF LZW stream must start with a clear code")
        if code == end:
            if pixels or (bit + 7) // 8 != len(data):
                raise ValueError("GIF LZW ended early or has trailing data")
            return
        if code < len(table):
            entry = table[code]
        elif code == len(table) and previous:
            # The encoder just emitted the entry we are about to add.
            entry = previous + previous[:1]
        else:
            raise ValueError("invalid GIF LZW dictionary code")
        if len(entry) > pixels or max(entry) >= colors:
            raise ValueError("GIF pixels exceed image dimensions or palette")
        pixels -= len(entry)
        if previous and len(table) < 4096:
            table.append(previous + entry[:1])
            if len(table) == 1 << width and width < 12:
                width += 1
        previous = entry
    raise ValueError("GIF LZW stream has no end code")


def check_gif(gif: bytes) -> None:
    """Validate all blocks and decode every image before any panel write."""
    if len(gif) > MAX_GIF_BYTES:
        raise ValueError(
            f"GIF is {len(gif)} bytes, over the {MAX_GIF_BYTES}-byte cap")
    if len(gif) < 14 or gif[:6] != b"GIF89a":
        raise ValueError("not a GIF89a file")
    w, h = struct.unpack("<HH", gif[6:10])
    if (w, h) != (PANEL_W, PANEL_H):
        raise ValueError(f"GIF is {w}x{h}, panel needs {PANEL_W}x{PANEL_H}")
    packed = gif[10]
    if not packed & 0x80:
        raise ValueError("GIF has no global palette")
    global_colors = 2 << (packed & 7)
    if gif[11] >= global_colors:
        raise ValueError("GIF background index outside global palette")
    pos = 13 + 3 * global_colors
    if pos > len(gif):
        raise ValueError("GIF truncated inside its global palette")
    frames = 0
    control = None
    while pos < len(gif):
        introducer = gif[pos]
        if introducer == 0x3B:  # trailer
            if not frames:
                raise ValueError("GIF contains no image data")
            if control is not None or pos + 1 != len(gif):
                raise ValueError("orphan GIF control block or data after trailer")
            return
        if introducer == 0x21:
            if pos + 3 > len(gif):
                raise ValueError("GIF truncated inside an extension block")
            label = gif[pos + 1]
            pos += 2
            if label == 0xF9:  # graphic control applies to the next image
                if (control is not None or pos + 6 > len(gif)
                        or gif[pos] != 4 or gif[pos + 5] != 0):
                    raise ValueError("invalid GIF graphic control block")
                control = gif[pos + 1:pos + 5]
                if control[0] & 0xF0:  # reserved bits or disposal method >= 4
                    raise ValueError("unsupported GIF graphic control flags")
                pos += 6
            elif label == 0xFF:  # application identifier and data
                if gif[pos] != 11 or pos + 12 > len(gif):
                    raise ValueError("invalid GIF application header")
                _, pos = _sub_blocks(gif, pos + 12)
            elif label == 0xFE:  # comment
                _, pos = _sub_blocks(gif, pos)
            else:
                raise ValueError("unsupported GIF extension")
            continue
        if introducer != 0x2C:
            raise ValueError(f"unknown GIF block byte 0x{introducer:02x}")
        frames += 1
        if frames > MAX_GIF_FRAMES:
            raise ValueError(f"GIF exceeds {MAX_GIF_FRAMES} frames")
        if pos + 10 > len(gif):
            raise ValueError("GIF truncated inside an image descriptor")
        x, y, iw, ih, flags = struct.unpack_from("<HHHHB", gif, pos + 1)
        if not iw or not ih or x + iw > w or y + ih > h:
            raise ValueError("GIF image rectangle is empty or outside the canvas")
        if flags & 0x18:
            raise ValueError("GIF image descriptor has reserved flags")
        pos += 10
        colors = global_colors
        if flags & 0x80:
            colors = 2 << (flags & 7)
            pos += 3 * colors
        if pos >= len(gif):
            raise ValueError("GIF truncated before image data")
        if control is not None and control[0] & 1 and control[3] >= colors:
            raise ValueError("GIF transparent index outside image palette")
        control = None
        minimum = gif[pos]
        data, pos = _sub_blocks(gif, pos + 1)
        _check_lzw(data, minimum, iw * ih, colors)
    raise ValueError("GIF has no trailer")


def find_port():
    """Locate the panel's serial port by CH340 VID:PID. Returns the
    device only when EXACTLY ONE match exists; None when there is no
    match or the match is ambiguous (fail closed — never guess a port
    that might belong to unrelated equipment)."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return None
    matches = [p.device for p in list_ports.comports()
               if p.vid == CH340_VID and p.pid == CH340_PID]
    if len(matches) != 1:
        return None
    return matches[0]


class Panel:
    """One connection to the panel. Not thread-safe; serialize callers.

    time_fn / sleep_fn are injectable so tests can drive the vendor
    timing gaps with a fake clock; production uses the real ones.
    """

    def __init__(self, port=None, timeout=1.0, write_timeout=2.0,
                 serial_factory=None, time_fn=None, sleep_fn=None):
        self._now = time_fn or time.monotonic
        self._sleep = sleep_fn or time.sleep
        self.timeout = timeout
        self._next_safe = 0.0  # monotonic time before which we must not write
        if serial_factory is not None:
            self.ser = serial_factory()
            self.port = getattr(self.ser, "port", port)
        else:
            import serial  # pyserial; python3-serial on the Pi
            if port is None:
                port = find_port()
            if port is None:
                raise PanelError(
                    "panel port not identified (zero or several CH340 "
                    "devices); pass an explicit port")
            try:
                self.ser = serial.Serial(port, BAUD, timeout=timeout,
                                         write_timeout=write_timeout,
                                         exclusive=True)
            except TypeError:  # older pyserial without exclusive=
                self.ser = serial.Serial(port, BAUD, timeout=timeout,
                                         write_timeout=write_timeout)
            self.port = port

    def close(self):
        self.ser.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # -- timing -----------------------------------------------------------

    def _wait_safe(self):
        """Honour the panel's next-safe-command time (vendor gaps)."""
        delay = self._next_safe - self._now()
        if delay > 0:
            self._sleep(delay)

    def _defer(self, seconds):
        self._next_safe = max(self._next_safe, self._now() + seconds)

    # -- low level ------------------------------------------------------

    def _read_exact(self, n, deadline):
        """Read exactly n bytes before the (single, monotonic) deadline
        or raise PanelError. One attempt."""
        buf = bytearray()
        while len(buf) < n:
            remaining = deadline - self._now()
            if remaining <= 0:
                raise PanelError(
                    f"timeout reading {n} bytes (got {len(buf)})")
            # pySerial applies its timeout to each blocking read separately.
            # Give fragments only the time left for the whole reply.
            self.ser.timeout = remaining
            chunk = self.ser.read(n - len(buf))
            remaining = deadline - self._now()
            if remaining <= 0:
                # A late final fragment must not turn a timeout into success.
                raise PanelError(f"timeout reading {n} bytes (got {len(buf)} on time)")
            if chunk:
                buf += chunk
            else:
                # Keep instant, empty reads from busy-spinning.
                self._sleep(min(0.001, remaining))
        return bytes(buf)

    def _read_reply(self, ftype, cmd, timeout=None):
        """Read one reply frame under a single deadline, check it
        mirrors the command, return its status byte. A corrupt frame
        (bad magic, bad CRC, absurd length) is a PanelError — it is a
        panel/transport failure, not a caller-input problem."""
        deadline = self._now() + (timeout if timeout is not None
                                  else self.timeout)
        original_timeout = getattr(self.ser, "timeout", self.timeout)
        try:
            header = self._read_exact(6, deadline)
            if header[:2] != MAGIC:
                raise PanelError(f"bad reply magic: {header[:2]!r}")
            (length,) = struct.unpack(">H", header[4:6])
            if length > MAX_REPLY_PAYLOAD:
                raise PanelError(f"reply payload length {length} is implausible")
            rest = self._read_exact(length + 2, deadline)
        finally:
            self.ser.timeout = original_timeout
        try:
            rtype, rcmd, payload = decode_frame(header + rest)
        except ValueError as e:
            raise PanelError(f"corrupt reply frame: {e}") from e
        if (rtype, rcmd) != (ftype, cmd):
            raise PanelError(f"reply mismatch: expected {ftype:02x}/{cmd:02x}, "
                             f"got {rtype:02x}/{rcmd:02x}")
        if not payload:
            raise PanelError(f"reply to {ftype:02x}/{cmd:02x} has no status byte")
        return payload[0]

    def _command(self, ftype, cmd, payload=b"", expect_reply=True, timeout=None):
        """Send one frame, optionally read and validate its reply
        status. Single attempt; no retry path exists in this driver."""
        if (ftype, cmd) not in ALLOWED_COMMANDS:
            raise PanelError(
                f"command {ftype:02x}/{cmd:02x} is not in the allowlist")
        frame = encode_frame(ftype, cmd, payload)
        # Defence in depth: check the final serialized bytes, so no
        # integer-like trickery upstream can smuggle a command past
        # the allowlist. Command byte 0x03 is rejected categorically.
        if frame[3] == 0x03:
            raise PanelError("command 0x03 is forbidden (possible firmware channel)")
        if (frame[2], frame[3]) not in ALLOWED_COMMANDS:
            raise PanelError("serialized frame is not in the allowlist")
        self._wait_safe()
        try:
            written = self.ser.write(frame)
        except PanelError:
            raise
        except Exception as e:
            raise PanelError(f"serial write failed: {e}") from e
        if written != len(frame):
            raise PanelError(
                f"short write: {written} of {len(frame)} bytes written")
        if not expect_reply:
            return None
        status = self._read_reply(ftype, cmd, timeout)
        accepted = ACCEPTED_STATUSES[(ftype, cmd)]
        if status not in accepted:
            raise PanelError(
                f"unexpected status {status:02x} for {ftype:02x}/{cmd:02x} "
                f"(accepted: {sorted(accepted)})")
        return status

    # -- GIF upload ------------------------------------------------------

    def send_gif(self, gif: bytes) -> str:
        """Upload a GIF89a 64x54 and show it.

        Returns "stored" after a full upload, or "already" when the panel
        already holds this exact GIF (begin status 02 — nothing written).
        Raises PanelError on any timeout/rejection; never retries.
        """
        check_gif(gif)
        # Vendor preamble: leave factory test mode, brief settle. No reply.
        self._command(TYPE_CONTROL, CMD_FACTORY, b"\x00", expect_reply=False)
        self._sleep(0.020)
        begin = struct.pack(">II", len(gif), zlib.crc32(gif) & 0xFFFFFFFF)
        status = self._command(TYPE_CONTROL, CMD_GIF_BEGIN, begin)
        if status == STATUS_ALREADY_STORED:
            # Panel already holds this GIF: settle ~36 ms, then end to
            # display it. No chunks, no flash write.
            self._defer(GAP_AFTER_BEGIN_STORED_S)
            self._command(TYPE_CONTROL, CMD_GIF_END, b"\x01",
                          timeout=self._end_timeout(gif))
            self._defer(GAP_AFTER_END_S)
            return "already"
        seq = 0
        for off in range(0, len(gif), CHUNK_DATA_MAX):
            chunk = gif[off:off + CHUNK_DATA_MAX]
            self._command(TYPE_DATA, CMD_GIF_CHUNK,
                          struct.pack(">H", seq) + chunk)
            seq += 1
            self._sleep(0.012)
        self._command(TYPE_CONTROL, CMD_GIF_END, b"\x01",
                      timeout=self._end_timeout(gif))
        self._defer(GAP_AFTER_END_S)
        return "stored"

    @staticmethod
    def _end_timeout(gif: bytes) -> float:
        # End ACK takes ~80 ms per 4 KB written, plus slack.
        return 2.0 + 0.1 * (len(gif) / 4096)

    # -- Built-in displays -----------------------------------------------

    def set_clock(self, when=None):
        """Show the firmware clock, setting its time. RAM-only: the time
        is lost on power cut and must be re-sent after every boot."""
        import datetime
        when = when or datetime.datetime.now()
        payload = struct.pack(">HBBBBB", when.year, when.month - 1,
                              when.day - 1, when.hour, when.minute, when.second)
        self._command(TYPE_CONTROL, CMD_CLOCK, payload)

    def show_clock(self):
        """Show the firmware clock without changing its (RAM) time."""
        self._command(TYPE_CONTROL, CMD_CLOCK, b"")

    def weather(self, condition: int, temp_c: int):
        """Firmware weather screen. condition: 0 sunny, 1 cloudy, 2 rain,
        3 snow. temp_c: -99..99, sent sign-magnitude."""
        if not 0 <= condition <= 3:
            raise ValueError("condition must be 0..3")
        if not -99 <= temp_c <= 99:
            raise ValueError("temp_c must be -99..99")
        temp_byte = (0x80 | abs(temp_c)) if temp_c < 0 else temp_c
        self._command(TYPE_CONTROL, CMD_WEATHER, bytes([condition, temp_byte]))

    def show_animation(self, n: int):
        """Firmware animation: 0 rainbow triangle, 1 spinning d20,
        2 blue sunburst, 3 desert car. (Saves the pick to the settings
        record and clears the stored GIF's record — coming back to a GIF
        afterwards needs a full re-upload.)"""
        if not 0 <= n <= 3:
            raise ValueError("animation must be 0..3")
        self._command(TYPE_CONTROL, CMD_ANIMATION, bytes([n]))

    def show_powerup_screen(self):
        """Return to the power-up screen (rainbow pyramid)."""
        self._command(TYPE_CONTROL, CMD_POWERUP_SCREEN, b"")

    # -- Settings ---------------------------------------------------------

    def power(self, on: bool):
        self._command(TYPE_CONTROL, CMD_POWER, b"\x01" if on else b"\x00")

    def set_brightness(self, level: int):
        """Brightness (0-100). The panel never replies to this command.
        A changed value is saved by the panel, which stalls ~190 ms;
        that stall is folded into the next-safe-command time. Sending
        the same value again is a no-op on the panel side."""
        if not 0 <= level <= 100:
            raise ValueError("brightness must be 0..100")
        self._command(TYPE_CONTROL, CMD_BRIGHTNESS, bytes([level]),
                      expect_reply=False)
        self._defer(BRIGHTNESS_STALL_S)


def main(argv=None):
    def bounded_int(lo, hi):
        def parse(value):
            number = int(value)
            if not lo <= number <= hi:
                raise argparse.ArgumentTypeError(f"expected {lo}..{hi}")
            return number
        return parse

    ap = argparse.ArgumentParser(description="Drive the JSAUX Pixel Matrix panel")
    ap.add_argument("--port", help="serial port (default: auto-detect CH340; "
                                   "required if detection is ambiguous)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("push"); p.add_argument("gif")
    sub.add_parser("clock")
    p = sub.add_parser("brightness"); p.add_argument("level", type=bounded_int(0, 100))
    p = sub.add_parser("power"); p.add_argument("state", choices=["on", "off"])
    p = sub.add_parser("anim"); p.add_argument("n", type=bounded_int(0, 3))
    p = sub.add_parser("weather")
    p.add_argument("condition", type=bounded_int(0, 3))
    p.add_argument("temp_c", type=bounded_int(-99, 99))
    sub.add_parser("home")
    args = ap.parse_args(argv)

    if args.cmd == "push":
        # Validate a bounded snapshot before port discovery, even with --port.
        with open(args.gif, "rb") as f:
            gif = f.read(MAX_GIF_BYTES + 1)
        check_gif(gif)

    with Panel(port=args.port) as panel:
        if args.cmd == "push":
            result = panel.send_gif(gif)
            print(f"{args.gif}: {result}")
        elif args.cmd == "clock":
            panel.set_clock()
        elif args.cmd == "brightness":
            panel.set_brightness(args.level)
        elif args.cmd == "power":
            panel.power(args.state == "on")
        elif args.cmd == "anim":
            panel.show_animation(args.n)
        elif args.cmd == "weather":
            panel.weather(args.condition, args.temp_c)
        elif args.cmd == "home":
            panel.show_powerup_screen()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (PanelError, ValueError, OSError) as e:
        print(f"panel: error: {e}", file=sys.stderr)
        sys.exit(1)
