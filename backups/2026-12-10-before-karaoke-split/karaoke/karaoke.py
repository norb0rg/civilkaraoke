#!/usr/bin/env python3
"""
Karaoke lyrics over the person effects, timed from the score at a fixed tempo, with a click track.

Used by fxlib.run_person_effect when KARAOKE is set (vis: "vis start trail karaoke"). It then plays the
click track on the Pi's audio output and draws the lyrics on every outgoing frame: the current line with
the syllables lighting up as they are due, the next line faint underneath, and a count-in before the first.

Settings come from the environment (vis sets them from the words after the task):
  KARAOKE_SONG    song file (default: bortom_allt.song next to this file)
  KARAOKE_TEMPO   beats per minute (vis: tempo=90)
  KARAOKE_LEAD    seconds the lyrics run ahead of the sound, to make up for the stream's delay to the
                  projector (vis: lead=0.6). Higher if the text is late, lower if it is early.

Try the timing without an effect:  ~/vision/.venv/bin/python ~/vision/karaoke/karaoke.py
(prints each line when it is due and plays the clicks).
"""

import os
import subprocess
import sys
import time
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

SONG = os.environ.get("KARAOKE_SONG") or os.path.join(HERE, "bortom_allt.song")
TEMPO = float(os.environ.get("KARAOKE_TEMPO") or 150)
LEAD = float(os.environ.get("KARAOKE_LEAD") or 0.5)
COUNT_IN = 1          # bars of clicks before the first line
# Seconds from the start until the first syllable (the recording in ~/Videos sings from 0:35, at 120 bpm).
# The count-in clicks are the last bar before it; the score appears with the count-in. vis: intro=35
INTRO = float(os.environ.get("KARAOKE_INTRO") or 37)
BEATS_PER_BAR = 4
CLICK_VOLUME = 0.25   # 0..1; the first beat of each bar is louder
CLICK_ALL_SONG = True # True = clicks through the whole song; False = only the count-in

# Style: "score" = the rows of the score itself (cut out of the PDF, white paper see-through), two rows at a
# time, each lyric box filling with white over the length of its note; "text" = lyrics as text lines.
STYLE = os.environ.get("KARAOKE_STYLE") or "score"
SCORE_WIDTH = 0.94    # score style: share of the picture width the widest row fills
SCORE_GAP = 0.02      # score style: gap between the two rows, as a share of the picture height
ROW_FADE = 0.4        # score style: seconds the score takes to fade in at the count-in
ROWS_AT_ONCE = 4      # rows of the score shown at a time (they switch as a group)
SWITCH_AFTER = 0.4    # two-row mode: seconds after the last syllable of a pair of rows starts that the next
                      # pair replaces it (always a little before the next pair's first syllable)
SWITCH_FADE = 0.1     # two-row mode: seconds the new pair takes to appear; 0 = instantly
SCROLL = True         # score style: True = all rows scroll upward with the song (the row being sung passes
                      # through the middle); False = two rows at a time that swap
SCROLL_ROW_GAP = 0.03 # scroll: gap between rows, as a share of the picture height
SCROLL_EDGE = 0.18    # scroll: rows fade out over this share of the picture height at the top and bottom
BOX_WAITING = (255, 255, 255)   # score style: colour of lyric boxes not sung yet, BGR (white)
BOX_SUNG = (255, 255, 255)      # score style: colour a box turns, all at once, when its syllable starts
                                # (now white too = boxes always white; was acid green (0, 255, 182))
                                # (acid green #B6FF00; was cyan (255, 255, 0))

# Big text line on top of the score rows: the current lyric line, large, across the middle, the word being
# sung in BIG_ACTIVE. Nimbus Sans is a free Helvetica clone (same shapes).
BIG_TEXT = True
BIG_FONT = "/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf"
BIG_SIZE = 0.13       # letter height as a share of the picture height (long lines are shrunk to fit)
BIG_COLOR = (255, 255, 255)     # BGR, the other words
BIG_ACTIVE = (0, 255, 182)      # BGR, the word being sung (acid green/yellow #B6FF00; red was (0, 0, 255))
BIG_STROKE = 1        # outline in pixels; 0 = none
BIG_OUTLINE = (255, 70, 20)     # BGR, outline colour (blue)
BIG_BETWEEN = 3       # the big line is centred between this row and the next (3 = between rows 3 and 4)
BIG_AHEAD = 1.0       # beats before a line starts that it replaces the previous one

