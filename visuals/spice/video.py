"""Writing loops: the overlay with transparency, a preview over a video, and a sheet of frames.

Outputs per loop (in visuals/loops/):
  <name>.webm          VP9 with transparency (yuva420p), 1280x720, 25 fps, 60 s: the overlay itself
  <name>-preview.webm  the overlay laid over a backdrop video (for looking at it; plays in browsers and VS Code)
  <name>-sheet.png     six frames over the backdrop, every 10 s
"""
import os
import subprocess
import time

import cv2
import numpy as np

BACKDROP = os.path.expanduser('~/Videos/Skaraborgs Sista Riddare - Bortom allt men ändå nära.mp4')
BACKDROP_START = 89.0  # seconds: dark trees, sky, a figure, a face: light and dark moments


class Backdrop:
    def __init__(self, path=BACKDROP, start=BACKDROP_START):
        self.cap = cv2.VideoCapture(path)
        self.start = start

    def at(self, t, w, h):
        self.cap.set(cv2.CAP_PROP_POS_MSEC, (self.start + t) * 1000)
        ok, f = self.cap.read()
        if not ok:
            return np.full((h, w, 3), 60, np.uint8)
        return cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA)


def checker(w, h, cell=32):
    ys, xs = np.mgrid[0:h, 0:w]
    c = (((xs // cell) + (ys // cell)) % 2 * 40 + 90).astype(np.uint8)
    return np.dstack([c, c, c])


class LoopWriter:
    def __init__(self, base, w, h, fps, seconds, preview=True, crf=30):
        self.w, self.h = w, h
        # written as .part files and renamed when done, so a page never plays a half-written loop
        self.files = [base + '.webm'] + ([base + '-preview.webm'] if preview else [])
        cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
               '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{w}x{h}', '-r', str(fps), '-i', '-']
        if preview:
            cmd += ['-ss', str(BACKDROP_START), '-t', str(seconds), '-i', BACKDROP,
                    '-filter_complex',
                    f'[0:v]split=2[a][b];[1:v]scale={w}:{h},setsar=1,fps={fps},format=yuv420p[bg];'
                    f'[bg][b]overlay=format=auto:shortest=1,format=yuv420p[pv]',
                    '-map', '[a]']
        cmd += ['-c:v', 'libvpx-vp9', '-pix_fmt', 'yuva420p', '-auto-alt-ref', '0', '-b:v', '0', '-crf', str(crf),
                '-deadline', 'good', '-cpu-used', '5', '-row-mt', '1', '-threads', '4', '-g', str(fps * 2),
                base + '.part.webm']
        if preview:
            cmd += ['-map', '[pv]', '-c:v', 'libvpx-vp9', '-pix_fmt', 'yuv420p', '-b:v', '0', '-crf', '36',
                    '-deadline', 'realtime', '-cpu-used', '8', '-row-mt', '1', '-threads', '2', base + '-preview.part.webm']
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def write(self, rgba):
        self.p.stdin.write(np.ascontiguousarray(rgba).tobytes())

    def close(self):
        self.p.stdin.close()
        rc = self.p.wait()
        if rc == 0:
            for f in self.files:
                os.replace(f[:-5] + '.part.webm', f)
        return rc


def run(loop, name, out_dir, seconds=60, fps=25, sheet_every=10, encode=True, only=None, log=print):
    """Render a loop object (with .frame(i) -> Canvas) to files. only = list of frame numbers: sheet only, no video."""
    os.makedirs(out_dir, exist_ok=True)
    n = int(seconds * fps)
    w, h = loop.w, loop.h
    bd = Backdrop()
    sheet_frames = {int(k * sheet_every * fps) for k in range(int(seconds / sheet_every))}
    if only is not None:
        sheet_frames = set(only)
        encode = False
    writer = LoopWriter(os.path.join(out_dir, name), w, h, fps, seconds) if encode else None
    tiles = []
    t0 = time.time()
    frames = range(n) if encode else sorted(sheet_frames)
    for i in frames:
        cv = loop.frame(i)
        if writer:
            writer.write(cv.rgba8())
        if i in sheet_frames:
            tile = cv.over(bd.at(i / fps, w, h))
            tile = cv2.resize(tile, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
            cv2.putText(tile, f'{i / fps:4.1f}s', (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            tiles.append(tile)
        if encode and i % 250 == 0:
            el = time.time() - t0
            log(f'{name}: frame {i}/{n}, {el:.0f}s, {el / max(1, i):.3f}s/frame')
    if writer:
        rc = writer.close()
        log(f'{name}: done in {time.time() - t0:.0f}s, ffmpeg exit {rc}')
    while len(tiles) % 3:
        tiles.append(np.zeros_like(tiles[0]))
    sheet = np.vstack([np.hstack(tiles[k:k + 3]) for k in range(0, len(tiles), 3)])
    path = os.path.join(out_dir, name + '-sheet.png')
    cv2.imwrite(path, sheet)
    return path
