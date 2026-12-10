"""
The score's rows (staves) cut out of the PDF, for the karaoke "score" style.

From the PDF it makes (once, cached in score/): page images at 300 dpi (pdftoppm) and the position of every
lyric syllable (pdftotext -bbox). Each row is cut out as "ink" (0..1, 1 = black), so the white paper can be
transparent, and every lyric box gets its rectangle (the inside of its drawn frame), in the order the
syllables are sung. The song file's syllables are matched to the boxes one by one; they must agree.
"""

import html
import os
import re
import subprocess

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PDF = os.path.expanduser("~/vision/karaoke/bortom allt (publik).pdf")
DIR = os.path.join(HERE, "score")
DPI = 300
LYRIC_HEIGHT = (15, 20)   # points: the lyrics' text height in the PDF (music symbols are taller or smaller)


def _prepare():
    os.makedirs(DIR, exist_ok=True)
    if not os.path.exists(os.path.join(DIR, "page-1.png")):
        subprocess.run(["pdftoppm", "-r", str(DPI), "-gray", "-png", PDF, os.path.join(DIR, "page")], check=True)
    words = os.path.join(DIR, "words.html")
    if not os.path.exists(words):
        subprocess.run(["pdftotext", "-bbox", PDF, words], check=True)
    return words


def _lyric_rows(words_html):
    """[(page, [(x0, y0, x1, y1, text) in points, left to right]) per row], top to bottom, page by page."""
    src = open(words_html, encoding="utf-8").read()
    found = []
    for page, body in enumerate(src.split("<page")[1:], 1):
        for m in re.finditer(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>', body):
            x0, y0, x1, y1 = map(float, m.groups()[:4])
            text = html.unescape(m.group(5))
            if LYRIC_HEIGHT[0] < y1 - y0 < LYRIC_HEIGHT[1] and re.search(r"[A-Za-zÅÄÖåäö*]", text) and text != "Psalm":
                found.append((page, x0, y0, x1, y1, text))
    found.sort(key=lambda w: (w[0], w[2]))
    rows, cur = [], []
    for w in found:
        if cur and (w[0] != cur[0][0] or w[2] - cur[0][2] > 15):
            rows.append(cur)
            cur = []
        cur.append(w)
    rows.append(cur)
    return [(r[0][0], [w[1:] for w in sorted(r, key=lambda w: w[1])]) for r in rows]


def _frame_around(ink, x0, y0, x1, y1, reach=40):
    """The inside of the drawn box around a syllable's text (pixel coordinates): the nearest vertical frame
    lines left/right of the text and horizontal ones above/below it. Falls back to the text box."""
    h, w = ink.shape
    cy, cx = (y0 + y1) // 2, (x0 + x1) // 2
    ys = slice(max(y0, 0), min(y1, h))

    def vertical(xs):
        for x in xs:
            if 0 <= x < w and ink[ys, x].mean() > 0.7:
                return x
        return None

    def horizontal(yy):
        for y in yy:
            if 0 <= y < h and ink[y, max(x0, 0):min(x1, w)].mean() > 0.7:
                return y
        return None

    left = vertical(range(x0 - 1, x0 - reach, -1))
    right = vertical(range(x1 + 1, x1 + reach))
    top = horizontal(range(y0 - 1, y0 - reach, -1))
    bottom = horizontal(range(y1 + 1, y1 + reach))
    pad = 3
    return ((left + pad) if left is not None else x0 - 8, (top + pad) if top is not None else y0 - 6,
            (right - pad + 1) if right is not None else x1 + 8, (bottom - pad + 1) if bottom is not None else y1 + 6)


def load(syllable_count=None):
    """[{"ink": float32 HxW 0..1, "boxes": [(x0, y0, x1, y1)], "texts": [...]}, ...] per row, in order."""
    rows = _lyric_rows(_prepare())
    k = DPI / 72.0
    pages = {}
    out, prev_bottom = [], {}
    for page, words in rows:
        if page not in pages:
            g = cv2.imread(os.path.join(DIR, f"page-{page}.png"), cv2.IMREAD_GRAYSCALE)
            pages[page] = (g, (g < 140).astype(np.float32))
        g, ink = pages[page]
        px = [(int(a * k), int(b * k), int(c * k), int(d * k), t) for a, b, c, d, t in words]
        frames = [_frame_around(ink, a, b, c, d) for a, b, c, d, _t in px]
        lyr_top = min(f[1] for f in frames)
        lyr_bottom = max(f[3] for f in frames) + 8
        top = max(prev_bottom.get(page, 0) + 4, lyr_top - 300)     # notes above the staff belong to this row
        bottom = lyr_bottom
        prev_bottom[page] = bottom
        band = g[top:bottom]
        cols = np.where((band < 160).any(axis=0))[0]
        left, right = max(cols[0] - 10, 0), min(cols[-1] + 10, g.shape[1])
        row_ink = (255.0 - band[:, left:right].astype(np.float32)) / 255.0
        boxes = [(a - left, b - top, c - left, d - top) for a, b, c, d in frames]
        out.append({"ink": row_ink, "boxes": boxes, "texts": [t for *_r, t in px]})
    n = sum(len(r["boxes"]) for r in out)
    if syllable_count is not None and n != syllable_count:
        raise RuntimeError(f"the score has {n} lyric boxes but the song file {syllable_count} syllables")
    return out
