#!/usr/bin/env python3
"""
Panasonic AW-E600 -> Hailo-8 ResNet-50 image classification -> RTSP stream.

Names what's in the middle of the picture, choosing from 1000 ImageNet
categories ("studio couch", "laptop", "espresso", "tabby cat", ...), and shows
the top 5 guesses. No boxes: it judges the whole centre square at once, so it
works best when one thing fills it. Use the lens zoom ring to frame an object.

Needs aw_e600_feed.sh running for video. View on your PC at:
  http://192.168.1.18:8889/aw-classify    (browser, lowest latency)
"""

import os
import subprocess

# Read the camera's RTSP feed over TCP; must be set before OpenCV opens it.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

import cv2
import numpy as np
from picamera2.devices import Hailo

from aw_personface_stream import LatestFrame

# ---- Settings ---------------------------------------------------------------
MODEL = "/home/norb0rg/vision/models/resnet_v1_50_h8.hef"
LABELS = "/home/norb0rg/vision/imagenet.txt"                    # 1000 category names, one per line (the Pi keeps this file; it is not in the PC clone)
SOURCE = "rtsp://127.0.0.1:8554/aw-e600"    # deinterlaced feed from aw_e600_feed.sh
TOP = 5                    # how many guesses to show
SMOOTHING = 0.3            # weight of each new frame (0..1; lower = steadier, slower)
RTSP_URL = "rtsp://127.0.0.1:8554/aw-classify"
VIEW_URL = "http://192.168.1.18:8889/aw-classify"   # open this in a browser on your PC


def centre_square(frame):
    """The largest centred square of the frame, and its position."""
    h, w = frame.shape[:2]
    s = min(h, w)
    x, y = (w - s) // 2, (h - s) // 2
    return frame[y:y + s, x:x + s], (x, y, s)


def label(img, text, org, scale=0.55, color=(255, 255, 255)):
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)


def start_ffmpeg(width, height):
    """ffmpeg reads raw BGR frames on stdin, encodes H.264, publishes RTSP.
    Frames are timestamped as they arrive, since the camera's rate varies."""
    cmd = [
        "ffmpeg", "-loglevel", "error",
        "-use_wallclock_as_timestamps", "1",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",      # 4:2:0, the only kind browsers play
        "-preset", "ultrafast", "-tune", "zerolatency",
        "-b:v", "2M", "-g", "24", "-fps_mode", "passthrough",
        "-f", "rtsp", "-rtsp_transport", "tcp", RTSP_URL,
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def main():
    with open(LABELS, encoding="utf-8") as f:
        class_names = f.read().splitlines()

    camera = LatestFrame(SOURCE)
    frame = camera.get()
    height, width = frame.shape[:2]
    ffmpeg = start_ffmpeg(width, height)
    scores = None

    with Hailo(MODEL) as hailo:
        size = hailo.get_input_shape()[0]           # 224
        print(f"Streaming classification, watch at {VIEW_URL}  (Ctrl+C to stop)")

        try:
            while True:
                square, (sx, sy, s) = centre_square(frame)
                image = cv2.cvtColor(cv2.resize(square, (size, size)), cv2.COLOR_BGR2RGB)
                probs = np.array(hailo.run(image), dtype=np.float32).reshape(-1)

                # Average over a few frames so the list doesn't jump around.
                scores = probs if scores is None else scores + SMOOTHING * (probs - scores)
                top = scores.argsort()[::-1][:TOP]

                cv2.rectangle(frame, (sx, sy), (sx + s - 1, sy + s - 1), (255, 255, 255), 1)
                for i, class_id in enumerate(top):
                    p = float(scores[class_id])
                    y = 28 + i * 26
                    cv2.rectangle(frame, (10, y - 14), (10 + int(p * 160), y + 4), (0, 200, 255), -1)
                    label(frame, f"{class_names[class_id]}  {int(p * 100)}%", (16, y),
                          0.6 if i == 0 else 0.5)

                    # >>> Your own logic goes here. Useful values:
                    #   class_names[class_id]   the category, e.g. "laptop"
                    #   p                       how sure (0..1), averaged over recent frames

                ffmpeg.stdin.write(frame.tobytes())
                frame = camera.get()
        except (KeyboardInterrupt, BrokenPipeError):
            pass
        finally:
            camera.stop()
            if ffmpeg.stdin:
                ffmpeg.stdin.close()
            ffmpeg.wait()


if __name__ == "__main__":
    main()
