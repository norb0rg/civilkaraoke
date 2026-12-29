# For the Mac

A running list of what has to be done differently, or done again, when the work moves from this Windows PC to the
Mac. Kept up to date as we build: every new piece on the PC side adds its line here.

Started 2026-12-29. Nothing on this page is done yet — the Mac is not in the loop.

## Install on the Mac

| What | Why | How |
|---|---|---|
| Python 3 | `pc/serve.py`, `dashboard/`, `source/`, `chimera/` | `brew install python` (macOS ships one, brew's is newer) |
| Rust | only for singing new songs to file and for rebuilding the voice app — see `requirements.md` | `brew install rustup-init` then `rustup-init`, or https://rustup.rs |
| Chrome | the projector page | `brew install --cask google-chrome` |
| BlackHole | virtual audio: Chimera's sound into Logic (VB-Cable does this on the PC). **Maybe not needed** — if Chimera runs as an AU inside Logic, the audio is already there | `brew install --cask blackhole-2ch` |
| Logic Pro | drum backtrack, the Scripter parts | App Store |
| ffmpeg | `fx/`, `source/` | `brew install ffmpeg` |
| poppler | `chimera/prepare.py` renders the lyrics PDF with `pdftoppm` | `brew install poppler` |
| Bun | only for rebuilding the voice app from `chimera/vendor/` | `brew install oven-sh/bun/bun` |

## Set up on the Mac

- **MIDI out of the page**: the Chrome page leads the clock and sends MIDI. On the Mac that goes through the
  **IAC Driver** (Audio MIDI Setup → MIDI Studio → IAC Driver → tick "Device is online"), not loopMIDI.
- **Virtual audio**: BlackHole 2ch instead of VB-Cable. Chimera plays into BlackHole, Logic records/monitors it.
- **APC Key 25 mk2**: class compliant, no driver; it just shows up.
  - **Two apps on one keyboard.** If the Chrome page and the DAW both have to see the APC (the page to follow the
    lyrics, the DAW to play the voice), macOS CoreMIDI lets several apps open the same input, so this should just
    work. On Windows a MIDI input is usually held by one app alone, so the PC needs loopMIDI and a splitter.
    To verify on the Mac before relying on it.
- **The media folder**: on the PC it is `C:\Users\User\Documents\repos\vision-media`
  (`songs\<id>\` and `Videos\`). On the Mac pick one place, e.g. `~/vision-media`, and point the same setting at it.
  Code copied from the Pi still looks in `~/Music/songs` and `~/Videos` — that has to be a setting, not a path in
  the code, or the move costs a day.
- **Ethernet to the Pi**: the Pi is `192.168.0.10` on the cable and sees the PC as `192.168.0.75`. The Mac needs
  its own fixed address on that cable — `192.168.0.76` is free.
  - **A USB/USB-C → Ethernet adapter is fine.** No Mac has a built-in port any more. Common gigabit adapters
    (Apple's own, Belkin, UGREEN, Anker; Realtek RTL8153 or ASIX AX88179 inside) need no driver on modern macOS.
    A Thunderbolt dock with Ethernet does the same job. Avoid cheap 2.5 GbE adapters that ask you to install a
    kext — not worth it: the video stream needs well under 100 Mbit/s, so even a USB 2.0 100 Mbit adapter carries it.
  - Set it up in System Settings → Network: pick the adapter, **Manually**, IP `192.168.0.76`, mask
    `255.255.255.0`, and **leave the router/gateway empty** so the Mac doesn't try to reach the internet down the
    cable. Keep Wi-Fi above it in Set Service Order, so the internet still goes over Wi-Fi while the Pi goes
    over the cable.
- **`chimera/vendor/`** is not in Git: clone github.com/jamesondh/chimera-vocal-synth into it again on the Mac,
  then `cd chimera/singer && cargo build --release` — but only if songs have to be sung to file there. The
  browser side needs nothing: `chimera/web/chimera/chimera.wasm` is in Git and the sung songs are files.
- **The Rust toolchain choice does not carry over.** This PC uses the **GNU** toolchain because it has no Visual
  Studio; the Mac's normal toolchain is right and needs no flags. Don't copy the Windows command.
- **Chimera as an AU in Logic.** Upstream ships a signed, notarised AU/VST3/CLAP build for macOS
  (`plugin-v0.2.4`), made to sing lyrics from a DAW's piano roll. On the Mac this is the obvious thing to try
  first for Chimera live: Logic hosts it, the APC plays it, no virtual audio and no Rust build. The Windows
  release of the same plugin is CLAP/VST3 only and needs a host such as Reaper.
  - Its window differs per system: WKWebView inside the host's window on macOS, WebView2 on Windows, a tab in
    the normal browser on Linux. So the plugin's own screen will look and behave slightly differently here and
    on the Mac — test it on the Mac before trusting it on stage.
  - On macOS the computer keyboard belongs to the host, so letters typed in the plugin's window play no notes
    (on Windows they do). Only a difference if you play from the laptop keyboard instead of the APC.

## The order of things (as planned 2026-12-29, Chimera made by our own code)

```
APC Key 25 ──USB──► Chrome page ──┬── the voice (chimera.wasm in the page)
                                   │        └─► virtual audio (BlackHole / VB-Cable) ─► Logic
                                   ├── the visuals: keys, lyrics, the projector
                                   └── virtual MIDI (IAC / loopMIDI) ─► Logic: clock, drums, chords
```

The page is the only thing that reads the APC, and the page leads the clock. Logic follows: it plays the
drum backtrack and takes Chimera's audio in. Nothing has to split the keyboard between two programs.

Logic only needs to see the APC as well if you want to play Logic's own instruments from the same keys.
That is where the Mac is easier: CoreMIDI lets both apps open it, Windows would need loopMIDI and a splitter.

## Watch out for

- **Logic is Mac only.** Anything written on the PC that assumes Logic (Scripter scripts, the drum backtrack
  timing) can only be tested once the Mac is here. Keep those parts separate from the rest.
- **The drum backtrack should come from the song's PDFs, not from an mp3** (wanted 2026-12-29). The player
  already generates drums on channel 10 from a named pattern and the bar count; the missing step is picking the
  pattern and intensity per section out of the sheets. Whether Logic gets it as live MIDI or as an imported MIDI
  file is open. First real test on the Mac. See `roadmap.md`.
- **Keep paths out of the code.** Windows `C:\...` and Mac `~/...` — everything that touches a file should read a
  setting. Same for `python` vs `python3` in anything that calls Python from a script.
- **Chrome fullscreen on a projector**: the Mac puts a fullscreen window on its own Space, which can swallow
  keyboard shortcuts. Test the projector page on the second screen early.
- **Gatekeeper** will block BlackHole and anything downloaded until it is allowed in System Settings → Privacy.
- Chrome asks for permission per device for Web MIDI, and the page must be on `http://localhost` or https.

## Already true on both

- The Pi side does not change: streams on `192.168.0.10:8889` (WebRTC) and `:8554` (RTSP), commands through
  `ssh norb0rg@192.168.0.10 "~/vision/vis <command>"`.
- **The Pi's dashboard lets our own page read it** (2026-12-29): `dashboard.py` sends
  `Access-Control-Allow-Origin` and answers the browser's permission question, so a page served from the PC — or
  from the Mac — can call `/api/...` and `/karaoke/api/...` straight over the cable. Nothing to redo on the Mac;
  it is a browser rule, not an OS one.
- `pc/` (the local page and its small server) is plain Python and plain HTML: `python3 pc/serve.py` works the same.
