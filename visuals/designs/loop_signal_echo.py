"""signal-echo - after signal-mark's echoes (the user, 2026-12-18: "I like this aesthetic in general"; a picture of
the drifting pink/violet copies of the outlined wordmark). signal-mark itself is dropped.

The rough outlined wordmark stays in the middle the whole minute as a faint, sliced ghost, and keeps sending out
echoes: every 7.5 s a wave of pink and violet copies leaves it, drifts apart sideways (one wave left, the next right,
a little up or down), softens and fades, so two or three waves always overlap. Now and then the signal slips:
a short colour split, slices sliding further.
"""
import math

import numpy as np

from spice.ink import Canvas, blur, shift, paste_center
from spice import looks
from spice.noise import loop_value


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=1001):
        self.w, self.h, self.fps, self.n, self.seconds = w, h, fps, int(fps * seconds), seconds
        u = self.u = h / 720
        self.seed = seed
        o = looks.outlined_wordmark(int(230 * u), 4.8 * u, rough=2.2 * u, seed=seed)
        self.wm = np.zeros((h, w), np.float32)
        paste_center(self.wm, o, w / 2, h / 2)
        ys = np.nonzero(self.wm.max(axis=1) > 0.05)[0]
        top, bot = int(ys.min()), int(ys.max())
        rng = np.random.default_rng(seed)
        self.slices = [(int(rng.integers(top, bot)), int(rng.integers(4, 22) * u), int(rng.integers(1, 4)),
                        rng.uniform(0, 2 * math.pi)) for _ in range(8)]
        # the waves: start s, side (+1 right, -1 left), slant (vertical drift per horizontal), first ink
        self.waves = [(k * 7.5 + 0.5, 1 if k % 2 else -1, rng.uniform(-0.35, 0.35), k % 2) for k in range(8)]
        self.slips = (9.0, 26.5, 44.0)

    def sliced(self, m, ph, amount):
        out = m.copy()
        for y, bh, sp, p0 in self.slices:
            dx = int(amount * 26 * self.u * math.sin(2 * math.pi * sp * ph + p0))
            out[y:y + bh] = np.roll(m[y:y + bh], dx, axis=1)
        return out

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        t = i / self.fps
        rng = np.random.default_rng(1000 + i)
        cv = Canvas(w, h)
        slip = 0.0
        for t0 in self.slips:
            x = (t - t0) % self.seconds
            if x < 1.3:
                slip = math.sin(math.pi * x / 1.3)
        # the echoes, oldest first
        LIFE = 6.5
        inks = ('spark_pink', 'drom_violet')
        for t0, side, slant, first in self.waves:
            x = (t - t0) % self.seconds
            if x >= LIFE:
                continue
            e = x / LIFE                                                   # 0 born .. 1 gone
            fade = math.sin(math.pi * min(1.0, e * 6)) if e < 1 / 12 else (1 - e) ** 1.4
            for k in (1, 2, 3):
                d = (e ** 0.7) * 34 * u * k
                m = blur(shift(self.wm, side * d, slant * d), 0.8 + 2.2 * k * e)
                cv.ink(np.clip(m * 1.3, 0, 1), inks[(first + k) % 2], 0.6 * fade / k ** 0.8)
        # the ghost: faint, breathing, its slices sliding
        ga = 0.32 + 0.1 * loop_value(self.seed, ph, keys=8)
        g = self.sliced(self.wm, ph, 1.0 + 1.5 * slip)
        if slip > 0.05:
            s = 12 * u * slip * (0.6 + 0.4 * rng.random())
            cv.ink(shift(g, -s, 0), 'spark_pink', 0.7 * slip)
            cv.ink(shift(g, s, 0), 'drom_violet', 0.7 * slip)
        cv.ink(np.clip(blur(g, 3 * u) * 1.3, 0, 1), 'spark_pink', ga * 0.8)
        cv.ink(g, 'outline_white', ga)
        return cv
