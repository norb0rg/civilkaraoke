"""liquid-oil - second try (the user, 2026-12-18, on the first: "more variation and not as big blobs").

The same dim red and warm grey over the whole picture, still slow, like oil on water, but broken up: drops of many
sizes, from small beads to the odd larger pool, gathering in some places and thinning out to a few scattered beads
in others. The red varies from drop to drop (deeper and lighter). Light lies on the rounded surfaces as a soft
sheen with thin glints on the rims. The middle stays thinner so the people in front stay clear.
"""
import cv2
import numpy as np

from spice.ink import Canvas, blur, smoothstep
from spice import texture
from spice.noise import LoopField


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=1213):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        self.u = h / 720
        self.big = LoopField(seed, cells=3, octaves=2, keys=3)            # where the oil gathers
        self.fine = LoopField(seed + 1, cells=16, octaves=2, keys=4)       # the drops themselves
        self.fx = LoopField(seed + 2, cells=1.5, octaves=2, keys=3)
        self.fy = LoopField(seed + 3, cells=1.5, octaves=2, keys=3)
        self.tone = LoopField(seed + 4, cells=4, octaves=1, keys=3)       # deeper or lighter red
        ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.hypot((xs - w / 2) / (w / 2), (ys - h / 2) / (h / 2))
        self.middle = 0.5 + 0.5 * smoothstep(0.15, 0.8, d)

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        lw, lh = w // 2, h // 2
        big = self.big.at(ph, lw, lh)
        fine = self.fine.at(ph, lw, lh)
        bx, by = self.fx.at(ph, lw, lh), self.fy.at(ph, lw, lh)
        f = 0.3 * big + 0.7 * fine
        f = texture.warp(f, bx * lw * 0.06, by * lw * 0.06, border=cv2.BORDER_REFLECT)
        f = texture.warp(f, by * lw * 0.02, -bx * lw * 0.02, border=cv2.BORDER_REFLECT)
        up = lambda a: cv2.resize(a, (w, h), interpolation=cv2.INTER_CUBIC)
        field = blur(up(np.clip(f * 0.5 + 0.5, 0, 1)), 1.5 * u)
        gather = up(np.clip(big * 0.5 + 0.5, 0, 1))
        # where the oil gathers the edge lies lower (more, larger drops); elsewhere only the peaks show (small beads)
        edge = 0.67 - 0.1 * smoothstep(0.35, 0.75, gather)
        red_m = smoothstep(edge, edge + 0.035, field)
        grey_m = 0.35 + 0.65 * np.clip(1.0 - np.abs(field - 0.45) * 2.4, 0, 1)
        height = blur(np.clip((field - edge) * 14, 0, 1), 3 * u)
        gy, gx = np.gradient(height)
        nx, ny = -gx * 18 / u, -gy * 18 / u
        nz = 1.0 / np.sqrt(1 + nx * nx + ny * ny)
        lit = np.clip((-0.45 * nx * nz - 0.6 * ny * nz + 0.66 * nz), 0, 1)
        sheen = smoothstep(0.8, 0.96, lit) * red_m
        glint = smoothstep(0.92, 0.99, lit) * np.clip((blur(red_m, 0.8 * u) - blur(red_m, 3 * u)) * 6 + 0.3, 0, 1) * red_m
        shade = 1.0 - 0.45 * smoothstep(0.55, 0.2, lit) * red_m
        tone = up(self.tone.at(ph, w // 8, h // 8))
        deep = smoothstep(-0.2, 0.5, tone)
        cv = Canvas(w, h)
        cv.ink(self.middle * grey_m, 'fog_grey', 0.15)
        cv.ink(self.middle * red_m * shade, 'premiere_red', 0.2 + 0.1 * deep)
        cv.ink(self.middle * red_m * shade * deep, '#6E0A1E', 0.18)           # some drops deeper, darker red
        cv.ink(self.middle * sheen, '#FFD9DF', 0.26)
        cv.ink(self.middle * glint, '#FFFFFF', 0.45)
        return cv
