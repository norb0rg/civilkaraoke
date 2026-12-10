#!/bin/bash
# ntsc-rs VHS/NTSC look: Panasonic feed (/aw-e600) -> ntsc-rs -> MediaMTX /aw-ntsc
# Needs aw_e600_feed.sh running. View on your PC at:
#   http://192.168.1.18:8889/aw-ntsc
# Stop with Ctrl+C.
#
# Usage:
#   ./ntsc_look.sh                      uses presets/default.json
#   ./ntsc_look.sh presets/my.json      uses your own preset
#
# Make presets in the ntsc-rs app on your PC (https://ntsc.rs, or web.ntsc.rs): load a clip,
# move the sliders, then "Save to..." and copy the .json file into ~/vision/fx/presets/.
# How it works: ffmpeg decodes the feed to raw frames -> ntsc-live (our wrapper around the
# ntsc-rs library, source in ntsc-live/) applies the effect -> ffmpeg encodes to the stream.
# Every 5 s ntsc-live prints e.g. "30.0 fps (could do 100 fps)": the rate it delivers, and what it could
# manage on its own. If "could do" drops near the first number, ntsc-rs has become the bottleneck.
cd "$(dirname "$0")"

# Preset: argument, else $NTSC (set by "vis start ntsc heavy"), else the default look.
PRESET="${1:-${NTSC:-default.json}}"
case "$PRESET" in */*) ;; *) PRESET="presets/$PRESET" ;; esac
W=704; H=474          # size of the Panasonic feed (after aw_e600_feed.sh's crop)
FPS=30                # same as the camera feed (aw_e600_feed.sh)

echo "ntsc-rs look ($PRESET), watch at http://192.168.1.18:8889/aw-ntsc  (Ctrl+C to stop)"

ffmpeg -nostdin -hide_banner -loglevel error -rtsp_transport tcp -i rtsp://127.0.0.1:8554/aw-e600 \
    -vf "fps=$FPS,scale=$W:$H" -f rawvideo -pix_fmt rgb24 - \
| ntsc-live/target/release/ntsc-live $W $H "$PRESET" \
| ffmpeg -nostdin -hide_banner -loglevel error \
    -f rawvideo -pix_fmt rgb24 -s ${W}x$H -r $FPS -i - \
    -vf format=yuv420p -c:v libx264 -preset ultrafast -tune zerolatency -g $FPS -b:v 4M \
    -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/aw-ntsc
