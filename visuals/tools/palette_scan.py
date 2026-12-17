"""Measure the main colours of reference images (k-means in Lab) and draw swatch strips.

    palette_scan.py out_dir image...   -> prints hex + share per image, writes <out_dir>/<name>-swatches.png
"""
import sys, os, json
import numpy as np, cv2

def scan(path, k=7):
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    h, w = img.shape[:2]
    img[h-60:, :60] = 0  # Instagram avatar button in the corner
    mask = np.ones((h, w), bool); mask[h-60:, :60] = False
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)[mask].reshape(-1, 3).astype(np.float32)
    rng = np.random.default_rng(1)
    sample = lab[rng.choice(len(lab), min(60000, len(lab)), replace=False)]
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 50, 0.5)
    _, labels, centers = cv2.kmeans(sample, k, None, crit, 4, cv2.KMEANS_PP_CENTERS)
    share = np.bincount(labels.ravel(), minlength=k) / len(labels)
    bgr = cv2.cvtColor(centers.reshape(1, -1, 3).astype(np.uint8), cv2.COLOR_LAB2BGR).reshape(-1, 3)
    order = np.argsort(-share)
    return [('#%02x%02x%02x' % tuple(int(c) for c in bgr[i][::-1]), float(share[i])) for i in order]

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
result = {}
for p in sys.argv[2:]:
    name = os.path.splitext(os.path.basename(p))[0]
    cols = scan(p)
    result[name] = cols
    print(f"{name:28s} " + "  ".join(f"{c} {s*100:4.1f}%" for c, s in cols))
    strip = np.zeros((80, 700, 3), np.uint8); x = 0
    for c, s in cols:
        wpx = max(1, int(round(s * 700)))
        strip[:, x:x+wpx] = [int(c[5:7], 16), int(c[3:5], 16), int(c[1:3], 16)]; x += wpx
    strip[:, x:] = strip[:, x-1:x]
    cv2.imwrite(os.path.join(out, name + '-swatches.png'), strip)
json.dump(result, open(os.path.join(out, 'measured.json'), 'w'), indent=1)
