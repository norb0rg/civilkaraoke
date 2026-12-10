#!/usr/bin/env python3
"""
Blocked: people are blurred out to a pale (or red) shape, like the "block" in Black Mirror's White Christmas. Only the
person: what they hold in front of them (a guitar, a microphone, a bag) stays visible.

Panasonic feed (/aw-e600) -> Hailo YOLOv8 segmentation finds people -> MediaMTX /aw-person

Run (aw_e600_feed.sh must be running; nothing else may use the Hailo):
  vis show blocked                          vis show blocked color=red noise=on
View on your PC at:
  http://192.168.1.18:8889/aw-person

What is in front of the person comes from two places: things the model recognises (in_front; a phone, a cup, a bag, from
CONFIDENCE up), and gaps it leaves in the person's outline. It has no guitars or microphones among its 80 kinds of things,
but it often leaves those out of the outline by itself, and with a low CONFIDENCE it may take them for something else, which
is just as good. Every frame is decided on its own: remembering held things for a moment was tried and looked laggy.

The shape: soft clouds of the person's own light and dark, evened out so that it looks the same in any light. Coarse
see-through pixels lie on the face, smaller ones on the body. The edge is soft and shines a little (GLOW), onto the picture around it
but not onto what the person holds. GRID puts a fine grid on the picture behind them. NOISE puts TV noise over the shape.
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
    BLUR=18,           # how soft, in pixels; higher = fewer details left
    PIXELS=26,         # size of the coarse pixels around the face; 0 = none
    PIXEL_STRENGTH=50, # how clearly the pixels show, in %; lower = more see-through, into the soft shape
    BODY_PIXELS=0,     # the same for the rest of the body, smaller; 0 = none, only the blur
    DETAIL=80,         # how strong the light and dark inside the shape are, in %; 0 = one flat colour
    CONFIDENCE=3,      # how sure the model must be of something held, in %; lower = more stays visible, also by mistake
    BRIGHTNESS=100,    # how light the whole shape and its glow are, in %
    EDGE=4,            # softness of the edge, in pixels; 0 = sharp
    GLOW=40,           # how much the edge shines, in %; 0 = not
    GRID=50,           # how strong the grid on the picture behind is, towards the sides, in %; 0 = none
)
CHOICES = {"COLOR": ("white", "red"), "NOISE": ("on", "off")}
# From the darkest to the lightest part of the shape, BGR.
COLORS = {"white": ((92, 92, 90), (242, 240, 238)), "red": ((8, 2, 34), (60, 38, 200))}
NOISE_COLORS = {"white": (255, 255, 255), "red": (70, 50, 235)}    # the light dots of the noise; the dark ones are black
BASE = {"white": 0.7,   "red": 0.5}             # where between those an average part of the person is
RIM = 0.6              # how much darker the picture is right outside the shape (0 = no rim); only with a sharp edge, no glow
FLICKER = True         # the light of the shape flickers by itself, see class Flicker
GRID_STEP = 4          # pixels between the lines of the grid
GLOW_SIZE = 16         # how far the glow reaches, in pixels (it fades out over about twice this)
MIN_AREA = 200         # pixels; smaller person outlines are ignored
SPECK = 0.001          # holes in the outline up to this share of its size are filled; a microphone is about 0.01
KEEP = 0.25            # seconds a person stays covered when the model loses them for a moment
BEHIND = {13, 56, 57, 59, 60, 62}      # kinds of things that are normally behind a person: bench, chair, couch, bed, table, tv
WORN = {27}            # a tie: part of the person
SMALL = 4              # the blur, and what is held, is worked out on a picture this many times smaller

_rng = np.random.default_rng()


def parse_settings(words, base):
    return fxlib.parse_named(words, base, CHOICES)


def in_front(person, things):
    """What is held in front of this person, as a 0/1 mask: of the recognised things (a list of masks) those that touch the
    person, are for a good part within their silhouette, and aren't bigger than they are. Only this frame counts: nothing is
    remembered, so nothing lags behind."""
    height, width = person.shape
    small = lambda mask: cv2.resize(mask, (width // SMALL, height // SMALL), interpolation=cv2.INTER_NEAREST)
    held = np.zeros_like(person)
    p = small(person)
    points = cv2.findNonZero(p)
    if points is None or not things:
        return held
    # The silhouette, as if a string were tied around the person: the model cuts what they hold out of the outline, so
    # the outline itself hardly overlaps it.
    whole = cv2.fillConvexPoly(np.zeros_like(p), cv2.convexHull(points), 1)
    around = cv2.dilate(p, np.ones((5, 5), np.uint8))
    for thing in things:
        t = small(thing)
        area = cv2.countNonZero(t)
        if area and area < cv2.countNonZero(p) and (t & around).any() and cv2.countNonZero(t & whole) > 0.25 * area:
            held |= thing
    return held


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


class Flicker:
    """The light of the shape, as a factor of BRIGHTNESS: normally 1, with sporadic quick glitches up to 1.3 (one to
    three flashes) and sometimes none for a long while; now and then a drop to 0.4 for some seconds. All at random moments."""
    HIGH, LOW = 1.3, 0.4
    MOST = 3               # flashes in any second at most: faster strobing can be dangerous for people with epilepsy

    def __init__(self):
        self.level, self.until = 1.0, 0.0
        self.steps = []        # what comes next: (level, seconds)
        self.flashes = []      # when the last ones started

    def _plan(self):
        kind, length = _rng.random(), _rng.uniform
        if kind < 0.10:
            glitch = [(self.LOW, length(2.0, 6.0))]
        else:
            glitch = []
            for _ in range(_rng.choice([1, 2, 3], p=[0.5, 0.25, 0.25])):
                glitch += [(self.HIGH, length(0.04, 0.12)), (1.0, length(0.04, 0.3))]
        # The pause before it: glitches close together, or a while apart, or nothing at all for a long time.
        pause = _rng.random()
        calm = length(0.1, 0.7) if pause < 0.55 else length(1.0, 3.5) if pause < 0.85 else length(6.0, 15.0)
        return [(1.0, calm)] + glitch

    def __call__(self, now):
        if now >= self.until:
            if not self.steps:
                self.steps = self._plan()
            self.flashes = [when for when in self.flashes if now - when < 1.0]
            if self.steps[0][0] != 1.0 and self.level == 1.0 and len(self.flashes) >= self.MOST:
                return self.level                       # wait until there have been few enough
            level, seconds = self.steps.pop(0)
            if level != 1.0:
                self.flashes.append(now)
            self.level, self.until = level, now + seconds
        return self.level


class Grid:
    """A fine dark grid over the picture behind the people: nothing in the middle, more towards the sides."""

    def __init__(self):
        self.made_for = None

    def __call__(self, picture, percent):
        height, width = picture.shape[:2]
        if self.made_for != (height, width, percent):
            self.made_for = (height, width, percent)
            ys, xs = np.mgrid[0:height, 0:width]
            far = np.sqrt(((xs / width - 0.5) / 0.5) ** 2 + 0.5 * ((ys / height - 0.5) / 0.5) ** 2)
            far = np.clip((far - 0.5) / 0.6, 0.0, 1.0)
            far = far * far * (3 - 2 * far) * min(percent, 100) / 100
            lines = (xs % GRID_STEP == 0) | (ys % GRID_STEP == 0)
            self.shade = cv2.merge([np.uint8((1.0 - 0.3 * far * lines) * 255)] * 3)
        return cv2.multiply(picture, self.shade, scale=1 / 255)


def make_effect(s):
    """The per-frame effect: effect(frame, objects, geometry) -> picture to show. s: the settings, which may change
    between frames."""
    state = {"masks": [], "seen": 0.0}
    grid, flicker = Grid(), Flicker()
    static = cv2.resize(_rng.random((400, 500), dtype=np.float32), None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)

    def cover(out, frame, mask, held, light_level):
        height, width = mask.shape
        x, y, w, h = cv2.boundingRect(mask)
        roi = fxlib.mask_roi(mask, max(3 + int(1.5 * s.EDGE), 2 * GLOW_SIZE + 8 if s.GLOW > 0 else 0))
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
        # The bit of average keeps a soft edge, which reaches outside the outline, from turning dark.
        average = float(light.sum() / max(amount.sum(), 1e-3))
        soft = ((cv2.GaussianBlur(light, (0, 0), sigma, **edge) + 1e-3 * average)
                / (cv2.GaussianBlur(amount, (0, 0), sigma, **edge) + 1e-3))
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
            blocks = ((cv2.resize(full, grid, interpolation=cv2.INTER_AREA) + 1e-3 * average)
                      / (cv2.resize(part, grid, interpolation=cv2.INTER_AREA) + 1e-3))
            return cv2.resize(blocks, None, fx=step, fy=step, interpolation=cv2.INTER_NEAREST)[py:py + high, px:px + wide]

        def see_through(step):
            """Clear blocks with slightly soft sides, partly see-through, so that they sink into the soft shape."""
            return soft_tone + (cv2.GaussianBlur(coarse(step), (0, 0), step * 0.1) - soft_tone) * (s.PIXEL_STRENGTH / 100)

        soft_tone = tone
        if s.BODY_PIXELS >= 2:
            tone = see_through(int(s.BODY_PIXELS))
        if s.PIXELS >= 2 and s.PIXELS != s.BODY_PIXELS:
            face = np.zeros_like(tone)
            fy, fx = y - roi[0].start, x - roi[1].start
            face[fy:fy + h, fx:fx + w] = face_weight(mask[y:y + h, x:x + w])
            face = cv2.GaussianBlur(face, (0, 0), s.PIXELS * 0.4)      # fades out into the rest of the shape
            tone = tone + (see_through(int(s.PIXELS)) - tone) * face
        tone = BASE[s.COLOR] + (tone - mean) / spread * (0.42 * s.DETAIL / 100)
        if s.GLOW > 0:
            # 1 deep inside, about a half at the edge, 0 far outside. Worked out small: it is only a soft light.
            near = cv2.GaussianBlur(amount, (0, 0), GLOW_SIZE / SMALL, **edge)
            near = cv2.resize(near, (wide, high), interpolation=cv2.INTER_LINEAR)
            tone += (1.0 - near) * 0.5 * s.GLOW / 100       # the shape is lightest along its edge
        tone = np.clip(tone, 0.0, 1.0)[..., None]
        dark, bright = (np.array(c, dtype=np.float32) for c in COLORS[s.COLOR])
        shape = dark + (bright - dark) * tone
        if s.NOISE == "on":
            top, left = _rng.integers(static.shape[0]), _rng.integers(static.shape[1])     # another piece every frame
            noise = static[np.ix_((np.arange(high) + top) % static.shape[0], (np.arange(wide) + left) % static.shape[1])]
            shape += (noise[..., None] * np.array(NOISE_COLORS[s.COLOR], dtype=np.float32) - shape) * (s.NOISE_LEVEL / 100)
        shape = np.clip(shape * light_level, 0, 255).astype(np.uint8)

        dim = RIM * max(1.0 - s.EDGE / 8, 0.0) * max(1.0 - s.GLOW / 25, 0.0)     # no dark rim on a soft or shining edge
        if dim:
            rim = cv2.GaussianBlur(weight, (7, 7), 0) * dim
            out[roi] = (out[roi] * (1.0 - rim)[..., None]).astype(np.uint8)
        if s.GLOW > 0:
            halo = np.minimum(near * 2, np.float32(1.0)) ** 2 * (0.9 * s.GLOW / 100) * (1 - held[roi])
            light = np.empty_like(shape)
            light[:] = np.uint8(np.minimum(bright * 1.03 * light_level, 255))
            fxlib.blend(out[roi], light, halo.astype(np.float32))
        if s.EDGE >= 1:
            # Fades outwards only (twice the blur, and always 1 inside), so that the real person never shows at the edge.
            weight = np.maximum(np.minimum(cv2.GaussianBlur(weight, (0, 0), s.EDGE / 2) * 2, np.float32(1.0)), weight)
        fxlib.blend(out[roi], shape, weight)

    def effect(frame, objects, geometry):
        height, width = frame.shape[:2]
        now = time.monotonic()
        masks, things = [], []
        for one in objects:
            if one[0] != fxlib.PERSON and one[0] not in BEHIND | WORN and one[1] >= s.CONFIDENCE / 100:
                things.append(fxlib.person_mask([(fxlib.PERSON, *one[1:])], *geometry, width, height, 0))
            if one[0] == fxlib.PERSON:
                mask = fxlib.person_mask([one], *geometry, width, height, 0)
                if cv2.countNonZero(mask) >= MIN_AREA:
                    fxlib.fill_holes(mask, SPECK)
                    masks.append(mask)
        if masks or now - state["seen"] > KEEP:
            fronts = [in_front(mask, things) for mask in masks]
            state["masks"] = [(mask & (1 - front), front) for mask, front in zip(masks, fronts)]
            if masks:
                state["seen"] = now
        out = grid(frame, s.GRID) if s.GRID > 0 else frame.copy()
        light_level = s.BRIGHTNESS / 100 * (flicker(now) if FLICKER else 1.0)      # the same for everybody
        for mask, held in sorted(state["masks"], key=lambda pair: cv2.countNonZero(pair[0])):      # the biggest, so probably nearest, on top
            if cv2.countNonZero(mask) >= MIN_AREA:
                cover(out, frame, mask, held, light_level)
        return out

    effect.wants_objects = lambda: s.CONFIDENCE / 100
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
