#!/usr/bin/env python3
"""
Snapshot trail: the person is highlighted, and every INTERVAL seconds a frozen cut-out of
them is left behind, fading out over LIFETIME seconds. Moving around leaves a trail of copies.
The ntsc-rs VHS look can go on top (NTSC_PRESET, off by default).

Panasonic feed (/aw-e600) -> Hailo YOLOv8 segmentation finds people -> snapshots + live
highlight -> ntsc-rs -> MediaMTX /aw-trail

Run (aw_e600_feed.sh must be running; nothing else may use the Hailo):
  ~/vision/.venv/bin/python ~/vision/fx/snapshot_trail.py
View on your PC at:
  http://192.168.1.18:8889/aw-trail
Stop with Ctrl+C.
"""

import os
import time

import cv2
import numpy as np

import fxlib

# ---- Settings ---------------------------------------------------------------
INTERVAL = 0.3       # seconds between snapshots (was 0.5)
LIFETIME = 6.0       # seconds a snapshot stays, fading out; ~20 visible at 0.3 s / 6 s
SNAP_OPACITY = 0.75  # how solid a snapshot is (0..1); lower = more see-through
HOLD = 0.5           # part of LIFETIME a snapshot stays at full SNAP_OPACITY before it starts fading (0..1)
SNAP_TINT = 0.0      # how much of the highlight colour washes over a snapshot (0 = real colours)
TINT_EVERY = 1       # every this-many-th snapshot is coloured (1 = all of them); 0 = none
TINT_AMOUNT = 0.6    # how strongly those snapshots are coloured (0..1; 1 = flat colour)
# Each coloured snapshot gets its own random shade from this hue range (OpenCV hue, 0..180):
# 0 = red, 30 = yellow, 60 = green, 90 = cyan, 120 = blue, 150 = magenta, 180 = red again.
# (0, 180) = all colours; (135, 170) = only violet..pink. Same low and high = always one colour.
TINT_HUES = (135, 170)
TINT_SATURATION = (170, 255)   # random in between; lower = paler, pastel shades

# LIGHT = True: each copy is the person tinted with one of LIGHT_COLORS (in turn) at TINT_AMOUNT, and
# overlapping copies mix their colours: per colour channel the brighter one wins, so red + blue =
# magenta, red + green = yellow, green + blue = cyan, with the person still visible in it.
# (TINT_HUES / TINT_SATURATION above are then not used.)
LIGHT = True
LIGHT_COLORS = [(0, 0, 255), (0, 255, 0), (255, 0, 0)]   # BGR: red, green, blue, used in turn
NO_WHITE = True      # where all three colours overlap, drop the faintest (oldest), so it never turns white
SNAP_OUTLINE = False # True = snapshots keep a HIGHLIGHT-coloured outline; False = only the live person has one
MIN_AREA = 1500      # pixels; smaller person outlines are ignored (false detections)

SHOW_OUTLINE = False        # True = the live person gets a HIGHLIGHT-coloured outline + glow
HIGHLIGHT = (255, 60, 255)  # outline colour, BGR (this is magenta-pink)
OUTLINE = 1                 # outline thickness in pixels
GLOW = 15                   # glow blur around the live person's outline (odd number); 1 = no glow
GLOW_STRENGTH = 0.5         # brightness of the glow

GROW = 0             # pixels to grow the outline outwards (was 4: tighter to the body now)
FEATHER = 3          # softness of the cut-out edge (odd number); 1 = hard edge (was 7)

# VHS look on top: off by default. Turn on when starting: NTSC=default.json or NTSC=heavy.json
# (a file in presets/); "vis start <task> ntsc" / "vis start <task> heavy" do that.
NTSC_PRESET = os.environ.get("NTSC", "off")
NTSC_PRESET = None if NTSC_PRESET == "off" else os.path.join(fxlib.PRESETS, os.path.basename(NTSC_PRESET))
RTSP_URL = "rtsp://127.0.0.1:8554/aw-trail"
VIEW_URL = "http://192.168.1.18:8889/aw-trail"
# The video version (person + trail over a video) is in video_trail.py since 2026-12-08.


def outline(mask):
    """0/1 mask -> 0/1 mask of just its outline, OUTLINE pixels thick."""
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    line = np.zeros_like(mask)
    cv2.drawContours(line, contours, -1, 1, OUTLINE)
    return line


_rng = np.random.default_rng()


def magenta_shade():
    """A random BGR colour from TINT_HUES / TINT_SATURATION, at full brightness."""
    hsv = np.array([[[_rng.integers(TINT_HUES[0], TINT_HUES[1] + 1),
                      _rng.integers(TINT_SATURATION[0], TINT_SATURATION[1] + 1), 255]]], dtype=np.uint8)
    return tuple(int(c) for c in cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)[0, 0])


