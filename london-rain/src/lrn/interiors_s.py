"""What stands in the windows of the south side, odd numbers 1 to 27.

One function per shop, after dated photographs of each window. Most of the
stock comes from goods.py; what only these shops own is made here.
Everything is placed in the shop's own frame: x to the right, y into the
room, z up from the paving. The deck behind the glass runs from about
y .24 to .84; where a grille hangs behind the glass (y .27) nothing stands
in front of y .30.
"""
import math

import numpy as np
from mathutils import Vector

from . import goods as G
from . import layout as L
from . import mats as M
from .core import Mesh, R, S, T, coll, instance, rng, srgb
from .lamps import letters
from .nodes import V
from .rooms import DECK, DEPTH, boards, ceiling, group, lamp
from .shopfront import FY, RD, geom

FLOOR = .06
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
        self.no, self.name, self.r = no, name, rng('window', no)
        self.sp = L.shops()[no]
        self.g = g = geom(no, self.sp)
        self.m = L.bay_matrix(no)
        self.x0, self.x1 = g['win']
        self.cx = (self.x0 + self.x1) / 2
        self.deck, self.side, self.top = g['sill'] - .004, g['half'] - .061, ceiling(no)
        self.made = []
        self.front, self.room, self.lit = self.mesh('Window display'), self.mesh('Back of the shop'), self.mesh('Lights')
        self.paint = M.plain(self.sp['wall'], .7, name=f"Wall paint {self.sp['wall'].upper()}", var=.12)
        self._deck_corner()
        self._linings()
        for ob in coll('INTERIORS').objects:                 # the broad ceiling lights have no fitting: keep them out of the drops on the glass
            if ob.type == 'LIGHT' and ob.data.type == 'AREA' and ob.lightgroup == group(no):
                ob.visible_camera = ob.visible_transmission = False

    def _deck_corner(self):
        """The deck runs on into the corner behind the slanting light."""
        c, sg = self.g['corner'], self.g['sgn']
        y0, y1 = FY + .05, FY + .05 + DECK
        slant = lambda y: c + (self.g['inner'] - c) * (y - FY) / (RD - .04 - FY) - sg * .035
        plan = [(c - sg * .02, y0), (slant(y0), y0), (slant(y1), y1), (c - sg * .02, y1)]
        col = self.sp.get('deck', '#8A7350')
        self.front.prism_z(plan if sg > 0 else plan[::-1], self.deck - .045, self.deck - .001, M.plain(col, .55, name=f'Display deck {col.upper()}'), self.m)

    def _linings(self):
        """Lining between the outer window edge and the room, so that the stone pier does not show inside."""
        first, last = self.g['win'], self.g['win2'] or self.g['win']
        edges = [first[0] + .006] * (self.g['door'] != 'L') + [last[1] - .021] * (self.g['door'] != 'R')
        for x in edges: boards(self.front, FY + .05, .60, x, self.deck, self.g['head'] + .05, self.paint, self.m, .115 if self.sp.get('boarded', self.no % 3 == 0) else 9, 'y')

    def mesh(self, what):
        """Builder for one merged object, finished when the shop is done."""
        b = Mesh(f'{what}, {self.name}')
        self.made.append(b)
        return b

    def at(self, x, y, z=None, turn=0.0):
        """A place in the shop, on the deck unless a height is given."""
        return self.m @ T(x, y, self.deck if z is None else z) @ R('Z', turn)

    def wall(self, which, along, z):
        """Where a flat thing hangs: 'left', 'right' (along = y) or 'back' (along = x)."""
        if which == 'back': return self.m @ T(along, DEPTH - .022, z)
        s = -1 if which == 'left' else 1
        return self.m @ T(s * self.side, along, z) @ R('Z', -90 * s)

    def lining(self, which, along, z):
        """The same on the lining of the window, a hand's breadth behind the glass."""
        x, turn = (self.g['win'][0] + .022, 90) if which == 'left' else ((self.g['win2'] or self.g['win'])[1] - .022, -90)
        return self.m @ T(x, along, z) @ R('Z', turn)

    def slab(self, b, x0, x1, y0, y1, z0, z1, mat, bevel=.006):
        """Bevelled box in the frame of the shop."""
        b.bevel_box(x0, x1, y0, y1, z0, z1, mat, bevel, self.m)

    def again(self, mesh, m):
        """One more of a piece that is modelled only once."""
        ob = instance(mesh, 'INTERIORS', f'{mesh.name}, {self.name}', m)
        ob.lightgroup = group(self.no)
        return ob

    def light(self, what, at, watts, temp, bare=True, **kw):
        """Lamp of this shop. The camera and the drops on the glass never see it; bare lamps show in polished things."""
        ob = lamp(self.no, what, at, watts, temp, **kw)
        ob.visible_camera = ob.visible_transmission = False
        ob.visible_glossy = bare
        return ob

    def window_strip(self, watts, temp, win=None, y=FY + .07, what='window strip'):
        """Light behind the ventilator over the glass, thrown down on the display."""
        a, c = win or (self.x0, self.x1)
        x = (a + c) / 2
        ob = self.light(what, (x, y, self.g['head'] - .16), watts, temp, kind='AREA', aim=(x, y + .52, 1.2), size=((c - a) * .8, .05))
        ob.data.spread = math.radians(120)

    def jamb_strip(self, x, aim, watts, temp, y=.32):
        """Upright light beside the window, just behind the grille, for flat things that hang close to the glass."""
        self.light('jamb strip', (x, y, 1.80), watts, temp, kind='AREA', aim=aim, size=(.04, 1.9))

    def done(self):
        """Turn the builders into objects; everything of a shop belongs to its light group."""
        for b in self.made:
            if not b.f: continue
            ob = b.to_object('INTERIORS')
            ob.lightgroup = group(self.no)
            ob.visible_shadow = b is not self.lit


# --------------------------------------------------------------------------
# books
# --------------------------------------------------------------------------
def spine_row(b, m, width, r, h, d, palette, fill=.96):
    """Books at the back of a room: lettered spines with a top and two sides, nothing else."""
    cloth, sides, pages = G.spine_cloth(), G.finish('cloth'), G.finish('pages')
    x = -width / 2
    for t, hh, dd, kw in G._volumes(r, width * fill, h, d, palette):
        uv = G._spine_uv(kw['cell'], kw['ink'], kw['label'])
        y = r.uniform(0, .008)
        b.color = kw['col']
        b.quad((x, y, 0), (x + t, y, 0), (x + t, y, hh), (x, y, hh), cloth, m, [uv(0, 0), uv(1, 0), uv(1, 1), uv(0, 1)])
        b.add([(q, y + p, z) for q in (x, x + t) for p, z in ((0, 0), (0, hh), (dd, hh), (dd, 0))], [(0, 1, 2, 3), (7, 6, 5, 4)], sides, m)
        G.tint(b, kw['edge'])
        b.quad((x, y, hh - .003), (x + t, y, hh - .003), (x + t, y + dd, hh - .003), (x, y + dd, hh - .003), pages, m)
        x += t + .0006
    b.color = None


def book_wall(b, m, w, h, d, rows, r, wood='mahogany', palette='modern', bays=1, cornice=0.0, gaps=.12, base=.12):
    """Tall case of books against a wall, back at y = 0 and front towards -Y.

    rows: books per bay from bottom to top; cornice: how far a moulded head
    steps out; gaps: share of the compartments that are half empty; base:
    height of the first shelf, with cupboards below if it is high enough.
    """
    wd, bay = G.finish(wood), w / bays
    b.box(-w / 2, w / 2, -.012, 0, 0, h, wd, m)
    b.box(-w / 2, w / 2, -d + .02, -.01, 0, base, wd, m)
    for i in range(bays + 1):
        x = -w / 2 + i * bay
        b.bevel_box(x - .014, x + .014, -d, 0, 0, h, wd, .003, m)
        if base > .3 and i < bays: b.bevel_box(x + .05, x + bay - .05, -d + .006, -d + .022, .16, base - .05, wd, .008, m)
    for k in range(3 if cornice else 1):
        o = cornice * (k + 1) / 3
        b.bevel_box(-w / 2 - .014 - o, w / 2 + .014 + o, -d - .010 - o, 0, h + k * .035, h + (k + 1) * .035, wd, .010 if cornice else .004, m)
    pitch = (h - base - .03) / rows
    faces = G.covers('jacket') if palette == 'modern' else G.covers('cloth', 'leather', 'paper')
    for j in range(rows):
        z = base + j * pitch
        b.bevel_box(-w / 2, w / 2, -d + .006, -.01, z - .010, z + .012, wd, .002, m)
        for i in range(bays):
            c, half = m @ T(-w / 2 + (i + .5) * bay, -d + .03, z + .013), r.random() < gaps
            spine_row(b, c @ T(-bay * .22 if half else 0, 0, 0), (bay - .034) * (.5 if half else 1), r, (pitch * .62, pitch - .035), (d * .5, d * .8), palette, r.uniform(.9, .99))
            if half and pitch > .27: G.face_book(b, c @ T(bay * .22, .07, 0), r.choice(faces), min(.23, pitch - .04), 9, stand=None)


def on_view(b, m, i, size=.235, sticker=True):
    """Book face out in a clear sleeve; a sticker is the round label of a signed copy."""
    tilt = 9
    w, h = G.face_book(b, m, i, size, tilt, .026, None)
    if sticker:
        r = rng('label', i)
        k = m @ R('X', -tilt) @ T(w * r.choice((-.24, .26)), -.0272, h * r.choice((.20, .22, .70))) @ R('X', 90)
        G.tint(b, '#F4F1E8')
        b.lathe([(.0165, 0), (0, .0004)], G.finish('cardglass'), k, seg=18, cap=False)
        b.color = None


def view(words, size=.235, sticker=False):
    """Mesh of a book on view, found by words of its title and made once per size."""
    i = G.cover_named(words)
    return G.piece(f"{G.COVERS['covers'][i]['title']}, {'signed' if sticker else 'plain'}, {size * 1000:.0f} mm", on_view, i, size, sticker)


def lying(b, m, t, h, d, **kw):
    """Book on its back, spine to the street, so that the title reads the right way up."""
    G.book(b, m @ T(h / 2, -d / 2, 0) @ R('Y', -90), t, h, d, **kw)


# cells of the spine sheet that carry the title of one of the covers
SPINE_OF = {'Bleak': 32, 'Klara': 80, '84 Charing': 81, 'Waste': 111, 'Lamplighter': 120, 'Nonsense': 121, 'Peter Pan': 123, 'Snow Queen': 125}


def copies(b, m, words, n, size=.235):
    """A few flat copies of one title. Returns the height of the pile."""
    i, t = G.cover_named(words), .026
    board, r = G.shade(G.COVERS['covers'][i]['board'], 1.1), rng('copies', i)
    ink = 1 if sum(board) > .75 else 2
    for k in range(n): lying(b, m @ T(r.uniform(-.004, .004), 0, k * (t + .0006)) @ R('Z', r.uniform(-2, 2)), t, size, .155, col=board, cell=SPINE_OF[words], ink=ink, edge='#EEE6D2', bulge=.07)
    return n * (t + .0006)


def pile(b, m, r, n, h=(.20, .25), d=(.14, .17)):
    """Modern books lying flat, the biggest at the bottom. Returns the height of the pile."""
    z = 0.0
    for t, hh, dd, kw in sorted(G._volumes(r, 1.0, h, d, 'modern')[:n], key=lambda q: -q[1]):
        lying(b, m @ T(r.uniform(-.012, .012), r.uniform(-.008, .008), z) @ R('Z', r.uniform(-7, 7)), t, hh, dd, **kw)
        z += t + .0005
    return z


# --------------------------------------------------------------------------
# paper
# --------------------------------------------------------------------------
def notice(b, m, w, h, lines, paper='#F1ECDF', ink='#1A1714', frame=None, tilt=8):
    """Printed card, on its own or in a narrow frame, leaning back a little.
    lines: [(text, font, capital height, distance of the line below the top)]."""
    k = m @ R('X', -tilt)
    if frame: b.bevel_box(-w / 2 - .016, w / 2 + .016, -.004, .010, -.016, h + .016, G.finish(frame), .004, k)
    G.tint(b, paper)
    b.box(-w / 2, w / 2, -.0048, -.0040, 0, h, G.finish('cardglass' if frame else 'card'), k)
    b.color = None
    black = M.plain(ink, .6, name="Printer's ink " + ink, var=0)
    for text, font, cap, down in lines:
        letters(b, text, font, lambda x, y, z: (x, -.0052, h - down + y), black, k, height=cap, res=1)


def closed_card(b, m, w=.20):
    """The card most shops leave in the window for the week."""
    notice(b, m, w, w * .68, (('Closed for Christmas', 'LibreCaslonItalic', w * .072, w * .20), ('Back on', 'LibreCaslonText', w * .045, w * .35), ('2 January', 'LibreCaslonText', w * .098, w * .50)), tilt=14)


def parcel(b, r, m, w, d, h, paper='#A9824F', ribbon='#8E1F26'):
    """Wrapped book or box with a ribbon round it."""
    b.bevel_box(-w / 2, w / 2, -d / 2, d / 2, 0, h, M.plain(paper, .62, name='Wrapping paper ' + paper, var=.2), .004, m)
    G.tint(b, ribbon)
    vel, e = G.finish('velvet'), .0012
    b.box(-.007, .007, -d / 2 - e, d / 2 + e, -e, h + e, vel, m)
    b.box(-w / 2 - e, w / 2 + e, -.007, .007, -e, h + e, vel, m)
    for s in (-1, 1): b.tube([(0, 0, h + .002), (s * .022, .008, h + .020), (s * .036, .002, h + .012), (s * .018, -.004, h + .003), (0, 0, h + .002)], .0032, vel, m, seg=5)
    b.color = None


def mounted(b, m, key, w, margin=.075, h=None, paper='#EDE5D0'):
    """Print or map in a cream card mount, its foot at z = 0. Returns the height."""
    i = G.picture(key) if isinstance(key, str) else key
    pw, foot = w - 2 * margin, margin * 1.15
    h = h or pw / G.picture_aspect(i) + 2.15 * margin
    ph, card, g = h - 2.15 * margin, G.finish('card'), .003
    G.tint(b, paper)
    b.box(-w / 2, w / 2, 0, .003, 0, h, card, m)
    G.tint(b, '#FFFDF5')                                    # bevelled edge of the window cut in the mount
    b.quad((-pw / 2 - g, -.0004, foot - g), (pw / 2 + g, -.0004, foot - g), (pw / 2 + g, -.0004, foot + ph + g), (-pw / 2 - g, -.0004, foot + ph + g), card, m)
    b.color = None
    G.panel(b, m, -pw / 2, pw / 2, foot, foot + ph, -.0010, G.print_paper('sleeve'), G._window(G.PICTURES['pictures'][i]['rect'], G.PICTURES['size'], pw / ph))
    return h


