---
name: chimera-song
description: Add a new song to Chimera, or get an existing one ready, from its vocals PDF (notes + lyrics) and "lyrics chords" PDF, with or without a backing track. Use when the user asks to add, transcribe, prepare, convert, compile or "get ready" a Chimera song, or asks which songs work in Song or Live mode.
argument-hint: "<song-id> | all"
---

Chimera sings songs from a song file, `chimera/songs/<id>.song`. Everything else is made from it by
`chimera/prepare.py`. The format and the details are in `chimera/README.md` ("Song format"). Read it before
writing a song file.

Commands here are written from the repo root with forward slashes, so they work on Windows (Git Bash or
PowerShell) and on macOS. **`python` on Windows, `python3` on macOS** — on the Pi it was
`~/vision/.venv/bin/python`.

## Where things are

One folder per song, named like the song id (lowercase, dashes: `it-aint-me-babe`):

- **PC/Mac**: `vision-media/songs/<id>/` beside the repo. Two songs also have a copy inside the repo in
  `media/songs/<id>/` (agony, it-aint-me-babe) — see `media/README.md`; the copies do not follow each other.
- **Pi**: `~/Music/songs/<id>/`.

| File | What it is | Needed |
|---|---|---|
| `info.txt` | `artist:` and `title:` | yes |
| `vocals.pdf` | lead vocal melody in notes with lyrics (Ultimate Guitar "chords vocals"). `vocals tab.pdf` if the melody is written as tab | source of the song file |
| `lyrics chords.pdf` | chords above lyrics in typewriter text (Ultimate Guitar "karaoke" / chords page) | the scrolling text |
| `backtrack no vocals.mp3` | the music without singing | optional: test Play, karaoke video sound, **Live mode today** |
| `backtrack.mp3` / `original.mp3` | with singing | optional |
| `backing vocals.pdf`, `piano.pdf`, ... | other parts | not used |
| `lyrics.png` + `lyrics.json` | made by prepare.py | made |

The PDFs are scans without text: look at them by rendering pages to pictures and reading the images.
Check what a PDF really is: the user's old file names were often wrong (a "chords" PDF was a vocal melody, a
guitar part, ...). Put downloaded files into the folder with these names, and tell the user what you renamed.

**Rendering a PDF page.** `chimera/video/sheet.py` calls **`pdftoppm`** (poppler). It is on the Pi, and it is
**not installed on the Windows PC** — `prepare.py` cannot make the lyrics picture there until it is. macOS:
`brew install poppler`. Windows: poppler for Windows, or use this session's `pdf` skill to read a PDF instead.

## 1. Write the song file (new songs only)

From `vocals.pdf`, by reading the notes, note by note. **Timing comes only from the sheet, never from a
recording** (the user's rule). Only for a cover, and only if the user allows it, fit the cover with
`chimera/fit_cover.py` (README, "Covers").

- Copy the head of an existing song (`chimera/songs/dare.song`): `title`, `artist`, `bpm` (from the sheet's
  tempo mark), `time`, `bars` (the sheet's bar count), `sheet: lyrics chords.pdf`. Bare file names are looked
  up in the song's folder.
- Ultimate Guitar vocal sheets are in guitar notation, so they sound an octave lower than written: write each
  note an octave lower (say so in the first comment line, as the other songs do).
- `word/beats/note`, `chas-/.5/D#3` joins syllables, `~/.5/B3` holds on, `_/1` is a rest, `|` ends every bar,
  `{3/4}` changes time.
- Notes without words are rests. Words the sheet hides or cuts off come from `lyrics chords.pdf`. Write what
  you did in `#` comments.
- Write the words the way `lyrics chords.pdf` spells them, so the scrolling text finds them.
- `track:` (`backtrack no vocals.mp3`) and `track vocals:` only if those files are in the folder.
  `track start:` (where bar 1 is in the MP3, in seconds) is set **by the user, by ear**: never guess it, just
  say it is missing.

Check it loads:

    python -c "import sys; sys.path.insert(0,'chimera'); import song; song.load(song.SONGS/'<id>.song')"

It refuses a bar whose lengths don't add up, and says which.

## 2. Prepare it

    python chimera/prepare.py <id>            # no id: every song
    python chimera/prepare.py --check <id>    # only report, make nothing
    python chimera/prepare.py --no-voices <id>

It makes the scrolling lyrics (7-30 s) and sings the two voices, male and female (about 2-4 minutes each; Ring
versions only with `--ring`, which the user had deleted on 2026-12-29 — low priority). Already-made parts are
kept and only made again when the notes, words or PDF change. The child voice was taken out on 2026-12-29.

Singing needs the native singer, built once per machine:

    cd chimera/singer && cargo build --release

`sing.py` finds it as `singer.exe` on Windows and `singer` elsewhere. Nothing else about Chimera needs a build:
the browser engine `chimera/web/chimera/chimera.wasm` is committed.

Listing a song's pronunciations is quick and needs no rendering:

    python chimera/sing.py <id> male --words

## 3. Report

Pass on prepare.py's lines:

- **lyrics**: how many words light up one by one. Below about 80 % the PDF picture was not matched and the
  plain words are drawn in type: say so, and look at why (usually a word spelled differently in the song file
  and the PDF).
- **Song mode** works with the voices, with or without a backing track.
- **Live mode** plays `backtrack no vocals.mp3` today and needs `track:`, with `track start:` set by ear for
  the timing to fit. That mp3 is a stand-in — the plan is for Logic to make the drums from the same PDFs
  (`docs/approaches.md`).

The voice reads **English only**. A Swedish song (o-helga-natt) is prepared but not sung.

Nothing is committed unless the user asks.
