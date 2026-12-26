"""Signs of the court: fascia lettering, hanging signs and their ironwork,
gilding on glass, plaques, one framed notice, alarm boxes and letter plates.

Everything is first drawn flat, in metres: u to the right, v up. `outline`
reads a small path language, `pen` draws a stroke with a broad nib, `Face`
takes the outlines of a font from Blender's own text curves. `fill` turns loops
into triangles, `relief` lifts them off the board with a hairline bevel, and a
4x4 matrix lays the (u, v, n) frame on a name board, a hanging board, a pane of
glass or a pier. n points out of the surface.

What is written where, in which letter and colour, is in data/signs.json, with
the hand-drawn alphabets and the artwork of the picture signs. Lines that the
photographs do not show clearly are brush marks, not guesses.
"""
import math
import os
import re

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

from . import layout as L
from . import mats as M
from .core import Mesh, R, T, bezier, coll, rng, spiral
from .rain import drips
from .shopfront import FLAT_Y, FY, RD, board, geom, pilaster

COL = 'SIGNS'
PROUD, BEVEL = .0026, .0006     # raised letters: height above the board, width of the bevel
FILM = .0004                    # one coat of paint; the colours of a picture are stacked in coats
TOL_FINE, TOL_SMALL = .0012, .006   # chord error of curves, as a share of the capital height ...
TOL = .00016                    # ... but never finer than this, in metres
FAIR = .004                     # how strongly drawn curves are faired
SPACE = .42                     # least gap between two words, in capital heights
PATCH = .11                     # large painted areas are divided this finely
SMEAR = .0032                   # steps in which a drop shade is dragged away from its letter

STAY_Z = {'S': 3.655, 'N': 3.715}   # where the upper stays are bolted to the consoles
BOLTS, BOLTS_WIDE = ((.5, .16), (.5, .84)), ((.12, .5), (.88, .5))   # on narrow plates, and on wide ones across the flutes
FANLIGHT = 2.405                # foot of the glass over the doors
FLAT_Z = 3.465                  # middle of the flat board over nos. 23 to 27
LIP = .042                      # rails on the doorway cheeks reach this far


_store = {}


def data():
    """Everything in data/signs.json, read once."""
    if not _store: _store.update(L.load('signs.json'))
    return _store


# --------------------------------------------------------------------------
# flat drawing
# --------------------------------------------------------------------------
def _curve(p, q, r, s, tol):
    """Cubic Bezier as chords, without its first point."""
    p, q, r, s = (np.asarray(k, float) for k in (p, q, r, s))
    bend = max(np.linalg.norm(p - 2 * q + r), np.linalg.norm(q - 2 * r + s))
    n = max(1, math.ceil(math.sqrt(.75 * bend / tol)))
    t = np.arange(1, n + 1)[:, None] / n
    return list((1 - t) ** 3 * p + 3 * (1 - t) ** 2 * t * q + 3 * (1 - t) * t * t * r + t ** 3 * s)


def _through(P, tol, closed=False):
    """A fair curve past the points, as if drawn with a French curve: it may miss
    them by a hair but keeps its bend changing evenly. Returned without the first point."""
    P = np.array(P, float)
    if len(P) == 2 and not closed:
        return [P[1]]
    Q = np.vstack([P, P[:1]]) if closed else P
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))])
    m = len(Q) - 1; per = 9; n = m * per + (0 if closed else 1)
    at = s[:-1] / s[-1] * n if closed else s / s[-1] * (n - 1)
    A = np.zeros((len(P), n))
    for i, q in enumerate(at[:len(P)]):
        k = min(int(q), n - 1 if closed else n - 2)
        A[i, k] += 1 - (q - k); A[i, (k + 1) % n] += q - k
    I = np.eye(n)
    D = np.roll(I, 3, 1) - 3 * np.roll(I, 2, 1) + 3 * np.roll(I, 1, 1) - I
    if not closed: D = D[:-3]
    W = np.ones(len(P))
    if not closed: W[[0, -1]] = 400
    X = np.linalg.solve(A.T @ (A * W[:, None]) + FAIR * per ** 5 * D.T @ D, A.T @ (P * W[:, None]))
    if closed: X = np.vstack([X, X[:1]])
    else: X[0], X[-1] = P[0], P[-1]
    keep = _thin(X, tol)
    return [X[i] for i in keep[1:len(keep) - 1 if closed else None]]


def _thin(X, tol):
    """Indices of the points needed to stay within tol of a dense line."""
    keep, i = [0], 0
    while i < len(X) - 1:
        j = i + 1
        while j + 1 < len(X) and j - i < 12:
            c = X[j + 1] - X[i]; q = X[i + 1:j + 1] - X[i]
            if np.abs(c[0] * q[:, 1] - c[1] * q[:, 0]).max() > tol * max(np.linalg.norm(c), 1e-12): break
            j += 1
        keep.append(j); i = j
    return keep


def simpler(q, tol):
    """A closed loop with fewer points."""
    return q[_thin(np.vstack([q, q[:1]]), tol)[:-1]]


def outline(path, tol=.001):
    """Read a path and return [(points, closed), ...].

    M x y            start                 L x y ...   straight lines
    S x y x y ...    smooth curve through the points, from where the pen is
    A cx cy rx ry a0 a1   elliptical arc, degrees, joined to what came before
    O x y x y ...    closed smooth loop    Z           close
    """
    out, pts = [], []
    for cmd, body in re.findall(r'([MLSAOZ])([^MLSAOZ]*)', path):
        v = [float(k) for k in re.findall(r'-?[\d.]+', body)]
        xy = [np.array(v[i:i + 2]) for i in range(0, len(v) - 1, 2)]
        if cmd == 'M':
            if len(pts) > 1: out.append((pts, False))
            pts = xy
        elif cmd == 'L':
            pts = pts + xy
        elif cmd == 'S':
            pts = pts + _through(pts[-1:] + xy, tol)
        elif cmd == 'A':
            cx, cy, rx, ry, a0, a1 = v
            n = max(2, math.ceil(math.radians(abs(a1 - a0)) / (2 * math.acos(max(0.0, 1 - tol / max(rx, ry))))))
            pts = pts + [np.array((cx + rx * math.cos(a), cy + ry * math.sin(a))) for a in np.radians(np.linspace(a0, a1, n + 1))]
        elif cmd == 'O':
            out.append((xy[:1] + _through(xy, tol, closed=True), True))
        elif cmd == 'Z':
            if np.linalg.norm(pts[0] - pts[-1]) < 1e-9: pts = pts[:-1]
            out.append((pts, True)); pts = []
    if len(pts) > 1: out.append((pts, False))
    return out


