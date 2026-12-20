# Session 2026-12-20: Live option in the Chimera box

## What was done
The Chimera box on the Visuals page got a **Mode** setting: **Song** (as before: Chimera sings the prepared song by itself) or
**Live** (`vis singer mode=live`): you sing the song on the APC Key 25, exactly as in the Voice lab's play-along.

- **Who makes the voice:** the Visuals page on the PC (the same code as the Voice lab, bundled into `chimera/web/lab-layer/`).
  First it was made on the Pi, but the Pi could not keep up (Chimera's engine measured about 1.2x real time on one core,
  and with Trail, the YouTube source and the 3D head it reported "The Pi can't keep up"). So the user chose the PC.
- **APC:** plugged into the Pi or into the PC.
- **Play / Pause / Restart** in the box move the backing track on the PC. Switching Song <-> Live leaves the song ready at the start.
- **Projector (Singer page on the Pi):** only draws. The scrolling lyrics and the head stay; added: small keys with the song's notes
  falling onto them, in the bottom-right corner (the user's wish). The lyrics and notes are drawn "Sound delay" ahead, so a note
  lands when you hear that moment; pressed keys light up late by the picture's delay.
- **Head:** follows the PC's voice; the page sends the voice's movements and the sung syllable about 30 times a second to the Pi
  (`/karaoke/api/tele`), shown about 0.15 s later to stay smooth.
- "Sound from" and Ring do nothing in Live. Keep the Visuals page open and click on it once; close the Voice lab tab while playing
  (otherwise both sing).

Also found: lag in Song mode came from the load on the Pi (Trail over one core, the YouTube source, the stage), not from Live.
The YouTube background was missing because the projector window was built while the source stream was briefly gone;
`vis hide` + `vis show` fixed it.

## Files
- New: `chimera/voice-lab/overlay/src/layer/live.ts`, `core.ts`, `chimera/voice-lab/overlay/vite.layer.config.ts`,
  `chimera/web/lab-layer/` (built output).
- Changed: `chimera/voice-lab/build.sh` (third build: web/lab-layer), `chimera/web/singer.html` (Live drawing, keys canvas, tele
  playback), `chimera/stream.py` (MODE setting), `chimera/player.py` (mode resets the turn, "live" report, `/karaoke/api/tele`),
  `dashboard/params.py` (Mode setting, help texts), `dashboard/index.html` (the page that makes the live voice and sends its time,
  keys and movements), `vis` (help text), `chimera/README.md` (section "Live option of the Chimera box").

## How to undo it
All of it is in one Git commit ("Chimera box: Live option ..."). To take it back:

    cd ~/vision
    git log --oneline -5                      # find the commit
    git revert <commit>                       # makes a new commit that undoes it
    systemctl --user restart vis-dashboard
    vis singer off; vis singer on             # the Singer page reloads without Live

`chimera/web/lab-layer/` goes with the revert. If `vis singer` was saved with `mode=live` somewhere (the box's "My default"),
remove that value or `stream.py` will refuse it as an unknown setting.
