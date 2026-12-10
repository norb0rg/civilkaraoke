#!/usr/bin/env python3
"""
Camera Module 3 -> Hailo SCRFD face detection (box + 5 landmarks) -> RTSP stream.

Requires MediaMTX running on the Pi, then view on your PC at:
  http://192.168.1.18:8889/cam      (browser, lowest latency)
  rtsp://192.168.1.18:8554/cam      (VLC / mpv / ffplay)

Decoding follows the SCRFD post-processing used by rpicam-apps (hailo_scrfd).
"""

import subprocess

import cv2
import numpy as np
from picamera2 import Picamera2
from picamera2.devices import Hailo

# ---- Settings ---------------------------------------------------------------
MODEL = "/usr/share/hailo-models/scrfd_2.5g_h8l.hef"
WIDTH, HEIGHT, FPS = 1280, 720, 25
SCORE_THRESHOLD = 0.5      # lower = more faces found, more false positives
IOU_THRESHOLD = 0.4        # overlap threshold for removing duplicate boxes
RTSP_URL = "rtsp://127.0.0.1:8554/cam"
VIEW_URL = "http://192.168.1.18:8889/cam"      # open this in a browser on your PC

# The 5 landmarks, in model order. Left/right are as seen in the image.
LANDMARK_NAMES = ["eye_left", "eye_right", "nose", "mouth_left", "mouth_right"]
LANDMARK_COLORS = [(255, 255, 0), (255, 255, 0), (0, 165, 255), (255, 0, 255), (255, 0, 255)]

_anchor_cache = {}


def anchor_centers(size, stride, num_anchors=2):
    """Grid of anchor centres (x, y) in model pixels, 2 anchors per cell."""
    key = (size, stride)
    if key not in _anchor_cache:
        ys, xs = np.mgrid[:size, :size]
        centers = np.stack([xs, ys], axis=-1).reshape(-1, 2).astype(np.float32) * stride
        _anchor_cache[key] = np.repeat(centers, num_anchors, axis=0)
    return _anchor_cache[key]


def decode_scrfd(outputs, input_size):
    """
    Turn raw SCRFD outputs into faces in model-input pixels.
    Returns list of (score, (x0, y0, x1, y1), landmarks[5x2]).
    Output layers are identified by shape: 2 ch = scores, 8 = boxes, 20 = landmarks.
    """
    branches = {}
    for arr in outputs.values():
        a = np.asarray(arr, dtype=np.float32)
        if a.ndim == 4:
            a = a[0]
        h, _w, c = a.shape
        branches.setdefault(input_size // h, {})[c] = a

    boxes, scores, kps = [], [], []
    for stride, layers in sorted(branches.items()):
        if not {2, 8, 20} <= layers.keys():
            continue
        s = layers[2].reshape(-1)
        if s.min() < 0 or s.max() > 1:          # safety: apply sigmoid if logits
            s = 1.0 / (1.0 + np.exp(-s))
        keep = s >= SCORE_THRESHOLD
        if not keep.any():
            continue
        centers = anchor_centers(layers[2].shape[0], stride)[keep]
        d = layers[8].reshape(-1, 4)[keep] * stride
        k = layers[20].reshape(-1, 10)[keep] * stride

        boxes.append(np.stack([centers[:, 0] - d[:, 0], centers[:, 1] - d[:, 1],
                               centers[:, 0] + d[:, 2], centers[:, 1] + d[:, 3]], axis=1))
        kps.append(np.tile(centers, 5) + k)
        scores.append(s[keep])

    if not boxes:
        return []
    boxes, scores, kps = np.concatenate(boxes), np.concatenate(scores), np.concatenate(kps)

    xywh = [[float(x0), float(y0), float(x1 - x0), float(y1 - y0)] for x0, y0, x1, y1 in boxes]
    idx = cv2.dnn.NMSBoxes(xywh, scores.tolist(), SCORE_THRESHOLD, IOU_THRESHOLD)
    idx = np.array(idx).reshape(-1)
    return [(float(scores[i]), boxes[i], kps[i].reshape(5, 2)) for i in idx]


def start_ffmpeg():
    cmd = [
        "ffmpeg", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",      # 4:2:0, the only kind browsers play
        "-preset", "ultrafast", "-tune", "zerolatency",
        "-b:v", "3M", "-g", str(FPS),
        "-f", "rtsp", "-rtsp_transport", "tcp", RTSP_URL,
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def main():
    ffmpeg = start_ffmpeg()

    with Hailo(MODEL) as hailo, Picamera2() as picam2:
        model_h, model_w, _ = hailo.get_input_shape()      # 640 x 640

        # Lores keeps the video's aspect ratio (e.g. 640x360); we letterbox it
        # to 640x640 so faces aren't squashed.
        lores_w = model_w
        lores_h = int(round(model_w * HEIGHT / WIDTH / 2) * 2)
        pad_top = (model_h - lores_h) // 2
        canvas = np.zeros((model_h, model_w, 3), dtype=np.uint8)

        config = picam2.create_video_configuration(
            main={"size": (WIDTH, HEIGHT), "format": "RGB888"},    # BGR order for OpenCV
            lores={"size": (lores_w, lores_h), "format": "BGR888"},  # RGB order for the model
            controls={"FrameRate": FPS},
        )
        picam2.configure(config)
        picam2.start()
        print(f"Streaming faces, watch at {VIEW_URL}  (Ctrl+C to stop)")

        sx = WIDTH / lores_w
        sy = HEIGHT / lores_h

        try:
            while True:
                (frame, lores), _metadata = picam2.capture_arrays(["main", "lores"])
                canvas[pad_top:pad_top + lores_h, :, :] = lores[:, :model_w, :3]

                faces = decode_scrfd(hailo.run(canvas), model_w)

                for score, (x0, y0, x1, y1), landmarks in faces:
                    # Model pixels -> video pixels (remove letterbox, then scale)
                    bx0, by0 = int(x0 * sx), int((y0 - pad_top) * sy)
                    bx1, by1 = int(x1 * sx), int((y1 - pad_top) * sy)
                    pts = [(int(x * sx), int((y - pad_top) * sy)) for x, y in landmarks]

                    cv2.rectangle(frame, (bx0, by0), (bx1, by1), (0, 255, 0), 2)
                    cv2.putText(frame, f"face {int(score * 100)}%", (bx0, by0 - 8),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2, cv2.LINE_AA)
                    for (px, py), color in zip(pts, LANDMARK_COLORS):
                        cv2.circle(frame, (px, py), 4, color, -1)

                    # >>> Your own logic goes here. Useful values:
                    #   (bx0, by0, bx1, by1)   face box in video pixels
                    #   dict(zip(LANDMARK_NAMES, pts))  eye/nose/mouth positions
                    #   score                  confidence 0..1

                ffmpeg.stdin.write(frame.tobytes())
        except (KeyboardInterrupt, BrokenPipeError):
            pass
        finally:
            picam2.stop()
            if ffmpeg.stdin:
                ffmpeg.stdin.close()
            ffmpeg.wait()


if __name__ == "__main__":
    main()