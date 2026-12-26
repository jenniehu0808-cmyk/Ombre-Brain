"""The ground: asphalt, the trench seam, pavement lights, covers, puddles.

Section, slabs, covers and patches follow the street survey (ten calibrated
photographs, 2005 to 2024, and two Street View panoramas). There is no kerb
and no crown: the court is a shallow V that drains to an old trench repair
down the middle.

Puddles are not painted. The paving relief is built, then a priority-flood
fill works out where the rain would actually stand.
"""
import heapq
import math
import os

import bpy
import numpy as np
from mathutils import Vector as V3

from . import layout as L
from . import mats as M
from . import textures as TX
from .core import Mesh, R, S, T, arc, coll, rng

RES = .025
X0, X1, Y0, Y1 = -47.0, 45.0, -3.6, 3.6
SLAB_N, SLAB_S = 1.02, .98              # depth of the slab strips along each front
TRENCH = (-.06, .15)                    # the repair strip, lowest line of the court
SECTION = ((-3.17, .035), (-2.11, .025), (-1.05, .013), (TRENCH[0], .0), (TRENCH[1], .0), (1.06, .014), (2.11, .042), (3.17, .085))
GULLY = L.from_map(-8.95, 2.35)
LENS_ROWS, LENS = 5, .16

# (x, y, half-length, half-width, depth): places that hold water. The first is
# the pothole seen full in every view from 2018 to July 2026.
HOLLOWS = [
    (*L.from_map(6.68, 3.17), .47, .18, .030), (*L.from_map(.09, 2.79), .28, .14, .010), (*L.from_map(-14.6, 2.2), .75, .45, .008), (15.4, -.45, .6, .4, .008),
    # after an hour of steady rain the shallow dishes fill too
    (-6.1, -.36, 1.55, .70, .0165), (-3.6, .42, .85, .45, .0100), (-1.6, -.62, .80, .42, .0090), (-11.7, -.22, 1.45, .74, .0165), (-9.0, .95, .70, .36, .0085), (-15.9, .55, .9, .45, .0085),
    (2.6, -.52, 1.0, .46, .0095), (9.1, .25, 1.15, .58, .0140), (12.0, -.85, .9, .45, .0085), (18.6, -.30, 1.0, .5, .0095), (22.6, .35, .9, .45, .0085),
    (-20.8, -.40, 1.2, .55, .0100), (-26.0, .50, .9, .45, .0085), (25.8, -.35, 1.1, .55, .0095), (31.0, .3, 1.1, .5, .0095), (-33.5, -.2, 1.3, .6, .0100),
]

# cast slabs whose extents were measured, (shop, x0, x1), and their lens fields
SLABS = {4: ((15.63, 17.79), (17.91, 20.2)), 6: ((11.16, 15.45),), 8: ((7.26, 11.07),), 10: ((2.49, 4.74), (4.74, 6.90)), 12: ((-1.72, .39), (.39, 2.39)), 14: ((-5.87, -2.09),), 16: ((-10.4, -6.15),),
         17: ((-6.64, -3.24),), 15: ((-2.74, .48),), 13: ((1.09, 4.61),), 11: ((4.76, 6.31), (6.31, 8.36)), 9: ((8.55, 11.9),), 7: ((12.71, 15.89),), 5: ((16.5, 19.83),)}
CORNER_SLABS = {'N': ((24.62, 27.90), (28.25, 31.70), (32.05, 35.45)), 'S': ((27.95, 30.95), (31.30, 34.25), (34.60, 37.25), (-39.25, -35.55), (-35.20, -31.60), (-31.25, -27.70))}
FIELDS = {5: ((16.81, 18.17), (18.51, 19.51)), 13: ((1.31, 2.61), (3.11, 4.11)), 15: ((-2.19, -1.39), (-1.29, .16)), 17: ((-6.39, -5.44), (-5.09, -3.59)), 6: ((11.54, 13.01), (13.33, 15.17)), 4: ((15.89, 17.61), (17.96, 19.81))}


