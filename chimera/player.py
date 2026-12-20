"""The karaoke player: which song and style, and where in the song we are. The dashboard passes everything under
/karaoke to handle_get and handle_post; all screens that have the stage open ask for the same state, so they agree.

No sound is measured anywhere: the position is the clock, the tempo and the moment Start was pressed."""
import json
import mimetypes
import re
import queue
import hashlib
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

import apc
import sing
import song as songs

HOME = Path(__file__).parent
WEB = HOME / "web"
SETTINGS = HOME / "settings.json"        # per song: tempo and where bar 1 is in the test track
VIDEOS = Path.home() / "Videos"
VIDEO_KINDS = {".mp4": "video/mp4", ".mov": "video/mp4", ".webm": "video/webm"}
STYLES = [("ash", "Ash"), ("poster", "Poster"), ("mirrors", "Mirrors")]
TRACKS = ("off", "music", "vocals")

lock = threading.RLock()
sheets = threading.Lock()      # one sheet is made at a time
cache = {}        # path -> (time of change, song)
state = {"song": None, "style": "ash", "status": "stopped", "beat": 0.0, "at": 0.0, "bpm": 100.0, "nudge": 0.0,
         "count": 4, "track": "off", "trackStart": 0.0}


def library():
    found, errors = {}, []
    for path in sorted(songs.SONGS.glob("*.song")):
        stamp = path.stat().st_mtime
        if cache.get(path, (0,))[0] != stamp:
            try:
                cache[path] = (stamp, songs.load(path))
            except (ValueError, KeyError, IndexError, OSError) as e:
                errors.append(f"{path.name}: {e}")
                continue
        found[path.stem] = cache[path][1]
    return found, errors


def saved():
    try:
        return json.loads(SETTINGS.read_text())
    except (OSError, ValueError):
        return {}


def remember():
    data = saved()
    data[state["song"]] = {"bpm": state["bpm"], "trackStart": state["trackStart"]}
    SETTINGS.write_text(json.dumps(data, indent=1))


def position():
    if state["status"] != "playing":
        return state["beat"]
    return state["beat"] + (time.time() - state["at"]) * state["bpm"] / 60


def anchor(beat=None):
    """Make this moment the new starting point, so tempo and place can change without a jump."""
    state["beat"], state["at"] = position() if beat is None else beat, time.time()


def choose(name, found):
    if name not in found:
        raise ValueError("unknown song")
    mine = saved().get(name, {})
    state.update(song=name, status="stopped", beat=-float(state["count"]), nudge=0.0,
                 bpm=mine.get("bpm", found[name]["bpm"]), trackStart=mine.get("trackStart", found[name]["trackStart"]))


def now():
    found, _ = library()
    if state["song"] not in found and found:
        choose(sorted(found)[0], found)
    if state["status"] == "playing" and state["song"] in found and position() > found[state["song"]]["beats"] + 12:
        state.update(status="stopped", beat=-float(state["count"]), nudge=0.0)
    return {**state, "beat": position(), "at": time.time()}


def number(req, key, low, high):
    value = float(req[key])
    if not low <= value <= high:
        raise ValueError(f"{key} must be between {low:g} and {high:g}")
    return value


