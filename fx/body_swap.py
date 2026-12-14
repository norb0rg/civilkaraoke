#!/usr/bin/env python3
"""
Body swap: cut-outs in the shape of the person slide sideways over them, filled with the room or with themself.

Panasonic feed (/aw-e600) -> Hailo YOLOv8 segmentation finds people -> MediaMTX /aw-person

Run (aw_e600_feed.sh must be running; nothing else may use the Hailo):
  vis show body-swap                        vis show body-swap longest=8 where=inside
View on your PC at:
  http://192.168.1.18:8889/aw-person

Made after a clip the user liked (~/Videos/ScreenRecording_12-09-2026 16-43-44_1.mov), studied frame by frame. All cuts
have the shape of the person, there are no boxes, and they move only sideways (UP_DOWN), in small jumps by default (GLIDE=0). One of these at a time:
  normal   the person themself, for a share of the time (NORMAL)
  window   the outline shows the picture from further to the side: half of the person, or only the room
  leave    a cut-out filled with room slides off the person, or onto them; the person shows around it
  repeat   copies of the person stacked sideways inside the outline, that slide together into one
  past     the person from up to BACK seconds ago slides into the outline
  swap     with two or more people: one slides into the outline of another
Each plays for SHORTEST to LONGEST seconds, never the same one twice in a row. They either glide or jump. A glide is never
even: it speeds up, hesitates, sways, and now and then jerks out of place for a few pictures. One that jumps keeps finding
new places, sometimes at once, sometimes after a wait. How nervous it is and how far it jerks differs each time (Motion).
On top of that the person breaks up: up to LAYERS upright sections of them, from head to feet, go their own way for a
while. A section has straight sides or sides in the shape of the person, may wander across the body, and never leaves the
outline. What it shows, also when the person is normal otherwise:
  shift    the person, moved to the side and a little up or down
  room     the room beside the person
  past     the person from a moment ago
  repeat   the part of the person next to it once more
"""

import os
import sys
import time
from types import SimpleNamespace

import cv2
import numpy as np

import fxlib

# ---- Settings (all can be changed as name=value, also while it runs: vis set boxes=8) -------------------------
DEFAULTS = SimpleNamespace(
    WHERE="outside",   # the cut-outs: "outside" = they can slide off the person, "inside" = cut off at the outline
    SHORTEST=1.5,      # each thing that happens lasts at least this many seconds
    LONGEST=5.0,       # and at most this many; how long is drawn anew each time
    NORMAL=30,         # % of the changes that go back to the normal person
    GLIDE=0,           # % of the changes that glide; the others jump (sideways jitter)
    SHIFT=40,          # how far to the side things move, in %; 100 = about the width of the person
    BACK=3.0,          # how many seconds back the past goes at most
    LAYERS=3,          # how many upright sections go their own way at most; 0 = none
    LAYER_SIZE=25,     # how wide they are, in % of the person's width; they vary around this
)
CHOICES = {"WHERE": ("inside", "outside")}
UP_DOWN = False        # True = things also move a little up and down; off: only sideways (the user found up and down looked fake)
MIN_AREA = 1500        # pixels; smaller person outlines are ignored (false detections)
SMALL_HOLE = 0.03      # holes in an outline up to this share of its size are filled
MAX_BACK = 10.0        # seconds of pictures that are kept at most (about 35 MB a second)

_rng = np.random.default_rng()


def parse_settings(words, base):
    return fxlib.parse_named(words, base, CHOICES)


def play_time(s):
    """How long the next thing lasts, in seconds. Short ones are drawn a little more often than long ones."""
    low, high = sorted((max(s.SHORTEST, 0.1), max(s.LONGEST, 0.1)))
    return float(np.exp(_rng.uniform(np.log(low), np.log(high))))


def another(kinds, chances, last):
    """One of the kinds at random, but not the last one again."""
    chances = np.array([0.0 if kind == last else chance for kind, chance in zip(kinds, chances)])
    return str(_rng.choice(kinds, p=chances / chances.sum()))


