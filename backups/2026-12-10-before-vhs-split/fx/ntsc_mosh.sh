#!/bin/bash
# ntsc-rs VHS look + live datamoshing: Panasonic feed (/aw-e600) -> ntsc-rs -> datamosh -> MediaMTX /aw-mosh
# Needs aw_e600_feed.sh running. View on your PC at:
#   http://192.168.1.18:8889/aw-mosh
# Stop with Ctrl+C ("Broken pipe" lines when stopping are normal).
#
# Usage:
#   ./ntsc_mosh.sh                         no VHS look (default)
#   ./ntsc_mosh.sh presets/default.json   ntsc-rs default VHS look
#   ./ntsc_mosh.sh presets/heavy.json      exaggerated VHS
#   ./ntsc_mosh.sh presets/my.json         your own ntsc-rs preset
#
# How datamoshing works here: the picture is encoded with the old MPEG-4 codec (the classic
# one for moshing), and the keyframes (full pictures) are thrown away. The frames in between
# only describe movement, so new movement gets painted onto old pixels and smears.
# Every CYCLE seconds one keyframe is let through, the picture snaps back to clean, and the mosh
# builds up again. It needs movement: a still scene barely moshes.
# CORRUPT additionally scrambles a few random bytes in the movement frames, so blocks of the
# picture break off and get dragged along (errors build up until the next reset).
cd "$(dirname "$0")"

# ntsc-rs preset: argument, else $NTSC (set by "vis ... ntsc" / "vis ... heavy"), else off.
# "off" (the default) = no VHS look, only the effect itself.
PRESET="${1:-${NTSC:-off}}"
case "$PRESET" in off|*/*) ;; *) PRESET="presets/$PRESET" ;; esac
ntsc() { if [ "$PRESET" = off ]; then cat; else ntsc-live/target/release/ntsc-live $W $H "$PRESET"; fi; }
W=704; H=474          # size of the Panasonic feed (after aw_e600_feed.sh's crop)
FPS=30

# ---- Mosh settings ----
CYCLE=20              # seconds between clean resets; longer = the mosh grows wilder
CLEAN=0.5             # seconds at the start of each cycle where keyframes are kept (the reset)
KEYINT=5              # frames between keyframes (all dropped outside CLEAN); lower = stronger mosh
QUALITY=3             # MPEG-4 quality 2 (clean) .. 31 (very blocky); higher = chunkier, more broken mosh
CORRUPT=0             # 0 = off; about 1 in this many bytes scrambled. 4000 = blocks break off, 1000 = melted patchwork

# Drop a packet if it is a keyframe (key), not the very first one (n>0),
# and we are outside the clean part of the cycle.
DROP="key*gt(n\,0)*gte(mod(pts*tb\,$CYCLE)\,$CLEAN)"
# Never scramble keyframes, so the reset is always clean.
AMOUNT="if(key\,0\,$CORRUPT)"

echo "Datamosh ($PRESET), watch at http://192.168.1.18:8889/aw-mosh  (Ctrl+C to stop)"

ffmpeg -nostdin -hide_banner -loglevel error -rtsp_transport tcp -i rtsp://127.0.0.1:8554/aw-e600 \
    -vf "fps=$FPS,scale=$W:$H" -f rawvideo -pix_fmt rgb24 - \
| ntsc \
| ffmpeg -nostdin -hide_banner -loglevel error \
    -f rawvideo -pix_fmt rgb24 -s ${W}x$H -r $FPS -i - \
    -c:v mpeg4 -q:v $QUALITY -g $KEYINT -bf 0 -sc_threshold 1000000000 \
    -bsf:v "noise=drop=$DROP:amount=$AMOUNT" -f m4v - \
| ffmpeg -nostdin -hide_banner -loglevel fatal -f m4v -r $FPS -i - \
    -vf format=yuv420p -c:v libx264 -preset ultrafast -tune zerolatency -g $FPS -b:v 4M \
    -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/aw-mosh