def command(req):
    found, _ = library()
    do = req.get("do")
    if do == "song":
        choose(req.get("song"), found)
    elif do == "style" and req.get("style") in dict(STYLES):
        state["style"] = req["style"]
    elif do == "start":                       # from the top, after the count-in
        state.update(status="playing", nudge=0.0)
        anchor(-float(state["count"]))
    elif do == "stop":
        state.update(status="stopped", beat=-float(state["count"]), nudge=0.0)
    elif do == "pause" and state["status"] == "playing":
        anchor()
        state["status"] = "paused"
    elif do == "resume" and state["status"] == "paused":
        state["status"] = "playing"
        state["at"] = time.time()
    elif do == "seek":
        beat = number(req, "beat", -16, 100000)
        if state["status"] == "stopped":
            state["status"] = "paused"
        anchor(beat)
    elif do == "nudge":
        state["nudge"] = max(-16.0, min(16.0, state["nudge"] + number(req, "beats", -4, 4)))
    elif do == "bpm":
        value = number(req, "bpm", 40, 240)
        anchor()
        state["bpm"] = value
        remember()
    elif do == "count":
        state["count"] = int(number(req, "count", 0, 16))
        if state["status"] == "stopped":
            state["beat"] = -float(state["count"])
    elif do == "track" and req.get("track") in TRACKS:
        state["track"] = req["track"]
    elif do == "trackStart":
        state["trackStart"] = number(req, "seconds", -20, 20)
        remember()
    else:
        raise ValueError("unknown command")


# The effect "Singer" (stream.py): it puts its settings here, its page (singer?stream) asks for them twice a second and reports how
# it goes. turn: changes with every start, pause and stop. from: "start", or "held" = go on where it was paused.
show = {"set": {}, "turn": 1, "playing": False, "paused": False, "from": "start", "report": {}}


# Live: how the voice moves, frame by frame, from the PC that makes it to the Singer page on the Pi that draws the head.
# Each frame: {"n": number, "t": the PC's ms, "f": the engine's telemetry and the syllable}. Only the last second is kept.
tele = {"n": 0, "frames": []}


def show_change(req):
    if "live" in req:                         # Live made on the PC: where its backing track is, stamped with the Pi's clock
        show["live"] = {**req["live"], "at": time.time() * 1000}
    if "report" in req:                       # from the page
        show["report"] = req["report"]
        if req["report"].get("ended") == show["turn"]:
            show.update(playing=False, paused=False)
    if "set" in req:
        other = any(show["set"].get(k) != req["set"][k] for k in ("mode", "song", "voice", "ring"))
        moded = show["set"].get("mode", "song") != req["set"].get("mode", "song")
        show["set"] = req["set"]
        if other and (show["playing"] or show["paused"]):     # another recording: from the start, or ready at the start
            show.update(turn=show["turn"] + 1, paused=False, **{"from": "start"})
            if moded:                                         # Song <-> Live: ready at the start, Play starts it
                show["playing"] = False
    if req.get("do") in ("play", "resume", "pause", "stop"):     # play = from the start; resume = from where it was paused
        if req["do"] == "pause" and not show["playing"]:
            return
        show.update(turn=show["turn"] + 1, playing=req["do"] in ("play", "resume"), paused=req["do"] == "pause",
                    **{"from": "held" if req["do"] == "resume" and show["paused"] else "start"})


# Chimera's singing is prepared in the background, one at a time: (song, voice) -> percent, "ready" or an error text.
singing, waiting = {}, queue.Queue()


def singer():
    while True:
        name, voice = key = waiting.get()
        try:
            one = library()[0][name]
            sing.prepare(one, voice, lambda percent: singing.__setitem__(key, percent))
            singing.pop(key, None)
        except Exception as e:             # shown on the page
            singing[key] = f"Could not prepare this: {e}"


threading.Thread(target=singer, daemon=True).start()


def singer_state(found):
    out = {}
    for name, one in found.items():
        for voice in sing.KINDS:
            busy = singing.get((name, voice))
            out[f"{name}/{voice}"] = busy if busy is not None else "ready" if sing.ready(one, voice) else "none"
    return out


def reply(h, code, body, kind="application/json", extra=None):
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    h.send_response(code)
    h.send_header("Content-Type", kind)
    h.send_header("Content-Length", str(len(data)))
    for key, value in {"Cache-Control": "no-cache", **(extra or {})}.items():
        h.send_header(key, value)
    h.end_headers()
    h.wfile.write(data)


