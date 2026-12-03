#!/usr/bin/env python3
"""Overlay a Blender side-silhouette mask (scripts/render_side_mask.py) on the side photo, using the same
pixel->mm mapping as tools/photo_profile.py. Needs Pillow + numpy.
Usage: python3 tools/overlay_photo.py PHOTO.jpg MASK.png OUT.png
Red outline = model silhouette. Prints silhouette-vs-photo agreement of the top edge at a few stations is NOT attempted
(the photo has no clean background); judge by eye. Prints only the output path.
"""
import json, os, sys
import numpy as np
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
photo, mask_png, out = sys.argv[1:4]
job = json.load(open(os.path.join(ROOT, "specs/photo_jobs/side_profile.json")))
body = {e["id"]: e for e in json.load(open(os.path.join(ROOT, "specs/body.json")))["entries"]}
WB, FO, RO, H = (body[k]["value_mm"] for k in ("wheelbase", "front_overhang", "rear_overhang", "overall_height_unladen"))
fx, rx = job["front_hub"][0], job["rear_hub"][0]
ks, kf, kr = WB / (rx - fx), FO / (fx - job["nose_x"]), RO / (job["tail_x"] - rx)
kz = H / (job["ground_y"] - job["roof_y"])
mp = json.load(open(mask_png.replace(".png", ".json")))
mask = np.array(Image.open(mask_png).convert("RGBA"))[..., 3] > 128
img = Image.open(photo).convert("RGB"); w, h = img.size
xs, ys = np.meshgrid(np.arange(w), np.arange(h))
Y = np.where(xs <= fx, WB / 2 + (fx - xs) * kf, np.where(xs >= rx, -WB / 2 - (xs - rx) * kr, WB / 2 - (xs - fx) * ks))
Z = (job["ground_y"] - ys) * kz
u = np.round(mp["W"] / 2 - (Y - mp["cy"]) * mp["ppm"]).astype(int)
v = np.round(mp["H"] / 2 - (Z - mp["cz"]) * mp["ppm"]).astype(int)
ok = (u >= 0) & (u < mp["W"]) & (v >= 0) & (v < mp["H"])
m = np.zeros((h, w), bool); m[ok] = mask[v[ok], u[ok]]
edge = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
a = np.array(img).astype(float)
a[m] = a[m] * 0.65 + np.array([255, 40, 40]) * 0.35       # tint inside
a[edge] = [255, 255, 0]                                   # yellow outline
big = Image.fromarray(a.astype(np.uint8)).resize((w * 2, h * 2), Image.NEAREST)
big.save(out); print(out)
