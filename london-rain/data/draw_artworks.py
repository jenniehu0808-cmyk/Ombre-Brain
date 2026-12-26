"""Thirty-six invented pictures for the print and picture dealers.

    python data/draw_artworks.py          writes artworks.jpg and artworks.json

Maps, botanical plates, oil paintings, architectural engravings, playbills,
title pages and a page of music, all drawn from scratch. Upright pictures are
341 x 512 pixels, wide ones 512 x 341; the index file gives each rectangle.
"""
import math

import cv2
import numpy as np
from scipy.spatial import Voronoi, cKDTree

from draw_tools import (WORLD, Page, blend, coast, noise, polar, rgb, save_index, save_sheet, smooth, spline, stream)

SHEET = (2048, 3072)
TALL, WIDE = (341, 512), (512, 341)
PAPER, INK, OXBLOOD = '#E9DDBF', '#2A2018', '#8E2A1E'
ART = []


def art(key, title, kind, size):
    """Register a picture. The function returns a float array of the given size."""
    def register(fn):
        ART.append(dict(key=key, title=title, kind=kind, size=size, draw=fn))
        return fn
    return register


def col(c):
    return np.array(rgb(c), np.float32) / 255


# --------------------------------------------------------------------------
# paper and printing
# --------------------------------------------------------------------------
def old_paper(size, seed, tone=PAPER, spots=14, folds=(), plate=.03):
    """Blank sheet: toned edges, foxing, folds and the dent of the plate."""
    w, h = size; r = np.random.default_rng(seed)
    X, Y = np.meshgrid((np.arange(w) + .5) / w, (np.arange(h) + .5) / w); H = h / w
    a = np.ones((h, w, 3), np.float32) * col(tone)
    n = noise(h, w, 150, seed, 4)
    edge = np.minimum(np.minimum(X, 1 - X), np.minimum(Y, H - Y))
    m = (smooth(.12 - edge, 0, .12) * .32 + n * .16)[..., None]
    a = a * (1 - m) + a * np.array([.88, .74, .50]) * m
    a *= 1 + r.normal(0, .010, (h, w, 1))
    for _ in range(spots):
        x, y, q = r.random(), r.random() * H, r.uniform(.003, .012)
        a -= (np.exp(-((X - x) ** 2 + (Y - y) ** 2) / q ** 2) * r.uniform(.05, .16))[..., None] * np.array([.4, .8, 1.2])
    for f in folds:
        a *= 1 - (np.exp(-((X - f) / .004) ** 2) * .16 - np.exp(-((X - f - .006) / .004) ** 2) * .07)[..., None]
    if plate:
        d = np.abs(edge - plate); a *= 1 - (np.exp(-(d / .0022) ** 2) * .13)[..., None]
    return np.clip(a, 0, 1)


def printed(ink, seed, colour=INK, wash=None, box=None, **paper):
    """Print a page of ink coverage (a Page in L mode, or an array) on old paper.
    wash is an optional layer of watercolour, kept inside box (page units)."""
    if isinstance(ink, Page):
        size = (ink.w, ink.h); k = np.asarray(ink.im).astype(np.float32) / 255
    else:
        k, size = ink
    k = cv2.resize(k.astype(np.float32), size, interpolation=cv2.INTER_AREA)
    a = old_paper(size, seed, **paper)
    if wash is not None:
        c = cv2.resize(wash.astype(np.float32), size, interpolation=cv2.INTER_AREA)
        if box:
            x0, y0, x1, y1 = (int(round(v * size[0])) for v in box)
            m = np.zeros((size[1], size[0], 1), np.float32)
            m[y0:y1, x0:x1] = 1
            c = c * m + 1 - m
        a = a * c
    k = np.clip(k * (.90 + .16 * noise(size[1], size[0], 40, seed + 9, 2)), 0, 1)[..., None]
    return a * (1 - k) + col(colour) * k


def engrave(tone, pitch=10.0, deg=0.0, cross=.42, seed=0, wobble=.5):
    """Turn a grey picture (1 = white) into ruled lines that swell in the shadows."""
    h, w = tone.shape; Y, X = np.mgrid[0:h, 0:w].astype(np.float32); dark = 1 - np.clip(tone, 0, 1)
    wob = (noise(h, w, 260, seed + 3, 2) - .5) * wobble * 6.283
    out = np.zeros_like(dark)
    for k, (d, start) in enumerate(((deg, .03), (deg + 62, cross), (deg - 48, cross + .28))):
        a = math.radians(d); s = .5 + .5 * np.cos(2 * np.pi * (X * math.sin(a) + Y * math.cos(a)) / pitch + wob)
        q = np.clip((dark - start) / (1 - start), 0, 1) * (.92 if k == 0 else .75)
        out = np.maximum(out, smooth(s, 1 - q - .16, 1 - q + .16) * (q > .015))
    return out


def grey(p):
    """The page as a tone image, 0 black to 1 white."""
    return np.asarray(p.im.convert('L')).astype(np.float32) / 255


def lines_of(p):
    """The page as ink coverage."""
    return 1 - grey(p)


