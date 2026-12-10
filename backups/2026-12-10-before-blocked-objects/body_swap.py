#!/usr/bin/env python3
"""
Body swap: your outline is a window that shows another part of the picture, or you from a few seconds ago.

Panasonic feed (/aw-e600) -> Hailo YOLOv8 segmentation finds people -> MediaMTX /aw-person

Run (aw_e600_feed.sh must be running; nothing else may use the Hailo):
  vis show body-swap                        vis show body-swap boxes=0 pace=1.5
View on your PC at:
  http://192.168.1.18:8889/aw-person

The room stays as it is, and the outline always follows the real person. What shows inside it changes every PACE
seconds, with a jump or a slide. With SHOW=person (the default) that is only ever the person, cut off at their outline now:
  normal   the person themself, for a share of the time (NORMAL)
  lag      the person as they are now, with one to three earlier ones over them, each a bit further behind
  shift    the person, with themself moved a little to the side over them
  repeat   slices of the person repeated next to each other
  swap     with two or more people: the next one over each one
With SHOW=all the outline is a window on the whole picture, so it can fill with the wall too:
  normal   as above
  beside   the same picture from a spot to the side: the wall, or half of the person
  past     the person from up to BACK seconds ago, still moving, placed over where they are now
  repeat   slices of the person repeated next to each other
  swap     with two or more people: each one shows in the next one's outline
On top of that come BOXES upright strips that hold a moment and then jump: two parts of the body that trade places, the
person from the past, or (SHOW=all) a piece from beside them. WHERE says whether they are cut off at the outline.
Made 2026-12-10 after a clip the user liked.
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
    SHOW="person",     # inside the outline: "person" = only ever the person, "all" = also the wall
    WHERE="inside",    # the strips: "inside" = cut off at the person's outline, "outside" = also next to them
    BOXES=4,           # how many strips at most; 0 = only the outline
    BOX_SIZE=15,       # how wide the strips are, in % of the person's width
    PACE=0.8,          # average seconds before something else shows
    SHIFT=100,         # how far to the side the picture is taken from, in % of the person's width
    BACK=3.0,          # how many seconds back the past goes at most
    NORMAL=25,         # % of the changes that go back to the normal person (the boxes go on)
)
CHOICES = {"SHOW": ("person", "all"), "WHERE": ("inside", "outside")}
MIN_AREA = 1500        # pixels; smaller person outlines are ignored (false detections)
SMALL_HOLE = 0.03      # holes in an outline up to this share of its size are filled
SLIDE = (0.25, 0.9)    # seconds a slide takes; half of the changes slide, the others jump
MAX_BACK = 10.0        # seconds of pictures that are kept at most (about 45 MB a second)

_rng = np.random.default_rng()


def parse_settings(words, base):
    return fxlib.parse_named(words, base, CHOICES)


class Person:
    """One person in one picture: the outline, and where they are. x, y = middle and top, to find the same spot on them
    in another picture."""

    def __init__(self, mask):
        self.mask = mask
        self.left, self.top, self.width, self.height = cv2.boundingRect(mask)
        self.x, self.y = self.left + self.width // 2, self.top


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
    """A rectangle out of the picture; what is beyond an edge comes from the other side."""
    rows = np.arange(top, top + height) % picture.shape[0]
    cols = np.arange(left, left + width) % picture.shape[1]
    return picture[rows[:, None], cols]


class Scene:
    """What shows inside the outlines for a while."""

    def __init__(self, s, now, people, before):
        self.start = now
        self.end = now + s.PACE * _rng.uniform(0.4, 1.7)
        self.delay = 0.0                       # seconds back
        self.lags = []                         # lag: (seconds back, how far behind as a share of the person's width), oldest first
        self.slices = None                     # repeat: (number, width as a share of the person, from the right?)
        self.shift = (0.0, 0.0)                # taken from this far away, as a share of the person's width and height
        if _rng.random() * 100 < s.NORMAL:
            self.kind = "normal"
        elif len(people) > 1 and _rng.random() < 0.5:
            self.kind = "swap"
        elif s.SHOW == "person":
            self.kind = str(_rng.choice(["lag", "shift", "repeat"], p=[0.65, 0.15, 0.2]))
        else:
            self.kind = str(_rng.choice(["beside", "past", "repeat"], p=[0.45, 0.35, 0.2]))
        if self.kind == "lag":
            count, longest = int(_rng.integers(1, 4)), _rng.uniform(min(0.4, s.BACK), s.BACK)
            side, step = _rng.choice([-1, 1]), _rng.uniform(0.07, 0.17) * s.SHIFT / 100
            self.lags = [(longest * k / count, side * step * k) for k in range(count, 0, -1)]
        elif self.kind == "shift":
            self.shift = (_rng.choice([-1, 1]) * _rng.uniform(0.12, 0.4) * s.SHIFT / 100, 0.0)
        elif self.kind == "beside":
            self.shift = (_rng.choice([-1, 1]) * _rng.uniform(0.3, 1.1) * s.SHIFT / 100,
                          _rng.uniform(-0.25, 0.25) if _rng.random() < 0.3 else 0.0)
        elif self.kind == "past":
            self.delay = _rng.uniform(min(0.5, s.BACK), s.BACK)
            if _rng.random() < 0.3:
                self.shift = (_rng.uniform(-0.5, 0.5) * s.SHIFT / 100, 0.0)
        elif self.kind == "repeat":
            self.slices = (int(_rng.integers(2, 5)), _rng.uniform(0.12, 0.3), _rng.random() < 0.5)
        # A slide starts from where the picture is taken now; it only makes sense within the same moment.
        self.slide = _rng.uniform(*SLIDE) if _rng.random() < 0.5 else 0.0
        self.origin = before.shift_at(now) if before and not before.delay and not self.delay else (0.0, 0.0)

    def shift_at(self, now):
        if not self.slide:
            return self.shift
        t = min((now - self.start) / self.slide, 1.0)
        t = t * t * (3 - 2 * t)                # eases in and out
        return tuple(a + (b - a) * t for a, b in zip(self.origin, self.shift))


class Box:
    """A rectangle that stays at the same spot on the person while it lives."""

    def __init__(self, s, now, people):
        self.end = now + s.PACE * _rng.uniform(0.15, 1.3)
        self.rest = self.end + s.PACE * _rng.uniform(0.0, 0.5)         # then this place stays empty for a moment
        self.who = int(_rng.integers(len(people)))
        person = people[self.who]
        self.width = max(4, int(person.width * s.BOX_SIZE / 100 * _rng.uniform(0.4, 1.6)))
        self.height = person.height + 2        # many run all the way from head to feet, the rest are a good part of that
        self.y = -1                            # x, y: from the person's middle and top
        if _rng.random() < 0.5:
            self.height = max(int(person.height * _rng.uniform(0.35, 0.8)), 2 * self.width)
            self.y = int(_rng.uniform(0, max(person.height - self.height, 1)))
        self.x = self._column(person)
        if s.WHERE == "outside":
            self.x += int(_rng.uniform(-0.6, 0.6) * person.width)
        self.kind = str(_rng.choice(["trade", "past"]) if s.SHOW == "person" else
                        _rng.choice(["trade", "beside", "past"], p=[0.4, 0.2, 0.4]))
        self.delay = _rng.uniform(min(0.3, s.BACK), s.BACK) if self.kind == "past" else 0.0
        self.other = None                      # trade: the spot on the person it trades places with
        if self.kind == "trade":
            self.other = (self._column(person), self.y)
        elif self.kind == "beside":
            self.other = (self.x + int(_rng.choice([-1, 1]) * _rng.uniform(0.8, 1.4) * person.width * max(s.SHIFT, 30) / 100), self.y)

    def _column(self, person):
        """The left edge of the strip around a random place on the body; wide parts of the body are picked more often."""
        xs = np.nonzero(person.mask[person.top:person.top + person.height:4, person.left:person.left + person.width:4])[1]
        return int(xs[_rng.integers(len(xs))]) * 4 + person.left - person.x - self.width // 2


def make_effect(s):
    """The per-frame effect: effect(frame, objects, geometry) -> picture to show. s: the settings, which may change
    between frames."""
    history = []                               # (time, frame, [(x, y) of each person], outline of all), oldest first
    state = {"scene": None}
    boxes = []

    def back(delay, now):
        """The picture from that long ago (or the oldest there is), where the people were in it, and their outlines."""
        for then in reversed(history):
            if now - then[0] >= delay:
                return then[1:]
        return history[0][1:]

    def draw_box(out, person, box, now, at, source):
        """The box at spot `at` on the person shows what is at spot `source`."""
        _, picture, _, body = history[-1]
        dx = dy = 0
        if box.delay:
            picture, spots, body = back(box.delay, now)
            if box.who < len(spots):
                dx, dy = spots[box.who][0] - person.x, spots[box.who][1] - person.y
        height, width = out.shape[:2]
        left, top = person.x + at[0], person.y + at[1]
        x0, y0, x1, y1 = max(left, 0), max(top, 0), min(left + box.width, width), min(top + box.height, height)
        if x0 >= x1 or y0 >= y1:
            return
        spot = (person.x + source[0] + (x0 - left) + dx, person.y + source[1] + (y0 - top) + dy, x1 - x0, y1 - y0)
        new = piece(picture, *spot)
        where = person.mask[y0:y1, x0:x1] if s.WHERE == "inside" else None
        if s.SHOW == "person":                 # only where the source shows a person
            source_body = piece(body, *spot)
            where = source_body if where is None else cv2.bitwise_and(where, source_body)
        if where is None:
            out[y0:y1, x0:x1] = new
        else:
            cv2.copyTo(new, where, out[y0:y1, x0:x1])

    def draw_lag(out, person, i, scene, now):
        """The earlier ones over the person, the oldest at the bottom. They are where they really were, but at most half a
        body away, so something of them always falls inside the outline; plus a step to the side each, so that they also
        show on somebody who stands still."""
        area = slice(person.top, person.top + person.height), slice(person.left, person.left + person.width)
        for delay, step in scene.lags:
            picture, spots, body = back(delay, now)
            if i >= len(spots):
                continue
            real = spots[i][0] - person.x, spots[i][1] - person.y
            limit = person.width // 2, person.height // 5
            grow = min((now - scene.start) / scene.slide, 1.0) if scene.slide else 1.0
            shown = (max(-limit[0], min(limit[0], real[0])) + int(step * person.width * grow), max(-limit[1], min(limit[1], real[1])))
            spot = (person.left + real[0] - shown[0], person.top + real[1] - shown[1], person.width, person.height)
            cv2.copyTo(piece(picture, *spot), cv2.bitwise_and(person.mask[area], piece(body, *spot)), out[area])

    def fill_outline(out, people, i, scene, now):
        person = people[i]
        if scene.lags:
            return draw_lag(out, person, i, scene, now)
        _, picture, _, body = history[-1]
        dx = dy = 0
        if scene.delay:
            picture, spots, body = back(scene.delay, now)
            if i < len(spots):
                dx, dy = spots[i][0] - person.x, spots[i][1] - person.y
        elif scene.kind == "swap":
            other = people[(i + 1) % len(people)]
            dx, dy = other.x - person.x, other.y - person.y
        share = scene.shift_at(now)
        dx, dy = dx + int(share[0] * person.width), dy + int(share[1] * person.height)
        if not (dx or dy or scene.delay or scene.slices):
            return
        left, top, width, height = person.left, person.top, person.width, person.height
        new = piece(picture, left + dx, top + dy, width, height)
        body = piece(body, left + dx, top + dy, width, height)
        if scene.slices:
            count, size, from_right = scene.slices
            size = max(4, int(size * width))
            source = np.arange(width)
            source = np.where(source < count * size, source % size, source - (count - 1) * size)
            if from_right:
                source = width - 1 - source[::-1]
            new, body = new[:, source], body[:, source]
        area = slice(top, top + height), slice(left, left + width)
        where = person.mask[area]
        if s.SHOW == "person":                 # where the source has no person, the person themself stays
            where = cv2.bitwise_and(where, body)
        cv2.copyTo(new, where, out[area])

    def effect(frame, objects, geometry):
        height, width = frame.shape[:2]
        now = time.monotonic()
        people = find_people(objects, geometry, width, height)
        everybody = np.zeros((height, width), dtype=np.uint8)
        for p in people:
            everybody |= p.mask
        history.append((now, frame, [(p.x, p.y) for p in people], everybody))
        while now - history[0][0] > min(s.BACK, MAX_BACK) + 0.5:
            del history[0]
        out = frame.copy()
        if not people:
            return out

        scene = state["scene"]
        if scene is None or now >= scene.end:
            scene = state["scene"] = Scene(s, now, people, scene)
        for i in range(len(people)):
            fill_outline(out, people, i, scene, now)

        del boxes[s.BOXES:]
        while len(boxes) < s.BOXES:
            boxes.append(Box(s, now, people))
        for i, box in enumerate(boxes):
            if now >= box.rest:
                box = boxes[i] = Box(s, now, people)
            if now >= box.end or box.who >= len(people):
                continue
            person = people[box.who]
            here = (box.x, box.y)
            draw_box(out, person, box, now, here, box.other or here)
            if box.kind == "trade":
                draw_box(out, person, box, now, box.other, here)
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