def print_wall(b, m, r, w, h, kinds, size=.52):
    """Mounted prints pinned up a wall, not quite in rows, with gaps where some were sold."""
    pick, pin = G.pictures(*kinds), G.finish('brass')
    r.shuffle(pick)
    z, n = 0.0, 0
    while z < h - .3:
        x, tall = -w / 2 + r.uniform(0, .10), .30
        while x < w / 2 - .2:
            i = pick[n % len(pick)]
            n += 1
            ww = size * (1.12 if G.picture_aspect(i) > 1 else .72) * r.uniform(.84, 1.08)
            if x + ww > w / 2 + .05: break
            if r.random() > .10:
                q = m @ T(x + ww / 2, -.004 - .003 * (n % 2), z + r.uniform(-.02, .02)) @ R('Y', r.gauss(0, .6))
                hh = mounted(b, q, i, ww, .05)
                b.sphere((0, -.006, hh - .012), .004, pin, q, seg=6, rings=4)
                tall = max(tall, hh)
            x += ww + r.uniform(.012, .07)
        z += tall + .03


# --------------------------------------------------------------------------
# furniture and fittings
# --------------------------------------------------------------------------
def shelf(b, m, w, d, mat='white', brackets=0):
    """Shelf fixed to a wall: back at y = 0, top at z = 0."""
    mt, t = G.finish(mat), .022
    b.bevel_box(-w / 2, w / 2, -d, 0, -t, 0, mt, .003, m)
    side = ((0, -t), (-d * .8, -t), (-d * .72, -t - .02), (-.03, -t - d * .75), (0, -t - d * .8))
    for i in range(brackets):
        x = -w / 2 + w * (i + .5) / brackets
        b.add([(x + o, y, z) for o in (-.009, .009) for y, z in side], [(4, 3, 2, 1, 0), (5, 6, 7, 8, 9), (1, 2, 7, 6), (2, 3, 8, 7), (3, 4, 9, 8)], mt, m)


def glass_shelf(b, m, w, d):
    """Plate glass shelf with its bright front edge; top at z = 0, front at y = 0."""
    b.quad((-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, d, 0), (-w / 2, d, 0), G.finish('dome'), m)
    b.box(-w / 2, w / 2, -.0015, .0015, -.007, 0, M.plain('#BFD8CB', .10, name='Cut edge of glass', var=0), m)
    for x in (-w * .42, w * .42): b.bevel_box(x - .008, x + .008, .01, d, -.020, -.008, M.metal('Steel hinge', '#9A9C9A', .4), .002, m)


def vitrine(b, m, w, d, h, shelves, wood='ebony', base=.0):
    """Glazed cabinet, front at y = 0. base: height of a solid plinth. Returns the shelf heights."""
    wd, gl, q = G.finish(wood), G.finish('dome'), .022
    if base: b.bevel_box(-w / 2, w / 2, 0, d, 0, base, wd, .004, m)
    for x in (-w / 2, w / 2 - q):
        for y in (0, d - q): b.bevel_box(x, x + q, y, y + q, base, h, wd, .003, m)
    for z in (base, h - q * 1.6): b.bevel_box(-w / 2 - .006, w / 2 + .006, -.006, d + .006, z, z + q * 1.6, wd, .005, m)
    for x in (-w / 2 + q / 2, w / 2 - q / 2): b.quad((x, 0, base), (x, d, base), (x, d, h), (x, 0, h), gl, m)
    b.quad((-w / 2, q / 2, base), (w / 2, q / 2, base), (w / 2, q / 2, h), (-w / 2, q / 2, h), gl, m)
    upper = [base + (h - base) * i / shelves for i in range(1, shelves)]
    for z in upper: glass_shelf(b, m @ T(0, q, z), w - q, d - 1.5 * q)
    return [base + q * 1.6] + upper


def pots(b, m, r, width, n, h=(.09, .20)):
    """A crowd of small china and bronze for a shelf at the back: simple turned shapes, no two alike."""
    for i in range(n):
        hh = r.uniform(*h)
        w = hh * r.uniform(.22, .42)
        neck = w * r.uniform(.25, .8)
        if r.random() < .7: prof = [(w * .5, 0), (w * .55, hh * .04), (w * .40, hh * .10), (w * r.uniform(.7, 1.0), hh * r.uniform(.35, .55)), (neck, hh * .80), (neck * r.uniform(.9, 1.5), hh), (0, hh * .99)]
        else: prof = [(w * .5, 0), (w * .5, hh * .12), (w * .25, hh * .16), (w * .42, hh * .5), (w * .22, hh * .74), (w * .26, hh * .88), (0, hh)]
        G.tint(b, r.choice(('#E6E1D2', '#2F4A86', '#5A2E1A', '#B98A3A', '#7A1F22', '#D9C9A0', '#26201C', '#3E6A5A')))
        b.lathe(prof, G.finish('gilt' if r.random() < .15 else 'china'), m @ T(-width / 2 + width * (i + r.uniform(.25, .75)) / n, r.uniform(-.03, .03), 0), seg=8)
    b.color = None


def sash(b, m, w, h, frame, pane):
    """Old sash window seen from inside at night: a blind or frosted panes in a moulded frame."""
    f, a = M.plain(frame, .45, name='Window joinery ' + frame, var=.08), w / 2
    for x0, x1, z0, z1 in ((-a - .09, -a, 0, h), (a, a + .09, 0, h), (-a - .09, a + .09, h, h + .11), (-a - .11, a + .11, -.05, 0)): b.bevel_box(x0, x1, -.05, 0, z0, z1, f, .010, m)
    b.quad((-a, -.012, 0), (a, -.012, 0), (a, -.012, h), (-a, -.012, h), pane, m)
    for z in (.02, h * .5, h - .02): b.bevel_box(-a, a, -.034, -.012, z - .022, z + .022, f, .005, m)
    for x in (-a, 0, a): b.bevel_box(x - .016, x + .016, -.030, -.012, 0, h, f, .005, m)


def print_table(s, x, y, w, d, trays):
    """Table with a green baize top and boxes of bagged prints to leaf through."""
    b, wd = s.room, G.finish('darkoak')
    s.slab(b, x - w / 2, x + w / 2, y - d / 2, y + d / 2, .74, .785, wd)
    G.tint(b, '#1E4A34')
    b.box(x - w / 2 + .04, x + w / 2 - .04, y - d / 2 + .04, y + d / 2 - .04, .785, .787, G.finish('felt'), s.m)
    b.color = None
    for q in (x - w / 2 + .06, x + w / 2 - .06): s.slab(b, q - .03, q + .03, y - d / 2 + .02, y + d / 2 - .02, FLOOR, .74, wd)
    for i in range(trays): G.tray_of_prints(b, s.at(x - w / 2 + w * (i + .5) / trays, y, .788, s.r.uniform(-4, 4)), s.r, min(.54, w / trays - .05), .40, 24)


# --------------------------------------------------------------------------
# Christmas things
# --------------------------------------------------------------------------
def fairy_lights(b, r, m, path, per_m=16, size=.0042):
    """Warm pin lights on a fine wire along a path, each a tiny eight-sided drop."""
    P = [np.array(p, float) for p in path]
    lit = M.glow('Pin light 2300', temp=2300, strength=130, sample=False, camera=26)
    drop = [(1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0), (0, 0, 1.5), (0, 0, -1.5)]
    b.tube([tuple(p) for p in P], .0007, M.metal('Copper wire', '#8A5A34', .35), m, seg=3)
    for p, q in zip(P, P[1:]):
        for _ in range(max(1, round(np.linalg.norm(q - p) * per_m))):
            c = p + (q - p) * r.random() + [r.uniform(-.006, .006) for _ in range(3)]
            b.add([tuple(c + np.array(o) * size) for o in drop], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (1, 0, 5), (2, 1, 5), (3, 2, 5), (0, 3, 5)], lit, m)


def fir(b, r, m, path, reach=.055, per_m=900, droop=.3):
    """Fir greenery along a path: single needles, close enough to hide the wire."""
    P = [Vector(p) for p in path]
    green = [M.plain(c, .5, name='Fir ' + c, var=.2) for c in ('#1F3A22', '#2C4A2A', '#16301C')]
    b.tube(P, reach * .16, M.plain('#2A2116', .9, name='Twig'), m, seg=5)
    for p, q in zip(P, P[1:]):
        d = (q - p).normalized()
        u = d.orthogonal().normalized()
        w = d.cross(u)
        for _ in range(int((q - p).length * per_m)):
            a = r.uniform(0, 2 * math.pi)
            out = u * math.cos(a) + w * math.sin(a)
            foot = p.lerp(q, r.random())
            tip = foot + (out + d * r.uniform(.3, .9)).normalized() * reach * r.uniform(.6, 1.1) - Vector((0, 0, droop * reach * r.random()))
            wide = d.cross(out) * .0022
            b.add([foot - wide, foot + wide, tip], [(0, 1, 2)], green[int(r.random() * 3)], m)


def small_tree(b, lights, r, m, h=.62):
    """Little dressed fir in a pot, for a counter or a window corner."""
    G.tint(b, '#8E3A26')
    b.lathe([(.055, 0), (.075, .10), (.082, .10), (.082, .125), (.070, .125), (.068, .105), (0, .100)], G.finish('china'), m, seg=20)
    b.color = None
    b.tube([(0, 0, .1), (.004, .003, h * .6), (0, 0, h)], [.010, .006, .002], M.plain('#2A2116', .9, name='Twig'), m, seg=6)
    spread = lambda t: h * .36 * (1 - t) ** .85
    for i in range(46):
        t, a = (i + .5) / 46, i * 2.39996
        z, ln = .15 + (h - .17) * t, spread(t) + .02
        c, d = math.cos(a), math.sin(a)
        fir(b, r, m, [(0, 0, z + .02), (ln * c / 2, ln * d / 2, z + .022 - ln * .09), (ln * c, ln * d, z - ln * .18)], .036, 820)
        if i % 3 == 0:
            G.tint(b, r.choice(('#A3201F', '#C9A03C', '#C9A03C', '#E9E4D6')))
            b.sphere((ln * c, ln * d, z - ln * .18 - .016), .012, G.finish('china'), m, seg=10, rings=6)
            b.color = None
    b.sphere((0, 0, h + .012), .012, G.finish('gilt'), m, seg=6, rings=3)
    turns = [i / 40 for i in range(41)]
    fairy_lights(lights, r, m, [((spread(t) + .014) * math.cos(t * 34), (spread(t) + .014) * math.sin(t * 34), .15 + (h - .17) * t - .03 * (1 - t)) for t in turns], 20, .0034)


# --------------------------------------------------------------------------
# nos. 1 and 3, Storey's
# --------------------------------------------------------------------------
def hand_print(b, m, w, h):
    """Modern print in a cream mount: a white hand on a purple ground."""
    card, a, z0, z1 = G.finish('card'), h * .43, h * .16, h * .88
    G.tint(b, '#EDE5D0')
    b.box(-w / 2, w / 2, 0, .003, 0, h, card, m)
    G.tint(b, '#57206A')
    b.quad((-a, -.0006, z0), (a, -.0006, z0), (a, -.0006, z1), (-a, -.0006, z1), card, m)
    G.tint(b, '#F4F0E6')
    u = (z1 - z0) / 10
    palm = ((-1.7, 0), (1.5, 0), (2.2, 2.2), (2.3, 4.0), (1.0, 4.9), (-.8, 5.0), (-2.2, 4.3), (-2.3, 2.0))
    b.poly([(x * u, -.0012, z0 + (z + .7) * u) for x, z in palm], card, m)
    half = [math.pi * i / 6 for i in range(7)]
    for x, z, lean, ln in ((-1.75, 4.6, 14, 3.4), (-.55, 5.2, 3, 4.1), (.65, 5.1, -7, 3.8), (1.75, 4.3, -17, 2.9), (-2.2, 2.4, 52, 2.7)):
        finger = [(-.50 * math.cos(t), -.50 * math.sin(t) - .1) for t in half] + [(.44 * math.cos(t), ln - .5 + .44 * math.sin(t)) for t in half]
        b.poly([(p * u, 0, q * u) for p, q in finger], card, m @ T(x * u, -.0014, z0 + z * u) @ R('Y', -lean))
    b.color = None


@shop(1, "Storey's, no. 1")
def storeys_1(s):
    """A column of four mounted prints hung in the glass, the lowest a white hand on purple; red walls, more prints, a desk lamp."""
    b, room, r = s.front, s.room, s.r
    x, y, w, h = -.40, .56, 1.02, .475
    for i, key in enumerate((None, 'racehorse', 'bankside', 'nocturne')):
        k = s.at(x + r.uniform(-.008, .008), y, s.deck + .055 + i * (h + .036)) @ R('Y', r.gauss(0, .35))
        if key: mounted(b, k, key, w, .085, h, '#EDE5D0' if i % 2 else '#E6DCC2')
        else: hand_print(b, k, w, h)
    for q in (x - .40, x + .40): b.tube([(q, y + .006, s.deck + .05), (q, y + .006, s.g['head'] - .05)], .0014, G.finish('iron'), s.m, seg=4)
    G.framed(b, s.at(-1.20, .66, None, 8), G.picture('peony'), .34, style='black', stand='lean', lean=12)
    mounted(b, s.at(-1.13, .44, None, 14) @ R('X', -20), 'titlepage', .23, .03)
    for q, t in ((-.92, -6), (.18, -12)): G.ticket(b, s.at(q, .36, None, t), 1)
    # red walls full of prints, a table to leaf through, a plan chest with a lamp
    print_wall(room, s.wall('back', -.2, .95), r, 2.9, 1.95, ('map', 'engraving', 'botanical', 'print'))
    print_wall(room, s.wall('left', 2.2, .95), r, 2.4, 1.95, ('map', 'botanical', 'print'), .60)
    print_wall(room, s.wall('right', 2.4, 1.0), r, 2.0, 1.8, ('engraving', 'playbill', 'titlepage', 'music'))
    print_table(s, -.55, 2.05, 1.7, .58, 3)
    s.slab(room, .35, 1.25, 2.75, 3.40, FLOOR, .92, G.finish('mahogany'))
    for i in range(8): s.slab(room, .38, 1.22, 2.735, 2.755, .12 + i * .10, .20 + i * .10, G.finish('mahogany'), .004)
    G.table_lamp(room, s.at(.55, 3.05, .92), 'china', .46, '#2E5A6A')
    mounted(room, s.at(.98, 3.0, .922, 8) @ R('X', -88), 'england', .30, .04)
    for q, watts in ((s.x0 + .09, 13), (s.x1 - .09, 11)): s.jamb_strip(q, (x, y, 1.75), watts, 3600)


