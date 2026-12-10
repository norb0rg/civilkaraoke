#!/usr/bin/env python3
"""
Blocked: people are blurred out to a pale (or red) shape, like the "block" in Black Mirror's White Christmas. Only the
person: what they hold in front of them (a guitar, a microphone, a bag) stays visible.

Panasonic feed (/aw-e600) -> Hailo YOLOv8 segmentation finds people -> MediaMTX /aw-person

Run (aw_e600_feed.sh must be running; nothing else may use the Hailo):
  vis show blocked                          vis show blocked color=red noise=on
View on your PC at:
  http://192.168.1.18:8889/aw-person

What is in front of the person comes from two places (class Held): things the model recognises (a phone, a cup, a bag, also
when it isn't very sure), and gaps it leaves in the person's outline. It has no guitars or microphones among its 80 kinds of
things, but it leaves those out of the outline by itself. It does not do that in every frame, so a gap is remembered for HOLD
seconds and moves along with the picture. Tried on photos 2026-12-10: good on most; a guitar in the same shade as the
clothes, or in the dark, can get partly covered.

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
    BLUR=15,           # how soft, in pixels; higher = fewer details left
    PIXELS=15,         # size of the coarse pixels around the face; 0 = none
    BODY_PIXELS=0,     # the same for the rest of the body; 0 = none, only the blur
    DETAIL=25,         # how strong the light and dark inside the shape are, in %; 0 = one flat colour
    HOLD=0.5,          # seconds something held stays visible after the model loses it; 0 = don't remember it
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
GAP = 0.18             # gaps in the outline that count as something held: up to this share of the person's width
BEHIND = {13, 56, 57, 59, 60, 62}      # kinds of things that are normally behind a person: bench, chair, couch, bed, table, tv
WORN = {27}            # a tie: part of the person
SLIVER = 3             # thinner pieces than this many blocks of SMALL pixels don't count as held
SMALL = 4              # the blur, and what is held, is worked out on a picture this many times smaller

_rng = np.random.default_rng()


def parse_settings(words, base):
    return fxlib.parse_named(words, base, CHOICES)


class Held:
    """What is held in front of the people, remembered for a moment. A map (SMALL times smaller than the picture) that says
    how sure it is that something is there: up within about two frames, down over HOLD seconds."""

    def __init__(self):
        self.map = self.gray = None
        self.time = 0.0
        self.flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_ULTRAFAST)

    def __call__(self, frame, people, things, now, hold):
        """people, things: lists of outlines. Returns a 0/1 mask at full size."""
        height, width = frame.shape[:2]
        size = (width // SMALL, height // SMALL)
        small = lambda mask: cv2.resize(mask, size, interpolation=cv2.INTER_NEAREST)
        seen = np.zeros(size[::-1], dtype=np.uint8)
        for person in people:
            p = small(person)
            # Gaps: what closing the outline adds. The border keeps the picture's edges from closing anything.
            reach = int(cv2.boundingRect(p)[2] * GAP) // 2 * 2 + 1
            edge = cv2.copyMakeBorder(p, reach, reach, reach, reach, cv2.BORDER_CONSTANT)
            closed = cv2.morphologyEx(edge, cv2.MORPH_CLOSE, np.ones((reach, reach), np.uint8))[reach:-reach, reach:-reach]
            seen |= closed & (1 - p)
            around = cv2.dilate(p, np.ones((5, 5), np.uint8))
            # The whole silhouette, as if a string were tied around the person: the model cuts what they hold out of the
            # outline, so the outline itself hardly overlaps it.
            whole = np.zeros_like(p)
            points = cv2.findNonZero(p)
            if points is not None:
                cv2.fillConvexPoly(whole, cv2.convexHull(points), 1)
            for thing in things:
                t = small(thing)
                area = cv2.countNonZero(t)
                # In front of this person: touches them, a good part is within the silhouette, and it isn't bigger than they are.
                if area and area < cv2.countNonZero(p) and (t & around).any() and cv2.countNonZero(t & whole) > 0.25 * area:
                    seen |= t
        gray = cv2.cvtColor(cv2.resize(frame, size, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        if self.map is None or not hold or now - self.time > 1.0:
            self.map = seen.astype(np.float32)
        else:
            # Move the memory along with the picture, then let it fade, and add what is seen now.
            flow = self.flow.calc(gray, self.gray, None)
            ys, xs = np.mgrid[0:size[1], 0:size[0]].astype(np.float32)
            before = cv2.remap(self.map, xs + flow[..., 0], ys + flow[..., 1], cv2.INTER_LINEAR)
            self.map = np.where(seen > 0, np.minimum(before + 0.55, 1.0), np.maximum(before - 0.5 * (now - self.time) / hold, 0.0))
            self.map = self.map.astype(np.float32)
        self.gray, self.time = gray, now
        # What the model sees now has its sharp outline already (in the person's mask); this is for the rest.
        # Thin slivers are only the outline trembling (between the legs, under an arm), so they are left out.
        held = (self.map > 0.5).astype(np.uint8)
        taken = np.zeros_like(held)
        for person in people:
            taken |= small(person)
        kept = cv2.morphologyEx(held & taken, cv2.MORPH_OPEN, np.ones((SLIVER, SLIVER), np.uint8))
        return (cv2.resize(kept.astype(np.float32), (width, height), interpolation=cv2.INTER_LINEAR) > 0.5).astype(np.uint8)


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
    held = Held()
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

        def coarse(step):
            """The person in coarse pixels, on a grid that is fixed to the picture, so that they don't swim."""
            px, py = roi[1].start % step, roi[0].start % step
            grid = ((wide + px + step - 1) // step, (high + py + step - 1) // step)
            full = cv2.copyMakeBorder(gray * weight, py, grid[1] * step - high - py, px, grid[0] * step - wide - px, cv2.BORDER_CONSTANT)
            part = cv2.copyMakeBorder(weight, py, grid[1] * step - high - py, px, grid[0] * step - wide - px, cv2.BORDER_CONSTANT)
            blocks = cv2.resize(full, grid, interpolation=cv2.INTER_AREA) / (cv2.resize(part, grid, interpolation=cv2.INTER_AREA) + 1e-3)
            return cv2.resize(blocks, None, fx=step, fy=step, interpolation=cv2.INTER_NEAREST)[py:py + high, px:px + wide]

        if s.BODY_PIXELS >= 2:
            tone = coarse(int(s.BODY_PIXELS))
        if s.PIXELS >= 2 and s.PIXELS != s.BODY_PIXELS:
            face = np.zeros_like(tone)
            fy, fx = y - roi[0].start, x - roi[1].start
            face[fy:fy + h, fx:fx + w] = face_weight(mask[y:y + h, x:x + w])
            tone = tone + (coarse(int(s.PIXELS)) - tone) * face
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
        masks, things = [], []
        for one in objects:
            if one[0] != fxlib.PERSON and one[0] not in BEHIND | WORN:
                things.append(fxlib.person_mask([(fxlib.PERSON, *one[1:])], *geometry, width, height, 0))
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
        if not state["masks"]:
            return out
        free = 1 - held(frame, state["masks"], things, now, s.HOLD)
        for mask in sorted(state["masks"], key=cv2.countNonZero):      # the biggest, so probably nearest, on top
            mask = mask & free
            if cv2.countNonZero(mask) >= MIN_AREA:
                cover(out, frame, mask)
        return out

    effect.wants_objects = True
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