def send_track(h, path, kind="audio/mpeg"):
    """A recording or video, in parts when the browser asks for a part (needed to jump inside it)."""
    size = path.stat().st_size
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", h.headers.get("Range", ""))
    first, last, code = 0, size - 1, 200
    if m and (m[1] or m[2]):
        first = int(m[1]) if m[1] else max(0, size - int(m[2]))
        last = min(int(m[2]), size - 1) if m[1] and m[2] else size - 1
        code = 206
        if first > last:
            return reply(h, 416, b"", extra={"Content-Range": f"bytes */{size}"})
    h.send_response(code)
    for key, value in {"Content-Type": kind, "Content-Length": str(last - first + 1), "Accept-Ranges": "bytes", "Cache-Control": "no-cache",
                       **({"Content-Range": f"bytes {first}-{last}/{size}"} if code == 206 else {})}.items():
        h.send_header(key, value)
    h.end_headers()
    with path.open("rb") as f:
        f.seek(first)
        left = last - first + 1
        try:
            while left > 0 and (piece := f.read(min(left, 1 << 18))):       # bit by bit: a video doesn't fit in memory
                h.wfile.write(piece)
                left -= len(piece)
        except (BrokenPipeError, ConnectionResetError):                     # the browser has enough, or jumped elsewhere
            h.close_connection = True


def sheet(song, kind):
    """The text of the song's PDF as a picture (kind .png) or where its lines and words are (.json); made once by video/sheet.py. None without a PDF."""
    if not song["sheet"]:
        return None
    made_from = [Path(song["sheet"]), songs.SONGS / f"{song['id']}.song", HOME / "video/sheet.py"]
    out = Path.home() / ".cache/karaoke" / ("sheet-" + hashlib.sha1("".join(f"{f}{f.stat().st_mtime_ns}" for f in made_from).encode()).hexdigest()[:12])
    with sheets:
        if not out.with_suffix(".json").exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            run = subprocess.run([sys.executable, made_from[2], song["id"], f"{out}.png", f"{out}.json"], capture_output=True, text=True)
            if run.returncode:
                raise RuntimeError(run.stderr.strip().splitlines()[-1])
    return out.with_suffix(kind).read_bytes()


def videos():
    """The videos in ~/Videos, newest first (the Chimera tab's backgrounds, /karaoke/video/<name>)."""
    found = [f for f in VIDEOS.iterdir() if f.suffix.lower() in VIDEO_KINDS and not f.name.startswith(".")]
    return sorted(found, key=lambda f: -f.stat().st_mtime)


