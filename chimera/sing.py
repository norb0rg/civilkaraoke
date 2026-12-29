"""Lets Chimera (a simulated throat, vendor/chimera-vocal-synth) sing our songs: notes, lengths and words exactly from the .song file.

Singing is prepared once per song and voice and kept in sung/. Test: python3 sing.py agony male [--words]"""
import hashlib
import json
import statistics
import subprocess
import sys
from pathlib import Path

import song as songs

HOME = Path(__file__).parent
SINGER = HOME / "singer/target/release" / ("singer.exe" if sys.platform == "win32" else "singer")
DICT = HOME / "vendor/chimera-vocal-synth/public/data/cmudict.txt.gz"
SUNG = HOME / "sung"
# the note each voice is most at home on; the melody moves whole octaves towards it
VOICES = {"male": ("Man", 54), "female": ("Woman", 64)}      # the child voice (67) was taken out on 2026-12-29
SOUND = {"vibrato": 22.0, "tension": .55, "pressure": 9.0, "breathiness": .12}
RING = .85                  # "the singer's ring" as Chimera's own Sing page sets it: a narrowed throat that gives a piercing, operatic tone
KINDS = [v + ring for v in VOICES for ring in ("", "+ring")]           # what can be asked for: "male", "male+ring", ...


def octave(song, voice):
    middle = statistics.median(n["pitch"] for l in song["lines"] for s in l["syllables"] for n in s["notes"])
    return round((VOICES[voice.removesuffix("+ring")][1] - middle) / 12) * 12


def job(song, voice):
    sec, shift, phrases = 60 / song["bpm"], octave(song, voice), []
    end = None
    for line in song["lines"]:
        word = None
        for s in line["syllables"]:
            if word is None:
                word = {"text": "", "syllables": []}
                if end is None or s["start"] - end > .2:           # a rest: a new breath
                    phrases.append([])
                phrases[-1].append(word)
            word["text"] += s["text"].replace("-", "")          # "he--lga" (spelled as in a karaoke PDF) is sung as "helga"
            word["syllables"].append([[round(n["start"] * sec, 4), round(n["len"] * sec, 4), n["pitch"] + shift] for n in s["notes"]])
            end = s["end"]
            if not s["joined"]:
                word = None
    return {"dict": str(DICT), "body": voice.removesuffix("+ring"), **SOUND, "ring": RING if voice.endswith("+ring") else 0.0, "seconds": song["lines"][-1]["end"] * sec + 1.5, "phrases": phrases}


def target(song, voice):
    """The finished file; its name changes with the notes, the words, the voice and the singer program."""
    key = json.dumps({**job(song, voice), "dict": str(DICT.relative_to(HOME))}) + str(SINGER.stat().st_mtime_ns if SINGER.exists() else 0)
    # (the dictionary's place counts from this folder, so moving the folder doesn't make every recording again)
    return SUNG / f"{song['id']}-{voice}-{hashlib.sha1(key.encode()).hexdigest()[:10]}.mp3"


def moves(song, voice):
    """How the mouth and throat moved while singing it, for the moving head and the sung pitch on the page."""
    return target(song, voice).with_suffix(".tele")


def ready(song, voice):
    return target(song, voice).exists() and moves(song, voice).exists()


def prepare(song, voice, progress=lambda percent: None):
    out = target(song, voice)
    if ready(song, voice):
        return out
    SUNG.mkdir(exist_ok=True)
    part, wav, mp3, tele = (SUNG / f".{out.stem}{end}" for end in (".json", ".wav", ".mp3", ".tele"))
    try:
        part.write_text(json.dumps(job(song, voice)))
        run = subprocess.Popen(["nice", "-n", "10", SINGER, part, wav, tele], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for line in run.stdout:
            progress(int(line))
        if run.wait():
            raise RuntimeError(run.stderr.read().strip())
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-b:a", "192k", mp3], check=True)
        tele.rename(moves(song, voice))
        mp3.rename(out)
        for old in SUNG.glob(f"{song['id']}-{voice}-*"):
            if old.stem != out.stem:
                old.unlink()
    finally:
        for f in (part, wav, mp3, tele):
            f.unlink(missing_ok=True)
    return out


if __name__ == "__main__":
    one, voice = songs.load(songs.SONGS / f"{sys.argv[1]}.song"), sys.argv[2]
    if "--words" in sys.argv:
        tmp = SUNG / ".words.json"
        SUNG.mkdir(exist_ok=True)
        tmp.write_text(json.dumps(job(one, voice)))
        subprocess.run([SINGER, tmp, "-", "--words"])
        tmp.unlink()
    else:
        print(prepare(one, voice, lambda p: p % 10 or print(p, "%", flush=True)), "octave shift", octave(one, voice))
