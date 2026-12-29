#!/home/norb0rg/vision/.venv/bin/python
"""Render the Spice99 visuals.

  render.py stills [name ...] [--size 1920x1080]   still overlays -> stills/
  render.py house [name ...]                        profile 2 stills -> stills/house/
  render.py loop <name> [--sheet] [--size 1280x720] one-minute loop -> loops/  (--sheet: six frames only, no video)
  render.py loops [name ...]                        all loops (or the ones named), one after the other
  render.py list                                    what there is
"""
import argparse
import importlib
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from spice import video  # noqa: E402

LOOPS = ['riso-drift', 'sigil-dust', 'halftone-tide',              # calm filler
         'wordmark-ticker', 'globe-grid', 'emblem-seal',            # sharp and clear
         'liquid-premiere', 'plum-signal', 'drom-echo',            # mysterious and edgy
         # round 2 (2026-12-17), after the user's notes on round 1
         'misprint-stars', 'riso-alive', 'liquid-veil', 'globe-scan', 'ticker-slow',
         # round 3 (2026-12-17): liquid, dim, over the whole screen; and after the user's notes on round 2
         'liquid-flood', 'liquid-marble', 'liquid-bloom', 'liquid-oil', 'globe-solo', 'signal-color',
         'signal-echo', 'plum-haze', 'globe-calm', 'misprint-violet']


def size(s):
    w, h = s.lower().split('x')
    return int(w), int(h)


def render_stills(names, w, h, house=False):
    if house:                                   # round 5: profile 2 (Whole House) -> stills/house/
        from designs.stills_house import HOUSE as STILLS
        out = os.path.join(HERE, 'stills', 'house')
    else:
        from designs.stills import STILLS
        out = os.path.join(HERE, 'stills')
    os.makedirs(out, exist_ok=True)
    bd = video.Backdrop(start=0)
    tiles = []
    for name, d in STILLS.items():
        if names and name not in names:
            continue
        t0 = time.time()
        cv = d['fn'](w, h)
        rgba = cv.rgba8()
        cv2.imwrite(os.path.join(out, name + '.png'), cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))
        pv = cv.over(bd.at(d['backdrop'], w, h))
        cv2.imwrite(os.path.join(out, name + '-preview.jpg'), pv, [cv2.IMWRITE_JPEG_QUALITY, 90])
        tile = cv2.resize(pv, (640, 360), interpolation=cv2.INTER_AREA)
        cv2.putText(tile, name, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4)
        cv2.putText(tile, name, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        tiles.append(tile)
        print(f'{name}: {time.time() - t0:.1f}s')
    if not names:
        while len(tiles) % 3:
            tiles.append(np.zeros_like(tiles[0]))
        cv2.imwrite(os.path.join(out, 'sheet.jpg'),
                    np.vstack([np.hstack(tiles[k:k + 3]) for k in range(0, len(tiles), 3)]), [cv2.IMWRITE_JPEG_QUALITY, 88])


def load_loop(name, w, h):
    mod = importlib.import_module('designs.loop_' + name.replace('-', '_'))
    return mod.Loop(w, h, fps=25, seconds=60)


def render_loop(name, w, h, sheet_only):
    loop = load_loop(name, w, h)
    only = [0, 250, 500, 750, 1000, 1250] if sheet_only else None
    path = video.run(loop, name, os.path.join(HERE, 'loops'), only=only)
    print(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('what')
    ap.add_argument('names', nargs='*')
    ap.add_argument('--sheet', action='store_true')
    ap.add_argument('--size')
    a = ap.parse_args()
    if a.what == 'stills':
        render_stills(a.names, *size(a.size or '1920x1080'))
    elif a.what == 'house':
        render_stills(a.names, *size(a.size or '1920x1080'), house=True)
    elif a.what == 'loop':
        render_loop(a.names[0], *size(a.size or '1280x720'), a.sheet)
    elif a.what == 'loops':
        for n in a.names or LOOPS:
            render_loop(n, *size(a.size or '1280x720'), a.sheet)
    elif a.what == 'list':
        from designs.stills import STILLS
        from designs.stills_house import HOUSE
        print('stills:', ' '.join(STILLS))
        print('house: ', ' '.join(HOUSE))
        print('loops: ', ' '.join(LOOPS))
    else:
        ap.error('stills, loop, loops or list')


if __name__ == '__main__':
    main()
