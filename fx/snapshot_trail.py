#!/usr/bin/env python3
"""
Trail: the person leaves something behind when they move. Four styles (STYLE):

  copies   frozen cut-outs of the person, one every EVERY seconds. In red, green and blue in turn, mixing where they overlap,
           in magenta shades, or in their real colours
  lines    only a thin outline, which drifts away from the person like a ring in water
  liquid   the person's colours stream out of them and swirl away: the picture of the trail is fed back into itself,
           pushed along by a slow current and sharpened a little each time
  echo     a soft, see-through echo like the Echo effect, but only of people, so the room stays sharp, and of any length

Panasonic feed (/aw-e600) -> Hailo YOLOv8 segmentation finds people -> MediaMTX /aw-person

Run (aw_e600_feed.sh must be running; nothing else may use the Hailo):
  vis show trail                          vis show trail style=lines every=0.5
View on your PC at:
  http://192.168.1.18:8889/aw-person
"""

import math
import os
import sys
import time
from types import SimpleNamespace

import cv2
import numpy as np

import fxlib

# ---- Settings (all can be changed as name=value, also while it runs: vis set style=lines) ----------------------
DEFAULTS = SimpleNamespace(
    STYLE="copies",      # "copies", "lines", "liquid" or "echo", see above
    COLOR="rgb",         # of copies and liquid: "rgb", "magenta" or "real"
    LINE_COLOR="white",  # of lines: "white", "rgb" or "magenta"
    ECHO_COLOR="real",   # of echo: "real", "rgb" or "magenta"
    EVERY=0.3,           # copies: seconds between two of them
    LINE_EVERY=0.8,      # lines: the same
    LIFE=6.0,            # copies, lines, liquid: seconds until it has faded away
    LENGTH=1.0,          # echo: the same
    OPACITY=75,          # how solid the trail is, in %; lower = more see-through
    FADE=50,             # copies, lines: which part of their life they spend fading, in %; 0 = they vanish at once
    TINT=60,             # how strong the colours are, in %; 100 = flat colour, 0 = real colours
    FLOW=50,             # lines, liquid: how fast it moves away from the person, in %; 0 = it stays where it is
)
CHOICES = {"STYLE": ("copies", "lines", "liquid", "echo"), "COLOR": ("rgb", "magenta", "real"),
           "LINE_COLOR": ("white", "rgb", "magenta"), "ECHO_COLOR": ("real", "rgb", "magenta")}

RGB = [(0, 0, 255), (0, 255, 0), (255, 0, 0)]    # BGR: red, green, blue, used in turn
MAGENTA = (135, 170)     # the range of the magenta shades (OpenCV hue, 0..180): violet to pink
MOST = 40                # copies or lines at the same time; with a longer life they come less often, or the Pi can't keep up
MIN_AREA = 1500          # pixels; smaller person outlines are ignored (false detections)
FEATHER = 3              # softness of the cut-out edge (odd number); 1 = hard edge
RING_SPEED = 16          # lines: pixels a second they drift outwards at FLOW=100
SHARPEN = 0.17           # liquid: more = more ripples and threads; from about 0.3 it turns into noise
COLOR_TURN = 4.0         # liquid, echo: seconds in which the colour goes round once

_rng = np.random.default_rng()


def parse_settings(words, base):
    return fxlib.parse_named(words, base, CHOICES)


def hue(h, saturation=255):
    """A bright BGR colour."""
    return tuple(int(c) for c in cv2.cvtColor(np.uint8([[[int(h) % 180, int(saturation), 255]]]), cv2.COLOR_HSV2BGR)[0, 0])


def shade():
    """A random magenta shade."""
    return hue(_rng.integers(MAGENTA[0], MAGENTA[1] + 1), _rng.integers(170, 256))


def turning(color, now):
    """The colour of a trail without separate copies: it changes slowly, so there are bands of colour in it."""
    part = now / COLOR_TURN
    if color == "rgb":
        return hue(180 * (part % 1))
    return hue((MAGENTA[0] + MAGENTA[1]) / 2 + (MAGENTA[1] - MAGENTA[0]) / 2 * math.sin(2 * math.pi * part))


def tinted(pixels, color, amount):
    flat = np.empty_like(pixels)
    flat[:] = color
    return cv2.addWeighted(pixels, 1 - amount, flat, amount, 0)


def three(plane):
    return cv2.merge([plane] * 3)


def covered(cover, roi, weight):
    """Layer mode: keep track of how much the trail covers each pixel (0..1), one blend with this weight more."""
    if cover is not None:
        part = cover[roi]
        cover[roi] = part + weight * (1 - part)


