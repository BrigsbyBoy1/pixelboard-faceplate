#!/usr/bin/env python3
"""Pixel Board bridge — a tiny HTTP service that owns the panel.

Runs on a Raspberry Pi (Raspberry Pi OS Lite) and listens on port
8642. Clients render frames elsewhere and POST finished GIFs here.
The bridge holds the serial port,
serializes access, and enforces change-only refresh.

Display-state tracking: the bridge tracks what
the panel is currently SHOWING (gif / clock / anim / weather / powerup)
separately from which GIF the panel still HOLDS in its slot. Selecting
the clock, weather, an animation or the power-up screen therefore
re-arms the next /show of the same GIF: it is sent again (the panel's
begin -> status-02 -> end shortcut keeps that cheap when the stored
record survives; after an animation pick the record is cleared, so a
full upload correctly happens). Any panel error marks the display
state UNKNOWN and clears both GIF hashes — the next /show always
re-sends rather than trusting stale state.

Reserve a durable budget entry before a possible flash write. GIFs,
brightness, animations, weather and home share the rolling limit.
An uncertain result keeps the charge. Only a confirmed no-write
redisplay gets a refund. Clock and power remain available at the limit.

Endpoints:
  POST /show         body = GIF bytes (Content-Type: image/gif), or a
                     PNG (converted via Pillow when available), or JSON
                     {"gif_base64": "..."}
  POST /clock        show the firmware clock with the Pi's current time
  POST /brightness   JSON {"level": 0..100}   (real JSON int required)
  POST /power        JSON {"on": true|false} (real JSON bool required)
  POST /anim         JSON {"n": 0..3}        (real JSON int required)
  POST /weather      JSON {"condition": 0..3, "temp_c": -99..99}
  POST /home         back to the power-up screen
  GET  /health       {"status": "ok", "panel": true|false, ...} —
                     HTTP 200 even without hardware. "panel"
                     says whether a panel is currently identified.

All responses are JSON. Errors: 400 bad input, 413 body too large,
429 flash-write budget exhausted, 502 panel error (including panel
not found), 503 budget storage unavailable or server busy.
The service speaks HTTP/1.0 — one request per connection —
so an unread request body can never desynchronise a kept-alive
connection, and request bodies are capped at MAX_BODY_BYTES.

Stdlib only, plus pyserial (and Pillow only for the optional PNG path).
No retries anywhere: panel errors surface to the caller as 502s.
"""
import base64
import binascii
import hashlib
import json
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import panel as panel_mod

PORT = 8642

MAX_BODY_BYTES = 256 * 1024        # hard cap on any request body
MAX_HTTP_WORKERS = 8
WRITE_BUDGET_MAX = 10              # potential flash writes ...
WRITE_BUDGET_WINDOW_S = 600        # ... per rolling 10 minutes
BUDGET_PATH = "/var/lib/pixelboard/flash-budget.sqlite3"


def log(msg):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)


class BudgetExceeded(Exception):
    """The rolling flash-write budget is exhausted (-> HTTP 429)."""


class BudgetUnavailable(Exception):
    """A durable reservation or refund could not be committed."""


class FlashBudget:
    """Called under the bridge lock. Only reservation times are persisted."""

    def __init__(self, path, clock):
        self.path = path
        self.clock = clock
        # Persist Unix time across boots, measure elapsed time monotonically
        # within this process even if the wall clock is adjusted.
        self.epoch = time.time() - clock()
        self.db = None

    @contextmanager
    def _transaction(self):
        try:
            if self.db is None:
                # Workers share one connection, serialized by Bridge.lock.
                db = sqlite3.connect(self.path, timeout=1, check_same_thread=False)
                try:
                    db.execute("PRAGMA synchronous=FULL")
                    db.execute("CREATE TABLE IF NOT EXISTS charges "
                               "(id INTEGER PRIMARY KEY, stamp REAL NOT NULL)")
                except Exception:
                    db.close()
                    raise
                self.db = db
            with self.db:
                yield self.db
        except sqlite3.Error as e:
            raise BudgetUnavailable("cannot commit flash budget") from e

    def reserve(self):
        now = self.epoch + self.clock()
        with self._transaction() as db:
            # DELETE starts the transaction before we inspect the count.
            db.execute("DELETE FROM charges WHERE stamp <= ?",
                       (now - WRITE_BUDGET_WINDOW_S,))
            if db.execute("SELECT count(*) FROM charges").fetchone()[0] >= WRITE_BUDGET_MAX:
                raise BudgetExceeded(
                    f"flash-write limit reached ({WRITE_BUDGET_MAX} per "
                    f"{WRITE_BUDGET_WINDOW_S}s)")
            return db.execute("INSERT INTO charges(stamp) VALUES (?)", (now,)).lastrowid

    def refund(self, charge):
        with self._transaction() as db:
            db.execute("DELETE FROM charges WHERE id = ?", (charge,))


