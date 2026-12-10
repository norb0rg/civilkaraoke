#!/usr/bin/env python3
"""
Video trail: the live person, cut out of the camera picture, on top of a video, leaving a trail of
frozen copies of themselves that fade out. Copies are in real colours; with COLOR=magenta each copy
gets its own random magenta/violet/pink shade.

Panasonic feed (/aw-e600) -> Hailo YOLOv8 segmentation finds people -> person + copies over the video
-> MediaMTX /aw-video-trail. The video's sound plays on the Pi (VIDEO_SOUND=off mutes it).

Run (aw_e600_feed.sh must be running; nothing else may use the Hailo):
  vis show video-trail              real colours
  vis show video-trail magenta      magenta copies
or directly: ~/vision/.venv/bin/python ~/vision/fx/video_trail.py   (COLOR=magenta for the colours)
View on your PC at:
  http://192.168.1.18:8889/aw-video-trail
Split off from snapshot_trail.py (its "video" mode) on 2026-12-08.
"""

import atexit
import glob
import copy
import os
import sys
import time
from types import SimpleNamespace

import cv2
import numpy as np

import fxlib

# ---- Settings ---------------------------------------------------------------
INTERVAL = 0.3       # seconds between copies
LIFETIME = 6.0       # seconds a copy stays, fading out; ~20 visible at 0.3 s / 6 s
SNAP_OPACITY = 0.75  # how solid a copy is (0..1); lower = more see-through
HOLD = 0.5           # part of LIFETIME a copy stays at full SNAP_OPACITY before it starts fading (0..1)
MIN_AREA = 1500      # pixels; smaller person outlines are ignored (false detections)
GROW = 0             # pixels to grow the person outline outwards; 0 = tight to the body
FEATHER = 3          # softness of the cut-out edge (odd number); 1 = hard edge
PERSON_SCALE = 1.0   # the camera picture (so the person) is shrunk by this, centred on the video; 1 = original size

# Colour of the copies: "none" = real colours, "magenta" = each copy a random shade from TINT_HUES.
# vis: "vis start video-trail magenta" sets COLOR=magenta.
COLOR = os.environ.get("COLOR", "none")
TINT_AMOUNT = 0.6    # how strongly the copies are coloured (0..1; 1 = flat colour)
TINT_HUES = (135, 170)         # OpenCV hue: 135 = violet, 150 = magenta, 170 = pink
TINT_SATURATION = (170, 255)   # random in between; lower = paler shades

# Which video: $VIDEO_FILE, else the newest file in ~/Videos. Its sound plays unless VIDEO_SOUND=off
# (vis sets that when it starts this together with karaoke, which has its own click track).
VIDEO_FILE = os.environ.get("VIDEO_FILE") or max(
    glob.glob(os.path.expanduser("~/Videos/*")), key=os.path.getmtime, default="")
VIDEO_AUDIO = os.environ.get("VIDEO_SOUND") != "off"

RTSP_URL = "rtsp://127.0.0.1:8554/aw-video-trail"
VIEW_URL = "http://192.168.1.18:8889/aw-video-trail"

_rng = np.random.default_rng()


def magenta_shade():
    """A random BGR colour from TINT_HUES / TINT_SATURATION, at full brightness."""
    hsv = np.array([[[_rng.integers(TINT_HUES[0], TINT_HUES[1] + 1),
                      _rng.integers(TINT_SATURATION[0], TINT_SATURATION[1] + 1), 255]]], dtype=np.uint8)
    return tuple(int(c) for c in cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)[0, 0])


class Copy:
    """A frozen cut-out of the person. Only the area around them is kept, prepared once."""

    def __init__(self, frame, mask, taken, color):
        self.roi = fxlib.mask_roi(mask, FEATHER)
        pixels = frame[self.roi]
        if color == "magenta" and TINT_AMOUNT:
            tint = np.empty_like(pixels)
            tint[:] = magenta_shade()
            pixels = cv2.addWeighted(pixels, 1 - TINT_AMOUNT, tint, TINT_AMOUNT, 0)
        self.pixels = pixels.copy()
        self.alpha = fxlib.feather(mask[self.roi], FEATHER)
        self.taken = taken

    def draw(self, out, now):
        """Blend onto out in place, fading with age. False once it has faded away."""
        age = (now - self.taken) / LIFETIME
        if age >= 1:
            return False
        life = 1.0 if age < HOLD else 1 - (age - HOLD) / (1 - HOLD)   # hold, then fade to 0
        fxlib.blend(out[self.roi], self.pixels, self.alpha * (SNAP_OPACITY * life))
        return True