# --------------------------------------------------------------------------
# oil paint
# --------------------------------------------------------------------------
def oil(base, seed, brushes=(26, 13, 7, 4), ground='#3A2616', varnish=.55, cracks=.35, detail=1.0):
    """Repaint a smooth picture (float array, twice the final size) with brush strokes."""
    h, w = base.shape[:2]; r = np.random.default_rng(seed); base = np.clip(base, 0, 1).astype(np.float32)
    can = np.ones_like(base) * col(ground); relief = np.zeros((h, w), np.float32)
    for q, R in enumerate(brushes):
        ref = cv2.GaussianBlur(base, (0, 0), R * .45); g = cv2.cvtColor(ref, cv2.COLOR_RGB2GRAY)
        gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=5), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=5)
        flow = cv2.GaussianBlur(np.dstack([gx, gy]), (0, 0), R * .8 + 2)
        turn = (noise(h, w, 120, seed + q, 2) - .5) * 2.4
        err = np.abs(can - ref).sum(2); step = max(2, int(R * .8))
        ys, xs = np.mgrid[step // 2:h:step, step // 2:w:step]
        pts = np.stack([xs.ravel(), ys.ravel()], 1) + r.integers(-step // 2, step // 2 + 1, (xs.size, 2))
        pts[:, 0] = np.clip(pts[:, 0], 0, w - 1); pts[:, 1] = np.clip(pts[:, 1], 0, h - 1)
        keep = err[pts[:, 1], pts[:, 0]] > (0 if q == 0 else .055 / detail); pts = pts[keep]; r.shuffle(pts)
        for x, y in pts:
            c = np.clip(ref[y, x] * r.uniform(.93, 1.07) + r.normal(0, .009, 3), 0, 1); px, py = float(x), float(y); path = [(int(px), int(py))]
            for _ in range(r.integers(3, 7)):
                fx, fy = flow[int(py), int(px)]; m = math.hypot(fx, fy)
                a = math.atan2(fx, -fy) if m > .012 else turn[int(py), int(px)]
                px, py = px + math.cos(a) * R * .9, py + math.sin(a) * R * .9
                if not (0 <= px < w and 0 <= py < h) or np.abs(ref[int(py), int(px)] - c).sum() > .22: break
                path.append((int(px), int(py)))
            if len(path) == 1: path.append((path[0][0] + 1, path[0][1]))
            poly = [np.array(path, np.int32)]
            cv2.polylines(can, poly, False, tuple(float(v) for v in c), R, cv2.LINE_AA)
            cv2.polylines(relief, poly, False, float(r.random()), max(1, R - 1), cv2.LINE_AA)
    lit = cv2.GaussianBlur(relief, (0, 0), 1.2); shade = (np.roll(lit, 1, 0) - np.roll(lit, -1, 0)) + (np.roll(lit, 1, 1) - np.roll(lit, -1, 1)) * .6
    can = can * (1 + shade[..., None] * .16)
    Y, X = np.mgrid[0:h, 0:w]; v = np.clip(np.hypot((X / w - .5) * 1.1, (Y / h - .5) * 1.1) - .30, 0, 1)[..., None]
    warm = np.array([1.0, .90, .66]) * (1 - v * .9)
    can = can * (1 - varnish) + can * warm * varnish
    if cracks:
        n = int(w * h / 1500); vor = Voronoi(np.random.default_rng(seed + 5).random((n, 2)) * [w, h]); m = np.zeros((h, w), np.float32)
        for a, b in vor.ridge_vertices:
            if a >= 0 and b >= 0 and np.abs(vor.vertices[[a, b]]).max() < 9999:
                cv2.line(m, tuple(int(t) for t in vor.vertices[a]), tuple(int(t) for t in vor.vertices[b]), 1.0, 1, cv2.LINE_AA)
        can = can * (1 - m[..., None] * cracks * noise(h, w, 200, seed + 6, 2)[..., None])
    return np.clip(cv2.resize(can.astype(np.float32), (w // 2, h // 2), interpolation=cv2.INTER_AREA), 0, 1) ** .86


def canvas(size):
    """Working grid for a painting at twice the final size: X, Y in page units."""
    w, h = size[0] * 2, size[1] * 2
    return np.meshgrid((np.arange(w) + .5) / w, (np.arange(h) + .5) / w)


def lay(a, colour, m):
    """Blend a colour into a picture through a mask."""
    return a + (np.asarray(colour, np.float32) - a) * np.clip(m, 0, 1)[..., None]


def ramp(t, stops):
    """Colour ramp over an array: [(position, colour), ...]."""
    c = np.array([col(q) for _, q in stops]); x = [s for s, _ in stops]
    return np.stack([np.interp(t, x, c[:, i]) for i in range(3)], -1).astype(np.float32)


# --------------------------------------------------------------------------
# solids: a small signed-distance renderer for sitters and still lifes
# --------------------------------------------------------------------------
def ell(P, c, r):
    q = (P - np.array(c, np.float32)) / np.array(r, np.float32)
    k = np.linalg.norm(q, axis=1)
    g = np.linalg.norm(q / np.array(r, np.float32), axis=1)
    return k * (k - 1) / np.maximum(g, 1e-6)


def cap(P, a, b, r0, r1=None):
    a, b = np.array(a, np.float32), np.array(b, np.float32); r1 = r0 if r1 is None else r1
    d = b - a; t = np.clip(((P - a) @ d) / (d @ d), 0, 1); return np.linalg.norm(P - a - t[:, None] * d, axis=1) - (r0 + (r1 - r0) * t)


def join(a, b, k):
    """Smooth union."""
    h = np.clip(.5 + .5 * (b - a) / k, 0, 1); return b + (a - b) * h - k * h * (1 - h)


def cut(a, b, k):
    """Smoothly carve b out of a."""
    return -join(-a, b, k)


def turn(P, deg, axis='z'):
    """Points in the frame of a part turned by deg."""
    a = math.radians(-deg); c, s = math.cos(a), math.sin(a); i, j = {'z': (0, 1), 'x': (1, 2), 'y': (2, 0)}[axis]
    Q = P.copy(); Q[:, i] = P[:, i] * c - P[:, j] * s; Q[:, j] = P[:, i] * s + P[:, j] * c; return Q


def model(parts, final, view, light=(-.55, -.60, .62), ambient=.10, soft=9.0, quality=.6):
    """Render solids front on. parts: [(distance function, colour function)], view: (x0, x1, z0, z1).
    Returns the lit colour and a coverage mask at twice the final size."""
    w, h = int(final[0] * quality), int(final[1] * quality); x0, x1, z0, z1 = view
    X, Z = np.meshgrid(np.linspace(x0, x1, w), np.linspace(z1, z0, h)); N = w * h
    O = np.stack([X.ravel(), np.full(N, -2.2), Z.ravel()], 1).astype(np.float32)
    t = np.zeros(N, np.float32)
    live = np.arange(N)
    hit = np.zeros(N, bool)
    whole = lambda Q: np.min(np.stack([f(Q) for f, _ in parts]), 0)
    for _ in range(64):
        Q = O[live]; Q[:, 1] += t[live]; d = whole(Q); t[live] += d * .85; done = d < .0022; hit[live[done]] = True
        live = live[~done & (t[live] < 5.0)]
        if len(live) == 0: break
    idx = np.where(hit)[0]; Q = O[idx]; Q[:, 1] += t[idx]; e = .004; n = np.zeros_like(Q)
    for i in range(3):
        q = Q.copy(); q[:, i] += e; p = Q.copy(); p[:, i] -= e; n[:, i] = whole(q) - whole(p)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9; l = np.array(light, np.float32); l /= np.linalg.norm(l)
    sh = np.ones(len(idx), np.float32); s = np.full(len(idx), .03, np.float32)
    for _ in range(22):
        d = whole(Q + n * .01 + l * s[:, None]); sh = np.minimum(sh, np.clip(soft * d / s, 0, 1)); s += np.clip(d, .015, .16)
    ds = np.stack([f(Q) for f, _ in parts]); who = ds.argmin(0); c = np.zeros((len(idx), 3), np.float32)
    for i, (_, fn) in enumerate(parts):
        m = who == i
        if m.any(): c[m] = fn(Q[m], n[m])
    dif = np.clip(n @ l, 0, 1) * sh
    amb = ambient * (.6 + .4 * n[:, 2])
    half = l + np.array([0, -1, 0])
    half /= np.linalg.norm(half)
    sp = np.clip(n @ half, 0, 1) ** 40 * sh
    out = np.zeros((N, 3), np.float32); out[idx] = c * (dif[:, None] * np.array([1.06, .98, .84]) + amb[:, None]) + sp[:, None] * .10
    cov = hit.astype(np.float32).reshape(h, w); big = (final[0] * 2, final[1] * 2)
    return cv2.resize(out.reshape(h, w, 3), big, interpolation=cv2.INTER_CUBIC), np.clip(cv2.resize(cov, big, interpolation=cv2.INTER_LINEAR), 0, 1)


def flat(c):
    c = col(c); return lambda Q, n: np.repeat(c[None], len(Q), 0)


# --------------------------------------------------------------------------
# maps
# --------------------------------------------------------------------------
class MapFrame:
    """Longitude and latitude to page units inside a ruled border."""

    def __init__(self, lon, lat, box):
        self.lon, self.lat, self.box = lon, lat, box

    def __call__(self, lat, lon):
        x0, y0, x1, y1 = self.box
        return (x0 + (lon - self.lon[0]) / (self.lon[1] - self.lon[0]) * (x1 - x0),
                y0 + (self.lat[1] - lat) / (self.lat[1] - self.lat[0]) * (y1 - y0))

    def path(self, pts):
        return [self(*q) for q in pts]


THAMES = [(51.4640, -.1905), (51.4731, -.1789), (51.4811, -.1727), (51.4823, -.1667), (51.4847, -.1500), (51.4838, -.1370), (51.4875, -.1268),
        (51.4944, -.1232),
          (51.5009, -.1219), (51.5062, -.1203), (51.5086, -.1169), (51.5103, -.1100), (51.5097, -.1042), (51.5102, -.0985), (51.5091, -.0942),
          (51.5079, -.0877),
          (51.5066, -.0814), (51.5055, -.0754), (51.5038, -.0700), (51.5010, -.0640), (51.5016, -.0560), (51.5060, -.0465), (51.5085, -.0380),
          (51.5060, -.0300),
          (51.4950, -.0280), (51.4870, -.0310), (51.4838, -.0200), (51.4850, -.0070), (51.4950, .0010)]
THAMES_WIDE = [(51.486, -.605), (51.433, -.515), (51.39, -.485), (51.39, -.42), (51.403, -.342), (51.41, -.308), (51.431, -.322), (51.457, -.307),
        (51.487, -.287),
               (51.474, -.25), (51.488, -.23), (51.467, -.213), (51.477, -.175), (51.484, -.14), (51.501, -.122), (51.510, -.10), (51.503, -.06),
               (51.508, -.038), (51.485, -.012),
               (51.507, .0), (51.495, .065), (51.515, .11), (51.483, .18), (51.478, .235), (51.455, .285), (51.47, .33), (51.446, .37), (51.462, .45)]


def river(p, pts, widths, fill):
    """Ribbon of varying width along a smooth course."""
    q = np.array(spline(pts, 16)); n = len(q); t = np.gradient(q, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
    wd = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(widths)), widths)[:, None] / 2; nn = np.stack([-t[:, 1], t[:, 0]], 1) * wd
    p.poly([tuple(v) for v in np.concatenate([q + nn, (q - nn)[::-1]])], fill)


def shore_lines(water, gaps=(2, 7, 13, 20, 28, 37), weight=(1.3, .8, .7, .6, .5, .5)):
    """Engraver's water lining: fine lines following the banks."""
    d = cv2.distanceTransform((water > .5).astype(np.uint8), cv2.DIST_L2, 5); out = np.zeros_like(d)
    for g, w in zip(gaps, weight): out = np.maximum(out, np.clip(w + .6 - np.abs(d - g), 0, 1))
    return out * (water > .5)


def town(mask, seed, cell=(24, 40), street=2.6, districts=70, wander=5.0):
    """Hatched blocks of houses between irregular streets, inside a mask."""
    h, w = mask.shape; r = np.random.default_rng(seed); ys, xs = np.where(mask > .5); k = r.integers(0, len(ys), districts)
    S = np.stack([xs[k], ys[k]], 1).astype(float); Y, X = np.mgrid[0:h, 0:w].astype(np.float32); out = np.zeros((h, w), np.float32)
    X2 = X + (noise(h, w, 120, seed, 2) - .5) * wander * 3; Y2 = Y + (noise(h, w, 120, seed + 1, 2) - .5) * wander * 3
    d, i = cKDTree(S).query(np.stack([xs, ys], 1), k=2)
    a = r.uniform(-.5, .5, districts)
    A, B = r.uniform(*cell, districts), r.uniform(*cell, districts)
    j = i[:, 0]
    dx, dy = X2[ys, xs] - S[j, 0], Y2[ys, xs] - S[j, 1]
    u, v = dx * np.cos(a[j]) + dy * np.sin(a[j]), -dx * np.sin(a[j]) + dy * np.cos(a[j])
    cu, cv = np.floor(u / A[j]), np.floor(v / B[j]); fu, fv = u - cu * A[j], v - cv * B[j]
    e = np.minimum(np.minimum(fu, A[j] - fu), np.minimum(fv, B[j] - fv)); e = np.minimum(e, (d[:, 1] - d[:, 0]) * .5)
    tone = np.sin(cu * 12.99 + cv * 78.23 + j * 37.7) * 43758.5453; tone -= np.floor(tone)
    hatch = .5 + .5 * np.cos((X[ys, xs] + Y[ys, xs]) * 1.25)
    ink = np.where(e > street, .34 + tone * .24 + hatch * .20, 0) + np.clip(1.4 - np.abs(e - street), 0, 1) * .55
    out[ys, xs] = np.where(tone > .955, np.clip(1.4 - np.abs(e - street), 0, 1), np.clip(ink, 0, 1)); return out


def countryside(mask, seed, cell=(70, 120)):
    """Hedged fields, ploughed lines and scattered trees."""
    h, w = mask.shape; f = town(mask, seed, cell, 1.0, 40, 14.0); r = np.random.default_rng(seed + 7); lab = np.zeros((h, w), np.float32)
    f = np.where(f > .8, .62, 0) * (noise(h, w, 9, seed, 1) > .35)
    Y, X = np.mgrid[0:h, 0:w]; plough = (.5 + .5 * np.cos((X * .5 + Y) * .9)) * (noise(h, w, 130, seed + 3, 1) > .58) * .22
    for _ in range(int(mask.sum() / 900)):
        x, y = r.integers(4, w - 4), r.integers(4, h - 4)
        if mask[y, x] > .5:
            cv2.circle(lab, (int(x), int(y)), int(r.integers(2, 4)), .65, -1, cv2.LINE_AA)
            cv2.line(lab, (int(x) + 2, int(y) + 2), (int(x) + 7, int(y) + 2), .4, 1, cv2.LINE_AA)
    return np.maximum(np.maximum(f, plough), lab) * (mask > .5)


def compass(p, x, y, r, rhumbs=False, ink=255, paper=0):
    """Compass rose with a fleur-de-lis on the north point."""
    if rhumbs:
        for k in range(16): p.line([polar(x, y, r, k * 22.5), polar(x, y, 1.6, k * 22.5)], int(ink * .30), .0009)
    p.disc(x, y, r * .98, paper); p.ring(x, y, r * .72, ink, .0016); p.ring(x, y, r * .66, ink, .0010)
    for k in list(range(1, 16, 2)) + [2, 6, 10, 14, 0, 4, 8, 12]:
        L = r * (.60 if k % 2 else (.80 if k % 4 else 1.0)); a = k * 22.5; b = r * (.10 if k % 2 else .17)
        for s, f in ((-1, ink), (1, paper)):
            q = [(x, y), polar(x, y, b, a + s * 45), polar(x, y, L, a)]; p.poly(q, f); p.line(q, ink, .0010, True)
    for s in (-1, 1): p.brush([(x, y - r * 1.02), (x + s * r * .20, y - r * 1.22), (x + s * r * .10, y - r * 1.34)], r * .03, r * .06, ink)
    p.brush([(x, y - r), (x, y - r * 1.45)], r * .10, r * .01, ink, curved=False); p.disc(x, y, r * .06, ink)


def cartouche(p, x, y, w, h, ink=255, paper=0):
    """Scrolled frame for a map title, blank inside."""
    for s in (-1, 1):
        for t in (-1, 1):
            q = [(x + s * w * (.50 + .055 * math.cos(a) * (1 - a / 9)),
                    y + t * h * .5 + t * h * .10 * math.sin(a) * (1 - a / 9)) for a in np.linspace(0, 7.5, 30)]
            p.line(q, ink, .0026)
            p.leaf(x + s * w * .50, y + t * h * .52, .034, .014, 90 * t - s * t * 55, ink)
            p.leaf(x + s * w * .46, y + t * h * .55, .030, .012, 90 * t - s * t * 80, ink)
    p.round_rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, h * .10, paper)
    p.round_rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, h * .10, ink, .0026)
    p.round_rect(x - w / 2 + .006, y - h / 2 + .006, x + w / 2 - .006, y + h / 2 - .006, h * .08, ink, .0010)
    for t in (-1, 1):
        p.leaf(x, y + t * h * .5, .036, .018, 90 * t, ink)
        [p.leaf(x, y + t * h * .5, .040, .013, 90 * t + s * 48, ink) for s in (-1, 1)]


def map_border(p, x0, y0, x1, y1, ticks=48, ink=255, paper=0):
    """Neat line with a chequered scale of degrees."""
    p.rect(0, 0, 1, y0, paper); p.rect(0, y1, 1, p.H, paper); p.rect(0, 0, x0, p.H, paper); p.rect(x1, 0, 1, p.H, paper)
    for o, w in ((0, .0016), (.0065, .0010), (.0125, .0030)): p.rect(x0 - o, y0 - o, x1 + o, y1 + o, ink, w)
    s = (x1 - x0) / ticks
    for i in range(0, ticks, 2):
        for y in (y0 - .0060, y1 + .0008): p.rect(x0 + i * s, y, x0 + (i + 1) * s, y + .0052, ink)
    for i in range(0, int((y1 - y0) / s), 2):
        for x in (x0 - .0060, x1 + .0008): p.rect(x, y0 + i * s, x + .0052, y0 + (i + 1) * s, ink)


def lettered_curve(p, s, pts, size, face, ink, track=.0):
    """Type spaced out along a curve."""
    q = np.array(spline(pts, 24)); d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    adv = [p.width(c, size, face) + track for c in s]; at = (d[-1] - sum(adv)) / 2
    for c, a in zip(s, adv):
        t = at + a / 2
        x, y = np.interp(t, d, q[:, 0]), np.interp(t, d, q[:, 1])
        x2, y2 = np.interp(t + .004, d, q[:, 0]), np.interp(t + .004, d, q[:, 1])
        p.text(c, x, y, size, face, ink, deg=math.degrees(math.atan2(y2 - y, x2 - x))); at += a


@art('london', 'London, Westminster and Southwark', 'map', WIDE)
def _():
    p = Page(*WIDE, 0, 4, 'L'); M = MapFrame((-.186, -.012), (51.4685, 51.5370), (.032, .032, .968, .634)); H, W = p.im.size[1], p.im.size[0]
    wp = p.layer(); river(wp, M.path(THAMES), [.018, .017, .018, .020, .022, .022, .024, .026, .030, .032], 255); water = np.asarray(wp.im) / 255.
    bp = p.layer(); bp.poly(spline(M.path([(51.5020, -.1560), (51.5140, -.1600), (51.5235, -.1480), (51.5255, -.1250), (51.5270, -.1080),
            (51.5285, -.0850), (51.5270, -.0700), (51.5215, -.0560), (51.5125, -.0420),
                                      (51.5090, -.0360), (51.5030, -.0480), (51.4985, -.0560), (51.4950, -.0680), (51.4925, -.0830),
                                      (51.4905, -.1010), (51.4935, -.1120), (51.4960, -.1210), (51.4915, -.1290), (51.4945, -.1400)]), 8, True), 255)
    park = p.layer()
    parks = [[(51.5130, -.1595), (51.5030, -.1535), (51.5018, -.1620), (51.5025, -.1800), (51.5110, -.1800)],
            [(51.5060, -.1290), (51.5005, -.1310), (51.5005, -.1425), (51.5042, -.1400)], [(51.5068, -.1420), (51.5030, -.1500), (51.5018, -.1432),
            (51.5045, -.1405)]]
    for q in parks: park.poly(spline(M.path(q), 6, True), 255)
    green = np.asarray(park.im) / 255.; built = (np.asarray(bp.im) / 255.) * (green < .5) * (water < .5)
    ink = np.maximum(town(built, 3), countryside(((built < .5) & (water < .5) & (green < .5)).astype(np.float32), 8))
    ink = np.maximum(ink, shore_lines(water) * .85)
    dots = np.zeros((H, W), np.float32); r = stream('park')
    for _ in range(900):
        x, y = r.randrange(W), r.randrange(H)
        if green[y, x] > .5: cv2.circle(dots, (x, y), 2, .55, -1, cv2.LINE_AA)
    p.put(np.maximum(ink, dots))
    for q in parks: p.line(spline(M.path(q), 6, True), 200, .0016, True)
    roads = [[(51.5205, -.1720), (51.5132, -.1589), (51.5152, -.1418), (51.5165, -.1310), (51.5174, -.1200), (51.5177, -.1075), (51.5155, -.0990),
            (51.5134, -.0890), (51.5142, -.0755), (51.5195, -.0600), (51.5250, -.0330), (51.5285, -.0100)],
             [(51.5010, -.1860), (51.5028, -.1527), (51.5101, -.1340), (51.5074, -.1278), (51.5115, -.1190), (51.5137, -.1115), (51.5141, -.1045),
             (51.5138, -.0984), (51.5134, -.0890), (51.5175, -.0815), (51.5265, -.0780), (51.5370, -.0755)],
             [(51.5205, -.1700), (51.5230, -.1540), (51.5265, -.1330), (51.5308, -.1230), (51.5322, -.1060), (51.5265, -.0880), (51.5200, -.0870)],
             [(51.5165, -.1310), (51.5255, -.1385), (51.5370, -.1400)], [(51.5180, -.1110), (51.5308, -.1220), (51.5370, -.1190)],
             [(51.5322, -.1060), (51.5370, -.1040)], [(51.5074, -.1278), (51.5010, -.1262), (51.4950, -.1290), (51.4925, -.1565), (51.4850, -.1750),
             (51.4780, -.1860)], [(51.5094, -.0866), (51.5060, -.0890), (51.5011, -.0935), (51.4945, -.1005), (51.4885, -.1055), (51.4760, -.1150),
             (51.4685, -.1200)],
             [(51.5012, -.1235), (51.5000, -.1160), (51.4985, -.1050), (51.5011, -.0935), (51.4990, -.0650), (51.4900, -.0480), (51.4830, -.0320)],
             [(51.5110, -.1043), (51.4985, -.1050), (51.4945, -.1005), (51.4945, -.0855), (51.4825, -.0620), (51.4760, -.0360)],
             [(51.4985, -.1050), (51.4858, -.1240), (51.4760, -.1450)], [(51.5142, -.0755), (51.5120, -.0550), (51.5115, -.0330), (51.5110, -.0120)]]
    for q in roads: p.line(spline(M.path(q), 6), 235, .0064)
    for q in roads: p.line(spline(M.path(q), 6), 0, .0038)
    for y0, x0, y1, x1 in ((51.5003, -.1255, 51.5013, -.1185), (51.5115, -.1043, 51.5078, -.1045), (51.5096, -.0868, 51.5062, -.0888)):
        p.line(M.path([(y0, x0), (y1, x1)]), 255, .0068)
        p.line(M.path([(y0, x0), (y1, x1)]), 0, .0040)
    r = stream('boats')
    for q in spline(M.path(THAMES[15:24]), 3)[2::2]:
        x, y = q[0] + r.uniform(-.006, .006), q[1] + r.uniform(-.004, .004)
        p.brush([(x - .006, y), (x, y + .002), (x + .006, y)], .001, .001, 255, mid=.003)
        p.line([(x, y), (x, y - .008)], 255, .0008)
    def label(s, lat, lon, size, face='IMFellSC', track=.004, halo=True):
        x, y = M(lat, lon)
        if halo: w = p.width(s, size, face, track) / 2; p.stamp(_halo(p, x, y, w + .010, size * .72), 0, .96, .002)
        p.text(s, x, y, size, face, 255, track=track)
    label('THE CITY', 51.5160, -.0915, .024, track=.010)
    label('WESTMINSTER', 51.5120, -.1370, .0185, track=.003)
    label('SOUTHWARK', 51.4998, -.0880, .0185, track=.004)
    label('LAMBETH', 51.4965, -.1130, .0135)
    label('Hyde Park', 51.5070, -.1690, .018, 'IMFellItalic', .001, False)
    label('Islington', 51.5338, -.0985, .0145, 'IMFellItalic', .001)
    label('Chelsea', 51.4880, -.1700, .0145, 'IMFellItalic', .001)
    label('Stepney', 51.5165, -.0420, .0145, 'IMFellItalic', .001)
    label('St Giles', 51.5188, -.1262, .0125, 'IMFellItalic', .001)
    label('Rotherhithe', 51.4965, -.0480, .0130, 'IMFellItalic', .001)
    lettered_curve(p, 'THE  RIVER  THAMES', M.path([(51.4985, -.1220), (51.5065, -.1205), (51.5095, -.1130), (51.5100, -.1000), (51.5085, -.0905)]),
            .0115, 'IMFellSC', 255, .0035)
    compass(p, .110, .135, .058); cartouche(p, .150, .545, .195, .130)
    p.block('A New Plan of', .150, .492, .13, .0165, 'IMFellItalic', 255)
    p.block('LONDON', .150, .508, .16, .042, 'IMFellSC', 255)
    p.block('WESTMINSTER\nand SOUTHWARK', .150, .553, .16, .0175, 'IMFellSC', 255, 1.05)
    p.text('Engraved for the Curious, 1761', .150, .598, .0105, 'IMFellItalic', 255)
    p.rect(.775, .560, .958, .624, 0)
    p.rect(.775, .560, .958, .624, 255, .0014)
    p.text('A Scale of One Mile', .866, .573, .0120, 'IMFellItalic', 255)
    for i in range(8): x = .795 + i * .018; p.rect(x, .588, x + .018, .594, 255) if i % 2 == 0 else p.rect(x, .588, x + .018, .594, 255, .001)
    p.text('Sold by the Booksellers in St Martin’s Lane', .866, .611, .0088, 'IMFellItalic', 255); map_border(p, .032, .032, .968, .634)
    wash = np.ones((H, W, 3), np.float32); wash = lay(wash, [.80, .90, .90], water); wash = lay(wash, [.84, .92, .74], green); wide = cv2.GaussianBlur
    for q, c in (([(51.5185, -.1115), (51.5185, -.0800), (51.5120, -.0755), (51.5062, -.0780), (51.5085, -.1100)], [.96, .72, .70]),
            ([(51.5255, -.1600), (51.5210, -.1125), (51.5110, -.1105), (51.4900, -.1250), (51.4960, -.1560)], [.97, .90, .58]),
            ([(51.5058, -.1080), (51.5050, -.0700), (51.4930, -.0720), (51.4920, -.1080)], [.80, .88, .66])):
        z = p.layer()
        z.poly(spline(M.path(q), 6, True), 255)
        zz = np.asarray(z.im) / 255. * (water < .5)
        rim = wide(zz.astype(np.float32), (0, 0), 14)
        wash = lay(wash, c, zz * (.42 + .9 * np.clip(1 - np.abs(rim - .55) * 4, 0, 1)))
    return printed(p, 11, wash=wash, box=(.032, .032, .968, .634), folds=(.5,), plate=.012)


def _halo(p, x, y, w, h):
    s = p.layer(); s.disc(x, y, w, 255, h); return s


@art('environs', 'The Country Twenty Miles round London', 'map', WIDE)
def _():
    p = Page(*WIDE, 0, 4, 'L')
    M = MapFrame((-.62, .40), (51.275, 51.705), (.032, .032, .968, .634))
    H, W = p.im.size[1], p.im.size[0]
    r = stream('environs')
    wp = p.layer()
    river(wp, M.path(THAMES_WIDE), [.003, .004, .0045, .005, .006, .007, .008, .010, .013, .018, .028], 255)
    water = np.asarray(wp.im) / 255.
    for q in ([(51.70, -.03), (51.62, -.02), (51.55, -.03), (51.508, -.005)], [(51.30, .02), (51.38, .01), (51.44, .01), (51.485, -.015)],
            [(51.30, .22), (51.40, .21), (51.47, .23)], [(51.28, -.34), (51.33, -.33), (51.40, -.335)], [(51.70, -.48), (51.58, -.49), (51.44, -.51)],
            [(51.33, -.17), (51.40, -.18), (51.46, -.19)], [(51.69, .17), (51.60, .21), (51.515, .20)]):
        p.line(spline(M.path(q), 10), 190, .0014)
    p.stamp(wp, 0); banks = shore_lines(water, (1.5, 5, 9), (1.2, .7, .6))
    for (lat, lon, n) in ((51.565, -.16, 9), (51.66, .05, 10), (51.42, -.24, 6), (51.33, .06, 11), (51.30, -.15, 12), (51.63, -.28, 7),
            (51.34, -.42, 7), (51.60, .30, 7), (51.38, .32, 8)):
        for _ in range(n):                                                     # hills by hachures
            x, y = M(lat + r.uniform(-.035, .035), lon + r.uniform(-.06, .06)); q = r.uniform(.006, .011)
            for a in range(200, 341, 16): p.line([polar(x, y, q * .55, a), polar(x, y, q, a)], 150, .0009)
    for (lat, lon, n) in ((51.665, .06, 60), (51.41, -.58, 45), (51.44, -.28, 14), (51.36, .13, 26), (51.55, .10, 16), (51.60, -.40, 18)):
        for _ in range(n):
            x, y = M(lat + r.uniform(-.035, .035), lon + r.uniform(-.07, .07))
            p.disc(x, y - .003, .0028, 150, .0034)
            p.line([(x, y), (x + .005, y)], 130, .0009)
    hub = (51.5138, -.0984)
    ends = [(51.70, -.10), (51.70, -.02), (51.65, .13), (51.59, .28), (51.47, .40), (51.36, .36), (51.28, .10), (51.275, -.10), (51.275, -.26),
            (51.28, -.50), (51.40, -.62), (51.49, -.62), (51.60, -.60), (51.70, -.40), (51.70, -.22)]
    for i, e in enumerate(ends):
        k = [hub] + [(hub[0] + (e[0] - hub[0]) * t + r.uniform(-.012, .012), hub[1] + (e[1] - hub[1]) * t + r.uniform(-.018, .018)) for t in (.25, .5,
                .75)] + [e]
        q = spline(M.path(k), 8)
        p.line(q, 215, .0036)
        p.line(q, 0, .0018)
    big = [('Windsor', 51.483, -.604), ('Kingston', 51.410, -.300), ('Richmond', 51.460, -.303), ('Croydon', 51.375, -.098),
            ('Greenwich', 51.478, -.005), ('Woolwich', 51.488, .066), ('Barnet', 51.652, -.200), ('Enfield', 51.652, -.080), ('Epping', 51.698, .110),
            ('Romford', 51.577, .183), ('Dartford', 51.446, .217), ('Uxbridge', 51.546, -.478), ('Epsom', 51.336, -.268), ('Bromley', 51.405, .015),
            ('Harrow', 51.572, -.336), ('Hampstead', 51.556, -.178), ('Highgate', 51.578, -.142), ('Hackney', 51.547, -.052),
            ('Staines', 51.434, -.510), ('Watford', 51.656, -.396), ('Barking', 51.536, .080), ('Wimbledon', 51.424, -.215),
            ('Chertsey', 51.390, -.505), ('Eltham', 51.451, .052), ('Brentford', 51.486, -.310), ('Acton', 51.508, -.267), ('Dulwich', 51.447, -.086),
            ('Clapham', 51.462, -.146), ('Leatherhead', 51.296, -.330), ('Westerham', 51.300, .072), ('Edgware', 51.614, -.276),
            ('Tottenham', 51.598, -.070), ('Gravesend', 51.430, .355), ('Brentwood', 51.620, .304)]
    for s, lat, lon in big:
        x, y = M(lat, lon)
        p.rect(x - .003, y - .0025, x + .003, y + .0025, 255)
        p.line([(x, y - .002), (x, y - .009)], 255, .001)
        p.text(s, x + .006, y + .001, .0122, 'IMFellItalic', 255, 'lm')
    cx, cy = M(*hub)
    t = p.layer()
    t.poly(spline(M.path([(51.522, -.158), (51.528, -.115), (51.527, -.078), (51.515, -.050), (51.500, -.060), (51.492, -.090), (51.492, -.125),
            (51.505, -.152)]), 6, True), 255)
    p.stamp(t, 0); p.put(np.maximum(np.maximum(p.array(), banks), town(np.asarray(t.im) / 255., 5, (9, 15), 1.3, 14, 2)))
    p.stamp(_halo(p, cx + .002, cy, .042, .011), 0, .95, .003); p.text('LONDON', cx + .002, cy, .0225, 'IMFellSC', 255, track=.004)
    for k in (1, 2, 3, 4): q = k * .0735; [p.arc(cx, cy, q, a, a + 1.4, 150, .0010) for a in range(0, 360, 3)]
    for s, lat, lon, a, sz in (('MIDDLESEX', 51.60, -.32, 0, .024), ('S U R R E Y', 51.345, -.19, -6, .024), ('K E N T', 51.355, .20, 8, .026),
            ('E S S E X', 51.645, .235, -5, .026), ('HERTS.', 51.685, -.30, 0, .018), ('BUCKS.', 51.60, -.565, 78, .016)):
        x, y = M(lat, lon)
        p.text(s, x, y, sz, 'IMFellSC', 210, track=.008, deg=a)
    compass(p, .905, .535, .046)
    cartouche(p, .148, .552, .200, .112)
    p.block('THE COUNTRY', .148, .507, .17, .0270, 'IMFellSC', 255)
    p.block('Twenty Miles round LONDON', .148, .536, .165, .0190, 'IMFellItalic', 255)
    p.text('from an Actual Survey', .148, .572, .0130, 'IMFellItalic', 255)
    p.text('MDCCXC', .148, .590, .0125, 'IMFellSC', 255)
    map_border(p, .032, .032, .968, .634, 60)
    wash = np.ones((H, W, 3), np.float32)
    X, Y = np.meshgrid(np.linspace(0, 1, W), np.linspace(0, H / W, H))
    mid = np.interp(X, *zip(*sorted((a, b) for a, b in spline(M.path(THAMES_WIDE), 4))))
    wob = (noise(H, W, 160, 5, 2) - .5) * .05
    lea, darent = M(51.55, -.02)[0] + wob, M(51.4, .03)[0] + wob; north = Y < mid
    for m, c in ((north & (X < lea), [.98, .84, .82]), (north & (X >= lea), [.86, .93, .80]), (~north & (X < darent), [.98, .94, .72]),
            (~north & (X >= darent), [.90, .84, .92])):
        b = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 16)
        wash = lay(wash, c, m * (.55 + 1.1 * np.clip(1 - np.abs(b - .62) * 3, 0, 1)))
    wash = lay(wash, [.76, .87, .88], water); return printed(p, 12, wash=wash, box=(.032, .032, .968, .634), folds=(.335, .665), plate=.012)


def world_point(lon, lat, lon0, cx, cy, r):
    """Stereographic hemisphere; returns page position and whether it is in front."""
    a, b = math.radians(lon - lon0), math.radians(lat); k = 1 + math.cos(b) * math.cos(a)
    return (cx + r * math.cos(b) * math.sin(a) / max(k, 1e-3), cy - r * math.sin(b) / max(k, 1e-3)), math.cos(a) > -.02


@art('world', 'A New and Accurate Map of the World', 'map', WIDE)
def _():
    p = Page(*WIDE, 0, 4, 'L')
    H, W = p.im.size[1], p.im.size[0]
    land = p.layer()
    R0, cy = .222, .335
    tints = np.ones((H, W, 3), np.float32)
    cs = dict(Africa=[.98, .90, .62], Eurasia=[.97, .80, .76], Australia=[.95, .84, .70])
    ball = p.layer()
    for cx, lon0 in ((.268, -110), (.732, 70)):
        ball.disc(cx, cy, R0, 255)
        for name, pts in WORLD.items():
            q = [world_point(a, b, lon0, cx, cy, R0) for a, b in coast(pts, name, 3.0)]
            if sum(f for _, f in q) < 3: continue
            z = p.layer()
            z.poly([(cx + (x - cx) * min(1, R0 / max(1e-6, math.hypot(x - cx, y - cy))), cy + (y - cy) * min(1,
                    R0 / max(1e-6, math.hypot(x - cx, y - cy)))) for (x, y), _ in q], 255)
            land.stamp(z, 255)
            tints = lay(tints, cs.get(name, [.84, .92, .74]), np.asarray(z.im) / 255. * .8)
    d = np.asarray(land.im) / 255.
    sea = (np.asarray(ball.im) / 255.) * (d < .5)
    ds = cv2.distanceTransform((d < .5).astype(np.uint8), cv2.DIST_L2, 5)
    ink = np.clip(1.5 - np.abs(ds - 1), 0, 1) * (d < .5) + (np.clip(.9 - np.abs(ds - 6), 0, 1) * .6 + np.clip(.9 - np.abs(ds - 12), 0, 1) * .4) * sea
    Y, X = np.mgrid[0:H, 0:W]; ink = np.maximum(ink * (np.asarray(ball.im) > 0), (np.cos(Y * .9) > .6) * (ds < 26) * sea * .30)
    p.put(ink); r = stream('relief')
    for cx, lon0 in ((.268, -110), (.732, 70)):
        for lat in range(-75, 90, 15):
            p.line([world_point(lon0 + a, lat, lon0, cx, cy, R0)[0] for a in range(-90, 91, 6)], 120 if lat else 230, .0008 if lat else .0018)
        for a in range(-75, 90, 15): p.line([world_point(lon0 + a, b, lon0, cx, cy, R0)[0] for b in range(-90, 91, 6)], 120, .0008)
        for lat in (23.5, -23.5, 66.5, -66.5):
            q = [world_point(lon0 + a, lat, lon0, cx, cy, R0)[0] for a in range(-90, 91, 3)]
            [p.line(q[i:i + 2], 200, .0012) for i in range(0, len(q) - 1, 2)]
        for o, w in ((0, .0022), (.007, .0010), (.013, .0030)): p.ring(cx, cy, R0 + o, 255, w)
        for k in range(72): p.line([polar(cx, cy, R0 + .001, k * 5), polar(cx, cy, R0 + .007, k * 5)], 255, .0024 if k % 2 else .0008)
    for s, lon, lat, k, sz in (('AFRICA', 18, 12, 1, .020), ('ASIA', 92, 50, 1, .024), ('EUROPE', 24, 50, 1, .0125),
            ('NEW HOLLAND', 134, -25, 1, .0110), ('NORTH AMERICA', -102, 46, 0, .0135), ('SOUTH AMERICA', -58, -10, 0, .0110),
            ('THE SOUTH SEA', -140, -10, 0, .0130), ('INDIAN OCEAN', 78, -22, 1, .0130), ('ATLANTIC', -40, 30, 0, .0115)):
        (x, y), _ = world_point(lon, lat, (-110, 70)[k], (.268, .732)[k], cy, R0)
        p.stamp(_halo(p, x, y, p.width(s, sz, 'IMFellSC') / 2 + .004, sz * .5), 0, .75, .003)
        p.text(s, x, y, sz, 'IMFellSC', 255)
    for (x, y, q) in ((.5, .115, .060), (.5, .555, .060)):
        p.ring(x, y, q, 255, .0018); p.ring(x, y, q * .92, 255, .0009)
        for i in range(34): a, b = r.uniform(0, 360), q * .85 * r.random() ** .5; p.star(*polar(x, y, b, a), r.uniform(.002, .005), 255, 5, .4)
        for i in range(5): a = [polar(x, y, q * .85 * r.random() ** .5, r.uniform(0, 360)) for _ in range(3)]; p.line(a, 150, .0009)
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = .5 + sx * .420, .335 + sy * .255
            puffs = [(x + (i - 4) * .0085 + r.uniform(-.003, .003), y + r.uniform(-.010, .010), r.uniform(.010, .016)) for i in range(9)]
            for grow, f in ((.0014, 255), (0, 0)): [p.disc(a, b, q + grow, f) for a, b, q in puffs]
            for a, b, q in puffs[::2]: p.arc(a, b, q * .72, 20, 150, 180, .0010)
            [p.line([(x - sx * .03, y - sy * .010 * k), (x - sx * .085, y - sy * (.010 + .013 * k))], 150, .0010) for k in range(-2, 4)]
    p.rect(.285, .036, .715, .052, 0)
    p.text('A New and Accurate Map of the WORLD in Two Hemispheres', .5, .0455, .0170, 'IMFellSC', 255)
    map_border(p, .026, .026, .974, .642, 64)
    wash = lay(np.ones((H, W, 3), np.float32), [.80, .89, .90], sea * .8) * tints; return printed(p, 13, wash=wash, folds=(.5,), plate=.010)


@art('parish', 'The Parish of St Martin in the Fields', 'map', WIDE)
def _():
    p = Page(*WIDE, 0, 4, 'L')  # metres from the middle of Cecil Court
    H, W = p.im.size[1], p.im.size[0]
    F = lambda x, y: (.40 + x * .00112, .345 - y * .00112)
    streets = [([(40, -330), (52, -190), (42, -60), (38, 5), (44, 150)], 13, 'ST. MARTIN’S LANE'),
            ([(20, -190), (-22, -60), (-34, 0), (-60, 120), (-130, 330)], 11, 'CASTLE STREET'), ([(-34, 0), (38, 4)], 5, ''),
            ([(-30, 48), (6, 52), (8, 36), (40, 36)], 5, ''),
               ([(44, 150), (190, 220), (380, 320)], 13, 'LONG ACRE'), ([(48, -330), (230, -190), (420, -60), (560, 30)], 17, 'THE STRAND'),
               ([(52, -190), (150, -130), (240, -60)], 10, 'CHANDOS STREET'), ([(290, -148), (240, -60), (205, 85)], 10, 'BEDFORD ST.'),
               ([(42, 78), (140, 100)], 7, 'NEW ROW'), ([(140, 100), (290, 128)], 10, 'KING STREET'),
               ([(220, 32), (300, 62)], 10, ''), ([(236, -45), (330, 12), (400, 20)], 8, 'MAIDEN LANE'), ([(-60, 120), (44, 150)], 7, ''),
               ([(-34, 0), (-140, -6)], 8, 'BEAR STREET'), ([(-22, -60), (-150, -110)], 9, 'GREEN STREET'),
               ([(-140, 120), (-150, -110), (-180, -330)], 12, 'LEICESTER STREET'), ([(-60, 120), (-140, 120), (-420, 96)], 9, 'COVENTRY STREET'),
               ([(44, 150), (50, 330)], 11, ''), ([(-420, -205), (-150, -200), (20, -190)], 10, 'HEMMINGS ROW'),
               ([(400, 330), (420, 90), (400, 20), (430, -56)], 11, ''), ([(300, 62), (290, 128), (205, 85)], 9, ''),
               ([(-262, 78), (-256, -46), (-280, -330)], 9, 'WHITCOMB STREET'), ([(-256, -46), (-420, -70)], 9, 'PANTON STREET'),
               ([(96, 90), (120, 128), (290, 196), (408, 250)], 7, 'HART STREET'),
               ([(330, 128), (302, 200), (262, 262)], 8, ''), ([(395, 112), (560, 176)], 10, 'RUSSEL STREET'), ([(330, 62), (366, -96)], 9, ''),
               ([(150, -250), (214, -400)], 8, ''), ([(236, -186), (300, -340)], 8, 'YORK BLDGS.'), ([(336, -118), (398, -270)], 8, ''),
               ([(450, -40), (500, -180)], 8, ''), ([(-104, 260), (46, 190)], 7, ''), ([(-104, 260), (-420, 210)], 8, 'GERRARD STREET'),
               ([(100, -160), (120, -272)], 6, ''), ([(-340, 90), (-330, -62)], 7, '')]
    ground = np.ones((H, W), np.float32); st = p.layer()
    for q, w, _ in streets: st.line([F(*v) for v in q], 255, w * .00112)
    sq = [F(-150, 88), F(-262, 78), F(-256, -46), F(-148, -38)]; pz = [F(292, 122), F(395, 142), F(402, 62), F(304, 66)]
    for q in (sq, pz): st.poly(q, 255)

    s = np.asarray(st.im) / 255.
    d = cv2.distanceTransform((s < .5).astype(np.uint8), cv2.DIST_L2, 5)
    Y, X = np.mgrid[0:H, 0:W]
    plots = town(ground, 21, (15, 24), .7, 90, 3)
    body = s < .5
    yard = smooth(noise(H, W, 26, 4, 2), .5, .8)
    hatch = .20 + .24 * (np.cos((X + Y) * .85) > .1)
    ink = np.where(d < 22, hatch + .16, hatch * (.95 - .5 * yard))
    ink = np.where((plots > .80) & (d < 24), .8, ink)
    ink = np.where(np.abs(d - 23) < .9, .6, ink)
    ink = np.where(body, np.maximum(ink, np.clip(1.7 - np.abs(d - 1.3), 0, 1)), 0)
    p.put(ink); r = stream('parish')
    for q in ([F(-168, 70), F(-244, 63), F(-240, -30), F(-164, -24)], [F(310, 112), F(382, 126), F(388, 76), F(318, 78)]):
        p.line(q, 255, .0016, True)
        c = np.mean(q, 0)
        p.line([tuple(q[0]), tuple(q[2])], 160, .0012)
        p.line([tuple(q[1]), tuple(q[3])], 160, .0012)
        p.disc(*c, .012, 0)
        p.ring(*c, .012, 255, .0014)
    for _ in range(70): x, y = F(r.uniform(-240, -168), r.uniform(-26, 66)); p.disc(x, y, .0022, 180)
    c = [F(62, -262), F(112, -258), F(114, -286), F(64, -290)]; p.poly(c, 255); p.poly([F(40, -266), F(62, -264), F(64, -288), F(42, -290)], 200)
    for q, w, nm in streets:
        if nm:
            pts = [F(*v) for v in q]
            pts = pts if pts[0][0] < pts[-1][0] or abs(pts[0][0] - pts[-1][0]) < .02 else pts[::-1]
            lettered_curve(p, nm, pts, min(.0125, w * .00112 * .82), 'IMFellSC', 255, .0012 if w < 6 else .003)
    p.text('Leicester', *F(-204, 32), .0125, 'IMFellItalic', 255)
    p.text('Square', *F(-204, 12), .0125, 'IMFellItalic', 255)
    p.text('Covent Garden', *F(349, 148), .0115, 'IMFellItalic', 255)
    p.text('St Martin’s Church', *F(128, -300), .0105, 'IMFellItalic', 255, 'lm')
    compass(p, .905, .545, .046)
    cartouche(p, .845, .120, .200, .118)
    p.block('A PLAN of the PARISH of', .845, .072, .165, .0150, 'IMFellSC', 255)
    p.block('ST. MARTIN', .845, .088, .175, .0330, 'IMFellSC', 255)
    p.block('in the FIELDS', .845, .122, .15, .0230, 'IMFellItalic', 255)
    p.text('with its Courts and Alleys', .845, .160, .0118, 'IMFellItalic', 255)
    map_border(p, .032, .032, .968, .634, 40)
    wash = np.ones((H, W, 3), np.float32)
    wash = lay(wash, [.97, .86, .80], body * (.45 + .4 * (d < 24)))
    z = p.layer()
    [z.poly(q, 255) for q in (sq,)]
    wash = lay(wash, [.80, .90, .68], np.asarray(z.im) / 255. * .8)
    z = p.layer()
    z.line([F(-32, 0), F(36, 4)], 255, .0066)
    wash = lay(wash, [.98, .56, .48], np.asarray(z.im) / 255.)
    return printed(p, 14, wash=wash, box=(.032, .032, .968, .634), folds=(.5,), plate=.012)


@art('england', 'England and Wales', 'map', TALL)
def _():
    p = Page(*TALL, 0, 4, 'L')
    M = MapFrame((-6.6, 2.4), (49.55, 56.1), (.045, .045, .955, 1.455))
    H, W = p.im.size[1], p.im.size[0]
    r = stream('england')
    out = [(50.07, -5.7), (50.35, -5.0), (50.75, -4.55), (51.2, -4.2), (51.23, -3.2), (51.6, -2.7), (51.4, -3.3), (51.6, -4.1), (51.65, -5.0),
            (51.9, -5.3), (52.1, -4.6), (52.55, -4.05), (52.8, -4.75), (53.2, -4.4), (53.4, -4.6), (53.35, -3.2), (53.6, -3.05), (54.1, -2.9),
            (54.5, -3.6), (54.95, -3.1), (55.0, -3.6), (54.7, -4.9), (55.6, -4.7), (56.1, -4.9), (56.1, -2.7), (55.85, -2.1), (55.3, -1.55),
            (54.7, -1.2), (54.45, -.5), (54.1, -.1), (53.6, .1), (53.7, -.4), (53.4, .2), (52.95, .1), (52.85, .4), (52.95, 1.1), (52.6, 1.75),
            (52.0, 1.5), (51.75, 1.0), (51.5, .6), (51.4, 1.4), (51.1, 1.3), (50.9, .8), (50.75, .1), (50.78, -1.1), (50.6, -2.0), (50.55, -2.5),
            (50.7, -3.0), (50.3, -3.6), (50.35, -4.2), (50.2, -4.8), (49.97, -5.2)]
    sh = [(b, a) for a, b in coast([(b, a) for a, b in out], 4, .16, .9)]
    z = p.layer()
    z.poly(M.path(sh), 255)
    q = p.layer()
    q.poly(M.path([(50.75, -1.55), (50.77, -1.1), (50.58, -1.2), (50.65, -1.5)]), 255)
    z.stamp(q, 255)
    fr = p.layer()
    fr.poly(M.path([(51.1, 2.4), (50.95, 1.85), (50.5, 1.55), (50.1, 1.5), (49.9, 1.0), (49.55, .2), (49.55, 2.4)]), 255)
    z.stamp(fr, 255)
    land = np.asarray(z.im) / 255.
    ds = cv2.distanceTransform((land < .5).astype(np.uint8), cv2.DIST_L2, 5)
    Y, X = np.mgrid[0:H, 0:W]
    ink = np.clip(1.5 - np.abs(ds - 1), 0, 1) * (land < .5) + (np.cos(Y * .95) > .5) * (ds < 34) * (land < .5) * .38 * (1 - ds / 34.)
    p.put(ink)
    for q in ([(51.45, .7), (51.5, -.1), (51.45, -.6), (51.75, -1.25), (51.7, -2.0)], [(51.6, -2.65), (52.2, -2.2), (52.7, -2.75), (52.5, -3.5)],
            [(53.7, -.5), (53.3, -.8), (52.95, -1.2), (52.85, -2.0)], [(53.75, -.9), (54.0, -1.2), (54.3, -1.9)],
            [(52.8, .35), (52.3, .3), (52.1, -.5)], [(55.0, -1.5), (55.0, -2.4)], [(53.4, -3.0), (53.35, -2.3)]):
        p.line(spline(M.path(q), 8), 210, .0030)
    for lat, lon, n, a, b in ((52.8, -3.7, 34, .75, .55), (54.45, -3.0, 14, .22, .35), (54.0, -2.2, 24, .75, .25), (53.3, -1.8, 9, .2, .2),
            (55.4, -2.6, 18, .3, .7), (50.6, -3.95, 7, .12, .2)):
        for _ in range(n):
            x, y = M(lat + r.uniform(-a, a), lon + r.uniform(-b, b))
            s = r.uniform(.010, .018)
            p.poly([(x - s, y), (x - s * .1, y - s * .9), (x + s, y)], 0)
            p.line([(x - s, y), (x - s * .1, y - s * .9), (x + s, y)], 200, .0022)
            [p.line([(x + s * .1 * k, y - s * .8 + s * .13 * k), (x + s * (.12 * k + .1), y - s * .12)], 170, .0016) for k in range(1, 6)]
    for s, a, b in (('LONDON', 51.5, -.12), ('York', 53.96, -1.08), ('Bristol', 51.45, -2.58), ('Exeter', 50.72, -3.53), ('Norwich', 52.63, 1.29),
            ('Oxford', 51.75, -1.26), ('Cambridge', 52.2, .12), ('Lincoln', 53.23, -.54), ('Chester', 53.19, -2.89), ('Durham', 54.78, -1.57),
            ('Carlisle', 54.89, -2.93), ('Lancaster', 54.05, -2.8), ('Worcester', 52.19, -2.22), ('Winchester', 51.06, -1.31), ('Dover', 51.13, 1.31),
            ('St Davids', 51.88, -5.27), ('Plymouth', 50.37, -4.14), ('Nottingham', 52.95, -1.15), ('Berwick', 55.77, -2.0),
            ('Hereford', 52.06, -2.71)):
        x, y = M(a, b)
        p.disc(x, y, .0055, 255)
        p.disc(x, y, .0026, 0)
        lf = b > .9
        p.text(s, x + (-.012 if lf else .012), y - .002, .030 if s == 'LONDON' else .0235, 'IMFellSC' if s == 'LONDON' else 'IMFellItalic', 255,
                'rm' if lf else 'lm')
    lettered_curve(p, 'THE GERMAN OCEAN', M.path([(55.4, .1), (54.5, 1.0), (53.5, 1.75)]), .030, 'IMFellSC', 210, .007)
    lettered_curve(p, 'THE BRITISH CHANNEL', M.path([(49.9, -4.6), (50.2, -2.4), (50.35, -.4)]), .027, 'IMFellSC', 210, .005)
    lettered_curve(p, 'THE IRISH SEA', M.path([(54.1, -5.9), (53.9, -4.6), (53.75, -3.6)]), .022, 'IMFellSC', 210, .004)
    compass(p, .835, 1.265, .075)
    cartouche(p, .265, .175, .36, .175)
    p.block('A CORRECT MAP of', .265, .108, .28, .024, 'IMFellSC', 255)
    p.block('ENGLAND', .265, .135, .30, .062, 'IMFellSC', 255)
    p.block('and WALES', .265, .196, .22, .034, 'IMFellSC', 255)
    map_border(p, .045, .045, .955, 1.455, 36)
    wash = lay(np.ones((H, W, 3), np.float32), [.82, .90, .90], (land < .5) * np.exp(-ds / 26.))
    g = np.random.default_rng(6)
    S = g.random((44, 2)) * [W, H]
    warp = [(noise(H, W, 150, 30 + k, 3) - .5) * 150 for k in (0, 1)]
    near = cKDTree(S).query(np.stack([(X + warp[0]).ravel(), (Y + warp[1]).ravel()], 1))[1].reshape(H, W)
    parts = near % 5
    edge = cv2.dilate(cv2.Canny((near * 5).astype(np.uint8), 2, 4), np.ones((17, 17)))
    for k, q in enumerate(([.98, .80, .76], [.99, .93, .66], [.82, .92, .74], [.90, .84, .94], [.99, .87, .70])):
        wash = lay(wash, q, (parts == k) * land * (.30 + .65 * (cv2.GaussianBlur(edge.astype(np.float32), (0, 0), 4) / 255.)))
    return printed(p, 15, wash=wash, box=(.045, .045, .955, 1.455), folds=(), plate=.018)


# --------------------------------------------------------------------------
# botanical and natural history plates
# --------------------------------------------------------------------------
def plate(size, ss=4):
    """Sheet for a hand-coloured plate, drawn on paper colour."""
    return Page(*size, PAPER, ss)


def finish_plate(p, seed, name, number, engraver='Drawn from Nature'):
    """Letter the plate and print it on old paper."""
    p.text(name, .5, 1.375, .044, 'IMFellItalic', '#3A2E22')
    p.text(number, .90, .075, .026, 'IMFellItalic', '#5A4A38', 'rm')
    p.text(engraver, .5, 1.420, .018, 'IMFellItalic', '#6A5A46')
    a = np.asarray(p.im.resize((p.w, p.h), 1)).astype(np.float32) / 255 / col(PAPER)
    return np.clip(old_paper((p.w, p.h), seed, plate=.045) * np.clip(a, 0, 1.12), 0, 1)


def petal(p, x, y, r, width, deg, base, tip, rim=None, seed=0, ruffle=.0, point=.35, veins=7):
    """Shaded petal growing from (x, y): deep at the foot, pale at the lip, finely veined."""
    g = stream('petal', seed); out = []
    for k in range(29):
        t = k / 28 * 2 - 1
        u = 1 - abs(t) ** 2.2
        w = math.copysign(abs(t) ** .75, t) * (.16 + .84 * min(1, u * 1.15 + .10))
        reach = u ** (.42 + point * .4) * (1 + g.uniform(-ruffle, ruffle))
        out.append((w * width * .5 * (.25 + .75 * min(1, reach * 1.35)) * (1 - .10 * reach), reach * r))
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg)); at = lambda a, b: (x + b * c - a * s, y + b * s + a * c)
    for i in range(9): q = 1 - i * .105; p.poly([at(a * q, b * q ** 1.05) for a, b in out], blend(tip, base, (i / 8) ** 1.1))
    for i in range(veins):
        t = (i - (veins - 1) / 2) / max(1, veins) * 1.6
        p.line(spline([at(0, r * .12), at(t * width * .22, r * .5), at(t * width * .34, r * .86)], 5), blend(tip, base, .55), .0011)
    p.line([at(a, b) for a, b in out], rim or blend(base, '#2A1A1A', .35), .0020)


