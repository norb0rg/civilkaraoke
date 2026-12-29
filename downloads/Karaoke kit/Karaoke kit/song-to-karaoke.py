#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11,<3.13"
# dependencies = [
#   "numpy<2.3", "scipy", "setuptools<81",
#   "torch>=2.4,<2.9", "torchaudio>=2.4,<2.9", "torchcodec<0.8",
#   "demucs==4.1.0", "beat-this==1.1.0", "lv-chordia==1.1.0",
#   "faster-whisper==1.2.1", "imageio-ffmpeg", "certifi",
# ]
# [tool.uv.sources]
# torch = [{ index = "pytorch-cpu", marker = "sys_platform == 'linux'" }]
# torchaudio = [{ index = "pytorch-cpu", marker = "sys_platform == 'linux'" }]
# [[tool.uv.index]]
# name = "pytorch-cpu"
# url = "https://download.pytorch.org/whl/cpu"
# explicit = true
# ///
"""
Turns recordings into songs for the karaoke player.

    uv run song-to-karaoke.py song.mp3 [more songs ...]

Finds beats, tempo, 3/4 or 4/4, chords, key and sung words with their timing,
and adds the result to karaoke-songs.txt. In the player: Open songbook, Add new songs.

If you have the lyrics, save them as a text file with the same name as the song
(My song.mp3 and My song.txt). They are then used instead of the guessed words.
Chords in that file are ignored.

Straight from Civil Radio (Navidrome), into the folder civil-radio:

    uv run song-to-karaoke.py --radio                 every new song in the playlist "Karaoke"
    uv run song-to-karaoke.py --radio "band or song"  search, then choose
    uv run song-to-karaoke.py --all                   everything new on Civil Radio
"""
import argparse, contextlib, difflib, getpass, hashlib, io, json, os, re, secrets, ssl, subprocess, sys, tempfile, unicodedata, warnings, logging
import concurrent.futures, concurrent.futures.process, multiprocessing
import urllib.error, urllib.parse, urllib.request
from pathlib import Path

warnings.filterwarnings("ignore")
logging.disable(logging.WARNING)
NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
STEP = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)


def say(text):
    print("  " + text, flush=True)


def apart(work, *args):
    """Runs one step in a process of its own, so its memory is given back afterwards."""
    with concurrent.futures.ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
        try:
            return pool.submit(work, *args).result()
        except concurrent.futures.process.BrokenProcessPool:
            raise RuntimeError("ran out of memory")


# ---------- audio ----------
def load(path, rate, channels):
    import imageio_ffmpeg, numpy as np
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(path), "-vn", "-ac", str(channels), "-ar", str(rate), "-f", "f32le", "-"]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode or not p.stdout:
        raise RuntimeError("couldn't read the audio: " + p.stderr.decode(errors="replace").strip()[:200])
    return np.frombuffer(p.stdout, np.float32).reshape(-1, channels).T.copy()


def isolate_vocals(path):
    """Only the singing, at 16 kHz mono, so the words are easier to hear."""
    import torch, torchaudio
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    model = get_model("htdemucs").eval()
    x = torch.from_numpy(load(path, model.samplerate, 2))
    mean, std = x.mean(), x.std() + 1e-8
    device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
    for dev in dict.fromkeys([device, "cpu"]):
        try:
            with torch.no_grad():
                out = apply_model(model, ((x - mean) / std)[None], device=dev, split=True, overlap=0.1)[0]
            break
        except RuntimeError:
            if dev == "cpu":
                raise
    v = (out[model.sources.index("vocals")] * std + mean).mean(0)
    return torchaudio.functional.resample(v, model.samplerate, 16000).numpy()


# ---------- beats ----------
def find_beats(path):
    from beat_this.inference import Audio2Beats
    import numpy as np
    beats, downs = Audio2Beats(checkpoint_path="final0", device="cpu", dbn=False)(load(path, 22050, 1)[0], 22050)
    beats, downs = np.asarray(beats, float), np.asarray(downs, float)
    if len(beats) < 16 or len(downs) < 3:
        raise RuntimeError("couldn't find a steady beat")
    gap = np.median(np.diff(beats))
    # fill in beats that were missed, drop ones that are too close
    full = [beats[0]]
    for b in beats[1:]:
        n = round((b - full[-1]) / gap)
        if n < 1:
            continue
        full += list(np.linspace(full[-1], b, n + 1)[1:])
    beats = np.array(full)
    where = [int(np.argmin(abs(beats - d))) for d in downs]
    steps = np.diff(where)
    three, four = np.sum(steps == 3), np.sum((steps == 4) | (steps == 2))
    per_bar = 3 if three > four else 4
    votes = np.bincount([w % per_bar for w in where], minlength=per_bar)
    first = int(np.argmax(votes))
    steady = votes.max() / votes.sum()
    # tempo from the middle 80 % of the beat gaps
    d = np.sort(np.diff(beats)); cut = len(d) // 10
    bpm = 60 / np.mean(d[cut:len(d) - cut])
    return beats, first, per_bar, bpm, steady


