"""Still overlays after profile 2 (Whole House), round 5 (2026-12-18). Each returns a transparent Canvas.

Directions G to L of profiles/2-whole-house/PROFILE.md: stage broadcast, lab sheet, red myth, ghost pastoral,
doubled brush, mock document. All drawn from code (nothing traced): brushes, pencil, lace, washes and woodcut
hatching are generated; texts are our own.

Run: render.py house [name ...]  -> stills/house/<name>.png, <name>-preview.jpg, sheet.jpg
"""
import math

import cairo
import cv2
import numpy as np

from spice.ink import Canvas, rgb, blur, grow, outline, shift, smoothstep, paste_center
from spice import marks, texture, looks
from spice.noise import fbm

HOUSE = {}


def still(name, direction, desc, backdrop_t):
    def deco(fn):
        HOUSE[name] = dict(fn=fn, direction=direction, desc=desc, backdrop=backdrop_t)
        return fn
    return deco


# ================================================================ hand-made marks

def smooth(pts, k=3):
    """Chaikin smoothing of a polyline."""
    for _ in range(k):
        out = [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            out += [(0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]),
                    (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1])]
        out.append(pts[-1])
        pts = out
    return pts


def walk(rng, x, y, ang, n, step, turn, pull=None):
    """A wandering line; pull=(x, y, k) bends it towards a point."""
    pts, da = [(x, y)], 0.0
    for _ in range(n):
        da = da * 0.75 + rng.normal(0, turn)
        if pull:
            want = math.atan2(pull[1] - y, pull[0] - x)
            da += pull[2] * math.atan2(math.sin(want - ang), math.cos(want - ang))
        ang += da
        x += step * math.cos(ang)
        y += step * math.sin(ang)
        pts.append((x, y))
    return smooth(pts)


def strokes(w, h, paths, width, rng=None, taper=0.15, vary=0.35, alpha=1.0):
    """Lines of varying width (brush pressure) as a mask. paths: lists of points."""
    def fn(ctx):
        ctx.set_source_rgba(0, 0, 0, alpha)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        for pts in paths:
            n = len(pts)
            ph = rng.uniform(0, 6.3) if rng is not None else 0.0
            for i in range(1, n):
                t = i / (n - 1)
                k = min(1.0, t / taper, (1 - t) / taper) if taper else 1.0
                k = 0.25 + 0.75 * max(0.0, k)
                k *= 1 + vary * math.sin(ph + t * 9.0) * math.sin(ph * 2 + t * 3.7)
                ctx.set_line_width(max(0.6, width * k))
                ctx.move_to(*pts[i - 1])
                ctx.line_to(*pts[i])
                ctx.stroke()
    return marks.draw(w, h, fn)


def wet(m, u, seed):
    """Watery brush ink: pale body, pigment pooled at the rim, granulation (the red/blue brush post)."""
    h, w = m.shape
    m = smoothstep(0.25, 0.6, texture.wobble(blur(m, 1.2 * u), 2.5 * u, seed, cells=30))
    rim = np.clip(m - grow(m, -max(1, int(3 * u))), 0, 1)
    gran = fbm(w, h, seed + 3, cells=120, octaves=2) * 0.5 + 0.5
    return np.clip(np.maximum(m * (0.55 + 0.3 * gran), rim * 0.95), 0, 1)


def dry(m, u, seed):
    """Dry brush: streaks where the bristles ran out of ink."""
    h, w = m.shape
    streak = fbm(w, h, seed, cells=200, octaves=2)
    return m * smoothstep(-0.95, -0.5, streak)


def pencil(w, h, paths, u, rng, width=1.4, passes=3, jitter=1.6):
    """Graphite: each line drawn a few times slightly apart, grainy."""
    allp = []
    for pts in paths:
        for _ in range(passes):
            dx, dy = rng.normal(0, jitter * u, 2)
            allp.append([(x + dx + rng.normal(0, 0.4 * u), y + dy + rng.normal(0, 0.4 * u)) for x, y in pts])
    m = strokes(w, h, allp, width * u, rng, taper=0.08, vary=0.4, alpha=0.75)
    g = rng.random((h, w), dtype=np.float32)
    return np.clip(m * smoothstep(0.15, 0.55, g) * 1.3, 0, 1)


def wash(w, h, region, seed, u, rim_px=4):
    """Watercolour: a soft region with pigment pooled at its edge and blooms inside. Returns (body, rim)."""
    n = fbm(w, h, seed, cells=7, octaves=4)
    f = region + 0.22 * n
    body = smoothstep(0.45, 0.62, f)
    rim = np.clip(body - grow(body, -max(1, int(rim_px * u))), 0, 1)
    rim = blur(rim, 1.2 * u)
    bloom = smoothstep(0.1, 0.5, fbm(w, h, seed + 9, cells=14, octaves=3)) * body
    return np.clip(body * (0.55 + 0.25 * bloom), 0, 1), rim


def line_screen(value, spacing, angle_deg, phase=0.0, wave=None):
    """Woodcut / engraving: parallel lines whose thickness follows value 0..1."""
    h, w = value.shape
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.deg2rad(angle_deg)
    v = (-xs * np.sin(a) + ys * np.cos(a)) / spacing + phase
    if wave is not None:
        v = v + wave
    d = np.abs(v - np.floor(v) - 0.5) * spacing       # distance to the line centre, px
    half = np.clip(value, 0, 1) * spacing * 0.5
    return np.clip(half - d + 0.5, 0, 1)


