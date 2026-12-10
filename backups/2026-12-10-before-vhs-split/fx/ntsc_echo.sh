#!/bin/bash
# Echo trail: Panasonic feed (/aw-e600) -> ffmpeg tmix (blend the last frames) -> ntsc-rs -> MediaMTX /aw-echo
# Moving things leave a soft, see-through echo behind them; still things stay sharp.
# Needs aw_e600_feed.sh running. View on your PC at:
#   http://192.168.1.18:8889/aw-echo
# Stop with Ctrl+C ("Broken pipe" lines when stopping are normal).
#
# Usage:
#   ./ntsc_echo.sh                      no VHS look (default)
#   ./ntsc_echo.sh presets/default.json uses the ntsc-rs default VHS look
#   ./ntsc_echo.sh presets/my.json      uses your own ntsc-rs preset
cd "$(dirname "$0")"

# ntsc-rs preset: argument, else $NTSC (set by "vis ... ntsc" / "vis ... heavy"), else off.
# "off" (the default) = no VHS look, only the effect itself.
PRESET="${1:-${NTSC:-off}}"
case "$PRESET" in off|*/*) ;; *) PRESET="presets/$PRESET" ;; esac
ntsc() { if [ "$PRESET" = off ]; then cat; else ntsc-live/target/release/ntsc-live $W $H "$PRESET"; fi; }
W=704; H=474          # size of the Panasonic feed (after aw_e600_feed.sh's crop)
FPS=30

# ---- Echo settings ----
FRAMES=15             # how many past frames are blended (15 at 30 fps = half a second of echo)
CURVE=2               # how fast the echo fades: 1 = even, 2 = the newest frames count much more, 0 = all equal

# tmix weights go from the oldest frame to the newest. With CURVE=2 and FRAMES=4 that is "1 4 9 16".
WEIGHTS=$(python3 -c "print(' '.join(str((i + 1) ** $CURVE) for i in range($FRAMES)))")

echo "Echo trail ($FRAMES frames, $PRESET), watch at http://192.168.1.18:8889/aw-echo  (Ctrl+C to stop)"

ffmpeg -nostdin -hide_banner -loglevel error -rtsp_transport tcp -i rtsp://127.0.0.1:8554/aw-e600 \
    -vf "fps=$FPS,scale=$W:$H,tmix=frames=$FRAMES:weights='$WEIGHTS'" -f rawvideo -pix_fmt rgb24 - \
| ntsc \
| ffmpeg -nostdin -hide_banner -loglevel error \
    -f rawvideo -pix_fmt rgb24 -s ${W}x$H -r $FPS -i - \
    -vf format=yuv420p -c:v libx264 -preset ultrafast -tune zerolatency -g $FPS -b:v 4M \
    -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/aw-echo
