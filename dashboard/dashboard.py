#!/usr/bin/env python3
"""
vis dashboard: a web page to switch the camera effects from a PC or phone on the same network.

Open:  http://minima-cm5.local:8080   (works on any Wi-Fi the Pi is on; or http://<Pi's IP>:8080)
Run:   ~/vision/.venv/bin/python ~/vision/dashboard/dashboard.py
       (normally runs as the user service vis-dashboard: systemctl --user status vis-dashboard)

Every button runs the vis launcher (~/vision/vis), so the dashboard and the command line always agree.
No password: anyone on the same network can open it.
"""

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import params
from monitor import Monitor
from terminal import Tee, Terminal

# Chimera (its tab and the Chimera box) lives in ../chimera. Without it, the rest of the dashboard works as before.
sys.path.append(str(Path(__file__).resolve().parent.parent / "chimera"))   # Chimera (moved from ~/karaoke)
try:
    import player as karaoke
except ImportError as e:
    karaoke = None
    print(f"No karaoke tab: {e}", file=sys.stderr)

PORT = 8080
VIS = "/home/norb0rg/vision/vis"
PRESETS = Path("/home/norb0rg/vision/fx/presets")
PAGE = Path(__file__).with_name("index.html")
VISUALS = Path(__file__).parent.parent / "visuals"     # the Spice99 overlays, shown on the Experiments tab

# task -> (label, group, what it can take)
TASKS = {
    "feed":            ("Camera feed", "Camera", set()),
    "trail":           ("Trail", "Effects", {"settings"}),
    "mosh-person":     ("Mosh person / background", "Effects", {"settings"}),
    "body-swap":       ("Body swap", "Effects", {"settings"}),
    "blocked":         ("Blocked", "Effects", {"settings"}),
    "mosh":            ("Mosh", "Effects", set()),
    "echo":            ("Echo", "Effects", set()),
    "personface":      ("Person + face", "Hailo", set()),
    "track":           ("Person tracking", "Hailo", set()),
    "pose":            ("Pose", "Hailo", set()),
    "detect":          ("Detect", "Hailo", set()),
    "seg":             ("Segmentation", "Hailo", set()),
    "seg8":            ("Segmentation (v8)", "Hailo", set()),
    "classify":        ("Classify", "Hailo", set()),
    "depth":           ("Depth", "Hailo", set()),
    "lowlight":        ("Low light", "Hailo", set()),
}
# What can be previewed next to what (the same rules as in vis): only one program can use the Hailo, but the person
# effects share one Hailo model and one stream, so the running one can make the preview of another, or change into it
# without a restart (vis switch).
PERSON = {"trail", "mosh-person", "body-swap", "blocked"}
NO_HAILO = {"feed", "mosh", "echo"}
STREAMS = {}   # task -> stream path, read from vis list

state = {"busy": None, "log": []}
last_singer = []   # the singer's settings, as last given from here
last_preview = []   # [task, settings] of the preview last asked for here
lock = threading.Lock()


SING_SETS = Path(__file__).parent / "singer-sets.json"     # the Chimera box's saved sets ("My default"), made with its Save button

def vis(*args):
    """Run vis, return its output."""
    proc = subprocess.run([VIS, *args], capture_output=True, text=True, timeout=120)
    return (proc.stdout + proc.stderr).strip()


def log(text):
    stamp = time.strftime("%H:%M:%S")
    for line in text.splitlines() or [""]:
        state["log"].append(f"{stamp}  {line}")
        if line and not line.startswith("> "):
            print(f"vis: {line}", flush=True)            # vis's answer, to the Terminal
        if re.search(r"did not start|^Error: |can't be previewed", line):
            monitor.errors.note(line.removeprefix("Error: "))
    del state["log"][:-40]


def commands():
    """The Log box: the last vis commands, from whoever ran them (this page, a terminal, Claude), newest last."""
    try:
        return (Path(VIS).parent / "logs/commands.txt").read_text().splitlines()[-150:]
    except OSError:
        return []


def read_streams():
    for line in vis("list").splitlines():
        m = re.match(r"^\s+(\S+)\s+-> /(\S+)", line)
        if m:
            STREAMS[m.group(1)] = m.group(2)


