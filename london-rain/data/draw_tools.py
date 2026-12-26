"""Drawing helpers shared by the scripts that make the printed matter.

The scripts draw_covers.py, draw_artworks.py and draw_ephemera.py run outside
Blender (they need Pillow, numpy, scipy and OpenCV). They are only needed again
when a design changes; the finished sheets are kept next to them.

Page units: x runs from 0 to 1 across the page, y downwards in the same unit,
so a circle is a circle whatever the shape of the page.
"""
import json
import math
import os
import random

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageFont

cv2.setNumThreads(2)
HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, '..', 'fonts')
GILT = '#CFA24A'                # stamped gold leaf; the shader looks for this colour
_fonts = {}


def font(name, px):
    key = (name, int(px))
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(os.path.join(FONTS, name + '.ttf'), max(4, int(px)))
    return _fonts[key]


def rgb(c):
    return ImageColor.getrgb(c) if isinstance(c, str) else tuple(int(v) for v in c)


def blend(a, b, t):
    a, b = rgb(a), rgb(b)
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def spline(pts, n=14, closed=False):
    """Smooth curve through the points (Catmull-Rom)."""
    P = [np.asarray(p, float) for p in pts]
    if len(P) < 3:
        return [tuple(p) for p in P]
    if closed:
        P = [P[-1]] + P + [P[0], P[1]]
    else:
        P = [2 * P[0] - P[1]] + P + [2 * P[-1] - P[-2]]
    out = []
    for a, b, c, d in zip(P, P[1:], P[2:], P[3:]):
        for i in range(n):
            t = i / n
            out.append(tuple(.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)))
    if not closed:
        out.append(tuple(P[-2]))
    return out


def polar(x, y, r, deg):
    a = math.radians(deg)
    return x + r * math.cos(a), y + r * math.sin(a)


