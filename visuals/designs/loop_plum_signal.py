"""plum-signal - edgy (F Plum Smoke, after the Spice99 x Marshall video).

A dark plum haze round the edges with faint scan lines; pink light streaks fall at the sides like sparks, soft
bokeh drifts up. The rough white outlined wordmark is mostly absent, and comes through as a signal: it flickers in
with a red/violet colour split, holds with small jitters, and leaves an afterimage that blurs away; or a scan line
draws it top to bottom and wipes it again; and twice a minute everything tears sideways in slices for a moment.
"""
import math

import cv2
import numpy as np

from spice.ink import Canvas, blur, shift, smoothstep, paste_center
from spice import marks, texture, looks
from spice.noise import LoopField
from designs.common import env


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=1001):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        u = self.u = h / 720
        rng = np.random.default_rng(seed)
        self.edge = looks.edge_weight(w, h, 0.32, 1.2)
        self.haze = LoopField(seed, cells=3, octaves=2, keys=4)
        rows = np.zeros((h, w), np.float32)
        rows[::3] = 1.0
        self.scan = rows
        self.streaks = []
        for k in range(70):
            side = rng.random() < 0.8
            x = (rng.choice([rng.uniform(0, 0.3), rng.uniform(0.7, 1.0)]) if side else rng.uniform(0.3, 0.7)) * w
            self.streaks.append(dict(x=x, y0=rng.uniform(0, 1), laps=int(rng.integers(2, 6)),
                                     L=rng.uniform(40, 170) * u, wd=max(1, int(rng.uniform(1, 4.5) * u)),
                                     a=rng.uniform(0.25, 1.0) * (1.0 if side else 0.45)))
        self.bokeh = []
        for k in range(26):
            x = rng.choice([rng.uniform(0, 0.28), rng.uniform(0.72, 1.0)]) * w
            self.bokeh.append(dict(x=x, y0=rng.uniform(0, 1), r=int(rng.uniform(3, 13) * u), a=rng.uniform(0.2, 0.7),
                                   sway=rng.uniform(5, 20) * u, ph=rng.uniform(0, 6.3)))
        o = looks.outlined_wordmark(int(210 * u), 4.5 * u, rough=2.2 * u, seed=seed)
        self.wm = np.zeros((h, w), np.float32)
        paste_center(self.wm, o, w / 2, h / 2)
        # the events of one minute: (start s, kind, length s)
        self.events = [(3.0, 'flicker', 6.0), (13.5, 'scan', 6.0), (23.0, 'tear', 1.0), (30.0, 'flicker', 7.0),
                       (42.0, 'scan', 5.5), (51.0, 'tear', 1.2)]

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        t = i / self.fps
        rng = np.random.default_rng(1000 + i)
        cv = Canvas(w, h)
        hz = cv2.resize(self.haze.at(ph, w // 8, h // 8), (w, h), interpolation=cv2.INTER_CUBIC)
        cv.ink(self.edge, 'plum_night', 0.86)
        cv.ink(self.edge * np.clip(hz * 0.8 + 0.35, 0, 1), 'plum_haze', 0.55)
        cv.ink(self.scan * self.edge, 'plum_night', 0.35)
        lights = np.zeros((h, w), np.float32)
        span = h * 1.3
        for s in self.streaks:
            y = ((s['y0'] + s['laps'] * ph) % 1.0) * span - 0.15 * h
            cv2.line(lights, (int(s['x']), int(y)), (int(s['x']), int(y + s['L'])), s['a'], s['wd'], cv2.LINE_AA)
        for b in self.bokeh:
            y = ((b['y0'] - ph) % 1.0) * span - 0.15 * h
            x = b['x'] + b['sway'] * math.sin(2 * math.pi * 2 * ph + b['ph'])
            cv2.circle(lights, (int(x), int(y)), b['r'], b['a'], -1, cv2.LINE_AA)
        cv.ink(np.clip(blur(lights, 3.5 * u) * 1.5, 0, 1), 'spark_pink', 0.9)

        wm_a, split, jitter, ghost, reveal, tear = 0.0, 0.0, 0.0, 0.0, None, 0.0
        for t0, kind, dur in self.events:
            x = t - t0
            if not (0 <= x < dur):
                continue
            if kind == 'flicker':
                if x < 0.9:
                    wm_a = 1.0 if rng.random() < 0.55 else 0.0
                    split = 14 * u * rng.random()
                elif x < dur - 1.8:
                    wm_a = 1.0
                    jitter = (8 * u * (rng.random() - 0.5)) if rng.random() < 0.12 else 0.0
                    split = 3 * u if rng.random() < 0.1 else 0.0
                else:
                    ghost = (dur - x) / 1.8
            elif kind == 'scan':
                wm_a = 1.0
                if x < 1.2:
                    reveal = ('in', x / 1.2)
                elif x > dur - 1.0:
                    reveal = ('out', (x - (dur - 1.0)) / 1.0)
                if rng.random() < 0.06:
                    split = 6 * u
            elif kind == 'tear':
                tear = 1.0
                wm_a = 1.0 if rng.random() < 0.7 else 0.0
                split = 18 * u * rng.random()
        if ghost > 0:
            g = blur(self.wm, (1 - ghost) * 9 * u + 0.5)
            cv.ink(np.clip(g * 1.6, 0, 1), 'spark_pink', 0.7 * ghost)
            cv.ink(g, 'outline_white', 0.8 * ghost ** 2)
        if wm_a > 0:
            m = self.wm
            if reveal is not None:
                mode, p = reveal
                sy = int(p * h * 0.6 + h * 0.2)
                keep = (np.arange(h) < sy) if mode == 'in' else (np.arange(h) >= sy)
                m = m * keep[:, None].astype(np.float32)
                line = np.zeros((h, w), np.float32)
                line[max(0, sy - int(2 * u)):sy + int(2 * u)] = 1.0
                line *= smoothstep(0.0, 0.25, blur(self.wm, 40 * u) * 6)  # only near the wordmark
                cv.ink(blur(line, 3 * u), 'spark_pink', 0.9)
                cv.ink(line, 'outline_white')
            if jitter:
                m = shift(m, jitter, 0)
            if split:
                cv.ink(shift(m, -split, 0), 'spark_pink', 0.85 * wm_a)
                cv.ink(shift(m, split, 0), 'drom_violet', 0.85 * wm_a)
            cv.ink(m, 'outline_white', wm_a)
        if tear:
            c, a = cv.c, cv.a
            for _ in range(int(rng.integers(5, 11))):
                bh = int(rng.integers(6, 60) * u)
                y = int(rng.integers(0, h - bh))
                s = int(rng.integers(-60, 61) * u)
                c[y:y + bh] = np.roll(c[y:y + bh], s, axis=1)
                a[y:y + bh] = np.roll(a[y:y + bh], s, axis=1)
        return cv