class Copies:
    """The styles copies and lines: things that are left behind now and then, each with an age."""

    def __init__(self, s):
        self.s, self.items, self.count, self.last = s, [], 0, 0.0

    def every(self):
        return self.s.EVERY

    def strength(self, now, taken):
        """0..1 by age; None once it is gone."""
        age, fade = (now - taken) / self.s.LIFE, self.s.FADE / 100
        if age >= 1:
            return None
        return self.s.OPACITY / 100 * (1.0 if age <= 1 - fade else (1 - age) / fade)

    def add(self, frame, mask, now):
        if now - self.last < max(self.every(), self.s.LIFE / MOST):
            return
        self.last = now
        self.count += 1
        self.items.append(self.make(frame, mask, now))

    def make(self, frame, mask, now):
        roi = fxlib.mask_roi(mask, FEATHER)
        return SimpleNamespace(roi=roi, taken=now, raw=frame[roi].copy(), alpha=fxlib.feather(mask[roi], FEATHER),
                               turn=self.count % 3, shade=shade(), look=None)

    def prepare(self, c):
        """Everything about a copy that stays the same, worked out once, and again when the colours are changed."""
        color, tint = self.s.COLOR, self.s.TINT / 100
        c.look = (color, self.s.TINT)
        c.pixels = c.raw if color == "real" else tinted(c.raw, RGB[c.turn] if color == "rgb" else c.shade, tint)
        if color == "rgb":
            c.pixels = cv2.convertScaleAbs(cv2.multiply(c.pixels.astype(np.float32), three(c.alpha)))
            c.cover = cv2.convertScaleAbs(c.alpha, alpha=255)

    def draw(self, frame, mask, now, room=None, cover=None):
        """room: what it is drawn on (default the camera picture); cover: layer mode, see covered()."""
        if mask is not None:
            self.add(frame, mask, now)
        out = (frame if room is None else room).copy()
        ready = []
        for c in self.items:
            k = self.strength(now, c.taken)
            if k is not None:
                ready.append((c, k))
        self.items = [c for c, _ in ready]
        for c in self.items:
            if c.look != (self.s.COLOR, self.s.TINT):
                self.prepare(c)
        if ready and self.s.COLOR == "rgb":
            self.mix(out, ready, cover)
        else:
            for c, k in ready:                          # oldest first, newer ones on top
                fxlib.blend(out[c.roi], c.pixels, c.alpha * np.float32(k))
                covered(cover, c.roi, c.alpha * np.float32(k))
        return out

    def mix(self, out, ready, covering=None):
        """Red, green and blue copies mix like light where they overlap: per colour channel the brightest one wins, so red
        and blue make magenta. Where all three overlap, the oldest one's colour is left out, so it never turns white."""
        rows = slice(min(c.roi[0].start for c, _ in ready), max(c.roi[0].stop for c, _ in ready))
        cols = slice(min(c.roi[1].start for c, _ in ready), max(c.roi[1].stop for c, _ in ready))
        shape = (rows.stop - rows.start, cols.stop - cols.start)
        light = np.zeros((*shape, 3), np.uint8)
        cover = [np.zeros(shape, np.uint8) for _ in range(3)]      # per colour (B, G, R): how strongly it covers each pixel
        newest = [np.zeros(shape, np.uint8) for _ in range(3)]     # and the number of the newest copy that has it there
        for number, (c, k) in enumerate(ready, 1):
            here = (slice(c.roi[0].start - rows.start, c.roi[0].stop - rows.start),
                    slice(c.roi[1].start - cols.start, c.roi[1].stop - cols.start))
            channel = 2 - c.turn
            weight = cv2.convertScaleAbs(c.cover, alpha=k)
            part = light[here]
            cv2.max(part, cv2.convertScaleAbs(c.pixels, alpha=k), dst=part)
            part = cover[channel][here]
            cv2.max(part, weight, dst=part)
            part = newest[channel][here]
            cv2.max(part, cv2.threshold(weight, 3, number, cv2.THRESH_BINARY)[1], dst=part)
        total = cv2.max(cv2.max(cover[0], cover[1]), cover[2])
        oldest = cv2.min(cv2.min(newest[0], newest[1]), newest[2])
        planes = list(cv2.split(light))
        for i in range(3):
            # Not oldest == 0: there one of the colours isn't there at all.
            drop = cv2.bitwise_and(cv2.compare(newest[i], oldest, cv2.CMP_EQ), cv2.compare(oldest, 0, cv2.CMP_GT))
            tint = cv2.convertScaleAbs(cover[i], alpha=self.s.TINT / 100)
            planes[i] = cv2.subtract(planes[i], cv2.bitwise_and(tint, drop))
        region = out[rows, cols]
        region[:] = cv2.add(cv2.multiply(region, three(cv2.bitwise_not(total)), scale=1 / 255), cv2.merge(planes))
        covered(covering, (rows, cols), total.astype(np.float32) / 255)


