"""Photo frame server for the Seeed EE02 + 13.3" Spectra 6 e-ink frame.

The frame wakes from deep sleep, calls GET /api/frame, receives a ready-to-push
960000-byte panel buffer plus an X-Sleep-Seconds header, displays it, and sleeps.

Run:  .venv/bin/python server/frame_server.py
UI:   http://127.0.0.1:8377/ (set FRAME_BIND=0.0.0.0 to serve the LAN; other machines need FRAME_KEY)
"""

import base64
import hashlib
import hmac
import html
import ipaddress
import json
import os
import random
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime, timedelta
from email.parser import BytesParser
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

import render

ROOT = Path(__file__).resolve().parent.parent
PHOTOS = ROOT / "photos"
CACHE = ROOT / "cache"
CONFIG_PATH = ROOT / "config.json"
STATE_PATH = CACHE / "state.json"
FIRMWARE_DIR = CACHE / "firmware"
FIRMWARE_MANIFEST = FIRMWARE_DIR / "manifest.json"

DEFAULT_CONFIG = {
    "title": "Photo frame",
    "port": 8377,
    "interval_minutes": 180,
    "quiet_start": "23:00",
    "quiet_end": "07:00",
    "poll_minutes": 30,
    "paused": False,
    "retry_minutes": 30,
    "low_battery_mv": 3550,
    "battery_badge": "low",
    "ota_min_mv": 3600,
    "min_refresh_gap_s": 180,
    "max_refresh_age_h": 23,
    "min_refresh_c": 5,
    "render": render.DEFAULTS,
}

lock = threading.Lock()


def _env_file(path):
    """KEY=value lines from the project's gitignored .env (systemd does not load it)."""
    if not path.exists():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text().splitlines() if "=" in line and not line.startswith("#"))
    return {k.strip(): v.strip() for k, v in pairs}


# Anything that is not a direct request from this machine must send this key: the frame in X-Frame-Key,
# a browser as the password of its sign-in prompt.
FRAME_KEY = os.environ.get("FRAME_KEY") or _env_file(ROOT / ".env").get("FRAME_KEY", "")
BIND = os.environ.get("FRAME_BIND", "127.0.0.1")
PROXY_HEADERS = ("CF-Connecting-IP", "CF-Ray", "X-Forwarded-For", "X-Real-IP", "Forwarded", "Via")


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if CONFIG_PATH.exists():
        user = json.loads(CONFIG_PATH.read_text())
        cfg.update({k: v for k, v in user.items() if k != "render"})
        cfg["render"].update(user.get("render", {}))
    return cfg


def load_state():
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text())
    return {"queue": [], "history": [], "pinned": None, "device": {}}


