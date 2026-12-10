"""
The settings the dashboard shows per effect: input type, allowed limits, recommended range and the (i) text.

Defaults are not written here: they are read from the scripts' own settings, so the page always shows the
real ones. To add a setting: the effect must accept it (TUNABLE in fx/ntsc_mosh_seg.py, DEFAULTS in fx/body_swap.py),
then add it here.
"""

import re
from pathlib import Path

V = Path("/home/norb0rg/vision")
MOSH = V / "fx/ntsc_mosh_seg.py"
SWAP = V / "fx/body_swap.py"
BLOCKED = V / "fx/blocked.py"
KARAOKE = V / "karaoke/karaoke.py"


def p(key, label, source, low, high, step, slide, info, areas=None, choices=None, keys=None):
    return {"key": key, "label": label, "source": source, "min": low, "max": high, "step": step, "slide": slide,
            "rec": f"{slide[0]:g}–{slide[1]:g}" if slide else "", "info": info, "areas": areas,
            "choices": choices or (list(keys) if keys else None), "keys": keys}


# areas = the areas of the mosh (AREA in ntsc_mosh_seg.py) in which the setting does something; it is only shown and
# sent for those. None = always. keys = {value: text}: shown as keys side by side instead of a list.
# low/high = refused outside these (vis itself can go there); slide = the slider's (lowest, highest, step), which
# is the recommended range; the text next to the slider is made from it, so the two always match.
MOSH_PARAMS = [
    p("area", "Moshed area", MOSH, None, None, None, None,
      "What is moshed. Person: the person and a short trail behind them. Inside person: only what is inside the person's "
      "outline, nothing outside it. Background: where the person has been, while the person stays clear.",
      keys={"person": "Person", "inside": "Inside person", "background": "Background"}),
    p("quality", "Roughness", MOSH, 2, 31, 1, (2, 20, 1),
      "How rough the blocks look. 2 is clean, 31 is very blocky. 10–20 gives clear blocks and colour patches. "
      "It doesn't make the blocks bigger; Block size does."),
    p("block", "Block size", MOSH, 1, 8, 1, (1, 4, 1),
      "How big the blocks are: 1 = 16 px, 2 = 32 px, 3 = 48 px, 4 = 64 px. Higher also runs faster."),
    p("repeat", "Smear", MOSH, 1, 20, 1, (1, 8, 1),
      "How many times each movement is applied. 1 is normal; 5–8 gives long stretched smears. "
      "Higher is heavier for the Pi."),
    p("keyint", "Keyframe gap", MOSH, 2, 60, 1, (2, 10, 1),
      "Frames between the complete pictures that are thrown away to create the mosh. Lower = stronger smearing."),
    p("cycle", "Reset every (s)", MOSH, 1, 600, 1, (10, 60, 5),
      "Seconds until the picture snaps back to clean. Longer lets the mosh build up and get wilder."),
    p("reset_fade", "Reset fade (s)", MOSH, 0, 30, 0.5, (0, 4, 0.5),
      "Seconds the mosh takes to dissolve into the clean picture at a reset. 0 = hard cut."),
    p("corrupt", "Corruption", MOSH, 0, 100000, 100, (0, 4000, 250),
      "Scrambles about 1 in this many bytes, so LOWER is stronger. 4000 = blocks break off, "
      "1000 = melted patchwork. 0 = off."),
    p("trail", "Trail (s)", MOSH, 0, 60, 0.5, (0, 5, 0.5),
      "Seconds the mosh lingers where the person has been. 0 = only on the body.", ("person",)),
    p("bg_trail", "Trail (s)", MOSH, 0, 120, 1, (0, 20, 1),
      "Seconds the mosh stays where the person has been. 0 = the whole background is moshed.",
      ("background",)),
    p("fade", "Trail ending", MOSH, None, None, None, None,
      "How the trail disappears. codec: real damaged video blocks glitch back to clean. "
      "glitch: random blocks drop out. smooth: an even fade.", ("person",), choices=["codec", "glitch", "smooth"]),
    p("bg_fade", "Trail ending", MOSH, None, None, None, None,
      "How the trail disappears. codec: real damaged video blocks glitch back to clean. "
      "glitch: random blocks drop out. smooth: an even fade.", ("background",), choices=["codec", "glitch", "smooth"]),
    p("heal_scramble", "Codec damage", MOSH, 0, 100000, 50, (0, 1000, 50),
      "Only used with Trail ending = codec. Scrambles about 1 in this many bytes, so LOWER means more wrong "
      "colours and shifted blocks. 0 = no scrambling.", ("person", "background")),
    p("glitch", "Glitch flicker", MOSH, 0, 1, 0.05, (0, 1, 0.05),
      "Only used with Trail ending = glitch. Share of blocks that change each frame: 0.1 is calm, 0.6 is frantic.",
      ("person", "background")),
    p("grow", "Outline grow (px)", MOSH, 0, 60, 1, (0, 12, 1),
      "Pixels the person's outline is grown outwards. 0 = tight to the body.", ("person", "background")),
    p("feather", "Edge softness (px)", MOSH, 1, 61, 2, (1, 15, 2),
      "How soft the edge of the cut-out is, in pixels. Must be an odd number. 1 = hard edge."),
]

