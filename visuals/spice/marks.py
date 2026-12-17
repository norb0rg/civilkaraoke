"""Marks: the brand (wordmark, S99 emblem), generated sigils, stars, crosses, grids and text, as 0..1 masks."""
import math
import os
from functools import lru_cache

import cairo
import cv2
import numpy as np

from .ink import blur, smoothstep
from .texture import wobble

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRAND = os.path.join(HERE, 'brand')


# ---------- cairo <-> numpy ----------

def surface(w, h):
    s = cairo.ImageSurface(cairo.FORMAT_A8, int(w), int(h))
    ctx = cairo.Context(s)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    return s, ctx


def to_mask(s):
    s.flush()
    h, w, st = s.get_height(), s.get_width(), s.get_stride()
    return np.ndarray((h, st), np.uint8, buffer=s.get_data())[:, :w].astype(np.float32) / 255.0


def draw(w, h, fn):
    """Run fn(ctx) on a blank w x h mask and return it."""
    s, ctx = surface(w, h)
    ctx.set_source_rgba(0, 0, 0, 1)
    fn(ctx)
    return to_mask(s)


# ---------- brand ----------

@lru_cache(maxsize=32)
def wordmark(height):
    """The red 'spice 99' wordmark from the website (vector, rendered at 3000 px), as a mask of this height."""
    img = cv2.imread(os.path.join(BRAND, 'spice-wordmark.png'), cv2.IMREAD_UNCHANGED)
    a = img[..., 3].astype(np.float32) / 255
    w = int(round(a.shape[1] * height / a.shape[0]))
    interp = cv2.INTER_AREA if height < a.shape[0] else cv2.INTER_CUBIC
    return cv2.resize(a, (w, int(height)), interpolation=interp)


@lru_cache(maxsize=32)
def emblem(height):
    """The S99 emblem (footer logo), smoothed from its 300 px original, as a mask of this height."""
    img = cv2.imread(os.path.join(BRAND, 's99-emblem-smooth.png'), cv2.IMREAD_UNCHANGED)
    a = img.astype(np.float32) / 255 if img.ndim == 2 else img[..., 3].astype(np.float32) / 255
    w = int(round(a.shape[1] * height / a.shape[0]))
    interp = cv2.INTER_AREA if height < a.shape[0] else cv2.INTER_CUBIC
    return cv2.resize(a, (w, int(height)), interpolation=interp)


# ---------- stars, crosses ----------

def star4_path(ctx, cx, cy, r, pinch=0.16, rot=0.0, stretch=1.0):
    """Four-pointed sparkle (concave sides). stretch > 1 makes the vertical arms longer."""
    pts = []
    for k in range(4):
        a = rot + k * math.pi / 2
        rr = r * (stretch if k % 2 == 1 else 1.0)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    ctx.move_to(*pts[0])
    for k in range(4):
        a = rot + (k + 0.5) * math.pi / 2
        cpx, cpy = cx + r * pinch * math.cos(a), cy + r * pinch * math.sin(a)
        nx, ny = pts[(k + 1) % 4]
        ctx.curve_to(cpx, cpy, cpx, cpy, nx, ny)
    ctx.close_path()


def star5_path(ctx, cx, cy, r, inner=0.48, rot=-math.pi / 2, jitter=0.0, rng=None):
    for k in range(10):
        a = rot + k * math.pi / 5
        rr = r if k % 2 == 0 else r * inner
        if jitter and rng is not None:
            rr *= 1 + jitter * (rng.random() - 0.5)
            a += jitter * 0.3 * (rng.random() - 0.5)
        x, y = cx + rr * math.cos(a), cy + rr * math.sin(a)
        (ctx.move_to if k == 0 else ctx.line_to)(x, y)
    ctx.close_path()


