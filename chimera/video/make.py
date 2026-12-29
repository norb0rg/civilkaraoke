#!/usr/bin/env python3
"""Makes a karaoke video: a looped video at the bottom, the sheet's text scrolling over it in white, its words filling with colour one by
one as they are sung, and the backing track. All timing comes from the song file; the sound is only added, never listened to.

  ~/vision/.venv/bin/python ~/karaoke/video/make.py agony --base ~/Videos/city.mp4 --out ~/Videos/agony.mp4
  ... --still 20 picture.jpg      only the picture at 20 seconds, to see how it looks
  ... --from 10 --to 25           only that part
  ... --chimera male              Chimera sings too, with its moving head beside the text (a voice that is ready in the Singer tab)
  ... --big                       also the line being sung, large in the middle
  ... --vocals                    with the original singer, to check the timing

The sheet is the "(karaoke)" PDF of the song file ("sheet:" in its head), or --sheet."""
import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent.parent))
import head as heads
import sing
import song as songs
import sheet

W, H, FPS = 1920, 1080, 30
LEAD = 3.0                  # seconds of picture before the sound starts: the first words come early in some songs
CROSS = 1.5                 # seconds the end of the base video melts into its beginning
FILL = (0, 255, 182)        # BGR, the colour of sung words (#B6FF00)
HEAD = (30, 790, 1080)      # with Chimera: the head's left side, width and height
HEAD_LINE, HEAD_TEXT, HEAD_WIDTH = .567, (850, 1880), 1030      # then the text is at the height of the mouth, from x to x, and this wide
VOICE_DB, MUSIC_DB = 1, -7  # with Chimera: how much louder or softer the two get
SHEET_WIDTH = .70           # the widest line of the scrolling text, as a share of the picture
SHADOW = .6                 # how dark the soft shadow behind the text is, 0..1
EDGE = .16                  # the scrolling text fades out over this share of the height, at the top and bottom
SMOOTH = 1.2                # seconds over which changes in scrolling speed are spread
UNDER = .06                 # how much of the scrolling text is left behind the big line, 0..1
# The big line looks like the one in ~/vision/karaoke
FONT = "/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf"
SIZE, WIDEST = .13, .92     # letter height and widest line, as shares of the picture
WHITE, SUNG, OUTLINE, STROKE = (255, 255, 255), (0, 255, 182), (255, 70, 20), 3      # BGR; SUNG = the word being sung
AHEAD, AFTER, FADE = 3.0, 1.0, .18      # beats it shows before its first and after its last word at most; seconds to fade


def base_loop(video, skip):
    """The video in our size, with its end melted into its beginning so that it can repeat without a jump."""
    keep = Path.home() / ".cache/karaoke"
    keep.mkdir(parents=True, exist_ok=True)
    out = keep / (hashlib.sha1(f"{video}{video.stat().st_mtime_ns}{W}{H}{FPS}{CROSS}{skip}".encode()).hexdigest()[:12] + ".mp4")
    if not out.exists():
        long = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video], capture_output=True, text=True, check=True).stdout) - skip
        fit = f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}:(iw-ow)/2:ih-oh"
        part = out.with_suffix(".part.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(skip), "-i", video, "-an", "-filter_complex",
                        f"[0:v]{fit},split[a][b];[a]trim=start={CROSS},setpts=PTS-STARTPTS,fps={FPS}[a1];[b]trim=end={CROSS},setpts=PTS-STARTPTS,fps={FPS}[b1];"
                        f"[a1][b1]xfade=duration={CROSS}:offset={long - 2 * CROSS}", "-c:v", "libx264", "-crf", "15", "-preset", "veryfast", "-pix_fmt", "yuv420p", part], check=True)
        part.rename(out)
    return out


