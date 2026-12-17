"""ticker-slow - sharp and clear, second round of wordmark-ticker (the user wanted bigger logos, slower, no flicker).

The wordmark from spice99.world repeated as a ticker: big solid red wordmarks gliding left along the bottom between
thin rules, outlined ones gliding right along the top. Slow and steady, clean vector, no texture, no flashes.
"""
import math

import cv2
import numpy as np

from spice.ink import Canvas, outline
from spice import marks
from designs.common import env, ease


def strip(one, step, count, height):
    """A long mask with `count` copies of `one`, `step` apart, centred in `height`."""
    W = int(math.ceil(step * count))
    m = np.zeros((int(height), W), np.float32)
    h1, w1 = one.shape
    y0 = int((height - h1) / 2)
    for k in range(count):
        x0 = int(round(k * step))
        x1 = min(W, x0 + w1)
        m[y0:y0 + h1, x0:x1] = np.maximum(m[y0:y0 + h1, x0:x1], one[:, :x1 - x0])
    return m


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=601):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        u = self.u = h / 720
        self.bh = 100 * u                     # bottom band height
        self.by = h - 26 * u - self.bh / 2    # bottom band centre
        one = marks.wordmark(int(self.bh * 0.78))
        self.step = one.shape[1] + 70 * u
        self.count = int(math.ceil(w / self.step)) + 2
        self.bottom = strip(one, self.step, self.count, self.bh)
        top_one = outline(np.pad(marks.wordmark(int(52 * u)), 4), 2.4 * u)
        self.tstep = top_one.shape[1] + 60 * u
        self.tcount = int(math.ceil(w / self.tstep)) + 2
        self.th = 70 * u
        self.ty = 40 * u
        self.top = strip(top_one, self.tstep, self.tcount, self.th)
        self.laps = 4    # bottom: steps moved per loop (whole numbers keep the loop seamless)
        self.tlaps = -3  # top runs the other way

    def band(self, s, step, laps, ph, extra=0.0):
        off = (laps * step * ph + extra) % step
        M = np.float32([[1, 0, -off], [0, 1, 0]])
        return cv2.warpAffine(s, M, (self.w, s.shape[0]), flags=cv2.INTER_LINEAR)

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        b = self.band(self.bottom, self.step, self.laps, ph)
        tp = self.band(self.top, self.tstep, self.tlaps, ph)
        m = np.zeros((h, w), np.float32)
        y0 = int(self.by - self.bh / 2)
        m[y0:y0 + b.shape[0]] = b
        lw = max(1, int(round(1.6 * u)))
        for yy in (y0 - int(8 * u), y0 + b.shape[0] + int(8 * u)):
            cv2.line(m, (0, yy), (w, yy), 1.0, lw, cv2.LINE_AA)
        ty0 = int(self.ty - self.th / 2) if self.ty > self.th / 2 else 0
        m[ty0:ty0 + tp.shape[0]] = np.maximum(m[ty0:ty0 + tp.shape[0]], tp)
        cv2.line(m, (0, ty0 + tp.shape[0] + int(6 * u)), (w, ty0 + tp.shape[0] + int(6 * u)), 1.0, lw, cv2.LINE_AA)
        cv = Canvas(w, h)
        cv.ink(m, 'wordmark_red')
        return cv
