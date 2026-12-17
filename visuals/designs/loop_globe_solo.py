"""globe-solo - globe-scan on its own (user, 2026-12-17): no wordmark, no halftone dots in the corner, and the scan
band only once a minute, so there is more quiet time between scans. The globe, its meridian glint and the stars
circling it are exactly as in globe-scan.
"""
import math

import numpy as np

from spice.ink import Canvas, blur, shift, paste_center
from designs.loop_globe_scan import Loop as GlobeScan, globe_lit


class Loop(GlobeScan):
    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        cv = Canvas(w, h)
        rot = 2 * math.pi * ph
        # one scan a minute: it runs down in the first ~20 s of the loop, then the globe is quiet for ~40 s
        s1 = ph * 3.0
        scan_lat = math.pi / 2 * 1.15 - s1 * math.pi * 1.15 if s1 < 1.0 else -10.0   # -10: far off the globe, no light
        glint = -rot + 2 * math.pi * ((2 * ph) % 1.0)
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
        cv.ink(np.clip(blur(lt, 4 * u) * 1.8, 0, 1), 'h2o_pink', 0.55)
        cv.ink(lt, 'outline_white', 0.95)
        cv.ink(shift(front, 7 * u, 6 * u), 'mauve', 0.9)
        cv.ink(front, 'toner_black')
        return cv
