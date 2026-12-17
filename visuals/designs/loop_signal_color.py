"""signal-color - signal-mark with only its colour moments, and longer (user, 2026-12-17: of the four phases they
liked only the ones with colour).

The rough white outlined wordmark in the middle, on nothing. Twice a minute it flickers in with the pink/violet colour
split and stays about 20 seconds: the split breathes slowly open and closed, now and then it jumps wide for a moment,
and a soft pink bloom lies round the letters. Then it flickers out and leaves echoes, pink and violet copies drifting
apart and fading. In between, only a faint pink and violet ghost of it is left.
"""
import math

import numpy as np

from spice.ink import Canvas, blur, shift, paste_center
from spice import looks
from spice.noise import loop_value


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=1011):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        u = self.u = h / 720
        self.seed = seed
        o = looks.outlined_wordmark(int(230 * u), 4.8 * u, rough=2.2 * u, seed=1001)    # the same mark as signal-mark
        self.wm = np.zeros((h, w), np.float32)
        paste_center(self.wm, o, w / 2, h / 2)
        self.events = [(4.0, 21.0), (34.0, 20.0)]                 # (start s, length s)

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        t = i / self.fps
        rng = np.random.default_rng(2000 + i)
        cv = Canvas(w, h)
        wm_a, split, echo, lift = 0.0, 0.0, 0.0, 0.0
        for t0, dur in self.events:
            x = t - t0
            if dur <= x < dur + 4.0:
                echo = max(echo, 1 - (x - dur) / 4.0)
            if not (0 <= x < dur):
                continue
            if x < 1.2:                                            # flickering in
                wm_a = 1.0 if rng.random() < 0.55 else 0.15
                split = 16 * u * rng.random()
            elif x > dur - 1.0:                                    # flickering out
                wm_a = 1.0 if rng.random() < 0.45 else 0.1
                split = 20 * u * rng.random()
            else:                                                  # holding: the split breathes, sometimes jumps
                wm_a = 1.0
                breathe = 0.5 - 0.5 * math.cos(2 * math.pi * (x - 1.2) / 6.5)
                split = (2 + 9 * breathe) * u
                if rng.random() < 0.04:
                    split = 22 * u * (0.5 + rng.random())
                lift = (rng.random() - 0.5) * 6 * u if rng.random() < 0.06 else 0.0
        # a faint ghost, in colour only
        ghost = (0.16 + 0.06 * loop_value(self.seed, ph, keys=6)) * (1 - wm_a)
        if ghost > 0.01:
            d = (5 + 3 * loop_value(self.seed + 1, ph, keys=5)) * u
            cv.ink(blur(shift(self.wm, -d, 0), 1.5 * u), 'spark_pink', ghost)
            cv.ink(blur(shift(self.wm, d, 0), 1.5 * u), 'drom_violet', ghost)
        if echo > 0:
            for k, ink in ((1, 'spark_pink'), (2, 'drom_violet'), (3, 'spark_pink'), (4, 'drom_violet')):
                d = (1 - echo) * 34 * u * k
                cv.ink(blur(shift(self.wm, d * (1 if k % 2 else -1), d * 0.25), 1 + 2 * k * (1 - echo)), ink,
                       0.6 * echo / k ** 0.8)
        if wm_a > 0:
            m = shift(self.wm, lift, 0) if lift else self.wm
            cv.ink(np.clip(blur(m, 6 * u) * 1.3, 0, 1), 'spark_pink', 0.3 * wm_a)        # bloom
            cv.ink(shift(m, -split, 0), 'spark_pink', 0.85 * wm_a)
            cv.ink(shift(m, split, 0), 'drom_violet', 0.85 * wm_a)
            cv.ink(m, 'outline_white', wm_a)
        return cv