def oval_badge(w, h, cx, cy, rw, rh, word, u, rot=-6, font='condensed', size=None, ring_px=6):
    """An oval badge (Spice Lab's CLUB/SALON): returns (fill, ring, text) masks."""
    def ell(r_add):
        def fn(ctx):
            ctx.save()
            ctx.translate(cx, cy)
            ctx.rotate(math.radians(rot))
            ctx.scale(rw + r_add, rh + r_add)
            ctx.arc(0, 0, 1, 0, 2 * math.pi)
            ctx.restore()
            ctx.fill()
        return marks.draw(w, h, fn)
    outer, inner = ell(0), ell(-ring_px * u)
    size = size or rh * 1.15
    t = marks.text(w, h, word, font, size, cx, cy, 'cm', squash=0.85)
    M = cv2.getRotationMatrix2D((cx, cy), -rot, 1)
    t = cv2.warpAffine(t, M, (w, h))
    return inner, np.clip(outer - inner, 0, 1), t


def wrap(s, font, size, width):
    lines, cur = [], ''
    for word in s.split():
        test = (cur + ' ' + word).strip()
        if marks.text_size(test, font, size)[0] > width and cur:
            lines.append(cur)
            cur = word
        else:
            cur = test
    return lines + [cur]


def stamp(size, u, seed, ring='SPICE 99 · GODKÄNT · STOCKHOLM · ', centre='§99'):
    """A round rubber stamp as a mask (size x size)."""
    S = int(size)
    r = S * 0.46

    def fn(ctx):
        ctx.set_line_width(S * 0.03)
        ctx.arc(S / 2, S / 2, r, 0, 2 * math.pi)
        ctx.stroke()
        ctx.set_line_width(S * 0.012)
        ctx.arc(S / 2, S / 2, r * 0.7, 0, 2 * math.pi)
        ctx.stroke()
    m = marks.draw(S, S, fn)
    m = np.maximum(m, marks.circle_text(S, ring, 'grotesk', S * 0.085, r * 0.78, gap=1.02))
    m = np.maximum(m, marks.text(S, S, centre, 'serif', S * 0.24, S / 2, S / 2, 'cm'))
    rng = np.random.default_rng(seed)
    uneven = fbm(S, S, seed, cells=3, octaves=3) * 0.5 + 0.5
    m = texture.speckle(m, rng, 0.7, size=1.5, uneven=uneven)
    return m * smoothstep(0.1, 0.45, uneven + 0.2)


# ================================================================ G. Stage Broadcast

def brush_letters_tv(w, h, x0, y0, s, rng):
    """'TV' painted in two or three brush strokes each."""
    P = lambda *pp: [(x0 + a * s, y0 + b * s) for a, b in pp]
    paths = [smooth(P((0, 0.02), (0.3, -0.03), (0.62, 0.0)), 4),           # T bar
             smooth(P((0.33, -0.02), (0.31, 0.5), (0.27, 1.0)), 4),         # T stem
             smooth(P((0.66, 0.0), (0.78, 0.55), (0.9, 1.0)), 4),           # V left
             smooth(P((0.9, 1.0), (1.06, 0.45), (1.25, -0.06)), 4)]         # V right
    return strokes(w, h, paths, 0.17 * s, rng, taper=0.12, vary=0.25)


@still('stage-bug', 'G Stage Broadcast',
       'A broadcast bug: a big flat black S99 emblem sinking into the bottom-left corner, red brush-painted "TV" over '
       'it with a hard black drop shadow, ember light leaking from the corner.', 140)
def stage_bug(w, h, seed=501):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt((xs / w) ** 2 * 1.4 + ((h - ys) / h) ** 2)
    n = fbm(w, h, seed, cells=4, octaves=4)
    cv.ink(smoothstep(0.75, 0.0, d + 0.12 * n), 'ember_red', 0.55)
    cv.ink(smoothstep(0.45, 0.0, d + 0.1 * n), 'ember_orange', 0.5)
    em = looks.place(w, h, marks.emblem(int(0.6 * h)), 0.13 * w, 0.8 * h)
    cv.ink(np.clip(blur(grow(em, 5 * u), 9 * u) * 1.6 - em, 0, 1), 'ember_orange', 0.8)   # stage light behind it
    looks.toner_mark(cv, em, rng, halo=None, spread=1.6)
    tv = dry(brush_letters_tv(w, h, 0.17 * w, 0.66 * h, 250 * u, rng), u, seed)
    cv.ink(shift(tv, 15 * u, 13 * u), 'toner_black', 0.95)
    cv.ink(tv, 'ember_red')
    return cv


@still('ember-wash', 'G Stage Broadcast',
       'Stage light without a stage: warm ember cones falling in from the top right and the bottom left, maroon smoke '
       'at the edges, a few sparks. Pure atmosphere, the middle left open.', 75)
