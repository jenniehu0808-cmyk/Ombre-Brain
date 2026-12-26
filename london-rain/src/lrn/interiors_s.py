"""What stands in the windows of the south side, odd numbers 1 to 27.

One function per shop, after dated photographs of each window. Most of the
stock comes from goods.py; what only one of these shops owns is made here.
Everything is placed in the shop's own frame: x to the right, y into the
room, z up from the paving. The deck behind the glass runs from about
y .24 to .84; where a grille hangs behind the glass (y .27) nothing stands
in front of y .30.
"""
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import goods as G
from . import layout as L
from . import mats as M
from .core import Mesh, R, S, T, coll, instance, rng, srgb
from .lamps import letters
from .nodes import V, material
from .rooms import DEPTH, ceiling, group, lamp
from .shopfront import FY, geom

SHOPS = {}


def shop(no, name):
    """Register the function that dresses a shop."""
    def keep(fn):
        SHOPS[no] = name, fn
        return fn
    return keep


class Stage:
    """One shop while it is being dressed."""

    def __init__(self, no, name):
        self.no, self.name = no, name
        self.sp = L.shops()[no]; self.g = geom(no, self.sp); self.m = L.bay_matrix(no); self.r = rng('window', no)
        self.x0, self.x1 = self.g['win']; self.cx = (self.x0 + self.x1) / 2
        self.deck = self.g['sill'] - .004; self.side = self.g['half'] - .061; self.top = ceiling(no)
        self.made = []
        for ob in coll('INTERIORS').objects:                      # the broad fill lights of rooms.py have no fitting: keep them out of the drops on the glass
            if ob.type == 'LIGHT' and ob.data.type == 'AREA' and ob.lightgroup == group(no): ob.visible_camera = ob.visible_transmission = False

    def mesh(self, what):
        """Builder for one merged object, finished when the shop is done."""
        b = Mesh(f'{what}, {self.name}'); self.made.append(b)
        return b

    def at(self, x, y, z=None, turn=0.0):
        """A place in the shop, on the deck unless a height is given."""
        return self.m @ T(x, y, self.deck if z is None else z) @ R('Z', turn)

    def wall(self, which, along, z):
        """Where a flat thing hangs: 'left', 'right' (along = y) or 'back' (along = x)."""
        if which == 'back': return self.m @ T(along, DEPTH - .022, z)
        s = -1 if which == 'left' else 1
        return self.m @ T(s * self.side, along, z) @ R('Z', -90 * s)

    def again(self, mesh, m, name=None):
        """One more of a piece that is modelled only once."""
        ob = instance(mesh, 'INTERIORS', name or f'{mesh.name}, {self.name}', m); ob.lightgroup = group(self.no)
        return ob

    def light(self, what, at, watts, temp, bare=True, **kw):
        """Lamp of this shop. The camera and the drops on the glass never see it; bare lamps show in polished things."""
        ob = lamp(self.no, what, at, watts, temp, **kw); ob.visible_camera = ob.visible_transmission = False; ob.visible_glossy = bare
        return ob

    def window_strip(self, watts, temp, win=None, y=FY + .07, what='window strip'):
        """Light behind the ventilator over the glass, thrown down on the display."""
        a, c = win or self.g['win']
        ob = self.light(what, ((a + c) / 2, y, self.g['head'] - .16), watts, temp, kind='AREA', aim=((a + c) / 2, y + .52, 1.2), size=((c - a) * .8, .05))
        ob.data.spread = math.radians(120)

    def jamb_strip(self, x, aim, watts, temp, y=.235):
        """Upright light beside the glass, for flat things that hang close behind it."""
        self.light('jamb strip', (x, y, 1.80), watts, temp, kind='AREA', aim=aim, size=(.04, 1.9))

    def done(self):
        for b in self.made:
            if not b.f: continue
            ob = b.to_object('INTERIORS'); ob.lightgroup = group(self.no); ob.visible_shadow = not b.name.startswith('Lights')


# --------------------------------------------------------------------------
# bookshop fittings
# --------------------------------------------------------------------------
def spine_row(b, m, width, r, h, d, palette, fill=.96):
    """Books at the back of a room: lettered spines with a top and two sides, nothing else."""
    P = G.PALETTES[palette]; x = -width / 2; cloth, pages = G.spine_cloth(), G.finish('pages')
    for t, hh, dd, kw in G._volumes(r, width * fill, h, d, palette):
        uv = G._spine_uv(kw['cell'], kw['ink'], kw['label']); y = r.uniform(0, .008); b.color = kw['col']
        b.quad((x, y, 0), (x + t, y, 0), (x + t, y, hh), (x, y, hh), cloth, m, [uv(0, 0), uv(1, 0), uv(1, 1), uv(0, 1)])
        b.add([(x, y, 0), (x, y, hh), (x, y + dd, hh), (x, y + dd, 0), (x + t, y, 0), (x + t, y, hh), (x + t, y + dd, hh), (x + t, y + dd, 0)], [(0, 1, 2, 3), (7, 6, 5, 4)], G.finish('cloth'), m)
        G.tint(b, r.choice(P['edges'])); b.quad((x, y, hh - .003), (x + t, y, hh - .003), (x + t, y + dd, hh - .003), (x, y + dd, hh - .003), pages, m); x += t + .0006
    b.color = None


def book_wall(b, m, w, h, d, rows, r, wood='mahogany', palette='modern', bays=1, cornice=0.0, plinth=.12, gaps=.12, base=0.0):
    """Tall case of books against a wall, back at y = 0 and front towards -Y.

    rows: books per bay from bottom to top; cornice: how far a moulded head
    steps out; gaps: share of the compartments that are half empty; base:
    height of the first shelf, with cupboards below.
    """
    wd = G.finish(wood); W = w / bays; z0 = max(plinth, base)
    b.box(-w / 2, w / 2, -.012, 0, 0, h, wd, m); b.box(-w / 2, w / 2, -d + .02, -.01, 0, z0, wd, m)
    if base:
        for i in range(bays): b.bevel_box(-w / 2 + i * W + .05, -w / 2 + (i + 1) * W - .05, -d + .006, -d + .022, plinth + .04, base - .05, wd, .008, m)
    for i in range(bays + 1): b.bevel_box(-w / 2 + i * W - .014, -w / 2 + i * W + .014, -d, 0, 0, h, wd, .003, m)
    for k in range(3 if cornice else 1):
        o = cornice * (k + 1) / 3; b.bevel_box(-w / 2 - .014 - o, w / 2 + .014 + o, -d - .010 - o, 0, h + k * .035, h + (k + 1) * .035, wd, .010 if cornice else .004, m)
    pitch = (h - z0 - .03) / rows
    for j in range(rows):
        z = z0 + j * pitch; b.bevel_box(-w / 2, w / 2, -d + .006, -.01, z - .010, z + .012, wd, .002, m)
        for i in range(bays):
            c = m @ T(-w / 2 + (i + .5) * W, -d + .03, z + .013); half = r.random() < gaps
            spine_row(b, c @ T(-W * .22 if half else 0, 0, 0), (W - .034) * (.5 if half else 1), r, (pitch * .62, pitch - .035), (d * .5, d * .8), palette, r.uniform(.9, .99))
            if half and pitch > .27: G.face_book(b, c @ T(W * .22, .07, 0), r.choice(G.covers('jacket') if palette == 'modern' else G.covers('cloth', 'leather', 'paper')), min(.23, pitch - .04), 9, stand=None)


def on_view(b, m, i, size=.235, tilt=9, sticker=True):
    """First edition face out in a clear sleeve; the shop's round price label is on the jacket."""
    w, h = G.face_book(b, m, i, size, tilt, .026, None)
    if sticker:
        r = rng('label', i); k = m @ R('X', -tilt) @ T(w * r.choice((-.24, .26)), -.0272, h * r.choice((.20, .22, .70))) @ R('X', 90)
        G.tint(b, '#F4F1E8'); b.lathe([(.0165, 0), (0, .0004)], G.finish('cardglass'), k, seg=18, cap=False); b.color = None


def view(i, size=.235, sticker=True):
    """Mesh of a book on view, made once per title and size."""
    return G.piece(f"{G.COVERS['covers'][i]['title']}, {'signed' if sticker else 'plain'}, {size * 1000:.0f} mm", on_view, i, size, 9, sticker)


def cubes(b, m, columns, cell=(.30, .30, .20)):
    """Display of clear acrylic cells held together by steel buttons, as in the Goldsboro
    windows. columns: how many cells stand on each other, from left to right. Centred on
    x = 0, front at y = 0. Returns {(column, row): matrix on the floor of that cell}."""
    w, h, d = cell; sheet, edge = G.finish('dome'), M.plain('#C9DDD2', .12, name='Cut edge of acrylic', var=0); steel = M.metal('Steel hinge', '#9A9C9A', .4)
    x0 = -w * len(columns) / 2; out, nodes = {}, set()
    for i in range(len(columns) + 1):
        tall = max(columns[i - 1] if i else 0, columns[i] if i < len(columns) else 0); x = x0 + i * w
        b.quad((x, 0, 0), (x, d, 0), (x, d, tall * h), (x, 0, tall * h), sheet, m); b.box(x - .002, x + .002, -.001, .001, 0, tall * h, edge, m); nodes |= {(i, k) for k in range(tall + 1)}
    for i, n in enumerate(columns):
        for k in range(n + 1):
            a, c = x0 + i * w, x0 + (i + 1) * w; b.quad((a, 0, k * h), (c, 0, k * h), (c, d, k * h), (a, d, k * h), sheet, m); b.box(a, c, -.001, .001, k * h - .002, k * h + .002, edge, m)
            if k < n: out[i, k] = m @ T((a + c) / 2, d * .62, k * h + .003)
    for i, k in nodes: b.lathe([(.009, 0), (.009, .010), (.006, .012), (0, .012)], steel, m @ T(x0 + i * w, .004, k * h) @ R('X', 90), seg=8)
    return out


def copies(b, m, i, n, size=.235, r=None):
    """A few flat copies of one title, spines to the street. Returns the height of the pile."""
    c = G.COVERS['covers'][i]; board = G.shade(c['board'], 1.1); z = 0.0; ink = 1 if sum(board) > .75 else 2; r = r or rng('copies', i)
    for _ in range(n):
        t = .026; G.book(b, m @ T(r.uniform(-.004, .004), 0, z + t) @ R('Z', r.uniform(-2, 2)) @ T(-size / 2, -.075, 0) @ R('Y', 90), t, size, .155, board, 64 + i % 22, ink, 0, '#EEE6D2', .07); z += t + .0006
    return z


def notice(b, m, w, h, lines, paper='#F1ECDF', ink='#1A1714', frame=None, tilt=8):
    """Printed card, on its own or in a narrow frame, leaning back a little.
    lines: [(text, font, capital height, distance of the line below the top)]."""
    k = m @ R('X', -tilt)
    if frame: b.bevel_box(-w / 2 - .016, w / 2 + .016, -.004, .010, -.016, h + .016, G.finish(frame), .004, k)
    G.tint(b, paper); b.box(-w / 2, w / 2, -.0048, -.0040, 0, h, G.finish('cardglass' if frame else 'card'), k); b.color = None
    for text, font, cap, down in lines:
        letters(b, text, font, lambda x, y, z: (x, -.0052, h - down + y), M.plain(ink, .6, name='Printer\'s ink ' + ink, var=0), k, height=cap, res=1)


def sash(b, m, w, h, frame, pane, bars=1):
    """Old sash window seen from inside at night: a blind or frosted panes in a moulded frame."""
    f = M.plain(frame, .45, name='Window joinery ' + frame, var=.08)
    for a in ((-w / 2 - .09, -w / 2, 0, h), (w / 2, w / 2 + .09, 0, h), (-w / 2 - .09, w / 2 + .09, h, h + .11), (-w / 2 - .11, w / 2 + .11, -.05, 0)): b.bevel_box(a[0], a[1], -.05, 0, a[2], a[3], f, .010, m)
    b.quad((-w / 2, -.012, 0), (w / 2, -.012, 0), (w / 2, -.012, h), (-w / 2, -.012, h), pane, m)
    for z in (.02, h * .5, h - .02): b.bevel_box(-w / 2, w / 2, -.034, -.012, z - .022, z + .022, f, .005, m)
    for i in range(bars + 2): x = -w / 2 + w * i / (bars + 1); b.bevel_box(x - .016, x + .016, -.030, -.012, 0, h, f, .005, m)


def globe_lamps(s, places, glow, rad=.115):
    """Opal globes on drop rods. glow 0 leaves them off: white glass that only catches the light."""
    b = s.mesh('Lights' if glow else 'Globe lamps'); rod = M.plain('#C9C6BC', .3, name='Lamp rod, white')
    opal = M.glow(f'Opal globe, {glow:g}', temp=2700, strength=glow, sample=False, camera=glow * .5) if glow else M.plain('#EDEAE0', .08, name='Opal glass, off', var=0)
    for x, y, z in places:
        b.sphere((x, y, z), rad, opal, s.m, seg=24, rings=14); b.lathe([(.030, .97 * rad), (.034, rad), (.030, rad + .035), (.006, rad + .04)], rod, s.m @ T(x, y, z), seg=14)
        b.tube([(x, y, z + rad), (x, y, s.top)], .005, rod, s.m, seg=6); b.lathe([(.045, 0), (.040, .02), (0, .02)], rod, s.m @ T(x, y, s.top - .02), seg=14)


# --------------------------------------------------------------------------
# clothes, modelled with the clay tools of goods.py at life size: hem at z 0, neck at .76
# --------------------------------------------------------------------------
HEIGHTS = (.0, .16, .34, .50, .60, .66, .71, .76)
WIDTHS, DEPTHS = (.222, .212, .188, .206, .212, .176, .108, .062), (.128, .120, .104, .124, .114, .090, .066, .056)


def _trunk(P, flat=1.0, grow=0.0, crease=0.0):
    """Body of a jacket: an oval whose width and depth change with height, creased at the waist."""
    x, y, z = P.T; a = np.interp(z, HEIGHTS, WIDTHS) + grow; d = np.interp(z, HEIGHTS, DEPTHS) * flat + grow
    waist = .004 * np.sin(z * 52 + 3 * np.sin(x * 14) + 1.5 * np.sign(x)) * np.exp(-((z - .33) / .10) ** 2); hem = .012 * np.sin(x * 38 + z * 9) * np.clip(.22 - z, 0, .22)
    return np.maximum((np.hypot(x / a, y / d) - 1) * np.minimum(a, d) * .85 + crease * (waist + hem), np.maximum(-z, z - .765))


