#!/usr/bin/env python3
"""
Video trail: the live person, cut out of the camera picture, on top of a video, leaving a trail of
frozen copies of themselves that fade out. Copies are in real colours; with COLOR=magenta each copy
gets its own random magenta/violet/pink shade.

Panasonic feed (/aw-e600) -> Hailo YOLOv8 segmentation finds people -> person + copies over the video
-> MediaMTX /aw-video-trail. The video's sound plays on the Pi (not when karaoke runs).

Run (aw_e600_feed.sh must be running; nothing else may use the Hailo):
  vis show video-trail              real colours
  vis show video-trail magenta      magenta copies
  vis show video-trail karaoke      with the karaoke lyrics (~/vision/karaoke)
or directly: ~/vision/.venv/bin/python ~/vision/fx/video_trail.py   (COLOR=magenta for the colours)
View on your PC at:
  http://192.168.1.18:8889/aw-video-trail
Split off from snapshot_trail.py (its "video" mode) on 2026-12-08.
"""

import atexit
import glob
import os
import sys
import time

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

# Which video: $VIDEO_FILE, else the newest file in ~/Videos. Its sound plays, except with karaoke
# (then the karaoke click track plays instead).
VIDEO_FILE = os.environ.get("VIDEO_FILE") or max(
    glob.glob(os.path.expanduser("~/Videos/*")), key=os.path.getmtime, default="")
VIDEO_AUDIO = not os.environ.get("KARAOKE")

# VHS look on top: off by default ("vis start video-trail ntsc" turns it on).
NTSC_PRESET = os.environ.get("NTSC", "off")
NTSC_PRESET = None if NTSC_PRESET == "off" else os.path.join(fxlib.PRESETS, os.path.basename(NTSC_PRESET))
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

    def __init__(self, frame, mask, taken):
        self.roi = fxlib.mask_roi(mask, FEATHER)
        pixels = frame[self.roi]
        if COLOR == "magenta" and TINT_AMOUNT:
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


def make_effect():
    """The per-frame effect: effect(frame, objects, geometry) -> picture to show."""
    copies = []
    state = {"last_copy": 0.0, "video": None}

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
            copies.append(Copy(frame, mask, now))
            state["last_copy"] = now

        if state["video"] is None:
            state["video"] = fxlib.VideoLoop(VIDEO_FILE, width, height, VIDEO_AUDIO)
            atexit.register(state["video"].close)
        out = state["video"].get()
        copies[:] = [c for c in copies if c.draw(out, now)]      # oldest first, newer on top

        if present:                                              # the live person on top
            roi = fxlib.mask_roi(mask, FEATHER)
            fxlib.blend(out[roi], frame[roi], fxlib.feather(mask[roi], FEATHER))
        return out

    return effect


def main():
    if not os.path.isfile(VIDEO_FILE):
        sys.exit(f"No video found ({VIDEO_FILE or 'nothing in ~/Videos'}); set VIDEO_FILE=/path/to/video")
    if COLOR not in ("none", "magenta"):
        sys.exit(f"COLOR must be none or magenta, not {COLOR}")
    print(f"Background video: {VIDEO_FILE}", flush=True)
    fxlib.run_person_effect(
        make_effect(), NTSC_PRESET, RTSP_URL,
        f"Video trail ({'magenta' if COLOR == 'magenta' else 'real colours'}, every {INTERVAL:g} s, "
        f"fading over {LIFETIME:g} s), watch at {VIEW_URL}  (Ctrl+C to stop)")


if __name__ == "__main__":
    main()
