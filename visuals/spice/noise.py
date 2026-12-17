"""Smooth random fields. LoopField repeats exactly after one loop (phase 0 == phase 1), so loops are seamless."""
import numpy as np
import cv2


def _upscale_wrap(grid, w, h):
    """Bicubic upscale of a small grid that tiles (wraps) at its edges."""
    gh, gw = grid.shape
    p = 3
    g = np.pad(grid, p, mode='wrap')
    big = cv2.resize(g, (int(round(w * (gw + 2 * p) / gw)), int(round(h * (gh + 2 * p) / gh))),
                     interpolation=cv2.INTER_CUBIC)
    ox = int(round(w * p / gw))
    oy = int(round(h * p / gh))
    return big[oy:oy + h, ox:ox + w]


def fbm(w, h, seed=0, cells=4, octaves=4, gain=0.5, tile=True):
    """Static fractal noise, about -1..1. cells = grid cells across the width at the coarsest octave."""
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        gw = max(2, int(cells * 2 ** o))
        gh = max(2, int(round(gw * h / w)))
        grid = rng.standard_normal((gh, gw)).astype(np.float32)
        out += amp * (_upscale_wrap(grid, w, h) if tile else cv2.resize(grid, (w, h), interpolation=cv2.INTER_CUBIC))
        tot += amp
        amp *= gain
    return out / tot / 0.7


def _catmull(p0, p1, p2, p3, t):
    t2, t3 = t * t, t * t * t
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)


class LoopField:
    """A smooth field over the picture that changes over time and comes back to the start after phase 1.

    keys = how many independent states one loop passes through (more = faster change).
    """

    def __init__(self, seed, cells=4, octaves=3, keys=8, gain=0.5, aspect=16 / 9):
        rng = np.random.default_rng(seed)
        self.keys = keys
        self.octs = []
        amp = 1.0
        for o in range(octaves):
            gw = max(2, int(cells * 2 ** o))
            gh = max(2, int(round(gw / aspect)))
            self.octs.append((amp, rng.standard_normal((keys, gh, gw)).astype(np.float32)))
            amp *= gain
        self.tot = sum(a for a, _ in self.octs)

    def grid(self, phase, o):
        amp, R = self.octs[o]
        k = (phase % 1.0) * self.keys
        i = int(np.floor(k))
        t = k - i
        n = self.keys
        return _catmull(R[(i - 1) % n], R[i % n], R[(i + 1) % n], R[(i + 2) % n], t)

    def at(self, phase, w, h):
        out = np.zeros((h, w), np.float32)
        for o, (amp, _) in enumerate(self.octs):
            out += amp * _upscale_wrap(self.grid(phase, o), w, h)
        return out / self.tot / 0.7


def loop_value(seed, phase, keys=6):
    """One smooth random number over time, looping with period 1 (about -1..1)."""
    rng = np.random.default_rng(seed)
    R = rng.standard_normal(keys)
    k = (phase % 1.0) * keys
    i = int(np.floor(k))
    t = k - i
    return float(_catmull(R[(i - 1) % keys], R[i % keys], R[(i + 1) % keys], R[(i + 2) % keys], t)) / 1.2