class Person:
    """One person in one picture: the outline, and where they are. x, y = middle and top, to find the same spot on them
    in another picture."""

    def __init__(self, mask):
        self.mask = mask
        self.left, self.top, self.width, self.height = cv2.boundingRect(mask)
        self.x, self.y = self.left + self.width // 2, self.top
        self.picture_width = mask.shape[1]


def find_people(objects, geometry, width, height):
    """Everybody in the picture, from left to right."""
    people = []
    for one in objects:
        if one[0] == fxlib.PERSON:
            mask = fxlib.person_mask([one], *geometry, width, height, 0)
            if cv2.countNonZero(mask) >= MIN_AREA:
                fxlib.fill_holes(mask, SMALL_HOLE)          # a tie, or something held
                people.append(Person(mask))
    return sorted(people, key=lambda p: p.x)


def piece(picture, left, top, width, height):
    """A rectangle out of the picture; beyond an edge it is mirrored."""
    def mirrored(start, count, size):
        i = np.arange(start, start + count) % (2 * size)
        return np.where(i < size, i, 2 * size - 1 - i)
    return picture[mirrored(top, height, picture.shape[0])[:, None], mirrored(left, width, picture.shape[1])]


class Motion:
    """How something gets from A to B in a lively way: its own uneven speed, a slow sway around the way there, and
    glitches, when it is somewhere else for a few pictures. Something that jumps also moves to new places and stays there
    for a while. Every one has its own character: how nervous, how far, how fast."""

    def __init__(self, start, length, glitches, jump=0.0):
        """glitches: how many bursts a second, on average. jump: how far the new places are, as a share of the person's
        width; 0 = it glides."""
        self.start, self.length, self.jumps = start, length, bool(jump)
        # Uneven speed: smooth noise, slow at both ends, added up to the way covered so far (0..1).
        points = max(16, min(int(length * 20), 400))
        calm = max(3, int(points * min(0.25, 0.3 / length)))
        noise = np.convolve(_rng.normal(size=points + 2 * calm), np.ones(calm) / np.sqrt(calm), "same")[calm:-calm]
        speed = np.exp(1.1 * noise) * (0.15 + np.sin(np.pi * np.linspace(0, 1, points)))
        way = np.concatenate([[0.0], np.cumsum(speed)])
        self.way = way / way[-1]
        # Sway: two slow waves each way, (size, turns a second, where it begins); x in widths, y in heights.
        self.sway = [[(size * _rng.uniform(0.4, 1.0), _rng.uniform(*speeds), _rng.uniform(0, 2 * np.pi))
                      for speeds in ((0.2, 0.6), (0.7, 1.5))] for size in (0.035, 0.018)]
        self.glitches = []                     # (from, to, x, y): each burst is one to three jerks right after each other
        nervous, far, slow = np.exp(_rng.normal(0, 0.7)), _rng.uniform(0.05, 0.22), _rng.uniform(0.7, 2.0)
        fits = start + _rng.uniform(0, length, int(_rng.integers(1, 2 + int(length / 2))))        # most bursts come in fits
        for _ in range(int(_rng.poisson(min(glitches * nervous, 5) * length))):
            at = _rng.choice(fits) + _rng.normal() * 0.3 if _rng.random() < 0.65 else start + _rng.uniform(0, length)
            for _ in range(int(_rng.integers(1, 5))):
                till = at + slow * _rng.uniform(0.04, 0.13)
                up = _rng.normal() * 0.05 if UP_DOWN and _rng.random() < 0.5 else 0.0
                self.glitches.append((at, till, _rng.normal() * far, up))
                at = till
        self.places = [(start, 0.0, 0.0)]      # (from when, x, y)
        wait, at = _rng.uniform(0.3, 1.2), start
        while jump:
            at += min(max(wait * np.exp(_rng.normal(0, 0.8)), 0.08), 4.0)
            if at >= start + length:
                break
            home = _rng.random() < 0.2
            self.places.append((at, 0.0, 0.0) if home else (at, _rng.normal() * jump, _rng.normal() * 0.04 if UP_DOWN else 0.0))

    def at(self, now):
        """(way covered 0..1, x, y): x and y come on top, as shares of the person's width and height."""
        t = min(max((now - self.start) / self.length, 0.0), 1.0)
        way = float(np.interp(t * (len(self.way) - 1), np.arange(len(self.way)), self.way))
        fade = min(1.0, 4 * t, 4 * (1 - t))    # no sway at the ends, so that the next one can go on from there
        if self.jumps:                         # a jitter does not sway in between: it stays put until the next jump
            fade = 0.0
        x, y = (fade * sum(size * np.sin(2 * np.pi * turns * (now - self.start) + begin) for size, turns, begin in waves)
                for waves in self.sway)
        _, px, py = next(place for place in reversed(self.places) if place[0] <= now or place is self.places[0])
        x, y = x + px, (y + py if UP_DOWN else 0.0)
        for begin, end, gx, gy in self.glitches:
            if begin <= now < end:
                return way, x + gx, y + gy
        return way, x, y


