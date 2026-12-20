"""
The settings the dashboard shows per effect: input type, allowed limits, recommended range and the (i) text.

Defaults are not written here: they are read from the scripts' own settings, so the page always shows the
real ones. To add a setting: the effect must accept it (TUNABLE in fx/ntsc_mosh_seg.py, DEFAULTS in fx/body_swap.py),
then add it here.
"""

import re
import sys
from pathlib import Path

V = Path("/home/norb0rg/vision")
MOSH = V / "fx/ntsc_mosh_seg.py"
TRAIL = V / "fx/snapshot_trail.py"
SWAP = V / "fx/body_swap.py"
BLOCKED = V / "fx/blocked.py"
KARAOKE = V / "karaoke/karaoke.py"
SINGER = V / "chimera/stream.py"
sys.path.insert(0, str(SINGER.parent))
import stream as singer                  # noqa: E402 - for its songs, voices and videos


def p(key, label, source, low, high, step, slide, info, areas=None, choices=None, keys=None):
    return {"key": key, "label": label, "source": source, "min": low, "max": high, "step": step, "slide": slide,
            "rec": f"{slide[0]:g}–{slide[1]:g}" if slide else "", "info": info, "areas": areas,
            "choices": choices or (list(keys) if keys else None), "keys": keys}


# areas = the areas of the mosh (AREA in ntsc_mosh_seg.py), or the styles of the trail, in which the setting does something; it is only shown and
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

TRAIL_PARAMS = [
    p("style", "Style", TRAIL, None, None, None, None,
      "Copies: frozen cut-outs of the person. Lines: only a thin outline, which drifts outwards like a ring in water. Liquid: "
      "the person's colours stream out of them and swirl away. Echo: a soft echo like the Echo effect, but only of people.",
      keys={"copies": "Copies", "lines": "Lines", "liquid": "Liquid", "echo": "Echo"}),
    p("color", "Colour", TRAIL, None, None, None, None,
      "RGB: copies in red, green and blue in turn, mixing where they overlap; in Liquid the colour goes round the rainbow. "
      "Magenta: shades from violet to pink. Real: the person as they are.", ("copies", "liquid"),
      keys={"rgb": "RGB", "magenta": "Magenta", "real": "Real"}),
    p("line_color", "Colour", TRAIL, None, None, None, None, "The colour of the lines. RGB: red, green and blue in turn.",
      ("lines",), keys={"white": "White", "rgb": "RGB", "magenta": "Magenta"}),
    p("echo_color", "Colour", TRAIL, None, None, None, None,
      "Real: like the Echo effect. With RGB or Magenta the echo changes colour slowly and the person stays clear.",
      ("echo",), keys={"real": "Real", "rgb": "RGB", "magenta": "Magenta"}),
    p("every", "New copy every (s)", TRAIL, 0.05, 60, 0.05, (0.1, 3, 0.05),
      "Seconds between two copies. At most 40 show at a time, so with a long Lasts they come less often.", ("copies",)),
    p("line_every", "New line every (s)", TRAIL, 0.05, 60, 0.05, (0.2, 3, 0.1),
      "Seconds between two lines. Lower is busier. At most 40 show at a time.", ("lines",)),
    p("life", "Lasts (s)", TRAIL, 0.2, 60, 0.5, (0.5, 20, 0.5), "Seconds until the trail is completely gone.",
      ("copies", "lines", "liquid")),
    p("length", "Lasts (s)", TRAIL, 0.1, 60, 0.1, (0.3, 8, 0.1),
      "Seconds until the echo is gone. The Echo effect has half a second.", ("echo",)),
    p("opacity", "Opacity (%)", TRAIL, 0, 100, 5, (10, 100, 5), "How solid the trail is. Lower is more see-through."),
    p("fade", "Fading (%)", TRAIL, 0, 100, 5, (0, 100, 5),
      "Which part of its time a copy or line spends fading. 0 = it stays solid and vanishes at once, 100 = it fades from the start.",
      ("copies", "lines")),
    p("tint", "Colour strength (%)", TRAIL, 0, 100, 5, (10, 100, 5),
      "Only used with RGB and Magenta. Low keeps more of the person visible, 100 = flat colour.", ("copies", "liquid", "echo")),
    p("flow", "Movement (%)", TRAIL, 0, 200, 5, (0, 150, 5),
      "How fast the lines drift outwards, or the liquid streams away. 0 = it stays where it is.", ("lines", "liquid")),
]


# The YouTube choices in the Source box: title and link. Add more here.
YOUTUBE = [
    ("MEDview: DN-Skrapan, Stockholm (live)", "https://www.youtube.com/watch?v=agY6ZaM1G_o"),
    ("The Gävle Goat (live)", "https://www.youtube.com/watch?v=FLfqW4Ohx0g"),
]


