#!/usr/bin/env python3
"""
Datamosh only the person, only the inside of the person, or only the background.

Panasonic feed (/aw-e600) -> Hailo YOLOv8 segmentation finds people -> each frame is
datamoshed -> moshed and clean pictures are mixed using the people's outlines ->
MediaMTX /aw-mosh-seg

Run (aw_e600_feed.sh must be running; nothing else may use the Hailo):
  ~/vision/.venv/bin/python ~/vision/fx/ntsc_mosh_seg.py person        # the person melts, with a trail
  ~/vision/.venv/bin/python ~/vision/fx/ntsc_mosh_seg.py inside        # only inside the person's outline
  ~/vision/.venv/bin/python ~/vision/fx/ntsc_mosh_seg.py background    # person stays clear, where they were melts
The area can be switched while it runs, without a break in the mosh: vis set area=background
View on your PC at:
  http://192.168.1.18:8889/aw-mosh-seg
Stop with Ctrl+C.

How the mosh works: every frame is encoded with the old MPEG-4 codec and decoded again
right away. The encoder makes a complete picture (keyframe) every KEYINT frames, but those are
thrown away before decoding, except one every CYCLE seconds (the clean reset). The frames in
between only describe movement relative to the thrown-away picture, so the decoder applies
them to an old picture and movement smears. REPEAT plays each movement frame more than once,
which stretches the smear further. CORRUPT (off by default) scrambles bytes so blocks break
off. Moshing needs movement.
"""

import copy
import os
import sys
import time
from fractions import Fraction
from types import SimpleNamespace

import av
import cv2
import numpy as np
from av.video.frame import PictureType

import fxlib

# ---- Settings ---------------------------------------------------------------
AREA = "person"    # what is moshed: "person" = the person and a trail behind them; "inside" = only inside the person's
                   # outline, nothing outside it; "background" = where the person has been, the person stays clear

TRAIL = 1.5        # area person: seconds the moshed area lingers where the person has been; 0 = body only
# FADE "codec" (the healing decoder) was added 2026-12-08 on trial; how to turn it off or remove it:
# ~/vision/fx/README.md, "Reverting the healing decoder".
FADE = "codec"     # how the trail disappears: "codec" = older parts switch to a second decoder that is fed
                   # damaged keyframes, so real codec blocks glitch back to clean; "glitch" = breaks up into
                   # flickering blocks that drop out; "smooth" = fades out evenly
HEAL_CUT = (0.3, 0.9)  # codec: damaged keyframes are cut off at this share of their length (random in between);
                       # lower = more of the picture stays moshed after each refresh
HEAL_SCRAMBLE = 300    # codec: about 1 in this many bytes of a damaged keyframe is scrambled; 0 = none;
                       # lower = more wrong colours and shifted blocks
BG_FADE = "smooth"     # the same for area background
GLITCH = 0.3       # glitch: share of blocks that re-decide each frame; higher = more nervous flicker
BG_TRAIL = 10.0    # area background: only where the person has been is moshed, fading back to clean over
                   # this many seconds (the person stays clear); 0 = the whole background is moshed
GROW = 0           # pixels to grow the outline outwards (covers a few pixels the model misses); not for area inside
FEATHER = 1        # softness of the cut-out edge in pixels (odd number); 1 = hard edge

CYCLE = 20         # seconds between clean resets (one keyframe let through); longer = wilder mosh
RESET_FADE = 2.0   # seconds the moshed picture dissolves into the clean one at a reset; 0 = hard cut
KEYINT = 5         # frames between keyframes (all thrown away except at resets); lower = stronger mosh
REPEAT = 3         # times each movement frame is applied; 1 = normal, 2-3 = stretched smear
QUALITY = 3        # MPEG-4 quantizer 2 (clean) .. 31 (very blocky); higher = chunkier mosh
CORRUPT = 0        # 0 = off; about 1 in this many bytes scrambled per frame. 1000 = melted patchwork
BLOCK = 1          # bigger blocks: the mosh runs on a picture this many times smaller, then is enlarged with
                   # hard edges. 1 = 16 px blocks, 2 = 32 px, 3 = 48 px, 4 = 64 px. Also less CPU.

RTSP_URL = "rtsp://127.0.0.1:8554/aw-mosh-seg"
VIEW_URL = "http://192.168.1.18:8889/aw-mosh-seg"

