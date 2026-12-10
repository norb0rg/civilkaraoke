# Setting up the Sony SNC-RZ30N camera again

The Sony camera was retired on 8 December 2026 and its control panel was
removed from the Pi on 10 December 2026. This file has everything needed to
bring it back, including the full source of the panel.

## What it was

- **Camera:** Sony SNC-RZ30N, a network camera with pan, tilt and zoom, at `192.168.0.100`.
- **Control panel:** a small web page on the Pi, `http://127.0.0.1:8088`, with
  live video, movement buttons, zoom and six presets. It only opens on the Pi itself.
- **Hailo scripts:** the `sony_*_stream.py` files in this folder. They get their
  picture from the panel, so the panel must be running first.

## Setting it up

### 1. Connect the camera

Plug the camera into the Pi's network port, directly or through a switch. The
Pi's port must have the address `192.168.0.10`:

```
ip -br a show eth0
```

That address comes from a network profile called `sony-cam` (it may have been
renamed, for example to `cable`). **The profile was kept** because the cable port
is also used for SSH. Only if it is missing, create it:

```
sudo nmcli connection add type ethernet ifname eth0 con-name cable ipv4.method manual ipv4.addresses 192.168.0.10/24 ipv4.never-default yes
```

Check that the camera answers:

```
ping -c 3 192.168.0.100
```

### 2. Put the panel files back

This copies the five files at the end of this guide to their old places. It
stops without changing anything if one of them already exists.

```
python3 - <<'END'
import os, pathlib, re
home = pathlib.Path.home()
text = (home / "vision/sony/SETUP.md").read_text()
found = re.findall(r"^### `~/(.+?)` \(mode (\d+)\)\n\n````\w+\n(.*?)^````$", text, re.M | re.S)
assert len(found) == 5, "guide is damaged"
for name, mode, body in found:
    assert not (home / name).exists(), f"{name} already exists"
for name, mode, body in found:
    p = home / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body)
    os.chmod(p, int(mode, 8))
    print("restored", p)
END
```

### 3. Camera password

The panel logs in as `admin` with the password `admin`. If the camera has
another password, put it in a private file:

```
(umask 077; read -rsp "Camera password: " p; printf '%s' "$p" > ~/.sony-cam-pass)
```

### 4. Start it

```
systemctl --user daemon-reload
systemctl --user start sony-cam.service
~/sony-cam/show.sh
```

The last line opens the panel full screen on the Pi's display. **Sony Camera** in
the desktop menu does the same. Press F11 or Alt+F4 to leave. Chromium creates a
new browser profile by itself the first time.

To start the panel at every login: `systemctl --user enable sony-cam.service`

### 5. Hailo scripts (optional)

With the panel running and MediaMTX started, run for example:

```
~/vision/.venv/bin/python ~/vision/sony/sony_personface_stream.py
```

Then open `http://192.168.1.18:8889/personface` on your PC. The address is the
Pi's Wi-Fi address and may have changed.

## If it doesn't work

- **"No signal":** check the cable and the ping in step 1.
- **Picture fails with error 401:** the camera password is wrong, see step 3.
- **The panel doesn't start:** `journalctl --user -u sony-cam.service -n 30`

## Removing it again

Stop the service, then delete the five files below, `~/.config/sony-cam-chromium`
and `~/.cache/sony-cam-chromium`. Keep the network profile.

## The panel files

Don't edit the headings or the fences below: step 2 reads them.

### `~/sony-cam/server.py` (mode 644)

````python
#!/usr/bin/env python3
"""Local control panel for the Sony SNC-RZ30N.

Serves index.html, relays the camera's MJPEG stream, and translates simple
PTZ actions into the camera's VISCA-over-HTTP commands. Binds to localhost
only; the page is meant to be shown on the Pi's own HDMI display.
"""
import base64
import json
import os
import re
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

CAM = "http://192.168.0.100"
USER = "admin"
PASS_FILE = Path.home() / ".sony-cam-pass"
HOST, PORT = "127.0.0.1", 8088
HERE = Path(__file__).resolve().parent


def password():
    try:
        return PASS_FILE.read_text().strip() or "admin"
    except OSError:
        return "admin"


def cam_request(path, timeout=5):
    req = urllib.request.Request(CAM + path)
    token = base64.b64encode(f"{USER}:{password()}".encode()).decode()
    req.add_header("Authorization", "Basic " + token)
    return urllib.request.urlopen(req, timeout=timeout)


