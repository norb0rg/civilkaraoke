---
name: vis
description: Start, stop, switch or project the Panasonic camera feed, Hailo scripts (personface, pose, detect, seg, seg8, classify, depth, lowlight) and fx effects (mosh, echo, mosh-person (person, inside the person, or background), trail, video-trail, body-swap), and the VHS look on top of any of them, on minima-cm5. Use when the user asks to start/run/stop/switch an effect, camera feed or Hailo script, show something on the projector/HDMI, or asks what is running.
argument-hint: "[task | stop | status | show | hide]"
---

All tasks go through one launcher: `/home/norb0rg/vision/vis`. Run it with Bash; do not start the
underlying scripts by hand.

Map the user's words (or `$ARGUMENTS`) to one command:

| User wants | Command |
|---|---|
| start/run an effect or script, e.g. "pose", "trail" | `~/vision/vis start <task> [ntsc|heavy]` |
| it on the projector / big screen | `~/vision/vis show [task]` (starts it if needed) |
| VHS look on/off on what is running | `~/vision/vis vhs on|heavy|off` (no restart) |
| change a setting on the running effect | `~/vision/vis set quality=12` (no restart; mosh-person, body-swap, video-trail) |
| try an effect or setting without showing it | `~/vision/vis preview [task] [quality=12]`, then `vis start <task> from-preview` to use it or `vis preview off`. Not for two tasks with different Hailo models |
| close the projector window | `~/vision/vis hide` |
| stop the effect | `~/vision/vis stop` (camera feed keeps running) |
| stop everything | `~/vision/vis stop all` |
| what's running | `~/vision/vis status` |
| it doesn't work | `~/vision/vis log <task>` |
| list tasks | `~/vision/vis list` |

Facts:
- trail, video-trail, mosh-person and body-swap change into each other without a restart (`vis start` does it by itself;
  `vis switch <task> [name=value]` also leaves karaoke and the VHS look alone). All four show on /aw-person.
- `body-swap`: the outline shows the wall, the person's past or slices of them, plus boxes. Settings: where=inside|outside
  boxes=4 box_size=30 pace=0.8 normal=25 shift=100 back=3.
- `start` starts the camera feed first if needed and stops any other effect, because only one
  Hailo/effect script should run at a time. If the projector window is open it switches to the new effect.
- The VHS look is off by default and is a separate last step (fx/vhs.py) that works on every task, the feed and Hailo
  scripts included. Turn it on with a word at the END (`vis start trail ntsc`, `vis start mosh heavy`, any preset in
  fx/presets) or on what is running with `vis vhs`. The picture with the look is /aw-vhs. `vis log vhs` = its log.
  `vis start ntsc` still works: the camera feed with the look.
- `mosh-person` moshes `area=person` (default), `area=inside` (only inside the outline) or `area=background`; switch on the
  running effect with `vis set area=inside`. `mosh-background` still works as a name for area=background.
- `mosh-person` takes more settings as name=value at the end, e.g.
  `vis start mosh-person quality=12 repeat=6 block=2` (block = bigger blocks). The list with what each does: ~/vision/fx/README.md, "Mosh settings".
- `video-trail` (fx/video_trail.py): the person + a trail of copies in real colours on top of the newest video in
  ~/Videos (sound plays too); magenta copies: `vis start video-trail magenta`;
  another video: `VIDEO_FILE=/path ~/vision/vis start video-trail`.
- Karaoke (score rows, a big lyric line, click track) is a separate step too (karaoke/karaoke_stream.py -> /aw-karaoke)
  and works on every task: `vis show video-trail karaoke [tempo=150] [intro=37] [lead=0.5]`, or on what is running with
  `vis karaoke on|off [same settings]` (starts the song from the beginning). `vis log karaoke` = its log.
  Order: task -> karaoke -> VHS look. Details: ~/vision/karaoke/README.md.
- Starting a task takes up to ~40 s before its stream is up. Report the view URL the command prints.
- Only the Panasonic camera is used. The Sony camera is retired; the Camera Module 3 (`~/vision/picam`)
  has no task here.
- On failure, show the log lines and stop. Don't edit scripts unless the user asks.

## Dashboard
Web page at http://minima-cm5.local:8080 (user service `vis-dashboard`, ~/vision/dashboard/). It runs vis for every
button: effects with options, projector on/off, stop, live preview. After changing vis tasks or options, also update
TASKS (and PERSON / NO_HAILO, also in vis) in ~/vision/dashboard/dashboard.py (and params.py there for settings, ranges and info texts) and restart it: `systemctl --user restart vis-dashboard`.