class Layer:
    """One cut-out in the shape of a person. cut, moved: (from, to) how far the cut-out itself, and the picture in it, are
    moved to the side while the scene lasts, as a share of the person's width. rise: the same up (-) or down (+) for the
    picture, as a share of the height. late: seconds it is behind the others."""

    def __init__(self, cut=(0.0, 0.0), moved=(0.0, 0.0), inside=False, rise=(0.0, 0.0), late=0.0):
        self.cut, self.moved, self.inside, self.rise, self.late = cut, moved, inside, rise, late


class Scene:
    """What happens to the people for a while."""

    def __init__(self, s, now, people, before):
        self.start = now
        glide = _rng.random() * 100 < s.GLIDE
        self.length = play_time(s)
        self.end = now + self.length
        self.delay = 0.0                       # past: seconds back
        self.pair = None                       # swap: (whose outline, who slides into it)
        self.layers = []
        reach = s.SHIFT / 100
        self.motion = Motion(now, self.length, 0.7 if glide else 1.5, 0.0 if glide else 0.35 * reach)
        last = before.effect if before else None
        # Towards the side where the picture has the most room beside the person, most of the time.
        one = people[int(_rng.integers(len(people)))]
        room_left = one.left > one.picture_width - one.left - one.width
        side = (1 if room_left else -1) * (1 if _rng.random() < 0.7 else -1)      # 1 = things move to the right

        if _rng.random() * 100 < s.NORMAL and before and before.kind != "normal":
            self.kind, self.effect = "normal", last
            return
        if len(people) > 1 and _rng.random() < 0.5:
            self.kind = "swap"
        else:
            self.kind = another(["window", "leave", "repeat", "past"], [0.35, 0.3, 0.2, 0.15 if s.BACK > 0 else 0.0], last)
        self.effect = self.kind                # the last thing that happened, also while the person is normal after it

        if self.kind == "window":
            far = side * reach * (_rng.uniform(0.2, 0.55) if _rng.random() < 0.5 else _rng.uniform(0.8, 1.2))
            rise = _rng.uniform(-0.18, 0.18) if UP_DOWN and _rng.random() < 0.4 else 0.0
            moved, up = ((0.0, far), (0.0, rise)) if glide else ((far, far), (rise, rise))
            if _rng.random() < 0.4:            # back to the person instead of away
                moved, up = moved[::-1], up[::-1]
            self.layers = [Layer(moved=moved, rise=up)]
        elif self.kind == "leave":
            away = -side * reach * _rng.uniform(0.6, 1.3)
            path = (0.0, away) if _rng.random() < 0.5 else (away, 0.0)
            if not glide:
                path = (away * _rng.uniform(0.15, 0.6),) * 2
            room = side * max(reach, 0.3) * _rng.uniform(1.0, 1.3)
            self.layers = [Layer(cut=path, moved=(room, room * _rng.uniform(0.85, 1.15)))]
        elif self.kind == "repeat":
            step = side * reach * _rng.uniform(0.12, 0.28)
            for k in range(1, int(_rng.integers(2, 5))):
                path = (step * k, 0.0 if glide else step * k)
                self.layers.append(Layer(cut=path, moved=path, inside=True, late=0.07 * k))
        elif self.kind == "past":
            self.delay = _rng.uniform(min(0.5, s.BACK), s.BACK)
            self.layers = [Layer(moved=(side * reach if glide else 0.0, 0.0))]
        else:
            who = int(_rng.integers(len(people)))
            other = int(_rng.choice([i for i in range(len(people)) if i != who]))
            self.pair = who, other
            self.layers = [Layer(moved=(0.0 if glide else 1.0, 1.0))]      # here 1 = all the way from the other one


