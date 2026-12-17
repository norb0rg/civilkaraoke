"""Print textures of the posters: toner stipple, riso speckle, halftone dots, wobbly edges, misprint."""
import numpy as np
import cv2
from .ink import blur, smoothstep
from .noise import fbm


def stipple(mask, spread, rng, density=1.0, core=0.55):
    """Toner/spray edge: solid inside, a dotted fringe that thins out around the shape (Grand Premiere, Dröm)."""
    soft = blur(mask.astype(np.float32), spread)
    dots = (soft * density * 1.15 > rng.random(mask.shape, dtype=np.float32)).astype(np.float32)
    dots = cv2.GaussianBlur(dots, (0, 0), 0.6)
    inside = smoothstep(core - 0.08, core + 0.08, soft)
    return np.clip(np.maximum(inside, dots * smoothstep(0.02, 0.5, soft)), 0, 1)


def speckle(mask, rng, amount=0.5, size=1.0, uneven=None):
    """Riso ink: small white specks and uneven coverage inside the ink (Medieval night)."""
    h, w = mask.shape
    n = rng.random((h, w), dtype=np.float32)
    if size > 1.0:
        n = cv2.resize(cv2.resize(n, (max(1, int(w / size)), max(1, int(h / size)))), (w, h), interpolation=cv2.INTER_LINEAR)
    n = cv2.GaussianBlur(n, (0, 0), 0.7)
    if uneven is None:
        uneven = 0.5
    holes = smoothstep(0.62 - 0.25 * amount, 0.70 - 0.25 * amount, n + 0.18 * (uneven - 0.5))
    return mask * (1 - holes * amount * 1.4).clip(0, 1)


def grain(h, w, rng, amount=0.08):
    """Fine film/paper grain, -amount..amount."""
    return (rng.random((h, w), dtype=np.float32) - 0.5) * 2 * amount


_GRIDS = {}


def _grid(h, w):
    if (h, w) not in _GRIDS:
        _GRIDS[(h, w)] = np.mgrid[0:h, 0:w].astype(np.float32)
    return _GRIDS[(h, w)]


def halftone(value, cell, angle_deg=15, offset=(0.0, 0.0), shape='dot'):
    """Halftone dots: value 0..1 (H, W) -> dot mask. Dot size follows value at each dot's centre."""
    h, w = value.shape
    a = np.deg2rad(angle_deg)
    ca, sa = np.cos(a), np.sin(a)
    ys, xs = _grid(h, w)
    u = (xs * ca + ys * sa) / cell + offset[0]
    v = (-xs * sa + ys * ca) / cell + offset[1]
    fu, fv = u - np.floor(u) - 0.5, v - np.floor(v) - 0.5
    # centre of this pixel's cell, back in picture coordinates, to read the value there
    cu, cv_ = np.floor(u) + 0.5 - offset[0], np.floor(v) + 0.5 - offset[1]
    cx = (cu * ca - cv_ * sa) * cell
    cy = (cu * sa + cv_ * ca) * cell
    val = cv2.remap(value.astype(np.float32), cx.astype(np.float32), cy.astype(np.float32),
                    cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    d = np.sqrt(fu * fu + fv * fv) * cell
    r = np.sqrt(np.clip(val, 0, 1)) * cell * 0.62
    return np.clip(r - d + 0.5, 0, 1)


def warp(img, dx, dy, border=cv2.BORDER_CONSTANT):
    """Move every pixel by the fields dx, dy (pixels)."""
    h, w = img.shape[:2]
    ys, xs = _grid(h, w)
    return cv2.remap(img, xs + dx.astype(np.float32), ys + dy.astype(np.float32), cv2.INTER_LINEAR, borderMode=border)


def wobble(mask, amount, seed=0, cells=6):
    """Melted, wobbly edges (H2O ribbons, Grand Premiere letters)."""
    h, w = mask.shape
    dx = fbm(w, h, seed, cells=cells, octaves=3) * amount
    dy = fbm(w, h, seed + 1, cells=cells, octaves=3) * amount
    return warp(mask, dx, dy)


def threshold_soft(m, level=0.5, soft=0.06):
    return smoothstep(level - soft, level + soft, m)


def tear(img, rng, bands=6, max_shift=40, min_h=4, max_h=40):
    """Horizontal slice tears (video glitch): a few bands moved sideways."""
    out = img.copy()
    h, w = img.shape[:2]
    for _ in range(bands):
        bh = int(rng.integers(min_h, max_h))
        y = int(rng.integers(0, max(1, h - bh)))
        s = int(rng.integers(-max_shift, max_shift + 1))
        out[y:y + bh] = np.roll(img[y:y + bh], s, axis=1)
    return out
