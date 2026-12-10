#!/usr/bin/env python3
"""
Sony SNC-RZ30N auto-follow: Hailo-8 person + face detection turns the camera
to keep the nearest face (or, without a face, the person's head area) centred.
Streams the annotated video like the other scripts.

Needs the sony-cam panel (sony-cam.service) for video and camera moves.
View on your PC at:
  http://192.168.1.18:8889/follow    (browser, lowest latency)

How it moves: this camera ignores speed settings and always pans at full speed,
so instead of steering continuously it sends the camera to an exact position
(the panel's "goto"), waits until it has stopped and the video has caught up,
then checks again. Small offsets inside the dead zone are ignored.
"""

import json
import subprocess
import threading
import time
import urllib.request

import cv2
from picamera2.devices import Hailo

from sony_personface_stream import CLASSES, LatestFrame, extract_detections, letterbox

# ---- Settings ---------------------------------------------------------------
MODEL = "/home/norb0rg/vision/models/yolov5s_personface_h8.hef"
SOURCE = "http://127.0.0.1:8088/stream"
PANEL = "http://127.0.0.1:8088/api"
RTSP_URL = "rtsp://127.0.0.1:8554/follow"
VIEW_URL = "http://192.168.1.18:8889/follow"   # open this in a browser on your PC

DEAD_ZONE = 0.15           # no move while the target is within this fraction of the centre
GAIN = 0.8                 # move this share of the measured offset (under 1 avoids overshoot)
SETTLE = 0.6               # seconds to wait after the camera stops before trusting the video
LOST_AFTER = 1.0           # seconds without a detection before the target counts as gone

# Measured on this camera at the widest zoom: camera position units per video pixel.
# Positive pan turns right, positive tilt turns up.
PAN_UNITS_PER_PX = 0.94
TILT_UNITS_PER_PX = 0.94
# Optical zoom position -> magnification, measured on this camera over the full range.
ZOOM_TABLE = [(0x0000, 1.0), (0x0800, 1.24), (0x1000, 1.57), (0x1800, 2.05), (0x2000, 2.80),
              (0x2400, 3.33), (0x2800, 4.04), (0x2C00, 5.02), (0x3000, 6.35), (0x3400, 8.33),
              (0x3800, 11.16), (0x3C00, 15.61), (0x4000, 23.25)]


def panel(path):
    with urllib.request.urlopen(f"{PANEL}/{path}", timeout=3) as r:
        return json.load(r)


def magnification(zoom):
    for (z0, m0), (z1, m1) in zip(ZOOM_TABLE, ZOOM_TABLE[1:]):
        if zoom <= z1:
            return m0 + (m1 - m0) * (zoom - z0) / (z1 - z0)
    return ZOOM_TABLE[-1][1]


def pick_target(detections):
    """Biggest face; without one, a point near the top of the biggest person (their head)."""
    def area(box):
        return (box[2] - box[0]) * (box[3] - box[1])
    faces = [box for class_id, box, _ in detections if class_id == 1]
    if faces:
        x0, y0, x1, y1 = max(faces, key=area)
        return "face", ((x0 + x1) / 2, (y0 + y1) / 2)
    people = [box for class_id, box, _ in detections if class_id == 0]
    if people:
        x0, y0, x1, y1 = max(people, key=area)
        return "person", ((x0 + x1) / 2, y0 + 0.2 * (y1 - y0))
    return None, None