def ember_wash(w, h, seed=511):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    n = fbm(w, h, seed, cells=5, octaves=4)
    edge = looks.edge_weight(w, h, 0.6, 1.1, noise=n, amount=0.3)
    cv.ink(edge * (0.6 + 0.4 * smoothstep(-0.4, 0.6, n)), 'smoke_maroon', 0.85)
    light = np.zeros((h, w), np.float32)
    for (px, py, angs, reach) in [(1.03 * w, -0.08 * h, (2.25, 2.55, 2.85), 0.75 * w),
                                  (-0.03 * w, 1.08 * h, (-0.55, -0.9), 0.6 * w)]:
        r = np.sqrt((xs - px) ** 2 + (ys - py) ** 2)
        a = np.arctan2(ys - py, xs - px)
        for ang in angs:
            da = np.abs(np.arctan2(np.sin(a - ang), np.cos(a - ang)))
            spread = rng.uniform(0.07, 0.12)
            light = np.maximum(light, smoothstep(spread, 0.0, da) * smoothstep(reach, 0.0, r) * rng.uniform(0.6, 1.0))
    smoke = smoothstep(-0.6, 0.8, fbm(w, h, seed + 2, cells=6, octaves=4))
    light = blur(light, 18 * u) * (0.55 + 0.45 * smoke)
    cv.ink(light, 'ember_red', 0.7)
    cv.ink(smoothstep(0.35, 0.9, light), 'ember_orange', 0.75)
    sp = np.zeros((h, w), np.float32)
    for _ in range(40):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        if light[int(y), int(x)] < 0.15:
            continue
        L = rng.uniform(6, 22) * u
        cv2.line(sp, (int(x), int(y)), (int(x + L * 0.3), int(y - L)), 1.0, max(1, int(2 * u)), cv2.LINE_AA)
    cv.ink(np.maximum(sp, blur(sp, 4 * u) * 1.5).clip(0, 1), 'moon_glow', 0.85)
    return cv


# ================================================================ H. Lab Sheet

def lace_tile(T, seed):
    """One tile of generated lace: a rosette, quarter rosettes in the corners, a net between."""
    rng = np.random.default_rng(seed)
    petals = int(rng.integers(7, 11))

    def rosette(ctx, cx, cy, r):
        for k in range(petals):
            a = k * 2 * math.pi / petals
            ctx.save()
            ctx.translate(cx + r * 0.55 * math.cos(a), cy + r * 0.55 * math.sin(a))
            ctx.rotate(a)
            ctx.scale(r * 0.42, r * 0.2)
            ctx.arc(0, 0, 1, 0, 2 * math.pi)
            ctx.restore()
            ctx.stroke()
        ctx.arc(cx, cy, r * 0.16, 0, 2 * math.pi)
        ctx.fill()
        ctx.arc(cx, cy, r * 0.95, 0, 2 * math.pi)
        ctx.stroke()
        for k in range(petals * 2):
            a = (k + 0.5) * math.pi / petals
            ctx.arc(cx + r * 1.08 * math.cos(a), cy + r * 1.08 * math.sin(a), r * 0.045, 0, 2 * math.pi)
            ctx.fill()

    def fn(ctx):
        ctx.set_line_width(T * 0.007)
        step = T / 10
        for i in range(-10, 21):            # the net
            ctx.move_to(i * step, 0)
            ctx.line_to(i * step + T, T)
            ctx.move_to(i * step, 0)
            ctx.line_to(i * step - T, T)
        ctx.stroke()
        ctx.set_line_width(T * 0.012)
        for cx, cy in [(T / 2, T / 2), (0, 0), (T, 0), (0, T), (T, T)]:
            ctx.set_source_rgba(0, 0, 0, 1)
            rosette(ctx, cx, cy, T * 0.27)
    m = marks.draw(T, T, fn)
    # the net is thinner than the motifs: keep it, but open the rosettes' centres from the net
    return m


