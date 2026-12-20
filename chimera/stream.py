#!/usr/bin/env python3
"""
The Singer layer of vis: Chimera sings a song, with the lyrics in the middle and its 3D head in the corner, on top of the visuals that
run below it (the camera or an effect), or over a looped video.

  the visuals (an effect, or the camera) -> [karaoke] -> Singer -> /aw-singer -> [VHS look] -> projector

The Singer page (web/singer.html?stream) runs in a browser on a hidden screen of the Pi (labwc without a monitor, drawn by the
graphics chip). It plays the stream below it (SINGER_BELOW, e.g. aw-person) behind the lyrics, and sends its own picture to MediaMTX
/aw-singer. The sound comes out of the Pi at once, so the page holds it back by DELAY, the time the picture needs.

Run:  vis singer on                    vis singer on song=agony voice=female ring=on        vis singer off
      It starts loaded and waiting at the start of the song:  vis singer play | pause | restart
View on your PC at:  http://192.168.1.18:8889/aw-singer

Settings as name=value: as arguments, one per line in SINGER_SET, or while it runs in ~/vision/run/live.singer (vis singer name=value).
vis also writes below=<stream> there when the visuals below change. SINGER_MUTE=1: without sound.
The page asks the dashboard for all this (/karaoke/api/show in player.py).
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

HOME = Path(__file__).parent
RUN = Path.home() / "vision/run"
API = "http://localhost:8080/karaoke/api/show"

DEFAULTS = SimpleNamespace(
    SONG="agony",        # the name of a file in songs/
    VOICE="male",        # "male", "female" or "child"
    RING="off",          # "on" = the singer's ring, a piercing, operatic tone
    VIEW="head",         # "head", "roam" (the head wandering round) or "body" in 3D, or "flat": the head from the side
    MODE="song",         # "song": Chimera sings the song by itself; "live": played on the APC as in the Voice lab (web/lab-layer)
    OUTPUT="pi",         # where the sound is: "pi", or "pc" = the dashboard in a browser plays it (web/singer-sound.js)
    SINGER=100,          # how loud Chimera is, in %
    MUSIC="on",          # the backing track of the song
    MUSIC_LEVEL=50,      # how loud that is, in %
    DELAY=540,           # how long the sound waits for the picture, in milliseconds
    # How the 3D head looks and moves (web/chimera-3d.js; the same defaults are in FX there). Moving: only the roaming head.
    SIZE=100,            # how big, in % (100 = the picture's height)
    WANDER=100,          # how far it wanders round the picture, in %
    SPEED=100,           # how fast it wanders, in %
    TURN=30,             # how far it turns to each side, in degrees
    TILT=8,              # how far it tilts sideways, in degrees
    NOD=30,              # how far the view drifts above and below it, in %
    PULSE=40,            # how much it jumps nearer on each syllable and beat, in %
    SING_ZOOM=40,        # how much nearer it comes while singing, in %
    JUMPS=0,             # quick moves to another place now and then: how often, in %
    SHAKE=0,             # shaking on loud, high notes, in %
    INNER=100,           # how bright the throat, tongue and brain are, in %
    BONE=100,            # the skull and jaw
    OUTLINE=100,         # the outline of the face from the side
    SHELL=100,           # the round lines of the head
    FEATURES=100,        # eyes, nose, ears and lips
    PARTICLES="on",      # the air through the throat as particles
    PRESSURE="on",       # the airway coloured by its pressure
    GRID="off",          # the airway's grid brighter
    CALIPERS="off",      # the narrowest point measured
    LIP_SKIN="on",       # the skin round the lips
    MOUTH_WORDS="on",    # the sung word next to the mouth
    READOUTS="off",      # the vocal tract numbers: formants, note, tongue, jaw, lips, soft palate
    BIG_WORD="off",      # the sung word, big, beside the head
    COLOURS="chimera",   # "chimera": its own colours, or "red": every line in shades of red (web/singer.html, #reds)
)
LOOK = ["SIZE", "WANDER", "SPEED", "TURN", "TILT", "NOD", "PULSE", "SING_ZOOM", "JUMPS", "SHAKE", "INNER", "BONE", "OUTLINE", "SHELL",
        "FEATURES", "PARTICLES", "PRESSURE", "GRID", "CALIPERS", "LIP_SKIN", "MOUTH_WORDS", "READOUTS", "BIG_WORD", "COLOURS"]
ON_OFF = [k for k in LOOK if getattr(DEFAULTS, k) in ("on", "off")]
VHS_DELAY = 450          # and this much longer when the VHS look is on
WIDTH, HEIGHT = 1280, 800    # the projector's own size
FPS = 30                 # the hidden screen's speed, the same as the 30 a second that are sent (60 cost much more, measured 2026-12-14)
BAR = 56                 # height of the browser's bar "this tab is being shared", which isn't in the picture


def choices():
    """The allowed values and what they are called."""
    import sing
    import song
    titles = {}
    for path in sorted(song.SONGS.glob("*.song")):
        titles[path.stem] = next((line[6:].strip() for line in path.read_text().splitlines() if line.startswith("title:")), path.stem)
    return {"MODE": {"song": "Song", "live": "Live"}, "SONG": titles, "VOICE": {v: label for v, (label, _) in sing.VOICES.items()}, "RING": {"off": "Off", "on": "On"},
            "VIEW": {"head": "3D head", "roam": "Roaming head", "body": "3D body", "flat": "Side view"}, "OUTPUT": {"pi": "Pi", "pc": "This computer"}, "MUSIC": {"on": "On", "off": "Off"},
            "COLOURS": {"chimera": "Chimera's own", "red": "Reds"}, **{k: {"on": "On", "off": "Off"} for k in ON_OFF}}


def parse_settings(words, base):
    changed, allowed = SimpleNamespace(**vars(base)), choices()
    for word in words:
        name, _, value = word.partition("=")
        name = name.upper()
        if name not in vars(base) or not value:
            raise ValueError(f"Unknown setting '{word}'. Use name=value with one of: " + " ".join(n.lower() for n in vars(base)))
        if name in allowed:
            if value not in allowed[name] and value != getattr(DEFAULTS, name):
                raise ValueError(f"'{word}': use one of: " + ", ".join(allowed[name]))
            setattr(changed, name, value)
        else:
            try:
                setattr(changed, name, int(float(value)))
            except ValueError:
                raise ValueError(f"'{word}': {value} is not a number") from None
    return changed


def post(body):
    request = urllib.request.Request(API, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(request, timeout=5))


def tell(s, mute, vhs, below, do=None):
    """Give the page its settings (through the dashboard). below: the stream of the visuals under the singer."""
    silent = mute or s.OUTPUT == "pc"
    live = s.MODE == "live"           # played on the APC: the page makes the voice and sends it where OUTPUT says (no held-back sound)
    return post({"set": {"mode": s.MODE, "output": s.OUTPUT, "mute": mute, "song": s.SONG, "voice": s.VOICE, "ring": "+ring" if s.RING == "on" else "", "look": s.VIEW, "back": "",
                         "below": below,                 # always on what plays below it: an effect, the camera or the Source video
                         "v-voice": 0 if silent else s.SINGER / 100, "with": s.MUSIC == "on", "v-music": 0 if silent else s.MUSIC_LEVEL / 100,
                         "pc": s.OUTPUT == "pc" and not mute and not live, "pc-voice": s.SINGER / 100, "pc-music": s.MUSIC_LEVEL / 100,
                         "delay": s.DELAY + (VHS_DELAY if vhs else 0), "small": vhs,
                         "fx": {k.lower(): getattr(s, k) for k in LOOK}}, **({"do": do} if do else {})})


def vhs_on():
    """Is the VHS look on this picture? It is on the same visuals as the singer."""
    try:
        os.kill(int((RUN / "vhs.pid").read_text()), 0)
        return (RUN / "vhs.src").read_text() == (RUN / "singer.src").read_text()
    except (OSError, ValueError):
        return False


def main():
    words = sys.argv[1:] + [w for w in os.environ.get("SINGER_SET", "").splitlines() if w]
    mute = bool(os.environ.get("SINGER_MUTE"))
    try:
        s = parse_settings(words, DEFAULTS)
    except ValueError as e:
        sys.exit(str(e))
    live = RUN / "live.singer"
    stamp = lambda: live.stat().st_mtime_ns if live.exists() else None
    seen, vhs, below = stamp(), vhs_on(), os.environ.get("SINGER_BELOW", "aw-e600")
    tell(s, mute, vhs, below, "stop")              # loaded, with the text at the start: Play starts it

    with tempfile.TemporaryDirectory() as empty:              # no settings of the Pi's own desktop
        env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY")}
        env.update(WLR_BACKENDS="headless", WLR_LIBINPUT_NO_DEVICES="1", XDG_RUNTIME_DIR=f"/run/user/{os.getuid()}")
        browser = (f"sh -c 'wlr-randr --output HEADLESS-1 --custom-mode {WIDTH}x{HEIGHT + BAR}@{FPS}; exec chromium --kiosk --ozone-platform=wayland "
                   f"--user-data-dir={Path.home()}/.cache/karaoke/stream-browser --password-store=basic --no-first-run --noerrdialogs "
                   "--disable-session-crashed-bubble --autoplay-policy=no-user-gesture-required --auto-accept-this-tab-capture "
                   "--disable-features=GetDisplayMediaRequiresUserActivation,WebRtcHideLocalIpsWithMdns "
                   "http://localhost:8080/karaoke/singer?stream'")
        screen = subprocess.Popen(["labwc", "-C", empty, "-S", browser], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit())
        print("Singer: watch at http://192.168.1.18:8889/aw-singer", flush=True)
        try:
            while screen.poll() is None:
                time.sleep(0.2)
                if stamp() != seen and (seen := stamp()):
                    words = live.read_text().splitlines()
                    try:
                        loud = mute and "mute=off" in words            # from silent to with sound
                        mute = mute and not loud
                        below = next((w[6:] for w in words if w.startswith("below=")), below)
                        do = next((w[3:] for w in words if w.startswith("do=")), "play" if loud else None)    # vis singer play|pause|restart
                        s = parse_settings([w for w in words if not w.startswith(("mute=", "below=", "do="))], s)
                        tell(s, mute, vhs, below, do)
                        print("Changed:", " ".join(words), flush=True)
                    except (ValueError, OSError) as e:
                        print(f"Ignored: {e}", flush=True)
                if vhs_on() != vhs:
                    vhs = not vhs
                    tell(s, mute, vhs, below)
            sys.exit("The browser stopped")
        finally:
            screen.terminate()
            try:
                post({"do": "stop"})
            except OSError:
                pass


if __name__ == "__main__":
    main()
