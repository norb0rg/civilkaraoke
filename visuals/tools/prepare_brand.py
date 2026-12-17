"""Make brand/s99-emblem-smooth.png: the 300 px S99 emblem as a clean 1800 px high mask (upscale, smooth, re-threshold)."""
import os, cv2, numpy as np
B = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'brand')
img = cv2.imread(os.path.join(B, 's99-emblem.png'), cv2.IMREAD_UNCHANGED)
a = img[..., 3].astype(np.float32) / 255
dark = 1 - cv2.cvtColor(img[..., :3], cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
m = a * np.clip(dark * 1.3, 0, 1)          # black ink on transparent
f = 1800 / m.shape[0]
big = cv2.resize(m, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
big = cv2.GaussianBlur(big, (0, 0), f * 0.55)
t = np.clip((big - 0.5) / 0.08 + 0.5, 0, 1)
t = cv2.GaussianBlur(t, (0, 0), 1.2)       # anti-aliased edge
cv2.imwrite(os.path.join(B, 's99-emblem-smooth.png'), (t * 255).astype(np.uint8))
print(img.shape, 'alpha range', a.min(), a.max(), '->', t.shape)