def _relief():
    W = int(round((X1 - X0) / RES)); H = int(round((Y1 - Y0) / RES))
    x = (np.arange(W) + .5) * RES + X0; y = (np.arange(H) + .5) * RES + Y0
    X, Y = np.meshgrid(x, y)

    def fb(beta, seed, size, lo=2, hi=None):
        n = 1024
        a = TX._fbm(n, beta, seed, lo=lo, hi=hi) - .5
        return a[((Y - Y0) / size * n).astype(int) % n, ((X - X0) / size * n).astype(int) % n]
    h = np.interp(Y, [p[0] for p in SECTION], [p[1] for p in SECTION])
    h += .0110 * fb(2.1, 3, 15, 2, 30) + .0080 * fb(1.8, 8, 5.5, 2, 40) + .0030 * fb(1.4, 9, 2.3, 2, 40)
    mid = .5 * (TRENCH[0] + TRENCH[1])
    h -= .0050 * np.exp(-((Y - mid) / .115) ** 4)            # the strip has sunk a little
    for cx, cy, a, b, d in HOLLOWS:
        rr = ((X - cx) / a) ** 2 + ((Y - cy) / b) ** 2 + .55 * fb(1.7, 17, 3.1, 2, 30)
        h -= d * np.exp(-rr * 1.1)
    for e in (L.FACE - SLAB_N, -(L.FACE - SLAB_S)):           # bitumen joints along the slabs
        h -= .0030 * np.exp(-((Y - e) / .022) ** 2)
    return X, Y, h


def water():
    """(depth image array HxWx4 float32, surface height array)."""
    f = os.path.join(TX.CACHE, 'court_water_v7.npz')
    if os.path.exists(f):
        z = np.load(f); return z['img'], z['h']
    X, Y, h = _relief()
    H, W = h.shape
    seeds = [(i, j) for i in range(H) for j in (0, W - 1)]
    for gx, gy in (GULLY, (-37.5, 0.0), (37.0, 0.0)):
        j = int((gx - X0) / RES); i = int((gy - Y0) / RES)
        h[i - 4:i + 4, j - 4:j + 4] -= .02
        seeds.append((i, j))
    hl = h.tolist(); F = [[0.0] * W for _ in range(H)]; done = [[False] * W for _ in range(H)]
    Q = []
    for i, j in seeds:
        Q.append((hl[i][j], i, j)); done[i][j] = True; F[i][j] = hl[i][j]
    heapq.heapify(Q)
    push, pop = heapq.heappush, heapq.heappop
    while Q:
        z, i, j = pop(Q)
        for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= a < H and 0 <= b < W and not done[a][b]:
                done[a][b] = True
                q = hl[a][b]
                q = z if q < z else q
                F[a][b] = q; push(Q, (q, a, b))
    d = np.array(F) - h
    # soften the shoreline: dry ground reads slightly negative near water
    k = np.array([1, 4, 6, 4, 1], float); k /= k.sum()
    s = np.where(d > .0004, d, -.0028)
    for _ in range(2):
        s = np.apply_along_axis(lambda v: np.convolve(v, k, 'same'), 0, s)
        s = np.apply_along_axis(lambda v: np.convolve(v, k, 'same'), 1, s)
    img = np.zeros((H, W, 4), np.float32); img[..., 3] = 1
    img[..., 0] = s - .0004
    img[..., 1] = np.clip(d, 0, 1)
    img[..., 2] = np.array(F)
    os.makedirs(TX.CACHE, exist_ok=True)
    np.savez_compressed(f, img=img, h=np.array(F, dtype=np.float32))
    return img, np.array(F, dtype=np.float32)


def puddle_image():
    im = bpy.data.images.get('court water depth')
    if im: return im
    a = water()[0].copy()
    a[..., 0] = (a[..., 0] - TX.DEPTH0) / (TX.DEPTH1 - TX.DEPTH0); a[..., 1:3] = 0
    return TX.image_from_array('court water depth', a)


def z_at(x, y, _c={}):
    """Height of the wet surface at a court position."""
    if 'h' not in _c: _c['h'] = water()[1]
    h = _c['h']
    i = min(max(int((y - Y0) / RES), 0), h.shape[0] - 1); j = min(max(int((x - X0) / RES), 0), h.shape[1] - 1)
    return float(h[i, j])


# --------------------------------------------------------------------------
def _strip(b, x0, x1, y0, y1, mat, dx=.10, dy=.10, dz=0.0):
    """Ground sheet that follows the wet surface."""
    nx = max(1, int(round((x1 - x0) / dx))); ny = max(1, int(round((y1 - y0) / dy)))
    xs = [x0 + (x1 - x0) * i / nx for i in range(nx + 1)]; ys = [y0 + (y1 - y0) * j / ny for j in range(ny + 1)]
    v = [(x, y, z_at(x, y) + dz) for y in ys for x in xs]
    n1 = nx + 1
    b.add(v, [(j * n1 + i, j * n1 + i + 1, (j + 1) * n1 + i + 1, (j + 1) * n1 + i) for j in range(ny) for i in range(nx)], mat, smooth=True)


