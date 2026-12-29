# Karaoke

> **2026-12-29: the live karaoke is dismantled.** `karaoke_stream.py`, `vis karaoke`, the `karaoke`/`tempo=` words of
> `vis start` and the Karaoke box on the Visuals tab are gone (all in Git, last in commit 35f66f2). The song file, the
> score, fonts and `karaoke.py` stay: `~/vision/experiments/skaraborg_clip.py` uses them to render the finished videos
> `~/Videos/Skaraborgs Sista Riddare - Bortom allt men ändå nära (karaoke).mp4` and `(karaoke 4x3).mp4`
> at 140.5 bpm, first word at 36 s, lyrics 0.5 s ahead, score shown from 15 s. The sections below describe the old live step.


Lyrics over the person effects on the projector, timed from the score at a fixed tempo, with a click track
(there is no music yet). Built 2026-12-08 for "Bortom allt men ändå nära" (~/Music/songs/bortom-allt/vocals.pdf).

## Run

```bash
vis show trail karaoke                    # lyrics + clicks over trail, on the projector
vis show trail karaoke tempo=90           # slower
vis show mosh-person karaoke lead=0.8     # lyrics further ahead of the clicks
```

**A separate step since 2026-12-10 (`karaoke_stream.py`):** it reads the finished stream of any task (the camera feed
and the Hailo scripts too), draws the lyrics and publishes `/aw-karaoke`. The VHS look, if on, comes after it, so it
covers the lyrics. The effects contain no karaoke code. Switch it on what is running, without a restart:

```bash
vis karaoke on | off                      # the song starts from the beginning each time
vis karaoke on tempo=120 intro=35
```

- The song starts a few seconds after the effect, once its stream is up.
- It costs one extra encode/decode, so a little more delay: raise `lead=` if the lyrics look late.
- Not yet tried on live video. The versions from before are in Git: `git show old-snapshots:backups/2026-12-10-before-karaoke-split/<file>`.
- To replace the karaoke, keep a `Karaoke(width, height)` with `start()`, `overlay(picture)` and `stop()`.

**Scrolling (`SCROLL = True`, the default again):** all 22 rows stacked like one long strip that scrolls upward with the
song, like film credits: each row is in the middle of the screen halfway through its singing, moving smoothly in
between; rows fade in and out at the bottom and top (`SCROLL_EDGE`), `SCROLL_ROW_GAP` sets the spacing.
`SCROLL = False` gives the group mode described next (four rows at a time). While scrolling, the big text
line sits in the middle of the screen.

**Style "score" (default since 2026-12-08):** the rows of the score itself, cut out of the PDF with the white paper
see-through, so only the black staff lines, notes and lyric boxes lie over the video. Two rows at a time in the middle:
rows go in groups of four (`ROWS_AT_ONCE`; 1-4, 5-8, ...), visible from the very start of the video, and shortly
after the last syllable of a group starts (`SWITCH_AFTER`, 0.4 s) the whole next group replaces it, like turning a page (`SWITCH_FADE` 0.1 s; always before the next pair's first
syllable). All lyric boxes are white, all the time (`BOX_WAITING`, `BOX_SUNG`; they used to turn acid green when sung). `score_rows.py` does the cutting: page images via pdftoppm and the
position of every lyric syllable via `pdftotext -bbox` (cached in score/); the 158 boxes are matched to the song
file's 158 syllables in order (it stops with an error if they ever disagree). Settings at the top of karaoke.py:
`SCORE_WIDTH`, `SCORE_GAP`, `ROW_FADE`, `POSITION`. Known leftovers: where rows overlap in the PDF, bits of the
neighbouring row's notes show at a row's edge, and very high notes can be clipped.

**Big text line (on top of the score, `BIG_TEXT`):** the current lyric line large across the middle in Nimbus Sans
Bold (free Helvetica clone, `BIG_FONT`), white with a thin (1 px) blue outline (`BIG_OUTLINE`, `BIG_STROKE`); only the word being sung is acid
green/yellow #B6FF00 (`BIG_ACTIVE`). The four rows are centred on the screen and the line sits between rows 3 and 4
(`BIG_BETWEEN`), so it is below the middle (y ≈ 326 of 474). Appears with the count-in; long lines shrink to fit.

**Style "text"** (`KARAOKE_STYLE=text`): the lyrics as text lines. Starting the effect starts the song: one bar of
count-in (4 3 2 1 on screen), then the lyrics, in the middle of the
screen. The current line is grey, and each word turns white (quick fade) when its first syllable is due; the next line
is darker grey underneath. A soft black shadow keeps the text readable on bright video. New lines fade in.

Font: Uncial Antiqua (fonts/, open font licence; OFL-*.txt). The score's own font is Luminari (macOS, not free).
Others in fonts/, chosen with `KARAOKE_FONT=MedievalSharp.ttf` (closest to Luminari), `Almendra-Bold.ttf` (most
readable) or `Almendra-Regular.ttf`, e.g. `KARAOKE_FONT=Almendra-Bold.ttf vis show trail karaoke`. Look
settings (greys, shadow, fades, size, position, word gap) are at the top of karaoke.py.
To restart the song: `vis karaoke on`.

- `tempo=` beats per minute, default 150 (100 → 120 → 180 → 150 on 2026-12-08). At 150 the song no longer
  lines up with the recording in ~/Videos (that one is 120 with `intro=35`). At 100 the 88 bars take 211 s, exactly the length of the video in ~/Videos
  with the same title, so that recording is at 100 bpm.
- `intro=` seconds before the first syllable, default 37 (was 35, 38): the recording in ~/Videos sings from 0:35, and at 120 bpm
  the 88 bars then end exactly at its end (211 s). The score fades in with the one-bar count-in before it.
- `lead=` seconds the lyrics run ahead of the sound (default 0.5), because the picture reaches the projector later
  than the sound reaches the speakers. Text late → higher; text early → lower.
- Timing test without an effect: `~/vision/.venv/bin/python ~/vision/karaoke/karaoke.py` (prints each line when due,
  plays the clicks); `--check` lists the lines with their start beat.
- Settings at the top of `karaoke.py`: click volume, clicks through the song or only the count-in, font size, colours.

## Song file (`bortom_allt.song`)

Sections (`[verse1]` …), one line of text = one line on screen, and `order:` for the sequence. Each syllable is
`text/beats` in quarter notes, read from the score; `_/beats` is a rest; a syllable ending in `-` joins the next one on
screen. Order: verse 1, chorus, chorus, verse 2, chorus, half chorus = 88 bars. `***` is kept as in the score (its
meaning is unknown). "älsk-a-ar" in the score is written `älsk- a- r` so it reads "älskar" with the same timing.

## Not done yet

- **Guide melody:** the original melody is Stephen Foster's "Old Folks at Home" (1851). The song format has room for a
  note per syllable (`text/beats/semitones`), but the notes are not filled in: the PDF's pitches are hard to read, and
  looking up a transcription failed (abcnotation.com was down, thesession.org refuses automated reads). Once the
  notes are known, karaoke.py can play them as a soft tone instead of / with the clicks.
- **Real backing track:** with a recording at 100 bpm (like the video), it could replace the click track.
