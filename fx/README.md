# fx: live visual effects for the club stream

Effects applied to the Panasonic AW-E600 feed for the projected visuals (experimental karaoke at Spice 99).
The look is currently made by **ntsc-rs** only: real NTSC/VHS emulation, not an imitation.

## Run

The camera feed must be running first: `~/vision/panasonic/aw_e600_feed.sh &`. Check whether it already is with
`pgrep -af aw-e600`.

```bash
vis start trail heavy        # start any task with the VHS look
vis vhs on | heavy | off     # switch the look on what is running, without restarting it
```

**The VHS look is a separate last step (since 2026-12-10), `vhs.py`:** it reads the finished stream of any task (the
camera feed and the Hailo scripts too), adds the look and publishes **http://192.168.1.18:8889/aw-vhs**. The stream
without the look stays available. The effects contain no VHS code. What that means compared with before:

- Karaoke lyrics get the look too (they used to be drawn after it). Karaoke is a separate step as well:
  effect → karaoke (`../karaoke/karaoke_stream.py`) → VHS look.
- For `mosh` the look now lies on top of the mosh, instead of being moshed along with the picture.
- With the look on there is one extra encode/decode, so more delay and CPU. With it off there is no cost.
- Not yet tried on live video. The versions from before are in Git: `git show old-snapshots:backups/2026-12-10-before-vhs-split/<file>`.

Datamoshing the whole picture:

```bash
~/vision/fx/ntsc_mosh.sh                     # → http://192.168.1.18:8889/aw-mosh
```

It has fine blocks (`QUALITY=3`) and no byte scrambling (`CORRUPT=0`), so the smear stays clear. It encodes the picture as MPEG-4 and throws away the
keyframes (`noise` bitstream filter), so movement smears over old pixels. `CORRUPT` (off by
default) scrambles a few bytes, so blocks break off. Every `CYCLE` seconds (20) one keyframe gets through and the picture resets. A few "Missing
reference picture" lines at startup are normal. The settings are at the
top of the script. It only moshes when something moves. Live, the whole chain uses about half the CPU.

## Person effects (Hailo)

These use the Hailo (YOLOv8 segmentation) to find the person, so stop any other Hailo script first. The camera feed
must be running.

```bash
~/vision/.venv/bin/python ~/vision/fx/ntsc_mosh_seg.py person       # only the person is datamoshed
~/vision/.venv/bin/python ~/vision/fx/ntsc_mosh_seg.py background   # person stays clear, only where they were is moshed (fades over BG_TRAIL = 10 s)
#   → http://192.168.1.18:8889/aw-person   (~20 fps)
~/vision/.venv/bin/python ~/vision/fx/snapshot_trail.py             # the person with a trail (style=copies|lines|liquid|echo)
#   → http://192.168.1.18:8889/aw-person      (~21 fps)
```

- **ntsc_mosh_seg.py:** moshes inside Python (PyAV MPEG-4 encode → decode, a keyframe every `KEYINT` frames that is
  thrown away except one every `CYCLE` seconds; `REPEAT` applies each movement frame several times for a longer smear; at a reset the moshed picture dissolves into the
  clean one over `RESET_FADE` seconds) and mixes the moshed and clean pictures using the person's outline. In person mode, `TRAIL` keeps the mosh
  visible where the person has just been. `QUALITY=3`, `CORRUPT=0`.
- **snapshot_trail.py:** the person leaves a trail behind, in one of four styles; see "Trail" below.
- **Video trail (`video_trail.py`, task `video-trail`; rebuilt 2026-12-11):** the live person, cut out, on top of a looped video, with the
  same trail as Trail and all its settings (it runs `snapshot_trail.py` with the video as the room). Own settings: `video=<file in ~/Videos>`
  (default `newest`), `sound=on|off`, `delay=400` (ms the sound waits for the picture). The sound is off in a preview and under the karaoke.
  Everything behind the person is replaced, also what they hold. `fxlib.VideoLoop` plays the video at the camera size (704×474), from a
  small copy in `cache/videos` (`fxlib.small_copy`). The copy is made the first time a video is used; until then the heavy original plays.
