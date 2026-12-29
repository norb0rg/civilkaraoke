"""Gets a Chimera song ready: checks its song file and folder, makes its scrolling lyrics and sings its voices, then says
what works (Song mode, Live mode) and what is missing.

  ~/vision/.venv/bin/python prepare.py <id> [<id> ...]      e.g. prepare.py agony; all songs without an id
  --check      only check and report, make nothing
  --no-voices  make the lyrics, not the voices (singing takes about 2-4 minutes per voice)
  --ring       also the Ring versions (male+ring, female+ring); normally only male and female are made

The song file is songs/<id>.song, its material ~/Music/songs/<id>/ (lyrics chords.pdf, vocals.pdf, backtrack no vocals.mp3 ...).
Everything made is kept and only made again when the song's notes, words or PDF change."""
import subprocess
import sys
from pathlib import Path

HOME = Path(__file__).parent
sys.path[:0] = [str(HOME), str(HOME / "video")]
import sing          # noqa: E402
import song as songs  # noqa: E402

TRACK_FILES = {"music": "backtrack no vocals.mp3", "vocals": "backtrack.mp3 or original.mp3"}


def prepare(sid, check=False, voices=True):
    print(f"== {sid}")
    path = songs.SONGS / f"{sid}.song"
    if not path.exists():
        print(f"  no song file: {path} (write it first, from the vocals PDF)")
        return False
    try:
        one = songs.load(path)                     # refuses the song if a bar doesn't add up
    except ValueError as e:
        print(f"  song file refused: {e}")
        return False
    folder = songs.MEDIA / sid
    words = sum(len(l.split()) for l in songs.text_lines(one))
    print(f"  {one['title']} ({one['artist']}): {one['bpm']:g} bpm, {len(one['bars'])} bars, {len(one['lines'])} lines, {words} words")
    if not folder.is_dir():
        print(f"  no folder {folder}")
    has = sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []

    # the scrolling lyrics (lyrics.png + lyrics.json in the song's folder)
    if not one["sheet"]:
        print("  lyrics: no sheet: in the song file, the words are drawn in type")
    elif not Path(one["sheet"]).exists():
        print(f"  lyrics: the sheet {one['sheet']} is missing")
    png, places, code = songs.lyrics_files(one)
    fresh = places.exists() and f'"from": "{code}"' in places.read_text()
    if not fresh and not check:
        import sheet
        sheet.stored(one)
        fresh = True
    if fresh:
        import json
        lines = json.loads(places.read_text())["lines"]
        found = sum(1 for _, _, ws in lines for w in ws if w[0] != w[1])
        print(f"  lyrics: ready, {found} of {words} words light up one by one"
              + ("" if found >= .8 * words else " (the PDF picture didn't match: drawn in type)" if found == 0 else ""))
    else:
        print("  lyrics: not made yet")

    # voices (Song mode)
    kinds = list(sing.VOICES)                       # male and female; the Ring versions only when asked for (--ring)
    if "--ring" in sys.argv:
        kinds = sing.KINDS
    missing = [v for v in kinds if not sing.target(one, v).exists()]
    for v in (missing if voices and not check else []):
        print(f"  singing {v} (about 2 minutes) ...", flush=True)
        run = subprocess.run(["nice", "-n", "19", sys.executable, str(HOME / "sing.py"), sid, v], capture_output=True, text=True)
        if run.returncode:
            print(f"  {v} failed: {(run.stderr.strip().splitlines() or ['?'])[-1]}")
    missing = [v for v in kinds if not sing.target(one, v).exists()]
    print(f"  voices: {', '.join(v for v in kinds if v not in missing) or 'none'} ready"
          + (f"; not yet: {', '.join(missing)}" if missing else ""))

    # backing tracks (test Play, karaoke video, Live mode)
    music = Path(one["tracks"].get("music", "/none"))
    for kind, name in TRACK_FILES.items():
        listed = one["tracks"].get(kind)
        if listed and not Path(listed).exists():
            print(f"  track {kind}: listed but missing: {listed}")
    for name in ("backtrack no vocals.mp3", "backtrack.mp3", "original.mp3"):
        if name in has and not any(Path(t).name == name for t in one["tracks"].values()):
            print(f"  track: {name} is in the folder but not in the song file (track: / track vocals:)")
    start = "track start" in path.read_text()
    print(f"  Song mode: {'yes' if not missing else 'when the voices are sung'}"
          + ("" if music.exists() else ", voice only (no backing track)"))
    print(f"  Live mode: " + ("yes" + ("" if start else ", but bar 1 isn't set (track start:, by ear)") if music.exists()
                              else "no, it needs backtrack no vocals.mp3 in the folder and track: in the song file"))
    return not missing


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    ok = [prepare(sid, "--check" in sys.argv, "--no-voices" not in sys.argv)
          for sid in args or [p.stem for p in sorted(songs.SONGS.glob("*.song"))]]
    sys.exit(0 if all(ok) else 1)
