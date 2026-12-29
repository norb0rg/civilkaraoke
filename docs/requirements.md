# What has to be installed — PC and Mac

The Pi's own list is `docs/pi/requirements-pi.txt` (apt + pip, Pi only). This page is the PC/Mac side.
Kept up to date as we build. Mac-specific detail: `mac.md`.

| | Windows PC (today) | Mac (later) | Needed for |
|---|---|---|---|
| Python 3 | ✅ 3.14.5 | `brew install python` | `pc/serve.py`, `dashboard/`, `source/`, `chimera/` |
| ffmpeg | ✅ on PATH | `brew install ffmpeg` | `fx/`, `source/`, karaoke video |
| poppler (`pdftoppm`) | ❌ **missing** | `brew install poppler` | `chimera/prepare.py` renders the lyrics PDF to a picture; without it that step fails |
| Git | ✅ 2.54 | Xcode tools or `brew install git` | the repo |
| Chrome | ✅ | `brew install --cask google-chrome` | the projector page, Web MIDI |
| Rust (cargo) | ✅ 1.101.0, GNU toolchain | `brew install rustup-init` → `rustup-init` | **only** the two jobs below |
| Bun | ❌ not installed | `brew install oven-sh/bun/bun` | only rebuilding the voice app |
| Virtual MIDI | loopMIDI (not installed) | IAC Driver — built in, switch it on | the page's clock → DAW |
| Virtual audio | VB-Cable (not installed) | BlackHole 2ch (`brew install --cask blackhole-2ch`) | Chimera's sound → DAW. **May not be needed at all**, see below |
| DAW | Reaper, only as a stand-in | Logic Pro (App Store) | drum backtrack |

## Rust: what actually needs it

Most of Chimera runs here with **no Rust build**:

- The browser side is already built and committed: `chimera/web/chimera/chimera.wasm` (1.3 MB, in Git).
  The Chimera tab, the Boxes and Video views and the Voice lab use it as it is.
- The pre-sung songs are rendered files: `chimera/sung/*.mp3` + `.tele`, 6 songs × male/female, copied here.

Rust is needed for exactly two jobs:

1. **Singing a new or changed song to file** — `chimera/sing.py` runs `chimera/singer/target/release/singer`,
   so that binary has to be built per machine: `cd chimera/singer && cargo build --release`.
   Windows note: the toolchain here is **GNU**, not MSVC, because there is no Visual Studio on this PC and the
   singer's dependencies (`flate2`, `serde`, `serde_json`, the vendored `chimera` crate) are pure Rust.
   On the Mac the normal toolchain is right; no equivalent choice to make.
2. **Rebuilding the voice app** after updating `chimera/vendor/` — `voice-app/build.sh`, `voice-lab/build.sh`.
   Needs Bun as well and the `wasm32-unknown-unknown` target (`rustup target add wasm32-unknown-unknown`).
   Not needed until the vendored Chimera is updated.

## The upstream plugin may replace part of this

Chimera ships ready-built plugins — `plugin-v0.2.4`, 2026-12-24: **CLAP + VST3 on Windows, CLAP + VST3 + AU on
macOS**, from https://github.com/jamesondh/chimera-vocal-synth/releases (macOS/Linux also via
`curl -fsSL https://chimera.audio/install.sh | sh`). Its stated purpose is *"sing lyrics from a DAW's piano roll"*,
with Sing, Play, Speak and Beatbox modes; the host plays the notes.

If that fits Chimera live, then on the Mac the voice is an **AU inside Logic**: the APC plays it, Logic has the
audio already, and **BlackHole is not needed**. On Windows the same binary is CLAP/VST3 and needs a host.
Not tried yet — this is a finding, not a decision.
