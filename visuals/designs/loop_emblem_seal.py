"""emblem-seal - sharp and clear (badge, after the FREE ENTRANCE rings).

A corner seal, bottom right: the S99 emblem inside a ring of text that turns once a minute, four sparkles circling
the other way and twinkling. The emblem breathes a little and flips over like a coin three times a minute.
Crisp vermilion and black, made to sit in a corner for hours. The emblem's open loops (inside the 9s and the S)
are filled black, like the emblem, so the video never shows through them (user, 2026-12-17: first vermilion, then
"black, not red"). The ring now says only SPICE 99 (no FOREVER). For now it is used as a still: stills.py emblem-seal.
"""
import math

import cv2
import numpy as np

from spice.ink import Canvas, grow, paste_center
from spice import marks
from designs.common import Sprite, ease


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=801):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        u = self.u = h / 720
        self.S = int(260 * u)
        self.cx, self.cy = w - 40 * u - self.S / 2, h - 36 * u - self.S / 2
        self.ring = Sprite(marks.circle_text(self.S, 'SPICE 99 • SPICE 99 • SPICE 99 • SPICE 99 • ', 'condensed',
                                             29 * u, self.S * 0.4))
        self.em = marks.emblem(int(108 * u))
        self.em_halo = grow(np.pad(self.em, int(6 * u)), 3 * u)
        self.em = np.pad(self.em, int(6 * u))
        # the emblem's open loops filled black, inside its vermilion rim: the holes the halo encloses
        solid = (self.em_halo > 0.5).astype(np.uint8)
        cs, _ = cv2.findContours(solid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        fill = np.zeros(self.em.shape, np.uint8)
        cv2.drawContours(fill, cs, -1, 1, -1)
        holes = cv2.GaussianBlur((fill & (1 - solid)).astype(np.float32), (0, 0), 0.8)
        self.em = np.maximum(self.em, holes)
        self.em_halo = np.maximum(self.em_halo, holes)
        self.star = Sprite(np.pad(marks.star4(30 * u, stretch=1.35), 4))

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        t = i / self.fps
        ring = np.zeros((h, w), np.float32)
        self.ring.stamp(ring, self.cx, self.cy, -2 * math.pi * ph)
        stars = np.zeros((h, w), np.float32)
        for k in range(4):
            a = k * math.pi / 2 + 2 * math.pi * ph * 2 + 0.4
            tw = 0.55 + 0.45 * abs(math.sin(2 * math.pi * 3 * ph + k * 1.3))
            self.star.stamp(stars, self.cx + self.S * 0.6 * math.cos(a), self.cy + self.S * 0.6 * math.sin(a),
                            0.0, tw)
        # emblem: breathing, and a coin flip three times a minute
        sx = 1.0
        for t0 in (10.0, 30.0, 50.0):
            x = t - t0
            if 0 <= x < 0.9:
                sx = math.cos(2 * math.pi * ease(x / 0.9))
        breath = 1.0 + 0.025 * math.sin(2 * math.pi * 4 * ph)
        em = np.zeros((h, w), np.float32)
        halo = np.zeros((h, w), np.float32)
        for src, dst in ((self.em, em), (self.em_halo, halo)):
            hh, ww = src.shape
            nw = max(1, int(round(ww * abs(sx) * breath)))
            nh = max(1, int(round(hh * breath)))
            r = cv2.resize(src, (nw, nh), interpolation=cv2.INTER_AREA if nw < ww else cv2.INTER_LINEAR)
            if sx < 0:
                r = r[:, ::-1]
            paste_center(dst, r, self.cx, self.cy)
        cv = Canvas(w, h)
        cv.ink(ring, 'riso_vermilion')
        cv.ink(stars, 'riso_vermilion')
        cv.ink(halo, 'riso_vermilion')
        cv.ink(em, 'toner_black')
        return cv