def clamp(value, lo, hi, default):
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default


def to_nibbles(value):
    """Signed 16-bit value -> VISCA position bytes 0p 0q 0r 0s."""
    value &= 0xFFFF
    return "".join(f"0{(value >> s) & 0xF:X}" for s in (12, 8, 4, 0))


def from_nibbles(s):
    """VISCA position bytes 0p 0q 0r 0s (8 hex chars) -> signed 16-bit value."""
    v = int("".join(s[i + 1] for i in range(0, 8, 2)), 16)
    return v - 0x10000 if v & 0x8000 else v


def visca_for(action, q):
    """Map a UI action to a VISCA hex string, or None if unknown."""
    zs = clamp(q.get("zspeed", [None])[0], 0, 7, 3)        # zoom speed 0-7
    n = clamp(q.get("n", [None])[0], 0, 15, 0)             # preset 0-15
    dirs = {
        "up": (3, 1), "down": (3, 2), "left": (1, 3), "right": (2, 3),
        "upleft": (1, 1), "upright": (2, 1),
        "downleft": (1, 2), "downright": (2, 2), "stop": (3, 3),
    }
    if action in dirs:
        p, t = dirs[action]
        return f"810106011814{p:02X}{t:02X}FF"
    if action == "goto":                                    # absolute pan/tilt, as /api/pos reports
        pan = clamp(q.get("pan", [None])[0], -0x8000, 0x7FFF, None)
        tilt = clamp(q.get("tilt", [None])[0], -0x8000, 0x7FFF, None)
        if pan is None or tilt is None:
            return None
        return f"810106021814{to_nibbles(pan)}{to_nibbles(tilt)}FF"
    return {
        "home": "81010604FF",
        "zoomin": f"810104072{zs:X}FF",
        "zoomout": f"810104073{zs:X}FF",
        "zoomstop": "8101040700FF",
        "autofocus": "8101043802FF",
        "recall": f"8101043F02{n:02X}FF",
        "save": f"8101043F01{n:02X}FF",
    }.get(action)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass  # keep the journal quiet; errors are reported via responses

    def send_json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        if url.path in ("/", "/index.html"):
            body = (HERE / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif url.path == "/stream":
            self.relay_stream()
        elif url.path == "/snapshot":
            self.relay_snapshot()
        elif url.path == "/api/ptz":
            self.ptz(q)
        elif url.path == "/api/pos":
            self.position()
        elif url.path == "/api/zoom":
            self.zoom_position()
        else:
            self.send_json(404, {"error": "not found"})

    def ptz(self, q):
        action = q.get("action", [""])[0]
        code = visca_for(action, q)
        if not code:
            return self.send_json(400, {"error": f"unknown action {action!r}"})
        try:
            with cam_request(f"/command/ptzf.cgi?visca={code}") as r:
                r.read()
            self.send_json(200, {"ok": True, "action": action})
        except (urllib.error.URLError, OSError) as e:
            self.send_json(502, {"error": str(e)})

    def position(self):
        try:
            with cam_request("/command/visca-inquiry.cgi?visca=81090612FF") as r:
                raw = r.read().decode().strip()
            m = re.fullmatch(r"9050([0-9a-fA-F]{8})([0-9a-fA-F]{8})[fF]{2}", raw)
            if not m:
                return self.send_json(200, {"raw": raw})
            self.send_json(200, {"pan": from_nibbles(m[1]), "tilt": from_nibbles(m[2])})
        except (urllib.error.URLError, OSError) as e:
            self.send_json(502, {"error": str(e)})

    def zoom_position(self):
        """Optical zoom position: 0 = widest, 0x4000 (16384) = 25x."""
        try:
            with cam_request("/command/visca-inquiry.cgi?visca=81090447FF") as r:
                raw = r.read().decode().strip()
            m = re.fullmatch(r"9050([0-9a-fA-F]{8})[fF]{2}", raw)
            if not m:
                return self.send_json(200, {"raw": raw})
            self.send_json(200, {"zoom": from_nibbles(m[1]) & 0xFFFF})
        except (urllib.error.URLError, OSError) as e:
            self.send_json(502, {"error": str(e)})

    def relay_snapshot(self):
        try:
            with cam_request("/oneshotimage.jpg", timeout=10) as r:
                data = r.read()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition",
                             'inline; filename="sony-cam.jpg"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
        except (urllib.error.URLError, OSError) as e:
            self.send_json(502, {"error": str(e)})

    def relay_stream(self):
        try:
            upstream = cam_request("/image", timeout=10)
        except (urllib.error.URLError, OSError) as e:
            return self.send_json(502, {"error": str(e)})
        with upstream:
            self.send_response(200)
            self.send_header("Content-Type", upstream.headers["Content-Type"])
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            try:
                while chunk := upstream.read1(65536):
                    self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass  # viewer went away, or camera dropped the stream


if __name__ == "__main__":
    os.chdir(HERE)
    print(f"Sony cam panel on http://{HOST}:{PORT}", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
````

### `~/sony-cam/index.html` (mode 644)

````html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sony PTZ Camera</title>
<style>
  :root {
    --bg: #0e1013;
    --panel: #171a1f;
    --raised: #20252c;
    --raised-hover: #2a313a;
    --line: #2c323b;
    --text: #e7eaee;
    --muted: #8a93a0;
    --accent: #4da3ff;
    --accent-ink: #06121f;
    --warn: #ffb547;
    --bad: #ff6b6b;
    --good: #4cd18a;
    --radius: 14px;
  }
  * { box-sizing: border-box; }
  html, body { height: 100%; margin: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font: 16px/1.4 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    display: grid;
    grid-template-columns: minmax(0, 1fr) 440px;
    gap: 20px;
    padding: 20px;
    overflow: hidden;
    user-select: none;
    -webkit-user-select: none;
    touch-action: none;
  }

  /* ---- video ---- */
  .stage {
    position: relative;
    display: grid;
    place-items: center;
    background: #000;
    border-radius: var(--radius);
    overflow: hidden;
    min-height: 0;
  }
  .stage img {
    max-width: 100%;
    max-height: 100%;
    width: 100%;
    height: 100%;
    object-fit: contain;
    image-rendering: auto;
  }
  .overlay {
    position: absolute;
    left: 16px; right: 16px; top: 14px;
    display: flex; justify-content: space-between; align-items: center;
    font-size: 15px;
    pointer-events: none;
  }
  .chip {
    background: rgba(0,0,0,.55);
    padding: 6px 12px;
    border-radius: 999px;
    display: inline-flex; align-items: center; gap: 8px;
    font-variant-numeric: tabular-nums;
  }
  .dot { width: 9px; height: 9px; border-radius: 50%; background: var(--muted); }
  .dot.live { background: var(--good); }
  .dot.down { background: var(--bad); }

  /* ---- panel ---- */
  .panel {
    background: var(--panel);
    border-radius: var(--radius);
    padding: 22px;
    display: flex; flex-direction: column; gap: 22px;
    min-height: 0;
    overflow-y: auto;
  }
  h1 { font-size: 20px; margin: 0; font-weight: 600; }
  h1 small { display: block; color: var(--muted); font-size: 13px; font-weight: 400; margin-top: 2px; }
  h2 {
    font-size: 12px; text-transform: uppercase; letter-spacing: .08em;
    color: var(--muted); margin: 0 0 10px; font-weight: 600;
  }

  button {
    font: inherit;
    color: var(--text);
    background: var(--raised);
    border: 1px solid var(--line);
    border-radius: 12px;
    cursor: pointer;
    transition: background .12s, transform .06s;
  }
  button:hover { background: var(--raised-hover); }
  button:active, button.held { background: var(--accent); color: var(--accent-ink); border-color: var(--accent); }
  button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }

  .pad {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    aspect-ratio: 1;
    max-width: 330px;
    margin: 0 auto;
    width: 100%;
  }
  .pad button { font-size: 30px; display: grid; place-items: center; }
  .pad .diag { font-size: 22px; color: var(--muted); }
  .pad .home { font-size: 15px; font-weight: 600; }

  .row { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .row button { height: 64px; font-size: 18px; }
  .row.three { grid-template-columns: 1fr 1fr 1fr; }


  .presets { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .presets button { height: 56px; font-size: 18px; font-variant-numeric: tabular-nums; }
  body.saving .presets button { border-color: var(--warn); color: var(--warn); }
  .save-toggle[aria-pressed=true] { background: var(--warn); color: #1d1300; border-color: var(--warn); }

  .hint { color: var(--muted); font-size: 13px; margin-top: auto; }
  kbd {
    background: var(--raised); border: 1px solid var(--line); border-bottom-width: 2px;
    border-radius: 5px; padding: 0 5px; font: 12px ui-monospace, monospace;
  }

  .toast {
    position: fixed; left: 50%; bottom: 28px; transform: translateX(-50%);
    background: var(--raised); border: 1px solid var(--line);
    padding: 10px 18px; border-radius: 999px;
    opacity: 0; transition: opacity .2s;
    pointer-events: none;
  }
  .toast.show { opacity: 1; }
  .toast.bad { border-color: var(--bad); color: var(--bad); }

  @media (max-width: 900px) {
    body { grid-template-columns: 1fr; grid-template-rows: 50vh auto; overflow: auto; padding: 16px; }
  }
</style>
</head>
<body>

<main class="stage">
  <img id="video" alt="Live video from the Sony camera">
  <div class="overlay">
    <span class="chip"><span id="dot" class="dot"></span><span id="status">Connecting…</span></span>
    <span class="chip" id="clock"></span>
  </div>
</main>

<aside class="panel">
  <h1>Sony SNC-RZ30N <small>192.168.0.100 · pan / tilt / zoom</small></h1>

  <section>
    <h2>Pan &amp; tilt <span id="pos" style="text-transform:none;letter-spacing:0;font-weight:400"></span></h2>
    <div class="pad">
      <button class="diag" data-move="upleft"   aria-label="Up left">↖</button>
      <button              data-move="up"       aria-label="Up">▲</button>
      <button class="diag" data-move="upright"  aria-label="Up right">↗</button>
      <button              data-move="left"     aria-label="Left">◀</button>
      <button class="home" data-tap="home"      aria-label="Home position">HOME</button>
      <button              data-move="right"    aria-label="Right">▶</button>
      <button class="diag" data-move="downleft" aria-label="Down left">↙</button>
      <button              data-move="down"     aria-label="Down">▼</button>
      <button class="diag" data-move="downright" aria-label="Down right">↘</button>
    </div>
  </section>

  <section>
    <h2>Zoom</h2>
    <div class="row three">
      <button data-zoom="zoomout">− Wide</button>
      <button data-tap="autofocus">Focus</button>
      <button data-zoom="zoomin">Tele +</button>
    </div>
  </section>

  <section>
    <h2>Presets</h2>
    <div class="presets" id="presets"></div>
    <div class="row" style="margin-top:8px">
      <button class="save-toggle" id="saveToggle" aria-pressed="false">Save to preset…</button>
      <button id="snap">Snapshot</button>
    </div>
  </section>

  <p class="hint">
    Hold a button to move. Keys: <kbd>←↑→↓</kbd> move, <kbd>+</kbd>/<kbd>−</kbd> zoom,
    <kbd>H</kbd> home, <kbd>1</kbd>–<kbd>6</kbd> presets, <kbd>F11</kbd> exit full screen.
  </p>
</aside>

<div class="toast" id="toast" role="status" aria-live="polite"></div>

<script>
const $ = (s) => document.querySelector(s);

let toastTimer;
function toast(msg, bad = false) {
  const t = $('#toast');
  t.textContent = msg;
  t.classList.toggle('bad', bad);
  t.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove('show'), 1800);
}

async function ptz(action, extra = {}) {
  const params = new URLSearchParams({ action, ...extra });
  try {
    const r = await fetch('/api/ptz?' + params);
    if (!r.ok) throw new Error((await r.json()).error || r.status);
  } catch (e) {
    toast('Camera command failed: ' + e.message, true);
  }
}

/* Hold-to-move: start on press, always stop on release / leave / blur. */
let active = null;          // { stopAction, el }
function begin(action, stopAction, el) {
  if (active) end();
  active = { stopAction, el };
  el?.classList.add('held');
  ptz(action);
}
function end() {
  if (!active) return;
  const { stopAction, el } = active;
  active = null;
  el?.classList.remove('held');
  ptz(stopAction);
}
window.addEventListener('blur', end);
document.addEventListener('visibilitychange', () => document.hidden && end());

function holdable(el, action, stopAction) {
  el.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    el.setPointerCapture(e.pointerId);
    begin(action, stopAction, el);
  });
  for (const ev of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    el.addEventListener(ev, end);
  }
}
document.querySelectorAll('[data-move]').forEach((b) => holdable(b, b.dataset.move, 'stop'));
document.querySelectorAll('[data-zoom]').forEach((b) => holdable(b, b.dataset.zoom, 'zoomstop'));
document.querySelectorAll('[data-tap]').forEach((b) =>
  b.addEventListener('click', () => { ptz(b.dataset.tap); if (b.dataset.tap === 'home') toast('Going home'); }));


/* Presets */
let saving = false;
const saveToggle = $('#saveToggle');
function setSaving(on) {
  saving = on;
  document.body.classList.toggle('saving', on);
  saveToggle.setAttribute('aria-pressed', on);
  saveToggle.textContent = on ? 'Tap a preset to save…' : 'Save to preset…';
}
saveToggle.addEventListener('click', () => setSaving(!saving));

function usePreset(n) {
  if (saving) {
    ptz('save', { n });
    toast(`Saved current view to preset ${n}`);
    setSaving(false);
  } else {
    ptz('recall', { n });
    toast(`Preset ${n}`);
  }
}
for (let n = 1; n <= 6; n++) {
  const b = document.createElement('button');
  b.textContent = n;
  b.addEventListener('click', () => usePreset(n));
  $('#presets').append(b);
}

/* Snapshot: saves into the browser's download folder. */
$('#snap').addEventListener('click', () => {
  const a = document.createElement('a');
  const ts = new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-');
  a.href = '/snapshot?t=' + Date.now();
  a.download = `sony-cam-${ts}.jpg`;
  a.click();
  toast('Snapshot saved to Downloads');
});

/* Keyboard */
const keyMoves = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right' };
const keyZoom = { '+': 'zoomin', '=': 'zoomin', '-': 'zoomout' };
const down = new Set();
document.addEventListener('keydown', (e) => {
  if (e.repeat || down.has(e.key)) return;
  if (keyMoves[e.key]) { down.add(e.key); begin(keyMoves[e.key], 'stop',
      document.querySelector(`[data-move="${keyMoves[e.key]}"]`)); e.preventDefault(); }
  else if (keyZoom[e.key]) { down.add(e.key); begin(keyZoom[e.key], 'zoomstop',
      document.querySelector(`[data-zoom="${keyZoom[e.key]}"]`)); }
  else if (e.key === 'h' || e.key === 'H') ptz('home');
  else if (/^[1-6]$/.test(e.key)) usePreset(Number(e.key));
  else if (e.key === 'Escape' && saving) setSaving(false);
});
document.addEventListener('keyup', (e) => {
  if (down.delete(e.key)) end();
});

/* Video stream with automatic reconnect */
const video = $('#video');
function setStatus(text, state) {
  $('#status').textContent = text;
  $('#dot').className = 'dot ' + (state || '');
}
function connect() {
  setStatus('Connecting…');
  video.src = '/stream?t=' + Date.now();
}
video.addEventListener('load', () => setStatus('Live', 'live'));
video.addEventListener('error', () => {
  setStatus('No signal — retrying', 'down');
  setTimeout(connect, 3000);
});
connect();

/* Position readout + clock */
async function pollPos() {
  try {
    const r = await fetch('/api/pos');
    const p = await r.json();
    $('#pos').textContent = 'pan' in p ? `· ${p.pan}, ${p.tilt}` : '';
  } catch { $('#pos').textContent = ''; }
}
setInterval(pollPos, 1500);
pollPos();

function tick() {
  $('#clock').textContent = new Date().toLocaleTimeString('sv-SE');
}
setInterval(tick, 1000);
tick();
</script>
</body>
</html>
````

### `~/sony-cam/show.sh` (mode 755)

````sh
#!/bin/sh
# Open the camera panel full-screen on the Pi's HDMI display.
# Works from the desktop or over SSH. Press F11 (or Alt+F4) on the Pi to leave.
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
systemctl --user start sony-cam.service
exec chromium --app=http://127.0.0.1:8088 --start-fullscreen \
  --user-data-dir="$HOME/.config/sony-cam-chromium" \
  --password-store=basic --no-first-run --noerrdialogs --disable-session-crashed-bubble \
  --ozone-platform=wayland >/dev/null 2>&1
````

### `~/.config/systemd/user/sony-cam.service` (mode 644)

````ini
[Unit]
Description=Sony SNC-RZ30N control panel (http://127.0.0.1:8088)
After=network-online.target

[Service]
ExecStart=/usr/bin/python3 %h/sony-cam/server.py
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
````

### `~/.local/share/applications/sony-cam.desktop` (mode 644)

````ini
[Desktop Entry]
Type=Application
Name=Sony Camera
Comment=Live view and pan/tilt/zoom for the SNC-RZ30N
Exec=/home/norb0rg/sony-cam/show.sh
Icon=camera-video
Categories=AudioVideo;Video;
Terminal=false
````
