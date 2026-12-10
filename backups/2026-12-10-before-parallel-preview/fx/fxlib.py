"""Shared helpers for the person-based effects in this folder (ntsc_mosh_seg.py, snapshot_trail.py).

The Hailo parts (camera reader, letterbox, YOLOv8 seg decoding, thresholds) come from
../panasonic/aw_seg8_stream.py, imported here as `seg`.
"""

import os
import re
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "panasonic"))

import cv2                                           # noqa: E402
import numpy as np                                   # noqa: E402

import aw_seg8_stream as seg                         # noqa: E402

PERSON = 0         # COCO class id for "person"
NTSC_LIVE = os.path.join(HERE, "ntsc-live", "target", "release", "ntsc-live")
PRESETS = os.path.join(HERE, "presets")


def person_mask(objects, scale, pad_x, pad_y, width, height, grow=6):
    """All people in the frame as one 0/1 uint8 mask, grown by `grow` pixels."""
    mask = np.zeros((height, width), dtype=np.uint8)
    for class_id, _score, (x0, y0, x1, y1), model_mask in objects:
        if class_id != PERSON:
            continue
        box = ((x0 - pad_x) / scale, (y0 - pad_y) / scale,
               (x1 - pad_x) / scale, (y1 - pad_y) / scale)
        mask |= seg.object_mask(model_mask, box, scale, pad_x, pad_y, width, height).astype(np.uint8)
    if grow > 0:
        mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * grow + 1,) * 2))
    return mask


def mask_roi(mask, pad):
    """(rows, cols) slices of the box around the mask's pixels, grown by pad and kept inside the frame."""
    x, y, w, h = cv2.boundingRect(mask)
    height, width = mask.shape[:2]
    return (slice(max(y - pad, 0), min(y + h + pad, height)),
            slice(max(x - pad, 0), min(x + w + pad, width)))


def blend(dst, src, weight):
    """dst = src * weight + dst * (1 - weight), in place. dst/src uint8 images of the same size,
    weight a float32 0..1 map of that size (one value per pixel). OpenCV, multi-threaded."""
    dst[:] = cv2.blendLinear(src, dst, weight, 1.0 - weight)


def feather(mask, size=9):
    """0/1 mask -> soft 0..1 float mask with a blurred edge (size: odd number of pixels)."""
    soft = mask.astype(np.float32)
    return cv2.GaussianBlur(soft, (size, size), 0) if size > 1 else soft


class Ntsc:
    """ntsc-live (ntsc-rs) as a frame-by-frame filter, used by vhs.py. preset=None means no effect.

    ntsc(frame) waits for the result. push(frame) + pull() let ntsc-rs work on one frame while
    Python prepares the next: push a frame, do other work, then pull its result."""

    def __init__(self, width, height, preset):
        self.proc = None
        self.could_do = None               # latest "could do N fps" from ntsc-live, for the status line
        if preset:
            self.proc = subprocess.Popen([NTSC_LIVE, str(width), str(height), preset],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, text=False)
            threading.Thread(target=self._read_status, daemon=True).start()

    def _read_status(self):
        """Keep ntsc-live's speed reports out of the terminal; pass its other messages through."""
        for raw in self.proc.stderr:
            line = raw.decode(errors="replace").rstrip()
            found = re.search(r"could do (\d+) fps", line)
            if found:
                self.could_do = int(found.group(1))
            elif line:
                print(line, flush=True)

    def push(self, bgr):
        """Hand a frame to ntsc-rs; it starts working on it right away."""
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        self.shape = rgb.shape
        self.proc.stdin.write(rgb.tobytes())
        self.proc.stdin.flush()

    def pull(self):
        """The result of the frame pushed last (waits until it is ready)."""
        size = self.shape[0] * self.shape[1] * self.shape[2]
        out = self.proc.stdout.read(size)
        if len(out) != size:
            raise BrokenPipeError("ntsc-live stopped")
        return cv2.cvtColor(np.frombuffer(out, np.uint8).reshape(self.shape), cv2.COLOR_RGB2BGR)

    def __call__(self, bgr):
        if not self.proc:
            return bgr
        self.push(bgr)
        return self.pull()

    def close(self):
        if self.proc:
            try:
                self.proc.stdin.close()
            except BrokenPipeError:
                pass
            self.proc.wait(timeout=5)