SWAP_PARAMS = [
    p("show", "Outline shows", SWAP, None, None, None, None,
      "What shows inside the person's outline. Only person: the person now, with themself from a moment ago lagging "
      "behind, cut off at the edges. Also wall: the outline can fill with whatever is beside the person too.",
      keys={"person": "Only person", "all": "Also wall"}),
    p("where", "Strips", SWAP, None, None, None, None,
      "Where the upright strips can be seen. Inside person: cut off at the outline, so the shape of the person stays "
      "clear. Spill outside: pieces of the person also show up in the air beside them.",
      keys={"inside": "Inside person", "outside": "Spill outside"}),
    p("boxes", "Number of strips", SWAP, 0, 40, 1, (0, 12, 1),
      "How many upright strips at most. They show another part of the body or the person a few seconds ago, and with "
      "Also wall something from beside the person. 0 = none."),
    p("box_size", "Strip width (%)", SWAP, 1, 150, 1, (3, 50, 1),
      "How wide the strips are, in percent of the person's width; they vary around this. Low gives thin vertical lines."),
    p("pace", "Change every (s)", SWAP, 0.1, 30, 0.1, (0.2, 3, 0.1),
      "Seconds before something else shows, on average. Low is nervous flicker, high holds each picture longer."),
    p("normal", "Normal (%)", SWAP, 0, 100, 5, (0, 80, 5),
      "How often the outline goes back to the real person, in percent of the changes. The strips go on meanwhile."),
    p("shift", "Reach (%)", SWAP, 0, 500, 5, (20, 200, 10),
      "How far to the side things are moved. With Only person: how far apart the earlier ones are. With Also wall: low "
      "shows half of the person, high more of the wall."),
    p("back", "Back in time (s)", SWAP, 0, 10, 0.5, (0.5, 8, 0.5),
      "How many seconds the person lags behind at most."),
]

BLOCKED_PARAMS = [
    p("color", "Colour", BLOCKED, None, None, None, None, "The colour of the blurred person.",
      keys={"white": "White", "red": "Red"}),
    p("noise", "TV noise", BLOCKED, None, None, None, None, "Flickering black-and-white TV noise inside the person. With "
      "Colour = Red it is black and red.", keys={"off": "Off", "on": "On"}),
    p("noise_level", "Noise strength (%)", BLOCKED, 0, 100, 5, (10, 100, 5),
      "Only used with TV noise on. How much of the person is noise: 100 = only noise."),
    p("blur", "Blur (px)", BLOCKED, 1, 100, 1, (4, 40, 1),
      "How soft the light and dark inside the person are. Low shows more of their shapes, high is a smooth cloud."),
    p("pixels", "Face pixels (px)", BLOCKED, 0, 80, 1, (0, 32, 1),
      "Size of the coarse pixels around the face, which fade into the rest. Smaller ones show more of the face. 0 = none, only the blur."),
    p("pixel_strength", "Pixel strength (%)", BLOCKED, 0, 100, 5, (0, 100, 5),
      "How clearly the pixels on the face and body show. Lower makes them more see-through, so they sink into the soft shape."),
    p("body_pixels", "Body pixels (px)", BLOCKED, 0, 80, 1, (0, 32, 1),
      "The same for the rest of the body. 0 = none, only the blur."),
    p("detail", "Shading (%)", BLOCKED, 0, 200, 5, (0, 120, 5),
      "How strong the light and dark inside the person are. 0 = one flat colour."),
    p("brightness", "Brightness (%)", BLOCKED, 0, 150, 5, (30, 130, 5),
      "How light the whole shape is, with its glow. 100 = normal, lower is greyer and darker, higher is whiter with less shading."),
    p("edge", "Edge softness (px)", BLOCKED, 0, 60, 1, (0, 30, 1),
      "How softly the shape fades into the picture around it, and into what the person holds. 0 = a sharp edge with a thin "
      "dark rim."),
    p("glow", "Glow (%)", BLOCKED, 0, 100, 5, (0, 100, 5),
      "How much the edge of the person shines, inwards and onto the picture around them. 0 = no glow."),
    p("grid", "Background grid (%)", BLOCKED, 0, 100, 5, (0, 100, 5),
      "A fine dark grid on the picture behind the person: none in the middle, more towards the sides. 0 = off."),
    p("confidence", "Object confidence (%)", BLOCKED, 3, 100, 1, (3, 60, 1),
      "How sure the Hailo must be that something in front of the person is an object. Lower keeps more held things visible, "
      "but it can then also take a piece of the person for an object and leave a hole there."),
]

