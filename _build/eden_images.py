"""Plan images of the Eden project, all in one shared frame (needs Blender for numpy, plus cwebp).

Run:  Blender -b --factory-startup --python _build/eden_images.py

  assets/models/eden/plan.webp   master plan as transparent line art (viewer overlay)
  assets/img/eden-plan.jpg       initial master plan drawing (title block cropped off)
  assets/img/eden-topo.jpg       new topography: 0.5 m contours from the DXF, same framing

The frame matches how the plan is placed on the model in the .blend (PLAN empty):
    u = S * (-Y - 20.7407) + W/2      v = H/2 - S * (X + 68.7173)      (X, Y: model metres)
which is what data-overlay-reg in projects/eden.html encodes.
"""
import os
import subprocess
import tempfile

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.expanduser("~/Desktop/EASY SCAN/1. SCAN SOURCE/SAMUI 25 DEC")
MODEL = os.path.expanduser("~/Desktop/BLENDER/PROJECT/LAND SCANS/SAMUI 26 DEC")
PLAN = os.path.join(SRC, "Master plan_Layout 2026.jpg")
DXF = os.path.join(MODEL, "SAMUI 26 DEC.dxf")

W, H = 12599, 8910                       # plan pixels
X0, Y0, CW, CH = 650, 1450, 10500, 4800  # drawing area without the title block
S = W / (5.67653226852417 * 73.2194)     # plan pixels per metre
TMP = tempfile.mkdtemp()


def load(path):
    im = bpy.data.images.load(path)
    w, h = im.size
    a = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(h, w, 4)[::-1]      # row 0 = top


def save_png(rgba, path):
    h, w = rgba.shape[:2]
    im = bpy.data.images.new("out", w, h, alpha=True)
    im.alpha_mode = "STRAIGHT"
    im.pixels.foreach_set(np.ascontiguousarray(rgba[::-1], dtype=np.float32).ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)


def area_resize(a, ow, oh):
    """Area-average resize of (h, w, c)."""
    for axis, n in ((0, oh), (1, ow)):
        m = a.shape[axis]
        edges = np.linspace(0, m, n + 1).astype(int)
        a = np.add.reduceat(a, edges[:-1], axis=axis) / np.diff(edges).reshape([-1 if i == axis else 1 for i in range(a.ndim)])
    return a.astype(np.float32)


def jpeg(png, out, quality=82):
    subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", str(quality), png, "--out", out],
                   check=True, capture_output=True)


# --- crop the drawing -----------------------------------------------------------
crop_png = os.path.join(TMP, "crop.png")
subprocess.run(["sips", "-c", str(CH), str(CW), "--cropOffset", str(Y0), str(X0), "-s", "format", "png", PLAN,
                "--out", crop_png], check=True, capture_output=True)
rgb = load(crop_png)[..., :3]
assert rgb.shape[:2] == (CH, CW), rgb.shape
rgb = rgb.copy()
rgb[4250:4750, 4350:5450] = 1.0                                     # "GROUND" scale bar of the sheet
rgb[4450:4800, 10270:10500] = 1.0                                   # stubs of the title block

# 1) the drawing itself, for the page
small = area_resize(rgb.copy(), 2400, round(2400 * CH / CW))
p = os.path.join(TMP, "plan_page.png")
save_png(np.dstack([small, np.ones(small.shape[:2])]), p)
jpeg(p, os.path.join(ROOT, "assets", "img", "eden-plan.jpg"))

# 2) overlay: dark line work turns white, coloured fills (pools, labels) keep their hue
lum = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
sat = rgb.max(-1) - rgb.min(-1)
ink = np.clip((0.56 - lum) / 0.30, 0, 1)                          # drops the grey old contours
col = np.clip((sat - 0.07) / 0.2, 0, 1)
alpha = np.maximum(ink, col * 0.8).astype(np.float32)
hue = rgb / np.maximum(rgb.max(-1, keepdims=True), 1e-3)          # full-value version of the colour
color = np.where((col > 0.4)[..., None], hue, 1.0).astype(np.float32)
del lum, sat, ink, rgb
for axis in (0, 1):                                                 # dilate so lines survive mipmaps
    alpha = np.maximum.reduce([alpha, np.roll(alpha, 1, axis), np.roll(alpha, -1, axis)])
    color = np.minimum.reduce([color, np.roll(color, 1, axis), np.roll(color, -1, axis)])