- **fxlib.py:** the shared parts: person outline, region blending (`mask_roi`, `blend`: OpenCV, only around the
  person), ntsc-rs as a per-frame filter (used by `vhs.py`), stream output, and the camera → Hailo → effect loop. The Hailo helpers come from `../panasonic/aw_seg8_stream.py`, so its thresholds apply here too.

Speed (2026-12-06, measured with the VHS look still inside the effects): three stages run at once on different frames: a detector thread (camera, Hailo,
turning its output into outlines), the main thread (the effect) and ntsc-live (the VHS look). The camera feed runs at
30 fps. Trail ~21 fps, mosh ~20 fps, with the CPU ~89% busy; ntsc-rs "could do" ~30 fps under that load.

## Preview: an effect next to the running one

```
vis preview mosh-person quality=12      # run it next to the running effect; the projector doesn't change
vis start mosh-person from-preview      # keep that one and stop the old effect
vis preview off
```

| Running | Preview | How |
|---|---|---|
| trail, video-trail, mosh-person, body-swap, blocked | any of these five | Inside the running effect, sharing its Hailo outlines (`fxlib.Live`), on /aw-preview, at most 10 fps. Start changes into it without a restart. |
| feed, mosh, echo | anything | A program of its own on its normal stream. `from-preview` keeps it, so the projector switches at once (video-trail restarts, to get its sound). |
| anything | mosh, echo | Same. |
| a Hailo script or person effect | one with another Hailo model | Not possible: only one program can open the Hailo. |

Measured 2026-12-10 with echo on the projector: echo stays at 30 fps in every case. Beside it: pose 30 fps (CPU 57%),
mosh-person 15 fps (93%), trail 8-10 fps (81-84%). A preview inside mosh-person took it from 15 to 10-12 fps. Trail was
slow by itself then: 60-120 ms per frame, against about 33 ms for mosh-person; since 2026-12-11 it is 10-30 ms.

## Changing effect without a restart

Trail, video-trail, mosh-person, body-swap and blocked use the same Hailo model and the same stream, /aw-person, so the running
program changes from one into another in about 0.2 s; the projector, karaoke and VHS look carry on. `vis start` does this by itself;
`vis switch <task> [name=value ...]` does only that and leaves karaoke and the look alone. Every other change of effect
is a restart. A new person effect: a script with `DEFAULTS`, `parse_settings` and `make_effect` like `body_swap.py`, added
to `PERSON_EFFECTS` and `person_effect` in `fxlib.py`, to `vis` (`T`, `ORDER`, `person`) and to the dashboard.

## Trail

`snapshot_trail.py`, four styles since 2026-12-11 (`vis set style=lines`):

- `copies`: a frozen cut-out of the person every `every` seconds. With `color=rgb` they are red, green and blue in turn and mix
  like light where they overlap: red + blue = magenta, red + green = yellow, green + blue = cyan. Where all three overlap, the
  oldest one's colour is left out, so it never turns white. (Before, all solid copies counted as equally old and blue was
  always the one left out, so nearly every overlap was yellow.)
- `lines`: only a thin outline, which drifts outwards like a ring in water.
- `liquid`: feedback. Every frame the trail is pushed along by a slow current, sharpened a little and faded, and the person is put
  on it again. `SHARPEN` makes the ripples; from about 0.3 it turns into noise.
- `echo`: like the Echo effect, but only of people, so the room stays sharp, and of any length.

