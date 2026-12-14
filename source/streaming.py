"""Stream-ready versions of the videos in ~/Videos, kept in ~/Videos/streaming. The originals are never changed.

A stream-ready version is the camera's size (704x474), H.264 without B-frames (browsers' WebRTC can't play them), a key picture
every second, at most 30 pictures a second, AAC sound, in high quality. The Source box sends it to MediaMTX as it is, with no
decoding or encoding (about 1 % CPU); Video trail decodes it at its own size. Videos always play from it, never from the
original: a video without one waits until ensure() has made it (a few minutes for a song-length 1080p video).

Make the missing ones (also after adding a video):   ~/vision/.venv/bin/python ~/vision/source/streaming.py
Light on imports: used by source.py and by fx/fxlib.py.
"""

import os
import subprocess
import sys
import time

VIDEOS = os.path.expanduser("~/Videos")
FOLDER = os.path.join(VIDEOS, "streaming")
WIDTH, HEIGHT = 704, 474


def path_for(original):
    """Where the stream-ready version of a video in ~/Videos is (or would be)."""
    return os.path.join(FOLDER, os.path.splitext(os.path.basename(original))[0] + ".mp4")


def ready_version(original):
    """The stream-ready version if there is one and it is newer than the original, else None."""
    ready = path_for(original)
    if os.path.exists(ready) and os.path.getmtime(ready) >= os.path.getmtime(original):
        return ready
    return None


def is_ready(path):
    """Can this file be sent as it is: H.264, the camera's size, no B-frames?"""
    found = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=codec_name,width,height,has_b_frames", "-of", "csv=p=0", path], capture_output=True, text=True)
    return found.stdout.strip().split(",")[:4] == ["h264", str(WIDTH), str(HEIGHT), "0"]


def make(original):
    """Make the stream-ready version (at low priority). Returns True when it worked."""
    os.makedirs(FOLDER, exist_ok=True)
    target = path_for(original)
    part = target + ".part"
    done = subprocess.run(
        ["nice", "-n", "19", "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", original,
         "-map", "0:v:0", "-map", "0:a:0?",
         "-vf", f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase:flags=lanczos,crop={WIDTH}:{HEIGHT},format=yuv420p",
         "-fpsmax", "30", "-c:v", "libx264", "-preset", "slow", "-profile:v", "baseline", "-g", "30", "-crf", "17",
         "-maxrate", "5M", "-bufsize", "10M", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-f", "mp4", part])
    if done.returncode:
        if os.path.exists(part):
            os.remove(part)
        return False
    os.replace(part, target)
    return True


def ensure(original, say=print):
    """The stream-ready version, made first if there is none (or waited for, if another program is making it). None if that failed."""
    while True:
        ready = ready_version(original)
        if ready:
            return ready
        part = path_for(original) + ".part"
        if os.path.exists(part) and time.time() - os.path.getmtime(part) < 30:      # being made right now
            say(f"Waiting for the stream-ready version of {os.path.basename(original)} …")
            while os.path.exists(part) and time.time() - os.path.getmtime(part) < 30:
                time.sleep(2)
            continue
        say(f"Making the stream-ready version of {os.path.basename(original)} (once; it plays when that is done) …")
        if not make(original):
            return None


def videos():
    return sorted(os.path.join(VIDEOS, f) for f in os.listdir(VIDEOS)
                  if os.path.isfile(os.path.join(VIDEOS, f)) and not f.startswith("."))


def main():
    wanted = [v for v in videos() if not ready_version(v)]
    for original in wanted:
        print(f"Making {os.path.basename(path_for(original))} …", flush=True)
        print("  done" if make(original) else "  FAILED", flush=True)
    names = {os.path.basename(path_for(v)) for v in videos()}
    for f in os.listdir(FOLDER) if os.path.isdir(FOLDER) else []:   # versions of videos that are gone
        if f.endswith(".mp4") and f not in names:
            os.remove(os.path.join(FOLDER, f))
            print(f"Removed {f}: its original is gone", flush=True)
    if not wanted:
        print("All videos have a stream-ready version.")


if __name__ == "__main__":
    sys.exit(main())
