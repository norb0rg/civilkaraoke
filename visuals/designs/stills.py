"""Still overlays after profile 1 (Ink & Sigil). Each returns a transparent Canvas.

Run: render.py stills [name ...]  -> stills/<name>.png (transparent), stills/<name>-preview.jpg, stills/sheet.jpg
"""
import math

import cairo
import numpy as np

from spice.ink import Canvas, blur, grow, shift, smoothstep, paste_center
from spice import marks, texture, looks
from spice.noise import fbm

STILLS = {}


def still(name, direction, desc, backdrop_t):
    def deco(fn):
        STILLS[name] = dict(fn=fn, direction=direction, desc=desc, backdrop=backdrop_t)
        return fn
    return deco


def wm_at(w, h, height, cx, cy):
    return looks.place(w, h, marks.wordmark(int(height)), cx, cy)


# ---------- drawing helpers ----------

def tapered(ctx, pts, w0, w1):
    n = len(pts)
    for i in range(1, n):
        t = i / (n - 1)
        ctx.set_line_width(max(0.5, w0 + (w1 - w0) * t))
        ctx.move_to(*pts[i - 1])
        ctx.line_to(*pts[i])
        ctx.stroke()


def bez(p0, p1, p2, p3, n=80):
    out = []
    for i in range(n):
        t = i / (n - 1)
        a = (1 - t) ** 3
        b = 3 * (1 - t) ** 2 * t
        c = 3 * (1 - t) * t * t
        d = t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def spiral(cx, cy, r, turns, a0, sgn=1, n=90):
    return [(cx + r * (1 - i / n) ** 0.9 * math.cos(a0 + sgn * i / n * turns * 2 * math.pi),
             cy + r * (1 - i / n) ** 0.9 * math.sin(a0 + sgn * i / n * turns * 2 * math.pi)) for i in range(n + 1)]


def clover(size, seed, lobes=4):
    """A black clover/flower blob (Dröm)."""
    S = int(size)
    rng = np.random.default_rng(seed)

    def fn(ctx):
        r = S * 0.2
        ctx.arc(S / 2, S / 2, r * 1.1, 0, 2 * math.pi)
        ctx.fill()
        a0 = rng.uniform(0, math.pi)
        for k in range(lobes):
            a = a0 + k * 2 * math.pi / lobes + rng.normal(0, 0.15)
            d = S * rng.uniform(0.22, 0.28)
            ctx.arc(S / 2 + d * math.cos(a), S / 2 + d * math.sin(a), r * rng.uniform(0.8, 1.05), 0, 2 * math.pi)
            ctx.fill()
    m = marks.draw(S, S, fn)
    m = smoothstep(0.3, 0.6, blur(m, S * 0.03))
    return texture.wobble(m, S * 0.02, seed=seed, cells=6)


# ---------- stills ----------

@still('liquid-frame', 'B Liquid Sigil',
       'Red/grey liquid around the borders, black sigils with red halos, black wordmark top left. Middle clear.', 113)
def liquid_frame(w, h, seed=11):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    n = fbm(w, h, seed + 50, cells=3, octaves=3)
    edge = looks.edge_weight(w, h, 0.72, 0.95, noise=n, amount=0.25)
    looks.liquid_layer(cv, looks.liquid(w, h, seed), edge, rng)
    sig = np.zeros((h, w), np.float32)
    for k, (x, y, s, kind) in enumerate([(0.06, 0.42, 280, 'cross'), (0.93, 0.18, 250, 'sym'), (0.09, 0.84, 260, 'spiral'),
                                         (0.9, 0.78, 330, 'cross'), (0.55, 0.93, 190, 'sym'), (0.68, 0.07, 170, 'thorn')]):
        paste_center(sig, marks.sigil(s * u, seed * 10 + k, kind), x * w, y * h)
    looks.toner_mark(cv, sig, rng, halo_px=8 * u)
    looks.toner_mark(cv, wm_at(w, h, 150 * u, 0.06 * w + 230 * u, 0.05 * h + 75 * u), rng, halo_px=7 * u)
    return cv


@still('sigil-corners', 'B Liquid Sigil',
       'Clusters of generated sigils in the four corners, toner black with red halos; sparkles; small wordmark.', 29)