def status():
    out = vis("status")
    running = re.findall(r"^running\s+(\S+)", out, re.M)
    look = re.search(r"^VHS look (\S+) on (\S+)", out, re.M)
    singer = re.search(r"^singer on (\S+)", out, re.M)
    source = re.search(r"^source (youtube|video|black) ?(.*?) -> ", out, re.M)
    preview = re.search(r"^preview of (\S+) -> \S+/(\S+)", out, re.M)
    area = re.search(r"^mosh-person area: (\w+)", out, re.M)
    looping = re.search(r"^source loop every (\d+) s", out, re.M)
    return {"running": running, "area": area.group(1) if area else None, "preview": {"task": preview.group(1), "stream": preview.group(2)} if preview else None,
            "singerOn": singer.group(1) if singer else None,
            "source": {"kind": source.group(1), "what": source.group(2), "paused": source_paused(),
                                                 "loop": int(looping.group(1)) if looping else 0} if source else None, "projector": "projector window open" in out,
            "look": look.group(1) if look else "off", "lookOn": look.group(2) if look else None}


def source_paused():
    """Is the saved video paused (vis source pause)?"""
    try:
        return (Path(VIS).parent / "run/source.control").read_text().strip() == "pause"
    except OSError:
        return False


def stream_up(path):
    """Is somebody sending this stream now? Asks MediaMTX, as a player would."""
    try:
        with socket.create_connection(("127.0.0.1", 8554), timeout=0.5) as s:
            s.sendall(f"DESCRIBE rtsp://127.0.0.1:8554/{path} RTSP/1.0\r\nCSeq: 1\r\nAccept: application/sdp\r\n\r\n".encode())
            return s.recv(64).split(b" ")[1:2] == [b"200"]
    except OSError:
        return False


known_up = {}   # stream -> process id of the program it was found up for, so MediaMTX is only asked about new ones


def streams_up(now):
    """The streams of what is running that can be opened by now: {stream: process id}. A program takes some seconds
    before its stream is there, and the page must not open it sooner."""
    wanted = {STREAMS.get(t): t for t in now["running"]}
    if now["singerOn"]:
        wanted["aw-singer"] = "singer"
    if now["source"]:
        wanted["aw-source"] = "source"
    if now["lookOn"]:
        wanted["aw-vhs"] = "vhs"
    if now["preview"]:
        wanted.setdefault(now["preview"]["stream"], "preview")
    up = {}
    for stream, name in wanted.items():
        try:
            pid = (Path(VIS).parent / "run" / f"{name}.pid").read_text().strip()
        except OSError:
            pid = "inside"                     # a preview inside the running effect
        if stream and (known_up.get(stream) == pid or stream_up(stream)):
            up[stream] = pid
    known_up.clear()
    known_up.update(up)
    return up


def outdated(now):
    """Did the running person effect start before its scripts were last changed? Then it doesn't know the new
    settings, and has to be restarted once."""
    effect = next((t for t in now["running"] if t in PERSON), None)
    scripts = (Path(VIS).parent / "fx").glob("*.py")
    try:
        return bool(effect) and (Path(VIS).parent / "run" / f"{effect}.pid").stat().st_mtime < max(
            f.stat().st_mtime for f in scripts)
    except OSError:
        return False


UPDATED = "the effect has been updated since it started. Press Start to restart it"


def look_word(req):
    """The VHS look asked for: "off" or a preset name. Raises ValueError on an unknown one."""
    look = req.get("look") or "off"
    if look != "off" and look not in {p.stem for p in PRESETS.glob("*.json")}:
        raise ValueError(f"unknown look {look!r}")
    return look


def setting_words(group, req):
    """The filled-in settings as name=value words; empty ones are left out, so the script's default applies."""
    words = []
    for param in group:
        value = str(req.get(param["key"], "")).strip()
        if value:
            words.append(f"{param['key']}={params.check(param, value)}")
    return words


def task_params(task, req):
    """The settings of a task; of the mosh and the trail only those that do something in the area or style asked for."""
    first = params.SETTINGS[task][0]
    area = req.get(first["key"]) or params.default_of(first)
    return [q for q in params.SETTINGS[task] if q["areas"] is None or area in q["areas"]]


def live_words(task, req):
    """Every setting of a task as name=value words for "vis set" / "vis preview"; empty ones get their default, so
    a slider moved back to its default works too. [] for a task whose settings can't change while it runs."""
    can = TASKS[task][2]
    if "settings" in can:
        group = task_params(task, req)
        words = setting_words(group, req)
        given = {w.split("=")[0] for w in words}
        return words + [f"{q['key']}={params.default_of(q)}" for q in group if q["key"] not in given]
    return []


