#!/usr/bin/env python3
"""
Source: a YouTube stream or a saved video, in its own shape, on MediaMTX /aw-source (the preview's copy; the projector plays
the sharp version itself, see docs/stage-plan.md).

  youtube link (yt-dlp finds the stream, 480p) or a file in ~/Videos -> at most 704x440, its own shape -> /aw-source
  its sound, if on: output=pi plays it on the Pi (through PipeWire), held back by DELAY ms, because the picture needs time to
  get to the projector. output=pc puts it in the stream (Opus), and the dashboard page plays it on the computer it is open on;
  the page holds it back (its own delay setting), so no sound work on the Pi.
  A saved video always plays from its stream-ready version in ~/Videos/streaming (streaming.py), sent as it is, with no decoding
  or encoding. Without one, it is made first, and the video plays when it is done.

Run (normally by vis):  vis source youtube <link> [sound=on|off] [output=pi|pc] [delay=300]      vis source video <file> [...]      vis source off
By hand:                ~/vision/.venv/bin/python ~/vision/source/source.py youtube <link> sound=off

A live stream that breaks off, or a video that ends, starts again by itself (a video loops).
"""

import os
import subprocess
import sys
import time

import streaming

OUT = "rtsp://127.0.0.1:8554/aw-source"
YT_DLP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".venv", "bin", "yt-dlp")
FORMAT = "bv*[height<=480][protocol^=m3u8]+ba[protocol^=m3u8]/b[height<=480][protocol^=m3u8]/b[height<=480]"
SOUND = "off"
OUTPUT = "pi"                     # where the sound plays: "pi", or "pc" = the dashboard page
DELAY = 300                       # ms
CONTROL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run", "source.control")
# A saved video can be paused and started again from the beginning: `vis source pause|play|restart` writes the word to
# CONTROL; this script and the projector's stage (stage/stage.py) both follow it.


def youtube(link):
    """(is it live, the stream addresses: [video, audio] or [both]). The addresses work for some hours."""
    found = subprocess.run([YT_DLP, "--no-warnings", "--no-playlist", "-f", FORMAT, "--print", "is_live", "--print", "urls", link],
                           capture_output=True, text=True, timeout=60)
    lines = found.stdout.split()
    if found.returncode or len(lines) < 2:
        raise RuntimeError((found.stderr.strip().splitlines() or ["yt-dlp found nothing"])[-1])
    return lines[0] == "True", lines[1:]


def command(inputs, sound, output, delay, loop, live=False, start=0.0):
    """start: seconds into a saved video; from there it plays to the end once (then it loops from the beginning)."""
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
    for url in inputs:
        # A file or a recorded YouTube video at its own speed. A live stream comes at its own speed anyway: not held back,
        # so it can catch up after a hiccup (held back, a hiccup of 10 s made MediaMTX drop it).
        pace = (["-re", "-ss", f"{start:.2f}"] if start else ["-re", "-stream_loop", "-1"]) if loop else [] if live else ["-re"]
        cmd += [*pace, "-i", url]
    if loop and streaming.is_ready(inputs[0]):          # a stream-ready saved video: sent as it is
        cmd += ["-map", "0:v:0", "-c:v", "copy"]
    else:
        cmd += ["-map", "0:v:0", "-vf", streaming.fit(streaming.PREVIEW_BOX) + ",fps=30",   # its own shape, like a saved video
                "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-b:v", "3M", "-g", "30"]
    audio = f"{len(inputs) - 1}:a:0?"
    if sound == "on" and output == "pc":                # in the stream, for the browser (WebRTC carries Opus)
        cmd += ["-map", audio, "-c:a", "libopus", "-b:a", "128k", "-ar", "48000", "-ac", "2"]
    cmd += ["-f", "rtsp", "-rtsp_transport", "tcp", OUT]
    if sound == "on" and output == "pi":
        cmd += ["-map", audio, "-af", f"adelay={delay}:all=1", "-f", "pulse", "-buffer_duration", "100", "-name", "vis source", "default"]
    return cmd


STILL = CONTROL.replace("control", "still.png")


def still(video, at):
    """While paused: the picture at `at` seconds, sent again and again (5 a second), so the preview shows it."""
    return ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{at:.2f}", "-i", video, "-frames:v", "1", STILL], \
           ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-re", "-loop", "1", "-framerate", "5",
            "-i", STILL, "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-pix_fmt", "yuv420p",
            "-g", "5", "-f", "rtsp", "-rtsp_transport", "tcp", OUT]


def control():
    """(word, when) from CONTROL, or (None, 0)."""
    try:
        return open(CONTROL).read().split()[0], os.path.getmtime(CONTROL)
    except (OSError, IndexError):
        return None, 0.0


def duration(video):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                         capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def play_video(video, sound, output, delay):
    """A saved video in a loop, which can be paused and restarted (CONTROL)."""
    length, at, seen = duration(video), 0.0, control()[1]
    try:
        os.remove(CONTROL)                      # a new video starts playing
    except OSError:
        pass
    while True:
        began, proc = time.monotonic(), subprocess.Popen(command([video], sound, output, delay, True, start=at))
        word = None
        while proc.poll() is None:
            time.sleep(0.2)
            word, when = control()
            if when > seen:
                seen = when
                if word in ("pause", "restart"):
                    break
            word = None
        played = time.monotonic() - began
        if proc.poll() is None:
            proc.terminate()
            proc.wait()
        if word == "restart":
            at = 0.0
            continue
        if word != "pause":                     # it ended: the run from `at` was once to the end, or it stopped
            at = 0.0
            time.sleep(0 if played > 5 else 2)
            continue
        at = (at + played) % length if length else 0.0
        print(f"Paused at {at:.1f} s", flush=True)
        grab, show = still(video, at)
        subprocess.run(grab)
        frozen = subprocess.Popen(show)
        while True:
            time.sleep(0.2)
            word, when = control()
            if when > seen:
                seen = when
                if word in ("play", "restart"):
                    break
        frozen.terminate()
        frozen.wait()
        if word == "restart":
            at = 0.0
        print("Playing", flush=True)


def black():
    """A black screen as the source: 16:9, a few pictures a second, next to nothing to encode."""
    while True:
        try:
            subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-re", "-f", "lavfi", "-i",
                            "color=c=black:s=704x396:r=10", "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
                            "-pix_fmt", "yuv420p", "-g", "10", "-f", "rtsp", "-rtsp_transport", "tcp", OUT])
        except KeyboardInterrupt:
            return
        print("The black stream stopped; starting again", flush=True)
        time.sleep(2)


def main():
    if sys.argv[1:2] == ["black"]:
        print("Source: a black screen -> http://192.168.1.18:8889/aw-source", flush=True)
        return black()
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
    if kind == "video":
        video = streaming.ensure(what, lambda text: print(text, flush=True)) or sys.exit("Could not make the stream-ready version")
        try:
            play_video(video, sound, output, delay)
        except KeyboardInterrupt:
            pass
        return
    while True:
        try:
            live, inputs = youtube(what) if kind == "youtube" else (False, [streaming.ensure(what, lambda text: print(text, flush=True)) or sys.exit("Could not make the stream-ready version")])
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            print(f"Error: {e}", flush=True)
            time.sleep(10)
            continue
        began = time.monotonic()
        try:
            subprocess.run(command(inputs, sound, output, delay, kind == "video", live))
        except KeyboardInterrupt:
            return
        print("The stream stopped; starting again", flush=True)
        time.sleep(2 if time.monotonic() - began > 30 else 10)


if __name__ == "__main__":
    main()
