#!/usr/bin/env python3
"""
Panasonic AW-E600 -> Hailo-8 YOLOv8 pose (17-point skeletons) -> RTSP stream.
(Sony camera version: ../sony/sony_pose_stream.py)

Reads the camera from the MediaMTX path /aw-e600, so aw_e600_feed.sh must be
running; the plain feed stays watchable for focus/zoom while this runs.

Requires MediaMTX running on the Pi, then view on your PC at:
  http://192.168.1.18:8889/aw-pose     (browser, lowest latency)
  rtsp://192.168.1.18:8554/aw-pose     (VLC / mpv / ffplay)

Decoding follows the TAPPAS yolov8pose post-processing
(/usr/include/hailo/tappas/pose_estimation/yolov8pose_postprocess.cpp).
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
MODEL = "/usr/share/hailo-models/yolov8s_pose_h8.hef"
SOURCE = "rtsp://127.0.0.1:8554/aw-e600"   # deinterlaced feed from aw_e600_feed.sh
SCORE_THRESHOLD = 0.5      # person confidence; lower = more people, more false positives
IOU_THRESHOLD = 0.7        # overlap threshold for removing duplicate people
JOINT_THRESHOLD = 0.5      # keypoint confidence needed to draw a joint
RTSP_URL = "rtsp://127.0.0.1:8554/aw-pose"
VIEW_URL = "http://192.168.1.18:8889/aw-pose"     # open this in a browser on your PC

STRIDES = (8, 16, 32)
REG_MAX = 16               # DFL bins per box side

KEYPOINT_NAMES = [
    "nose", "eye_left", "eye_right", "ear_left", "ear_right",
    "shoulder_left", "shoulder_right", "elbow_left", "elbow_right",
    "wrist_left", "wrist_right", "hip_left", "hip_right",
    "knee_left", "knee_right", "ankle_left", "ankle_right",
]
SKELETON = [
    (0, 1), (1, 3), (0, 2), (2, 4),                 # face
    (5, 6), (5, 7), (7, 9), (6, 8), (8, 10),        # shoulders, arms
    (5, 11), (6, 12), (11, 12),                     # torso
    (11, 13), (12, 14), (13, 15), (14, 16),         # legs
]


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


def by_stride(outputs, input_size):
    """Group output layers by stride, keyed by channel count (64 box, 1 score, 51 kpts)."""
    branches = {}
    for arr in outputs.values():
        a = np.asarray(arr, dtype=np.float32)
        if a.ndim == 4:
            a = a[0]
        branches.setdefault(input_size // a.shape[0], {})[a.shape[2]] = a
    return branches


def decode_pose(outputs, input_size):
    """
    Turn raw YOLOv8-pose outputs into people in model-input pixels.
    Returns list of (score, (x0, y0, x1, y1), keypoints[17x3] = x, y, confidence).
    """
    branches = by_stride(outputs, input_size)
    boxes, scores, kpts = [], [], []
    for stride in STRIDES:
        layers = branches[stride]
        s = layers[1].reshape(-1)                       # already 0..1
        keep = s >= SCORE_THRESHOLD
        if not keep.any():
            continue
        n = layers[1].shape[0]
        ys, xs = np.mgrid[:n, :n]
        centers = (np.stack([xs, ys], axis=-1).reshape(-1, 2)[keep] + 0.5) * stride

        # Box: each side is a 16-bin distribution (DFL); its expected value is the distance.
        d = layers[64].reshape(-1, 4, REG_MAX)[keep]
        d = np.exp(d - d.max(axis=2, keepdims=True))
        d = (d / d.sum(axis=2, keepdims=True)) @ np.arange(REG_MAX, dtype=np.float32) * stride
        boxes.append(np.concatenate([centers - d[:, :2], centers + d[:, 2:]], axis=1))

        k = layers[51].reshape(-1, 17, 3)[keep].copy()
        k[:, :, :2] = stride * (k[:, :, :2] * 2 - 0.5) + centers[:, None, :]
        k[:, :, 2] = 1.0 / (1.0 + np.exp(-k[:, :, 2]))
        kpts.append(k)
        scores.append(s[keep])

    if not boxes:
        return []
    boxes, scores, kpts = np.concatenate(boxes), np.concatenate(scores), np.concatenate(kpts)

    xywh = [[float(x0), float(y0), float(x1 - x0), float(y1 - y0)] for x0, y0, x1, y1 in boxes]
    idx = np.array(cv2.dnn.NMSBoxes(xywh, scores.tolist(), SCORE_THRESHOLD, IOU_THRESHOLD)).reshape(-1)
    return [(float(scores[i]), boxes[i], kpts[i]) for i in idx]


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
        print(f"Streaming poses, watch at {VIEW_URL}  (Ctrl+C to stop)")

        try:
            while True:
                image, scale, pad_x, pad_y = letterbox(frame, model_size)
                people = decode_pose(hailo.run(image), model_size)

                for score, (x0, y0, x1, y1), keypoints in people:
                    # Model pixels -> video pixels (remove letterbox, then scale)
                    bx0, by0 = int((x0 - pad_x) / scale), int((y0 - pad_y) / scale)
                    bx1, by1 = int((x1 - pad_x) / scale), int((y1 - pad_y) / scale)
                    pts = [(int((x - pad_x) / scale), int((y - pad_y) / scale), c)
                           for x, y, c in keypoints]

                    cv2.rectangle(frame, (bx0, by0), (bx1, by1), (0, 255, 0), 1)
                    cv2.putText(frame, f"person {int(score * 100)}%", (bx0, by0 - 6),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1, cv2.LINE_AA)
                    for a, b in SKELETON:
                        if pts[a][2] >= JOINT_THRESHOLD and pts[b][2] >= JOINT_THRESHOLD:
                            cv2.line(frame, pts[a][:2], pts[b][:2], (255, 128, 0), 2, cv2.LINE_AA)
                    for px, py, c in pts:
                        if c >= JOINT_THRESHOLD:
                            cv2.circle(frame, (px, py), 3, (0, 0, 255), -1)

                    # >>> Your own logic goes here. Useful values:
                    #   (bx0, by0, bx1, by1)   person box in video pixels
                    #   dict(zip(KEYPOINT_NAMES, pts))  joint -> (x, y, confidence)
                    #   e.g. hands up: wrist y < shoulder y (smaller y = higher)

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
