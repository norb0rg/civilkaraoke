"""halftone-tide - calm filler (C Duotone Club).

Two halftone screens, ultramarine and coral, rise and fall like a slow tide along the bottom edge, with a thinner
fringe at the top. The dots crawl slowly (the screens drift) and a soft swell passes through three times a minute.
Once a minute the wordmark forms out of coral dots in the top fringe and dissolves again.
"""
import math

import cv2
import numpy as np

from spice.ink import Canvas, blur
from spice import marks, texture
from spice.noise import LoopField, loop_value
from designs.common import env


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=501):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        u = self.u = h / 720
        self.seed = seed
        self.field = LoopField(seed, cells=3, octaves=2, keys=5)
        self.ys = (np.mgrid[0:h, 0:w][0].astype(np.float32) / h)
        self.xs = (np.mgrid[0:h, 0:w][1].astype(np.float32) / w)
        self.cell = 12 * u
        wm = marks.wordmark(int(150 * u))
        self.wm = np.zeros((h, w), np.float32)
        y0 = int(0.15 * h - wm.shape[0] / 2)
        x0 = int(w / 2 - wm.shape[1] / 2)
        self.wm[y0:y0 + wm.shape[0], x0:x0 + wm.shape[1]] = wm
        self.wm = blur(self.wm, 1.5 * u)

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        t = i / self.fps
        n = cv2.resize(self.field.at(ph, w // 8, h // 8), (w, h), interpolation=cv2.INTER_CUBIC)
        bottom = 0.74 + 0.04 * loop_value(self.seed + 1, ph, keys=4)
        top = 0.12 + 0.03 * loop_value(self.seed + 2, ph, keys=4)
        ys, xs = self.ys, self.xs
        v = np.clip((ys - bottom + 0.07 * n) / (1.0 - bottom), 0, 1) ** 1.4 * 0.9
        v += np.clip((top - ys + 0.04 * n) / top, 0, 1) * 0.4
        for t0 in (8.0, 28.0, 48.0):  # a swell travelling across
            a = env(t, t0, 0.0, 0.0, 9.0)
            if a > 0:
                pos = -0.15 + 1.3 * (1 - a)
                v += 0.3 * np.exp(-((xs - pos) / 0.07) ** 2) * np.clip((ys - 0.45) / 0.55, 0, 1)
        v = np.clip(v, 0, 1)
        cv = Canvas(w, h)
        offa = ((2 * ph) % 1.0, (1 * ph) % 1.0)
        offb = ((-1 * ph) % 1.0, (2 * ph) % 1.0)
        cv.ink(texture.halftone(v, self.cell, 75, offa), 'ultramarine', 0.9)
        wa = env(t, 30.0, 4.0, 12.0, 5.0)
        vb = np.clip(v * 0.9 + self.wm * 0.95 * wa, 0, 1) if wa > 0 else v * 0.9
        cv.ink(texture.halftone(vb, self.cell, 15, offb), 'klubben_coral', 0.95)
        return cv
