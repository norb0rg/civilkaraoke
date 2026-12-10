#!/usr/bin/env python3
"""
Panasonic AW-E600 -> Hailo-8 YOLOv5 person + face detection -> RTSP stream.
(Sony camera version: ../sony/sony_personface_stream.py)

Reads the camera from the MediaMTX path /aw-e600, so aw_e600_feed.sh must be
running; the plain feed stays watchable for focus/zoom while this runs.

Requires MediaMTX running on the Pi, then view on your PC at:
  http://192.168.1.18:8889/aw-personface    (browser, lowest latency)
  rtsp://192.168.1.18:8554/aw-personface    (VLC / mpv / ffplay)

The model includes Hailo's own decoding (NMS on the Hailo), so it hands back
finished boxes per class: [people, faces], each [y0, x0, y1, x1, score] as 0..1
of the model input.
"""

import os
import subprocess
import threading

# Read the camera's RTSP feed over TCP; must be set before OpenCV opens it.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

import cv2
import numpy as np
from picamera2.devices import Hailo

# ---- Settings ---------------------------------------------------------------
# Hailo-8 build (~380 fps on the Hailo). The installed Hailo-8L build works too
# but is ~6x slower: /usr/share/hailo-models/yolov5s_personface_h8l.hef
MODEL = "/home/norb0rg/vision/models/yolov5s_personface_h8.hef"
SOURCE = "rtsp://127.0.0.1:8554/aw-e600"    # deinterlaced feed from aw_e600_feed.sh
SCORE_THRESHOLD = 0.5      # lower = more people/faces found, more false positives
CLASSES = [                # (name, BGR colour) in the model's class order
    ("person", (0, 255, 0)),
    ("face", (0, 165, 255)),
]
RTSP_URL = "rtsp://127.0.0.1:8554/aw-personface"
VIEW_URL = "http://192.168.1.18:8889/aw-personface"   # open this in a browser on your PC


class LatestFrame:
    """Reads the camera stream in a thread and keeps only the newest frame,
    so slow inference never builds up delay. Reconnects if the stream drops."""

    def __init__(self, url):
        self.url = url
        self.frame = None
        self.cond = threading.Condition()
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while not self.stopping.is_set():
            cap = cv2.VideoCapture(self.url)
            while cap.isOpened() and not self.stopping.is_set():
                ok, frame = cap.read()
                if not ok:
                    break
                with self.cond:
                    self.frame = frame
                    self.cond.notify_all()
            cap.release()
            if not self.stopping.is_set():
                print("Camera stream lost, reconnecting...", flush=True)
                self.stopping.wait(2)

    def stop(self):
        # Let the thread leave cv2 cleanly; killing it mid-read aborts Python on exit.
        self.stopping.set()
        self.thread.join(timeout=5)

    def get(self):
        """Wait for a frame newer than the last one returned."""
        with self.cond:
            self.cond.wait_for(lambda: self.frame is not None)
            frame, self.frame = self.frame, None
            return frame


def letterbox(frame, size):
    """Fit frame into a size x size black square without squashing it."""
    h, w = frame.shape[:2]
    scale = size / max(w, h)
    nw, nh = int(round(w * scale)), int(round(h * scale))
    pad_x, pad_y = (size - nw) // 2, (size - nh) // 2
    canvas = np.zeros((size, size, 3), dtype=np.uint8)
    canvas[pad_y:pad_y + nh, pad_x:pad_x + nw] = cv2.resize(frame, (nw, nh))
    return cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB), scale, pad_x, pad_y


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
    camera = LatestFrame(SOURCE)
    frame = camera.get()
    height, width = frame.shape[:2]
    ffmpeg = start_ffmpeg(width, height)

    with Hailo(MODEL) as hailo:
        model_size = hailo.get_input_shape()[0]          # 640
        print(f"Streaming people + faces, watch at {VIEW_URL}  (Ctrl+C to stop)")

        try:
            while True:
                image, scale, pad_x, pad_y = letterbox(frame, model_size)
                detections = extract_detections(hailo.run(image), model_size,
                                                scale, pad_x, pad_y)

                counts = [0] * len(CLASSES)
                for class_id, (x0, y0, x1, y1), score in detections:
                    name, color = CLASSES[class_id]
                    counts[class_id] += 1
                    cv2.rectangle(frame, (x0, y0), (x1, y1), color, 2)
                    cv2.putText(frame, f"{name} {int(score * 100)}%", (x0 + 4, max(y0 - 6, 12)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)

                    # >>> Your own logic goes here. Useful values:
                    #   name                   "person" or "face"
                    #   (x0, y0, x1, y1)       box in video pixels
                    #   score                  how sure (0..1)

                people, faces = counts
                summary = f"{people} {'person' if people == 1 else 'people'}, {faces} face{'' if faces == 1 else 's'}"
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
