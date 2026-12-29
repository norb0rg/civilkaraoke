"""Times a song read from a sheet to a cover recording, using the cover's stem-separated vocals.

For covers only (the user's OK, 2026-12-18): the sheet gives the notes, words and bars; the singer of the cover sings in her
own key and tempo, and freely (rubato). This finds the key (whole semitones) and, note by note, when each note is sung,
then writes a normal song file where 1 beat = 1 second (bpm 60) and every bar keeps the sheet's notes but lasts as long
as it does in the cover ({n/64} before each bar). Nothing else needs to know: the player, the singer and the pages read it
like any other song.

    ~/vision/.venv/bin/python fit_cover.py covers/o-helga-natt.song ~/Music/songs/o-helga-natt/stems/vocals.wav songs/o-helga-natt.song

Only the vocal stem is listened to, and only for timing and key; the notes themselves always come from the sheet.
"""
import re
import sys
import wave
from pathlib import Path

import numpy as np

import song as songs

HOP = 0.02          # seconds per analysed frame


# ---------------------------------------------------------------- the sung pitch
def pitch_track(path):
    """MIDI pitch every HOP seconds (nan where nothing is sung), YIN-style, numpy only."""
    w = wave.open(str(path))
    sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
    x = np.frombuffer(w.readframes(w.getnframes()), {2: np.int16, 4: np.int32}[sw]).astype(np.float32).reshape(-1, ch).mean(1)
    x /= 2 ** (8 * sw - 1)
    X = np.fft.rfft(x)
    X[np.fft.rfftfreq(len(x), 1 / sr) > 7000] = 0
    x = np.fft.irfft(X, len(x))
    rate = 16000
    x = np.interp(np.arange(0, len(x) / sr, 1 / rate), np.arange(len(x)) / sr, x).astype(np.float32)
    hop, win, lo, hi = int(rate * HOP), 1024, rate // 1000, rate // 70
    n = (len(x) - win - hi) // hop
    f0 = np.full(n, np.nan, np.float32)
    size = 1 << int(np.ceil(np.log2((win + hi) * 2)))
    for i in range(n):
        s = x[i * hop: i * hop + win + hi]
        a = s[:win]
        if np.sqrt((a * a).mean()) < 0.01:
            continue
        ac = np.fft.irfft(np.fft.rfft(s, size) * np.conj(np.fft.rfft(a, size)), size)[:hi + 1]
        cs = np.concatenate([[0], np.cumsum(s * s)])
        d = (a * a).sum() + cs[np.arange(hi + 1) + win] - cs[np.arange(hi + 1)] - 2 * ac
        cm = np.concatenate([[1], d[1:] * np.arange(1, hi + 1) / np.maximum(np.cumsum(d[1:]), 1e-9)])
        cand = np.flatnonzero(cm[lo:] < 0.4)          # loose: refrains with harmonies still give their main pitch
        if len(cand):
            k = cand[0] + lo
            while k + 1 <= hi and cm[k + 1] < cm[k]:
                k += 1
            f0[i] = 69 + 12 * np.log2(rate / k / 440)
    return f0


# ---------------------------------------------------------------- the sheet, token by token
TOKEN = re.compile(r"\S+")


def tokens(path):
    """The file as rows; text rows as tokens with their beat, length and pitch (as song.py counts them)."""
    rows, beat, in_head = [], 0.0, True
    for raw in Path(path).read_text().splitlines():
        text = raw.strip()
        if not text or text.startswith("#") or text.startswith("["):
            in_head = in_head and not text.startswith("[")
            rows.append(("raw", raw))
            continue
        if in_head:
            rows.append(("head", raw))
            continue
        row = []
        for word in TOKEN.findall(text):
            if word == "|" or word.startswith("{"):
                row.append({"kind": "bar" if word == "|" else "time", "text": word, "beat": beat})
                continue
            name, length, *note = word.split("/")
            row.append({"kind": "rest" if name == "_" else "note", "name": name, "beat": beat, "len": float(length),
                        "pitch": songs.midi(note[0]) if note else None})
            beat += float(length)
        rows.append(("tokens", row))
    return rows