class VideoLoop:
    """A video file as a looping background: ffmpeg decodes it in real time, scaled and cropped to
    fill width x height, and a thread keeps only the newest frame (get()). With audio=True the sound
    plays at the same time on the Pi's audio output (ffplay, no window). Both restart together at
    the end of the file, so they stay roughly in sync."""

    def __init__(self, path, width, height, audio=True):
        import threading
        self.path, self.size, self.audio = path, (width, height), audio
        self.frame = np.zeros((height, width, 3), dtype=np.uint8)
        self.procs = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        width, height = self.size
        frame_bytes = width * height * 3
        while not self.stop.is_set():                  # one pass of the file per loop
            video = subprocess.Popen(
                ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-re", "-i", self.path,
                 "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}",
                 "-an", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                stdout=subprocess.PIPE)
            procs = [video]
            if self.audio:
                procs.append(subprocess.Popen(
                    ["ffplay", "-nodisp", "-autoexit", "-hide_banner", "-loglevel", "error", self.path],
                    stdin=subprocess.DEVNULL))
            self.procs = procs
            while not self.stop.is_set():
                data = video.stdout.read(frame_bytes)
                if len(data) < frame_bytes:
                    break                               # end of the file: start over
                self.frame = np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
            for proc in procs:
                proc.terminate()
                proc.wait()

    def get(self):
        return self.frame.copy()

    def close(self):
        self.stop.set()
        for proc in self.procs:
            proc.terminate()