def cross_pattee_path(ctx, cx, cy, r, rot=0.0, waist=0.16, flare=0.62, notch=0.18):
    """Medieval cross with flared arms and a notched end (Medieval night)."""
    for k in range(4):
        a = rot + k * math.pi / 2
        ux, uy = math.cos(a), math.sin(a)
        px, py = -uy, ux
        w0, w1 = r * waist, r * flare
        p = [(cx + px * w0 * 0.5, cy + py * w0 * 0.5),
             (cx + ux * r + px * w1 * 0.5, cy + uy * r + py * w1 * 0.5),
             (cx + ux * r * (1 - notch), cy + uy * r * (1 - notch)),
             (cx + ux * r - px * w1 * 0.5, cy + uy * r - py * w1 * 0.5),
             (cx - px * w0 * 0.5, cy - py * w0 * 0.5)]
        ctx.move_to(cx, cy)
        ctx.line_to(*p[0])
        ctx.curve_to(cx + ux * r * 0.5 + px * w0 * 0.4, cy + uy * r * 0.5 + py * w0 * 0.4,
                     cx + ux * r * 0.8 + px * w1 * 0.3, cy + uy * r * 0.8 + py * w1 * 0.3, *p[1])
        ctx.line_to(*p[2])
        ctx.line_to(*p[3])
        ctx.curve_to(cx + ux * r * 0.8 - px * w1 * 0.3, cy + uy * r * 0.8 - py * w1 * 0.3,
                     cx + ux * r * 0.5 - px * w0 * 0.4, cy + uy * r * 0.5 - py * w0 * 0.4, *p[4])
        ctx.close_path()


def star4(size, pinch=0.16, rot=0.0, stretch=1.0):
    S = int(size)
    return draw(S, S, lambda c: (star4_path(c, S / 2, S / 2, S * 0.48 / max(1, stretch), pinch, rot, stretch), c.fill()))


def star5(size, inner=0.48, rot=-math.pi / 2, seed=None):
    S = int(size)
    rng = np.random.default_rng(seed) if seed is not None else None
    return draw(S, S, lambda c: (star5_path(c, S / 2, S / 2, S * 0.47, inner, rot, 0.25 if rng else 0, rng), c.fill()))


def cross(size, rot=0.0):
    S = int(size)
    return draw(S, S, lambda c: (cross_pattee_path(c, S / 2, S / 2, S * 0.47, rot), c.fill()))


# ---------- generated sigils (our own "cyber-sigil" glyphs, after the Grand Premiere shapes) ----------

def _arm(ctx, x, y, ang, length, w0, rng, end, bend=1.0):
    """One tapered, curving arm; ends in a curl, a thorn or a bulb. Returns its points (x, y, t)."""
    steps = 48
    curv = rng.normal(0, 0.9) * bend / length
    flip = rng.random() < 0.4
    sgn = 1 if rng.random() < 0.5 else -1
    pts = []
    seg = length / steps
    for i in range(steps):
        t = i / steps
        c = curv * (-1 if flip and t > 0.5 else 1)
        if end == 'curl' and t > 0.6:
            c += sgn * ((t - 0.6) / 0.4) ** 1.4 * 11.0 / length
        ang += c * seg
        x += math.cos(ang) * seg
        y += math.sin(ang) * seg
        pts.append((x, y, t))
    px, py = None, None
    for x1, y1, t in pts:
        if px is not None:
            if end == 'thorn':
                wd = w0 * (1 - t) ** 1.1
            elif end == 'curl':
                wd = w0 * (1 - 0.75 * t)
            else:
                wd = w0 * (1 - 0.6 * t)
            ctx.set_line_width(max(0.4, wd))
            ctx.move_to(px, py)
            ctx.line_to(x1, y1)
            ctx.stroke()
        px, py = x1, y1
    if end == 'bulb':
        ctx.arc(px, py, w0 * 0.5, 0, 2 * math.pi)
        ctx.fill()
    return pts


def _spikes(ctx, pts, length, w0, rng, n):
    for _ in range(n):
        j = int(rng.integers(6, 34))
        x, y, t = pts[j]
        nx, ny = pts[j + 1][0] - x, pts[j + 1][1] - y
        a = math.atan2(ny, nx) + (1 if rng.random() < 0.5 else -1) * rng.uniform(0.6, 1.3)
        _arm(ctx, x, y, a, length * rng.uniform(0.15, 0.3), w0 * (1 - t) * 0.75, rng, 'thorn', bend=0.5)