| Setting | Default | Styles | What it does |
|---|---|---|---|
| `color` | rgb | copies, liquid | `rgb`, `magenta` or `real` |
| `line_color` | white | lines | `white`, `rgb` or `magenta` |
| `echo_color` | real | echo | `real`, `rgb` or `magenta` |
| `every`, `line_every` | 0.3, 0.8 | copies, lines | Seconds between two; at most 40 at a time (`MOST`) |
| `life` | 6 | copies, lines, liquid | Seconds until it is gone |
| `length` | 1 | echo | The same |
| `opacity` | 75 | all | How solid it is, % |
| `fade` | 50 | copies, lines | Part of its life spent fading, % |
| `tint` | 60 | copies, liquid, echo | How strong the colour is, %; not with `real` |
| `flow` | 50 | lines, liquid | How fast it moves away, %; 0 = not |

Time per frame on the test clip: copies and lines 11 ms (copies were 61 ms), echo 16 ms, liquid 29 ms.

## Body swap

`body_swap.py`: cut-outs in the shape of the person slide sideways over them, filled with the room beside them. The person
also slides out of their own outline, repeats in stacked copies, or is followed by themself from a moment ago. Rebuilt on
2026-12-10 from the clip the idea came from. Upright sections of the person also break loose, inside the
outline: moved aside, filled with the room, from a moment ago, or repeating the part next to them. Movements are uneven on purpose (class
`Motion`): changing speed, a little sway, some up and down, and short glitch jerks. With two people one can slide into the other's outline
(not tried with real people yet).

| Setting | Default | What it does |
|---|---|---|
| `where` | outside | `outside` = the cut-outs can slide off the person, `inside` = cut off at the outline |
| `shortest`, `longest` | 1.5, 5 | Each thing plays this many seconds, drawn anew each time; never the same one twice in a row |
| `normal` | 30 | % of the changes that go back to the normal person |
| `glide` | 70 | % of the changes that glide; the others jump from place to place, each in its own rhythm |
| `shift` | 100 | How far to the side things move, % |
| `back` | 3 | How many seconds back the past goes at most (up to 10); 0 = never |
| `layers` | 3 | How many upright sections break loose at most; 0 = none |
| `layer_size` | 25 | Width of the sections, % of the person's width; they vary around this |

## Blocked

`blocked.py`: people become a blurred pale or red shape, like the block in Black Mirror's White Christmas. Only the person:
the Hailo model has no guitar or microphone, but leaves them out of the outline by itself, so they stay visible. On 13
photos (2026-12-10) that worked for most; a guitar in the same shade as the clothes or in the dark got partly covered.

Some frames count a held thing as part of the body. So `blocked.py` also cuts out the things the model recognises (a laptop,
phone, cup, bag) from `confidence` up. Furniture and TVs don't count, as they are normally behind the person. Remembering
held things for half a second was tried and dropped the same day: it looked laggy.

| Setting | Default | What it does |
|---|---|---|
| `color` | white | `white` or `red` |
| `noise` | off | `on` = TV noise inside the person |
| `noise_level` | 50 | % of the shape that is noise |
| `blur` | 10 | Softness in pixels |
| `pixels` | 26 | Size of the coarse pixels around the face, which fade into the rest; 0 = none |
| `pixel_strength` | 100 | How clearly the face pixels show, %; lower = more see-through |
| `detail` | 110 | How strong the light and dark inside are, %; 0 = flat |
| `brightness` | 70 | How light the whole shape and its glow are, % |
| `edge` | 2 | Softness of the edge in pixels; 0 = sharp, with a thin dark rim if `glow` is 0 |
| `glow` | 100 | How much the edge shines, %; not onto recognised held things; 0 = off |
| `grid` | 50 | Fine grid on the picture behind the person, towards the sides, %; 0 = off |
| `confidence` | 3 | How sure the model must be of a held thing, %; lower = more stays visible, also by mistake |

The light flickers by itself, at random: quick glitches up to 130%, sometimes none for a long while, and less often a drop to
40% for 1 to 4 seconds (about four a minute, with no rhythm). Never more than three flashes a second, as faster strobing can be dangerous for people with epilepsy.
`FLICKER = False` in `blocked.py` turns it off. `brightness` sets the level it flickers around.