def handle_get(h):
    path = unquote(urlsplit(h.path).path).removeprefix("/karaoke").strip("/")
    if path == "api/state":
        with lock:
            return reply(h, 200, now())
    if path == "api/songs":
        with lock:
            found, errors = library()
        keep = ("id", "title", "artist", "bpm", "beats", "sections")
        return reply(h, 200, {"songs": [{**{k: s[k] for k in keep}, "tracks": sorted(t for t, f in s["tracks"].items() if Path(f).is_file())}
                                        for s in found.values()], "styles": STYLES, "errors": errors})
    if path == "api/midi":                   # the keyboard plugged into the Pi, for the Live view on another computer
        return apc.stream(h)
    if path == "api/tele":                   # Live: the frames after ?since=n
        since = int(dict(p.split("=", 1) for p in urlsplit(h.path).query.split("&") if "=" in p).get("since", 0) or 0)
        with lock:
            return reply(h, 200, {"n": tele["n"], "frames": [f for f in tele["frames"] if f["n"] > since]})
    if path == "api/clock":
        return reply(h, 200, {"time": time.time() * 1000})
    if path == "api/show":
        with lock:
            return reply(h, 200, show)
    if path == "api/singer":
        with lock:
            found, _ = library()
        mine = saved()
        return reply(h, 200, {"state": singer_state(found), "voices": {v: label for v, (label, _) in sing.VOICES.items()},
                              "shift": {f"{n}/{v}": sing.octave(s, v) for n, s in found.items() for v in sing.VOICES},
                              "trackStart": {n: mine.get(n, {}).get("trackStart", s["trackStart"]) for n, s in found.items()}})
    if path == "api/videos":                 # the Chimera tab's background videos (its list to pick from)
        return reply(h, 200, {"videos": [{"name": f.name, "size": f.stat().st_size, "time": f.stat().st_mtime} for f in videos()]})
    part = path.split("/")
    if part[0] == "video" and len(part) == 2:
        file = next((f for f in videos() if f.name == part[1]), None)
        return send_track(h, file, VIDEO_KINDS[file.suffix.lower()]) if file else reply(h, 404, {"error": "not found"})
    if part[0] in ("sung", "moves") and len(part) == 3 and part[2] in sing.KINDS:
        with lock:
            found, _ = library()
        file = (sing.target if part[0] == "sung" else sing.moves)(found[part[1]], part[2]) if part[1] in found else None
        return send_track(h, file) if file and file.exists() else reply(h, 404, {"error": "not prepared yet"})
    if part[0] == "sheet" and len(part) == 3 and part[2] in ("text.png", "places.json"):
        with lock:
            found, _ = library()
        try:
            data = sheet(found[part[1]], Path(part[2]).suffix) if part[1] in found else None
        except (RuntimeError, OSError) as e:
            return reply(h, 500, {"error": str(e)})
        return reply(h, 200, data, "image/png" if part[2] == "text.png" else "application/json") if data else reply(h, 404, {"error": "this song has no sheet"})
    if part[0] in ("song", "track") and len(part) >= 2:
        with lock:
            found, _ = library()
        one = found.get(part[1])
        if part[0] == "song" and one:
            return reply(h, 200, {**{k: v for k, v in one.items() if k not in ("tracks", "sheet")}, "index": sorted(found).index(one["id"])})
        if one and len(part) == 3 and Path(one["tracks"].get(part[2], "/nothing")).is_file():
            return send_track(h, Path(one["tracks"][part[2]]))
        return reply(h, 404, {"error": "not found"})
    file = (WEB / {"": "index.html", "stage": "stage.html", "singer": "singer.html", "voice": "voice/index.html", "lab": "lab/index.html"}.get(path, path)).resolve()
    if not file.is_relative_to(WEB) or not file.is_file():
        return reply(h, 404, {"error": "not found"})
    kind = {".js": "text/javascript", ".ttf": "font/ttf", ".otf": "font/otf", ".wasm": "application/wasm"}.get(file.suffix) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
    reply(h, 200, file.read_bytes(), kind + ("; charset=utf-8" if kind.startswith("text/") else ""))


def handle_post(h, req):
    if urlsplit(h.path).path == "/karaoke/api/singer":
        key = (req.get("song"), req.get("voice"))
        found, _ = library()
        if key[0] not in found or key[1] not in sing.KINDS:
            return reply(h, 400, {"error": "unknown song or voice"})
        if not isinstance(singing.get(key), int) and not sing.ready(found[key[0]], key[1]):
            singing[key] = 0
            waiting.put(key)
        return reply(h, 200, {"state": singer_state(found)})
    if urlsplit(h.path).path == "/karaoke/api/tele":
        with lock:
            for f in req.get("frames", [])[-60:]:
                tele["n"] += 1
                tele["frames"].append({"n": tele["n"], "t": f.get("t"), "f": f.get("f")})
            del tele["frames"][:-40]
        return reply(h, 200, {"n": tele["n"]})
    if urlsplit(h.path).path == "/karaoke/api/show":
        try:
            with lock:
                show_change(req)
                return reply(h, 200, show)
        except (KeyError, TypeError, AttributeError) as e:
            return reply(h, 400, {"error": str(e)})
    if urlsplit(h.path).path != "/karaoke/api/do":
        return reply(h, 404, {"error": "not found"})
    try:
        with lock:
            now()
            command(req)
            answer = now()
        reply(h, 200, answer)
    except (ValueError, KeyError, TypeError) as e:
        reply(h, 400, {"error": str(e)})