class Grid:
    """Turns seconds into beats, counted from the first bar line."""
    def __init__(self, beats, first):
        import numpy as np
        self.t, self.n, self.gap = beats, np.arange(len(beats)) - first, float(np.median(np.diff(beats)))

    def __call__(self, sec):
        import numpy as np
        if sec <= self.t[0]:
            return float(self.n[0] - (self.t[0] - sec) / self.gap)
        if sec >= self.t[-1]:
            return float(self.n[-1] + (sec - self.t[-1]) / self.gap)
        return float(np.interp(sec, self.t, self.n))


# ---------- chords ----------
def pc(name):
    return (STEP[name[0]] + name.count("#") - name.count("b")) % 12


def simple_chord(label):
    """'A:min7/b3' -> (root, 'm7'), kept to chords that are quick to read; None for no chord"""
    m = re.match(r"^([A-G][#b]*)(?::([^/(]*))?", label)
    if not m:
        return None
    q = m[2] or "maj"
    kind = ("sus2" if q.startswith("sus2") else "sus4" if q.startswith("sus") else "dim" if q.startswith(("dim", "hdim")) else "aug" if q.startswith("aug")
            else "m7" if q.startswith("min") and "7" in q and "maj" not in q else "m" if q.startswith("min")
            else "maj7" if q.startswith("maj") and ("7" in q or "9" in q) else "7" if q[:1] in "79" or q[:2] in ("11", "13") else "")
    return pc(m[1]), kind


def find_chords(path):
    from lv_chordia.chord_recognition import chord_recognition
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "song.wav"
        import scipy.io.wavfile as w
        w.write(wav, 22050, load(path, 22050, 1)[0])
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            out = chord_recognition(str(wav))
    return [(float(c["start_time"]), float(c["end_time"]), simple_chord(c["chord"])) for c in out]


def chords_per_beat(segments, grid, total):
    """The chord that fills most of each beat; changes that last a single beat only count when clearly on it."""
    import numpy as np
    share = [dict() for _ in range(total)]
    for a, b, ch in segments:
        x, y = grid(a), grid(b)
        for i in range(max(0, int(np.floor(x))), min(total, int(np.ceil(y)))):
            part = min(y, i + 1) - max(x, i)
            if part > 0:
                share[i][ch] = share[i].get(ch, 0) + part
    line = [max(s, key=s.get) if s else None for s in share]
    for i in range(1, total - 1):                          # short flickers
        if line[i] != line[i - 1] and line[i] != line[i + 1] and share[i][line[i]] < 0.8:
            line[i] = line[i - 1] if share[i].get(line[i - 1], 0) >= share[i].get(line[i + 1], 0) else line[i + 1]
    for i in range(1, total):                              # a held chord with a new colour is the same chord
        if line[i] is None and line[i - 1] is not None and i + 1 < total and line[i + 1] is not None:
            line[i] = line[i - 1]
    return line


def on_the_bar(line, per_bar):
    """A change heard one beat before or after a bar line almost always belongs on it."""
    for b in range(per_bar, len(line), per_bar):
        end = min(len(line), b + per_bar)
        if line[b - 1] != line[b - 2] and line[b - 1] == line[b]:
            line[b - 1] = line[b - 2]                      # one beat early
        elif line[b] == line[b - 1] and end - b == per_bar and line[b + 1] != line[b] and len(set(line[b + 1:end])) == 1:
            line[b] = line[b + 1]                          # one beat late
    return line


MAJ = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
MIN = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
TONES = {"": [0, 4, 7], "m": [0, 3, 7], "7": [0, 4, 7, 10], "m7": [0, 3, 7, 10], "maj7": [0, 4, 7, 11], "dim": [0, 3, 6], "aug": [0, 4, 8], "sus4": [0, 5, 7], "sus2": [0, 2, 7]}


