#!/usr/bin/env python3
"""
Panasonic AW-E600 -> Hailo-8 YOLOv8 object detection (80 COCO types) -> RTSP stream.
(the Pi Camera Module 3 version was dropped on 2026-12-29; in this repo's history)

Draws a labelled box around every person, chair, cup, laptop, dog, car, ... it
finds, with one colour per object type, and a count of what's in view.

Needs aw_e600_feed.sh running for video. View on your PC at:
  http://192.168.1.18:8889/aw-detect    (browser, lowest latency)
  rtsp://192.168.1.18:8554/aw-detect    (VLC / mpv / ffplay)

The model includes Hailo's own decoding (NMS on the Hailo), so it hands back
finished boxes per class, each [y0, x0, y1, x1, score] as 0..1 of the model input.
"""

import collections
import os
import subprocess

# Read the camera's RTSP feed over TCP; must be set before OpenCV opens it.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

import cv2
import numpy as np
from picamera2.devices import Hailo

from aw_personface_stream import LatestFrame, letterbox

# ---- Settings ---------------------------------------------------------------
MODEL = "/usr/share/hailo-models/yolov8s_h8.hef"  # see: ls /usr/share/hailo-models
LABELS = "/home/norb0rg/vision/coco.txt"          # one class name per line (the Pi keeps this file; not in the PC clone)
SOURCE = "rtsp://127.0.0.1:8554/aw-e600"    # deinterlaced feed from aw_e600_feed.sh
SCORE_THRESHOLD = 0.5      # lower = more objects found, more false positives
RTSP_URL = "rtsp://127.0.0.1:8554/aw-detect"
VIEW_URL = "http://192.168.1.18:8889/aw-detect"   # open this in a browser on your PC


def class_color(class_id):
    """A fixed, bright BGR colour per object type."""
    hue = (class_id * 47) % 180
    hsv = [[[hue, 220, 255]]]
    return tuple(int(c) for c in cv2.cvtColor(np.uint8(hsv), cv2.COLOR_HSV2BGR)[0, 0])


def extract_detections(hailo_output, size, scale, pad_x, pad_y):
    """Hailo NMS output -> [(class_id, (x0, y0, x1, y1) in video pixels, score), ...]."""
    results = []
    for class_id, detections in enumerate(hailo_output):
        for det in detections:
            score = float(det[4])
            if score >= SCORE_THRESHOLD:
                # 0..1 of the model input -> model pixels -> remove letterbox -> video pixels
                y0, x0, y1, x1 = (float(v) * size for v in det[:4])
                bbox = (int((x0 - pad_x) / scale), int((y0 - pad_y) / scale),
                        int((x1 - pad_x) / scale), int((y1 - pad_y) / scale))
                results.append((class_id, bbox, score))
    return results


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

    with Hailo(MODEL) as hailo:
        model_size = hailo.get_input_shape()[0]          # 640
        print(f"Streaming object detection, watch at {VIEW_URL}  (Ctrl+C to stop)")

        try:
            while True:
                image, scale, pad_x, pad_y = letterbox(frame, model_size)
                detections = extract_detections(hailo.run(image), model_size,
                                                scale, pad_x, pad_y)

                counts = collections.Counter()
                for class_id, (x0, y0, x1, y1), score in detections:
                    name, color = class_names[class_id], class_color(class_id)
                    counts[name] += 1
                    cv2.rectangle(frame, (x0, y0), (x1, y1), color, 2)
                    cv2.putText(frame, f"{name} {int(score * 100)}%", (x0 + 4, max(y0 - 6, 12)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)

                    # >>> Your own logic goes here. Useful values:
                    #   name                   "person", "cup", "laptop", ... (see coco.txt)
                    #   (x0, y0, x1, y1)       box in video pixels
                    #   score                  how sure (0..1)

                summary = ", ".join(f"{n} {name}" for name, n in counts.most_common()) or "nothing found"
                cv2.putText(frame, summary, (10, height - 12), cv2.FONT_HERSHEY_SIMPLEX,
                            0.6, (0, 0, 0), 3, cv2.LINE_AA)
                cv2.putText(frame, summary, (10, height - 12), cv2.FONT_HERSHEY_SIMPLEX,
                            0.6, (255, 255, 255), 1, cv2.LINE_AA)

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
