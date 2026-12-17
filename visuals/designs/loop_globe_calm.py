"""globe-calm - globe-solo without any white light on the globe (the user, 2026-12-18: "without the white phasing on
the globe"): no scan band, no meridian glint. Only the coral globe turning once a minute and the stars circling it.
"""
import math

import numpy as np

from spice.ink import Canvas, shift, paste_center
from designs.loop_globe_scan import Loop as GlobeScan, globe_lit


class Loop(GlobeScan):
    def frame(self, i):
        w, h, u = self.w, self.h, self.u
        ph = i / self.n
        cv = Canvas(w, h)
        rot = 2 * math.pi * ph
        lines, _ = globe_lit(self.G, rot, 0.3, 10, 16, 2.0 * u, -10.0, 0.0)
        g = np.zeros((h, w), np.float32)
        paste_center(g, lines, self.gx, self.gy)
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
        cv.ink(shift(front, 7 * u, 6 * u), 'mauve', 0.9)
        cv.ink(front, 'toner_black')
        return cv