def video_choices():
    files = sorted((f for f in (Path.home() / "Videos").iterdir() if f.is_file() and not f.name.startswith(".")),
                   key=lambda f: f.stat().st_mtime, reverse=True)
    return {"VIDEO": {"newest": "Newest file", **{f.name: f.name for f in files}}}


SWAP_PARAMS = [
    p("where", "Cut-outs", SWAP, None, None, None, None,
      "The cut-outs have the shape of the person and are filled with the room beside them. Can leave: they also slide out "
      "into the air beside the person. Inside person: cut off at the outline.",
      keys={"outside": "Can leave", "inside": "Inside person"}),
    p("shortest", "Shortest (s)", SWAP, 0.1, 60, 0.1, (0.2, 10, 0.1),
      "Each thing that happens plays for at least this many seconds. How long is drawn anew each time, between Shortest and Longest."),
    p("longest", "Longest (s)", SWAP, 0.1, 60, 0.1, (0.5, 20, 0.5),
      "Each thing that happens plays for at most this many seconds. Far from Shortest makes it less predictable."),
    p("normal", "Normal (%)", SWAP, 0, 100, 5, (0, 80, 5),
      "How often the person is just themself for a moment, in percent of the changes."),
    p("glide", "Glide (%)", SWAP, 0, 100, 5, (0, 100, 5),
      "How many of the changes glide, unevenly and with a jerk now and then. The others jump from place to place."),
    p("shift", "Reach (%)", SWAP, 0, 500, 5, (20, 200, 10),
      "How far to the side things move. Low keeps most of the person visible, high brings in more of the room."),
    p("back", "Back in time (s)", SWAP, 0, 10, 0.5, (0, 8, 0.5),
      "Now and then the person from a moment ago slides into the outline; this is how many seconds ago at most. 0 = never."),
    p("layers", "Break-ups (max)", SWAP, 0, 20, 1, (0, 8, 1),
      "How many upright sections of the person go their own way at the same time: moved aside, filled with the room, from a "
      "moment ago, or repeating the part next to them. Always inside the outline. 0 = none."),
    p("layer_size", "Break-up width (%)", SWAP, 2, 100, 1, (10, 60, 5),
      "How wide the sections are, in percent of the person's width. They vary around this."),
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
      "How clearly the face pixels show. Lower makes them more see-through, so they sink into the soft shape."),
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

# More sets of settings, each a button beside "Reset to defaults". What is left out gets its default.
SETS = {"body-swap": {"My default": {"where": "inside", "normal": "50", "glide": "0", "shift": "30", "layers": "1", "layer_size": "55", "back": "3"}}}