def lace(w, h, T, seed):
    t = lace_tile(int(T), seed)
    reps = np.tile(t, (h // t.shape[0] + 2, w // t.shape[1] + 2))
    return reps[:h, :w]


@still('lace-edge', 'H Lab Sheet',
       'Generated lace along the top and bottom edges in lab violet and its deep shadow, a periwinkle misprint under '
       'it, scalloped and torn towards the middle.', 110)
def lace_edge(w, h, seed=521):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    n = fbm(w, h, seed, cells=6, octaves=4)
    scal = 0.03 * np.abs(np.sin(xs / w * math.pi * 11))      # scallops
    band = np.maximum(smoothstep(0.2, 0.15, ys / h - scal + 0.05 * n), smoothstep(0.8, 0.85, ys / h + scal + 0.05 * n))
    lc = lace(w, h, 230 * u, seed) * band
    cv.ink(shift(lc, 7 * u, 5 * u), 'periwinkle', 0.55)
    cv.ink(band * 0.85, 'lab_deep', 0.5)
    cv.ink(lc, 'lab_violet', 0.95)
    cv.ink(lc * smoothstep(0.0, 0.6, n), 'lab_deep', 0.6)
    return cv


@still('lab-strip', 'H Lab Sheet',
       'A lavender strip down the left edge with lace in it and the wordmark repeated in black; a sticker wordmark '
       'with a grey outline and (LAB) top right; grey CLUB and coral SALON ovals bottom right.', 47)
def lab_strip(w, h, seed=531):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    n = fbm(w, h, seed, cells=8, octaves=3)
    sw = 0.105 * w
    strip = smoothstep(sw + 4 * u, sw - 4 * u, xs + 14 * u * n)
    cv.ink(strip, 'lab_violet', 0.93)
    cv.ink(strip * lace(w, h, 110 * u, seed + 1), 'lab_deep', 0.4)
    one = np.ascontiguousarray(np.rot90(marks.wordmark(int(sw * 0.62))))
    col = np.zeros((h, w), np.float32)
    y = -one.shape[0] * 0.3
    while y < h:
        paste_center(col, one, sw / 2, y)
        y += one.shape[0] + 26 * u
    looks.toner_mark(cv, col, rng, halo=None, spread=1.4)
    # sticker, top right
    wm = looks.place(w, h, marks.wordmark(int(130 * u)), 0.85 * w, 0.13 * h)
    cv.ink(np.clip(grow(wm, 9 * u), 0, 1), 'sticker_grey', 0.95)
    cv.ink(wm, 'lab_violet')
    f, r, t = oval_badge(w, h, 0.85 * w, 0.24 * h, 85 * u, 34 * u, '(LAB)', u, rot=-4, size=44 * u)
    cv.ink(f, 'lab_violet')
    cv.ink(r, 'sticker_grey')
    cv.ink(t, 'toner_black')
    for word, cx, cy, fill, ring, rot in [('CLUB', 0.82 * w, 0.82 * h, 'sticker_grey', 'toner_black', -8),
                                         ('SALON', 0.91 * w, 0.89 * h, 'salon_coral', 'toner_black', 5)]:
        f, r, t = oval_badge(w, h, cx, cy, 105 * u, 42 * u, word, u, rot=rot, size=52 * u, ring_px=4)
        cv.ink(f, fill)
        cv.ink(r, ring)
        cv.ink(t, 'toner_black')
    return cv


@still('scratch-face', 'H Lab Sheet',
       'A scratchy drawn face in slate ink on a torn periwinkle patch, half off the right edge, hair falling in '
       'scribbles; a coral SALON oval. Our own drawing after the Spice Lab July mood.', 25)
def scratch_face(w, h, seed=541):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    cx, cy, rx, ry = 0.9 * w, 0.46 * h, 210 * u, 280 * u
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    region = 1.0 - np.sqrt(((xs - cx) / (rx * 1.7)) ** 2 + ((ys - cy) / (ry * 1.45)) ** 2)
    patch = smoothstep(0.0, 0.03, region + 0.12 * fbm(w, h, seed, cells=10, octaves=4))
    cv.ink(patch, 'periwinkle', 0.85)
    paths = []
    for k in range(3):                                       # the head, drawn round and round
        jit = rng.uniform(0.94, 1.06, 2)
        a0 = rng.uniform(0, 6.3)
        paths.append([(cx + rx * jit[0] * math.cos(a0 + t) + rng.normal(0, 3 * u),
                       cy + ry * jit[1] * math.sin(a0 + t) + rng.normal(0, 3 * u)) for t in np.linspace(0, 2 * math.pi * 1.05, 90)])
    for ex in (-0.38, 0.32):                                 # eyes: scribbled spirals
        ox, oy = cx + ex * rx, cy - 0.12 * ry
        paths.append([(ox + 52 * u * (1 - t / 30) ** 0.5 * math.cos(t * 1.3) + rng.normal(0, 2 * u),
                       oy + 34 * u * (1 - t / 30) ** 0.5 * math.sin(t * 1.3)) for t in np.linspace(0, 29, 120)])
    paths.append(smooth([(cx - 0.02 * rx, cy - 0.05 * ry), (cx - 0.1 * rx, cy + 0.22 * ry), (cx + 0.06 * rx, cy + 0.26 * ry)], 3))
    paths.append(walk(rng, cx - 0.3 * rx, cy + 0.5 * ry, -0.05, 14, 0.045 * rx, 0.12))
    for k in range(70):                                      # hair falling in scratches
        a = rng.uniform(math.pi * 1.05, math.pi * 1.95)
        sx, sy = cx + rx * 1.02 * math.cos(a), cy + ry * 1.02 * math.sin(a)
        side = 1 if math.cos(a) > 0 else -1
        paths.append(walk(rng, sx, sy, math.pi / 2 + side * rng.uniform(0.0, 0.5), int(rng.integers(6, 18)),
                          rng.uniform(14, 30) * u, 0.12))
    m = strokes(w, h, paths, 6 * u, rng, taper=0.2, vary=0.5)
    m = dry(texture.wobble(m, 1.5 * u, seed, cells=60), u, seed + 2)
    cv.ink(m, 'slate_ink', 0.95)
    f, r, t = oval_badge(w, h, 0.74 * w, 0.83 * h, 110 * u, 44 * u, 'SALON', u, rot=-7, size=52 * u, ring_px=0.01)
    cv.ink(f, 'salon_coral')
    cv.ink(t, 'toner_black')
    return cv


# ================================================================ I. Red Myth

FRAGMENTS = [
    'the red herd came out of the sea at dusk and nobody counted them',
    'a wing is mostly a way of leaving',
    'he kept the island and the island kept him',
    'fragment: the dog, the herdsman, the arrow, the long afternoon',
    'what the volcano said was not translated',
    'red is the colour of things seen from inside',
    'the boy folded his wings like a letter he would not send',
    'and the night went on being night, patiently',
]


@still('red-myth', 'I Red Myth',
       'Rose watercolour blooming in from the left and right edges over blush, a crimson rim where the pigment '
       'pooled; faint lines of our own myth-like text drifting through the washes.', 60)
def red_myth(w, h, seed=551):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    side = np.abs(xs / w - 0.5) * 2                         # 0 middle, 1 sides
    region = smoothstep(0.45, 1.0, side) * 1.05 + 0.18 * smoothstep(0.75, 1.0, np.abs(ys / h - 0.5) * 2)
    blush, _ = wash(w, h, region + 0.1, seed, u)
    cv.ink(blush, 'blush', 0.45)
    body, rim = wash(w, h, region, seed + 1, u)
    cv.ink(body, 'watercolor_rose', 0.7)
    cv.ink(rim, 'brush_crimson', 0.6)
    txt = np.zeros((h, w), np.float32)
    size = 23 * u
    y = 30 * u
    k = 0
    while y < h:
        line = '   '.join(FRAGMENTS[(k + j) % len(FRAGMENTS)] for j in range(3))
        txt = np.maximum(txt, marks.text(w, h, line, 'didone', size, -rng.uniform(0, 400) * u, y, 'lt'))
        y += size * 1.9
        k += 3
    cv.ink(txt * np.clip(blush * 1.6, 0, 1), 'brush_crimson', 0.55)
    return cv


def feather(cx, cy, ang, L, W):
    """A feather outline (leaf shape) and its shaft, from base (cx, cy) along ang."""
    ca, sa = math.cos(ang), math.sin(ang)
    P = lambda a, b: (cx + a * ca - b * sa, cy + a * sa + b * ca)
    left = [P(L * t, W * math.sin(math.pi * t ** 0.8) * (1 - 0.3 * t)) for t in np.linspace(0, 1, 24)]
    right = [P(L * t, -W * 0.8 * math.sin(math.pi * t ** 0.8)) for t in np.linspace(0, 1, 24)]
    shaft = [P(L * t, 0) for t in np.linspace(0, 0.95, 10)]
    return [left, right, shaft]


def feather_curved(bx, by, ang, L, W, bend):
    """A long, narrow, curved feather: (outline paths, fill polygon). bend curves it sideways (radians over its length)."""
    centre, normals = [], []
    x, y, a = bx, by, ang
    n = 40
    for i in range(n + 1):
        centre.append((x, y))
        normals.append((-math.sin(a), math.cos(a)))
        x += L / n * math.cos(a)
        y += L / n * math.sin(a)
        a += bend / n
    def side(k, sgn):
        t = k / n
        wd = W * min(1.0, t / 0.14) ** 0.5 * (1.0 if t < 0.82 else max(0.0, math.cos((t - 0.82) / 0.18 * math.pi / 2)) ** 0.7)
        wd *= 0.75 if sgn < 0 else 1.0
        cx, cy = centre[k]
        nx, ny = normals[k]
        return (cx + sgn * wd * nx, cy + sgn * wd * ny)
    left = [side(k, 1) for k in range(n + 1)]
    right = [side(k, -1) for k in range(n + 1)]
    shaft = centre[:int(n * 0.93)]
    barbs = []                                               # a few vane lines, drawn lightly
    for k in range(6, n - 4, 5):
        cx, cy = centre[k]
        ex, ey = left[min(n, k + 3)]
        barbs.append([(cx, cy), (ex, ey)])
    return [left, right, shaft] + barbs, left + right[::-1]


def wing_feathers(rng, u, w):
    """The left wing, back to front: (outline paths, fill polygon) per feather. A fan from the bottom-left corner:
    long flight feathers rising up the side, a shorter row and coverts over them."""
    root = (0.15 * w, 1.06 * w * 9 / 16)
    out = []
    rows = [(14, 1.0, 0.055, -1.62, -2.95), (12, 0.62, 0.07, -1.7, -2.9), (10, 0.33, 0.1, -1.75, -2.8)]
    for cnt, Lk, Wk, a0, a1 in rows:
        for j in range(cnt):
            t = j / (cnt - 1)
            ang = a0 + (a1 - a0) * t + rng.normal(0, 0.02)
            L = (1000 - 420 * t) * u * Lk * rng.uniform(0.95, 1.05)
            bx = root[0] - 40 * u * t + rng.normal(0, 4 * u)
            by = root[1] - 30 * u * (1 - t)
            out.append(feather_curved(bx, by, ang, L, L * Wk, bend=-0.22))
    return out, []


@still('pencil-wings', 'I Red Myth',
       'Two pencil-drawn wings (our own, feather by feather) rising from the bottom corners up the sides, primaries '
       'fanning up, washed in pale rose with crimson pooled at the edges. A frame for a quiet song.', 95)
def pencil_wings(w, h, seed=561):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    feathers, arm = wing_feathers(rng, u, w)
    lines = np.zeros((h, w), np.float32)
    cover = np.zeros((h, w), np.float32)
    fill = np.zeros((h, w), np.float32)
    for paths, poly in reversed(feathers):                     # front to back: hide lines under nearer feathers
        f = np.zeros((h, w), np.float32)
        cv2.fillPoly(f, [np.int32(poly)], 1.0, cv2.LINE_AA)
        l = pencil(w, h, paths, u, rng, width=1.6, passes=2, jitter=1.0)
        lines = np.maximum(lines, l * (1 - cover))
        cover = np.maximum(cover, f)
        fill = np.maximum(fill, f)
    both = lambda m: np.maximum(m, m[:, ::-1])
    lines, fill = both(lines), both(fill)
    body, rim = wash(w, h, blur(fill, 6 * u) * 1.05, seed, u, rim_px=5)
    cv.ink(fill, 'blush', 0.4)
    cv.ink(body * smoothstep(0.2, 0.7, fbm(w, h, seed + 2, cells=5, octaves=3) * 0.5 + 0.5), 'watercolor_rose', 0.55)
    cv.ink(rim, 'brush_crimson', 0.35)
    cv.ink(lines, 'deep_umber', 0.9)
    return cv


# ================================================================ J. Ghost Pastoral

@still('ghost-dusk', 'J Ghost Pastoral',
       'A low moon with a wide glow top right, dusk umber light along the top edge, and long-exposure smoke '
       'trails curling along the bottom in moon-white.', 160)
def ghost_dusk(w, h, seed=571):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    n = fbm(w, h, seed, cells=4, octaves=4)
    cv.ink(smoothstep(0.32, 0.0, ys / h + 0.08 * n), 'dusk_umber', 0.45)
    mx, my, mr = 0.82 * w, 0.17 * h, 52 * u
    disc = np.clip(mr - np.sqrt((xs - mx) ** 2 + (ys - my) ** 2) + 0.5, 0, 1)
    cv.ink(np.clip(blur(disc, 90 * u) * 2.2 + blur(disc, 25 * u) * 0.8, 0, 1), 'moon_glow', 0.55)
    cv.ink(disc * (0.85 + 0.15 * smoothstep(-0.5, 0.5, fbm(w, h, seed + 1, cells=60, octaves=3))), 'moon_glow')

    paths = []
    for k in range(14):
        y0 = rng.uniform(0.72, 1.0) * h
        p = walk(rng, rng.uniform(-0.15, 0.3) * w, y0, rng.uniform(-0.2, 0.1), 60, 30 * u, 0.09,
                 pull=(rng.uniform(0.7, 1.2) * w, rng.uniform(0.75, 0.95) * h, 0.03))
        if k % 3 == 0:                                         # a curl, like the smoke loop in the ghost picture
            ex, ey = p[-1]
            r = rng.uniform(40, 90) * u
            p += [(ex + r * math.sin(a), ey - r + r * math.cos(a)) for a in np.linspace(0, 5.8, 40)]
        paths.append(p)

    def fn(ctx):
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        for p in paths:
            ctx.set_source_rgba(0, 0, 0, rng.uniform(0.2, 0.45))
            ctx.set_line_width(rng.uniform(12, 40) * u)
            ctx.move_to(*p[0])
            for q in p[1:]:
                ctx.line_to(*q)
            ctx.stroke()
    m = marks.draw(w, h, fn)
    m = texture.wobble(m, 22 * u, seed, cells=5)
    m = texture.wobble(m, 10 * u, seed + 3, cells=24)
    smoke = np.clip(blur(m, 10 * u) * 0.5 + blur(m, 30 * u) * 1.1 + blur(m, 80 * u) * 0.9, 0, 1)
    ys = np.mgrid[0:h, 0:w][0].astype(np.float32) / h
    smoke *= smoothstep(0.5, 0.82, ys)
    smoke *= 0.75 + 0.25 * smoothstep(-0.5, 0.5, fbm(w, h, seed + 7, cells=40, octaves=2))
    cv.ink(smoke, 'moon_glow', 0.6)
    return cv


# ================================================================ K. Doubled Brush

def doubled(cv, m_paths, w, h, u, rng, seed, width, off=(11, -8), red='brush_crimson', blue='brush_blue',
            red_op=0.95, blue_op=0.9):
    """The same brush lines drawn twice, red and blue, slightly apart: each pass its own hand."""
    for k, (col, op, (dx, dy)) in enumerate([(blue, blue_op, off), (red, red_op, (0, 0))]):
        ps = [[(x + dx * u + rng.normal(0, 0.6 * u), y + dy * u) for x, y in p] for p in m_paths]
        m = wet(strokes(w, h, ps, width * u, rng, taper=0.06, vary=0.3), u, seed + k * 7)
        m = texture.wobble(m, 4 * u, seed + k, cells=12)
        cv.ink(m, col, op)


@still('brush-frame', 'K Doubled Brush',
       'Loose watery brush lines meandering round the edges, each drawn twice, crimson and blue a little apart, '
       'with a couple of looping shapes in the corners.', 125)
def brush_frame(w, h, seed=581):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    paths = []
    m = 60 * u
    for (x, y, ang, n, pull) in [(-m, 0.1 * h, 0.0, 70, (1.05 * w, 0.1 * h)),
                                 (1.0 * w + m, 0.88 * h, math.pi, 70, (-0.05 * w, 0.9 * h)),
                                 (0.05 * w, -m, math.pi / 2, 40, (0.06 * w, 1.05 * h)),
                                 (0.95 * w, 1.0 * h + m, -math.pi / 2, 40, (0.94 * w, -0.05 * h))]:
        paths.append(walk(rng, x, y, ang, n, 32 * u, 0.22, pull=pull + (0.05,)))
    for cx, cy in [(0.11 * w, 0.17 * h), (0.88 * w, 0.8 * h)]:             # loops in two corners
        r = 85 * u
        paths.append(smooth([(cx + r * (1 + 0.25 * math.sin(3 * a)) * math.cos(a), cy + r * 1.2 * math.sin(a) * (1 + 0.15 * math.cos(2 * a)))
                             for a in np.linspace(0, 2 * math.pi * 1.1, 26)], 3))
    doubled(cv, paths, w, h, u, rng, seed, width=17)
    return cv


@still('brush-wordmark', 'K Doubled Brush',
       'The wordmark traced in watery brush outline twice, crimson and blue out of step, in the lower part, with a '
       'loose brush underline.', 50)
def brush_wordmark(w, h, seed=591):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    wm = looks.place(w, h, marks.wordmark(int(330 * u)), 0.5 * w, 0.72 * h)
    line = walk(rng, 0.3 * w, 0.89 * h, 0.0, 26, 30 * u, 0.05, pull=(0.72 * w, 0.88 * h, 0.04))
    under = strokes(w, h, [line], 14 * u, rng, taper=0.1)
    for k, (col, op, (dx, dy)) in enumerate([('brush_blue', 0.95, (-12, 9)), ('brush_crimson', 0.95, (0, 0))]):
        o = outline(shift(wm, dx * u, dy * u), 11 * u)
        o = np.maximum(o, shift(under, dx * u * 1.6, dy * u))
        o = wet(texture.wobble(o, 3 * u, seed + k, cells=25), u, seed + 10 * k)
        cv.ink(o, col, op)
    return cv


# ================================================================ L. Mock Document

def woodcut_sun(w, h, cx, cy, r, u, seed):
    """An engraved sun: line-screened core, straight and wavy rays, as a mask."""
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2)
    a = np.arctan2(ys - cy, xs - cx)
    core = d < r
    shade = 0.25 + 0.55 * np.clip((xs - cx + ys - cy) / (2 * r), -1, 1) * 0.5 + 0.3
    m = line_screen(shade, 9 * u, 20) * core
    m = np.maximum(m, np.clip(1.5 * u - np.abs(d - r) + 0.5, 0, 1) * 1.0)            # rim
    rays = 16
    k = (a / (2 * np.pi) * rays) % 1.0
    straight = (np.floor(a / (2 * np.pi) * rays) % 2 == 0)
    tri = np.abs(k - 0.5) * 2                                                       # 1 at ray edge, 0 centre
    length = np.where(straight, 1.9 * r, 1.6 * r)
    wav = np.where(straight, 0, 0.12 * np.sin(d / (12 * u)))
    inray = (tri + wav < 1 - (d - r) / (length - r)) & (d > r + 6 * u) & (d < length)
    hatch = line_screen(np.full((h, w), 0.45, np.float32), 7 * u, -35)
    m = np.maximum(m, inray * hatch)
    m = np.maximum(m, inray * np.clip(1.2 * u - np.abs(tri + wav - (1 - (d - r) / (length - r))) * 18 * u + 0.5, 0, 1))
    return m.astype(np.float32)


@still('woodcut-sun', 'L Mock Document',
       'An engraved woodcut sun half out of the top-left corner, straight and wavy hatched rays, in toner black on a '
       'pale paper glow; paper glow round it.', 35)
def woodcut_sun_still(w, h, seed=601):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    cx, cy, r = 0.06 * w, 0.06 * h, 170 * u
    m = woodcut_sun(w, h, cx, cy, r, u, seed)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2)
    cv.ink(smoothstep(2.3 * r, 1.4 * r, d + 40 * u * fbm(w, h, seed, cells=5, octaves=3)), 'sage_paper', 0.8)
    cv.ink(grow(m, 5 * u), 'sage_paper', 0.85)
    cv.ink(m, 'toner_black')
    return cv


