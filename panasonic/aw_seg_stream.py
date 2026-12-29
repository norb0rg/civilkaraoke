#!/usr/bin/env python3
"""
Panasonic AW-E600 -> Hailo-8 YOLOv5 instance segmentation (object outlines) -> RTSP stream.
(YOLOv8 version: aw_seg8_stream.py)

Reads the camera from the MediaMTX path /aw-e600, so aw_e600_feed.sh must be
running; the plain feed stays watchable for focus/zoom while this runs.

Requires MediaMTX running on the Pi, then view on your PC at:
  http://192.168.1.18:8889/aw-seg      (browser, lowest latency)
  rtsp://192.168.1.18:8554/aw-seg      (VLC / mpv / ffplay)

Decoding follows the TAPPAS yolov5seg post-processing
(/usr/include/hailo/tappas/instance_segmentation/yolov5seg.cpp).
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
# YOLOv5 Hailo-8 models (speed is the Hailo alone; the stream is slower):
#   ~/vision/models/yolov5m_seg_h8.hef            medium, ~35 fps
#   ~/vision/models/yolov5l_seg_h8.hef            large,  ~17 fps
#   /usr/share/hailo-models/yolov5n_seg_h8.hef    nano,  ~120 fps, weakest
MODEL = "/home/norb0rg/vision/models/yolov5m_seg_h8.hef"
LABELS = "/home/norb0rg/vision/coco.txt"                        # one class name per line (the Pi keeps this file; not in the PC clone)
SOURCE = "rtsp://127.0.0.1:8554/aw-e600"    # deinterlaced feed from aw_e600_feed.sh
SCORE_THRESHOLD = 0.4      # lower = more objects found, more false positives
IOU_THRESHOLD = 0.6        # overlap threshold for removing duplicate objects
MASK_THRESHOLD = 0.5       # how sure a pixel must be to count as part of the object
MASK_ALPHA = 0.45          # outline fill opacity
RTSP_URL = "rtsp://127.0.0.1:8554/aw-seg"
VIEW_URL = "http://192.168.1.18:8889/aw-seg"      # open this in a browser on your PC

# Anchor boxes (w, h in model pixels) per stride, from /usr/share/hailo-models/yolov5seg.json
ANCHORS = {
    8: [(10, 13), (16, 30), (33, 23)],
    16: [(30, 61), (62, 45), (59, 119)],
    32: [(116, 90), (156, 198), (373, 326)],
}
NUM_MASK = 32              # mask coefficients per detection / prototype channels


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


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def decode_seg(outputs, input_size):
    """
    Turn raw YOLOv5-seg outputs into objects in model-input pixels.
    Returns (objects, proto) where objects is a list of
    (class_id, score, (x0, y0, x1, y1), mask_coefficients[32]) and proto is the
    160x160x32 prototype masks that the coefficients mix together.
    """
    proto, branches = None, {}
    for arr in outputs.values():
        a = np.asarray(arr, dtype=np.float32)
        if a.ndim == 4:
            a = a[0]
        if a.shape[2] == NUM_MASK:
            proto = a
        else:
            branches[input_size // a.shape[0]] = a

    boxes, scores, classes, coeffs = [], [], [], []
    for stride, out in branches.items():
        n = out.shape[0]
        # Each cell holds 3 anchors x [x, y, w, h, objectness, 80 classes, 32 mask coeffs]
        p = out.reshape(n * n * 3, -1)
        cls = p[:, 5:-NUM_MASK]
        best = cls.argmax(axis=1)
        score = sigmoid(p[:, 4]) * sigmoid(cls[np.arange(len(p)), best])
        keep = score >= SCORE_THRESHOLD
        if not keep.any():
            continue

        ys, xs, a = np.mgrid[:n, :n, :3]
        grid = np.stack([xs, ys], axis=-1).reshape(-1, 2)[keep]
        anchor = np.array(ANCHORS[stride], dtype=np.float32)[a.reshape(-1)[keep]]
        xy = (sigmoid(p[keep, 0:2]) * 2 + grid - 0.5) * stride
        wh = (sigmoid(p[keep, 2:4]) * 2) ** 2 * anchor

        boxes.append(np.concatenate([xy - wh / 2, xy + wh / 2], axis=1))
        scores.append(score[keep])
        classes.append(best[keep])
        coeffs.append(p[keep, -NUM_MASK:])

    if not boxes:
        return [], proto
    boxes, scores = np.concatenate(boxes), np.concatenate(scores)
    classes, coeffs = np.concatenate(classes), np.concatenate(coeffs)

    xywh = [[float(x0), float(y0), float(x1 - x0), float(y1 - y0)] for x0, y0, x1, y1 in boxes]
    idx = np.array(cv2.dnn.NMSBoxesBatched(xywh, scores.tolist(), classes.tolist(),
                                           SCORE_THRESHOLD, IOU_THRESHOLD)).reshape(-1)
    return [(int(classes[i]), float(scores[i]), boxes[i], coeffs[i]) for i in idx], proto


def detect_objects(outputs, input_size):
    """
    Returns a list of (class_id, score, (x0, y0, x1, y1), mask) in model-input pixels,
    where mask is input_size x input_size, 0..1 per pixel.
    """
    objects, proto = decode_seg(outputs, input_size)
    return [(class_id, score, box,
             cv2.resize(sigmoid(proto @ coeffs), (input_size, input_size),
                        interpolation=cv2.INTER_LINEAR))
            for class_id, score, box, coeffs in objects]


def object_mask(m, box, scale, pad_x, pad_y, width, height):
    """Turn one object's model-input mask into a video-resolution bool array, clipped to its box."""
    nw, nh = int(round(width * scale)), int(round(height * scale))
    m = m[pad_y:pad_y + nh, pad_x:pad_x + nw]                     # drop letterbox
    if (nw, nh) != (width, height):
        m = cv2.resize(m, (width, height), interpolation=cv2.INTER_LINEAR)

    x0, y0, x1, y1 = box
    clip = np.zeros((height, width), dtype=bool)
    clip[max(int(y0), 0):max(int(y1), 0), max(int(x0), 0):max(int(x1), 0)] = True
    return (m > MASK_THRESHOLD) & clip