class Follower:
    """Runs in its own thread so camera commands never stall the video."""

    def __init__(self, width, height):
        self.width, self.height = width, height
        self.lock = threading.Lock()
        self.target = None          # (x, y, time the frame arrived, what it is)
        self.status = "starting"
        self.settled_at = 0.0       # when the camera last came to rest
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def update(self, kind, point, frame_time):
        with self.lock:
            if point is not None:
                self.target = (*point, frame_time, kind)

    def _wait_until_still(self):
        last = None
        for _ in range(60):
            now = panel("pos")
            if now == last:
                break
            last = now
            time.sleep(0.15)
        self.settled_at = time.monotonic()
        return last

    def _run(self):
        while not self.stopping.wait(0.1):
            with self.lock:
                target = self.target
            now = time.monotonic()
            if target is None or now - target[2] > LOST_AFTER:
                self.status = "waiting for someone"
                continue
            x, y, seen, kind = target
            if seen < self.settled_at + SETTLE:
                self.status = "settling"
                continue                   # that frame may predate the last move

            off_x = x - self.width / 2
            off_y = y - self.height / 2
            if abs(off_x) < DEAD_ZONE * self.width / 2:
                off_x = 0
            if abs(off_y) < DEAD_ZONE * self.height / 2:
                off_y = 0
            if not off_x and not off_y:
                self.status = "centred"
                continue

            try:
                pos = panel("pos")
                mag = magnification(panel("zoom").get("zoom", 0))
                pan = round(pos["pan"] + GAIN * off_x * PAN_UNITS_PER_PX / mag)
                tilt = round(pos["tilt"] - GAIN * off_y * TILT_UNITS_PER_PX / mag)
                if (pan, tilt) == (pos["pan"], pos["tilt"]):
                    self.status = "centred"    # offset smaller than one camera step
                    continue
                self.status = "moving"
                print(f"{time.strftime('%H:%M:%S')}  {kind} at ({x:.0f}, {y:.0f}) -> "
                      f"pan {pos['pan']}->{pan}  tilt {pos['tilt']}->{tilt}  (zoom x{mag:.1f})", flush=True)
                panel(f"ptz?action=goto&pan={pan}&tilt={tilt}")
                time.sleep(0.2)
                self._wait_until_still()
            except (OSError, KeyError, ValueError) as e:
                self.status = f"panel error: {e}"
                time.sleep(1)

    def stop(self):
        self.stopping.set()
        self.thread.join(timeout=5)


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
    follower = Follower(width, height)

    with Hailo(MODEL) as hailo:
        model_size = hailo.get_input_shape()[0]          # 640
        print(f"Following people, watch at {VIEW_URL}  (Ctrl+C to stop)")

        try:
            while True:
                frame_time = time.monotonic()
                image, scale, pad_x, pad_y = letterbox(frame, model_size)
                detections = extract_detections(hailo.run(image), model_size,
                                                scale, pad_x, pad_y)
                kind, point = pick_target(detections)
                follower.update(kind, point, frame_time)

                for class_id, (x0, y0, x1, y1), score in detections:
                    name, color = CLASSES[class_id]
                    cv2.rectangle(frame, (x0, y0), (x1, y1), color, 2)
                    cv2.putText(frame, f"{name} {int(score * 100)}%", (x0 + 4, max(y0 - 6, 12)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)

                # Dead zone in the middle, and the point being followed.
                dx, dy = int(DEAD_ZONE * width / 2), int(DEAD_ZONE * height / 2)
                cx, cy = width // 2, height // 2
                cv2.rectangle(frame, (cx - dx, cy - dy), (cx + dx, cy + dy), (255, 255, 255), 1)
                if point is not None:
                    cv2.drawMarker(frame, (int(point[0]), int(point[1])), (0, 0, 255),
                                   cv2.MARKER_CROSS, 18, 2)
                status = f"follow: {follower.status}" + (f" ({kind})" if kind else "")
                cv2.putText(frame, status, (10, height - 12), cv2.FONT_HERSHEY_SIMPLEX,
                            0.6, (0, 0, 0), 3, cv2.LINE_AA)
                cv2.putText(frame, status, (10, height - 12), cv2.FONT_HERSHEY_SIMPLEX,
                            0.6, (255, 255, 255), 1, cv2.LINE_AA)

                ffmpeg.stdin.write(frame.tobytes())
                frame = camera.get()
        except (KeyboardInterrupt, BrokenPipeError):
            pass
        finally:
            follower.stop()
            camera.stop()
            if ffmpeg.stdin:
                ffmpeg.stdin.close()
            ffmpeg.wait()


if __name__ == "__main__":
    main()
