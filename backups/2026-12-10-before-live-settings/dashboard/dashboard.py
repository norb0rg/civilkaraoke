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
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import params
from monitor import Monitor

PORT = 8080
VIS = "/home/norb0rg/vision/vis"
VIDEOS = Path.home() / "Videos"
PRESETS = Path("/home/norb0rg/vision/fx/presets")
PAGE = Path(__file__).with_name("index.html")

# task -> (label, group, what it can take)
TASKS = {
    "feed":            ("Camera feed", "Camera", set()),
    "trail":           ("Trail", "Effects", set()),
    "video-trail":     ("Video trail", "Effects", {"magenta", "video"}),
    "mosh-person":     ("Mosh person", "Effects", {"settings"}),
    "mosh-background": ("Mosh background", "Effects", {"settings"}),
    "mosh":            ("Mosh", "Effects", set()),
    "echo":            ("Echo", "Effects", set()),
    "personface":      ("Person + face", "Hailo", set()),
    "pose":            ("Pose", "Hailo", set()),
    "detect":          ("Detect", "Hailo", set()),
    "seg":             ("Segmentation", "Hailo", set()),
    "seg8":            ("Segmentation (v8)", "Hailo", set()),
    "classify":        ("Classify", "Hailo", set()),
    "depth":           ("Depth", "Hailo", set()),
    "lowlight":        ("Low light", "Hailo", set()),
}
STREAMS = {}   # task -> stream path, read from vis list

state = {"busy": None, "log": [], "projector": True}
lock = threading.Lock()


def vis(*args, env=None):
    """Run vis, return its output."""
    proc = subprocess.run([VIS, *args], capture_output=True, text=True, timeout=120,
                          env={**os.environ, **(env or {})})
    return (proc.stdout + proc.stderr).strip()


def log(text):
    stamp = time.strftime("%H:%M:%S")
    for line in text.splitlines() or [""]:
        state["log"].append(f"{stamp}  {line}")
    del state["log"][:-40]


def read_streams():
    for line in vis("list").splitlines():
        m = re.match(r"^\s+(\S+)\s+-> /(\S+)", line)
        if m:
            STREAMS[m.group(1)] = m.group(2)


def status():
    out = vis("status")
    running = re.findall(r"^running\s+(\S+)", out, re.M)
    look = re.search(r"^VHS look (\S+) on (\S+)", out, re.M)
    karaoke = re.search(r"^karaoke on (\S+)", out, re.M)
    return {"running": running, "karaokeOn": karaoke.group(1) if karaoke else None, "projector": "projector window open" in out,
            "look": look.group(1) if look else "off", "lookOn": look.group(2) if look else None}


def look_word(req):
    """The VHS look asked for: "off" or a preset name. Raises ValueError on an unknown one."""
    look = req.get("look") or "off"
    if look != "off" and look not in {p.stem for p in PRESETS.glob("*.json")}:
        raise ValueError(f"unknown look {look!r}")
    return look


def videos():
    files = sorted((p for p in VIDEOS.iterdir() if p.is_file() and not p.name.startswith(".")),
                   key=lambda p: p.stat().st_mtime, reverse=True) if VIDEOS.is_dir() else []
    return [p.name for p in files]


def setting_words(group, task, req):
    """The filled-in settings as name=value words; empty ones are left out, so the script's default applies.
    task=None for settings that belong to no task (the karaoke)."""
    words = []
    for param in group:
        value = str(req.get(param["key"], "")).strip()
        if value and (task is None or task in param["tasks"]):
            words.append(f"{param['key']}={params.check(param, value)}")
    return words


def build_start(req):
    """Request from the page -> (vis words, extra environment). Raises ValueError on bad input."""
    task = req.get("task")
    if task not in TASKS:
        raise ValueError(f"unknown task {task!r}")
    can = TASKS[task][2]
    words, env = [], {}
    words.append(look_word(req))   # always said, also "off", so it replaces the look that is on now
    if "magenta" in can and req.get("magenta"):
        words.append("magenta")
    if (req.get("karaoke") or {}).get("on"):
        words += ["karaoke", *setting_words(params.KARAOKE_PARAMS, None, req["karaoke"])]
    if "settings" in can:
        words += setting_words(params.MOSH_PARAMS, task, req)
    if "video" in can and req.get("video"):
        if req["video"] not in videos():
            raise ValueError("unknown video")
        env["VIDEO_FILE"] = str(VIDEOS / req["video"])
    return task, words, env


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

    def log_message(self, *args):   # keep the service log quiet
        pass

    def do_GET(self):
        if self.path == "/":
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/config":
            self._send(200, {
                "tasks": [{"id": t, "label": l, "group": g, "can": sorted(c), "stream": STREAMS.get(t),
                           "info": params.TASK_INFO.get(t, ""), "brief": params.OPTIONS_BRIEF.get(t, "")}
                          for t, (l, g, c) in TASKS.items()],
                "looks": sorted(p.stem for p in PRESETS.glob("*.json")),
                "videos": videos(),
                "mosh": [params.for_page(q) for q in params.MOSH_PARAMS],
                "karaoke": [params.for_page(q) for q in params.KARAOKE_PARAMS],
                "info": params.OPTION_INFO,
            })
        elif self.path == "/api/state":
            self._send(200, {**status(), "busy": state["busy"], "log": state["log"], "monitor": monitor.get()})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(length) or b"{}") if length else {}
        except ValueError:
            return self._send(400, {"error": "bad request"})

        if self.path == "/api/start":
            try:
                task, words, env = build_start(req)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            show = bool(req.get("projector", True))

            def start():
                desc = " ".join([task, *words]) + (f"  (video: {Path(env['VIDEO_FILE']).name})" if env else "")
                log(f"> {'show' if show else 'start'} {desc}")
                # Stop the running effect first, so a restart picks up the new options.
                if task != "feed":
                    vis("stop", "effects")
                log(vis("show" if show else "start", task, *words, env=env))
            ok = run_action(f"Starting {TASKS[task][0]}", start)
        elif self.path == "/api/stop":
            what = req.get("what", "effects")
            if what not in ("effects", "all"):
                return self._send(400, {"error": "bad stop"})
            ok = run_action("Stopping", lambda: (log(f"> stop {what}"), log(vis("stop", what) or "nothing to stop")))
        elif self.path == "/api/look":   # on what is running, without restarting it
            try:
                look = look_word(req)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            ok = run_action("Changing VHS look", lambda: (log(f"> vhs {look}"), log(vis("vhs", look))))
        elif self.path == "/api/karaoke":   # on what is running; "on" starts the song from the beginning
            try:
                words = ["on", *setting_words(params.KARAOKE_PARAMS, None, req)] if req.get("on") else ["off"]
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            ok = run_action("Karaoke", lambda: (log("> karaoke " + " ".join(words)), log(vis("karaoke", *words))))
        elif self.path == "/api/projector":
            if req.get("on"):
                ok = run_action("Projector on", lambda: (log("> show"), log(vis("show"))))
            else:
                ok = run_action("Projector off", lambda: (log("> hide"), log(vis("hide") or "projector closed")))
        else:
            return self._send(404, {"error": "not found"})
        self._send(200 if ok else 409, {"ok": ok} if ok else {"error": "busy, try again in a moment"})


def main():
    global monitor
    read_streams()
    monitor = Monitor(TASKS)
    # "::" with IPv6 = both IPv6 and IPv4 (the .local name can resolve to either).
    ThreadingHTTPServer.address_family = socket.AF_INET6
    server = ThreadingHTTPServer(("::", PORT), Handler)
    print(f"vis dashboard on http://minima-cm5.local:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
