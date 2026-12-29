#!/usr/bin/env python3
"""
Stage: the projector window while the Source box plays a video (docs/stage-plan.md).

  bottom: the video in its own shape, as sharp as the projector shows (1280x800): the .hevc stream-ready version, a bare
          HEVC stream that loops endlessly, decoded by the Pi 5's HEVC hardware straight into the graphics chip.
          Or a stream (a YouTube Source, rtsp://…), which is decoded in software.
  top:    the camera layer, 4:3, the full height, centred: an effect's stream. A layer stream (twice as wide: the picture,
          and beside it how much it covers, as grey) is unpacked on the graphics chip and laid over the video; an ordinary
          picture covers its 4:3 area.

Two GStreamer pipelines:
  show:   the video -> glvideomixer (graphics chip) <- appsrc of the layer;  -> full screen on the projector
  layer:  rtsp /aw-<effect> -> H.264 -> appsink -> the show's appsrc   (on its own, so it can come and go and be started
          again when it breaks off, without stopping the picture)
The hardware decoder only hands its pictures to the graphics chip within one pipeline, so the video is part of the show:
another video builds the show anew (a moment of black).

Layouts (run/stage.layout): "full" = the video whole in its own shape, as wide as the projector, the 4:3 camera layer
in the middle; "camera" = a 4:3 picture (the camera's shape), the video filling it (cut at the sides).
The window draws straight from the graphics chip; it is called vis-stage, and a desktop rule makes it full screen
(~/.config/labwc/rc.xml).

What it shows is read from run/stage.video, run/stage.layer and run/stage.layout (vis writes them), checked every second.  Run by vis;
by hand:  WAYLAND_DISPLAY=wayland-0 ~/vision/.venv/bin/python ~/vision/stage/stage.py
"""

import json
import os
import subprocess
import sys
import time

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(os.path.dirname(HERE), "run")
VIDEO_FILE = os.path.join(RUN, "stage.video")    # a file (….hevc) or rtsp://…, or missing: black
LAYER_FILE = os.path.join(RUN, "stage.layer")    # rtsp://… of the effect, or missing: nothing on top
LAYOUT_FILE = os.path.join(RUN, "stage.layout")  # "full" (default) or "camera"
CHIMERA_FILE = os.path.join(RUN, "stage.chimera")  # rtsp://… of Chimera (drawn on black) while a Source video plays, or missing
CONTROL = os.path.join(RUN, "source.control")
STILL = os.path.join(RUN, "stage.still.png")        # the last picture, frozen on top while the show is built anew
HOLD = 2.0                                       # seconds    # pause, play or restart a saved video (vis source pause|play|restart)
WIDTH, HEIGHT = 1280, 800                        # the projector's own picture
CAMERA = (round(HEIGHT * 4 / 3), HEIGHT)         # the camera layer: 4:3 (NTSC pixels are not square), the full height
UNPACK = open(os.path.join(HERE, "unpack.frag")).read()
OPAQUE = UNPACK.replace("texture2D(tex, vec2(0.5 + v_texcoord.x * 0.5, v_texcoord.y)).g", "1.0") \
               .replace("vec2(v_texcoord.x * 0.5, v_texcoord.y)", "v_texcoord")

# Chimera over a Source video: drawn on black, laid on like light: black is see-through, bright covers (alpha = the brightest
# of red, green and blue; the picture counts as already multiplied by it, so shown = chimera + (1 - alpha) * below).
GLOW = OPAQUE.replace("float alpha = 1.0;", "float alpha = max(color.r, max(color.g, color.b));")
assert GLOW != OPAQUE

GLib.set_prgname("vis-stage")                    # the window's app id: the desktop makes it full screen
Gst.init(None)


def read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def probe(path):
    """(width, height, frame rate as GStreamer caps want it: "25/1") of a video file or stream. A stream that has only just
    started can say 0x0 (no picture yet): asked again a few times, else 16:9."""
    for _ in range(5):
        try:
            found = subprocess.run(["ffprobe", "-v", "error", "-rtsp_transport", "tcp", "-select_streams", "v:0", "-show_entries",
                                    "stream=width,height,r_frame_rate", "-of", "json", path], capture_output=True, text=True, timeout=15)
            v = json.loads(found.stdout)["streams"][0]
            if v.get("width") and v.get("height"):
                rate = v.get("r_frame_rate") or "30/1"
                return v["width"], v["height"], rate if not rate.startswith("0/") else "30/1"
        except (ValueError, KeyError, IndexError, subprocess.TimeoutExpired):
            pass
        time.sleep(1)
    return 16, 9, "30/1"


