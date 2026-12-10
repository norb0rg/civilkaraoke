#!/usr/bin/env python3
"""
Blocked: people are blurred out to a pale (or red) shape, like the "block" in Black Mirror's White Christmas. Only the
person: what they hold in front of them (a guitar, a microphone, a bag) stays visible.

Panasonic feed (/aw-e600) -> Hailo YOLOv8 segmentation finds people -> MediaMTX /aw-person

Run (aw_e600_feed.sh must be running; nothing else may use the Hailo):
  vis show blocked                          vis show blocked color=red noise=on
View on your PC at:
  http://192.168.1.18:8889/aw-person

The model has no guitars or microphones among its 80 kinds of things, but it leaves them out of the person's outline by
itself. So the outline is used exactly as it comes: not grown, and its holes are not filled (except specks). Tried on photos
2026-12-10: good on most; a guitar in the same shade as the clothes, or in the dark, can get partly covered.

The shape: soft clouds of the person's own light and dark, evened out so that it looks the same in any light; coarse
pixels around the face; a thin dark rim. NOISE puts black-and-white TV noise over it.
"""

import os
import sys
import time
from types import SimpleNamespace

import cv2
import numpy as np

import fxlib

# ---- Settings (all can be changed as name=value, also while it runs: vis set color=red) ------------------------
DEFAULTS = SimpleNamespace(
    COLOR="white",     # "white" or "red"
    NOISE="off",       # "on" = TV noise inside the shape
    NOISE_LEVEL=50,    # how much of the shape is noise, in %; 100 = only noise
    BLUR=14,           # how soft, in pixels; higher = fewer details left
    PIXELS=14,         # size of the coarse pixels around the face; 0 = none
    DETAIL=50,         # how strong the light and dark inside the shape are, in %; 0 = one flat colour
)
CHOICES = {"COLOR": ("white", "red"), "NOISE": ("on", "off")}
# From the darkest to the lightest part of the shape, BGR.
COLORS = {"white": ((92, 92, 90), (242, 240, 238)), "red": ((8, 2, 34), (60, 38, 200))}
NOISE_COLORS = {"white": (255, 255, 255), "red": (70, 50, 235)}    # the light dots of the noise; the dark ones are black
BASE = {"white": 0.7,  "red": 0.5}             # where between those an average part of the person is
RIM = 0.6              # how much darker the picture is right outside the shape (0 = no rim)
MIN_AREA = 200         # pixels; smaller person outlines are ignored
SPECK = 0.001          # holes in the outline up to this share of its size are filled; a microphone is about 0.01
KEEP = 0.25            # seconds a person stays covered when the model loses them for a moment
SMALL = 4              # the blur is worked out on a picture this many times smaller

_rng = np.random.default_rng()


def parse_settings(words, base):
    return fxlib.parse_named(words, base, CHOICES)


