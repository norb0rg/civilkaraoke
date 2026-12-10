#!/usr/bin/env python3
"""
Panasonic AW-E600 -> Hailo-8 Zero-DCE low-light enhancement -> RTSP stream.
(Sony camera version: ../sony/sony_lowlight_stream.py)

Brightens a dark picture the way a person would, lifting shadows more than
highlights, instead of a flat brightness boost. Shows the original and the
enhanced picture side by side.

Needs aw_e600_feed.sh running for video. View on your PC at:
  http://192.168.1.18:8889/aw-lowlight    (browser, lowest latency)

The model outputs the enhanced picture itself (0..1 per colour), per Hailo's
model zoo low_light_enhancement post-processing.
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
MODEL = "/home/norb0rg/vision/models/zero_dce_h8.hef"
SOURCE = "rtsp://127.0.0.1:8554/aw-e600"    # deinterlaced feed from aw_e600_feed.sh
STRENGTH = 0.6             # 1 = full Zero-DCE result, 0 = original; in between mixes the two
RTSP_URL = "rtsp://127.0.0.1:8554/aw-lowlight"
VIEW_URL = "http://192.168.1.18:8889/aw-lowlight"   # open this in a browser on your PC


def enhance(hailo, frame, strength=STRENGTH):
    """Camera frame -> enhanced frame at the same size. The model's 3:2 input
    stretches the 4:3 picture slightly; stretching back undoes it."""
    h, w = frame.shape[:2]
    model_h, model_w = hailo.get_input_shape()[:2]   # 400 x 600
    image = cv2.cvtColor(cv2.resize(frame, (model_w, model_h)), cv2.COLOR_BGR2RGB)
    out = np.array(hailo.run(image), dtype=np.float32).squeeze()
    out = (np.clip(out, 0, 1) * 255).astype(np.uint8)
    out = cv2.resize(cv2.cvtColor(out, cv2.COLOR_RGB2BGR), (w, h), interpolation=cv2.INTER_LINEAR)
    if strength >= 1:
        return out
    return cv2.addWeighted(out, strength, frame, 1 - strength, 0)


def label(img, text, org):
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)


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
    ffmpeg = start_ffmpeg(width * 2, height)        # original | enhanced, side by side

    with Hailo(MODEL) as hailo:
        print(f"Streaming low-light enhancement, watch at {VIEW_URL}  (Ctrl+C to stop)")

        try:
            while True:
                enhanced = enhance(hailo, frame)

                # >>> Your own logic goes here. Useful values:
                #   enhanced               the brightened picture (same size as frame)
                #   e.g. feed it to another model instead of the dark original

                label(frame, "original", (10, 24))
                label(enhanced, f"Zero-DCE enhanced ({int(STRENGTH * 100)}%)", (10, 24))
                ffmpeg.stdin.write(np.hstack([frame, enhanced]).tobytes())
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