class HttpError(Exception):
    """An HTTP-layer rejection with an explicit status code."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Bridge:
    """Owns the Panel connection; one lock serializes ALL panel access
    and ALL display-state reads/writes (fix pass: the duplicate check,
    the state decision, the serial operation and the state update are
    one atomic unit under this lock)."""

    def __init__(self, panel_factory=None, clock=time.monotonic, budget_path=None):
        self.lock = threading.Lock()
        self._panel = None
        self._panel_factory = panel_factory  # tests inject a fake panel
        if budget_path is None:
            budget_path = BUDGET_PATH if panel_factory is None else ":memory:"
        self._budget = FlashBudget(budget_path, clock)
        self._invalidate_locked()

    # -- helpers; all assume self.lock is held ---------------------------

    def _connect_locked(self):
        if self._panel is None:
            if self._panel_factory is not None:
                self._panel = self._panel_factory()
            else:
                port = panel_mod.find_port()
                if port is None:
                    raise panel_mod.PanelError(
                        "panel not found (no unambiguous CH340 on USB)")
                self._panel = panel_mod.Panel(port=port)
                log(f"panel connected on {port}")
        return self._panel

    def _drop_locked(self):
        if self._panel is not None:
            try:
                self._panel.close()
            except Exception:
                pass
            self._panel = None

    def _invalidate_locked(self):
        """After any panel error the display state is unknown: forget
        what we believed was on screen and in the slot."""
        self.display_mode = "unknown"
        self.active_gif_sha256 = None
        self.stored_gif_sha256 = None
        self.last_gif_result = None
        self.current_brightness = None
        self.current_anim = None
        self.current_weather = None
        self.power_on = None

    def _run_locked(self, op, *, budgeted=False):
        """Run op(panel); on a panel/serial failure drop the connection,
        invalidate the display state, and re-raise. Dropping is not a
        retry — the failed command is never re-sent."""
        try:
            panel = self._connect_locked()
            if not budgeted:
                return op(panel)
            # The transaction commits before any serial write. A timeout,
            # lost End ACK or crash can follow an actual erase.
            charge = self._budget.reserve()
            result = op(panel)
            if result == "already":
                self._budget.refund(charge)
            return result
        except BudgetUnavailable:
            # Even a failed refund can follow a successful mode change.
            self._invalidate_locked()
            raise
        except (panel_mod.PanelError, OSError):
            self._drop_locked()
            self._invalidate_locked()
            raise

    # -- operations (each is one locked, atomic unit) ---------------------

    def show_gif(self, gif: bytes):
        panel_mod.check_gif(gif)
        digest = hashlib.sha256(gif).hexdigest()
        with self.lock:
            if (self.display_mode == "gif"
                    and digest == self.active_gif_sha256):
                return {"result": "skipped-unchanged", "sha256": digest}
            result = self._run_locked(lambda p: p.send_gif(gif), budgeted=True)
            self.display_mode = "gif"
            self.active_gif_sha256 = digest
            self.stored_gif_sha256 = digest
            self.last_gif_result = result
            return {"result": result, "sha256": digest}

    def set_clock(self):
        with self.lock:
            self._run_locked(lambda p: p.set_clock())
            # Only the next Begin reply can confirm a stored GIF match.
            self.display_mode = "clock"
            self.active_gif_sha256 = None
            self.stored_gif_sha256 = None
            return {"result": "clock"}

    def show_weather(self, condition: int, temp_c: int):
        with self.lock:
            weather = (condition, temp_c)
            if self.display_mode == "weather" and self.current_weather == weather:
                return {"result": "skipped-unchanged"}
            self._run_locked(lambda p: p.weather(*weather), budgeted=True)
            self.display_mode = "weather"
            self.current_weather = weather
            self.active_gif_sha256 = None
            self.stored_gif_sha256 = None
            return {"result": "weather"}

    def show_powerup(self):
        with self.lock:
            if self.display_mode == "powerup":
                return {"result": "skipped-unchanged"}
            self._run_locked(lambda p: p.show_powerup_screen(), budgeted=True)
            self.display_mode = "powerup"
            self.active_gif_sha256 = None
            self.stored_gif_sha256 = None
            return {"result": "powerup"}

    def show_animation(self, n: int):
        with self.lock:
            if self.display_mode == "anim" and self.current_anim == n:
                return {"result": "skipped-unchanged", "n": n}
            self._run_locked(lambda p: p.show_animation(n), budgeted=True)
            self.display_mode = "anim"
            self.current_anim = n
            self.active_gif_sha256 = None
            # An animation pick clears the panel's stored-GIF record.
            self.stored_gif_sha256 = None
            return {"result": "anim", "n": n}

    def set_brightness(self, level: int):
        with self.lock:
            if self.current_brightness == level:
                return {"result": "skipped-unchanged", "level": level}
            self._run_locked(lambda p: p.set_brightness(level), budgeted=True)
            self.current_brightness = level
            return {"result": "brightness", "level": level}

    def power(self, on: bool):
        with self.lock:
            if self.power_on is not None and self.power_on == on:
                return {"result": "skipped-unchanged", "on": on}
            self._run_locked(lambda p: p.power(on))
            self.power_on = on
            return {"result": "power", "on": on}

    def health(self):
        with self.lock:
            return {
                "status": "ok",
                "panel": panel_mod.find_port() is not None
                         if self._panel_factory is None
                         else self._panel is not None,
                "port": panel_mod.find_port()
                        if self._panel_factory is None else None,
                "display_mode": self.display_mode,
                "active_gif_sha256": self.active_gif_sha256,
                "stored_gif_sha256": self.stored_gif_sha256,
                "last_gif_result": self.last_gif_result,
            }


BRIDGE = Bridge()


# -- request parsing / validation (all before any panel connection) ------

def read_body(handler) -> bytes:
    """Read a request body with a hard size cap. Rejects negative or
    oversized Content-Length before reading, and verifies the full
    body actually arrived."""
    raw_len = handler.headers.get("Content-Length")
    if raw_len is None:
        return b""
    try:
        length = int(raw_len)
    except ValueError:
        raise HttpError(400, f"bad Content-Length: {raw_len!r}")
    if length < 0:
        raise HttpError(400, "negative Content-Length")
    if length > MAX_BODY_BYTES:
        raise HttpError(413, f"body over {MAX_BODY_BYTES} bytes")
    raw = handler.rfile.read(length) if length else b""
    if len(raw) != length:
        raise HttpError(400, "request body truncated")
    return raw


def json_body(handler) -> dict:
    raw = read_body(handler)
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise HttpError(400, f"bad JSON: {e}")
    if not isinstance(data, dict):
        raise HttpError(400, "JSON body must be an object")
    return data


def require_bool(data: dict, key: str) -> bool:
    if key not in data or not isinstance(data[key], bool):
        raise HttpError(400, f'"{key}" must be a JSON boolean')
    return data[key]


def require_int(data: dict, key: str, lo: int, hi: int) -> int:
    if key not in data:
        raise HttpError(400, f'"{key}" is required')
    value = data[key]
    # bool is a subclass of int — reject it explicitly, along with
    # floats (even integral ones) and numeric strings.
    if isinstance(value, bool) or not isinstance(value, int):
        raise HttpError(400, f'"{key}" must be a JSON integer')
    if not lo <= value <= hi:
        raise HttpError(400, f'"{key}" must be {lo}..{hi}')
    return value


def body_to_gif(handler) -> bytes:
    raw = read_body(handler)
    ctype = (handler.headers.get("Content-Type") or "").split(";")[0].strip()
    if ctype == "application/json":
        try:
            data = json.loads(raw or b"{}")
        except json.JSONDecodeError as e:
            raise HttpError(400, f"bad JSON: {e}")
        if not isinstance(data, dict) or "gif_base64" not in data:
            raise HttpError(400, 'JSON body must carry "gif_base64"')
        encoded = data["gif_base64"]
        if not isinstance(encoded, str):
            raise HttpError(400, '"gif_base64" must be a string')
        try:
            return base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as e:
            raise HttpError(400, f"bad base64: {e}")
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return png_to_gif(raw)
    return raw


def png_to_gif(png: bytes) -> bytes:
    """Convert a 64x54 PNG to a true GIF89a with a global palette.

    Pillow writes a GIF87a header for plain static images, and the
    panel only accepts GIF89a — so the header is normalised (the
    Pillow output uses only 89a-compatible blocks) and the result is
    fully validated with panel.check_gif before it is returned.
    Decode problems are caller errors (ValueError -> HTTP 400)."""
    import io
    try:
        from PIL import Image
        with Image.open(io.BytesIO(png), formats=("PNG",)) as img:
            if img.format != "PNG" or img.size != (panel_mod.PANEL_W, panel_mod.PANEL_H):
                raise ValueError(f"need a 64x54 PNG, got {img.format} {img.size}")
            # Check chunk integrity without decoding pixels. Pillow requires
            # reopening the same immutable input after verify().
            img.verify()
        with Image.open(io.BytesIO(png), formats=("PNG",)) as img:
            img.load()
            rgb = img.convert("RGB")
    except Exception as e:
        raise ValueError(f"cannot decode PNG: {e}") from e
    out = io.BytesIO()
    rgb.convert("P", palette=Image.ADAPTIVE).save(out, format="GIF")
    data = out.getvalue()
    if data[:6] == b"GIF87a":
        data = b"GIF89a" + data[6:]
    if data[:6] != b"GIF89a":
        raise ValueError("PNG conversion did not produce a GIF89a")
    panel_mod.check_gif(data)  # asserts 64x54, global palette, structure
    return data


class BoundedHTTPServer(ThreadingHTTPServer):
    """Admit requests before starting a worker or reading the body."""

    def __init__(self, address, handler, max_workers=MAX_HTTP_WORKERS):
        self._slots = threading.BoundedSemaphore(max_workers)
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            body = b'{"error":"server busy"}'
            try:
                request.settimeout(0.1)
                request.sendall(
                    b"HTTP/1.0 503 Service Unavailable\r\n"
                    b"Content-Type: application/json\r\nConnection: close\r\n"
                    b"Content-Length: %d\r\n\r\n" % len(body) + body)
            except OSError:
                pass  # A busy response is best effort.
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


class Handler(BaseHTTPRequestHandler):
    # HTTP/1.0: one request per connection. With no keep-alive, an
    # unread or partial body can never desync a following request.
    protocol_version = "HTTP/1.0"
    timeout = 30  # socket timeout for a stalled client

    def log_message(self, fmt, *args):  # route access logs through log()
        log(f"{self.address_string()} {fmt % args}")

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            if self.path == "/health":
                self._send(200, BRIDGE.health())
            else:
                self._send(404, {"error": "not found"})
        except OSError:
            pass  # client went away mid-response

    def do_POST(self):
        try:
            if self.path == "/show":
                gif = body_to_gif(self)
                self._send(200, BRIDGE.show_gif(gif))
            elif self.path == "/clock":
                read_body(self)  # consume/validate, body unused
                self._send(200, BRIDGE.set_clock())
            elif self.path == "/brightness":
                level = require_int(json_body(self), "level", 0, 100)
                self._send(200, BRIDGE.set_brightness(level))
            elif self.path == "/power":
                on = require_bool(json_body(self), "on")
                self._send(200, BRIDGE.power(on))
            elif self.path == "/anim":
                n = require_int(json_body(self), "n", 0, 3)
                self._send(200, BRIDGE.show_animation(n))
            elif self.path == "/weather":
                data = json_body(self)
                condition = require_int(data, "condition", 0, 3)
                temp_c = require_int(data, "temp_c", -99, 99)
                self._send(200, BRIDGE.show_weather(condition, temp_c))
            elif self.path == "/home":
                read_body(self)
                self._send(200, BRIDGE.show_powerup())
            else:
                self._send(404, {"error": "not found"})
        except HttpError as e:
            self._send(e.status, {"error": str(e)})
        except BudgetExceeded as e:
            self._send(429, {"error": str(e)})
        except BudgetUnavailable as e:
            log(f"flash budget unavailable: {e.__cause__}")
            self._send(503, {"error": str(e)})
        except panel_mod.PanelError as e:
            log(f"panel error on {self.path}: {e}")
            self._send(502, {"error": f"panel: {e}"})
        except ValueError as e:
            self._send(400, {"error": str(e)})
        except OSError as e:
            log(f"serial error on {self.path}: {e}")
            try:
                self._send(502, {"error": f"serial: {e}"})
            except OSError:
                pass


def main():
    server = BoundedHTTPServer(("0.0.0.0", PORT), Handler)
    log(f"pixelboard bridge listening on :{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
