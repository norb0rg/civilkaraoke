# Where everything is written down

Start here. Each line says what the page is for and who it is for.

## If you are setting up the Mac

1. **`requirements.md`** — what has to be installed, PC and Mac side by side, and what each thing is for.
2. **`mac.md`** — everything that is different on the Mac: the installs, IAC instead of loopMIDI, BlackHole
   instead of VB-Cable, the Ethernet adapter and its settings, what to watch out for. Kept up to date as the
   work goes on.
3. **`../pc/README.md`** — how to start the local page (`python pc/serve.py`) and what its three views are.

## If you want to know how it all fits together

- **`roadmap.md`** — the three machines, the order of things on stage, which program uses what, what needs
  compiling, the steps to get a song ready, where every file lives, what is done and what is next.
- **`approaches.md`** — *why* it is built this way: the routes that were considered, which was chosen and on
  what grounds, and what is still open. Read this before changing a decision.
- **`handoff-2026-12-29.md`** — the story up to the move from the Pi to the PC.

## The parts

- **`../chimera/README.md`** — Chimera itself: the singer, the song format, the views, how a song is prepared.
- **`../pc/README.md`** — the local page on the PC/Mac.
- **`../dashboard/README.md`** — the Pi's dashboard: every effect, every setting, Hold and Live, the Source box.
- **`../fx/README.md`** — the video effects and how they are made.
- **`../media/README.md`** — what song material is kept in the repo and what stays outside it.
- **`../karaoke/README.md`** — the old karaoke tab, kept at its address, no longer in the menus.
- **`../visuals/README.md`** — the Spice99 art profiles and overlays.

## The Pi

- **`pi/`** — the Pi's own configuration, copied here for reference: `mediamtx-pi.yml`, `requirements-pi.txt`.
- **`fix-wifi.md`** and **`fix-wifi.sh`** — when the Pi drops off the network.
- **`stage-plan.md`**, **`2026-12-20-chimera-live.md`** — older plans, kept for their reasoning.

## For Claude

`../CLAUDE.md` holds the lasting rules: the machines, what runs where, how the user wants to work.
`approaches.md` holds the reasoning. This repo's git remote is the Pi itself — see the last section of
`approaches.md` before pushing anything.
