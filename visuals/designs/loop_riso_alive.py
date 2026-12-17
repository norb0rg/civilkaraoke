"""riso-alive - calm filler, second round of riso-drift (the user liked it, but wanted the symbols a bit alive).

Vermilion riso crosses, stars and sigils drift up both side edges as before, but each one lives, quietly: it
breathes a little, its outline wobbles slowly like wet ink, it sways and turns, and its pale second print wanders
in and out of register on its own rhythm. Now and then one of them stirs: a small swell and a nudge of
misregistration. Three times a minute the riso wordmark is stamped into a corner and fades away speck by speck.
Third round (user, 2026-12-17): less alive, dimmer and cooler; no twinkling 4-point stars, and the ink grain holds
still instead of boiling.
"""
import math

import numpy as np

from spice.ink import smoothstep, Canvas
from spice import marks, texture
from spice.noise import LoopField, loop_value
from designs.common import Sprite, env

PALE = '#F2A898'


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=301):
        self.w, self.h, self.fps, self.n, self.seconds = w, h, fps, int(fps * seconds), seconds
        u = self.u = h / 720
        self.seed = seed
        rng = np.random.default_rng(seed)
        self.parts = []
        kinds = ['cross', 'cross', 'sigil', 'star5', 'cross', 'sigil']
        for k in range(30):
            kind = kinds[k % len(kinds)]
            s = rng.uniform(30, 78) * u
            if kind == 'cross':
                m = marks.cross(s * 1.5, rot=rng.normal(0, 0.1))
            elif kind == 'star4':
                m = marks.star4(s * 1.5, stretch=1.45)
            elif kind == 'star5':
                m = marks.star5(s * 1.3, seed=k)
            else:
                m = marks.sigil(s * 1.9, seed=seed + k)
            m = np.pad(m, int(8 * u))
            side = k % 2
            x = (rng.uniform(0.025, 0.16) if side == 0 else rng.uniform(0.84, 0.975)) * w
            self.parts.append(dict(m=m, x=x, y0=rng.uniform(0, 1), laps=int(rng.integers(1, 3)),
                                   rot0=rng.uniform(0, 2 * math.pi), spin=int(rng.integers(-1, 2)),
                                   sway=rng.uniform(4, 16) * u, ph=rng.uniform(0, 2 * math.pi),
                                   wob=LoopField(seed + 100 + k, cells=2, octaves=2, keys=6),
                                   wake=rng.uniform(0, seconds), k=k))
        wm = marks.wordmark(int(104 * u))
        self.wm = np.pad(wm, 6)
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
            m = p['m']
            hh, ww = m.shape
            amt = 1.5 * u
            dx = p['wob'].at(ph, ww, hh) * amt                               # wet ink: the outline wobbles
            dy = p['wob'].at((ph + 0.5) % 1.0, ww, hh) * amt
            m = texture.speckle(texture.warp(m, dx, dy), np.random.default_rng(self.seed + p['k']), 0.5)   # grain holds still
            y = ((p['y0'] - p['laps'] * ph) % 1.0) * (h + 2 * margin) - margin
            x = p['x'] + 0.5 * p['sway'] * math.sin(2 * math.pi * 2 * ph + p['ph'])
            rot = p['rot0'] + p['spin'] * 2 * math.pi * ph + 0.08 * math.sin(2 * math.pi * 3 * ph + p['ph'])
            sc = 1.0 + 0.03 * math.sin(2 * math.pi * 4 * ph + p['ph'])         # breathing, slow
            # stirring: a small swell and a nudge of misregistration
            xw = (t - p['wake']) % self.seconds
            jolt = 0.0
            if xw < 2.4:
                e = math.sin(math.pi * min(1.0, xw / 2.4))
                sc *= 1.0 + 0.1 * e
                jolt = 0.5 * e
            rx = 7 * u + 4 * u * loop_value(self.seed + p['k'], ph, keys=4) + 14 * u * jolt
            ry = 5 * u + 3 * u * loop_value(self.seed + 40 + p['k'], ph, keys=4) - 8 * u * jolt
            sp = Sprite(m)
            sp.stamp(main, x, y, rot, sc)
            sp.stamp(pale, x + rx, y + ry, rot, sc)
        for t0, (cx, cy) in self.stamps:
            a = env(t, t0, 0.12, 9.0, 3.5)
            if a <= 0:
                continue
            x = t - t0
            scale = 1.0 + 0.1 * max(0.0, 1 - x / 0.25)
            keep = smoothstep(1 - a - 0.08, 1 - a + 0.08, self.wm_noise)
            m = Sprite(texture.speckle(self.wm * keep, np.random.default_rng(self.seed + 7), 0.45))
            m.stamp(main, cx, cy, 0.0, scale)
            m.stamp(pale, cx + 9 * u, cy + 7 * u, 0.0, scale, alpha=0.9)
        cv = Canvas(w, h)
        cv.ink(pale, PALE, 0.3)
        cv.ink(main, 'riso_vermilion', 0.6)
        return cv