def parse_settings(words, base):
    """color=none|magenta and video=<file in ~/Videos, or a path> -> a changed copy of base, or ValueError."""
    changed = copy.copy(base)
    for word in words:
        name, _, value = word.partition("=")
        if name == "color" and value in ("none", "magenta"):
            changed.color = value
        elif name == "video":
            changed.video = os.path.join(os.path.expanduser("~/Videos"), value)     # a full path stays as it is
            if not os.path.isfile(changed.video):
                raise ValueError(f"no video {changed.video}")
        else:
            raise ValueError(f"'{word}': use color=none, color=magenta or video=<file>")
    return changed


main_video = None      # the video the effect itself plays; the preview shares it unless it wants another one


def make_effect(s, preview=False):
    """The per-frame effect: effect(frame, objects, geometry) -> picture to show. s: the settings (color, video),
    which may change between frames. preview: a second picture next to the effect, so without sound."""
    copies = []
    state = {"last_copy": 0.0, "video": None}

    def video(width, height):
        global main_video
        if preview and main_video is not None and main_video.path == s.video:
            close()
            return main_video
        if state["video"] is None or state["video"].path != s.video:
            close()
            state["video"] = fxlib.VideoLoop(s.video, width, height, VIDEO_AUDIO and not preview)
            if not preview:
                main_video = state["video"]
        return state["video"]

    def close():
        if state["video"] is not None:
            state["video"].close()
            state["video"] = None

    def effect(frame, objects, geometry):
        height, width = frame.shape[:2]
        now = time.monotonic()
        mask = fxlib.person_mask(objects, *geometry, width, height, GROW)
        if PERSON_SCALE != 1:
            # Shrink camera picture and outline around the centre: the person appears smaller, in the
            # middle of the video.
            k = PERSON_SCALE
            m = np.float32([[k, 0, (1 - k) * width / 2], [0, k, (1 - k) * height / 2]])
            frame = cv2.warpAffine(frame, m, (width, height), flags=cv2.INTER_AREA)
            mask = cv2.warpAffine(mask, m, (width, height), flags=cv2.INTER_NEAREST)
        present = cv2.countNonZero(mask) >= MIN_AREA

        if present and now - state["last_copy"] >= INTERVAL:
            copies.append(Copy(frame, mask, now, s.color))
            state["last_copy"] = now

        out = video(width, height).get()
        copies[:] = [c for c in copies if c.draw(out, now)]      # oldest first, newer on top

        if present:                                              # the live person on top
            roi = fxlib.mask_roi(mask, FEATHER)
            fxlib.blend(out[roi], frame[roi], fxlib.feather(mask[roi], FEATHER))
        return out

    effect.close = close
    atexit.register(close)
    return effect


def main():
    if not os.path.isfile(VIDEO_FILE):
        sys.exit(f"No video found ({VIDEO_FILE or 'nothing in ~/Videos'}); set VIDEO_FILE=/path/to/video")
    if COLOR not in ("none", "magenta"):
        sys.exit(f"COLOR must be none or magenta, not {COLOR}")
    print(f"Background video: {VIDEO_FILE}", flush=True)
    s = SimpleNamespace(color=COLOR, video=VIDEO_FILE)
    live = fxlib.Live("video-trail", s, parse_settings, lambda settings: make_effect(settings, preview=True))
    fxlib.run_person_effect(
        make_effect(s), RTSP_URL,
        f"Video trail ({'magenta' if COLOR == 'magenta' else 'real colours'}, every {INTERVAL:g} s, "
        f"fading over {LIFETIME:g} s), watch at {VIEW_URL}  (Ctrl+C to stop)", live)


if __name__ == "__main__":
    main()
