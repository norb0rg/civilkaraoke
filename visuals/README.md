# Visuals: Spice99 overlays

Art direction and generated overlays for visuals laid **on top of a playing video** (later: their own box in the
dashboard). Started 2026-12-16. Not connected to the Hailo scripts, the fx effects, vis or the dashboard yet.

## What is where

| Folder | What |
|--------|------|
| `profiles/1-ink-sigil/` | **Profile 1: Ink & Sigil**, from six chosen posts. `PROFILE.md` (read this first), `palette.json`/`.png`, `moodboard.png`, `details/` (zoomed textures) |
| `profiles/2-whole-house/` | **Profile 2: Whole House**, the Instagram account as a whole. `PROFILE.md`, extra palette, moodboard of all 13 |
| `reference/` | The Instagram screenshots: `screenshots/` as saved, `profile-1/` and `profile-2/` renamed by post |
| `brand/` | Wordmark from spice99.world (SVG + 3000 px PNG), S99 emblem (300 px original + `s99-emblem-smooth.png`, a clean 1800 px mask made by `tools/prepare_brand.py`) |
| `stills/` | Still overlays (transparent PNG, 1920×1080) + `-preview.jpg` over a video frame; `sheet.jpg` shows all. See `stills/README.md`; `stills/house/` = round 5, after profile 2 |
| `loops/` | One-minute seamless loops with transparency (`.webm`), previews over video (`-preview.webm`), frame sheets (`-sheet.png`). See `loops/README.md` |
| `spice/` | The drawing library: `ink.py` (palette, transparent canvas), `noise.py` (fields that loop), `texture.py` (stipple, riso speckle, halftone, wobble, tears), `marks.py` (wordmark, emblem, generated sigils, stars, crosses, globe, text), `looks.py` (recurring looks), `video.py` (writing loops) |
| `designs/` | The stills (`stills.py`) and one file per loop (`loop_<name>.py`); each file starts with a description |
| `tools/` | `palette_scan.py` (measures colours of images), `boards.py` (moodboards, palette sheets), `prepare_brand.py` |

## Rendering

    cd ~/vision/visuals
    ./render.py list                       # names
    ./render.py stills                     # all stills (or: ./render.py stills liquid-frame ...)
    ./render.py house                      # round 5 stills after profile 2 -> stills/house/
    ./render.py loop sigil-dust --sheet    # six frames only, a few seconds: for trying changes
    ./render.py loop sigil-dust            # the full minute: 3 to 20 minutes on the Pi, depending on the loop
    ./render.py loops                      # all loops, one after the other
    ./render.py loop sigil-dust --size 1920x1080   # bigger (all sizes scale)

Everything is generated from code and seeds: change a seed or a number in `designs/` and render again.
Nothing is traced from the posters; the sigils are generated (every seed is a new glyph).

## Formats

- Loops: 1280×720 (the projector's useful 16:9 size, see docs/stage-plan.md), 25 fps (like the stage), 60 s = 1500
  frames, seamless (all movement repeats exactly each minute). VP9 with an alpha channel in WebM: plays with
  transparency in Chrome/Firefox and in ffmpeg/GStreamer.
- For the stage (later): the stage lays layers over the video with transparency packed as "picture | grey
  transparency" side by side in HEVC, which the Pi decodes in hardware. Converting a loop to that is one ffmpeg
  command; not done yet, as it belongs with building the dashboard box.
- Previews use ~/Videos/Skaraborgs Sista Riddare - Bortom allt men ändå nära.mp4 as the video underneath
  (they played the Medieval night).
