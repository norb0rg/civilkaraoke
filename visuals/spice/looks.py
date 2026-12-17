"""Recurring looks built from marks and textures, shared by stills and loops."""
import numpy as np
import cv2

from .ink import Canvas, rgb, blur, grow, outline, shift, smoothstep, paste_center
from .noise import fbm
from .texture import stipple, speckle, warp
from . import marks


def edge_weight(w, h, inner=0.55, outer=0.98, noise=None, amount=0.18, aspect_round=1.0):
    """0 in the middle, 1 at the borders (an oval), optionally with a wobbly boundary."""
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = (xs - w / 2) / (w / 2)
    dy = (ys - h / 2) / (h / 2)
    d = np.sqrt(dx * dx + (dy * aspect_round) ** 2) / 1.0
    if noise is not None:
        d = d + noise * amount
    return smoothstep(inner, outer, d)


def toner_mark(cv, mask, rng, ink='toner_black', halo='premiere_red', halo_px=7, spread=2.0, opacity=1.0,
               halo_opacity=1.0):
    """A black (or any ink) mark with a stippled edge and a coloured halo between it and the background."""
    if halo:
        ring = grow(mask, halo_px)
        cv.ink(stipple(ring, max(2.0, halo_px * 0.7), rng), halo, opacity * halo_opacity)
    cv.ink(stipple(mask, spread, rng), ink, opacity)


def riso_mark(cv, mask, rng, ink='riso_vermilion', amount=0.55, second=None, offset=(7, 5), opacity=1.0,
              second_opacity=0.55):
    """Risograph print: specked ink, optionally a second misregistered print underneath."""
    if second:
        cv.ink(speckle(shift(mask, *offset), rng, amount * 0.8), second, opacity * second_opacity)
    cv.ink(speckle(mask, rng, amount), ink, opacity)


def misprint(cv, mask, rng, ink='wordmark_red', second='h2o_pink', offset=(8, 6), opacity=1.0, grain=0.35):
    """Two prints of the same mark, the second shifted (H2O, Dröm)."""
    cv.ink(speckle(shift(mask, *offset), rng, grain * 0.6), second, opacity * 0.9)
    cv.ink(speckle(mask, rng, grain), ink, opacity)


def liquid(w, h, seed, scale=2.2, warp_amt=0.18, phase_fields=None):
    """Grand Premiere liquid: a domain-warped field 0..1 (static unless fields are given)."""
    if phase_fields is None:
        a = fbm(w, h, seed, cells=scale, octaves=4)
        bx = fbm(w, h, seed + 1, cells=scale, octaves=3)
        by = fbm(w, h, seed + 2, cells=scale, octaves=3)
    else:
        a, bx, by = phase_fields
    f = warp(a, bx * w * warp_amt, by * w * warp_amt, border=cv2.BORDER_REFLECT)
    return np.clip(f * 0.5 + 0.5, 0, 1)


def liquid_layer(cv, field, edge, rng, red='premiere_red', grey='fog_grey', level=0.6, opacity=0.9,
                 grey_opacity=0.8):
    """Lay the red/grey liquid through an edge weight: soft grey gradient, sharp-edged red flows."""
    red_m = smoothstep(level - 0.015, level + 0.015, field)
    grey_m = np.clip(1.0 - np.abs(field - 0.42) * 2.4, 0, 1)
    shade = blur(field, 6)
    cv.ink(edge * grey_m, grey, grey_opacity * opacity)
    cv.ink(edge * red_m, red, opacity)
    # a darker trough inside the grey, like the blurred black holes in the poster
    cv.ink(edge * smoothstep(0.2, 0.05, shade), 'toner_black', 0.35 * opacity)


def outlined_wordmark(height, width_px, rough=0.0, seed=0):
    m = marks.wordmark(height)
    pad = int(width_px * 3)
    m = np.pad(m, pad)
    o = outline(m, width_px)
    if rough:
        from .texture import wobble
        o = smoothstep(0.3, 0.6, wobble(o, rough, seed=seed, cells=18))
    return o


def place(w, h, small, cx, cy):
    big = np.zeros((h, w), np.float32)
    paste_center(big, small, cx, cy)
    return big


def light_streaks(w, h, rng, n=30, color_mask_only=True, length=(0.05, 0.25), width=(2, 7), region=None, blur_px=6):
    """Falling, out-of-focus light streaks (Marshall video). Returns a mask."""
    m = np.zeros((h, w), np.float32)
    for _ in range(n):
        x = rng.uniform(0, w)
        if region is not None and not region(x / w):
            continue
        y = rng.uniform(-0.1, 1.0) * h
        L = rng.uniform(*length) * h
        wd = rng.uniform(*width)
        a = rng.uniform(0.25, 1.0)
        cv2.line(m, (int(x), int(y)), (int(x + rng.normal(0, 3)), int(y + L)), a, int(wd), cv2.LINE_AA)
    return blur(m, blur_px)
