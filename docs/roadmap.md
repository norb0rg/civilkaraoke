# Chimera: how it all fits together

Where the work stands, what runs where, and the steps to get a song on stage. Written 2026-12-29 on the
Windows PC, kept up to date as we build. The Mac's own list is `mac.md`; what to install is `requirements.md`.

## Starting things

| What | Command | Notes |
|---|---|---|
| The local page (PC/Mac) | `python pc/serve.py` (macOS: `python3`) | http://localhost:8070, opens the browser; Ctrl-C stops it. Views: `v` video, `k` karaoke, `d` the Pi's dashboard |
| The Pi's dashboard | nothing — it is a service | http://192.168.0.10:8080; `systemctl --user restart vis-dashboard` on the Pi after changing `dashboard.py` |
| Anything on the Pi | `ssh norb0rg@192.168.0.10 "~/vision/vis <command>"` | `vis status`, `vis start trail`, `vis stop`, `vis source youtube <link>` |

The local page must be **served**, not opened as a file: Chrome gives a `file://` page no Web MIDI and will not
play the Pi's stream. Details in `../pc/README.md`.

## The three machines

| | Does | Talks over |
|---|---|---|
| Pi `minima-cm5` | Camera in, Hailo, the video effects, saved videos and YouTube | Ethernet cable, `192.168.0.10` |
| This Windows PC | Projector page, Chimera live, the APC | sees the Pi as `.10`, is seen as `.75` |
| Mac (later) | The same, plus Logic Pro | will be `192.168.0.76` |

## The order of things on stage

```
APC Key 25 ──USB──► Chrome page ──┬── the voice (chimera.wasm, in the page)
                                   │       └─► BlackHole (Mac) / VB-Cable (PC) ─► Logic
                                   ├── the visuals: keys, lyrics, the projector
                                   └── IAC (Mac) / loopMIDI (PC) ─► Logic: clock, drums, chords
                                   
Pi ──WebRTC over the cable──► the same Chrome page, as the picture underneath
```

The page reads the APC, makes the voice and leads the clock. Logic follows: drum backtrack in, Chimera's
audio in. Nothing else reads the keyboard, so no two programs fight over it.

## Which program uses what

| Part | Runs on | Needs | Notes |
|---|---|---|---|
| `pc/serve.py` + `pc/index.html` | PC/Mac | Python, Chrome | the local page: three views, one at a time — Pi video, the karaoke player, the Pi's dashboard |
| `pc/karaoke/player.html` | PC/Mac, Chrome | Web MIDI | the karaoke kit, in an iframe; sends drums ch 10, chords ch 15, key ch 16 |
| `chimera/web/` (Chimera tab, Voice lab) | PC/Mac, Chrome | `chimera/web/chimera/chimera.wasm` — **already built, in Git** | no Rust needed |
| `chimera/sing.py` → `chimera/singer` | PC/Mac | **Rust**, built per machine | renders a song to `sung/*.mp3` + `.tele` |
| `chimera/prepare.py` | PC/Mac | Python, the song's PDFs | checks a song, makes its lyrics picture, sings its voices |
| `dashboard/` | **the Pi** | Python | we edit it here and copy it over; it runs `vis` |
| `fx/`, `source/` | the Pi | ffmpeg, the camera | the effects and the Source video |
| `panasonic/`, `models/` | **the Pi only** | Hailo-8 | `.hef` files run on no other hardware. `picam/`, `hailo-driver-fix/`, `watch_temperature.py`, `MODELS.md` and `imagenet.txt` were dropped from this clone on 2026-12-29 |
| `stage/` | the Pi | the Pi's decoder, Wayland | today's projector; moves to the PC page |
| Logic Pro | **Mac only** | BlackHole, IAC | drum backtrack; `pc/karaoke/KaraokeKeyFollow.js` is pasted into its Scripter |

### How the parts reach each other

Nothing loads anything else's files. The only link between the page and Logic is **MIDI messages over a virtual
port** (IAC on the Mac, loopMIDI on Windows):

```
player.html ──┬─ ch 10  drums ───────────► Logic: a drum track, played as is
              ├─ ch 15  chords (silent) ─► KaraokeKeyFollow.js, pasted into Scripter on each track
              └─ ch 16  the song key ────►          "        — it bends the band's notes into key
```

`KaraokeKeyFollow.js` is a Logic **Scripter** script, not something a web page can run: you paste the same
script on every track and set its "Track role" and "Play channel". It listens for the player's key and chord
messages and keeps the topline synth, the hex guitar and the mic in key. Channel 16 also takes a normal
keyboard as a manual backup — a note below middle C sets that major key, middle C or above that minor key.

`pc/index.html` touches neither: it only gives the player a window.

## What needs compiling, and what does not

Most of Chimera needs **no build**. The browser engine `chimera/web/chimera/chimera.wasm` is committed, and
the sung songs are finished files.

| Job | Command | When |
|---|---|---|
| The singer binary | `cd chimera/singer && cargo build --release` | once per machine, before singing any new song |
| The voice app | `chimera/voice-app/build.sh` (needs Bun + `rustup target add wasm32-unknown-unknown`) | only after updating `chimera/vendor/` |