def area(q):
    """Signed area of a loop, positive if counter-clockwise."""
    a = np.asarray(q); b = np.roll(a, -1, 0)
    return float((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum()) / 2


def _normals(P, closed):
    """Unit tangents and left-hand normals along a line."""
    nxt = np.roll(P, -1, 0) if closed else np.vstack([P[1:], 2 * P[-1:] - P[-2:-1]])
    prv = np.roll(P, 1, 0) if closed else np.vstack([2 * P[:1] - P[1:2], P[:-1]])
    t = nxt - prv
    t /= np.maximum(np.linalg.norm(t, axis=1), 1e-12)[:, None]
    return t, np.stack([-t[:, 1], t[:, 0]], 1)


def pen(pts, broad, fine=None, angle=0.0, closed=False, ends=(1.0, 1.0), blunt=False):
    """Stroke of an elliptical nib, `broad` by `fine`, held at `angle` degrees.

    ends: width at the two tips as a share of the full stroke. blunt: cut the
    tips off square instead of letting the nib round them.
    """
    P = np.array([p for i, p in enumerate(pts) if i == 0 or np.linalg.norm(np.subtract(p, pts[i - 1])) > 1e-7])
    a, c = broad / 2, (broad if fine is None else fine) / 2
    U = np.array((math.cos(math.radians(angle)), math.sin(math.radians(angle)))); W = np.array((-U[1], U[0]))
    t, n = _normals(P, closed)

    def reach(d):
        """Point of the nib furthest out in direction d."""
        x, y = d @ U, d @ W
        return (a * a * x[..., None] * U + c * c * y[..., None] * W) / np.sqrt((a * x) ** 2 + (c * y) ** 2)[..., None]

    s = np.linspace(0, 1, len(P))
    swell = np.minimum(1, np.minimum(ends[0] + (1 - ends[0]) * s / .3, ends[1] + (1 - ends[1]) * (1 - s) / .3))[:, None]
    off = reach(n) * swell
    if closed:
        return [P - off, (P + off)[::-1]]
    tip = lambda i, sign: [] if blunt else [P[i] + swell[i] * reach(np.array(-sign * n[i] * math.cos(k) + sign * t[i] * math.sin(k))) for k in np.radians((45, 90, 135))]
    return [np.array(list(P - off) + tip(-1, 1) + list((P + off)[::-1]) + tip(0, -1))]


def winding(loops, P):
    """How often the loops go round each point."""
    w = np.zeros(len(P), int)
    x, y = P[:, None, 0], P[:, None, 1]
    for q in loops:
        a = np.asarray(q); b = np.roll(a, -1, 0)
        side = (b[:, 0] - a[:, 0]) * (y - a[:, 1]) - (x - a[:, 0]) * (b[:, 1] - a[:, 1])
        w += ((a[:, 1] <= y) & (b[:, 1] > y) & (side > 0)).sum(1) - ((a[:, 1] > y) & (b[:, 1] <= y) & (side < 0)).sum(1)
    return w


def divide(q, step=PATCH):
    """Put extra points on the long edges of a loop."""
    q = np.asarray(q, float); out = []
    for a, b in zip(q, np.roll(q, -1, 0)):
        n = max(1, math.ceil(np.linalg.norm(b - a) / step))
        out += [a + (b - a) * i / n for i in range(n)]
    return np.array(out)


def fill(loops, cut=(), within=()):
    """Triangulate what the loops wind round, without `cut` and only inside `within`.
    Overlapping strokes merge into one shape. Returns (points, triangles)."""
    if not len(loops): return np.zeros((0, 2)), np.zeros((0, 3), int)
    lo, hi = np.min([q.min(0) for q in map(np.asarray, loops)], 0), np.max([q.max(0) for q in map(np.asarray, loops)], 0)
    pts, edges = [], []
    if (hi - lo).max() > 2 * PATCH:                               # large areas get points inside, so that they can follow a warped board
        pts = [Vector((x, y)) for x in np.arange(lo[0] + PATCH * .47, hi[0], PATCH) for y in np.arange(lo[1] + PATCH * .53, hi[1], PATCH)]
        loops, cut, within = ([divide(q) for q in k] for k in (loops, cut, within))
    for q in (*loops, *cut, *within):
        k, n = len(pts), len(q)
        pts += [Vector((float(p[0]), float(p[1]))) for p in q]
        edges += [(k + i, k + (i + 1) % n) for i in range(n)]
    v, _, tris = delaunay_2d_cdt(pts, edges, [], 0, 1e-7)[:3]
    v = np.array([tuple(p) for p in v]); tris = np.array([t for t in tris if len(t) == 3], int).reshape(-1, 3)
    a, b, c = (v[tris[:, i]] for i in range(3))
    twice = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    c = (a + b + c) / 3
    keep = (winding(loops, c) > 0) & (twice > 1e-8 * np.ptp(v, axis=0).max() ** 2)
    if len(cut): keep &= winding(cut, c) == 0
    if len(within): keep &= winding(within, c) != 0
    return v, tris[keep]


def grow(loops, d):
    """Move every outline outwards by d (inwards if negative)."""
    out = []
    for q in loops:
        q = np.asarray(q, float)
        e = np.roll(q, -1, 0) - q
        n = np.stack([e[:, 1], -e[:, 0]], 1) / np.maximum(np.linalg.norm(e, axis=1), 1e-12)[:, None]
        m = np.roll(n, 1, 0)
        out.append(q + (n + m) * (d / np.maximum(1 + (n * m).sum(1), .35))[:, None])
    return out


def rim(tris):
    """Boundary loops of a triangulation, ink on the left."""
    e = dict.fromkeys((int(t[i]), int(t[(i + 1) % 3])) for t in tris for i in range(3))
    nxt = {}
    for a, b in e:
        if (b, a) not in e: nxt.setdefault(a, []).append(b)
    loops = []
    while nxt:
        a, q = next(iter(nxt)), []
        while a in nxt:
            q.append(a)
            b = nxt[a].pop()
            if not nxt[a]: del nxt[a]
            a = b
        if len(q) > 2: loops.append(q)
    return loops


def relief(b, shape, mat, m, top, bevel=0.0, foot=None, side=None):
    """Lay a flat shape at height `top`. With `foot`, close its sides down to that height."""
    v, tris = shape
    if not len(tris): return
    if foot is None:
        used = np.unique(tris); ix = {int(k): i for i, k in enumerate(used)}
        b.add([(*v[k], top) for k in used], [tuple(ix[int(k)] for k in t) for t in tris], mat, m)
        return
    loops = rim(tris); face = np.array(v); n = len(v)
    for q in loops: face[q] = grow([v[q]], -bevel)[0]
    b.add([(*p, top) for p in face] + [(*p, top - bevel) for p in v],
          [tuple(int(k) for k in t) for t in tris] + [(i, n + i, n + j, j) for q in loops for i, j in zip(q, q[1:] + q[:1])], mat, m)
    b.add([(*p, top - bevel) for p in v] + [(*p, foot) for p in v], [(i, n + i, n + j, j) for q in loops for i, j in zip(q, q[1:] + q[:1])], side or mat, m)


# --------------------------------------------------------------------------
# letters
# --------------------------------------------------------------------------
class Face:
    """One typeface at capital height 1: outlines, advance widths, side profiles.

    `name` is a font file in fonts/, or an alphabet drawn by hand in signs.json.
    """
    LINES = np.linspace(.03, .97, 17)
    _made = {}

    def __init__(self, name):
        self.name, self.got, self.edges = name, {}, {}
        a = data()['alphabets']
        self.drawn = a.get(name) and {**a.get(a[name].get('like'), {}), **a[name]}
        self.unit = 1.0
        if not self.drawn:
            cu = bpy.data.curves.new('lettering ' + name, 'FONT')
            cu.font = bpy.data.fonts.load(os.path.join(L.FONTS, name + '.ttf'), check_existing=True)
            self.ob = bpy.data.objects.new(cu.name, cu)
            q = np.vstack(self._trace('H', .01))
            self.unit, self.left, self.stems = 1 / q[:, 1].max(), q[:, 0].min(), len(self._trace('H', .01))

    @classmethod
    def get(cls, name):
        """The typeface of that name, loaded once."""
        if name not in cls._made: cls._made[name] = cls(name)
        return cls._made[name]

    @classmethod
    def forget(cls):
        """Drop the helper text objects and fonts; they are loaded again on demand."""
        for f in cls._made.values():
            if not f.drawn:
                cu = f.ob.data; font = cu.font
                bpy.data.objects.remove(f.ob); bpy.data.curves.remove(cu)
                if not font.users: bpy.data.fonts.remove(font)
        cls._made.clear()

    def _trace(self, text, tol):
        """Loops of a piece of text, in font units."""
        self.ob.data.body = text
        out = []
        for s in self.ob.to_curve(bpy.context.evaluated_depsgraph_get()).splines:
            P = s.bezier_points; q = []
            for i, p in enumerate(P):
                a = P[i - 1]
                straight = a.handle_right_type == 'VECTOR' and p.handle_left_type == 'VECTOR'
                q += [np.array(p.co[:2])] if straight else _curve(a.co[:2], a.handle_right[:2], p.handle_left[:2], p.co[:2], tol)
            out.append(np.array(q))
        self.ob.to_curve_clear()
        return out

    def __call__(self, ch, tol=TOL_FINE):
        """(loops, advance) of one character."""
        key = ch, tol
        if key not in self.got:
            self.got[key] = self._draw(ch, tol) if self.drawn else self._take(ch, tol)
        return self.got[key]

    def _take(self, ch, tol):
        """A letter of a font. An H set behind it shows its advance width."""
        run = self._trace(ch + 'H', tol / self.unit)
        k = len(run) - self.stems
        adv = (np.vstack(run[k:])[:, 0].min() - self.left) * self.unit
        loops = [simpler(q, tol / self.unit * .7) * self.unit for q in run[:k]]
        if sum(map(area, loops)) < 0: loops = [q[::-1] for q in loops]
        return loops, adv

    def _draw(self, ch, tol):
        """A letter of a hand-drawn alphabet; the drawings are in hundredths of the capital height."""
        g = self.drawn['letters'].get(ch)
        if g is None: return [], self.drawn.get('space', 34) / 100
        return [q / 100 for s in g[1:] for q in strokes(s, self.drawn['nib'], tol * 100)], g[0] / 100

    def profile(self, ch, side):
        """How far the ink reaches left (-1) or right (+1) at a ladder of heights; nan where there is none."""
        key = ch, side
        if key not in self.edges:
            y = self.LINES; best = np.full(len(y), np.nan)
            for q in self(ch, TOL_SMALL)[0]:
                a, b = q, np.roll(q, -1, 0)
                hit = (a[:, 1] <= y[:, None]) != (b[:, 1] <= y[:, None])
                with np.errstate(divide='ignore', invalid='ignore'):
                    x = a[:, 0] + (y[:, None] - a[:, 1]) / (b[:, 1] - a[:, 1]) * (b[:, 0] - a[:, 0])
                x = np.where(hit, x, np.nan)
                best = np.fmax(best, np.fmax.reduce(x, 1)) if side > 0 else np.fmin(best, np.fmin.reduce(x, 1))
            self.edges[key] = best
        return self.edges[key]

    def gap(self, a, b, depth=.16):
        """(mean, least) white space between two neighbours at their plain advance width."""
        r, l = self.profile(a, 1), self.profile(b, -1)
        if np.isnan(r).all() or np.isnan(l).all(): return None
        r = np.where(np.isnan(r), -9, r); l = np.where(np.isnan(l), 9, l)
        adv = self(a, TOL_SMALL)[1]
        near = min((l[max(0, i - 1):i + 2].min() - r[i]) for i in range(len(r)))
        return float((np.minimum(l, l.min() + depth) - np.maximum(r, r.max() - depth)).mean()) + adv, near + adv

    def kern(self, a, b):
        """Spacing correction by eye: even out the white between letters, never let them touch."""
        if ' ' in (a, b) or (self.drawn and not self.drawn.get('kern')): return 0.0
        caps = not (a.islower() or b.islower())
        g, ref = self.gap(a, b), self.gap(*('HH' if caps else 'nn'))
        if g is None or ref is None: return 0.0
        k = max(-.30, min(.10, ref[0] - g[0])) if caps else max(-.22, min(0.0, (ref[0] - g[0]) * .8))
        return max(k, .075 - g[1]) if caps else max(k, .05 - g[1])


def strokes(s, nib, tol):
    """Loops of one drawn piece: a path, or [path, {how it differs from the usual nib}]."""
    path, o = (s, nib) if isinstance(s, str) else (s[0], dict(nib, **s[1]))
    out = []
    for pts, closed in outline(path, tol):
        if o.get('solid'):
            q = np.array(pts)
            out.append(q if area(q) > 0 else q[::-1])
        else:
            q = pen(pts, o['broad'], o.get('fine'), o.get('angle', 0), closed, o.get('ends', (1, 1)), o.get('blunt', False))
            out += clip(q, *o['trim']) if 'trim' in o else q
    return out


def clip(loops, y0, y1):
    """Cut loops off level at two heights."""
    for sign, y in ((1, y0), (-1, y1)):
        out = []
        for q in loops:
            keep = []
            for a, b in zip(q, np.roll(q, -1, 0)):
                da, db = sign * (a[1] - y), sign * (b[1] - y)
                if da >= 0: keep.append(a)
                if da * db < 0: keep.append(a + (b - a) * da / (da - db))
            if len(keep) > 2: out.append(np.array(keep))
        loops = out
    return loops


class Drawing:
    """What a signwriter puts on one surface: flat shapes in metres, in the order they are painted.

    Each part is (paint, points, triangles, height, thick, edge): coats of paint
    lie at a small height; thick parts are raised letters with sides, painted
    with `edge` if that is given.
    """

    def __init__(self, items=(), key='', raised=False):
        self.parts, self.key, self.raised, self.coat = [], key, raised, 0
        for it in items: self.item(it)

    def add(self, paint, shape, height=None, thick=False, edge=None):
        """Put down one flat shape as (points, triangles)."""
        if len(shape[1]): self.parts.append((paint, *shape, height or FILM * (1 + self.coat), thick, edge))

    def item(self, it):
        """One entry of signs.json; the notes at the top of that file explain the words."""
        if 't' in it: self.text(it)
        elif 'art' in it: self.art(it)
        elif 'scrawl' in it: self.scrawl(it)
        else: self.shape(it)

    def lay(self, b, m, vinyl=False):
        """Put the drawing on a surface; m takes (u, v, n) there."""
        for paint, v, tris, height, thick, edge in self.parts:
            relief(b, (v, tris), ink(paint, vinyl), m, height, BEVEL if thick else 0.0, 0.0 if thick else None, ink(edge) if edge else None)

    # shapes ---------------------------------------------------------------
    def shape(self, it, at=(0, 0), size=1.0, turn=0.0, raised=None):
        """Filled or pen-drawn paths."""
        tol = it.get('tol', .0003) / size
        nib = it.get('nib', dict(solid=1))
        read = lambda key, nib: [q for s in it.get(key, ()) for q in strokes(s, nib, tol)]
        loops = read('d', nib) + read('fill', dict(solid=1))
        if 'fur' in it: loops = self.fur([q for s in it['d'] for q in outline(s, tol)], nib['broad'], *it['fur'])
        a = math.radians(turn); rot = np.array(((math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))))
        loops, cut, within = ([(np.asarray(q) * size) @ rot + at for q in k] for k in (loops, read('cut', dict(solid=1)), read('in', dict(solid=1))))
        thick = it.get('raised', self.raised if raised is None else raised)
        self.add(it['ink'], fill(loops, cut, within), PROUD if thick else None, thick)

    def fur(self, lines, broad, length, every, lean):
        """Short hairs along a line, each a tapered stroke."""
        r = rng('fur', self.key, length, every); out = []
        for pts, closed in lines:
            P = np.array(pts); t = _normals(P, closed)[0]
            s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
            for k in range(int(s[-1] / every)):
                q = (k + r.uniform(.1, .9)) * every
                p, d = (np.array([np.interp(q, s, A[:, i]) for i in (0, 1)]) for A in (P, t))
                a = math.radians(lean + r.uniform(-22, 22)); h = length * r.uniform(.55, 1.2)
                v = np.array((d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a)))
                out += pen([p - v * h * .25, p + v * h * .4 + d * h * .05, p + v * h * .75 + d * h * .16], broad * r.uniform(.7, 1.2), ends=(.6, .15))
        return out

    def art(self, it):
        """A picture kept under its own name in signs.json: placed, turned, repeated round the centre."""
        a = data()['art'][it['art']]; base, n = self.coat, it.get('times', 1)
        for k in range(n):
            for j, part in enumerate(a['parts']):
                self.coat = base + j
                self.shape(dict(part, ink=it.get('inks', {}).get(part['ink'], part['ink'])), it.get('at', (0, 0)), it['size'] / a['size'], it.get('turn', 0) - 360 * k / n, it.get('raised', False))
        self.coat = base

    # lettering ------------------------------------------------------------
    def text(self, it):
        """One line of lettering with whatever shade and inline it has."""
        thick = it.get('raised', self.raised); top = it.get('proud', PROUD)
        sh, line = it.get('shade'), it.get('inline')
        for q in self.set_line(it):
            if 'bold' in it: q = grow(q, it['bold'])
            if sh:                                                        # the shade is the letter dragged down and to one side
                n = math.ceil(math.hypot(*sh[1:]) / SMEAR); rough = [simpler(p, 3 * TOL) for p in q]
                self.add(sh[0], fill([p + np.array(sh[1:]) * k / n for p in rough for k in range(1, n + 1)]))
            self.add(it['ink'], fill(q), top if thick else FILM * (3 if sh else 1 + self.coat), thick, sh[0] if sh and top > PROUD else None)
            if line:
                core = grow(q, -line[1])
                self.add(line[0], fill(core, [p + (line[2], 0) for p in core]), top + FILM)

    def set_line(self, it):
        """Outlines of a line, letter by letter. The anchor is the middle of the line, half way up the capitals."""
        face, cap, wide = Face.get(it['face']), it['cap'], it.get('wide', 1.0)
        tol = TOL_FINE * 2 ** max(0, math.floor(math.log2(TOL / cap / TOL_FINE)))     # in steps, so that sizes can share outlines
        small = 'small' in it
        row, x, last = [], 0.0, None                              # (place, start, scale, loops) of every inked letter, in capital heights
        for i, ch in enumerate(it['t']):
            f = Face.get(it['swap'][ch]) if ch in it.get('swap', ()) else face
            k = it.get('small', it.get('lower', 1.0)) if ch.islower() else 1.0
            if small: ch = ch.upper()
            if last and last[1:] == (k, f): x += f.kern(last[0], ch) * k
            loops, adv = f(ch, tol)
            if loops: row.append((i, x, k, loops))
            x += (adv if loops else max(adv, SPACE)) * k; last = ch, k, f
        left = row[0][1] + min(q[:, 0].min() for q in row[0][3]) * row[0][2]
        right = row[-1][1] + max(q[:, 0].max() for q in row[-1][3]) * row[-1][2]
        ink_w, gaps = (right - left) * cap * wide, len(it['t']) - 1
        track = (it['w'] - ink_w) / gaps if 'w' in it and gaps else it.get('track', 0) * cap
        x0 = {'c': -.5, 'l': 0.0, 'r': -1.0}[it.get('align', 'c')] * (ink_w + track * gaps)
        r = rng('hand', self.key, it['t']); lean = math.tan(math.radians(it.get('slant', 0)))
        out = []
        for i, x, k, loops in row:
            mid = np.mean([q[:, 0].mean() for q in loops]) * k * cap * wide
            u = x0 + (x - left) * cap * wide + track * i + mid
            a, s, d = math.radians(r.gauss(0, .22)), 1 + r.gauss(0, .005), np.array((r.gauss(0, .003), r.gauss(0, .003))) * cap
            rot = np.array(((math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))))     # nothing written by hand is quite level
            letter = []
            for q in loops:
                p = q * (cap * wide * k * s, cap * k * s) - (mid, cap / 2)
                p = (p + p[:, 1:] * (lean, 0)) @ rot + d
                letter.append(bend(p, u, it['arc']) if 'arc' in it else p + (u, 0))
            out.append([p + it.get('at', (0, 0)) for p in letter])
        return [[q for letter in out for q in letter]] if face.drawn and face.drawn.get('joined') else out

    def scrawl(self, it):
        """A line nobody could read in the photographs: worn brush marks with the rhythm of small capitals."""
        u0, v, w, h = it['scrawl']; r = rng('scrawl', self.key, u0, v); loops, u, t = [], u0, h * .16
        ring = lambda a, c: [(.27 + .25 * math.cos(k), .46 * math.sin(k)) for k in np.linspace(a, c, 12)]
        shapes = (lambda: ([(.10, -.5), (.10, r.uniform(.2, .5))], [(.10, r.uniform(-.1, .5)), (r.uniform(.26, .40), r.uniform(-.2, .5))]),          # a stem and part of an arm
                  lambda: ([(.08, -.48), (.24, .48)], [(.24, .48), (.42, -.48)][:r.choice((1, 2)) + 1]),
                  lambda: (ring(r.uniform(.4, 1.6), r.uniform(4.2, 6.2)),),
                  lambda: ([(.10, .5), (.10, -.5)], [(.44, r.uniform(0, .5)), (.44, -.5)], [(.10, r.uniform(-.3, .3)), (.44, r.uniform(-.3, .3))]),
                  lambda: ([(.36, .36), (.14, .44), (.20, .06), (.36, -.12), (.30, -.44), (.08, -.36)],),
                  lambda: ([(.02, .46), (.40, .46)], [(.21, .46), (.21, r.uniform(-.5, -.2))]))
        while u < u0 + w - h * .4:
            for _ in range(r.choice((3, 5, 6, 8, 9))):                   # one word
                if u > u0 + w - h * .4: break
                parts = r.choice(shapes)()
                for p in parts:
                    q = np.array([(u + (x + r.uniform(-.03, .03)) * h, v + (y + r.uniform(-.04, .04)) * h) for x, y in p])
                    loops += pen(q[:1].tolist() + _through(q, h * .02), t * r.uniform(.7, 1.15), t * .5, 12)
                u += h * (max(x for p in parts for x, _ in p) + r.uniform(.14, .24))
            u += h * r.uniform(.35, .5)
        if 'arc' in it: loops = [bend(q - (q[:, 0].mean(), v), q[:, 0].mean(), it['arc']) for q in loops]
        self.add(it['ink'], fill(loops), PROUD if self.raised else None, self.raised)