def moved_mask(mask, dx):
    """The mask moved dx pixels to the side; what comes in is empty."""
    new = np.zeros_like(mask)
    if 0 <= dx < mask.shape[1]:
        new[:, dx:] = mask[:, :mask.shape[1] - dx]
    elif -mask.shape[1] < dx < 0:
        new[:, :dx] = mask[:, -dx:]
    return new


class Section:
    """An upright part of one person that goes its own way for a while. Places, sizes and moves are shares of the person's
    width; up and down of their height."""

    def __init__(self, s, now, people, last=None):
        self.start = now
        glide = _rng.random() * 100 < s.GLIDE
        self.length = play_time(s)
        self.rest = now + self.length + play_time(s) * _rng.uniform(0.0, 0.5)    # then this one is gone for a moment
        self.motion = Motion(now, self.length, 0.8 if glide else 1.5, 0.0 if glide else 0.25 * s.SHIFT / 100)
        self.who = int(_rng.integers(len(people)))
        self.kind = another(["shift", "room", "past", "repeat"], [0.3, 0.25, 0.25, 0.2], last)
        self.size = s.LAYER_SIZE / 100 * _rng.uniform(0.4, 1.7)
        self.shaped = _rng.random() < 0.5      # sides in the shape of the person instead of straight
        # Straight: the left side, from the person's left. Shaped: how far the outline is moved for the first side.
        begin = _rng.uniform(0.05, 0.95) - self.size / 2 if not self.shaped else _rng.choice([-1, 1]) * _rng.uniform(0.03, 0.5)
        self.place = (begin, begin + (_rng.uniform(-0.35, 0.35) if glide and _rng.random() < 0.6 else 0.0))
        reach, side = s.SHIFT / 100, _rng.choice([-1, 1])
        self.delay = 0.0
        self.rise = _rng.uniform(-0.15, 0.15) if UP_DOWN and _rng.random() < 0.4 else 0.0
        if self.kind == "shift":
            move = side * reach * _rng.uniform(0.15, 0.6)
        elif self.kind == "room":
            move = side * max(reach, 0.3) * _rng.uniform(1.0, 1.3)
        elif self.kind == "past":
            self.delay = _rng.uniform(min(0.3, s.BACK), s.BACK)
            move = side * reach * _rng.uniform(0.0, 0.15)
        else:
            move = side * self.size
        self.move = (move * _rng.uniform(0.3, 0.9) if glide and self.kind == "shift" else move, move)

    def at(self, now):
        """(place, to the side, up or down) now."""
        way, x, y = self.motion.at(now)
        place, move = (a + (b - a) * way for a, b in (self.place, self.move))
        return place + x, move + x, self.rise + y


