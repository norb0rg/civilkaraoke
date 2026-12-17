"""liquid-bloom - round 3 of the liquid: drops of ink blooming in water, dim, all over the screen.

Every few seconds a drop of red ink falls somewhere in the picture and blooms outward with soft, ragged, curling
edges, carried by a slow current. As it spreads it thins and turns to warm grey, then dissolves into the haze. Many
blooms overlap at different ages, so the whole screen is always lightly clouded, more at the edges than the middle.
"""
import math

import cv2
import numpy as np

from spice.ink import Canvas, blur, smoothstep
from spice import texture
from spice.noise import LoopField


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=963, count=16):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        self.seconds = seconds
        self.u = h / 720
        rng = np.random.default_rng(seed)
        self.fx = LoopField(seed + 1, cells=3.0, octaves=3, keys=6)
        self.fy = LoopField(seed + 2, cells=3.0, octaves=3, keys=6)
        self.fd = LoopField(seed + 3, cells=1.4, octaves=1, keys=3)    # the slow current
        self.drops = []
        for k in range(count):
            # spread over the screen, more towards the edges
            while True:
                x, y = rng.uniform(0.05, 0.95) * w, rng.uniform(0.08, 0.92) * h
                if math.hypot((x - w / 2) / (w / 2), (y - h / 2) / (h / 2)) > rng.uniform(0.25, 0.6):
                    break
            self.drops.append(dict(x=x, y=y, t0=k * seconds / count + rng.uniform(-1, 1), life=rng.uniform(18, 26),
                                   r=rng.uniform(260, 440) * self.u))
        ys, xs = np.mgrid[0:h // 2, 0:w // 2].astype(np.float32)
        self.xs, self.ys = xs * 2, ys * 2

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        t = i / self.fps
        lw, lh = w // 2, h // 2
        bx = self.fx.at(ph, lw, lh)
        by = self.fy.at(ph, lw, lh)
        red = np.zeros((lh, lw), np.float32)
        grey = np.zeros((lh, lw), np.float32)
        for d in self.drops:
            x = ((t - d['t0']) % self.seconds) / d['life']               # 0..1 through its life
            if x >= 1:
                continue
            grow = 1 - (1 - x) ** 2.2
            r = d['r'] * (0.08 + grow)
            # carried by the current
            cx = d['x'] + 60 * u * x * math.cos(d['t0'])
            cy = d['y'] + 40 * u * x * math.sin(d['t0'] * 1.7) + 30 * u * x
            dist = np.hypot(self.xs - cx, self.ys - cy)
            m = 1 - smoothstep(0.55 * r, r, dist)
            body = m * (1 - 0.35 * smoothstep(0.0, 0.7 * r, dist))         # denser middle while young
            rim = np.clip(1 - np.abs(dist - 0.85 * r) / (0.12 * r), 0, 1)  # inky curling rim
            fade = smoothstep(0.0, 0.06, x) * (1 - smoothstep(0.6, 1.0, x))
            redness = 1 - smoothstep(0.15, 0.7, x)
            red = np.maximum(red, (0.8 * body + 0.5 * rim) * fade * redness)
            grey = np.maximum(grey, (0.9 * body + 0.3 * rim) * fade * (0.45 + 0.55 * (1 - redness)))
        # curl it all through the moving water
        amt = lw * 0.16
        red = texture.warp(red, bx * amt, by * amt, border=cv2.BORDER_REFLECT)
        red = texture.warp(red, by * amt * 0.5, -bx * amt * 0.5, border=cv2.BORDER_REFLECT)      # folding, like ink curling
        grey = texture.warp(grey, bx * amt * 1.3, by * amt * 1.3, border=cv2.BORDER_REFLECT)
        grey = texture.warp(grey, by * amt * 0.6, -bx * amt * 0.6, border=cv2.BORDER_REFLECT)
        red = blur(cv2.resize(red, (w, h), interpolation=cv2.INTER_CUBIC), 1.5 * u)
        grey = blur(cv2.resize(grey, (w, h), interpolation=cv2.INTER_CUBIC), 3 * u)
        ridge = np.clip((blur(red, 2 * u) - blur(red, 9 * u)) * 8, 0, 1)
        cv = Canvas(w, h)
        cv.ink(grey, 'fog_grey', 0.3)
        cv.ink(red, 'premiere_red', 0.38)
        cv.ink(red * ridge, '#FFD9DF', 0.3)
        return cv