def bend(p, u, way):
    """Move a small shape centred on the origin to distance u along an arc.
    way: (radius, angle of the middle, 1 over the top or -1 round the foot)."""
    r, a, s = way
    t = math.radians(a) - s * u / r; k = t - s * math.pi / 2
    return p @ np.array(((math.cos(k), math.sin(k)), (-math.sin(k), math.cos(k)))) + (r * math.cos(t), r * math.sin(t))


# --------------------------------------------------------------------------
# materials
# --------------------------------------------------------------------------
def ink(name, vinyl=False):
    """Paint named in signs.json, or given there as a hex colour."""
    p = data()['paints'].get(name, name)
    if isinstance(p, dict): return M.gold('Gilt lettering' if name == 'gold' else f'Gilt lettering, {name}', p.get('rough', .50), p['gold'], metal=.35)
    return M.plain(p, .35, name=f'Lettering film {p.upper()}', var=.04) if vinyl else M.paint(p)


def zinc():
    """Shackles, chains, wires and screws."""
    return M.metal('Galvanised steel', '#A3A6A2', .38)


# --------------------------------------------------------------------------
# boards
# --------------------------------------------------------------------------
# edge of a board from its middle plane to the painted panel: (inset, height)
MOULDED = [(0, 0), (0, .0165), (.0035, .0200), (.0290, .0200), (.0315, .0188), (.0345, .0146), (.0390, .0124), (.0435, .0118), (.0455, .0088)]
FRAMED = [(0, 0), (0, .0195), (.0040, .0235), (.0500, .0235), (.0530, .0220), (.0570, .0150), (.0640, .0110), (.0680, .0100)]
PLAIN = [(0, 0), (0, .0075), (.0025, .0100), (.0110, .0100), (.0120, .0092)]
RIMMED = [(0, 0), (0, .0095), (.0030, .0125), (.0120, .0125), (.0140, .0092)]
SHEET = [(0, 0), (0, .0032), (.0008, .0040)]