class Snapshot:
    """A frozen cut-out. Only the area around the person is kept, and everything that doesn't
    change (tinted pixels, soft edge, outline) is prepared once, so drawing it is cheap."""

    def __init__(self, frame, mask, taken, tinted=False, light=None):
        self.roi = fxlib.mask_roi(mask, FEATHER + OUTLINE)
        m = mask[self.roi]
        pixels = frame[self.roi]
        color = np.empty_like(pixels)
        color[:] = HIGHLIGHT
        if SNAP_TINT:
            pixels = cv2.addWeighted(pixels, 1 - SNAP_TINT, color, SNAP_TINT, 0)
        if tinted and TINT_AMOUNT:
            tint = np.empty_like(pixels)
            tint[:] = magenta_shade()
            pixels = cv2.addWeighted(pixels, 1 - TINT_AMOUNT, tint, TINT_AMOUNT, 0)
        self.pixels = pixels
        self.color = color
        self.light = None
        if light is not None:
            tint = np.empty_like(frame[self.roi])
            tint[:] = light
            self.light = cv2.addWeighted(frame[self.roi], 1 - TINT_AMOUNT, tint, TINT_AMOUNT, 0)
            self.channel = int(np.argmax(light))       # which colour channel this copy lights up (BGR)
        self.alpha = fxlib.feather(m, FEATHER)
        self.line = outline(m).astype(np.float32)
        self.taken = taken

    def draw(self, out, now, layer=None, cover=None):
        """Blend onto out (uint8 image) in place, fading with age. False once it has faded away."""
        age = (now - self.taken) / LIFETIME
        if age >= 1:
            return False
        life = 1.0 if age < HOLD else 1 - (age - HOLD) / (1 - HOLD)   # hold, then fade to 0
        k = SNAP_OPACITY * life
        if self.light is not None:
            weight = self.alpha * k
            region = layer[self.roi]
            cv2.max(region, (self.light * weight[..., None]).astype(np.uint8), dst=region)  # brighter channel wins
            channel = cover[self.roi][..., self.channel]     # how strongly this colour covers each pixel
            np.maximum(channel, weight, out=channel)
            return True
        region = out[self.roi]
        fxlib.blend(region, self.pixels, self.alpha * k)
        if SNAP_OUTLINE:
            fxlib.blend(region, self.color, self.line * k)
        return True


def make_effect():
    """The per-frame effect: effect(frame, objects, geometry) -> picture to show."""
    snapshots = []
    state = {"last_snap": 0.0, "count": 0}
    pad = max(GLOW, FEATHER) + OUTLINE

    def effect(frame, objects, geometry):
        height, width = frame.shape[:2]
        now = time.monotonic()
        mask = fxlib.person_mask(objects, *geometry, width, height, GROW)
        present = cv2.countNonZero(mask) >= MIN_AREA

        if present and now - state["last_snap"] >= INTERVAL:
            state["count"] += 1
            tinted = TINT_EVERY > 0 and state["count"] % TINT_EVERY == 0
            light = LIGHT_COLORS[state["count"] % len(LIGHT_COLORS)] if LIGHT else None
            snapshots.append(Snapshot(frame, mask, now, tinted, light))
            state["last_snap"] = now

        out = frame.copy()
        layer = np.zeros_like(frame) if LIGHT else None
        cover = np.zeros(frame.shape, dtype=np.float32) if LIGHT else None   # per colour (B, G, R)
        snapshots[:] = [s for s in snapshots if s.draw(out, now, layer, cover)]   # oldest first, newer on top
        if LIGHT and snapshots:
            # Only the area the copies cover is worked on (the rest of the picture has no copies).
            rows = slice(min(s.roi[0].start for s in snapshots), max(s.roi[0].stop for s in snapshots))
            cols = slice(min(s.roi[1].start for s in snapshots), max(s.roi[1].stop for s in snapshots))
            lay = layer[rows, cols].astype(np.float32)       # already weighted by each copy's fade
            cov = cover[rows, cols]
            if NO_WHITE:
                # Where all three colours overlap, take the faintest (oldest) one's tint back out, so at
                # most two colours mix there: magenta, yellow or cyan, never white.
                all_three = cov.min(axis=2) > 0.01
                if all_three.any():
                    weakest = cov.argmin(axis=2)
                    amount = np.take_along_axis(cov, weakest[..., None], 2)[..., 0] * (TINT_AMOUNT * 255)
                    onehot = np.arange(3) == weakest[..., None]
                    lay -= onehot * (amount * all_three)[..., None]
                    np.maximum(lay, 0, out=lay)
            total = cov.max(axis=2)
            region = out[rows, cols]
            mixed = region.astype(np.float32) * (1.0 - total)[..., None] + lay
            out[rows, cols] = np.clip(mixed, 0, 255).astype(np.uint8)

        if present:
            # The live person on top of the snapshots (with a glowing outline if SHOW_OUTLINE); only around the person.
            roi = fxlib.mask_roi(mask, pad)
            m = mask[roi]
            region = out[roi]
            fxlib.blend(region, frame[roi], fxlib.feather(m, FEATHER))
            if not SHOW_OUTLINE:
                return out
            line = outline(m)
            if GLOW > 1:
                glow = cv2.GaussianBlur(line.astype(np.float32), (GLOW, GLOW), 0) * GLOW_STRENGTH
                glow_img = cv2.merge([np.clip(glow * c, 0, 255).astype(np.uint8) for c in HIGHLIGHT])
                cv2.add(region, glow_img, dst=region)
            region[line > 0] = HIGHLIGHT

        return out

    return effect


def main():
    fxlib.run_person_effect(
        make_effect(), NTSC_PRESET, RTSP_URL,
        f"Snapshot trail (every {INTERVAL:g} s, fading over {LIFETIME:g} s), "
        f"watch at {VIEW_URL}  (Ctrl+C to stop)")


if __name__ == "__main__":
    main()