def singer_words(req):
    """All the singer's settings as name=value words; empty ones get their default."""
    return [f"{q['key']}={params.check(q, str(req.get(q['key']) or params.default_of(q)))}" for q in params.SINGER_PARAMS]


def singer_step(req):
    """Put the singer as the page has it: on or off, with these settings. True if something changed."""
    if not isinstance(req, dict):
        return False
    words, on = singer_words(req), status()["singerOn"]
    if req.get("on") and not on:
        log("> singer on " + " ".join(words))
        log(vis("singer", "on", *words))
    elif req.get("on") and words != last_singer:
        log("> singer " + " ".join(words))
        if not confirmed("singer", lambda: vis("singer", *words)):
            log("Error: the singer has not confirmed the change")
    elif not req.get("on") and on:
        log("> singer off")
        log(vis("singer", "off"))
    else:
        return False
    last_singer[:] = words if req.get("on") else []
    return True



def apply_changes(task, words, req, old=None):
    """Start pressed on what is already running: apply what is different, without restarting the effect.
    old: the person effect that runs now, when it has to change into task."""
    now, did = status(), False
    if old:
        log(f"> switch {task} " + " ".join(words))
        out = vis("switch", task, *words)
        log(out)
        if not out.startswith("Changed"):
            return
        now = {**now, "lookOn": now["lookOn"] and task}
        did = True
    elif words:
        log("> set " + " ".join(words))
        if not confirmed(task, lambda: vis("set", *words)):
            log("Error: the effect has not confirmed the change")
        did = True
    vis("preview", "off")
    did = singer_step(req.get("singer")) or did
    look = look_word(req)
    if look != (now["look"] if now["lookOn"] == task else "off"):
        log(f"> vhs {look}")
        log(vis("vhs", look))
        did = True
    if bool(req.get("projector", True)) != now["projector"]:
        log(vis("show", task) if req.get("projector", True) else vis("hide") or "projector closed")
        did = True
    if not did:
        log("already running, nothing to change")


def confirmed(name, act):
    """Do act(), which gives an effect new settings, and wait until the effect says in its log that it uses them."""
    file = Path(VIS).parent / "logs" / f"{name}.log"
    said = lambda: len(re.findall(r"^(?:Changed|Preview changed|Preview):", file.read_text(errors="replace"), re.M)) if file.exists() else 0
    before = said()
    act()
    for _ in range(40):
        if said() != before:
            return True
        time.sleep(0.1)
    return False


def start_preview(task, words):
    """Show task with these settings next to what is running. Returns the answer for the page: applied = the effect
    has confirmed it; without it, the page waits until the Pi is no longer busy."""
    now = status()
    effect = next((t for t in now["running"] if t != "feed"), "feed")
    inside = task in PERSON and effect in PERSON
    if task == "feed" or (task == effect and not words) or not (inside or task in NO_HAILO or effect in NO_HAILO):
        vis("preview", "off")
        return {"ok": task == effect}
    there = now["preview"] and (now["preview"]["task"] == task or {now["preview"]["task"], task} <= PERSON)
    last_preview[:] = [task, words]
    if inside or there:
        # A preview inside the effect writes to the effect's log, one of its own to preview.log.
        return {"ok": True, "applied": confirmed(effect if inside else "preview", lambda: vis("preview", task, *words))}
    ok = run_action(f"Starting the preview of {TASKS[task][0]}",      # a program of its own: some seconds
                      lambda: (log(f"> preview {task}"), log(vis("preview", task, *words))))
    return {"ok": ok} if ok else {"error": "busy, try again in a moment"}


def build_start(req):
    """Request from the page -> (task, vis words). Raises ValueError on bad input."""
    task = req.get("task")
    if task not in TASKS:
        raise ValueError(f"unknown task {task!r}")
    can = TASKS[task][2]
    words = [look_word(req)]       # always said, also "off", so it replaces the look that is on now
    if "settings" in can:
        words += setting_words(task_params(task, req), req)
    return task, words