def rect(w, h):
    """Corners of a rectangle about the origin."""
    return np.array([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)])


def pill(w, h, n=80):
    """Disc or upright stadium, counter-clockwise from the right."""
    r, k = w / 2, (h - w) / 2
    return np.array([(r * math.cos(a), r * math.sin(a) + (k if math.sin(a) >= -1e-9 and a < math.pi else -k)) for a in (2 * math.pi * (i + .5) / n for i in range(n))])


def moulding(b, loop, prof, mats, m, close=True):
    """Run a profile [(inset, height), ...] round an outline. mats: one paint, or one per band; the last also closes the middle."""
    n = len(loop); bands = len(prof) - 1
    mats = list(mats) if isinstance(mats, (list, tuple)) else [mats]
    mats += mats[-1:] * (bands - len(mats))
    ring = [[(*p, z) for p in grow([loop], -o)[0]] for o, z in prof]
    for k in range(bands):
        b.add(ring[k] + ring[k + 1], [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], mats[k], m, smooth=n > 8)
    if close:
        v, t = fill([np.array(ring[-1])[:, :2]])
        b.add([(*p, prof[-1][1]) for p in v], [tuple(int(k) for k in q) for q in t], mats[-1], m, smooth=True)


BACK = R('Y', 180)              # the other face of a board: turned about its upright axis


def screw(b, m, r=.0045, mat=None):
    """Domed screw head with a slot, on a surface facing local +Z."""
    mt = mat or zinc()
    b.lathe([(r, -.001), (r, .0008), (r * .75, .0020), (0, .0026)], mt, m, seg=10, cap=False)
    b.box(-r * .8, r * .8, -r * .12, r * .12, .0024, .0029, M.iron(), m)


# --------------------------------------------------------------------------
# ironwork
# --------------------------------------------------------------------------
_piers = {}


def wall(side, z, half=.02):
    """How far the masonry stands out from the pier face at height z, over a strip 2 * half wide.
    Measured on the real pier of the shopfront kit, so it follows any change there."""
    if side not in _piers:
        b = Mesh('pier to measure'); stuff = M.iron()
        pilaster(b, side, 0, stuff, Matrix(), stuff, stuff)
        _piers[side] = BVHTree.FromPolygons([Vector(p) for p in b.v], b.f)
    hits = [_piers[side].ray_cast(Vector((x, -1, z)), Vector((0, 1, 0)))[0] for x in (-half, 0, half)]
    return max([0.0] + [-p.y for p in hits if p])