def find_key(line):
    import numpy as np
    h, on = np.zeros(12), np.zeros((12, 2))
    for ch in line:
        if ch:
            for t in TONES[ch[1]]:
                h[(ch[0] + t) % 12] += 1
            h[ch[0]] += 1
            on[ch[0], int(ch[1].startswith("m") and ch[1] != "maj7")] += 1
    if not h.any():
        raise RuntimeError("couldn't find any chords")
    on /= on.sum()
    known = [c for c in line if c]
    best = []
    for tonic in range(12):
        for minor, prof in enumerate((MAJ, MIN)):
            s = np.corrcoef(np.roll(h, -tonic), prof)[0, 1] + 0.8 * on[tonic, minor]
            s += 0.08 * sum(c[0] == tonic and (c[1].startswith("m") and c[1] != "maj7") == bool(minor) for c in (known[0], known[-1]))
            best.append((s, tonic, minor))
    return max(best)[1:]


# ---------- words ----------
def hear_words(vocals, language, size):
    import numpy as np
    from faster_whisper import WhisperModel
    if language == "auto":
        small = WhisperModel("small", device="cpu", compute_type="int8")
        language = small.detect_language(vocals, language_detection_segments=8, vad_filter=True)[0]
        del small
        say(f"Language: {language}")
    swedish = {"large": "KBLab/kb-whisper-large", "medium": "KBLab/kb-whisper-medium", "small": "KBLab/kb-whisper-small"}
    other = {"large": "deepdml/faster-whisper-large-v3-turbo-ct2", "medium": "medium", "small": "small"}
    model = WhisperModel((swedish if language == "sv" else other)[size], device="cpu", compute_type="int8")
    segments, _ = model.transcribe(vocals, language=language, word_timestamps=True, condition_on_previous_text=False, beam_size=5, vad_filter=False)
    words = []
    hop = 1600                                             # how loud the singing is, per 0.1 s
    loud = np.sqrt(np.array([np.mean(vocals[i:i + hop] ** 2) for i in range(0, len(vocals), hop)]) + 1e-12)
    floor = 0.06 * np.percentile(loud, 95)
    for s in segments:
        if s.compression_ratio > 3 or s.no_speech_prob > 0.9:
            continue
        for i, w in enumerate(s.words or []):
            text = re.sub(r"[\[\]{}|~_#]", "", w.word).strip()
            if text[:1] in "-'\u2019" and len(text) > 1 and words and i:      # "self" + "-aware"
                words[-1]["text"] += text; words[-1]["b"] = w.end; continue
            if loud[int(w.start * 10):int(w.end * 10) + 1].max(initial=0) < floor:
                continue                                   # words made up where nobody sings
            if re.search(r"\w", text):
                words.append(dict(text=text, a=w.start, b=max(w.end, w.start + 0.08), new=i == 0))
    return words, language


def plain(w):
    w = unicodedata.normalize("NFD", w.lower())
    return re.sub(r"[^\w]", "", "".join(c for c in w if not unicodedata.combining(c)))


def read_lyrics(path):
    from_file = []
    for raw in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if re.match(r"\s*[{#]", raw):
            continue
        l = re.sub(r"\[[^\]]*\]", "", raw)
        toks = [t for t in l.split() if re.search(r"\w", t)]
        if not toks or re.match(r"^(vers(e|en)?|refr\S*|ref|chorus|intro|outro|brygga|bridge|stick|solo)\s*\d*:?$", l.strip(), re.I):
            continue
        if all(re.match(r"^[A-H][#b]?(m|maj|min|dim|aug|sus|add|\d|/|[A-H#b])*$", t) for t in toks):
            continue                                       # a row of chords
        for i, t in enumerate(toks):
            from_file.append(dict(text=re.sub(r"[\[\]{}|~_]", "", t), new=i == 0))
    return from_file


