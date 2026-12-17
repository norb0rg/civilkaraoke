"""Shared pieces for the loops: sprites that move and turn, and envelopes for timed events."""
import math
import numpy as np
import cv2

from spice.ink import paste


class Sprite:
    """A small mask that can be stamped anywhere, turned and scaled, each frame."""

    def __init__(self, mask):
        self.m = mask.astype(np.float32)
        self.h, self.w = self.m.shape

    def stamp(self, dst, cx, cy, rot=0.0, scale=1.0, alpha=1.0, mode='max'):
        if alpha <= 0.002 or scale <= 0.01:
            return
        d = int(math.ceil(math.hypot(self.w, self.h) * scale)) + 2
        M = cv2.getRotationMatrix2D((self.w / 2, self.h / 2), -math.degrees(rot), scale)
        M[0, 2] += d / 2 - self.w / 2
        M[1, 2] += d / 2 - self.h / 2
        r = cv2.warpAffine(self.m, M, (d, d), flags=cv2.INTER_LINEAR)
        if alpha != 1.0:
            r *= alpha
        paste(dst, r, cx - d / 2, cy - d / 2, mode)


def env(t, start, attack, hold, release, period=None):
    """0..1: rises over attack from start, holds, falls over release. With period, wraps round the loop."""
    if period is not None:
        t = (t - start) % period
        start = 0.0
    x = t - start
    if x < 0:
        return 0.0
    if x < attack:
        return x / attack if attack > 0 else 1.0
    x -= attack
    if x < hold:
        return 1.0
    x -= hold
    if x < release:
        return 1.0 - x / release
    return 0.0


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def ring_positions(rng, n, w, h, inner=0.62, outer=1.0, avoid=None):
    """Random points in the outer part of the picture (outside an oval of radius inner)."""
    pts = []
    while len(pts) < n:
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        d = math.hypot((x - w / 2) / (w / 2), (y - h / 2) / (h / 2))
        if inner <= d <= outer * 1.42:
            pts.append((x, y))
    return pts