def lens(b, x, y, z, w, d, h, mat, r):
    """One worn glass prism: a low truncated pyramid, corners knocked off."""
    j = lambda q: q * (1 + r.uniform(-.06, .06))
    w, d, h = j(w) * .5, j(d) * .5, j(h)
    t = .72 + r.uniform(-.04, .04)
    tx, ty = r.gauss(0, .0021), r.gauss(0, .0021)                 # each sits at its own slight angle and catches its own glint
    c = .22
    ring = [(-1 + c, -1), (1 - c, -1), (1, -1 + c), (1, 1 - c), (1 - c, 1), (-1 + c, 1), (-1, 1 - c), (-1, -1 + c)]
    v = [(x + a * w, y + e * d, z - .004) for a, e in ring] + [(x + a * w * t, y + e * d * t, z + h + a * tx + e * ty) for a, e in ring]
    F = [(i, (i + 1) % 8, 8 + (i + 1) % 8, 8 + i) for i in range(8)] + [tuple(range(8, 16))]
    b.add(v, F, mat)


def pavement_lights(b, side, x0, x1, r, kind='A', filled=0.0, vents=False):
    """A square grid of glass lenses set in a cast slab: calm, nearly complete, every
    lens with a pale rim. Iron vents only where the survey found them."""
    s = 1 if side == 'N' else -1
    glass = M.prism_glass(); dark = M.prism_glass(name='Pavement prism, silted', col='#6B6753'); rim = M.prism_glass(name='Pavement prism, new', col='#C9D2BE'); pale = M.stone('Lens rim, pale', '#B9B5A5', '#837E6E', .5, 2.0)
    px, py, w, d, y0, rows = dict(A=(LENS, LENS, .092, .092, .15, LENS_ROWS), B=(.125, .092, .111, .080, .06, 10), C=(.143, .143, .098, .098, .15, 5))[kind]
    n = max(1, int((x1 - x0) / px))
    ox = x0 + ((x1 - x0) - (n - 1) * px) / 2
    vent = r.randint(2, max(3, n - 4)) if vents else None
    iron = M.iron('Pierced iron vent', col='#1C1A18', rough=.5)
    for j in range(rows):
        for i in range(n):
            x = ox + i * px + r.uniform(-.006, .006); y = s * (L.FACE - y0 - j * py + r.uniform(-.005, .005))
            if vent is not None and vent <= i < vent + 3 and j >= rows - 2:
                b.box(x - px * .46, x + px * .46, y - py * .46, y + py * .46, z_at(x, y) - .004, z_at(x, y) + .002, iron); continue
            if r.random() < filled: continue
            hw, hd, zz = w / 2 - .003, d / 2 - .003, z_at(x, y) + .0011; e = .010
            b.add([(x + q * (hw + o), y + t * (hd + o), zz) for o in (0, e) for q, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))], [(4 + k, 4 + (k + 1) % 4, (k + 1) % 4, k) for k in range(4)], pale)
            lens(b, x, y, z_at(x, y) + .0004, w, d, .0045, r.choices([glass, dark, rim], [40, 1.2, 4 if kind == 'B' else 1])[0], r)


def _seat(x, y, rx, ry):
    """Matrix that lays a cover on the sloping road, resting on the highest points round its rim."""
    sx, sy = (z_at(x + rx, y) - z_at(x - rx, y)) / (2 * rx), (z_at(x, y + ry) - z_at(x, y - ry)) / (2 * ry)
    up = max(z_at(x + rx * i / 3, y + ry * j / 3) - sx * rx * i / 3 - sy * ry * j / 3 for i in range(-3, 4) for j in range(-3, 4))
    return T(x, y, up + .0012) @ R('Y', -math.degrees(math.atan(sx))) @ R('X', math.degrees(math.atan(sy)))


