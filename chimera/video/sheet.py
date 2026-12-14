"""The text of a "(karaoke)" PDF (Ultimate Guitar: chords above lyrics) as a picture, with the place of every lyric line.

The PDF is a picture without text, but all its letters are equally wide. So each row gives its word lengths, and those are
compared with the song file: "Take a pill" is 4 1 4. That finds every lyric line, in order, without reading letters.

  sheet.py <song> <out.png> <out.json>      for the Singer tab: the text in white on nothing, and where each line and word is"""
import json
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

DPI = 300
GREY = 170            # darker than this is ink, when looking for rows and words


def runs(busy, gap):
    """(from, to) of every stretch of True; holes up to `gap` don't count."""
    out = []
    for i in np.flatnonzero(busy):
        if out and i - out[-1][1] <= gap:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    return out


def rows_of(page):
    """(top, bottom) of every row of text on the page; the page number at the bottom is left out."""
    high = page.shape[0]
    return [(a, b) for a, b in runs((page[:int(high * .957)] < GREY).any(1), 3) if b - a > 12]


def words(row, cell):
    """(from, to) of every word in the row."""
    return runs((row < GREY).any(0), cell * .95)


def lengths(row, cell):
    """The length in letters of every word in the row."""
    return [round((b - a) / cell + .15) for a, b in words(row, cell)]


def load(pdf, lines):
    """lines: the lyric lines as text. Gives (ink 0..1 as one long strip, [(top, bottom, [(from, to) of each word]) of each
    lyric line in it])."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-r", str(DPI), "-gray", "-png", str(pdf), f"{tmp}/p"], check=True)
        pages = [cv2.imread(str(p), cv2.IMREAD_GRAYSCALE) for p in sorted(Path(tmp).glob("p-*.png"))]
    want = [[len(w) for w in line.split()] for line in lines]
    rows = [(page, a, b) for page in pages for a, b in rows_of(page)]
    # The width of a letter: the one with which most lyric lines are found.
    def find(cell):
        found = []
        for i, (page, a, b) in enumerate(rows):
            if len(found) < len(want) and lengths(page[a:b], cell) == want[len(found)]:
                found.append(i)
        return found
    cell = max(np.arange(16, 60, .25), key=lambda c: len(find(c)))
    found = find(cell)
    if len(found) < len(want):
        raise SystemExit(f"The PDF and the song file differ: no row found for line {len(found) + 1}, {lines[len(found)]!r}")
    # Everything from the heading just above the first lyric line (with its chords) to the end, with normal distances between pages.
    pitch = float(np.median([rows[i][2] - rows[i - 1][2] for i in found if rows[i][0] is rows[i - 1][0]]))
    first = max(0, found[0] - 2)
    left = min(int(np.flatnonzero((page[a:b] < GREY).any(0))[0]) for page, a, b in rows[first:]) - 4
    right = max(int(np.flatnonzero((page[a:b] < GREY).any(0))[-1]) for page, a, b in rows[first:]) + 5
    parts, places, y, before = [], {}, 0, None
    for i, (page, a, b) in enumerate(rows[first:], first):
        if before is not None:
            space = a - before[1] if before[0] is page else int(pitch - (b - a))
            parts.append(np.zeros((max(space, 0), right - left), np.float32)); y += max(space, 0)
        ink = np.clip((245 - page[a:b, left:right].astype(np.float32)) / 200, 0, 1)
        places[i] = (y, y + b - a, [(x0 - left, x1 - left) for x0, x1 in words(page[a:b], cell)]); parts.append(ink); y += b - a; before = (page, b)
    return np.vstack(parts), [places[i] for i in found]


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    import song
    one = song.load(song.SONGS / f"{sys.argv[1]}.song")
    text = ["".join(s["text"] + ("" if s["joined"] else " ") for s in l["syllables"]).strip() for l in one["lines"]]
    ink, places = load(one["sheet"], text)
    picture = np.full((*ink.shape, 4), 255, np.uint8)
    picture[:, :, 3] = ink * 255
    cv2.imwrite(sys.argv[2], picture)
    Path(sys.argv[3]).write_text(json.dumps({"width": ink.shape[1], "height": ink.shape[0], "lines": [[int(a), int(b), w] for a, b, w in places]}, default=int))