def fit_lyrics(right, heard):
    """Gives the correct words the timing of the heard ones."""
    sm = difflib.SequenceMatcher(None, [plain(w["text"]) for w in right], [plain(w["text"]) for w in heard], autojunk=False)
    good = 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            good += i2 - i1
            for k in range(i2 - i1):
                right[i1 + k].update(a=heard[j1 + k]["a"], b=heard[j1 + k]["b"])
        elif op == "replace" and (i2 - i1) <= 3 * (j2 - j1):  # misheard words: share out the same stretch of time
            spans = [(h["a"], h["b"]) for h in heard[j1:j2]]
            n = i2 - i1
            for k in range(n):
                x, y = k * len(spans) / n, (k + 1) * len(spans) / n
                at = lambda p: spans[min(int(p), len(spans) - 1)][0] + (p - min(int(p), len(spans) - 1)) * (spans[min(int(p), len(spans) - 1)][1] - spans[min(int(p), len(spans) - 1)][0])
                right[i1 + k].update(a=at(x), b=max(at(y - 1e-6), at(x) + 0.08))
    # words nobody heard go evenly between their neighbours
    i = 0
    while i < len(right):
        if "a" in right[i]:
            i += 1; continue
        j = i
        while j < len(right) and "a" not in right[j]:
            j += 1
        lo = right[i - 1]["b"] if i else None
        hi = right[j]["a"] if j < len(right) else None
        n = j - i
        if lo is None:
            lo = max(0, (hi or 0) - 0.4 * n)
        if hi is None or hi - lo > 0.6 * n + 2:
            hi = lo + 0.4 * n if hi is None or i else hi
        step = max(0.08, (hi - lo) / n)
        for k in range(n):
            right[i + k].update(a=lo + k * step, b=lo + (k + 1) * step)
        i = j
    return right, good / max(1, len(right))


def tidy_times(words):
    for p, q in zip(words, words[1:]):
        q["a"] = max(q["a"], p["a"] + 0.05)
        p["b"] = max(p["a"] + 0.05, min(p["b"], q["a"]))
    return words


def break_lines(words, per_bar, own_lines):
    """Lines that fit the screen: at pauses, new sentences and before they get too long."""
    length = 0
    for i, w in enumerate(words):
        gap = w["x"] - words[i - 1]["y"] if i else 99
        if own_lines:
            brk = w["new"] or gap >= per_bar * 1.5
        else:
            brk = i == 0 or gap >= 1.5 or (w["new"] and length >= 14) or (length > 22 and gap >= 0.6) or length + len(w["text"]) > 38
        w["line"] = brk
        length = len(w["text"]) if brk else length + 1 + len(w["text"])


# ---------- writing the song ----------
def write_song(title, artist, key, bpm, per_bar, line, words):
    tonic, minor = key
    flat = ((tonic + 3) % 12 if minor else tonic) in (5, 10, 3, 8, 1)
    names = FLAT if flat else SHARP
    chord = lambda c: names[c[0]] + c[1] if c else "N.C."
    total = len(line)
    at = [[] for _ in range(total)]
    for w in words:
        at[min(total - 1, max(0, int(w["x"] + 0.12)))].append(w)     # a word sung just ahead of the beat belongs to it
    out, prev, sung_until = [], "start", None
    for b in range(0, total, per_bar):
        beats = range(b, b + per_bar)
        most = max(1, max(len(at[i]) for i in beats))
        cells = []
        for i in beats:
            for k in range(most):
                c = ""
                if k == 0 and line[i] != prev:
                    if not (prev == "start" and line[i] is None):
                        c = f"[{chord(line[i])}]"
                    prev = line[i]
                if k < len(at[i]):
                    w = at[i][k]
                    cells.append(("\n" if w["line"] else "") + c + w["text"]); sung_until = w["y"]
                else:
                    brk = sung_until is not None and i >= sung_until + 1
                    if brk:
                        sung_until = None
                    cells.append(("\n" if brk else "") + c + ".")
        if most == 1 and not any(at[i] for i in beats):              # bar without words: only write the chord changes
            changes = [i for i, c in enumerate(cells) if "[" in c]
            if changes in ([], [0]):
                cells = [cells[0]]
            elif per_bar == 4 and set(changes) <= {0, 2}:
                cells = [cells[0], cells[2]]
        out.append(" ".join(cells))
    text = "|" + " |".join(out)
    text = re.sub(r" *\n", "\n", text)
    head = [f"{{title: {title}}}"] + ([f"{{artist: {artist}}}"] if artist else [])
    head += [f"{{key: {NAMES[tonic]}{'m' if minor else ''}}}", f"{{bpm: {round(bpm)}}}", f"{{time: {per_bar}/4}}"]
    if words:
        head.append("{timing: " + ",".join(f"{max(0, w['x']):.2f}-{max(0.05, w['y']):.2f}" for w in words) + "}")
    return "\n".join(head) + "\n" + text + "\n"