def start_ffmpeg(width, height, rtsp_url, keyint=30):
    """Raw BGR frames on stdin -> H.264 -> RTSP, timestamped as they arrive."""
    cmd = [
        "ffmpeg", "-loglevel", "error",
        "-use_wallclock_as_timestamps", "1",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-preset", "ultrafast", "-tune", "zerolatency",
        "-b:v", "4M", "-g", str(keyint), "-fps_mode", "passthrough",
        "-f", "rtsp", "-rtsp_transport", "tcp", rtsp_url,
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


RUN = os.path.join(os.path.dirname(HERE), "run")
PREVIEW_URL = "rtsp://127.0.0.1:8554/aw-preview"
PREVIEW_FPS = 10


class Live:
    """Settings that change while an effect runs. vis writes name=value lines to two files:

      run/live.set      (vis set ...)      change the running effect
      run/live.preview  (vis preview ...)  show the changes in a second picture only (/aw-preview), leaving the
                                           effect itself alone; the file is removed when the preview ends

    settings: a SimpleNamespace the effect reads on every frame; changed in place.
    parse(words, base): a changed copy of base, or ValueError.
    make_effect(settings): a second effect, for the preview."""

    def __init__(self, settings, parse, make_effect):
        self.settings, self.parse, self.make_effect = settings, parse, make_effect
        self.files = {name: os.path.join(RUN, f"live.{name}") for name in ("set", "preview", "ready")}
        self.seen = {name: self._stamp(name) for name in ("set", "preview")}    # ignore what is there already
        self.preview = None

    def _stamp(self, name):
        try:
            return os.stat(self.files[name]).st_mtime_ns
        except FileNotFoundError:
            return None

    def _changed(self, name):
        """The new words if the file was written since last time, [] if it was removed, else None."""
        stamp = self._stamp(name)
        if stamp == self.seen[name]:
            return None
        self.seen[name] = stamp
        try:
            with open(self.files[name]) as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def step(self, item):
        """Called for every frame, before the effect. item = (frame, objects, geometry)."""
        try:
            words = self._changed("set")
            if words:
                vars(self.settings).update(vars(self.parse(words, self.settings)))
                print("Changed:", " ".join(words), flush=True)
            words = self._changed("preview")
            if words:
                wanted = self.parse(words, self.settings)
                if self.preview is None or not self.preview.is_alive():
                    self.preview = _Preview(self.make_effect, item[0].shape, self.files["ready"])
                self.preview.wanted = wanted
            elif words == []:
                self.close()
        except ValueError as e:
            print(f"Ignored: {e}", flush=True)
        if self.preview is not None:
            self.preview.give(item)

    def close(self):
        if self.preview is not None:
            self.preview.stop()
            self.preview = None


class _Preview(threading.Thread):
    """Runs a second copy of the effect on the newest frame, at most PREVIEW_FPS times a second. In its own
    thread, and a failure here never stops the effect itself."""

    def __init__(self, make_effect, shape, ready):
        super().__init__(daemon=True)
        self.make_effect, self.shape, self.ready = make_effect, shape, ready
        self.wanted = None
        self.item = None
        self.fresh = threading.Event()
        self.stopping = threading.Event()

    def give(self, item):
        if self.wanted is not None and not self.is_alive() and not self.stopping.is_set() and self.ident is None:
            self.start()
        self.item = item
        self.fresh.set()

    def stop(self):
        self.stopping.set()
        self.fresh.set()
        if self.ident is not None:
            self.join(timeout=5)

    def run(self):
        import copy
        import time
        settings = copy.copy(self.wanted)
        effect = self.make_effect(settings)
        ffmpeg = start_ffmpeg(self.shape[1], self.shape[0], PREVIEW_URL, keyint=PREVIEW_FPS)
        count = 0
        try:
            while True:
                began = time.monotonic()
                self.fresh.wait()
                self.fresh.clear()
                if self.stopping.is_set():
                    break
                vars(settings).update(vars(self.wanted))
                ffmpeg.stdin.write(effect(*self.item).tobytes())
                count += 1
                if count == PREVIEW_FPS:             # about a second in: the stream is there to look at
                    open(self.ready, "w").close()
                self.stopping.wait(max(0.0, 1 / PREVIEW_FPS - (time.monotonic() - began)))
        except Exception as e:
            print(f"Preview stopped: {e}", flush=True)
        finally:
            if os.path.exists(self.ready):
                os.remove(self.ready)
            if hasattr(effect, "close"):
                effect.close()
            try:
                stop_ffmpeg(ffmpeg)
            except Exception:
                ffmpeg.kill()


def stop_ffmpeg(proc):
    try:
        proc.stdin.close()
    except BrokenPipeError:
        pass
    proc.wait(timeout=5)


def _detector(hailo, camera, model_size, ready, stop):
    """Detector thread: camera -> Hailo -> person outlines, handed to the main thread via `ready`.

    Two frames are in flight on the Hailo (it works on frame N+1 while this thread decodes N).
    `ready` holds one item; when the main thread is busy this thread waits, and the camera
    reader meanwhile keeps only the newest frame, so no delay builds up. An exception is
    passed on through `ready` so the main thread can stop with the real error.
    """
    import queue

    pending = None
    try:
        frame = camera.get()
        image, *geometry = seg.letterbox(frame, model_size)
        pending = (frame, geometry, hailo.run_async(image))
        while not stop.is_set():
            next_frame = camera.get()
            image, *next_geometry = seg.letterbox(next_frame, model_size)
            next_pending = (next_frame, next_geometry, hailo.run_async(image))

            frame, geometry, result = pending
            pending = next_pending
            objects = seg.detect_objects(result.result(), model_size)
            item = (frame, objects, tuple(geometry))
            while not stop.is_set():
                try:
                    ready.put(item, timeout=0.2)
                    break
                except queue.Full:
                    pass
    except Exception as error:                # noqa: BLE001 - handed to the main thread
        ready.put(error)
    finally:
        # Let the frame still on the Hailo finish before the device is closed.
        if pending is not None:
            try:
                pending[-1].result(timeout=2)
            except Exception:
                pass


def run_person_effect(effect, rtsp_url, message, live=None):
    """Camera -> Hailo person outlines -> effect(frame, objects, geometry) -> stream.

    effect(frame, objects, (scale, pad_x, pad_y)) returns the picture to show.
    live (optional): a Live, for settings that change while it runs.
    Prints the frame rate every 150 frames. Stops cleanly on Ctrl+C.

    Two stages run at the same time on different frames:
      detector thread  camera, Hailo, turning its output into outlines   (frame N+1)
      main thread      the effect                                        (frame N)
    Karaoke and the VHS look are not here: they are separate steps on the finished stream
    (../karaoke/karaoke_stream.py, vhs.py).
    """
    import queue
    import time
    from picamera2.devices import Hailo

    camera = seg.LatestFrame(seg.SOURCE)
    frame = camera.get()
    height, width = frame.shape[:2]
    ffmpeg = start_ffmpeg(width, height, rtsp_url)
    count, start = 0, time.monotonic()
    ready = queue.Queue(maxsize=1)
    stop = threading.Event()

    with Hailo(seg.MODEL) as hailo:
        model_size = hailo.get_input_shape()[0]
        detector = threading.Thread(target=_detector, args=(hailo, camera, model_size, ready, stop),
                                    daemon=True)
        detector.start()
        print(message, flush=True)
        try:
            while True:
                try:
                    item = ready.get(timeout=0.5)
                except queue.Empty:
                    if not detector.is_alive():
                        raise RuntimeError("detector thread stopped") from None
                    continue
                if isinstance(item, Exception):
                    raise item
                frame, objects, geometry = item
                if live is not None:
                    live.step(item)
                ffmpeg.stdin.write(effect(frame, objects, geometry).tobytes())

                count += 1
                if count == 150:
                    print(f"{count / (time.monotonic() - start):.1f} fps", flush=True)
                    count, start = 0, time.monotonic()
        except (KeyboardInterrupt, BrokenPipeError):
            pass
        finally:
            stop.set()
            if live is not None:
                live.close()
            detector.join(timeout=5)       # finishes its Hailo frame before the device closes
            camera.stop()
            stop_ffmpeg(ffmpeg)