def face_weight(mask):
    """Where the coarse pixels show: 0..1, a soft round patch on the head (the upper part of the outline)."""
    height, width = mask.shape
    top = mask[:max(height // 6, 1)]
    columns = np.nonzero(top.any(axis=0))[0]
    size = max(min(width * 0.28, height * 0.16), 4.0)
    x, y = float(columns.mean()), size * 0.95
    xs = (np.arange(width, dtype=np.float32) - x) / size
    ys = (np.arange(height, dtype=np.float32) - y) / size
    far = np.sqrt(xs[None, :] ** 2 + ys[:, None] ** 2)
    return np.clip((1.35 - far) / 0.5, 0.0, 1.0)


def make_effect(s):
    """The per-frame effect: effect(frame, objects, geometry) -> picture to show. s: the settings, which may change
    between frames."""
    state = {"masks": [], "seen": 0.0}
    static = cv2.resize(_rng.random((400, 500), dtype=np.float32), None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)

    def cover(out, frame, mask):
        height, width = mask.shape
        x, y, w, h = cv2.boundingRect(mask)
        roi = fxlib.mask_roi(mask, 3)
        m = mask[roi]
        weight = m.astype(np.float32)
        high, wide = m.shape
        gray = cv2.cvtColor(frame[roi], cv2.COLOR_BGR2GRAY).astype(np.float32)

        # Blurred light and dark of the person alone: the weights keep the background from leaking in.
        size = (max(wide // SMALL, 1), max(high // SMALL, 1))
        light = cv2.resize(gray * weight, size, interpolation=cv2.INTER_AREA)
        amount = cv2.resize(weight, size, interpolation=cv2.INTER_AREA)
        sigma = max(s.BLUR / SMALL, 0.3)
        edge = dict(borderType=cv2.BORDER_CONSTANT)
        soft = cv2.GaussianBlur(light, (0, 0), sigma, **edge) / (cv2.GaussianBlur(amount, (0, 0), sigma, **edge) + 1e-3)
        inside = amount > 0.5
        if not inside.any():
            return
        mean, spread = float(soft[inside].mean()), max(float(soft[inside].std()), 8.0)
        tone = cv2.resize(soft, (wide, high), interpolation=cv2.INTER_LINEAR)
        if s.PIXELS >= 2:
            # On a grid that is fixed to the picture, so the pixels don't swim. Less blurred than the rest.
            step = int(s.PIXELS)
            px, py = roi[1].start % step, roi[0].start % step
            grid = ((wide + px + step - 1) // step, (high + py + step - 1) // step)
            full = cv2.copyMakeBorder(gray * weight, py, grid[1] * step - high - py, px, grid[0] * step - wide - px, cv2.BORDER_CONSTANT)
            part = cv2.copyMakeBorder(weight, py, grid[1] * step - high - py, px, grid[0] * step - wide - px, cv2.BORDER_CONSTANT)
            blocks = cv2.resize(full, grid, interpolation=cv2.INTER_AREA) / (cv2.resize(part, grid, interpolation=cv2.INTER_AREA) + 1e-3)
            blocks = cv2.resize(blocks, None, fx=step, fy=step, interpolation=cv2.INTER_NEAREST)[py:py + high, px:px + wide]
            face = np.zeros_like(tone)
            fy, fx = y - roi[0].start, x - roi[1].start
            face[fy:fy + h, fx:fx + w] = face_weight(mask[y:y + h, x:x + w])
            tone = tone + (blocks - tone) * face
        tone = BASE[s.COLOR] + (tone - mean) / spread * (0.42 * s.DETAIL / 100)
        tone = np.clip(tone, 0.0, 1.0)[..., None]
        dark, bright = (np.array(c, dtype=np.float32) for c in COLORS[s.COLOR])
        shape = dark + (bright - dark) * tone
        if s.NOISE == "on":
            top, left = _rng.integers(static.shape[0]), _rng.integers(static.shape[1])     # another piece every frame
            noise = static[np.ix_((np.arange(high) + top) % static.shape[0], (np.arange(wide) + left) % static.shape[1])]
            shape += (noise[..., None] * np.array(NOISE_COLORS[s.COLOR], dtype=np.float32) - shape) * (s.NOISE_LEVEL / 100)
        shape = shape.astype(np.uint8)

        if RIM:
            rim = cv2.GaussianBlur(weight, (7, 7), 0) * RIM
            out[roi] = (out[roi] * (1.0 - rim)[..., None]).astype(np.uint8)
        fxlib.blend(out[roi], shape, cv2.GaussianBlur(weight, (3, 3), 0))

    def effect(frame, objects, geometry):
        height, width = frame.shape[:2]
        now = time.monotonic()
        masks = []
        for one in objects:
            if one[0] == fxlib.PERSON:
                mask = fxlib.person_mask([one], *geometry, width, height, 0)
                if cv2.countNonZero(mask) >= MIN_AREA:
                    fxlib.fill_holes(mask, SPECK)
                    masks.append(mask)
        if masks or now - state["seen"] > KEEP:
            state["masks"] = masks
            if masks:
                state["seen"] = now
        out = frame.copy()
        for mask in sorted(state["masks"], key=cv2.countNonZero):      # the biggest, so probably nearest, on top
            cover(out, frame, mask)
        return out

    return effect


def main():
    words = sys.argv[1:] + os.environ.get("FX_SET", "").split()
    try:
        s = parse_settings(words, DEFAULTS)
    except ValueError as e:
        sys.exit(str(e))
    if words:
        print("Settings:", " ".join(words), flush=True)
    fxlib.run_person_effect("blocked", s)


if __name__ == "__main__":
    main()
