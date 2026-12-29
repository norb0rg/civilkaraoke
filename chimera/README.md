# Chimera (moved from ~/karaoke on 2026-12-14)

Lives in ~/vision/chimera, in the vision Git repository; sung/ and vendor/ are kept out of Git (big or third-party), as are the
Rust build folders (target/). The dashboard tab is **Chimera** (`/karaoke/singer`; the web addresses keep their old names). The old
**Karaoke** tab (`/karaoke`, styles Ash/Poster/Mirrors, described below) has no tab any more but still opens at that address.

Words on screen for songs that are played live. Started by hand, then it runs at the song's tempo. It never listens to any
sound: all timing comes from the sheet (`.song` file), the tempo and the moment Start was pressed.

Open: the **Karaoke** tab on the dashboard, `http://minima-cm5:8080/karaoke`. Only the picture: `/karaoke/stage`
(`/karaoke/stage?style=poster` keeps one style).

| Style | Idea |
|---|---|
| Ash | Dust gathers into the line, glows as it is sung, blows away. A wait is a ring that burns down. |
| Poster | The song is one huge print; the camera flies from line to line and shows the whole sheet in the waits. |
| Mirrors | Sung words echo away like a camera filming its own screen; choruses become a kaleidoscope. |

## Files
- `songs/*.song`: one per song. New files appear by themselves. Check with `python3 song.py`.
- `song.py`: reads and checks a song. `player.py`: where in the song we are, and the web addresses. Runs inside the
  dashboard (`../dashboard/dashboard.py`); after a change: `systemctl --user restart vis-dashboard`.
- `web/`: `index.html` (the tab), `stage.*` (the picture), `core.js` (clock, scenes), `styles/` (one file per style).
- `settings.json`: tempo and "Bar 1 is at" per song, written by the page.

## Singer (tab "Singer", `/karaoke/singer`)
[Chimera](https://github.com/jamesondh/chimera-vocal-synth) (MIT), a simulated throat, sings the songs: notes, lengths and words from
the `.song` file, pronunciation from the CMU dictionary (English). It is prepared once per song and voice (about 2 minutes) and kept in `sung/`;
changing a song or the singer program prepares it again.
- `vendor/chimera-vocal-synth/`: Chimera itself, unchanged. `singer/`: our connector (Rust). Rebuild: `cd singer && ~/.cargo/bin/cargo build --release`.
- `sing.py`: song to job, voices, sound settings. `python3 sing.py agony male --words` lists every pronunciation. `web/singer.html`: the tab.
- **View "Video"** (live, nothing is rendered): a looped video from `~/Videos`, the text of the song's PDF (`sheet:` in the song file) scrolling in the middle,
  and Chimera in the left corner with the words flying from its mouth: 3D head, 3D body (it sways to the beat and lifts its arms on high notes) or side view.
  `web/chimera-3d.js`, with Chimera's own 3D code and three.js (MIT, the version Chimera's package.json names, only the files used). In the text each word fills with colour as it is sung. Click a word to sing from there, F = full screen. `web/backdrop.js`; the text comes from `video/sheet.py`.
- **View "Boxes"**: Chimera's head (with the "Ring on/off" line), Lyrics (click a syllable to sing from there) and Pitch (green = sheet, amber = what the
  voice did). `web/chimera-view.js` draws them with Chimera's own drawing code in `web/chimera/`, which `voice-app/build.sh` builds from `vendor/` with
  Chimera's own tools (Bun and Vite), together with the Voice tab (only after an update). The movements are saved while singing, as `sung/*.tele` next to the mp3.
- Ring: the singer's ring, a narrowed throat for a piercing tone (`RING` in `sing.py`). It changes the sound, so on and off are prepared separately.

- **As a layer** (since 2026-12-14): the "Singer" box on the Visuals page, below Visuals (`vis singer on|off`, then `play|pause|restart`; settings `vis singer name=value`).
  It lies on top of whatever runs: an effect, or the camera. `stream.py` runs the page `/karaoke/singer?stream` in a browser on a hidden screen; the
  page plays the stream below it behind the lyrics (WebRTC from MediaMTX), sends its own picture to `/aw-singer` (1280x800, 30 fps) and follows
  `/karaoke/api/show`. Order: visuals -> karaoke -> Singer -> VHS look -> projector. When the effect below changes, the singer goes on singing and
  only its background changes. It always lies on what plays below it: an effect, the camera or the Source video. The sound comes from the Pi and is held back
  (`DELAY`) until the picture is on the projector.

## Karaoke video (`video/`)
Makes a finished video file: a looped video at the bottom, the text of the sheet scrolling over it in white (chords too), each word
filling with colour as it is sung, and the backing track. `--big` adds the line being sung large in the middle (as in `~/vision/karaoke`), `--chimera male` Chimera's voice and head (`video/head.py`).

```bash
~/vision/.venv/bin/python ~/karaoke/video/make.py agony --base ~/Videos/"Stockholm DN-Skrapan 2026-12-11 (no logo).mp4" --skip 2.2 --out ~/Videos/"Agony karaoke (Stockholm).mp4"
```

- `--still 20 picture.jpg` makes one picture, `--from 10 --to 25` a piece, `--vocals` uses the recording with the singer, `--skip` leaves out the start of the base video.
  A whole song takes about 15 minutes. Look, sizes and colours are at the top of `make.py`.
- The sheet is the "(karaoke)" PDF from Ultimate Guitar (chords above lyrics), `sheet:` in the song file. `video/sheet.py` finds each lyric line in it
  by its word lengths; it stops if the PDF and the song file differ.
- Timing: the notes of the song file, `bpm` and `track start`. The picture starts 3 seconds before the sound (`LEAD`).