# Text style look. Uncial Antiqua (chosen by the user). Others in fonts/: MedievalSharp.ttf (closest to the score's
# Luminari), Almendra-Bold.ttf (solid, easy to read), Almendra-Regular.ttf.
FONT = os.path.join(HERE, "fonts", os.environ.get("KARAOKE_FONT") or "UncialAntiqua-Regular.ttf")
FONT_SIZE = 0.085     # text height as a share of the picture height
SUNG = 255            # grey level of words that have been sung (white)
UNSUNG = 150          # grey level of words still to come in the current line
NEXT = 115            # grey level of the next line
WORD_FADE = 0.12      # seconds a word takes to go from grey to white
LINE_FADE = 0.35      # seconds a new line takes to fade in
SHOW_AHEAD = 1.0      # beats before a line starts that it becomes the current line
LINE_WIDTH = 0.86     # share of the picture width a line is spread over (syllables placed by their timing)
MIN_GAP = 0.6         # smallest gap between syllables, as a share of the font size
RULE = True           # thin line under the current line that fills in white as the line is sung
RULE_GAP = 0.25       # distance of that line below the text, as a share of the font size
POSITION = 0.5        # vertical position of the current line (0 = top, 0.5 = middle, 1 = bottom)


def parse(path):
    """Song file -> list of lines; each line a list of (text, start_beat, beats), rests left out.
    Beat 0 is the first beat after the count-in."""
    sections, order, current = {}, [], None
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.split("#", 1)[0].strip() if not raw.lstrip().startswith("***") else raw.strip()
            if not line:
                continue
            if line.startswith("order:"):
                order = line[len("order:"):].split()
            elif line.startswith("[") and line.endswith("]"):
                current = sections.setdefault(line[1:-1], [])
            elif current is not None:
                current.append([(tok.split("/")[0], float(tok.split("/")[1])) for tok in line.split()])
    lines, beat = [], 0.0
    for name in order or list(sections):
        for tokens in sections[name]:
            out = []
            for text, beats in tokens:
                if text != "_":
                    out.append((text, beat, beats))
                beat += beats
            if out:
                lines.append(out)
    return lines, beat


def pre_roll():
    """Seconds from the start to the first syllable: INTRO, but at least the count-in."""
    return max(INTRO, COUNT_IN * BEATS_PER_BAR * 60.0 / TEMPO)


def click_track(total_beats, path):
    """WAV with a click on every beat (count-in + song), first beat of each bar louder."""
    rate = 44100
    spb = 60.0 / TEMPO
    beats = COUNT_IN * BEATS_PER_BAR + (total_beats if CLICK_ALL_SONG else 0)
    first = pre_roll() - COUNT_IN * BEATS_PER_BAR * spb      # seconds of silence before the first click
    audio = np.zeros(int((pre_roll() + total_beats * spb) * rate) + rate, dtype=np.float32)
    t = np.arange(int(0.05 * rate)) / rate
    for i in range(int(beats)):
        accent = i % BEATS_PER_BAR == 0
        tone = np.sin(2 * np.pi * (1500 if accent else 1000) * t) * np.exp(-t * 60)
        start = int((first + i * spb) * rate)
        audio[start:start + len(tone)] += tone * CLICK_VOLUME * (1.0 if accent else 0.6)
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())


def words_of(line):
    """Syllables -> [(word, start_beat, end_beat)]: "Bort-" + "om" = ("Bortom", start of Bort, end of om)."""
    words, word, start = [], "", None
    for syl, beat, beats in line:
        if start is None:
            start = beat
        word += syl[:-1] if syl.endswith("-") else syl
        if not syl.endswith("-"):
            words.append((word, start, beat + beats))
            word, start = "", None
    if word:
        words.append((word, start, line[-1][1] + line[-1][2]))
    return words


