"""liquid-flood - round 3 of the liquid (the user wanted it liquid but dim, and over more of the screen; same grey
and red as liquid-veil).

A faint wet layer of red and warm grey covers the whole picture and keeps flowing and folding into itself. Large
slow openings drift through it, so the room shows clearly in some places and through a thin film in others. Glossy
light runs along the ridges of the red. The middle is kept a little thinner so the people in front stay clear.
"""
import math

import cv2
import numpy as np

from spice.ink import Canvas, blur, smoothstep
from spice import texture
from spice.noise import LoopField


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=931):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        self.u = h / 720
        self.fa = LoopField(seed, cells=2.2, octaves=3, keys=8)
        self.fx = LoopField(seed + 1, cells=1.4, octaves=2, keys=6)
        self.fy = LoopField(seed + 2, cells=1.4, octaves=2, keys=6)
        self.fc = LoopField(seed + 3, cells=1.2, octaves=2, keys=4)     # where the openings are
        self.fd = LoopField(seed + 4, cells=5.0, octaves=2, keys=10)
        ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.hypot((xs - w / 2) / (w / 2), (ys - h / 2) / (h / 2))
        self.middle = 0.55 + 0.45 * smoothstep(0.15, 0.8, d)             # thinner in the middle

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        lw, lh = w // 2, h // 2
        a = self.fa.at(ph, lw, lh)
        bx = self.fx.at(ph, lw, lh)
        by = self.fy.at(ph, lw, lh)
        f = texture.warp(a, bx * lw * 0.28, by * lw * 0.28, border=cv2.BORDER_REFLECT)
        f = texture.warp(f, by * lw * 0.1, -bx * lw * 0.1, border=cv2.BORDER_REFLECT)
        f = f + 0.25 * self.fd.at(ph, lw, lh)                                    # finer ripples on the big flow
        field = blur(cv2.resize(np.clip(f * 0.5 + 0.5, 0, 1), (w, h), interpolation=cv2.INTER_CUBIC), 1.5 * u)
        cover = cv2.resize(self.fc.at(ph, w // 8, h // 8), (w, h), interpolation=cv2.INTER_CUBIC)
        cover = (0.55 + 0.45 * smoothstep(-0.6, 0.3, cover)) * self.middle
        red_m = smoothstep(0.44, 0.64, field)
        grey_m = 0.45 + 0.55 * np.clip(1.0 - np.abs(field - 0.38) * 2.0, 0, 1)   # a thin film everywhere
        ridge = np.clip((blur(field, 1.5 * u) - blur(field, 7 * u)) * 18, 0, 1)
        cv = Canvas(w, h)
        cv.ink(cover * grey_m, 'fog_grey', 0.24)
        cv.ink(cover * red_m, 'premiere_red', 0.36)
        cv.ink(cover * red_m * ridge, '#FFD9DF', 0.4)
        return cv
