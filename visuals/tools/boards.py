"""Moodboard and palette sheets for a profile.

    boards.py <profile dir> <reference dir> [extra palette.json ...]
    -> <profile dir>/moodboard.png (the references in rows) and palette.png (named swatches)
"""
import sys, os, json, glob, math
import numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from spice import marks

def hexbgr(h): h = h.lstrip('#'); return (int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16))

def label(img, s, x, y, size, color):
    m = marks.text(img.shape[1], img.shape[0], s, 'condensed', size, x, y, 'lt')
    for c in range(3):
        img[..., c] = (img[..., c] * (1 - m) + color[c] * m).astype(np.uint8)

prof, refdir = sys.argv[1], sys.argv[2]
files = sorted(glob.glob(os.path.join(refdir, '*.*')))
H = 420
ims = []
for f in files:
    im = cv2.imread(f, cv2.IMREAD_COLOR)
    im = cv2.resize(im, (int(im.shape[1] * H / im.shape[0]), H), interpolation=cv2.INTER_AREA)
    ims.append((os.path.splitext(os.path.basename(f))[0], im))
W = 2400; rows = []; row = []; w = 0
for n, im in ims:
    if row and w + im.shape[1] + 12 > W:
        rows.append(row); row = []; w = 0
    row.append((n, im)); w += im.shape[1] + 12
rows.append(row)
board = np.full((len(rows) * (H + 48) + 12, W, 3), 18, np.uint8)
y = 12
for row in rows:
    x = 12
    for n, im in row:
        board[y:y + H, x:x + im.shape[1]] = im
        label(board, n, x, y + H + 8, 26, (220, 220, 220))
        x += im.shape[1] + 12
    y += H + 48
cv2.imwrite(os.path.join(prof, 'moodboard.png'), board[:, :max(sum(i.shape[1] + 12 for _, i in r) for r in rows) + 12])

inks = []
for p in [os.path.join(prof, 'palette.json')] + sys.argv[3:]:
    inks += json.load(open(p))['inks']
cols = 6; sw = 380; sh = 230
pal = np.full((math.ceil(len(inks) / cols) * (sh + 12) + 12, cols * (sw + 12) + 12, 3), 18, np.uint8)
for i, ink in enumerate(inks):
    x = 12 + (i % cols) * (sw + 12); y = 12 + (i // cols) * (sh + 12)
    pal[y:y + sh - 70, x:x + sw] = hexbgr(ink['hex'])
    label(pal, f"{ink['name']}  {ink['hex']}", x + 4, y + sh - 64, 28, (235, 235, 235))
    label(pal, ink['from'], x + 4, y + sh - 30, 22, (150, 150, 150))
cv2.imwrite(os.path.join(prof, 'palette.png'), pal)
print('ok', len(ims), 'refs', len(inks), 'inks')