def _apron(b, m, outline, top, mat, reach=.085):
    """Asphalt dressed up to the rim of a cover: however the road falls away, no edge stands proud of it.
    outline: points and outward directions in the frame of the cover, (u, v, du, dv)."""
    r = rng('apron', round(m.translation.x, 2), round(m.translation.y, 2)); n = len(outline); v = []
    for t in (0.0, .35, .7, 1.0):
        for u, w, du, dw in outline:
            a = m @ V3((u - du * .004, w - dw * .004, top)); k = reach * t * (1 if t < .5 else r.uniform(.85, 1.2)); q = m @ V3((u + du * k, w + dw * k, 0))
            f = t * t * (3 - 2 * t); v.append((q.x if t else a.x, q.y if t else a.y, a.z * (1 - f) + (z_at(q.x, q.y) + .0007) * f))
    b.add(v, [(j * n + k, (j + 1) * n + k, (j + 1) * n + (k + 1) % n, j * n + (k + 1) % n) for j in range(3) for k in range(n)], mat, smooth=True)


def _round(rad, n=40): return [(rad * math.cos(a), rad * math.sin(a), math.cos(a), math.sin(a)) for a in [2 * math.pi * k / n for k in range(n)]]


def _oblong(hx, hy, n=9):
    """Outline of a rectangle, corners included, with diagonal directions at the corners."""
    e = [(-1 + 2 * k / n) for k in range(n)]; q = .7071
    side = lambda k: q if k == 0 else 0.0
    return ([(hx, hy * t, 1 - side(k) * .4142 if k == 0 else 1, -side(k)) for k, t in enumerate(e)] + [(-hx * t, hy, side(k), 1 - side(k) * .4142 if k == 0 else 1) for k, t in enumerate(e)]
            + [(-hx, -hy * t, -(1 - side(k) * .4142 if k == 0 else 1), side(k)) for k, t in enumerate(e)] + [(hx * t, -hy, -side(k), -(1 - side(k) * .4142 if k == 0 else 1)) for k, t in enumerate(e)])


def cover_round(b, x, y, rad, iron, inlay=None, ribs=True, bed=None):
    m = _seat(x, y, rad, rad)
    if bed: _apron(b, m, _round(rad + .03), .0014, bed)
    b.lathe([(rad + .03, -.004), (rad + .03, .002), (rad + .004, .0025), (rad + .002, -.003)], iron, m, seg=48, cap=False)
    b.lathe([(rad, -.004), (rad, .0015), (rad * .93, .0028), (rad * .90, .0008)], iron, m, seg=48, cap=False)
    b.lathe([(rad * .90, -.01), (rad * .90, .0008), (0, .0008)], inlay or iron, m, seg=48)
    if ribs:
        for rr in (.72, .50, .28):
            n = int(rr * 26)
            for k in range(n):
                a = 2 * math.pi * k / n
                b.box(-.011, .011, -.022, .022, 0, .0034, iron, m @ T(rad * rr * math.cos(a), rad * rr * math.sin(a), 0) @ R('Z', math.degrees(a)))


def cover_rect(b, x, y, lx, ly, iron, infill, ang=0.0, studs=True, bed=None):
    m = _seat(x, y, lx / 2, ly / 2) @ R('Z', ang)
    f = .035
    if bed: _apron(b, m, _oblong(lx / 2 + f, ly / 2 + f), .0014, bed)
    for a0, a1, c0, c1 in ((-lx / 2 - f, lx / 2 + f, -ly / 2 - f, -ly / 2), (-lx / 2 - f, lx / 2 + f, ly / 2, ly / 2 + f),
                           (-lx / 2 - f, -lx / 2, -ly / 2, ly / 2), (lx / 2, lx / 2 + f, -ly / 2, ly / 2)):
        b.bevel_box(a0, a1, c0, c1, -.01, .0022, iron, .0015, m)
    b.box(-lx / 2 + .006, lx / 2 - .006, -ly / 2 + .006, ly / 2 - .006, -.01, .0004, infill, m)
    if studs:
        for sx in (-1, 1):
            for sy in (-1, 1):
                b.box(sx * (lx / 2 - .06) - .02, sx * (lx / 2 - .06) + .02, sy * (ly / 2 - .05) - .012, sy * (ly / 2 - .05) + .012, 0, .0026, iron, m)