## Mosh settings

`mosh-person` (`ntsc_mosh_seg.py`) moshes one of three areas, and `area` can change while it runs without a break in the
mosh (until 2026-12-10 `mosh-background` was an effect of its own; that name still works):

| `area=` | What is moshed |
|---|---|
| `person` (default) | The person, and a trail where they have just been |
| `inside` | Only what is inside the person's outline. Nothing outside it changes; no trail, and `grow` isn't used |
| `background` | Where the person has been; the person stays clear |

The datamosh effects have these settings. `mosh-person` takes them at the end of `vis`, as `name=value`, for one run only:

```bash
vis start mosh-person quality=12 repeat=6           # chunky and stretched
vis start mosh-background bg_trail=5 corrupt=4000   # shorter trail, blocks break off
vis start mosh-person quality=12 ntsc               # settings and the VHS look together
```

Change settings while the effect runs, without a restart (`mosh-person` and `video-trail`):

```
vis set area=inside                # another area
vis set quality=12 repeat=6        # on the projector at once
vis preview quality=12             # only in a preview stream, /aw-preview (see "Preview" above)
vis preview off
```

Settings that are not named keep the value they have now. `block` starts the mosh over.

Without `vis`: `~/vision/.venv/bin/python ntsc_mosh_seg.py person quality=12 repeat=6`. A wrong name stops the
script with the list of valid ones; the log (`vis log mosh-person`) starts with `Settings: ...` showing what was
changed. To change a default for good, edit it at the top of the script. `mosh` (`ntsc_mosh.sh`) has the same kind of
settings, but only at the top of its file.

| Setting | Default | What it does | Try |
|---|---|---|---|
| `quality` | 3 | How blocky: 2 = clean .. 31 = very blocky. Makes blocks rougher, not bigger (always 16×16 px) | 10–20 = clear blocks and colour patches |
| `block` | 1 | Block size: the mosh runs on a picture this many times smaller, enlarged with hard edges. 1 = 16 px, 2 = 32 px, 3 = 48 px, 4 = 64 px. Saves CPU (block=2: ~24 instead of ~20 fps) | 2–4 = big chunky blocks |
| `keyint` | 5 | Frames between the full pictures that get thrown away | 2–3 = stronger smearing |
| `repeat` | 3 | Times each movement is applied (not in `mosh`) | 5–8 = long stretched smears |
| `cycle` | 20 | Seconds until the picture snaps back to clean | 40–60 = builds up longer, wilder |
| `reset_fade` | 2.0 | Seconds the reset dissolves into the clean picture (not in `mosh`, which has `CLEAN`) | 0 = hard cut |
| `corrupt` | 0 | Scrambles about 1 in this many bytes; 0 = off | 4000 = blocks break off, 1000 = melted patchwork |
| `fade`, `bg_fade` | codec, smooth | How the trail disappears: `fade` for area person, `bg_fade` for area background (there `fade` means `bg_fade` too). `codec` = older trail parts switch (block by block) to a second decoder that gets the same movement data plus the thrown-away keyframes in damaged form (cut off at `HEAL_CUT` 30–90 %, bytes scrambled), so real codec blocks glitch back to clean, with wrong colours and shifted blocks; costs ~1 fps. `glitch` = random blocks of the mosh drop out (a mask, no codec data). `smooth` = even fade | `fade=glitch`, `fade=smooth` |
| `heal_scramble` | 300 | `codec` fade: about 1 in this many bytes of a damaged keyframe is scrambled; 0 = only cut off | 100 = more wrong colours, 1000 = cleaner |
| `glitch` | 0.3 | Share of blocks that re-decide each frame; higher = more nervous flicker | 0.1 calm, 0.6 frantic |
| `bg_trail` | 10 | Area background: seconds the moshed area stays where the person has been; 0 = whole background | 3–20 |
| `trail` | 1.5 | Area person: seconds the mosh lingers where the person has been; 0 = body only | 3–5 |
| `grow` | 0 | Pixels the person outline is grown outwards; 0 = exactly the outline the Hailo finds | 3–6 = covers bits the model misses |
| `feather` | 1 | Softness of the cut-out edge in pixels (odd number); 1 = hard edge | 9 = soft |

