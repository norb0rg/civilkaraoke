# The ways this can be built, and which one we took

Written 2026-12-29 for whoever picks this up next — most likely Claude, on the Mac. It is the reasoning behind
the choices, not a list of commands. `roadmap.md` says how things fit together today; this says why, and what
the alternatives were, so a decision can be revisited without working it all out again.

**The person using this is not a developer.** Explain in plain words, don't offer five options when one is
right, and say plainly when something isn't supported rather than building a workaround unasked.

---

## The one big question: who makes Chimera's voice?

Everything else follows from this.

### A. Our own code makes it — **chosen, 2026-12-29**

The voice is made in the browser page, by `chimera/web/chimera/chimera.wasm` (committed, no build needed). The
notes and words come from `chimera/songs/<id>.song`, which is written syllable by syllable from the song's
PDFs: `ot-/.5/A3 her/.5/A3 phone/.5/A3 ~/.5/B3` — syllable, length, note, with `~` holding a syllable onto a
new note, `_` for a rest, `|` for a bar line.

**Why it won.** The user asked for the syllables and the timing to follow the sheets as closely as possible.
This route *is* that: the `.song` file is the sheet, and the same file feeds both the voice and what's on
screen, so they cannot disagree. No cursor to drift, no re-typing of lyrics.

**What it needs.** Rust, but only for two jobs: building `chimera/singer` to render a song to a file
(`cargo build --release`, once per machine), and rebuilding the voice app after `chimera/vendor/` is updated.
Playing an already-prepared song needs no build at all.

**What it costs.** Everything is ours to maintain. Live playing from the APC is our own code, not a tested
product.

### B. The upstream plugin makes it — **looked at, not taken**

CHIMERA ships ready-built plugins: `plugin-v0.2.4` (2026-12-24), **AU + VST3 + CLAP on macOS**, CLAP + VST3 on
Windows, signed and notarised. Made for exactly this — "sing lyrics from a DAW's piano roll". Install with
`curl -fsSL https://chimera.audio/install.sh | sh` or from the GitHub releases.

**How it works.** The plugin is an instrument on a Logic track. The lyrics are typed into *its* window, not
into Logic. Each note played takes the next syllable; holding a key and pressing another (legato) keeps the
same syllable on a new note. The transport resets its cursor to a start syllable (a host parameter, "Restart
lyrics on play", on by default).

**Why it's attractive.** No Rust build at all. The voice lives inside Logic, so no virtual audio cable is
needed — BlackHole drops out of the plan entirely. It is someone else's tested code.

**Why we didn't.** The words follow *the keys played*, not the sheet. One extra note and the rest of the line
is a syllable out, with no way for the projector page to know: the plugin's cursor and sung syllable are read
only by its own window, over a channel inside the embedded webview, with no port to the outside on macOS. The
page would have to mirror the plugin's rule over MIDI and hope they stay in step. The user wanted
sheet-accuracy, so this lost on its central point.

**When to reconsider.** If our own live voice turns out to be too much work or sounds worse, or if the project
moves towards improvising rather than following sheets. It is a real, working product and the fallback is
cheap: nothing in route A has to be thrown away to try it.

---

## The second question: who leads the clock?

Independent of the first. Open — the user was asked on 2026-12-29 and the answer isn't in yet.

### The page leads (what the karaoke kit does today)

The page keeps the song's time and sends MIDI to Logic: drums on channel 10, chords on 15, the song key on 16
(`pc/karaoke/player.html`, scheduled 120 ms ahead off a Worker timer so it holds time when Chrome is behind
Logic). `pc/karaoke/KaraokeKeyFollow.js`, pasted into Logic's Scripter on each track, listens to 15 and 16 and
keeps the band in key.

Good: one clock, and the generated drums reach Logic the same way. Bad: Logic is a follower, which is not how
someone who lives in Logic expects to work.

### Logic leads

Logic's timeline and transport are the truth; it sends MIDI clock and the page follows, scrolling lyrics in
step. Good: natural for a Logic user, and Logic's own Drummer and backing tracks fit straight in. Bad: the
page is useless without Logic running, and it must track Logic's position rather than its own.

### Neither

Logic plays an audio backtrack, you start both by hand. Nothing to build — and the lyrics drift from the drums
over the length of a song.

---

## Where the APC's notes go

In route A the page **must** receive them directly: the page is the instrument, and sending them APC → Logic →
back to the page over IAC adds a round trip to every note, which is audible.

Logic also needs the APC only if you want to play Logic's own instruments from the same keys. Then the input is
opened twice. **macOS allows that** (CoreMIDI lets several apps open one input); Windows usually gives a MIDI
input to one app alone and would need loopMIDI and a splitter. One of the few places the Mac is simply easier.

---

## The drum backtrack

Today Live mode plays `backtrack no vocals.mp3` from the song's folder. That is a stand-in, not part of the
design. The aim (asked for 2026-12-29) is that **the drums come from the same two PDFs**.

Most of it already exists: the PDFs give tempo, time signature, bar count and where sections start, all of it
already in the `.song` file; and the karaoke player already *generates* drums rather than playing a recording
(`BEATS` in `player.html`: rock, ballad, disco, shuffle, bossa, rumba, waltz, waltzrock, one line of `X`/`x`/`.`
per drum, with a fill every eighth bar). The missing step is choosing the pattern and how hard it plays **per
section**, from the sheets rather than by hand.

Then either keep sending it live on channel 10, or write a MIDI file per song for Logic to import as a region.
Live keeps one clock; a file can be shaped in Logic. Not decided.

---

## How the page reaches the Pi

**Chosen 2026-12-29: headers on the Pi.** `dashboard/dashboard.py` sends `Access-Control-Allow-Origin` and
answers the browser's preflight, in one `end_headers` override, so the dashboard, `/karaoke` and the media
tracks are all covered. A page served on the PC or Mac can now call seventeen endpoints directly over the
Ethernet cable — `/api/start`, `/stop`, `/state`, `/camera`, `/change`, `/source`, `/source-control`,
`/projector`, `/look`, `/singer`, `/singer-set`, `/layout`, `/config`, and `/karaoke/api/show`, `do`, `singer`,
`tele`.

No remote desktop, no SSH tunnel, no VPN: Ethernet and a browser are enough. The alternatives were a proxy
beside `pc/serve.py` (nothing to change on the Pi) or framing the Pi's page and giving up on integration.

The dashboard has no password, and did not before this change either; anyone on the network can reach it.

---

## Smaller things that are still open

- **Where the media lives.** The code reads `vision-media` beside the repo. `media/` inside the repo holds a
  copy of two songs and one video so a fresh clone works. They are copies and do not follow each other. If the
  Mac should be self-contained, point the code at `media/` and retire the other path.
- **What `pc/serve.py` is allowed to do.** It only hands out files. Anything local — rendering a song, building,
  reading the song files — could be given an endpoint, which would let the whole job be done from the page
  instead of the command line. A choice, not a limitation.
- **The karaoke kit's future.** It runs in an iframe, untouched apart from one line. It is meant to merge into
  Chimera properly; the name is Chimera.
- **What stays in this repo.** Its git remote is the Pi itself. Pi-only files were dropped from this clone on
  2026-12-29; the Pi keeps its own and reads them by absolute path, so nothing there broke — but the Pi must
  never pull from here, or it would lose them.
