#!/usr/bin/env python3
"""A frozen picture over the projector while the stage builds its picture anew (stage.py starts it).

  hold.py <picture.png> [seconds]

Its window is full screen and always on top (labwc rule "vis-hold" in ~/.config/labwc/rc.xml). It prints "ready" once
the picture is on screen, so the stage can then close its own window, and goes away after `seconds` (default 2)."""
import sys

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

GLib.set_prgname("vis-hold")
Gst.init(None)
picture, seconds = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
pipe = Gst.parse_launch("filesrc name=file ! pngdec ! imagefreeze ! videoconvert ! glimagesink name=screen sync=false force-aspect-ratio=false")
pipe.get_by_name("file").set_property("location", picture)
loop = GLib.MainLoop()
said = []


def drawn(pad, info):
    if not said:
        said.append(1)
        print("ready", flush=True)
        GLib.timeout_add(int(seconds * 1000), loop.quit)
    return Gst.PadProbeReturn.OK


pipe.get_by_name("screen").get_static_pad("sink").add_probe(Gst.PadProbeType.BUFFER, drawn)
pipe.set_state(Gst.State.PLAYING)
GLib.timeout_add(5000, loop.quit)       # never longer than this
loop.run()
pipe.set_state(Gst.State.NULL)