def blade(p, x, y, L, W, deg, c='#5E7F45', seed=0, teeth=0, dark=.45, ribs=6, bend=0.0):
    """Leaf in two tones with a midrib, side veins and an optional saw edge."""
    g = stream('blade', seed); n = 22; mid = spline([(0, 0), (L * .5, bend * L), (L, bend * L * .4)], n // 2); m = len(mid); rows = []
    for i, (a, b) in enumerate(mid):
        t = i / (m - 1)
        w = W * .5 * math.sin(math.pi * t ** .80) ** .85
        j = 1 + (.16 if teeth and i % 2 else 0) * (1 if t < .95 else 0)
        rows.append((a, b, w * j * g.uniform(.96, 1.04)))
    k, s = math.cos(math.radians(deg)), math.sin(math.radians(deg)); at = lambda a, b: (x + a * k - b * s, y + a * s + b * k)
    up = [at(a, b - w) for a, b, w in rows]; lo = [at(a, b + w) for a, b, w in rows]; rib = [at(a, b) for a, b, _ in rows]
    p.poly(up + rib[::-1], blend(c, '#F2EBC8', .20)); p.poly(lo + rib[::-1], blend(c, '#1E2F1C', dark))
    for i in range(1, ribs + 1):
        q = int(i / (ribs + 1) * (m - 2)); q2 = min(m - 1, q + 3)
        for sd in (-1, 1):
            a, b, w = rows[q2]
            p.line([rib[q], at(a, b + sd * w * .88)], blend(c, '#F2EBC8', .45) if sd > 0 else blend(c, '#1E2F1C', .30), .0014)
    p.line(rib, blend(c, '#F2EBC8', .55), .0030); p.line(up, blend(c, '#1B2A18', .55), .0018); p.line(lo, blend(c, '#1B2A18', .70), .0018)


def stem(p, pts, w0, w1, c='#6B7F45', thorns=0, seed=0):
    q = spline(pts, 16)
    p.brush(pts, w0, w1, blend(c, '#1E2A16', .45))
    p.brush([(a - w0 * .16, b) for a, b in pts], w0 * .62, w1 * .6, c)
    g = stream('thorn', seed)
    for _ in range(thorns):
        i = g.randrange(6, len(q) - 6)
        sd = g.choice([-1, 1])
        a, b = q[i]
        p.poly([(a + sd * w0 * .4, b - .006), (a + sd * (w0 * .5 + .016), b + .004), (a + sd * w0 * .4, b + .008)], '#7C4A35')
    return q


def rose_head(p, x, y, r, deep, pale, seed, squash=1.0, full=0):
    """Many-petalled old rose seen a little from above. full adds petals to every ring."""
    g = stream('rose', seed); seedn = 0
    for ring, (n, q, w) in enumerate(((7, 1.0, .95), (7, .84, .86), (6, .68, .76), (6, .52, .62), (5, .38, .48), (4, .25, .34), (3, .14, .22))):
        a0 = g.uniform(0, 360); n += full
        for i in range(n):
            seedn += 1
            a = a0 + i * 360 / n + g.uniform(-9, 9)
            fx, fy = polar(x, y, r * .06, a)
            petal(p, fx, fy, r * q * g.uniform(.94, 1.06) * (1 if abs(math.cos(math.radians(a))) > .5 else squash), r * w, a,
                    blend(deep, '#5A1626', .10 * ring), blend(pale, deep, .07 * ring + g.uniform(0, .10)), None, (seed, seedn), .035, .10, 5)
    p.disc(x, y, r * .10, blend(deep, '#4A1020', .5))
    [petal(p, *polar(x, y, r * .06, a), r * .15, r * .13, a + 180, blend(deep, '#5A1626', .5), blend(pale, deep, .55), None, (seed, 'heart', a), .03,
            .1, 3) for a in (20, 140, 260)]


@art('rose', 'Rosa centifolia', 'botanical', TALL)
def _():
    p = plate(TALL)
    stem(p, [(.50, 1.30), (.47, 1.02), (.50, .78), (.485, .50)], .020, .013, thorns=9, seed=1)
    stem(p, [(.485, .93), (.62, .80), (.70, .66), (.715, .55)], .012, .008, thorns=4, seed=2)
    stem(p, [(.49, 1.02), (.36, .90), (.27, .84)], .010, .007)
    for bx, by, d, sc, sd in ((.47, 1.12, 158, 1.0, 3), (.49, .86, 205, .92, 4), (.60, .82, 12, .88, 5), (.50, 1.05, 22, .95, 6),
            (.28, .84, 235, .62, 7), (.70, .66, -8, .55, 8)):
        k, s = math.cos(math.radians(d)), math.sin(math.radians(d))
        q = [(bx + k * t, by + s * t + .10 * t * t) for t in (0, .09 * sc, .18 * sc, .27 * sc)]
        p.line(spline(q, 8), '#5E6F3C', .005)
        for i, (a, b) in enumerate(q[1:]): [blade(p, a, b, (.125 - i * .012) * sc, .062 * sc, d + e * 58, '#5C7E46', (sd, i, e), 1) for e in (-1, 1)]
        blade(p, *q[-1], .125 * sc, .070 * sc, d + 8, '#5C7E46', (sd, 9), 1)
    rose_head(p, .485, .405, .225, '#B8405E', '#F2C3CB', 11, .92)
    for i in range(5): blade(p, .715, .555, .062, .020, -150 + i * 30, '#6C8A4C', (20, i))
    for i in range(5): petal(p, .715, .555, .105, .070, -118 + i * 14, '#A93654', '#E59DAE', None, (21, i), .03, .3, 3)
    [blade(p, .27 + .002 * i, .84, .058, .018, 180 + i * 22, '#6C8A4C', (22, i)) for i in range(5)]
    petal(p, .275, .84, .070, .042, -132, '#A93654', '#D77A92', None, 23, .02, .5, 3)
    return finish_plate(p, 21, 'Rosa centifolia', 'Pl. 41')


@art('peony', 'Paeonia officinalis', 'botanical', TALL)
def _():
    p = plate(TALL)
    stem(p, [(.52, 1.30), (.50, 1.05), (.47, .82), (.48, .55)], .024, .016, '#7A8348')
    stem(p, [(.50, 1.06), (.64, .92), (.74, .80)], .014, .010, '#7A8348')
    for bx, by, d, L, sd in ((.50, 1.12, 168, .30, 1), (.49, .92, 28, .30, 2), (.475, .84, 190, .27, 3), (.51, 1.10, 20, .28, 4),
            (.70, .84, -25, .16, 5)):
        ex, ey = polar(bx, by, L * .38, d); p.line([(bx, by), (ex, ey)], '#6E7B40', .007)
        for e, l in ((-46, .78), (0, 1.0), (44, .80), (-22, .9), (22, .86)):
            blade(p, ex, ey, L * .78 * l, .070 * L / .28, d + e, '#4F7448', (sd, e), 0, .5, 7, .05)
    g = stream('peony'); x, y = .475, .430
    for ring, (n, q, w) in enumerate(((8, .285, .24), (8, .245, .21), (9, .205, .17), (10, .165, .12), (11, .128, .085), (9, .090, .060),
            (7, .055, .045))):
        a0 = g.uniform(0, 360)
        for i in range(n):
            a = a0 + i * 360 / n + g.uniform(-10, 10)
            fx, fy = polar(x, y, .02, a)
            petal(p, fx, fy, q * g.uniform(.90, 1.08), w * g.uniform(.9, 1.1), a, '#8E1533' if ring > 2 else '#A8203F',
                    blend('#E77F93', '#C93A5A', ring * .11 + g.uniform(0, .15)), None, (31, ring, i), .075, .05, 6)
    for i in range(26):
        a = g.uniform(0, 360)
        q = polar(x, y + .004, .030 * g.random() ** .5, a)
        p.disc(*q, .0050, '#E3B23C')
        p.disc(*q, .0022, '#8A5A1E')
    for i in range(4): blade(p, .74, .80, .075, .030, -170 + i * 48, '#6C8548', (40, i))
    p.disc(.745, .748, .052, '#9E2342')
    [petal(p, .745, .80, .100, .070, -120 + i * 30, '#7C1430', '#C24A66', None, (41, i), .02, .3, 4) for i in range(3)]
    return finish_plate(p, 22, 'Pæonia officinalis', 'Pl. 17')


@art('daisy', 'Bellis perennis', 'botanical', TALL)
def _():
    p = plate(TALL); g = stream('daisy')
    for i in range(24):
        a = 90 + g.uniform(-58, 58)
        q = g.uniform(.10, .24)
        ex, ey = polar(.5, 1.08, q, a)
        p.brush([(.5 + g.uniform(-.02, .02), 1.07), ((.5 + ex) / 2 + g.uniform(-.02, .02), (1.08 + ey) / 2), (ex, ey)], .006, .0010, '#A98E66')
    heads = ((.50, .36, .125, 0), (.25, .52, .100, -.05), (.76, .56, .105, .04), (.345, .77, .070, -.02), (.655, .80, .060, .02))
    for hx, hy, q, b in heads: stem(p, [(.5, 1.07), ((.5 + hx) / 2 + b, (1.07 + hy) / 2 + .02), (hx, hy)], .012, .009, '#7C8F52')
    for i, a in enumerate((200, 172, 340, 10, 222, 318, 188, 354, 150, 30)):
        blade(p, .5, 1.07, g.uniform(.20, .29), .082, a, '#5F8448', (51, i), 0, .42, 4, g.uniform(-.06, .06))
    for hx, hy, q, _ in heads:
        for ring in (0, 1):
            n = 26 if q > .09 else 20
            for i in range(n):
                a = i * 360 / n + ring * 7 + g.uniform(-3, 3)
                L = q * g.uniform(.90, 1.04) * (1 - .10 * ring)
                fx, fy = polar(hx, hy, q * .22, a)
                c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
                w = q * .062
                o = spline([(fx - s * w * .5, fy + c * w * .5), (fx + c * L * .5 - s * w, fy + s * L * .5 + c * w),
                        (fx + c * L * .78, fy + s * L * .78), (fx + c * L * .5 + s * w, fy + s * L * .5 - c * w), (fx + s * w * .5, fy - c * w * .5)],
                        5)
                p.poly(o, '#FBF8EE' if ring else '#EFEBDD')
                p.line(o, '#8E8A7C', .0013)
                tip = polar(fx, fy, L * .74, a)
                p.disc(*tip, w * .55, '#E3A3B0' if g.random() < .6 else '#F6F1E4')
        p.disc(hx, hy, q * .27, '#C98A1E'); p.disc(hx - q * .03, hy - q * .03, q * .24, '#EBB934')
        for k in range(70): b = q * .25 * (k / 70) ** .5; t = polar(hx, hy, b, k * 137.5); p.disc(*t, q * .018, '#B0741A' if k % 2 else '#F6D56A')
    return finish_plate(p, 23, 'Bellis perennis', 'Pl. 8', 'The Common Daisy')


@art('thistle', 'Onopordum acanthium', 'botanical', TALL)
def _():
    p = plate(TALL)
    g = stream('thistle')
    stem(p, [(.50, 1.30), (.51, 1.0), (.48, .72), (.50, .50)], .028, .018, '#8E9C74')
    stem(p, [(.495, .98), (.66, .86), (.73, .70)], .018, .012, '#8E9C74')
    stem(p, [(.50, 1.08), (.33, .96), (.265, .84)], .016, .011, '#8E9C74')
    def spiny(x, y, L, W, d, sd):
        k = stream('spiny', sd)
        mid = spline([(0, 0), (L * .5, .06 * L), (L, .02 * L)], 11)
        m = len(mid)
        c, s = math.cos(math.radians(d)), math.sin(math.radians(d))
        at = lambda a, b: (x + a * c - b * s, y + a * s + b * c)
        rows = [[], []]
        for e, sg in enumerate((-1, 1)):
            for i in range(m - 1):
                t = i / (m - 1)
                w = W * .5 * math.sin(math.pi * (t * .9 + .06)) ** .8
                a, b = mid[i]
                tooth = i % 3 == 1
                rows[e].append((a + (L * .035 if tooth else 0), b + sg * w * (1.45 if tooth else .58) * k.uniform(.9, 1.1)))
        tip = mid[-1]
        up, lo, rib = [at(*v) for v in rows[0]], [at(*v) for v in rows[1]], [at(*v) for v in mid]
        p.poly(up + [at(*tip)] + rib[::-1], '#A6B488')
        p.poly(lo + [at(*tip)] + rib[::-1], '#6E8460')
        for i in range(1, m - 1, 3): [p.line([rib[max(0, i - 1)], (r[i] if i < len(r) else rib[i])], '#D8DDB8', .0020) for r in (up, lo)]
        p.line(rib, '#E3E6C6', .0040); p.line(up + [at(*tip)], '#3E4F38', .0020); p.line(lo + [at(*tip)], '#3E4F38', .0020)
        for r in (up, lo):
            [p.line([v, (v[0] + (v[0] - rib[min(i, m - 1)][0]) * .22, v[1] + (v[1] - rib[min(i, m - 1)][1]) * .22)], '#B88E48', .0018) for i,
                    v in enumerate(r) if i % 3 == 1]
    for i, (x, y, L, W, d) in enumerate(((.50, 1.20, .40, .20, 200), (.51, 1.14, .38, .19, -18), (.50, .96, .34, .17, 168), (.49, .80, .30, .15, 14),
            (.485, .72, .26, .13, 196), (.67, .86, .20, .10, 28), (.33, .96, .20, .10, 150))):
        spiny(x, y, L, W, d, i)
    for x, y, s in ((.50, .42, 1.0), (.745, .635, .74), (.255, .775, .66)):
        for i in range(150):
            a = -90 + g.gauss(0, 27)
            L = s * g.uniform(.12, .205)
            fx = x + s * g.uniform(-.045, .045)
            e = polar(fx, y - s * .03, L, a)
            p.line([(fx, y - s * .02), e], g.choice(['#8E3F8A', '#A95BA6', '#6C2B70', '#C27DBE', '#B04E94']), .0030)
        for row in range(7):
            yy = y - s * .030 + row * s * .027; w = s * (.088 * math.sin(math.pi * (.32 + row * .098))); n = 7
            for i in range(n):
                t = (i + (.5 if row % 2 else 0)) / n * 2 - 1
                fx = x + t * w
                d = -90 + t * 62 + (0 if row < 5 else 8 * t)
                p.poly([(fx - s * .015, yy + s * .016), polar(fx, yy, s * .046, d), (fx + s * .015, yy + s * .016)],
                        blend('#7C9560', '#4B6241', abs(t) * .8))
                p.line([(fx, yy + s * .006), polar(fx, yy, s * .058, d)], '#D2C487', .0020)
    return finish_plate(p, 24, 'Onopordum acanthium', 'Pl. 63', 'The Scotch Thistle')


@art('tulip', 'Tulipa gesneriana', 'botanical', TALL)
def _():
    p = plate(TALL)
    g = stream('tulip')
    stem(p, [(.49, 1.18), (.51, .90), (.485, .52)], .022, .016, '#7D9458')
    p.poly(spline([(.40, 1.23), (.43, 1.15), (.49, 1.12), (.55, 1.15), (.58, 1.23), (.49, 1.28)], 8, True), '#A8713F')
    [p.line(spline([(.49, 1.125), (.49 + k * .030, 1.18), (.49 + k * .012, 1.275)], 6), '#6E4526', .0022) for k in range(-3, 4)]
    [p.brush([(.49 + k * .012, 1.27), (.49 + k * .02, 1.30), (.49 + k * .03, 1.33)], .004, .001, '#A98E66') for k in range(-4, 5)]
    for L, W, d, b, i in ((.66, .135, -112, .10, 1), (.60, .125, -66, -.12, 2), (.46, .11, -140, .14, 3)):
        blade(p, .49, 1.14, L, W, d, '#6E9070', (61, i), 0, .38, 0, b)
    x, y = .485, .56
    for i, (d, w, L) in enumerate(((-118, .20, .315), (-62, .20, .315), (-90, .22, .330), (-104, .205, .300), (-76, .205, .300), (-90, .215, .285))):
        petal(p, x, y, L, w, d, '#E9D9B8', '#F4EBD2', '#6A3A3A', (62, i), .015, .85, 0); c, s = math.cos(math.radians(d)), math.sin(math.radians(d))
        for k in range(11):
            t = (k - 5) / 5
            a = w * .33 * t
            r0 = L * g.uniform(.10, .28)
            r1 = L * (1.0 - .32 * t * t) * g.uniform(.86, .97)
            q = [(x + r0 * c - a * .4 * s, y + r0 * s + a * .4 * c), (x + (r0 + r1) / 2 * c - (a + g.uniform(-.008, .008)) * s,
                    y + (r0 + r1) / 2 * s + (a + g.uniform(-.008, .008)) * c), (x + r1 * c - a * .9 * s, y + r1 * s + a * .9 * c)]
            p.brush(q, .002, .004 + .006 * g.random(), g.choice(['#9E1F33', '#B4304A', '#7C1530']), mid=.005 + .010 * g.random())
    return finish_plate(p, 25, 'Tulipa gesneriana', 'Pl. 29', 'A Broken Tulip')


@art('holly', 'Ilex and Viscum', 'botanical', TALL)
def _():
    from draw_covers import holly
    p = plate(TALL)
    g = stream('ilex')
    stem(p, [(.30, 1.22), (.42, .92), (.50, .62), (.56, .30)], .022, .010, '#6E5A3C')
    stem(p, [(.43, .90), (.28, .76), (.20, .60)], .012, .007, '#6E5A3C')
    stem(p, [(.48, .70), (.66, .60), (.78, .52)], .012, .007, '#6E5A3C')
    spots = [(.40, .98, 200), (.41, .95, -15), (.46, .80, 185), (.47, .78, 10), (.50, .62, 205), (.52, .55, -20), (.54, .42, 200), (.55, .38, -12),
            (.56, .32, -120), (.56, .31, -70), (.31, .79, 100), (.27, .75, 195), (.22, .64, -30), (.20, .60, -130), (.20, .61, -80), (.62, .62, 75),
            (.70, .57, -100), (.78, .52, 20), (.78, .52, -45), (.36, 1.08, 170), (.37, 1.06, 20)]
    for i, (x, y, d) in enumerate(spots):
        s = g.uniform(.15, .19)
        d += g.uniform(-10, 10)
        holly(p, x + .004, y + .006, s, d, '#1F3A24', '#1F3A24')
        holly(p, x, y, s * .97, d, g.choice(['#3F6B3E', '#35603A', '#4A7848']), '#C6D0A0')
        e = polar(x, y, s * .5, d - 9)
        p.brush([polar(x, y, s * .2, d - 14), e, polar(x, y, s * .75, d - 5)], .001, .001, '#A9C29A', mid=.012)
    for x, y in ((.44, .84), (.50, .60), (.54, .40), (.27, .74), (.70, .575), (.565, .33)):
        for k in range(g.randint(3, 6)):
            a, b = x + g.uniform(-.035, .035), y + g.uniform(-.030, .030)
            p.disc(a, b, .0195, '#7E1518')
            p.disc(a - .001, b - .001, .0180, '#C1272D')
            p.disc(a - .006, b - .007, .0050, '#F6C9BE')
            p.disc(a + .003, b + .011, .0025, '#2A1512')
    for (x0, y0, x1, y1) in ((.62, 1.20, .74, 1.02), (.74, 1.02, .66, .90), (.74, 1.02, .82, .93), (.66, .90, .60, .82), (.66, .90, .73, .80),
            (.82, .93, .79, .83), (.82, .93, .87, .85)):
        p.line([(x0, y0), (x1, y1)], '#8E9A56', .009)
    for x, y, d in ((.60, .82, -150), (.60, .82, -70), (.73, .80, -110), (.73, .80, -35), (.79, .83, -130), (.79, .83, -60), (.87, .85, -100),
            (.87, .85, -20)):
        blade(p, x, y, .105, .030, d, '#9AAA62', (71, x, d), 0, .25, 0, .08)
    for x, y in ((.665, .895), (.735, 1.01), (.815, .925), (.60, .83), (.73, .81), (.79, .84)):
        [(p.disc(x + a, y + b, .0165, '#A8A88A'), p.disc(x + a - .001, y + b - .001, .0150, '#F1EFDC'),
                p.disc(x + a + .002, y + b + .004, .003, '#8E8A6C')) for a, b in ((-.014, .004), (.014, .006), (0, -.012))]
    return finish_plate(p, 26, 'Ilex aquifolium & Viscum album', 'Pl. 25', 'Holly and Mistletoe')


@art('butterflies', 'British Butterflies', 'botanical', TALL)
def _():
    p = plate(TALL)
    def moth(x, y, s, fore, hind, edge, spots):
        for sx in (-1, 1):
            at = lambda a, b: (x + sx * a * s, y + b * s)
            H = spline([(.03, .06), (.18, .12), (.46, .22), (.56, .42), (.46, .62), (.30, .66), (.14, .46)], 8, True)
            F = spline([(.03, .02), (.16, -.16), (.42, -.40), (.70, -.56), (.86, -.54), (.82, -.32), (.70, -.06), (.52, .14), (.24, .16)], 8, True)
            for q, c in ((H, hind), (F, fore)):
                p.poly([at(a, b) for a, b in q], edge)
                cx, cy = (.30, .32) if q is H else (.40, -.12)
                p.poly([at(cx + (a - cx) * .86, cy + (b - cy) * .86) for a, b in q], c)
                p.poly([at(cx * .7 + (a - cx) * .45, cy * .8 + (b - cy) * .45) for a, b in q], blend(c, '#2A1A10', .18))
                for k in range(0, len(q), 6):
                    p.line([at(.05, .04), at(cx + (q[k][0] - cx) * .92, cy + (q[k][1] - cy) * .92)], blend(edge, c, .25), .0018)
            for a, b, r, c in spots: p.disc(*at(a, b), r * s, blend(c, '#1A1410', .5)); p.disc(*at(a, b), r * s * .78, c)
            p.line(spline([at(.01, -.12), at(.10, -.36), at(.20, -.52)], 6), '#2A2018', .0022); p.disc(*at(.20, -.525), .010 * s * 2, '#2A2018')
        p.brush([(x, y - .14 * s), (x, y + .02 * s), (x, y + .40 * s)], .035 * s, .012 * s, '#3A2A1C', mid=.085 * s)
        p.disc(x, y - .15 * s, .038 * s, '#2A2018')
    moth(.50, .345, .30, '#C9622B', '#B8552A', '#231914', [(.72, -.38, .050, '#F2E3B8'), (.62, -.24, .032, '#F2E3B8'), (.50, -.30, .070, '#2A1A14'),
            (.36, -.22, .050, '#2A1A14'), (.44, .50, .050, '#4F74A8')])
    moth(.265, .720, .185, '#7FA3CE', '#8FB0D6', '#2E3A56', [(.40, -.12, .026, '#2E3A56'), (.34, .34, .020, '#2E3A56')])
    moth(.735, .735, .205, '#F3EEDC', '#F0E6C2', '#4A4438', [(.52, -.18, .055, '#3A342A'), (.74, -.42, .070, '#C9702E'), (.32, .36, .040, '#3A342A')])
    moth(.50, 1.090, .29, '#E3C34A', '#E9CE62', '#2B241A', [(.66, -.38, .055, '#2B241A'), (.42, -.30, .080, '#2B241A'), (.30, -.10, .050, '#2B241A'),
            (.46, .46, .055, '#3E5F9A'), (.24, .54, .050, '#B5402A')])
    for s, x, y in (('1. The Small Tortoiseshell', .5, .585), ('2. The Chalk Blue', .265, .880), ('3. The Orange Tip', .735, .905)):
        p.text(s, x, y, .026, 'IMFellItalic', '#4A3C2C')
    p.text('4. The Swallow Tail', .5, 1.315, .026, 'IMFellItalic', '#4A3C2C'); return finish_plate(p, 27, 'British Butterflies', 'Pl. 3', '')


# --------------------------------------------------------------------------
# oil paintings: sitters
# --------------------------------------------------------------------------
def head(P, nose=1.0, jaw=1.0, age=0.0, cheek=0.0):
    """Distance to a human head. Face towards -Y, chin at z -.50, crown at +.51."""
    d = ell(P, (0, .06, .14), (.345, .42, .37))
    d = join(d, ell(P, (0, -.10, -.16), (.255 * jaw, .27, .34)), .10)
    d = join(d, ell(P, (0, -.235, -.415), (.100 * jaw, .100, .080)), .09)
    d = join(d, cap(P, (0, .10, -.30), (0, .17, -.85), .165, .20), .06)
    for s in (-1, 1):
        if cheek: d = join(d, ell(P, (s * .125, -.185, -.245), (.085, .085 + .03 * cheek, .11)), .09)
        d = join(d, ell(P, (s * .160, -.205, -.090), (.080, .075, .062)), .09)
        d = join(d, cap(P, (s * .235 * jaw, .02, -.22), (s * .12 * jaw, -.19, -.385), .065), .09)
    d = join(d, cap(P, (-.125, -.318, .050), (.125, -.318, .050), .036), .05)
    for s in (-1, 1):
        d = cut(d, ell(P, (s * .122, -.375, -.018), (.074, .070, .044)), .035)
        d = join(d, ell(P, (s * .118, -.285, -.020), (.048, .046, .042)), .006)
        d = join(d, cap(P, (s * .065, -.322, .006), (s * .172, -.292, .000), .014), .012)
        d = cut(d, cap(P, (s * .060, -.36, -.215), (s * .115, -.31, -.32), .022 * age), .020) if age else d
        d = cut(join(d, ell(P, (s * .335, .05, -.055), (.034, .074, .102)), .02), ell(P, (s * .372, .035, -.045), (.022, .042, .066)), .012)
    d = join(d, cap(P, (0, -.330, .030), (0, -.330 - .110 * nose, -.150), .024, .036), .035)
    d = join(d, ell(P, (0, -.335 - .112 * nose, -.158), (.040, .040, .034)), .02)
    for s in (-1, 1): d = join(d, ell(P, (s * .040, -.395, -.170), (.026, .036, .024)), .018)
    d = join(d, ell(P, (0, -.312, -.285), (.105, .062, .085)), .05)
    d = join(d, ell(P, (0, -.364, -.262), (.072, .024, .017)), .012)
    d = join(d, ell(P, (0, -.360, -.302), (.062, .026, .020)), .012)
    return cut(d, cap(P, (-.082, -.380, -.281), (.082, -.380, -.281), .006), .010)


def skin(tone='#D9A27C', blush='#B5563C', eye=(.118, '#33241A'), stubble=0.0, brow='#4A3524'):
    """Flesh colour with flushed cheeks, eyes, lips and brows painted by position on the head."""
    t, b, br = col(tone), col(blush), col(brow)

    def paint(Q, n):
        x, y, z = np.abs(Q[:, 0]), Q[:, 1], Q[:, 2]; c = np.repeat(t[None], len(Q), 0); front = y < -.10
        def mix(k, q): c[:] = c + (q - c) * np.clip(k, 0, 1)[:, None]
        mix(np.exp(-((x - .16) / .085) ** 2 - ((z + .13) / .085) ** 2) * .50 * front, b)
        mix(np.exp(-(x / .05) ** 2 - ((z + .16) / .045) ** 2) * .35 * (y < -.38), b)
        mix(np.exp(-(x / .20) ** 2 - ((z + .36) / .12) ** 2) * stubble * front, col('#6A5A50'))
        mix(smooth(.080 - x, 0, .012) * smooth(.036 - np.abs(z + .282), 0, .012) * (y < -.335) * .75, col('#9E4438'))
        mix(np.exp(-((z - .062 - .10 * (x - .06) + .55 * (x - .13) ** 2) / .013) ** 2) * smooth(.205 - x, 0, .03) * smooth(x - .045, 0,
                .02) * front * .80, br)
        lid = ((x - eye[0]) / .042) ** 2 + ((z + .020) / .020) ** 2
        ball = (lid < 1) * (y < -.27)
        mix(ball * 1.0, col('#D8CDBB'))
        mix(ball * ((x - eye[0] + .004) ** 2 + (z + .018) ** 2 < .0185 ** 2), col(eye[1]))
        mix(np.exp(-((lid - 1) / .22) ** 2) * front * .55, col('#5A3324'))
        return c
    return paint


def moved(fn, at=(0, 0, 0), scale=1.0, yaw=0.0, pitch=0.0):
    """Place a part: turn it, scale it, move it. Works on both distances and colours."""
    def local(P): return turn(turn((P - np.array(at, np.float32)) / scale, yaw), pitch, 'x').astype(np.float32)
    return (lambda P: fn(local(P)) * scale), (lambda paint: (lambda Q, n: paint(local(Q), n)))


def box(P, c, r, k=.02):
    """Rounded block: centre, half sizes, edge radius."""
    q = np.abs(P - np.array(c, np.float32)) - np.array(r, np.float32) + k
    return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - k


def drum(P, c, r, h, k=.01):
    """Upright rounded cylinder."""
    q = P - np.array(c, np.float32); a = np.stack([np.hypot(q[:, 0], q[:, 1]) - r + k, np.abs(q[:, 2]) - h + k], 1)
    return np.linalg.norm(np.maximum(a, 0), axis=1) + np.minimum(a.max(1), 0) - k


def hair(P, lift=.040, line=.008, curl=.012, freq=30.0):
    """Cap of hair over the skull, cut back to a hairline."""
    d = ell(P, (0, .085, .155), (.350 + lift, .425 + lift, .372 + lift)); d = np.maximum(d, -(1.16 * P[:, 1] + P[:, 2] + line) / 1.53)
    return (d + curl * np.sin(P[:, 0] * freq + 6 * np.sin(P[:, 2] * 7 + P[:, 1] * 5)) * np.sin(P[:, 2] * freq * .7 + P[:, 1] * 9)) * .8


def ruff(P, R=.52, n=26):
    """Pleated linen collar, tipped forward so that its face shows."""
    a = np.arctan2(P[:, 0], P[:, 1] - .10)
    q = np.hypot(P[:, 0], P[:, 1] - .10)
    w = np.sin(a * n)
    z = P[:, 2] + .575 - .34 * P[:, 1] - .038 * w * np.clip(q / .4, 0, 1.2)
    return np.maximum(np.abs(z) - .026, np.abs(q - R * .60) - R * .40) * .55


def shag(P, f, k=0.0):
    """Irregular lumps for fur, curls and beards, about -1 to 1."""
    x, y, z = P[:, 0] * f, P[:, 1] * f, P[:, 2] * f
    return np.sin(x + 1.3 * np.sin(z * .71 + k) + .4 * y) * np.sin(z * 1.13 + 1.7 * np.sin(x * .61 + k) + .5 * y)


def torso(P, w=.56, z=-1.00):
    d = join(cap(P, (-w, .20, z - .03), (w, .20, z - .03), .235), ell(P, (0, .12, z - .50), (.62, .38, .72)), .20)
    return join(d, cap(P, (0, .16, -.55), (0, .19, z), .19, .30), .20)


def backdrop(size, dark='#1C120B', pale='#5A4128', at=(.42, .52), seed=3):
    """Brown studio wall with a breath of light behind the sitter."""
    X, Y = canvas(size)
    n = noise(size[1] * 2, size[0] * 2, 260, seed, 4)
    t = np.clip(1 - np.hypot(X - at[0], (Y - at[1]) * .8) / .75, 0, 1) ** 1.4 * (.6 + .6 * n)
    return ramp(t, [(0, dark), (1, pale)])


def portrait(size, parts, seed, view=(-.86, .86, -1.66, .92), wall=None, light=(-.62, -.52, .58), ambient=.055, **kw):
    lit, cov = model(parts, size, view, light, ambient, 7.0); a = backdrop(size, seed=seed) if wall is None else wall
    a = a * (1 - cov[..., None]) + np.clip(lit, 0, 1.2) ** .82 * cov[..., None]; return oil(a, seed, brushes=(22, 11, 6, 3), **kw)


@art('gentleman', 'Portrait of a Gentleman', 'oil', TALL)
def _():
    hd, hc = moved(lambda P: head(P, 1.05, 1.0, .3), yaw=28, pitch=-3); hr, _ = moved(lambda P: hair(P, .055, .03), yaw=28, pitch=-3)
    def beard(P):
        return join(join(ell(P, (0, -.245, -.455), (.125, .115, .125)), cap(P, (-.13, -.345, -.262), (0, -.400, -.228), .012, .028), .02),
                join(cap(P, (.13, -.345, -.262), (0, -.400, -.228), .012, .028), cap(P, (0, -.30, -.47), (0, -.34, -.66), .07, .012), .03),
                .03) + .008 * shag(P, 46)
    bd, _ = moved(beard, yaw=28, pitch=-3)
    cloth = lambda Q, n: np.clip(col('#1B191F')[None] * (1 + .6 * np.sin(Q[:, 2] * 34 + 3 * np.abs(Q[:, 0])))[:, None], 0, 1)
    parts = [(hd, hc(skin('#DBA786', '#B9604A', stubble=.35, brow='#3A281B'))), (hr, flat('#4A3220')), (bd, flat('#5E3E22')), (ruff, flat('#F1ECDF')),
            (torso, cloth), (lambda P: np.min([ell(P, (.02 + .012 * k, -.26 - .014 * k, -1.02 - .12 * k), (.022, .024, .022)) for k in range(6)], 0),
            flat('#C9A24A'))]
    return portrait(TALL, parts, 41, ambient=.075)


@art('lady', 'A Lady with a Pearl', 'oil', TALL)
def _():
    y0 = -26; hd, hc = moved(lambda P: head(P, .80, .92, 0, 1.0), yaw=y0, pitch=2)
    def coif(P):
        d = join(hair(P, .070, .085, .010, 20), ell(P, (0, .52, .16), (.21, .19, .20)), .06)
        d = join(d, cap(P, (-.20, -.20, .33), (-.365, .06, -.10), .070, .055), .05)
        d = join(d, cap(P, (.20, -.20, .33), (.365, .06, -.10), .070, .055), .05)
        for s in (-1, 1):
            for k in range(4):
                x = s * (.350 + .012 * k)
                yy = .04 + .075 * k
                d = join(d, cap(P, (x, yy, .02), (x + s * .035, yy + .01, -.44 - .05 * k), .046, .030) + .011 * np.sin(P[:, 2] * 44 + k), .015)
        return d + .006 * np.sin(P[:, 1] * 38 + P[:, 2] * 24)
    hr, _ = moved(coif, yaw=y0, pitch=2)
    pearl, _ = moved(lambda P: np.minimum(ell(P, (-.325, -.015, -.235), (.034, .034, .042)), ell(P, (.325, -.015, -.235), (.034, .034, .042))),
            yaw=y0, pitch=2)
    def bust(P):
        return join(cap(P, (-.44, .20, -1.02), (.44, .20, -1.02), .195), join(ell(P, (0, .10, -1.24), (.50, .34, .50)),
                cap(P, (0, .12, -.50), (0, .18, -1.0), .150, .24), .18), .20)
    def neckline(P): return np.maximum(bust(P) - .024, P[:, 2] + 1.05 - .75 * np.abs(P[:, 0]) ** 1.6)
    def lace(P):
        return np.maximum(np.abs(bust(P) - .032) - .012, np.abs(P[:, 2] + 1.06 - .75 * np.abs(P[:, 0]) ** 1.6 + .015 * np.sin(P[:, 0] * 55)) - .062)
    def beads(P):
        a = np.linspace(-1.5, 1.5, 25)
        return np.min([ell(P, (.215 * math.sin(t), .13 - .235 * math.cos(t), -.700 - .06 * math.cos(t)), (.021,) * 3) for t in a], 0)
    sheen = lambda Q, n: col('#2A4C68')[None] * (1 + .7 * np.sin(Q[:, 0] * 17 + 4 * np.sin(Q[:, 2] * 6)) ** 3)[:, None]
    parts = [(hd, hc(skin('#E9C1A8', '#D07F6C', brow='#6A4A32', eye=(.118, '#3A4A3E')))), (bust, flat('#E3B99F')), (hr, flat('#5E3A20')),
            (neckline, sheen), (lace, flat('#F3ECDF')), (beads, flat('#F1EADF')), (pearl, flat('#F8F3EA'))]
    return portrait(TALL, parts, 42, wall=backdrop(TALL, '#17130E', '#544A38', (.60, .50), 8), light=(-.42, -.80, .42), ambient=.13)


@art('scholar', 'An Old Scholar', 'oil', TALL)
def _():
    y0 = 30; hd, hc = moved(lambda P: head(P, 1.12, .95, 1.0), yaw=y0, pitch=-7)
    def beard(P):
        d = join(ell(P, (0, -.23, -.60), (.20, .15, .25)), cap(P, (0, -.24, -.70), (.03, -.24, -1.08), .15, .04), .10)
        for s in (-1, 1):
            d = join(d, cap(P, (s * .275, -.01, -.17), (s * .13, -.22, -.48), .062, .10), .06)
            d = join(d, cap(P, (s * .150, -.305, -.31), (0, -.400, -.228), .020, .036), .02)
        return (d + .020 * shag(P, 26) + .010 * shag(P, 58, 2)) * .75
    def cap_(P): return join(ell(P, (0, .10, .33), (.47, .52, .17)), ell(P, (.10, .16, .40), (.40, .42, .16)), .08) + .010 * shag(P, 11)
    bd, _ = moved(beard, yaw=y0, pitch=-7)
    hr, _ = moved(lambda P: np.maximum(hair(P, .075, .02, .018, 34), P[:, 2] - .22) + .010 * shag(P, 40), yaw=y0, pitch=-7)
    ct, _ = moved(cap_, yaw=y0, pitch=-7)
    fur = lambda P: (np.min([cap(P, (s * .40, .06, -.66), (s * .30, -.20, -1.02), .14, .13) for s in (-1, 1)] + [cap(P, (s * .30, -.20, -1.02),
            (s * .20, -.26, -1.90), .13, .12) for s in (-1, 1)], 0) + .022 * shag(P, 38) + .010 * shag(P, 80, 1)) * .7
    parts = [(hd, hc(skin('#D19A72', '#AE5A40', brow='#A69A88'))), (bd, flat('#B9AE9A')), (hr, flat('#A89C88')), (ct, flat('#34201A')),
            (fur, flat('#6A4626')), (lambda P: torso(P, .58), flat('#4A1C16'))]
    return portrait(TALL, parts, 43, light=(-.72, -.50, .50), ambient=.05, wall=backdrop(TALL, '#140C08', '#4A321E', (.35, .45), 12))


# --------------------------------------------------------------------------
# oil paintings: still lifes
# --------------------------------------------------------------------------
def tilt(fn, deg=16.0):
    """Look down on a part a little."""
    return lambda P: fn(turn(P, deg, 'x').astype(np.float32))


def tilt_paint(fn, deg=16.0):
    return lambda Q, n: fn(turn(Q, deg, 'x').astype(np.float32), n)


@art('fruit', 'Still Life with Fruit', 'oil', WIDE)
def _():
    g = stream('fruit')
    T = tilt
    W = lambda c: tilt_paint(flat(c))
    wood = tilt_paint(lambda Q, n: np.clip(col('#4A2E1A')[None] * (1 + .25 * np.sin(Q[:, 1] * 30 + 3 * np.sin(Q[:, 0] * 2)))[:, None], 0, 1))
    grapes, green = [], []
    for k in range(34):
        t = k / 33
        grapes.append((-.62 + .60 * t + g.uniform(-.07, .07), -.30 + g.uniform(-.09, .06) - .12 * t, .115 + g.uniform(0, .17) * (1 - t * .8),
                g.uniform(.052, .066)))
    for k in range(20):
        t = k / 19
        green.append((-.26 + .10 * t + g.uniform(-.09, .09), .02 + g.uniform(-.05, .05), .30 + g.uniform(-.05, .09), g.uniform(.046, .058)))
    balls = lambda L: (lambda P: np.min([np.linalg.norm(P - np.array(q[:3], np.float32), axis=1) - q[3] for q in L], 0))
    bloom = lambda c, d: tilt_paint(lambda Q, n: col(c)[None] + (col(d) - col(c))[None] * np.clip(.35 + .5 * n[:, 2:3] + .15 * np.sin(Q[:, :1] * 40),
            0, 1))
    peach = tilt_paint(lambda Q, n: ramp(np.clip(.5 - n[:, 0] * .55 + .1 * np.sin(Q[:, 2] * 30), 0, 1),
            [(0, '#C9502E'), (.45, '#DD8A3F'), (1, '#E6B65C')]))
    P1 = lambda P: cut(np.linalg.norm(P - np.array((.13, -.10, .245), np.float32), axis=1) - .150, cap(P, (.10, -.26, .12), (.14, -.20, .42), .008),
            .03)
    P2 = lambda P: np.linalg.norm(P - np.array((.02, .16, .235), np.float32), axis=1) - .145
    lemon = lambda P: join(ell(P, (.47, -.30, .118), (.155, .105, .105)), ell(P, (.61, -.315, .115), (.045, .035, .035)),
            .04) + .0025 * np.sin(P[:, 0] * 120) * np.sin(P[:, 2] * 120)
    rind = lambda P: np.min([np.linalg.norm(P - np.array((.40 - .045 * t + .09 * math.sin(t * 1.9), -.44 - .015 * t,
            .085 - .030 * t + .035 * math.cos(t * 1.9)), np.float32), axis=1) - .021 for t in np.linspace(0, 6.4, 34)], 0)
    jug = lambda P: join(join(join(ell(P, (.62, .36, .25), (.200, .200, .24)), drum(P, (.62, .36, .55), .098, .15, .02), .09),
            join(drum(P, (.62, .36, .695), .128, .018, .015), np.hypot(np.hypot(P[:, 0] - .81, P[:, 2] - .44) - .15, P[:, 1] - .36) - .020, .03),
            .03), drum(P, (.62, .36, .025), .125, .022, .01), .03)
    plate = lambda P: join(drum(P, (-.02, -.02, .045), .55, .022, .015), np.hypot(np.hypot(P[:, 0] + .02, P[:, 1] + .02) - .56,
            P[:, 2] - .080) - .022, .05)
    leaf_ = lambda P: ell(turn(P - np.array((-.30, .02, .46), np.float32), 24, 'y').astype(np.float32), (0, 0, 0),
            (.17, .11, .012)) + .006 * np.sin(P[:, 0] * 30)
    cloth = lambda P: box(P, (-.88, -.20, -.02), (.42, .62, .055), .05) + .020 * np.sin(P[:, 0] * 14 + 3 * np.sin(P[:, 1] * 4)) + .012 * np.sin(P[:,
            1] * 19)
    table = lambda P: box(P, (0, .3, -.32), (1.6, .95, .32), .02)
    parts = [(T(table), wood), (T(plate), W('#8E8C84')), (T(balls(grapes)), bloom('#2A1530', '#6A5A86')),
            (T(balls(green)), bloom('#7E8E3C', '#CFCB86')), (T(P1), peach), (T(P2), peach), (T(lemon), W('#E9BE3A')), (T(rind), W('#EBD27A')),
            (T(jug), W('#6E6A62')), (T(leaf_), W('#4E6430')), (T(cloth), W('#3A1C18'))]
    lit, cov = model(parts, WIDE, (-1.12, 1.12, -.52, .97), (-.70, -.45, .62), .05, 6.0, .75)
    a = backdrop(WIDE, '#120C08', '#4A3522', (.30, .15), 5)
    a = a * (1 - cov[..., None]) + np.clip(lit, 0, 1.3) ** .80 * cov[..., None]
    return oil(a, 44, brushes=(20, 10, 5, 3))


@art('vanitas', 'Vanitas', 'oil', TALL)
def _():
    T = tilt; W = lambda c: tilt_paint(flat(c)); at = lambda fn, p, s, yaw, pitch=0: moved(fn, p, s, yaw, pitch)[0]
    def skull(P):
        d = join(ell(P, (0, .06, .15), (.345, .43, .355)), ell(P, (0, -.17, -.15), (.195, .21, .19)), .10)
        for s in (-1, 1):
            d = join(d, cap(P, (s * .19, -.285, -.120), (s * .325, .02, -.105), .042, .030), .04)
            d = cut(d, ell(P, (s * .395, -.12, .02), (.075, .17, .14)), .05)
            d = cut(d, ell(P, (s * .128, -.375, -.022), (.088, .13, .078)), .025)
        d = cut(d, join(ell(P, (-.022, -.43, -.165), (.030, .10, .058)), ell(P, (.022, -.43, -.165), (.030, .10, .058)), .01), .015)
        return np.minimum(d, np.min([ell(P, (.150 * math.sin(t), -.17 - .165 * math.cos(t), -.345), (.021, .024, .046)) for t in np.linspace(-1.25,
                1.25, 10)], 0))
    bone = moved(skull, (-.06, -.16, .60), .80, 26, -10)[1](lambda Q,
            n: np.clip(col('#C9B083')[None] * (1 - .25 * np.clip(-Q[:, 2:3] * 1.6, 0, 1)) * (1 + .06 * np.sin(Q[:, :1] * 31 + Q[:, 2:3] * 23)), 0, 1))
    book = lambda c, p, r, a: [(T(at(lambda P: box(P, (0, 0, 0), r, .012), p, 1, a)), W(c)),
            (T(at(lambda P: box(P, (.02, -.01, 0), (r[0] - .004, r[1] - .004 + .012, r[2] - .020), .006), p, 1, a)), W('#C9B68E'))]
    candle = lambda P: join(drum(P, (.50, .16, .98), .052, .30, .02), ell(P, (.545, .13, 1.10), (.018, .018, .12)), .02)
    stick = lambda P: join(join(drum(P, (.50, .16, .42), .035, .26, .02), drum(P, (.50, .16, .665), .115, .012, .01), .02),
            join(ell(P, (.50, .16, .40), (.075, .075, .05)), drum(P, (.50, .16, .165), .19, .020, .015), .04), .03)
    quill = lambda P: cap(P, (.24, -.52, .20), (.92, -.20, .90), .008, .012)
    vane = lambda P: ell(turn(P - np.array((.76, -.275, .735), np.float32), -46, 'y').astype(np.float32), (0, 0, 0), (.30, .012, .062))
    parts = [(T(lambda P: box(P, (0, .3, -.42), (1.6, .95, .42), .02)), W('#3E2817')), (T(moved(skull, (-.06, -.16, .60), .80, 26, -10)[0]),
            tilt_paint(bone)), (T(candle), W('#E3D6B0')), (T(stick), W('#A8813C')), (T(quill), W('#D9D0BC')),
            (T(vane), W('#CFC6B4'))] + book('#5A2A1C', (-.05, -.02, .125), (.66, .42, .115), 9) + book('#2F3A2C', (-.62, .22, .335), (.10, .34, .30),
            -14)
    lit, cov = model(parts, TALL, (-.98, .98, -.95, 1.99), (.42, -.50, .70), .045, 7.0)
    a = backdrop(TALL, '#110B07', '#4A331C', (.66, .55), 6)
    a = a * (1 - cov[..., None]) + np.clip(lit, 0, 1.3) ** .80 * cov[..., None]
    X, Y = canvas(TALL); c = (.757, .318)
    a = lay(a, col('#E9B45A'), np.exp(-(np.hypot(X - c[0], Y - c[1]) / .17) ** 2) * .55)
    a = lay(a, col('#FFF2C4'), smooth(1 - np.hypot((X - c[0]) / .017, (Y - c[1] - .012 * np.sin((Y - c[1]) * 20)) / .050), 0, .4))
    return oil(a, 45, brushes=(20, 10, 5, 3))


@art('flowers', 'Flowers in a Glass Vase', 'oil', TALL)
def _():
    p = Page(682, 1024, '#120D0A', 1); p.put(backdrop(TALL, '#0E0A07', '#3A2A1C', (.40, .55), 7)); g = stream('bouquet')
    p.rect(0, 1.235, 1, 1.5, '#4A3220'); p.rect(0, 1.235, 1, 1.245, '#6E4D31'); p.rect(0, 1.40, 1, 1.5, '#1C120B')
    for q, c in (((.5, 1.12, .150, .165), '#2E3A34'), ((.485, 1.11, .120, .135), '#44544A'), ((.46, 1.07, .060, .070), '#6E8072')):
        p.disc(q[0], q[1], q[2], c, q[3])
    p.rect(.435, .90, .565, 1.02, '#35423B')
    p.rect(.425, .890, .575, .912, '#5E6E62')
    p.poly([(.415, 1.015), (.435, 1.02), (.450, 1.075), (.430, 1.085)], '#D9E0D2')
    [p.line([(.5 + k * .012, .93), (.5 + k * .035, 1.23)], '#5C6B3E', .006) for k in range(-3, 4)]
    for _ in range(60):
        a = g.uniform(-175, -5)
        q = g.uniform(.12, .42)
        x, y = polar(.5, .66, q, a)
        blade(p, x, y + .05, g.uniform(.10, .19), g.uniform(.035, .06), a + g.uniform(-40, 40),
                g.choice(['#3E5230', '#2F4228', '#55663A', '#26351F']), g.random(), 0, .5, 4, g.uniform(-.1, .1))
    for i in range(16):
        a = -90 + (i - 7.5) * 11
        e = polar(.5, .82, g.uniform(.42, .60), a)
        p.line(spline([(.5, .92), ((.5 + e[0]) / 2 + g.uniform(-.03, .03), (.92 + e[1]) / 2), e], 8), '#46552F', .005)
    seat = [(.50, .52, .120, 'rose', '#B5475C', '#F0C2C4'), (.31, .60, .105, 'rose', '#C98A3E', '#F6E3A8'),
            (.685, .58, .110, 'rose', '#A33A2E', '#EE9A7A'), (.42, .755, .100, 'rose', '#C9B8A0', '#F6EFDF'),
            (.605, .765, .095, 'rose', '#8E2438', '#D9607A'), (.50, .27, .085, 'tulip', '#B4304A', '#F1E6C8'),
            (.245, .385, .080, 'tulip', '#D9762C', '#F3C95A'), (.75, .335, .080, 'tulip', '#6E2A5A', '#C98AB0'), (.175, .735, .060, 'daisy', '', ''),
            (.815, .735, .058, 'daisy', '', ''), (.385, .40, .052, 'daisy', '', ''), (.62, .41, .050, 'daisy', '', ''),
            (.265, .855, .050, 'blue', '', ''), (.745, .865, .050, 'blue', '', ''), (.36, .20, .045, 'blue', '', ''),
            (.655, .205, .045, 'blue', '', '')]
    for i, (x, y, r, k, c, d) in enumerate(seat):
        if k == 'rose': p.disc(x + .012, y + .018, r * .98, '#17100B'); rose_head(p, x, y, r * 1.06, c, d, (80, i), .94, 5)
        elif k == 'tulip':
            [petal(p, x + r * .010 * o, y + r * .85, r * (1.95 - .012 * abs(o)), r * .98, -90 + o * .55, c, blend(d, c, .10 + .02 * abs(o)), None,
                    (81, i, o), .02, 1.0, 5) for o in (-26, 26, -13, 13, 0)]
        elif k == 'daisy':
            [petal(p, *polar(x, y, r * .2, a), r * .85, r * .34, a, '#C9C2AE', '#F6F1E2', '#8E8672', (82, i, a), .02, .3, 0) for a in range(0, 360,
                    24)]
            p.disc(x, y, r * .26, '#D9A02C')
        else:
            for _ in range(16):
                a = polar(x, y, r * g.random() ** .5, g.uniform(0, 360))
                [petal(p, *a, r * .34, r * .26, q, '#28406E', '#7FA0D0', None, 83, .02, .3, 0) for q in range(0, 360, 72)]
                p.disc(*a, r * .07, '#F1DFA0')
    for x, y in ((.27, 1.265), (.335, 1.285), (.70, 1.27)):
        [petal(p, x, y, .055, .040, a, '#B5475C', '#EFC0C2', None, x, .02, .3, 3) for a in (10, 160)]
    a = p.array(); X, Y = canvas(TALL); lit = np.ones_like(X)
    for x, y, r, k, *_ in seat:
        dx, dy = (X - x) / r, (Y - y - (.0 if k != 'tulip' else -r * .3)) / r
        lit += -.62 * (dx * .6 + dy * .8) * np.exp(-(dx * dx + dy * dy) ** 2 * .45) - .10 * np.exp(-(dx * dx + dy * dy) * 1.2)
    a = a * lit[..., None] * np.array([.92, .84, .68]) * (1.10 - .75 * smooth(np.hypot(X - .40, (Y - .60) * .8), .30, .78))[..., None]
    return oil(np.clip(a, 0, 1), 46, brushes=(14, 7, 4, 3), detail=1.6)


# --------------------------------------------------------------------------
# oil paintings: land and sea
# --------------------------------------------------------------------------
def clouds(X, Y, seed, horizon, size=.30, cover=.5):
    """Banks of cloud that flatten towards the horizon: (density, thickness lit from below)."""
    h, w = X.shape
    tile = noise(1024, 1024, 330, seed, 6, .55)
    d = np.clip(horizon - Y, .004, None)
    u, v = (X - .5) / (d + .10) * size, 1 / (d + .10) * size * .55
    s = lambda a, b: cv2.remap(tile, ((a * 1024) % 1023).astype(np.float32), ((b * 1024) % 1023).astype(np.float32), cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_WRAP)
    n = s(u + .3, v + .1)
    lo = s(u + .3, v + .13)
    return smooth(n, 1 - cover - .16, 1 - cover + .22), np.clip((lo - n) * 5 + .5, 0, 1)


def water_height(X, Y, horizon, seed, chop=1.0, scale=1.0):
    """Wave relief on a receding sea, and its slope towards the viewer."""
    tile = noise(1024, 1024, 150, seed, 5, .5, (1.5, .75))
    d = np.clip(Y - horizon, .0015, None)
    z = .05 / (d + .012)
    u, v = (X - .5) * z * 1.1 / scale + .5, z * .9 / scale
    s = lambda a, b: cv2.remap(tile, ((a * 1024) % 1023).astype(np.float32), ((b * 1024) % 1023).astype(np.float32), cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_WRAP)
    return s(u, v), np.clip((s(u, v) - s(u, v + .012 / scale)) * 6 * chop, -1, 1)


def crown(a, X, Y, x, y, r, seed, dark, lit, light=(-.6, -.7), n=34, flat_=.75):
    """Mass of foliage: overlapping ragged clumps, lit from one side."""
    g = stream('crown', seed)
    rag = noise(*X.shape, 26, int(g.random() * 9999), 4, .6)
    k = [(x + g.gauss(0, .42) * r, y + g.gauss(0, .42) * r * flat_, r * g.uniform(.16, .36)) for _ in range(n)]
    for cx, cy, q in sorted(k, key=lambda t: t[1] * light[1] * -1 + t[0] * light[0] * -.5):
        x0, x1, y0, y1 = (int(np.clip(v * X.shape[1], 0, m)) for v, m in ((cx - q * 1.6, X.shape[1]), (cx + q * 1.6, X.shape[1]),
                (cy - q * 1.6, X.shape[0]), (cy + q * 1.6, X.shape[0])))
        if x1 <= x0 or y1 <= y0: continue
        s = np.s_[y0:y1, x0:x1]
        dx, dy = (X[s] - cx) / q, (Y[s] - cy) / q
        m = smooth(1.05 - np.hypot(dx, dy) - (rag[s] - .5) * 1.1, 0, .16)
        t = np.clip(.42 + .42 * (dx * light[0] + dy * light[1]) + (rag[s] - .5) * .9, 0, 1)
        a[s] = a[s] + (ramp(t, [(0, dark), (.6, blend(dark, lit, .45)), (1, lit)]) - a[s]) * m[..., None]
    return a


def on_canvas(a):
    """Page over a working picture, for figures, masts and trunks."""
    p = Page(a.shape[1], a.shape[0], ss=1); p.put(a); return p


@art('valley', 'River Valley, Evening', 'oil', WIDE)
def _():
    X, Y = canvas(WIDE)
    H, W = X.shape
    hz = .355
    a = ramp(Y / hz, [(0, '#46607A'), (.45, '#8FA09A'), (.75, '#D9C390'), (1, '#F3DB9C')])
    d, l = clouds(X, Y, 21, hz, .30, .52)
    a = lay(a, ramp(l, [(0, '#5E6068'), (.5, '#A8987E'), (1, '#F4DFAE')]), d * .85)
    a = lay(a, col('#FFEFC0'), np.exp(-((X - .60) / .20) ** 2 - ((Y - .335) / .055) ** 2) * .8)
    for k, (y, amp, c) in enumerate(((.335, .030, '#8C9A9C'), (.350, .024, '#6F8078'), (.372, .018, '#5A6648'))):
        e = y - amp * (noise(1, W, 300 - 60 * k, 31 + k, 4)[0] - .3)
        a = lay(a, col(c), smooth(Y - e[None], 0, .006))
    sky = ramp(1 - np.clip((Y - .392) / .15, 0, 1), [(0, '#3E566E'), (.35, '#6F8488'), (.7, '#BFAE84'), (1, '#EFD592')]) * .90
    bank = .505 + .055 * np.sin(X * 5 + .7) + .012 * noise(H, W, 60, 5, 3)
    top = .392 + .010 * np.sin(X * 9)
    rv = smooth(Y - top, 0, .006) * smooth(bank - Y, 0, .010) * smooth(X, .20, .26)
    a = lay(a, sky * (.94 + .12 * noise(H, W, 40, 6, 2, .5, (4, .3)))[..., None], rv)
    g = noise(H, W, 34, 8, 4, .6, (1.6, .5))
    near = smooth(Y - bank, 0, .010)
    a = lay(a, ramp(np.clip(g * .8 + (bank + .05 - Y) * 2.5, 0, 1), [(0, '#1C180D'), (.5, '#4A421F'), (1, '#9A8640')]),
            np.maximum(near, smooth(Y - .392, 0, .01) * (1 - smooth(X, .20, .26))))
    a = lay(a, ramp(g, [(0, '#5A4A2A'), (1, '#B89C5E')]), smooth(.030 - np.abs(X - .36 - .9 * (Y - .50) ** 1.0), 0, .02) * near * .8)
    p = on_canvas(a)
    [p.brush([(x, .42), (x + .004, .33), (x + dx, .20)], .022, .008, '#1C140B') for x, dx in ((.115, .03), (.165, -.02))]
    [p.brush([(x, y), ((x + u) / 2, (y + v) / 2 - .01), (u, v)], .010, .003, '#1C140B') for x, y, u,
            v in ((.12, .32, .03, .20), (.13, .28, .25, .17), (.165, .30, .27, .26))]
    q = [(.80, .375), (.80, .285), (.805, .275), (.815, .285), (.825, .272), (.835, .285), (.835, .315), (.870, .315), (.870, .330), (.905, .330),
            (.905, .375)]
    p.poly(q, '#8E7A58')
    p.poly([(.822, .375), (.822, .300), (.835, .285), (.835, .315), (.870, .315), (.870, .375)], '#5E4F3A')
    p.rect(.808, .300, .815, .318, '#2A2118')
    p.poly([(.880, .375), (.880, .350), (.888, .342), (.896, .350), (.896, .375)], '#2A2118')
    a = p.array()
    a = crown(a, X, Y, .13, .17, .20, 1, '#17170C', '#8A7C3A')
    a = crown(a, X, Y, .23, .25, .10, 2, '#1A1A0E', '#857A3C')
    a = crown(a, X, Y, .93, .335, .07, 3, '#22240F', '#7E7638')
    a = crown(a, X, Y, .765, .365, .040, 4, '#2A2C16', '#8A7F42', n=18)
    a = crown(a, X, Y, .04, .47, .10, 5, '#0F0F08', '#4A4420', n=22)
    p = on_canvas(a)
    for x, y, c, s in ((.42, .553, '#A8432A', 1.0), (.445, .556, '#3E5474', .95), (.60, .470, '#C9BFA6', .55)):
        p.disc(x, y - .036 * s, .0065 * s, '#C99A72')
        p.brush([(x, y - .030 * s), (x, y - .012 * s), (x + .002, y)], .010 * s, .014 * s, c)
        p.brush([(x, y), (x + .02 * s, y + .004)], .004, .001, '#1A150C')
    for x, y, c, f in ((.52, .515, '#7A4A2A', 1), (.565, .520, '#D8C9AA', -1), (.655, .500, '#5A3A24', 1)):
        p.disc(x, y - .012, .017, c, .0085)
        p.disc(x + f * .018, y - .018, .0055, c)
        [p.line([(x + k, y - .008), (x + k, y + .006)], c, .0028) for k in (-.012, -.007, .008, .012)]
        p.brush([(x - .015, y + .007), (x + .02, y + .008)], .003, .001, '#1A150C')
    return oil(p.array(), 47, brushes=(24, 12, 6, 3))


@art('moonlight', 'Moonlight on the River', 'oil', WIDE)
def _():
    X, Y = canvas(WIDE)
    H, W = X.shape
    hz, m = .345, (.60, .165)
    r = np.hypot(X - m[0], Y - m[1])
    a = ramp(Y / hz, [(0, '#141B28'), (.6, '#2E3A48'), (1, '#5E6458')])
    d, l = clouds(X, Y, 27, hz, .26, .60)
    near = np.exp(-(r / .20) ** 1.3)[..., None]
    a = a * (1 + near * 1.6) + near * col('#8E8A6A') * .30
    c = ramp(l, [(0, '#10141C'), (.55, '#333A40'), (1, '#6E7064')])
    c = c + near * ramp(l, [(0, '#3A3A30'), (1, '#E9DFAE')]) * .9
    a = lay(a, c, d * .9)
    a = lay(a, col('#FFF6D2'), smooth(.024 - r, 0, .003) * (1 - d * .35))
    e = .338 - .020 * noise(1, W, 170, 4, 4)[0]
    a = lay(a, col('#161A18'), smooth(Y - e[None], 0, .005))
    wh, sl = water_height(X, Y, hz + .005, 9, 1, 1.4)
    w = smooth(Y - hz - .005, 0, .004)
    t = np.clip((Y - hz) / .32, 0, 1)
    body = ramp(t, [(0, '#4A5048'), (.4, '#2A3032'), (1, '#0E1214')]) * (1 + sl[..., None] * .5)
    col_ = np.exp(-((X - m[0]) / (.035 + .10 * t)) ** 2)
    body = body + (smooth(sl + col_ * .9, .55, 1.0) * col_)[..., None] * col('#F4E9BC') * .9 + col_[..., None] * col('#4A4A38') * .5
    a = lay(a, body, w)
    p = on_canvas(a)
    K = '#0B0C0B'
    p.poly([(0, .667), (0, .42)] + spline([(0, .42), (.12, .405), (.26, .43), (.34, .50), (.30, .60), (.34, .667)], 8), K)
    p.poly([(.115, .41), (.128, .235), (.172, .235), (.187, .41)], '#12130F')
    p.poly([(.122, .238), (.150, .205), (.178, .238)], '#12130F')
    [p.brush([(.150, .235), polar(.150, .235, .125, a)], .006, .005, '#12130F', curved=False) for a in (28, 118, 208, 298)]
    [p.poly([polar(.150, .235, .030, a + 4), polar(.150, .235, .122, a + 2), polar(.150, .235, .124, a + 13), polar(.150, .235, .036, a + 30)],
            '#171812') for a in (28, 118, 208, 298)]
    p.rect(.146, .335, .156, .350, '#E9A84A')
    p.poly([(.195, .415), (.195, .372), (.225, .345), (.255, .372), (.255, .420)], '#11110E')
    p.rect(.215, .385, .226, .398, '#F0B455')
    for x, y, s in ((.80, .415, 1.0), (.905, .385, .66), (.455, .372, .45)):
        p.poly(spline([(x - .062 * s, y - .010 * s), (x - .03 * s, y + .012 * s), (x + .04 * s, y + .012 * s), (x + .066 * s, y - .014 * s)], 6), K)
        p.line([(x, y), (x, y - .165 * s)], K, .0042 * s)
        p.poly([(x + .004 * s, y - .155 * s), (x + .055 * s, y - .115 * s), (x + .058 * s, y - .022 * s), (x + .004 * s, y - .016 * s)], '#1F2220')
        p.poly([(x - .004 * s, y - .13 * s), (x - .040 * s, y - .02 * s), (x - .004 * s, y - .02 * s)], '#191C1A')
        [p.brush([(x - .05 * s, y + .02 * s + k * .012), (x, y + .02 * s + k * .012), (x + .05 * s, y + .02 * s + k * .012)], .001, .001, K,
                mid=.007 * s) for k in range(5)]
    p.disc(.80, .398, .0045, '#F6C062')
    a = p.array()
    a = crown(a, X, Y, .30, .39, .055, 6, '#080A08', '#22261E', n=20)
    a = crown(a, X, Y, .035, .36, .10, 7, '#070807', '#1C2019', n=24)
    a = lay(a, col('#F0B455'), np.exp(-((X - .80) / .008) ** 2 - ((Y - .47) / .035) ** 2) * .5 * (sl > -.1))
    return oil(a, 48, brushes=(22, 11, 5, 3))


@art('gale', 'Shipping in a Gale', 'oil', WIDE)
def _():
    X, Y = canvas(WIDE)
    H, W = X.shape
    hz = .385
    a = ramp(Y / hz, [(0, '#2C3640'), (.5, '#5E6A6C'), (1, '#A8A890')])
    d, l = clouds(X, Y, 33, hz, .24, .68)
    a = lay(a, ramp(l, [(0, '#1C222A'), (.5, '#5A605E'), (1, '#C9BF9E')]), d)
    a = lay(a, col('#EADBAA'), np.exp(-((X - .33) / .13) ** 2 - ((Y - .24) / .11) ** 2) * .55)
    rain = noise(H, W, 30, 3, 2, .5, (.5, 6))
    a = lay(a, col('#59625F'), smooth(X, .66, .95) * smooth(Y, .12, .36) * (.35 + .45 * rain))
    wh, sl = water_height(X, Y, hz, 14, 1.2, 2.3)
    swell = .5 + .5 * np.sin(24 * (np.clip(Y - hz, 0, None)) ** .55 * 3.0 + 3 * np.sin(X * 6) + X * 5)
    t = np.clip((Y - hz) / .28, 0, 1)
    body = ramp(np.clip(.45 + sl * .5 + (swell - .5) * .5, 0, 1), [(0, '#141E1E'), (.45, '#36504A'), (.8, '#6E8A74'), (1, '#BFC8A8')])
    body *= (1.15 - .45 * t + .55 * np.exp(-((X - .33) / .17) ** 2))[..., None]
    a = lay(a, body, smooth(Y - hz, 0, .004))
    foam = smooth(wh * .6 + swell * .55 + sl * .25, .82, .98) * smooth(Y - hz, .01, .05)
    a = lay(a, col('#E9E6D4'), foam * (.5 + .5 * noise(H, W, 9, 5, 2)))
    p = on_canvas(a); K = '#17130F'
    def ship_(x, y, s, lean, sail):
        c, n = math.cos(math.radians(lean)), math.sin(math.radians(lean))
        P = lambda q: [(x + (u * c - v * n) * s, y - (u * n + v * c) * s) for u, v in q]
        p.poly(P([(-.50, .20), (-.46, .02), (-.36, -.06), (.36, -.06), (.50, .10), (.74, .25), (.46, .15), (-.30, .12), (-.34, .24)]), K)
        p.line(P([(-.44, .08), (.46, .09)]), '#A88A4E', .010 * s)
        for mx, h, sets in ((-.28, .80, ((.18, .42, .15), (.45, .66, .11))), (.04, 1.0, ((.18, .46, .19), (.49, .76, .14), (.79, .92, .09))),
                (.33, .82, ((.18, .42, .15), (.45, .68, .11)))):
            p.line(P([(mx, .08), (mx, h)]), K, .013 * s)
            for z0, z1, w in sets:
                p.poly(P(spline([(mx - w, z0 + .02), (mx - w * .84, z1), (mx + w * .84, z1), (mx + w, z0), (mx + w * .4, z0 + .05)], 5)), sail)
                p.poly(P(spline([(mx + w * .25, z0 + .03), (mx + w * .25, z1), (mx + w * .84, z1), (mx + w, z0), (mx + w * .5, z0 + .04)], 5)),
                        blend(sail, K, .35))
                p.line(P([(mx - w, z1), (mx + w, z1)]), K, .007 * s)
            p.line(P([(mx, h), (mx + .20, .1)]), K, .003 * s)
            p.line(P([(mx, h), (mx - .20, .1)]), K, .003 * s)
            p.brush(P([(mx, h), (mx + .10, h + .02), (mx + .18, h - .01)]), .018 * s, .004 * s, '#A8432A')
        p.poly(P([(.40, .70), (.70, .26), (.44, .22)]), sail)
    ship_(.40, .455, .30, -13, '#E3D6B4'); ship_(.80, .395, .13, 9, '#9A9680'); ship_(.13, .392, .085, 5, '#C9C0A2')
    for x, y, w in ((.31, .470, .10), (.45, .480, .13), (.53, .465, .06), (.80, .402, .06)):
        p.brush([(x - w / 2, y + .004), (x, y - .008), (x + w / 2, y + .006)], .002, .001, '#EFEBDA', mid=.016)
    [p.brush([(x - .012, y - .004), (x, y), (x + .012, y - .005)], .001, .001, '#E9E6D8', mid=.004) for x,
            y in ((.62, .20), (.66, .235), (.22, .17), (.585, .28))]
    return oil(p.array(), 49, brushes=(22, 11, 5, 3), detail=1.3)


@art('calm', 'Fishing Boats at Anchor', 'oil', WIDE)
def _():
    X, Y = canvas(WIDE)
    H, W = X.shape
    hz = .425
    s = (.36, .405)
    a = ramp(Y / hz, [(0, '#6A7F92'), (.4, '#A9ADA0'), (.75, '#E6C88C'), (1, '#F6D88E')])
    d, l = clouds(X, Y, 45, hz, .20, .42)
    a = lay(a, ramp(l, [(0, '#8C8076'), (.5, '#CDB08A'), (1, '#FBE9BE')]), d * .8)
    r = np.hypot(X - s[0], (Y - s[1]) * 1.2)
    a = lay(a, col('#FFF0B8'), np.exp(-(r / .13) ** 1.3) * .9)
    wh, sl = water_height(X, Y, hz, 19, .5, 1.6)
    t = np.clip((Y - hz) / .24, 0, 1)
    body = ramp(t, [(0, '#EBCB88'), (.35, '#B9A682'), (1, '#5E6A66')]) * (1 + sl[..., None] * .30)
    c = np.exp(-((X - s[0]) / (.04 + .06 * t)) ** 2)
    body = body + (c * (.45 + .5 * smooth(sl, 0, .5)))[..., None] * col('#FFE9AE') * .55
    a = lay(a, body, smooth(Y - hz, 0, .003))
    p = on_canvas(a)
    p.poly(spline([(.74, .427), (.82, .412), (.92, .408), (1.01, .400)], 6) + [(1.01, .430)], '#8E8672')
    p.rect(.905, .385, .917, .412, '#7E7664')
    p.poly([(.902, .386), (.911, .365), (.920, .386)], '#7E7664')
    for x, y, q, c1, c2 in ((.62, .545, 1.0, '#A8622E', '#8A4A24'), (.215, .485, .62, '#C99A5A', '#A87E46'), (.80, .470, .45, '#8E5230', '#74442A'),
            (.455, .448, .26, '#B59A6E', '#9A835C')):
        U = lambda k: [(x + u * q, y - v * q) for u, v in k]
        [p.brush(U([(-.12 + .01 * k, -.035 - k * .017), (0, -.036 - k * .017), (.12 - .01 * k, -.035 - k * .017)]), .001, .001, '#3E3224',
                mid=.012 * q) for k in range(6)]
        [p.brush(U([(-.05 + .012 * math.sin(k * 2), -.06 - k * .020), (.03, -.06 - k * .020), (.09, -.06 - k * .020)]), .001, .001, c2,
                mid=.010 * q) for k in range(5)]
        p.poly(U(spline([(-.155, .030), (-.13, -.022), (.10, -.026), (.165, .042), (.10, .018), (-.08, .014)], 6, True)), '#2A1D14')
        p.line(U([(-.15, .028), (.02, .014), (.16, .040)]), '#8A6A40', .005 * q)
        p.line(U([(.02, .01), (.02, .335)]), '#2A1D14', .008 * q)
        p.poly(U([(.026, .055), (.026, .255), (.125, .345), (.165, .060)]), c1)
        p.poly(U([(.10, .06), (.095, .315), (.125, .345), (.165, .060)]), c2)
        p.line(U([(.022, .25), (.128, .350)]), '#2A1D14', .005 * q)
        p.poly(U([(.010, .300), (-.125, .035), (.010, .060)]), blend(c1, '#F0D8A8', .35))
        p.brush(U([(.02, .335), (.06, .345), (.10, .335)]), .012 * q, .003, '#A8432A')
        [p.disc(*U([(u, .045)])[0], .008 * q, '#6E4A34') for u in (-.06, -.03)]
        [p.brush(U([(u, .038), (u, .012)]), .014 * q, .018 * q, k, curved=False) for u, k in ((-.06, '#8A3A2A'), (-.03, '#3E4A5A'))]
    [p.brush([(x - .010, y - .003), (x, y), (x + .010, y - .004)], .001, .001, '#4A4238', mid=.0035) for x,
            y in ((.50, .18), (.535, .205), (.47, .225), (.12, .20))]
    return oil(p.array(), 50, brushes=(22, 11, 5, 3), detail=1.2)


@art('abbey', 'Abbey by Moonrise', 'oil', TALL)
def _():
    X, Y = canvas(TALL)
    H, W = X.shape
    hz = 1.02
    m = (.845, .47)
    r = np.hypot(X - m[0], Y - m[1])
    a = ramp(Y / hz, [(0, '#1E2A3A'), (.5, '#4E5A66'), (.8, '#A08C78'), (1, '#D9A878')])
    d, l = clouds(X, Y, 52, hz, .30, .48)
    a = lay(a, ramp(l, [(0, '#2A2E38'), (.5, '#6A645E'), (1, '#D9B890')]), d * .8)
    a = lay(a, col('#F6E6B4'), np.exp(-(r / .16) ** 1.4) * .6)
    a = lay(a, col('#FFF7DC'), smooth(.050 - r, 0, .004))
    e = 1.00 - .05 * noise(1, W, 260, 6, 4)[0]
    a = lay(a, col('#4A4A48'), smooth(Y - e[None], 0, .008))
    g = noise(H, W, 40, 9, 4, .6, (1.6, .5))
    a = lay(a, ramp(g, [(0, '#14140E'), (.6, '#33301C'), (1, '#6A5C34')]), smooth(Y - 1.10 - .02 * np.sin(X * 7), 0, .012))
    p = on_canvas(a); S, D = '#5E5548', '#2C2822'
    wall = p.layer()
    wall.poly([(.14, 1.16), (.14, .52), (.165, .47), (.19, .52), (.215, .50), (.27, .40), (.33, .335), (.42, .30), (.47, .315), (.50, .36),
            (.54, .35), (.60, .42), (.655, .52), (.675, .62), (.70, .60), (.72, .68), (.72, 1.16)], 255)
    L = (.225, .345, .465, .585)
    wall.disc(.405, .450, .050, 0)
    for i in range(3):
        x0, x1 = L[i] + .012, L[i + 1] - .012
        mid = (x0 + x1) / 2
        wall.poly([(x0, 1.08), (x0, .66)] + spline([(x0, .66), (x0 + .012, .60), (mid, .545), (x1 - .012, .60), (x1, .66)], 6) + [(x1, 1.08)], 0)
        wall.line([(mid, .56), (mid, .84)], 255, .006)
    p.stamp(wall, S)
    p.poly([(.69, 1.16), (.69, .61), (.70, .60), (.72, .68), (.72, 1.16)], D)
    p.rect(.14, .52, .155, 1.16, blend(S, '#D9B890', .25))
    [p.line([(L[i + 1] - .016, .66), (L[i + 1] - .016, 1.08)], D, .008) for i in range(3)]
    p.ring(.405, .450, .062, D, .012)
    [p.line([(.405, .450), polar(.405, .450, .055, k * 60)], S, .007) for k in range(6)]
    p.poly(spline([(.225, .56), (.29, .47), (.405, .385), (.52, .47), (.585, .56)], 8) + [(.585, .575), (.52, .49), (.405, .405), (.29, .49),
            (.225, .575)], blend(S, '#D9B890', .2))
    for x in (.215, .345, .465, .595): p.rect(x - .012, .60, x + .012, 1.10, blend(S, '#D9B890', .12)); p.rect(x + .004, .60, x + .012, 1.10, D)
    p.poly([(.78, 1.17), (.78, .90), (.80, .87), (.83, .91), (.85, .90), (.86, 1.17)], S)
    p.rect(.845, .905, .86, 1.17, D)
    [p.poly([(x, y), (x + .006, y - .055), (x + .034, y - .058), (x + .040, y)], '#4A453A') for x,
            y in ((.30, 1.22), (.50, 1.27), (.62, 1.20), (.42, 1.33))]
    q = Page(682, 1024, 0, 1, 'L')
    q.tree(.90, 1.32, .175, 255, stream('abbey', 8), deg=-94, w=.034, depth=9, spread=24)
    p.stamp(q, '#120F0B')
    a = p.array()
    a = crown(a, X, Y, .10, 1.10, .16, 11, '#0E0F0A', '#4A4628', light=(.5, -.6))
    a = crown(a, X, Y, .30, .345, .040, 12, '#14170E', '#4A4F2C', n=14)
    a = crown(a, X, Y, .70, 1.13, .07, 13, '#11130C', '#4A4628', light=(.2, -.8), n=18)
    a = crown(a, X, Y, .16, .53, .035, 14, '#14170E', '#4A4F2C', n=10)
    p = on_canvas(a)
    p.disc(.52, 1.185, .010, '#C9A27C')
    p.brush([(.52, 1.196), (.52, 1.23), (.522, 1.262)], .020, .026, '#5A2A22')
    p.brush([(.53, 1.20), (.545, 1.225), (.548, 1.262)], .004, .003, '#1A140E')
    return oil(p.array(), 51, brushes=(22, 11, 5, 3))


# --------------------------------------------------------------------------
# engravings
# --------------------------------------------------------------------------
class Elevation:
    """Measured drawing: a tone page for the hatching and an ink page for the outlines."""

    def __init__(self, size, ss=4):
        self.t = Page(*size, 255, ss, 'L'); self.k = Page(*size, 0, ss, 'L')

    def solid(self, pts, tone, w=.0018):
        self.t.poly(pts, int(tone * 255)); self.k.poly(pts, 0); self.k.line(pts, 255, w, True)

    def block(self, x0, y0, x1, y1, tone, w=.0018):
        self.solid([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], tone, w)

    def column(self, x, y0, y1, r, tone=.92, order=True):
        """Shaft with a dark side, base and capital."""
        self.block(x - r, y0, x + r, y1, tone, .0014); self.t.rect(x + r * .25, y0, x + r, y1, int(tone * 118))
        if order:
            self.block(x - r * 1.5, y0 - r * .3, x + r * 1.5, y0 + r * 1.3, .72, .0012)
            self.block(x - r * 1.4, y1 - r * .9, x + r * 1.4, y1, .82, .0012)

    def opening(self, x, y0, y1, w, arch=True):
        pts = [(x - w / 2, y1), (x - w / 2, y0 + (w / 2 if arch else 0))] + ([polar(x, y0 + w / 2, w / 2, a) for a in range(180, 361,
                15)] if arch else []) + [(x + w / 2, y0 + (w / 2 if arch else 0)), (x + w / 2, y1)]
        self.solid(pts, .18, .0014)

    def turned(self, pts, cx, r, tone=.95):
        """Fill a shape with the shading of a cylinder of radius r."""
        z = self.t.layer()
        z.poly(pts, 255)
        a = self.t.array()
        X = (np.arange(a.shape[1]) + .5) / self.t.k
        u = (X - cx) / r
        f = tone - .72 * smooth(u, -.1, 1.0) - .22 * smooth(-u, .55, 1.0)
        m = np.asarray(z.im) / 255.; self.t.put(a * (1 - m) + f[None] * m); self.k.poly(pts, 0); self.k.line(pts, 255, .0018, True)

    def printed(self, seed, sky=None, deg=52, pitch=9.0, **kw):
        ink = np.maximum(engrave(self.t.array(), pitch, deg, seed=seed), np.asarray(self.k.im) / 255.)
        if sky is not None: ink = np.maximum(ink, sky)
        return printed((ink, (self.t.w, self.t.h)), seed, **kw)


@art('cathedral', 'The West Front of St Paul’s', 'engraving', TALL)
def _():
    e = Elevation(TALL); s = e.solid; B = e.block; g = 1.225
    e.turned([(.335, .70), (.335, .485), (.665, .485), (.665, .70)], .5, .165)
    [e.column(.5 + .158 * math.sin(math.radians(a)), .545, .655, .0055 * (.5 + .5 * math.cos(math.radians(a))) + .002, .95, False) for a in range(-80,
            81, 10)]
    B(.325, .530, .675, .545, .80)
    B(.330, .655, .670, .668, .70)
    B(.345, .478, .655, .490, .82)
    dome = [(.350, .478)] + [(.5 + .150 * math.cos(math.radians(a)), .478 - .195 * math.sin(math.radians(a))) for a in range(180, -1, -6)] + [(.650,
            .478)]
    e.turned(dome, .5, .150)
    [e.k.line([(.5 + .150 * math.cos(math.radians(a)) * f, .478 - .195 * math.sin(math.radians(a))) for a in range(88, -1, -8)], 190,
            .0014) for f in (-.92, -.7, -.42, -.14, .14, .42, .7, .92)]
    e.turned([(.470, .288), (.470, .225), (.530, .225), (.530, .288)], .5, .030)
    [e.column(.5 + k * .009, .228, .280, .0024, .95, False) for k in range(-3, 4)]
    B(.462, .283, .538, .292, .8)
    B(.464, .216, .536, .226, .8)
    e.turned([(.480, .216), (.484, .192), (.5, .176), (.516, .192), (.520, .216)], .5, .02)
    e.k.disc(.5, .166, .0085, 255)
    e.k.line([(.5, .160), (.5, .118)], 255, .0040)
    e.k.line([(.487, .134), (.513, .134)], 255, .0040)
    B(.13, .770, .87, g, .86)
    B(.12, .985, .88, 1.010, .74)
    B(.12, .762, .88, .785, .74)
    [B(.13 + i * .74 / 60, .752, .13 + (i + .55) * .74 / 60, .762, .9, .0008) for i in range(60)]
    for x in (.205, .795):
        for sx in (-.060, .060): B(x + sx - .008, .785, x + sx + .008, .985, .94, .0012); B(x + sx - .008, 1.010, x + sx + .008, g, .94, .0012)
        e.opening(x, .840, .955, .050)
        e.opening(x, 1.075, g, .060)
        B(x - .075, .690, x + .075, .752, .88)
        e.k.ring(x, .720, .021, 255, .0020)
        e.k.line([(x, .720), (x, .705)], 255, .0016)
        e.k.line([(x, .720), (x + .010, .724)], 255, .0016)
        e.turned([(x - .055, .690), (x - .055, .575), (x + .055, .575), (x + .055, .690)], x, .055)
        [e.column(x + k * .0165, .585, .680, .0046, .95, False) for k in range(-3, 4)]
        B(x - .064, .568, x + .064, .580, .78)
        e.turned([(x - .040, .568), (x - .038, .530), (x + .038, .530), (x + .040, .568)], x, .040)
        e.turned(spline([(x - .034, .530), (x - .030, .495), (x - .012, .460), (x, .435), (x + .012, .460), (x + .030, .495), (x + .034, .530)], 5),
                x, .034)
        e.k.disc(x, .428, .0070, 255)
        e.k.line([(x, .425), (x, .405)], 255, .0025)
    B(.285, .785, .715, .985, .62)
    B(.285, 1.010, .715, g, .58)
    [e.opening(x, 1.060, g, .050) for x in (.42, .58)]
    e.opening(.5, 1.040, g, .064)
    [e.opening(x, .845, .980, .042) for x in (.43, .57)]
    e.opening(.5, .835, .980, .056)
    for x in (.300, .325, .385, .410, .455, .478, .522, .545, .590, .615, .675, .700): e.column(x, 1.020, g, .0085)
    for x in (.340, .362, .430, .452, .548, .570, .638, .660): e.column(x, .795, .985, .0080)
    B(.275, .983, .725, 1.012, .80)
    B(.315, .768, .685, .793, .80)
    s([(.305, .768), (.5, .668), (.695, .768)], .85)
    s([(.345, .760), (.5, .682), (.655, .760)], .55)
    [e.k.disc(.5 + q * .030, .742 + abs(q) * .006, .010 - abs(q) * .0012, 210) for q in range(-3, 4)]
    for x, y in ((.5, .668), (.32, .765), (.68, .765)):
        e.k.brush([(x, y), (x, y - .018), (x, y - .034)], .012, .007, 255)
        e.k.disc(x, y - .040, .0048, 255)
    for i in range(5): B(.10 - i * .010, g + i * .008, .90 + i * .010, g + (i + 1) * .008, .92 - .1 * (i % 2), .0012)
    for x, h in ((.07, .030), (.10, .028), (.93, .030), (.60, .024), (.39, .024)):
        e.k.brush([(x, 1.268), (x, 1.268 - h * .5), (x, 1.268 - h * .8)], h * .42, h * .26, 255)
        e.k.disc(x, 1.268 - h * .92, h * .13, 255)
    e.k.line([(.03, 1.272), (.97, 1.272)], 255, .0022)
    H, W = e.t.im.size[1], e.t.im.size[0]
    Y, X = np.mgrid[0:H, 0:W]
    n = noise(H, W, 420, 3, 4, .5, (2.0, .7))
    sky = (np.cos(Y * .62) > .72) * smooth(n, .50, .75) * smooth(1.15 - Y / e.t.k, 0, .5) * smooth(Y / e.t.k, .07,
            .16) * (e.t.array() > .995) * .55 * (X > W * .05) * (X < W * .95)
    k = e.k
    k.text('The West Front of', .5, 1.330, .032, 'IMFellItalic', 255)
    k.text('ST PAUL’S CATHEDRAL', .5, 1.372, .042, 'IMFellSC', 255)
    k.text('London', .5, 1.412, .028, 'IMFellItalic', 255)
    [k.rect(.37 + i * .026, 1.296, .37 + (i + 1) * .026, 1.301, 255, None if i % 2 else .0008) for i in range(10)]
    k.text('100 Feet', .665, 1.298, .014, 'IMFellItalic', 255, 'lm')
    return e.printed(61, sky, plate=.04)


@art('ionic', 'The Ionick Order', 'engraving', TALL)
def _():
    e = Elevation(TALL); B = e.block; cx, R = .47, .118
    e.turned([(cx - R, 1.18), (cx - R * .93, .60), (cx + R * .93, .60), (cx + R, 1.18)], cx, R, 1.0)
    for i in range(-5, 6):
        a, b = math.sin(math.radians(i * 16 - 6)), math.sin(math.radians(i * 16 + 6))
        e.t.poly([(cx + R * .93 * a, .625), (cx + R * .93 * b, .625), (cx + R * b, 1.16), (cx + R * a, 1.16)], int(max(28, 178 - 24 * max(0, i + 2))))
        e.k.line([(cx + R * .93 * a, .625), (cx + R * a, 1.16)], 255, .0016)
        e.k.line([(cx + R * .93 * b, .625), (cx + R * b, 1.16)], 255, .0016)
    for y, h, w in ((1.180, .016, 1.06), (1.196, .036, 1.24), (1.232, .012, 1.12), (1.244, .022, 1.08), (1.266, .012, 1.22), (1.278, .042, 1.40),
            (1.320, .036, 1.44)):
        x0, x1 = cx - R * w, cx + R * w
        q = [(x0, y + h)] + spline([(x0, y + h), (x0 - h * .22, y + h * .5), (x0, y)], 5) + spline([(x1, y), (x1 + h * .22, y + h * .5), (x1, y + h)],
                5)
        e.turned(q if h > .03 and y < 1.31 else [(x0, y), (x1, y), (x1, y + h), (x0, y + h)], cx, R * w)
    B(cx - R * 1.30, .540, cx + R * 1.30, .600, .82)
    for i in range(9):
        x = cx + (i - 4) * R * .235
        e.t.disc(x, .580, .0095, 235, .014)
        e.k.ring(x, .580, .0095, 255, .0018, .014)
        e.k.poly([(x + R * .118 - .002, .568), (x + R * .118 + .002, .568), (x + R * .118, .597)], 255)
    e.turned([(cx - R * 1.40, .505)] + spline([(cx - R * 1.40, .505), (cx, .530), (cx + R * 1.40, .505)],
            8) + [(cx + R * 1.40, .548)] + spline([(cx + R * 1.40, .548), (cx, .560), (cx - R * 1.40, .548)], 8), cx, R * 1.4)
    for sx in (-1, 1):
        x, y, r = cx + sx * R * 1.18, .575, .066; e.t.disc(x, y, r, 215 if sx < 0 else 150); e.k.disc(x, y, r, 0)
        for o in (1.0, .86):
            e.k.line([polar(x, y, r * o * (1 - t / 34), (-90 + t * 34 * 1) if sx > 0 else (-90 - t * 34)) for t in np.linspace(0, 31, 160)], 255,
                    .0024 if o == 1 else .0014)
        e.k.disc(x, y, r * .13, 255); e.t.disc(x + r * .12, y + r * .10, r * .45, 120)
    for y, h, w, t in ((.488, .017, 1.46, .92), (.440, .048, 1.10, .90), (.398, .042, 1.13, .94), (.360, .038, 1.16, .97), (.345, .015, 1.24, .8),
            (.245, .100, 1.10, .95), (.232, .013, 1.18, .8), (.196, .036, 1.22, .55), (.180, .016, 1.44, .9), (.140, .040, 1.70, .95),
            (.118, .022, 1.78, .82)):
        B(cx - R * w, y, cx + R * w, y + h, t)
    [B(cx - R * 1.30 + i * R * .2, .198, cx - R * 1.30 + i * R * .2 + R * .13, .230, .96,
            .0012) for i in range(14) if -R * 1.30 + i * R * .2 + R * .13 < R * 1.31]
    e.k.line(spline([(cx - R * .8, .300), (cx - R * .5, .268), (cx - R * .2, .305), (cx, .285), (cx + R * .2, .305), (cx + R * .5, .268),
            (cx + R * .8, .300)], 8), 255, .0024)
    [e.k.leaf(cx + sx * R * q, .292, .034, .014, -90 + sx * 55, 255) for sx in (-1, 1) for q in (.25, .55, .8)]
    e.k.ring(cx, .290, .017, 255, .0024)
    k = e.k; k.line([(cx, .085), (cx, 1.375)], 150, .0010)
    for x, marks in ((.790, (.118, .232, .345, .505, .600, 1.180, 1.356)), (.840, (.118, .505, 1.180, 1.356))):
        k.line([(x, marks[0]), (x, marks[-1])], 220, .0012)
        [k.line([(cx + R * 1.5, m), (x + .012, m)], 120, .0008) for m in marks]
        [(k.poly([(x - .004, a + .012), (x + .004, a + .012), (x, a)], 255), k.poly([(x - .004, b - .012), (x + .004, b - .012), (x, b)], 255)) for a,
                b in zip(marks, marks[1:])]
    for s_, x, y in (('Cornice', .800, .175), ('Frieze', .800, .290), ('Architrave', .800, .425), ('Capital', .800, .553), ('Shaft', .800, .890),
            ('Base', .800, 1.268)):
        k.text(s_, x, y, .022, 'IMFellItalic', 255, 'lm')
    k.text('THE IONICK ORDER', .5, 1.412, .042, 'IMFellSC', 255)
    k.text('Plate XII.', .88, .080, .022, 'IMFellItalic', 255)
    return e.printed(62, None, 58, 9.0, plate=.04)


@art('rosewindow', 'A Rose Window', 'engraving', TALL)
def _():
    e = Elevation(TALL)
    k, t = e.k, e.t
    cx, cy, R = .5, .60, .375
    e.block(.07, .10, .93, 1.27, .80, .003)
    arch = [(.10, 1.25), (.10, .55)] + spline([(.10, .55), (.16, .34), (.32, .20), (.5, .135), (.68, .20), (.84, .34), (.90, .55)],
            10) + [(.90, 1.25)]
    e.solid(arch, .62, .003)
    e.solid([(a * .955 + .0225, b * .965 + .035) for a, b in arch], .90, .0022)
    e.solid([(a * .92 + .04, b * .935 + .065) for a, b in arch], .72, .0022)
    e.t.disc(cx, cy, R, 225); k.disc(cx, cy, R, 0); [k.ring(cx, cy, R * q, 255, .0026) for q in (1, .965, .93)]
    def light(pts): t.poly(pts, 38); k.poly(pts, 0); k.line(pts, 255, .0034, True)
    def foil(x, y, r, n, rot):
        pts = [polar(*polar(x, y, r * .50, rot + i * 360 / n), r * .50, rot + i * 360 / n + a) for i in range(n) for a in np.linspace(-95, 95, 9)]
        light(pts)
    foil(cx, cy, R * .20, 8, 0); k.ring(cx, cy, R * .225, 255, .003)
    for i in range(12):
        a = i * 30
        q = [polar(cx, cy, R * .27, a - 6), polar(cx, cy, R * .57, a - 11)] + [polar(*polar(cx, cy, R * .57, a), R * .108,
                a - 90 + b) for b in range(0, 181, 20)] + [polar(cx, cy, R * .57, a + 11), polar(cx, cy, R * .27, a + 6)]
        light(q)
        foil(*polar(cx, cy, R * .82, a + 15), R * .095, 4, a)
        [k.line([polar(cx, cy, R * .24, a + 15), polar(cx, cy, R * .70, a + 15)], 255, .0030)]
        foil(*polar(cx, cy, R * .86, a), R * .052, 3, a)
    for i in range(5):
        x = .20 + i * .15
        q = [(x - .052, 1.235), (x - .052, 1.085), (x - .038, 1.050), (x, 1.020), (x + .038, 1.050), (x + .052, 1.085), (x + .052, 1.235)]
        light(q)
        k.line([(x, 1.035), (x, 1.235)], 255, .0030)
        k.ring(x, 1.075, .019, 255, .0030)
    [k.line([(x, .10), (x, 1.27)], 200, .0018) for x in (.085, .915)]
    k.text('A ROSE WINDOW', .5, 1.335, .044, 'IMFellSC', 255)
    k.text('with the Lights beneath, drawn to Measure', .5, 1.385, .024, 'IMFellItalic', 255)
    return e.printed(63, None, 40, 8.5, plate=.04)


@art('bankside', 'London from Bankside', 'engraving', WIDE)
def _():
    e = Elevation(WIDE); g = stream('bankside'); hz = .395; k, t = e.k, e.t
    def spire(x, h, w, kind):
        e.block(x - w, hz - h * .55, x + w, hz, g.uniform(.5, .75), .0014)
        e.opening(x, hz - h * .46, hz - h * .36, w * .9)
        (e.solid([(x - w, hz - h * .55), (x, hz - h), (x + w, hz - h * .55)], .55, .0014) if kind == 0 else [e.block(x - w * q,
                hz - h * (.55 + i * .13), x + w * q, hz - h * (.42 + i * .13), .8 - .1 * i, .0012) for i, q in ((1, .78), (2, .55), (3, .34))])
        k.line([(x, hz - h), (x, hz - h - .018)], 255, .0018)
    for i in range(23):
        x = .03 + i * .0425 + g.uniform(-.012, .012)
        (abs(x - .47) > .105) and spire(x, g.uniform(.075, .165), g.uniform(.0060, .0105), i % 2)
    x, w = .47, .062
    e.turned([(x - w, hz), (x - w, .232), (x + w, .232), (x + w, hz)], x, w)
    [e.column(x + w * .96 * math.sin(math.radians(a)), .246, .292, .0030, .95, False) for a in range(-75, 76, 15)]
    e.block(x - w * 1.04, .238, x + w * 1.04, .246, .8)
    e.turned([(x - w * .92, .232)] + [(x + w * .92 * math.cos(math.radians(a)), .232 - .082 * math.sin(math.radians(a))) for a in range(180, -1, -8)],
            x, w * .92)
    e.turned([(x - .010, .155), (x - .010, .122), (x + .010, .122), (x + .010, .155)], x, .012)
    k.line([(x, .122), (x, .092)], 255, .0028)
    k.line([(x - .007, .101), (x + .007, .101)], 255, .0024)
    e.block(x - .135, .305, x + .090, hz, .72)
    [e.opening(x - .125 + i * .0195, .325, .352, .0085) for i in range(11)]
    [(e.block(q - .012, .240, q + .012, .310, .8), e.turned(spline([(q - .010, .240), (q - .007, .215), (q, .200), (q + .007, .215),
            (q + .010, .240)], 5), q, .011)) for q in (x - .140, x - .108)]
    X = .0
    while X < 1.0:
        w = g.uniform(.018, .034)
        h = g.uniform(.032, .060)
        y = hz + .016
        n = g.uniform(.55, .95)
        e.block(X, y - h, X + w, y, n, .0012)
        e.solid([(X - .001, y - h), (X + w * .5, y - h - g.uniform(.010, .020)), (X + w + .001, y - h)], n * .6, .0012)
        [t.rect(X + w * (.2 + .3 * i), y - h + .010 + j * .015, X + w * (.32 + .3 * i), y - h + .018 + j * .015,
                45) for i in range(3) for j in range(int(h / .018))]
        e.block(X + w * .7, y - h - .024, X + w * .85, y - h - .006, .5, .0010)
        X += w
    for i in range(7):
        a, b = .635 + i * .055, .635 + (i + 1) * .055
        m = (a + b) / 2
        e.solid([(a, .432), (b, .432), (b, .455)] + [(m + .0205 * math.cos(math.radians(q)),
                .455 - .0165 * math.sin(math.radians(q))) for q in range(0, 181, 15)] + [(a, .455)], .82, .0014)
    e.block(.632, .424, 1.02, .433, .9, .0014)
    H, W = t.im.size[1], t.im.size[0]
    Yy, Xx = np.mgrid[0:H, 0:W]
    yy = Yy / t.k
    n = noise(H, W, 420, 13, 5, .55, (2.2, .7))
    sky = np.maximum((np.cos(Yy * .60) > .55) * smooth(n, .46, .80) * .75, (np.cos(Yy * .60) > .86) * .5 * smooth(.20 - yy, 0, .2))
    w1, w2 = noise(H, W, 60, 5, 4, .6, (4, .35)), smooth(yy, .455, .62)
    water = (np.cos(Yy * .72 + 5 * w1) > .35 - .5 * smooth(w1, .5, .9)) * (.35 + .55 * smooth(w1, .4, .85)) * (.65 + .35 * w2)
    extra = np.where(yy < hz + .01, sky * (t.array() > .995), np.where(yy > hz + .017, water * (t.array() > .995), 0)) * (yy < .598)
    m = np.ones((H, W), np.float32)
    for x, y, s in ((.20, .520, 1.0), (.42, .485, .6), (.56, .560, 1.15), (.83, .530, .9), (.09, .470, .5)):
        hull = spline([(x - .055 * s, y - .012 * s), (x - .03 * s, y + .010 * s), (x + .035 * s, y + .010 * s), (x + .062 * s, y - .016 * s),
                (x, y - .006 * s)], 6, True)
        z = e.t.layer()
        z.poly(hull, 255)
        m *= 1 - np.asarray(z.im) / 255.
        e.solid(hull, .22, .0016)
        k.line([(x, y), (x, y - .105 * s)], 255, .0024 * s)
        [e.solid(q, c, .0014) for q, c in (([(x + .003, y - .098 * s), (x + .044 * s, y - .080 * s), (x + .040 * s, y - .018 * s),
                (x + .003, y - .014 * s)], .95), ([(x - .003, y - .086 * s), (x - .034 * s, y - .016 * s), (x - .003, y - .014 * s)], .8))]
        [k.brush([(x + q * s, y - .004 * s), (x + q * s, y - .017 * s)], .007 * s, .004 * s, 255) for q in (-.03, -.018)]
        [k.line([(x - .05 * s, y + .014 * s + i * .005), (x + .05 * s, y + .014 * s + i * .005)], 210, .0016) for i in range(3)]
    ink = np.maximum(np.maximum(engrave(t.array(), 8.0, 66, seed=5) * (yy < .598), np.asarray(k.im) / 255. * (yy < .600)), extra * m)
    p = Page(*WIDE, 0, 4, 'L')
    p.put(ink)
    p.rect(0, 0, 1, .030, 0)
    p.rect(0, 0, .030, 1, 0)
    p.rect(.970, 0, 1, 1, 0)
    p.rect(.030, .030, .970, .598, 255, .0020)
    p.text('A View of LONDON from BANKSIDE, with the Church of St. Paul', .5, .624, .0210, 'IMFellSC', 255)
    p.text('Drawn from the Water Stairs. Published by the Booksellers of St Martin’s Lane', .5, .645, .0110, 'IMFellItalic', 255)
    return printed(p, 64, plate=.012)


# --------------------------------------------------------------------------
# sporting, comic and night pieces
# --------------------------------------------------------------------------
def horse(P):
    """Standing horse in side view, head to -X, withers at 1.55."""
    c = lambda a, b, r, q=None: cap(P, a, b, r, q)
    d = join(ell(P, (0, 0, 1.22), (.60, .245, .275)), ell(P, (-.40, 0, 1.21), (.31, .25, .33)), .14)
    d = join(d, ell(P, (.46, 0, 1.27), (.35, .265, .30)), .14)
    d = join(d, c((-.56, 0, 1.36), (-.98, 0, 1.86), .235, .115), .14)
    d = join(d, c((-1.00, 0, 1.90), (-1.36, 0, 1.56), .118, .062), .06)
    d = join(d, ell(P, (-1.08, 0, 1.77), (.125, .068, .115)), .05)
    d = join(d, ell(P, (-1.355, 0, 1.555), (.060, .050, .056)), .03)
    for s, f in ((-1, 0), (1, .13)):
        d = join(d, c((-.98, s * .05, 1.98), (-.985, s * .062, 2.12), .034, .008), .02); y = s * .125
        d = join(d, c((-.47 - f, y, 1.10), (-.49 - f, y, .64), .102, .052), .08)
        d = join(d, ell(P, (-.49 - f, y, .60), (.060, .056, .075)), .03)
        d = join(d, c((-.49 - f, y, .58), (-.485 - f, y, .17), .040, .032), .03)
        d = join(d, c((-.485 - f, y, .17), (-.53 - f, y, .06), .046, .048), .02)
        d = join(d, c((.56 + f, y, 1.12), (.55 + f, y, .80), .185, .100), .09)
        d = join(d, c((.55 + f, y, .80), (.73 + f, y, .54), .095, .054), .06)
        d = join(d, c((.735 + f, y, .55), (.68 + f, y, .17), .046, .034), .03)
        d = join(d, c((.68 + f, y, .17), (.635 + f, y, .06), .046, .048), .02)
    return d


def hooves(P):
    return np.min([ell(P, (x + f, s * .125, .035), (.072, .058, .050)) for s, f in ((-1, 0), (1, .13)) for x, f in ((-.545, -f), (.62, f))], 0)


@art('racehorse', 'Lamplighter, a Celebrated Racer', 'print', WIDE)
def _():
    X, Y = canvas(WIDE)
    H, W = X.shape
    hz = .395
    d, l = clouds(X, Y, 61, hz, .22, .42)
    a = ramp(Y / hz, [(0, '#A9BCC4'), (.7, '#DCDCC8'), (1, '#EDE2C0')])
    a = lay(a, ramp(l, [(0, '#B9B6A8'), (1, '#F4EFDC')]), d * .6)
    n = noise(H, W, 30, 3, 4, .6, (2, .5))
    a = lay(a, ramp(np.clip(n * .5 + (Y - hz) * 2.2, 0, 1), [(0, '#A9B27A'), (.5, '#7E8F52'), (1, '#4E5F34')]), smooth(Y - hz, 0, .004))
    p = on_canvas(a)
    p.poly(spline([(0, .398), (.2, .386), (.45, .392), (.7, .382), (1, .390)], 8) + [(1, .402), (0, .402)], '#8E9E78')
    p.rect(.72, .325, .92, .395, '#D9CDB0')
    p.poly([(.71, .328), (.82, .292), (.93, .328)], '#A88A6E')
    [p.rect(.735 + i * .030, .342, .750 + i * .030, .390, '#8E8470') for i in range(6)]
    p.line([(.82, .295), (.82, .262)], '#4A4238', .002)
    p.poly([(.82, .262), (.845, .268), (.82, .276)], '#A8332A')
    for y, w in ((.418, .0035), (.436, .0035)): p.line([(0, y), (1, y - .004)], '#F1EBDC', w)
    [p.rect(.02 + i * .085, .412, .025 + i * .085, .455, '#F1EBDC') for i in range(12)]; a = p.array()
    mane = lambda P: np.maximum(join(cap(P, (-.62, 0, 1.63), (-.95, 0, 2.02), .060, .050), cap(P, (-1.0, 0, 2.05), (-1.10, 0, 1.93), .035, .02),
            .02) + .016 * shag(P, 40), -1)
    tail = lambda P: join(cap(P, (.80, .06, 1.40), (.93, .06, 1.20), .050, .065), cap(P, (.93, .06, 1.20), (.95, .06, .66), .075, .040),
            .05) + .014 * np.sin(P[:, 0] * 60 + P[:, 2] * 4)
    silk = lambda P: join(join(cap(P, (-.02, 0, 1.66), (-.14, 0, 2.02), .115, .130), cap(P, (-.15, -.13, 2.04), (-.26, -.20, 1.84), .058, .048), .03),
            join(cap(P, (-.26, -.20, 1.84), (-.44, -.10, 1.74), .046, .036), cap(P, (-.15, .13, 2.04), (-.40, .12, 1.76), .056, .038), .03), .03)
    breeches = lambda P: np.minimum(cap(P, (.0, -.14, 1.60), (-.27, -.275, 1.40), .098, .070), cap(P, (.0, .14, 1.60), (-.27, .275, 1.40), .098,
            .070))
    boots = lambda P: np.min([cap(P, (-.27, s * .275, 1.40), (-.10, s * .285, 1.05), .060, .045) for s in (-1, 1)] + [cap(P, (-.10, s * .285, 1.03),
            (-.21, s * .285, 1.01), .040, .032) for s in (-1, 1)], 0)
    face = lambda P: ell(P, (-.205, 0, 2.235), (.082, .070, .098))
    cap2 = lambda P: join(ell(P, (-.195, 0, 2.300), (.096, .086, .062)), ell(P, (-.29, 0, 2.275), (.060, .060, .012)), .02)
    saddle = lambda P: ell(P, (.01, 0, 1.495), (.21, .20, .055))
    rein = lambda P: np.minimum(cap(P, (-.44, -.10, 1.74), (-1.29, -.066, 1.60), .009), cap(P, (-1.27, -.072, 1.66), (-1.03, -.085, 1.95), .010))
    coat = lambda Q, n: np.clip(col('#6E3A20')[None] * (.62 + .50 * smooth(Q[:, 2], .3, 1.3))[:, None], 0, 1)
    parts = [(horse, coat), (hooves, flat('#2A2018')), (mane, flat('#2E1A10')), (tail, flat('#2E1A10')), (silk, flat('#C23B2C')),
            (breeches, flat('#F1EADA')), (boots, flat('#1E1814')), (face, flat('#E0AE8A')), (cap2, flat('#F0C64A')), (saddle, flat('#4A2C18')),
            (rein, flat('#2A1C12'))]
    lit, cov = model(parts, WIDE, (-2.35, 2.05, -.42, 2.510), (-.30, -.62, .72), .30, 9.0, 1.0)
    sh = np.exp(-((X - .53) / .20) ** 2 - ((Y - .572) / .011) ** 2) * .55
    a = a * (1 - sh[..., None])
    a = a * (1 - cov[..., None]) + np.clip(lit * .98, 0, 1) ** .88 * cov[..., None]
    a = a * (1 + (noise(H, W, 3, 8, 2) - .5)[..., None] * .10)
    a = cv2.resize(a.astype(np.float32), WIDE, interpolation=cv2.INTER_AREA)
    q = Page(*WIDE, 0, 4, 'L')
    q.rect(.045, .040, .955, .583, 255, .0020)
    q.text('LAMPLIGHTER', .5, .608, .0270, 'IMFellSC', 255, track=.004)
    q.text('Winner of the Great Produce Stakes, rode by S. Partridge in scarlet and gold', .5, .634, .0145, 'IMFellItalic', 255)
    base = printed(q, 65, plate=.015)
    x0, x1, y0, y1 = int(.047 * 512), int(.953 * 512), int(.042 * 512), int(.581 * 512)
    view = cv2.resize(a, (x1 - x0, int((x1 - x0) * .666)), interpolation=cv2.INTER_AREA)
    base[y0:y1, x0:x1] = view[4:4 + y1 - y0] * np.array([1, .985, .93])
    return np.clip(base, 0, 1)


@art('nocturne', 'Rain, St Martin’s Lane', 'print', WIDE)
def _():
    X, Y = canvas(WIDE)
    H, W = X.shape
    vx, vy = .53, .372
    g = stream('nocturne')
    a = ramp(Y / .4, [(0, '#1B2230'), (.7, '#3A4350'), (1, '#6A6A66')])
    n = noise(H, W, 240, 7, 4)
    a = a * (.8 + .4 * n[..., None])
    p = on_canvas(a)
    at = lambda sd, depth, h: (vx + sd * (.62 / depth), vy - h / depth)                                       # street wall in one point perspective
    for sd in (-1, 1):
        z = 1.05
        while z < 9:
            z2 = z * g.uniform(1.22, 1.42)
            h = g.uniform(.40, .62)
            c = blend('#0E1118', '#4A5058', min(1, (z - 1) / 8))
            p.poly([at(sd, z, h), at(sd, z2, h), at(sd, z2, -.24), at(sd, z, -.24)], c)
            p.poly([at(sd, z, h + .03), at(sd, z2, h + .03), at(sd, z2, h), at(sd, z, h)], blend(c, '#0A0C12', .4))
            for f in range(4):
                for i in range(3):
                    za, zb = z * (z2 / z) ** (.16 + i * .28), z * (z2 / z) ** (.30 + i * .28)
                    y0 = .10 + f * .105
                    p.poly([at(sd, za, y0 + .07), at(sd, zb, y0 + .07), at(sd, zb, y0), at(sd, za, y0)],
                            g.choice(['#E9B25A', '#C98A42']) if g.random() < .26 else blend(c, '#05070B', .5))
            za, zb = z * 1.05, z2 * .96
            p.poly([at(sd, za, .045), at(sd, zb, .045), at(sd, zb, -.17), at(sd, za, -.17)], g.choice(['#F2C36B', '#E0A24E', '#F6D893', '#7A5A34']))
            [p.line([at(sd, za * (zb / za) ** (i / 4), .045), at(sd, za * (zb / za) ** (i / 4), -.17)], '#17130F', .0035 / z) for i in range(5)]
            z = z2
    a = p.array(); lamps = [(sd * .40, z) for z in (1.12, 1.75, 2.8, 4.6, 7.5) for sd in (-1, 1)]
    for off, z in lamps[::-1]:
        x, y = vx + off / z, vy - .175 / z
        r = np.hypot(X - x, Y - y)
        a = a + (np.exp(-(r / (.085 / z ** .5)) ** 1.1) * .62)[..., None] * col('#F2C27A')
        a = lay(a, col('#FFF3CF'), smooth(.016 / z - r, 0, .003))
    p = on_canvas(a)
    [(p.line([(vx + o / z, vy - .155 / z), (vx + o / z, vy + .235 / z)], '#0B0C10', .012 / z),
            p.poly([(vx + o / z - .020 / z, vy - .190 / z), (vx + o / z + .020 / z, vy - .190 / z), (vx + o / z, vy - .215 / z)], '#0B0C10')) for o,
            z in lamps]
    a = p.array()
    top = a.copy()
    my = np.clip(((2 * (vy + .010) - Y) * W).astype(int), 0, H - 1)
    mx = np.clip((X * W + (noise(H, W, 26, 11, 3, .6, (3.5, .35)) - .5) * 60 * np.clip((Y - vy) * 6, 0, 1)).astype(int), 0, W - 1)
    ref = top[my, mx]
    ref = cv2.GaussianBlur(ref.astype(np.float32), (0, 0), sigmaX=1.5, sigmaY=11)
    wet = noise(H, W, 40, 12, 3, .6, (3, .4))
    ground = ref * (.50 + .35 * wet)[..., None] + col('#14171D') * .35
    floor = smooth(Y - (vy + .012), 0, .010)
    inside = smooth((Y - vy) * 2.62 + .012 - np.abs(X - vx), 0, .015)
    a = lay(a, ground, floor * np.maximum(inside, smooth(Y, .60, .64)))
    p = on_canvas(a)
    K = '#090A0E'
    for x, y, s, br in ((.425, .565, 1.0, 1), (.470, .560, .96, 0), (.645, .492, .62, 1), (.585, .455, .40, 1), (.740, .600, 1.15, 1)):
        p.brush([(x, y), (x, y - .055 * s), (x, y - .108 * s)], .040 * s, .022 * s, K, mid=.034 * s)
        p.disc(x, y - .122 * s, .0105 * s, K)
        br and (p.poly(spline([(x - .058 * s, y - .128 * s), (x - .030 * s, y - .160 * s), (x, y - .170 * s), (x + .030 * s, y - .160 * s),
                (x + .058 * s, y - .128 * s)], 6), K), p.line([(x, y - .165 * s), (x + .006 * s, y - .080 * s)], K, .003 * s))
        p.brush([(x, y + .002), (x + .004, y + .045 * s), (x, y + .09 * s)], .036 * s, .010 * s, '#0D0F14')
    x, y, s = .300, .535, 1.0
    p.ring(x, y - .030, .052, K, .006)
    [p.line([polar(x, y - .030, .050, q), polar(x, y - .030, .050, q + 180)], K, .0022) for q in range(0, 180, 30)]
    p.poly([(x - .045, y - .045), (x - .050, y - .155), (x + .010, y - .165), (x + .030, y - .100), (x + .062, y - .060), (x + .060, y - .045)], K)
    p.rect(x - .034, y - .135, x - .006, y - .100, '#C98A42')
    p.brush([(x - .058, y - .135), (x - .056, y - .178), (x - .054, y - .200)], .022, .012, K)
    p.disc(x - .053, y - .208, .008, K)
    p.rect(x - .061, y - .222, x - .045, y - .213, K)
    p.line([(x + .05, y - .058), (x + .165, y - .075)], K, .004)
    p.disc(x + .052, y - .075, .0045, '#FFE6A8')
    p.poly(spline([(x + .080, y - .085), (x + .120, y - .098), (x + .170, y - .096), (x + .190, y - .070), (x + .165, y - .052),
            (x + .100, y - .050)], 7, True), K)
    p.brush([(x + .170, y - .085), (x + .192, y - .122), (x + .205, y - .138)], .036, .018, K)
    p.brush([(x + .200, y - .138), (x + .228, y - .112)], .018, .010, K)
    [p.brush([(x + u, y - .06), (x + v, y - .030), (x + w_, y + .016)], .014, .006, K) for u, v,
            w_ in ((.095, .088, .094), (.108, .116, .108), (.162, .170, .160), (.174, .190, .184))]
    q = p.layer()
    [q.line([(u, v), (u - .010, v + .034)], int(g.uniform(50, 130)), .0014) for u, v in ((g.random(), g.uniform(0, .64)) for _ in range(520))]
    p.stamp(q, '#B9C2C9', .7)
    a = p.array() * (1 + (noise(H, W, 2.4, 9, 2) - .5)[..., None] * .22)
    a = cv2.resize(a.astype(np.float32), WIDE, interpolation=cv2.INTER_AREA) ** .92
    k = Page(*WIDE, 0, 4, 'L')
    k.rect(.060, .055, .940, .568, 255, .0016)
    k.text('Rain, St Martin’s Lane', .062, .596, .0200, 'IMFellItalic', 255, 'lm')
    k.text('21 / 84', .5, .596, .0160, 'IMFellItalic', 170)
    k.text('J. Farringdon', .938, .596, .0185, 'PinyonScript', 220, 'rm')
    base = printed(k, 66, tone='#EDE5CF', spots=5, plate=.040)
    x0, x1, y0, y1 = int(.062 * 512), int(.938 * 512), int(.057 * 512), int(.566 * 512)
    v = cv2.resize(a, (x1 - x0, int((x1 - x0) * .666)), interpolation=cv2.INTER_AREA)
    base[y0:y1, x0:x1] = v[-(y1 - y0) - 8:-8]
    return np.clip(base, 0, 1)


@art('antiquary', 'The Antiquary', 'print', TALL)
def _():
    S, y0 = .52, 24
    hd, hc = moved(lambda P: head(P, 1.35, .90, 1.0), (0, -.02, 3.02), S, y0, -10)
    at = lambda fn: moved(fn, (0, -.02, 3.02), S, y0, -10)[0]
    whisk = at(lambda P: np.min([cap(P, (s * .30, -.02, -.08), (s * .20, -.18, -.42), .06, .085) for s in (-1, 1)], 0) + .018 * shag(P, 30))
    hat = at(lambda P: join(drum(P, (0, .10, .68), .350, .36, .03), drum(P, (0, .09, .315), .56, .020, .02), .04))
    specs = at(lambda P: np.min([np.hypot(np.hypot(P[:, 0] - s * .125, P[:, 2] + .030) - .072, P[:, 1] + .40) - .010 for s in (-1, 1)] + [cap(P,
            (-.055, -.415, -.02), (.055, -.415, -.02), .009)], 0))
    coat = lambda P: join(join(cap(P, (-.31, .06, 2.46), (.31, .06, 2.46), .17), ell(P, (0, .02, 2.02), (.44, .35, .62)), .16),
            np.maximum(cap(P, (0, .06, 1.75), (0, .08, 1.00), .40, .52), P[:, 2] * -1 + 1.02), .14) + .012 * np.sin(P[:, 0] * 22 + P[:,
            2] * 2) * smooth(1.9 - P[:, 2], 0, .5)
    arms = lambda P: np.min([join(cap(P, (-.40, .02, 2.42), (-.60, -.08, 1.92), .125, .100), cap(P, (-.60, -.08, 1.92), (-.30, -.42, 1.72), .100,
            .080), .04), join(cap(P, (.40, .02, 2.42), (.62, -.02, 1.90), .125, .100), cap(P, (.62, -.02, 1.90), (.66, -.22, 1.42), .100, .078),
            .04)], 0)
    hands = lambda P: np.minimum(ell(P, (-.22, -.46, 1.70), (.095, .075, .060)), ell(P, (.665, -.255, 1.31), (.065, .070, .085)))
    legs = lambda P: np.min([cap(P, (s * .17, .06, 1.10), (s * .19, .04, .16), .155, .115) for s in (-1, 1)], 0)
    shoes = lambda P: np.min([join(ell(P, (s * .20, -.10, .055), (.095, .215, .075)), ell(P, (s * .20, .06, .08), (.090, .10, .085)),
            .03) for s in (-1, 1)], 0)
    waist = lambda P: ell(P, (0, -.155, 2.10), (.23, .21, .46))
    shirt = lambda P: join(ell(P, (0, -.22, 2.50), (.11, .085, .14)), drum(P, (0, .0, 2.66), .145, .055, .02), .03)
    book = moved(lambda P: box(P, (0, 0, 0), (.215, .055, .285), .015), (-.36, -.36, 1.88), 1, 12, 0)[0]
    page = moved(lambda P: box(P, (.012, 0, 0), (.212, .040, .275), .006), (-.36, -.36, 1.88), 1, 12, 0)[0]
    umb = lambda P: join(cap(P, (.68, -.30, 1.46), (.80, -.36, .10), .020, .012), cap(P, (.69, -.31, 1.24), (.785, -.35, .26), .075, .022),
            .02) + .006 * np.sin(np.arctan2(P[:, 1] + .33, P[:, 0] - .74) * 8)
    chain = lambda P: np.min([np.linalg.norm(P - np.array((-.15 + .30 * t, -.375 + .02 * abs(t - .5), 1.98 - .10 * math.sin(math.pi * t)),
            np.float32), axis=1) - .013 for t in np.linspace(0, 1, 15)], 0)
    parts = [(hd, hc(skin('#E2AE8C', '#C9604A', brow='#B9AE9E'))), (whisk, flat('#D2C9B8')), (hat, flat('#26242A')), (specs, flat('#C9A24A')),
            (coat, flat('#3A4238')), (arms, flat('#3F473C')), (hands, flat('#DDA888')), (legs, lambda Q,
            n: np.where((np.sin(Q[:, :1] * 95) > .6), col('#6E6858')[None], col('#A89E86')[None])), (shoes, flat('#1E1A18')),
            (waist, lambda Q, n: np.clip(col('#B08A4A')[None] * (1 + .25 * np.sin(Q[:, :1] * 80) * np.sin(Q[:, 2:3] * 80)), 0, 1)),
            (shirt, flat('#F1ECDF')), (book, flat('#8E2A22')), (page, flat('#EFE4C6')), (umb, flat('#23262E')), (chain, flat('#D9B25A'))]
    lit, cov = model(parts, TALL, (-1.55, 1.55, -.62, 4.03), (-.42, -.78, .46), .36, 9.0, .9)
    X, Y = canvas(TALL)
    H, W = X.shape
    a = np.ones((H, W, 3), np.float32) * col('#D9CBA4')
    a = a * (1 - .10 * noise(H, W, 300, 5, 3)[..., None])
    sh = np.exp(-((X - .60) / .22) ** 2 - ((Y - 1.302) / .020) ** 2) * .5
    a = a * (1 - sh[..., None])
    a = a * (1 - cov[..., None]) + np.clip(lit, 0, 1) ** .84 * cov[..., None]
    a = a * (1 + (noise(H, W, 2.6, 8, 2) - .5)[..., None] * .08)
    a = cv2.resize(a.astype(np.float32), TALL, interpolation=cv2.INTER_AREA)
    k = Page(*TALL, 0, 4, 'L')
    k.rect(.065, .065, .935, 1.350, 255, .0020)
    k.text('“The Antiquary”', .5, 1.395, .044, 'IMFellItalic', 255)
    k.text('MEN OF LETTERS, No. 84', .075, .044, .020, 'IMFellSC', 220, 'lm')
    k.text('A CHROMOLITHOGRAPH', .925, .044, .016, 'IMFellSC', 200, 'rm')
    base = printed(k, 67, plate=0)
    x0, x1, y0_, y1 = (int(v * 341) for v in (.068, .932, .068, 1.347))
    base[y0_:y1, x0:x1] = a[y0_:y1, x0:x1]
    return np.clip(base, 0, 1)


@art('moon', 'A Map of the Moon', 'engraving', TALL)
def _():
    p = Page(*TALL, 0, 4, 'L')
    H, W = p.im.size[1], p.im.size[0]
    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy, R = .5, .665, .395
    u, v = (X / p.k - cx) / R, (cy - Y / p.k) / R
    r = np.hypot(u, v)
    n = noise(H, W, 90, 5, 5, .6)
    tone = 1.0 - .14 * n - .22 * r ** 5
    for x, y, a, b in ((-.25, .50, .32, .28), (.28, .45, .19, .19), (.48, .13, .25, .20), (.80, .28, .10, .13), (.75, -.08, .14, .19),
            (.55, -.26, .10, .10), (-.22, -.35, .22, .18), (-.60, -.40, .12, .12), (-.70, .18, .24, .36), (-.02, .84, .46, .05),
            (.06, .04, .12, .09)):
        q = np.hypot((u - x) / a, (v - y) / b) + (n - .5) * .7
        tone -= .40 * smooth(1.05 - q, 0, .30)
    tone = np.clip(tone, .28, 1)
    g = stream('moon')
    holes = [(-.13, -.68, .060), (-.34, .17, .055), (-.61, .14, .034), (-.67, .40, .034), (-.05, -.16, .060), (-.04, -.28, .048), (.12, -.52, .055),
            (.38, -.42, .040), (-.15, .78, .050)]
    for _ in range(330):
        a, b = g.uniform(-1, 1), g.uniform(-1, .9)
        if a * a + b * b < .93 and g.random() < (.95 if b < -.35 or a > .55 else .25):
            holes.append((a, b, g.uniform(.008, .034) * (1.2 if b < -.4 else .8)))
    for a in range(0, 360, 24):
        d = np.abs((u + .13) * math.sin(math.radians(a + 7)) - (v + .68) * math.cos(math.radians(a + 7)))
        al = (u + .13) * math.cos(math.radians(a + 7)) + (v + .68) * math.sin(math.radians(a + 7))
        tone += .22 * np.exp(-(d / .016) ** 2) * smooth(al, .06, .12) * smooth(g.uniform(.5, 1.25) - al, 0, .4)
    for a, b, q in holes:
        x0, x1, y0, y1 = (int(t) for t in ((cx + (a - q * 1.5) * R) * p.k, (cx + (a + q * 1.5) * R) * p.k, (cy - (b + q * 1.5) * R) * p.k,
                (cy - (b - q * 1.5) * R) * p.k))
        s_ = np.s_[max(0, y0):y1 + 1, max(0, x0):x1 + 1]
        d = np.hypot(u[s_] - a, v[s_] - b) / q
        f = (u[s_] - a) / q
        tone[s_] += np.exp(-((d - 1) / .16) ** 2) * (.30 * -f) + smooth(1 - d, 0, .2) * f * .32 - .05 * (d < 1)
    disc_ = r < 1
    ink = engrave(np.clip(tone, 0, 1), 7.5, 38, cross=.5, seed=4) * disc_
    p.put(ink)
    [p.ring(cx, cy, R * q, 255, w) for q, w in ((1.0, .0024), (1.03, .0012), (1.085, .0024))]
    [p.line([polar(cx, cy, R * 1.03, a), polar(cx, cy, R * (1.085 if a % 10 == 0 else 1.055), a)], 255, .0012) for a in range(0, 360, 2)]
    for s_, a, b in (('Mare Imbrium', -.25, .50), ('Mare Serenitatis', .30, .46), ('Mare Tranquillitatis', .46, .13),
            ('Oceanus Procellarum', -.62, .02), ('Mare Nubium', -.22, -.38), ('Tycho', -.02, -.70), ('Copernicus', -.34, .27)):
        x, y = cx + a * R, cy - b * R
        p.stamp(_halo(p, x, y, p.width(s_, .021, 'IMFellItalic') / 2 + .008, .017), 0, .92, .002)
        p.text(s_, x, y, .021, 'IMFellItalic', 255)
    for i in range(5):
        x, y, q = .18 + i * .16, 1.215, .046
        p.disc(x, y, q, 230)
        (i != 0) and p.stamp(_phase(p, x, y, q, (0, -.45, .02, .5, 1.0)[i]), 0)
        p.ring(x, y, q, 255, .0018)
    p.text('SELENOGRAPHIA', .5, .115, .060, 'IMFellSC', 255, track=.008)
    p.text('or, A New Map of the MOON at the Full', .5, .175, .030, 'IMFellItalic', 255)
    p.text('The several Phases as seen from LONDON', .5, 1.300, .024, 'IMFellItalic', 255)
    p.text('December, 1762', .5, 1.338, .022, 'IMFellItalic', 255)
    p.rect(.055, .055, .945, 1.40, 255, .0024)
    p.rect(.065, .065, .935, 1.39, 255, .0010)
    return printed(p, 68, wash=lay(np.ones((H, W, 3), np.float32), [.90, .93, .92], disc_ * .8), plate=.022)


def _phase(p, x, y, r, k):
    """Lit part of a small moon; k runs from -1 (new) to 1 (full)."""
    s = p.layer()
    q = [polar(x, y, r, a) for a in range(-90, 91, 6)] + [(x - r * k * math.cos(math.radians(a)),
            y + r * math.sin(math.radians(a))) for a in range(90, -91, -6)]
    s.poly(q, 255)
    return s


# --------------------------------------------------------------------------
# letterpress and music
# --------------------------------------------------------------------------
def bill(p, rows, y, ink=255, width=.84, air=.0):
    """Set lines of a playbill: (text, face, size, justify, gap after). '--' rules a line."""
    for s, face, size, just, gap in rows:
        if s == '--': w = {0: .84, 1: .30}[just]; p.line([(.5 - w / 2, y), (.5 + w / 2, y)], ink, size); y += gap + air; continue
        y = p.block(s, .5, y, width, size, face, ink, 1.0, justify=bool(just)) + gap + air
    return y


@art('playbill', 'Theatre Royal, Drury Lane', 'playbill', TALL)
def _():
    p = Page(*TALL, 0, 4, 'L')
    bill(p, [('THEATRE ROYAL,', 'BodoniModa', .080, 0, .000), ('DRURY LANE', 'PlayfairSC', .128, 1, .006), ('--', '', .004, 0, .010),
            ('This present MONDAY, December 26, 1842', 'LibreCaslonItalic', .036, 1, .002),
            ('Her Majesty’s Servants will perform SHAKSPEARE’S Play of', 'LibreBaskerville', .024, 1, .008),
            ('THE TEMPEST', 'Limelight', .125, 1, .012),
             ('Prospero, Mr HARCOURT.   Ferdinand, Mr LISLE.   Caliban, Mr TWEMLOW', 'LibreBaskerville', .0225, 1, .003),
             ('Ariel, Miss FAIRBROTHER.    Miranda, Miss ELLEN VANE', 'LibreBaskerville', .0225, 1, .006), ('--', '', .002, 1, .008),
             ('After which, a favourite BALLET, called', 'LibreCaslonItalic', .028, 0, .002),
             ('THE LAMPLIGHTER’S DREAM', 'PlayfairSC', .060, 1, .010), ('--', '', .004, 0, .008),
             ('To conclude with an entirely new, grand, and comic', 'LibreBaskerville', .024, 0, .000), ('CHRISTMAS PANTOMIME', 'Rye', .072, 1, .002),
             ('with new Scenery, Machinery, Dresses and Decorations, entitled', 'LibreBaskerville', .021, 0, .004),
             ('HARLEQUIN', 'BodoniModa', .150, 1, -.004), ('AND THE MAN IN THE MOON', 'LibreBaskervilleB', .056, 1, .002),
             ('Or, THE FAIRY of the FROZEN FOUNTAIN', 'LibreCaslonItalic', .036, 1, .010),
             ('Harlequin, Mr BOLOGNA WREN.   Pantaloon, Mr GRUBB.   Clown, Mr PIPER', 'LibreBaskerville', .0205, 1, .003),
             ('Columbine, Miss ROSA CARR', 'LibreBaskerville', .0225, 0, .008), ('--', '', .004, 0, .010),
             ('Doors open at half-past SIX, the Performance to commence at SEVEN', 'LibreBaskerville', .0225, 1, .003),
             ('Boxes 5s.   Pit 3s.   Lower Gallery 2s.   Upper Gallery 1s.', 'LibreBaskervilleB', .030, 1, .006),
             ('VIVAT REGINA.   Printed in Brydges Street, Covent Garden', 'LibreCaslonItalic', .018, 0, 0)], .065, air=.0100)
    return printed(p, 71, tone='#E2D2A8', folds=(.5,), plate=0, spots=24)


@art('pantomime', 'Grand Christmas Fête', 'playbill', TALL)
def _():
    r, b = Page(*TALL, 0, 4, 'L'), Page(*TALL, 0, 4, 'L')
    r.block('ROYAL', .5, .070, .50, .085, 'Rye', 255)
    r.block('ALHAMBRA', .5, .145, .86, .160, 'Rye', 255)
    b.block('Leicester Square', .5, .300, .60, .060, 'LibreCaslonItalic', 255)
    b.rect(.04, .035, .96, 1.465, 255, .008)
    r.rect(.055, .050, .945, 1.450, 255, .003)
    r.disc(.5, .665, .235, 255)
    [r.brush([polar(.5, .665, .245, a), polar(.5, .665, .315 if a % 20 else .345, a)], .026, .006, 255, curved=False) for a in range(0, 360, 10)]
    f = b
    f.line([(.12, .885), (.88, .855)], 255, .005)
    f.brush([(.500, .862), (.496, .790), (.505, .720)], .022, .040, 255)
    f.brush([(.505, .725), (.560, .800), (.640, .770), (.700, .800)], .040, .012, 255)
    f.brush([(.500, .735), (.508, .675), (.505, .620)], .052, .062, 255)
    f.poly(spline([(.445, .735), (.400, .775), (.470, .765), (.505, .790), (.545, .765), (.610, .770), (.562, .735), (.505, .720)], 6, True), 255)
    f.disc(.503, .565, .030, 255)
    f.disc(.516, .533, .018, 255)
    f.brush([(.480, .625), (.400, .580), (.330, .525)], .024, .010, 255)
    f.brush([(.530, .625), (.610, .600), (.690, .560)], .024, .010, 255)
    f.line([(.690, .560), (.705, .505)], 255, .004)
    f.poly(spline([(.625, .505), (.660, .468), (.708, .455), (.756, .470), (.785, .508)], 6), 255)
    [r.star(x, y, .020, 255) for x, y in ((.20, .47), (.80, .40), (.18, .86), (.82, .90), (.13, .66), (.875, .66))]
    b.block('GRAND CHRISTMAS FÊTE', .5, 1.010, .86, .080, 'PlayfairSC', 255)
    r.block('MISS ZÉPHYRINE', .5, 1.090, .84, .100, 'Limelight', 255)
    b.block('Queen of the Silver Wire', .5, 1.200, .66, .058, 'LibreCaslonItalic', 255)
    b.block('EVERY EVENING AT EIGHT', .5, 1.275, .80, .056, 'ArimoB', 255)
    r.block('Stalls 5s.   Promenade 1s.', .5, 1.345, .66, .046, 'LibreBaskervilleB', 255)
    size = TALL
    paper = old_paper(size, 72, '#EADBB4', 20, (.5,), 0)
    k1, k2 = (cv2.resize(np.asarray(q.im).astype(np.float32) / 255, size, interpolation=cv2.INTER_AREA)[...,
            None] * (.86 + .14 * noise(512, 341, 5, s_, 2)[..., None]) for q, s_ in ((r, 1), (b, 2)))
    a = paper * (1 - k1 * .92) + paper * col('#C2321F') * k1 * .92
    a = a * (1 - k2 * .92) + a * col('#1F3266') * k2 * .92
    return np.clip(a, 0, 1)


def ornament(p, x, y, s, ink=255):
    """Woodcut headpiece: basket and scrolling leaves."""
    q = p.layer()
    for sd in (-1, 1):
        q.brush([(x, y + s * .10), (x + sd * s * .5, y - s * .10), (x + sd * s * .95, y + s * .06), (x + sd * s * 1.25, y - s * .06)], s * .035,
                s * .012, 255)
        for t, a, L in ((.20, -60, .22), (.38, 60, .24), (.56, -50, .24), (.74, 70, .22), (.92, -70, .22), (1.10, 50, .18)):
            q.leaf(x + sd * s * t, y + s * .02 * math.sin(t * 6), s * L, s * .10, a if sd > 0 else 180 - a, 255)
        q.disc(x + sd * s * 1.30, y - s * .06, s * .035, 255)
        q.line([(x + sd * s * (.95 + .13 * math.cos(b) * (1 - b / 9)), y + s * (.02 + .13 * math.sin(b) * (1 - b / 9))) for b in np.linspace(0, 8,
                40)], 255, s * .018)
    q.poly([(x - s * .20, y + s * .02), (x + s * .20, y + s * .02), (x + s * .13, y + s * .20), (x - s * .13, y + s * .20)], 255)
    [q.disc(x + s * .075 * k, y - s * (.05 + .05 * (k % 2)), s * .06, 255) for k in range(-2, 3)]
    p.stamp(q, ink)


@art('titlepage', 'Title Page: The Tempest', 'titlepage', TALL)
def _():
    k, r = Page(*TALL, 0, 4, 'L'), Page(*TALL, 0, 4, 'L')
    r.block('THE', .5, .105, .3, .052, 'IMFellSC', 255)
    r.block('TEMPEST', .5, .165, .74, .150, 'IMFellSC', 255)
    k.block('A COMEDY', .5, .325, .4, .046, 'IMFellSC', 255)
    k.line([(.15, .395), (.85, .395)], 255, .0022)
    k.block('As it hath been sundry times publikely acted\nby the Kings Majesties Servants', .5, .410, .72, .034, 'IMFellItalic', 255, 1.15)
    k.block('Written by', .5, .505, .3, .032, 'IMFellItalic', 255)
    r.block('WILLIAM SHAKE-SPEARE', .5, .550, .74, .062, 'IMFellSC', 255)
    k.line([(.15, .640), (.85, .640)], 255, .0022)
    from draw_covers import ship
    k.disc(.5, .850, .165, 255)
    k.disc(.5, .850, .157, 0)
    k.disc(.5, .850, .150, 255)
    k.disc(.5, .850, .146, 0)
    m = k.layer()
    m.disc(.5, .850, .145, 255)
    q = k.layer()
    ship(q, .5, .885, .21, 255, tilt=9)
    [q.line([(x / 40, .905 + i * .017 + .007 * math.sin(x * .9 + i * 2)) for x in range(41)], 255, .0030) for i in range(7)]
    [q.line([(.40 + i * .045, .735), (.385 + i * .045, .765), (.400 + i * .045, .762), (.38 + i * .045, .795)], 255, .0030) for i in (0, 4)]
    k.stamp(q, 255, inside=m)
    ornament(k, .5, 1.085, .22)
    k.line([(.15, 1.170), (.85, 1.170)], 255, .0022)
    r.block('LONDON', .5, 1.190, .4, .056, 'IMFellSC', 255, track=.01)
    k.block('Printed for the Company of Stationers, and are to be sold\nat the signe of the Lamp in St. Martins Lane', .5, 1.260, .72, .026,
            'IMFellItalic', 255, 1.2)
    k.block('1623', .5, 1.345, .2, .044, 'IMFellSC', 255)
    a = printed(k, 73, plate=0, spots=26)
    return printed_over(a, r, '#9A2A1C')


def printed_over(a, page, colour):
    """Second colour on a printed sheet."""
    k = cv2.resize(np.asarray(page.im).astype(np.float32) / 255, (page.w, page.h), interpolation=cv2.INTER_AREA)[..., None] * .93
    return np.clip(a * (1 - k) + a * col(colour) * 1.05 * k, 0, 1)


@art('survey', 'Title Page: A Survey of London', 'titlepage', TALL)
def _():
    k, r = Page(*TALL, 0, 4, 'L'), Page(*TALL, 0, 4, 'L')
    ornament(k, .5, .125, .24)
    k.block('A', .5, .185, .2, .050, 'IMFellSC', 255)
    r.block('SURVEY', .5, .235, .62, .120, 'IMFellSC', 255)
    k.block('OF THE CITIES OF', .5, .360, .46, .038, 'IMFellSC', 255)
    r.block('LONDON', .5, .405, .66, .125, 'IMFellSC', 255)
    k.block('AND', .5, .530, .2, .034, 'IMFellSC', 255)
    r.block('WESTMINSTER', .5, .568, .74, .085, 'IMFellSC', 255)
    k.block('Containing the Original, Antiquity, Increase, modern Estate\nand Government of those Cities;\nWith an Account of the Courts, Lanes and Alleys,\nthe Churches, Halls and Publick Lamps,\nand of the Booksellers dwelling there.', .5, .675, .76, .0285, 'IMFellItalic', 255, 1.22)
    k.line([(.14, .875), (.86, .875)], 255, .0022)
    k.disc(.5, 1.005, .105, 255)
    k.disc(.5, 1.005, .099, 0)
    [k.line([polar(.5, 1.005, .040, a), polar(.5, 1.005, .092, a)], 255, .003) for a in range(0, 360, 15)]
    k.disc(.5, 1.005, .046, 0)
    k.poly([(.480, 1.030), (.520, 1.030), (.532, .985), (.468, .985)], 255)
    k.poly([(.462, .985), (.538, .985), (.5, .962)], 255)
    k.rect(.4965, 1.03, .5035, 1.075, 255)
    k.disc(.5, 1.007, .010, 0)
    k.line([(.14, 1.130), (.86, 1.130)], 255, .0022)
    r.block('LONDON:', .5, 1.150, .34, .050, 'IMFellSC', 255)
    k.block('Printed for the Booksellers in St. Martins Lane\nand at the Lamp in Pater-noster-Row', .5, 1.215, .68, .0285, 'IMFellItalic', 255, 1.2)
    k.block('M DCC XX', .5, 1.300, .34, .044, 'IMFellSC', 255)
    [q.rect(.075, .055, .925, 1.400, 255, .0022) for q in (k,)]
    k.rect(.085, .065, .915, 1.390, 255, .0010)
    a = printed(k, 74, plate=0, spots=24)
    return printed_over(a, r, '#9A2A1C')


@art('music', 'Sonata for the Piano Forte', 'music', TALL)
def _():
    p = Page(*TALL, 0, 4, 'L')
    g = stream('music')
    p.block('SONATA', .5, .075, .5, .070, 'BodoniModa', 255)
    p.block('for the Piano Forte or Harpsichord', .5, .150, .6, .030, 'LibreCaslonItalic', 255)
    p.text('Allegro maestoso', .115, .222, .025, 'LibreCaslonItalic', 255, 'lm')
    p.text('Op. IX', .90, .222, .024, 'LibreCaslonItalic', 255, 'rm')
    s = .0088
    def treble(x, y):
        p.line(spline([(x + s * .2, y + s * 5.4), (x - s * .9, y + s * 5.2), (x - s * .3, y + s * 4.6), (x + s * .3, y + s * 5.6),
                (x + s * .15, y + s * 2.5), (x - s * .25, y - s * .4), (x + s * .5, y - s * 1.5), (x + s * .65, y - s * .1),
                (x - s * .9, y + s * 1.5), (x - s * 1.1, y + s * 3.0), (x + s * .2, y + s * 4.0), (x + s * 1.25, y + s * 3.0),
                (x + s * .5, y + s * 2.0), (x - s * .4, y + s * 2.7), (x, y + s * 3.4)], 8), 255, s * .26)
        p.disc(x - s * .6, y + s * 5.1, s * .35, 255)
    def bass(x, y):
        p.line(spline([(x - s * .7, y + s * 3.2), (x + s * .8, y + s * 2.2), (x + s * .9, y + s * .6), (x, y - s * .05), (x - s * .9, y + s * .6),
                (x - s * .6, y + s * 1.2)], 8), 255, s * .30)
        p.disc(x - s * .55, y + s * 1.0, s * .38, 255)
        p.disc(x + s * 1.55, y + s * .5, s * .20, 255)
        p.disc(x + s * 1.55, y + s * 1.5, s * .20, 255)
    def head_(x, y, open_=False):
        q = [(x + math.cos(a) * s * .62 * .94 - math.sin(a) * s * .40 * -.34,
                y + math.sin(a) * s * .42 - math.cos(a) * s * .24) for a in np.linspace(0, 6.283, 14)]
        p.poly(q, 255)
        open_ and p.disc(x, y, s * .30, 0, s * .18)
    for sysn in range(6):
        y0 = .260 + sysn * .190; x0, x1 = .085, .925
        for st in (0, 1):
            y = y0 + st * s * 8.2
            [p.line([(x0, y + i * s), (x1, y + i * s)], 210, .0010) for i in range(5)]
            (bass if st else treble)(x0 + .028, y)
            p.text('b', x0 + .050, y + s * (1.7 if not st else 2.7), s * 2.4, 'LibreCaslonItalic', 255)
            (sysn == 0) and [p.text(c, x0 + .072, y + s * q, s * 2.5, 'BodoniModa', 255) for c, q in (('3', 1.0), ('4', 3.0))]
        yb = y0 + s * 12.2
        [p.line([(x, y0), (x, yb)], 230, .0016) for x in (x0, x1)]
        p.line(spline([(x0 - .008, y0), (x0 - .018, (y0 + yb) / 2 - s * 1.5), (x0 - .026, (y0 + yb) / 2), (x0 - .018, (y0 + yb) / 2 + s * 1.5),
                (x0 - .008, yb)], 8), 255, .0045)
        xs = x0 + (.095 if sysn == 0 else .070)
        bw = (x1 - xs) / 4
        for bar in range(4):
            bx = xs + bar * bw; (bar < 3) and p.line([(bx + bw, y0), (bx + bw, yb)], 230, .0014)
            for st in (0, 1):
                y = y0 + st * s * 8.2
                pat = g.choice(['6', '6', '222', '321', '12']) if not st else g.choice(['3', '6', '1', '21'])
                step = g.randint(1, 7)
                x = bx + .016
                w = (bw - .022) / 6
                nts = []
                for ch in pat:
                    n = int(ch); run = 1 if pat in ('6', '222') else 0; grp = []
                    for i in range(n if run or n == 6 else 1):
                        step = max(-2, min(9, step + g.choice([-2, -1, -1, 1, 1, 2, 3, -3])))
                        grp.append((x, y + s * (4 - step * .5), step))
                        x += w if (run or n == 6) else w * n
                    nts.append((grp, n))
                for grp, n in nts:
                    up = np.mean([q[2] for q in grp]) < 4
                    beam = len(grp) > 1
                    e = (min if up else max)(q[1] for q in grp) + (-s * 3.2 if up else s * 3.2)
                    for a, b, q in grp:
                        head_(a, b, n >= 2 and not beam and pat not in ('6', '222'))
                        sx = a + (s * .58 if up else -s * .58)
                        p.line([(sx, b), (sx, e if beam else b + (-s * 3.3 if up else s * 3.3))], 255, .0014)
                        [p.line([(a - s, y + s * (4 - k * .5)), (a + s, y + s * (4 - k * .5))], 220, .0010) for k in range(-2, q - 1 if q < 0 else 0,
                                2) if k >= q and q < 0]
                        (q > 8) and p.line([(a - s, y - s), (a + s, y - s)], 220, .0010)
                    if beam:
                        o = s * .58 if up else -s * .58
                        [p.poly([(grp[0][0] + o, e + d), (grp[-1][0] + o, e + d), (grp[-1][0] + o, e + d + s * .5), (grp[0][0] + o, e + d + s * .5)],
                                255) for d in ((0, s * .75 * (1 if up else -1)) if len(grp) == 6 else (0,))]
        (sysn % 2 == 0) and p.text(g.choice(['p', 'f', 'cresc.', 'dolce', 'sf']), xs + bw * g.uniform(.2, 2.5), y0 + s * 6.1, s * 2.6,
                'LibreCaslonItalic', 255)
    p.text('Engraved and sold at the Musick Shop in Cecil Court, St Martin’s Lane', .5, 1.425, .0175, 'LibreCaslonItalic', 255)
    return printed(p, 75, tone='#EFE6CC', plate=.030, spots=10)


# --------------------------------------------------------------------------
def main():
    """Pack 24 upright pictures in four rows of six and 12 wide ones in three rows of four."""
    sheet = np.zeros((SHEET[1], SHEET[0], 3), np.float32); index = []; tall = wide = 0
    for a in ART:
        if a['size'] == TALL: x, y = int(round(tall % 6 * SHEET[0] / 6)), tall // 6 * 512; tall += 1
        else: x, y = wide % 4 * 512, 2048 + wide // 4 * 341; wide += 1
        w, h = a['size']
        sheet[y:y + h, x:x + w] = a['draw']()
        index.append(dict(key=a['key'], title=a['title'], kind=a['kind'], rect=[x, y, x + w, y + h]))
    save_sheet('artworks.jpg', sheet, 91); save_index('artworks.json', dict(size=SHEET, pictures=index))


if __name__ == '__main__':
    main()