def class_color(class_id):
    """Stable, distinct BGR colour per class."""
    hue = (class_id * 37) % 180
    bgr = cv2.cvtColor(np.uint8([[[hue, 220, 255]]]), cv2.COLOR_HSV2BGR)[0, 0]
    return tuple(int(c) for c in bgr)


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
        print(f"Streaming YOLOv5 segmentation, watch at {VIEW_URL}  (Ctrl+C to stop)")

        try:
            while True:
                image, scale, pad_x, pad_y = letterbox(frame, model_size)
                objects = detect_objects(hailo.run(image), model_size)

                found = []
                for class_id, score, (x0, y0, x1, y1), model_mask in objects:
                    # Model pixels -> video pixels (remove letterbox, then scale)
                    box = ((x0 - pad_x) / scale, (y0 - pad_y) / scale,
                           (x1 - pad_x) / scale, (y1 - pad_y) / scale)
                    mask = object_mask(model_mask, box, scale, pad_x, pad_y, width, height)
                    name = class_names[class_id]
                    found.append((name, score, box, mask, class_color(class_id)))

                    # >>> Your own logic goes here. Useful values:
                    #   name, score            what it is and how sure (0..1)
                    #   mask                   True for every video pixel that belongs to it
                    #   int(mask.sum())        its size in pixels

                # Fill first and blend, then draw outlines and labels on top so they stay sharp.
                if found:
                    overlay = frame.copy()
                    for _name, _score, _box, mask, color in found:
                        overlay[mask] = color
                    cv2.addWeighted(overlay, MASK_ALPHA, frame, 1 - MASK_ALPHA, 0, dst=frame)
                for name, score, box, mask, color in found:
                    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL,
                                                   cv2.CHAIN_APPROX_SIMPLE)
                    cv2.drawContours(frame, contours, -1, color, 2)
                    cv2.putText(frame, f"{name} {int(score * 100)}%",
                                (max(int(box[0]), 0), max(int(box[1]) - 6, 12)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)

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
