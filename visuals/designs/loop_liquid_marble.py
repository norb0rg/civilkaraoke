"""liquid-marble - round 3 of the liquid: dim marbled ink over the whole screen, in the grey and red of liquid-veil.

Thin threads of red and grey ink, like marbling on water, stretch and swirl across the whole picture. The threads
are the contour lines of a flowing field, so they bend, pull apart and fold as the liquid moves, but never cross.
They thin out and fade in slow patches, and stay fainter in the middle.
"""
import cv2
import numpy as np

from spice.ink import Canvas, blur, smoothstep
from spice import texture
from spice.noise import LoopField


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=947):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        self.u = h / 720
        self.fa = LoopField(seed, cells=1.8, octaves=3, keys=7)
        self.fx = LoopField(seed + 1, cells=1.3, octaves=2, keys=5)
        self.fy = LoopField(seed + 2, cells=1.3, octaves=2, keys=5)
        self.fc = LoopField(seed + 3, cells=1.5, octaves=2, keys=4)
        ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.hypot((xs - w / 2) / (w / 2), (ys - h / 2) / (h / 2))
        self.middle = 0.5 + 0.5 * smoothstep(0.1, 0.85, d)

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        lw, lh = w // 2, h // 2
        a = self.fa.at(ph, lw, lh)
        bx = self.fx.at(ph, lw, lh)
        by = self.fy.at(ph, lw, lh)
        f = texture.warp(a, bx * lw * 0.3, by * lw * 0.3, border=cv2.BORDER_REFLECT)
        f = texture.warp(f, by * lw * 0.12, -bx * lw * 0.12, border=cv2.BORDER_REFLECT)
        f = cv2.resize(f, (w, h), interpolation=cv2.INTER_CUBIC)
        # contour bands of the field: two families of threads, red and grey, offset half a band
        bands = f * 4.0
        s = np.abs(((bands + 0.5) % 1.0) - 0.5)                      # 0 on a red thread
        g = np.abs((bands % 1.0) - 0.5)                              # 0 on a grey thread
        # the threads get thicker where the liquid is pulled apart, thinner where it is squeezed
        gy, gx = np.gradient(bands)
        grad = np.hypot(gx, gy) + 1e-3
        width = np.clip(0.9 * u / grad * 0.03, 0.025, 0.1)
        red = blur(1 - smoothstep(width * 0.5, width, s), 0.8 * u)
        grey = blur(1 - smoothstep(width * 0.8, width * 1.6, g), 1.2 * u)
        cover = cv2.resize(self.fc.at(ph, w // 8, h // 8), (w, h), interpolation=cv2.INTER_CUBIC)
        cover = (0.4 + 0.6 * smoothstep(-0.7, 0.4, cover)) * self.middle
        cv = Canvas(w, h)
        cv.ink(cover * grey, 'fog_grey', 0.2)
        cv.ink(cover * red, 'premiere_red', 0.34)
        return cv
