# media — enough to run Chimera straight after a clone

The rest of the material stays outside Git, in `vision-media` beside the repo (the Pi's `~/Music/songs` and
`~/Videos`). This folder holds just enough that someone cloning the repo — the Mac, next — can run two songs
and one video without copying anything by hand.

    media/songs/agony/                     everything the song needs
    media/songs/it-aint-me-babe/           same
    media/Videos/<Skaraborgs ...>.mp4      the original
    media/Videos/streaming/<same name>     the Pi's stream-ready copy (more keyframes, instant seeking)

Their notes are in `chimera/songs/agony.song` and `chimera/songs/it-aint-me-babe.song`, and both songs' sung
voices are kept in `chimera/sung/` (an exception in `.gitignore`), so Song mode works at once and nothing has
to be sung again.

**These are copies.** Code still reads `vision-media`; nothing points here yet. If a PDF or a backtrack is
changed in one place, the other does not follow.

Each song folder holds, by role: `vocals.pdf` (melody + lyrics; agony has `vocals tab.pdf` instead),
`lyrics chords.pdf` (chords above the words), `backtrack no vocals.mp3` (what Live mode plays under the song today — a stand-in, not a requirement), `backtrack.mp3`
(with the singer, for checking), `info.txt`, the made `lyrics.png` + `lyrics.json`, and the other parts'
sheets (piano, choir, synth) where they exist.

Only the plain Skaraborgs video is here, not the karaoke cut (377 MB) and not the `.hevc` streaming copies,
which only the Pi's own decoder uses.