SINGER_PARAMS = [
    p("mode", "Mode", SINGER, None, None, None, None,
      "Song: Chimera sings the whole song by itself. Live: you sing it on the APC Key 25 plugged into the Pi, as in the Voice lab. "
      "Play starts the backing track; each key sings the words due at that moment, at that key's pitch; hold a key to sing the words "
      "that follow. This page on the computer makes the voice, exactly as the Voice lab (keep it open; click on it once so it may sound); "
      "the APC can be plugged into the Pi or into this computer. The projector adds small keys with the falling notes in the bottom-right corner.",
      keys={"song": "Song", "live": "Live"}),
    p("song", "Song", SINGER, None, None, None, None, "What Chimera sings. Another song starts from the beginning.", choices=singer.choices),
    p("view", "Chimera", SINGER, None, None, None, None, "What you see of Chimera: the head in 3D (still, or roaming slowly round the picture), the whole body in 3D, or the head from the side.",
      keys={"head": "3D head", "roam": "Roaming head", "body": "3D body", "flat": "Side view"}),
    p("voice", "Voice", SINGER, None, None, None, None, "The throat that sings. Another voice starts the song again.",
      keys={"male": "Man", "female": "Woman", "child": "Child"}),
    p("ring", "Ring", SINGER, None, None, None, None, "The singer's ring: a narrowed throat gives a piercing, operatic tone. Changing it starts the song again.",
      keys={"off": "Off", "on": "On"}),
    p("output", "Sound from", SINGER, None, None, None, None,
      "Pi: from the projector, or whatever is connected to the Pi. This computer: this page plays it, in step with the projector; keep it open. "
      "Not used in Live: there this page always makes the voice.",
      keys={"pi": "Pi", "pc": "This computer"}),
    p("singer", "Chimera volume (%)", SINGER, 0, 150, 5, (0, 150, 5), "How loud Chimera sings."),
    p("music", "Backing track", SINGER, None, None, None, None, "The music of the song with it.", keys={"on": "On", "off": "Off"}),
    p("music_level", "Backing volume (%)", SINGER, 0, 150, 5, (0, 150, 5), "How loud the backing track is."),
    p("delay", "Sound delay (ms)", SINGER, 0, 2000, 10, (0, 1000, 10),
      "How long the sound waits for the picture on the projector. Higher if the mouth comes after the sound, lower if it comes before. "
      "Live: the sound doesn't wait; the lyrics and falling notes are drawn this much ahead instead, so the notes land when you hear that moment. "
      "A Bluetooth speaker adds its own delay, so it needs a lower value."),    # How the 3D head looks and moves: only shown (and on the Chimera tab) for the looks in areas
    p("size", "Size (%)", SINGER, 20, 400, 5, (30, 300, 5), "How big the head is: 100 is the height of the picture.", areas=["roam"]),
    p("wander", "Wander (%)", SINGER, 0, 400, 5, (0, 250, 5), "How far it wanders round the picture. 0 keeps it in the middle.", areas=["roam"]),
    p("speed", "Speed (%)", SINGER, 5, 800, 5, (10, 400, 5), "How fast it wanders, turns and tilts.", areas=["roam"]),
    p("turn", "Turn (°)", SINGER, 0, 180, 1, (0, 120, 1), "How far it turns to each side: 0 always from the same angle, 90 from the front to the side.", areas=["roam"]),
    p("tilt", "Tilt (°)", SINGER, 0, 90, 1, (0, 45, 1), "How far it leans over sideways.", areas=["roam"]),
    p("nod", "Up and down (%)", SINGER, 0, 200, 5, (0, 150, 5), "How far the view drifts above and below the head.", areas=["roam"]),
    p("pulse", "Pulse (%)", SINGER, 0, 400, 5, (0, 250, 5), "How much it jumps nearer on each syllable, and a little on each beat.", areas=["roam"]),
    p("sing_zoom", "Nearer when singing (%)", SINGER, 0, 400, 5, (0, 250, 5), "How much nearer it comes while it sings.", areas=["roam"]),
    p("jumps", "Quick moves (%)", SINGER, 0, 100, 5, (0, 100, 5), "Now and then it moves quickly to another place, size and angle: how often. 0: never.", areas=["roam"]),
    p("shake", "Shake (%)", SINGER, 0, 200, 5, (0, 150, 5), "It shakes on loud, high notes.", areas=["roam"]),
    p("inner", "Throat and tongue (%)", SINGER, 0, 300, 5, (0, 200, 5), "How bright the inside is: throat, tongue, brain and spine.", areas=["head", "roam"]),
    p("bone", "Skull and jaw (%)", SINGER, 0, 300, 5, (0, 200, 5), "How bright the bones are.", areas=["head", "roam"]),
    p("outline", "Side outline (%)", SINGER, 0, 300, 5, (0, 200, 5), "How bright the outline of the face from the side is.", areas=["head", "roam"]),
    p("shell", "Head lines (%)", SINGER, 0, 300, 5, (0, 200, 5), "How bright the round lines of the head are.", areas=["head", "roam"]),
    p("features", "Face (%)", SINGER, 0, 300, 5, (0, 200, 5), "How bright the eyes, nose, ears and lips are. Over 100 they turn blue and wider.", areas=["head", "roam"]),
    p("particles", "Air particles", SINGER, None, None, None, None, "The air through the throat as moving particles.", areas=["head", "roam"], keys={"on": "On", "off": "Off"}),
    p("pressure", "Pressure colours", SINGER, None, None, None, None, "The airway coloured by the air pressure in it.", areas=["head", "roam"], keys={"on": "On", "off": "Off"}),
    p("grid", "Airway grid", SINGER, None, None, None, None, "The grid lines of the airway brighter.", areas=["head", "roam"], keys={"on": "On", "off": "Off"}),
    p("calipers", "Narrowest point", SINGER, None, None, None, None, "The narrowest point of the throat measured, in cm.", areas=["head", "roam"], keys={"on": "On", "off": "Off"}),
    p("lip_skin", "Lip skin", SINGER, None, None, None, None, "The skin round the lips.", areas=["head", "roam"], keys={"on": "On", "off": "Off"}),
    p("mouth_words", "Word at the mouth", SINGER, None, None, None, None, "The sung syllable, coming out of the mouth.", areas=["head", "roam"], keys={"on": "On", "off": "Off"}),
    p("big_word", "Big word", SINGER, None, None, None, None, "The sung syllable in big letters beside the head.", areas=["head", "roam"], keys={"on": "On", "off": "Off"}),
    p("colours", "Colours", SINGER, None, None, None, None,
      "Chimera's own colours, or every line, word and number in shades of red (its colours become different reds).",
      areas=["head", "roam", "body", "flat"], keys={"chimera": "Chimera's own", "red": "Reds"}),
    p("readouts", "Readouts", SINGER, None, None, None, None,
      "Chimera's numbers at the right: formants, note, and what the tongue, jaw, lips and soft palate do.", areas=["head", "roam"], keys={"on": "On", "off": "Off"}),
]