class Lines(Copies):
    def every(self):
        return self.s.LINE_EVERY

    def make(self, frame, mask, now):
        # How far every pixel is from the person: where that is 10, is the outline after drifting 10 pixels.
        soft = (cv2.GaussianBlur(mask * np.uint8(255), (0, 0), 3) > 127).astype(np.uint8)     # without the small corners
        soft[-6:], soft[:6] = soft[-7], soft[6]            # no line along the edge of the picture
        away = cv2.distanceTransform(1 - soft, cv2.DIST_L2, 5)
        return SimpleNamespace(mask=soft, taken=now, away=away, turn=self.count % 3, shade=shade())

    def draw(self, frame, mask, now, room=None, cover=None):
        if mask is not None:
            self.add(frame, mask, now)
        s, keep, out = self.s, [], (frame if room is None else room).copy()
        for c in self.items:
            k = self.strength(now, c.taken)
            if k is None:
                continue
            keep.append(c)
            # They slow down a little on the way, so the rings get closer together.
            drift = RING_SPEED * s.FLOW / 100 * 8 * (1 - math.exp(-(now - c.taken) / 8)) + 1
            roi = fxlib.mask_roi(c.mask, int(drift) + 3)
            # 1 on the line, 0 from 1.3 pixels beside it: thin, without stairs.
            weight = cv2.threshold(1.3 - cv2.absdiff(c.away[roi], drift), 0, 0, cv2.THRESH_TOZERO)[1]
            weight = cv2.threshold(weight, 1, 1, cv2.THRESH_TRUNC)[1] * np.float32(k)
            color = {"white": (255, 255, 255), "rgb": RGB[c.turn], "magenta": c.shade}[s.LINE_COLOR]
            region = out[roi]
            flat = np.empty_like(region)
            flat[:] = color
            fxlib.blend(region, flat, weight)
            covered(cover, roi, weight)
        self.items = keep
        return out


class Echo:
    """A running average of the people alone. Where a person was for a moment, the room comes back slowly."""

    def __init__(self, s):
        self.s, self.sum, self.amount, self.last = s, None, None, None

    def draw(self, frame, mask, now, room=None, cover=None):
        s = self.s
        if self.sum is None:
            self.sum = np.zeros(frame.shape, np.float32)          # the people, already multiplied by amount
            self.amount = np.zeros(frame.shape[:2], np.float32)
            self.last = now - 1 / 25
        passed, self.last = min(now - self.last, 0.2), now
        time_constant = s.LENGTH / 3                              # after LENGTH seconds 5 % is left
        fade = math.exp(-passed / time_constant)
        come = 1 - math.exp(-passed / min(time_constant, 0.2))    # a long echo still comes at once
        if mask is None:
            self.sum *= fade
            self.amount *= fade
        else:
            inside = fxlib.feather(mask, 5)
            new = inside * np.float32(come)
            keep = np.float32(fade) + inside * np.float32(1 - come - fade)
            self.amount = cv2.add(cv2.multiply(self.amount, keep), new)
            pixels = frame
            if s.ECHO_COLOR != "real":
                pixels = tinted(frame, turning(s.ECHO_COLOR, now), s.TINT / 100)
            self.sum = cv2.add(cv2.multiply(self.sum, three(keep)), cv2.multiply(pixels.astype(np.float32), three(new)))
        if cover is not None:
            cover[:] = self.amount * np.float32(s.OPACITY / 100)
        return lay_over(frame if room is None else room, self.sum, self.amount, s.OPACITY / 100)


def lay_over(frame, light, amount, k):
    """light (already multiplied by amount) over the frame, for the part k."""
    room = cv2.multiply(frame.astype(np.float32), three(1 - amount * np.float32(k)))
    return cv2.convertScaleAbs(cv2.scaleAdd(light, k, room))


