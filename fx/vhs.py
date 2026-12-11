#!/usr/bin/env python3
"""
The VHS look (ntsc-rs) as a separate last step: it takes any finished stream and publishes it again with
the look on top. The effects themselves know nothing about it.

  any stream, e.g. /aw-trail -> ntsc-live -> MediaMTX /aw-vhs

Normally started by vis, on whatever is running (no restart of the effect needed):
  vis vhs on | heavy | off          vis start trail heavy
By hand:  ~/vision/.venv/bin/python ~/vision/fx/vhs.py aw-trail heavy
View on your PC at:  http://192.168.1.18:8889/aw-vhs

Looks are the ntsc-rs preset files in presets/. Only the newest frame is processed, so if the Pi can't keep up
it skips frames instead of building up delay. The extra step through the stream does add some delay.
"""

import os
import sys
import time

import cv2

import fxlib

WIDEST = 704
OUT_URL = "rtsp://127.0.0.1:8554/aw-vhs"


def main():
    if len(sys.argv) != 3:
        sys.exit("Usage: vhs.py <stream path, e.g. aw-trail> <look: a file in presets/, e.g. default or heavy>")
    source, look = sys.argv[1], os.path.basename(sys.argv[2]).removesuffix(".json")
    preset = os.path.join(fxlib.PRESETS, look + ".json")
    if not os.path.isfile(preset):
        sys.exit(f"No look called '{look}' in {fxlib.PRESETS}")

    camera = fxlib.seg.LatestFrame(f"rtsp://127.0.0.1:8554/{source}")
    # A picture bigger than the camera's (the singer) is made as small first: a tape isn't sharper, and the look can't keep up otherwise.
    small = lambda f: f if f.shape[1] <= WIDEST else cv2.resize(f, (WIDEST, f.shape[0] * WIDEST // f.shape[1] // 2 * 2), interpolation=cv2.INTER_AREA)
    frame = small(camera.get())
    height, width = frame.shape[:2]
    ntsc = fxlib.Ntsc(width, height, preset)
    ffmpeg = fxlib.start_ffmpeg(width, height, OUT_URL)
    print(f"VHS look '{look}' on /{source}, watch at http://192.168.1.18:8889/aw-vhs  (Ctrl+C to stop)", flush=True)
    count, start = 0, time.monotonic()
    try:
        while True:
            ffmpeg.stdin.write(ntsc(frame).tobytes())
            count += 1
            if count == 150:
                print(f"{count / (time.monotonic() - start):.1f} fps (ntsc-rs could do {ntsc.could_do} fps)", flush=True)
                count, start = 0, time.monotonic()
            frame = small(camera.get())
    except (KeyboardInterrupt, BrokenPipeError):
        pass
    finally:
        camera.stop()
        ntsc.close()
        fxlib.stop_ffmpeg(ffmpeg)


if __name__ == "__main__":
    main()
