"""Shared helpers for the person-based effects in this folder (ntsc_mosh_seg.py, snapshot_trail.py).

The Hailo parts (camera reader, letterbox, YOLOv8 seg decoding, thresholds) come from
../panasonic/aw_seg8_stream.py, imported here as `seg`.
"""

import copy
import os
import re
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "panasonic"))

import cv2                                           # noqa: E402
import numpy as np                                   # noqa: E402

import aw_seg8_stream as seg                         # noqa: E402

sys.path.insert(0, os.path.join(HERE, "..", "source"))
import streaming                                     # noqa: E402  (stream-ready versions of the videos)

PERSON = 0         # COCO class id for "person"
SURE = seg.SCORE_THRESHOLD     # how sure the model must be of a person
LOWEST = 0.03                  # the same for other things can go down to this (see Live.wants_objects)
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


def fill_holes(mask, share):
    """Fill the holes in a 0/1 mask that are smaller than this share of it, in place. Bigger ones stay."""
    contours, tree = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    limit = cv2.countNonZero(mask) * share
    for i, contour in enumerate(contours):
        if tree[0][i][3] >= 0 and cv2.contourArea(contour) < limit:
            cv2.drawContours(mask, contours, i, 1, -1)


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
    plays at the same time on the Pi's audio output (ffplay, no window), delay seconds later. Both restart
    together at the end of the file, so they stay roughly in sync."""

    def __init__(self, path, width, height, audio=True, delay=0.0):
        self.path, self.size, self.audio, self.delay = path, (width, height), audio, delay
        self.started = False               # is there a picture yet?
        self.shown = None                  # the time of day of the first picture of this pass; None = not there yet
        self.began = 0.0                   # when this pass of the file started
        self.file = None                   # its stream-ready version, once there is one (black until then)
        self.lock = threading.Lock()       # for procs: [video, sound if it is on]
        self.frame = np.zeros((height, width, 3), dtype=np.uint8)
        self.procs = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        width, height = self.size
        frame_bytes = width * height * 3
        self.file = streaming.ensure(self.path, lambda text: print(text, flush=True))
        if self.file is None:
            print(f"Could not make the stream-ready version of {self.path}", flush=True)
            return
        while not self.stop.is_set():                  # one pass of the file per loop
            video = subprocess.Popen(
                ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-re", "-i", self.file,
                 "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}",
                 "-an", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                stdout=subprocess.PIPE)
            with self.lock:
                self.began, self.shown = time.monotonic(), None
                self.procs = [video]
                self._start_sound()
            if self.stop.is_set():                     # closed just before it started
                self.close()
            while not self.stop.is_set():
                data = video.stdout.read(frame_bytes)
                if len(data) < frame_bytes:
                    break                               # end of the file: start over
                self.frame = np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
                self.started = True
                self.shown = self.shown or time.time()
            with self.lock:
                for proc in self.procs:
                    proc.kill()                 # not terminate: ffmpeg would print errors about it
                    proc.wait()

    def _start_sound(self):
        """The sound, from where the picture is now."""
        if not self.audio or self.stop.is_set():
            return
        place = time.monotonic() - self.began - self.delay
        where = ["-ss", f"{place:.3f}"] if place > 0.05 else ["-af", f"adelay={max(0, round(-place * 1000))}:all=1"]
        self.procs.append(subprocess.Popen(["ffplay", "-nodisp", "-vn", "-autoexit", "-hide_banner", "-loglevel", "error",
                                            *where, self.file], stdin=subprocess.DEVNULL))

    def set_sound(self, audio, delay):
        """Sound on or off, or another delay, while the picture goes on."""
        with self.lock:
            if (audio, delay) == (self.audio, self.delay):
                return
            self.audio, self.delay = audio, delay
            for proc in self.procs[1:]:
                proc.kill()
                proc.wait()
            del self.procs[1:]
            self._start_sound()

    def get(self):
        return self.frame.copy()

    def close(self):
        self.stop.set()
        for proc in list(self.procs):
            proc.kill()


def start_ffmpeg(width, height, rtsp_url, keyint=30):
    """Raw BGR frames on stdin -> H.264 -> RTSP, timestamped as they arrive."""
    cmd = [
        "ffmpeg", "-loglevel", "error",
        "-use_wallclock_as_timestamps", "1",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-i", "-",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-preset", "ultrafast", "-tune", "zerolatency",
        "-b:v", "4M", "-g", str(keyint), "-fps_mode", "passthrough",
        # a full picture every second, also when the effect is slow: viewers can only start at one
        "-force_key_frames", "expr:gte(t,n_forced)",
        "-f", "rtsp", "-rtsp_transport", "tcp", rtsp_url,
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


RUN = os.path.join(os.path.dirname(HERE), "run")
PREVIEW_URL = "rtsp://127.0.0.1:8554/aw-preview"
PREVIEW_FPS = 10


# All of these use the same person outlines from the same Hailo model, and show on the same stream. So one running program
# can change from one to another without a restart (vis switch), and run a second one as a preview.
PERSON_EFFECTS = ("trail", "video-trail", "mosh-person", "body-swap", "blocked")
PERSON_URL = "rtsp://127.0.0.1:8554/aw-person"
PERSON_VIEW = "http://192.168.1.18:8889/aw-person"


def person_effect(name, preview=False):
    """(default settings, parse, make_effect) of a person effect. preview: for the second picture, so without sound."""
    if name == "trail":
        import snapshot_trail
        return snapshot_trail.DEFAULTS, snapshot_trail.parse_settings, snapshot_trail.make_effect
    if name == "video-trail":
        import video_trail
        return video_trail.DEFAULTS, video_trail.parse_settings, lambda s: video_trail.make_effect(s, preview)
    if name == "mosh-person":
        import ntsc_mosh_seg
        return ntsc_mosh_seg.DEFAULTS, ntsc_mosh_seg.parse_settings, ntsc_mosh_seg.make_effect
    if name == "body-swap":
        import body_swap
        return body_swap.DEFAULTS, body_swap.parse_settings, body_swap.make_effect
    if name == "blocked":
        import blocked
        return blocked.DEFAULTS, blocked.parse_settings, blocked.make_effect
    raise ValueError(f"'{name}' is not a person effect")


def parse_named(words, base, choices):
    """name=value words -> a changed copy of base, whose settings have CAPITAL names; a number stays the kind of number
    it was. choices: {NAME: allowed texts}. ValueError with a clear message on a wrong one."""
    changed = copy.copy(base)
    for word in words:
        name, _, value = word.partition("=")
        name = name.upper()
        if name not in vars(base) or not value:
            raise ValueError(f"Unknown setting '{word}'. Use name=value with one of: "
                             + " ".join(n.lower() for n in vars(base)))
        if name in choices and value not in choices[name]:
            raise ValueError(f"'{word}': use one of: " + " ".join(choices[name]))
        kind = type(getattr(base, name))
        try:
            setattr(changed, name, kind(float(value)) if kind is int else kind(value))
        except ValueError:
            raise ValueError(f"'{word}': {value} is not a number") from None
    return changed


class Live:
    """The effect that runs, with what can change meanwhile: its settings, the effect itself, and a preview next to it.
    vis writes name=value lines to two files:

      run/live.set      (vis set, vis switch)  change the running effect; with the line effect=<name> another effect of
                                               PERSON_EFFECTS takes over on the same stream
      run/live.preview  (vis preview ...)      run a second effect on the same camera picture and person outlines, shown
                                               only on /aw-preview. The line effect=<name> says which one; the file is
                                               removed when the preview ends

    name: the effect to start with. settings: a SimpleNamespace it reads on every frame; changed in place."""

    def __init__(self, name, settings):
        self.name, self.settings = name, copy.copy(settings)
        _, self.parse, make = person_effect(name)
        self.effect = make(self.settings)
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

    def effect_parts(self, name):
        """For the preview: the running effect starts there with the settings it has now."""
        base, parse, make = person_effect(name, preview=True)
        return (self.settings if name == self.name else base), parse, make

    def change(self, words):
        """Use the words of run/live.set. The dashboard and vis wait for the line this prints."""
        name = next((w[7:] for w in words if w.startswith("effect=")), self.name)
        rest = [w for w in words if not w.startswith("effect=")]
        if name == self.name:
            vars(self.settings).update(vars(self.parse(rest, self.settings)))
        else:
            base, parse, make = person_effect(name)
            settings = copy.copy(parse(rest, base))
            effect = make(settings)                     # from here on nothing can go wrong with the new one
            self.close_effect()
            self.name, self.settings, self.parse, self.effect = name, settings, parse, effect
        print("Changed:", " ".join(words), flush=True)

    def wants_objects(self):
        """How sure the model must be of things other than people. An effect that uses them has effect.wants_objects,
        a function that returns that (0..1); the lowest of the effect and the preview counts, at most SURE."""
        wishes = [getattr(self.effect, "wants_objects", None), self.preview and self.preview.wants_objects]
        return max(min([SURE] + [wish() for wish in wishes if wish]), LOWEST)

    def close_effect(self):
        close = getattr(self.effect, "close", None)
        if close:
            close()

    def step(self, item):
        """Called for every frame, before the effect. item = (frame, objects, geometry)."""
        try:
            words = self._changed("set")
            if words:
                self.change(words)
        except Exception as e:                          # noqa: BLE001 - the effect that runs goes on
            print(f"Ignored: {e}", flush=True)
        words = self._changed("preview")
        if words:
            if self.preview is None or self.preview.stopping.is_set() or not self.preview.is_alive():
                self.preview = _Preview(self.effect_parts, item[0].shape, self.files["ready"], after=self.preview)
            name = next((w[7:] for w in words if w.startswith("effect=")), self.name)
            self.preview.wanted = (name, [w for w in words if not w.startswith("effect=")])
            if self.preview.ident is None:
                self.preview.start()
        elif words == [] and self.preview is not None:
            self.preview.stop()                         # it finishes by itself; the effect doesn't wait for it
        if self.preview is not None:
            self.preview.give(item)

    def close(self):
        if self.preview is not None:
            self.preview.stop()
            self.preview.join(timeout=5)
        self.close_effect()


class _Preview(threading.Thread):
    """Runs a second effect on the newest frame, at most PREVIEW_FPS times a second. In its own thread, and a
    failure here never stops the effect itself. It can change to another effect without interrupting the stream."""

    def __init__(self, effect_parts, shape, ready, after=None):
        super().__init__(daemon=True)
        self.effect_parts, self.shape, self.ready, self.after = effect_parts, shape, ready, after
        self.wanted = None                 # (effect name, name=value words); replaced as a whole
        self.item = None
        self.wants_objects = None
        self.fresh = threading.Event()
        self.stopping = threading.Event()

    def give(self, item):
        self.item = item
        self.fresh.set()

    def stop(self):
        self.stopping.set()
        self.fresh.set()

    def run(self):
        if self.after is not None:
            self.after.join(timeout=5)             # the previous preview uses the same stream
            self.after = None
        os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)   # the effect on the projector goes first;
        effect = close = name = settings = seen = None                   # only this thread and its ffmpeg
        ffmpeg = start_ffmpeg(self.shape[1], self.shape[0], PREVIEW_URL, keyint=PREVIEW_FPS)
        count = 0
        try:
            while True:
                began = time.monotonic()
                self.fresh.wait()
                self.fresh.clear()
                if self.stopping.is_set():
                    break
                wanted = self.wanted
                if wanted is not seen:
                    seen = wanted
                    try:
                        base, parse, make = self.effect_parts(wanted[0])
                        new = parse(wanted[1], base)
                        if wanted[0] == name:
                            vars(settings).update(vars(new))
                            print("Preview changed:", " ".join(wanted[1]), flush=True)     # the dashboard waits for this
                        else:
                            if close:
                                close()
                            settings = copy.copy(new)
                            effect, name = make(settings), wanted[0]
                            close = getattr(effect, "close", None)
                            self.wants_objects = getattr(effect, "wants_objects", None)
                            print(f"Preview: {name}", flush=True)
                    except ValueError as e:
                        print(f"Ignored: {e}", flush=True)
                if effect is None:
                    continue
                ffmpeg.stdin.write(effect(*self.item).tobytes())
                count += 1
                if count == PREVIEW_FPS:             # about a second in: the stream is there to look at
                    open(self.ready, "w").close()
                self.stopping.wait(max(0.0, 1 / PREVIEW_FPS - (time.monotonic() - began)))
        except Exception as e:
            print(f"Preview stopped: {e}", flush=True)
        finally:
            self.wants_objects = None
            if os.path.exists(self.ready):
                os.remove(self.ready)
            if close:
                close()
            try:
                stop_ffmpeg(ffmpeg)
            except Exception:
                ffmpeg.kill()


SOURCE_URL = "rtsp://127.0.0.1:8554/aw-source"
SOURCE_ON = os.path.join(RUN, "source.what")     # vis writes it while the Source box plays a YouTube stream or a video


class SourceStream:
    """The Source box's picture (/aw-source), read in the background, so that an effect can lie over it.
    No Hailo looks at it: the person still comes from the camera. get() -> a copy of the newest frame, or None while
    no source plays (or it has not started yet)."""

    def __init__(self, width, height):
        self.size, self.frame, self.proc, self.stopped = (width, height), None, None, False
        threading.Thread(target=self._run, daemon=True).start()

    def get(self):
        frame = self.frame
        return None if frame is None else frame.copy()

    def _run(self):
        width, height = self.size
        size = width * height * 3
        while not self.stopped:
            if not os.path.exists(SOURCE_ON):
                self.frame = None
                time.sleep(1)
                continue
            self.proc = subprocess.Popen(
                ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-rtsp_transport", "tcp",
                 "-fflags", "nobuffer", "-flags", "low_delay", "-i", SOURCE_URL,
                 "-vf", f"scale={width}:{height}", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            while not self.stopped and os.path.exists(SOURCE_ON):
                data = self.proc.stdout.read(size)
                if len(data) < size:
                    break
                self.frame = np.frombuffer(data, np.uint8).reshape(height, width, 3)
            self.frame = None
            self.proc.kill()
            self.proc.wait()
            if not self.stopped:
                time.sleep(1)

    def close(self):
        self.stopped = True
        if self.proc is not None:
            self.proc.kill()


def stop_ffmpeg(proc):
    try:
        proc.stdin.close()
    except BrokenPipeError:
        pass
    proc.wait(timeout=5)


def _detector(hailo, camera, model_size, ready, stop, live):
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
            seg.SCORE_THRESHOLD = live.wants_objects()
            objects = [o for o in seg.detect_objects(result.result(), model_size) if o[0] != PERSON or o[1] >= SURE]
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


def run_person_effect(name, settings):
    """Camera -> Hailo person outlines -> the effect -> /aw-person.

    name: which of PERSON_EFFECTS to start with; settings: its settings. Both can change while it runs (Live).
    An effect is a function effect(frame, objects, (scale, pad_x, pad_y)) that returns the picture to show.
    Prints the frame rate every 150 frames. Stops cleanly on Ctrl+C.

    Two stages run at the same time on different frames:
      detector thread  camera, Hailo, turning its output into outlines   (frame N+1)
      main thread      the effect                                        (frame N)
    Karaoke and the VHS look are not here: they are separate steps on the finished stream
    (../karaoke/karaoke_stream.py, vhs.py).
    """
    import queue
    from picamera2.devices import Hailo

    camera = seg.LatestFrame(seg.SOURCE)
    frame = camera.get()
    height, width = frame.shape[:2]
    live = Live(name, settings)
    ffmpeg = start_ffmpeg(width, height, PERSON_URL)
    count, start = 0, time.monotonic()
    ready = queue.Queue(maxsize=1)
    stop = threading.Event()

    with Hailo(seg.MODEL) as hailo:
        model_size = hailo.get_input_shape()[0]
        detector = threading.Thread(target=_detector, args=(hailo, camera, model_size, ready, stop, live),
                                    daemon=True)
        detector.start()
        print(f"{name}: watch at {PERSON_VIEW}  (Ctrl+C to stop)", flush=True)
        # Load the other effects' code now, so that changing to one doesn't hold up the picture.
        threading.Thread(target=lambda: [person_effect(n) for n in PERSON_EFFECTS], daemon=True).start()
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
                live.step(item)
                ffmpeg.stdin.write(live.effect(frame, objects, geometry).tobytes())

                count += 1
                if count == 150:
                    print(f"{count / (time.monotonic() - start):.1f} fps", flush=True)
                    count, start = 0, time.monotonic()
        except (KeyboardInterrupt, BrokenPipeError):
            pass
        finally:
            stop.set()
            live.close()
            detector.join(timeout=5)       # finishes its Hailo frame before the device closes
            camera.stop()
            stop_ffmpeg(ffmpeg)
