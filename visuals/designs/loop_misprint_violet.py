"""misprint-violet - misprint-stars without the stars, in other colours (the user, 2026-12-18: "drop the star and
use different colours, like some purple in it as well").

The big riso wordmark printed in three inks out of register: red on top, a violet print drifting slowly under it
one way and a faint pink one the other way. Purple also moves through the red itself: a slow violet cloud passes
over the letters, so parts of them turn plum and back. The ink boils (specks change every few frames), and twice
a minute a glint sweeps across.
"""
import math

import cv2
import numpy as np

from spice.ink import Canvas, shift, paste_center, smoothstep
from spice import marks, texture
from spice.noise import loop_value, LoopField
from designs.common import env


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=91):
        self.w, self.h, self.fps, self.n, self.seconds = w, h, fps, int(fps * seconds), seconds
        u = self.u = h / 720
        self.seed = seed
        wm = marks.wordmark(int(0.6 * w / 3.03))
        self.wm = np.zeros((h, w), np.float32)
        paste_center(self.wm, wm, 0.5 * w, 0.5 * h)
        ys, xs = np.nonzero(self.wm > 0.5)
        self.box = (xs.min(), xs.max(), ys.min(), ys.max())
        self.cloud = LoopField(seed + 5, cells=2.5, octaves=2, keys=4)
        self.sweeps = (11.0, 41.0)

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        t = i / self.fps
        boil = np.random.default_rng(self.seed + i // 3)
        dx = 11 * u + 7 * u * loop_value(self.seed + 1, ph, keys=6)       # the violet print drifting
        dy = 8 * u + 5 * u * loop_value(self.seed + 2, ph, keys=6)
        px = -6 * u + 4 * u * loop_value(self.seed + 3, ph, keys=5)       # the pink one, the other way
        py = -4 * u + 3 * u * loop_value(self.seed + 4, ph, keys=5)
        cv = Canvas(w, h)
        x0, x1, y0, y1 = self.box
        pad = int(40 * u)
        sl = (slice(max(0, y0 - pad), y1 + pad), slice(max(0, x0 - pad), x1 + pad))
        m = np.zeros((h, w), np.float32)
        m[sl] = texture.speckle(self.wm[sl], boil, 0.4)
        cv.ink(texture.speckle(shift(m, dx, dy), boil, 0.25), 'drom_violet', 0.9)
        cv.ink(texture.speckle(shift(m, px, py), boil, 0.5), 'spark_pink', 0.5)
        cv.ink(m, 'wordmark_red', 0.95)
        cloud = cv2.resize(self.cloud.at(ph, w // 8, h // 8), (w, h), interpolation=cv2.INTER_CUBIC)
        cv.ink(m * smoothstep(0.05, 0.6, cloud), '#7A1FA8', 0.75)            # plum passing through the red
        for t0 in self.sweeps:
            e = env(t, t0, 0.0, 0.0, 1.6)
            if e > 0:
                pos = x0 - 120 * u + (1 - e) * (x1 - x0 + 240 * u)
                xs = np.arange(w, dtype=np.float32)[None, :]
                ys = np.arange(h, dtype=np.float32)[:, None]
                band = np.exp(-(((xs - pos) + (ys - h / 2) * 0.45) / (26 * u)) ** 2)
                cv.ink(band * self.wm, 'outline_white', 0.7 * math.sin(math.pi * e))
        return cv