@shop(3, "Storey's, no. 3")
def storeys_3(s):
    """A very large map of London on the right under green shades, a smaller map at the sill, red walls full of mounted prints."""
    b, room, r, mah = s.front, s.room, s.r, G.finish('mahogany')
    mounted(b, s.at(1.07, .74, 1.02, 2) @ R('X', -5), 'london', 1.36, .095, 1.09)
    s.slab(b, .42, 1.72, .66, .80, .99, 1.018, mah, .005)
    for x in (.50, 1.64): s.slab(b, x - .02, x + .02, .70, .78, s.deck, .99, mah, .004)
    G.framed(b, s.at(.84, .47, None, -4), G.picture('environs'), .56, style='oak', stand='lean', lean=16)
    mounted(b, s.at(1.42, .50, None, 7) @ R('X', -18), 'parish', .46, .045)
    G.framed(b, s.at(-.17, .56, None, 6), G.picture('world'), .62, style='gilt', stand='easel')
    G.framed(b, s.at(.34, .66, None, -3), G.picture('cathedral'), .30, style='black', stand='lean', lean=13)
    G.telescope(b, s.at(-.70, .72, None, 14), .52, 20)
    G.pocket_watch(b, s.at(.50, .33), .026)
    for x, t in ((.22, 10), (1.24, -8)): G.ticket(b, s.at(x, .34, None, t), 1)
    G.shade_row(b, s.at(1.06, .56, s.top - .01), 2, .56, '#1F4A36', .56)
    # the room
    print_wall(room, s.wall('back', .25, .98), r, 3.2, 1.95, ('botanical', 'engraving', 'map', 'print', 'titlepage'))
    print_wall(room, s.wall('right', 2.3, .95), r, 2.2, 1.9, ('map', 'print', 'engraving'), .60)
    print_wall(room, s.wall('left', 2.45, 1.0), r, 1.9, 1.7, ('botanical', 'engraving'))
    print_table(s, .25, 2.15, 1.9, .56, 3)
    s.slab(room, -1.0, -.1, 2.7, 3.35, FLOOR, .84, mah)
    G.table_lamp(room, s.at(-.62, 2.95, .84), 'banker', .40)
    G.book_stack(room, s.at(-.30, 3.0, .84, 8), r, 4, 'antiquarian')
    s.window_strip(34, 3500)
    s.light('green shades', (1.06, .56, s.top - .70), 15, 2900, False, size=.06)


# --------------------------------------------------------------------------
# no. 5, Daniel Bexfield
# --------------------------------------------------------------------------
@shop(5, 'Daniel Bexfield')
def daniel_bexfield(s):
    """Dark behind its grille: silver on glass shelves that only catches what the street gives."""
    b, r, x0, x1 = s.front, s.r, s.x0, s.x1
    b.quad((x0 + .03, .832, s.deck), (x1 - .03, .832, s.deck), (x1 - .03, .832, 2.16), (x0 + .03, .832, 2.16), M.plain('#C6C3B6', .9, name='Display lining, pale grey', var=.1), s.m)
    low, high = 1.102, 1.662
    for z in (low, high): glass_shelf(b, s.at(s.cx, .42, z - .002), x1 - x0 - .16, .36)
    salver = G.piece('Silver salver', G.tray, .44, .33)
    stick = G.piece('Silver candlestick', G.candlestick, .25, 'silver', False, True)
    pot, cup_ = G.piece('Silver coffee pot', G.coffee_pot, .26), G.piece('Silver cup', G.goblet, .19)
    dish = G.piece('Silver bowl', G.bowl, .095, .075, 'silver', True, 12)
    for piece, x, y, z, turn, size in (
            (salver, -1.05, .66, high, 6, 1.0), (salver, -.62, .70, high, -4, 1.12), (salver, -.12, .66, high, 9, .96), (cup_, -1.42, .58, high, 0, 1.1),
            (pot, -1.33, .60, low, 160, 1.0), (pot, -.96, .64, low, 14, .86), (stick, -.12, .52, low, 12, 1.0), (stick, .06, .66, low, -8, 1.0), (cup_, .27, .56, low, 10, 1.0),
            (dish, -1.36, .52, None, 0, 1.15), (dish, -.98, .60, None, 20, .8), (dish, .24, .56, None, 40, 1.0), (stick, -1.14, .68, None, 0, 1.0), (stick, -.80, .69, None, 0, 1.0),
            (cup_, -.66, .50, None, -12, .72), (cup_, -.10, .62, None, 16, .9), (pot, .05, .56, None, 30, .7)):
        upright = R('X', 11) if piece is salver else R('X', 0)               # almost vertical, to mirror the lit windows across the street
        s.again(piece, s.at(x, y, z, turn) @ upright @ S(size))
    G.candelabrum(b, s.at(.26, .62, high, 8), .42)
    G.tea_set(b, s.at(-.50, .60, low, -6))
    k = s.at(-.38, .62, None, -9)                           # brass-bound writing box
    b.bevel_box(-.17, .17, -.11, .11, 0, .13, G.finish('mahogany'), .004, k)
    for x in (-.155, 0, .155): b.bevel_box(x - .012, x + .012, -.1125, .1125, -.001, .132, G.finish('brass'), .002, k)
    for i in range(16):                                     # snuff boxes and their little white labels
        k = s.at(x0 + .16 + i * .118, .37 + .025 * (i % 3), None, r.uniform(-40, 40))
        if i % 2: b.bevel_box(-.026, .026, -.017, .017, 0, .013, G.finish('silver'), .003, k)
        else: b.lathe([(.017, 0), (.018, .010), (.014, .016), (0, .017)], G.finish('silver'), k, seg=14)
        G.tint(b, '#EFEBE0')
        b.box(-.010, .010, 0, .0006, 0, .012, G.finish('card'), k @ T(0, -.030, 0) @ R('X', -20))
        b.color = None
    for z in (1.0, 1.45, 1.90):
        k = s.wall('back', -.2, z)
        shelf(s.room, k, 2.6, .28, 'darkoak')
        pots(s.room, k @ T(0, -.14, 0), r, 2.4, 8, (.10, .24))
    s.window_strip(4, 2700, y=.33)


# --------------------------------------------------------------------------
# no. 7, Bryars & Bryars
# --------------------------------------------------------------------------
def schoolhouse(b, m, opal):
    """Opal schoolhouse shade on a brass rod; m is the point on the ceiling."""
    br, z = G.finish('brass'), -.62
    b.lathe([(.045, -.020), (.048, 0)], br, m, seg=16)
    b.tube([(0, 0, 0), (0, 0, z)], .005, br, m, seg=6)
    b.lathe([(.055, z - .040), (.058, z - .010), (.030, z + .012), (.008, z + .02)], br, m, seg=18)
    b.lathe([(0, z - .205), (.075, z - .200), (.125, z - .172), (.142, z - .130), (.128, z - .088), (.085, z - .062), (.052, z - .040)], opal, m, seg=24)


@shop(7, 'Bryars & Bryars')
def bryars(s):
    """Maps and prints on easels, an open book; behind them a dim book room under a row of opal pendants."""
    b, room, r, oak = s.front, s.room, s.r, G.finish('oak')
    G.framed(b, s.at(.50, .63, None, 2), G.picture('parish'), .82, style='oak', stand='easel', lean=12)
    G.framed(b, s.at(1.16, .58, None, -9), G.picture('butterflies'), .33, style='black', stand='lean', lean=14)
    G.framed(b, s.at(-.04, .60, None, 10), G.picture('england'), .34, style='gilt', stand='lean', lean=12)
    G.open_book(b, s.at(.70, .40, None, -7), r, .24)
    s.again(view('Pepys', .215), s.at(.26, .37, None, 9))
    s.again(view('Birds', .20), s.at(1.06, .37, None, -12))
    G.book_stack(b, s.at(1.33, .46, None, 14), r, 4, 'antiquarian', h=(.16, .21), d=(.11, .14))
    G.book_stack(b, s.at(-.40, .66, None, -20), r, 5, 'antiquarian', h=(.18, .24), d=(.12, .15))
    G.ticket(b, s.at(.06, .32, None, 12), 1)
    G.ticket(b, s.at(1.20, .33, None, -8), 0)
    closed_card(b, s.at(-.13, .34, None, 16), .15)
    k = s.at(1.13, .80, 1.62, -5)                           # playbill hung in the upper right corner
    G.framed(b, k, G.picture('playbill'), .50, style='black', mount=.03)
    for q in (-.18, .18): b.tube([(q, 0, .72), (q, 0, s.top - 1.62)], .0014, G.finish('iron'), k, seg=4)
    # long table with a big globe and a map on it, dark cases round the walls
    s.slab(room, -.35, 1.35, 1.72, 2.36, .80, .845, oak)
    book_wall(room, s.m @ T(.50, 2.32, FLOOR), 1.62, .72, .52, 2, r, 'oak', 'cloth', 2, gaps=0)
    G.globe(room, s.at(1.02, 2.02, .846), .16, -10)
    mounted(room, s.at(.38, 1.98, .848, -6) @ R('X', -87), 'world', .56, .05)
    G.book_stack(room, s.at(-.10, 2.06, .846, 10), r, 5, 'antiquarian')
    book_wall(room, s.wall('back', .55, FLOOR), 2.2, 2.45, .30, 7, r, 'darkoak', 'antiquarian', 2, .05, .1)
    book_wall(room, s.wall('right', 2.25, FLOOR), 2.3, 2.45, .30, 7, r, 'darkoak', 'cloth', 2, .05, .1)
    print_wall(room, s.wall('left', 2.4, 1.05), r, 1.9, 1.5, ('map', 'print'), .58)
    opal = M.glow('Schoolhouse glass', temp=2700, strength=4.0, sample=False, camera=2.2)
    for i in range(5): schoolhouse(s.lit, s.at(-.45, 1.2 + i * .5, s.top), opal)
    s.window_strip(22, 3200)
    s.light('opal pendants', (-.45, 2.2, 2.36), 15, 2700, False, size=.15)


# --------------------------------------------------------------------------
# no. 9, Mark Sullivan & Son
# --------------------------------------------------------------------------
def trinkets(b, m, r, w, d, n):
    """Carpet of enamel boxes, pill boxes and small china on the front of the deck, some on top of others."""
    china, gilt = G.finish('china'), G.finish('gilt')
    for i in range(n):
        a = r.uniform(.018, .038)
        h = a * r.uniform(.45, .95)
        k = m @ T((i + r.random()) / n * w - w / 2, (i * .618 % 1) * d, .024 if r.random() < .14 else 0) @ R('Z', r.uniform(0, 180)) @ S(1, r.uniform(.62, 1.0), 1)
        G.tint(b, r.choice(('#1F3F7A', '#F0EBDD', '#8E1F2A', '#2E6A52', '#E3C98A', '#16161A', '#5E8FB0', '#C98FA0', '#F0EBDD', '#27407E')))
        b.lathe([(a, 0), (a, h * .60)], china, k, seg=8, cap=False)
        b.lathe([(a * 1.05, h * .58), (a * 1.05, h * .72)], gilt, k, seg=8, cap=False)
        b.lathe([(a, h * .72), (a * .85, h * .95), (0, h * 1.08)], china, k, seg=8)
    b.color = None


def silhouettes(s, side):
    """Miniatures up the lining of the window; every column hangs on its own cord, so the rows wander."""
    r = s.r
    for i in range(6):
        y, z, n = .375 + i * .124 + r.uniform(-.006, .006), 2.02 + r.uniform(-.035, .02), i * 7
        while z > .90:
            size = r.choice((.86, .96, 1.0, 1.0, 1.08, 1.26))
            style = 'gilt' if size > 1.2 and r.random() < .4 else 'black'
            z -= .115 * size
            n += 1
            if r.random() < .95: s.again(G.piece(f'Miniature {n % 16}, {style} frame', G.miniature, n, .115, style, False), side @ T(y, 0, z) @ R('Y', r.gauss(0, 1.3)) @ S(size))
            z -= r.uniform(.018, .034)


@shop(9, 'Mark Sullivan')
def mark_sullivan(s):
    """Marble heads in a row, bronzes on the ledge, silhouettes up the side, two painted officers, a tan-sailed yacht."""
    b, room, r = s.front, s.room, s.r
    # lining on the left of the window, with the officers above the miniatures
    x = s.x0 + .035
    s.slab(b, x - .02, x, .30, 1.12, s.deck, 3.0, s.paint, .002)
    side = s.m @ T(x + .001, 0, 0) @ R('Z', 90)
    silhouettes(s, side)
    G.framed(b, side @ T(.70, 0, 2.03), G.picture('scholar'), .15, .19, style='black', mount=.02)
    officer, bracket = G.piece('Staffordshire officer', G.officer, .33, '#24407E'), G.piece('Carved bracket', G.wall_bracket, .15, .21, 'darkoak')
    for y, t in ((.52, 38), (.90, 62)):
        s.again(bracket, side @ T(y, 0, 2.24))
        s.again(officer, s.m @ T(x + .085, y, 2.241) @ R('Z', t))
    # the deck: small boxes in front, the white row behind them
    G.tint(b, '#2B1712')
    b.quad((s.x0 + .04, .30, s.deck + .001), (s.x1 - .03, .30, s.deck + .001), (s.x1 - .03, .835, s.deck + .001), (s.x0 + .04, .835, s.deck + .001), G.finish('felt'), s.m)
    trinkets(b, s.at(s.cx, .325, s.deck + .002), r, 1.98, .24, 135)
    pots(b, s.at(s.cx, .545), r, 1.8, 14, (.05, .10))
    pots(b, s.at(s.x1 + .06, .70, None, 40), r, .28, 4, (.12, .22))
    closed_card(b, s.at(s.x1 - .17, .325, s.deck + .012, -9), .15)
    white = {k: G.piece(f'Marble bust, {k}', G.bust, k, .27, 'marble', 0, 2200) for k in G.BUSTS}
    white['lady'] = G.piece('Parian lamp bearer', G.figure, 'lampbearer', .30, 'parian', 0, 2400)
    row = (('goddess', .82), ('lady', .86), ('composer', .96), ('poet', .88), ('lady', 1.0), ('maestro', 1.05), ('philosopher', .92), ('general', 1.06), ('composer', .84), ('goddess', 1.02), ('lady', .92))
    for i, (k, size) in enumerate(row): s.again(white[k], s.at(s.x0 + .17 + i * .173 + r.uniform(-.012, .012), .69 + r.uniform(-.03, .035), None, r.uniform(-28, 28)) @ S(size))
    # ledge above them with the larger bronzes
    s.slab(b, s.x0 + .06, .02, .88, 1.28, FLOOR, 1.235, M.plain('#17110E', .5, name='Counter front, black', var=.1), .004)
    s.slab(b, s.x0 + .05, .03, .860, 1.30, 1.235, 1.262, G.finish('mahogany'), .005)
    top, man = 1.263, G.piece('Bronze walker', G.figure, 'walker', .40, 'bronze', 0, 2400)
    G.bust(b, s.at(-1.42, 1.02, top, 18), 'philosopher', .34, M.plain('#B07A52', .6, name='Terracotta', var=.2), 0, 1800)
    G.globe(b, s.at(-.565, 1.02, top), .098, -40)
    for piece, x, y, t, size in ((man, -1.22, 1.16, -30, .86), (white['general'], -1.02, 1.03, -8, 1.55), (man, -.80, 1.05, 14, 1.0), (white['lady'], -.13, 1.0, 12, 1.15),
                                 (G.piece('Green bronze lamp bearer', G.figure, 'lampbearer', .46, 'verdigris', 0, 2400), -.31, 1.05, -20, 1.0)):
        s.again(piece, s.at(x, y, top, t) @ S(size))
    # black showcase on the right, the yacht on top of it
    for z in vitrine(b, s.at(.215, .90, FLOOR), .40, .34, 1.90, 5, 'ebony', .62): pots(b, s.at(.215, 1.07, FLOOR + z + .001), r, .34, 7, (.07, .19))
    G.pond_yacht(b, s.at(.18, 1.08, 1.985, 10), .66)
    # the room: long white shelves on the left, dark ones across the back, a glazed cabinet by the door
    x = -s.side + .004
    room.quad((x, 1.13, 1.05), (x, DEPTH, 1.05), (x, DEPTH, 3.05), (x, 1.13, 3.05), M.plain('#EFE6CC', .6, name='Boarding, cream', var=.06), s.m)
    for z in (1.42, 1.86, 2.32):
        k = s.wall('left', 2.35, z)
        shelf(room, k, 2.30, .27, 'white', 4)
        pots(room, k @ T(0, -.13, 0), r, 2.2, 9, (.12, .30))
        for q in (-.95, -.30, .42): s.again(white[r.choice(tuple(G.BUSTS))], k @ T(q + r.uniform(-.1, .1), -.15, 0) @ R('Z', r.uniform(-20, 20)) @ S(r.uniform(.9, 1.25)))
    for z in (.95, 1.32, 1.70, 2.06):
        k = s.wall('back', -.35, z)
        shelf(room, k, 2.5, .24, 'mahogany')
        pots(room, k @ T(0, -.12, 0), r, 2.4, 12, (.10, .27))
    for x, z, key, w in ((-.85, 2.32, 'gale', .62), (.10, 2.34, 'lady', .36), (.75, 2.30, 'fruit', .56)): G.framed(room, s.wall('back', x, z), G.picture(key), w, style='gilt')
    k = s.wall('right', 2.35, FLOOR) @ T(0, -.40, 0)
    for z in vitrine(room, k, 2.0, .38, 2.25, 6, 'mahogany', .62): pots(room, k @ T(0, .20, z + .002), r, 1.9, 7, (.10, .24))
    # the second lamp also throws the pattern of the grille on the pier outside
    s.window_strip(64, 4400, y=.33)
    s.light('spot by the frame', (s.x1 - .10, .46, 2.66), 42, 4400, kind='SPOT', aim=(s.x0 - .02, .20, 1.45), size=.012, cone=84)