def _patch(b, x, y, lx, ly, mat, r, dz=.0012, n=22, seam=None):
    """Irregular flush patch that follows the paving, sealed round the edge if seam is given."""
    pts = []
    for k in range(n):
        a = 2 * math.pi * k / n; c, q = math.cos(a), math.sin(a)
        f = 1 / max(abs(c), abs(q)) ** .72 * r.uniform(.90, 1.05)
        pts.append((x + lx / 2 * c * f, y + ly / 2 * q * f))
    b.add([(x, y, z_at(x, y) + dz)] + [(p, q, z_at(p, q) + dz) for p, q in pts], [(0, k + 1, (k + 1) % n + 1) for k in range(n)], mat, smooth=True)
    if seam:
        g = [(x + (p - x) * (1 + .024 / max(.05, abs(math.hypot(p - x, q - y)))), y + (q - y) * (1 + .024 / max(.05, abs(math.hypot(p - x, q - y))))) for p, q in pts]
        b.add([(p, q, z_at(p, q) + dz + .0009) for p, q in pts] + [(p, q, z_at(p, q) + dz + .0003) for p, q in g], [(k, n + k, n + (k + 1) % n, (k + 1) % n) for k in range(n)], seam, smooth=True)


def build():
    """Everything underfoot inside the court."""
    C = coll('STREET')
    im = puddle_image(); win = (X0, Y0, X1 - X0, Y1 - Y0); r = rng('street')
    north = M.ground('Asphalt, north half', '#5B5A57', im, win, micro=1.0, film_rough=.16)
    south = M.ground('Asphalt, south half', '#504F4D', im, win, micro=.8, film_rough=.11)
    trench = M.ground('Asphalt, trench repair', '#5F5F5B', im, win, micro=.45, film_rough=.10, agg_scale=1.6, darken=.25)
    slab = M.ground('Pavement-light concrete', '#897D6B', im, win, micro=.55, film_rough=.08, agg_scale=1.35, darken=.34)
    grid = M.ground('Pavement-light iron', '#3A3B3C', im, win, micro=.25, film_rough=.12, spots=False)
    mortar = M.ground('Mortar fillet', '#959584', im, win, micro=.35, film_rough=.18, agg_scale=1.9, spots=False, darken=.5)
    bitumen = M.ground('Bitumen joint', '#2A2A26', im, win, micro=.3, film_rough=.10, spots=False, darken=.5)
    iron = M.iron('Cast iron, street', col='#3A3836', rough=.42)
    en, es = L.FACE - SLAB_N, -(L.FACE - SLAB_S)

    b = Mesh('Carriageway')
    _strip(b, X0, X1, es, TRENCH[0], south)
    _strip(b, X0, X1, TRENCH[0], TRENCH[1], trench, dy=.05)
    _strip(b, X0, X1, TRENCH[1], en, north)
    b.to_object(C, auto_smooth=None)

    # cast slabs shop by shop, plain asphalt bands under the piers
    p = Mesh('Slab strips'); q = Mesh('Pavement lights')
    for side, e, s in (('N', en, 1), ('S', es, -1)):
        lo, hi = (e, L.FACE + 1.25) if s > 0 else (-L.FACE - 1.25, e)
        base = north if s > 0 else south
        cur = X0
        spans = []
        for bay in L.BAYS:
            if bay['side'] == side:
                spans += [(a, c, bay['no'], len(SLABS.get(bay['no'], (1,)))) for a, c in SLABS.get(bay['no'], ((bay['x0'] + .20, bay['x1'] - .20),))]
        spans += [(a, c, 0, 1) for a, c in CORNER_SLABS[side]]                       # the grids run on past the corner shops, except the burger bar
        for a, c, no, k in sorted(spans):
            a = max(a, cur)
            if a - cur > .02: _strip(p, cur, a, lo, hi, base)
            _strip(p, a, c, lo, hi, grid if no == 8 else slab)
            j0, j1 = (e - .010, e + .012) if s > 0 else (e - .012, e + .010)
            _strip(p, a, c, j0, j1, bitumen, dy=.03, dz=.0008)
            for q0 in (a, c): _strip(p, q0 - .014, q0 + .014, lo, hi, bitumen, dx=.03, dz=.0008)      # and across the ends of the slab
            if no in (2, 4):                                       # the newest repair, July 2026
                _strip(p, a, c, e - .26, e - .01, mortar, dy=.06, dz=.0014)
            cur = c
            rr = rng('lens', no, round(a, 1))
            if no == 8: pavement_lights(q, side, a + .06, c - .06, rr, 'B')
            else:
                fld = [f for f in FIELDS.get(no, ()) if f[0] > a - .1 and f[1] < c + .1]
                if not fld:
                    m = (a + c) / 2; fld = [(a + .22, c - .22)] if c - a < 2.6 else [(a + .25, m - .18), (m + .18, c - .25)]
                for f0, f1 in fld: pavement_lights(q, side, f0, f1, rr, 'C' if no == 6 else 'A', filled=.7 if no == 13 else 0.0, vents=no in (10, 12) and f0 == fld[0][0])
        _strip(p, cur, X1, lo, hi, base)
    p.to_object(C, auto_smooth=None); q.to_object(C, auto_smooth=None)

    # patches and covers at their surveyed places
    c = Mesh('Covers and patches')
    smooth = M.ground('Asphalt, smooth patch', '#4B4A48', im, win, micro=.35, film_rough=.09, agg_scale=1.7)
    tar = M.ground('Bitumen patch', '#1D1D1C', im, win, micro=.5, film_rough=.10, spots=False)
    moss = M.ground('Lamp base patch', '#4A4A36', im, win, micro=1.0, film_rough=.25, spots=False)
    cement = M.ground('Cover infill, cement', '#8E8573', im, win, micro=.5, film_rough=.18, spots=False, darken=.5)
    pale = M.metal('Jubilee disc', '#C8C5BA', .30, .85)
    at = lambda mx, my: L.from_map(mx, my)
    _patch(c, *at(5.18, 3.10), 1.65, 1.0, smooth, r, seam=bitumen); _patch(c, *at(-7.27, 2.93), .57, .65, smooth, r, seam=bitumen); _patch(c, *at(-1.24, 2.65), .50, .45, tar, r); _patch(c, *at(18.51, 3.80), .35, .22, tar, r)
    _patch(c, 15.82, -.62, .65, .63, moss, r); _patch(c, *at(13.07, 3.93), .45, .42, cement, r); _patch(c, *at(-35.10, 1.02), .85, .45, smooth, r)
    # the pothole everybody knows: a ragged lip where the surface has broken away and the stone shows
    lip = M.ground('Asphalt, broken lip', '#A39C8A', im, win, micro=1.8, film_rough=.12, agg_scale=1.5, spots=False, darken=.55); hx, hy, ha, hb, _ = HOLLOWS[0]; ring = []
    for k in range(46):
        t = 2 * math.pi * k / 46; f = 1.16 + .13 * math.sin(3 * t + 1) + .08 * math.sin(7 * t) + r.uniform(-.05, .05); ring.append((hx + ha * f * math.cos(t), hy + hb * f * math.sin(t), r.uniform(.007, .021) * (1 + .5 * math.sin(2 * t))))
    b2 = [(px + w_ * math.cos(2 * math.pi * k / 46), py + w_ * math.sin(2 * math.pi * k / 46)) for k, (px, py, w_) in enumerate(ring)]
    c.add([(p, q, z_at(p, q) + .0006) for p, q, _ in ring] + [(p, q, z_at(p, q) + .0022) for p, q in b2], [(k, 46 + k, 46 + (k + 1) % 46, (k + 1) % 46) for k in range(46)], lip, smooth=True)
    x, y = at(3.46, 3.74); cover_round(c, x, y, .150, pale, pale, ribs=False, bed=smooth)
    crown = [(-.045, -.030), (.045, -.030), (.052, .022), (.026, -.002), (0, .034), (-.026, -.002), (-.052, .022)]
    c.prism_z([(x - v, y + u) for u, v in crown], z_at(x, y), z_at(x, y) + .0034, iron)
    x, y = at(-2.32, 2.74); cover_rect(c, x, y, .50, .70, iron, south, bed=smooth)
    x, y = at(-1.24, 2.65); cover_rect(c, x, y, .15, .15, iron, iron, studs=False, bed=tar)
    x, y = at(-3.99, 3.56); cover_round(c, x, y, .18, pale, cement, ribs=False, bed=smooth)
    x, y = at(10.48, 4.25); cover_round(c, x, y, .16, pale, pale, ribs=False, bed=smooth)
    x, y = at(14.68, 2.65); cover_rect(c, x, y, .55, .55, cement, cement, studs=False, bed=smooth); cover_round(c, x, y, .245, iron, cement, ribs=False); c.lathe([(.028, 0), (.026, .004), (0, .005)], iron, T(x, y, z_at(x, y)), seg=20)
    x, y = at(13.07, 3.93); cover_rect(c, x, y, .20, .20, iron, iron, ang=45, studs=False, bed=smooth)
    x, y = at(-38.55, .62); cover_round(c, x, y, .165, iron, bed=smooth)
    x, y = at(-36.0, -.19); cover_round(c, x, y, .150, pale, cement, ribs=False, bed=smooth)
    x, y = at(-32.38, -1.62); cover_rect(c, x, y, .72, .84, iron, iron, studs=False, bed=smooth)
    for k in range(14): c.box(x - .33, x + .33, y - .38 + k * .056, y - .36 + k * .056, z_at(x, y), z_at(x, y) + .006, iron)
    gx, gy = GULLY; z = z_at(gx, gy) - .003                      # the one drain
    c.bevel_box(gx - .12, gx + .12, gy - .11, gy + .11, z - .02, z + .002, iron, .002)
    for k in range(8): c.box(gx - .095, gx + .095, gy - .088 + k * .024, gy - .078 + k * .024, z, z + .006, iron)
    c.to_object(C)
    return C


