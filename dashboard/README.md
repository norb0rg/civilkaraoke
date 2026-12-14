# vis dashboard

A web page for switching the camera effects from a PC or phone, while the video streams from the Pi.

**Open:** http://minima-cm5.local:8080. The name works on whatever network the Pi is on. If a PC can't find
the name, use the Pi's address instead: `hostname -I` on the Pi.

**What it does:**

- Pick an effect, set its options, then press Start.
- Settings are sliders. A faded value is the default; the recommended range is to the right. The (i) beside a setting
  explains it on hover, the (i) at Effects and at Hailo explain those in short, and the (i) beside the effect name in Visual settings explains the chosen effect with
  all its settings. Options are remembered per effect in the browser; "Reset to defaults" clears them.
- The settings, their ranges and (i) texts are in `params.py`, and so are extra buttons with a saved set of settings (`SETS`). The defaults are read from the effect scripts.
- "Karaoke" has its own box and works on everything. In Live, "Show lyrics" switches at once. Tempo, intro
  and lead are used when the song starts; "Restart song" starts it again with the new values.
- "VHS look" is one setting for everything. In Live it applies at once.
- The keys Hold, Hold preview and Live decide what happens when something is changed while an effect runs (a slider counts when it is let go):
  - **Hold**: nothing changes until Start is pressed.
  - **Hold preview**: pick another effect, or change options, and see it on the page only; Start puts it on the
    projector. It really runs next to the one on the projector, without lyrics or VHS look, and costs CPU. Two effects
    that need different Hailo models can't run together; the page says so. Details: ../fx/README.md, "Preview".
  - **Live**: changes are applied at once, including changes that were waiting.
- Karaoke and VHS look changes wait for Start in both hold modes.
- Trail, Video trail, Mosh person / background, Body swap and Blocked change into each other without a restart; in Live as soon as
  one is picked, in the hold modes with Start. Other effects always wait for Start.
- The orange line in the Visuals box only shows when Start would restart the picture on the projector.
- Start on the effect that already runs applies the waiting changes without restarting it. This works for Trail, Mosh person /
  background, Body swap, Blocked and Video trail, the effects with settings. Start on another effect switches to it.
- If the effect's files were changed after it started, the page says so and Start restarts it once.
- Mosh person / background has a toggle for what is moshed, at the top of Visual settings: Person, Inside person or Background.
  It follows Hold, Hold preview and Live like the other options and never restarts the effect. The page shows the options
  that do something in the chosen area. Trail length and trail ending are kept separately for Person and Background.
  Trail and Video trail work the same way with their Style: Copies, Lines, Liquid or Echo.
- Video trail is Trail over a video from ~/Videos, with the same settings and the video's sound. "Sound from: This computer" lets the dashboard page itself play it,
  in step with the projector (the effect writes `run/video.sound`, the page follows it). "Play from the start" is under its settings while it runs.
- "Projector feed" is a switch: on = also shown full screen on the Pi. It acts at once.
  When something is switched, the projector keeps the last picture until the new one is there (`project` in `vis`: the
  old player window is closed 10 s after the new one opens on top of it).
- "Camera feed" is a switch. Every effect needs the camera, so switching it off stops everything (it asks first when an
  effect is running). Switching it on shows the camera, with the karaoke and VHS look that are set.
- Start and Stop in the Visuals box are for the effect. After Stop the projector goes back to the camera.
  Stop all also takes the karaoke and the VHS look off the plain camera, and clears the chosen effect (its settings are kept). Neither stops the camera.
- Source (a foldable group at the top of Visuals, like Effects and Hailo; follows Hold / Live, not previewed): the picture under everything: the camera, a saved video (loops) or a YouTube video or
  live stream, with or without its sound (`vis source`, `~/vision/source/source.py` -> /aw-source). Live plays a change at once, Hold waits for Start.
  Sound from the Pi (through PipeWire; direct ALSA used a 2-sample period and kept a whole core busy) or from this computer (Opus in
  the stream, played by the page over WebRTC, delay = its receive buffer, changeable live). A saved video is sent from its small copy
  (`source/streaming.py` keeps stream-ready versions in ~/Videos/streaming, originals untouched; videos always play from them, sent without decoding or encoding, about 1 % CPU; a new video waits until its version is made). YouTube is re-encoded.
  Chimera and the VHS look lie on it like on the camera. Trail lies over it: the Hailo looks only at the camera, the person and trail go on the video. Other effects use the camera.
- Chimera (the box was called Singer; `~/karaoke/stream.py`) has its own box below Visual settings since 2026-12-14: a layer on whatever runs, also the plain camera
  (`vis singer`). It goes on singing when the effect below changes; it always lies on what plays below it (no background choice of its own since 2026-12-14).
  Like the karaoke box it follows Hold and Live. Stop moves it onto the camera, Stop all switches it off. Sing loads the song and shows its text; Play, Pause and Restart are in its box (also `vis singer play|pause|restart`). "Sound from: This computer" lets the dashboard page itself play the song, in step
  with the projector (`~/karaoke/web/singer-sound.js`). Its settings can change live; another song, voice or ring starts the song over.
- The Effects and Hailo lists have Hide / Show; Effects starts shown, Hailo hidden, and the browser remembers it.
- A green light = running. Segmentation (v8) also lights up when a person effect uses it.
- Clicking the chosen effect again un-chooses it; Start then shows only the camera.
- Above the preview: CPU load with the memory in use, CPU temperature with the fan speed, and Hailo temperature; in the camera box: the frame rates of the camera and of the effect. Every 2 seconds (`monitor.py`). Green =
  fine, yellow = raised, orange = high, red = limiting (the Pi slows down at 80 °C, the Hailo at 104 °C). The limits are
  `LEVELS` in `index.html`. It pauses when no page
  is open.
- Visual settings, Karaoke and VHS look are drop-down boxes; the browser remembers which ones are open.
- The line under the preview's title says whether a change is in use: yellow = being applied, orange = waits for Start,
  green = applied, red = it failed. For options, "Applied" means the effect itself has said so in its log (`Changed:`).
- "Error log" shows the three latest problems: low voltage, the Pi or the Hailo slowing itself down, weak or lost Wi-Fi
  (checked every 5 seconds, also while no page is open; `_run_health` in `monitor.py`), and effects that failed to start.
  Red = wrong now. The list is kept in `run/errors.json`.
- "Terminal" shows errors and exceptions as the scripts printed them, from `~/vision/logs` and the dashboard itself
  (`terminal.py`), newest at the bottom. Messages that belong to a normal stop are left out. It starts empty when the
  dashboard restarts.
- The preview plays the running stream (MediaMTX WebRTC on port 8889).
- Every button runs `~/vision/vis`, so the command line and the page always agree.

**Service:** it runs as the user service `vis-dashboard` and starts at boot.

    systemctl --user status vis-dashboard      # running?
    systemctl --user restart vis-dashboard     # after editing dashboard.py or params.py (index.html needs only a page reload)
    journalctl --user -u vis-dashboard         # its log

Restarting or stopping the service leaves running effects alone (`KillMode=process`).

**Security:** there is no password. Anyone on the same network can open it.

**Another Wi-Fi (venue):** the Pi must know the network first. With the Pi on any network you can reach:

    sudo nmcli dev wifi connect "Venue SSID" password "the password"

The Pi keeps the network and joins it by itself next time. List the known networks with `nmcli connection show`.
Public Wi-Fi often blocks devices from reaching each other; then use the PC's own hotspot, or a cable.
