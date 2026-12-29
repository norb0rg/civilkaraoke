# Chimera / vision: the PC side

This repository was cloned from the Raspberry Pi (`minima-cm5`) on 2026-12-29. The Pi keeps its own copy in
`~/vision` and keeps running; this copy on the Windows PC is where new work happens from now on. A Mac (with
Logic Pro) takes over from the PC later, so prefer tools that run on both Windows and macOS.

What happened before this PC took over, and what the user asked for: `docs/handoff-2026-12-29.md`.

## The machines

| Machine | Role | Reach it |
|---|---|---|
| Pi `minima-cm5` (CM5 8 GB, Hailo-8, Debian 13) | Camera in (Panasonic AW-E600 via USB-Live2), Hailo scripts, video effects (trail, mosh, blocked...), saved videos and YouTube (the Source box). Later maybe only camera + Hailo. | Ethernet cable: `192.168.0.10` (Wi-Fi: `192.168.1.18`, `minima-cm5.local`). SSH user `norb0rg`. |
| This Windows PC | Projector, dashboard, Chimera live, APC Key 25 | Pi sees it as `192.168.0.75` on the cable |
| Mac (later) | Same as the PC, plus Logic Pro | |

On this PC: `python pc/serve.py` opens the local page (http://localhost:8070) with the Pi's video, the karaoke
player and the Pi's dashboard, one view at a time. It must be served, not opened as a file. See `pc/README.md`,
and `docs/roadmap.md` for how the whole thing fits together.

Pi services, reachable from here:
- Dashboard (today's control page): http://192.168.0.10:8080
- Video streams (MediaMTX): WebRTC `http://192.168.0.10:8889/<name>`, RTSP `rtsp://192.168.0.10:8554/<name>`.
  Names: `aw-e600` (camera), `aw-person` (person effects), `aw-source` (saved video / YouTube), `aw-vhs`.
- Commands on the Pi: `ssh norb0rg@192.168.0.10 "~/vision/vis <command>"` (`vis status`, `vis start trail`,
  `vis stop`, `vis source youtube <link>`, ... see `vis` in this repo for the full list). Start and stop things through
  `vis`, never the scripts themselves.

## The plan (decided 2026-12-29, still being worked out with the user)

- The projector moves to the PC/Mac. Ideally it shows a local HTML page in Chrome; otherwise an http dashboard like today.
- On that page: the Pi's video stream underneath, Chimera's lyrics, the keys being played, and Chimera's videos on top.
- **Chimera live is the top priority** (over pre-sung songs): the APC Key 25 mk2 plugs into the PC, Chimera sings the
  notes with the song's words, its sound goes into Logic (virtual audio device: BlackHole on Mac, VB-Cable on Windows).
- Logic plays the drum backtrack. The songs are made from two PDFs per song (`vocals.pdf` + `lyrics chords.pdf`).
  One clock for all of it: the Chrome page leads and sends MIDI (IAC Driver on Mac, loopMIDI on Windows).
- The "karaoke kit" (KaraokePlayer.html + Logic Scripter KaraokeKeyFollow.js) is work in progress and merges into
  Chimera. The name is Chimera.
- This repo stays mostly as it is; new modules are added to stream the Pi's video to the PC/Mac and build up from there.
- Logic is Mac-only. Until the Mac is in the loop, Windows carries everything except the Logic parts.

## What runs where

Only on the Pi (hardware): camera capture (USB-Live2 driver is Linux-only), `panasonic/` Hailo scripts and `models/`
(`.hef` run only on the Hailo-8), `picam/`, `hailo-driver-fix/`, `watch_temperature.py`, the `vis` launcher (bash,
systemd), `stage/` (uses the Pi's video decoder and Wayland).
Portable (Python, ffmpeg, Rust, browser): `dashboard/`, `fx/`, `source/`, `chimera/` (the Rust singer needs a
rebuild here: `cd chimera/singer && cargo build --release`; `chimera/vendor/` is not in Git, clone
github.com/jamesondh/chimera-vocal-synth into it).

Not in Git, copied by `setup-pc.ps1`: on this PC the repo is `C:\Users\User\Documents\repos\vision` and the
media is in `C:\Users\User\Documents\repos\vision-media`: `songs\<id>\` (the Pi's `~/Music/songs`: song PDFs,
backing tracks) and `Videos\` (the Pi's `~/Videos`, saved videos); `chimera/sung/` (pre-sung songs) is in the repo
folder. Code from the Pi looks in `~/Music/songs` and `~/Videos`: point it at `vision-media` when it runs here.
Also copied: `visuals/loops/*.webm` (Spice99 loops), `chimera/vendor/` (Chimera itself, unchanged upstream commit
f462be2), the fonts the lyrics pictures use in `vision-media\fonts` (the Pi's code reads them from `/usr/share/fonts`:
DejaVuSans-Bold in chimera/video/sheet.py, NimbusSans-Bold in chimera/video/make.py), and for reference
`docs/pi/requirements-pi.txt` (the Pi's Python packages; no requirements file existed) and `docs/pi/mediamtx-pi.yml`.
The dashboard's own look (HTML, CSS, JS, fonts) is all in Git. The dashboard itself does not run here as it is: it
calls `vis` (bash, systemd, the Pi's processes), and several files hard-code `/home/norb0rg` (dashboard.py, params.py,
monitor.py, terminal.py). Never copied: `models/` (Pi only) and `test-video/` (a private
recording of the user, it must not leave the Pi).

## Song files

All song material is in `~/Music/songs/<id>/`, the folder named like the Chimera song id (`chimera/songs/<id>.song`):
`vocals.pdf` (melody + lyrics), `lyrics chords.pdf` (chords above lyrics), `backtrack no vocals.mp3`, `info.txt`.
Timing comes only from the sheets, never from recordings (exception: covers with `stems/vocals.wav`).
Chimera's pronunciation is English only. See `chimera/README.md`.

## How the user wants Claude to work

- Q&A and research before anything major; report plainly when something isn't supported and ask before building
  workarounds. Keep changes to what was asked.
- Commit only when the user says so, and never remind them about Git. No backup or snapshot folders: Git holds history.
- Tests: a syntax/compile check plus one short start check, then hand over; the user tests together later. No long
  background runs. Before measuring CPU/fps on the Pi, stop everything else first (`vis stop all`, `vis source off`, `vis hide`).
- Claude may stop or replace whatever effect runs on the Pi without asking.
- When something is dropped, ask once whether to remove it, then also clean its menus and notes.
- `dashboard/experiments.html` (/experiments) is Claude's own tab for showing the user things.
- Plain words in answers; the user writes quickly, read for intent.