**Reverting the healing decoder (`fade=codec`, added 2026-12-08, kept on trial):**

- *Switch it off without editing:* `vis start mosh-background fade=smooth` (or `fade=glitch`). The second decoder is
  then not even created, so it costs nothing.
- *Make that the default:* set `FADE = "smooth"` (area background has its own, `BG_FADE`) at the top of `ntsc_mosh_seg.py`.
- *Remove it completely* from `ntsc_mosh_seg.py`: the settings `HEAL_CUT` and `HEAL_SCRAMBLE` (and `HEAL_SCRAMBLE` in
  `TUNABLE`); in `Mosher` the `self.heal` / `self.heal_last` / `self.healed` lines in `__init__`, the `_damage` method,
  the `if self.heal:` lines in `__call__` (one where keyframes are thrown away, one after the normal decode) and the
  `healed = ...` lines before `return out`; in `make_effect` the `heal_mix` function and the two `if FADE == "codec":`
  blocks. Then set `FADE` back to `"smooth"` and drop `"codec"` from its comment. Every piece is marked with "heal" or
  "codec", so `grep -n "heal\|codec" ntsc_mosh_seg.py` finds them all. Also drop `heal_scramble` from `vis list` and
  the two table rows above.
- History: the trail first faded smoothly, then broke up with a random block mask (`fade=glitch`, still there), which
  left a checkered pattern; the user wanted real codec data glitching back, hence this decoder. The mosh-to-heal
  handover is a smooth blend by age (a block mask there gave the checkered pattern again).

Ideas not built yet (2026-12-08): **bigger blocks for `mosh`** (`block` is only in `ntsc_mosh_seg.py`), **bloom** (keep replaying the last movement so the picture keeps flowing), **motion onto
another picture** (the singer's movement pushes a still image, logo or lyrics), **another codec** (H.264 smoother,
MPEG-2 rougher), **freeze until movement**. Swirling or reversing the movement itself (ffglitch) only works on
recordings, not live.

## Echo trail (ffmpeg tmix)

```bash
~/vision/fx/ntsc_echo.sh                     # → http://192.168.1.18:8889/aw-echo
```

Blends the last `FRAMES` frames (15 = half a second; `CURVE` makes the newest count most), so movement leaves a soft
echo. tmix's weights run from the oldest frame to the newest (checked).

## Temperatures

```bash
python3 ~/vision/watch_temperature.py
```

Prints the Hailo and CM5 temperatures and the fan speed every 2 seconds, with `HAILO HOT` from 85 °C and `CM5 HOT`
from 80 °C. Uses the system Python (it has the Hailo library). It can run next to an effect in a second terminal
(tested: the effect keeps its frame rate). Measured 2026-12-06 in the living room: idle Hailo 48.5 °C / CM5 41.5 °C /
fan off; with the snapshot trail Hailo 54 °C / CM5 43–47 °C / fan ~3200 rpm. Expect more in a warm club.

## Files

| Path | What it is |
|---|---|
| `vhs.py` | The VHS look: any stream → `ntsc-live` → stream /aw-vhs |
| `ntsc_mosh.sh` | Feed → datamoshing (MPEG-4 with keyframes dropped) → /aw-mosh |
| `ntsc-live/` | Small Rust wrapper around the ntsc-rs library: raw RGB frames in on stdin, the same frames with the effect out on stdout |
| `presets/` | Looks as ntsc-rs preset files (`.json`). `default.json` is ntsc-rs's default VHS look; `heavy.json` is exaggerated (more tracking noise, head switching, colour noise, edge wave, EP tape speed). |