SETTINGS = {"mosh-person": MOSH_PARAMS, "body-swap": SWAP_PARAMS, "blocked": BLOCKED_PARAMS}      # task -> its settings

KARAOKE_PARAMS = [
    p("tempo", "Tempo (bpm)", KARAOKE, 30, 300, 1, (100, 180, 1),
      "Speed of the lyrics and the click track, in beats per minute. The Bortom allt recording is about 120."),
    p("intro", "Intro (s)", KARAOKE, 0, 600, 0.5, (0, 40, 0.5),
      "Seconds from the start until the first word is sung. The Bortom allt recording starts singing at 35 s."),
    p("lead", "Lead (s)", KARAOKE, 0, 5, 0.1, (0, 1, 0.1),
      "How far the lyrics run ahead of the sound, to make up for the delay before the picture reaches the projector."),
]

# What each task does: in the overview (i), and above the settings in the (i) beside the effect name in Effect settings.
TASK_INFO = {
    "feed": "The plain camera picture, without any effect.",
    "trail": "Leaves a trail of frozen copies of the person behind them. The copies are tinted red, green and blue in "
             "turn, mix where they overlap, and fade out after a few seconds.",
    "video-trail": "Cuts the person out of the camera picture and puts them on top of a video, with a fading trail of "
                   "copies behind them.",
    "mosh-person": "Datamoshing around the person, in one of three areas: the person with a short trail, only the inside "
                   "of the person, or the background where they have been. What moves smears and breaks into blocks.",
    "blocked": "Blurs people out to a pale or red shape, like the block in Black Mirror's White Christmas. Only the person: "
               "what they hold in front of them, such as a guitar, a microphone or a bag, normally stays visible.",
    "body-swap": "Inside the person's outline they lag behind themself, shift and repeat, with upright strips that swap "
                 "pieces on top. It can also fill with the wall beside them. Two people can end up in each other's outline.",
    "mosh": "Datamoshing on the whole picture. Everything that moves smears, and the picture resets every 20 seconds.",
    "echo": "Everything that moves leaves a soft, see-through echo behind it. Still things stay sharp.",
    "personface": "Draws boxes around people and faces.",
    "pose": "Draws a 17-point skeleton on each person.",
    "detect": "Draws labelled boxes around people and things: 80 types, such as chair, cup, laptop or dog.",
    "seg": "Draws the outlines of people and things (YOLOv5 model).",
    "seg8": "Draws the outlines of people and things (YOLOv8 model, the one the person effects use).",
    "classify": "Names what is in the middle of the picture, out of 1000 categories.",
    "depth": "Estimates distance. Shows the camera picture beside a colour map: near is yellow, far is purple.",
    "lowlight": "Brightens a dark picture, shadows more than highlights.",
}

# What the options are about, in one line, for the overview (i). Tasks without options are left out.
OPTIONS_BRIEF = {
    "video-trail": "which video plays, and whether the copies are magenta or in real colours.",
    "blocked": "white or red, TV noise on or off, and how blurred it is.",
    "body-swap": "only the person or also the wall, how many strips and how wide, how often it changes, and how far "
                 "it looks to the side and back in time.",
    "mosh-person": "which area is moshed, how blocky and smeared it gets, how often it resets, and how long the trail stays and how it ends.",
}

# (i) texts for the options that aren't numbers.
OPTION_INFO = {
    "look": "Old VHS tape look on top of whatever is running, lyrics included. default = normal, heavy = strong. "
            "Changes right away, without restarting the effect. Adds a little delay.",
    "video": "The video behind the person, from ~/Videos. “Newest file” is the one added last.",
    "magenta": "Colours each copy in a random violet-to-pink shade. Off = real colours.",
    "karaoke": "Lyrics and score of Bortom allt on top of whatever is running, with a click track. "
               "Switches right away, without restarting the effect. The song starts from the beginning each time.",
}


def default_of(param):
    """The setting's value in its script, as text ('' if it can't be found)."""
    name = param["key"].upper()
    text = param["source"].read_text()
    m = (re.search(rf'^    {name}="?([\w.]+)"?,', text, re.M)          # DEFAULTS in body_swap.py
         or re.search(rf'^{name} = float\(os\.environ\.get\("\w+"\) or ([\d.]+)\)', text, re.M)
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