# --------------------------------------------------------------------------
# clothes for nos. 11 and 13, modelled with the clay tools of goods.py at
# life size: hem at z 0, neck at .76
# --------------------------------------------------------------------------
HEIGHTS = (.0, .16, .34, .50, .60, .66, .71, .76)
WIDTHS = (.222, .212, .188, .206, .212, .176, .108, .062)
DEPTHS = (.128, .120, .104, .124, .114, .090, .066, .056)
both = lambda *d: np.max(d, 0)                              # intersection of solids
any_of = lambda *d: np.min(d, 0)                            # their union


def _trunk(P, flat=1.0, grow=0.0, crease=0.0):
    """Body of a jacket: an oval whose width and depth change with height, creased at the waist."""
    x, y, z = P.T
    a, d = np.interp(z, HEIGHTS, WIDTHS) + grow, np.interp(z, HEIGHTS, DEPTHS) * flat + grow
    waist = .004 * np.sin(z * 52 + 3 * np.sin(x * 14) + 1.5 * np.sign(x)) * np.exp(-((z - .33) / .10) ** 2)
    hem = .012 * np.sin(x * 38 + z * 9) * np.clip(.22 - z, 0, .22)
    return both((np.hypot(x / a, y / d) - 1) * np.minimum(a, d) * .85 + crease * (waist + hem), -z, z - .765)


def _sleeves(P, hang=0.0, cuff=.045, thin=0.0):
    """Two set-in sleeves. hang 1 lets them drop straight, as on a hanger."""
    z, out = P[:, 2], []
    fold = .0035 * np.sin(z * 60 + 2 * np.sin(P[:, 1] * 30)) * np.exp(-((z - .37) / .07) ** 2)
    for s in (-1, 1):
        elbow, wrist = (s * (.250 - .010 * hang), .012, .360), (s * (.240 - .008 * hang), -.050 * (1 - hang) + .004, .01)
        arm = G.join(G.cap(P, (s * .176, .004, .622), elbow, .073 - thin, .055 - thin), G.cap(P, elbow, wrist, .055 - thin, .046 - thin), .02)
        out.append(both(arm + fold, cuff - z))
    return any_of(*out)


def _sewn(body, sleeves, z):
    """Set the sleeves into the shoulder; lower down they only touch the body."""
    return G.join(body, sleeves, .002 + .022 * np.clip((z - .46) / .10, 0, 1))


def _neckline(P, low, wide=.088):
    """The V between the lapels as a cutter, and its half width at every height."""
    x, y, z = P.T
    v = wide * np.clip((z - low) / (.70 - low), 0, 1.15)
    return both(np.abs(x) - v, y + .01, low - z), v


def _jacket(P, flat, hang, low, breast):
    """Tailored jacket with notched lapels and flap pockets. breast moves the front edge over for a double-breasted cut."""
    x, y, z = P.T
    side, (cut, v) = np.abs(x), _neckline(P, low)
    layer = lambda up, thick: np.abs(_trunk(P, flat, up)) - thick
    skirt = both(np.abs(x - .012) - .075 * np.clip((.13 - z) / .13, 0, 1) ** 1.6, y, z - .13)
    cloth = both(_sewn(_trunk(P, flat, 0, 1), _sleeves(P, hang), z), -cut, -skirt)
    wide = np.interp(z, (low, .54, .598, .604, .70, .76), (.004, .074, .088, .052, .046, .034))
    notch = both(np.abs(z - .60 + .35 * (side - v - .055)) - .0045, .034 - side + v)
    lapel = both(layer(.0065, .0045), np.abs(side - v - wide / 2) - wide / 2, y + .004, low + .004 - z, -notch)
    edge = both(layer(.004, .003), np.abs(x - .012 - breast) - .0016 - .5 * breast, y, z - low - .02, .10 - z)
    flaps = both(layer(.006, .0035), np.abs(side - .118) - .058, np.abs(z - .188) - .021, y)
    return any_of(cloth, lapel, edge, flaps)


def _shirt(P, flat, low):
    """What shows between the lapels: shirt front, neckband and two collar points."""
    x, y, z = P.T
    band = both(np.abs(np.hypot(x, (y - .004) / max(.5, flat)) - .058) - .004, np.abs(z - .752) - .020)
    point = lambda s: G.moved(lambda Q: G.block(Q, (0, 0, 0), (.030, .004, .024), .003), (s * .034, -.070 * flat - .012, .716), 1, s * 24, 24, s * 26)(P)
    return any_of(both(_trunk(P, flat, -.012), low - .03 - z), band, point(-1), point(1))


def _tie(P, flat, low):
    """Tie blade following the shirt front, and its knot."""
    x, y, z = P.T
    front = .012 - np.interp(z, HEIGHTS, DEPTHS) * flat
    blade = both(np.abs(x) - np.interp(z, (low - .02, .60, .688), (.036, .021, .012)), np.abs(y - front + .004) - .005, z - .688, low - .03 - z)
    return any_of(blade, G.ell(P, (0, -.066 * flat - .016, .705), (.019, .012, .019)))


def _tunic_trim(P, flat):
    """Standing collar, cuffs and shoulder straps of a parade tunic."""
    x, y, z = P.T
    collar = both(np.abs(np.hypot(x, (y - .004) / max(.55, flat)) - .067) - .006, np.abs(z - .748) - .036)
    cuffs = both(_sleeves(P, 1.0, .043, -.003), z - .120 + .25 * np.abs(np.abs(x) - .235))
    straps = both(np.abs(_sewn(_trunk(P, flat, .004), _sleeves(P, 1.0, .045, -.004), z)) - .003, np.abs(y) - .022, .655 - z, .07 - np.abs(x))
    return any_of(collar, cuffs, straps)


def _chevrons(P):
    """Three sergeant's stripes on each sleeve."""
    x, y, z = P.T
    across = np.abs(np.abs(x) - .222)
    stripe = np.abs((z - .44 - .55 * across) % .030 - .015) - .0065
    return both(np.abs(_sleeves(P, 1.0, .045, -.004)) - .003, stripe * .8, across - .046, y + .012, np.abs(z - .470 - .55 * across) - .044)


