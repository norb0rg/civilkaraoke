#!/usr/bin/env python3
"""
Video trail: the live person, cut out of the camera picture, on top of a video, with the same trail as the effect Trail:
copies, lines, liquid or echo, and all its settings (snapshot_trail.py).

Panasonic feed (/aw-e600) -> Hailo YOLOv8 segmentation finds people -> the person over the video -> the trail
-> MediaMTX /aw-person. The video's sound plays on the Pi, or with output=pc in the
dashboard page that is open on another computer: run/video.sound tells it which video, and when it started.

Run (aw_e600_feed.sh must be running; nothing else may use the Hailo):
  vis show video-trail                    vis show video-trail "video=My Way.mp4" style=liquid sound=off
View on your PC at:
  http://192.168.1.18:8889/aw-person

A video is played from a copy in the size of the camera picture (fxlib.small_copy). The first time there is none yet: then the
original plays, which is heavy, and the copy is used from the next time it starts.
"""

import atexit
import glob
import json
import os
import sys
from types import SimpleNamespace

import cv2

import fxlib
import snapshot_trail

# ---- Settings (all can be changed as name=value, also while it runs: vis set style=lines) ----------------------
DEFAULTS = SimpleNamespace(
    VIDEO="newest",      # file in ~/Videos, or "newest": the one added last
    SOUND="on",          # "on" or "off"; vis turns it off in a preview and under the karaoke's click track
    OUTPUT="pi",         # where the sound is: "pi", or "pc" = the dashboard in a browser plays it
    DELAY=400,           # ms the sound waits, because the picture needs time to get to the projector
    TURN=0,              # another number = play the video from the start
    # The trail; what they do is in snapshot_trail.py.
    STYLE="copies",
    COLOR="real",
    LINE_COLOR="white",
    ECHO_COLOR="real",
    EVERY=0.3,
    LINE_EVERY=0.8,
    LIFE=6.0,
    LENGTH=1.0,
    OPACITY=75,
    FADE=50,
    TINT=60,
    FLOW=50,
)
CHOICES = {**snapshot_trail.CHOICES, "SOUND": ("on", "off"), "OUTPUT": ("pi", "pc")}
FEATHER = 3              # softness of the person's edge on the video (odd number); 1 = hard edge
VIDEOS = os.path.expanduser("~/Videos")


def video_path(name):
    if name != "newest":
        return os.path.join(VIDEOS, name)
    return max((f for f in glob.glob(VIDEOS + "/*") if os.path.isfile(f)), key=os.path.getmtime, default="")


def parse_settings(words, base):
    changed = fxlib.parse_named(words, base, CHOICES)
    if not os.path.isfile(video_path(changed.VIDEO)):
        raise ValueError(f"no video '{changed.VIDEO}' in ~/Videos")
    return changed


main_video = None      # the video the effect itself plays; the preview shares it unless it wants another one


SOUND_FILE = os.path.join(fxlib.RUN, "video.sound")
told = None            # what the dashboard was told last


def tell(sound):
    """Tell the dashboard what sound to play: a dict, or None for nothing. Called for every frame."""
    global told
    if sound == told:
        return
    told = sound
    if sound is None:
        if os.path.exists(SOUND_FILE):
            os.remove(SOUND_FILE)
        return
    with open(SOUND_FILE + ".new", "w") as f:
        json.dump({**sound, "pid": os.getpid()}, f)
    os.replace(SOUND_FILE + ".new", SOUND_FILE)


def make_effect(s, preview=False):
    """The per-frame effect: effect(frame, objects, geometry) -> picture to show. s: the settings, which may change
    between frames. preview: a second picture next to the effect, so without sound."""
    state = SimpleNamespace(video=None, wanted=None, path=None)
    trail = snapshot_trail.make_effect(s)

    def video(width, height):
        global main_video
        if state.wanted != (s.VIDEO, s.TURN):
            state.wanted, state.path = (s.VIDEO, s.TURN), video_path(s.VIDEO)
            close()
        if preview and main_video is not None and main_video.path == state.path:
            close()
            return main_video
        sound, delay = s.SOUND == "on" and s.OUTPUT == "pi" and not preview, s.DELAY / 1000
        if state.video is None:
            state.video = fxlib.VideoLoop(state.path, width, height, sound, delay)
            if not preview:
                main_video = state.video
        state.video.set_sound(sound, delay)
        if not preview:
            first = state.video.shown
            tell({"video": os.path.basename(state.path), "start": first * 1000, "delay": s.DELAY}
                 if first and s.SOUND == "on" and s.OUTPUT == "pc" else None)
        return state.video

    def close():
        global main_video
        if state.video is not None:
            if main_video is state.video:
                main_video = None
                tell(None)
            state.video.close()
            state.video = None

    def effect(frame, objects, geometry):
        height, width = frame.shape[:2]
        out = video(width, height).get()
        mask = fxlib.person_mask(objects, *geometry, width, height, 0)
        if cv2.countNonZero(mask) >= snapshot_trail.MIN_AREA:
            roi = fxlib.mask_roi(mask, FEATHER)
            fxlib.blend(out[roi], frame[roi], fxlib.feather(mask[roi], FEATHER))
        return trail(out, objects, geometry)           # for the trail, the video is the room

    effect.close = close
    atexit.register(close)
    return effect


def main():
    words = sys.argv[1:] + os.environ.get("VIDEO_SET", "").splitlines()
    try:
        s = parse_settings(words, DEFAULTS)
    except ValueError as e:
        sys.exit(str(e))
    print("Settings:", " ".join(words) or "defaults", flush=True)
    fxlib.run_person_effect("video-trail", s)


if __name__ == "__main__":
    main()