class Liquid:
    """Feedback: every frame the trail is pushed along by a current, sharpened, faded, and the person is put on it again.
    Worked out at half size; it is soft anyway."""

    def __init__(self, s):
        self.s, self.trail, self.last, self.middle = s, None, None, None

    def current(self, now, size):
        """Where the colour at each point comes from: whirls that change slowly, and a push away from the person and up."""
        width, height = size
        x, y = np.arange(width, dtype=np.float32), np.arange(height, dtype=np.float32)
        vx, vy = np.zeros((height, width), np.float32), np.zeros((height, width), np.float32)
        for wave, speed, strength in ((90, 0.31, 22), (41, -0.53, 20), (19, 0.9, 10)):      # pixels, per second, pixels/s
            a = 2 * np.pi / wave
            # The current of sin(x)·sin(y) goes round in whirls without piling up anywhere.
            vx += strength * np.outer(np.cos(a * y + now * speed), np.sin(a * x + 2 * np.sin(now * speed)))
            vy -= strength * np.outer(np.sin(a * y + now * speed), np.cos(a * x + 2 * np.sin(now * speed)))
        if self.middle is not None:
            dx, dy = np.meshgrid(x - self.middle[0], y - self.middle[1])
            far = np.sqrt(dx * dx + dy * dy) + 20
            vx += 22 * dx / far
            vy += 22 * dy / far
        return x, y, vx, vy - 10

    def draw(self, frame, mask, now, room=None, cover=None):
        s, (height, width) = self.s, frame.shape[:2]
        size = (width // 2, height // 2)
        if self.trail is None:
            self.trail = np.zeros((size[1], size[0], 4), np.float32)     # colour, and how much of it there is
            self.last = now - 1 / 25
        passed, self.last = min(now - self.last, 0.2), now

        x, y, vx, vy = self.current(now, size)
        step = np.float32(passed * s.FLOW / 50)
        trail = cv2.remap(self.trail, x[None] - vx * step, y[:, None] - vy * step, cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_CONSTANT)
        # Sharpening makes up for the blur of moving it, and lets ripples and threads grow in it.
        amount = trail[..., 3]
        colors = cv2.addWeighted(trail, 1 + SHARPEN, cv2.GaussianBlur(trail, (0, 0), 1.6), -SHARPEN, 0)[..., :3]
        colors = cv2.min(cv2.max(colors, 0), three(amount * 255))          # never brighter than there is trail
        trail = cv2.merge([*cv2.split(colors), amount]) * np.float32(math.exp(-passed * 3 / s.LIFE))

        if mask is not None:
            inside = cv2.resize(fxlib.feather(mask, 7), size, interpolation=cv2.INTER_AREA)
            px, py, pw, ph = cv2.boundingRect(mask)
            middle = np.float32([px + pw / 2, py + ph / 2]) / 2
            self.middle = middle if self.middle is None else self.middle + (middle - self.middle) * min(1, passed * 4)
            pixels = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
            if s.COLOR != "real":
                pixels = tinted(pixels, turning(s.COLOR, now), s.TINT / 100)
            four = cv2.merge([*cv2.split(pixels.astype(np.float32)), np.ones(inside.shape, np.float32)])
            trail = cv2.blendLinear(four, trail, inside, 1 - inside)
        self.trail = trail
        big = cv2.resize(trail, (width, height), interpolation=cv2.INTER_LINEAR)
        if cover is not None:
            cover[:] = big[..., 3] * np.float32(s.OPACITY / 100)
        return lay_over(frame if room is None else room, big[..., :3], big[..., 3], s.OPACITY / 100)


STYLES = {"copies": Copies, "lines": Lines, "liquid": Liquid, "echo": Echo}


def make_effect(s, over_source=True):
    """The per-frame effect: effect(frame, objects, geometry) -> picture to show. s: the settings, which may change
    between frames.
    over_source: while the Source box plays a YouTube stream or a video, it gives a layer instead (docs/stage-plan.md):
    the person and the trail on black, and beside it how much they cover each pixel, as grey (twice as wide). The stage
    and the dashboard preview lay that over the video: shown = left + (1 - right) * video. The preview of a second
    effect turns it off."""
    state = SimpleNamespace(name=None, style=None, black=None)

    def effect(frame, objects, geometry):
        height, width = frame.shape[:2]
        mask = fxlib.person_mask(objects, *geometry, width, height, 0)
        if cv2.countNonZero(mask) < MIN_AREA:
            mask = None
        if state.name != s.STYLE:
            state.name, state.style = s.STYLE, STYLES[s.STYLE](s)
        layer = over_source and os.path.exists(fxlib.SOURCE_ON)
        room = cover = None
        if layer:
            if state.black is None or state.black.shape != frame.shape:
                state.black = np.zeros_like(frame)
            room, cover = state.black, np.zeros((height, width), np.float32)
        out = state.style.draw(frame, mask, time.monotonic(), room, cover)
        # The live person on top; in an echo in real colours they are part of it.
        if mask is not None and (s.STYLE, s.ECHO_COLOR) != ("echo", "real"):
            roi = fxlib.mask_roi(mask, FEATHER)
            weight = fxlib.feather(mask[roi], FEATHER)
            fxlib.blend(out[roi], frame[roi], weight)
            covered(cover, roi, weight)
        if layer:
            return np.hstack([out, three(cv2.convertScaleAbs(cover, alpha=255))])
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
    fxlib.run_person_effect("trail", s)


if __name__ == "__main__":
    main()