Done on this PC: rustup + `stable-x86_64-pc-windows-gnu` (GNU, because there is no Visual Studio here; the
singer's dependencies are pure Rust), `cargo build --release` → `singer.exe` in 42 s. The Mac uses its normal
toolchain — do not copy the Windows flags.

## Getting a song ready

Everything for a song lives in two places: the material in `vision-media/songs/<id>/`, the notes in
`chimera/songs/<id>.song`. The skill `chimera-song` does the whole job; by hand it is:

1. **Collect the material** into `vision-media/songs/<id>/`:
   `vocals.pdf` (melody + lyrics), `lyrics chords.pdf` (chords above lyrics),
   `backtrack no vocals.mp3` (what Live mode plays today; a stand-in, see below), `info.txt`.
2. **Write `chimera/songs/<id>.song`** from `vocals.pdf`: syllable by syllable, each with its length and note —
   `ot-/.5/A3 her/.5/A3 phone/.5/A3 ~/.5/B3`. `~` holds the syllable on a new note, `_` is a rest, `|` a bar line.
   Where the vocals sheet cuts words off, fill them from `lyrics chords.pdf`. **Timing comes only from the
   sheets, never from a recording** — except a cover, where `stems/vocals.wav` gives tempo, bar 1, form and key.
3. **Check it**: `python chimera/prepare.py <id> --check`. It refuses a bar that doesn't add up.
4. **Prepare it**: `python chimera/prepare.py <id>` — makes the scrolling lyrics (`lyrics.png` + `lyrics.json`
   beside the PDFs) and sings male and female, about 2-4 minutes each. `--ring` also makes the Ring versions,
   `--no-voices` skips the singing. Everything made is kept and only remade when the notes, words or PDF change.
5. **Listen**: `python chimera/sing.py <id> male --words` lists every pronunciation; the voice is English only.

### Where the songs stand

| Song | `.song` | vocals.pdf | chords.pdf | backtrack | sung |
|---|---|---|---|---|---|
| agony | ✅ | — | ✅ | ✅ | ✅ |
| american-boy | ✅ | ✅ | ✅ | — | ✅ |
| dare | ✅ | ✅ | ✅ | — | ✅ |
| it-aint-me-babe | ✅ | — | ✅ | ✅ | ✅ |
| new-light | ✅ | ✅ | ✅ | — | ✅ |
| rock-with-you | ✅ | ✅ | ✅ | ✅ | ✅ |
| o-helga-natt | ✅ | — | ✅ | ✅ | — (Swedish: the voice reads English only) |
| bortom-allt, dont-stop…, en-sen-decemberkvall, my-way | — | some | some | some | — |

Song mode needs the sung files. Live mode plays `backtrack no vocals.mp3` today, but that is a stand-in, not
something the design depends on — see the next section.

## Where the backing comes from, later

The aim is that **Logic makes the drum backtrack from the same two PDFs**, instead of a finished mp3 sitting in
the song's folder. Most of the pieces are already there:

- The PDFs give what a drum part needs: tempo, time signature, how many bars, and where the sections start.
  `chimera/songs/<id>.song` already holds all of it.
- The karaoke player **already generates drums** rather than playing a recording: `BEATS` in
  `pc/karaoke/player.html` holds patterns (rock, ballad, disco, shuffle, bossa, rumba, waltz, waltzrock), one
  line of `X`/`x`/`.` per drum, and `buildEvents` lays them over the song's bars with a fill every eighth bar.
  It sends them on channel 10, so Logic can play them with its own kit.
- What is missing is the step between: choosing the pattern, and how hard it plays, **per section** of the song,
  out of the sheets rather than by hand.

Two ways to hand it to Logic, both open: keep sending MIDI live on channel 10 as the player does now, or write
a MIDI file per song for Logic to import and treat as a region. Live keeps one clock; a file lets you shape the
part in Logic. Not decided, and not testable until the Mac is here.

## Where the files are

- **The repo**: `C:\Users\User\Documents\repos\vision` (Mac: wherever you clone it).
- **The media, not in Git**: `C:\Users\User\Documents\repos\vision-media`
  - `songs\<id>\` — the PDFs, the backtrack, the made `lyrics.png` / `lyrics.json` (324 MB, 11 songs)
  - `Videos\` — saved videos for the backdrop (523 MB)
  - `fonts\`
  - On the Pi these are `~/Music/songs` and `~/Videos`. Code copied from the Pi still looks there, so anything
    that runs here has to be pointed at `vision-media`.
- **Sung songs**: `chimera/sung/` — in the repo folder, kept out of Git (big).
- **Chimera itself**: `chimera/vendor/chimera-vocal-synth/`, cloned, not in Git.
- **Never copied from the Pi**: `models/` (Hailo only) and `test-video/` (a private recording — it stays there).

## Done so far on the PC

- `pc/` — the local page: the Pi's stream full screen, the Pi's dashboard in a resizable panel, a Karaoke tab.
- The Pi's dashboard now lets our page read it (`Access-Control-Allow-Origin`), so the PC page can drive the
  visuals straight over the cable. No remote desktop, no tunnel.
- Rust and the singer built; `sing.py` finds the binary on both Windows and Unix.
- The karaoke kit copied to `pc/karaoke/`, its MIDI port auto-pick taught about loopMIDI.

## Next

1. Decide what the projector page really shows, and build it: the Pi's stream underneath, lyrics, the keys
   being played, Chimera's videos on top — one page, one clock.
2. Chimera live from the APC: Web MIDI in, the page's own voice out.
3. Virtual MIDI and virtual audio to the DAW. Only testable with Logic, so it waits for the Mac.
4. Fold the karaoke kit into Chimera properly, instead of a tab in a frame.
