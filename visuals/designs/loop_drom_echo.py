"""drom-echo - mysterious, lingering (E Zine Collage, after Klubben Dröm 18.12; DRÖM = dream).

A toner-black wordmark and a violet ink blot wander slowly through the upper and lower edges. Every few frames a
copy of them is left behind, and the copies linger and fade, turning from black to violet as they go, like
photocopies of photocopies. Twice a minute the copier jams: the picture tears in slices for a moment. Once a
minute a black tape strip slides in as a lower third with "Spice 99 (LIVE)" in violet, and slides out again.
"""
import math

import cv2
import numpy as np

from spice.ink import Canvas, rgb, blur, grow, paste_center
from spice import marks, texture, looks
from designs.common import Sprite, env, ease
from designs.stills import clover


class Loop:
    WARM = 10.0  # seconds simulated before a frame, so the echoes at the start match the end of the loop
    COPIES = 186  # echo copies per loop

    def __init__(self, w, h, fps=25, seconds=60, seed=1101):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        u = self.u = h / 720
        rng = np.random.default_rng(seed)
        wm = np.pad(marks.wordmark(int(108 * u)), int(8 * u))
        self.wm = [Sprite(texture.stipple(wm, 1.4 * u, rng)) for _ in range(3)]
        bl = np.pad(clover(150 * u, seed, lobes=5), int(8 * u))
        self.blot = [Sprite(np.maximum(texture.halftone(bl * 0.9, 5 * u, 30), texture.stipple(grow(bl, -6 * u), 1.5 * u, rng)))
                     for _ in range(3)]
        self.em = Sprite(np.pad(marks.emblem(int(92 * u)), int(6 * u)))
        self.violet = rgb('drom_violet')
        self.trail = None
        self.last = None
        # tape strip with text, drawn once
        th = int(0.12 * h)
        tw = int(0.78 * w)
        tape = np.zeros((th + 20, tw + 40), np.float32)
        pts = [(tw + 40, 10), (tw + 40, th + 10)] + [(18 + rng.uniform(-10, 10) * u, 10 + th * (1 - k / 10)) for k in range(11)]
        cv2.fillPoly(tape, [np.int32(pts)], 1.0, cv2.LINE_AA)
        self.tape = texture.wobble(tape, 1.5 * u, seed, cells=30)
        self.tape_text = marks.text(tape.shape[1], tape.shape[0], 'Spice 99', 'serif', 66 * u, 0.12 * tw, tape.shape[0] / 2, 'lm')
        tw_, _ = marks.text_size('Spice 99', 'serif', 66 * u)
        self.tape_text = np.maximum(self.tape_text, marks.text(tape.shape[1], tape.shape[0], '(LIVE)', 'serif', 30 * u,
                                                               0.12 * tw + tw_ + 10 * u, tape.shape[0] / 2 - 34 * u, 'lt'))

    def marks_at(self, t):
        """Positions of the wandering marks at time t (periodic over the loop)."""
        p = (t % (self.n / self.fps)) / (self.n / self.fps)
        w, h = self.w, self.h
        wx = w * (0.5 + 0.34 * math.sin(2 * math.pi * 2 * p + 0.4))
        wy = h * (0.15 + 0.05 * math.sin(2 * math.pi * 2 * p))
        bx = w * (0.5 + 0.38 * math.sin(2 * math.pi * p * -2 + 2.2))
        by = h * (0.86 + 0.04 * math.sin(2 * math.pi * 3 * p + 1))
        ex = w * (0.06 + 0.02 * math.sin(2 * math.pi * 2 * p))
        ey = h * (0.5 + 0.3 * math.sin(2 * math.pi * p + 1.3))
        return (wx, wy), (bx, by), (ex, ey), 0.12 * math.sin(2 * math.pi * 2 * p)

    def step(self, i, keep):
        """Advance the echo state by one frame (frame number i, may be negative during warm-up)."""
        w, h, u = self.w, self.h, self.u
        if self.trail is None:
            self.trail = Canvas(w, h)
        tr = self.trail
        tr.fade(0.974)
        k = 0.05  # copies drift towards violet
        tr.c = tr.c * (1 - k) + self.violet[None, None, :] * tr.a[..., None] * k
        # about one copy every 8 frames, counted on the loop phase so the schedule repeats exactly every loop
        # (1500 frames is not a multiple of 8); COPIES is a multiple of 3 so the stipple variants repeat as well
        ii = i % self.n
        c_now, c_prev = ii * self.COPIES // self.n, (ii - 1) * self.COPIES // self.n
        if c_now != c_prev and keep:
            (wx, wy), (bx, by), (ex, ey), rot = self.marks_at(i / self.fps)
            v = c_now % 3
            mb = np.zeros((h, w), np.float32)
            mv = np.zeros((h, w), np.float32)
            self.wm[v].stamp(mb, wx, wy, rot)
            self.em.stamp(mb, ex, ey, -rot)
            self.blot[v].stamp(mv, bx, by, rot * 2)
            tr.ink(mv, 'drom_violet', 0.55)
            tr.ink(mb, 'toner_black', 0.55)

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        if self.last is None or i != self.last + 1:
            self.trail = None
            for j in range(i - int(self.WARM * self.fps), i):
                self.step(j, True)
        self.step(i, True)
        self.last = i
        t = i / self.fps
        cv = Canvas(w, h)
        cv.c = self.trail.c.copy()
        cv.a = self.trail.a.copy()
        # the marks themselves, crisp on top of their echoes
        (wx, wy), (bx, by), (ex, ey), rot = self.marks_at(t)
        v = (i // 3) % 3
        mb = np.zeros((h, w), np.float32)
        mv = np.zeros((h, w), np.float32)
        self.wm[v].stamp(mb, wx, wy, rot)
        self.em.stamp(mb, ex, ey, -rot)
        self.blot[v].stamp(mv, bx, by, rot * 2)
        cv.ink(mv, 'drom_violet')
        cv.ink(mb, 'toner_black')
        # tape strip, slides in from the right at 26 s, out at 38 s
        x = t - 26.0
        if 0 <= x < 13.0:
            if x < 0.9:
                p = 1 - ease(x / 0.9)
            elif x > 12.1:
                p = ease((x - 12.1) / 0.9)
            else:
                p = 0.0
            tape = np.zeros((h, w), np.float32)
            txt = np.zeros((h, w), np.float32)
            x0 = int(0.26 * w + p * 0.8 * w)
            y0 = int(0.74 * h)
            from spice.ink import paste
            paste(tape, self.tape, x0, y0)
            paste(txt, self.tape_text, x0, y0)
            M = cv2.getRotationMatrix2D((w / 2, y0), 1.8, 1)
            cv.ink(cv2.warpAffine(tape, M, (w, h)), 'toner_black', 0.96)
            cv.ink(cv2.warpAffine(txt, M, (w, h)), 'drom_violet')
        # the copier jams: slices torn sideways
        for t0 in (17.0, 47.0):
            x = t - t0
            if 0 <= x < 0.6:
                rng = np.random.default_rng(5000 + i)
                c, a = cv.c, cv.a
                for _ in range(int(rng.integers(4, 9))):
                    bh = int(rng.integers(8, 70) * u)
                    y = int(rng.integers(0, h - bh))
                    s = int(rng.integers(-80, 81) * u)
                    c[y:y + bh] = np.roll(c[y:y + bh], s, axis=1)
                    a[y:y + bh] = np.roll(a[y:y + bh], s, axis=1)
        return cv