# Any setting above can be changed when starting, as name=value after the area or at the end of vis:
#   ntsc_mosh_seg.py person quality=12 repeat=6      vis start mosh-person quality=12 repeat=6
# (vis passes them on in the FX_SET environment variable). While it runs: vis set quality=12
TUNABLE = ("AREA", "TRAIL", "BG_TRAIL", "GROW", "FEATHER", "CYCLE", "RESET_FADE", "KEYINT", "REPEAT",
           "QUALITY", "CORRUPT", "BLOCK", "FADE", "BG_FADE", "GLITCH", "HEAL_SCRAMBLE")
AREAS = ("person", "inside", "background")
CHOICES = {"AREA": AREAS, "FADE": ("codec", "glitch", "smooth"), "BG_FADE": ("codec", "glitch", "smooth")}


def parse_settings(words, base):
    """name=value words -> a changed copy of the settings in base; ValueError with a clear message on a wrong one.
    fade means the trail ending of the area that is on, so with area background it sets BG_FADE."""
    changed = copy.copy(base)
    for word in sorted(words, key=lambda w: not w.lower().startswith("area=")):    # the area first
        name, _, value = word.partition("=")
        name = name.upper()
        if name not in TUNABLE or not value:
            raise ValueError(f"Unknown setting '{word}'. Use name=value with one of: "
                             + " ".join(n.lower() for n in TUNABLE))
        if name == "FADE" and changed.AREA == "background":
            name = "BG_FADE"
        if name in CHOICES and value not in CHOICES[name]:
            raise ValueError(f"'{word}': use one of: " + " ".join(CHOICES[name]))
        kind = type(globals()[name])
        try:
            setattr(changed, name, kind(float(value)) if kind is int else kind(value))
        except ValueError:
            raise ValueError(f"'{word}': {value} is not a number") from None
    return changed


DEFAULTS = SimpleNamespace(**{name: globals()[name] for name in TUNABLE})


def trail_ending(s):
    """How the trail ends in the area that is on now; None = there is no trail."""
    return {"person": s.FADE, "background": s.BG_FADE}.get(s.AREA)