## Presets (changing the look)

1. On your PC, install ntsc-rs from <https://github.com/ntsc-rs/ntsc-rs/releases> (Windows, or Linux x86-64), or use
   <https://web.ntsc.rs>. Ubuntu and Mint first need the GStreamer packages listed at
   <https://ntsc.rs/docs/standalone-installation/>.
2. Load a short clip from the camera and adjust the sliders.
3. Click **Save to…** and copy the `.json` file into `~/vision/fx/presets/`.

You can also edit a preset by hand: the setting names are readable, e.g. `tracking_noise_height`, `head_switching`,
`vhs_tape_speed`. To get a fresh copy of the defaults:
`ntsc-live/target/release/ntsc-live --print-default-preset > presets/new.json`

## Building ntsc-live

The ntsc-rs releases have no ARM build, so the wrapper is compiled on the CM5. Rust is installed in `~/.cargo` and
isn't on the PATH, so call it by its full path:

```bash
cd ~/vision/fx/ntsc-live && ~/.cargo/bin/cargo build --release
```

ntsc-rs is pinned to commit `8cfc510` in `Cargo.toml`. To update it, change `rev` there and rebuild.

## Performance (2026-12-06)

On the live camera, ntsc-live takes about 10 ms per frame at 704×474 with the default preset, so it "could do" about
100 fps while the stream runs at the camera's 30, using about 1 CPU core. Every 5 seconds it prints e.g.
`ntsc-live: 30.0 fps (could do 100 fps)`.

## Delay and CPU budget (open concern, 2026-12-06)

**The delay is already a concern** (the user's words), and the CPU will be needed later for lyrics and other layers.
What is known:

- **Delay inside the Hailo person scripts (estimated, not measured):** about 4 frames ≈ **190 ms**. Each frame passes
  through the detector thread → a handover queue → the effect → ntsc-rs, each taking about one frame's time. The
  detector thread (added for speed: trail 19 → 21 fps, mosh 17.5 → 20 fps) costs about **one extra frame (~30–40 ms)**.
  It is kept for now.
- **Delay outside the scripts, probably at least as large:** the camera feed is encoded (H.264) → MediaMTX → decoded
  by the script → encoded again → MediaMTX → WebRTC → browser.
- **CPU:** ~89% busy while a Hailo person effect runs. There is little room for lyrics etc. on top.

**Options when it matters** (largest gain first):

1. Show the output directly on the Pi's HDMI port to the projector instead of streaming to a browser: removes an
   encode/decode step and the network.
2. A smaller person model (`yolov8s_seg` / `yolov8n_seg` instead of `yolov8m_seg`): less work per frame, frees CPU and
   shortens each stage, with slightly rougher outlines.
3. Undo the detector thread in `fxlib.run_person_effect`: about one frame less delay, about 2 fps less.
4. Skip the feed's encode → decode round trip by reading the capture device directly in the effect program
   (only one program can open it then).

**To measure the real total delay:** film a phone showing a running stopwatch (milliseconds) next to the projected
image of that same phone; the difference between the two clocks in one photo is the delay.

## Ideas for later

- **Weird Pixelator** (<https://github.com/naked-on-the-bus/Weird-Pixelator>): to look into. Check what it does and
  whether it runs on ARM64 (the CM5) before using it.
- **Trails:** the user liked ffmpeg's `lagfun=decay=0.95` (bright things leave trails) in an earlier test. It could
  go in front of ntsc-live: a filter on the frame in `vhs.py`, before `ntsc(frame)`.
- Time effects (stutter loop, slit-scan, delayed copy), Hailo layers (personface labels, seg8 body mask, pose),
  lyrics overlay, switching looks from the PC.
