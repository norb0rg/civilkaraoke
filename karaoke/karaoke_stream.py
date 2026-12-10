#!/usr/bin/env python3
"""
Karaoke as a separate step: takes any finished stream and publishes it again with the lyrics on top, while the
click track plays. The effects themselves know nothing about it.

  any stream, e.g. /aw-trail -> lyrics (karaoke.py) -> MediaMTX /aw-karaoke   (-> VHS look, if on)

Normally started by vis, on whatever is running (the song starts from the beginning each time):
  vis karaoke on | off | on tempo=120 intro=35 lead=0.5          vis start trail karaoke
By hand:  ~/vision/.venv/bin/python ~/vision/karaoke/karaoke_stream.py aw-trail

To replace the karaoke: this file only needs a Karaoke(width, height) with start(), overlay(picture) and stop().
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fx"))
import fxlib
from karaoke import Karaoke

OUT_URL = "rtsp://127.0.0.1:8554/aw-karaoke"


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: karaoke_stream.py <stream path, e.g. aw-trail>")
    camera = fxlib.seg.LatestFrame(f"rtsp://127.0.0.1:8554/{sys.argv[1]}")
    frame = camera.get()
    height, width = frame.shape[:2]
    karaoke = Karaoke(width, height)
    ffmpeg = fxlib.start_ffmpeg(width, height, OUT_URL)
    karaoke.start()
    print(f"Karaoke on /{sys.argv[1]}, watch at http://192.168.1.18:8889/aw-karaoke  (Ctrl+C to stop)", flush=True)
    count, start = 0, time.monotonic()
    try:
        while True:
            ffmpeg.stdin.write(karaoke.overlay(frame).tobytes())
            count += 1
            if count == 150:
                print(f"{count / (time.monotonic() - start):.1f} fps", flush=True)
                count, start = 0, time.monotonic()
            frame = camera.get()
    except (KeyboardInterrupt, BrokenPipeError):
        pass
    finally:
        camera.stop()
        karaoke.stop()
        fxlib.stop_ffmpeg(ffmpeg)


if __name__ == "__main__":
    main()