def save_state(state):
    CACHE.mkdir(exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(STATE_PATH)


def library():
    PHOTOS.mkdir(exist_ok=True)
    found = []
    for dirpath, _, files in os.walk(PHOTOS, followlinks=True):
        for name in files:
            p = Path(dirpath) / name
            if name.startswith(".") and name.endswith(".icloud"):
                subprocess.Popen(["brctl", "download", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif render.is_image(p):
                found.append(str(p.relative_to(PHOTOS)))
    return sorted(found)


def cache_key(rel, render_cfg):
    p = PHOTOS / rel
    sig = f"{rel}|{p.stat().st_mtime_ns}|{json.dumps(render_cfg, sort_keys=True)}"
    return hashlib.sha1(sig.encode()).hexdigest()


def rendered_indices(rel, render_cfg):
    path = CACHE / "renders" / f"{cache_key(rel, render_cfg)}.png"
    if path.exists():
        return np.asarray(Image.open(path))
    idx = render.render_file(PHOTOS / rel, render_cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(idx, "L").save(path)
    return idx


def choose(state, action):
    photos = library()
    if not photos:
        return None
    history = [p for p in state["history"] if p in photos]
    current = history[-1] if history else None

    if action == "current" and current:
        return current
    if action == "prev":
        if len(history) >= 2:
            state["queue"].insert(0, history.pop())
            state["history"] = history
            return history[-1]
        return current or photos[0]

    if state.get("pinned") in photos:
        pick = state["pinned"]
        state["pinned"] = None
    else:
        queue = [p for p in state["queue"] if p in photos]
        if not queue:
            queue = photos[:]
            random.shuffle(queue)
            if current and len(queue) > 1 and queue[0] == current:
                queue.append(queue.pop(0))
        pick = queue.pop(0)
        state["queue"] = queue
    history.append(pick)
    state["history"] = history[-500:]
    return pick


def _parse_hm(s):
    h, m = s.split(":")
    return int(h), int(m)


def _out_of_quiet(cfg, t):
    """Push t to the end of quiet hours if it falls inside them."""
    qs, qe = _parse_hm(cfg["quiet_start"]), _parse_hm(cfg["quiet_end"])
    if qs == qe:
        return t
    hm = (t.hour, t.minute)
    quiet = (qs <= hm or hm < qe) if qs > qe else (qs <= hm < qe)
    if not quiet:
        return t
    end = t.replace(hour=qe[0], minute=qe[1], second=0, microsecond=0)
    return end if end > t else end + timedelta(days=1)


EARLY_TOLERANCE = timedelta(seconds=45)


def _next_slot(now, minutes):
    """First wall-clock boundary (multiple of `minutes` since midnight) at least a minute after now."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elapsed = (now + timedelta(minutes=1) - midnight).total_seconds()
    step = minutes * 60
    return midnight + timedelta(seconds=(int(elapsed // step) + 1) * step)


def next_change(cfg, now):
    return _out_of_quiet(cfg, _next_slot(now, cfg["interval_minutes"]))


def poll_sleep(cfg, state, now, override_s=None):
    """Seconds to sleep so the frame arrives on the next :00/:10/:20... boundary (never in quiet hours).

    The ESP32's RTC clock runs a few percent off, so the requested sleep is scaled by the measured
    ratio of actual to requested sleep from previous cycles.
    """
    wake = now + timedelta(seconds=override_s) if override_s else _out_of_quiet(cfg, _next_slot(now, cfg["poll_minutes"]))
    due = state.get("next_change_at")
    if not override_s and due and not cfg["paused"] and now < datetime.fromisoformat(due) < wake:
        wake = datetime.fromisoformat(due)
    seconds = (wake - now).total_seconds()
    drift = state.get("clock", {}).get("ratio", 1.0)
    state.setdefault("clock", {}).update(
        {"requested_s": seconds / drift, "target": wake.isoformat(timespec="seconds"), "sent_at": now.isoformat()})
    return max(60, int(seconds / drift))


def learn_drift(state, now, wake):
    """Update the RTC drift ratio from a timer wake (button wakes are not on schedule)."""
    clock = state.get("clock", {})
    if wake != "timer" or not clock.get("sent_at") or not clock.get("requested_s"):
        return
    actual = (now - datetime.fromisoformat(clock["sent_at"])).total_seconds()
    ratio = actual / clock["requested_s"]
    if 0.8 < ratio < 1.25:
        clock["ratio"] = round(0.7 * clock.get("ratio", 1.0) + 0.3 * ratio, 4)
    clock["last_error_s"] = round((now - datetime.fromisoformat(clock["target"])).total_seconds(), 1)


def battery_percent(mv):
    return int(np.clip((mv - 3300) / (4150 - 3300) * 100, 0, 100))


def rotation_due(cfg, state, now):
    if state.get("pinned"):
        return True
    due = state.get("next_change_at")
    return not cfg["paused"] and (not due or now + EARLY_TOLERANCE >= datetime.fromisoformat(due))


def change_soon(state, now):
    """A photo change is due within 30 min: let a battery badge update ride along with it."""
    due = state.get("next_change_at")
    return bool(due) and datetime.fromisoformat(due) - now < timedelta(minutes=30)


def badge_level(cfg, mv):
    """What the battery badge should show: None (hidden) or a 10% step."""
    if mv <= 0 or not (cfg["battery_badge"] == "always" or mv < cfg["low_battery_mv"]):
        return None
    return min(100, (battery_percent(mv) + 5) // 10 * 10)


def firmware_manifest():
    return json.loads(FIRMWARE_MANIFEST.read_text()) if FIRMWARE_MANIFEST.exists() else None


def firmware_offer(cfg, params, mv):
    """Version to offer the frame, or None. Never offered on a low battery: a brownout mid-write is the main risk."""
    fw = firmware_manifest()
    if not fw or not params.get("fw") or params["fw"] == fw["version"] or mv < cfg["ota_min_mv"]:
        return None
    return fw["version"]


def panel_care(cfg, state, params, now, pick, shown):
    """Apply the panel's refresh rules to the photo about to be sent.

    Returns (photo to send or None, send a white clear frame, sleep override in seconds or None).
    Spectra 6 rules (Waveshare 13.3" (E) manual): at least 180 s between refreshes, at least one
    refresh a day, no refresh in the cold (colors shift), whiten before long storage.
    """
    if state.pop("clear_pending", False):
        state["redraw_pending"] = False
        return None, True, None
    if not pick and shown and (state.get("redraw_pending") or _older_than(state.get("last_frame_at"), now,
                                                                          hours=cfg["max_refresh_age_h"])):
        pick = shown
    if not pick:
        return None, False, None
    last = state.get("last_frame_at")
    gap = (now - datetime.fromisoformat(last)).total_seconds() if last else None
    temp = float(params["temp_c"]) if params.get("temp_c") else None
    if gap is not None and gap < cfg["min_refresh_gap_s"]:
        defer_s = int(cfg["min_refresh_gap_s"] - gap) + 5
    elif temp is not None and temp < cfg["min_refresh_c"]:
        defer_s = None
    else:
        state["redraw_pending"] = False
        return pick, False, None
    state["redraw_pending"] = True
    state.setdefault("device", {})["photo"] = pick
    return None, False, defer_s


def _older_than(iso, now, hours):
    return not iso or now - datetime.fromisoformat(iso) > timedelta(hours=hours)


def frame_payload(action, params):
    """Returns (buffer or None, sleep seconds, photo, firmware offer). Buffer None + photo None on poll = no change."""
    cfg = load_config()
    now = datetime.now()
    mv = int(params.get("battery_mv", 0) or 0)
    badge = badge_level(cfg, mv)
    offer = firmware_offer(cfg, params, mv)
    with lock:
        state = load_state()
        learn_drift(state, now, params.get("wake"))
        ota = state.pop("ota", None)
        if ota and params.get("fw") == ota["version"] and params.get("wake") == "power_on":
            # First boot after an OTA: the frame rebooted without showing the frame it had just downloaded.
            action = "current" if ota["frame_pending"] else "poll"
        shown = state.get("device", {}).get("photo")
        if action == "poll" and not rotation_due(cfg, state, now):
            pick = shown if shown and badge != state.get("badge_shown") and not change_soon(state, now) else None
        else:
            if action == "poll":
                action = "next"
            pick = choose(state, action)
            if pick and (action != "current" or not state.get("next_change_at")):
                state["next_change_at"] = next_change(cfg, now).isoformat(timespec="seconds")
        pick, clear, defer_s = panel_care(cfg, state, params, now, pick, shown)
        if pick or clear:
            state["badge_shown"] = badge
            if not offer:
                # With an update offered, the frame installs it and reboots before drawing.
                state["last_frame_at"] = now.isoformat(timespec="seconds")
        if offer:
            state["ota"] = {"version": offer, "frame_pending": bool(pick or clear)}
        state["device"] = {
            "last_seen": datetime.now().isoformat(timespec="seconds"),
            "battery_mv": mv,
            "rssi": params.get("rssi"),
            "wake": params.get("wake"),
            "action": action,
            "photo": pick or state.get("device", {}).get("photo"),
            "fw": params.get("fw"),
            "temp_c": params.get("temp_c"),
            "awake_ms": params.get("awake_ms"),
            "wifi_ms": params.get("wifi_ms"),
        }
        if clear:
            state["device"]["photo"] = None
        sleep_s = poll_sleep(cfg, state, now, defer_s)
        save_state(state)
    if clear:
        return render.pack(np.full((render.PANEL_H, render.PANEL_W), render.WHITE, np.uint8)), sleep_s, "(cleared)", offer
    if pick is None:
        return None, sleep_s, None, offer
    idx = rendered_indices(pick, cfg["render"])
    if badge is not None:
        idx = render.draw_battery_badge(idx, badge)
    Image.fromarray(render.MEASURED.astype(np.uint8)[idx]).save(CACHE / "current.png")
    data = render.pack(render.to_panel(idx, cfg["render"]))
    return data, sleep_s, pick, offer


def resolve(name, photos=None):
    """Accept an exact path, 'latest', 'random', or a unique substring of a photo path."""
    photos = photos if photos is not None else library()
    if not photos:
        raise KeyError("library is empty")
    if name in photos:
        return name
    if name == "latest":
        return max(photos, key=lambda p: (PHOTOS / p).stat().st_mtime)
    if name == "random":
        return random.choice(photos)
    # exact filename-stem match wins over substring, so "delete 1" cannot be
    # ambiguous with 10/11 after renumbering
    stems = [p for p in photos if Path(p).stem.lower() == name.lower()]
    if len(stems) == 1:
        return stems[0]
    matches = [p for p in photos if name.lower() in p.lower()]
    if len(matches) != 1:
        raise KeyError(f"{len(matches)} photos match {name!r}")
    return matches[0]


def photo_list():
    photos = library()
    return [{"photo": p, "added": datetime.fromtimestamp((PHOTOS / p).stat().st_mtime).isoformat(timespec="seconds")}
            for p in sorted(photos, key=lambda p: (PHOTOS / p).stat().st_mtime, reverse=True)]


def status():
    state, cfg = load_state(), load_config()
    dev = state.get("device", {})
    mv = dev.get("battery_mv") or 0
    return {
        "showing": dev.get("photo"),
        "last_check_in": dev.get("last_seen"),
        "battery_volts": round(mv / 1000, 2) if mv else None,
        "battery_percent": battery_percent(mv) if mv else None,
        "wifi_rssi": dev.get("rssi"),
        "queued_next": state.get("pinned"),
        "next_change_at": state.get("next_change_at"),
        "photos_in_rotation": len(library()),
        "settings": {k: cfg[k] for k in ("interval_minutes", "quiet_start", "quiet_end", "poll_minutes", "paused")},
        "note": f"The frame checks in on every {cfg['poll_minutes']}-minute mark of the clock, not during quiet hours; queued changes appear then, or immediately if KEY3 is pressed. Photos change every {cfg['interval_minutes']} min (a daily setting changes them at the end of quiet hours). The battery badge refreshes when the level moves 10%.",
        "clock": load_state().get("clock", {}),
        "firmware": {"running": dev.get("fw"), "published": (firmware_manifest() or {}).get("version"),
                     "pending_reboot": state.get("ota")},
    }


SETTING_TYPES = {"interval_minutes": int, "poll_minutes": int, "quiet_start": str, "quiet_end": str, "paused": bool}


def api_post(path, body):
    if path == "/api/show":
        rel = resolve(body.get("photo", "latest"))
        with lock:
            state = load_state()
            state["pinned"] = rel
            save_state(state)
        return {"queued": rel, **status()}
    if path == "/api/clear":
        user = json.loads(CONFIG_PATH.read_text()) if CONFIG_PATH.exists() else {}
        user["paused"] = True
        CONFIG_PATH.write_text(json.dumps(user, indent=2) + "\n")
        with lock:
            state = load_state()
            state["clear_pending"] = True
            save_state(state)
        return {"clear_queued": True, **status()}
    if path == "/api/delete":
        rel = resolve(body["photo"])
        (PHOTOS / rel).unlink()
        return {"deleted": rel, "photos_in_rotation": len(library())}
    if path == "/api/settings":
        user = json.loads(CONFIG_PATH.read_text()) if CONFIG_PATH.exists() else {}
        for key, value in body.items():
            if key not in SETTING_TYPES:
                raise KeyError(f"unknown setting {key}")
            user[key] = SETTING_TYPES[key](value)
            if key in ("quiet_start", "quiet_end"):
                _parse_hm(user[key])
        CONFIG_PATH.write_text(json.dumps(user, indent=2) + "\n")
        with lock:
            state = load_state()
            state["next_change_at"] = next_change(load_config(), datetime.now()).isoformat(timespec="seconds")
            save_state(state)
        return status()
    raise KeyError(f"unknown endpoint {path}")


def save_upload(filename, data):
    name = Path(filename).name or f"upload-{int(time.time())}.jpg"
    dest = PHOTOS / "uploads" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    stem, n = dest.stem, 1
    while dest.exists():
        dest = dest.with_name(f"{stem}-{n}{dest.suffix}")
        n += 1
    dest.write_bytes(data)
    return dest


def page():
    state = load_state()
    cfg = load_config()
    dev = state.get("device", {})
    photos = library()
    mv = dev.get("battery_mv") or 0
    rows = "".join(
        f'<div class="t"><img loading="lazy" src="/thumb?p={urllib.parse.quote(p)}">'
        f'<form method="post" action="/pin"><input type="hidden" name="p" value="{html.escape(p)}">'
        f'<button>Show next</button></form>'
        f'<form method="post" action="/delete" onsubmit="return confirm(\'Delete?\')">'
        f'<input type="hidden" name="p" value="{html.escape(p)}"><button>Delete</button></form></div>'
        for p in photos
    )
    return f"""<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>{html.escape(cfg["title"])}</title>
<style>body{{font:15px system-ui;margin:20px;max-width:1100px}}.g{{display:flex;flex-wrap:wrap;gap:10px}}
.t{{width:160px}}.t img{{width:160px;height:120px;object-fit:cover;display:block}}.t form{{display:inline}}
img.cur{{max-width:100%;width:640px;border:1px solid #ccc}}</style>
<h2>{html.escape(cfg["title"])}</h2>
<p>Last check-in: <b>{html.escape(str(dev.get("last_seen", "never")))}</b> &middot;
Battery: <b>{f"{mv/1000:.2f} V ({battery_percent(mv)}%)" if mv else "n/a"}</b> &middot;
Wi-Fi: <b>{html.escape(str(dev.get("rssi", "n/a")))} dBm</b> &middot;
Showing: <b>{html.escape(str(dev.get("photo", "-")))}</b></p>
<p>Changes every {cfg["interval_minutes"]} min, paused {cfg["quiet_start"]}-{cfg["quiet_end"]}.
Pinned next: <b>{html.escape(str(state.get("pinned") or "-"))}</b>. Press the frame's "next" button to show it now.</p>
<img class=cur src="/current.png?{int(time.time())}">
<h3>Add photos</h3>
<form method=post action=/upload enctype=multipart/form-data><input type=file name=f multiple accept="image/*">
<button>Upload</button></form>
<h3>Library ({len(photos)})</h3><div class=g>{rows}</div>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {self.client_address[0]} {fmt % args}", flush=True)

    def _send(self, code, body=b"", ctype="text/plain", headers=None):
        self.send_response(code)
        # Never let a proxy cache a photo or the firmware: a cached copy skips the key check.
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self):
        self.send_response(303)
        self.send_header("Location", "/")
        self.send_header("Cache-Control", "private, no-store")
        self.end_headers()

    def _authorized(self):
        """Direct requests from this machine pass; the network and anything proxied need the frame key."""
        if ipaddress.ip_address(self.client_address[0]).is_loopback and not any(map(self.headers.get, PROXY_HEADERS)):
            return True
        key = self.headers.get("X-Frame-Key") or self._basic_password()
        return bool(FRAME_KEY) and hmac.compare_digest(key.encode(), FRAME_KEY.encode())

    def _basic_password(self):
        scheme, _, value = self.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "basic":
            return ""
        try:
            return base64.b64decode(value).decode().partition(":")[2]
        except ValueError:
            return ""

    def _refuse(self):
        self._send(401, b"unauthorized", headers={"WWW-Authenticate": 'Basic realm="Photo frame"'})

    def do_GET(self):
        if not self._authorized():
            return self._refuse()
        url = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(url.query))
        if url.path == "/api/frame":
            action = q.get("action", "next")
            if action not in ("next", "prev", "current", "poll"):
                return self._send(400, b"bad action")
            data, sleep_s, pick, offer = frame_payload(action, q)
            headers = {"X-Sleep-Seconds": sleep_s, **({"X-Firmware": offer} if offer else {})}
            if data is None:
                code = 204 if library() else 404
                return self._send(code, headers=headers)
            return self._send(200, data, "application/octet-stream", {**headers, "X-Photo": urllib.parse.quote(pick)})
        if url.path == "/firmware.bin":
            fw = firmware_manifest()
            if not fw:
                return self._send(404)
            return self._send(200, (FIRMWARE_DIR / fw["file"]).read_bytes(), "application/octet-stream",
                              {"x-MD5": fw["md5"]})
        if url.path == "/":
            return self._send(200, page().encode(), "text/html; charset=utf-8")
        if url.path == "/current.png":
            p = CACHE / "current.png"
            return self._send(200, p.read_bytes(), "image/png") if p.exists() else self._send(404)
        if url.path == "/preview":
            rel = q.get("p", "")
            if rel not in library():
                return self._send(404)
            idx = rendered_indices(rel, load_config()["render"])
            buf = BytesIO()
            render.preview(idx).save(buf, "PNG")
            return self._send(200, buf.getvalue(), "image/png")
        if url.path == "/thumb":
            rel = q.get("p", "")
            if rel not in library():
                return self._send(404)
            img = Image.open(PHOTOS / rel)
            img.thumbnail((320, 240))
            buf = BytesIO()
            img.convert("RGB").save(buf, "JPEG", quality=80)
            return self._send(200, buf.getvalue(), "image/jpeg")
        if url.path == "/api/status":
            return self._json(status())
        if url.path == "/api/photos":
            return self._json(photo_list())
        self._send(404, b"not found")

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, indent=2).encode(), "application/json")

    def do_POST(self):
        if not self._authorized():
            return self._refuse()
        url = urllib.parse.urlparse(self.path)
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if url.path.startswith("/api/"):
            try:
                return self._json(api_post(url.path, json.loads(body or b"{}")))
            except (KeyError, ValueError) as exc:
                return self._json({"error": str(exc)}, 400)
        if url.path == "/upload":
            msg = BytesParser(policy=email_policy).parsebytes(
                b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + body)
            for part in msg.iter_parts():
                if part.get_filename():
                    save_upload(part.get_filename(), part.get_payload(decode=True))
            return self._redirect()
        form = dict(urllib.parse.parse_qsl(body.decode()))
        rel = form.get("p", "")
        if rel not in library():
            return self._send(404)
        with lock:
            state = load_state()
            if url.path == "/pin":
                state["pinned"] = rel
            elif url.path == "/delete":
                (PHOTOS / rel).unlink()
            save_state(state)
        self._redirect()


def main():
    cfg = load_config()
    PHOTOS.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    print(f"Serving {len(library())} photos from {PHOTOS} on {BIND}:{cfg['port']}"
          f" (frame key {'set' if FRAME_KEY else 'MISSING: only this machine can connect'})", flush=True)
    ThreadingHTTPServer((BIND, cfg["port"]), Handler).serve_forever()


if __name__ == "__main__":
    main()