def sigil(size, seed, kind=None, melt=1.0):
    """A generated organic glyph after the Grand Premiere shapes: tapered arms with curls and thorns,
    often mirror-symmetric like a tattoo, with melted edges. Our own, not traced.

    kind: 'cross' (four arms, mirror-symmetric), 'sym' (mirror-symmetric, free), 'thorn' (asymmetric),
          'spiral' (one big curl with a tail) or None (random).
    """
    rng = np.random.default_rng(seed)
    S = int(size)
    kind = kind or ['cross', 'sym', 'thorn', 'spiral', 'sym'][int(rng.integers(0, 5))]
    mirror = kind in ('cross', 'sym')

    def fn(ctx):
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        cx, cy = S / 2, S / 2
        if kind == 'spiral':
            turns = rng.uniform(1.6, 2.4)
            n = 160
            rmax = S * 0.33
            w0 = S * 0.08
            prev = None
            sgn = 1 if rng.random() < 0.5 else -1
            a0 = rng.uniform(0, 2 * math.pi)
            for i in range(n + 1):
                t = i / n
                a = a0 + sgn * t * turns * 2 * math.pi
                r = rmax * (1 - t) ** 0.85
                x, y = cx + r * math.cos(a), cy + r * math.sin(a)
                if prev:
                    ctx.set_line_width(max(0.5, w0 * (1 - 0.7 * t)))
                    ctx.move_to(*prev)
                    ctx.line_to(x, y)
                    ctx.stroke()
                prev = (x, y)
            _arm(ctx, cx + rmax * math.cos(a0), cy + rmax * math.sin(a0), a0 - sgn * math.pi / 2,
                 S * 0.3, w0, rng, 'thorn', bend=1.4)
            return
        w_main = S * rng.uniform(0.075, 0.11)
        ctx.arc(cx, cy, w_main * 0.75, 0, 2 * math.pi)
        ctx.fill()
        if kind == 'cross':
            # up, down and one side (mirrored to the other side)
            up = _arm(ctx, cx, cy, -math.pi / 2, S * 0.44, w_main, rng, 'thorn', bend=0.25)
            dn = _arm(ctx, cx, cy, math.pi / 2, S * rng.uniform(0.3, 0.42), w_main,
                      rng, ['thorn', 'curl', 'bulb'][int(rng.integers(0, 3))], bend=0.5)
            sd = _arm(ctx, cx, cy, rng.normal(0, 0.25), S * rng.uniform(0.3, 0.4), w_main * 0.9,
                      rng, ['thorn', 'curl'][int(rng.integers(0, 2))], bend=0.8)
            _spikes(ctx, sd, S * 0.35, w_main, rng, int(rng.integers(1, 3)))
            if rng.random() < 0.6:
                _spikes(ctx, dn, S * 0.35, w_main, rng, 1)
        elif kind == 'sym':
            ctx.set_line_width(w_main)
            for k in range(int(rng.integers(2, 4))):
                ang = rng.uniform(-math.pi * 0.45, math.pi * 0.45)
                pts = _arm(ctx, cx, cy, ang, S * rng.uniform(0.25, 0.44), w_main * rng.uniform(0.7, 1.0),
                           rng, ['curl', 'thorn', 'curl', 'bulb'][int(rng.integers(0, 4))])
                _spikes(ctx, pts, S * 0.35, w_main, rng, int(rng.integers(0, 3)))
            if rng.random() < 0.7:  # a spine up or down the middle
                _arm(ctx, cx, cy, -math.pi / 2 if rng.random() < 0.5 else math.pi / 2, S * rng.uniform(0.25, 0.42),
                     w_main * 0.8, rng, 'thorn', bend=0.0)
        else:
            arms = int(rng.integers(3, 6))
            base = rng.uniform(0, 2 * math.pi)
            for k in range(arms):
                ang = base + k * 2 * math.pi / arms + rng.normal(0, 0.3)
                pts = _arm(ctx, cx, cy, ang, S * rng.uniform(0.24, 0.44), w_main * rng.uniform(0.7, 1.0), rng,
                           ['curl', 'thorn', 'curl', 'thorn', 'bulb'][int(rng.integers(0, 5))])
                _spikes(ctx, pts, S * 0.35, w_main, rng, int(rng.integers(0, 3)))

    m = draw(S, S, fn)
    if mirror:
        m = np.maximum(m, m[:, ::-1])
    # merge the strokes like ink pooling, then melt the edges
    m = smoothstep(0.3, 0.55, blur(m, S * 0.006))
    if melt:
        m = wobble(m, S * 0.014 * melt, seed=seed + 7, cells=5)
    return np.clip(m, 0, 1)


def ribbon(w, h, seed, n=3, width=0.02, amp=0.08):
    """Whiplash ribbons (H2O art-nouveau frame): long wavy bands, as a mask."""
    rng = np.random.default_rng(seed)

    def fn(ctx):
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        for _ in range(n):
            y0 = rng.uniform(0.1, 0.9) * h
            ph = rng.uniform(0, 6.28)
            fr = rng.uniform(1.2, 3.0)
            pts = []
            for i in range(200):
                t = i / 199
                x = t * w
                y = y0 + amp * h * math.sin(ph + t * fr * 6.28) + amp * 0.5 * h * math.sin(ph * 2 + t * fr * 13)
                pts.append((x, y))
            ctx.set_line_width(width * h)
            ctx.move_to(*pts[0])
            for p in pts[1:]:
                ctx.line_to(*p)
            ctx.stroke()
    return draw(w, h, fn)


