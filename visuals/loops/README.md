# Loops (profile 1: Ink & Sigil)

One-minute loops for filling a long set (3 hours) with something alive on top of the video. Each loop repeats
seamlessly: all movement comes back to where it started after exactly 60 s, so they can run on repeat.
Calm by default, with events every 10–30 s (stamps, flashes, reveals, tears) so there is always something to catch
the eye, but nothing constantly frantic.

Per loop:
- `<name>.webm`: the overlay itself, **with transparency** (VP9 + alpha), 1280×720, 25 fps, 1500 frames
- `<name>-preview.webm`: the overlay over 60 s of the Skaraborgs Sista Riddare video, to watch (browser, VS Code)
- `<name>-sheet.png`: six frames over the video, every 10 s

Code: `designs/loop_<name>.py` (each file starts with a description). Render: `./render.py loop <name>`;
try changes fast with `./render.py loop <name> --sheet`. Check a file: `tools/check_loop.py loops/<name>.webm`
(transparency, frame count, seam).

## What is rendered now (2026-12-18, after the user's pick)

The user kept eight: signal-echo, misprint-violet, globe-calm, signal-color, globe-solo, riso-alive, liquid-flood,
misprint-stars. The renders of plum-haze, liquid-oil, liquid-bloom, liquid-marble, liquid-veil, globe-scan and
ticker-slow, and the emblem-seal still, are deleted; their code is kept (globe-calm and globe-solo build on
globe-scan's code). Round 1's renders are deleted too (code kept); relic-procession, dot-logo and signal-mark are
deleted, code too. Next round (5) is stills after profile 2: `stills/house/`.

## Round 4 (2026-12-18)

| Name | From | Note | What changed |
|------|------|------|--------------|
| signal-echo | signal-mark | liked the look of its echoes (pink/violet copies of the outlined logo); drop signal-mark | A sliced ghost all the time, sending out a wave of pink/violet echoes every 7.5 s that drift apart and fade; colour-split slips |
| plum-haze | plum-signal (round 1) | bring it back, but about the pink/violet and the plum haze | Haze reaching further in, violet and pink light clouds in it, streaks and bokeh in both colours; the logo only as a pink + violet pair, no white |
| misprint-violet | misprint-stars | drop the stars, other colours, some purple | Red over a violet and a pink misprint; a plum cloud passing through the red |
| liquid-oil | (redone) | more variation, not such big blobs | Drops of many sizes gathering in places, scattered beads elsewhere, some deeper red |
| globe-calm | globe-solo | no white light on the globe | No scan band, no glint |
| signal-color | | not the colour version the user meant, but keep it | Unchanged |

## Round 3 (2026-12-17, evening)

| Name | From | Note | What changed |
|------|------|------|--------------|
| liquid-flood / -marble / -bloom | liquid-veil | liquid but dim, over more of the screen, same grey and red | Flood: a faint film everywhere with slow openings; marble: contour threads; bloom: ink drops in water. Flood liked, marble not |
| liquid-oil | liquid-flood | more oily, liquid slower | Big thick blobs, about 3x slower, an oily sheen and thin glints from a light on the surface |
| signal-color | signal-mark | only the phases with colour, and longer | Twice a minute ~20 s of the pink/violet split, breathing and jumping, then echoes; only a coloured ghost between |
| globe-solo | globe-scan | no logo, no dots, fewer scans; the stars as they are | One scan a minute, then ~40 s of quiet globe |
| riso-alive | (changed in place) | less alive, no blinking star, dimmer and cooler | Half the wobble and sway, a small stir instead of the wake, no 4-point stars, still grain, ink at 60 % |
| emblem-seal | (now a still) | red between the 9s should be black; no FOREVER; a still for now | Open loops filled black; the ring says SPICE 99 only |

## Round 2 (2026-12-17)

After the user watched round 1 on the dashboard's Experiments tab. Their notes, and what came of them:

| Name | From | Note | What changed |
|------|------|------|--------------|
| signal-mark | plum-signal | liked the central logo, not the background | Only the logo; a faint ghost always there with sliding slices; flicker, scan, tear, and drifting echoes |
| misprint-stars | misprint-title (still) | liked it, but redo the stars | Now a loop: drifting misprint, boiling ink, a glint sweep; new thin riso sparkles born on the letters |
| riso-alive | riso-drift | make the symbols a bit alive | Each mark breathes, wobbles like wet ink, boils, has its own misregistration, and now and then wakes |
| relic-procession | riso-relic (still) | liked the idea and the bottom logo; more relics, more dynamic | Relics (`designs/relics.py`: key, chalice, candle with flame, crown, heart, sword, ring cross, sun) walk and swing; a big one stamped every 6 s and worn away; no MMXXVI |
| liquid-veil | liquid-premiere | more liquid, fainter | A see-through veil, faster flow folding into itself, glossy ridges; sigils and wordmark kept |
| dot-logo | halftone-tide/-wash | a bit meh, but the dot logo is great | The dot-made wordmark is the piece: gathers, ripples, moire, tide, scatters |
| globe-scan | globe-grid + klubben-globe | the shimmer must follow the globe's curve; liked the still's logo | The light is computed on the sphere (latitude band + a ring at that latitude + a meridian glint) |
| ticker-slow | wordmark-ticker | bigger, slower, no flicker | 100 px band, 4 steps a minute, no flash or stutter |
| emblem-seal | (fixed in place) | black gaps in the 9s | The emblem's open loops are filled with vermilion |

Scrapped from the demo: sigil-dust, liquid-frame and the other stills. drom-echo stays for later.

## Round 1 (2026-12-16): renders deleted 2026-12-17, code kept

## Calm filler ("more mundane")

| Name | Direction | What happens |
|------|-----------|--------------|
| riso-drift | A Riso Relic | Vermilion riso crosses, sparkles, stars and small sigils drift up both side edges with a pale misprint. The riso wordmark is stamped into a corner at 4 s, 24 s and 44 s, holds and fades away speck by speck. |
| sigil-dust | B Liquid Sigil | Generated black sigils with red halos float like slow dust in three depths; their toner edges boil slightly (stop-motion). The wordmark rises in at the bottom from 20 s to 40 s. |
| halftone-tide | C Duotone Club | Ultramarine and coral halftone rises and falls like a tide along the bottom with a fringe at the top; the dots crawl; a swell passes at 8, 28 and 48 s. From 30 s the wordmark forms out of coral dots in the top fringe. |

## Sharp and clear

| Name | Direction | What happens |
|------|-----------|--------------|
| wordmark-ticker | website banner | The website's wordmark as a ticker: solid red along the bottom running left, outlined along the top running right. The bottom band flashes (solid bar, wordmarks cut out, strobing) at 7, 22, 37, 52 s; the ticker stutters at 33 s. Pure vector. |
| globe-grid | C Duotone Club | A coral wire globe, half off the right edge, turns once a minute; black stars with mauve shadows orbit it, passing behind and in front; a white scan line sweeps down it three times a minute; halftone breathes in the bottom-left corner; wordmark top left. |
| emblem-seal | badge | Corner seal: the S99 emblem in a turning ring of text with four twinkling sparkles; the emblem breathes and flips like a coin at 10, 30, 50 s. Made to sit in a corner for hours. |

## Mysterious and edgy

| Name | Direction | What happens |
|------|-----------|--------------|
| liquid-premiere | B Liquid Sigil | Red and grey liquid flows round the borders, its inner edge breathing. Black sigils grow out of it one by one, linger, then melt (sink, run, break into dots). At 12 s and 42 s the wordmark surfaces in the lower part: melted, then sharp, then melting back. |
| plum-signal | F Plum Smoke | Plum haze with faint scan lines; pink light streaks fall at the sides, bokeh drifts up. The rough white outlined wordmark comes through like a bad signal: flickers in with a pink/violet split and leaves an afterimage (3 s, 30 s), is drawn and wiped by a scan line (13.5 s, 42 s); everything tears sideways at 23 s and 51 s. |
| drom-echo | E Zine Collage | The toner wordmark, the S99 emblem and a violet ink blot wander along the edges, leaving copies that linger and fade from black to violet, like photocopies of photocopies. The copier jams (slices tear) at 17 s and 47 s; a black tape strip with "Spice 99 (LIVE)" slides in as a lower third from 26 s to 39 s. |

## Checked (2026-12-16)

All nine rendered in full and checked with `tools/check_loop.py`: 1500 frames each, real transparency (alpha 0..255),
and no jump where the end runs into the start. Sizes 9 to 60 MB per loop; render times on the Pi 3 to 18 minutes
(globe-grid is the slowest, wordmark-ticker the fastest).

| Name | Covered on average | File |
|------|-------------------|------|
| riso-drift | 2.7 % | 22 MB |
| sigil-dust | 3.9 % | 9 MB |
| halftone-tide | 17.7 % | 60 MB |
| wordmark-ticker | 3.3 % | 12 MB |
| globe-grid | 10.6 % | 51 MB |
| emblem-seal | 1.8 % | 10 MB |
| liquid-premiere | 19.8 % | 11 MB |
| plum-signal | 54.0 % (the haze covers everything, faintly) | 11 MB |
| drom-echo | 7.0 % | 20 MB |

Two things found and fixed during the check:
- drom-echo: the echo copies were not on a schedule that repeats every minute (1500 frames is not a multiple of 8),
  so all echoes jumped at the seam. Now the copies are counted on the loop (186 per minute).
- The checker now weighs colour by transparency: fully transparent pixels can carry colour that never shows (faded
  echoes), which made it report jumps that are not visible.

Known and left alone: the encoder puts a keyframe every 2 s, and in dense halftone (halftone-tide, globe-grid's corner)
each keyframe sharpens the dots very slightly. Measurable, not visible (checked zoomed in). The stage conversion
re-encodes anyway.

## Notes for later (the dashboard box)

- Ordering for a long night: the calm ones can run for long stretches, the sharp ones work as "station identity"
  between parts, the edgy ones for peaks or changes. Mixing two (e.g. emblem-seal in the corner + sigil-dust)
  works too, as they keep to different areas.
- The stage needs its own format (picture | grey transparency side by side, HEVC, hardware-decoded); converting
  these files is a single ffmpeg step when the box is built.
- Longer or never-repeating versions are possible: the loops are code, so a loop can be rendered at 2 or 5
  minutes. Running them live is not possible as they are: the Python code makes 1.3 to 7 frames a second on the
  Pi, and the stage needs 25. Live would mean rewriting a loop for the GPU.