def key_shift(notes, f0):
    """Whole semitones from the sheet's key to the cover's: the best match of the two pitch-class profiles."""
    sheet = np.zeros(12)
    for t in notes:
        sheet[t["pitch"] % 12] += t["len"]
    sung = np.bincount(np.round(f0[np.isfinite(f0)]).astype(int) % 12, minlength=12).astype(float)
    return max(range(-6, 6), key=lambda k: np.corrcoef(np.roll(sheet, k), sung)[0, 1])


def first_octave(states, f0):
    """Whole octaves between the sheet (after the key shift) and the voice: compared on the median."""
    sheet = np.median([s["pitch"] for s in states if s["pitch"] is not None])
    return int(round((np.nanmedian(f0) - sheet) / 12)) * 12


# ---------------------------------------------------------------- note by note
def align(states, f0):
    """Left-to-right path through the states, one per frame. Rest states may be skipped. Returns the first frame of each state."""
    S, T = len(states), len(f0)
    voiced = np.isfinite(f0)
    local = np.zeros((T, S), np.float32)
    for j, s in enumerate(states):
        if s["pitch"] is None:
            local[:, j] = np.where(voiced, 1.2, 0.0)
        else:
            d = np.abs(np.nan_to_num(f0, nan=0.0) - s["pitch"])
            d = np.minimum(d, np.minimum(np.abs(d - 12), np.abs(d + 12)) + 0.5)   # octave slips of the pitch tracker
            local[:, j] = np.where(voiced, np.minimum(d, 3.0) * 0.5, 0.45)        # unvoiced inside a note: a consonant or a breath
    rest = np.array([s["pitch"] is None for s in states])
    move = 0.05
    cost = np.full(S, np.inf, np.float32)
    cost[0] = local[0, 0]
    if rest[0] and S > 1:
        cost[1] = local[0, 1]
    back = np.zeros((T, S), np.int8)
    for t in range(1, T):
        stay = cost
        one = np.concatenate([[np.inf], cost[:-1] + move])
        two = np.concatenate([[np.inf, np.inf], np.where(rest[1:-1], cost[:-2] + move, np.inf)])
        best = np.minimum(np.minimum(stay, one), two)
        back[t] = np.where(best == stay, 0, np.where(best == one, 1, 2))
        cost = best + local[t]
    j = S - 1 if not (rest[-1] and cost[-2] < cost[-1]) else S - 2
    path = np.zeros(T, np.int32)
    for t in range(T - 1, -1, -1):
        path[t] = j
        j -= int(back[t, j])
    first = np.full(S, -1)
    for t in range(T - 1, -1, -1):
        first[path[t]] = t
    return first, path