ow, oh = 4096, round(4096 * CH / CW)
pre = area_resize(color * alpha[..., None], ow, oh)
al = area_resize(alpha[..., None], ow, oh)
out_col = np.where(al > 0.02, pre / np.maximum(al, 0.02), 1.0)
p = os.path.join(TMP, "overlay.png")
save_png(np.dstack([np.clip(out_col, 0, 1), np.clip(al[..., 0] * 1.5, 0, 1)]), p)
os.makedirs(os.path.join(ROOT, "assets", "models", "eden"), exist_ok=True)
subprocess.run(["cwebp", "-quiet", "-q", "80", "-alpha_q", "80", p, "-o",
                os.path.join(ROOT, "assets", "models", "eden", "plan.webp")], check=True)

# 3) new topography from the DXF contour segments, same frame as the drawing
lines = open(DXF, encoding="utf-8", errors="replace").read().split("\n")
segs, cur = [], None
for i in range(0, len(lines) - 1, 2):
    code, val = lines[i].strip(), lines[i + 1].strip()
    if code == "0":
        if cur and len(cur) == 6:
            segs.append([cur[k] for k in ("10", "20", "30", "11", "21", "31")])
        cur = {} if val == "LINE" else None
    elif cur is not None and code in ("10", "20", "30", "11", "21", "31"):
        cur[code] = float(val)
segs = np.array(segs)
segs = segs[np.abs(segs[:, 2] - segs[:, 5]) < 1e-3]                 # level (contour) segments only

TW = 2400
TH = round(TW * CH / CW)
K = TW / CW


def to_px(x, y):
    return (S * (-y - 20.7407) + W / 2 - X0) * K, (H / 2 - S * (x + 68.7173) - Y0) * K


canvas = np.zeros((TH * 2, TW * 2, 3), dtype=np.float32)            # 2x supersampled
canvas[:] = np.array([0.027, 0.035, 0.039], dtype=np.float32)


def draw(x1, y1, x2, y2, rgbc, radius):
    n = int(max(np.abs(x2 - x1).max(), np.abs(y2 - y1).max())) + 2
    t = np.linspace(0, 1, n)[None, :]
    xs = (x1[:, None] + (x2 - x1)[:, None] * t).ravel()
    ys = (y1[:, None] + (y2 - y1)[:, None] * t).ravel()
    for dx in range(-radius, radius + 1):
        for dy in range(-radius, radius + 1):
            xi, yi = np.round(xs + dx).astype(int), np.round(ys + dy).astype(int)
            ok = (xi >= 0) & (xi < TW * 2) & (yi >= 0) & (yi < TH * 2)
            canvas[yi[ok], xi[ok]] = rgbc


level = np.round((segs[:, 2] - segs[:, 2].min()) / 0.5).astype(int)
for major, rgbc, radius in ((False, (0.25, 0.33, 0.34), 0), (True, (0.24, 0.80, 0.60), 1)):
    part = segs[(level % 5 == 0) == major]
    for k in range(0, len(part), 4000):
        c = part[k:k + 4000]
        ax, ay = to_px(c[:, 0], c[:, 1])
        bx, by = to_px(c[:, 3], c[:, 4])
        draw(ax * 2, ay * 2, bx * 2, by * 2, rgbc, radius)

# plot boundary (same outline the model carries)
ring = np.array([
    (-74.75, 134.1), (-78.85, 114.61), (-76.12, 96.79), (-78.5, 74.25), (-78.68, 64.5), (-76.19, 56.32),
    (-75.7, 45.96), (-80.35, 32.49), (-95.65, 2.49), (-109.13, -25.99), (-101.29, -30.41), (-99.22, -101.66),
    (-104.28, -163.91), (-90.72, -174.33), (-47.87, -134.95), (-13.48, -104.31), (11.46, -82.69),
    (18.33, -76.25), (17.91, -73.25), (13.25, -57.82), (8.55, -53.64), (3.21, -24.31), (1.05, 3.16),
    (-0.71, 25.49), (-2.46, 47.83), (-3.26, 58.05), (-4.29, 71.11), (-5.32, 84.17), (-4.68, 87.08),
    (-4.02, 90.09), (-0.61, 100.02), (2.47, 106.11), (9.0, 116.15), (-53.41, 160.56)])
ax, ay = to_px(ring[:, 0], ring[:, 1])
draw(ax * 2, ay * 2, np.roll(ax, -1) * 2, np.roll(ay, -1) * 2, (0.92, 0.55, 0.30), 4)

topo = area_resize(canvas, TW, TH)
p = os.path.join(TMP, "topo.png")
save_png(np.dstack([topo, np.ones(topo.shape[:2])]), p)
jpeg(p, os.path.join(ROOT, "assets", "img", "eden-topo.jpg"), 84)

print("REG", "%.3f,%.3f,%.5f,%.7f,%d,%d,%d,%d" % (W / 2 - S * 20.7407, H / 2 - S * 68.7173, S, np.pi / 2, X0, Y0, CW, CH))