SETTINGS = {"trail": TRAIL_PARAMS, "mosh-person": MOSH_PARAMS, "body-swap": SWAP_PARAMS, "blocked": BLOCKED_PARAMS}      # task -> its settings

KARAOKE_PARAMS = [
    p("tempo", "Tempo (bpm)", KARAOKE, 30, 300, 1, (100, 180, 1),
      "Speed of the lyrics and the click track, in beats per minute. The Bortom allt recording is about 120."),
    p("intro", "Intro (s)", KARAOKE, 0, 600, 0.5, (0, 40, 0.5),
      "Seconds from the start until the first word is sung. The Bortom allt recording starts singing at 35 s."),
    p("lead", "Lead (s)", KARAOKE, 0, 5, 0.1, (0, 1, 0.1),
      "How far the lyrics run ahead of the sound, to make up for the delay before the picture reaches the projector."),
]

# What each task does: in the overview (i), and above the settings in the (i) beside the effect name in Visual settings.
TASK_INFO = {
    "feed": "The plain camera picture, without any effect.",
    "trail": "The person leaves a trail behind that fades out: frozen copies, thin outlines, swirling liquid colour, or a soft echo.",
    "mosh-person": "Datamoshing around the person, in one of three areas: the person with a short trail, only the inside "
                   "of the person, or the background where they have been. What moves smears and breaks into blocks.",
    "blocked": "Blurs people out to a pale or red shape, like the block in Black Mirror's White Christmas. Only the person: "
               "what they hold in front of them, such as a guitar, a microphone or a bag, normally stays visible.",
    "body-swap": "Cut-outs in the shape of the person slide sideways over them, filled with the room beside them, and the "
                 "person repeats or slides out of their own outline. Upright sections of the body break loose. Two people can end up in each other's outline.",
    "mosh": "Datamoshing on the whole picture. Everything that moves smears, and the picture resets every 20 seconds.",
    "echo": "Everything that moves leaves a soft, see-through echo behind it. Still things stay sharp.",
    "personface": "Draws boxes around people and faces.",
    "track": "Draws a box around each person with a number that stays with them, and a line where they walked.",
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
    "trail": "which of the four styles, its colour, how often, how long, how see-through, and how it fades.",
    "blocked": "white or red, TV noise on or off, and how blurred it is.",
    "body-swap": "whether the cut-outs can leave the person, how long each thing plays, how much glides or jumps, how many sections break loose, and how far "
                 "it reaches to the side and back in time.",
    "mosh-person": "which area is moshed, how blocky and smeared it gets, how often it resets, and how long the trail stays and how it ends.",
}

# (i) texts for the options that aren't numbers.
OPTION_INFO = {
    "singer": "Chimera, a simulated throat, sings a song as a layer on top of the visuals: the lyrics scroll in the middle and it sings "
              "in the corner. It goes on singing when the effect below changes. The sound comes from the Pi, or from this page.",
    "look": "Old VHS tape look on top of whatever is running, lyrics included. default = normal, heavy = strong. "
            "Changes right away, without restarting the effect. Adds a little delay.",
    "karaoke": "Lyrics and score of Bortom allt on top of whatever is running, with a click track. "
               "Switches right away, without restarting the effect. The song starts from the beginning each time.",
}


def default_of(param):
    """The setting's value in its script, as text ('' if it can't be found)."""
    name = param["key"].upper()
    text = param["source"].read_text()
    m = (re.search(rf'^    {name}="([^"]*)",', text, re.M) or re.search(rf'^    {name}="?([\w.]+)"?,', text, re.M)          # DEFAULTS in body_swap.py
         or re.search(rf'^{name} = float\(os\.environ\.get\("\w+"\) or ([\d.]+)\)', text, re.M)
         or re.search(rf'^{name} = "?([\w.]+)"?', text, re.M))
    return re.sub(r"\.0$", "", m.group(1)) if m else ""


def for_page(param):
    texts = allowed(param) if callable(param["choices"]) else None       # value -> what it is called
    return {**{k: v for k, v in param.items() if k != "source"}, "default": default_of(param),
            **({"choices": list(texts), "texts": texts} if texts else {})}


def allowed(param):
    """The choices of a setting; some are looked up anew each time (songs, videos)."""
    return param["choices"]()[param["key"].upper()] if callable(param["choices"]) else param["choices"]


def check(param, value):
    """Text from the page -> a safe value for vis. Raises ValueError with a message for the user."""
    label = param["label"]
    if param["choices"]:
        if value not in allowed(param):
            raise ValueError(f"{label} must be one of: {', '.join(allowed(param))}")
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
