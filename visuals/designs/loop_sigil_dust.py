"""sigil-dust - calm filler (B Liquid Sigil).

Generated toner-black sigils with red halos float like slow dust in the outer part of the picture, in three depths
(small and soft far away, big and sharp near). Their toner edge "boils" a little (new stipple every few frames, like
stop-motion), they sway and turn slowly. The wordmark rises in at the bottom for a while once a minute.
"""
import math

import numpy as np

from spice.ink import Canvas, blur, grow
from spice import marks, texture
from designs.common import Sprite, env, ring_positions

VARIANTS = 3  # stipple versions per sigil, cycled for the boiling edge


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=401):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        u = self.u = h / 720
        rng = np.random.default_rng(seed)
        self.layers = []
        spec = [('far', 7, (40, 70), 0.5, 2.2 * u), ('mid', 7, (70, 115), 0.85, 0), ('near', 4, (115, 170), 1.0, 0)]
        k = 0
        for name, count, (s0, s1), alpha, soft in spec:
            items = []
            for (x, y) in ring_positions(rng, count, w, h, inner=0.68):
                s = rng.uniform(s0, s1) * u
                m = np.pad(marks.sigil(s, seed + k), int(10 * u))
                k += 1
                core = [texture.stipple(m, 1.6 * u, rng) for _ in range(VARIANTS)]
                halo = [texture.stipple(grow(m, 5 * u), 3.0 * u, rng) for _ in range(VARIANTS)]
                if soft:
                    core = [blur(c, soft) for c in core]
                    halo = [blur(c, soft) for c in halo]
                amp = (0.35 + 0.65 * s / (170 * u)) * 60 * u
                items.append(dict(core=[Sprite(c) for c in core], halo=[Sprite(c) for c in halo], x=x, y=y,
                                  ax=rng.uniform(0.4, 1.0) * amp, ay=rng.uniform(0.4, 1.0) * amp,
                                  kx=int(rng.integers(1, 3)), ky=int(rng.integers(1, 3)),
                                  px=rng.uniform(0, 6.3), py=rng.uniform(0, 6.3), rot0=rng.uniform(-0.5, 0.5),
                                  spin=int(rng.choice([0, 0, 1, -1])), pr=rng.uniform(0, 6.3)))
            self.layers.append((alpha, items))
        wm = np.pad(marks.wordmark(int(84 * u)), int(10 * u))
        self.wm_core = [Sprite(texture.stipple(wm, 1.4 * u, rng)) for _ in range(VARIANTS)]
        self.wm_halo = [Sprite(texture.stipple(grow(wm, 4 * u), 2.5 * u, rng)) for _ in range(VARIANTS)]

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        t = i / self.fps
        v = (i // 3) % VARIANTS
        cv = Canvas(w, h)
        for alpha, items in self.layers:
            black = np.zeros((h, w), np.float32)
            red = np.zeros((h, w), np.float32)
            for it in items:
                x = it['x'] + it['ax'] * math.sin(2 * math.pi * it['kx'] * ph + it['px'])
                y = it['y'] + it['ay'] * math.sin(2 * math.pi * it['ky'] * ph + it['py'])
                rot = it['rot0'] + it['spin'] * 2 * math.pi * ph + 0.3 * math.sin(2 * math.pi * ph + it['pr'])
                it['halo'][v].stamp(red, x, y, rot)
                it['core'][v].stamp(black, x, y, rot)
            cv.ink(red, 'premiere_red', alpha)
            cv.ink(black, 'toner_black', alpha)
        a = env(t, 20.0, 2.5, 14.0, 3.5)
        if a > 0:
            black = np.zeros((h, w), np.float32)
            red = np.zeros((h, w), np.float32)
            y = h * 0.9 + (1 - a) * 30 * u
            self.wm_halo[v].stamp(red, w / 2, y, 0, 1, a)
            self.wm_core[v].stamp(black, w / 2, y, 0, 1, a)
            cv.ink(red, 'premiere_red')
            cv.ink(black, 'toner_black')
        return cv
