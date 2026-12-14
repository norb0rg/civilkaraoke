#!/usr/bin/env python3
"""
Source: a YouTube stream or a saved video as a picture like the camera's, on MediaMTX /aw-source.

  youtube link (yt-dlp finds the stream, 480p) or a file in ~/Videos -> 704x474, 30 fps -> /aw-source
  its sound, if on: output=pi plays it on the Pi (through PipeWire), held back by DELAY ms, because the picture needs time to
  get to the projector. output=pc puts it in the stream (Opus), and the dashboard page plays it on the computer it is open on;
  the page holds it back (its own delay setting), so no sound work on the Pi.
  A saved video always plays from its stream-ready version in ~/Videos/streaming (streaming.py), sent as it is, with no decoding
  or encoding. Without one, it is made first, and the video plays when it is done.

Run (normally by vis):  vis source youtube <link> [sound=on|off] [output=pi|pc] [delay=300]      vis source video <file> [...]      vis source off
By hand:                ~/vision/.venv/bin/python ~/vision/source/source.py youtube <link> sound=off

A live stream that breaks off, or a video that ends, starts again by itself (a video loops). The size is the camera's, so the
effects can use it later in the same way.
"""

import os
import subprocess
import sys
import time

import streaming

WIDTH, HEIGHT = 704, 474          # the camera picture's size
OUT = "rtsp://127.0.0.1:8554/aw-source"
YT_DLP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".venv", "bin", "yt-dlp")
FORMAT = "bv*[height<=480][protocol^=m3u8]+ba[protocol^=m3u8]/b[height<=480][protocol^=m3u8]/b[height<=480]"
SOUND = "off"
OUTPUT = "pi"                     # where the sound plays: "pi", or "pc" = the dashboard page
DELAY = 300                       # ms


def youtube(link):
    """The stream addresses of a YouTube link: [video, audio] or [both]. They work for some hours."""
    found = subprocess.run([YT_DLP, "--no-warnings", "--no-playlist", "-f", FORMAT, "-g", link],
                           capture_output=True, text=True, timeout=60)
    urls = found.stdout.split()
    if found.returncode or not urls:
        raise RuntimeError((found.stderr.strip().splitlines() or ["yt-dlp found nothing"])[-1])
    return urls


def command(inputs, sound, output, delay, loop):
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
    for url in inputs:
        cmd += ["-re", *(["-stream_loop", "-1"] if loop else []), "-i", url]
    if loop and streaming.is_ready(inputs[0]):          # a stream-ready saved video: sent as it is
        cmd += ["-map", "0:v:0", "-c:v", "copy"]
    else:
        cmd += ["-map", "0:v:0", "-vf", f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT},fps=30,format=yuv420p",
                "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-b:v", "3M", "-g", "30"]
    audio = f"{len(inputs) - 1}:a:0?"
    if sound == "on" and output == "pc":                # in the stream, for the browser (WebRTC carries Opus)
        cmd += ["-map", audio, "-c:a", "libopus", "-b:a", "128k", "-ar", "48000", "-ac", "2"]
    cmd += ["-f", "rtsp", "-rtsp_transport", "tcp", OUT]
    if sound == "on" and output == "pi":
        cmd += ["-map", audio, "-af", f"adelay={delay}:all=1", "-f", "pulse", "-buffer_duration", "100", "-name", "vis source", "default"]
    return cmd


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("youtube", "video"):
        sys.exit("Use: source.py youtube <link> | video <file> [sound=on|off] [output=pi|pc] [delay=300]")
    kind, what, sound, output, delay = sys.argv[1], sys.argv[2], SOUND, OUTPUT, DELAY
    for word in sys.argv[3:]:
        name, _, value = word.partition("=")
        if name == "sound" and value in ("on", "off"):
            sound = value
        elif name == "output" and value in ("pi", "pc"):
            output = value
        elif name == "delay" and value.isdigit():
            delay = int(value)
        else:
            sys.exit(f"Unknown setting '{word}'. Use sound=on|off, output=pi|pc or delay=300")
    if kind == "video":
        what = os.path.join(os.path.expanduser("~/Videos"), what)
        if not os.path.isfile(what):
            sys.exit(f"No video {what}")
    print(f"Source: {kind} {sys.argv[2]}, sound {("on the Pi" if output == "pi" else "on this computer") if sound == "on" else "off"} -> http://192.168.1.18:8889/aw-source", flush=True)
    while True:
        try:
            inputs = youtube(what) if kind == "youtube" else [streaming.ensure(what, lambda text: print(text, flush=True)) or sys.exit("Could not make the stream-ready version")]
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            print(f"Error: {e}", flush=True)
            time.sleep(10)
            continue
        began = time.monotonic()
        try:
            subprocess.run(command(inputs, sound, output, delay, kind == "video"))
        except KeyboardInterrupt:
            return
        print("The stream stopped; starting again", flush=True)
        time.sleep(2 if time.monotonic() - began > 30 else 10)


if __name__ == "__main__":
    main()