def main(src, vocals, out):
    rows = tokens(src)
    notes = [t for k, r in rows if k == "tokens" for t in r if t["kind"] == "note"]
    f0 = pitch_track(Path(vocals).expanduser())
    shift = key_shift(notes, f0)
    # states: each note; runs of rests become one rest state that may be skipped
    states, toks = [], [t for k, r in rows if k == "tokens" for t in r if t["kind"] in ("note", "rest")]
    for t in toks:
        if t["kind"] == "rest" and states and states[-1]["pitch"] is None:
            states[-1]["end"] = t["beat"] + t["len"]
            continue
        states.append({"pitch": None if t["kind"] == "rest" else t["pitch"] + shift, "beat": t["beat"], "end": t["beat"] + t["len"]})
    octave = first_octave(states, f0)
    for s in states:
        if s["pitch"] is not None:
            s["pitch"] += octave
    first, path = align(states, f0)

    # anchors: notes whose start is heard (a new pitch after another pitch or a rest), plus the end of the last note
    anchors = []
    for j, s in enumerate(states):
        if s["pitch"] is None or first[j] < 0:
            continue
        before = states[j - 1] if j else None
        if before is None or before["pitch"] is None or abs(before["pitch"] - s["pitch"]) >= 1:
            anchors.append((s["beat"], first[j] * HOP))
    last = max(j for j, s in enumerate(states) if s["pitch"] is not None)
    after = np.flatnonzero(path == last)
    anchors.append((states[last]["end"], (after[-1] + 1) * HOP))
    anchors = sorted(dict(anchors).items())
    keep = [anchors[0]]
    for b, t in anchors[1:]:                    # keep time moving forward, at least 0.15 s a beat
        if t - keep[-1][1] >= 0.15 * (b - keep[-1][0]):
            keep.append((b, t))
    ab, at = np.array([k[0] for k in keep]), np.array([k[1] for k in keep])
    head_rate = (at[min(4, len(at) - 1)] - at[0]) / max(ab[min(4, len(ab) - 1)] - ab[0], 1e-6)
    tail_rate = float(np.median(np.diff(at) / np.diff(ab)))   # after the last note: the song's usual tempo, not the held last note's

    def when(beat):
        if beat <= ab[0]:
            return at[0] - (ab[0] - beat) * head_rate
        if beat >= ab[-1]:
            return at[-1] + (beat - ab[-1]) * tail_rate
        return float(np.interp(beat, ab, at))

    print(f"key: {shift:+d} semitones, octave {octave:+d}; {len(keep)} anchors of {len(states)} states")
    start = round(when(0) * 16) / 16

    # write: bars keep their notes; each bar lasts as long as in the cover (quantised to 1/16 s), 1 beat = 1 s
    lines_out = []
    for kind, row in rows:
        if kind != "tokens":
            raw = row
            if kind == "head":
                key, _, value = raw.partition(":")
                key = key.strip()
                if key == "bpm":
                    raw = "bpm: 60"
                elif key == "time":
                    raw = "time: 4/4"
                elif key == "track start":
                    continue
            lines_out.append(raw)
            if kind == "head" and raw.startswith("bpm"):
                lines_out.append(f"track start: {start:g}")
            continue
        lines_out.append(row)
    # bar boundaries in beats of the sheet, and their times
    bar_beats = [0.0] + [t["beat"] for _, r in rows if _ == "tokens" for t in r if t["kind"] == "bar"]
    bar_times = [round((when(b) - start) * 16) / 16 for b in bar_beats]
    text = []
    bar = 0
    pending_bar_start = True
    for item in lines_out:
        if isinstance(item, str):
            text.append(item)
            continue
        parts = []
        for t in item:
            if t["kind"] == "time":
                continue
            if t["kind"] == "bar":
                parts.append("|")
                bar += 1
                pending_bar_start = True
                continue
            if pending_bar_start:
                size = bar_times[bar + 1] - bar_times[bar]
                parts.append(f"{{{int(round(size * 16))}/64}}")
                pending_bar_start = False
                fit = (bar_times[bar], bar_times[bar + 1], bar_beats[bar], bar_beats[bar + 1])
            t0, t1, b0, b1 = fit
            # place inside the bar: the warped time, squeezed so the bar adds up exactly
            raw0, raw1 = when(b0) - start, when(b1) - start
            k = (t1 - t0) / max(raw1 - raw0, 1e-9)
            s = t0 + (when(t["beat"]) - start - raw0) * k
            e = t0 + (when(t["beat"] + t["len"]) - start - raw0) * k
            length = round(e - s, 4)
            pitch = "" if t["pitch"] is None else "/" + name_of(t["pitch"] + shift)
            parts.append(f"{t['name']}/{length:g}{pitch}")
        text.append(" ".join(parts))
    Path(out).write_text("\n".join(text) + "\n")
    print("written", out)


NAMES = "C C# D D# E F F# G G# A A# B".split()


def name_of(m):
    return f"{NAMES[m % 12]}{m // 12 - 1}"


if __name__ == "__main__":
    main(*sys.argv[1:4])
