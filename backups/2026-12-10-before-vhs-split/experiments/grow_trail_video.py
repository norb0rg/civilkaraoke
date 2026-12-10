"""Experiment (2026-12-08): copies of the person in a video grow outward from where they were taken,
one after another, in random magenta shades, fading as they grow; the live person stays on top.
Person + face boxes (yolov5s_personface) are drawn over it. Source is VIDEO below (looping, with sound),
not the camera. ~13-15 fps. Not in vis.

Run:   cd ~/vision && .venv/bin/python experiments/grow_trail_video.py
Show:  ffplay -fs rtsp://127.0.0.1:8554/aw-grow-test  (on the Pi: WAYLAND_DISPLAY=wayland-0 SDL_VIDEODRIVER=wayland)
Stop:  Ctrl+C
"""
import sys, time
sys.path[:0] = ["/home/norb0rg/vision/fx", "/home/norb0rg/vision/panasonic"]
import cv2
import numpy as np
import fxlib
import aw_personface_stream as pf
from picamera2.devices import Hailo

TINT_AMOUNT = 0.6              # how strongly the copies are coloured
TINT_HUES = (135, 170)         # violet .. magenta .. pink (OpenCV hue)
TINT_SATURATION = (170, 255)
_rng = np.random.default_rng()


def magenta_shade():
    hsv = np.array([[[_rng.integers(TINT_HUES[0], TINT_HUES[1] + 1),
                      _rng.integers(TINT_SATURATION[0], TINT_SATURATION[1] + 1), 255]]], dtype=np.uint8)
    return tuple(int(c) for c in cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)[0, 0])

INTERVAL = 0.5     # seconds between new copies
LIFETIME = 4.0     # seconds a copy lives (grows and fades)
MAX_SCALE = 3.0    # size at the end of its life (1 = person size)
OPACITY = 0.7      # starting opacity, fades to 0
MIN_AREA = 1500
GROW, FEATHER = 0, 3


LAYER = 2   # the copies are drawn at 1/LAYER resolution (they are enlarged and see-through anyway)


class Copy:
    def __init__(self, frame, mask, taken):
        roi = fxlib.mask_roi(mask, FEATHER)
        pixels = frame[roi]
        tint = np.empty_like(pixels)
        tint[:] = magenta_shade()
        pixels = cv2.addWeighted(pixels, 1 - TINT_AMOUNT, tint, TINT_AMOUNT, 0)
        alpha = fxlib.feather(mask[roi], FEATHER)
        h, w = alpha.shape
        small = (max(1, w // LAYER), max(1, h // LAYER))
        self.pixels = cv2.resize(pixels, small, interpolation=cv2.INTER_AREA)
        self.alpha = cv2.resize(alpha, small, interpolation=cv2.INTER_AREA)
        self.cy = (roi[0].start + roi[0].stop) / 2 / LAYER
        self.cx = (roi[1].start + roi[1].stop) / 2 / LAYER
        self.taken = taken

    def draw(self, lay, cov, now):
        """Blend onto the small picture (lay, uint8) and add to its coverage (cov), in place."""
        age = (now - self.taken) / LIFETIME
        if age >= 1:
            return False
        s = 1 + (MAX_SCALE - 1) * age
        h, w = self.alpha.shape
        nw, nh = max(1, int(w * s)), max(1, int(h * s))
        x0, y0 = int(self.cx - nw / 2), int(self.cy - nh / 2)
        H, W = cov.shape
        ax0, ay0, ax1, ay1 = max(x0, 0), max(y0, 0), min(x0 + nw, W), min(y0 + nh, H)
        if ax0 >= ax1 or ay0 >= ay1:
            return True
        m = np.float32([[s, 0, x0 - ax0], [0, s, y0 - ay0]])
        size = (ax1 - ax0, ay1 - ay0)
        pix = cv2.warpAffine(self.pixels, m, size, flags=cv2.INTER_LINEAR)
        a = cv2.warpAffine(self.alpha, m, size, flags=cv2.INTER_LINEAR)
        a *= OPACITY * (1 - age)
        keep = 1.0 - a
        L, C = lay[ay0:ay1, ax0:ax1], cov[ay0:ay1, ax0:ax1]
        L[:] = cv2.blendLinear(pix, L, a, keep)
        cv2.add(cv2.multiply(C, keep), a, dst=C)
        return True


def face_thread(state):
    """Person + face boxes from the second Hailo model, on the newest frame, in the background."""
    hailo = Hailo(pf.MODEL)
    size = hailo.get_input_shape()[0]
    while True:
        frame = state["pf_frame"]
        if frame is None:
            time.sleep(0.01)
            continue
        state["pf_frame"] = None
        image, scale, pad_x, pad_y = pf.letterbox(frame, size)
        state["boxes"] = pf.extract_detections(hailo.run(image), size, scale, pad_x, pad_y)


def make_effect():
    import threading
    copies, state = [], {"last": 0.0, "pf_frame": None, "boxes": [], "thread": None}

    def effect(frame, objects, geometry):
        height, width = frame.shape[:2]
        now = time.monotonic()
        if state["thread"] is None:
            state["thread"] = threading.Thread(target=face_thread, args=(state,), daemon=True)
            state["thread"].start()
        state["pf_frame"] = frame
        mask = fxlib.person_mask(objects, *geometry, width, height, GROW)
        present = cv2.countNonZero(mask) >= MIN_AREA
        if present and now - state["last"] >= INTERVAL:
            copies.append(Copy(frame, mask, now))
            state["last"] = now
        out = frame.copy()
        if copies:
            sh, sw = height // LAYER, width // LAYER
            # Copies go onto a small version of the picture; only where they cover it is it used,
            # so the rest stays sharp.
            lay = cv2.resize(frame, (sw, sh), interpolation=cv2.INTER_AREA)
            cov = np.zeros((sh, sw), np.float32)
            copies[:] = [c for c in copies if c.draw(lay, cov, now)]   # oldest (biggest) first, behind
            lay = cv2.resize(lay, (width, height), interpolation=cv2.INTER_LINEAR)
            cov = cv2.resize(cov, (width, height), interpolation=cv2.INTER_LINEAR)
            out = cv2.blendLinear(lay, out, cov, 1.0 - cov)
        if present:
            roi = fxlib.mask_roi(mask, FEATHER)
            fxlib.blend(out[roi], frame[roi], fxlib.feather(mask[roi], FEATHER))
        for class_id, (x0, y0, x1, y1), score in state["boxes"]:
            name, color = pf.CLASSES[class_id]
            cv2.rectangle(out, (x0, y0), (x1, y1), color, 2)
            cv2.putText(out, f"{name} {int(score * 100)}%", (x0 + 4, max(y0 - 6, 12)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
        return out

    return effect


VIDEO = "/home/norb0rg/Videos/My Way Frank Sinatra , 1969 HD.mp4"


class VideoSource:
    """Stands in for the camera reader: the video in real time, looping, with sound."""
    def __init__(self, _url):
        self.loop = fxlib.VideoLoop(VIDEO, 960, 720, audio=True)
        self.last = 0.0

    def get(self):
        wait = 1 / 30 - (time.monotonic() - self.last)
        if wait > 0:
            time.sleep(wait)
        self.last = time.monotonic()
        return self.loop.get()

    def stop(self):
        self.loop.close()


fxlib.seg.LatestFrame = VideoSource
fxlib.run_person_effect(make_effect(), None, "rtsp://127.0.0.1:8554/aw-grow-test",
                        "Grow trail test on /aw-grow-test")
