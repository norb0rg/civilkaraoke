"""globe-grid - sharp and clear (C Duotone Club).

A big coral wire-frame globe, half off the right edge, turns once a minute (the Klubben 12.12 fisheye grid).
Five black stars with mauve shadows orbit it, passing behind (dimmer, smaller) and in front. A white scan line
sweeps down the globe three times a minute. A halftone patch breathes in the bottom-left corner; the wordmark
sits top left in ultramarine with a coral offset print. All crisp, no grain.
"""
import math

import cv2
import numpy as np

from spice.ink import Canvas, shift, blur, smoothstep, paste_center
from spice import marks, texture
from spice.noise import loop_value
from designs.common import Sprite


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=701):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        u = self.u = h / 720
        self.seed = seed
        self.G = int(1.0 * h)
        self.gx, self.gy = 0.9 * w, 0.56 * h
        rng = np.random.default_rng(seed)
        self.stars = []
        for k in range(5):
            s = rng.uniform(64, 104) * u
            self.stars.append(dict(sp=Sprite(np.pad(marks.star5(s, seed=k + 3), 6)), a0=k * 2 * math.pi / 5 + rng.normal(0, 0.3),
                                   rx=self.G * rng.uniform(0.55, 0.68), ry=self.G * rng.uniform(0.12, 0.2),
                                   tilt=rng.uniform(-0.35, 0.1), dirn=1 if k % 2 == 0 else -1, spin=int(rng.choice([-2, -1, 1, 2]))))
        ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
        self.corner = np.clip(1 - np.hypot(xs / w, (ys - h) / h * 0.8) / 0.42, 0, 1) ** 1.1
        self.ys = ys
        wm = marks.wordmark(int(78 * u))
        self.wm = np.zeros((h, w), np.float32)
        paste_center(self.wm, wm, 0.05 * w + wm.shape[1] / 2, 0.08 * h)

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        cv = Canvas(w, h)
        # breathing halftone corner
        k = 0.85 + 0.15 * loop_value(self.seed, ph, keys=4)
        v = np.clip(self.corner * k, 0, 1)
        cv.ink(texture.halftone(v, 11 * u, 75, ((1 * ph) % 1, 0)), 'ultramarine', 0.9)
        cv.ink(texture.halftone(v * 0.85, 11 * u, 15, (0.3, (2 * ph) % 1)), 'klubben_coral', 0.95)
        rot = 2 * math.pi * ph
        g = np.zeros((h, w), np.float32)
        paste_center(g, marks.globe(self.G, rot=rot, tilt=0.3, lats=10, lons=16, line=2.0 * u), self.gx, self.gy)
        # stars: behind the globe first
        front = np.zeros((h, w), np.float32)
        back = np.zeros((h, w), np.float32)
        for s in self.stars:
            a = s['a0'] + s['dirn'] * 2 * math.pi * ph
            x = s['rx'] * math.cos(a)
            y = s['ry'] * math.sin(a)
            ct, st = math.cos(s['tilt']), math.sin(s['tilt'])
            px, py = self.gx + x * ct - y * st, self.gy + x * st + y * ct
            z = math.sin(a)
            scale = 0.75 + 0.3 * z
            s['sp'].stamp(front if z > 0 else back, px, py, s['spin'] * (2 * math.pi / 5) * ph, scale)  # whole fifths: seamless
        cv.ink(back, "toner_black", 0.6)
        cv.ink(g, 'klubben_coral', 0.95)
        # scan line sweeping down the globe, three times a minute
        sy = ((3 * ph) % 1.0) * (self.G * 1.2) + self.gy - self.G * 0.6
        band = np.exp(-((self.ys - sy) / (5 * u)) ** 2)
        cv.ink(g * band, 'outline_white', 0.95)
        cv.ink(shift(front, 7 * u, 6 * u), 'mauve', 0.9)
        cv.ink(front, 'toner_black')
        cv.ink(shift(self.wm, 5 * u, 4 * u), 'klubben_coral', 0.95)
        cv.ink(self.wm, 'ultramarine')
        return cv