def garment(b, m, kind, cloth, flat=1.0, shirt='#EEE9DC', tie=None, buttons='#1B1816', double=False, tris=5200):
    """A 'jacket', 'waistcoat' or 'tunic' holding its shape on a stand (flat 1) or hanging against a wall (about .55)."""
    box, hang = ((-.33, -.18, -.01), (.33, .17, .80)), float(flat < 1)
    low = dict(jacket=.30 if double else .34, waistcoat=.37, tunic=.8)[kind]
    if kind == 'tunic':
        parts = [('coat', lambda P: _sewn(_trunk(P, flat, 0, 1), _sleeves(P, 1.0), P[:, 2]), *box, .009, tris, 'felt', cloth),
                 ('trim', lambda P: _tunic_trim(P, flat), *box, .007, tris // 3, 'felt', '#15151C'), ('stripes', _chevrons, *box, .006, tris // 5, 'felt', '#D2A94A')]
    elif kind == 'waistcoat':
        parts = [('coat', lambda P: both(_trunk(P, flat, .004, .6), .10 - P[:, 2], -_neckline(P, low, .105)[0]), *box, .009, tris // 2, 'felt', cloth),
                 ('sleeves', lambda P: _sewn(both(_trunk(P, flat, -.008), .12 - P[:, 2]), _sleeves(P, hang, .04, .010), P[:, 2]), *box, .010, tris // 2, 'cloth', shirt)]
    else:
        parts = [('coat', lambda P: _jacket(P, flat, hang, low, .055 * double), *box, .0065, tris, 'felt', cloth)]
    if kind != 'tunic': parts.append(('shirt', lambda P: _shirt(P, flat, low), (-.14, -.17, .28), (.14, .10, .79), .0065, tris // 5, 'cloth', shirt))
    if tie: parts.append(('tie', lambda P: _tie(P, flat, low), (-.06, -.17, .28), (.06, .02, .74), .005, tris // 12, 'velvet', tie))
    G.model(b, m, ('garment', kind, flat, double, tris), parts, 1.0)
    rows = dict(tunic=[(.022, .10 + .08 * i) for i in range(8)], waistcoat=[(.012, .14 + .06 * i) for i in range(4)],
                jacket=[(x, z) for x in (-.035, .078) for z in (.20, .285)] if double else [(.012, .22), (.012, .31)])[kind]
    G.tint(b, buttons)
    for x, z in rows:
        y = -np.interp(z, HEIGHTS, DEPTHS) * flat * math.sqrt(1 - (x / np.interp(z, HEIGHTS, WIDTHS)) ** 2) - .006
        b.sphere((x, y, z), .008, G.finish('brass' if kind == 'tunic' else 'china'), m, seg=8, rings=5, squash=(1, .55, 1))
    b.color = None


def hook(b, m):
    """Wire of a coat hanger, over the neck of a garment."""
    b.tube([(0, .01, .765), (0, .02, .795), (.012, .02, .810), (.006, .02, .825)], .003, G.finish('brass'), m, seg=5)


def tailors_stand(b, m, h=1.15, neck=.76, rise=.0):
    """Turned pole and tripod foot of a dummy with its hem at height h, and the wooden cap on the neck."""
    wd, z = G.finish('oak'), h + neck
    b.lathe([(.030, .10), (.022, .16), (.016, .20), (.016, h - .06), (.024, h - .02), (.024, h + .02 + rise)], wd, m, seg=14)
    b.lathe([(.056, z), (.060, z + .006), (.054, z + .022), (.020, z + .034), (.013, z + .044), (.020, z + .062), (0, z + .070)], wd, m, seg=20)
    G.tint(b, '#CDBE9E')
    b.lathe([(.053, z - .06), (.053, z + .002)], G.finish('cloth'), m, seg=20, cap=False)
    b.color = None
    for i in range(3): b.tube(G.spline3([(.012, 0, .20), (.07, 0, .17), (.15, 0, .06), (.19, 0, .012)], 4), .013, wd, m @ R('Z', 30 + i * 120), seg=8)


# --------------------------------------------------------------------------
# no. 11, Liberty Joy Archive
# --------------------------------------------------------------------------
def trousers(b, m, cloth, flat=.5, length=1.02):
    """Pressed trousers hanging from the waist at z = 0."""
    G.tint(b, cloth)
    n = 14
    turn = [2 * math.pi * i / n for i in range(n)]
    for s in (-1, 1):
        v = []
        for z, w, x in ((0, .100, .092), (-.10, .108, .098), (-.30, .100, .095), (-.62, .082, .082), (-length, .088, .078)):
            v += [(s * x + w * math.cos(a), w * flat * .7 * math.sin(a) * (1 + .25 * abs(math.cos(a))), z) for a in turn]
        b.add(v, [(j * n + i, (j + 1) * n + i, (j + 1) * n + (i + 1) % n, j * n + (i + 1) % n) for j in range(4) for i in range(n)], G.finish('felt'), m, True)
    b.color = None


def peg_rail(b, m, w):
    """Dark board with turned pegs, back at y = 0."""
    wd, n = G.finish('darkoak'), int(w / .115)
    b.bevel_box(-w / 2, w / 2, -.020, 0, -.045, .045, wd, .004, m)
    for i in range(n): b.lathe([(.009, 0), (.007, .035), (.010, .060), (.012, .066), (0, .070)], wd, m @ T(-w / 2 + w * (i + .5) / n, -.018, 0) @ R('X', 82), seg=8)


def red_lacquer():
    """High-gloss red of the chairs and the picture frame."""
    return M.plain('#B01E14', .06, name='Red lacquer', var=.03)


def lacquer_chair(b, m):
    """Tall-backed chair of flat red lacquered boards."""
    for x0, x1, y0, y1, z0, z1 in ((-.24, .24, -.22, .24, .36, .385), (-.24, .24, .235, .262, .10, 1.12), (-.255, -.23, -.24, .24, 0, .50), (.23, .255, -.24, .24, 0, .50), (-.24, .24, .05, .075, 0, .36)):
        b.bevel_box(x0, x1, y0, y1, z0, z1, red_lacquer(), .010, m)


@shop(11, 'Liberty Joy Archive')
def liberty_joy(s):
    """Two dressed stands in the window, suits on pegs along white boarded walls, red lacquer chairs, one red frame."""
    b, room, r, up = s.front, s.room, s.r, .47
    for x, y, t, kw in ((-.02, .56, 14, dict(kind='jacket', cloth='#D9CDB2', shirt='#C2A25E')), (.70, .60, -9, dict(kind='waistcoat', cloth='#22232B', tie='#7A1E2A'))):
        low = kw['kind'] == 'waistcoat'; tailors_stand(b, s.at(x, y, None, t), up, rise=.16 if low else 0)
        if low: G.tint(b, '#CDBE9E'); b.lathe([(.05, up + .055), (.118, up + .075), (.128, up + .13), (.122, up + .24)], G.finish('cloth'), s.at(x, y, None, t) @ S(1, .72, 1), seg=24, cap=False); b.color = None      # the calico form under a short garment
        garment(b, s.at(x, y, s.deck + up, t), **kw)
    chain = [(.205 * math.cos(a), .128 * math.sin(a), .335 + .012 * math.sin(5 * a)) for a in [i * math.pi / 12 for i in range(24)]]
    b.tube(chain, .006, G.finish('gilt'), s.at(.70, .60, s.deck + up, -9), seg=6, closed=True)
    k, w, h, t = s.at(1.30, .54, None, -10) @ R('X', -12), .20, .635, .03                                 # music hall bill in a red frame
    for x0, x1, z0, z1 in ((-w - t, -w, 0, h), (w, w + t, 0, h), (-w, w, 0, t), (-w, w, h - t, h)): b.bevel_box(x0, x1, -.026, 0, z0, z1, red_lacquer(), .004, k)
    bill = G.PICTURES['pictures'][G.picture('pantomime')]
    G.panel(b, k, -w, w, t, h - t, -.008, G.print_paper('glazed'), G._window(bill['rect'], G.PICTURES['size'], 2 * w / (h - 2 * t)))
    notice(b, s.at(1.02, .34, None, 12), .13, .085, (('Archive tailoring', 'Arimo', .0072, .030), ('bought, sold and lent', 'Arimo', .0056, .050)), tilt=18)
    G.framed(b, s.lining('right', .41, 1.56), G.picture('racehorse'), .27, style='black', mount=.03)
    # the long white room: scrubbed floor, pegs with suits, a low bench, two chairs
    z = FLOOR + .004
    room.quad((-s.side, .9, z), (s.side, .9, z), (s.side, DEPTH, z), (-s.side, DEPTH, z), M.wood('Scrubbed floor boards', '#C6A67A', '#9C7C52', .5), s.m)
    suits = dict(left=(('#5E1A2C', True, '#C9A23A'), ('#1D2136', False, '#8E2A2E'), ('#17171B', True, '#D9D3C4')), right=(('#2A2B30', False, '#7A4A2A'), ('#1E6A52', False, None), ('#1B1E2E', True, '#B9A06A')))
    for side, turn in (('left', 1), ('right', -1)):         # turn: which way along the rail leads into the room
        k = s.wall(side, 2.04, 2.16)
        peg_rail(room, k, 2.70)
        for i, (cloth, double, tie) in enumerate(suits[side]):
            q = k @ T(turn * (-.98 + i * .82 + r.uniform(-.06, .06)), -.085, -.80) @ R('Y', r.uniform(-2, 2))
            garment(room, q, 'jacket', cloth, .55, tie=tie, double=double, tris=2600)
            hook(room, q)
            if i != 1: trousers(room, q @ T(0, .01, .06), cloth)
        for x, z, key in ((-.58, -.78, 'nocturne'), (.24, -1.02, 'gale'), (1.02, .16, 'bankside')): G.framed(room, k @ T(turn * x, 0, z), G.picture(key), .36, style='black', mount=.05)
    for y, t in ((1.75, -96), (2.75, -84)): lacquer_chair(room, s.at(s.side - .52, y, FLOOR, t))
    s.slab(room, -1.25, .10, 2.55, 2.62, FLOOR, .86, M.plain('#EDEAE0', .4, name='White bench back', var=.05))
    G.tint(room, '#E9E2CF')
    for y0, y1, z0, z1 in ((2.05, 2.54, .36, .46), (2.44, 2.56, .50, .82)): s.slab(room, -1.2, .05, y0, y1, z0, z1, G.finish('leather'), .03)
    room.color = None
    G.framed(room, s.wall('back', .95, 1.35), G.picture('butterflies'), .46, style='black', mount=.06)
    s.window_strip(30, 3900)
    s.light('room spots', (s.cx, 2.05, s.top - .10), 22, 3600, kind='SPOT', aim=(s.cx + .3, 3.4, 1.3), size=.05, cone=130)


# --------------------------------------------------------------------------
# no. 13, London Medal Company
# --------------------------------------------------------------------------
def medal_board(s, m, w, h, rows, cols, cloth, lean=52):
    """Cloth-covered board on a slope, medals pinned to it in groups with a card under each group."""
    b, r, wd = s.front, s.r, G.finish('pine')
    k, pw, ph = m @ R('X', -lean), w / cols * .97, h / rows
    G.tint(b, cloth)
    b.box(-w / 2, w / 2, 0, .010, 0, h, G.finish('velvet'), k)
    b.color = None
    for x0, x1, z0, z1 in ((-w / 2 - .014, -w / 2, 0, h), (w / 2, w / 2 + .014, 0, h), (-w / 2, w / 2, -.014, 0), (-w / 2, w / 2, h, h + .014)): b.bevel_box(x0, x1, -.010, .012, z0, z1, wd, .003, k)
    for j in range(rows):
        i = 0
        while i < cols:
            n, ribbon = min(cols - i, r.choice((1, 2, 3, 3, 4))), r.randrange(11)
            for q in range(n):
                v = (ribbon + q * 3) % 11
                piece = G.piece(f'Medal {v}', G.medal, rng('medal', v), .0185, v)
                s.again(piece, k @ T(-w / 2 + (i + q + .5) * pw, -.001, (j + .24) * ph) @ R('Y', r.gauss(0, 2.5)) @ S(r.uniform(.94, 1.06)))
            x = -w / 2 + (i + n / 2) * pw
            G.tint(b, '#F2EDE0')
            b.box(x - .021, x + .021, -.0022, -.0010, (j + .05) * ph, (j + .17) * ph, G.finish('card'), k)
            b.color = None
            i += n


def bearskin(b, m, h=.33):
    """Guardsman's fur cap with its brass chain."""
    fur = lambda P: both(G.ell(P, (0, 0, .42), (.36, .42, .62)) + .030 * G.shag(P, 26) + .016 * G.shag(P, 60, 2), .03 - P[:, 2])
    G.model(b, m, 'bearskin', [('fur', fur, (-.5, -.56, 0), (.5, .56, 1.12), .028, 2600, 'felt', '#1C1815')], h)
    b.tube([(.36 * h * math.cos(a), .42 * h * math.sin(a) - .004, (.10 - .05 * abs(math.sin(a))) * h) for a in [math.pi + math.pi * i / 16 for i in range(17)]], .0045, G.finish('brass'), m, seg=5)


def pith_helmet(b, m):
    """White helmet with a brass spike and plate."""
    br, oval = G.finish('brass'), m @ S(.92, 1.12, 1)
    G.tint(b, '#E4DFCF')
    b.lathe([(.158, 0), (.162, .004), (.118, .030), (.106, .040), (.104, .075), (.090, .115), (.060, .145), (.018, .158), (0, .159)], G.finish('cloth'), oval, seg=26, cap=False)
    b.color = None
    b.lathe([(.020, .155), (.014, .170), (.008, .178), (.005, .215), (0, .232)], br, m, seg=12)
    b.lathe([(.108, .036), (.110, .052)], br, oval, seg=26, cap=False)
    b.sphere((0, -.118, .072), .026, br, m, seg=10, rings=6, squash=(1, .3, 1.2))


@shop(13, 'London Medal Company')
def london_medal(s):
    """Boards of medals on a slope behind the grille, caps and a bearskin above, a sergeant's red tunic; one small lit panel."""
    b, room, r, x0, x1 = s.front, s.room, s.r, s.x0, s.x1
    red, cream = M.plain('#A3171B', .5, name='Sign red', var=.05), M.plain('#D9D2BF', .6, name='Display board, cream')
    medal_board(s, s.at(x0 + .44, .335, None, 2), .66, .40, 3, 13, '#7A1218')
    medal_board(s, s.at(x1 - .40, .335, None, -3), .56, .40, 3, 10, '#D8CDB2')
    b.box(x0 + .08, x1 - .08, .700, .715, s.deck, s.deck + .27, cream, s.m)
    b.box(x0 + .08, x1 - .08, .700, .715, s.deck + .27, s.deck + .37, red, s.m)
    letters(b, 'THE LONDON MEDAL COMPANY', 'LibreBaskervilleB', lambda x, y, z: (s.cx + x, .698, s.deck + .32 + y), M.plain('#EFEBE0', .5, name='Sign lettering, white', var=0), s.m, width=1.24, res=1)
    s.again(view('Orders, Medals', .215), s.at(x1 - .40, .69, s.deck + .372, -6))
    G.medal_case(b, s.at(x0 + .30, .725, s.deck + .372, 5), r, .30, .20, 1)
    # glass shelf across the window with the headgear
    z = 1.36
    glass_shelf(b, s.at(s.cx, .52, z), 1.46, .28)
    for x, crown, band, t in ((-1.14, '#1B2030', '#7A1218', 12), (-.86, '#8A7F5A', '#6A5F3E', -10), (.02, '#F1EEE2', '#14161E', -16)): G.peaked_cap(b, s.at(x, .66, z, t), crown, band)
    bearskin(b, s.at(-.56, .68, z, 8))
    pith_helmet(b, s.at(-.26, .67, z, -6))
    # slatted wall on the left, the tunic in front of it on a rail
    for i in range(18): s.slab(b, x0 - .16, x0 - .145, .32, 1.50, .95 + i * .115, 1.057 + i * .115, cream, .002)
    k = s.at(x0 + .31, .60, 1.78, 24)
    garment(b, k, 'tunic', '#7E1316', .6, buttons='#C9A24A', tris=4200)
    hook(b, k)
    b.tube([(x0, .60, 2.59), (x1, .60, 2.59)], .010, G.finish('white'), s.m, seg=6)
    # small lit panel in the dark, and what it catches of the room
    x, y, z, w, h = -.22, 1.62, 1.62, .20, .54
    s.slab(room, x - w - .02, x + w + .02, y, y + .05, z - .02, z + h + .02, G.finish('white'), .004)
    s.lit.quad((x - w, y - .001, z), (x + w, y - .001, z), (x + w, y - .001, z + h), (x - w, y - .001, z + h), M.glow('Lit panel, white', temp=5200, strength=.9, sample=False), s.m)
    for text, cap, down, ink in (('MEDALS', .050, .10, red), ('MILITARIA', .036, .19, red), ('BOUGHT', .030, .30, G.finish('ebony')), ('SOLD & VALUED', .022, .37, G.finish('ebony'))):
        letters(room, text, 'LibreBaskervilleB', lambda q, v, _: (x + q, y - .003, z + h - down + v), ink, s.m, height=cap, res=1)
    for q in (.95, 1.45, 1.95):
        k = s.wall('back', .1, q)
        shelf(room, k, 2.6, .30, 'white')
        pots(room, k @ T(0, -.14, 0), r, 2.4, 9, (.12, .26))
    for i, cloth in enumerate(('#5A5238', '#2A2E3E', '#6A1A1C', '#4E4A34')): garment(room, s.wall('right', 1.45 + i * .46, 1.45) @ T(0, -.09, 0), 'jacket', cloth, .55, tris=1100)
    for q in vitrine(room, s.at(-1.15, 1.95, FLOOR), .95, .45, 1.15, 3, 'darkoak', .45): pots(room, s.at(-1.15, 2.18, FLOOR + q), r, .85, 7, (.06, .15))
    s.light('lit panel', (x, y - .03, z + h / 2), 1.8, 5000, kind='AREA', aim=(x, .4, 1.35), size=(2 * w, h))
    s.window_strip(12, 2900, (s.cx - .35, x1), .33)


# --------------------------------------------------------------------------
# no. 15, Sworders
# --------------------------------------------------------------------------
def convex_mirror(b, m, rad=.22):
    """Regency convex mirror: ebonised slip, gilt hollow with a ring of balls."""
    k, gw = m @ R('X', 90) @ S(rad), G.finish('giltwood')
    b.lathe([(1.0, 0), (1.0, .10), (.96, .16), (.84, .10), (.76, .17), (.71, .12)], gw, k, seg=36, cap=False)
    b.lathe([(.71, .12), (.69, .13), (.67, .07)], G.finish('ebony'), k, seg=36, cap=False)
    dome = [(.68 * math.sin(a), .07 + .68 * (math.cos(a) - math.cos(.55)) / math.sin(.55)) for a in [.55 * (1 - i / 6) for i in range(7)]]
    b.lathe(dome, M.metal('Mirror glass', '#E9EAE6', .02), k, seg=36, cap=False)
    for a in [i * math.pi / 9 for i in range(18)]: b.sphere((.90 * math.cos(a), .90 * math.sin(a), .13), .042, gw, k, seg=6, rings=4)


def canvas_back(b, m, w, h):
    """A picture turned to the wall: stretcher, brown canvas, an old label and a loop of cord."""
    k, a, t = m @ R('X', -9), w / 2, .045
    G.tint(b, '#9C8460')
    b.quad((-a, -.004, 0), (a, -.004, 0), (a, -.004, h), (-a, -.004, h), G.finish('card'), k)
    for x0, x1, z0, z1 in ((-a, t - a, 0, h), (a - t, a, 0, h), (-a, a, 0, t), (-a, a, h - t, h), (-a, a, h / 2 - .02, h / 2 + .02)): b.bevel_box(x0, x1, -.022, -.004, z0, z1, G.finish('pine'), .003, k)
    G.panel(b, k, -.05, .05, h * .62, h * .62 + .05, -.0045, G.bits(), G.bit('ticket_1'))
    G.tint(b, '#7A6A4E')
    b.tube([(-a + .02, -.024, h * .80), (0, -.026, h * .77), (a - .02, -.024, h * .80)], .0016, G.finish('card'), k, seg=4)
    b.color = None


def sofa(b, m):
    """Small buttoned sofa in mint wool on a mahogany frame."""
    mint = M.plain('#7FA88A', .85, name='Wool, mint', var=.12)
    b.bevel_box(-.72, .72, -.36, .30, .30, .44, mint, .045, m)
    b.bevel_box(-.72, .72, .16, .32, .40, .88, mint, .055, m @ R('X', -6))
    G.tint(b, '#5E8068')
    for i in range(16): b.sphere((-.58 + .166 * (i % 8), .112 - .012 * (i // 8), .60 + .13 * (i // 8)), .011, G.finish('cloth'), m, seg=6, rings=4)
    b.color = None
    for q in (-1, 1): b.tube(G.spline3([(q * .74, -.36, .02), (q * .76, -.36, .50), (q * .78, -.20, .62), (q * .76, .10, .58), (q * .74, .24, .10)], 5), .022, G.finish('mahogany'), m, seg=8)


def sunflowers(b, m):
    """Nine sunflowers in a blue-green bottle vase."""
    G.vase(b, m, 'bottle', .24, '#2E5A6A')
    for i in range(9):
        a = i * 2.4
        x, y, z = .10 * math.cos(a), .10 * math.sin(a), .49 + .06 * (i % 3)
        G.tint(b, '#3E5A34')
        b.tube([(0, 0, .19), (x * .5, y * .5, .19 + (z - .19) * .6), (x, y, z)], .003, G.finish('card'), m, seg=4)
        G.tint(b, '#E3A92E')
        b.lathe([(.045, 0), (.020, .008), (0, .006)], G.finish('card'), m @ T(x, y, z) @ R('X', 60) @ R('Y', 20 * math.sin(a)), seg=11)
    b.color = None


@shop(15, 'Sworders')
def sworders(s):
    """One gilt-framed portrait alone in a pale room; mirrors, a few pictures and a mint sofa behind."""
    b, room, r = s.front, s.room, s.r
    G.framed(b, s.at(s.cx + .02, .60, None, -3), G.picture('gentleman'), .93, style='swept', stand='lean', lean=6)
    canvas_back(b, s.at(s.x1 - .30, .73, None, -11), .46, .60)
    notice(b, s.at(s.x0 + .20, .40, None, 10), .19, .125, (('FINE INTERIORS', 'Arimo', .0095, .036), ('Winter sale, viewing', 'Arimo', .0068, .062), ('from 9 January', 'Arimo', .0068, .080)), tilt=16)
    G.framed(b, s.lining('right', .41, 1.58), G.picture('calm'), .27, style='gilt')
    # pictures under small white spots on the right, convex mirrors on the back wall
    white, x = M.plain('#E9E6DC', .35, name='Wall spot, white', var=0), s.side - .34
    for key, w, style, y, z in (('abbey', .46, 'gilt', 1.35, 1.38), ('scholar', .50, 'swept', 2.05, 1.34), ('valley', .62, 'gilt', 2.85, 1.48)):
        G.framed(room, s.wall('right', y, z), G.picture(key), w, style=style)
        G.spotlight(room, s.wall('right', y, 2.72) @ T(0, -.34, 0), (0, .34, -.95), white)
    room.tube([(x, 1.1, 2.725), (x, 3.2, 2.725)], .012, white, s.m, seg=8)
    mirror = G.piece('Convex mirror', convex_mirror, .2)
    for x, z, size in ((-1.30, 2.28, 1.05), (-1.36, 1.72, 1.12), (-.82, 2.16, 1.0), (-.80, 1.62, 1.10), (-.36, 2.34, .62), (-.02, 2.18, .88), (-.30, 1.92, .50), (.02, 1.68, .92), (.34, 2.30, .72), (.38, 1.88, .80)):
        s.again(mirror, s.wall('back', x, z) @ S(size))
    # sofa, glass table with catalogues, a chest with flowers
    sofa(room, s.at(-.55, 3.02, FLOOR))
    glass_shelf(room, s.at(.25, 1.95, .46), .95, .55)
    for x in (-.42, .42):
        for y in (2.01, 2.44): room.tube([(.25 + x, y, FLOOR), (.25 + x * .9, y, .455)], .012, G.finish('brass'), s.m, seg=8)
    pile(room, s.at(.10, 2.2, .462, 8), r, 3)
    pile(room, s.at(.45, 2.25, .462, -14), r, 2, (.24, .30), (.18, .22))
    s.slab(room, .72, 1.28, 3.05, 3.50, FLOOR, .84, G.finish('mahogany'), .008)
    for i in range(3): s.slab(room, .75, 1.25, 3.030, 3.052, .12 + i * .235, .32 + i * .235, G.finish('mahogany'))
    sunflowers(room, s.at(1.02, 3.26, .84))
    s.window_strip(30, 3700)
    s.light('gallery ceiling', (s.cx, 2.3, s.top - .06), 26, 3400, kind='AREA', aim=(s.cx, 2.7, 0), size=(1.8, .8))


# --------------------------------------------------------------------------
# no. 17, First Edition
# --------------------------------------------------------------------------
def espresso_machine(b, m):
    """Two-group espresso machine in black with a cup warmer on top; the working side faces -Y."""
    blk, st = M.plain('#121213', .22, name='Machine, black', var=.05), M.metal('Machine, chrome', '#D2D2CE', .12)
    for x0, x1, y0, y1, z0, z1, mat, e in ((-.36, .36, -.24, .22, 0, .085, blk, .012), (-.35, .35, .02, .22, .08, .44, blk, .020), (-.36, .36, -.20, .22, .36, .47, blk, .025), (-.33, .33, -.235, .02, .085, .095, st, .003)):
        b.bevel_box(x0, x1, y0, y1, z0, z1, mat, e, m)
    b.tube([(-.33, -.19, .50), (.33, -.19, .50), (.33, .20, .50), (-.33, .20, .50)], .006, st, m, seg=6, closed=True)
    for x in (-.15, .15):
        b.lathe([(.040, .28), (.040, .36)], st, m @ T(x, -.12, 0), seg=16)
        b.lathe([(.036, .235), (.036, .275)], st, m @ T(x, -.12, 0), seg=16)
        b.tube([(x, -.15, .255), (x, -.30, .240)], .013, blk, m, seg=8)
    for x in (-.31, .31): b.tube(G.spline3([(x, -.16, .37), (x, -.22, .33), (x * .97, -.23, .22), (x * .94, -.22, .13)], 4), .005, st, m, seg=6)


def cup(b, m, saucer=True):
    """White cup, with or without its saucer."""
    ch = G.finish('china')
    G.tint(b, '#F1ECE0')
    if saucer: b.lathe([(.022, 0), (.050, .006), (.066, .012), (.064, .014), (.0, .007)], ch, m, seg=24)
    b.lathe([(.020, .007), (.026, .012), (.038, .034), (.041, .058), (.039, .058), (.034, .034), (.0, .016)], ch, m, seg=22)
    b.tube([(q, 0, z) for q, z in G.spline3([(.039, .050), (.057, .048), (.053, .028), (.034, .024)], 4)], .003, ch, m @ R('Z', -30), seg=6)
    b.color = None


def paper_cups(b, m, n, tone='#D9C9A8'):
    """Tower of nested take-away cups."""
    G.tint(b, tone)
    for i in range(n): b.lathe([(.029, .013 * i), (.040, .013 * i + .092), (.042, .013 * i + .094), (.040, .013 * i + .097), (.036, .013 * i + .094)], G.finish('card'), m, seg=14, cap=i == 0)
    b.color = None


def bottle(b, m, glass, foil, label):
    """Wine bottle with a plain label."""
    ch = G.finish('china')
    G.tint(b, glass)
    b.lathe([(.036, 0), (.038, .004), (.038, .185), (.034, .205), (.016, .245), (.0145, .285), (.0145, .300)], ch, m, seg=16)
    G.tint(b, foil)
    b.lathe([(.0155, .255), (.0155, .302), (0, .303)], ch, m, seg=14)
    G.tint(b, label)
    b.lathe([(.0385, .055), (.0385, .145)], G.finish('card'), m, seg=16, cap=False)
    b.color = None


def cafe_chair(b, m):
    """Bentwood chair: round seat, hooped back, splayed legs."""
    wd = M.wood('Bentwood, black', '#1C1512', '#0E0A08', .3)
    b.lathe([(.195, .438), (.205, .445), (.205, .462), (.190, .468), (.0, .462)], wd, m, seg=28)
    for a in (-38, -142):
        c, d = math.cos(math.radians(a)), math.sin(math.radians(a))
        b.tube([(.16 * c, .16 * d, .45), (.20 * c, .20 * d, .22), (.235 * c, .235 * d, 0)], [.017, .015, .012], wd, m, seg=8)
    leg = lambda q: [(q * .235, .235, 0), (q * .205, .17, .30), (q * .213, .15, .50)]
    hoop = lambda w, up, y, deep, n: [(w * math.cos(a), y + deep * math.sin(a), .50 + up * math.sin(a)) for a in [math.pi * i / n for i in range(n + 1)]]
    b.tube(leg(1) + hoop(.215, .42, .15, .05, 14)[1:-1] + leg(-1)[::-1], .013, wd, m, seg=8)
    b.tube([(.13, .145, .46)] + hoop(.135, .30, .152, .04, 12) + [(-.13, .145, .46)], .009, wd, m, seg=7)
    b.tube([(.165 * math.cos(a), .165 * math.sin(a), .22) for a in [i * math.pi / 12 for i in range(24)]], .008, wd, m, seg=6, closed=True)


def cyclamen(b, m, r):
    """Pink cyclamen in a red glazed pot."""
    card = G.finish('card')
    G.tint(b, '#B5301E')
    b.lathe([(.036, 0), (.050, .070), (.055, .072), (.055, .088), (.047, .088), (.044, .070), (0, .078)], G.finish('china'), m, seg=22)
    leaf, petal = ((-.3, 0), (-.5, .8), (.5, .7), (1.3, 0), (.5, -.7), (-.5, -.8)), ((.002, 0, 0), (.007, .009, .012), (.004, 0, .034), (.007, -.009, .012))
    for i in range(16):
        a, q, w = i * 2.39996, r.uniform(.030, .062), r.uniform(.018, .026)
        p = q * math.cos(a), q * math.sin(a), r.uniform(.105, .140)
        G.tint(b, r.choice(('#3E6A3C', '#54804A', '#2F5432')))
        b.tube([(0, 0, .078), p], .0011, card, m, seg=3)
        b.add([(x * w, y * w, -.005 * abs(x)) for x, y in leaf], [(0, 1, 2, 3), (0, 3, 4, 5), (3, 2, 1, 0), (5, 4, 3, 0)], card, m @ T(*p) @ R('Z', math.degrees(a)) @ R('Y', r.uniform(-25, 15)))
    for i in range(9):
        a, q = i * 2.39996 + 1, r.uniform(.005, .038)
        p = q * math.cos(a), q * math.sin(a), r.uniform(.160, .205)
        G.tint(b, '#7A3A32')
        b.tube([(0, 0, .08), (p[0] * .7, p[1] * .7, p[2] * .7), p], .0012, card, m, seg=3)
        G.tint(b, r.choice(('#D85A86', '#C93E70', '#E27C9E')))
        for j in range(5): b.add(petal, [(0, 1, 2, 3), (3, 2, 1, 0)], card, m @ T(*p) @ R('Z', j * 72 + a * 50) @ R('Y', 14))
    b.color = None


@shop(17, 'First Edition')
def first_edition(s):
    """The closed cafe: a marble table by the glass with a red pot and two cups, the counter and its machine, windows at the back, bright hardbacks."""
    b, room, r = s.front, s.room, s.r
    blk, oak = M.plain('#161513', .35, name='Joinery, black', var=.06), G.finish('oak')
    # table, chairs, and what was left on them
    x, y, z = -.52, 1.02, .775
    b.lathe([(.345, z - .022), (.350, z - .018), (.350, z - .004), (.345, z), (0, z)], M.plain('#E3DFD6', .12, name='White marble slab', var=.25), s.at(x, y, 0), seg=48)
    b.lathe([(.20, FLOOR), (.20, .076), (.045, .10), (.026, .13), (.024, z - .06), (.10, z - .022)], blk, s.at(x, y + .06, 0), seg=24)
    cyclamen(b, s.at(x + .02, y - .06, z), r)
    cup(b, s.at(x - .17, y - .08, z, 30))
    cup(b, s.at(x + .20, y + .01, z, -80))
    chair = G.piece('Bentwood chair', cafe_chair)
    for q, p, t in ((x - .62, y + .22, -112), (x + .60, y + .34, 74), (.95, 2.0, 20)): s.again(chair, s.at(q, p, FLOOR, t))
    # the deck serves as a window seat: a small tree, the last parcels, the holiday card
    small_tree(b, s.lit, r, s.at(s.x0 + .27, .52), .56)
    parcel(b, r, s.at(s.x0 + .56, .50, None, 14), .24, .17, .05)
    parcel(b, r, s.at(s.x0 + .57, .51, s.deck + .051, -8), .20, .14, .035, '#7A1A22', '#C9A24A')
    s.again(view('Christmas Carol', sticker=True), s.at(s.x1 - .80, .47, None, 5))
    s.again(view('Night Before Christmas', sticker=True), s.at(s.x1 - .60, .50, None, -7))
    closed_card(b, s.at(s.x1 - .30, .36, None, 12), .24)
    # counter along the left wall with the machine, cups stacked on its warmer
    a = -s.side
    s.slab(room, a, a + .62, 1.72, 3.40, FLOOR, .93, blk)
    s.slab(room, a, a + .66, 1.68, 3.42, .93, .965, oak)
    k = s.at(a + .34, 2.42, .966, 90)
    espresso_machine(room, k)
    for i in range(4): paper_cups(room, k @ T(-.24 + i * .16, .10 + .02 * (i % 2), .505), 5 - i % 3, ('#E9DCC0', '#C9A878')[i % 2])
    for i in range(5): cup(room, k @ T(-.26 + i * .125, -.10, .505), saucer=False)
    paper_cups(room, s.at(a + .25, 1.86, .966), 7)
    room.lathe([(.055, 0), (.050, .30), (.075, .31), (.085, .42), (.080, .425), (0, .425)], blk, s.at(a + .24, 2.98, .966), seg=18)
    # shelves with wine and teapots, a playbill
    wines = (('#1E3A22', '#8E1A20', '#6FA0B0'), ('#17140F', '#B08A3A', '#EDE6D4'), ('#C98A5A', '#A31B1F', '#6FA0B0'), ('#1E3A22', '#17140F', '#EDE6D4'))
    for z in (1.42, 1.86): shelf(room, s.wall('left', 2.62, z), 1.25, .20, 'white')
    for i in range(8): bottle(room, s.wall('left', 2.10 + i * .148, 1.86) @ T(0, -.10, 0), *r.choice(wines))
    for i in range(4): G.tea_pot(room, s.wall('left', 2.17 + i * .30, 1.42) @ T(0, -.10, 0) @ R('Z', 180), .125, 'silver', '#F1EEE6')
    G.framed(b, s.lining('left', .36, 1.34), G.picture('playbill'), .40, style='black', mount=0)            # seen face on by whoever comes from the west
    # cash desk with a cake case and a closed laptop, two old windows, the wall of hardbacks
    s.slab(room, -.45, .62, 2.42, 2.92, FLOOR, .90, blk)
    s.slab(room, -.49, .66, 2.38, 2.96, .90, .935, oak)
    s.slab(room, .18, .46, 2.55, 2.75, .936, .950, M.plain('#8E9092', .3, name='Closed laptop', metallic=.6), .004)
    z = .936 + vitrine(room, s.at(-.20, 2.46, .936), .44, .38, .46, 2, 'ebony')[0]
    for i in range(5):
        G.tint(room, r.choice(('#A9743A', '#6A3A1E', '#D9B06A')))
        room.sphere((-.35 + .075 * i, 2.64, z + .026), .032, G.finish('leather'), s.m, seg=10, rings=6, squash=(1, 1, .7))
    room.color = None
    for x in (-.72, .22): sash(room, s.wall('back', x, 1.12), .66, 1.50, '#161513', M.plain('#7E8266', .35, name='Frosted pane, night', var=.35))
    book_wall(room, s.wall('right', 2.35, FLOOR), 2.2, 2.42, .30, 7, r, 'ebony', 'modern', 3, gaps=.45)
    book_wall(room, s.wall('back', 1.28, FLOOR), .98, 2.42, .30, 7, r, 'ebony', 'modern', 1, gaps=.6)
    s.window_strip(15, 2750)
    s.light('counter spots', (-.70, 1.85, 2.92), 95, 2500, kind='SPOT', aim=(-1.0, 3.2, 1.35), size=.03, cone=120)


# --------------------------------------------------------------------------
# nos. 19 and 21, Watkins Books
# --------------------------------------------------------------------------
WORDS = ('REFRESH THE MIND ·', 'HEAL THE BODY ·', 'AWAKEN THE SPIRIT ·')
ESOTERIC = (('Tarot', 'Herbal', 'Rubáiyát', 'Goblin', 'Innocence', 'Moonstone', 'Household'), ('Ghost', 'Time Machine', 'Mariner', 'Raven', 'Night and Day', 'Kew', 'Tempest'), ('Canterbury', 'Snow Queen', 'Turn of', 'Waste', 'Shropshire', 'Pepys'))


def heading_green():
    """Paint of the shop's signs and shelf headings."""
    return M.plain('#16382C', .5, name='Heading board, green')


def see_through(share, shader):
    """Shader that covers only a share of the clear glass behind it."""
    return lambda g: g.mix_shader(share, V(g, g.node('ShaderNodeBsdfTransparent').outputs[0]), shader(g))


def frosted_band(s, win, z0=2.28, z1=2.62):
    """Etched strip across the top of the glass: three phrases that never quite begin or end."""
    a, c, y, n = win[0] + .058, win[1] - .058, FY + .006, 4
    b = s.mesh('Etched glass')
    veil = G._mat('Etched glass', see_through(.11, lambda g: g.add_shader(g.principled(Base_Color=srgb('#E9EFE6'), Roughness=.9), g.bsdf('Translucent', Color=srgb('#E9EFE6')))))
    ink = G._mat('Etched lettering', see_through(.42, lambda g: g.principled(Base_Color=srgb('#8E8768'), Roughness=.6)))
    b.quad((a, y, z0), (c, y, z0), (c, y, z1), (a, y, z1), veil, s.m)
    for i in range(n):
        line = ' '.join((WORDS * 2)[(i * 2) % 3:])
        z = z1 - (i + .5) * (z1 - z0) / n
        letters(b, line[i * 3:i * 3 + int((c - a) / .0315)].strip(), 'Federo', lambda u, v, _: ((a + c) / 2 + u, y - .001, z + v), ink, s.m, width=(c - a) * .97, res=1)


def tier(s, x0, x1, y, z, titles, size=.215):
    """A line of books face out, resting on each other's shoulders where space is short."""
    step = (x1 - x0) / len(titles)
    for i, w in enumerate(titles): s.again(view(w, size), s.at(x0 + step * (i + .5) + s.r.uniform(-.012, .012), y + .012 * (i % 2), z, s.r.uniform(-4, 4)))


def geode(b, m, r, h=.42):
    """Split amethyst cathedral: a dark stone hood, a pale agate rim and a cave of crystals."""
    n = 18
    line = [-math.pi + 2 * math.pi * i / n for i in range(n)]
    ring = lambda q, y: [(q * h * .27 * math.sin(t) * (1.1 - .35 * abs(t) / math.pi), y, h * (.50 - .49 * q * math.cos(t))) for t in line]
    rind, rim = M.plain('#4A4640', .9, name='Geode rind', var=.6), M.plain('#C9C2D4', .25, name='Agate rim', var=.4)
    for mat, rings in ((rim, (ring(.76, -.006), ring(.90, -.012))), (rind, (ring(.90, -.012), ring(1.0, .010), ring(1.02, .09), ring(.7, .15), ring(.2, .17)))):
        v = [(x + r.uniform(-.003, .003), y, z + r.uniform(-.003, .003)) for q in rings for x, y, z in q]
        b.add(v, [(j * n + i, (j + 1) * n + i, (j + 1) * n + (i + 1) % n, j * n + (i + 1) % n) for j in range(len(rings) - 1) for i in range(n)], mat, m, True)
    crystals = [M.plain(c, .08, name=f'Amethyst points {c}', var=.2) for c in ('#7B4CC0', '#9A6BE0', '#E6DAF6')]
    for _ in range(190):
        t, q, e = r.uniform(0, 2 * math.pi), .82 * r.random() ** .45, r.uniform(.009, .019)
        k = m @ T(q * h * .27 * math.sin(t), .075 * (1 - q ** 2), h * (.5 - .49 * q * math.cos(t))) @ R('Z', r.uniform(-30, 30)) @ R('X', 90 + r.uniform(-40, 25))
        foot = [(.5 * e * math.cos(a), .5 * e * math.sin(a), 0) for a in [j * math.pi / 2.5 for j in range(5)]]
        b.add(foot + [(0, 0, e * 1.5)], [(j, (j + 1) % 5, 5) for j in range(5)], crystals[min(2, int(r.random() * 3.4))], k)


def hanging_lantern(b, m, h=.42):
    """Pointed brass lantern on a chain from z = 0, faceted, with a finial above and below."""
    br, z = G.finish('brass'), -.30
    b.tube([(0, 0, 0), (0, 0, z)], .0022, br, m, seg=5)
    prof = ((0, 0), (.020, .02), (.055, .06), (.020, .10), (.040, .13), (.085, .18), (.030, .24), (.060, .27), (.150, .36), (.190, .47), (.165, .58), (.085, .68), (.035, .72), (.060, .77), (.022, .84), (.010, .96), (0, 1.0))
    b.lathe([(q * h, z - d * h) for q, d in prof], br, m, seg=10, smooth=False)


def candles(b, r, m, n=4, spread=.16):
    """Church candles of different heights on a brass dish, not lit."""
    b.lathe([(.5 * spread + .035, 0), (.5 * spread + .045, .010), (.5 * spread + .035, .012), (0, .006)], G.finish('brass'), m, seg=28)
    for i in range(n):
        a, q, h, w = i * 2.39996, spread * .42 * (i / n) ** .5, r.uniform(.07, .17), r.uniform(.020, .029)
        k = m @ T(q * math.cos(a), q * math.sin(a), 0)
        G.tint(b, '#EADFC4')
        b.lathe([(w, .008), (w, h - .004), (w - .003, h), (w * .6, h - .008), (0, h - .010)], G.finish('china'), k, seg=14)
        b.color = None
        b.tube([(0, 0, h - .010), (.001, 0, h + .008)], .0009, G.finish('ebony'), k, seg=4)


def draped(b, m, w, steps, cloth, r, metallic=.0):
    """Cloth thrown over a stepped stand. steps: [(y, z), ...] from front to back."""
    path = [(p[0] + (q[0] - p[0]) * i / 4, p[1] + (q[1] - p[1]) * i / 4) for p, q in zip(steps, steps[1:]) for i in range(4)] + [steps[-1]]
    n, a, c = 44, r.uniform(0, 6), r.uniform(0, 6)
    v = [(-w / 2 + w * i / n, y - .008 * math.sin(i * .9 + a + j * .25) * min(1, j / 3), max(steps[0][1], z + .006 * math.sin(i * 1.7 + c + j * .6))) for j, (y, z) in enumerate(path) for i in range(n + 1)]
    F = [(j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i) for j in range(len(path) - 1) for i in range(n)]
    b.add(v, F, M.plain(cloth, .38 if metallic else .8, name=f'Drapery {cloth}', metallic=metallic, var=.25), m, True)


def curtain(b, m, w, h, cloth):
    """Gathered curtain hanging from z = h to z = 0, folds along x."""
    n = int(w * 90)
    v = [(-w / 2 + w * i / n + .012 * math.sin(i * .55) * (1 - z / h), .030 * math.sin(i * .47) + .012 * math.sin(i * 1.13), z) for z in (0, h * .5, h) for i in range(n + 1)]
    b.add(v, [(j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i) for j in range(2) for i in range(n)], M.plain(cloth, .9, name=f'Curtain {cloth}', var=.1), m, True)


def watkins_room(s, cases):
    """The deep shop behind both bays: pale shelves to the ceiling under green headings, and a white column."""
    for which, along, w, heads in cases:
        k, bay = s.wall(which, along, FLOOR), w / len(heads)
        book_wall(s.room, k, w, 2.12, .27, 7, s.r, 'pine', s.r.choice(('cloth', 'modern')), len(heads), gaps=.30)
        s.room.bevel_box(-w / 2, w / 2, -.285, 0, 2.14, 2.34, heading_green(), .004, k)
        for i, text in enumerate(heads): letters(s.room, text, 'Federo', lambda x, y, z: (-w / 2 + (i + .5) * bay + x, -.287, 2.24 + y), M.gold(), k, height=.055, res=1)
    prof = [(.12, FLOOR), (.12, .14), (.095, .17), (.085, .22), (.080, 2.70), (.10, 2.76), (.13, 2.80), (.13, s.top)]
    s.room.lathe(prof, M.plain('#DAD5C6', .5, name='Column, white', var=.08), s.at(-.62, 1.75, 0), seg=26)


@shop(19, 'Watkins Books, no. 19')
def watkins_19(s):
    """East window: books in tiers over a row of amethyst hoods and small Buddhas. West window: gold cloth, fir and fairy lights."""
    b, r = s.front, s.r
    (a, c), (e, f) = s.g['win'], s.g['win2']
    for z, words in zip((1.17, 1.50, 1.83), ESOTERIC):
        glass_shelf(b, s.at((a + c) / 2 + .02, .44, z), c - a - .20, .22)
        tier(s, a + .14, c - .10, .56, z + .001, words)
    stones = [G.piece(f'Amethyst geode {i}', geode, rng('geode', i), .42) for i in range(2)]
    for i, (x, size) in enumerate(((.24, .92), (.50, 1.10), (.78, 1.0), (1.03, .84))): s.again(stones[i % 2], s.at(a + x, .525 + .02 * (i % 2), None, r.uniform(-12, 12)) @ R('X', -10) @ S(size))
    seated = G.piece('Seated Buddha', G.buddha, .20, 'gilt', 6000)
    for x, y, size, t in ((.36, .37, .82, 8), (.63, .35, 1.12, -4), (.91, .38, .74, -14)): s.again(seated, s.at(a + x, y, None, t) @ S(size))
    candles(b, r, s.at(a + .135, .37), 3, .08)
    G.singing_bowl(b, s.at(c - .20, .37, None, 30), .058)
    for i, w in enumerate(('Tarot', 'Herbal', 'Rubáiyát')): s.again(view(w, .20), s.at(c - .15 - .10 * i, .55 + .03 * i, None, -18))
    # west window: a stepped stand under gold cloth, one title seven times over, the fir along the sill
    z = s.deck
    draped(b, s.at((e + f) / 2, 0, 0), f - e - .16, [(.34, z + .003), (.44, z + .004), (.455, z + .11), (.60, z + .115), (.615, z + .235), (.80, z + .24)], '#B8923E', r, .55)
    tier(s, e + .32, f - .14, .535, z + .117, ('Christmas Carol', 'Snow Queen', 'Tarot', 'Goblin', 'Night Before', 'Possum'), .205)
    closed_card(b, s.at(e + .21, .52, z + .117, 12), .17)
    glass_shelf(b, s.at((e + f) / 2, .46, 1.25), f - e - .22, .22)
    tier(s, e + .16, f - .14, .58, 1.251, ('Innocence',) * 3 + ('Herbal',) + ('Innocence',) * 3)
    line = [(e + .07 + (f - e - .14) * i / 12, .30 + .02 * math.sin(i * 1.9), z + .035 + .012 * math.sin(i * 1.3)) for i in range(13)]
    fir(b, r, s.m, line, .055, 1500, .2)
    fairy_lights(s.lit, r, s.m, [(x, y - .02, q + .02) for x, y, q in line], 22)
    for x, tone in ((.18, '#A3201F'), (.62, '#C9A03C'), (1.0, '#A3201F'), (1.42, '#C9A03C')):
        G.tint(b, tone)
        b.sphere((e + x, .275, z + .040), .021, G.finish('china'), s.m, seg=14, rings=9)
    b.color = None
    x = e + .55                                             # small sign hung in the glass
    s.slab(b, x - .19, x + .19, .245, .252, 1.90, 2.05, heading_green(), .002)
    for text, q in (('MORE BOOKS', 2.005), ('DOWNSTAIRS', 1.945)): letters(b, text, 'Federo', lambda u, v, _: (x + u, .2435, q + v), M.gold(), s.m, height=.034, res=1)
    for q in (x - .15, x + .15): b.tube([(q, .248, 2.05), (q, .248, 2.9)], .0012, G.finish('iron'), s.m, seg=4)
    for x, n in ((a + .085, 21), (c - .085, 21), (e + .080, 19), (f - .080, 19)): fairy_lights(s.lit, r, s.m, [(x + .012 * math.sin(i * 1.7), .25 + .010 * math.cos(i * 2.1), 2.27 - i * .075) for i in range(n)], 24)
    for win in ((a, c), (e, f)): frosted_band(s, win)
    watkins_room(s, (('left', 2.35, 2.2, ('MYSTICISM', 'ASTROLOGY')), ('back', -1.45, 2.2, ('TAROT DECKS', 'PSYCHOLOGY')), ('back', 1.35, 2.4, ('MYTH & MAGIC', 'HEALING')), ('right', 2.4, 2.1, ('BUDDHISM', 'YOGA'))))
    s.window_strip(26, 3400, (a, c))
    s.window_strip(26, 3400, (e, f), what='window strip, west')


@shop(21, 'Watkins Books, no. 21')
def watkins_21(s):
    """East window: two boards of pale books under pointed lanterns. West window: a seated Buddha before a cream curtain, bowls, candles and cards."""
    b, r, oak = s.front, s.r, G.finish('oak')
    (a, c), (e, f) = s.g['win'], s.g['win2']
    for z, left, right in ((s.deck + .10, 'Prufrock', 'Birds'), (1.24, 'Innocence', 'Sonnets')):
        s.slab(b, a + .16, c - .30, .42, .66, z - .018, z, oak, .003)
        for x in (a + .20, c - .34): b.tube([(x, .54, z), (x, .54, 2.95)], .0012, G.finish('iron'), s.m, seg=4)
        for x, w in ((.30, left), (1.36, right)): s.again(view(w), s.at(a + x, .57, z, r.uniform(-4, 4)))
        G.open_book(b, s.at(a + .82, .55, z + .012, r.uniform(-3, 3)) @ R('X', 34), r, .235, z > 1)
    for x, z, h in ((.52, 2.90, .44), (1.12, 2.90, .38), (1.16, 2.62, .27)): hanging_lantern(b, s.at(a + x, .50, z), h)
    G.figure(b, s.at(c + .02, .64, None, -24), 'lampbearer', .44, 'verdigris', 0, 3000)
    G.singing_bowl(b, s.at(a + .16, .38, None, -20), .066)
    G.crystal_cluster(b, s.at(c - .42, .36), rng('amethyst'), .13)
    fairy_lights(s.lit, r, s.m, [(a + .07 + (c - a - .14) * i / 30, .245, s.deck + .006 + .002 * (i % 2)) for i in range(31)], 34, .0034)
    # west window
    x = (e + f) / 2 - .05
    curtain(b, s.at(x + .05, .80), f - e - .10, 1.95, '#D9CBA6')
    b.tube([(e + .02, .80, s.deck + 1.97), (f - .02, .80, s.deck + 1.97)], .011, G.finish('brass'), s.m, seg=8)
    s.slab(b, x - .21, x + .21, .46, .74, s.deck, s.deck + .16, G.finish('mahogany'))
    draped(b, s.at(x, 0, 0), .44, [(.448, s.deck + .02), (.450, s.deck + .162), (.75, s.deck + .163)], '#6E1A22', r)
    G.buddha(b, s.at(x, .60, s.deck + .168), .46, 'gilt', 6000)
    for q in (-.29, .29): G.candlestick(b, s.at(x + q, .64), .22, 'brass')
    G.singing_bowl(b, s.at(e + .30, .44, None, 12), .082)
    candles(b, r, s.at(e + .56, .40), 5, .15)
    G.tarot_spread(b, s.at(f - .33, .42, None, -5), rng('tarot', 21), 7, 20)
    notice(b, s.at(e + .26, .69, s.deck + .05, 7), .27, .40, (('TAROT', 'Federo', .034, .085), ('READINGS', 'Federo', .024, .135), ('every afternoon', 'LibreCaslonItalic', .0125, .185), ('Please ask inside', 'LibreCaslonItalic', .0125, .310)),
           paper='#24345E', ink='#D9BE72', frame='oak', tilt=7)
    fairy_lights(s.lit, r, s.m, [(e + .08 + (f - e - .16) * i / 24, .27 + .012 * math.sin(i), 2.24 - .16 * abs(math.sin(i * math.pi / 8))) for i in range(25)], 24)
    for win in ((a, c), (e, f)): frosted_band(s, win)
    watkins_room(s, (('left', 2.4, 2.1, ('PHILOSOPHY', 'RELIGION')), ('back', -1.60, 2.3, ('WESTERN PATHS', 'EASTERN PATHS')), ('back', 1.55, 2.3, ('RARE & SECONDHAND', 'NEW THIS WEEK'))))
    s.window_strip(20, 3300, (a, c))
    s.window_strip(20, 3000, (e, f), what='window strip, west')


# --------------------------------------------------------------------------
# nos. 23, 25 and 27, Goldsboro Books
# --------------------------------------------------------------------------
def cubes(b, m, columns, cell=(.30, .312, .20)):
    """Display of clear acrylic cells held together by steel buttons.

    columns: how many cells stand on each other, from left to right. Centred
    on x = 0, front at y = 0. Returns {(column, row): matrix on its floor}.
    """
    w, h, d = cell
    sheet, edge, steel = G.finish('dome'), M.plain('#C9DDD2', .12, name='Cut edge of acrylic', var=0), M.metal('Steel hinge', '#9A9C9A', .4)
    x0, padded, floors, nodes = -w * len(columns) / 2, (0, *columns, 0), {}, set()
    for i in range(len(columns) + 1):
        x, n = x0 + i * w, max(padded[i:i + 2])
        b.quad((x, 0, 0), (x, d, 0), (x, d, n * h), (x, 0, n * h), sheet, m)
        b.box(x - .002, x + .002, -.001, .001, 0, n * h, edge, m)
        nodes |= {(i, k) for k in range(n + 1)}
    for i, n in enumerate(columns):
        a, c = x0 + i * w, x0 + (i + 1) * w
        for k in range(n + 1):
            b.quad((a, 0, k * h), (c, 0, k * h), (c, d, k * h), (a, d, k * h), sheet, m)
            b.box(a, c, -.001, .001, k * h - .002, k * h + .002, edge, m)
            if k < n: floors[i, k] = m @ T((a + c) / 2, d * .62, k * h + .003)
    for i, k in sorted(nodes): b.lathe([(.009, 0), (.009, .010), (.006, .012), (0, .012)], steel, m @ T(x0 + i * w, .004, k * h) @ R('X', 90), seg=8)
    return floors


def fill_cells(s, cell, shelf_list):
    """Put signed copies into a cube display. shelf_list: {(column, row): 'title|title'}; a leading '+' stands the first on two spare copies."""
    for q, words in shelf_list.items():
        titles = words.lstrip('+').split('|')
        for j, w in enumerate(titles):
            x = (j * 2 - 1) * .066 if len(titles) > 1 else s.r.uniform(-.035, .035)
            z = copies(s.front, cell[q], w, 2) if words[0] == '+' else 0
            s.again(view(w, sticker=True), cell[q] @ T(x, -.004 - .024 * j, z) @ R('Z', s.r.uniform(-4, 4)))


def globe_lamps(s, places, glow, rad=.115):
    """Opal globes on drop rods. glow 0 leaves them off: white glass that only catches the light."""
    b, rod = s.lit if glow else s.room, M.plain('#C9C6BC', .3, name='Lamp rod, white')
    opal = M.glow(f'Opal globe, {glow:g}', temp=2700, strength=glow, sample=False, camera=glow * .5) if glow else M.plain('#EDEAE0', .08, name='Opal glass, off', var=0)
    for x, y, z in places:
        b.sphere((x, y, z), rad, opal, s.m, seg=24, rings=14)
        b.lathe([(.030, .97 * rad), (.034, rad), (.030, rad + .035), (.006, rad + .04)], rod, s.at(x, y, z), seg=14)
        b.tube([(x, y, z + rad), (x, y, s.top)], .005, rod, s.m, seg=6)
        b.lathe([(.045, 0), (.040, .02), (0, .02)], rod, s.at(x, y, s.top - .02), seg=14)


@shop(23, 'Goldsboro Books, no. 23')
def goldsboro_23(s):
    """Shut and dark: stacks and signed copies near the glass, four tall black frames along the wall."""
    b, room, r = s.front, s.room, s.r
    fill_cells(s, cubes(b, s.at(s.cx + .20, .38), (3, 3, 4)), {
        (0, 0): '+Snow Queen', (1, 0): '+Lamplighter', (2, 0): 'Ghost', (0, 1): 'Night Before|Christmas Carol', (1, 1): '+Nonsense', (2, 1): 'Railway|Secret',
        (0, 2): '+Peter Pan', (1, 2): 'Possum|Curiosity', (2, 2): 'Great Exp', (2, 3): 'Household|Jungle'})
    top = s.deck + pile(b, s.at(s.x0 + .22, .56, None, 6), r, 8)
    s.again(view('Dorian', sticker=True), s.at(s.x0 + .22, .57, top, 8))
    for i, key in enumerate(('antiquary', 'thistle', 'tulip', 'cathedral')): G.framed(room, s.wall('right', 1.35 + i * .52, 1.30), G.picture(key), .40, .82, style='black', mount=.05)
    for i, key in enumerate(('music', 'survey', 'titlepage')): G.framed(room, s.wall('back', -1.0 + i * .62, 1.75 + .12 * (i % 2)), G.picture(key), .42, style='oak', mount=.04)
    book_wall(room, s.wall('left', 2.45, FLOOR), 2.0, 2.3, .30, 7, r, 'mahogany', 'modern', 2, .05)
    s.slab(room, -1.1, .3, 2.5, 3.0, FLOOR, .95, G.finish('mahogany'))
    s.window_strip(4, 3000)


@shop(25, 'Goldsboro Books, no. 25')
def goldsboro_25(s):
    """Signed first editions in clear cells, a novel about the sun at eye level, mahogany cases behind."""
    b, room, r = s.front, s.room, s.r
    s.slab(b, s.x0 + .06, s.x1 - .04, .790, .810, s.deck, 1.16, M.plain('#E9E0CC', .6, name='Display screen, cream'), .004)
    fill_cells(s, cubes(b, s.at(s.cx + .05, .40), (3, 3, 4, 4)), {
        (0, 0): 'Walks', (1, 0): 'Scarlet|Rain', (2, 0): 'Dubliners|Dalloway', (3, 0): 'Dracula|Moonstone', (0, 1): 'Dorian|Jane', (1, 1): 'Invisible', (2, 1): '+84 Charing', (3, 1): 'Night and Day',
        (0, 2): 'Waste|Orlando', (1, 2): '+Klara', (2, 2): 'Lighthouse|Turn of', (3, 2): 'Frankenstein|Wuthering', (2, 3): 'Prejudice|Raven', (3, 3): 'Shropshire'})
    notice(b, s.at(s.cx - .24, .52, s.deck + .940), .27, .20, (('SIGNED', 'Goudy1911', .026, .050), ('FIRST EDITIONS', 'Goudy1911', .017, .095), ('Every copy signed by its author', 'LibreCaslonItalic', .0085, .135)), frame='pine')
    closed_card(b, s.at(s.x0 + .19, .37, None, 12), .19)
    pile(b, s.at(s.x0 - .02, .62, None, 24), r, 5)
    # two mahogany cases on the right, blinds at the back, a desk with the last parcels
    book_wall(room, s.wall('right', 1.74, FLOOR), 1.10, 2.46, .38, 7, r, 'mahogany', 'modern', 3, .075, base=.55)
    book_wall(room, s.wall('right', 2.95, FLOOR), 1.10, 2.26, .34, 6, r, 'mahogany', 'modern', 3, .06, base=.55)
    for x in (-.80, .05): sash(room, s.wall('back', x, 1.02), .58, 1.42, '#A9B0A2', M.plain('#C99A55', .8, name='Linen blind, amber', var=.2))
    s.slab(room, -1.15, .35, 2.45, 3.05, FLOOR, .98, M.plain('#6F7568', .5, name='Counter paint, sage'))
    s.slab(room, -1.19, .39, 2.41, 3.09, .98, 1.015, G.finish('mahogany'))
    for x, n in ((-.85, 6), (-.45, 4)): pile(room, s.at(x, 2.82, 1.016, r.uniform(-12, 12)), r, n)
    parcel(room, r, s.at(.10, 2.80, 1.016, 9), .25, .18, .06)
    parcel(room, r, s.at(.12, 2.80, 1.077, -6), .22, .16, .04, '#23304E', '#D9C48A')
    for y, tone in ((2.52, '#A9824F'), (2.575, '#7A1A22')): room.lathe([(.024, -.31), (.024, .31)], M.plain(tone, .5, name='Roll of paper ' + tone, var=.05), s.at(-.10, y, 1.04) @ R('Y', 90), seg=12)
    # small spots up the right-hand jamb, three opal globes over the desk
    for i in range(5): s.lit.lathe([(.020, 0), (.020, .012), (0, .014)], M.glow('Jamb spot', temp=2800, strength=40, sample=False, camera=9), s.at(s.x1 - .075, .245, 1.25 + i * .34, -40) @ R('X', 90), seg=12)
    globe_lamps(s, ((-.02, 1.35, 2.30), (-.14, 2.0, 2.30), (-.26, 2.65, 2.30)), 5)
    s.window_strip(42, 3500)
    s.light('opal globes', (-.14, 2.0, 2.30), 9, 2700, False, size=.125)


@shop(27, 'Goldsboro Books, no. 27')
def goldsboro_27(s):
    """Shut and dark: one season's two titles stepping down over an orange floor, a wall of small black-framed photographs."""
    b, room, r, z = s.front, s.room, s.r, s.deck + .002
    G.tint(b, '#C4442A')
    b.quad((s.x0 + .03, .24, z), (s.x1 - .03, .24, z), (s.x1 - .03, .83, z), (s.x0 + .03, .83, z), G.finish('card'), s.m)
    b.color = None
    sun, fog = 'Waste', 'Bleak'
    fill_cells(s, cubes(b, s.at(s.cx - .14, .38, z + .001), (4, 3, 3, 2)), {
        (0, 0): f'{sun}|{sun}', (1, 0): f'{fog}|{fog}', (2, 0): '+' + sun, (3, 0): f'{fog}|{fog}', (0, 1): f'{fog}|{fog}', (1, 1): '+' + sun, (2, 1): '+' + fog, (3, 1): '+' + sun,
        (0, 2): '+' + sun, (1, 2): f'{fog}|{fog}', (2, 2): f'{sun}|{sun}', (0, 3): '+' + sun})
    k = s.at(s.x1 - .20, .50, None, -5)                     # a pile of books with a tablet, its screen asleep
    k = k @ T(0, 0, pile(b, k, r, 6, (.21, .25))) @ R('X', -18)
    b.bevel_box(-.125, .125, 0, .008, 0, .175, M.plain('#E8E6E0', .3, name='Tablet, white'), .004, k)
    b.quad((-.110, -.001, .014), (.110, -.001, .014), (.110, -.001, .161), (-.110, -.001, .161), M.plain('#0A0C12', .05, name='Dark screen', var=0), k)
    photo = [G.piece(f'Small photograph {i}', G.framed_bit, f'miniature_{i}', .135, 'black', .022) for i in range(16)]
    for i in range(34):
        along, up = 1.24 + i % 7 * .235 + .07 * (i // 7 % 2) + r.uniform(-.02, .02), 1.02 + i // 7 * .225 + r.uniform(-.025, .025)
        s.again(photo[i * 5 % 16], s.wall('right', along, up) @ R('Y', r.gauss(0, 1.2)))
    book_wall(room, s.wall('back', -.55, FLOOR), 1.9, 2.3, .30, 7, r, 'ebony', 'modern', 3, gaps=.4)
    s.slab(room, .55, 1.05, 3.05, 3.50, 1.35, 2.55, M.plain('#5E5A1E', .5, name='Panel, olive'))
    s.slab(room, .55, 1.05, 3.05, 3.50, FLOOR, 1.35, M.plain('#14192A', .5, name='Panel, navy'))
    globe_lamps(s, ((-.95, 1.6, 2.25), (-.30, 2.2, 2.25)), 0)
    s.window_strip(6, 3600)


# --------------------------------------------------------------------------
def dress(no):
    """Dress one shop."""
    name, fn = SHOPS[no]
    s = Stage(no, name)
    fn(s)
    s.done()


def build():
    coll('INTERIORS')
    for no in SHOPS: dress(no)