def names_from(path):
    """Uses the tags in the file, or 'Artist - Title.mp3'."""
    import imageio_ffmpeg
    p = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(path), "-f", "ffmetadata", "-"], capture_output=True, text=True, errors="replace")
    tags = {k.lower(): v for k, _, v in (l.partition("=") for l in p.stdout.splitlines()) if v}
    stem = re.sub(r"[_]+", " ", path.stem).strip()
    a, sep, t = stem.partition(" - ")
    clean = lambda s: re.sub(r"[{}\\]", "", s).strip()
    return clean(tags.get("title") or (t if sep else stem)), clean(tags.get("artist") or (a if sep else ""))


# ---------- Civil Radio (Navidrome's Subsonic API) ----------
LOGIN = Path.home() / ".civil-radio-login.json"


class Radio:
    def __init__(self, address):
        self.saved = json.loads(LOGIN.read_text()) if LOGIN.exists() else {}
        if self.saved.get("address") != address:
            self.saved = {"address": address}

    def open(self, call, **params):
        import certifi
        # The login goes in the request body, so it doesn't end up in the server's address logs.
        data = urllib.parse.urlencode(dict(u=self.saved["user"], t=self.saved["token"], s=self.saved["salt"], v="1.16.1", c="karaoke", f="json", **params)).encode()
        return urllib.request.urlopen(urllib.request.Request(f"{self.saved['address']}/rest/{call}", data=data), timeout=60, context=ssl.create_default_context(cafile=certifi.where()))

    def get(self, call, **params):
        with self.open(call, **params) as f:
            out = json.load(f)["subsonic-response"]
        if out.get("status") != "ok":
            e = out.get("error", {})
            raise PermissionError("Wrong user name or password.") if e.get("code") in (40, 41) else RuntimeError(e.get("message", "Civil Radio didn't answer as expected."))
        return out

    def login(self):
        for attempt in range(3):
            if "token" not in self.saved:
                print(f"Log in to Civil Radio ({self.saved['address']})")
                self.saved["user"] = input("  User name: ").strip()
                self.saved["salt"] = secrets.token_hex(8)
                self.saved["token"] = hashlib.md5((getpass.getpass("  Password (nothing shows while you type): ") + self.saved["salt"]).encode()).hexdigest()
            try:
                self.get("ping")
            except PermissionError as e:
                say(str(e)); self.saved = {"address": self.saved["address"]}; continue
            fd = os.open(LOGIN, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(self.saved, f)
            return
        raise SystemExit("Couldn't log in.")

    def playlist(self, name):
        lists = self.get("getPlaylists").get("playlists", {}).get("playlist", [])
        for l in lists:
            if l["name"].strip().lower() == name.lower():
                return self.get("getPlaylist", id=l["id"])["playlist"].get("entry", [])
        raise SystemExit(f'There is no playlist called "{name}" that you can see. Create it in Civil Radio and add songs to it, or search: --radio "band or song"')

    def everything(self):
        n = 0
        while True:
            some = self.get("search3", query="", songCount=200, songOffset=n, albumCount=0, artistCount=0).get("searchResult3", {}).get("song", [])
            yield from some
            n += len(some)
            if len(some) < 200:
                return

    def search(self, words):
        found = self.get("search3", query=words, songCount=40, albumCount=0, artistCount=0).get("searchResult3", {}).get("song", [])
        if not found:
            raise SystemExit(f'Nothing found for "{words}".')
        for i, s in enumerate(found, 1):
            print(f"{i:3}  {s.get('artist', '')} - {s['title']}")
        pick = input("Numbers to get, such as 1 3 5-8, or all: ").strip().lower()
        if pick == "all":
            return found
        chosen = []
        for a, b in re.findall(r"(\d+)(?:\s*-\s*(\d+))?", pick):
            chosen += range(int(a), int(b or a) + 1)
        return [found[i - 1] for i in dict.fromkeys(chosen) if 1 <= i <= len(found)]

    def fetch(self, song, folder):
        """Saves the recording, and its lyrics if Civil Radio has them."""
        folder.mkdir(exist_ok=True)
        name = re.sub(r'[/\\:*?"<>|\x00-\x1f]', "_", f"{song.get('artist') or 'Unknown'} - {song['title']}")[:150].strip(". ")
        path = folder / f"{name}.{re.sub(r'[^a-z0-9]', '', song.get('suffix', 'mp3').lower()) or 'mp3'}"
        if not path.exists():
            part = path.with_name(path.name + ".part")
            for call, extra in (("download", {}), ("stream", {"format": "raw"})):   # downloads can be switched off on the server
                try:
                    with self.open(call, id=song["id"], **extra) as f:
                        if "json" in f.headers.get("Content-Type", "") or "xml" in f.headers.get("Content-Type", ""):
                            continue
                        with open(part, "wb") as g:
                            while block := f.read(1 << 18):
                                g.write(block)
                    part.replace(path); break
                except urllib.error.HTTPError:
                    continue
            else:
                raise RuntimeError("Civil Radio wouldn't send the recording")
        text = path.with_suffix(".txt")
        if not text.exists():
            try:
                found = self.get("getLyricsBySongId", id=song["id"]).get("lyricsList", {}).get("structuredLyrics", [])
                lines = [l.get("value", "") for l in found[0]["line"]] if found else []
                if any(l.strip() for l in lines):
                    text.write_text("\n".join(lines) + "\n", encoding="utf-8")
            except (RuntimeError, urllib.error.URLError):
                pass
        return path


def same(title, artist):
    return plain(title) + "|" + plain(artist or "")


def already_made(out):
    made = set()
    for s in (out.read_text(encoding="utf-8") if out.exists() else "").split("{new_song}"):
        t, a = re.search(r"\{title: (.*)\}", s), re.search(r"\{artist: (.*)\}", s)
        if t:
            made.add(same(t[1], a[1] if a else ""))
    return made


def from_radio(args):
    """Yields one downloaded song at a time."""
    radio = Radio(args.address.rstrip("/"))
    try:
        radio.login()
        songs = list(radio.everything()) if args.all else radio.playlist(args.playlist) if args.radio is True else radio.search(args.radio)
    except urllib.error.URLError as e:
        raise SystemExit(f"Couldn't reach Civil Radio at {args.address}: {getattr(e, 'reason', e)}")
    made = already_made(args.out)
    # songs that failed are not tried again every night
    notes = args.out.with_name(args.out.stem + "-skipped.txt")
    failed = set(re.findall(r"\[id (\S+)\]", notes.read_text(encoding="utf-8"))) if args.all and notes.exists() else set()
    todo = [s for s in songs if same(s["title"], s.get("artist")) not in made and s["id"] not in failed]
    print(f"{len(songs)} songs, {len(todo)} to do", flush=True)
    for s in todo:
        artist, who = s.get("artist", ""), same(s["title"], s.get("artist"))
        if who in made:
            continue
        made.add(who)
        problem, path = None, None
        if args.all and not 60 <= s.get("duration", 200) <= args.max_minutes * 60:
            problem = f"{s['duration'] // 60}:{s['duration'] % 60:02} long"
        else:
            try:
                path = radio.fetch(s, args.out.parent / "civil-radio")
            except (RuntimeError, OSError) as e:
                problem = str(e)
        if path:
            result = {}
            yield path, s["title"], artist, result
            problem = result.get("problem")
            if args.all and not args.keep:
                path.unlink(missing_ok=True); path.with_suffix(".txt").unlink(missing_ok=True)
        if problem:
            print(f"Skipped {artist} - {s['title']}: {problem}", flush=True)
            if args.all:
                with notes.open("a", encoding="utf-8") as f:
                    f.write(f"{artist} - {s['title']}: {problem} [id {s['id']}]\n")


def make(path, args, title=None, artist=None):
    if title is None:
        title, artist = names_from(path)
    title, artist = (re.sub(r"[{}\r\n]", "", x or "").strip() for x in (title, artist))
    title, artist = args.title or title, args.artist or artist
    say("Finding the beat")
    beats, first, per_bar, bpm, steady = apart(find_beats, path)
    if args.time:
        per_bar = int(args.time[0]); first %= per_bar
    say("Finding the chords")
    segments = apart(find_chords, path)
    words = []
    lyrics = path.with_suffix(".txt")
    if not args.no_lyrics:
        say("Separating the vocals")
        vocals = apart(isolate_vocals, path)
        say("Listening to the words (the slowest step)")
        words, _ = apart(hear_words, vocals, args.lang, args.model)
        if lyrics.exists():
            right = read_lyrics(lyrics)
            if right and words:
                words, share = fit_lyrics(right, words)
                say(f"Used the lyrics in {lyrics.name}, {share:.0%} of the words were recognised in the recording")
        tidy_times(words)
    grid = Grid(beats, first)
    for w in words:
        w["x"], w["y"] = grid(w["a"]), grid(w["b"])
    # bar 1 starts early enough for whatever is sung or played before the first bar line
    start = min([0.0, grid(segments[0][0]) if first else 0.0] + [w["x"] + 0.12 for w in words[:1]])
    pad = per_bar * max(0, -int(start // per_bar)) if start < -0.5 else 0
    grid.n = grid.n + pad
    for w in words:
        w["x"] += pad; w["y"] += pad
    last = max([grid(segments[-1][1])] + [w["y"] for w in words[-1:]])
    total = per_bar * max(1, int(-(-(last - 0.5) // per_bar)))
    line = on_the_bar(chords_per_beat(segments, grid, total), per_bar)
    key = find_key(line)
    while total > per_bar and not any(line[total - per_bar:]) and not any(w["x"] >= total - per_bar for w in words):
        total -= per_bar; line = line[:total]
    break_lines(words, per_bar, lyrics.exists() and bool(words))
    song = write_song(title, artist, key, bpm, per_bar, line, words)
    say(f"{title}: {NAMES[key[0]]} {'minor' if key[1] else 'major'}, {round(bpm)} BPM, {per_bar}/4, {total // per_bar} bars, {len(words)} words")
    if steady < 0.8:
        say("Check this one: the bar lines were hard to find, so chords may sit on the wrong beat.")
    return song


def main():
    ap = argparse.ArgumentParser(description="Turns recordings into songs for the karaoke player.")
    ap.add_argument("songs", nargs="*", type=Path, help="mp3, wav, m4a ...")
    ap.add_argument("--radio", nargs="?", const=True, metavar="SEARCH", help="get songs from Civil Radio: the Karaoke playlist, or what you search for")
    ap.add_argument("--all", action="store_true", help="every song on Civil Radio that isn't done yet")
    ap.add_argument("--login", action="store_true", help="only log in to Civil Radio and remember it")
    ap.add_argument("--max-minutes", type=float, default=8, help="with --all, skip longer recordings (default 8)")
    ap.add_argument("--keep", action="store_true", help="with --all, keep the recordings afterwards")
    ap.add_argument("--playlist", default="Karaoke", help="another playlist to use with --radio")
    ap.add_argument("--address", default="https://civilpolis.org:4533/radiocivil2", help="address of the Navidrome server")
    ap.add_argument("--lang", default="auto", help="language of the lyrics, such as sv or en (default: listens and decides)")
    ap.add_argument("--model", default="large", choices=["large", "medium", "small"], help="smaller is faster but hears more words wrong")
    ap.add_argument("--time", choices=["3/4", "4/4"], help="set the time signature if it was found wrong")
    ap.add_argument("--no-lyrics", action="store_true", help="only beat, chords and key")
    ap.add_argument("--title"); ap.add_argument("--artist")
    ap.add_argument("-o", "--out", type=Path, default=Path("karaoke-songs.txt"))
    args = ap.parse_args()
    if args.login:
        Radio(args.address.rstrip("/")).login(); print("Logged in."); return
    if not args.songs and not args.radio and not args.all:
        ap.error("give a recording, or use --radio or --all")
    def jobs():
        for p in args.songs:
            yield p, None, None, {}
        if args.radio or args.all:
            yield from from_radio(args)
    done = tried = 0
    for path, title, artist, result in jobs():
        tried += 1
        print(path.name, flush=True)
        if not path.exists():
            say("There is no file there."); continue
        try:
            song = make(path, args, title, artist)
        except Exception as e:
            result["problem"] = str(e)
            if args.songs:
                say(f"Skipped: {e}")
            continue
        old = args.out.read_text(encoding="utf-8").strip() if args.out.exists() else ""
        new = args.out.with_name(args.out.name + ".new")               # swapped in whole, so nobody reads half a file
        new.write_text((old + "\n\n{new_song}\n" if old else "") + song, encoding="utf-8")
        new.replace(args.out)
        done += 1
    if done:
        print(f"\n{done} {'song' if done == 1 else 'songs'} added to {args.out.resolve()}\nIn the karaoke player: Open songbook, then Add new songs.")
    elif not tried:
        print("Nothing new to do.")
    sys.exit(0 if args.all or done == tried else 1)


if __name__ == "__main__":
    main()
