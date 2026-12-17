"""riso-drift - calm filler (A Riso Relic).

Vermilion risograph crosses, sparkles, stars and small sigils drift slowly up both side edges, each with a pale
misregistered second print. Three times a minute the riso wordmark is stamped into a corner, holds, and fades
away speck by speck like worn ink. The middle stays clear.
"""
import math

import numpy as np

from spice.ink import Canvas, smoothstep
from spice import marks, texture
from designs.common import Sprite, env

PALE = '#F2A898'


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=301):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        u = self.u = h / 720
        rng = np.random.default_rng(seed)
        self.parts = []
        kinds = ['cross', 'cross', 'star4', 'sigil', 'star5', 'cross', 'star4']
        for k in range(30):
            kind = kinds[k % len(kinds)]
            s = rng.uniform(28, 74) * u
            if kind == 'cross':
                m = marks.cross(s * 1.5, rot=rng.normal(0, 0.1))
            elif kind == 'star4':
                m = marks.star4(s * 1.5, stretch=1.45)
            elif kind == 'star5':
                m = marks.star5(s * 1.3, seed=k)
            else:
                m = marks.sigil(s * 1.9, seed=seed + k)
            m = texture.speckle(np.pad(m, 4), rng, 0.55)  # printed once; the specks stay with the mark
            side = k % 2
            x = (rng.uniform(0.025, 0.16) if side == 0 else rng.uniform(0.84, 0.975)) * w
            self.parts.append(dict(sp=Sprite(m), x=x, y0=rng.uniform(0, 1), laps=int(rng.integers(1, 3)),
                                   rot0=rng.uniform(0, 2 * math.pi), spin=int(rng.integers(-1, 2)),
                                   sway=rng.uniform(4, 16) * u, ph=rng.uniform(0, 2 * math.pi)))
        wm = marks.wordmark(int(104 * u))
        self.wm = np.pad(texture.speckle(wm, rng, 0.45), 6)
        self.wm_noise = rng.random(self.wm.shape, dtype=np.float32)
        ww = self.wm.shape[1]
        self.stamps = [(4.0, (0.05 * w + ww / 2, 0.88 * h)),
                       (24.0, (0.95 * w - ww / 2, 0.12 * h)),
                       (44.0, (0.95 * w - ww / 2, 0.88 * h))]

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        t = i / self.fps
        main = np.zeros((h, w), np.float32)
        pale = np.zeros((h, w), np.float32)
        margin = 90 * u
        for p in self.parts:
            y = ((p['y0'] - p['laps'] * ph) % 1.0) * (h + 2 * margin) - margin
            x = p['x'] + p['sway'] * math.sin(2 * math.pi * 2 * ph + p['ph'])
            rot = p['rot0'] + p['spin'] * 2 * math.pi * ph + 0.18 * math.sin(2 * math.pi * 3 * ph + p['ph'])
            p['sp'].stamp(main, x, y, rot)
            p['sp'].stamp(pale, x + 7 * u, y + 5 * u, rot)
        cv = Canvas(w, h)
        for t0, (cx, cy) in self.stamps:
            a = env(t, t0, 0.12, 9.0, 3.5)
            if a <= 0:
                continue
            x = t - t0
            scale = 1.0 + 0.1 * max(0.0, 1 - x / 0.25)  # a stamp pressed down
            # fade: specks open up in a fixed random order, like worn ink
            keep = smoothstep(1 - a - 0.08, 1 - a + 0.08, self.wm_noise)
            m = Sprite(self.wm * keep)
            m.stamp(main, cx, cy, 0.0, scale)
            m.stamp(pale, cx + 9 * u, cy + 7 * u, 0.0, scale, alpha=0.9)
        cv.ink(pale, PALE, 0.5)
        cv.ink(main, 'riso_vermilion', 0.95)
        return cv