def display_words(line):
    return " ".join(w for w, _s, _e in words_of(line))


class Karaoke:
    def __init__(self, width, height):
        from PIL import ImageFont
        self.size = (width, height)
        self.lines, self.total = parse(SONG)
        self.words = [words_of(line) for line in self.lines]
        self.spb = 60.0 / TEMPO
        self.font = ImageFont.truetype(FONT, max(12, int(height * FONT_SIZE)))
        self.cache = {}
        self.t0 = None
        self.player = None
        if STYLE == "score":
            self._prepare_score()

    def _prepare_score(self):
        """Score rows scaled to the picture, each box with its syllable's timing."""
        import cv2
        import score_rows
        flat = [(start, beats) for line in self.lines for _syl, start, beats in line]
        rows = score_rows.load(len(flat))
        width, height = self.size
        k = width * SCORE_WIDTH / max(r["ink"].shape[1] for r in rows)
        self.rows, i = [], 0
        for r in rows:
            h, w = r["ink"].shape
            ink = cv2.resize(r["ink"], (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA)
            boxes = []
            for (x0, y0, x1, y1) in r["boxes"]:
                start, beats = flat[i]
                i += 1
                boxes.append((int(x0 * k), int(y0 * k), int(x1 * k), int(y1 * k), start, beats))
            self.rows.append({"ink": ink, "boxes": boxes, "start": boxes[0][4]})
        heights = sorted(r["ink"].shape[0] for r in self.rows)
        self.row_step = heights[len(heights) // 2] + int(height * SCORE_GAP)   # bottom-to-bottom distance

    def start(self):
        """Start the click track and the clock."""
        os.makedirs(os.path.join(HERE, "cache"), exist_ok=True)
        wav = os.path.join(HERE, "cache", f"clicks_{TEMPO:g}_{INTRO:g}.wav")
        if not os.path.exists(wav):
            click_track(self.total, wav)
        self.player = subprocess.Popen(
            ["ffplay", "-nodisp", "-autoexit", "-hide_banner", "-loglevel", "error", wav],
            stdin=subprocess.DEVNULL)
        self.t0 = time.monotonic()
        print(f"Karaoke: {os.path.basename(SONG)} at {TEMPO:g} bpm, lyrics {LEAD:g} s ahead, style {STYLE}",
              flush=True)

    def stop(self):
        if self.player:
            self.player.terminate()

    def beat(self):
        """Song beat now (negative during the count-in), as seen on the projector."""
        return (time.monotonic() - self.t0 + LEAD - pre_roll()) / self.spb

    def _layout(self, key, line):
        """A line laid out like the score: each syllable on its own (hyphen kept), placed across the line by
        when it is sung. Made once per line: letters image (0..1, full picture width) and each syllable's
        x-range; the image's top is the text's top."""
        if key in self.cache:
            return self.cache[key]
        from PIL import Image, ImageDraw, ImageFont
        width = self.size[0]
        draw = ImageDraw.Draw(Image.new("L", (1, 1)))
        texts = [syl for syl, _b, _n in line]
        usable = width * LINE_WIDTH
        first = line[0][1]
        span = max(line[-1][1] - first, 1e-6)
        font = self.font

        def place(font, spread):
            """Syllables at their timing spread over `spread` pixels, pushed right where they'd touch."""
            widths = [draw.textlength(t, font=font) for t in texts]
            gap = font.size * MIN_GAP
            xs = []
            for i, (_syl, start, _n) in enumerate(line):
                x = (start - first) / span * spread
                if xs:
                    x = max(x, xs[-1] + widths[i - 1] + gap)
                xs.append(x)
            return xs, widths, xs[-1] + widths[-1]

        xs, widths, extent = place(font, 0.0)              # tightest possible
        if extent > usable:                                # doesn't fit even packed: smaller font
            font = ImageFont.truetype(FONT, max(10, int(font.size * usable / extent)))
            xs, widths, extent = place(font, 0.0)
        else:
            # The widest timing spread that still fits (binary search).
            lo, hi = 0.0, usable
            for _ in range(20):
                mid = (lo + hi) / 2
                if place(font, mid)[2] <= usable:
                    lo = mid
                else:
                    hi = mid
            xs, widths, extent = place(font, lo)
        _, top, _, bottom = draw.textbbox((0, 0), "ÅÄÖjgBbdl", font=self.font)
        left = (width - extent) / 2
        h = bottom - top + 4
        letters = Image.new("L", (width, h))
        d = ImageDraw.Draw(letters)
        ranges = []
        for text, x, w in zip(texts, xs, widths):
            d.text((left + x, 2 - top), text, font=font, fill=255)
            ranges.append((left + x, left + x + w))
        self.cache[key] = (np.asarray(letters, dtype=np.float32) / 255.0, ranges)
        return self.cache[key]

    def _blit(self, img, piece, levels, centre_y, opacity=1.0, rule=None):
        """Draw a laid-out line with its text centred at centre_y, each syllable at its grey level.
        rule = (progress 0..1) draws the thin line under it, white up to that point."""
        letters, ranges = piece
        h, w = letters.shape
        y = int(centre_y - h / 2)
        if y < 0 or y + h > self.size[1]:
            return
        grey = np.zeros(w, dtype=np.float32)
        for (a, b), level in zip(ranges, levels):
            grey[int(a):int(b) + 2] = level
        region = img[y:y + h].astype(np.float32)
        a = (letters * opacity)[..., None]
        img[y:y + h] = (region * (1 - a) + grey[None, :, None] * a).astype(np.uint8)
        if rule is not None and RULE:
            x0, x1 = int(ranges[0][0]), int(ranges[-1][1])
            ry = y + h + int(self.font.size * RULE_GAP)
            if ry + 1 < self.size[1]:
                split = int(x0 + (x1 - x0) * rule)
                line = img[ry:ry + 1]
                line[:, x0:x1] = (line[:, x0:x1] * (1 - 0.6 * opacity) + UNSUNG * 0.6 * opacity).astype(np.uint8)
                line[:, x0:split] = (line[:, x0:split] * (1 - opacity) + SUNG * opacity).astype(np.uint8)

    def _draw_row(self, img, row, bottom, beat, opacity):
        """One score row with its bottom at y=bottom, centred: every lyric box filled BOX_WAITING, turning
        BOX_SUNG all at once when its syllable starts (and staying so), then the ink on top; the paper
        around the boxes stays see-through."""
        ink, (height, width) = row["ink"], img.shape[:2]
        h, w = ink.shape
        x, y = (width - w) // 2, int(bottom) - h
        top, end = max(y, 0), min(y + h, height)          # only the part on screen
        if end <= top or opacity <= 0:
            return
        cut = top - y
        region = img[top:end, x:x + w].astype(np.float32)
        waiting = np.array(BOX_WAITING, dtype=np.float32)
        sung = np.array(BOX_SUNG, dtype=np.float32)
        for (x0, y0, x1, y1, start, _beats) in row["boxes"]:
            colour = sung if beat >= start else waiting
            box = region[max(y0 - cut, 0):max(y1 - cut, 0), x0:x1]
            box += (colour - box) * opacity
        region *= 1.0 - ink[cut:cut + (end - top), :, None] * opacity
        img[top:end, x:x + w] = region.astype(np.uint8)

    def _overlay_scroll(self, img, beat):
        """All rows stacked like a long strip, scrolling upward: each row is in the middle of the screen
        halfway through its singing, moving smoothly in between; soft fades at the top and bottom edges."""
        height = self.size[1]
        if not hasattr(self, "strip"):
            gap = int(height * SCROLL_ROW_GAP)
            bottoms, y = [], 0
            for r in self.rows:
                y += r["ink"].shape[0] + gap
                bottoms.append(y)
            anchors = [b - r["ink"].shape[0] * 0.5 for b, r in zip(bottoms, self.rows)]   # row centres
            starts = [r["start"] for r in self.rows] + [self.total]
            times = [(starts[i] + starts[i + 1]) / 2 for i in range(len(self.rows))]
            self.strip = (bottoms, np.array(times), np.array(anchors))
        bottoms, times, anchors = self.strip
        offset = float(np.interp(beat, times, anchors))      # strip position now in the middle
        mid, edge = height * POSITION, height * SCROLL_EDGE
        for r, b in zip(self.rows, bottoms):
            bottom = b - offset + mid
            centre = bottom - r["ink"].shape[0] / 2
            opacity = min(1.0, max(0.0, min(centre, height - centre) / edge)) if edge else 1.0
            self._draw_row(img, r, bottom, beat, opacity)
        if BIG_TEXT:
            self.big_y = height * POSITION
            self._draw_big_text(img, beat)
        return img

    def _overlay_score(self, img):
        beat = self.beat()
        if beat > self.total + 2:
            return img
        if SCROLL:
            return self._overlay_scroll(img, beat)
        # Rows in groups of ROWS_AT_ONCE (1-4, 5-8, ...). Shortly after the last syllable of a group starts,
        # the whole next group replaces it, like turning a page. The first group shows from the very start.
        n = ROWS_AT_ONCE
        if not hasattr(self, "switches"):
            self.switches = []
            for g in range(0, len(self.rows) - n, n):
                last = self.rows[g + n - 1]["boxes"][-1][4]
                nxt = self.rows[g + n]["start"]
                self.switches.append(min(last + SWITCH_AFTER / self.spb, nxt - 0.25))
        group = sum(1 for t in self.switches if beat >= t)
        if group:
            since = self.switches[group - 1]
            opacity = min(1.0, max(0.0, (beat - since) * self.spb / SWITCH_FADE)) if SWITCH_FADE > 0 else 1.0
        else:
            opacity = 1.0
        height = self.size[1]
        # The four rows centred on the screen; the big text line sits between rows BIG_BETWEEN and
        # BIG_BETWEEN+1 (3 and 4).
        top = height * POSITION - n * self.row_step / 2
        self.big_y = top + BIG_BETWEEN * self.row_step
        for slot in range(n):
            i = group * n + slot
            if i < len(self.rows):
                self._draw_row(img, self.rows[i], int(top + (slot + 1) * self.row_step), beat, opacity)
        if BIG_TEXT:
            self._draw_big_text(img, beat)
        return img

    def _big_line(self, index):
        """The big text line for song line `index`, made once: letters (0..1), outline (0..1), word x-ranges."""
        key = ("big", index)
        if key in self.cache:
            return self.cache[key]
        from PIL import Image, ImageDraw, ImageFont
        width, height = self.size
        words = [w for w, _s, _e in self.words[index]]
        text = " ".join(words)
        size = int(height * BIG_SIZE)
        while True:
            font = ImageFont.truetype(BIG_FONT, size)
            draw = ImageDraw.Draw(Image.new("L", (1, 1)))
            x0, y0, x1, y1 = draw.textbbox((0, 0), text, font=font, stroke_width=BIG_STROKE)
            if x1 - x0 <= width * 0.94 or size < 12:
                break
            size = int(size * 0.95)
        w, h = x1 - x0 + 4, y1 - y0 + 4
        letters, outline = Image.new("L", (w, h)), Image.new("L", (w, h))
        ImageDraw.Draw(outline).text((2 - x0, 2 - y0), text, font=font, fill=255,
                                     stroke_width=BIG_STROKE, stroke_fill=255)
        ImageDraw.Draw(letters).text((2 - x0, 2 - y0), text, font=font, fill=255)
        ranges = []
        for i, word in enumerate(words):
            a = draw.textlength(" ".join(words[:i]) + (" " if i else ""), font=font) + 2 - x0
            ranges.append((a, a + draw.textlength(word, font=font)))
        self.cache[key] = (np.asarray(letters, np.float32) / 255.0, np.asarray(outline, np.float32) / 255.0, ranges)
        return self.cache[key]

    def _draw_big_text(self, img, beat):
        """The current lyric line, large, across the middle; only the word being sung in BIG_ACTIVE."""
        if beat < -COUNT_IN * BEATS_PER_BAR:
            return
        current = 0
        for i, line in enumerate(self.lines):
            if beat >= line[0][1] - BIG_AHEAD:
                current = i
        letters, outline, ranges = self._big_line(current)
        words = self.words[current]
        active = None
        for k, (_w, start, _end) in enumerate(words):
            if beat >= start:
                active = k
        h, w = letters.shape
        width, height = self.size
        centre = getattr(self, "big_y", height * POSITION)
        x, y = (width - w) // 2, int(centre - h / 2)
        colour = np.empty((w, 3), np.float32)
        colour[:] = BIG_COLOR
        if active is not None:
            a, b = ranges[active]
            colour[int(a):int(b) + 1] = BIG_ACTIVE
        region = img[y:y + h, x:x + w].astype(np.float32)
        edge = np.clip(outline - letters, 0, 1)[..., None]      # the outline ring around the letters
        region = region * (1.0 - outline[..., None]) + np.array(BIG_OUTLINE, np.float32) * edge
        region += colour[None] * letters[..., None]
        img[y:y + h, x:x + w] = np.clip(region, 0, 255).astype(np.uint8)

    def overlay(self, img):
        """Draw the lyrics onto img (BGR uint8, in place) for the current moment."""
        if self.t0 is None:
            return img
        if STYLE == "score":
            return self._overlay_score(img)
        beat = self.beat()
        height = self.size[1]
        line_h = int(self.font.size * 1.9)
        y_cur = height * POSITION
        fade_beats = WORD_FADE / self.spb
        if beat < 0:                                       # count-in: 4 3 2 1 above the first line
            count = int(-beat // 1) + 1
            if count <= BEATS_PER_BAR:
                self._blit(img, self._layout(("count", count), [(str(count), 0.0, 1.0)]), [UNSUNG], y_cur - line_h)
        current = None
        for i, line in enumerate(self.lines):
            end = line[-1][1] + line[-1][2]
            if beat < end or i == len(self.lines) - 1:
                current = i if beat >= line[0][1] - SHOW_AHEAD or i == 0 else max(i - 1, 0)
                break
        if current is None or beat > self.total + 2:
            return img
        line = self.lines[current]
        # A whole word turns from grey to white (over WORD_FADE) when its first syllable starts.
        levels, word_start = [], None
        for syl, start, _n in line:
            if word_start is None:
                word_start = start
            levels.append(UNSUNG + (SUNG - UNSUNG) * min(1.0, max(0.0, (beat - word_start) / fade_beats)))
            if not syl.endswith("-"):
                word_start = None
        appear = line[0][1] - SHOW_AHEAD
        prev_end = self.lines[current - 1][-1][1] + self.lines[current - 1][-1][2] if current else -1e9
        shown_since = max(appear, prev_end) if current else -COUNT_IN * BEATS_PER_BAR
        opacity = min(1.0, max(0.0, (beat - shown_since) * self.spb / LINE_FADE))
        first, last_end = line[0][1], line[-1][1] + line[-1][2]
        progress = min(1.0, max(0.0, (beat - first) / (last_end - first)))
        self._blit(img, self._layout(current, line), levels, y_cur, opacity, rule=progress)
        if current + 1 < len(self.lines):
            nxt = self.lines[current + 1]
            self._blit(img, self._layout(current + 1, nxt), [NEXT] * len(nxt), y_cur + line_h, opacity)
        return img

def main():
    """Timing test without an effect: print each line when it is due, with the clicks."""
    k = Karaoke(704, 474)
    print(f"{len(k.lines)} lines, {k.total:g} beats = {k.total * k.spb:.0f} s at {TEMPO:g} bpm")
    if "--check" in sys.argv:
        for line in k.lines:
            print(f"beat {line[0][1]:6.1f}  {display_words(line)}")
        return
    k.start()
    try:
        for line in k.lines:
            while k.beat() < line[0][1]:
                time.sleep(0.01)
            print(display_words(line), flush=True)
        while k.player.poll() is None:
            time.sleep(0.2)
    except KeyboardInterrupt:
        k.stop()


if __name__ == "__main__":
    main()
