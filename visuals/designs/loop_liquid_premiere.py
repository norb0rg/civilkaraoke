"""liquid-premiere - mysterious (B Liquid Sigil, after the Grand Premiere poster).

Red and warm-grey liquid flows slowly round the borders, its inner edge breathing in and out. Black toner sigils
grow out of the liquid one after another, linger, then melt: they sink, run and break up into dots.
Twice a minute the wordmark surfaces in the lower part of the picture: first melted and warped by the flow,
then sharp for a few seconds, then it melts back.
"""
import math

import cv2
import numpy as np

from spice.ink import Canvas, blur, grow, smoothstep, paste_center
from spice import marks, texture, looks
from spice.noise import LoopField
from designs.common import env, ring_positions


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=901):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        self.seconds = seconds
        u = self.u = h / 720
        rng = np.random.default_rng(seed)
        self.rng = rng
        self.fa = LoopField(seed, cells=2.2, octaves=3, keys=5)
        self.fx = LoopField(seed + 1, cells=2.0, octaves=2, keys=4)
        self.fy = LoopField(seed + 2, cells=2.0, octaves=2, keys=4)
        self.fe = LoopField(seed + 3, cells=3.0, octaves=2, keys=4)
        self.ys, self.xs = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.sqrt(((self.xs - w / 2) / (w / 2)) ** 2 + ((self.ys - h / 2) / (h / 2)) ** 2)
        self.d = d
        # sigils: each grows, lingers and melts at its own time
        self.sigils = []
        pts = ring_positions(rng, 7, w, h, inner=0.8)
        kinds = ['cross', 'spiral', 'sym', 'cross', 'thorn', 'sym', 'spiral']
        for k, (x, y) in enumerate(pts):
            s = rng.uniform(130, 210) * u
            m = np.pad(marks.sigil(s, seed + 10 * k, kinds[k]), int(30 * u))
            soft = blur(m, s * 0.035)
            soft = soft / max(1e-3, soft.max())
            self.sigils.append(dict(m=m, soft=soft, x=x, y=y, t0=k * seconds / 7 + rng.uniform(0, 3),
                                    hold=rng.uniform(6, 11)))
        self.wm = np.zeros((h, w), np.float32)
        paste_center(self.wm, marks.wordmark(int(0.2 * h)), w / 2, 0.73 * h)
        self.wm_times = (12.0, 42.0)

    def sigil_mask(self, sg, t):
        """Grow (3 s), linger, melt (4 s). Returns mask and how far it has melted (0..1)."""
        x = (t - sg['t0']) % self.seconds
        grow_t, melt_t = 3.0, 4.0
        if x < grow_t:
            g, melt = x / grow_t, 0.0
        elif x < grow_t + sg['hold']:
            g, melt = 1.0, 0.0
        elif x < grow_t + sg['hold'] + melt_t:
            g, melt = 1.0, (x - grow_t - sg['hold']) / melt_t
        else:
            return None, 0
        level = 0.95 - 0.6 * (g ** 0.7) + 0.6 * melt ** 1.3
        m = smoothstep(level - 0.05, level + 0.05, sg['soft']) * sg['m'] if melt == 0 else \
            smoothstep(level - 0.08, level + 0.08, sg['soft'])
        return m, melt

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        t = i / self.fps
        lw, lh = w // 2, h // 2
        a = self.fa.at(ph, lw, lh)
        bx = self.fx.at(ph, lw, lh)
        by = self.fy.at(ph, lw, lh)
        f = texture.warp(a, bx * lw * 0.16, by * lw * 0.16, border=cv2.BORDER_REFLECT)
        field = cv2.resize(np.clip(f * 0.5 + 0.5, 0, 1), (w, h), interpolation=cv2.INTER_CUBIC)
        en = cv2.resize(self.fe.at(ph, w // 8, h // 8), (w, h), interpolation=cv2.INTER_CUBIC)
        inner = 0.8 + 0.05 * math.sin(2 * math.pi * ph)
        edge = smoothstep(inner, inner + 0.25, self.d + en * 0.22)
        cv = Canvas(w, h)
        looks.liquid_layer(cv, field, edge, self.rng, level=0.63, opacity=0.88)
        # sigils (stipple renewed every other frame: a slow boil)
        rng = np.random.default_rng(i // 2)
        black = np.zeros((h, w), np.float32)
        for sg in self.sigils:
            m, melt = self.sigil_mask(sg, t)
            if m is None:
                continue
            if melt > 0:
                drip = int(melt ** 1.5 * 40 * u)
                m = np.maximum(m, np.roll(m, drip, axis=0) * 0.85 * (1 - melt))
                m = texture.stipple(m, 1.5 * u + 6 * u * melt, rng, density=1 - 0.5 * melt, core=0.55 + 0.3 * melt)
            paste_center(black, m, sg['x'], sg['y'])
        # wordmark surfacing from the liquid
        for t0 in self.wm_times:
            e = env(t, t0, 3.0, 4.0, 3.0)
            if e > 0:
                amt = (1 - e) * 26 * u
                dx = cv2.resize(bx, (w, h)) * amt
                dy = cv2.resize(by, (w, h)) * amt
                wm = texture.warp(self.wm, dx, dy) * min(1.0, e * 1.6)
                black = np.maximum(black, wm)
        looks.toner_mark(cv, black, rng, halo_px=7 * u, spread=1.8 * u)
        return cv