class Smith:
    """Forges in the upright plane through the middle of a pier: d metres out from its face, z up."""

    def __init__(self, b, side, m, iron=None):
        self.b, self.side, self.m, self.iron = b, side, m, iron or M.iron()

    def rod(self, pts, r, mat=None, seg=8):
        """Round iron along a line."""
        self.b.tube([(0, -d, z) for d, z in pts], r, mat or self.iron, self.m, seg=seg)

    def bar(self, p, q, s, turns=0, part=(.25, .75), mat=None):
        """Square bar from p to q, given `turns` twists over a part of its length."""
        p, q = Vector((0, -p[0], p[1])), Vector((0, -q[0], q[1]))
        e = Vector((1, 0, 0)); f = (q - p).normalized().cross(e)
        at = [0.0] + list(np.linspace(*part, turns * 8 + 1)) + [1.0]
        v = []
        for t in at:
            a = 2 * math.pi * turns * np.interp(t, part, (0, 1))
            v += [p.lerp(q, t) + (e * math.cos(a + k) + f * math.sin(a + k)) * s * .7071 for k in (math.pi / 4 + j * math.pi / 2 for j in range(4))]
        self._skin(v, len(at), mat)

    def strap(self, pts, w, t, tips=(1, 1)):
        """Flat iron, w wide and t thick. tips: how far the two ends are drawn out thin."""
        P = np.array(pts, float); n = _normals(P, False)[1]; k = len(P); v = []
        for i, (p, q) in enumerate(zip(P, n)):
            s = i / (k - 1); f = min(1, tips[0] + (1 - tips[0]) * s / .3, tips[1] + (1 - tips[1]) * (1 - s) / .3)
            a, c = w / 2 * f, t / 2 * (.4 + .6 * f)
            v += [(x, -(p + q * h)[0], (p + q * h)[1]) for x, h in ((a, c), (-a, c), (-a, -c), (a, -c))]
        self._skin(v, k)

    def _skin(self, v, k, mat=None):
        """Close k rings of four points into a bar."""
        self.b.add(v, [(i * 4 + j, i * 4 + (j + 1) % 4, i * 4 + 4 + (j + 1) % 4, i * 4 + 4 + j) for i in range(k - 1) for j in range(4)] + [(3, 2, 1, 0), tuple(range(4 * k - 4, 4 * k))], mat or self.iron, self.m)

    def scroll(self, d, z, r, turn, start=-90, tight=.16, w=.014, t=.0055):
        """Flat iron rolled up: radius r at angle `start`, winding `turn` degrees inwards."""
        self.strap(spiral(d, z, r, r * tight, start, start + turn, max(12, int(abs(turn) / 11))), w, t, (1, .45))

    def plate(self, z, h, w=.045, bolts=((.5, .16), (.5, .84))):
        """Back plate from z - h to z + h, bolted to whatever masonry is there. bolts: (across, up)."""
        d0, d1 = wall(self.side, z - h, w / 2), wall(self.side, z + h, w / 2)
        ln = math.hypot(2 * h, d1 - d0)
        q = self.m @ T(0, -d0, z - h) @ Matrix.Rotation(math.atan2(d1 - d0, 2 * h), 4, 'X')
        self.b.bevel_box(-w / 2, w / 2, -.007, .012, 0, ln, self.iron, .002, q)
        for u, t in bolts:
            self.b.lathe([(.0095, 0), (.0095, .0012), (.0072, .0014), (.0066, .0050), (.0040, .0064), (0, .0068)], self.iron, q @ T((u - .5) * w, -.007, t * ln) @ R('X', 90), seg=6, smooth=False, cap=False)

    def flange(self, z):
        """Round foot of a rod that goes straight into the wall."""
        self.b.lathe([(.018, -.004), (.018, .004), (.011, .009), (.010, .016)], self.iron, self.m @ T(0, -wall(self.side, z), z) @ R('X', 90), seg=10)

    def ball(self, d, z, r):
        """Turned end of a bar: collar and ball."""
        self.b.lathe([(r * .60, -r * 1.9), (r * .80, -r * 1.7), (r * .60, -r * 1.4), (r * .62, -r * .8), (r, 0), (r * .72, r * .72), (0, r)], self.iron, self.m @ T(0, -d, z) @ R('X', 90), seg=14, cap=False)

    def leaf(self, d, z, a, ln):
        """Beaten leaf pointing along the angle a."""
        c, e = math.cos(math.radians(a)), math.sin(math.radians(a))
        at = lambda s, h, x: (x * ln, -(d + (c * s - e * h) * ln), z + (e * s + c * h) * ln)
        v = [at(-.1, 0, 0), at(.4, .10, 0), at(1, .02, 0), at(.35, 0, .26), at(.72, 0, .17), at(.35, 0, -.26), at(.72, 0, -.17), at(.4, -.03, 0)]
        self.b.add(v, [(0, 3, 1), (3, 4, 1), (4, 2, 1), (0, 1, 5), (1, 6, 5), (1, 2, 6), (0, 7, 3), (3, 7, 4), (4, 7, 2), (0, 5, 7), (5, 6, 7), (6, 2, 7)], self.iron, self.m)


# Patterns of sign arms, all called alike. f: the smith, z: height at the wall, tip: height
# at the end, reach: length from the pier face, at: where the sign hangs.
def twisted_stay(f, z, tip, reach, at):
    """Straight bar with a twisted diagonal stay and a ball at its end."""
    high, k = z + .56 * reach > 3.66, reach * .86                          # long arms are stayed from the console, short ones from the pier
    top = STAY_Z[f.side] if high else min(z + .56 * reach, 3.355)
    f.plate(z, .10); f.plate(top, .05, *((.15, BOLTS_WIDE) if high else (.045, BOLTS)))
    f.bar((wall(f.side, z), z), (reach, z), .015, 6, (.34, .72)); f.ball(reach + .012, z, .016)
    f.bar((wall(f.side, top), top), (k, z + .010), .0105, 13, (.10, .90))
    f.b.lathe([(.013, -.014), (.015, -.010), (.015, .010), (.013, .014)], f.iron, f.m @ T(0, -k, z) @ R('X', 90), seg=10)


def low_hook(f, z, tip, reach, at):
    """Low bar held by a long stay from the console, the two joined by an S-hook."""
    zs, k = STAY_Z[f.side], reach - .02
    f.plate(z, .10); f.plate(zs, .045, .15, BOLTS_WIDE)
    f.bar((wall(f.side, z), z), (reach, z), .011, 3, (.3, .6))
    f.rod(spiral(k + .012, z + .032, .032, .034, -95, 88, 10) + spiral(k + .010, z + .092, .026, .028, -92, -250, 10), .0062, seg=7)
    f.bar((wall(f.side, zs), zs), (k - .012, z + .104), .0125, 9, (.12, .55), zinc())
    f.rod(spiral(k, z + .108, .017, .013, 180, 400, 12), .0055, seg=6)


def two_rods(f, z, tip, reach, at):
    """Two round rods that come out of the slot between the scrolls and meet in a hook."""
    zs = STAY_Z[f.side]
    f.flange(z); f.flange(zs)
    f.rod([(wall(f.side, z), z), (reach, tip)], .0078)
    f.rod([(wall(f.side, zs), zs), (reach - .010, tip + .068)] + spiral(reach + .010, tip + .086, .026, .020, 215, 20, 10), .0074)
    f.rod(spiral(reach - .002, tip + .027, .027, .029, -88, 92, 10) + spiral(reach - .004, tip + .073, .017, .015, -90, -235, 8), .0060, seg=7)


def tube_and_clamps(f, z, tip, reach, at):
    """Modern grey tubes; the board is clamped on."""
    zs, grey = STAY_Z[f.side], M.metal('Grey tube', '#5C5E60', .42)
    f.rod([(wall(f.side, z) - .01, z), (reach, tip)], .0105, grey, 10); f.rod([(wall(f.side, zs) - .01, zs), (reach - .06, tip + .012)], .0085, grey, 9)
    for d in at:
        k = f.m @ T(0, -d, z + (tip - z) * d / reach)
        for x, y, z0, z1 in ((.014, .034, -.004, .013), (.010, .012, -.042, -.003), (.003, .040, -.047, -.041)): f.b.bevel_box(-x, x, -y, y, z0, z1, f.iron, .002, k)


def wired(f, z, tip, reach, at):
    """Bar with a little twisted cage in it, held up by two wires."""
    zs, c = STAY_Z[f.side], reach * .44
    f.plate(z, .12); f.plate(zs, .045, .15, BOLTS_WIDE)
    f.bar((wall(f.side, z), z), (c - .045, z), .013); f.bar((c + .045, z), (reach, z), .013)
    for j in range(4):
        cage = [(.017 * math.sin(math.pi * t), j * math.pi / 2 + 3.6 * t, c - .046 + .092 * t) for t in np.linspace(0, 1, 13)]
        f.b.tube([(r * math.cos(a), -d, z + r * math.sin(a)) for r, a, d in cage], .0032, f.iron, f.m, seg=5)
    f.scroll(reach + .022, z + .026, .026, 340, w=.010, t=.004)
    for x in (-.05, .05): f.b.tube([(x, -wall(f.side, zs, .06), zs), (0, -(reach - .03), z + .006)], .0022, zinc(), f.m, seg=5)


def plain_bar(f, z, tip, reach, at):
    """One round rod with a ball at its end."""
    f.plate(z, .05, .05); f.rod([(wall(f.side, z), z), (reach, z)], .0085); f.ball(reach + .008, z, .011)


def bare_rod(f, z, tip, reach, at):
    """One thin rod that has lost its sign."""
    f.flange(z); f.rod([(wall(f.side, z), z), (reach, z + .02)], .0070); f.ball(reach + .008, z + .02, .014)


