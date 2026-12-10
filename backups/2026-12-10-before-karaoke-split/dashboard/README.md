# vis dashboard

A web page for switching the camera effects from a PC or phone, while the video streams from the Pi.

**Open:** http://minima-cm5.local:8080. The name works on whatever network the Pi is on. If a PC can't find
the name, use the Pi's address instead: `hostname -I` on the Pi.

**What it does:**

- Pick an effect, set its options (video, magenta, karaoke, mosh settings), then press Start.
- An empty field means the default, shown faded in the field. The recommended range is to the right, and the (i)
  explains the setting on hover. Options are remembered per effect in the browser; "Reset to defaults" clears them.
- The settings, their ranges and (i) texts are in `params.py`. The defaults are read from the effect scripts.
- "VHS look" under Output is one setting for everything. Changed while something runs, it applies at once.
- Start stops the running effect first, so a restart picks up new options.
- "Projector" ticked = also shown full screen on the Pi.
- "Stop effect" keeps the camera feed running; "Stop all" stops the feed too.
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
