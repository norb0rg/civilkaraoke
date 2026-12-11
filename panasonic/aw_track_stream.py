#!/usr/bin/env python3
"""
Panasonic AW-E600 -> Hailo-8 person detection -> simple person tracking -> RTSP stream.

Every person gets a box, a number that stays with them while they are in the picture, and a short line showing where
they have been. A box belongs to the person whose last box it overlaps most, or else is nearest to. It doesn't
recognise people: who is gone longer than KEEP seconds gets a new number, and two people who cross closely can swap.

Run (aw_e600_feed.sh must be running; nothing else may use the Hailo):  vis show track
View on your PC at:  http://192.168.1.18:8889/aw-track

The camera, model and stream parts are those of aw_personface_stream.py.
"""

import time
from collections import deque

import aw_personface_stream as base        # first: it sets how OpenCV reads the camera
import cv2
import numpy as np
from picamera2.devices import Hailo

# ---- Settings ---------------------------------------------------------------
KEEP = 1.0            # seconds a person may be out of sight and still keep the number
PATH = 2.0            # seconds of walking the line shows
SMOOTH = 0.6          # how fast a box follows: 1 = at once, lower = calmer but later
NEAR = 0.6            # without overlap, a box may have moved this many times its own width
COLORS = [(80, 220, 80), (60, 170, 255), (255, 170, 60), (220, 90, 255), (60, 235, 235), (255, 235, 80)]   # BGR
VIEW_URL = "http://192.168.1.18:8889/aw-track"
base.RTSP_URL = "rtsp://127.0.0.1:8554/aw-track"


def overlap(a, b):
    """Shared part of two boxes, 0..1."""
    width, height = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    area = lambda r: (r[2] - r[0]) * (r[3] - r[1])
    return width * height / (area(a) + area(b) - width * height)


def likeness(old, new):
    """How well a new box fits a person's last one: over 1 = they overlap, 0..1 = only near, 0 = somebody else."""
    shared = overlap(old, new)
    if shared > 0.1:
        return 1 + shared
    away = np.hypot(old[0] + old[2] - new[0] - new[2], old[1] + old[3] - new[1] - new[3]) / 2
    return max(0.0, 1 - away / (NEAR * max(old[2] - old[0], new[2] - new[0], 1)))


class Tracker:
    def __init__(self):
        self.people, self.last = {}, 0          # number -> {"box", "seen", "path"}

    def update(self, boxes, now):
        """Boxes of this frame -> {number: person} of who is in it."""
        boxes = [np.array(b, dtype=float) for b in boxes]
        pairs = sorted(((likeness(p["box"], b), n, i) for n, p in self.people.items() for i, b in enumerate(boxes)), reverse=True)
        found = {}                              # box -> number, the best fits first
        for fit, number, i in pairs:
            if fit > 0 and i not in found and number not in found.values():
                found[i] = number
        for i, box in enumerate(boxes):
            if i not in found:
                self.last += 1
                found[i] = self.last
                self.people[self.last] = {"box": box, "path": deque()}
            person = self.people[found[i]]
            person["box"] = person["box"] + SMOOTH * (box - person["box"])
            person["seen"] = now
            x0, _, x1, y1 = person["box"]
            person["path"].append((now, (int((x0 + x1) / 2), int(y1))))
        self.people = {n: p for n, p in self.people.items() if now - p["seen"] <= KEEP}
        for person in self.people.values():
            while person["path"] and now - person["path"][0][0] > PATH:
                person["path"].popleft()
        return {n: self.people[n] for n in found.values()}


def draw(frame, people):
    height = frame.shape[0]
    for number, person in people.items():
        color = COLORS[(number - 1) % len(COLORS)]
        x0, y0, x1, y1 = (int(v) for v in person["box"])
        line = np.array([(x, min(y, height - 3)) for _, (x, y) in person["path"]], dtype=np.int32)
        cv2.polylines(frame, [line], False, color, 2, cv2.LINE_AA)
        cv2.rectangle(frame, (x0, y0), (x1, y1), color, 2)
        cv2.putText(frame, f"Person {number}", (max(x0, 0) + 5, max(y0 + 20, 20)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(frame, f"Person {number}", (max(x0, 0) + 5, max(y0 + 20, 20)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)


def main():
    camera = base.LatestFrame(base.SOURCE)
    frame = camera.get()
    ffmpeg = base.start_ffmpeg(frame.shape[1], frame.shape[0])
    tracker = Tracker()
    with Hailo(base.MODEL) as hailo:
        size = hailo.get_input_shape()[0]
        print(f"Tracking people, watch at {VIEW_URL}  (Ctrl+C to stop)", flush=True)
        try:
            while True:
                image, scale, pad_x, pad_y = base.letterbox(frame, size)
                found = base.extract_detections(hailo.run(image), size, scale, pad_x, pad_y)
                draw(frame, tracker.update([box for kind, box, _ in found if kind == 0], time.monotonic()))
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