DECREE = [
    '§ 1. Golvet upplåtes härmed till Besökaren, en (1) kvadratmeter i taget, så länge musiken spelar.',
    '§ 2. Som ersättning erlägger Besökaren en blick mot scenen, gärna två, samt en nick i takt.',
    '§ 3. Det som växer på golvet under natten tillhör den som dansar där, att skörda och bära hem.',
    '§ 4. Arrendet kan icke överlåtas, men delas fritt med den som står bredvid.',
    '§ 5. Avtalet upphör när ljuset tänds, och förnyas tyst nästa gång det släcks.',
]


@still('decree', 'L Mock Document',
       'A card between songs: a paper decree ("Kungörelse") in calligraphy and serif with five deadpan paragraphs '
       'about renting the dance floor, a woodcut sun, a contour map with a red X, a signature and a red stamp.', 85)
def decree(w, h, seed=611):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    pw, ph = 0.6 * w, 0.88 * h
    x0, y0 = (w - pw) / 2, (h - ph) / 2
    paper = np.zeros((h, w), np.float32)
    cv2.rectangle(paper, (int(x0), int(y0)), (int(x0 + pw), int(y0 + ph)), 1.0, -1)
    paper = smoothstep(0.3, 0.7, texture.wobble(blur(paper, 2 * u), 7 * u, seed, cells=60))
    n = fbm(w, h, seed, cells=6, octaves=4)
    cv.ink(shift(blur(paper, 14 * u), 10 * u, 14 * u), 'toner_black', 0.45)       # its shadow on the video
    cv.ink(paper, 'studio_paper', 0.97)
    cv.ink(paper * smoothstep(-0.5, 0.8, n), 'sage_paper', 0.35)
    ink = np.zeros((h, w), np.float32)
    ink = np.maximum(ink, marks.text(w, h, 'Kungörelse', 'script', 120 * u, w / 2, y0 + 42 * u, 'ct'))
    ink = np.maximum(ink, marks.text(w, h, 'om nyttjandet av golvet vid Spice 99', 'serif_light', 30 * u, w / 2,
                                     y0 + 205 * u, 'ct'))
    cv2.line(ink, (int(x0 + 90 * u), int(y0 + 255 * u)), (int(x0 + pw - 90 * u), int(y0 + 255 * u)), 1.0, max(1, int(2 * u)), cv2.LINE_AA)
    # woodcut sun left, map right
    sun = woodcut_sun(w, h, x0 + 150 * u, y0 + 380 * u, 62 * u, u, seed)
    ink = np.maximum(ink, sun)
    mx0, my0, mw, mh = x0 + pw - 330 * u, y0 + 290 * u, 240 * u, 180 * u
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    box = ((xs > mx0) & (xs < mx0 + mw) & (ys > my0) & (ys < my0 + mh)).astype(np.float32)
    f = fbm(w, h, seed + 5, cells=12, octaves=3) * 5
    contour = np.clip(1 - np.abs(f - np.round(f)) * 14, 0, 1) * box
    cv2.rectangle(ink, (int(mx0), int(my0)), (int(mx0 + mw), int(my0 + mh)), 1.0, max(1, int(2 * u)), cv2.LINE_AA)
    ink = np.maximum(ink, contour * 0.8)
    ink = np.maximum(ink, marks.text(w, h, 'Skaraborg, 1 m²', 'didone', 20 * u, mx0 + mw / 2, my0 + mh + 10 * u, 'ct'))
    # the paragraphs
    y = y0 + 540 * u
    for para in DECREE:
        for line in wrap(para, 'serif_light', 25 * u, pw - 200 * u):
            ink = np.maximum(ink, marks.text(w, h, line, 'serif_light', 25 * u, x0 + 100 * u, y, 'lt'))
            y += 36 * u
        y += 12 * u
    # signature
    sig = walk(rng, x0 + 120 * u, y0 + ph - 80 * u, -0.3, 30, 12 * u, 0.6, pull=(x0 + 420 * u, y0 + ph - 90 * u, 0.06))
    ink = np.maximum(ink, strokes(w, h, [sig], 3 * u, rng, taper=0.1, vary=0.5))
    cv.ink(texture.speckle(ink * paper, rng, 0.25), 'toner_black', 0.92)
    red = np.zeros((h, w), np.float32)
    xx, xy = mx0 + mw * 0.62, my0 + mh * 0.45
    red = np.maximum(red, strokes(w, h, [[(xx - 22 * u, xy - 22 * u), (xx + 22 * u, xy + 22 * u)],
                                         [(xx + 22 * u, xy - 24 * u), (xx - 20 * u, xy + 22 * u)]], 7 * u, rng, taper=0.2))
    st = stamp(230 * u, u, seed)
    M = cv2.getRotationMatrix2D((st.shape[1] / 2, st.shape[0] / 2), 14, 1)
    st = cv2.warpAffine(st, M, (st.shape[1], st.shape[0]))
    paste_center(red, st, x0 + pw - 210 * u, y0 + ph - 150 * u)
    cv.ink(red, 'premiere_red', 0.9)
    return cv


