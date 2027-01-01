"""Lights the silhouette layers from layers.cjs: mist between them, a low sun, and a reflecting river.

Usage: python3 compose.py <layer-dir> <dawn|night> <out.webp>
"""
import json
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates, zoom

src, mood, out = sys.argv[1:4]
meta = json.load(open(f"{src}/meta.json"))
W, H, hz, u = int(meta["W"]), int(meta["H"]), meta["hz"], meta["u"]
rng = np.random.default_rng(7)
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)


def rgb(code):
    return np.array([int(code[i:i + 2], 16) for i in (1, 3, 5)], np.float32) / 255


def mix(a, b, t):
    return a + (b - a) * (t[..., None] if np.ndim(t) == 2 else t)


def noise(cells_x, cells_y, octaves=4):
    total, weight = np.zeros((H, W), np.float32), 0
    for o in range(octaves):
        grid = rng.random((cells_y * 2 ** o + 3, cells_x * 2 ** o + 3)).astype(np.float32)
        big = zoom(grid, (H / (grid.shape[0] - 2), W / (grid.shape[1] - 2)), order=3)[:H, :W]
        total += big * .5 ** o
        weight += .5 ** o
    total /= weight
    return np.clip((total - .25) * 2, 0, 1)


P = {
    "dawn": dict(sky=["#8fb5a6", "#bcd5c9", "#e9ece2", "#f3e3d8"], mist="#eaf0e9", glow="#f4a08c", sun="#dc2c3c",
                 far="#86ad9d", memorial=("#57897a", "#c2d8cd"), mid="#4c8370", near="#143f31", front="#0b2d22",
                 water=("#dfe9e1", "#2f6654"), deep=.62, glow_k=.62),
    "night": dict(sky=["#020f0b", "#06251c", "#134635", "#2f6a55"], mist="#3d7864", glow="#b32f35", sun="#e23244",
                  far="#0e3c2e", memorial=("#1a4a3b", "#7fa697"), mid="#0c3528", near="#03150f", front="#010b08",
                  water=("#2f6853", "#020f0b"), deep=.72, glow_k=.55),
}[mood]


def layer(name, blur=0):
    im = np.asarray(Image.open(f"{src}/{name}.png").convert("RGBA"), np.float32) / 255
    alpha, tone = im[..., 3], im[..., 0]
    return (gaussian_filter(alpha, blur) if blur else alpha), tone


up = np.clip((hz - yy) / hz, 0, 1)
stops = [rgb(c) for c in P["sky"]][::-1]
img = np.zeros((H, W, 3), np.float32)
pos = [0, .2, .5, 1]
for c in range(3):
    img[..., c] = np.interp(up, pos, [s[c] for s in stops])

clouds = noise(3, 9, 5)
mist = rgb(P["mist"])
img = mix(img, mist, .22 * clouds * np.exp(-((up - .34) / .3) ** 2))

sx, sy, sr = meta["mem"]["x"] - u * .125, hz - u * .165, u * .068
d = np.hypot(xx - sx, yy - sy)
halo = P["glow_k"] * np.exp(-(d / (u * .24)) ** 1.15)
if mood == "dawn":
    img = mix(img, rgb(P["glow"]), halo)
else:  # light adds to a dark sky; blending red into green there turns it brown
    img = img + halo[..., None] * rgb(P["glow"]) * (.35 + .65 * np.exp(-(d / (u * .13)) ** 2))[..., None]
disc = 1 / (1 + np.exp(np.clip((d - sr) / (u * .0011), -50, 50)))
low = np.clip((yy - (sy - sr)) / (2 * sr), 0, 1)
veil = np.clip(.05 + .5 * low ** 2 + .25 * (clouds - .5), 0, .8)
img = mix(img, mix(rgb(P["sun"])[None, None], img, veil), disc)

banks = [noise(4, 14, 5) for _ in range(3)]