def sigil_corners(w, h, seed=21):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    sig = np.zeros((h, w), np.float32)
    k = 0
    for cx, cy in [(0, 0), (1, 0), (0, 1), (1, 1)]:
        for j in range(3):
            s = rng.uniform(140, 260) * u
            x = abs(cx - rng.uniform(0.03, 0.16)) * w
            y = abs(cy - rng.uniform(0.05, 0.25)) * h
            paste_center(sig, marks.sigil(s, seed * 100 + k), x, y)
            k += 1
    looks.toner_mark(cv, sig, rng, halo_px=7 * u)
    sp = np.zeros((h, w), np.float32)
    for _ in range(7):
        paste_center(sp, marks.star4(rng.uniform(40, 90) * u, stretch=1.4), rng.uniform(0.05, 0.95) * w,
                     rng.choice([rng.uniform(0.04, 0.2), rng.uniform(0.8, 0.96)]) * h)
    cv.ink(sp, 'premiere_red')
    looks.toner_mark(cv, wm_at(w, h, 90 * u, 0.5 * w, 0.93 * h), rng, halo_px=5 * u)
    return cv


@still('klubben-globe', 'C Duotone Club',
       'Coral wire globe half off the right edge, halftone corner, black stars with mauve shadows, ultramarine wordmark.', 101)
def klubben_globe(w, h, seed=31):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    v = np.clip(1 - np.hypot(xs / w, (ys - h) / h * 0.75) / 0.55, 0, 1) ** 1.1
    v = np.clip(v + 0.12 * fbm(w, h, seed, cells=4, octaves=2) * (v > 0.02), 0, 1)
    cv.ink(texture.halftone(v, 15 * u, 75), 'ultramarine', 0.9)
    cv.ink(texture.halftone(v * 0.85, 15 * u, 15, offset=(0.3, 0.2)), 'klubben_coral', 0.95)
    g = marks.globe(1000 * u, rot=0.5, tilt=0.32, dash=[12 * u, 8 * u], line=2.4 * u)
    cv.ink(looks.place(w, h, g, 0.9 * w, 0.58 * h), 'klubben_coral', 0.95)
    st = np.zeros((h, w), np.float32)
    for x, y, s in [(0.08, 0.12, 120), (0.17, 0.26, 70), (0.74, 0.1, 95), (0.62, 0.88, 110), (0.95, 0.94, 80)]:
        paste_center(st, marks.star5(s * u, seed=int(x * 100)), x * w, y * h)
    cv.ink(shift(blur(st, 4 * u), 10 * u, 9 * u), 'mauve', 0.85)
    cv.ink(texture.stipple(st, 2.0, rng), 'toner_black')
    looks.misprint(cv, wm_at(w, h, 130 * u, 0.8 * w, 0.1 * h), rng, ink='ultramarine', second='klubben_coral',
                   offset=(7 * u, 6 * u), grain=0.25)
    return cv


@still('riso-relic', 'A Riso Relic',
       'Vermilion flared crosses down both edges, riso wordmark at the bottom with a pale second print, MMXXVI.', 125)
def riso_relic(w, h, seed=41):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    cr = np.zeros((h, w), np.float32)
    for side in (0, 1):
        for j in range(5):
            s = rng.uniform(70, 150) * u
            x = (0.05 + rng.uniform(-0.02, 0.04)) * w if side == 0 else (0.95 - rng.uniform(-0.02, 0.04)) * w
            paste_center(cr, marks.cross(s, rot=rng.normal(0, 0.12)), x, (0.12 + j * 0.19 + rng.uniform(-0.04, 0.04)) * h)
    looks.riso_mark(cv, cr, rng, second='#F2A898', offset=(9 * u, 7 * u), amount=0.6)
    looks.riso_mark(cv, wm_at(w, h, 170 * u, 0.5 * w, 0.86 * h), rng, second='#F2A898', offset=(10 * u, 8 * u),
                    amount=0.5)
    t = marks.text(w, h, 'MMXXVI', 'didone', 110 * u, 0.5 * w, 0.05 * h, 'ct')
    looks.riso_mark(cv, t, rng, amount=0.45, opacity=0.95)
    return cv


@still('nouveau-frame', 'D Nouveau Acid',
       'Olive whiplash ribbons with curls along the bottom and top, hot pink misprint under them. Middle clear.', 53)
