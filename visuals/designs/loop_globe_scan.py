"""globe-scan - sharp and clear, second round of globe-grid (the user liked it, but the shimmer did not follow the
globe's curve), with the wordmark of the klubben-globe still.

The big coral wire globe, half off the right edge, turns once a minute; black stars with mauve shadows orbit it.
The shimmer now lives on the sphere: a band of light runs down the globe along its own latitude, three times a
minute, lighting the grid lines it crosses and drawing a bright ring that hugs the curve (only on the front). A
second, fainter glint runs round along a meridian. A halftone patch breathes in the bottom-left corner; the
wordmark sits top right in ultramarine with a coral misprint, as on the klubben-globe still.
"""
import math

import cairo
import numpy as np

from spice.ink import Canvas, blur, shift, paste_center
from spice import marks, texture, looks
from spice.noise import loop_value
from designs.common import Sprite


def globe_lit(S, rot, tilt, lats, lons, line, scan_lat, glint_lon):
    """The globe's lines, and the light on them: (lines, light) masks. Light = the grid near the latitude scan_lat
    and the meridian glint_lon, plus a ring drawn exactly at scan_lat; all on the front half only."""
    R = S * 0.48

    def proj(lat, lon):
        x = math.cos(lat) * math.sin(lon + rot)
        y = math.sin(lat)
        z = math.cos(lat) * math.cos(lon + rot)
        y, z = y * math.cos(tilt) - z * math.sin(tilt), y * math.sin(tilt) + z * math.cos(tilt)
        return S / 2 + R * x, S / 2 - R * y, z

    paths = []
    for i in range(1, lats):
        lat = -math.pi / 2 + i * math.pi / lats
        paths.append([(proj(lat, j / 120 * 2 * math.pi), lat, j / 120 * 2 * math.pi) for j in range(121)])
    for j in range(lons):
        lon = j * 2 * math.pi / lons
        paths.append([(proj(-math.pi / 2 + i / 80 * math.pi, lon), -math.pi / 2 + i / 80 * math.pi, lon) for i in range(81)])

    def lines(c):
        c.set_line_width(line)
        for p in paths:
            drawing = False
            for (x, y, z), _, _ in p:
                if z > -0.05:
                    (c.line_to if drawing else c.move_to)(x, y)
                    drawing = True
                else:
                    drawing = False
            c.stroke()
        c.arc(S / 2, S / 2, R, 0, 2 * math.pi)
        c.stroke()

    band = 0.11

    def light(c):
        c.set_line_width(line * 1.6)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        for p in paths:
            for (a, la, lo), (b, _, _) in zip(p, p[1:]):
                if a[2] <= 0 or b[2] <= 0:
                    continue
                d = (lo - glint_lon + math.pi) % (2 * math.pi) - math.pi
                k = max(math.exp(-((la - scan_lat) / band) ** 2), 0.6 * math.exp(-(d / 0.12) ** 2))
                if k < 0.03:
                    continue
                c.set_source_rgba(0, 0, 0, k)
                c.move_to(a[0], a[1])
                c.line_to(b[0], b[1])
                c.stroke()
        # the ring at the scan's own latitude, on the front (none when there is no scan: scan_lat far outside)
        if abs(scan_lat) > 3:
            return
        c.set_source_rgba(0, 0, 0, 1)
        c.set_line_width(line * 1.3)
        drawing = False
        for j in range(241):
            x, y, z = proj(scan_lat, j / 240 * 2 * math.pi)
            if z > 0:
                (c.line_to if drawing else c.move_to)(x, y)
                drawing = True
            else:
                if drawing:
                    c.stroke()
                drawing = False
        if drawing:
            c.stroke()

    return marks.draw(S, S, lines), marks.draw(S, S, light)


class Loop:
    def __init__(self, w, h, fps=25, seconds=60, seed=701):
        self.w, self.h, self.fps, self.n = w, h, fps, int(fps * seconds)
        u = self.u = h / 720
        self.seed = seed
        self.G = int(0.93 * h)
        self.gx, self.gy = 0.9 * w, 0.58 * h
        rng = np.random.default_rng(seed)
        self.stars = []
        for k in range(5):
            s = rng.uniform(64, 104) * u
            self.stars.append(dict(sp=Sprite(np.pad(marks.star5(s, seed=k + 3), 6)), a0=k * 2 * math.pi / 5 + rng.normal(0, 0.3),
                                   rx=self.G * rng.uniform(0.55, 0.68), ry=self.G * rng.uniform(0.12, 0.2),
                                   tilt=rng.uniform(-0.35, 0.1), dirn=1 if k % 2 == 0 else -1, spin=int(rng.choice([-2, -1, 1, 2]))))
        ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
        self.corner = np.clip(1 - np.hypot(xs / w, (ys - h) / h * 0.8) / 0.42, 0, 1) ** 1.1
        self.wm = looks.place(w, h, marks.wordmark(int(87 * u)), 0.8 * w, 0.1 * h)

    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        cv = Canvas(w, h)
        k = 0.85 + 0.15 * loop_value(self.seed, ph, keys=4)
        v = np.clip(self.corner * k, 0, 1)
        cv.ink(texture.halftone(v, 11 * u, 75, (ph % 1, 0)), 'ultramarine', 0.9)
        cv.ink(texture.halftone(v * 0.85, 11 * u, 15, (0.3, (2 * ph) % 1)), 'klubben_coral', 0.95)
        rot = 2 * math.pi * ph
        s3 = (3 * ph) % 1.0                                                   # three scans a minute, top to bottom
        scan_lat = math.pi / 2 * 1.15 - s3 * math.pi * 1.15
        glint = -rot + 2 * math.pi * ((2 * ph) % 1.0)                         # a meridian glint going round
        lines, light = globe_lit(self.G, rot, 0.3, 10, 16, 2.0 * u, scan_lat, glint)
        g = np.zeros((h, w), np.float32)
        lt = np.zeros((h, w), np.float32)
        paste_center(g, lines, self.gx, self.gy)
        paste_center(lt, light, self.gx, self.gy)
        front = np.zeros((h, w), np.float32)
        back = np.zeros((h, w), np.float32)
        for s in self.stars:
            a = s['a0'] + s['dirn'] * 2 * math.pi * ph
            x, y = s['rx'] * math.cos(a), s['ry'] * math.sin(a)
            ct, st = math.cos(s['tilt']), math.sin(s['tilt'])
            px, py = self.gx + x * ct - y * st, self.gy + x * st + y * ct
            z = math.sin(a)
            s['sp'].stamp(front if z > 0 else back, px, py, s['spin'] * (2 * math.pi / 5) * ph, 0.75 + 0.3 * z)
        cv.ink(back, 'toner_black', 0.6)
        cv.ink(g, 'klubben_coral', 0.95)
        cv.ink(np.clip(blur(lt, 4 * u) * 1.8, 0, 1), 'h2o_pink', 0.55)       # a soft glow round the light
        cv.ink(lt, 'outline_white', 0.95)
        cv.ink(shift(front, 7 * u, 6 * u), 'mauve', 0.9)
        cv.ink(front, 'toner_black')
        rng = np.random.default_rng(self.seed)                               # the same grain every frame: crisp
        looks.misprint(cv, self.wm, rng, ink='ultramarine', second='klubben_coral', offset=(5 * u, 4 * u), grain=0.25)
        return cv