# --------------------------------------------------------------------------
# noise
# --------------------------------------------------------------------------
def noise(h, w, cell, seed, octaves=4, gain=.5, stretch=(1, 1)):
    """Value noise in 0..1. cell: size of the largest lump in pixels."""
    r = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32); amp = tot = 1.0
    for o in range(octaves):
        gw = max(2, int(math.ceil(w / (cell * stretch[0]))) + 3); gh = max(2, int(math.ceil(h / (cell * stretch[1]))) + 3)
        big = cv2.resize(r.random((gh, gw)).astype(np.float32), (int(gw * cell * stretch[0]) + 1, int(gh * cell * stretch[1]) + 1),
                interpolation=cv2.INTER_CUBIC)
        out += amp * big[:h, :w]
        tot += amp; amp *= gain; cell = max(1.0, cell / 2)
    out /= tot - 1.0
    a, b = np.percentile(out, (1, 99))
    return np.clip((out - a) / (b - a + 1e-6), 0, 1)


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# --------------------------------------------------------------------------
# page
# --------------------------------------------------------------------------
class Page:
    """A supersampled sheet with simple drawing tools in page units."""

    def __init__(self, w, h, ground='#FFFFFF', ss=3, mode='RGB'):
        self.w, self.h, self.ss = w, h, ss
        self.k = w * ss
        self.H = h / w
        self.im = Image.new(mode, (w * ss, h * ss), ground)
        self.d = ImageDraw.Draw(self.im)

    # stencils -------------------------------------------------------------
    def layer(self):
        """Blank stencil of the same size; draw on it with fill 255."""
        return Page(self.w, self.h, 0, self.ss, 'L')

    def stamp(self, layer, col, alpha=1.0, soft=0.0, inside=None):
        """Ink the page through a stencil, optionally blurred or clipped."""
        m = layer.im
        if soft:
            m = m.filter(ImageFilter.GaussianBlur(soft * self.k))
        if inside is not None:
            m = ImageChops.multiply(m, inside.im)
        if alpha < 1:
            m = m.point(lambda v: int(v * alpha))
        self.im.paste(col if isinstance(col, int) else rgb(col), (0, 0) + self.im.size, m)

    def array(self):
        return np.asarray(self.im).astype(np.float32) / 255

    def put(self, a):
        """Replace the picture by a float array (0..1)."""
        self.im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
        self.d = ImageDraw.Draw(self.im)

    # grounds --------------------------------------------------------------
    def grad(self, stops):
        """Vertical gradient from [(y 0..1, colour), ...]."""
        y = np.linspace(0, 1, self.im.size[1])
        c = np.array([rgb(q) for _, q in stops], float) / 255
        a = np.stack([np.interp(y, [s for s, _ in stops], c[:, i]) for i in range(3)], 1)
        self.put(np.repeat(a[:, None, :], self.im.size[0], 1))

    def glow(self, x, y, r, col, alpha=1.0, power=2.0):
        """Soft radial light."""
        a = self.array(); h, w = a.shape[:2]
        X, Y = np.meshgrid((np.arange(w) + .5) / self.k, (np.arange(h) + .5) / self.k)
        t = np.clip(1 - np.hypot(X - x, Y - y) / r, 0, 1) ** power * alpha
        self.put(a + (np.array(rgb(col), np.float32) / 255 - a) * t[..., None])

    # shapes ---------------------------------------------------------------
    def px(self, pts):
        return [(x * self.k, y * self.k) for x, y in pts]

    def poly(self, pts, fill):
        self.d.polygon(self.px(pts), fill=fill)

    def line(self, pts, fill, w=.004, closed=False):
        q = self.px(list(pts) + ([pts[0]] if closed else []))
        wd = max(1, int(round(w * self.k)))
        self.d.line(q, fill=fill, width=wd, joint='curve')
        if wd > 3 and not closed:
            for x, y in (q[0], q[-1]):
                self.d.ellipse((x - wd / 2, y - wd / 2, x + wd / 2, y + wd / 2), fill=fill)

    def curve(self, pts, fill, w=.004, closed=False):
        self.line(spline(pts, closed=closed), fill, w, closed)

    def brush(self, pts, w0, w1, fill, mid=None, curved=True):
        """Tapering stroke: width w0 at the start, w1 at the end, optionally mid in between."""
        q = np.array(spline(pts) if curved else pts, float); n = len(q)
        t = np.gradient(q, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
        s = np.linspace(0, 1, n)
        wd = w0 + (w1 - w0) * s if mid is None else np.interp(s, [0, .5, 1], [w0, mid, w1])
        nn = np.stack([-t[:, 1], t[:, 0]], 1) * wd[:, None] / 2
        self.poly([tuple(p) for p in np.concatenate([q + nn, (q - nn)[::-1]])], fill)

    def rect(self, x0, y0, x1, y1, fill=None, w=None):
        b = tuple(v * self.k for v in (x0, y0, x1, y1))
        if w:
            self.d.rectangle(b, outline=fill, width=max(1, int(round(w * self.k))))
        else:
            self.d.rectangle(b, fill=fill)

    def round_rect(self, x0, y0, x1, y1, r, fill=None, w=None):
        b = tuple(v * self.k for v in (x0, y0, x1, y1))
        if w:
            self.d.rounded_rectangle(b, r * self.k, outline=fill, width=max(1, int(round(w * self.k))))
        else:
            self.d.rounded_rectangle(b, r * self.k, fill=fill)

    def frame(self, inset, fill, w=.005, r=0.0):
        """Border ruled round the page."""
        self.round_rect(inset, inset, 1 - inset, self.H - inset, r, fill, w)

    def disc(self, x, y, r, fill, ry=None):
        ry = r if ry is None else ry
        self.d.ellipse(tuple(v * self.k for v in (x - r, y - ry, x + r, y + ry)), fill=fill)

    def ring(self, x, y, r, fill, w=.004, ry=None):
        ry = r if ry is None else ry
        self.d.ellipse(tuple(v * self.k for v in (x - r, y - ry, x + r, y + ry)), outline=fill, width=max(1, int(round(w * self.k))))

    def arc(self, x, y, r, a0, a1, fill, w=.004, ry=None):
        ry = r if ry is None else ry
        self.d.arc(tuple(v * self.k for v in (x - r, y - ry, x + r, y + ry)), a0, a1, fill=fill, width=max(1, int(round(w * self.k))))

    def star(self, x, y, r, fill, n=5, inner=.4, rot=-90):
        self.poly([polar(x, y, r if i % 2 == 0 else r * inner, rot + 180 * i / n) for i in range(2 * n)], fill)

    def leaf(self, x, y, length, width, deg, fill, vein=None, bend=0.0):
        """Pointed leaf growing from (x, y) in direction deg."""
        tip = polar(x, y, length, deg); m = polar(x, y, length * .45, deg + bend)
        nx, ny = -math.sin(math.radians(deg)), math.cos(math.radians(deg))
        a = spline([(x, y), (m[0] + nx * width / 2, m[1] + ny * width / 2), tip], 8)
        b = spline([tip, (m[0] - nx * width / 2, m[1] - ny * width / 2), (x, y)], 8)
        self.poly(a + b, fill)
        if vein:
            self.line(spline([(x, y), m, tip], 6), vein, max(.0015, width * .05))

    def crescent(self, x, y, r, fill, dx=.35, dy=-.1):
        s = self.layer(); s.disc(x, y, r, 255); s.disc(x + r * dx, y + r * dy, r * .92, 0)
        self.stamp(s, fill)

    def tree(self, x, y, size, fill, r, deg=-90, w=None, depth=8, spread=24, lean=0.0):
        """Bare branching tree."""
        w = w or size * .10
        if depth == 0 or size < .004:
            return
        x2, y2 = polar(x, y, size * r.uniform(.8, 1.1), deg)
        self.brush([(x, y), (x2, y2)], w, w * .72, fill, curved=False)
        for _ in range(2 if r.random() < .75 else 3):
            self.tree(x2, y2, size * r.uniform(.68, .86), fill, r, deg + r.uniform(-spread, spread) * 1.3 + lean, w * .68, depth - 1, spread, lean)

    # lettering ------------------------------------------------------------
    def text(self, s, x, y, size, face, fill, anchor='mm', track=0.0, deg=0.0, flip=False):
        """One line of type. size in page units, track = extra letterspacing."""
        f = font(face, size * self.k)
        if deg or flip:
            t = Image.new('L', self.im.size, 0); q = Page.__new__(Page)
            q.__dict__.update(self.__dict__); q.im = t; q.d = ImageDraw.Draw(t)
            q.text(s, x, y, size, face, 255, anchor, track)
            if flip: t = t.transpose(Image.FLIP_TOP_BOTTOM); t = ImageChops.offset(t, 0, int(2 * y * self.k - t.size[1]))
            if deg: t = t.rotate(-deg, resample=Image.BICUBIC, center=(x * self.k, y * self.k))
            self.im.paste(fill if isinstance(fill, int) else rgb(fill), (0, 0) + self.im.size, t)
            return
        if not track:
            self.d.text((x * self.k, y * self.k), s, font=f, fill=fill, anchor=anchor)
            return
        adv = [f.getlength(c) + track * self.k for c in s]
        tot = sum(adv) - track * self.k
        px = x * self.k - {'l': 0, 'm': tot / 2, 'r': tot}[anchor[0]]
        for c, a in zip(s, adv):
            self.d.text((px, y * self.k), c, font=f, fill=fill, anchor='l' + anchor[1]); px += a

    def width(self, s, size, face, track=0.0):
        return font(face, size * self.k).getlength(s) / self.k + track * max(0, len(s) - 1)

    def block(self, s, x, y, width, size, face, fill, lead=1.12, track=0.0, anchor='m', justify=False):
        """Lines split at newlines, shrunk to fit the width. y is the top; returns the bottom."""
        for ln in s.split('\n'):
            sz = size
            wd = self.width(ln, sz, face, track)
            if wd > width or justify:
                sz = min(size * (1.6 if justify else 1.0), sz * width / max(wd, 1e-6))
            self.text(ln, x, y + sz * .5, sz, face, fill, anchor + 'm', track * sz / size)
            y += sz * lead
        return y

    def arc_text(self, s, x, y, r, mid, size, face, fill, track=0.0, inside=False):
        """Type set round a circle; mid is the angle of the middle letter."""
        f = font(face, size * self.k)
        adv = [f.getlength(c) / self.k + track for c in s]
        a = mid - (1 if not inside else -1) * math.degrees(sum(adv) / r) / 2
        for c, w in zip(s, adv):
            half = math.degrees(w / r) / 2 * (1 if not inside else -1)
            a += half
            px, py = polar(x, y, r, a)
            self.text(c, px, py, size, face, fill, 'mm', deg=(a + 90) if not inside else (a - 90))
            a += half

    # output ---------------------------------------------------------------
    def final(self):
        """Down-sampled float array."""
        return np.asarray(self.im.convert('RGB').resize((self.w, self.h), Image.LANCZOS)).astype(np.float32) / 255


def mirror(page, fn):
    """Draw with fn(stencil) and return the stencil made symmetrical left to right."""
    s = page.layer(); fn(s)
    s.im = ImageChops.lighter(s.im, s.im.transpose(Image.FLIP_LEFT_RIGHT)); s.d = ImageDraw.Draw(s.im)
    return s


# --------------------------------------------------------------------------
# the world, roughly, as (longitude, latitude) outlines
# --------------------------------------------------------------------------
WORLD = {
    'Africa': [(-17, 15), (-16, 21), (-13, 27), (-10, 30), (-6, 35.8), (-1, 35.7), (5, 36.8), (10, 37.3), (11, 34), (15, 32), (20, 31), (22, 32.8),
    (29, 31),
               (32.5, 31.2), (34, 27.5), (36, 23), (37.5, 19), (39.5, 15.5), (43, 11.5), (51, 11.8), (50, 8), (46, 3), (41, -2), (39, -6),
               (40.5, -11), (40, -15.5),
               (35, -20), (35.5, -24), (32.8, -27), (30, -31.5), (25.5, -34), (20, -34.8), (18, -32.5), (15, -27), (12, -18), (13.5, -11), (12, -5.5),
               (9, -1),
               (9.5, 4), (5, 4.5), (1, 6), (-4, 5.2), (-8, 4.5), (-12, 8), (-15, 11)],
    'Eurasia': [(-9, 37), (-9.5, 39), (-8.8, 43), (-2, 43.5), (-1.5, 46), (-4.6, 48.3), (-1.5, 49.7), (2, 51), (5, 53.3), (8.5, 54), (8, 57),
    (10.5, 57.5), (10, 55),
                (12, 54.3), (18, 54.7), (21, 57), (24, 59.3), (30, 60), (23, 60), (21.5, 63), (25, 65.5), (22, 65.8), (17.5, 62), (18.5, 60),
                (16.5, 57), (13, 55.5),
                (11, 59), (6, 58), (5, 61.5), (13, 67), (20, 70), (28, 71), (40, 67.5), (33, 66.7), (38, 64), (44, 66.5), (46, 68), (54, 68.5),
                (60, 69), (68, 68.5),
                (73, 71), (80, 73), (95, 76), (104, 77.5), (113, 74), (127, 73), (140, 72.5), (160, 70), (178, 69.5), (180, 66), (177, 64.5),
                (170, 60), (163, 58),
                (162, 56), (157, 51.5), (155.5, 56), (160, 60.5), (153, 59), (142, 59), (136, 54.5), (141, 52.5), (139, 48), (134, 43.5),
                (129.5, 41.5), (127.5, 39.5),
                (129.3, 36), (126.5, 34.5), (126, 37.5), (122, 39.5), (118, 39), (122, 37), (119.5, 35), (122, 31), (120, 26.5), (116, 23),
                (110.5, 21), (108, 21.5),
                (106, 19), (109, 13.5), (106.5, 10), (103, 11), (100.5, 13.5), (99.5, 10), (103.5, 2), (101, 3), (98.5, 8), (97.5, 16), (94.5, 16.5),
                (92, 21.5),
                (88, 21.7), (85, 19.5), (80.3, 15), (80, 12), (77.5, 8), (74, 14.5), (72.5, 20), (70, 21), (67, 24.5), (61.5, 25.2), (57, 26.5),
                (51.5, 27.8), (48.5, 30),
                (50.5, 26.5), (51.5, 24.5), (56.3, 26), (59.5, 22.5), (55, 17.5), (45, 12.8), (43, 14.5), (39, 20.5), (35, 28), (34.5, 31.3),
                (36, 36), (31, 36.7),
                (27.5, 37), (26.3, 40), (31, 41.2), (38, 40.8), (41.5, 42), (37.5, 45), (39, 47.2), (35, 46), (33.5, 44.5), (31, 46.6), (28.5, 43.5),
                (28.5, 41.3),
                (24, 40.7), (23, 38), (21.5, 37), (19.5, 41.5), (14, 45), (12.5, 44.5), (16, 41.5), (18.3, 40), (16.5, 38.2), (12.3, 41.7), (9, 44.3),
                (4, 43.3), (3, 41.7),
                (-.5, 38.5), (-2, 36.8), (-5.5, 36.1)],
    'North America': [(-168, 66), (-162, 70), (-156, 71.3), (-140, 69.8), (-128, 70), (-115, 68.5), (-105, 68), (-95, 69), (-88, 68), (-82, 69),
    (-85, 66), (-93, 61),
                      (-94, 58.5), (-88, 56.5), (-82, 55), (-80, 51.5), (-78.5, 55), (-77, 60), (-78, 62.5), (-70, 61), (-64, 60), (-60, 55),
                      (-56, 52), (-60, 50), (-66, 50),
                      (-65, 47.5), (-61, 46), (-66, 43.5), (-70, 43.5), (-70, 41.7), (-74, 40.5), (-76, 37), (-76, 35), (-81, 31.5), (-80, 26),
                      (-81.5, 26), (-83, 29.5),
                      (-89, 30), (-94, 29.5), (-97.3, 27), (-97.5, 22), (-95, 18.5), (-91, 18.7), (-90, 21.2), (-87, 21.5), (-88.5, 16), (-84, 15.7),
                      (-83.5, 11), (-80, 9),
                      (-77.5, 8.5), (-78.5, 7.5), (-83, 8.3), (-87, 12.7), (-94, 16), (-102, 18), (-105.5, 20.5), (-109, 25.5), (-113, 31),
                      (-110, 23.2), (-115, 29.5),
                      (-117.5, 33), (-122, 36.5), (-124.3, 40.5), (-124, 47), (-127, 51), (-132, 55.5), (-140, 59.8), (-150, 60), (-158, 56.5),
                      (-164, 54.5), (-158, 58.5),
                      (-164, 60), (-166, 62)],
    'South America': [(-77.5, 8.5), (-72, 12), (-62, 10.7), (-57, 6), (-51, 4), (-48, -1), (-39, -3.2), (-35, -6), (-35.5, -9.5), (-39, -14),
    (-40, -20), (-44, -23),
                      (-48.5, -26), (-52, -32.5), (-57, -36), (-62, -39), (-65, -42), (-67, -46), (-69, -51), (-68.5, -54.5), (-74, -52),
                      (-75.5, -47), (-73, -38),
                      (-71.5, -30), (-70.3, -18.5), (-76, -14), (-81, -6), (-80, -2.5), (-77.5, 3)],
    'Greenland': [(-73, 78), (-60, 82), (-35, 83.5), (-18, 80), (-20, 73), (-24, 69.5), (-35, 66), (-42, 60.5), (-50, 62), (-53.5, 68), (-57, 74)],
    'Australia': [(114, -22), (115, -34), (118, -35), (124, -33), (131, -31.5), (136, -35), (140, -38), (146.5, -39), (150, -37), (153, -31),
    (153, -25), (146, -19),
                  (142.5, -10.7), (140.8, -17.5), (136.5, -12.2), (131, -12), (129, -15), (124, -16.5)],
    'Britain': [(-5.5, 50.1), (-3.5, 50.3), (1.3, 51.2), (1.7, 52.7), (0, 53.4), (-1.5, 55), (-3, 56), (-2, 57.5), (-3.5, 58.6), (-5, 58.5),
    (-6, 56.7), (-4.7, 55),
                (-3.2, 54), (-4.5, 53.3), (-4.7, 52), (-3, 51.4)],
    'Ireland': [(-10, 51.7), (-6.3, 52.2), (-6, 53.6), (-5.6, 54.6), (-7.5, 55.3), (-10, 54.2), (-9.2, 53)],
    'Iceland': [(-24, 65.5), (-22, 63.9), (-18.5, 63.4), (-14, 64.8), (-16, 66.4), (-21, 66)],
    'Madagascar': [(49.3, -12), (50.4, -15.5), (47.5, -24.8), (44, -24.5), (43.5, -21), (44.5, -16.3)],
    'Japan': [(131, 31.5), (135.5, 33.6), (140, 35.2), (142, 39.5), (140.3, 41), (139.5, 38), (136, 36), (131, 34.3)],
    'Yezo': [(140, 42), (145, 43.3), (142, 45.3)],
    'Borneo': [(109, 1.5), (113, 3.2), (117, 7), (119, 5), (116, -3.5), (110.5, -3)],
    'Sumatra': [(95.5, 5.5), (104, -1.8), (105.7, -5.8), (101, -2.7)],
    'Java': [(105.5, -6.7), (114.3, -7.7), (114, -8.6), (106.5, -7.4)],
    'New Guinea': [(131, -1), (141, -2.7), (150.5, -10.5), (143, -8.8), (137.5, -8), (133, -4)],
    'Celebes': [(120, -5.5), (121, .8), (125, 1.5), (121.5, -1), (122.5, -5)],
    'Philippines': [(120.5, 18.3), (122, 14), (124.5, 11), (126.3, 7), (122, 7.2), (121, 13.5)],
    'New Zealand': [(173, -35), (178.3, -37.8), (175.3, -41.5), (174, -39)],
    'New Zealand, south': [(172.7, -40.6), (174.2, -41.8), (169, -46.5), (166.6, -46), (171, -42.5)],
    'Cuba': [(-84.8, 22), (-80, 23), (-74.3, 20.2), (-78, 20)],
    'Hispaniola': [(-74.3, 18.5), (-72.5, 20), (-68.5, 18.5)],
    'Ceylon': [(80, 9.7), (81.8, 7), (80.3, 6)],
    'Baffin': [(-80, 73.5), (-68, 70), (-62, 66.5), (-66, 62.5), (-73, 64.5), (-78, 70)],
    'Ellesmere': [(-90, 76.5), (-78, 76.3), (-65, 81.5), (-80, 83), (-92, 81)],
    'Victoria': [(-117, 72.5), (-105, 73), (-102, 69.2), (-115, 69.3)],
    'Novaya Zemlya': [(52, 71.5), (57, 70.7), (68, 76.5), (60, 76)],
}
CASPIAN = [(49, 37), (53, 37), (53.5, 41), (51, 45), (49, 46.5), (47.5, 44), (49.5, 40.5)]


def coast(pts, seed=1, step=2.2, rough=.75):
    """Break long straight runs of an outline into a crinkled shore."""
    r = stream('coast', seed); out = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step)); L = math.hypot(x1 - x0, y1 - y0) / n
        for i in range(n):
            t = i / n; j = rough * L * .35 if i else 0
            out.append((x0 + (x1 - x0) * t + r.uniform(-j, j), y0 + (y1 - y0) * t + r.uniform(-j, j)))
    return out


# --------------------------------------------------------------------------
# sheets
# --------------------------------------------------------------------------
def save_sheet(name, a, quality=90):
    im = Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8))
    path = os.path.join(HERE, name)
    if name.endswith('.jpg'):
        im.save(path, quality=quality, subsampling=0, optimize=True)
    else:
        im.save(path, optimize=True)
    return path


def save_index(name, data):
    with open(os.path.join(HERE, name), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def stream(*key):
    return random.Random('|'.join(str(k) for k in key))