def geometry(layout, video_size):
    """(canvas size, video's place, camera layer's place); a place is (x, y, width, height)."""
    if layout == "camera":                                  # a 4:3 picture, the video covering it
        canvas = CAMERA
        vw, vh = video_size
        k = max(canvas[0] / vw, canvas[1] / vh)
        w, h = round(vw * k), round(vh * k)
        return canvas, ((canvas[0] - w) // 2, (canvas[1] - h) // 2, w, h), (0, 0, *canvas)
    w, h = CAMERA                                           # the projector's shape, the video whole
    vw, vh = video_size
    k = min(WIDTH / vw, HEIGHT / vh)
    return (WIDTH, HEIGHT), ((WIDTH - round(vw * k)) // 2, (HEIGHT - round(vh * k)) // 2, round(vw * k), round(vh * k)), \
        ((WIDTH - w) // 2, 0, w, h)


def video_branch(what, rate):
    """The part of the show that plays the video, ending in the mixer's first input."""
    if not what:
        return ""
    if what.startswith("rtsp://"):
        # the stream may also carry the sound (Sound from: this computer): it goes nowhere here, else it stops the show
        return (f'rtspsrc name=vsrc location="{what}" latency=0 protocols=tcp ! application/x-rtp,media=video ! rtph264depay '
                "! h264parse ! avdec_h264 ! glupload ! glcolorconvert ! queue max-size-buffers=2 ! mix.sink_0 "
                "vsrc. ! application/x-rtp,media=audio ! fakesink sync=false async=false ")
    # multifilesrc with loop: the same file again and again, one endless stream for the parser (a bare stream has no
    # container that would end).
    return ("multifilesrc name=file loop=true "
            f'caps="video/x-h265,stream-format=byte-stream,framerate={rate}" ! h265parse ! v4l2slh265dec '
            "! glupload ! glcolorconvert ! queue name=vq max-size-buffers=2 ! mix.sink_0 ")


class Layer:
    """A stream on top (the effect's, or Chimera's), received in a pipeline of its own; every picture goes to the show's
    appsrc of that name."""

    def __init__(self, stage, name="layer"):
        self.stage, self.name, self.pipe, self.what, self.caps, self.retry = stage, name, None, "", None, 0
        self.pad = "sink_1" if name == "layer" else "sink_2"   # its input on the mixer
        self.shown = False

    def set(self, what):
        if what == self.what and (self.pipe or time.monotonic() < self.retry):
            return
        self.stop()
        self.what = what
        if not what:
            return
        self.pipe = Gst.parse_launch(
            f'rtspsrc location="{what}" latency=0 protocols=tcp ! rtph264depay ! h264parse ! avdec_h264 '
            "! appsink name=out emit-signals=true sync=false max-buffers=1 drop=true")
        self.pipe.get_by_name("out").connect("new-sample", self.sample)
        bus = self.pipe.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self.message)
        self.pipe.set_state(Gst.State.PLAYING)
        print(f"{self.name}: {what}", flush=True)

    def stop(self):
        if self.pipe is not None:
            self.pipe.get_bus().remove_signal_watch()
            self.pipe.set_state(Gst.State.NULL)
            self.pipe = None
        self.what, self.caps = "", None
        self.show_it(False)                        # the mixer would keep showing the last picture it got

    def show_it(self, on):
        """Make the mixer's input for this layer visible or not (alpha 1 or 0)."""
        self.shown = on
        mixer = self.stage.show.get_by_name("mix") if self.stage.show is not None else None
        pad = mixer.get_static_pad(self.pad) if mixer is not None else None
        if pad is not None:
            pad.set_property("alpha", 1.0 if on else 0.0)
        return False

    def sample(self, sink):
        sample = sink.emit("pull-sample")
        src = self.stage.layer_src if self.name == "layer" else self.stage.chimera_src
        if src is None:
            return Gst.FlowReturn.OK
        caps = sample.get_caps()
        if caps != self.caps:                      # the first picture, another size, or a new show
            self.caps = caps
            src.set_property("caps", caps)
            if self.name == "layer":
                GLib.idle_add(self.stage.layer_caps, caps)
        if not self.shown:
            self.shown = True
            GLib.idle_add(self.show_it, True)
        buf = sample.get_buffer().copy()
        buf.pts = buf.dts = Gst.CLOCK_TIME_NONE          # the show stamps it as it arrives (live)
        src.emit("push-buffer", buf)
        return Gst.FlowReturn.OK

    def message(self, bus, msg):
        if msg.type in (Gst.MessageType.ERROR, Gst.MessageType.EOS):
            why = msg.parse_error()[0].message if msg.type == Gst.MessageType.ERROR else "ended"
            GLib.idle_add(self.again, why)

    def again(self, why):
        print(f"{self.name}: {why}; trying again", flush=True)
        what = self.what
        self.stop()
        self.what, self.retry = what, time.monotonic() + 2
        return False


class Stage:
    def __init__(self):
        self.show, self.video, self.layout, self.layer_src, self.chimera_src, self.retry = None, None, None, None, None, 0
        self.layer, self.chimera = Layer(self), Layer(self, "chimera")
        # A black full-screen window that stays behind the show: when the show is built anew (another video, layout or
        # restart) its window closes and opens again, and the desktop would flash in between. One picture a second.
        # It shows the last picture of the show (a screenshot taken just before), so the switch looks like a short pause.
        self.backstop = Gst.parse_launch("appsrc name=still format=time ! videoconvert ! glimagesink sync=false force-aspect-ratio=false")
        self.still = self.backstop.get_by_name("still")
        self.backstop.set_state(Gst.State.PLAYING)
        self.hold(black=True)
        self.blocked, self.paused_at, self.control_seen = None, 0, 0.0
        GLib.timeout_add(1000, self.follow)
        GLib.timeout_add(200, self.follow_control)
        self.follow()

    def hold(self, black=False):
        """black: the window behind the show is black. Otherwise: the picture as it is now, frozen in a window on top
        (hold.py) for HOLD seconds, while the show is built anew under it; returns when that is on screen."""
        if black:
            self.still.set_property("caps", Gst.Caps.from_string(f"video/x-raw,format=RGB,width={WIDTH},height={HEIGHT},framerate=0/1"))
            self.still.emit("push-buffer", Gst.Buffer.new_wrapped(bytes(WIDTH * HEIGHT * 3)))
            return
        try:
            subprocess.run(["grim", "-t", "png", "-l", "0", STILL], timeout=2, check=True)
            held = subprocess.Popen([sys.executable, os.path.join(HERE, "hold.py"), STILL, str(HOLD)], stdout=subprocess.PIPE, text=True)
            ready = GLib.get_monotonic_time() + 1_500_000
            os.set_blocking(held.stdout.fileno(), False)
            while GLib.get_monotonic_time() < ready and "ready" not in (held.stdout.readline() or ""):
                time.sleep(0.02)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"hold: {e}", flush=True)

    def build(self, video, layout):
        """The show with this video (or none: black under the layer), in this layout."""
        if self.show is not None:
            self.hold()
        self.stop_show()
        width, height, rate = probe(video) if video else (16, 9, "30/1")
        (cw, ch), (vx, vy, vw, vh), (lx, ly, lw, lh) = geometry(layout, (width, height))
        self.show = Gst.parse_launch(
            f"glvideomixer name=mix background=black latency=40000000 "
            f"sink_0::xpos={vx} sink_0::ypos={vy} sink_0::width={vw} sink_0::height={vh} sink_0::zorder=0 "
            f"sink_1::zorder=1 sink_1::xpos={lx} sink_1::ypos={ly} sink_1::width={lw} sink_1::height={lh} "
            "sink_1::blend-function-src-rgb=one sink_1::blend-function-dst-rgb=one-minus-src-alpha "
            f"sink_2::zorder=2 sink_2::xpos=0 sink_2::ypos=0 sink_2::width={cw} sink_2::height={ch} "
            "sink_2::blend-function-src-rgb=one sink_2::blend-function-dst-rgb=one-minus-src-alpha "
            f"! video/x-raw(memory:GLMemory),width={cw},height={ch},framerate=30/1 "
            "! glimagesink name=screen force-aspect-ratio=true "
            "appsrc name=layer is-live=true do-timestamp=true format=time ! queue max-size-buffers=2 leaky=downstream "
            "! glupload ! glcolorconvert ! glshader name=unpack ! capsfilter name=layersize ! mix.sink_1 "
            "appsrc name=chimera is-live=true do-timestamp=true format=time ! queue max-size-buffers=2 leaky=downstream "
            "! glupload ! glcolorconvert ! glshader name=glow ! mix.sink_2 "
            + video_branch(video, rate))
        if video and not video.startswith("rtsp://"):
            self.show.get_by_name("file").set_property("location", video)     # any name, also with commas and quotes
        self.show.get_by_name("unpack").set_property("fragment", OPAQUE)
        self.show.get_by_name("glow").set_property("fragment", GLOW)
        self.layer_src, self.layer.caps = self.show.get_by_name("layer"), None
        self.chimera_src, self.chimera.caps = self.show.get_by_name("chimera"), None
        for one in (self.layer, self.chimera):           # hidden until its first new picture arrives in this show
            one.show_it(False)
        self.frames, self.counted = 0, time.monotonic()
        self.show.get_by_name("mix").get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, self.count)
        bus = self.show.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self.message)
        self.show.set_state(Gst.State.PLAYING)
        self.video, self.layout, self.blocked = video, layout, None
        if read(CONTROL) == "pause":                    # loaded paused: show its first picture, then hold it
            self.pause_after_first()
        print(f"video: {video or 'none (black)'} ({width}x{height}), layout {layout}", flush=True)

    def pause_after_first(self):
        queue = self.show.get_by_name("vq") if self.show is not None else None
        if queue is None:
            return self.pause()
        def first(pad, info):
            GLib.idle_add(lambda: (read(CONTROL) == "pause" and self.pause(), False)[1])
            return Gst.PadProbeReturn.REMOVE
        queue.get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, first)

    def count(self, pad, info):
        """Log the frames per second the projector really shows, every 10 seconds."""
        self.frames += 1
        now = time.monotonic()
        if now - self.counted >= 10:
            print(f"{self.frames / (now - self.counted):.1f} fps", flush=True)
            self.frames, self.counted = 0, now
        return Gst.PadProbeReturn.OK

    def stop_show(self):
        if self.show is not None:
            self.show.get_bus().remove_signal_watch()
            self.show.set_state(Gst.State.NULL)
            self.show, self.layer_src, self.chimera_src = None, None, None

    def layer_caps(self, caps):
        if self.show is None:
            return False
        s = caps.get_structure(0)
        width, height = s.get_value("width"), s.get_value("height")
        packed = width > 2 * height                     # a layer stream: twice as wide as a picture
        self.show.get_by_name("unpack").set_property("fragment", UNPACK if packed else OPAQUE)
        self.show.get_by_name("layersize").set_property(
            "caps", Gst.Caps.from_string(f"video/x-raw(memory:GLMemory),width={width // 2 if packed else width},height={height}"))
        print(f"layer: {'with transparency' if packed else 'a plain picture'}, {width}x{height}", flush=True)
        return False

    def follow(self):
        video, layout = read(VIDEO_FILE), read(LAYOUT_FILE) or "full"
        if (video, layout) != (self.video, self.layout) and time.monotonic() >= self.retry:
            self.build(video, layout)
        self.layer.set(read(LAYER_FILE))
        self.chimera.set(read(CHIMERA_FILE))
        return True

    def follow_control(self):
        """Pause: the video stops coming (the mixer keeps showing its last picture) while the layer goes on. Play: it
        goes on from there, its times moved by how long it was paused. Restart: the show is built anew, from the start."""
        try:
            when = os.path.getmtime(CONTROL)
        except OSError:
            return True
        if when <= self.control_seen:
            return True
        self.control_seen = when
        word = read(CONTROL)
        if self.show is None or not self.video or self.video.startswith("rtsp://"):
            return True
        if word == "pause":
            self.pause_after_first()                     # at the next picture (or the first one, if none came yet)
        elif word == "playing" and self.blocked is not None:   # source.py says so once its stream really goes (tell_stage)
            queue = self.show.get_by_name("vq")
            mixer_pad = self.show.get_by_name("mix").get_static_pad("sink_0")
            mixer_pad.set_offset(mixer_pad.get_offset() + (self.show.get_clock().get_time() - self.paused_at))
            queue.get_static_pad("sink").remove_probe(self.blocked)
            self.blocked = None
            print("video: playing", flush=True)
        elif word == "restart":
            self.build(self.video, self.layout)
            print("video: from the start", flush=True)
        return True

    def pause(self):
        if self.blocked is None and self.show is not None and self.show.get_by_name("vq") is not None:
            self.blocked = self.show.get_by_name("vq").get_static_pad("sink").add_probe(
                Gst.PadProbeType.BLOCK_DOWNSTREAM, lambda pad, info: Gst.PadProbeReturn.OK)
            clock = self.show.get_clock()
            self.paused_at = clock.get_time() if clock else 0
            print("video: paused", flush=True)

    def message(self, bus, msg):
        if msg.type == Gst.MessageType.ERROR:
            err, debug = msg.parse_error()
            print(f"show: {err.message} | {debug}", flush=True)
            GLib.idle_add(self.failed)

    def failed(self):                                   # built again in a moment, by follow()
        self.stop_show()
        self.video, self.retry = None, time.monotonic() + 2
        return False


if __name__ == "__main__":
    loop = GLib.MainLoop()
    stage = Stage()
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    stage.layer.stop()
    stage.stop_show()
    sys.exit(0)
