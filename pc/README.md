# pc — the local page on the PC (later the Mac)

The projector page is meant to live here, in Chrome: the Pi's video underneath, Chimera's lyrics, the keys being
played and Chimera's videos on top. This folder is the start of it.

## Starting it

From the repo root, whichever machine you are on:

    python pc/serve.py        # Windows
    python3 pc/serve.py       # macOS

It prints the address and opens the browser itself. **Ctrl-C** stops it. Another port:

    PC_PORT=8071 python3 pc/serve.py                 # macOS, and Git Bash on Windows
    $env:PC_PORT=8071; python pc/serve.py            # Windows PowerShell

Paths in this repo are written with forward slashes (`pc/serve.py`, `pc/index.html`), which both systems
understand. Only `python` vs `python3` differs.

Nothing is built or generated first — the page is plain HTML and is read from disk on every request
(`Cache-Control: no-store`), so an edit shows on a reload. The server only serves this folder.

**It has to be served, not opened as a file.** Chrome gives a `file://` page no Web MIDI and will not play the
Pi's stream. `http://localhost` counts as a secure address, so serving it locally is enough — no certificate.

Nothing else has to run for the page to open. For the parts that need the Pi, the Pi has to be reachable on the
cable (`192.168.0.10`) with its own dashboard service up; that service starts at boot, so normally it just is.

## The three views

One at a time, each with the whole window. Buttons in the bar, or the keys `v`, `k`, `d`:

| View | Key | What it is |
|---|---|---|
| **Video** | `v` | a live stream from the Pi: camera, person effects, Source or VHS |
| **Karaoke** | `k` | the kit's player, `karaoke/player.html`, served from here |
| **Dashboard** | `d` | the Pi's own dashboard on port 8080 |

Also `f` for full screen and `h` to hide the bar, for the projector. The Pi's address, the chosen stream and the
view you were last in are remembered in the browser.

**Why a whole window each.** Both pages size themselves from the viewport — the Pi's dashboard builds its preview
column with `calc((100vw - 420px) * .87)`, the karaoke player fills `100vh` and sets its screen on `<body>`. In a
narrow frame they draw a layout they were never meant to have. A full window gives each its own look, and keeps
the player's globals and colours away from this page.

The karaoke frame carries `allow="midi; screen-wake-lock; clipboard-write"`: without `midi` an iframe gets no MIDI
at all, whatever the browser's own permission says.

## What is generated, and when

The page itself never is. These are the things in the project that are built, none of them needed to open it:

| Thing | Command | When |
|---|---|---|
| The singer binary | `cd chimera/singer && cargo build --release` | once per machine, before singing a new song |
| A song's lyrics picture and voices | `python chimera/prepare.py <id>` | once per song; remade when its notes, words or PDF change |
| The voice app (`chimera/web/chimera/`) | `chimera/voice-app/build.sh` | only after updating `chimera/vendor/` |

`chimera/web/chimera/chimera.wasm` is committed, so the browser side of Chimera needs no build at all.

## Talking to the Pi

Since 2026-12-29 the Pi's dashboard sends `Access-Control-Allow-Origin` and answers the browser's permission
question (`dashboard/dashboard.py`), so a page served from here may call `/api/...` and `/karaoke/api/...`
straight over the cable. That is what the projector page will be built on; today the page only frames the Pi's
dashboard rather than driving it.

See `../docs/roadmap.md` for how the whole thing fits together, and `../docs/mac.md` for the Mac.
