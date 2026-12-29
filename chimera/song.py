"""Reads a .song file (words and note lengths from the sheet) and checks that every bar adds up. Format: README.md"""
import re
import sys
from pathlib import Path

SONGS = Path(__file__).with_name("songs")
NOTES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def midi(name):
    m = re.fullmatch(r"([A-G])([#b]?)(-?\d)", name)
    if not m:
        raise ValueError(f"unknown note {name!r}")
    return NOTES[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]] + 12 * (int(m[3]) + 1)


def load(path):
    path = Path(path)
    head, lines, sections, bars = {}, [], [], []
    beat = bar_start = 0.0
    size = None          # quarter notes in a bar

    def fail(row, text):
        raise ValueError(f"{path.name} line {row}: {text}")

    for row, raw in enumerate(path.read_text().splitlines(), 1):
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        if text.startswith("["):
            sections.append({"name": text.strip("[]"), "start": round(beat, 3)})
            continue
        if not sections:
            key, _, value = text.partition(":")
            head[key.strip()] = value.strip()
            continue
        if size is None:
            top, low = map(int, head["time"].split("/"))
            size = top * 4 / low
        line = []
        for word in text.split():
            if word == "|":
                if abs(beat - bar_start - size) > 0.01:
                    fail(row, f"bar {len(bars) + 1} has {beat - bar_start:g} beats, not {size:g}")
                bars.append({"start": round(bar_start, 3), "beats": size})
                beat = bar_start = bar_start + size        # exact again after triplets
                continue
            if word.startswith("{"):
                top, low = map(int, word.strip("{}").split("/"))
                size = top * 4 / low
                continue
            part = word.split("/")
            length = float(part[1])
            if part[0] != "_":
                note = {"start": round(beat, 3), "len": length, "pitch": midi(part[2])}
                if part[0] == "~":
                    if not line:
                        fail(row, "a hold (~) needs a word before it on the same line")
                    line[-1]["notes"].append(note)
                    line[-1]["end"] = round(beat + length, 3)
                else:
                    joined = part[0].endswith("-")
                    line.append({"text": part[0][:-1] if joined else part[0], "joined": joined,
                                 "start": round(beat, 3), "end": round(beat + length, 3), "notes": [note]})
            beat += length
        if line:
            lines.append({"section": len(sections) - 1, "start": line[0]["start"], "end": line[-1]["end"], "syllables": line})
    if abs(beat - bar_start) > 0.01:
        fail(row, "the last bar is not closed with |")
    if len(bars) != int(head["bars"]):
        raise ValueError(f"{path.name}: {len(bars)} bars, but the sheet has {head['bars']}")
    pitches = [n["pitch"] for l in lines for s in l["syllables"] for n in s["notes"]]
    for i, s in enumerate(sections):
        s["end"] = sections[i + 1]["start"] if i + 1 < len(sections) else beat
    return {"id": path.stem, "title": head["title"], "artist": head["artist"], "bpm": float(head["bpm"]), "beats": beat,
            "trackStart": float(head.get("track start", 0)), "low": min(pitches), "high": max(pitches), "bars": bars,
            "sheet": media(head["sheet"], path.stem) if "sheet" in head else None, "sections": sections, "lines": lines,
            "tracks": {k: media(head[key], path.stem) for k, key in (("music", "track"), ("vocals", "track vocals")) if key in head}}


MEDIA = Path.home() / "Music/songs"     # one folder per song, named like the song's id: ~/Music/songs/<id>/


def text_lines(one):
    """The song's lyric lines as plain text, one string each."""
    return ["".join(s["text"] + ("" if s["joined"] else " ") for s in l["syllables"]).strip() for l in one["lines"]]


def lyrics_files(one):
    """Where the song's scrolling text is kept: (~/Music/songs/<id>/lyrics.png, lyrics.json), and what it must be made from
    (a code of the PDF's bytes and the song's words). Made once by video/sheet.py; again only if the PDF or the words change."""
    import hashlib
    code = hashlib.sha1()
    if one["sheet"] and Path(one["sheet"]).exists():
        code.update(Path(one["sheet"]).read_bytes())
    code.update("\n".join(text_lines(one)).encode())
    folder = MEDIA / one["id"]
    return folder / "lyrics.png", folder / "lyrics.json", code.hexdigest()[:16]


def media(name, song_id):
    """A sheet or track path from a .song file: a bare name is in the song's folder, ~/Music/songs/<id>/."""
    path = Path(name).expanduser()
    return str(path if path.is_absolute() else MEDIA / song_id / path)


if __name__ == "__main__":
    for p in [Path(a) for a in sys.argv[1:]] or sorted(SONGS.glob("*.song")):
        s = load(p)
        print(f"{p.name}: OK. {len(s['bars'])} bars, {len(s['lines'])} lines, {sum(len(l['syllables']) for l in s['lines'])} syllables, "
              f"{s['beats'] * 60 / s['bpm']:.0f} seconds")
