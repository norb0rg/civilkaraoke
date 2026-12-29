"""Render the karaoke overlay (karaoke.py, score style) onto the Skaraborgs video, offline.

Test cut for the Experiments tab: video without sound + the original sound as a separate file, so the page can
shift the sound against the picture. The clock is the video time, not the wall clock, and LEAD is 0 (no projector).

    ~/vision/.venv/bin/python ~/vision/experiments/skaraborg_clip.py            # whole video
    ~/vision/.venv/bin/python ~/vision/experiments/skaraborg_clip.py --end 60   # first minute
    ~/vision/.venv/bin/python ~/vision/experiments/skaraborg_clip.py --final wide   # finished video from the 1080p original
    ~/vision/.venv/bin/python ~/vision/experiments/skaraborg_clip.py --final 4x3    # the same, middle cut to 4:3

--final writes a new original into ~/Videos, with the original's sound; then make its streaming versions with
~/vision/.venv/bin/python ~/vision/source/streaming.py
"""
import argparse
import os
import subprocess
import sys

import numpy as np

NAME = "Skaraborgs Sista Riddare - Bortom allt men ändå nära"
SRC = os.path.expanduser(f"~/Videos/streaming/{NAME}.mp4")      # small preview version, for the Experiments tab
ORIGINAL = os.path.expanduser(f"~/Videos/{NAME}.mp4")           # 1920x1080, for --final
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clip")

ap = argparse.ArgumentParser()
ap.add_argument("--end", type=float, default=0, help="seconds to render (0 = whole video)")
ap.add_argument("--tempo", type=float, default=140.5)
ap.add_argument("--intro", type=float, default=36, help="seconds before the first syllable")
ap.add_argument("--show", type=float, default=15, help="second the score appears")
ap.add_argument("--fade", type=float, default=0.4, help="seconds the score takes to fade in")
ap.add_argument("--lead", type=float, default=0.5, help="seconds the lyrics run ahead of the sound (box default)")
ap.add_argument("--final", choices=["wide", "4x3", "wide-safe"],
                help="finished video from the original into ~/Videos; wide-safe: 16:9 with the lyrics inside the middle 4:3")
args = ap.parse_args()

os.environ["KARAOKE_TEMPO"] = str(args.tempo)
os.environ["KARAOKE_INTRO"] = str(args.intro)
os.environ["KARAOKE_LEAD"] = str(args.lead or 0.0001)   # 0 would fall back to the default ("or 0.5")
sys.path.insert(0, os.path.expanduser("~/vision/karaoke"))
import karaoke  # noqa: E402

FPS = 25
if args.final:
    SRC = ORIGINAL
    W, H = (1440, 1080) if args.final == "4x3" else (1920, 1080)
    crop = ["-vf", f"crop={W}:{H}"]                                # 4:3: the middle of the picture
    final = os.path.expanduser(f"~/Videos/{NAME} (karaoke{ {'wide': '', '4x3': ' 4x3', 'wide-safe': ' 4x3-safe'}[args.final] }).mp4")
else:
    W, H = 704, 396
    crop, final = [], None
# wide-safe: the lyrics are laid out for the middle 4:3 (1440 of 1920), which the projector's 4:3 layout keeps
SAFE = (W - H * 4 // 3) // 2 if args.final == "wide-safe" else 0
k = karaoke.Karaoke(W - 2 * SAFE, H)
k.t0 = 0.0
clock = {"t": 0.0}
k.beat = lambda: (clock["t"] + args.lead - karaoke.pre_roll()) / k.spb

os.makedirs(OUT, exist_ok=True)
span = ["-t", str(args.end)] if args.end > 0 else []
dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", SRC, *span, *crop, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                       stdout=subprocess.PIPE)
raw_in = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
if final:      # best quality: the original's sound untouched, picture at high quality
    enc = subprocess.Popen([*raw_in, "-i", ORIGINAL, *span, "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
                            "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest",
                            "-movflags", "+faststart", final + ".part.mp4"], stdin=subprocess.PIPE)
else:
    enc = subprocess.Popen([*raw_in, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                            "-pix_fmt", "yuv420p", "-movflags", "+faststart", os.path.join(OUT, "skaraborg.mp4")],
                           stdin=subprocess.PIPE)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", SRC, *span, "-vn", "-c:a", "copy",
                    os.path.join(OUT, "skaraborg.m4a")], check=True)

n, size = 0, W * H * 3
while True:
    raw = dec.stdout.read(size)
    if len(raw) < size:
        break
    t = n / FPS
    clock["t"] = t
    frame = np.frombuffer(raw, np.uint8).reshape(H, W, 3).copy()
    if t >= args.show:
        a = min(1.0, (t - args.show) / args.fade) if args.fade else 1.0
        drawn = frame.copy()
        drawn[:, SAFE:W - SAFE] = k.overlay(np.ascontiguousarray(frame[:, SAFE:W - SAFE]))
        frame = drawn if a >= 1 else (frame * (1 - a) + drawn * a).astype(np.uint8)
    enc.stdin.write(frame.tobytes())
    n += 1
    if n % 250 == 0:
        print(f"{t:.0f} s", flush=True)
enc.stdin.close()
enc.wait()
dec.wait()
if final:
    os.replace(final + ".part.mp4", final)
print(f"done: {n} frames -> {final or OUT}")
