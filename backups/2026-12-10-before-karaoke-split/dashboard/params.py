"""
The settings the dashboard shows per effect: input type, allowed limits, recommended range and the (i) text.

Defaults are not written here: they are read from the scripts' own settings, so the page always shows the
real ones. To add a setting: it must be accepted by vis (TUNABLE in fx/ntsc_mosh_seg.py), then add it here.
"""

import re
from pathlib import Path

V = Path("/home/norb0rg/vision")
MOSH = V / "fx/ntsc_mosh_seg.py"
KARAOKE = V / "karaoke/karaoke.py"
BOTH = ("mosh-person", "mosh-background")


def p(key, label, source, low, high, step, rec, info, tasks=BOTH, choices=None):
    return {"key": key, "label": label, "source": source, "min": low, "max": high, "step": step,
            "rec": rec, "info": info, "tasks": tasks, "choices": choices}


# low/high = refused outside these; rec = the recommended range shown next to the input.
MOSH_PARAMS = [
    p("quality", "Roughness", MOSH, 2, 31, 1, "3–20",
      "How rough the blocks look. 2 is clean, 31 is very blocky. 10–20 gives clear blocks and colour patches. "
      "It doesn't make the blocks bigger; Block size does."),
    p("block", "Block size", MOSH, 1, 8, 1, "1–4",
      "How big the blocks are: 1 = 16 px, 2 = 32 px, 3 = 48 px, 4 = 64 px. Higher also runs faster."),
    p("repeat", "Smear", MOSH, 1, 20, 1, "1–8",
      "How many times each movement is applied. 1 is normal; 5–8 gives long stretched smears. "
      "Higher is heavier for the Pi."),
    p("keyint", "Keyframe gap", MOSH, 2, 60, 1, "2–10",
      "Frames between the complete pictures that are thrown away to create the mosh. Lower = stronger smearing."),
    p("cycle", "Reset every (s)", MOSH, 1, 600, 1, "10–60",
      "Seconds until the picture snaps back to clean. Longer lets the mosh build up and get wilder."),
    p("reset_fade", "Reset fade (s)", MOSH, 0, 30, 0.5, "0–4",
      "Seconds the mosh takes to dissolve into the clean picture at a reset. 0 = hard cut."),
    p("corrupt", "Corruption", MOSH, 0, 100000, 100, "0, or 1000–4000",
      "Scrambles about 1 in this many bytes, so LOWER is stronger. 4000 = blocks break off, "
      "1000 = melted patchwork. 0 = off."),
    p("trail", "Trail (s)", MOSH, 0, 60, 0.5, "0–5",
      "Seconds the mosh lingers where the person has been. 0 = only on the body.", ("mosh-person",)),
    p("bg_trail", "Trail (s)", MOSH, 0, 120, 1, "3–20",
      "Seconds the mosh stays where the person has been. 0 = the whole background is moshed.",
      ("mosh-background",)),
    p("fade", "Trail ending", MOSH, None, None, None, "",
      "How the trail disappears. codec: real damaged video blocks glitch back to clean. "
      "glitch: random blocks drop out. smooth: an even fade.", choices=["codec", "glitch", "smooth"]),
    p("heal_scramble", "Codec damage", MOSH, 0, 100000, 50, "100–1000",
      "Only used with Trail ending = codec. Scrambles about 1 in this many bytes, so LOWER means more wrong "
      "colours and shifted blocks. 0 = no scrambling."),
    p("glitch", "Glitch flicker", MOSH, 0, 1, 0.05, "0.1–0.6",
      "Only used with Trail ending = glitch. Share of blocks that change each frame: 0.1 is calm, 0.6 is frantic."),
    p("grow", "Outline grow (px)", MOSH, 0, 60, 1, "0–12",
      "Pixels the person's outline is grown outwards. 0 = tight to the body."),
    p("feather", "Edge softness (px)", MOSH, 1, 61, 2, "1–15, odd",
      "How soft the edge of the cut-out is, in pixels. Must be an odd number. 1 = hard edge."),
]

KARAOKE_PARAMS = [
    p("tempo", "Tempo (bpm)", KARAOKE, 30, 300, 1, "100–180",
      "Speed of the lyrics and the click track, in beats per minute. The Bortom allt recording is about 120."),
    p("intro", "Intro (s)", KARAOKE, 0, 600, 0.5, "0–40",
      "Seconds from the start until the first word is sung. The Bortom allt recording starts singing at 35 s."),
    p("lead", "Lead (s)", KARAOKE, 0, 5, 0.1, "0.3–1",
      "How far the lyrics run ahead of the sound, to make up for the delay before the picture reaches the projector."),
]

# (i) texts for the options that aren't numbers.
OPTION_INFO = {
    "look": "Old VHS tape look on top of whatever is running, lyrics included. default = normal, heavy = strong. "
            "Changes right away, without restarting the effect. Adds a little delay.",
    "video": "The video behind the person, from ~/Videos. “Newest file” is the one added last.",
    "magenta": "Colours each copy in a random violet-to-pink shade. Off = real colours.",
    "karaoke": "Lyrics and score of Bortom allt over the effect, with a click track.",
}


def default_of(param):
    """The setting's value in its script, as text ('' if it can't be found)."""
    name = param["key"].upper()
    text = param["source"].read_text()
    m = (re.search(rf'^{name} = float\(os\.environ\.get\("\w+"\) or ([\d.]+)\)', text, re.M)
         or re.search(rf'^{name} = "?([\w.]+)"?', text, re.M))
    return re.sub(r"\.0$", "", m.group(1)) if m else ""


def for_page(param):
    return {**{k: v for k, v in param.items() if k != "source"}, "default": default_of(param)}


def check(param, value):
    """Text from the page -> a safe value for vis. Raises ValueError with a message for the user."""
    label = param["label"]
    if param["choices"]:
        if value not in param["choices"]:
            raise ValueError(f"{label} must be one of: {', '.join(param['choices'])}")
        return value
    if not re.fullmatch(r"\d+(\.\d+)?", value):
        raise ValueError(f"{label} must be a number")
    number = float(value)
    if not param["min"] <= number <= param["max"]:
        raise ValueError(f"{label} must be between {param['min']} and {param['max']}")
    if isinstance(param["step"], int) and number != int(number):
        raise ValueError(f"{label} must be a whole number")
    if param["key"] == "feather" and int(number) % 2 == 0:
        raise ValueError(f"{label} must be an odd number")
    return value