@still('notary-stamp', 'L Mock Document',
       'A corner bug: a red rubber stamp, "SPICE 99 · GODKÄNT · STOCKHOLM" round "§99", pressed twice (the second '
       'faint and slipped), with a pencil signature running into it. Bottom right.', 170)
def notary_stamp(w, h, seed=621):
    rng = np.random.default_rng(seed)
    u = h / 1080
    cv = Canvas(w, h)
    S = 380 * u
    st = stamp(S, u, seed)
    M = cv2.getRotationMatrix2D((st.shape[1] / 2, st.shape[0] / 2), 12, 1)
    a = cv2.warpAffine(st, M, (st.shape[1], st.shape[0]))
    M2 = cv2.getRotationMatrix2D((st.shape[1] / 2, st.shape[0] / 2), 7, 1)
    b = cv2.warpAffine(stamp(S, u, seed + 1), M2, (st.shape[1], st.shape[0]))
    cx, cy = 0.885 * w, 0.79 * h
    cv.ink(looks.place(w, h, b, cx - 16 * u, cy + 12 * u), 'premiere_red', 0.35)
    sig = walk(rng, cx - 380 * u, cy + 80 * u, -0.25, 40, 13 * u, 0.7, pull=(cx + 30 * u, cy + 40 * u, 0.06))
    lines = pencil(w, h, [sig], u, rng, width=3.5, passes=2)
    cv.ink(grow(lines, 3 * u), 'studio_paper', 0.35)
    cv.ink(lines, 'slate_ink', 0.95)
    cv.ink(looks.place(w, h, a, cx, cy), 'premiere_red', 0.95)
    return cv
