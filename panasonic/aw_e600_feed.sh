#!/bin/bash
# Panasonic AW-E600 (composite) -> Hauppauge USB-Live2 E1 -> H.264 -> MediaMTX /aw-e600
#
# Watch (e.g. while setting focus/zoom), or feed the Hailo scripts in this folder:
#   http://192.168.1.18:8889/aw-e600    (browser, lowest latency)
#   rtsp://192.168.1.18:8554/aw-e600    (VLC / mpv / ffplay)
#
# Needs the em28xx-dkms driver for the USB-Live2 E1 (2040:c220) and MediaMTX running.

DEVICE=/dev/video0      # the USB-Live2; check with: v4l2-ctl --list-devices
RTSP_URL=rtsp://127.0.0.1:8554/aw-e600

# The camera is NTSC, but the driver starts in PAL on every plug-in/boot.
v4l2-ctl -d "$DEVICE" --set-standard=ntsc-m >/dev/null || exit 1

# bwdif:  deinterlace; mode=send_frame gives 30 fps (one frame per interlaced frame).
#         The default (send_field) gives 60 fps, but every script that reads this feed then
#         has to decode twice the frames; the effects never use more than 30.
# crop:   remove the driver's black strip on the left and green line at the bottom
echo "Camera feed (30 fps), watch at http://192.168.1.18:8889/aw-e600"

# -nostdin: don't read the keyboard, otherwise running this with & pauses it
exec ffmpeg -nostdin -hide_banner -loglevel warning \
    -f v4l2 -standard NTSC -video_size 720x480 -i "$DEVICE" \
    -vf "bwdif=mode=send_frame,crop=704:474:10:0,format=yuv420p" \
    -c:v libx264 -preset ultrafast -tune zerolatency -g 30 -b:v 3M \
    -f rtsp -rtsp_transport tcp "$RTSP_URL"