class Sheet:
    """The scrolling text."""

    def __init__(self, pdf, song, lines, beside=False):
        """beside: the text stands to the right of the head."""
        ink, places = sheet.load(pdf, lines) if pdf else sheet.stored(song)
        k = (HEAD_WIDTH if beside else W * SHEET_WIDTH) / ink.shape[1]
        self.middle = H * (HEAD_LINE if beside else .5)
        ink = cv2.resize(ink, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC).clip(0, 1)
        self.pad = H
        side = 40
        self.ink = np.pad(ink, ((H, H), (side, side)))
        self.shadow = np.clip(cv2.GaussianBlur(self.ink, (0, 0), 9) * 2.2, 0, 1)
        self.w = self.ink.shape[1]
        # Most lines are shorter than the widest one; the usual line is what stands in the middle.
        usual = np.median([np.flatnonzero(self.ink[H + int(a * k):H + int(b * k)].max(0) > .5)[-1] for a, b, _ in places])
        self.x = HEAD_TEXT[0] - side if beside else int(min((W - usual - side) / 2, W - self.w))
        # Every word: its place, and when how much of it is sung: [(seconds, share)], syllable by syllable
        sec, self.words = 60 / song["bpm"], []
        for line, (a, b, spots) in zip(song["lines"], places):
            word = []
            for s in line["syllables"]:
                word.append(s)
                if not s["joined"]:
                    x0, x1 = spots.pop(0)
                    letters, steps, done = sum(len(p["text"]) for p in word), [], 0
                    for p in word:
                        steps.append((p["start"] * sec, done / letters)); done += len(p["text"])
                        steps.append((min(p["end"], p["start"] + 1.5) * sec, done / letters))        # a long note: filled soon, then held
                    self.words.append((slice(H + int(a * k) - 8, H + int(b * k) + 9), side + int(x0 * k) - 2, side + int(x1 * k) + 3, *zip(*steps)))
                    word = []
        self.filled = np.zeros_like(self.ink)
        self.share = [0.0] * len(self.words)
        # Each line is in the middle halfway through its singing. Before and after, the text keeps about the speed it has in the song.
        when = [(l["start"] + l["end"]) / 2 * sec for l in song["lines"]]
        where = [(a + b) / 2 * k for a, b, _ in places]
        speed = (where[-1] - where[0]) / (when[-1] - when[0])
        when, where = [when[0] - 30, *when, song["beats"] * sec], [where[0] - 30 * speed, *where, ink.shape[0]]
        self.times = np.arange(when[0], when[-1] + 30, 1 / FPS)
        raw = np.interp(self.times, when, where)
        n = int(4 * SMOOTH * FPS)
        bell = np.exp(-.5 * (np.arange(-n, n + 1) / (SMOOTH * FPS)) ** 2)
        self.way = np.convolve(np.pad(raw, n, mode="edge"), bell / bell.sum(), "valid")
        y = np.arange(H, dtype=np.float32)
        self.edge = np.clip(np.minimum(y, H - y) / (H * EDGE), 0, 1)[:, None]

    def draw(self, picture, t, under):
        """under: for every row of the picture, how much of the text shows there."""
        for i, (rows, x0, x1, when, share) in enumerate(self.words):
            now = float(np.interp(t, when, share))
            if now != self.share[i]:
                self.share[i] = now
                edge = x0 + (x1 - x0) * now
                self.filled[rows, x0:x1] = np.clip(edge - np.arange(x0, x1), 0, 1)
        middle = self.pad + float(np.interp(t, self.times, self.way)) + H / 2 - self.middle
        at = ((self.w - 1) / 2, middle)                      # parts of a pixel too, so that slow scrolling is smooth
        share = self.edge * under
        ink = cv2.getRectSubPix(self.ink, (self.w, H), at) * share
        dark = 1 - cv2.getRectSubPix(self.shadow, (self.w, H), at) * share * SHADOW
        area = picture[:, self.x:self.x + self.w]
        keep = dark * (1 - ink)
        sung = cv2.getRectSubPix(self.filled, (self.w, H), at)
        text = cv2.merge([ink * (255 - sung * (255 - c)) for c in FILL])
        area[:] = cv2.convertScaleAbs(cv2.multiply(area.astype(np.float32), cv2.merge([keep] * 3)) + text)