def _sleeves(P, hang=0.0, cuff=.045, thin=0.0):
    """Two set-in sleeves. hang 1 lets them drop straight, as on a hanger."""
    z = P[:, 2]; out = []
    for s in (-1, 1):
        elbow, wrist = (s * (.250 - .010 * hang), .012, .360), (s * (.240 - .008 * hang), -.050 * (1 - hang) + .004, .01)
        d = G.join(G.cap(P, (s * .176, .004, .622), elbow, .073 - thin, .055 - thin), G.cap(P, elbow, wrist, .055 - thin, .046 - thin), .02)
        out.append(np.maximum(d + .0035 * np.sin(z * 60 + 2 * np.sin(P[:, 1] * 30)) * np.exp(-((z - .37) / .07) ** 2), cuff - z))
    return np.minimum(*out)


def _sewn(body, sleeves, z):
    """Set the sleeves into the shoulder; lower down they only touch the body."""
    return G.join(body, sleeves, .002 + .022 * np.clip((z - .46) / .10, 0, 1))


def _neckline(P, low, wide=.088):
    """The V between the lapels as a cutter, and its half width at every height."""
    x, y, z = P.T; v = wide * np.clip((z - low) / (.70 - low), 0, 1.15); return np.maximum(np.maximum(np.abs(x) - v, y + .01), low - z), v


def _jacket(P, flat, hang, low, breast):
    """Tailored jacket with notched lapels and flap pockets. breast moves the front edge over for a double-breasted cut."""
    x, y, z = P.T; side = np.abs(x); cut, v = _neckline(P, low); shell = lambda up, thick: np.abs(_trunk(P, flat, up)) - thick
    skirt = np.maximum(np.maximum(np.abs(x - .012) - .075 * np.clip((.13 - z) / .13, 0, 1) ** 1.6, y), z - .13)
    d = np.maximum(np.maximum(_sewn(_trunk(P, flat, 0, 1), _sleeves(P, hang), z), -cut), -skirt)
    wide = np.interp(z, (low, .54, .598, .604, .70, .76), (.004, .074, .088, .052, .046, .034)); notch = np.maximum(np.abs(z - .60 + .35 * (side - v - .055)) - .0045, .034 - side + v)
    lapel = np.maximum(np.maximum(np.maximum(shell(.0065, .0045), np.abs(side - v - wide / 2) - wide / 2), np.maximum(y + .004, low + .004 - z)), -notch)
    edge = np.maximum(np.maximum(shell(.004, .003), np.abs(x - .012 - breast) - .0016 - .5 * breast), np.maximum(np.maximum(y, z - low - .02), .10 - z))
    flaps = np.maximum(shell(.006, .0035), np.maximum(np.maximum(np.abs(side - .118) - .058, np.abs(z - .188) - .021), y)); return np.min([d, lapel, edge, flaps], 0)


def _shirt(P, flat, low):
    """What shows between the lapels: shirt front, neckband and two collar points."""
    x, y, z = P.T; band = np.maximum(np.abs(np.hypot(x, (y - .004) / max(.5, flat)) - .058) - .004, np.abs(z - .752) - .020)
    points = [G.moved(lambda Q: G.block(Q, (0, 0, 0), (.030, .004, .024), .003), (s * .034, -.070 * flat - .012, .716), 1, s * 24, 24, s * 26)(P) for s in (-1, 1)]
    return np.min([np.maximum(_trunk(P, flat, -.012), low - .03 - z), band] + points, 0)


def _tie(P, flat, low):
    x, y, z = P.T; half = np.interp(z, (low - .02, .60, .688), (.036, .021, .012)); front = -(np.interp(z, HEIGHTS, DEPTHS) * flat - .012)
    return np.minimum(np.maximum(np.maximum(np.abs(x) - half, np.abs(y - front + .004) - .005), np.maximum(z - .688, low - .03 - z)), G.ell(P, (0, -.066 * flat - .016, .705), (.019, .012, .019)))


def _tunic_trim(P, flat):
    """Standing collar, cuffs and shoulder straps of a parade tunic."""
    x, y, z = P.T; collar = np.maximum(np.abs(np.hypot(x, (y - .004) / max(.55, flat)) - .067) - .006, np.abs(z - .748) - .036); cuffs = np.maximum(_sleeves(P, 1.0, .043, -.003), z - .120 + .25 * np.abs(np.abs(x) - .235))
    straps = np.maximum(np.abs(_sewn(_trunk(P, flat, .004), _sleeves(P, 1.0, .045, -.004), z)) - .003, np.maximum(np.abs(y) - .022, .655 - z)); return np.min([collar, cuffs, np.maximum(straps, .07 - np.abs(x))], 0)


def _chevrons(P):
    """Three sergeant's stripes on each sleeve."""
    x, y, z = P.T; across = np.abs(np.abs(x) - .222); stripe = np.abs((z - .455 - .55 * across + .015) % .030 - .015) - .0065
    return np.maximum(np.maximum(np.abs(_sleeves(P, 1.0, .045, -.004)) - .003, stripe * .8), np.maximum(np.maximum(across - .046, y + .012), np.abs(z - .470 - .55 * across) - .044))


