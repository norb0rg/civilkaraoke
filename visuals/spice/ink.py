"""Colours (the profiles' inks) and a transparent canvas to lay inks on.

A Canvas holds premultiplied colour (H, W, 3) and coverage (H, W), both float32 0..1.
Everything is laid "over" (normal alpha); the finished frame is straight RGBA for video with transparency.
"""
import numpy as np
import cv2

# Profile 1 (Ink & Sigil) inks, measured from the six posters (profiles/1-ink-sigil/palette.json)
INKS = {
    'premiere_red':   '#D7113A',  # Grand Premiere: the main red
    'klubben_coral':  '#F63952',  # Klubben 12.12: coral red
    'riso_vermilion': '#E5482F',  # Medieval night: risograph red-orange
    'h2o_pink':       '#FA5083',  # H2O week: hot pink
    'ultramarine':    '#2F039C',  # Klubben 12.12: deep violet-blue
    'drom_violet':    '#5930E2',  # Klubben Dröm: ultraviolet text and blob
    'mauve':          '#AE4674',  # Klubben 12.12: the in-between of coral on blue
    'plum_night':     '#1A000D',  # Marshall video: darkness
    'plum_haze':      '#3C0220',  # Marshall video: haze
    'spark_pink':     '#FF4F96',  # Marshall video: light streaks
    'toner_black':    '#0F0505',  # black ink, never pure black
    'fog_grey':       '#847676',  # Grand Premiere: warm grey gradient
    'sage_paper':     '#C7CCA7',  # Medieval night: paper
    'paper_white':    '#F2F6F7',  # Dröm: paper
    'olive':          '#676828',  # H2O week: second ink
    'acid_yellow':    '#E2E82D',  # Dröm: yellow block
    'wordmark_red':   '#ED2024',  # the website's wordmark SVG
    'outline_white':  '#F8F5FA',  # Marshall video: outlined wordmark
    # Profile 2 (Whole House) inks (profiles/2-whole-house/palette.json)
    'ember_orange':   '#F96501', 'ember_red':  '#AC2107', 'smoke_maroon': '#410A0F',
    'lab_violet':     '#8D41F4', 'lab_deep':   '#240D4B', 'sticker_grey': '#B6B7BF',
    'periwinkle':     '#9FB4EE', 'slate_ink':  '#3C455C', 'cobalt':       '#465DE8',
    'salon_coral':    '#E9503F', 'watercolor_rose': '#F87086', 'blush':   '#FBDADD',
    'pencil_grey':    '#737172', 'dusk_umber': '#84735E', 'deep_umber':   '#3E3526',
    'moon_glow':      '#EEE9AE', 'brush_crimson': '#9A2341', 'brush_blue': '#5A5A9E',
    'studio_paper':   '#DEDEDE',
}


def rgb(c):
    """Ink name or '#rrggbb' -> float32 RGB 0..1."""
    h = INKS.get(c, c).lstrip('#')
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)


def mix(a, b, t):
    return rgb(a) * (1 - t) + rgb(b) * t


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.c = np.zeros((h, w, 3), np.float32)
        self.a = np.zeros((h, w), np.float32)

    def ink(self, mask, color, opacity=1.0):
        """Lay a flat colour through a 0..1 mask."""
        a = np.clip(mask * opacity, 0, 1).astype(np.float32)
        col = rgb(color) if isinstance(color, str) else np.asarray(color, np.float32)
        if col.ndim == 1:
            prem = a[..., None] * col
        else:  # a colour image (H, W, 3), straight
            prem = a[..., None] * col
        self.c = prem + self.c * (1 - a[..., None])
        self.a = a + self.a * (1 - a)

    def put(self, other, opacity=1.0, dx=0, dy=0):
        """Lay another Canvas over this one (optionally shifted)."""
        c, a = other.c, other.a
        if dx or dy:
            M = np.float32([[1, 0, dx], [0, 1, dy]])
            c = cv2.warpAffine(c, M, (self.w, self.h))
            a = cv2.warpAffine(a, M, (self.w, self.h))
        a = a * opacity
        self.c = c * opacity + self.c * (1 - a[..., None])
        self.a = a + self.a * (1 - a)

    def fade(self, k):
        self.c *= k
        self.a *= k

    def rgba8(self):
        """Straight-alpha RGBA uint8."""
        a = np.clip(self.a, 0, 1)
        c = np.where(a[..., None] > 1e-4, self.c / np.maximum(a[..., None], 1e-4), 0)
        out = np.empty((self.h, self.w, 4), np.uint8)
        out[..., :3] = np.clip(c * 255 + 0.5, 0, 255)
        out[..., 3] = np.clip(a * 255 + 0.5, 0, 255)
        return out

    def over(self, bg_bgr8):
        """This canvas laid over an opaque BGR uint8 picture (for previews)."""
        bg = bg_bgr8[..., ::-1].astype(np.float32) / 255
        out = self.c + bg * (1 - self.a[..., None])
        return np.clip(out[..., ::-1] * 255 + 0.5, 0, 255).astype(np.uint8)


def blur(m, sigma):
    if sigma <= 0:
        return m
    return cv2.GaussianBlur(m, (0, 0), sigma)


def glow(mask, sigma, gain=1.0):
    """A soft halo around a mask (0..1)."""
    return np.clip(blur(mask, sigma) * gain, 0, 1)


def grow(mask, px):
    """Dilate (px > 0) or erode (px < 0) a soft mask by about px pixels."""
    if px == 0:
        return mask
    r = int(abs(px))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    return cv2.dilate(mask, k) if px > 0 else cv2.erode(mask, k)


def outline(mask, width):
    """A line along the edge of a mask."""
    w = max(1, int(round(width / 2)))
    return np.clip(grow(mask, w) - grow(mask, -w), 0, 1)


def shift(m, dx, dy):
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(m, M, (m.shape[1], m.shape[0]))


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def paste(dst, src, x, y, mode='max'):
    """Put a small mask into a big one at (x, y) = its top-left; clipped to the borders."""
    H, W = dst.shape[:2]
    h, w = src.shape[:2]
    x0, y0 = int(round(x)), int(round(y))
    sx0, sy0 = max(0, -x0), max(0, -y0)
    dx0, dy0 = max(0, x0), max(0, y0)
    dx1, dy1 = min(W, x0 + w), min(H, y0 + h)
    if dx1 <= dx0 or dy1 <= dy0:
        return dst
    s = src[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0]
    d = dst[dy0:dy1, dx0:dx1]
    if mode == 'max':
        np.maximum(d, s, out=d)
    elif mode == 'add':
        d += s
    else:
        d[:] = s
    return dst


def paste_center(dst, src, cx, cy, mode='max'):
    h, w = src.shape[:2]
    return paste(dst, src, cx - w / 2, cy - h / 2, mode)