def ends():
    """Wet carriageways and footways of the two streets at either end."""
    C = coll('STREET')
    road = M.ground('Road asphalt', '#3E3D3C', None, None, micro=1.0, film_rough=.18)
    flag = M.ground('York stone flags', '#8A8272', None, None, micro=.3, film_rough=.14, darken=.5)
    kerb = M.stone('Granite kerb', col='#8C8A86', dark='#4C4A48', rough=.45, scale=2.0)
    yellow = M.paint('#C9A227', name='Road paint, yellow', rough=.5, beads=.2)
    white = M.paint('#C9C7BE', name='Road paint, white', rough=.5, beads=.2)
    b = Mesh('End streets')
    # St Martin's Lane: footway, kerb, road, far footway
    for (xa, xb, z, m) in ((X1, 45.6, 0.0, flag), (45.75, 53.2, -.10, road), (53.35, 57.0, 0.0, flag)):
        b.quad((xa, -45, z), (xb, -45, z), (xb, 45, z), (xa, 45, z), m)
    b.quad((36.0, 3.3, -.002), (X1, 3.3, -.002), (X1, 45, -.002), (36.0, 45, -.002), flag)
    b.quad((36.0, -45, -.002), (X1, -45, -.002), (X1, -3.3, -.002), (36.0, -3.3, -.002), flag)
    b.bevel_box(45.6, 45.75, -45, 45, -.14, .004, kerb, .012); b.bevel_box(53.2, 53.35, -45, 45, -.14, .004, kerb, .012)
    for x in (46.02, 46.18):
        b.quad((x, -45, -.097), (x + .08, -45, -.097), (x + .08, 45, -.097), (x, 45, -.097), yellow)
    for k in range(-11, 12):
        b.quad((49.4, k * 4.0, -.097), (49.5, k * 4.0, -.097), (49.5, k * 4.0 + 2, -.097), (49.4, k * 4.0 + 2, -.097), white)
    # Charing Cross Road
    for (xa, xb, z, m) in ((-49.6, X0, 0.0, flag), (-64.5, -49.75, -.10, road), (-70.0, -64.65, 0.0, flag)):
        b.quad((xa, -55, z), (xb, -55, z), (xb, 55, z), (xa, 55, z), m)
    b.quad((X0, 3.3, -.002), (-39.0, 3.3, -.002), (-39.0, 55, -.002), (X0, 55, -.002), flag)
    b.quad((X0, -55, -.002), (-39.0, -55, -.002), (-39.0, -3.3, -.002), (X0, -3.3, -.002), flag)
    b.bevel_box(-49.75, -49.6, -55, 55, -.14, .004, kerb, .012); b.bevel_box(-64.65, -64.5, -55, 55, -.14, .004, kerb, .012)
    for x in (-50.1, -50.26):
        b.quad((x, -55, -.097), (x + .08, -55, -.097), (x + .08, 55, -.097), (x, 55, -.097), yellow)
    for k in range(-14, 14):
        b.quad((-57.2, k * 4.0, -.097), (-57.1, k * 4.0, -.097), (-57.1, k * 4.0 + 2, -.097), (-57.2, k * 4.0 + 2, -.097), white)
    b.to_object(C)