def ornate(f, z, tip, reach, at):
    """Sloping strap over a bar, scrolls in the corner and along the bar, leaves where they part."""
    top = 3.455 if f.side == 'N' else STAY_Z[f.side] - .03                  # on the north side it stays below the console
    if f.side == 'N': f.plate((z - .05 + top + .012) / 2, (top + .062 - z) / 2, .040, ((.5, .10), (.5, .5), (.5, .92)))
    else: f.plate(z, .05, .040); f.plate(top, .05, .040)
    a, a1, end = wall(f.side, z), wall(f.side, top), reach - .17
    f.bar((a, z), (reach, z), .015, 4 if f.side == 'N' else 0, (.40, .66))
    f.strap(bezier((a1, top), (a1 + .16, top - .055), (end - .22, z + .085), (end, z + .020), 18) + spiral(end + .045, z + .062, .046, .012, -112, 230, 26), .014, .0055, (1, .45))
    r = min(.085, (top - z) * .42)
    f.scroll(a + r + .016, z + r + .010, r, 508, -88)
    f.strap(bezier((a1 + .03, top - .012), (a1 + .10, top - .05), (a + .18, z + .10), (a + r + .015, z + .008), 14), .012, .005, (.6, 1))
    d, q = reach * .47, r * .72
    f.scroll(d, z + q + .010, q, -468, -92, w=.012, t=.005)
    f.leaf(d - q * .9, z + q * 1.55, 128, .055); f.leaf(end - .03, z + .030, 200, .050); f.leaf(a1 + .10, top - .035, -22, .055)
    f.scroll(reach + .020, z + .032, .032, 350, -92, .26, .013, .005); f.leaf(reach - .015, z - .002, -28, .045)


def wavy(f, z, tip, reach, at):
    """Light bar with a ribbon of iron waving along its underside and a pair of scrolls at the end."""
    zs, a = STAY_Z[f.side], wall(f.side, z)
    f.plate(z, .06, .04); f.plate(zs, .045, .15, BOLTS_WIDE)
    f.bar((a, z), (reach, z), .010)
    f.strap([(d, z - .020 + .012 * math.cos(22 * (d - a) / (reach - a))) for d in np.linspace(a, reach, 45)], .010, .0035)
    for s in (1, -1): f.scroll(reach + .012, z + s * .020, .020, 360 * s, -90 * s, .3, .010, .0035)
    f.rod([(wall(f.side, zs), zs), (reach * .82, z + .004)], .0050, seg=6)


def crest(f, z, tip, reach, at):
    """Grey-white scrollwork standing over the board like a gable."""
    f.iron = M.paint('#9B9C98', name='Ironwork, grey white', rough=.35)
    c, w = sum(at) / 2, .33
    f.plate(z, .045, .05); f.bar((wall(f.side, z), z), (c + w + .05, z), .013)
    for s in (1, -1):
        side = lambda pts: [(c + s * d, z + h) for d, h in pts]
        f.strap(side(spiral(.070, .070, .060, .010, -96, 470, 46)), .012, .005, (1, .45))
        f.strap(side(bezier((.052, .128), (.14, .150), (.20, .040), (w, .012), 16) + spiral(w + .004, .032, .020, .006, -90, 200, 16)), .012, .005, (.8, .5))
        f.strap(side(spiral(.190, .034, .026, .008, -90, 330, 24)), .010, .0045, (1, .5))
    f.b.lathe([(.005, 0), (.005, .13), (.012, .136), (.009, .146), (.016, .165), (.010, .190), (0, .225)], f.iron, f.m @ T(0, -c, z), seg=8, cap=False)


def strut(f, z, tip, reach, at):
    """Leaning strut held back by two wires, without a board."""
    zs = STAY_Z[f.side]
    f.plate(3.055, .12, .042); f.rod([(0, 3.10), (reach, z + .05)], .0085); f.b.sphere((0, -reach, z + .05), .013, f.iron, f.m, seg=10, rings=7)
    for x in (-.19, .19):
        d = wall(f.side, zs, abs(x))
        f.b.tube([(x, -d, zs), (0, -reach, z + .05)], .0024, zinc(), f.m, seg=5); f.b.bevel_box(x - .010, x + .010, -d - .012, -d + .02, zs - .035, zs + .035, f.iron, .002, f.m)


def quarter_scroll(f, z, tip, reach, at):
    """Small cast bracket: scrolls in the corner between a leg and an arm."""
    f.plate(z - .124, .136, .030, ((.5, .12), (.5, .88))); f.bar((0, z), (reach, z), .012)
    f.strap(bezier((.012, z - .24), (.06, z - .23), (.20, z - .10), (reach - .035, z - .010), 16), .012, .0065)
    f.scroll(reach + .006, z + .014, .014, 170, -90, .57, .012, .005); f.scroll(.088, z - .078, .062, 500, 60, .18, .012, .0065)
    f.scroll(.034, z - .172, .024, -360, 120, .33, .011); f.scroll(.178, z - .036, .022, 340, 180, .36, .011)


ARMS = {'twisted': twisted_stay, 'hooked': low_hook, 'forked': two_rods, 'clamped': tube_and_clamps, 'wired': wired, 'plain': plain_bar, 'rod': bare_rod,
        'scrolled': ornate, 'wavy': wavy, 'crest': crest, 'strut': strut, 'corner': quarter_scroll}


def link(b, p, q, mat, r=.0024, wide=.011, turn=0.0):
    """Oval of iron wire round two points: one link of a chain, or a long shackle."""
    p, q = Vector(p), Vector(q); d = (q - p).normalized(); a = math.radians(turn)
    e = (Vector((1, 0, 0)) - d * d.x).normalized(); e = e * math.cos(a) + d.cross(e) * math.sin(a)
    half = [(math.cos(k) * wide / 2, math.sin(k) * wide / 2) for k in np.linspace(0, math.pi, 5)]
    b.tube([p + e * c - d * s for c, s in half] + [q - e * c + d * s for c, s in half], r, mat, seg=5, closed=True)


def chain(b, p, q, mat, pitch=.021):
    """Chain between two points."""
    p, q = Vector(p), Vector(q); n = max(1, round((q - p).length / pitch))
    for i in range(n): link(b, p.lerp(q, i / n), p.lerp(q, (i + 1) / n), mat, .0020, .0125, 90 * (i % 2) + 20)


def eye(b, u, v, mat):
    """Eye bolt standing on the top edge of a board, at (u, v) in the plane of the sign."""
    b.lathe([(.008, 0), (.008, .003), (.0035, .004), (.0035, .010)], mat, T(u, v, 0) @ R('X', -90), seg=8, cap=False)
    b.tube([(u + .009 * math.cos(a), v + .018 + .009 * math.sin(a), 0) for a in np.linspace(0, 2 * math.pi, 13)[:-1]], .0024, mat, seg=5, closed=True)


# --------------------------------------------------------------------------
# hanging signs
# --------------------------------------------------------------------------
AXES = Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))     # sign frame (u, v, n) -> pier frame (x, y, z)


def pier(name):
    """Frame of a pier: 'N0' is the easternmost on the north side."""
    return L.side_matrix(name[0], L.PIERS[name[0]][int(name[1:])])


def reach_of(s):
    """Length of the arm: as noted, or a little more than the board needs."""
    if 'reach' in s: return s['reach']
    return s['out'] + s['size'][0] + (.17 if s['bracket'] in ('scrolled', 'wavy') else .10)


def rise(s, d):
    """Height of the arm d metres out from the pier."""
    return s['bar'] + (s.get('tip', s['bar']) - s['bar']) * d / reach_of(s)


def arm(s, at=()):
    """The iron of one entry of signs.json. at: where the sign hangs, as distances out from the pier."""
    b = Mesh(('Arm, ' if 'size' in s else '') + s['name'])
    ARMS[s['bracket']](Smith(b, s['pier'][0], pier(s['pier']) @ T(s.get('side', 0), 0, 0)), s['bar'], s.get('tip', s['bar']), reach_of(s), at)
    b.to_object(COL)


def hinge(s):
    """(frame of a hanging sign, height of the board's middle in it). The origin is on
    the arm above the board; u runs along the arm towards the wall, v up, n across."""
    w, h = s['size']; d = s['out'] + w / 2
    m = pier(s['pier']) @ T(s.get('side', 0), -d, rise(s, d)) @ AXES @ R('X', s['swing']) @ R('Z', s['tilt'])
    return m, s['z'] + h / 2 - rise(s, d)


def warp(p, w, h, v0, k):
    """Old boards are never flat: a little twist and a little bow."""
    u, v = p[0] / w * 2, (p[1] - v0) / h * 2
    return p[0], p[1], p[2] + k[0] * u * v + k[1] * (1 - u * u)


def board_of(s):
    """(outline, edge profile, paints of its bands) of a hanging board."""
    w, h = s['size']; face = M.gold('Gold paint, matt', rough=.52, col=s['paint']) if s.get('sheen') else ink(s['paint'])
    if s['shape'] in ('disc', 'stadium'):
        return (pill(w, h), RIMMED, [ink(s['rim'])] * 3 + [face]) if 'rim' in s else (pill(w, h), PLAIN, face)
    loop = divide(rect(w, h))
    if s['shape'] == 'framed': return loop, FRAMED, [face] * 6 + [ink(s['panel'])]
    return loop, MOULDED if s['shape'] == 'board' else PLAIN, face


