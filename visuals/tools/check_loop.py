"""Check a loop file: real transparency, frame count, and that the end flows into the start.

    check_loop.py loops/<name>.webm
Prints the alpha range and compares the jump from the last frame to the first with the median frame-to-frame change.
The first frame is always a keyframe, and the encoder puts one every 2 s (GOP); in dense textures such as halftone,
every keyframe gives a small, invisible sharpness step, so the seam is also allowed to be as big as those steps.
"""
import sys, subprocess
import numpy as np

path = sys.argv[1]
w, h = 1280, 720
cmd = ['ffmpeg', '-v', 'error', '-c:v', 'libvpx-vp9', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'rgba', '-']
p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
size = w * h * 4
first = prev = None
diffs = []
n = 0
amin, amax, amean = 255, 0, 0.0
while True:
    b = p.stdout.read(size)
    if len(b) < size:
        break
    f = np.frombuffer(b, np.uint8).reshape(h, w, 4)[::4, ::4].astype(np.float32)  # every 4th pixel is enough
    f[..., :3] *= f[..., 3:] / 255  # colour weighted by alpha: only what shows on stage (fully transparent
    #                                 pixels may still carry colour, e.g. faded echoes in drom-echo)
    a = f[..., 3]
    amin, amax = min(amin, a.min()), max(amax, a.max())
    amean += a.mean()
    if prev is not None:
        diffs.append(np.abs(f - prev).mean())
    else:
        first = f
    prev = f
    n += 1
GOP = 50  # keyframe interval used by spice/video.py (fps * 2)
seam = np.abs(first - prev).mean()
d = np.array(diffs)  # d[k]: step from frame k to frame k + 1
into_kf = d[GOP - 1::GOP]
med = float(np.median(np.delete(d, np.arange(GOP - 1, len(d), GOP))))
kf = float(into_kf.mean()) if len(into_kf) else 0.0
ok = seam < 3 * med + 0.5 or seam < 1.3 * kf
print(f'{path}: {n} frames, alpha {amin:.0f}..{amax:.0f} (mean {amean / n / 255 * 100:.1f}% covered), '
      f'seam jump {seam:.2f} vs median step {med:.2f}, keyframe step {kf:.2f} (max step {d.max():.2f}) -> '
      f'{"seamless" if ok else "JUMP AT THE SEAM"}')