class Mosher:
    """Encodes frames as MPEG-4 and decodes them again, throwing away the keyframes except
    one every CYCLE seconds, so movement smears over old pixels.

    At a reset the old decoder keeps going without the keyframe (still moshing) while a new
    decoder starts clean, and the output crossfades from old to new over RESET_FADE seconds."""

    def __init__(self, width, height, settings):
        self.s = settings                  # may change while running
        self.rng = np.random.default_rng()
        self.n = 0
        self.last_reset = None
        self.last = None
        self.size = (width, height)
        # The mosh's own picture size; MPEG-4 needs even sizes.
        self.small = (max(32, int(width / self.s.BLOCK) // 2 * 2), max(32, int(height / self.s.BLOCK) // 2 * 2))
        self._make_encoder()
        self.dec = av.CodecContext.create("mpeg4", "r")
        self.old = None                    # (decoder, last frame) still moshing during a fade
        self.fade_start = 0.0
        # The healing decoder: same movement data, plus every thrown-away keyframe in damaged form,
        # so its picture keeps glitching back towards clean. Used for older trail areas (FADE codec).
        self.heal = None
        self.heal_last = None
        self.healed = None                 # its latest picture, at full size

    def _make_encoder(self):
        """The encoder can't change its settings, so a change of QUALITY or KEYINT makes a new one. The decoders
        carry on: the new encoder's first keyframe is thrown away like any other, so the mosh isn't interrupted."""
        self.made_with = (self.s.QUALITY, self.s.KEYINT)
        enc = av.CodecContext.create("mpeg4", "w")
        enc.width, enc.height = self.small
        enc.pix_fmt = "yuv420p"
        enc.time_base = Fraction(1, 30)
        enc.framerate = Fraction(30, 1)
        enc.gop_size = self.s.KEYINT
        enc.max_b_frames = 0
        enc.options = {"qmin": str(self.s.QUALITY), "qmax": str(self.s.QUALITY), "sc_threshold": "1000000000"}
        self.enc = enc

    def _damage(self, data):
        """A keyframe made unreliable: cut off somewhere, and a few bytes scrambled (not the header)."""
        cut = max(16, int(len(data) * self.rng.uniform(*HEAL_CUT)))
        buf = bytearray(data[:cut])
        if self.s.HEAL_SCRAMBLE and len(buf) > 16:
            for i in self.rng.integers(16, len(buf), max(1, len(buf) // self.s.HEAL_SCRAMBLE)):
                buf[i] ^= int(self.rng.integers(1, 256))
        return bytes(buf)

    def _decode(self, dec, data, repeat, last):
        for _ in range(repeat):
            try:
                for frame in dec.decode(av.Packet(data)):
                    if (frame.width, frame.height) == self.small:
                        last = frame.to_ndarray(format="bgr24")
                    # else: a damaged header gave a nonsense picture size; keep the last frame
            except av.error.FFmpegError:
                pass                       # too damaged to decode: keep showing the last frame
        return last

    def __call__(self, bgr):
        now = time.monotonic()
        if (self.s.QUALITY, self.s.KEYINT) != self.made_with:
            self._make_encoder()
        codec = trail_ending(self.s) == "codec"
        if codec != (self.heal is not None):
            self.heal = av.CodecContext.create("mpeg4", "r") if codec else None
            self.heal_last = None
        if self.small != self.size:
            bgr = cv2.resize(bgr, self.small, interpolation=cv2.INTER_AREA)
        vf = av.VideoFrame.from_ndarray(bgr, format="bgr24").reformat(format="yuv420p")
        vf.pts = self.n
        self.n += 1
        if self.last_reset is None:
            vf.pict_type = PictureType.I   # the very first frame must be a complete picture
        for packet in self.enc.encode(vf):
            repeat = self.s.REPEAT
            if packet.is_keyframe:
                if self.last_reset is not None and now - self.last_reset < self.s.CYCLE:
                    if self.heal:          # the healing decoder gets it, damaged
                        self.heal_last = self._decode(self.heal, self._damage(bytes(packet)), 1, self.heal_last)
                    continue               # throw the keyframe away: this is the mosh
                if self.last_reset is not None and self.s.RESET_FADE > 0:
                    # Keep the moshing decoder for the fade; the keyframe goes to a fresh one.
                    self.old = (self.dec, self.last)
                    self.dec = av.CodecContext.create("mpeg4", "r")
                    self.fade_start = now
                self.last_reset = now      # let this one through: clean reset
                repeat = 1
            data = bytes(packet)
            if self.s.CORRUPT and not packet.is_keyframe and len(data) > 16:
                buf = bytearray(data)
                # Skip the first bytes (frame header) so the decoder keeps going.
                for i in self.rng.integers(8, len(buf), max(1, len(buf) // self.s.CORRUPT)):
                    buf[i] ^= int(self.rng.integers(1, 256))
                data = bytes(buf)
            self.last = self._decode(self.dec, data, repeat, self.last)
            if self.heal:
                self.heal_last = self._decode(self.heal, data, 1, self.heal_last)
            if self.old and not packet.is_keyframe:
                self.old = (self.old[0], self._decode(self.old[0], data, self.s.REPEAT, self.old[1]))

        out = self.last if self.last is not None else bgr
        if self.old:
            t = (now - self.fade_start) / self.s.RESET_FADE if self.s.RESET_FADE > 0 else 1
            if t >= 1 or self.old[1] is None:
                self.old = None            # fade finished
            else:
                a = t * t * (3 - 2 * t)    # smoothstep: eases in and out
                out = cv2.addWeighted(self.old[1], 1 - a, out, a, 0)
        healed = self.heal_last if self.heal_last is not None else bgr
        if self.small != self.size:
            out = cv2.resize(out, self.size, interpolation=cv2.INTER_NEAREST)   # hard-edged big blocks
            healed = cv2.resize(healed, self.size, interpolation=cv2.INTER_NEAREST)
        self.healed = healed
        return out


class GlitchOut:
    """Turns a soft trail (0..1, fading with age) into hard on/off blocks the size of the mosh's
    blocks. Each block has a random threshold and is shown while the trail is above it, so an old
    trail breaks up into fewer and fewer blocks. Every frame a GLITCH share of the blocks picks a new
    threshold, so blocks near the end flicker on and off before they are gone."""

    def __init__(self, width, height, settings):
        self.s = settings                  # may change while running
        self.size = (width, height)
        self.cell = int(16 * self.s.BLOCK)
        self.rng = np.random.default_rng()
        self.noise = self.rng.random((-(-height // self.cell), -(-width // self.cell)), dtype=np.float32)

    def __call__(self, trail):
        redo = self.rng.random(self.noise.shape) < self.s.GLITCH
        self.noise[redo] = self.rng.random(int(redo.sum()), dtype=np.float32)
        h, w = self.noise.shape
        grid = cv2.resize(self.noise, (w * self.cell, h * self.cell), interpolation=cv2.INTER_NEAREST)
        # 0.02..0.98, so a fresh trail (1.0) is fully on and a finished one (0) fully off.
        return (trail > grid[:self.size[1], :self.size[0]] * 0.96 + 0.02).astype(np.float32)


def make_effect(s):
    """The per-frame effect: effect(frame, objects, geometry) -> picture to show. s: the settings, which may
    change between frames, the area too: the mosh and the trail carry on."""
    state = {"mosher": None, "trail": None, "time": time.monotonic()}

    def effect(frame, objects, geometry):
        height, width = frame.shape[:2]
        if state["mosher"] is None:
            state["trail"] = np.zeros((height, width), dtype=np.float32)
        if state["mosher"] is None or state["block"] != s.BLOCK:       # another picture size: start over
            state["mosher"] = Mosher(width, height, s)
            state["glitch"] = GlitchOut(width, height, s)
            state["block"] = s.BLOCK
        area, fade = s.AREA, trail_ending(s)
        body = fxlib.person_mask(objects, *geometry, width, height, 0 if area == "inside" else s.GROW)
        mask = fxlib.feather(body, s.FEATHER)
        moshed = state["mosher"](frame)

        def heal_mix(frame, moshed, trail, keep):
            """FADE codec: fresh trail (above 0.5) shows the mosh, smoothly handing over to the healing
            decoder's picture as it ages (no mask pattern: every block you see comes from a decoder);
            the healing picture is shown until the trail is gone.
            keep = where the mosh must always show (the person in area person)."""
            young = np.clip((trail - 0.5) * 2.0, 0.0, 1.0)
            mosh_part = np.maximum(young, keep)
            out = frame.copy()
            fxlib.blend(out, state["mosher"].healed, np.minimum(trail * 4.0, 1.0))
            fxlib.blend(out, moshed, mosh_part)
            return out

        if area != "background":
            # The moshed area lingers where the person has been for about TRAIL seconds.
            now = time.monotonic()
            left = np.exp(-(now - state["time"]) / s.TRAIL) if s.TRAIL > 0 else 0.0
            state["time"] = now
            trail = state["trail"]
            cv2.multiply(trail, left, dst=trail)
            cv2.max(trail, mask, dst=trail)
            if area == "inside":
                # The soft edge runs inwards from the outline: nothing at it, full a few pixels in.
                alpha = np.clip(mask * 2.0 - 1.0, 0.0, 1.0) * body if s.FEATHER > 1 else mask
            elif fade == "codec":
                return heal_mix(frame, moshed, trail, mask)
            else:
                alpha = np.maximum(state["glitch"](trail), mask) if fade == "glitch" else trail
        elif s.BG_TRAIL > 0:
            # Moshed only where the person has been, fading back to clean over BG_TRAIL seconds.
            now = time.monotonic()
            trail = state["trail"]
            cv2.subtract(trail, (now - state["time"]) / s.BG_TRAIL, dst=trail)
            cv2.max(trail, 0.0, dst=trail)
            state["time"] = now
            cv2.max(trail, mask, dst=trail)
            if fade == "codec":
                return heal_mix(frame, moshed, trail * (1.0 - mask), np.zeros_like(mask))
            shown = state["glitch"](trail) if fade == "glitch" else trail
            alpha = shown * (1.0 - mask)   # not on the person themself
        else:
            alpha = 1.0 - mask        # everything except the person

        out = frame.copy()
        fxlib.blend(out, moshed, alpha)
        return out

    return effect


def main():
    words = [f"area={w}" if w in AREAS else w for w in sys.argv[1:]] + os.environ.get("FX_SET", "").split()
    try:
        s = parse_settings(words, DEFAULTS)
    except ValueError as e:
        sys.exit(str(e))
    if words:
        print("Settings:", " ".join(words), flush=True)
    live = fxlib.Live("mosh-person", s, parse_settings, make_effect)
    fxlib.run_person_effect(make_effect(s), RTSP_URL,
                            f"Datamoshing (area: {s.AREA}), watch at {VIEW_URL}  (Ctrl+C to stop)", live)


if __name__ == "__main__":
    main()
