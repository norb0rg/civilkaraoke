"""Stream-ready versions of the videos in ~/Videos, kept in ~/Videos/streaming. The originals are never changed.
Both keep the video's own shape (nothing cropped or stretched); see docs/stage-plan.md.

  <name>.mp4       at most 704x440: H.264 without B-frames (browsers' WebRTC can't play them), a key picture every second,
                   at most 30 pictures a second, AAC sound. The Source box sends it to /aw-source as it is, with no decoding or
                   encoding (about 1 % CPU): the dashboard preview and the sound use it.
  <name>.hevc      at most 1280x800 (the projector's own size), a width that is a multiple of 128: HEVC as a bare stream (no container, so the stage can loop
                   it endlessly as one stream), no sound. The stage plays it on the projector; the Pi 5 decodes HEVC in
                   hardware (about 0.5 % CPU).

Videos always play from these, never from the original: a video without them waits until ensure() has made them
(a few minutes for a song-length 1080p video).

Make the missing ones (also after adding a video):   ~/vision/.venv/bin/python ~/vision/source/streaming.py
Light on imports: used by source.py and by fx/fxlib.py.
"""

import os
import subprocess
import sys
import time

VIDEOS = os.path.expanduser("~/Videos")
FOLDER = os.path.join(VIDEOS, "streaming")
PREVIEW_BOX = (704, 440)       # the 16:10 shape of the projector, small
STAGE_BOX = (1280, 800)        # the projector's own picture


def path_for(original, kind="preview"):
    """Where a stream-ready version of a video in ~/Videos is (or would be). kind: "preview" or "stage"."""
    stem = os.path.splitext(os.path.basename(original))[0]
    return os.path.join(FOLDER, stem + (".hevc" if kind == "stage" else ".mp4"))


def _fresh(path, original):
    return os.path.exists(path) and os.path.getmtime(path) >= os.path.getmtime(original)


def ready_version(original, kind="preview"):
    """A stream-ready version if there is one and it is newer than the original, else None."""
    path = path_for(original, kind)
    return path if _fresh(path, original) else None


def is_ready(path):
    """Can this file be sent as it is: H.264 without B-frames?"""
    found = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=codec_name,has_b_frames", "-of", "csv=p=0", path], capture_output=True, text=True)
    return found.stdout.strip().split(",")[:2] == ["h264", "0"]


def fit(box):
    """Scale filter: the whole picture inside box, its own shape, never made bigger, even sizes."""
    w, h = box
    return (f"scale='min({w},iw)':'min({h},ih)':force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,"
            "setsar=1,format=yuv420p")


def stage_size(original):
    """The stage version's size: inside STAGE_BOX, its own shape, never bigger than the original, and a width that is a
    multiple of 128: the Pi's HEVC decoder stores pictures in strips 128 pixels wide, and a part-filled last strip shows
    as a green bar on the graphics chip."""
    found = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:stream_side_data=rotation",
                            "-of", "csv=p=0", original], capture_output=True, text=True)
    w, h = (int(v) for v in found.stdout.split(",")[:2])
    k = min(STAGE_BOX[0] / w, STAGE_BOX[1] / h, 1)
    width = max(128, int(w * k) // 128 * 128)
    return width, round(width * h / w / 2) * 2


def _encode(original, kind):
    target = path_for(original, kind)
    part = target + ".part"
    if kind == "stage":
        width, height = stage_size(original)
        scale = f"scale={width}:{height}:flags=lanczos,setsar=1,format=yuv420p"
        codec = ["-map", "0:v:0", "-an", "-vf", scale, "-fpsmax", "30", "-c:v", "libx265", "-preset", "fast",
                 "-crf", "20", "-x265-params", "log-level=error", "-f", "hevc"]
    else:
        codec = ["-map", "0:v:0", "-map", "0:a:0?", "-vf", fit(PREVIEW_BOX), "-fpsmax", "30", "-c:v", "libx264",
                 "-preset", "slow", "-profile:v", "baseline", "-g", "30", "-crf", "18", "-maxrate", "4M", "-bufsize", "8M",
                 "-c:a", "aac", "-b:a", "192k"]
    done = subprocess.run(["nice", "-n", "19", "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", original,
                           *codec, *([] if kind == "stage" else ["-movflags", "+faststart", "-f", "mp4"]), part])
    if done.returncode:
        if os.path.exists(part):
            os.remove(part)
        return False
    os.replace(part, target)
    return True


def make(original):
    """Make the missing stream-ready versions (at low priority). Returns True when both are there."""
    os.makedirs(FOLDER, exist_ok=True)
    return all(ready_version(original, kind) or _encode(original, kind) for kind in ("preview", "stage"))


def ensure(original, say=print):
    """The stream-ready version, made first if there is none (or waited for, if another program is making it). None if that failed."""
    while True:
        ready = ready_version(original)
        if ready and ready_version(original, "stage"):
            return ready
        parts = [path_for(original, kind) + ".part" for kind in ("preview", "stage")]
        busy = lambda: any(os.path.exists(p) and time.time() - os.path.getmtime(p) < 30 for p in parts)
        if busy():                                                               # being made right now
            say(f"Waiting for the stream-ready version of {os.path.basename(original)} …")
            while busy():
                time.sleep(2)
            continue
        say(f"Making the stream-ready version of {os.path.basename(original)} (once; it plays when that is done) …")
        if not make(original):
            return None


def videos():
    return sorted(os.path.join(VIDEOS, f) for f in os.listdir(VIDEOS)
                  if os.path.isfile(os.path.join(VIDEOS, f)) and not f.startswith("."))


def main():
    wanted = [v for v in videos() if not (ready_version(v) and ready_version(v, "stage"))]
    for original in wanted:
        print(f"Making {os.path.basename(path_for(original))} …", flush=True)
        print("  done" if make(original) else "  FAILED", flush=True)
    names = {os.path.basename(path_for(v, kind)) for v in videos() for kind in ("preview", "stage")}
    for f in os.listdir(FOLDER) if os.path.isdir(FOLDER) else []:   # versions of videos that are gone
        if f.endswith((".mp4", ".hevc")) and f not in names:
            os.remove(os.path.join(FOLDER, f))
            print(f"Removed {f}: its original is gone", flush=True)
    if not wanted:
        print("All videos have a stream-ready version.")


if __name__ == "__main__":
    sys.exit(main())