def nouveau_frame(w, h, seed=51):
    rng = np.random.default_rng(seed)
    u = h / 1080

    def half(ctx):
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.scale(1, 1)
        # bottom wave
        tapered(ctx, bez((-20, 1.0 * h), (0.12 * w, 0.9 * h), (0.25 * w, 1.04 * h), (0.5 * w, 0.95 * h)), 57 * u, 34 * u)
        # corner vine rising and curling
        p = bez((0.0, 0.98 * h), (0.07 * w, 0.85 * h), (0.0, 0.7 * h), (0.07 * w, 0.62 * h))
        tapered(ctx, p, 51 * u, 27 * u)
        sp = spiral(0.095 * w, 0.66 * h, 0.05 * h, 1.4, math.pi, -1)
        tapered(ctx, sp, 27 * u, 10 * u)
        # a second loop towards the middle
        p2 = bez((0.12 * w, 0.97 * h), (0.18 * w, 0.82 * h), (0.3 * w, 0.84 * h), (0.27 * w, 0.92 * h))
        tapered(ctx, p2, 37 * u, 17 * u)
        tapered(ctx, spiral(0.265 * w, 0.895 * h, 0.03 * h, 1.2, 0.0, 1), 17 * u, 6 * u)
        # top: a lighter echo
        tapered(ctx, bez((-20, 0.02 * h), (0.15 * w, 0.1 * h), (0.3 * w, -0.02 * h), (0.5 * w, 0.05 * h)), 37 * u, 20 * u)
        tapered(ctx, bez((0.0, 0.03 * h), (0.05 * w, 0.15 * h), (0.0, 0.25 * h), (0.05 * w, 0.3 * h)), 34 * u, 13 * u)
        tapered(ctx, spiral(0.07 * w, 0.28 * h, 0.035 * h, 1.3, math.pi, 1), 15 * u, 5 * u)

    m = marks.draw(w, h, half)
    m = np.maximum(m, m[:, ::-1])
    m = texture.wobble(m, 5 * u, seed=seed, cells=10)
    cv = Canvas(w, h)
    cv.ink(texture.speckle(shift(m, 9 * u, -7 * u), rng, 0.3), 'h2o_pink', 0.95)
    cv.ink(texture.speckle(m, rng, 0.3), 'olive')
    return cv


@still('plum-outline', 'F Plum Smoke',
       'Dark plum vignette, falling pink light streaks at the sides, rough white outlined wordmark. An opening card.', 185)
def plum_outline(w, h, seed=61):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    edge = looks.edge_weight(w, h, 0.25, 1.15, noise=fbm(w, h, seed, cells=3), amount=0.2)
    cv.ink(edge, 'plum_night', 0.9)
    cv.ink(edge * np.clip(fbm(w, h, seed + 3, cells=4) * 0.7 + 0.4, 0, 1), 'plum_haze', 0.6)
    s = looks.light_streaks(w, h, rng, n=70, width=(2 * u, 8 * u), region=lambda x: x < 0.28 or x > 0.72, blur_px=5 * u)
    cv.ink(np.clip(s * 1.4, 0, 1), 'spark_pink', 0.85)
    dots = np.zeros((h, w), np.float32)
    import cv2
    for _ in range(40):
        x = rng.choice([rng.uniform(0, 0.3), rng.uniform(0.7, 1)]) * w
        cv2.circle(dots, (int(x), int(rng.uniform(0, h))), int(rng.uniform(3, 14) * u), float(rng.uniform(0.2, 0.8)), -1,
                   cv2.LINE_AA)
    cv.ink(blur(dots, 6 * u), 'spark_pink', 0.8)
    o = looks.outlined_wordmark(int(300 * u), 6 * u, rough=2.5 * u, seed=seed)
    cv.ink(looks.place(w, h, o, 0.5 * w, 0.5 * h), 'outline_white')
    return cv


@still('zine-lower-third', 'E Zine Collage',
       'Black torn tape strip as a lower third with violet serif text, a black clover blob, a thin violet rule, '
       'toner wordmark with a violet blot top right.', 161)
