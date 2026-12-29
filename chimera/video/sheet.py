"""The text of a "(karaoke)" PDF (Ultimate Guitar: chords above lyrics) as a picture, with the place of every lyric line.

The PDF is a picture without text, but all its letters are equally wide. So each row gives its word lengths, and those are
compared with the song file: "Take a pill" is 4 1 4. That finds every lyric line, in order, without reading letters.

  sheet.py [<song> ...]      makes ~/Music/songs/<id>/lyrics.png (the text in white on nothing) and lyrics.json (where each line
                             and word is), if missing or out of date; all songs without a name. The PDF itself is only the source."""
import json
import sys
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

DPI = 300
AHEAD = 12          # song words the PDF may leave out in one place (repeats, ad-libs)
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


def load(pdf, lines, split=()):
    """lines: the lyric lines as text; split: the lines whose last word goes on at the start of the next line (the song file
    may break a word, "bad-" | "dest", where the PDF has it whole: "baddest"). Gives (ink 0..1 as one long strip, [(top, bottom, [(from, to, top, bottom) of each
    word]) of each lyric line in it]).

    The song's words are followed in order through the PDF's rows: a row whose word lengths are the next words of the song
    is a lyric row (chord and heading rows don't fit and are passed). So a song line may run over two rows, and a row may
    hold the end of one line and the start of the next; each word keeps the row it was found in."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-r", str(DPI), "-gray", "-png", str(pdf), f"{tmp}/p"], check=True)
        pages = [cv2.imread(str(p), cv2.IMREAD_GRAYSCALE) for p in sorted(Path(tmp).glob("p-*.png"))]
    stream = []                                     # ([lines it is on], letters) of every whole word
    for n, line in enumerate(lines):
        for k, w in enumerate(line.split()):
            if k == 0 and n - 1 in split and stream:
                stream[-1] = (stream[-1][0] + [n], stream[-1][1] + len(w))
            else:
                stream.append(([n], len(w)))
    rows = [(page, a, b) for page in pages for a, b in rows_of(page)]

    def close(got, want):
        return all(abs(g - w) <= (1 if w > 3 else 0) for g, w in zip(got, want)) and len(got) == len(want)

    def follow(cell):
        """[(row index, position in the stream of its first word, its words)] for the rows that carry the song's words.
        A row may be found a little ahead (song words the PDF doesn't have are passed), but only rows of three words
        or more may jump ahead, so a short chord row can't pull the reading off course."""
        at, used = 0, []
        for i, (page, a, b) in enumerate(rows):
            if at >= len(stream):
                break
            ws = words(page[a:b], cell)
            got = [round((x1 - x0) / cell + .15) for x0, x1 in ws]
            if not got:
                continue
            for skip in range(0, AHEAD + 1 if len(got) >= 3 else 1):
                if close(got, [k for _, k in stream[at + skip:at + skip + len(got)]]):
                    used.append((i, at + skip, ws)); at += skip + len(got); break
        return used, sum(len(ws) for _, _, ws in used)

    cell = max(np.arange(16, 60, .25), key=lambda c: follow(c)[1])
    used, covered = follow(cell)
    if covered < .8 * len(stream):
        raise SystemExit(f"The PDF and the song file differ too much: {covered} of {len(stream)} words found")
    # Everything from the heading just above the first lyric row (with its chords) to the end, with normal distances between pages.
    found = [i for i, _, _ in used]
    pitch = float(np.median([rows[i][2] - rows[i - 1][2] for i in found if i and rows[i][0] is rows[i - 1][0]] or [rows[found[0]][2] - rows[found[0]][1]]))
    first = max(0, found[0] - 2)
    left = min(int(np.flatnonzero((page[a:b] < GREY).any(0))[0]) for page, a, b in rows[first:]) - 4
    right = max(int(np.flatnonzero((page[a:b] < GREY).any(0))[-1]) for page, a, b in rows[first:]) + 5
    parts, where, y, before = [], {}, 0, None
    for i, (page, a, b) in enumerate(rows[first:], first):
        if before is not None:
            space = a - before[1] if before[0] is page else int(pitch - (b - a))
            parts.append(np.zeros((max(space, 0), right - left), np.float32)); y += max(space, 0)
        parts.append(np.clip((245 - page[a:b, left:right].astype(np.float32)) / 200, 0, 1)); where[i] = (y, y + b - a); y += b - a; before = (page, b)
    places = [[None, None, []] for _ in lines]
    for i, at, ws in used:
        top, bottom = where[i]
        for k, (x0, x1) in enumerate(ws):
            for n in stream[at + k][0]:             # a word the song file breaks lights up on both of its lines
                line = places[n]
                line[0] = top if line[0] is None else min(line[0], top); line[1] = bottom if line[1] is None else max(line[1], bottom)
                line[2].append((x0 - left, x1 - left, top, bottom))
    known = [i for i, p in enumerate(places) if p[0] is not None]
    for i, p in enumerate(places):
        if p[0] is None:
            before = max((k for k in known if k < i), default=None); after = min((k for k in known if k > i), default=None)
            near = places[before if after is None else after if before is None else before]
            if before is not None and after is not None:
                u = (i - before) / (after - before); y0 = places[before][1] + (places[after][0] - places[before][1]) * u
                p[0], p[1] = int(y0), int(y0) + (near[1] - near[0])
            else:
                p[0], p[1] = near[0], near[1]
    for p in places:                      # a word that wasn't found: nothing to light up, at the start of its line
        n = len(lines[places.index(p)].split())
        while len(p[2]) < n:
            p[2].append((0, 0, p[0], p[1]))
    return np.vstack(parts), [tuple(p) for p in places]


FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def typeset(one, size=46):
    """The lyric lines of the song file set in type, one row each, a gap before every new section. Same result as load()."""
    from PIL import Image, ImageDraw, ImageFont
    font, pitch, gap = ImageFont.truetype(FONT, size), int(size * 1.5), int(size * 1.1)
    rows, y, section = [], 0, None
    for l in one["lines"]:
        if section is not None and l["section"] != section:
            y += gap
        section = l["section"]
        words, word = [], ""
        for syl in l["syllables"]:
            word += syl["text"]
            if not syl["joined"]:
                words.append(word); word = ""
        if word:
            words.append(word)
        rows.append((y, words)); y += pitch
    space = font.getlength(" ")
    width = int(max(sum(font.getlength(w) for w in ws) + space * (len(ws) - 1) for _, ws in rows)) + 8
    picture = Image.new("L", (width, y + 8), 0)
    draw, places = ImageDraw.Draw(picture), []
    for top, ws in rows:
        x, spots = 4.0, []
        for w in ws:
            draw.text((x, top), w, font=font, fill=255)
            end = x + font.getlength(w); spots.append((int(x), int(end), top, top + int(size * 1.2))); x = end + space
        places.append((top, top + int(size * 1.2), spots))
    return np.asarray(picture, np.float32) / 255, places


def stored(one):
    """The song's scrolling text (ink 0..1, places), from ~/Music/songs/<id>/lyrics.png and .json; made there first if they are
    missing or out of date (another PDF, or other words). A song without a PDF, or whose PDF doesn't match, gets its words in type."""
    import song
    png, places_file, code = song.lyrics_files(one)
    try:
        if json.loads(places_file.read_text()).get("from") != code:
            raise FileNotFoundError
    except (FileNotFoundError, ValueError):
        try:
            if not one["sheet"]:
                raise SystemExit("no PDF")
            split = {n for n, l in enumerate(one["lines"]) if l["syllables"][-1]["joined"]}
            ink, places = load(one["sheet"], song.text_lines(one), split)
        except SystemExit as why:
            print(f"{one['id']}: drawn from the song file instead ({why})", file=sys.stderr)
            ink, places = typeset(one)
        picture = np.full((*ink.shape, 4), 255, np.uint8)
        picture[:, :, 3] = np.round(ink * 255)
        png.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(png.with_suffix(".part.png")), picture); png.with_suffix(".part.png").rename(png)
        places_file.write_text(json.dumps({"from": code, "width": ink.shape[1], "height": ink.shape[0],
                                           "lines": [[int(a), int(b), w] for a, b, w in places]}, default=int))
    data = json.loads(places_file.read_text())
    ink = cv2.imread(str(png), cv2.IMREAD_UNCHANGED)[:, :, 3].astype(np.float32) / 255
    return ink, [(a, b, [tuple(w) for w in ws]) for a, b, ws in data["lines"]]


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent.parent))
    import song
    for name in sys.argv[1:] or [p.stem for p in sorted(song.SONGS.glob("*.song"))]:
        stored(song.load(song.SONGS / f"{name}.song"))
        print(name, "ok")