def run_action(name, fn):
    """Run one action at a time in the background; the page shows progress via /api/state."""
    with lock:
        if state["busy"]:
            return False
        state["busy"] = name
    def work():
        try:
            fn()
        except Exception as e:   # shown on the page
            log(f"Error: {e}")
        finally:
            state["busy"] = None
    threading.Thread(target=work, daemon=True).start()
    return True


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def end_headers(self):
        # The PC/Mac page is served from its own address, so the browser calls this a different origin and hides
        # every answer unless we allow it here. One place for all of them: dashboard, /karaoke and the tracks
        # (player.py's reply and send_track end their headers through this handler too).
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Expose-Headers", "Content-Range")
        super().end_headers()

    def do_OPTIONS(self):
        # Our POSTs send JSON and the player asks for parts of a track, so the browser asks permission first.
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Range")
        self.send_header("Access-Control-Max-Age", "86400")
        self.end_headers()

    def log_message(self, *args):   # keep the service log quiet
        pass

    def do_GET(self):
        if karaoke and re.match(r"/karaoke(/|\?|$)", self.path):
            karaoke.handle_get(self)
        elif self.path == "/":
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif re.match(r"/experiments/?(\?|$)", self.path):   # Claude's tab: whatever is being shown at the moment
            self._send(200, (PAGE.parent / "experiments.html").read_bytes(), "text/html; charset=utf-8")
        elif m := re.fullmatch(r"/experiments/files/(loops|stills|stills/house)/([\w-]+\.(webm|png|jpg))", self.path):
            file = VISUALS / m[1] / m[2]
            if not file.is_file():
                return self._send(404, {"error": "not found"})
            kind = {"webm": "video/webm", "png": "image/png", "jpg": "image/jpeg"}[m[3]]
            if karaoke:
                karaoke.send_track(self, file, kind)      # in parts when the browser asks: the loops are up to 60 MB
            else:
                self._send(200, file.read_bytes(), kind)
        elif m := re.fullmatch(r"/experiments/final/(wide)\.mp4", self.path):   # the finished karaoke videos in ~/Videos
            file = Path.home() / "Videos" / f"Skaraborgs Sista Riddare - Bortom allt men ändå nära (karaoke).mp4"
            if not file.is_file():
                return self._send(404, {"error": "not found"})
            if karaoke:
                karaoke.send_track(self, file, "video/mp4")
            else:
                self._send(200, file.read_bytes(), "video/mp4")
        elif m := re.fullmatch(r"/experiments/clip/([\w-]+\.(mp4|m4a))", self.path):   # test renders, ~/vision/experiments/clip
            file = PAGE.parent.parent / "experiments" / "clip" / m[1]
            if not file.is_file():
                return self._send(404, {"error": "not found"})
            kind = {"mp4": "video/mp4", "m4a": "audio/mp4"}[m[2]]
            if karaoke:
                karaoke.send_track(self, file, kind)      # in parts, so the browser can seek
            else:
                self._send(200, file.read_bytes(), kind)
        elif re.match(r"/stage(\?|$)", self.path):   # the projector's picture with a Source video, for the preview
            self._send(200, (PAGE.parent / "stage.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/config":
            self._send(200, {
                "tasks": [{"id": t, "label": l, "group": g, "can": sorted(c), "stream": STREAMS.get(t),
                           "person": t in PERSON, "hailo": t not in NO_HAILO,
                           "info": params.TASK_INFO.get(t, ""), "brief": params.OPTIONS_BRIEF.get(t, "")}
                          for t, (l, g, c) in TASKS.items()],
                "looks": sorted(p.stem for p in PRESETS.glob("*.json")),
                "settings": {t: [params.for_page(q) for q in group] for t, group in params.SETTINGS.items()},
                "sets": params.SETS,
                "singer": [params.for_page(q) for q in params.SINGER_PARAMS],
                "singerSets": json.loads(SING_SETS.read_text()) if SING_SETS.exists() else {},
                "videos": [v for v in params.video_choices()["VIDEO"] if v != "newest"],
                "youtube": params.YOUTUBE,
                "info": params.OPTION_INFO,
            })
        elif self.path == "/api/state":
            now, health = status(), monitor.get()
            if karaoke and now["singerOn"]:      # its picture comes from a browser, not from an ffmpeg the monitor can count
                health = {**health, "fps": {**health["fps"], "singer": karaoke.show["report"].get("fps")}}
                now["singing"] = "playing" if karaoke.show["playing"] else "paused" if karaoke.show["paused"] else "ready"
            layout = Path(VIS).parent / "run" / "stage.layout"
            self._send(200, {**now, "layout": layout.read_text().strip() if layout.exists() else "full", "up": streams_up(now), "outdated": outdated(now), "busy": state["busy"], "log": commands(), "monitor": health, "errors": monitor.errors.latest(3), "terminal": terminal.latest(300)})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(length) or b"{}") if length else {}
        except ValueError:
            return self._send(400, {"error": "bad request"})

        if karaoke and self.path.startswith("/karaoke/"):
            return karaoke.handle_post(self, req)
        if self.path == "/api/start":
            try:
                task, words = build_start(req)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            show = bool(req.get("projector", True))
            now = status()
            effects = [t for t in now["running"] if t != "feed"]
            stale = outdated(now)             # then everything below that avoids a restart is skipped
            old = effects[0] if not stale and len(effects) == 1 and task != effects[0] and {task, effects[0]} <= PERSON else None
            if old or (effects == [task] and not stale) or (task == "feed" and not effects and "feed" in now["running"]):
                try:
                    changes = live_words(task, req)
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                ok = run_action(f"Changing to {TASKS[task][0]}" if old else "Applying", lambda: apply_changes(task, changes, req, old))
                return self._send(200 if ok else 409, {"ok": ok} if ok else {"error": "busy, try again in a moment"})

            # Already running as a preview with exactly these settings: keep that one, so the projector switches at once.
            if now["preview"] and now["preview"]["task"] == task and last_preview == [task, live_words(task, req)]:
                words.append("from-preview")

            def start():
                log(f"> {'show' if show else 'start'} {' '.join([task, *words])}")
                if task == "feed":
                    vis("stop", "effects")    # then only the camera shows; vis stops the old effect in the other cases
                if not show:
                    vis("hide")
                log(vis("show" if show else "start", task, *words))
                singer_step(req.get("singer"))
            ok = run_action(f"Starting {TASKS[task][0]}", start)
        elif self.path == "/api/stop":
            what = req.get("what", "effects")
            if what not in ("effects", "all"):
                return self._send(400, {"error": "bad stop"})

            def stop():
                # "all" also takes the VHS look off the plain camera. The camera itself has its own switch.
                log(f"> stop {what}")
                before = status()
                log(vis("stop", "effects") or "no effect was running")
                if what == "all" and before["lookOn"] == "feed":
                    log(vis("vhs", "off"))
                if what == "all" and before["singerOn"]:
                    log(vis("singer", "off"))
                if before["projector"] and before["running"] not in ([], ["feed"]) and "feed" in before["running"]:
                    log(vis("show", "feed"))      # back to the camera, not a frozen picture
            ok = run_action("Stopping", stop)
        elif self.path == "/api/camera":   # the camera feed; off stops everything, because every effect needs it
            try:
                _, words = build_start({**req, "task": "feed"})
            except ValueError as e:
                return self._send(400, {"error": str(e)})

            def camera():
                if not req.get("on"):
                    log("> stop all")
                    log(vis("stop", "all") or "nothing to stop")
                elif [t for t in status()["running"] if t != "feed"]:
                    log("> start feed")           # the camera had stopped under a running effect: leave that alone
                    log(vis("start", "feed"))
                else:
                    show = bool(req.get("projector", True))
                    log(f"> {'show' if show else 'start'} feed {' '.join(words)}")
                    log(vis("show" if show else "start", "feed", *words))
                    singer_step(req.get("singer"))
            ok = run_action("Camera on" if req.get("on") else "Camera off", camera)
        elif self.path == "/api/change":   # live: change the running effect; preview: any effect, only in the second picture
            task, mode = req.get("task"), req.get("mode")
            if task not in TASKS or mode not in ("live", "preview", "off"):
                return self._send(400, {"error": "bad change"})
            if mode == "off":
                vis("preview", "off")
                return self._send(200, {"ok": True})
            try:
                words = live_words(task, req)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            now = status()
            if outdated(now) and (task in now["running"] or (mode == "preview" and task in PERSON)):
                return self._send(200, {"error": UPDATED})
            if mode == "preview":
                return self._send(200, start_preview(task, words))
            if not words or task not in status()["running"]:
                return self._send(200, {"ok": False})
            done = confirmed(task, lambda: vis("set", *words))
            vis("preview", "off")
            log("> set " + " ".join(words))
            return self._send(200, {"ok": True, "applied": done})
        elif self.path == "/api/layout":   # how the projector arranges a Source video and the camera layer
            if req.get("layout") not in ("full", "camera"):
                return self._send(400, {"error": "unknown layout"})
            log(vis("layout", req["layout"]))
            return self._send(200, {"ok": True, "applied": True})
        elif self.path == "/api/singer-set":      # the Chimera box: keep its settings as a set ("Save as My default")
            keys, values = {q["key"]: q for q in params.SINGER_PARAMS}, {}
            try:
                for k, v in (req.get("values") or {}).items():
                    if k in keys and v not in ("", None):
                        values[k] = params.check(keys[k], str(v))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            sets = json.loads(SING_SETS.read_text()) if SING_SETS.exists() else {}
            sets["My default"] = values
            SING_SETS.write_text(json.dumps(sets, indent=1) + "\n")
            return self._send(200, {"ok": True, "sets": sets})
        elif self.path == "/api/source-control":   # the Source box: pause, play or restart the saved video
            word = req.get("do")
            if word not in ("pause", "play", "restart"):
                return self._send(400, {"error": "unknown"})
            out = vis("source", word)
            log(out)
            return self._send(200, {"ok": not out.startswith("No ")})
        elif self.path == "/api/source":   # the Source box: the camera, a YouTube stream or a saved video
            kind, sound = req.get("kind"), "on" if req.get("sound") else "off"
            if kind == "youtube":
                what = str(req.get("link") or "").strip()
                if not re.fullmatch(r"https://(www\.|m\.)?(youtube\.com/(watch\?\S+|live/\S+)|youtu\.be/\S+)", what):
                    return self._send(400, {"error": "That is not a YouTube link"})
                what = re.sub(r"&(list|index|start_radio|pp)=[^&]*", "", what)        # only the video, not the playlist
            elif kind == "video":
                what = req.get("video")
                if what not in params.video_choices()["VIDEO"] or what == "newest":
                    return self._send(400, {"error": "unknown video"})
            elif kind not in ("camera", "black"):
                return self._send(400, {"error": "bad source"})
            output = "pc" if req.get("output") == "pc" else "pi"
            delay = min(max(int(req.get("delay") or 300), 0), 1500)
            looping = kind == "youtube" and bool(req.get("loop"))       # all YouTube choices in turn, without sound
            words = ["off"] if kind == "camera" else ["black"] if kind == "black" else \
                [kind, what, f"sound={'off' if looping else sound}", f"output={output}", f"delay={delay}", *(["loop=30"] if looping else [])]
            name = "Back to the camera" if kind == "camera" else "Black screen" if kind == "black" else "Starting the YouTube stream" if kind == "youtube" else "Starting the video"
            try:
                now = (Path(__file__).resolve().parent.parent / "run" / "source.args").read_text().split()
            except OSError:
                now = []
            same = lambda ws: [w for w in ws if not w.startswith(("sound=", "start="))]
            # a saved video loads paused at its first picture and waits for Play, unless that same video is playing now
            if kind == "video" and not (now[:2] == words[:2] and not source_paused()):
                words.append("start=paused")
            # only Audio changed (same video, same settings): mute or unmute it while it plays, no new start
            if len(words) > 2 and now and now != words and same(now) == same(words) and " ".join(now[:2]) == " ".join(words[:2]):
                ok = run_action("Sound " + sound, lambda: (log(f"> source sound {sound}"), log(vis("source", "sound", sound))))
            else:
                ok = run_action(name, lambda: (log("> source " + " ".join(words)), log(vis("source", *words))))
        elif self.path == "/api/singer":   # the Singer box: on, off, or other settings while it sings
            try:
                singer_words(req)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            on = status()["singerOn"]
            if req.get("on") and on:              # only settings: the singer says when it uses them
                return self._send(200, {"ok": True, "applied": singer_step(req) or True})
            ok = run_action("Starting the singer" if req.get("on") else "Stopping the singer", lambda: singer_step(req))
        elif self.path == "/api/look":   # on what is running, without restarting it
            try:
                look = look_word(req)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            ok = run_action("Changing VHS look", lambda: (log(f"> vhs {look}"), log(vis("vhs", look))))
        elif self.path == "/api/projector":
            if req.get("on"):
                ok = run_action("Projector on", lambda: (log("> show"), log(vis("show"))))
            else:
                ok = run_action("Projector off", lambda: (log("> hide"), log(vis("hide") or "projector closed")))
        else:
            return self._send(404, {"error": "not found"})
        self._send(200 if ok else 409, {"ok": ok} if ok else {"error": "busy, try again in a moment"})


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):      # a closed page is not a problem
            super().handle_error(request, client_address)


def main():
    global monitor, terminal
    terminal = Terminal()
    sys.stdout, sys.stderr = Tee(sys.stdout, terminal), Tee(sys.stderr, terminal)
    read_streams()
    monitor = Monitor(TASKS)
    # "::" with IPv6 = both IPv6 and IPv4 (the .local name can resolve to either).
    ThreadingHTTPServer.address_family = socket.AF_INET6
    server = Server(("::", PORT), Handler)
    print(f"vis dashboard on http://minima-cm5.local:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
