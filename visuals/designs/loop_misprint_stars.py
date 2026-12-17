"""misprint-stars - title card, second round of misprint-title (the user liked it, but not its stars).

The big red wordmark with its hot-pink misprint, alive: the second print drifts slowly in and out of register and
the ink boils (specks change every few frames). Twice a minute a glint of light sweeps across the letters.
The stars are new: riso sparkles, each a long thin four-point ray cross with a small diagonal glint, printed in
white with a pink misprint of their own. They are born at the edges of the letters, open, turn a little and close
again, one after another, never all at once.
"""
import math

import cairo
import numpy as np

from spice.ink import Canvas, blur, shift, paste_center
from spice import marks, texture
from spice.noise import loop_value
from designs.common import Sprite, env


def sparkle(S):
    """A long thin four-point ray cross with a short diagonal cross behind it."""
    def fn(c):
        cx = cy = S / 2
        for k, (L, wd) in enumerate(((0.49, 0.035), (0.3, 0.02))):
            rot = 0.0 if k == 0 else math.pi / 4
            for a in range(4):
                ang = rot + a * math.pi / 2
                ux, uy = math.cos(ang), math.sin(ang)
                px, py = -uy, ux
                c.move_to(cx + px * S * wd, cy + py * S * wd)
                c.curve_to(cx + ux * S * L * 0.3 + px * S * wd * 0.4, cy + uy * S * L * 0.3 + py * S * wd * 0.4,
                           cx + ux * S * L * 0.8, cy + uy * S * L * 0.8, cx + ux * S * L, cy + uy * S * L)
                c.curve_to(cx + ux * S * L * 0.8, cy + uy * S * L * 0.8,
                           cx + ux * S * L * 0.3 - px * S * wd * 0.4, cy + uy * S * L * 0.3 - py * S * wd * 0.4,
                           cx - px * S * wd, cy - py * S * wd)
                c.close_path()
            c.set_fill_rule(cairo.FILL_RULE_WINDING)
            c.fill()
        c.arc(cx, cy, S * 0.05, 0, 2 * math.pi)
        c.fill()
    return marks.draw(int(S), int(S), fn)


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=91):
        self.w, self.h, self.fps, self.n, self.seconds = w, h, fps, int(fps * seconds), seconds
        u = self.u = h / 720
        self.seed = seed
        rng = np.random.default_rng(seed)
        wm = marks.wordmark(int(0.6 * w / 3.03))
        self.wm = np.zeros((h, w), np.float32)
        paste_center(self.wm, wm, 0.5 * w, 0.5 * h)
        ys, xs = np.nonzero(self.wm > 0.5)
        self.box = (xs.min(), xs.max(), ys.min(), ys.max())
        # stars: born on the letters' edges, each living a few seconds at its own time
        edge = (self.wm > 0.5) & (blur(self.wm, 3 * u) < 0.9)
        ey, ex = np.nonzero(edge)
        self.stars = []
        sizes = [230, 130, 180, 110, 260, 150, 120, 200, 100, 170, 220, 125, 190, 140, 240, 115, 160, 210]
        for k, s in enumerate(sizes):
            j = int(rng.integers(len(ex)))
            self.stars.append(dict(sp=Sprite(np.pad(sparkle(s * u), 4)), x=float(ex[j]), y=float(ey[j]),
                                   t0=k * seconds / len(sizes) + rng.uniform(0, 2), life=rng.uniform(3.5, 6.0),
                                   turn=rng.uniform(-0.6, 0.6)))
        self.sweeps = (11.0, 41.0)

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        t = i / self.fps
        boil = np.random.default_rng(self.seed + i // 3)
        dx = 10 * u + 7 * u * loop_value(self.seed + 1, ph, keys=6)       # the misprint drifting
        dy = 7 * u + 5 * u * loop_value(self.seed + 2, ph, keys=6)
        cv = Canvas(w, h)
        x0, x1, y0, y1 = self.box
        pad = int(40 * u)
        sl = (slice(max(0, y0 - pad), y1 + pad), slice(max(0, x0 - pad), x1 + pad))
        m = np.zeros((h, w), np.float32)
        m[sl] = texture.speckle(self.wm[sl], boil, 0.4)
        cv.ink(texture.speckle(shift(m, dx, dy), boil, 0.25), 'h2o_pink', 0.88)
        cv.ink(m, 'wordmark_red', 0.97)
        # a glint sweeping across the letters
        for t0 in self.sweeps:
            e = env(t, t0, 0.0, 0.0, 1.6)
            if e > 0:
                pos = x0 - 120 * u + (1 - e) * (x1 - x0 + 240 * u)
                xs = np.arange(w, dtype=np.float32)[None, :]
                ys = np.arange(h, dtype=np.float32)[:, None]
                band = np.exp(-(((xs - pos) + (ys - h / 2) * 0.45) / (26 * u)) ** 2)
                cv.ink(band * self.wm, 'outline_white', 0.75 * math.sin(math.pi * e))
        # the sparkles
        st = np.zeros((h, w), np.float32)
        for s in self.stars:
            x = (t - s['t0']) % self.seconds
            if x >= s['life']:
                continue
            p = x / s['life']
            scale = math.sin(math.pi * p) ** 0.7
            s['sp'].stamp(st, s['x'], s['y'], s['turn'] * p, scale)
        if st.max() > 0:
            cv.ink(shift(st, 5 * u, 4 * u), 'h2o_pink', 0.7)
            cv.ink(st, 'outline_white', 0.97)
        return cv
