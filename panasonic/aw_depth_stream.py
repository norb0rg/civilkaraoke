#!/usr/bin/env python3
"""
Panasonic AW-E600 -> Hailo-8 fast_depth (distance per pixel) -> RTSP stream.
(Sony camera version: ../sony/sony_depth_stream.py)

Shows the camera picture and a colour depth map side by side: near is bright
yellow, far is dark purple. The crosshair reading is the estimated distance
at the centre of the picture.

Needs aw_e600_feed.sh running for video. View on your PC at:
  http://192.168.1.18:8889/aw-depth    (browser, lowest latency)

fast_depth was trained on indoor rooms (NYU Depth v2) and outputs depth in
metres directly (see Hailo's /usr/include/hailo/tappas/depth_estimation/
depth_estimation.cpp). It's a small, fast model: expect a soft, blurry map
and rough distances, not a precise measurement.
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
MODEL = "/home/norb0rg/vision/models/fast_depth_h8.hef"
SOURCE = "rtsp://127.0.0.1:8554/aw-e600"    # deinterlaced feed from aw_e600_feed.sh
RTSP_URL = "rtsp://127.0.0.1:8554/aw-depth"
VIEW_URL = "http://192.168.1.18:8889/aw-depth"    # open this in a browser on your PC
COLORMAP = cv2.COLORMAP_INFERNO
RANGE_SMOOTHING = 0.05     # how fast the colour range follows the scene (0..1; lower = steadier)


def depth_map(hailo, frame, size):
    """Camera frame -> depth in metres at the model's resolution (size x size)."""
    image = cv2.cvtColor(cv2.resize(frame, (size, size)), cv2.COLOR_BGR2RGB)
    return np.array(hailo.run(image), dtype=np.float32, copy=True).squeeze()


def colorize(depth, near, far, width, height):
    """Depth in metres -> BGR picture, near bright and far dark."""
    t = 1 - np.clip((depth - near) / max(far - near, 0.1), 0, 1)
    vis = cv2.applyColorMap((t * 255).astype(np.uint8), COLORMAP)
    return cv2.resize(vis, (width, height), interpolation=cv2.INTER_CUBIC)


def draw_scale(panel, near, far):
    """Colour bar with distance labels down the right edge of the depth panel."""
    h, w = panel.shape[:2]
    top, bottom, x0, x1 = 30, h - 50, w - 30, w - 14
    bar = np.linspace(255, 0, bottom - top).astype(np.uint8)[:, None]
    panel[top:bottom, x0:x1] = cv2.applyColorMap(np.repeat(bar, x1 - x0, axis=1), COLORMAP)
    for frac in (0, 0.5, 1):
        y = int(top + frac * (bottom - top - 1))
        label = f"{near + frac * (far - near):.1f} m"
        cv2.putText(panel, label, (x0 - 62, y + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(panel, label, (x0 - 62, y + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)


def label(img, text, org, scale=0.6):
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), 1, cv2.LINE_AA)


def start_ffmpeg(width, height):
    """ffmpeg reads raw BGR frames on stdin, encodes H.264, publishes RTSP.
    Frames are timestamped as they arrive, since the camera's rate varies."""
    cmd = [
        "ffmpeg", "-loglevel", "error",
        "-use_wallclock_as_timestamps", "1",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",      # 4:2:0, the only kind browsers play
        "-preset", "ultrafast", "-tune", "zerolatency",
        "-b:v", "3M", "-g", "24", "-fps_mode", "passthrough",
        "-f", "rtsp", "-rtsp_transport", "tcp", RTSP_URL,
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def main():
    camera = LatestFrame(SOURCE)
    frame = camera.get()
    height, width = frame.shape[:2]
    ffmpeg = start_ffmpeg(width * 2, height)        # camera | depth, side by side
    near = far = None

    with Hailo(MODEL) as hailo:
        size = hailo.get_input_shape()[0]           # 224
        print(f"Streaming depth, watch at {VIEW_URL}  (Ctrl+C to stop)")

        try:
            while True:
                depth = depth_map(hailo, frame, size)

                # Colour range follows the scene slowly, so colours don't flicker.
                lo, hi = np.percentile(depth, [2, 98])
                if near is None:
                    near, far = lo, hi
                near += RANGE_SMOOTHING * (lo - near)
                far += RANGE_SMOOTHING * (hi - far)

                panel = colorize(depth, near, far, width, height)
                draw_scale(panel, near, far)

                # Distance at the centre (median of a small patch, steadier than one pixel).
                c = size // 2
                centre = float(np.median(depth[c - 3:c + 4, c - 3:c + 4]))
                for img in (frame, panel):
                    cv2.drawMarker(img, (width // 2, height // 2), (255, 255, 255), cv2.MARKER_CROSS, 20, 2)
                label(frame, f"centre: {centre:.1f} m", (width // 2 + 14, height // 2 - 10))

                # >>> Your own logic goes here. Useful values:
                #   depth                  metres per pixel, size x size (224 x 224)
                #   centre                 metres at the middle of the picture
                #   e.g. alert when something is closer than 1 m: depth.min() < 1.0

                ffmpeg.stdin.write(np.hstack([frame, panel]).tobytes())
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