def garment(b, m, kind, cloth, flat=1.0, shirt='#EEE9DC', tie=None, buttons='#1B1816', double=False, tris=5200):
    """A 'jacket', 'waistcoat' or 'tunic' holding its shape on a stand (flat 1) or hanging against a wall (about .55)."""
    lo, hi = (-.33, -.18, -.01), (.33, .17, .80); hang = float(flat < 1); low = dict(jacket=.30 if double else .34, waistcoat=.37, tunic=.8)[kind]
    if kind == 'tunic':
        parts = [('coat', lambda P: _sewn(_trunk(P, flat, 0, 1), _sleeves(P, 1.0), P[:, 2]), lo, hi, .009, tris, 'felt', cloth), ('trim', lambda P: _tunic_trim(P, flat), lo, hi, .007, tris // 3, 'felt', '#15151C'), ('stripes', _chevrons, lo, hi, .006, tris // 5, 'felt', '#D2A94A')]
    elif kind == 'waistcoat':
        parts = [('coat', lambda P: np.maximum(np.maximum(_trunk(P, flat, .004, .6), .10 - P[:, 2]), -_neckline(P, low, .105)[0]), lo, hi, .009, tris // 2, 'felt', cloth), ('sleeves', lambda P: _sewn(np.maximum(_trunk(P, flat, -.008), .12 - P[:, 2]), _sleeves(P, hang, .04, .010), P[:, 2]), lo, hi, .010, tris // 2, 'cloth', shirt)]
    else: parts = [('coat', lambda P: _jacket(P, flat, hang, low, .055 * double), lo, hi, .0065, tris, 'felt', cloth)]
    if kind != 'tunic': parts.append(('shirt', lambda P: _shirt(P, flat, low), (-.14, -.17, .28), (.14, .10, .79), .0065, tris // 5, 'cloth', shirt))
    if tie: parts.append(('tie', lambda P: _tie(P, flat, low), (-.06, -.17, .28), (.06, .02, .74), .005, tris // 12, 'velvet', tie))
    G.model(b, m, ('garment', kind, flat, double, tris), parts, 1.0)
    rows = dict(tunic=[(.022, z) for z in (.10, .18, .26, .34, .42, .50, .58, .66)], waistcoat=[(.012, z) for z in (.14, .20, .26, .32)], jacket=[(x, z) for x in (-.035, .078) for z in (.20, .285)] if double else [(.012, .22), (.012, .31)])[kind]
    G.tint(b, buttons)
    for x, z in rows:
        y = -np.interp(z, HEIGHTS, DEPTHS) * flat * math.sqrt(1 - (x / np.interp(z, HEIGHTS, WIDTHS)) ** 2) - .006; b.sphere((x, y, z), .008, G.finish('brass' if kind == 'tunic' else 'china'), m, seg=8, rings=5, squash=(1, .55, 1))
    b.color = None


def tailors_stand(b, m, h=1.15, neck=.76):
    """Turned pole and tripod foot of a dummy with its hem at height h, and the wooden cap on the neck."""
    wd = G.finish('oak'); b.lathe([(.030, .10), (.022, .16), (.016, .20), (.016, h - .06), (.024, h - .02), (.024, h + .02)], wd, m, seg=14); b.lathe([(.056, h + neck), (.060, h + neck + .006), (.054, h + neck + .022), (.020, h + neck + .034), (.013, h + neck + .044), (.020, h + neck + .062), (0, h + neck + .070)], wd, m, seg=20)
    G.tint(b, '#CDBE9E'); b.lathe([(.053, h + neck - .06), (.053, h + neck + .002)], G.finish('cloth'), m, seg=20, cap=False); b.color = None
    for i in range(3): b.tube(G.spline3([(.012, 0, .20), (.07, 0, .17), (.15, 0, .06), (.19, 0, .012)], 4), .013, wd, m @ R('Z', 30 + i * 120), seg=8)


# --------------------------------------------------------------------------
# nos. 23, 25 and 27, Goldsboro Books
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# furniture and fittings of several shops
# --------------------------------------------------------------------------
def shelf(b, m, w, d, mat='white', thick=.022, brackets=0):
    """Shelf fixed to a wall: back at y = 0, top at z = 0."""
    b.bevel_box(-w / 2, w / 2, -d, 0, -thick, 0, G.finish(mat), .003, m)
    for i in range(brackets):
        x = -w / 2 + w * (i + .5) / brackets; b.add([(x + o, y, z) for o in (-.009, .009) for y, z in ((0, -thick), (-d * .8, -thick), (-d * .72, -thick - .02), (-.03, -thick - d * .75), (0, -thick - d * .8))],
                                                      [(4, 3, 2, 1, 0), (5, 6, 7, 8, 9), (1, 2, 7, 6), (2, 3, 8, 7), (3, 4, 9, 8)], G.finish(mat), m)


def glass_shelf(b, m, w, d):
    """Plate glass shelf with its bright front edge; top at z = 0, front at y = 0."""
    b.quad((-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, d, 0), (-w / 2, d, 0), G.finish('dome'), m); b.box(-w / 2, w / 2, -.0015, .0015, -.007, 0, M.plain('#BFD8CB', .10, name='Cut edge of glass', var=0), m)
    for x in (-w * .42, w * .42): b.bevel_box(x - .008, x + .008, .01, d, -.020, -.008, M.metal('Steel hinge', '#9A9C9A', .4), .002, m)


def vitrine(b, m, w, d, h, shelves, wood='ebony', base=.0):
    """Glazed cabinet, front at y = 0. base: height of a solid plinth. Returns the shelf heights."""
    wd, gl = G.finish(wood), G.finish('dome'); q = .022
    if base: b.bevel_box(-w / 2, w / 2, 0, d, 0, base, wd, .004, m)
    for x in (-w / 2, w / 2 - q):
        for y in (0, d - q): b.bevel_box(x, x + q, y, y + q, base, h, wd, .003, m)
    for z in (base, h - q * 1.6): b.bevel_box(-w / 2 - .006, w / 2 + .006, -.006, d + .006, z, z + q * 1.6, wd, .005, m)
    for x in (-w / 2 + q / 2, w / 2 - q / 2): b.quad((x, 0, base), (x, d, base), (x, d, h), (x, 0, h), gl, m)
    b.quad((-w / 2, q / 2, base), (w / 2, q / 2, base), (w / 2, q / 2, h), (-w / 2, q / 2, h), gl, m); zs = [base + (h - base) * i / shelves for i in range(shelves)]
    for z in zs[1:]: glass_shelf(b, m @ T(0, q, z), w - q, d - 1.5 * q)
    return [z + (q * 1.6 if not i else 0) for i, z in enumerate(zs)]


def mounted(b, m, index, w, margin=.075, h=None, paper='#EDE5D0', sleeve=True):
    """Print or map in a cream card mount, its foot at z = 0. Returns the height."""
    ar = G.picture_aspect(index); pw = w - 2 * margin; h = h or pw / ar + 2.15 * margin; ph = h - 2.15 * margin; G.tint(b, paper); b.box(-w / 2, w / 2, 0, .003, 0, h, G.finish('card'), m)
    G.tint(b, '#FFFDF5'); g = .003; b.quad((-pw / 2 - g, -.0004, margin * 1.15 - g), (pw / 2 + g, -.0004, margin * 1.15 - g), (pw / 2 + g, -.0004, margin * 1.15 + ph + g), (-pw / 2 - g, -.0004, margin * 1.15 + ph + g), G.finish('card'), m); b.color = None
    p = G.PICTURES['pictures'][index]; G.panel(b, m, -pw / 2, pw / 2, margin * 1.15, margin * 1.15 + ph, -.0010, G.print_paper('sleeve' if sleeve else 'loose'), G._window(p['rect'], G.PICTURES['size'], pw / ph)); return h


def thread(b, pts, mat, r=.0012):
    b.tube(pts, r, mat, seg=4)


def fairy_lights(b, r, m, path, per_m=16, size=.0042, temp=2300):
    """Warm pin lights on a fine wire along a path, each a tiny eight-sided drop."""
    P = [np.array(p, float) for p in path]; wire = M.metal('Copper wire', '#8A5A34', .35); g = M.glow(f'Pin light {temp}', temp=temp, strength=130, sample=False, camera=26); b.tube([tuple(p) for p in P], .0007, wire, m, seg=3)
    for p, q in zip(P, P[1:]):
        for i in range(max(1, round(np.linalg.norm(q - p) * per_m))):
            c = p + (q - p) * r.random() + np.array([r.uniform(-.006, .006) for _ in range(3)]); b.add([tuple(c + np.array(o) * size) for o in ((1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0), (0, 0, 1.5), (0, 0, -1.5))], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (1, 0, 5), (2, 1, 5), (3, 2, 5), (0, 3, 5)], g, m)


def fir(b, r, m, path, reach=.055, per_m=900, droop=.3):
    """Fir greenery along a path: single needles, thick enough to hide the wire."""
    P = [Vector(p) for p in path]; green = [M.plain(c, .5, name='Fir ' + c, var=.2) for c in ('#1F3A22', '#2C4A2A', '#16301C')]; b.tube(P, reach * .16, M.plain('#2A2116', .9, name='Twig'), m, seg=5)
    for p, q in zip(P, P[1:]):
        d = q - p; ln = d.length; d.normalize(); u = d.orthogonal().normalized(); w = d.cross(u)
        for _ in range(int(ln * per_m)):
            a = r.uniform(0, 2 * math.pi); out = u * math.cos(a) + w * math.sin(a); c = p + d * ln * r.random(); tip = c + (out + d * r.uniform(.3, .9)).normalized() * reach * r.uniform(.6, 1.1) - Vector((0, 0, droop * reach * r.random())); s = d.cross(out) * .0022
            b.add([c - s, c + s, tip], [(0, 1, 2)], green[int(r.random() * 3)], m)


def small_tree(b, lights, r, m, h=.62):
    """Little dressed fir in a pot, for a counter or a window corner."""
    G.tint(b, '#8E3A26'); b.lathe([(.055, 0), (.075, .10), (.082, .10), (.082, .125), (.070, .125), (.068, .105), (0, .100)], G.finish('china'), m, seg=20); b.color = None; b.tube([(0, 0, .1), (.004, .003, h * .6), (0, 0, h)], [.010, .006, .002], M.plain('#2A2116', .9, name='Twig'), m, seg=6); tips = []
    for i in range(34):
        t = (i + .5) / 34; z = .15 + (h - .17) * t; ln = h * .36 * (1 - t) ** .85 + .02; a = i * 2.39996; p = (0, 0, z + .02); q = (ln * math.cos(a), ln * math.sin(a), z - ln * .18); fir(b, r, m, [p, tuple((x + y) / 2 + (0, 0, .012)[k] for k, (x, y) in enumerate(zip(p, q))), q], .034, 700); tips.append(q)
    for j, (x, y, z) in enumerate(tips):
        if j % 3 == 0: G.tint(b, r.choice(('#A3201F', '#C9A03C', '#C9A03C', '#E9E4D6'))); b.sphere((x, y, z - .016), .012, G.finish('china'), m, seg=10, rings=6)
    b.color = None; b.sphere((0, 0, h + .012), .012, G.finish('gilt'), m, seg=6, rings=3)
    fairy_lights(lights, r, m, [(1.02 * h * .36 * (1 - t) ** .85 * math.cos(t * 34) + .012 * math.cos(t * 34), 1.02 * h * .36 * (1 - t) ** .85 * math.sin(t * 34) + .012 * math.sin(t * 34), .15 + (h - .17) * t - .03 * (1 - t)) for t in [i / 40 for i in range(41)]], 20, .0034)


def closed_card(b, m, w=.20):
    """The card most shops leave in the window for the week."""
    notice(b, m, w, w * .68, (('Closed for Christmas', 'LibreCaslonItalic', w * .072, w * .20), ('Back on', 'LibreCaslonText', w * .045, w * .35), ('2 January', 'LibreCaslonText', w * .098, w * .50)), tilt=14)


def parcel(b, r, m, w, d, h, paper='#A9824F', ribbon='#8E1F26'):
    """Wrapped book or box with a ribbon round it."""
    b.bevel_box(-w / 2, w / 2, -d / 2, d / 2, 0, h, M.plain(paper, .62, name='Wrapping paper ' + paper, var=.2), .004, m); G.tint(b, ribbon); vel = G.finish('velvet'); e = .0012
    b.box(-.007, .007, -d / 2 - e, d / 2 + e, -e, h + e, vel, m); b.box(-w / 2 - e, w / 2 + e, -.007, .007, -e, h + e, vel, m)
    for s in (-1, 1): b.tube([(0, 0, h + .002), (s * .022, .008, h + .020), (s * .036, .002, h + .012), (s * .018, -.004, h + .003), (0, 0, h + .002)], .0032, vel, m, seg=5)
    b.color = None


def pots(b, m, r, width, n, h=(.09, .20)):
    """A crowd of small china and bronze for a shelf at the back: simple turned shapes, no two alike."""
    for i in range(n):
        x = -width / 2 + width * (i + r.uniform(.25, .75)) / n; hh = r.uniform(*h); w = hh * r.uniform(.22, .42); neck = w * r.uniform(.25, .8); G.tint(b, r.choice(('#E6E1D2', '#2F4A86', '#5A2E1A', '#B98A3A', '#7A1F22', '#D9C9A0', '#26201C', '#3E6A5A'))); c = r.random()
        prof = [(w * .5, 0), (w * .55, hh * .04), (w * .40, hh * .10), (w * r.uniform(.7, 1.0), hh * r.uniform(.35, .55)), (neck, hh * .80), (neck * r.uniform(.9, 1.5), hh), (0, hh * .99)] if c < .7 else [(w * .5, 0), (w * .5, hh * .12), (w * .25, hh * .16), (w * .42, hh * .5), (w * .22, hh * .74), (w * .26, hh * .88), (0, hh)]
        b.lathe(prof, G.finish('china' if c < .85 else 'gilt'), m @ T(x, r.uniform(-.03, .03), 0), seg=9)
    b.color = None


TITLES = lambda *words: [G.cover_named(w) for w in words]


@shop(25, 'Goldsboro Books, no. 25')
def goldsboro_25(s):
    """Signed first editions in clear cells, a novel about the sun at eye level, mahogany cases behind."""
    b = s.b = s.mesh('Window display'); room = s.mesh('Back of the shop'); r = s.r; white = M.plain('#E9E0CC', .6, name='Shelf paint, white')
    b.bevel_box(s.x0 + .06, s.x1 - .04, .790, .810, s.deck, 1.16, white, .004, s.m)                       # low screen behind the two bottom rows
    cell = cubes(b, s.at(s.cx + .05, .40), (3, 3, 4, 4), (.30, .312, .20))
    fill_cells(s, cell, {(0, 0): 'Walks', (1, 0): 'Scarlet|Rain', (2, 0): 'Dubliners|Dalloway', (3, 0): 'Dracula|Moonstone', (0, 1): 'Dorian|Jane', (1, 1): 'Invisible', (2, 1): '+Lighthouse', (3, 1): 'Night and Day',
                        (0, 2): 'Waste|Orlando', (1, 2): '+Klara', (2, 2): '84 Charing|Turn of', (3, 2): 'Frankenstein|Wuthering', (2, 3): 'Prejudice|Raven', (3, 3): 'Shropshire'})
    notice(b, s.at(s.cx - .24, .52, s.deck + .940), .27, .20, (('SIGNED', 'Goudy1911', .026, .050), ('FIRST EDITIONS', 'Goudy1911', .017, .095), ('Every copy signed by its author', 'LibreCaslonItalic', .0085, .135)), frame='pine')
    # the room: two mahogany cases on the right, blinds at the back, a desk with the last parcels
    book_wall(room, s.wall('right', 1.74, .06), 1.10, 2.46, .38, 7, r, 'mahogany', 'modern', 3, .075, base=.55); book_wall(room, s.wall('right', 2.95, .06), 1.10, 2.26, .34, 6, r, 'mahogany', 'modern', 3, .06, base=.55)
    amber = M.plain('#C99A55', .8, name='Linen blind, amber', var=.2)
    for x in (-.80, .05): sash(room, s.wall('back', x, 1.02), .58, 1.42, '#A9B0A2', amber)
    room.bevel_box(-1.15, .35, 2.45, 3.05, .06, .98, M.plain('#6F7568', .5, name='Counter paint, sage'), .006, s.m); room.bevel_box(-1.19, .39, 2.41, 3.09, .98, 1.015, G.finish('mahogany'), .006, s.m)
    for x, n in ((-.85, 6), (-.45, 4)): G.book_stack(room, s.at(x, 2.66, 1.016, r.uniform(-12, 12)), r, n, 'modern')
    parcel(room, r, s.at(.10, 2.68, 1.016, 9), .25, .18, .06); parcel(room, r, s.at(.12, 2.68, 1.077, -6), .22, .16, .04, '#23304E', '#D9C48A'); [room.lathe([(.024, 0), (.024, .62)], M.plain(c, .5, name='Roll of paper ' + c, var=.05), s.at(-.02 + .055 * i, 2.52 + .02 * i, 1.04) @ R('Y', 90) @ T(0, 0, -.3), seg=12) for i, c in enumerate(('#A9824F', '#7A1A22'))]; closed_card(b, s.at(s.x0 + .19, .40, None, 12), .19)
    s.window_strip(36, 3500); spots = s.mesh('Lights, jamb')
    for i in range(5): spots.lathe([(.020, 0), (.020, .012), (0, .014)], M.glow('Jamb spot', temp=2800, strength=40, sample=False, camera=9), s.m @ T(s.x1 - .075, .245, 1.25 + i * .34) @ R('Z', -40) @ R('X', 90), seg=12)
    globe_lamps(s, ((-.02, 1.35, 2.30), (-.14, 2.0, 2.30), (-.26, 2.65, 2.30)), 5); s.light('opal globes', (-.14, 2.0, 2.30), 9, 2700, False, size=.125)


# --------------------------------------------------------------------------
# no. 9, Mark Sullivan & Son
# --------------------------------------------------------------------------
def trinkets(b, m, r, w, d, n):
    """Carpet of enamel boxes, pill boxes and small china on the front of the deck, some on top of others."""
    china, gilt = G.finish('china'), G.finish('gilt')
    for i in range(n):
        x, y, a = (i + r.random()) / n * w - w / 2, (i * .618 % 1) * d, r.uniform(.017, .036); h = a * r.uniform(.45, .95); k = m @ T(x, y, .024 if r.random() < .14 else 0) @ R('Z', r.uniform(0, 180)) @ S(1, r.uniform(.62, 1.0), 1)
        G.tint(b, r.choice(('#1F3F7A', '#F0EBDD', '#8E1F2A', '#2E6A52', '#E3C98A', '#16161A', '#5E8FB0', '#C98FA0', '#F0EBDD', '#27407E')))
        b.lathe([(a, 0), (a, h * .60)], china, k, seg=9, cap=False); b.lathe([(a * 1.05, h * .58), (a * 1.05, h * .72)], gilt, k, seg=9, cap=False); b.lathe([(a, h * .72), (a * .85, h * .95), (0, h * 1.08)], china, k, seg=9)
    b.color = None


@shop(9, 'Mark Sullivan')
def mark_sullivan(s):
    """Marble heads in a row, bronzes on the ledge, silhouettes up the side, two painted officers, a tan-sailed yacht."""
    b, room, r = s.mesh('Window display'), s.mesh('Back of the shop'), s.r; wall = M.plain(s.sp['wall'], .7, name=f"Wall paint {s.sp['wall'].upper()}", var=.12); white = 'white'
    # lining of the window on the left, hung with miniatures; the officers stand above them
    x = s.x0 + .035; b.quad((x, .30, s.deck), (x, 1.12, s.deck), (x, 1.12, 3.0), (x, .30, 3.0), wall, s.m); b.quad((x - .02, 1.12, s.deck), (x - .02, .30, s.deck), (x - .02, .30, 3.0), (x - .02, 1.12, 3.0), wall, s.m); side = s.m @ T(x + .001, 0, 0) @ R('Z', 90)
    for i in range(6):                                                                     # each column hangs on its own cord, so the rows wander
        y, z, n = .375 + i * .124 + r.uniform(-.006, .006), 2.02 + r.uniform(-.035, .02), i * 7
        while z > .90:
            q = r.choice((.86, .96, 1.0, 1.0, 1.08, 1.26)); z -= .115 * q; kind = ('black', False) if q < 1.2 or r.random() < .6 else ('gilt',); n += 1
            if r.random() < .95: s.again(G.piece(f'Miniature {n % 16}, {kind[0]} frame', G.miniature, n, .115, *kind), side @ T(y, 0, z) @ R('Y', r.gauss(0, 1.3)) @ S(q))
            z -= r.uniform(.018, .034)
    G.framed(b, side @ T(.70, 0, 2.03), G.picture('scholar'), .15, .19, style='black', mount=.02)
    officer, bracket = G.piece('Staffordshire officer', G.officer, .33, '#24407E'), G.piece('Carved bracket', G.wall_bracket, .15, .21, 'darkoak')
    for y, t in ((.52, 38), (.90, 62)): s.again(bracket, side @ T(y, 0, 2.24)); s.again(officer, s.m @ T(x + .085, y, 2.241) @ R('Z', t))
    # the deck: small boxes in front, the white row behind them
    G.tint(b, '#2B1712'); b.quad((s.x0 + .04, .30, s.deck + .001), (s.x1 - .03, .30, s.deck + .001), (s.x1 - .03, .835, s.deck + .001), (s.x0 + .04, .835, s.deck + .001), G.finish('felt'), s.m); trinkets(b, s.at(s.cx, .325, s.deck + .002), r, 1.98, .24, 150); pots(b, s.at(s.cx, .545), r, 1.8, 15, (.05, .10)); heads = {k: G.piece(f'Marble bust, {k}', G.bust, k, .27, 'marble', 0, 2600) for k in G.BUSTS}
    lady, man = G.piece('Parian lamp bearer', G.figure, 'lampbearer', .30, 'parian', 0, 2600), G.piece('Bronze walker', G.figure, 'walker', .40, 'bronze', 0, 3200)
    row = (('goddess', .82), (lady, .86), ('composer', .96), ('poet', .88), (lady, 1.0), ('maestro', 1.05), ('philosopher', .92), ('general', 1.06), ('composer', .84), ('goddess', 1.02), (lady, .92))
    for i, (k, q) in enumerate(row): s.again(heads[k] if k in heads else k, s.at(s.x0 + .17 + i * .173 + r.uniform(-.012, .012), .69 + r.uniform(-.03, .035), None, r.uniform(-28, 28)) @ S(q))
    # ledge above them with the larger bronzes
    b.bevel_box(s.x0 + .06, .02, .88, 1.28, .06, 1.235, M.plain('#17110E', .5, name='Counter front, black', var=.1), .004, s.m); b.bevel_box(s.x0 + .05, .03, .860, 1.30, 1.235, 1.262, G.finish('mahogany'), .005, s.m); top = 1.263
    b2 = s.mesh('Bronzes'); G.bust(b2, s.at(-1.42, 1.02, top, 18), 'philosopher', .34, M.plain('#B07A52', .6, name='Terracotta', var=.2), 0, 1800); s.again(heads['general'], s.at(-1.02, 1.03, top, -8) @ S(1.55)); s.again(man, s.at(-.80, 1.05, top, 14)); G.globe(b2, s.at(-.565, 1.02, top), .098, -40)
    s.again(G.piece('Bronze lamp bearer', G.figure, 'lampbearer', .46, 'verdigris', 0, 3200), s.at(-.31, 1.05, top, -20)); s.again(lady, s.at(-.13, 1.0, top, 12) @ S(1.15)); s.again(man, s.at(-1.22, 1.16, top, -30) @ S(.86))
    # black showcase on the right, the yacht on top of it
    zs = vitrine(b, s.at(.215, .90, .06), .40, .34, 1.90, 5, 'ebony', .62)
    for z in zs: pots(b, s.at(.215, 1.07, .06 + z + .001), r, .34, 7, (.07, .19))
    G.pond_yacht(b, s.at(.18, 1.08, 1.985, 10), .66)
    # the room behind: long white shelves on the left, dark ones across the back
    room.quad((-s.side + .004, 1.13, 1.05), (-s.side + .004, DEPTH, 1.05), (-s.side + .004, DEPTH, 3.05), (-s.side + .004, 1.13, 3.05), M.plain('#EFE6CC', .6, name='Boarding, cream', var=.06), s.m)
    for z in (1.42, 1.86, 2.32):
        k = s.wall('left', 2.35, z); shelf(room, k, 2.30, .27, white, .022, 4); pots(room, k @ T(0, -.13, 0), r, 2.2, 11, (.12, .30))
        for q in (-.95, -.30, .42): s.again(heads[r.choice(tuple(heads))], k @ T(q + r.uniform(-.1, .1), -.15, 0) @ R('Z', r.uniform(-20, 20)) @ S(r.uniform(.9, 1.25)))
    for z in (.95, 1.32, 1.70, 2.06): k = s.wall('back', -.35, z); shelf(room, k, 2.5, .24, 'mahogany'); pots(room, k @ T(0, -.12, 0), r, 2.4, 14, (.10, .27))
    G.framed(room, s.wall('back', -.85, 2.32), G.picture('gale'), .62, style='gilt'); G.framed(room, s.wall('back', .10, 2.34), G.picture('lady'), .36, style='gilt'); G.framed(room, s.wall('back', .75, 2.30), G.picture('fruit'), .56, style='gilt')
    k = s.wall('right', 2.35, .06) @ T(0, -.40, 0)
    for z in vitrine(room, k, 2.0, .38, 2.25, 6, 'mahogany', .62): pots(room, k @ T(0, .20, z + .002), r, 1.9, 8, (.10, .24))
    s.window_strip(64, 4400, y=.33); closed_card(b, s.at(s.x1 - .17, .325, s.deck + .012, -9), .15); s.light('spot by the frame', (s.x1 - .10, .46, 2.66), 42, 4400, kind='SPOT', aim=(s.x0 - .02, .20, 1.45), size=.012, cone=84)


# --------------------------------------------------------------------------
# no. 11, Liberty Joy Archive
# --------------------------------------------------------------------------
def trousers(b, m, cloth, flat=.5, length=1.02):
    """Pressed trousers hanging from the waist at z = 0."""
    G.tint(b, cloth); n = 14
    for s in (-1, 1):
        v = []
        for z, w, x in ((0, .100, .092), (-.10, .108, .098), (-.30, .100, .095), (-.62, .082, .082), (-length, .088, .078)):
            v += [(s * x + w * math.cos(2 * math.pi * i / n), w * flat * .7 * math.sin(2 * math.pi * i / n) * (1 + .25 * abs(math.cos(2 * math.pi * i / n))), z) for i in range(n)]
        b.add(v, [(j * n + i, (j + 1) * n + i, (j + 1) * n + (i + 1) % n, j * n + (i + 1) % n) for j in range(4) for i in range(n)], G.finish('felt'), m, True)
    b.color = None


def peg_rail(b, m, w):
    """Dark board with turned pegs, back at y = 0."""
    wd = G.finish('darkoak'); b.bevel_box(-w / 2, w / 2, -.020, 0, -.045, .045, wd, .004, m); n = int(w / .115)
    for i in range(n): b.lathe([(.009, 0), (.007, .035), (.010, .060), (.012, .066), (0, .070)], wd, m @ T(-w / 2 + w * (i + .5) / n, -.018, 0) @ R('X', 82), seg=8)


def lacquer_chair(b, m):
    """Tall-backed chair of flat red lacquered boards."""
    red = M.plain('#B01E14', .06, name='Red lacquer', var=.03)
    b.bevel_box(-.24, .24, -.22, .24, .36, .385, red, .010, m); b.bevel_box(-.24, .24, .235, .262, .10, 1.12, red, .012, m); b.bevel_box(-.255, -.23, -.24, .24, .0, .50, red, .010, m); b.bevel_box(.23, .255, -.24, .24, .0, .50, red, .010, m); b.bevel_box(-.24, .24, .05, .075, 0, .36, red, .010, m)


@shop(11, 'Liberty Joy Archive')
def liberty_joy(s):
    """Two dressed stands in the window, suits on pegs along white boarded walls, red lacquer chairs, one red frame."""
    b, room, r = s.mesh('Window display'), s.mesh('Back of the shop'), s.r; up = .47
    for x, y, t, kw in ((-.02, .56, 14, dict(kind='jacket', cloth='#D9CDB2', shirt='#C2A25E')), (.70, .60, -9, dict(kind='waistcoat', cloth='#22232B', tie='#7A1E2A'))):
        k = s.at(x, y, None, t); tailors_stand(b, k, up); garment(b, k @ T(0, 0, up), **kw)
    b.tube([(-.022 + .205 * math.cos(a), .60 + .128 * math.sin(a), s.deck + up + .335 + .012 * math.sin(5 * a)) for a in [i * math.pi / 12 for i in range(24)]], .006, G.finish('gilt'), s.m @ T(.722, 0, 0), seg=6, closed=True)
    k = s.at(1.30, .54, None, -10) @ R('X', -12); red = M.plain('#B01E14', .06, name='Red lacquer', var=.03); w, h = .40, .575                  # poster in a red frame, tipped back
    for q in ((-w / 2 - .03, -w / 2, 0, h + .06), (w / 2, w / 2 + .03, 0, h + .06), (-w / 2, w / 2, 0, .03), (-w / 2, w / 2, h + .03, h + .06)): b.bevel_box(q[0], q[1], -.026, 0, q[2], q[3], red, .004, k)
    p = G.PICTURES['pictures'][G.picture('pantomime')]; G.panel(b, k, -w / 2, w / 2, .03, h + .03, -.008, G.print_paper('glazed'), G._window(p['rect'], G.PICTURES['size'], w / h)); notice(b, s.at(1.02, .34, None, 12), .13, .085, (('Archive tailoring', 'Arimo', .0072, .030), ('bought, sold and lent', 'Arimo', .0056, .050)), tilt=18)
    # the long white room
    room.quad((-s.side, .9, .064), (s.side, .9, .064), (s.side, DEPTH, .064), (-s.side, DEPTH, .064), M.wood('Scrubbed floor boards', '#C6A67A', '#9C7C52', .5), s.m)
    left = (('#5E1A2C', 1, '#C9A23A'), ('#1D2136', 0, '#8E2A2E'), ('#17171B', 1, '#D9D3C4')); right = (('#2A2B30', 0, '#7A4A2A'), ('#1E6A52', 0, None), ('#1B1E2E', 1, '#B9A06A'))
    for side, suits in (('left', left), ('right', right)):
        k = s.wall(side, 2.25, 2.16); peg_rail(room, k, 2.35)
        for i, (cloth, double, tie) in enumerate(suits):
            q = k @ T((i - 1) * .70 + r.uniform(-.06, .06), -.085, -.80) @ R('Y', r.uniform(-2, 2)); garment(room, q, 'jacket', cloth, .55, tie=tie, double=bool(double), tris=2600); room.tube([(0, .02, .765), (0, .035, .80), (0, .02, .815)], .003, G.finish('brass'), q, seg=5)
            if i != 1: trousers(room, q @ T(0, .01, .06), cloth)
        for i, key in enumerate(('nocturne', 'racehorse')): G.framed(room, k @ T(-.36 + i * .72, 0, -1.02 if i else .16), G.picture(key), .40, style='black', mount=.05)
    for y, t in ((1.75, -96), (2.75, -84)): lacquer_chair(room, s.at(s.side - .52, y, .064, t))
    room.bevel_box(-1.25, .10, 2.55, 2.62, .064, .86, M.plain('#EDEAE0', .4, name='White bench back', var=.05), .006, s.m); G.tint(room, '#E9E2CF'); room.bevel_box(-1.2, .05, 2.05, 2.54, .36, .46, G.finish('leather'), .03, s.m); room.bevel_box(-1.2, .05, 2.44, 2.56, .50, .82, G.finish('leather'), .03, s.m); room.color = None
    G.framed(room, s.wall('back', .95, 1.35), G.picture('butterflies'), .46, style='black', mount=.06)
    s.window_strip(30, 3900); s.light('room spots', (s.cx, 2.05, s.top - .10), 22, 3600, kind='SPOT', aim=(s.cx + .3, 3.4, 1.3), size=.05, cone=130)


# --------------------------------------------------------------------------
# no. 13, London Medal Company
# --------------------------------------------------------------------------
def medal_board(s, m, w, h, rows, cols, cloth, lean=52):
    """Cloth-covered board on a slope, medals pinned to it in groups with a card under each group."""
    b = s.mesh('Medal board'); r = s.r; k = m @ R('X', -lean); G.tint(b, cloth); b.box(-w / 2, w / 2, 0, .010, 0, h, G.finish('velvet'), k); b.color = None
    wd = G.finish('pine')
    for q in ((-w / 2 - .014, -w / 2, -.006, h + .006), (w / 2, w / 2 + .014, -.006, h + .006), (-w / 2, w / 2, -.014, 0), (-w / 2, w / 2, h, h + .014)): b.bevel_box(q[0], q[1], -.010, .012, q[2], q[3], wd, .003, k)
    pw, ph = w / cols, h / rows
    for j in range(rows):
        i = 0
        while i < cols:
            n = min(cols - i, r.choice((1, 2, 3, 3, 4))); own = r.randrange(11)
            for q in range(n):
                v = (own + q * 3) % 11; name = f'Medal {v}'; s.again(G.piece(name, G.medal, rng(name), .0185, v), k @ T(-w / 2 + (i + q + .5) * pw * .97, -.001, j * ph + ph * .24) @ R('Y', r.gauss(0, 2.5)) @ S(r.uniform(.94, 1.06)))
            G.tint(b, '#F2EDE0'); x = -w / 2 + (i + n / 2) * pw * .97; b.box(x - .021, x + .021, -.0022, -.0010, j * ph + ph * .05, j * ph + ph * .17, G.finish('card'), k @ T(0, 0, 0)); b.color = None; i += n


def bearskin(b, m, h=.33):
    """Guardsman's fur cap with its brass chain."""
    G.model(b, m, 'bearskin', [('fur', lambda P: np.maximum(G.ell(P, (0, 0, .42), (.36, .42, .62)) + .030 * G.shag(P, 26) + .016 * G.shag(P, 60, 2), .03 - P[:, 2]), (-.5, -.56, 0), (.5, .56, 1.12), .028, 2600, 'felt', '#14110F')], h)
    b.tube([(.36 * h * math.cos(a), .42 * h * math.sin(a) - .004, .10 * h - .05 * h * abs(math.sin(a))) for a in [math.pi + math.pi * i / 16 for i in range(17)]], .0045, G.finish('brass'), m, seg=5)


def pith_helmet(b, m):
    """White helmet with a brass spike and plate."""
    G.tint(b, '#E4DFCF'); fl = G.finish('cloth'); b.lathe([(.158, 0), (.162, .004), (.118, .030), (.106, .040), (.104, .075), (.090, .115), (.060, .145), (.018, .158), (0, .159)], fl, m @ S(.92, 1.12, 1), seg=26, cap=False); b.color = None
    br = G.finish('brass'); b.lathe([(.020, .155), (.014, .170), (.008, .178), (.005, .215), (0, .232)], br, m, seg=12); b.sphere((0, -.118, .072), .026, br, m, seg=10, rings=6, squash=(1, .3, 1.2)); b.lathe([(.108, .036), (.110, .052)], G.finish('brass'), m @ S(.92, 1.12, 1), seg=26, cap=False)


@shop(13, 'London Medal Company')
def london_medal(s):
    """Boards of medals on a slope behind the grille, caps and a bearskin above, a sergeant's red tunic; one small lit panel."""
    b, room, r = s.mesh('Window display'), s.mesh('Back of the shop'), s.r; red = M.plain('#A3171B', .5, name='Sign red', var=.05); white = M.plain('#EFEBE0', .5, name='Sign lettering, white', var=0)
    medal_board(s, s.at(s.x0 + .44, .335, None, 2), .66, .40, 3, 13, '#7A1218'); medal_board(s, s.at(s.x1 - .40, .335, None, -3), .56, .40, 3, 10, '#D8CDB2')
    b.box(s.x0 + .08, s.x1 - .08, .700, .715, s.deck + .27, s.deck + .37, red, s.m); letters(b, 'THE LONDON MEDAL COMPANY', 'LibreBaskervilleB', lambda x, y, z: (s.cx + x, .698, s.deck + .32 + y), white, s.m, width=1.24, res=1)
    b.box(s.x0 + .08, s.x1 - .08, .700, .715, s.deck, s.deck + .27, M.plain('#D9D2BF', .6, name='Display board, cream'), s.m)
    # shelf across the window: caps, the bearskin, a reference book, a framed group
    z = 1.36; glass_shelf(b, s.at(s.cx, .52, z), 1.46, .28)
    for x, col, t in ((-1.14, ('#1B2030', '#7A1218'), 12), (-.86, ('#8A7F5A', '#6A5F3E'), -10), (.02, ('#F1EEE2', '#14161E'), -16)): G.peaked_cap(b, s.at(x, .66, z, t), *col)
    bearskin(b, s.at(-.56, .68, z, 8)); pith_helmet(b, s.at(-.26, .67, z, -6)); s.again(view(G.cover_named('Orders, Medals'), .215, False), s.at(s.x1 - .40, .69, s.deck + .372, -6)); G.medal_case(b, s.at(s.x0 + .30, .725, s.deck + .372, 5), r, .30, .20, 1)
    garment(b, s.at(s.x0 + .30, .56, 1.98, 24), 'tunic', '#8E1519', .6, buttons='#C9A24A', tris=4200); b.tube([(.0, 0, 2.76), (.0, 0, 2.80), (.012, 0, 2.815), (.006, 0, 2.83)], .003, G.finish('brass'), s.m @ T(s.x0 + .30, .56, 0), seg=5); b.tube([(s.x0, .56, 2.832), (s.x1, .56, 2.832)], .010, G.finish('white'), s.m, seg=6)
    # small lit panel in the dark, and what it catches of the room
    x, y, z = -.22, 1.62, 1.62; w, h = .40, .54; b.bevel_box(x - w / 2 - .02, x + w / 2 + .02, y, y + .05, z - .02, z + h + .02, G.finish('white'), .004, s.m); lit = s.mesh('Lights'); lit.quad((x - w / 2, y - .001, z), (x + w / 2, y - .001, z), (x + w / 2, y - .001, z + h), (x - w / 2, y - .001, z + h), M.glow('Lit panel, white', temp=5200, strength=.9, sample=False), s.m)
    for text, cap, down, ink in (('MEDALS', .050, .10, red), ('MILITARIA', .036, .19, red), ('BOUGHT', .030, .30, G.finish('ebony')), ('SOLD & VALUED', .022, .37, G.finish('ebony'))): letters(b, text, 'LibreBaskervilleB', lambda q, v, _: (x + q, y - .003, z + h - down + v), ink, s.m, height=cap, res=1)
    s.light('lit panel', (x, y - .03, z + h / 2), 1.8, 5000, kind='AREA', aim=(x, .4, 1.35), size=(w, h)); s.window_strip(12, 2900, (s.cx - .35, s.x1), .33)
    for zz in (.95, 1.45, 1.95): k = s.wall('back', .1, zz); shelf(room, k, 2.6, .30, 'darkoak'); pots(room, k @ T(0, -.14, 0), r, 2.4, 9, (.12, .26))
    for i, cloth in enumerate(('#5A5238', '#2A2E3E', '#6A1A1C', '#4E4A34')): garment(room, s.wall('right', 1.45 + i * .46, 1.45) @ T(0, -.09, 0), 'jacket', cloth, .55, tris=1100)
    vs = vitrine(room, s.at(-1.15, 1.95, .064), .95, .45, 1.15, 3, 'darkoak', .45)
    for zz in vs: pots(room, s.at(-1.15, 2.18, .064 + zz), r, .85, 7, (.06, .15))


# --------------------------------------------------------------------------
# no. 15, Sworders
# --------------------------------------------------------------------------
def convex_mirror(b, m, rad=.22):
    """Regency convex mirror: ebonised slip, gilt hollow with a ring of balls."""
    k = m @ R('X', 90); gw = G.finish('giltwood'); u = rad
    b.lathe([(1.0 * u, 0), (1.0 * u, .10 * u), (.96 * u, .16 * u), (.84 * u, .10 * u), (.76 * u, .17 * u), (.71 * u, .12 * u)], gw, k, seg=36, cap=False); b.lathe([(.71 * u, .12 * u), (.69 * u, .13 * u), (.67 * u, .07 * u)], G.finish('ebony'), k, seg=36, cap=False)
    b.lathe([(.68 * u * math.sin(a), .07 * u + .68 * u * (math.cos(a) - math.cos(.55)) / math.sin(.55)) for a in [.55 * (1 - i / 6) for i in range(7)]], M.metal('Mirror glass', '#E9EAE6', .02), k, seg=36, cap=False)
    for i in range(18): a = i * math.pi / 9; b.sphere((.90 * u * math.cos(a), .90 * u * math.sin(a), .13 * u), .042 * u, gw, k, seg=6, rings=4)


def canvas_back(b, m, w, h):
    """A picture turned to the wall: stretcher, brown canvas, an old label and a loop of cord."""
    k = m @ R('X', -9); pine = G.finish('pine'); G.tint(b, '#9C8460'); b.quad((-w / 2, -.004, 0), (w / 2, -.004, 0), (w / 2, -.004, h), (-w / 2, -.004, h), G.finish('card'), k)
    for q in ((-w / 2, -w / 2 + .045, 0, h), (w / 2 - .045, w / 2, 0, h), (-w / 2, w / 2, 0, .045), (-w / 2, w / 2, h - .045, h), (-w / 2, w / 2, h / 2 - .02, h / 2 + .02)): b.bevel_box(q[0], q[1], -.022, -.004, q[2], q[3], pine, .003, k)
    G.panel(b, k, -.05, .05, h * .62, h * .62 + .05, -.0045, G.bits(), G.bit('ticket_1')); G.tint(b, '#7A6A4E'); b.tube([(-w / 2 + .02, -.024, h * .80), (0, -.026, h * .77), (w / 2 - .02, -.024, h * .80)], .0016, G.finish('card'), k, seg=4); b.color = None


@shop(15, 'Sworders')
def sworders(s):
    """One gilt-framed portrait alone in a pale room; mirrors, a few pictures and a mint sofa behind."""
    b, room, r = s.mesh('Window display'), s.mesh('Back of the shop'), s.r
    G.framed(b, s.at(s.cx + .02, .60, None, -3), G.picture('gentleman'), .93, style='swept', stand='lean', lean=6); canvas_back(b, s.at(s.x1 - .30, .73, None, -11), .46, .60)
    notice(b, s.at(s.x0 + .20, .40, None, 10), .19, .125, (('FINE INTERIORS', 'Arimo', .0095, .036), ('Winter sale, viewing', 'Arimo', .0068, .062), ('from 9 January', 'Arimo', .0068, .080)), tilt=16)
    for i, (key, w, style, y, z) in enumerate((('abbey', .46, 'gilt', 1.35, 1.38), ('scholar', .50, 'swept', 2.05, 1.34), ('valley', .62, 'gilt', 2.85, 1.48))):
        G.framed(room, s.wall('right', y, z), G.picture(key), w, style=style); G.spotlight(room, s.wall('right', y, 2.72) @ T(0, -.34, 0), (0, .34, -.95), M.plain('#E9E6DC', .35, name='Wall spot, white', var=0))
    room.tube([(s.side - .34, 1.1, 2.725), (s.side - .34, 3.2, 2.725)], .012, M.plain('#E9E6DC', .35, name='Wall spot, white', var=0), s.m, seg=8)
    mirror = G.piece('Convex mirror', convex_mirror, .2)
    for x, z, q in ((-1.30, 2.28, 1.05), (-1.36, 1.72, 1.12), (-.82, 2.16, 1.0), (-.80, 1.62, 1.10), (-.36, 2.34, .62), (-.02, 2.18, .88), (-.30, 1.92, .50), (.02, 1.68, .92), (.34, 2.30, .72), (.38, 1.88, .80)): s.again(mirror, s.wall('back', x, z) @ S(q))
    # sofa, glass table with catalogues, a chest with flowers
    mint = M.plain('#7FA88A', .85, name='Wool, mint', var=.12); wd = G.finish('mahogany'); k = s.at(-.55, 3.02, .064)
    room.bevel_box(-.72, .72, -.36, .30, .30, .44, mint, .045, k); room.bevel_box(-.72, .72, .16, .32, .40, .88, mint, .055, k @ R('X', -6)); G.tint(room, '#5E8068'); [room.sphere((-.58 + .166 * i, .112 - .012 * j, .60 + .13 * j), .011, G.finish('cloth'), k, seg=6, rings=4) for i in range(8) for j in range(2)]; room.color = None
    for q in (-1, 1): room.tube(G.spline3([(q * .74, -.36, .02), (q * .76, -.36, .50), (q * .78, -.20, .62), (q * .76, .10, .58), (q * .74, .24, .10)], 5), .022, wd, k, seg=8)
    glass_shelf(room, s.at(.25, 1.95, .46), .95, .55); [room.tube([(.25 + x, 1.95 + y, .064), (.25 + x * .9, 1.95 + y, .455)], .012, G.finish('brass'), s.m, seg=8) for x in (-.42, .42) for y in (.06, .49)]
    G.book_stack(room, s.at(.10, 2.2, .462, 8), r, 3, 'modern'); G.book_stack(room, s.at(.45, 2.25, .462, -14), r, 2, 'modern', h=(.24, .30), d=(.18, .22))
    room.bevel_box(.72, 1.28, 3.05, 3.50, .064, .84, wd, .008, s.m); [room.bevel_box(.75, 1.25, 3.030, 3.052, .12 + i * .235, .32 + i * .235, wd, .006, s.m) for i in range(3)]; G.vase(room, s.at(1.02, 3.26, .84), 'bottle', .24, '#2E5A6A')
    for i in range(9): a = i * 2.4; q = (.10 * math.cos(a), .10 * math.sin(a), .30 + .12 * (i % 3) / 2); p = s.at(1.02, 3.26, 1.03); G.tint(room, '#3E5A34'); room.tube([(0, 0, 0), (q[0] * .5, q[1] * .5, q[2] * .6), q], .003, G.finish('card'), p, seg=4); G.tint(room, '#E3A92E'); room.lathe([(.045, 0), (.020, .008), (0, .006)], G.finish('card'), p @ T(*q) @ R('X', 60) @ R('Y', 20 * math.sin(a)), seg=11)
    room.color = None; s.window_strip(30, 3700); s.light('gallery ceiling', (s.cx, 2.3, s.top - .06), 26, 3400, kind='AREA', aim=(s.cx, 2.7, 0), size=(1.8, .8))


# --------------------------------------------------------------------------
# no. 17, First Edition
# --------------------------------------------------------------------------
def espresso_machine(b, m):
    """Two-group espresso machine in black, cups stacked on the warmer; the working side faces -Y."""
    blk, st = M.plain('#121213', .22, name='Machine, black', var=.05), M.metal('Machine, chrome', '#D2D2CE', .12)
    b.bevel_box(-.36, .36, -.24, .22, 0, .085, blk, .012, m); b.bevel_box(-.35, .35, .02, .22, .08, .44, blk, .020, m); b.bevel_box(-.36, .36, -.20, .22, .36, .47, blk, .025, m); b.bevel_box(-.33, .33, -.235, .02, .085, .095, st, .003, m)
    for x in (-.33, .33): b.tube([(x, -.19, .50), (x, .20, .50)], .006, st, m, seg=6)
    for y in (-.19, .20): b.tube([(-.33, y, .50), (.33, y, .50)], .006, st, m, seg=6)
    for x in (-.15, .15):
        b.lathe([(.040, .28), (.040, .36)], st, m @ T(x, -.12, 0), seg=16); b.lathe([(.036, .235), (.036, .275)], st, m @ T(x, -.12, 0), seg=16); b.tube([(x, -.15, .255), (x, -.30, .240)], .013, blk, m, seg=8)
    for x in (-.31, .31): b.tube(G.spline3([(x, -.16, .37), (x, -.22, .33), (x * .97, -.23, .22), (x * .94, -.22, .13)], 4), .005, st, m, seg=6)
    for x, h in ((-.05, .30), (.05, .36)): b.lathe([(.018, 0), (.018, .012)], st, m @ T(x, -.203, h) @ R('X', 90), seg=12)


def cup(b, m, colour='#F1ECE0', saucer=True):
    G.tint(b, colour); ch = G.finish('china')
    if saucer: b.lathe([(.022, 0), (.050, .006), (.066, .012), (.064, .014), (.0, .007)], ch, m, seg=24)
    b.lathe([(.020, .007), (.026, .012), (.038, .034), (.041, .058), (.039, .058), (.034, .034), (.0, .016)], ch, m, seg=22); b.tube([(q, 0, z) for q, z in G.spline3([(.039, .050), (.057, .048), (.053, .028), (.034, .024)], 4)], .003, ch, m @ R('Z', -30), seg=6); b.color = None


def paper_cups(b, m, n, tone='#D9C9A8'):
    """Tower of nested take-away cups."""
    G.tint(b, tone)
    for i in range(n): b.lathe([(.029, .013 * i), (.040, .013 * i + .092), (.042, .013 * i + .094), (.040, .013 * i + .097), (.036, .013 * i + .094)], G.finish('card'), m, seg=14, cap=i == 0)
    b.color = None


def bottle(b, m, glass, cap, label):
    G.tint(b, glass); b.lathe([(.036, 0), (.038, .004), (.038, .185), (.034, .205), (.016, .245), (.0145, .285), (.0145, .300)], G.finish('china'), m, seg=16); G.tint(b, cap); b.lathe([(.0155, .255), (.0155, .302), (0, .303)], G.finish('china'), m, seg=14); G.tint(b, label); b.lathe([(.0385, .055), (.0385, .145)], G.finish('card'), m, seg=16, cap=False); b.color = None


def cafe_chair(b, m):
    """Bentwood chair: round seat, hooped back, splayed legs."""
    wd = M.wood('Bentwood, black', '#1C1512', '#0E0A08', .3); b.lathe([(.195, .438), (.205, .445), (.205, .462), (.190, .468), (.0, .462)], wd, m, seg=28)
    for a, h in ((-38, .45), (-142, .45)): c, d = math.cos(math.radians(a)), math.sin(math.radians(a)); b.tube([(.16 * c, .16 * d, h), (.20 * c, .20 * d, .22), (.235 * c, .235 * d, 0)], [.017, .015, .012], wd, m, seg=8)
    hoop = [(.215 * math.cos(a), .15 + .05 * math.sin(a), .52 + .40 * math.sin(a)) for a in [math.pi * i / 14 for i in range(15)]]; legs = lambda q: [(q * .235, .235, 0), (q * .205, .17, .30), (q * .213, .15, .50)]
    b.tube(legs(1) + hoop[1:-1] + legs(-1)[::-1], .013, wd, m, seg=8); inner = [(.135 * math.cos(a), .152 + .04 * math.sin(a), .50 + .30 * math.sin(a)) for a in [math.pi * i / 12 for i in range(13)]]; b.tube([(.13, .145, .46)] + inner + [(-.13, .145, .46)], .009, wd, m, seg=7); b.tube([(.165 * math.cos(a), .165 * math.sin(a), .22) for a in [i * math.pi / 12 for i in range(24)]], .008, wd, m, seg=6, closed=True)


def cyclamen(b, m, r):
    """Pink cyclamen in a red glazed pot."""
    G.tint(b, '#B5301E'); b.lathe([(.036, 0), (.050, .070), (.055, .072), (.055, .088), (.047, .088), (.044, .070), (0, .068)], G.finish('china'), m, seg=22); G.tint(b, '#2A2018'); b.lathe([(.045, .076), (0, .080)], G.finish('felt'), m, seg=12, cap=False)
    for i in range(16):
        a = i * 2.39996; q = r.uniform(.030, .062); z = r.uniform(.105, .140); p = (q * math.cos(a), q * math.sin(a), z); G.tint(b, r.choice(('#3E6A3C', '#54804A', '#2F5432'))); b.tube([(0, 0, .078), p], .0011, G.finish('card'), m, seg=3); w = r.uniform(.018, .026); k = m @ T(*p) @ R('Z', math.degrees(a)) @ R('Y', r.uniform(-25, 15)); b.add([(-.3 * w, 0, 0), (-.5 * w, w * .8, -.003), (.5 * w, w * .7, -.004), (w * 1.3, 0, -.006), (.5 * w, -w * .7, -.004), (-.5 * w, -w * .8, -.003)], [(0, 1, 2, 3), (0, 3, 4, 5), (3, 2, 1, 0), (5, 4, 3, 0)][:], G.finish('card'), k)
    for i in range(9):
        a = i * 2.39996 + 1; q = r.uniform(.005, .038); z = r.uniform(.160, .205); p = (q * math.cos(a), q * math.sin(a), z); G.tint(b, '#7A3A32'); b.tube([(0, 0, .08), (p[0] * .7, p[1] * .7, z * .7), p], .0012, G.finish('card'), m, seg=3); G.tint(b, r.choice(('#D85A86', '#C93E70', '#E27C9E')))
        for j in range(5): b.add([(.002, 0, 0), (.007, .009, .012), (.004, 0, .034), (.007, -.009, .012)], [(0, 1, 2, 3), (3, 2, 1, 0)], G.finish('card'), m @ T(*p) @ R('Z', j * 72 + a * 50) @ R('Y', 14))
    b.color = None


@shop(17, 'First Edition')
def first_edition(s):
    """The closed cafe: a marble table by the glass with a red pot and two cups, the counter and its machine, windows at the back, bright hardbacks."""
    b, room, lights, r = s.mesh('Window display'), s.mesh('Back of the shop'), s.mesh('Lights'), s.r; blk = M.plain('#161513', .35, name='Joinery, black', var=.06)
    # table, chairs, and what was left on them
    tx, ty, tz = -.52, 1.02, .775; b.lathe([(.345, tz - .022), (.350, tz - .018), (.350, tz - .004), (.345, tz), (0, tz)], M.plain('#E3DFD6', .12, name='White marble slab', var=.25), s.m @ T(tx, ty, 0), seg=48); b.lathe([(.20, .064), (.20, .076), (.045, .10), (.026, .13), (.024, tz - .06), (.10, tz - .022)], blk, s.m @ T(tx, ty + .06, 0), seg=24)
    cyclamen(b, s.at(tx + .02, ty - .06, tz), r); cup(b, s.at(tx - .17, ty - .08, tz, 30)); cup(b, s.at(tx + .20, ty + .01, tz, -80)); chair = G.piece('Bentwood chair', cafe_chair); s.again(chair, s.at(tx - .62, ty + .22, .064, -112)); s.again(chair, s.at(tx + .60, ty + .34, .064, 74)); s.again(chair, s.at(.95, 2.0, .064, 20))
    # the deck serves as a window seat: the holiday card, a small tree, the last parcels
    closed_card(b, s.at(s.x1 - .30, .36, None, 12), .24); small_tree(b, lights, r, s.at(s.x0 + .27, .52), .56); parcel(b, r, s.at(s.x0 + .56, .50, None, 14), .24, .17, .05); parcel(b, r, s.at(s.x0 + .57, .51, s.deck + .051, -8), .20, .14, .035, '#7A1A22', '#C9A24A'); s.again(view(G.cover_named('Night Before Christmas')), s.at(s.x1 - .60, .50, None, -7)); s.again(view(G.cover_named('Christmas Carol')), s.at(s.x1 - .80, .47, None, 5))
    # counter along the left wall
    x0 = -s.side; oak = G.finish('oak'); room.bevel_box(x0, x0 + .62, 1.72, 3.40, .06, .93, blk, .006, s.m); room.bevel_box(x0, x0 + .66, 1.68, 3.42, .93, .965, oak, .006, s.m); k = s.at(x0 + .34, 2.42, .966, 90); espresso_machine(room, k)
    for i in range(4): paper_cups(room, k @ T(-.24 + i * .16, .10 + .02 * (i % 2), .505), 5 - i % 3, ('#E9DCC0', '#C9A878')[i % 2])
    for i in range(5): cup(room, k @ T(-.26 + i * .125, -.10, .505), saucer=False)
    paper_cups(room, s.at(x0 + .25, 1.86, .966), 7); room.lathe([(.055, 0), (.050, .30), (.075, .31), (.085, .42), (.080, .425), (0, .425)], blk, s.at(x0 + .24, 2.98, .966), seg=18)
    # niche with wine and teapots
    for z in (1.42, 1.86):
        k = s.wall('left', 2.62, z); shelf(room, k, 1.25, .20, 'white')
        for i in range(8 if z > 1.5 else 4):
            if z > 1.5: bottle(room, k @ T(-.52 + i * .148, -.10, 0), *r.choice((('#1E3A22', '#8E1A20', '#6FA0B0'), ('#17140F', '#B08A3A', '#EDE6D4'), ('#C98A5A', '#A31B1F', '#6FA0B0'), ('#1E3A22', '#17140F', '#EDE6D4'))))
            else: G.tea_pot(room, k @ T(-.45 + i * .30, -.10, 0) @ R('Z', 180), .125, 'silver', '#F1EEE6')
    G.framed(room, s.wall('left', 1.18, 1.18), G.picture('playbill'), .44, style='black', mount=0)
    # cash desk with a cake case, two old windows, the wall of hardbacks
    room.bevel_box(-.45, .62, 2.42, 2.92, .06, .90, blk, .006, s.m); room.bevel_box(-.49, .66, 2.38, 2.96, .90, .935, oak, .006, s.m); vs = vitrine(room, s.at(-.20, 2.46, .936), .44, .38, .46, 2, 'ebony')
    for i in range(5): G.tint(room, r.choice(('#A9743A', '#6A3A1E', '#D9B06A'))); room.sphere((-.35 + .075 * i, 2.64, .936 + vs[0] + .026), .032, G.finish('leather'), s.m, seg=10, rings=6, squash=(1, 1, .7))
    room.color = None; room.bevel_box(.18, .46, 2.55, 2.75, .936, .950, M.plain('#8E9092', .3, name='Closed laptop', metallic=.6), .004, s.at(0, 0, 0)); pane = M.plain('#7E8266', .35, name='Frosted pane, night', var=.35)
    for x in (-.72, .22): sash(room, s.wall('back', x, 1.12), .66, 1.50, '#161513', pane)
    book_wall(room, s.wall('right', 2.35, .06), 2.2, 2.42, .30, 7, r, 'ebony', 'modern', 3, gaps=.45); book_wall(room, s.wall('back', 1.28, .06), .98, 2.42, .30, 7, r, 'ebony', 'modern', 1, gaps=.6)
    s.window_strip(20, 3000); s.light('counter spots', (-.70, 1.85, 2.92), 46, 2500, kind='SPOT', aim=(-1.0, 3.2, 1.35), size=.03, cone=120)


# --------------------------------------------------------------------------
# nos. 19 and 21, Watkins Books
# --------------------------------------------------------------------------
def frosted_band(s, win, z0=2.28, z1=2.62):
    """Etched strip across the top of the glass: three phrases that never quite begin or end."""
    a, c = win[0] + .058, win[1] - .058; b = s.mesh('Etched glass')

    def etched(nm):
        m, g = material(nm); tr = g.node('ShaderNodeBsdfTransparent'); veil = g.add_shader(g.principled(Base_Color=srgb('#E9EFE6'), Roughness=.9), g.bsdf('Translucent', Color=srgb('#E9EFE6')))
        g.surface(g.mix_shader(.11, V(g, tr.outputs[0]), veil)); return m

    def lettering(nm):
        m, g = material(nm); g.surface(g.mix_shader(.42, V(g, g.node('ShaderNodeBsdfTransparent').outputs[0]), g.principled(Base_Color=srgb('#8E8768'), Roughness=.6))); return m
    veil = M._get('Etched glass', etched); y = FY + .006; b.quad((a, y, z0), (c, y, z0), (c, y, z1), (a, y, z1), veil, s.m); ink = M._get('Etched lettering', lettering); n = 4
    for i in range(n):
        text = ' '.join((WORDS * 2)[(i * 2) % 3:]); cut = text[i * 3:i * 3 + int((c - a) / .0315)].strip(); z = z1 - (i + .5) * (z1 - z0) / n
        letters(b, cut, 'Federo', lambda u, v, _: ((a + c) / 2 + u, y - .001, z + v), ink, s.m, width=(c - a) * .97, res=1)


WORDS = ('REFRESH THE MIND ·', 'HEAL THE BODY ·', 'AWAKEN THE SPIRIT ·')
ESOTERIC = ('Tarot', 'Herbal', 'Rubáiyát', 'Goblin', 'Innocence', 'Moonstone', 'Household', 'Ghost', 'Time Machine', 'Mariner', 'Raven', 'Night and Day', 'Kew', 'Tempest', 'Paradise', 'Canterbury', 'Snow Queen', 'Turn of', 'Waste', 'Shropshire', 'Jungle', 'Pepys')


def tier(s, x0, x1, y, z, titles, size=.215, gap=.012):
    """A line of books face out, resting on each other's shoulders where space is short."""
    n = len(titles); step = (x1 - x0) / n
    for i, w in enumerate(titles): s.again(view(G.cover_named(w), size, False), s.at(x0 + step * (i + .5) + s.r.uniform(-gap, gap), y + .012 * (i % 2), z, s.r.uniform(-4, 4)))


def geode(b, m, r, h=.34):
    """Split amethyst cathedral: a dark stone hood lined with crystals."""
    n = 18; hood = lambda q, y: [(q * h * .27 * math.sin(t) * (1.1 - .35 * abs(t) / math.pi), y, h * (.50 - .49 * q * math.cos(t) * (1 if abs(t) < math.pi / 2 else 1.0))) for t in [-math.pi + 2 * math.pi * i / n for i in range(n)]]
    rock = M.plain('#4A4640', .9, name='Geode rind', var=.6); rings = [hood(.72, -.004), hood(.86, -.014), hood(1.0, .010), hood(1.02, .09), hood(.7, .15), hood(.2, .17)]; v = [(x + r.uniform(-.006, .006), y, z + r.uniform(-.005, .005)) for q in rings for x, y, z in q]
    b.add(v, [(j * n + i, (j + 1) * n + i, (j + 1) * n + (i + 1) % n, j * n + (i + 1) % n) for j in range(5) for i in range(n)], rock, m, True); crystal, pale = M.plain('#9A6BE0', .10, name='Amethyst points', var=.2), M.plain('#E6DAF6', .10, name='Amethyst points, pale', var=.1)
    for i in range(150):
        t, q = r.uniform(0, 2 * math.pi), .80 * r.random() ** .55; x, z = q * h * .27 * math.sin(t), h * (.5 - .49 * q * math.cos(t)); y = .085 * (1 - q ** 2) + .004; e = r.uniform(.008, .017); k = m @ T(x, y, z) @ R('Z', r.uniform(-30, 30)) @ R('X', 90 + r.uniform(-35, 35)); w = e * .5
        b.add([(w * math.cos(a), w * math.sin(a), 0) for a in [j * math.pi / 2.5 for j in range(5)]] + [(0, 0, e * 1.5)], [(j, (j + 1) % 5, 5) for j in range(5)], pale if r.random() < .34 else crystal, k)


def hanging_lantern(b, m, h=.42):
    """Pointed brass lantern on a chain from z = 0, pierced and faceted, with a finial above and below."""
    br = G.finish('brass'); u = h; z = -.30; b.tube([(0, 0, 0), (0, 0, z)], .0022, br, m, seg=5)
    b.lathe([(.0, z), (.020 * u, z - .02 * u), (.055 * u, z - .06 * u), (.020 * u, z - .10 * u), (.040 * u, z - .13 * u), (.085 * u, z - .18 * u), (.030 * u, z - .24 * u), (.060 * u, z - .27 * u), (.150 * u, z - .36 * u), (.190 * u, z - .47 * u), (.165 * u, z - .58 * u), (.085 * u, z - .68 * u), (.035 * u, z - .72 * u), (.060 * u, z - .77 * u), (.022 * u, z - .84 * u), (.010 * u, z - .96 * u), (0, z - 1.0 * u)], br, m, seg=10, smooth=False)


def candles(b, r, m, n=4, spread=.16):
    """Church candles of different heights on a brass dish, not lit."""
    b.lathe([(.5 * spread + .035, 0), (.5 * spread + .045, .010), (.5 * spread + .035, .012), (0, .006)], G.finish('brass'), m, seg=28); G.tint(b, '#EADFC4')
    for i in range(n): a = i * 2.39996; q = spread * .42 * (i / n) ** .5; h = r.uniform(.07, .17); rr = r.uniform(.020, .029); b.lathe([(rr, .008), (rr, h - .004), (rr - .003, h), (rr * .6, h - .008), (0, h - .010)], G.finish('china'), m @ T(q * math.cos(a), q * math.sin(a), 0), seg=14); b.tube([(q * math.cos(a), q * math.sin(a), h - .010), (q * math.cos(a) + .001, q * math.sin(a), h + .008)], .0009, G.finish('ebony'), m, seg=4)
    b.color = None


def draped(b, m, w, steps, cloth, r, metallic=.0):
    """Cloth thrown over a stepped stand. steps: [(y, z), ...] from front to back."""
    mt = M.plain(cloth, .38 if metallic else .8, name=f'Drapery {cloth}', metallic=metallic, var=.25); path = []
    for p, q in zip(steps, steps[1:]): path += [(p[0] + (q[0] - p[0]) * i / 4, p[1] + (q[1] - p[1]) * i / 4) for i in range(4)]
    path.append(steps[-1]); n = 44; ph = [r.uniform(0, 6) for _ in range(3)]; v = [(-w / 2 + w * i / n, y - .008 * math.sin(i * .9 + ph[0] + j * .25) * min(1, j / 3), max(steps[0][1], z + .006 * math.sin(i * 1.7 + ph[1] + j * .6))) for j, (y, z) in enumerate(path) for i in range(n + 1)]
    b.add(v, [(j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i) for j in range(len(path) - 1) for i in range(n)], mt, m, True)


def curtain(b, m, w, h, cloth):
    """Gathered curtain hanging from z = h to the floor of its frame, folds along x."""
    n = int(w * 90); v = [(-w / 2 + w * i / n + .012 * math.sin(i * .55) * (1 - z / h), .030 * math.sin(i * .47) + .012 * math.sin(i * 1.13), z) for z in (0, h * .5, h) for i in range(n + 1)]
    b.add(v, [(j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i) for j in range(2) for i in range(n)], M.plain(cloth, .9, name=f'Curtain {cloth}', var=.1), m, True)


def watkins_room(s, cases):
    """The deep shop behind both bays: pale shelves to the ceiling under green headings, a white column, a glass counter."""
    room, r = s.mesh('Back of the shop'), s.r; green = M.plain('#16382C', .5, name='Heading board, green'); gold = M.gold()
    for which, along, w, heads in cases:
        k = s.wall(which, along, .06); book_wall(room, k, w, 2.12, .27, 7, r, 'pine', r.choice(('cloth', 'modern')), len(heads), gaps=.30); room.bevel_box(-w / 2, w / 2, -.285, 0, 2.14, 2.34, green, .004, k)
        for i, text in enumerate(heads): letters(room, text, 'Federo', lambda x, y, z: (-w / 2 + (i + .5) * w / len(heads) + x, -.287, 2.24 + y), gold, k, height=.055, res=1)
    room.lathe([(.12, .06), (.12, .14), (.095, .17), (.085, .22), (.080, 2.70), (.10, 2.76), (.13, 2.80), (.13, s.top)], M.plain('#DAD5C6', .5, name='Column, white', var=.08), s.m @ T(-.62, 1.75, 0), seg=26); return room


@shop(19, 'Watkins Books, no. 19')
def watkins_19(s):
    """East window: books in tiers over a row of amethyst hoods and small Buddhas. West window: gold cloth, fir and fairy lights."""
    b, lights, r = s.mesh('Window display'), s.mesh('Lights'), s.r; (a, c), (e, f) = s.g['win'], s.g['win2']
    for z, words in ((1.17, ESOTERIC[:7]), (1.50, ESOTERIC[7:14]), (1.83, ESOTERIC[14:20])): glass_shelf(b, s.at((a + c) / 2 + .02, .44, z), c - a - .20, .22); tier(s, a + .14, c - .10, .56, z + .001, words)
    stones = [G.piece(f'Amethyst geode {i}', geode, rng('geode', i), .42) for i in range(2)]
    for i, (x, q) in enumerate(((.24, .92), (.50, 1.10), (.78, 1.0), (1.03, .84))): s.again(stones[i % 2], s.at(a + x, .525 + .02 * (i % 2), None, r.uniform(-12, 12)) @ R('X', -10) @ S(q))
    seated = G.piece('Seated Buddha', G.buddha, .20, 'gilt', 4200)
    for x, y, q, t in ((.36, .37, .82, 8), (.63, .35, 1.12, -4), (.91, .38, .74, -14)): s.again(seated, s.at(a + x, y, None, t) @ S(q))
    candles(b, r, s.at(a + .135, .37), 3, .08); G.singing_bowl(b, s.at(c - .20, .37, None, 30), .058); closed_card(b, s.at(e + .20, .40, s.deck + .075, 10), .16)
    for i, w in enumerate(('Tarot', 'Herbal', 'Rubáiyát')): s.again(view(G.cover_named(w), .20, False), s.at(c - .15 - .10 * i, .55 + .03 * i, None, -18))
    for x in (a + .085, c - .085): fairy_lights(lights, r, s.m, [(x + .012 * math.sin(i * 1.7), .25 + .010 * math.cos(i * 2.1), 2.27 - i * .075) for i in range(21)], 26)
    # west window
    draped(b, s.at((e + f) / 2, 0, 0), f - e - .16, [(.34, s.deck + .003), (.44, s.deck + .004), (.455, s.deck + .11), (.60, s.deck + .115), (.615, s.deck + .235), (.80, s.deck + .24)], '#B8923E', r, .55)
    tier(s, e + .16, f - .16, .535, s.deck + .117, ('Christmas Carol', 'Snow Queen', 'Tarot', 'Goblin', 'Night Before', 'Possum'), .205); glass_shelf(b, s.at((e + f) / 2, .46, 1.25), f - e - .22, .22); tier(s, e + .16, f - .14, .58, 1.251, ('Innocence', 'Innocence', 'Innocence', 'Herbal', 'Innocence', 'Innocence', 'Innocence'), .215)
    line = [(e + .07 + (f - e - .14) * i / 12, .30 + .02 * math.sin(i * 1.9), s.deck + .035 + .012 * math.sin(i * 1.3)) for i in range(13)]; fir(b, r, s.m, line, .055, 1500, .2); fairy_lights(lights, r, s.m, [(x, y - .02, z + .02) for x, y, z in line], 22)
    for i, x in enumerate((.18, .62, 1.0, 1.42)): G.tint(b, ('#A3201F', '#C9A03C')[i % 2]); b.sphere((e + x, .275, s.deck + .040), .021, G.finish('china'), s.m, seg=14, rings=9)
    b.color = None; b.bevel_box(e + .36, e + .74, .245, .252, 1.90, 2.05, M.plain('#16382C', .5, name='Heading board, green'), .002, s.m); [letters(b, t, 'Federo', lambda x, y, _: (e + .55 + x, .2435, z + y), M.gold(), s.m, height=.034, res=1) for t, z in (('MORE BOOKS', 2.005), ('DOWNSTAIRS', 1.945))]; [thread(b, [tuple(s.m @ Vector((e + x, .248, 2.05))), tuple(s.m @ Vector((e + x, .248, 2.9)))], G.finish('iron')) for x in (.40, .70)]
    for x in (e + .080, f - .080): fairy_lights(lights, r, s.m, [(x + .010 * math.sin(i * 1.5), .25, 2.27 - i * .075) for i in range(19)], 22)
    for w in ((a, c), (e, f)): frosted_band(s, w)
    watkins_room(s, (('left', 2.35, 2.2, ('MYSTICISM', 'ASTROLOGY')), ('back', -1.45, 2.2, ('TAROT DECKS', 'PSYCHOLOGY')), ('back', 1.35, 2.4, ('MYTH & MAGIC', 'HEALING')), ('right', 2.4, 2.1, ('BUDDHISM', 'YOGA'))))
    s.window_strip(26, 3400, (a, c)); s.window_strip(26, 3400, (e, f), what='window strip, west')


@shop(21, 'Watkins Books, no. 21')
def watkins_21(s):
    """East window: two boards of pale books under pointed lanterns. West window: a seated Buddha before a cream curtain, bowls, candles and cards."""
    b, lights, r = s.mesh('Window display'), s.mesh('Lights'), s.r; (a, c), (e, f) = s.g['win'], s.g['win2']; oak = G.finish('oak')
    for z in (s.deck + .10, 1.24):
        b.bevel_box(a + .16, c - .30, .42, .66, z - .018, z, oak, .003, s.m); [thread(b, [tuple(s.m @ Vector((x, .54, z))), tuple(s.m @ Vector((x, .54, 2.95)))], G.finish('iron')) for x in (a + .20, c - .34)]
        for x, w in ((.30, 'Innocence'), (1.36, 'Sonnets')) if z > 1 else ((.30, 'Prufrock'), (1.36, 'Birds')): s.again(view(G.cover_named(w), .235, False), s.at(a + x, .57, z, r.uniform(-4, 4)))
        G.open_book(b, s.at(a + .82, .55, z + .012, r.uniform(-3, 3)) @ R('X', 34), r, .235, z > 1)
    for x, q, z in ((.52, 1.0, 2.90), (1.12, .86, 2.90), (1.16, .62, 2.62)): hanging_lantern(b, s.at(a + x, .50, z), .44 * q)
    G.figure(b, s.at(c - .15, .62, None, -24), 'lampbearer', .44, 'verdigris', 0, 3000); G.singing_bowl(b, s.at(a + .16, .38, None, -20), .066); G.crystal_cluster(b, s.at(c - .42, .36), rng('amethyst'), .13)
    fairy_lights(lights, r, s.m, [(a + .07 + (c - a - .14) * i / 30, .245, s.deck + .006 + .002 * (i % 2)) for i in range(31)], 34, .0034)
    # west window
    curtain(b, s.at((e + f) / 2, .80), f - e - .10, 1.95, '#D9CBA6'); b.tube([(e + .02, .80, s.deck + 1.97), (f - .02, .80, s.deck + 1.97)], .011, G.finish('brass'), s.m, seg=8)
    b.bevel_box((e + f) / 2 - .26, (e + f) / 2 + .16, .46, .74, s.deck, s.deck + .16, G.finish('mahogany'), .006, s.m); draped(b, s.at((e + f) / 2 - .05, 0, 0), .44, [(.448, s.deck + .02), (.450, s.deck + .162), (.75, s.deck + .163)], '#6E1A22', r); G.buddha(b, s.at((e + f) / 2 - .05, .60, s.deck + .168), .46, 'gilt', 8000)
    G.singing_bowl(b, s.at(e + .30, .44, None, 12), .082); candles(b, r, s.at(e + .56, .40), 5, .15); G.tarot_spread(b, s.at(f - .33, .42, None, -5), rng('tarot', 21), 7, 20); [G.candlestick(b, s.at((e + f) / 2 - .05 + q * .29, .64), .22, 'brass') for q in (-1, 1)]
    notice(b, s.at(e + .26, .69, s.deck + .05, 7), .27, .40, (('TAROT', 'Federo', .034, .085), ('READINGS', 'Federo', .024, .135), ('every afternoon', 'LibreCaslonItalic', .0125, .185), ('Please ask inside', 'LibreCaslonItalic', .0125, .310)), paper='#24345E', ink='#D9BE72', frame='oak', tilt=7)
    fairy_lights(lights, r, s.m, [(e + .08 + (f - e - .16) * i / 24, .27 + .012 * math.sin(i), 2.24 - .16 * abs(math.sin(i * math.pi / 8))) for i in range(25)], 24)
    for w in ((a, c), (e, f)): frosted_band(s, w)
    watkins_room(s, (('left', 2.4, 2.1, ('PHILOSOPHY', 'RELIGION')), ('back', -1.60, 2.3, ('WESTERN PATHS', 'EASTERN PATHS')), ('back', 1.55, 2.3, ('RARE & SECONDHAND', 'NEW THIS WEEK'))))
    s.window_strip(20, 3300, (a, c)); s.window_strip(20, 3000, (e, f), what='window strip, west')


# --------------------------------------------------------------------------
# nos. 1 and 3, Storey's
# --------------------------------------------------------------------------
def hand_print(b, m, w, h):
    """Modern print in a cream mount: a white hand on a purple ground."""
    G.tint(b, '#EDE5D0'); card = G.finish('card'); b.box(-w / 2, w / 2, 0, .003, 0, h, card, m); G.tint(b, '#57206A'); a, z0, z1 = h * .43, h * .16, h * .88; b.quad((-a, -.0006, z0), (a, -.0006, z0), (a, -.0006, z1), (-a, -.0006, z1), card, m); G.tint(b, '#F4F0E6'); u = (z1 - z0) / 10
    palm = [(-1.7, 0), (1.5, 0), (2.2, 2.2), (2.3, 4.0), (1.0, 4.9), (-.8, 5.0), (-2.2, 4.3), (-2.3, 2.0)]; b.poly([(x * u, -.0012, z0 + (z + .7) * u) for x, z in palm], card, m)
    for x, z, ang, ln in ((-1.75, 4.6, 14, 3.4), (-.55, 5.2, 3, 4.1), (.65, 5.1, -7, 3.8), (1.75, 4.3, -17, 2.9), (-2.2, 2.4, 52, 2.7)):
        k = m @ T(x * u, -.0014, z0 + z * u) @ R('Y', -ang); b.poly([(.50 * u * math.cos(t), 0, .50 * u * math.sin(t) - .1 * u) for t in [math.pi + math.pi * i / 6 for i in range(7)]] + [(.44 * u * math.cos(t), 0, (ln - .5) * u + .44 * u * math.sin(t)) for t in [math.pi * i / 6 for i in range(7)]], card, k)
    b.color = None


def print_wall(room, k, r, w, h, kinds, size=.52):
    """Mounted prints pinned up a wall, not quite in rows, with gaps where some were sold."""
    pick = G.pictures(*kinds); r.shuffle(pick); z, n = .0, 0; pin = G.finish('brass')
    while z < h - .3:
        x, tall = -w / 2 + r.uniform(0, .10), 0
        while x < w / 2 - .2:
            i = pick[n % len(pick)]; n += 1; ww = size * (1.12 if G.picture_aspect(i) > 1 else .72) * r.uniform(.84, 1.08)
            if x + ww > w / 2 + .05: break
            if r.random() < .10: x += ww * r.uniform(.5, 1.0); continue
            q = k @ T(x + ww / 2, -.004 - .003 * (n % 2), z + r.uniform(-.02, .02)) @ R('Y', r.gauss(0, .6)); hh = mounted(room, q, i, ww, .05); tall = max(tall, hh); room.sphere((0, -.006, hh - .012), .004, pin, q, seg=6, rings=4); x += ww + r.uniform(.012, .07)
        z += max(tall, .30) + .03


def print_table(room, s, x, y, w, d, trays, r):
    """Table with a green baize top and boxes of bagged prints to leaf through."""
    wd = G.finish('darkoak'); room.bevel_box(x - w / 2, x + w / 2, y - d / 2, y + d / 2, .74, .785, wd, .005, s.m); G.tint(room, '#1E4A34'); room.box(x - w / 2 + .04, x + w / 2 - .04, y - d / 2 + .04, y + d / 2 - .04, .785, .787, G.finish('felt'), s.m); room.color = None
    for q in (-1, 1): room.bevel_box(x + q * (w / 2 - .06) - .03, x + q * (w / 2 - .06) + .03, y - d / 2 + .02, y + d / 2 - .02, .06, .74, wd, .005, s.m)
    for i in range(trays): G.tray_of_prints(room, s.at(x - w / 2 + w * (i + .5) / trays, y, .788, r.uniform(-4, 4)), r, min(.54, w / trays - .05), .40, 24)


@shop(3, "Storey's, no. 3")
def storeys_3(s):
    """A very large map of London on the right under green shades, a smaller map at the sill, red walls full of mounted prints."""
    b, room, r = s.mesh('Window display'), s.mesh('Back of the shop'), s.r; mah = G.finish('mahogany')
    k = s.at(1.07, .74, 1.02, 2) @ R('X', -5); mounted(b, k, G.picture('london'), 1.36, .095, 1.09); b.bevel_box(.42, 1.72, .66, .80, .99, 1.018, mah, .005, s.m); [b.bevel_box(x - .02, x + .02, .70, .78, s.deck, .99, mah, .004, s.m) for x in (.50, 1.64)]
    G.framed(b, s.at(.84, .47, None, -4), G.picture('environs'), .56, style='oak', stand='lean', lean=16); mounted(b, s.at(1.42, .50, None, 7) @ R('X', -18), G.picture('parish'), .46, .045)
    G.framed(b, s.at(-.17, .56, None, 6), G.picture('world'), .62, style='gilt', stand='easel'); G.framed(b, s.at(.34, .66, None, -3), G.picture('cathedral'), .30, style='black', stand='lean', lean=13); G.ticket(b, s.at(.22, .34, None, 10), 1); G.ticket(b, s.at(1.24, .33, None, -8), 1); G.pocket_watch(b, s.at(.50, .33), .026)
    G.shade_row(b, s.at(1.06, .56, s.top - .01), 2, .56, '#1F4A36', .56)
    print_wall(room, s.wall('back', .25, .98), r, 3.2, 1.95, ('botanical', 'engraving', 'map', 'print', 'titlepage')); print_wall(room, s.wall('right', 2.3, .95), r, 2.2, 1.9, ('map', 'print', 'engraving'), .60); print_wall(room, s.wall('left', 2.45, 1.0), r, 1.9, 1.7, ('botanical', 'engraving'))
    print_table(room, s, .25, 2.15, 1.9, .56, 3, r); G.table_lamp(room, s.at(-.62, 2.95, .84), 'banker', .40); room.bevel_box(-1.0, -.1, 2.7, 3.35, .06, .84, mah, .006, s.m); G.book_stack(room, s.at(-.30, 3.0, .84, 8), r, 4, 'antiquarian')
    s.window_strip(34, 3500); s.light('green shades', (1.06, .56, s.top - .70), 15, 2900, False, size=.06)


@shop(1, "Storey's, no. 1")
def storeys_1(s):
    """A column of four mounted prints hung in the glass, the lowest a white hand on purple; red walls, more prints, a desk lamp."""
    b, room, r = s.mesh('Window display'), s.mesh('Back of the shop'), s.r; x, w, y = -.40, 1.02, .40; z = s.deck + .055; iron = G.finish('iron')
    for i, key in enumerate((None, 'racehorse', 'bankside', 'nocturne')):
        h = .475; k = s.at(x + r.uniform(-.008, .008), y, z) @ R('Y', r.gauss(0, .35)); hand_print(b, k, w, h) if key is None else mounted(b, k, G.picture(key), w, .085, h, '#EDE5D0' if i % 2 else '#E6DCC2'); z += h + .036
    for q in (-.40, .40): b.tube([(x + q, y + .006, s.deck + .05), (x + q, y + .006, s.g['head'] - .05)], .0014, iron, s.m, seg=4)
    G.framed(b, s.at(-1.20, .60, None, 8), G.picture('peony'), .34, style='black', stand='lean', lean=12); mounted(b, s.at(-1.13, .42, None, 14) @ R('X', -20), G.picture('titlepage'), .23, .03); G.ticket(b, s.at(-.92, .36, None, -6), 1); G.ticket(b, s.at(.18, .36, None, -12), 1)
    print_wall(room, s.wall('back', -.2, .95), r, 2.9, 1.95, ('map', 'engraving', 'botanical', 'print')); print_wall(room, s.wall('left', 2.2, .95), r, 2.4, 1.95, ('map', 'botanical', 'print'), .60); print_wall(room, s.wall('right', 2.4, 1.0), r, 2.0, 1.8, ('engraving', 'playbill', 'titlepage', 'music'))
    print_table(room, s, -.55, 2.05, 1.7, .58, 3, r); room.bevel_box(.35, 1.25, 2.75, 3.40, .06, .92, G.finish('mahogany'), .006, s.m); [room.bevel_box(.38, 1.22, 2.735, 2.755, .12 + i * .10, .20 + i * .10, G.finish('mahogany'), .004, s.m) for i in range(8)]; G.table_lamp(room, s.at(.55, 3.05, .92), 'china', .46, '#2E5A6A'); mounted(room, s.at(.98, 3.0, .922, 8) @ R('X', -88), G.picture('england'), .30, .04)
    s.jamb_strip(s.x0 + .09, (x, y, 1.75), 13, 3600); s.jamb_strip(s.x1 - .09, (x, y, 1.75), 11, 3600)


# --------------------------------------------------------------------------
# no. 5, Daniel Bexfield
# --------------------------------------------------------------------------
@shop(5, 'Daniel Bexfield')
def daniel_bexfield(s):
    """Dark behind its grille: silver on glass shelves that only catches what the street gives."""
    b, r = s.mesh('Window display'), s.r; m = s.at; 
    b.quad((s.x0 + .03, .832, s.deck), (s.x1 - .03, .832, s.deck), (s.x1 - .03, .832, 2.16), (s.x0 + .03, .832, 2.16), M.plain('#C6C3B6', .9, name='Display lining, pale grey', var=.1), s.m); [glass_shelf(b, m(s.cx, .42, z), s.x1 - s.x0 - .16, .36) for z in (1.10, 1.66)]
    salver, stick, coffee, cup_, dish = G.piece('Silver salver', G.tray, .44, .33), G.piece('Silver candlestick', G.candlestick, .25, 'silver', False, True), G.piece('Silver coffee pot', G.coffee_pot, .26), G.piece('Silver cup', G.goblet, .19), G.piece('Silver bowl', G.bowl, .095, .075, 'silver', True, 12)
    for x, y, t, q in ((-1.05, .66, 6, 1.0), (-.62, .70, -4, 1.12), (-.12, .66, 9, .96)): s.again(salver, m(x, y, 1.662, t) @ S(q))
    G.candelabrum(b, m(.26, .62, 1.662, 8), .42); s.again(cup_, m(-1.42, .58, 1.662) @ S(1.1)); s.again(coffee, m(-1.33, .60, 1.102, 160)); s.again(coffee, m(-.96, .64, 1.102, 14) @ S(.86)); G.tea_set(b, m(-.50, .60, 1.102, -6)); s.again(stick, m(-.12, .52, 1.102, 12)); s.again(stick, m(.06, .66, 1.102, -8)); s.again(cup_, m(.27, .56, 1.102, 10))
    for x, y, q, t in ((-1.36, .52, 1.15, 0), (-.98, .60, .8, 20), (.24, .56, 1.0, 40)): s.again(dish, m(x, y, None, t) @ S(q))
    s.again(stick, m(-1.14, .68)); s.again(stick, m(-.80, .69)); s.again(cup_, m(-.66, .50, None, -12) @ S(.72)); s.again(cup_, m(-.10, .62, None, 16) @ S(.9)); s.again(coffee, m(.05, .56, None, 30) @ S(.7))
    wd = G.finish('mahogany'); b.bevel_box(-.17, .17, -.11, .11, 0, .13, wd, .004, m(-.38, .62, None, -9)); [b.bevel_box(x - .012, x + .012, -.1125, .1125, -.001, .132, G.finish('brass'), .002, m(-.38, .62, None, -9)) for x in (-.155, .155, 0)]
    for i in range(16):                                                                     # snuff boxes, spoons and their little white labels
        x, y = s.x0 + .16 + i * .118, .37 + .05 * (i % 3) / 2; k = m(x, y, None, r.uniform(-40, 40)); b.bevel_box(-.026, .026, -.017, .017, 0, .013, G.finish('silver'), .003, k) if i % 2 else b.lathe([(.017, 0), (.018, .010), (.014, .016), (0, .017)], G.finish('silver'), k, seg=14)
        G.tint(b, '#EFEBE0'); b.box(-.010, .010, 0, .0006, 0, .012, G.finish('card'), k @ T(.0, -.030, 0) @ R('X', -20)); b.color = None
    for z in (1.0, 1.45, 1.90): k = s.wall('back', -.2, z); shelf(b, k, 2.6, .28, 'darkoak'); pots(b, k @ T(0, -.14, 0), r, 2.4, 8, (.10, .24))


# --------------------------------------------------------------------------
# no. 7, Bryars & Bryars
# --------------------------------------------------------------------------
def schoolhouse(b, m, glow):
    """Opal schoolhouse shade on a brass rod; m is the point on the ceiling."""
    br = G.finish('brass'); z = -.62; b.lathe([(.045, -.020), (.048, 0)], br, m, seg=16); b.tube([(0, 0, 0), (0, 0, z)], .005, br, m, seg=6); b.lathe([(.055, z - .040), (.058, z - .010), (.030, z + .012), (.008, z + .02)], br, m, seg=18)
    b.lathe([(0, z - .205), (.075, z - .200), (.125, z - .172), (.142, z - .130), (.128, z - .088), (.085, z - .062), (.052, z - .040)], glow, m, seg=24)


@shop(7, 'Bryars & Bryars')
def bryars(s):
    """Maps and prints on easels, an open book, a globe; behind them a dim book room under a row of opal pendants."""
    b, room, lights, r = s.mesh('Window display'), s.mesh('Back of the shop'), s.mesh('Lights'), s.r; oak = G.finish('oak')
    G.framed(b, s.at(.50, .63, None, 2), G.picture('parish'), .82, style='oak', stand='easel', lean=12); G.framed(b, s.at(1.16, .58, None, -9), G.picture('butterflies'), .33, style='black', stand='lean', lean=14); G.framed(b, s.at(-.04, .60, None, 10), G.picture('england'), .34, style='gilt', stand='lean', lean=12)
    G.open_book(b, s.at(.70, .40, None, -7), r, .24); s.again(view(G.cover_named('Pepys'), .215, False), s.at(.26, .37, None, 9)); s.again(view(G.cover_named('Birds'), .20, False), s.at(1.06, .37, None, -12)); G.book_stack(b, s.at(1.33, .46, None, 14), r, 4, 'antiquarian', h=(.16, .21), d=(.11, .14)); G.ticket(b, s.at(.06, .32, None, 12), 1); G.ticket(b, s.at(1.20, .33, None, -8), 0); closed_card(b, s.at(-.13, .34, None, 16), .15)
    k = s.at(1.13, .80, 1.62, -5); G.framed(b, k, G.picture('playbill'), .50, style='black', mount=.03); [b.tube([(q, 0, .72), (q, 0, s.top - 1.62)], .0014, G.finish('iron'), k, seg=4) for q in (-.18, .18)]
    # long table with the big globe, a lamp and a folio; dark cases round the walls
    room.bevel_box(-.35, 1.35, 1.72, 2.36, .80, .845, oak, .006, s.m); book_wall(room, s.m @ T(.50, 2.32, .06), 1.62, .72, .52, 2, r, 'oak', 'cloth', 2, gaps=0); G.globe(room, s.at(1.02, 2.02, .846), .16, -10); mounted(room, s.at(.38, 1.98, .848, -6) @ R('X', -87), G.picture('world'), .56, .05); G.book_stack(room, s.at(-.10, 2.06, .846, 10), r, 5, 'antiquarian')
    book_wall(room, s.wall('back', .55, .06), 2.2, 2.45, .30, 7, r, 'darkoak', 'antiquarian', 2, .05, gaps=.1); book_wall(room, s.wall('right', 2.25, .06), 2.3, 2.45, .30, 7, r, 'darkoak', 'cloth', 2, .05, gaps=.1); print_wall(room, s.wall('left', 2.4, 1.05), r, 1.9, 1.5, ('map', 'print'), .58)
    opal = M.glow('Schoolhouse glass', temp=2700, strength=4.0, sample=False, camera=2.2)
    for i in range(5): schoolhouse(lights, s.at(-.45, 1.2 + i * .5, s.top), opal)
    s.window_strip(22, 3200); s.light('opal pendants', (-.45, 2.2, 2.36), 15, 2700, False, size=.15)


# --------------------------------------------------------------------------
# nos. 23 and 27, Goldsboro Books after hours
# --------------------------------------------------------------------------
def fill_cells(s, cell, shelf):
    """Put books on view into the cells of a cube display. shelf: {(column, row): 'title|title'}; a leading '+' stands them on spare copies."""
    for q, words in shelf.items():
        up = words.startswith('+'); names = words.lstrip('+').split('|')
        for j, i in enumerate(TITLES(*names)):
            x = (j * 2 - 1) * .066 if len(names) > 1 else s.r.uniform(-.035, .035); z = copies(s.b, cell[q], i, 2) if up and not j else .053 * up
            s.again(view(i), cell[q] @ T(x, -.004 - .024 * j, z) @ R('Z', s.r.uniform(-4, 4)))


@shop(23, 'Goldsboro Books, no. 23')
def goldsboro_23(s):
    """Shut and dark: stacks and signed copies near the glass, four tall black frames along the wall."""
    b = s.b = s.mesh('Window display'); room = s.mesh('Back of the shop'); r = s.r
    fill_cells(s, cubes(b, s.at(s.cx + .20, .38), (3, 3, 4), (.30, .312, .20)), {(0, 0): '+Night Before', (1, 0): '+Christmas Carol', (2, 0): 'Ghost', (0, 1): 'Snow Queen|Peter Pan', (1, 1): '+Curiosity', (2, 1): 'Railway|Secret', (0, 2): 'Lamplighter', (1, 2): 'Possum|Nonsense', (2, 2): 'Great Exp', (2, 3): 'Household|Jungle'})
    h = G.book_stack(b, s.at(s.x0 + .22, .56, None, 6), r, 8, 'modern', h=(.20, .25)); s.again(view(G.cover_named('Bleak')), s.at(s.x0 + .22, .57, s.deck + h, 8))
    for i, key in enumerate(('antiquary', 'thistle', 'tulip', 'cathedral')): G.framed(room, s.wall('right', 1.35 + i * .52, 1.30), G.picture(key), .40, .82, style='black', mount=.05)
    for i, key in enumerate(('music', 'survey', 'titlepage')): G.framed(room, s.wall('back', -1.0 + i * .62, 1.75 + .12 * (i % 2)), G.picture(key), .42, style='oak', mount=.04)
    book_wall(room, s.wall('left', 2.45, .06), 2.0, 2.3, .30, 7, r, 'mahogany', 'modern', 2, .05); room.bevel_box(-1.1, .3, 2.5, 3.0, .06, .95, G.finish('mahogany'), .006, s.m); s.window_strip(4, 3000)


@shop(27, 'Goldsboro Books, no. 27')
def goldsboro_27(s):
    """Shut and dark: one season's two titles stepping down over an orange floor, a wall of small black-framed photographs."""
    b = s.b = s.mesh('Window display'); room = s.mesh('Back of the shop'); r = s.r; G.tint(b, '#C4442A'); b.quad((s.x0 + .03, .24, s.deck + .002), (s.x1 - .03, .24, s.deck + .002), (s.x1 - .03, .83, s.deck + .002), (s.x0 + .03, .83, s.deck + .002), G.finish('card'), s.m); b.color = None
    one, two = 'Mariner', 'Raven'; fill_cells(s, cubes(b, s.at(s.cx - .14, .38, s.deck + .003), (4, 3, 3, 2), (.30, .312, .20)), {(0, 0): f'{one}|{one}', (1, 0): f'{two}|{two}', (2, 0): '+' + one, (3, 0): f'{two}|{two}', (0, 1): f'{two}|{two}', (1, 1): '+' + one, (2, 1): two, (3, 1): '+' + one, (0, 2): '+' + one, (1, 2): f'{two}|{two}', (2, 2): f'{one}|{one}', (0, 3): '+' + one})
    h = G.book_stack(b, s.at(s.x1 - .20, .50, None, -5), r, 6, 'modern', h=(.21, .25)); k = s.at(s.x1 - .20, .50, s.deck + h, -7) @ R('X', -18); b.bevel_box(-.125, .125, 0, .008, 0, .175, M.plain('#E8E6E0', .3, name='Tablet, white'), .004, k); b.quad((-.110, -.001, .014), (.110, -.001, .014), (.110, -.001, .161), (-.110, -.001, .161), M.plain('#0A0C12', .05, name='Dark screen', var=0), k)
    small = [G.piece(f'Small photograph {i}', G.framed_bit, f'miniature_{i}', .135, 'black', .022) for i in range(16)]
    for i in range(34): col, row_ = i % 7, i // 7; s.again(small[(i * 5) % 16], s.wall('right', 1.24 + col * .235 + .07 * (row_ % 2) + r.uniform(-.02, .02), 1.02 + row_ * .225 + r.uniform(-.025, .025)) @ R('Y', r.gauss(0, 1.2)))
    book_wall(room, s.wall('back', -.55, .06), 1.9, 2.3, .30, 7, r, 'ebony', 'modern', 3, gaps=.4); olive, navy = M.plain('#5E5A1E', .5, name='Panel, olive'), M.plain('#14192A', .5, name='Panel, navy'); room.bevel_box(.55, 1.05, 3.05, 3.50, 1.35, 2.55, olive, .006, s.m); room.bevel_box(.55, 1.05, 3.05, 3.50, .06, 1.35, navy, .006, s.m)
    globe_lamps(s, ((-.95, 1.6, 2.25), (-.30, 2.2, 2.25)), 0); s.window_strip(4, 3600)


def dress(no):
    """Dress one shop."""
    name, fn = SHOPS[no]; s = Stage(no, name); fn(s); s.done()


def build():
    coll('INTERIORS')
    for no in SHOPS: dress(no)
