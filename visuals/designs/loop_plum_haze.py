"""plum-haze - plum-signal again (round 1), now about its colours (the user, 2026-12-18: "make it about pink/violet
and the plum haze instead").

The plum haze is the piece: dark plum smoke round the edges and reaching in, with slow clouds of violet and pink
light moving through it, and faint scan lines. Pink and violet light streaks fall at the sides, soft bokeh in both
colours drifts up. The wordmark has no white any more: it comes through only twice a minute, as a pink and a violet
copy that slide into register, glow in the haze and leave an afterimage; twice a minute everything tears sideways.
"""
import math

import cv2
import numpy as np

from spice.ink import Canvas, blur, shift, smoothstep, paste_center
from spice import looks
from spice.noise import LoopField


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=1001):
        self.w, self.h, self.fps, self.n, self.seconds = w, h, fps, int(fps * seconds), seconds
        u = self.u = h / 720
        rng = np.random.default_rng(seed)
        self.edge = looks.edge_weight(w, h, 0.42, 1.0)
        self.haze = LoopField(seed, cells=3, octaves=2, keys=4)
        self.violet = LoopField(seed + 7, cells=2, octaves=2, keys=3)
        self.pink = LoopField(seed + 8, cells=2.5, octaves=2, keys=3)
        rows = np.zeros((h, w), np.float32)
        rows[::3] = 1.0
        self.scan = rows
        self.streaks = []
        for k in range(70):
            side = rng.random() < 0.8
            x = (rng.choice([rng.uniform(0, 0.3), rng.uniform(0.7, 1.0)]) if side else rng.uniform(0.3, 0.7)) * w
            self.streaks.append(dict(x=x, y0=rng.uniform(0, 1), laps=int(rng.integers(2, 6)),
                                     L=rng.uniform(40, 170) * u, wd=max(1, int(rng.uniform(1, 4.5) * u)),
                                     a=rng.uniform(0.25, 1.0) * (1.0 if side else 0.45), violet=rng.random() < 0.4))
        self.bokeh = []
        for k in range(30):
            x = rng.choice([rng.uniform(0, 0.28), rng.uniform(0.72, 1.0)]) * w
            self.bokeh.append(dict(x=x, y0=rng.uniform(0, 1), r=int(rng.uniform(3, 13) * u), a=rng.uniform(0.2, 0.7),
                                   sway=rng.uniform(5, 20) * u, ph=rng.uniform(0, 6.3), violet=rng.random() < 0.5))
        o = looks.outlined_wordmark(int(210 * u), 4.5 * u, rough=2.2 * u, seed=seed)
        self.wm = np.zeros((h, w), np.float32)
        paste_center(self.wm, o, w / 2, h / 2)
        self.comes = (4.0, 34.0)          # the wordmark comes through, 8 s each
        self.tears = (23.0, 51.0)

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        t = i / self.fps
        rng = np.random.default_rng(1000 + i)
        cv = Canvas(w, h)
        small = lambda f: cv2.resize(f.at(ph, w // 8, h // 8), (w, h), interpolation=cv2.INTER_CUBIC)
        hz, vi, pk = small(self.haze), small(self.violet), small(self.pink)
        reach = np.clip(self.edge * (0.75 + 0.5 * hz), 0, 1)                # the smoke reaches in and pulls back
        cv.ink(reach, 'plum_night', 0.8)
        cv.ink(reach * np.clip(hz * 0.8 + 0.4, 0, 1), 'plum_haze', 0.7)
        cv.ink(reach * smoothstep(0.0, 0.7, vi), 'drom_violet', 0.32)
        cv.ink(reach * smoothstep(0.1, 0.8, pk), 'spark_pink', 0.16)
        cv.ink(self.scan * reach, 'plum_night', 0.3)
        pink_l, violet_l = np.zeros((h, w), np.float32), np.zeros((h, w), np.float32)
        span = h * 1.3
        for s in self.streaks:
            y = ((s['y0'] + s['laps'] * ph) % 1.0) * span - 0.15 * h
            cv2.line(violet_l if s['violet'] else pink_l, (int(s['x']), int(y)), (int(s['x']), int(y + s['L'])),
                     s['a'], s['wd'], cv2.LINE_AA)
        for b in self.bokeh:
            y = ((b['y0'] - ph) % 1.0) * span - 0.15 * h
            x = b['x'] + b['sway'] * math.sin(2 * math.pi * 2 * ph + b['ph'])
            cv2.circle(violet_l if b['violet'] else pink_l, (int(x), int(y)), b['r'], b['a'], -1, cv2.LINE_AA)
        cv.ink(np.clip(blur(violet_l, 3.5 * u) * 1.6, 0, 1), '#8A63FF', 0.85)
        cv.ink(np.clip(blur(pink_l, 3.5 * u) * 1.5, 0, 1), 'spark_pink', 0.9)
        # the wordmark: a pink and a violet copy sliding into register, then the afterimage
        for t0 in self.comes:
            x = (t - t0) % self.seconds
            if x >= 8.0:
                continue
            if x < 1.6:
                p = x / 1.6
                a = (1.0 if rng.random() < 0.3 + 0.7 * p else 0.25) * p
                d = (1 - p) ** 2 * 40 * u
            elif x < 6.0:
                a, d = 1.0, (3 * u if rng.random() < 0.08 else 0.0) + 2.5 * u
            else:
                a, d = (8.0 - x) / 2.0, 2.5 * u + (x - 6.0) * 10 * u
            m = blur(self.wm, 0.6 + (max(0.0, x - 6.0)) * 3 * u)
            cv.ink(np.clip(blur(self.wm, 10 * u) * 2.5, 0, 1), 'drom_violet', 0.35 * a)       # its glow in the haze
            cv.ink(np.clip(shift(m, -d, 0) * 1.3, 0, 1), 'spark_pink', 0.9 * a)
            cv.ink(np.clip(shift(m, d, 0) * 1.3, 0, 1), '#8A63FF', 0.9 * a)
        for t0 in self.tears:
            if 0 <= t - t0 < 1.1:
                c, al = cv.c, cv.a
                for _ in range(int(rng.integers(5, 11))):
                    bh = int(rng.integers(6, 60) * u)
                    y = int(rng.integers(0, h - bh))
                    s = int(rng.integers(-60, 61) * u)
                    c[y:y + bh] = np.roll(c[y:y + bh], s, axis=1)
                    al[y:y + bh] = np.roll(al[y:y + bh], s, axis=1)
        return cv