# ---------- text ----------

FONTS = {
    'serif': ('C059', cairo.FONT_WEIGHT_BOLD),             # close to the Klubben posters' bold serif
    'serif_light': ('C059', cairo.FONT_WEIGHT_NORMAL),
    'condensed': ('Nimbus Sans Narrow', cairo.FONT_WEIGHT_BOLD),  # the condensed grotesk on H2O and Lab posters
    'grotesk': ('Nimbus Sans', cairo.FONT_WEIGHT_BOLD),
    'didone': ('Nimbus Roman', cairo.FONT_WEIGHT_NORMAL),          # the thin serif date on the Medieval night (GFS Didot has no Latin)
    'script': ('Z003', cairo.FONT_WEIGHT_NORMAL),
}


def set_font(ctx, font, size):
    fam, wt = FONTS.get(font, (font, cairo.FONT_WEIGHT_NORMAL))
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, wt)
    ctx.set_font_size(size)


def text(w, h, s, font, size, x, y, anchor='lt', squash=1.0):
    """Text as a mask. anchor: l/c/r + t/m/b. squash < 1 narrows it (condensed look)."""
    def fn(ctx):
        set_font(ctx, font, size)
        e = ctx.text_extents(s)
        tw = e.width * squash
        ox = {'l': 0, 'c': -tw / 2, 'r': -tw}[anchor[0]]
        oy = {'t': -e.y_bearing, 'm': -e.y_bearing - e.height / 2, 'b': -e.y_bearing - e.height}[anchor[1]]
        ctx.translate(x + ox - e.x_bearing * squash, y + oy)
        ctx.scale(squash, 1)
        ctx.move_to(0, 0)
        ctx.show_text(s)
    return draw(w, h, fn)


def text_size(s, font, size):
    s_, ctx = surface(4, 4)
    set_font(ctx, font, size)
    e = ctx.text_extents(s)
    return e.width, e.height


def circle_text(size, s, font, font_size, radius, rot=0.0, gap=1.0):
    """Text running round a circle (the 'FREE ENTRANCE' badges)."""
    S = int(size)

    def fn(ctx):
        set_font(ctx, font, font_size)
        widths = [ctx.text_extents(ch).x_advance * gap for ch in s]
        total = sum(widths)
        a = rot - (total / radius) / 2
        for ch, wd in zip(s, widths):
            mid = a + (wd / 2) / radius
            ctx.save()
            ctx.translate(S / 2 + radius * math.cos(mid - math.pi / 2), S / 2 + radius * math.sin(mid - math.pi / 2))
            ctx.rotate(mid)
            e = ctx.text_extents(ch)
            ctx.move_to(-e.x_advance / 2, 0)
            ctx.show_text(ch)
            ctx.restore()
            a += wd / radius
    return draw(S, S, fn)


# ---------- grids ----------

def globe(size, rot, tilt=0.35, lats=9, lons=14, line=1.5, dash=None):
    """Wire-frame globe (the Klubben 12.12 fisheye grid), rotating about its vertical axis by rot (radians)."""
    S = int(size)
    R = S * 0.48

    def proj(lat, lon):
        x = math.cos(lat) * math.sin(lon + rot)
        y = math.sin(lat)
        z = math.cos(lat) * math.cos(lon + rot)
        y, z = y * math.cos(tilt) - z * math.sin(tilt), y * math.sin(tilt) + z * math.cos(tilt)
        return S / 2 + R * x, S / 2 - R * y, z

    def fn(ctx):
        ctx.set_line_width(line)
        if dash:
            ctx.set_dash(dash)
        paths = []
        for i in range(1, lats):
            lat = -math.pi / 2 + i * math.pi / lats
            paths.append([proj(lat, j / 120 * 2 * math.pi) for j in range(121)])
        for j in range(lons):
            lon = j * 2 * math.pi / lons
            paths.append([proj(-math.pi / 2 + i / 80 * math.pi, lon) for i in range(81)])
        for p in paths:
            drawing = False
            for x, y, z in p:
                if z > -0.05:
                    if drawing:
                        ctx.line_to(x, y)
                    else:
                        ctx.move_to(x, y)
                        drawing = True
                else:
                    drawing = False
            ctx.stroke()
        ctx.set_dash([])
        ctx.arc(S / 2, S / 2, R, 0, 2 * math.pi)
        ctx.stroke()
    return draw(S, S, fn)