def hang(s):
    """One hanging sign with its arm."""
    m, v0 = hinge(s); w, h = s['size']; r = rng('sign', s['name']); middle, zn = T(0, v0, 0), zinc()
    b = Mesh('Sign, ' + s['name'])
    loop, prof, paints = board_of(s); drawing = Drawing(s['items'], s['name'])
    for face in (Matrix(), BACK):
        moulding(b, loop, prof, paints, middle @ face)
        drawing.lay(b, middle @ face @ T(0, 0, prof[-1][1]))
        if s['shape'] == 'plate':
            for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)): screw(b, middle @ face @ T(x * (w / 2 - .020), y * (h / 2 - .020), prof[-1][1]) @ R('Z', r.uniform(0, 180)), .0038)
    k = r.uniform(-.0016, .0016), r.uniform(-.0022, .0022)
    b.v = [warp(p, w, h, v0, k) for p in b.v]
    # eye bolts in the top edge, shackles or chains from there up to the arm
    round_ = s['shape'] in ('disc', 'stadium')
    a = w * (.36 if not round_ else .34 if s['shape'] == 'stadium' else .30)
    top = v0 + (h - w) / 2 + math.sqrt(w * w / 4 - a * a) if round_ else v0 + h / 2
    if s.get('ribbon'): ribbon(b, v0 + h / 2)
    else:
        for x in (-a, a):
            high = rise(s, -x) - rise(s, 0)
            eye(b, x, top - .002, zn)
            if s.get('chain'): chain(b, (x, top + .018, 0), (x * 1.12, high, 0), zn)
            else: link(b, (x, top + .020, 0), (x, high + .004, 0), zn, .0032, .019)
    b.to_object(COL, m)
    d = s['out'] + w / 2; arm(s, (d - a, d + a))


def ribbon(b, v):
    """Red medal ribbon with white edges that carries the round sign of the medal dealers; v is the top of the disc."""
    edge = np.array([(-.425, .235), (-.360, .150), (-.225, .045), (-.145, .012), (-.135, 0), (.135, 0), (.145, .012), (.225, .045), (.360, .150), (.425, .235)])
    hole = np.array([(-.330, .200), (-.215, .098), (0, .056), (.215, .098), (.330, .200)])
    lines = pen(grow([edge], -.017)[0], .009, blunt=True) + pen(grow([hole], .015)[0], .009, closed=True)
    foot = v + .050; ir = M.iron()
    for face in (Matrix(), BACK):
        k = face @ T(0, foot, 0)
        relief(b, fill([edge], [hole]), ink('#9E1B20'), k, .006, .001, 0); relief(b, fill(lines), ink('white'), k, .0066)
        for x in (-.118, .118): screw(b, face @ T(x, foot + .006, .012), .0055)
    for x in (-.118, .118): b.bevel_box(x - .014, x + .014, v - .040, foot + .018, -.012, .012, ir, .002)
    for x in (-.33, .33): b.bevel_box(x - .016, x + .016, foot + .205, .012, -.011, .011, ir, .002)


# --------------------------------------------------------------------------
# lettering on the shopfronts
# --------------------------------------------------------------------------
def upright(m, x, y, z):
    """Frame of an upright surface facing the street: u right, v up, n out."""
    return m @ T(x, y, z) @ R('X', 90)


def name_board(no):
    """Frame of a name board: origin in the middle of its face, v up its slope, n out of it."""
    m = L.bay_matrix(no)
    if L.shops()[no].get('flat_board'): return upright(m, 0, FLAT_Y, FLAT_Z)
    (y0, z0), (y1, z1) = board(no)
    v = Vector((0, y1 - y0, z1 - z0)).normalized(); n = Vector((1, 0, 0)).cross(v)
    return m @ T(0, (y0 + y1) / 2, (z0 + z1) / 2) @ Matrix(((1, 0, 0, 0), (0, v.y, n.y, 0), (0, v.z, n.z, 0), (0, 0, 0, 1)))


def fascias():
    """Raised and gilded lettering on all the name boards."""
    names = {k: v['name'] for k, v in L.shops().items()}
    for no, items in data()['fascia'].items():
        b = Mesh(f'Fascia lettering {int(no):02d}, {names[int(no)]}')
        Drawing(items, no, raised=True).lay(b, name_board(int(no)))
        b.to_object(COL)