def zine_lower_third(w, h, seed=71):
    import cv2
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    # thin rule across
    rule = np.zeros((h, w), np.float32)
    cv2.line(rule, (0, int(0.68 * h)), (w, int(0.68 * h)), 1.0, max(1, int(2 * u)), cv2.LINE_AA)
    cv.ink(rule, 'drom_violet', 0.9)
    # tape strip, rotated, torn left end
    x0, x1, yc, th = 0.26 * w, 1.05 * w, 0.84 * h, 0.13 * h
    pts = [(x1, yc - th / 2)]
    pts += [(x0 + rng.uniform(-14, 14) * u, yc - th / 2 + k * th / 10) for k in range(11)]
    pts += [(x1, yc + th / 2)]
    tape = np.zeros((h, w), np.float32)
    cv2.fillPoly(tape, [np.int32(pts)], 1.0, cv2.LINE_AA)
    M = cv2.getRotationMatrix2D((w / 2, yc), 2.2, 1)
    tape = cv2.warpAffine(tape, M, (w, h))
    tape = texture.wobble(tape, 2 * u, seed, cells=40)
    cv.ink(tape, 'toner_black', 0.97)
    cv.ink(tape * np.clip(fbm(w, h, seed, cells=60, octaves=2) * 0.6 + 0.1, 0, 1), '#3A3A40', 0.35)  # photocopy grey
    t = marks.text(w, h, 'Spice 99', 'serif', 96 * u, 0.36 * w, yc, 'lm')
    t = np.maximum(t, marks.text(w, h, '(LIVE)', 'serif', 44 * u, 0.36 * w + marks.text_size('Spice 99', 'serif', 96 * u)[0] + 14 * u,
                                 yc - 50 * u, 'lt'))
    t = cv2.warpAffine(t, M, (w, h))
    cv.ink(t, 'drom_violet')
    looks.toner_mark(cv, looks.place(w, h, clover(300 * u, seed), 0.235 * w, 0.73 * h), rng, halo='drom_violet', halo_px=4 * u, spread=1.5, halo_opacity=0.9)
    # violet blot + toner wordmark, top right
    blot = looks.place(w, h, clover(330 * u, seed + 5, lobes=5), 0.9 * w, 0.14 * h)
    cv.ink(np.maximum(texture.halftone(blot * 0.9, 7 * u, 30), smoothstep(0.6, 0.9, blur(blot, 8 * u) * blot)), 'drom_violet')
    looks.toner_mark(cv, wm_at(w, h, 120 * u, 0.82 * w, 0.12 * h), rng, halo=None, spread=1.8)
    return cv


@still('emblem-seal', 'A/E badge',
       'The crisp seal of the emblem-seal loop, held still (user, 2026-12-17): the S99 emblem in black with its open '
       'loops filled black, a vermilion rim, the ring of SPICE 99 text and four sparkles, bottom right.', 65)
def emblem_seal(w, h, seed=81):
    from designs.loop_emblem_seal import Loop
    return Loop(w, h).frame(0)


@still('misprint-title', 'D/E misprint',
       'Big centred wordmark in red with a hot-pink misprint and riso grain, a few sparkles. A title card.', 173)
def misprint_title(w, h, seed=91):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    looks.misprint(cv, wm_at(w, h, 0.58 * w / 3.03, 0.5 * w, 0.5 * h), rng, offset=(12 * u, 9 * u), grain=0.4)
    sp = np.zeros((h, w), np.float32)
    for x, y, s in [(0.2, 0.3, 90), (0.81, 0.33, 60), (0.73, 0.7, 110), (0.27, 0.72, 50)]:
        paste_center(sp, marks.star4(s * u, stretch=1.5), x * w, y * h)
    cv.ink(sp, 'outline_white', 0.95)
    return cv


@still('halftone-wash', 'C Duotone Club',
       'Coral and ultramarine halftone rising from the bottom edge (and a fringe at the top), wordmark in it.', 89)
def halftone_wash(w, h, seed=101):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    ys = np.mgrid[0:h, 0:w][0].astype(np.float32) / h
    n = fbm(w, h, seed, cells=3, octaves=3)
    v = np.clip((ys - 0.6 + 0.08 * n) / 0.4, 0, 1) ** 1.2 + np.clip((0.16 - ys + 0.05 * n) / 0.16, 0, 1) * 0.55
    v = np.clip(v, 0, 1)
    cv.ink(texture.halftone(v, 17 * u, 75), 'ultramarine', 0.92)
    cv.ink(texture.halftone(np.clip(v * 0.9, 0, 1), 17 * u, 15, offset=(0.35, 0.15)), 'klubben_coral', 0.95)
    looks.toner_mark(cv, wm_at(w, h, 120 * u, 0.17 * w, 0.88 * h), rng, halo='klubben_coral', halo_px=5 * u)
    return cv


@still('wordmark-band', 'website banner',
       'The website\'s recurring wordmark as a band along the bottom: repeated red wordmarks between thin red rules.', 41)
def wordmark_band(w, h, seed=111):
    import cv2
    u = h / 1080
    cv = Canvas(w, h)
    bh = 92 * u
    y = h - 34 * u - bh / 2
    m = np.zeros((h, w), np.float32)
    one = marks.wordmark(int(bh * 0.78))
    step = one.shape[1] + 60 * u
    x = -step * 0.3
    while x < w + step:
        paste_center(m, one, x, y)
        x += step
    for yy in (y - bh / 2 - 6 * u, y + bh / 2 + 6 * u):
        cv2.line(m, (0, int(yy)), (w, int(yy)), 1.0, max(1, int(2 * u)), cv2.LINE_AA)
    cv.ink(m, 'wordmark_red')
    return cv