def make_effect(s):
    """The per-frame effect: effect(frame, objects, geometry) -> picture to show. s: the settings, which may change
    between frames."""
    history = []                               # (time, frame, [(x, y) of each person]), oldest first
    state = {"scene": None}
    sections = []

    def back(delay, now):
        """The picture from that long ago (or the oldest there is), and where the people were in it."""
        for taken, picture, spots in reversed(history):
            if now - taken >= delay:
                return picture, spots
        return history[0][1:]

    def draw(out, picture, person, cut, down, dx, dy, inside):
        """The shape of the person, moved by cut, down, filled with the picture moved by dx, dy."""
        left, right = max(person.left + cut, 0), min(person.left + cut + person.width, out.shape[1])
        top, bottom = max(person.top + down, 0), min(person.top + down + person.height, out.shape[0])
        if left >= right or top >= bottom:
            return
        where = person.mask[top - down:bottom - down, left - cut:right - cut]
        if inside:
            where = cv2.bitwise_and(where, person.mask[top:bottom, left:right])
        new = piece(picture, left - dx, top - dy, right - left, bottom - top)
        cv2.copyTo(new, where, out[top:bottom, left:right])

    def draw_section(out, frame, person, one, now):
        place, move, rise = one.at(now)
        left, top, width, height = person.left, person.top, person.width, person.height
        size = max(2, int(one.size * width))
        rows = slice(top, top + height)
        where = person.mask[rows, left:left + width].copy()
        if one.shaped:
            # What lies between the outline moved by `first` and by `second`.
            first = int(place * width)
            second = first + (size if place > 0 else -size)
            where &= moved_mask(where, first)
            where &= 1 - moved_mask(person.mask[rows, left:left + width], second)
        else:
            first = int(place * width)
            where[:, :max(first, 0)] = 0
            where[:, max(first + size, 0):] = 0
        picture, dx, dy = frame, int(move * width), int(rise * height)
        if one.delay:
            picture, spots = back(one.delay, now)
            if one.who < len(spots):           # to where the person is now
                dx, dy = dx + person.x - spots[one.who][0], dy + person.y - spots[one.who][1]
        cv2.copyTo(piece(picture, left - dx, top - dy, width, height), where, out[rows, left:left + width])

    def effect(frame, objects, geometry):
        height, width = frame.shape[:2]
        now = time.monotonic()
        people = find_people(objects, geometry, width, height)
        history.append((now, frame, [(p.x, p.y) for p in people]))
        while now - history[0][0] > min(s.BACK, MAX_BACK) + 0.5:
            del history[0]
        out = frame.copy()
        if not people:
            return out

        scene = state["scene"]
        if scene is None or now >= scene.end or (scene.pair and max(scene.pair) >= len(people)):
            scene = state["scene"] = Scene(s, now, people, scene)
        picture, spots = back(scene.delay, now) if scene.delay else (frame, None)
        for i, person in enumerate(people):
            if scene.pair and i != scene.pair[0]:
                continue
            for layer in scene.layers:
                way, x, y = scene.motion.at(now - layer.late)
                cut, moved, rise = (a + (b - a) * way for a, b in (layer.cut, layer.moved, layer.rise))
                # A cut-out that can move sways itself, with what is in it; otherwise only what is in it sways.
                cut, down = (int((cut + x) * person.width), int(y * person.height)) if layer.cut != (0.0, 0.0) else (0, 0)
                dx, dy = int((moved + x) * person.width), int((rise + y) * person.height)
                if scene.pair:
                    other = people[scene.pair[1]]
                    dx += int(moved * (person.x - other.x - person.width))
                    dy += int(moved * (person.y - other.y))
                elif spots and i < len(spots):                  # the past: to where the person is now
                    dx, dy = dx + person.x - spots[i][0], dy + person.y - spots[i][1]
                draw(out, picture, person, cut, down, dx, dy, layer.inside or s.WHERE == "inside")

        del sections[s.LAYERS:]
        while len(sections) < s.LAYERS:
            sections.append(Section(s, now, people))
        for i, one in enumerate(sections):
            if now >= one.rest:
                one = sections[i] = Section(s, now, people, one.kind)
            if now < one.start + one.length and one.who < len(people):
                draw_section(out, frame, people[one.who], one, now)
        return out

    return effect


def main():
    words = sys.argv[1:] + os.environ.get("FX_SET", "").split()
    try:
        s = parse_settings(words, DEFAULTS)
    except ValueError as e:
        sys.exit(str(e))
    if words:
        print("Settings:", " ".join(words), flush=True)
    fxlib.run_person_effect("body-swap", s)


if __name__ == "__main__":
    main()