def cheek_frame(no, y, z, lift=0.0):
    """Frame of the flat cheek of a doorway, y deep and z high: u right as you face it, v up, n into the doorway."""
    g = geom(no); s = 1 if g['hand'] == 'L' else -1
    return L.bay_matrix(no) @ T(g['dside'] + s * (.030 + lift), y, z) @ Matrix(((0, 0, s, 0), (s, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))


def glazing():
    """Gold leaf and film on the panes, a hair in front of the glass."""
    for q in data()['glass']:
        no = q['no']; g = geom(no); m = L.bay_matrix(no); key = f"{q['pane']} {no}"
        b = Mesh(f"Lettering on glass {no:02d}, {q['pane']}" + (' foot' if q.get('z', 2) < 1 else ''))
        side = .015 if g['hand'] == 'L' else -.015
        if q['pane'] == 'window': x, y, z = sum(g['win']) / 2, FY, q['z']
        elif q['pane'] == 'fanlight': x, y, z = sum(g['doorx']) / 2 + side, RD, (FANLIGHT + g['head'] - .06) / 2
        else: x, y, z = sum(g['doorx']) / 2 + side, RD, q['z']
        Drawing(q['items'], key).lay(b, upright(m, x, y - .0012, z), vinyl=True)
        b.to_object(COL)


def cheeks():
    """Boards and lettering inside the doorways."""
    for q in data()['cheek']:
        b = Mesh(f"{q['name']}, no. {q['no']}"); size = q.get('size')
        m = cheek_frame(q['no'], *q['at'], lift=LIP - .030 if size else .0002)
        if size:
            moulding(b, rect(*size), SHEET, ink(q['paint']), m); w, h = size
            n = max(2, round(h / .55) + 1)
            for i in range(n):
                for x in (-1, 1): screw(b, m @ T(x * (w / 2 - .012), (h - .026) * (i / (n - 1) - .5), SHEET[-1][1]))
        Drawing(q['items'], q['name'], raised=not size).lay(b, m @ T(0, 0, SHEET[-1][1] if size else 0))
        b.to_object(COL)


# --------------------------------------------------------------------------
# small things on the piers and in the doorways
# --------------------------------------------------------------------------
def notice():
    """A framed notice for the tour groups, screwed to a pier."""
    q = data()['notice']; (w, h), (sw, sh) = q['size'], q['sheet']
    b = Mesh('Framed notice'); r = rng('notice'); x, z = q['at']
    m = upright(pier(q['pier']), x, 0, z) @ R('Z', .5)
    black, gilt = M.paint('#0E0E10', name='Frame, black', rough=.30, beads=.5), M.gold('Frame gilding, rubbed', rough=.46, col='#94794A')
    prof = [(0, 0), (0, .020), (.003, .0235), (.0055, .0235), (.0070, .0215), (.0090, .0228), (.0110, .0212), (.0130, .0222), (.0300, .0165), (.0400, .0130), (.0420, .0150), (.0445, .0150), (.0460, .0110), (.0465, .0050)]
    moulding(b, rect(w, h), prof, [black, black, gilt, black, gilt, black, gilt] + [black] * 2 + [gilt] * 3 + [black], m, close=False)
    b.quad(*[(*p, .0050) for p in rect(w - .092, h - .092)], M.plain('#0B0B0C', .8, name='Mount, black'), m)
    paper = M.plain('#D9D6CC', .75, name='Notice paper', var=.10)
    sheet = m @ T(.002, .001, .0056) @ R('Z', -.7)
    b.quad(*[(*p, 0) for p in rect(sw, sh)], paper, sheet)
    dark = M.plain('#121214', .7, name='Printed black', var=0)
    for text, face, cap, v, width, *under in q['lines']:
        d = Drawing(key=text); it = dict(t=text, face=face, cap=cap, w=width, at=[0, v])
        letters = d.set_line(it)
        for k in letters: relief(b, fill(k), dark, sheet, .0002)
        if under:                                                         # words that somebody meant
            inked = [i for i, ch in enumerate(text) if ch != ' ']; i0, i1 = under[0]
            e = np.vstack([p for i, k in zip(inked, letters) if i0 <= i < i1 for p in k])
            b.quad(*[(x_, y_, .0002) for x_, y_ in ((e[:, 0].min(), v - cap * .72), (e[:, 0].max(), v - cap * .72), (e[:, 0].max(), v - cap * .63), (e[:, 0].min(), v - cap * .63))], dark, sheet)
    b.quad(*[(*p, .0095) for p in rect(w - .090, h - .090)], M.shop_glass('Picture glass', beads=.30), m)
    brass = M.gold('Brass, tarnished', rough=.45, col='#8C7440')
    for a, dist in ((0, w / 2), (90, h / 2), (180, w / 2), (270, h / 2)):
        k = m @ R('Z', a + r.uniform(-1, 1)) @ T(dist + .010, r.uniform(-.01, .01), .0008)
        b.lathe([(.0125, 0), (.0125, .0016), (0, .0016)], brass, k, seg=14, cap=False); b.box(-.020, .002, -.0125, .0125, 0, .0016, brass, k)
        screw(b, k @ T(0, 0, .0014) @ R('Z', r.uniform(0, 90)), .0050)
    b.to_object(COL)


def shield(w, h, n=14):
    """Flat top, straight shoulders, round foot."""
    foot = [(w / 2 * math.sin(a), h * .10 - h * .60 * math.cos(a)) for a in np.linspace(-math.pi / 2, math.pi / 2, n)]
    return np.array(foot + [(w * .46, h / 2), (-w * .46, h / 2)])


def hexagon(r):
    """Regular hexagon standing on a side."""
    return np.array([(r * math.cos(a), r * math.sin(a)) for a in (math.pi * k / 3 for k in range(6))])


def alarm(b, kind, m):
    """Bell box of a security firm: 'ess', 'white', 'hexagon' or 'yellow'."""
    plastic = lambda name, col: M.paint(col, name='Plastic, ' + name, rough=.28, wear=0)
    white, blue, d = plastic('white', '#D5D3CA'), plastic('blue', '#143A78'), Drawing(key=kind)
    if kind == 'ess':
        moulding(b, shield(.25, .30), [(0, 0), (0, .045), (.010, .062), (.030, .072)], plastic('navy', '#131C3A'), m); face = .072
        b.lathe([(.016, 0), (.016, .012), (.009, .020), (0, .021)], M.plain('#7E1518', .25, name='Strobe, red'), m @ T(0, -.125, .035) @ R('X', 60), seg=12, cap=False)
        d.item(dict(t='ESS', face='LibreBaskerville', cap=.058, w=.150, at=[0, .030], ink='white')); d.item(dict(scrawl=[-.060, -.040, .120, .014], ink='white'))
    elif kind == 'white':
        moulding(b, shield(.19, .29), [(0, 0), (0, .050), (.012, .070), (.026, .076)], white, m); face = .076
        moulding(b, shield(.17, .10) - (0, .115), [(0, 0), (0, .046), (.010, .060)], blue, m)
        d.item(dict(scrawl=[-.050, .030, .100, .020], ink='#5B5C60'))
    else:
        r = .150 if kind == 'yellow' else .135; face = .070
        moulding(b, hexagon(r), [(0, 0), (0, .050), (.012, .066), (.034, face)], plastic('yellow', '#D99A12') if kind == 'yellow' else white, m)
        b.bevel_box(-.050, .050, -r * .87 - .020, -r * .80, .012, .054, blue, .006, m)
        if kind == 'yellow':
            d.item(dict(ink='#143A78', fill=['M -.056 -.030 L .044 -.030 L .058 .030 L -.042 .030 Z'])); d.coat = 1
            d.item(dict(t='ADT', face='ArimoB', cap=.034, w=.076, slant=12, at=[.001, 0], ink='white'))
        else:
            d.item(dict(ink='#143A78', d=['A 0 .030 .022 .022 0 360 Z'], nib=dict(broad=.007))); d.item(dict(scrawl=[-.045, -.030, .090, .016], ink='#143A78'))
    d.lay(b, m @ T(0, 0, face))


def camera(b, m):
    """White bullet camera on a round foot; it looks along the surface, slightly down."""
    white = M.paint('#D5D3CA', name='Plastic, white', rough=.28, wear=0)
    b.lathe([(.045, 0), (.045, .012), (.038, .018), (.016, .022), (.013, .046), (0, .048)], white, m, seg=20, cap=False)
    k = m @ T(0, 0, .062) @ R('Y', 62) @ R('X', 24)
    b.lathe([(.022, -.055), (.028, -.050), (.032, .050), (.033, .070), (.029, .070), (.027, .058)], white, k, seg=20, cap=False)
    b.lathe([(0, -.056), (.022, -.055)], white, k, seg=20, cap=False)
    b.lathe([(.027, .058), (.012, .0575), (.0085, .062), (0, .064)], M.plain('#08080A', .08, name='Camera lens', var=0), k, seg=16, cap=False)


def roundel(b, m):
    """Small green plaque of the people who kept the street on gas; only its first lines could be read."""
    d = Drawing([dict(ink='white', d=['A 0 0 .1005 .1005 0 360 Z'], nib=dict(broad=.0030)), dict(ink='white', d=['A 0 0 .0790 .0790 0 360 Z'], nib=dict(broad=.0026)),
                 dict(t='CECIL COURT', face='ArimoB', cap=.0105, arc=[.0895, 90, 1], w=.110, ink='white'), dict(scrawl=[-.105, 0, .210, .0105], arc=[.0895, 270, -1], ink='white'),
                 dict(t='THE', face='CormorantSC', cap=.0085, at=[0, .056], ink='white'), dict(t='LONDON', face='CormorantSC', cap=.0105, at=[0, .042], ink='white'), dict(t='GASKETEERS', face='CormorantSC', cap=.0105, w=.086, at=[0, .027], ink='white'),
                 *[dict(scrawl=[-w / 2, v, w, .0080], ink='white') for v, w in ((.011, .118), (-.003, .130), (-.017, .108), (-.031, .076), (-.045, .062))]], 'gas roundel')
    moulding(b, pill(.21, .21, 64), [(0, 0), (0, .006), (.0015, .0075)], M.paint('#3F5B3C', name='Enamel, moss green', rough=.18, wear=0), m); d.lay(b, m @ T(0, 0, .0075))


def fittings():
    """Alarm boxes, cameras, letter plates and the small green roundel."""
    plain = {'alarm': 'Alarm box', 'camera': 'Security camera', 'letter plate': 'Letter plate', 'roundel': 'Gas lamp roundel'}
    for q in data()['fittings']:
        kind, at = q['kind'], q['at']; head = kind.split()[0] if kind.startswith('alarm') else kind
        b = Mesh(plain[head] + (f", no. {q['no']}" if 'no' in q else f", pier {q['pier']}"))
        if 'pier' in q: m = upright(pier(q['pier']), at[0], 0, at[1])
        elif q['spot'] == 'cheek': m = cheek_frame(q['no'], *at)
        elif q['spot'] == 'jamb': m = upright(L.bay_matrix(q['no']), geom(q['no'])['win'][0] + at[0], FY - .06, at[1])
        else: m = upright(L.bay_matrix(q['no']), geom(q['no'])['win'][0] + at[0], FY - .057, geom(q['no'])['sill'] - .2125)
        if head == 'alarm': alarm(b, kind.split()[1], m)
        elif kind == 'camera': camera(b, m @ R('Z', q['turn']))
        elif kind == 'roundel': roundel(b, m)
        else:
            brass = M.gold('Brass', rough=.22, col='#C9A24A')
            moulding(b, rect(.170, .044), [(0, 0), (0, .003), (.0015, .0045)], brass, m); b.bevel_box(-.062, .062, -.011, .011, .003, .0075, brass, .002, m)
            for x in (-.076, .076): screw(b, m @ T(x, 0, .0045), .0036, brass)
        b.to_object(COL)


def ironwork():
    """Arms that have lost their sign, small scroll brackets, and the grey tubes in the console slots."""
    for q in data()['bare']: arm(q)
    for q in data()['tubes']:
        b = Mesh('Flagpole tube, pier ' + q['pier']); g = M.paint('#8D908E', name='Tube, grey paint', rough=.4)
        z = 3.60; k = pier(q['pier']) @ T(0, -wall('S', z) + .05, z) @ R('Z', q['turn']) @ R('X', 90 + 32)
        b.lathe([(.0245, 0), (.0245, .52), (.0205, .52), (.0205, .30), (0, .30)], g, k, seg=18, cap=False)
        b.to_object(COL)


# --------------------------------------------------------------------------
def drip_edges():
    """Lower edges of the hanging signs as [((x, y, z), (x, y, z)), ...] in court coordinates."""
    edges = []
    for s in data()['signs']:
        if not s.get('fitted', True): continue
        m, v0 = hinge(s); w, h = s['size']
        if s['shape'] in ('disc', 'stadium'):
            q = [(w / 2 * math.sin(a), v0 - (h - w) / 2 - w / 2 * math.cos(a)) for a in np.radians(np.linspace(-54, 54, 7))]
        else: q = [(-w / 2, v0 - h / 2), (w / 2, v0 - h / 2)]
        p = [tuple(round(c, 4) for c in m @ Vector((u, v - .0005, 0))) for u, v in q]
        edges += zip(p, p[1:])
    return edges


def build():
    """Hang and letter everything, in the collection SIGNS."""
    coll(COL)
    fascias()
    for s in data()['signs']:
        hang(s) if s.get('fitted', True) else arm(s)
    ironwork(); glazing(); cheeks(); notice(); fittings()
    drips(drip_edges(), per_m=22, name='Drops under the signs', collection=COL, seed=26, big=1.15)
    Face.forget()
