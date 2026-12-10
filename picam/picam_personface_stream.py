#!/usr/bin/env python3
"""
Camera Module 3 -> Hailo-8 YOLOv5 person + face detection -> draw boxes -> RTSP stream.
(Sony camera version: ../sony/sony_personface_stream.py)
(Panasonic camera version: ../panasonic/aw_personface_stream.py)

Requires MediaMTX running on the Pi (./mediamtx), then view on your PC at:
  http://192.168.1.18:8889/cam      (browser, lowest latency)
  rtsp://192.168.1.18:8554/cam      (VLC / mpv / ffplay)

Based on the official picamera2-examples Hailo detect.py.
"""

import subprocess

import cv2
from picamera2 import Picamera2
from picamera2.devices import Hailo

# ---- Settings ---------------------------------------------------------------
# Hailo-8 build (~380 fps on the Hailo); the installed Hailo-8L build is ~6x slower:
#   /usr/share/hailo-models/yolov5s_personface_h8l.hef
MODEL = "/home/norb0rg/vision/models/yolov5s_personface_h8.hef"
CLASSES = [                # (name, BGR colour) in the model's class order
    ("person", (0, 255, 0)),
    ("face", (0, 165, 255)),
]
WIDTH, HEIGHT, FPS = 1280, 720, 25
SCORE_THRESHOLD = 0.5
RTSP_URL = "rtsp://127.0.0.1:8554/cam"
VIEW_URL = "http://192.168.1.18:8889/cam"      # open this in a browser on your PC


def extract_detections(hailo_output, w, h, threshold):
    """Turn Hailo NMS output into [(class_id, (x0, y0, x1, y1), score), ...]."""
    results = []
    for class_id, detections in enumerate(hailo_output):
        for det in detections:
            score = det[4]
            if score >= threshold:
                y0, x0, y1, x1 = det[:4]
                bbox = (int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))
                results.append((class_id, bbox, float(score)))
    return results


def start_ffmpeg():
    """ffmpeg reads raw BGR frames on stdin, encodes H.264, publishes RTSP."""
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
        model_h, model_w, _ = hailo.get_input_shape()

        config = picam2.create_video_configuration(
            main={"size": (WIDTH, HEIGHT), "format": "RGB888"},    # BGR byte order
            lores={"size": (model_w, model_h), "format": "RGB888"},
            controls={"FrameRate": FPS},
        )
        picam2.configure(config)
        picam2.start()
        print(f"Streaming people + faces, watch at {VIEW_URL}  (Ctrl+C to stop)")

        try:
            while True:
                (frame, lores), _metadata = picam2.capture_arrays(["main", "lores"])

                detections = extract_detections(hailo.run(lores), WIDTH, HEIGHT, SCORE_THRESHOLD)

                counts = [0] * len(CLASSES)
                for class_id, (x0, y0, x1, y1), score in detections:
                    name, color = CLASSES[class_id]
                    counts[class_id] += 1
                    cv2.rectangle(frame, (x0, y0), (x1, y1), color, 2)
                    cv2.putText(frame, f"{name} {int(score * 100)}%", (x0 + 5, y0 + 18),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)

                    # >>> Your own logic goes here, for example:
                    # if name == "face":
                    #     print("Face detected", score)

                people, faces = counts
                summary = f"{people} {'person' if people == 1 else 'people'}, {faces} face{'' if faces == 1 else 's'}"
                cv2.putText(frame, summary, (12, HEIGHT - 16), cv2.FONT_HERSHEY_SIMPLEX,
                            0.8, (0, 0, 0), 4, cv2.LINE_AA)
                cv2.putText(frame, summary, (12, HEIGHT - 16), cv2.FONT_HERSHEY_SIMPLEX,
                            0.8, (255, 255, 255), 2, cv2.LINE_AA)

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