## Getting a song ready (`prepare.py`)
`~/vision/.venv/bin/python prepare.py <id>` (no id: all songs; `--check` only reports): checks the song file, makes the scrolling
lyrics (`~/Music/songs/<id>/lyrics.png` + `.json`, from `lyrics chords.pdf`, made once) and sings the voices (male and female, about 2-4 minutes
each; the Ring versions only with `--ring`), then says whether Song and Live mode work. Live needs `backtrack no vocals.mp3`.
The whole job, from the PDFs to a ready song, is in the `chimera-song` skill (`~/.claude/skills/chimera-song/SKILL.md`).

## Song format
Head (`title`, `artist`, `bpm`, `time`, `bars`, and for testing `track`, `track vocals` and `track start`: the second in the recording where bar 1 is; `sheet`: the PDF for the karaoke video), then sections in `[ ]`.
Each text line is one line on screen.

- `word/beats/note`: a syllable, its length in quarter notes, its note. `Take/.5/D#3`
- `chas-/.5/D#3`: joined to the next syllable. `~/.5/B3`: the syllable before is held on, also on a new note.
- `_/1`: rest. `|`: bar line. `{3/4}`: new time signature from this bar.

Every bar is checked: if the lengths don't add up, the song is refused and the page says which line and bar.

Fonts: Gloock, Dela Gothic One and Syne (open licence, see `web/fonts/OFL-*.txt`).

## Voice lab tab (`/karaoke/lab/`)
A copy of the Voice tab for experiments, so the Voice tab stays as it is: `voice-lab/` has its own `overlay/` and `edits.py`
(copied from `voice-app/` on 2026-12-17) and `voice-lab/build.sh` builds only the page, into `web/lab/` (the engine comes
from `voice-app/build.sh`). It keeps its own saved settings in the browser (`lab:` in front of each key). Meant to replace
the Chimera tab later.

Play along (2026-12-17, `voice-lab/overlay/src/ui/song.ts`, `components/SongGuide.tsx`): pick a song with a backing
track in the menu (Agony, It Ain't Me Babe, Rock With You) and press Play (or the APC's Play; Stop All = from the start).
The voice is silent until a key is pressed; each press sings the syllable due at that moment of the track, at the key's
pitch. Above the keys the song's notes fall and land on the key to play, moved by whole octaves to the keys shown.
Holding a key sings the words that follow on it, planned as one run with Chimera's own tune planner (planSong), so they
flow like Chimera's Sing button; another key, letting go or pausing stops the run and the keys are live again. A press
where no words are due sings a wordless "ah".

## Voice tab (`/karaoke/voice/`) and the Chimera build
Chimera's own web app (its Sing page, all its screens and look), built from `vendor/chimera-vocal-synth` with our
additions laid over a copy: `voice-app/overlay/` (the APC Key 25 from the Pi or this computer, the dashboard's top bar and
the fold-left settings menu) and `voice-app/edits.py` (the few lines changed in Chimera's files). `voice-app/build.sh`
(needs Bun in `~/.bun` and Rust with the wasm32 target) makes `web/voice/` and, in a second build from the same copy
(`overlay/vite.parts.config.ts`), `web/chimera/`: the pieces the Chimera tab, its box and the projector import. Live sound needs a secure page (Edge flag, see
`~/Documents/Markdown/CHIMERA-APP.md`).

## Covers (`covers/`, `fit_cover.py`)
For a cover whose sheet comes from another (more official) version, the user allows using the cover's stem-separated vocals
(`~/Music/songs/<id>/stems/vocals.wav`) to fit tempo, bar 1 and key; the notes and words still come from the sheet and the
"(karaoke)" PDF. `covers/<id>.song` is the song as the sheet has it; `fit_cover.py` finds the cover's key (whole semitones)
and, note by note, when each note is sung (pitch track of the vocals, then a left-to-right alignment), and writes
`songs/<id>.song` with bpm 60 (1 beat = 1 second) and each bar as long as it lasts in the cover (`{n/64}` before every bar).
Change the sheet version, then run it again:

    ~/vision/.venv/bin/python fit_cover.py covers/o-helga-natt.song ~/Music/songs/o-helga-natt/stems/vocals.wav songs/o-helga-natt.song

First one: O helga natt (Johanna Svensson), 2026-12-18: the cover is 5 semitones up (G major) and sung freely (about
48-70 bpm); the verses fit note for note, the last refrain less well (her ending is her own).
Words written with dashes as in a karaoke PDF ("he--lga") are sung without them (`sing.py`).

## Live option of the Chimera box (2026-12-20)
Mode "Live" in the Chimera box (`vis singer mode=live`): the Voice lab's play-along. The **Visuals page on the PC makes the voice**
(user's choice, after the Pi couldn't keep up making it itself), with the lab's own song.ts, singing edits and vis.ts, bundled by
`voice-lab/build.sh` into `web/lab-layer/` from `voice-lab/overlay/src/layer/`. The APC works plugged into the Pi or the PC. The page
follows the box's Play/Pause/Restart and posts its backing track's time (and the keys held) to `/karaoke/api/show` ("live"); the Singer
page on the Pi only draws: the scrolling lyrics and the head as before, plus small keys with falling notes in the bottom-right corner,
drawn DELAY ahead so a note lands when it is heard. The head follows the PC's voice: the page sends the engine's telemetry and the
sung syllable about 30 times a second to `/karaoke/api/tele`, and the Pi plays them back about 0.15 s later. "Sound from" and Ring are
not used in Live. The Pi-made voice is still in core.ts (follow(null) + wake()) but not reachable from the box. What was done and how
to undo it: `docs/2026-12-20-chimera-live.md`.