class Big:
    """The line being sung, large, in the middle."""

    def __init__(self, song):
        self.sec, self.lines = 60 / song["bpm"], []
        for line in song["lines"]:
            words = []
            for i, s in enumerate(line["syllables"]):
                if not i or not line["syllables"][i - 1]["joined"]:
                    words.append(["", s["start"], 0])
                words[-1][0] += s["text"]
                words[-1][2] = s["end"]
            self.lines.append({"words": words, "from": line["start"] - AHEAD, "to": line["end"] + AFTER, **self.letters([w[0] for w in words])})
        # Close together, the next line takes over in the middle of the rest between the two.
        for a, b in zip(self.lines, self.lines[1:]):
            if a["to"] > b["from"]:
                a["to"] = b["from"] = max(a["words"][-1][2], b["words"][0][1] - 1.0) if b["words"][0][1] - a["words"][-1][2] > 0 else b["words"][0][1]

    def letters(self, words):
        text, size = " ".join(words), int(H * SIZE)
        while True:
            font = ImageFont.truetype(FONT, size)
            x0, y0, x1, y1 = font.getbbox(text, stroke_width=STROKE)
            if x1 - x0 <= W * WIDEST:
                break
            size -= 2
        top, bottom = font.getbbox("Ahgy", stroke_width=STROKE)[1::2]          # the same for every line, so they all stand at one height
        pad = 40
        big = (x1 - x0 + 2 * pad, bottom - top + 2 * pad)
        at = (pad - x0, pad - top)
        ink, full = Image.new("L", big), Image.new("L", big)
        ImageDraw.Draw(ink).text(at, text, font=font, fill=255)
        ImageDraw.Draw(full).text(at, text, font=font, fill=255, stroke_width=STROKE, stroke_fill=255)
        ink, full = (np.asarray(i, np.float32) / 255 for i in (ink, full))
        spots = []
        for i, word in enumerate(words):
            a = at[0] + font.getlength(" ".join(words[:i]) + (" " if i else ""))
            spots.append((int(a) - 1, int(a + font.getlength(word)) + 2))
        return {"ink": ink, "full": full, "spots": spots, "shadow": np.clip(cv2.GaussianBlur(full, (0, 0), 14) * 1.5, 0, 1)}

    def shown(self, t):
        """[(line, how visible 0..1)] at t seconds from bar 1."""
        out = []
        for line in self.lines:
            a, b = line["from"] * self.sec, line["to"] * self.sec
            seen = min((t - a) / FADE, (b + FADE - t) / FADE, 1)
            if seen > 0:
                out.append((line, seen))
        return out

    def draw(self, picture, t, line, seen):
        h, w = line["ink"].shape
        x, y = (W - w) // 2, (H - h) // 2
        # The word being sung; a word stays lit until the next one, but not through a rest.
        colour = np.full((w, 3), WHITE, np.float32)
        beat = t / self.sec
        for (_, start, end), (a, b) in zip(line["words"], line["spots"]):
            if start <= beat < end:
                colour[a:b] = SUNG
        x0, x1 = max(x, 0), min(x + w, W)
        cut = slice(x0 - x, x1 - x)
        ink, full, shadow = (line[n][:, cut, None] * seen for n in ("ink", "full", "shadow"))
        area = picture[y:y + h, x0:x1]
        new = area * (1 - shadow * SHADOW) * (1 - full) + np.array(OUTLINE, np.float32) * np.clip(full - ink, 0, 1) + colour[None, cut] * ink
        area[:] = new.clip(0, 255).astype(np.uint8)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("song")
    a.add_argument("--base", type=Path, required=True)
    a.add_argument("--skip", type=float, default=0.0, help="leave out this many seconds at the start of the base video")
    a.add_argument("--out", type=Path)
    a.add_argument("--sheet", type=Path)
    a.add_argument("--chimera", choices=sing.KINDS)
    a.add_argument("--big", action="store_true")
    a.add_argument("--vocals", action="store_true")
    a.add_argument("--still", nargs=2, metavar=("SECONDS", "PICTURE"))
    a.add_argument("--from", dest="first", type=float, default=0.0)
    a.add_argument("--to", dest="last", type=float)
    a = a.parse_args()
    path = songs.SONGS / f"{a.song}.song"
    song = songs.load(path)
    pdf = a.sheet           # another PDF than the song's own; else the song's saved text (sheet.stored)
    lines = ["".join(s["text"] + ("" if s["joined"] else " ") for s in l["syllables"]).strip() for l in song["lines"]]
    text, big, loop = Sheet(pdf, song, lines, bool(a.chimera)), Big(song) if a.big else None, base_loop(a.base, a.skip)
    if a.chimera:
        if not sing.ready(song, a.chimera):
            sys.exit("Chimera has not prepared this voice yet: press Play with it in the Singer tab.")
        # seconds from bar 1 at the first picture: before bar 1 the head waits
        head = heads.film(sing.moves(song, a.chimera), a.chimera.removesuffix("+ring"), HEAD[1], HEAD[2], FPS)
        # behind the head the picture is darker, so that its thin lines stand out
        shade = 1 - .55 * np.clip((HEAD[0] + HEAD[1] + 120 - np.arange(W, dtype=np.float32)) / 300, 0, 1)
        shade = cv2.merge([np.repeat(shade[None], H, 0)] * 3)
    track = song["tracks"]["vocals" if a.vocals else "music"]
    sound = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", track], capture_output=True, text=True, check=True).stdout)
    end = LEAD + sound
    rows = np.abs(np.arange(H, dtype=np.float32) - H / 2)[:, None]

    def picture(frame, at, face=None):
        t = at - LEAD - song["trackStart"]                  # seconds from bar 1
        if face is not None:
            frame = cv2.convertScaleAbs(cv2.multiply(frame.astype(np.float32), shade))
            area = frame[:, HEAD[0]:HEAD[0] + HEAD[1]]
            area[:] = 255 - cv2.multiply(255 - area, 255 - face, scale=1 / 255)                # light on light
        shown = big.shown(t) if big else []
        there = min(1.0, sum(seen for _, seen in shown))
        tall = max((l["ink"].shape[0] / 2 - 40 for l, _ in shown), default=0) + 14
        band = np.clip((rows - tall) / 50, 0, 1) if shown else 1.0
        text.draw(frame, t, 1 - there * (1 - UNDER) * (1 - band) if shown else np.ones_like(rows))
        for line, seen in shown:
            big.draw(frame, t, line, seen)
        light = min(1.0, at / 1.0, (end - at) / 3.0)         # from and to black
        return frame if light >= 1 else cv2.convertScaleAbs(frame, alpha=max(light, 0))

    def faces(first):
        """The head's pictures, from the moment in the video given; before bar 1 and after the last note it keeps still."""
        if not a.chimera:
            while True:
                yield None
        start = round((first - LEAD - song["trackStart"]) * FPS)
        read = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", str(max(start, 0) / FPS), "-i", head, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
        size, face = HEAD[1] * HEAD[2] * 3, None
        try:
            while True:
                if face is None or start > 0:
                    data = read.stdout.read(size)
                    face = np.frombuffer(data, np.uint8).reshape(HEAD[2], HEAD[1], 3) if len(data) == size else face
                start += 1
                yield face
        finally:
            read.kill()

    def frames(first):
        long = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", loop], capture_output=True, text=True, check=True).stdout)
        read = subprocess.Popen(["ffmpeg", "-v", "error", "-stream_loop", "-1", "-ss", str(first % long), "-i", loop, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
        try:
            while True:
                yield np.frombuffer(read.stdout.read(W * H * 3), np.uint8).reshape(H, W, 3).copy()
        finally:
            read.kill()

    if a.still:
        at = float(a.still[0])
        cv2.imwrite(a.still[1], picture(next(frames(at)), at, next(faces(at))))
        return
    first, last = a.first, min(a.last or end, end)
    part = a.out.with_name("." + a.out.stem + ".part.mp4")
    trim = f"apad,atrim={first}:{last},asetpts=PTS-STARTPTS[a]"
    late = lambda seconds: f"adelay={round(seconds * 1000)}:all=1" if seconds >= 0 else f"atrim=start={-seconds},asetpts=PTS-STARTPTS"
    sounds, mix = ["-i", track], f"[1:a]{late(LEAD)},{trim}"
    if a.chimera:                                            # its recording starts at bar 1
        sounds += ["-i", sing.target(song, a.chimera)]
        mix = (f"[1:a]aresample=48000,volume={MUSIC_DB}dB,{late(LEAD)}[m];[2:a]aresample=48000,aformat=channel_layouts=stereo,volume={VOICE_DB}dB,{late(LEAD + song['trackStart'])}[v];"
               f"[m][v]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=.9:level=0,{trim}")
    # MP3 sound: the preview in VS Code cannot play AAC
    write = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", *sounds,
                              "-filter_complex", mix, "-map", "0:v", "-map", "[a]",
                              "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "libmp3lame", "-b:a", "256k", "-movflags", "+faststart", part], stdin=subprocess.PIPE)
    total = int((last - first) * FPS)
    for i, frame, face in zip(range(total), frames(first), faces(first)):
        write.stdin.write(picture(frame, first + i / FPS, face).tobytes())
        if i % (FPS * 10) == 0:
            print(f"{100 * i // total}%", flush=True)
    write.stdin.close()
    if write.wait():
        part.unlink(missing_ok=True)
        sys.exit("ffmpeg could not write the video")
    part.rename(a.out)
    print(a.out)


if __name__ == "__main__":
    main()