def place(img, alpha, color, fog_height, fog, bank):
    """Lay a silhouette down with mist pooled at its feet."""
    pooled = np.exp(-np.clip(hz - yy, 0, None) / (u * fog_height)) * fog * (.55 + .75 * bank)
    return mix(img, mix(color, mix(img, mist, .55), np.clip(pooled, 0, .96)), alpha)


def drift(img, height, k, bank):
    band = np.exp(-((hz - yy) / (u * height)) ** 2) * k * (.35 + bank)
    return mix(img, mist, np.clip(band, 0, .9) * (yy < hz + u * .03))


a, _ = layer("far", u * .0012)
img = place(img, a * .85, rgb(P["far"])[None, None], .022, .7, banks[0])
img = drift(img, .05, .5, banks[0])

a, tone = layer("memorial", u * .0005)
dark, pale = (rgb(c) for c in P["memorial"])
img = place(img, a * .94, mix(dark[None, None], pale, np.clip(tone / .6, 0, 1)), .055, .95, banks[1])
img = drift(img, .045, .45, banks[1])

a, _ = layer("mid", u * .0005)
img = place(img, a * .95, rgb(P["mid"])[None, None], .03, .78, banks[2])
img = drift(img, .024, .4, banks[0])

# River: the scene above, mirrored, stretched by ripples and darkening towards the viewer.
a, _ = layer("near")
img = place(img, a, rgb(P["near"])[None, None], .03, .12, banks[1])
depth = np.clip((yy - hz) / (H - hz), 0, 1)
ripple = noise(10, 150, 3) - .5
fine = noise(40, 420, 2) - .5
amp = depth ** .8
rows = np.clip(hz - (yy - hz) * .92 - u * .012 + ripple * amp * u * .15 + fine * amp * u * .05, 0, hz - 1)
cols = np.clip(xx + (ripple * .6 + fine) * u * .035 * amp, 0, W - 1)
mirror = np.stack([map_coordinates(gaussian_filter(img[..., c], (u * .004, u * .0015)), [rows, cols], order=1) for c in range(3)], -1)
top, deep = (rgb(c) for c in P["water"])
surface = mix(mirror, mix(top[None, None], deep, depth ** .7), .2 + (P["deep"] - .2) * depth ** .8)
surface = surface + ((ripple + fine) * .09 * (1 - depth) ** 1.5)[..., None]
water = np.clip((yy - hz) / (u * .0015), 0, 1) * (1 - a)
img = mix(img, surface, water)
img = mix(img, mist, .5 * np.exp(-((yy - hz) / (u * .016)) ** 2) * (.3 + banks[2]) * (1 - a))

a, _ = layer("boat")
line = int(hz + u * (.075 if H > W else .062) + 17 * u * (.00094 if H > W else .00082))
flip = np.zeros_like(a)
n = min(H - line, line)
flip[line:line + n] = a[line - n:line][::-1]
wob = np.clip(xx + (ripple + fine) * u * .03, 0, W - 1)
flip = gaussian_filter(map_coordinates(flip, [yy, wob], order=1), (u * .002, u * .0008))
img = mix(img, rgb(P["near"])[None, None], flip * .5 * np.exp(-np.clip(yy - line, 0, None) / (u * .07)))
img = mix(img, rgb(P["front"])[None, None], a * .95)

a, _ = layer("front", u * .0011)
img = mix(img, rgb(P["front"])[None, None], a * .92)

# Lens falloff, then fine grain, which also keeps the soft gradients from banding.
v = np.hypot((xx / W - .5) * 1.05, (yy / H - .5) * .9)
img *= (1 - .3 * np.clip(v - .32, 0, None) ** 1.3)[..., None]
img += gaussian_filter(rng.normal(0, 1, (H, W)), .6)[..., None] * (.011 if mood == "dawn" else .009)
Image.fromarray((np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)).save(out, quality=82, method=6)
