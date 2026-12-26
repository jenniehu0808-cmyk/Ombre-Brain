"""What stands in the windows of the north side, even numbers 2 to 24.

One function per shop, after dated photographs of each window; the goods
themselves are invented. Most of them come from goods.py, what only these
shops own is made here.

Every shop is dressed in its own window frame: x runs to the right from the
left edge of the window opening, y into the room from the glass, z up from the
paving. The display deck behind the glass covers x 0 to 2.5 and y .05 to .67.
"""
import math

import bpy
import numpy as np
from mathutils import Vector

from . import goods as G
from . import layout as L
from . import mats as M
from . import signs, xmas
from .core import Mesh, R, S, T, catenary, coll, instance, rng, srgb
from .nodes import material
from .rooms import DECK, DEPTH, boards, ceiling, group, lamp
from .shopfront import FY, geom

FLOOR = .06
SHOPS = {}


def shop(no, name):
    """Register the function that dresses a shop."""
    def keep(fn):
        SHOPS[no] = name, fn
        return fn
    return keep


class Window:
    """One shop while it is being dressed.

    front, room and lit collect the display near the glass, the back of the
    shop, and everything that glows.
    """

    def __init__(self, no, name):
        self.no, self.name, self.r = no, name, rng('window', no)
        g = geom(no)
        a, c = g['win']
        self.a = a
        self.door_left = g['hand'] == 'L'
        self.wide, self.deck, self.top = c - a, g['sill'] - .005, ceiling(no)
        self.left, self.right, self.back = -g['half'] + .062 - a, g['half'] - .062 - a, DEPTH - FY
        self.door = sum(g['doorx']) / 2 - a, g['rd'] - FY
        self.front, self.room, self.lit = Mesh(f'Window display, {name}'), Mesh(f'Back of the shop, {name}'), Mesh(f'Lights in the window, {name}')
        self.m = L.bay_matrix(no) @ T(a, FY, 0)
        for ob in bpy.data.objects:                            # the wide fill lights are no real lamps: neither the drops on the glass nor polish may show them
            if ob.name.startswith(f'L {no:02d} ') and ob.type == 'LIGHT' and ob.data.type == 'AREA':
                ob.visible_transmission = ob.visible_glossy = False
        self._deck_corner()
        c = L.shops()[no].get('wall', '#D9CDB0')                   # board the outer side of the window, or the stone of the pier shows inside
        boards(self.front, .05, .55, self.wide - .021 if self.door_left else .006, self.deck, g['head'] + .05, M.plain(c, .7, name=f'Wall paint {c.upper()}', var=.12), None, 9, 'y')

    def _deck_corner(self):
        """The deck runs on to the slanting side window."""
        s, x = (-1, 0) if self.door_left else (1, self.wide)
        y1 = DECK + .05
        p = [(x - s * .019, .05), (x + s * .01, .05), (x + s * .255, y1), (x - s * .019, y1)]
        col = L.shops()[self.no].get('deck', '#8A7350')
        self.front.prism_z(p if s > 0 else p[::-1], self.deck - .045, self.deck, M.plain(col, .55, name=f'Display deck {col.upper()}'))

    def on(self, x, y, z=None, turn=0.0):
        """A place in the window: on the deck unless a height is given."""
        return T(x, y, self.deck if z is None else z) @ R('Z', turn)

    def wall(self, which, along, z):
        """Where a flat thing hangs: 'left' or 'right' (along is y), or 'back' (along is x)."""
        if which == 'back': return T(along, self.back - .022, z)
        return T(self.left, along, z) @ R('Z', 90) if which == 'left' else T(self.right, along, z) @ R('Z', -90)

    def hang(self, which, along, z):
        """The same for pictures, which never hang quite straight."""
        return self.wall(which, along, z) @ R('Y', self.r.gauss(0, .5))

    def again(self, mesh, m):
        """One more of a piece that is modelled only once."""
        return instance(mesh, 'INTERIORS', f'{mesh.name}, {self.name}', self.m @ m)

    def light(self, name, at, watts, temp, aim=None, **kw):
        """A real light; every shop has two at most besides its ceiling lights."""
        move = lambda p: (p[0] + self.a, p[1] + FY, p[2])
        ob = lamp(self.no, name, move(at), watts, temp, aim=aim and move(aim), **kw)
        ob.visible_transmission = ob.visible_glossy = False         # or the drops on the glass sparkle with it
        return ob

    def head_strip(self, watts, temp, down=1.2):
        """Lamp behind the ventilator at the head of the window, washing the display."""
        x = self.wide / 2
        return self.light('head strip', (x, .06, self.top - .30), watts, temp, (x, .75, down), kind='AREA', size=(self.wide * .8, .05))

    def trim(self, name, watts):
        """Set the power of a lamp that rooms.py has already hung in this shop."""
        ob = bpy.data.objects.get(f'L {self.no:02d} {name}')
        if ob: ob.data.energy = watts

    def close(self):
        for b in (self.front, self.room, self.lit):
            if b.f:
                ob = b.to_object('INTERIORS', self.m)
                if b is self.lit: ob.lightgroup = group(self.no)


# --------------------------------------------------------------------------
# books and shelves
# --------------------------------------------------------------------------
def titles(*words):
    """Covers by a word of their title."""
    return [G.cover_named(q) for q in words]


def board(b, x0, x1, y0, y1, z, mat, thick=.018, m=None):
    """A shelf; z is its upper face."""
    b.bevel_box(x0, x1, y0, y1, z - thick, z, mat, .002, m)


def spines(b, m, width, r, h=(.19, .26), d=(.12, .16), palette='cloth', fill=.97):
    """Books seen from across a room: lettered spines, a top edge and two sides."""
    x, cloth, sides, pages = -width / 2, G.spine_cloth(), G.finish('cloth'), G.finish('pages')
    for t, hh, dd, kw in G._volumes(r, width * fill, h, d, palette):
        uv = G._spine_uv(kw['cell'], kw['ink'], kw['label'])
        y = r.uniform(0, .008)
        lean = r.uniform(.006, .02) if r.random() < .05 else 0
        b.color = G.shade(kw['col'], 1)
        b.quad((x, y, 0), (x + t, y, 0), (x + t + lean, y, hh), (x + lean, y, hh), cloth, m, [uv(0, 0), uv(1, 0), uv(1, 1), uv(0, 1)])
        b.add([(x + q, y + p, z) for q in (0, t) for p, z in ((0, 0), (0, hh), (dd, hh), (dd, 0))], [(0, 1, 2, 3), (7, 6, 5, 4)], sides, m)
        G.tint(b, kw['edge']); b.quad((x, y, hh - .003), (x + t, y, hh - .003), (x + t, y + dd, hh - .003), (x, y + dd, hh - .003), pages, m)
        x += t + lean + .0008
    b.color = None


def bookcase(b, m, w, h, d, rows, r, wood='pine', palette='cloth', plinth=.08, bare=.08):
    """Case of books for the back of a shop, its back at y = 0. A few places stay half empty."""
    wd = G.finish(wood)
    for s in (-1, 1): b.bevel_box(s * w / 2 - .011, s * w / 2 + .011, -d, 0, 0, h, wd, .002, m)
    b.box(-w / 2, w / 2, -.012, 0, 0, h, wd, m)
    b.box(-w / 2, w / 2, -d + .02, -d + .035, 0, plinth, wd, m)
    board(b, -w / 2 - .015, w / 2 + .015, -d - .012, 0, h + .022, wd, .022, m)
    pitch = (h - plinth) / rows
    for j in range(rows):
        z = plinth + j * pitch + .02
        board(b, -w / 2, w / 2, -d + .004, -.01, z, wd, .02, m)
        short = r.uniform(.45, .7) if r.random() < bare else 1.0
        side = r.choice((-1, 1))
        spines(b, m @ T(side * (1 - short) * w / 2, -d + .02, z), (w - .03) * short, r, (pitch * .60, pitch - .035), (d * .5, d * .75), palette,
            r.uniform(.93, .99))
        if short < 1 and pitch > .26:
            pick = G.covers('jacket') if palette in ('modern', 'children') else G.covers('cloth', 'leather')
            G.face_book(b, m @ T(-side * w * .30, -d * .45, z), r.choice(pick), min(.23, pitch - .05), 9, stand=None)


# --------------------------------------------------------------------------
# paper: posters, cards, wrapping
# --------------------------------------------------------------------------
def poster(b, m, w, cover, frame='#B9BABA'):
    """A book cover blown up to a poster behind acrylic, with thin metal edges. Its back is on y = 0."""
    h, e = w * 1.5, M.metal('Poster frame', frame, .3)
    b.box(-w / 2, w / 2, -.004, 0, 0, h, G.finish('darkoak'), m)
    G.panel(b, m, -w / 2, w / 2, 0, h, -.0045, G.cover_print('jacket'), G.cover_window(cover))
    for a in ((-w / 2 - .008, -w / 2 + .006, -.008, h + .008), (w / 2 - .006, w / 2 + .008, -.008, h + .008), (-w / 2, w / 2, -.008, .006),
            (-w / 2, w / 2, h - .006, h + .008)):
        b.bevel_box(a[0], a[1], -.012, 0, a[2], a[3], e, .0015, m)
    return h


def card(b, m, w, h, lines, paper='#F1ECDF', ink='#1A1714', lean=0):
    """Printed card with its back on y = 0. lines: (text, font, capital height, distance below the top)."""
    k = m @ R('X', -lean)
    G.tint(b, paper); b.box(-w / 2, w / 2, -.0012, 0, 0, h, G.finish('card'), k)
    b.color = None
    signs.Drawing([dict(t=t, face=f, cap=c, at=(0, h - d), ink=ink) for t, f, c, d in lines], 'card').lay(b, k @ T(0, -.0013, 0) @ R('X', 90), vinyl=True)


def closed_card(b, m, w=.21, lean=0):
    """The card most of the shops have put out."""
    h = w * .70
    card(b, m, w, h, (('Closed for Christmas', 'LibreCaslonText', w * .062, h * .36), ('back on 2 January', 'LibreCaslonItalic', w * .050, h * .66)), lean=lean)


def door_card(w, size, lines, x=0.0, z=1.50, paper='#F1ECDF', ink='#1A1714'):
    """Card hung inside the glass of the shop door."""
    card(w.room, T(w.door[0] + x, w.door[1] + .035, z) @ R('Y', w.r.uniform(-3, 3)), *size, lines, paper, ink)


def parcel(b, m, w, d, h, paper='#9A7650', tie='#8E2A24', bow=True):
    """Something wrapped and tied with ribbon."""
    G.tint(b, paper); b.bevel_box(-w / 2, w / 2, -d / 2, d / 2, 0, h, G.finish('card'), .003, m)
    G.tint(b, tie)
    rb = G.finish('velvet')
    q = .006
    e = .0012
    b.box(-w * .12 - q, -w * .12 + q, -d / 2 - e, d / 2 + e, -.0, h + e, rb, m)
    b.box(-w / 2 - e, w / 2 + e, -d * .08 - q, -d * .08 + q, 0, h + e, rb, m)
    if bow:
        for s in (-1, 1):
            loop = [(0, 0, 0), (s * .022, -.004, .016), (s * .040, 0, .012), (s * .034, .003, .002), (0, 0, .002)]
            xmas.ribbon(b, [(m @ T(-w * .12, -d * .08, h)) @ Vector(p) for p in loop], .012, m.to_3x3() @ Vector((0, 1, 0)), rb, 2)
    b.color = None


# --------------------------------------------------------------------------
# furniture and fittings of a shop
# --------------------------------------------------------------------------
def table(b, m, w, d, h, wood='mahogany', leg=.020):
    """Plain table, its top at height h."""
    wd = G.finish(wood)
    b.bevel_box(-w / 2, w / 2, -d / 2, d / 2, h - .028, h, wd, .004, m)
    b.box(-w / 2 + .035, w / 2 - .035, -d / 2 + .035, d / 2 - .035, h - .10, h - .028, wd, m)
    for x in (-1, 1):
        for y in (-1, 1):
            b.bevel_box(x * (w / 2 - .05) - leg, x * (w / 2 - .05) + leg, y * (d / 2 - .05) - leg, y * (d / 2 - .05) + leg, 0, h - .03, wd, .003, m)


def chest(b, m, w, d, h, rows, cols=1, mat='white'):
    """Chest of drawers with its front on y = -d."""
    wd, br = G.finish(mat), G.finish('brass')
    b.box(-w / 2, w / 2, -d + .01, 0, 0, h - .02, wd, m)
    b.bevel_box(-w / 2 - .015, w / 2 + .015, -d - .010, 0, h - .024, h, wd, .004, m)
    dw, dh = w / cols, (h - .10) / rows
    for i in range(cols):
        for j in range(rows):
            x, z = -w / 2 + (i + .5) * dw, .06 + (j + .5) * dh
            b.bevel_box(x - dw / 2 + .010, x + dw / 2 - .010, -d - .004, -d + .012, z - dh / 2 + .008, z + dh / 2 - .008, wd, .004, m)
            for s in ((-.25, .25) if dw > .5 else (0,)): b.sphere((x + s * dw, -d - .018, z), .013, br, m, seg=8, rings=5)


def chair(b, m, wood='darkoak'):
    """Ladder-back chair facing -Y."""
    wd = G.finish(wood)
    b.bevel_box(-.21, .21, -.21, .20, .43, .455, wd, .008, m)
    for x in (-.19, .19):
        b.tube([(x, .19, 0), (x, .19, .45), (x, .235, .92)], .016, wd, m, seg=6)
        b.tube([(x, -.18, 0), (x, -.18, .44)], .015, wd, m, seg=6)
        b.tube([(x, -.18, .18), (x, .19, .18)], .009, wd, m, seg=5)
    for z in (.58, .70, .84): b.bevel_box(-.18, .18, .190 + (z - .45) * .1, .204 + (z - .45) * .1, z, z + .055, wd, .004, m)


def laptop(b, m):
    """Shut for the holiday."""
    al = M.metal('Laptop aluminium', '#A9ABAD', .35)
    b.bevel_box(-.155, .155, -.11, .11, 0, .009, al, .002, m)
    b.bevel_box(-.155, .155, -.11, .11, .0095, .016, al, .002, m)


def monitor(b, m, w=.52):
    """Dark screen on a foot, its back to the street."""
    k = M.plain('#0C0C0E', .3, name='Screen, black', var=.03)
    b.bevel_box(-w / 2, w / 2, -.012, .012, .13, .13 + w * .58, k, .004, m)
    b.bevel_box(-.020, .020, .0, .02, 0, .2, k, .003, m)
    b.bevel_box(-.11, .11, -.07, .08, 0, .010, k, .003, m)


def stool(b, m, h=.62):
    """Round-topped studio stool."""
    wd = G.finish('darkoak')
    b.lathe([(.15, h - .035), (.165, h - .030), (.165, h - .006), (.155, h), (0, h)], wd, m, seg=20)
    for i in range(4):
        a = math.radians(45 + i * 90)
        b.tube([(.11 * math.cos(a), .11 * math.sin(a), h - .03), (.19 * math.cos(a), .19 * math.sin(a), 0)], .013, wd, m, seg=6)
    b.tube([(.155 * math.cos(i * math.pi / 8), .155 * math.sin(i * math.pi / 8), h * .38) for i in range(16)], .007, wd, m, seg=5, closed=True)


def flex(b, points, colour='#16161A', thick=.0032):
    """Loose electric cable through a few points."""
    b.tube(G.spline3(points, 6), thick, M.plain(colour, .5, name=f'Flex {colour.upper()}'), seg=5)


def turned_away(b, m, w, h):
    """Picture leaning with its face to the wall: stretcher, wedges and an old label."""
    wd = G.finish('pine')
    G.tint(b, '#8E7A58'); b.box(-w / 2 + .02, w / 2 - .02, -.010, 0, .02, h - .02, G.finish('card'), m)
    for a in ((-w / 2, w / 2, 0, .045), (-w / 2, w / 2, h - .045, h), (-w / 2, -w / 2 + .045, .045, h - .045), (w / 2 - .045, w / 2, .045, h - .045),
            (-w / 2 + .045, w / 2 - .045, h / 2 - .018, h / 2 + .018)):
        b.bevel_box(a[0], a[1], -.030, -.006, a[2], a[3], wd, .002, m)
    G.tint(b, '#E9DFC4'); b.box(-w * .32, -w * .02, -.0112, -.010, h * .66, h * .80, G.finish('card'), m)
    b.color = None


def wrapping(b, m):
    """What is left of the last week before Christmas: rolls of paper, a reel of ribbon, scissors."""
    for i, (c, x, turn) in enumerate((('#8E1F2A', 0, 4), ('#2F5A4A', .075, -7), ('#D9CBA6', .035, 11))):
        G.tint(b, c)
        k = m @ T(0, x, .030 + (.052 if i == 2 else 0)) @ R('Z', turn) @ R('Y', 90)
        b.lathe([(.012, -.24), (.029, -.24), (.029, .24), (.012, .24)], G.finish('card'), k, seg=14)
    G.tint(b, '#C9A24E'); b.lathe([(.012, 0), (.040, 0), (.040, .022), (.012, .022)], G.finish('velvet'), m @ T(.34, .02, 0), seg=18)
    b.color = None
    steel = G.finish('silver')
    for s in (-1, 1):
        b.tube([(.36 + .016 * math.cos(a), -.10 + s * .017 + .013 * math.sin(a), .004) for a in [i * math.pi / 5 for i in range(10)]], .0035, G.finish('iron'),
            m, seg=5, closed=True)
        b.add([(.345, -.10 + s * .012, .004), (.345, -.10 + s * .004, .004), (.225, -.10 - s * .004, .004), (.24, -.10 - s * .010, .004)], [(0, 1, 2, 3)],
            steel, m)


def glass_case(b, m, w, d, h, shelves=(), edge='brass', bar=.006):
    """Show case of glass in a thin metal frame. shelves: heights of the glass shelves."""
    e, g = G.finish(edge), G.finish('dome')
    x, y = w / 2, d / 2
    for s in (-1, 1):
        for t in (-1, 1): b.box(s * x - bar, s * x + bar, t * y - bar, t * y + bar, 0, h, e, m)
        for z in (bar, h - bar):
            b.box(-x, x, s * y - bar, s * y + bar, z - bar, z + bar, e, m)
            b.box(s * x - bar, s * x + bar, -y, y, z - bar, z + bar, e, m)
        b.quad((-x, s * y, 0), (x, s * y, 0), (x, s * y, h), (-x, s * y, h), g, m)
        b.quad((s * x, -y, 0), (s * x, y, 0), (s * x, y, h), (s * x, -y, h), g, m)
    for z in (*shelves, h):
        b.quad((-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z), g, m)
        b.box(-x, x, -y - .001, -y + .001, z - .004, z + .001, M.plain('#B9D2C6', .12, name='Cut edge of glass', var=0), m)


def spot_head(w, p, aim, size=1.0, body='#D9D6CC', temp=3000):
    """Small lamp head at p looking at aim; only its lens glows."""
    p, aim = Vector(p), Vector(aim)
    mt = M.plain(body, .4, name=f'Spot fitting {body.upper()}', var=.05)
    k = T(*p) @ (aim - p).to_track_quat('Z', 'Y').to_matrix().to_4x4() @ S(size)
    w.front.lathe([(.012, -.055), (.028, -.045), (.030, .040), (.036, .058), (.031, .058)], mt, k, seg=16, cap=False)
    w.lit.lathe([(.031, .050), (0, .045)], M.glow(f'Spot lens {temp}', temp=temp, strength=60, sample=False, camera=12), k, seg=14, cap=False)


def spot_pole(w, x, y, heights, aims, body='#D9D6CC', reach=.06, size=1.0, temp=3000):
    """Upright pole at the side of a window with a few small spots on short arms."""
    mt = M.plain(body, .4, name=f'Spot fitting {body.upper()}', var=.05)
    w.front.tube([(x, y, w.deck), (x, y, w.top)], .009, mt, seg=8)
    w.front.lathe([(.035, 0), (.035, .008), (.012, .014)], mt, w.on(x, y), seg=16)
    for z, aim in zip(heights, aims):
        d = (Vector(aim) - Vector((x, y, z))).normalized() * reach
        w.front.tube([(x, y, z), (x + d.x, y + d.y, z)], .005, mt, seg=6)
        spot_head(w, (x + d.x * 1.6, y + d.y * 1.6, z), aim, size, body, temp)


def hung(b, m, art, w, frame='gilt', mount=0.0, h=None):
    """Picture in a plain moulding with its back on y = 0, for walls and dark corners. Returns its height."""
    mat, fw, deep = {'gilt': ('giltwood', .050, .032), 'thin': ('giltwood', .018, .016), 'black': ('ebony', .022, .018), 'oak': ('oak', .036, .022),
        'cream': (M.plain('#D9D0B9', .55, name='Cream frame paint', var=.2), .085, .030),
        'white': (M.plain('#E2DFD6', .5, name='White frame paint'), .016, .022)}[frame]
    k = min(1.3, max(.5, w / .55))
    fw, deep = fw * k, deep * k
    i = G.picture(art) if isinstance(art, str) else None
    p = G.PICTURES['pictures'][i] if isinstance(art, str) else None
    ar = G.picture_aspect(i) if p else art[1]
    e = fw + mount
    if h is None: h = (w - 2 * e) / ar + 2 * e
    G._rings(b, m, w, h, [(0, 0), (0, deep * .8), (fw * .35, deep), (fw * .8, deep * .45), (fw, deep * .5), (fw, .003)], G.finish(mat))
    x = w / 2 - fw
    if mount:
        G.tint(b, '#EFE8D6'); b.quad((-x, -.003, fw), (x, -.003, fw), (x, -.003, h - fw), (-x, -.003, h - fw), G.finish('cardglass'), m)
        b.color = None
    mt = art[0] if not p else G.print_paper('oil' if p['kind'] == 'oil' else 'glazed')
    uv = G._window(p['rect'], G.PICTURES['size'], (w - 2 * e) / (h - 2 * e), 2) if p else (0, 0, 1, 1)
    G.panel(b, m, -w / 2 + e, w / 2 - e, e, h - e, -.0036, mt, uv)
    return h


# --------------------------------------------------------------------------
# greenery and strings of lights
# --------------------------------------------------------------------------
IVY = ((0, 0), (.30, .10), (.50, -.24), (.24, -.42), (0, -1.0), (-.24, -.42), (-.50, -.24), (-.30, .10))  # outline of a hanging leaf
GREEN = ('#2F5A2A', '#3B6B31', '#4F7A38', '#24471F', '#66863F', '#1F3E22')
DRY = ('#7A5A30', '#94693A', '#5E4426', '#A5813F')


def ivy(b, r, path, per_m, spread, size=(.032, .058), dry=.18, stems=3, flat=False):
    """Trailing ivy along a line, faces to the street, or lying flat on a sill.
    spread: how far leaves stand off the line, across and forward."""
    P = [Vector(p) for p in path]
    run = [(q - p).length for p, q in zip(P, P[1:])]
    total = sum(run)
    mat, bark = M.vcol('Ivy leaves', rough=.36, coat=.25), M.plain('#4A3823', .85, name='Ivy stems', var=.4)

    def at(s):
        for p, q, n in zip(P, P[1:], run):
            if s <= n: return p.lerp(q, s / n)
            s -= n
        return P[-1]
    for _ in range(stems):
        a = r.uniform(0, 6.3)
        n = max(4, int(total / .07))
        b.tube([at(total * i / n) + Vector((math.cos(a + i * .7), -.4 * abs(math.sin(a + i * .5)), math.sin(a * 2 + i * .9))) * spread * .32
            for i in range(n + 1)], r.uniform(.0016, .0042), bark, seg=4)
    for _ in range(int(total * per_m)):
        stray = lambda: max(-1.2, min(1.2, r.gauss(0, .5))) * spread
        p = at(r.uniform(0, total)) + Vector((stray(), -abs(stray()), stray()))
        s = r.uniform(*size) * (1 if r.random() < .8 else .6)
        k = T(*p) @ (R('Z', r.uniform(0, 360)) @ R('X', r.gauss(-82, 18)) if flat else R('Z', r.gauss(0, 34)) @ R('X', r.gauss(-22, 20)) @ R('Y',
            r.gauss(0, 30)))
        old = r.random() < dry
        b.color = G.shade(r.choice(DRY if old else GREEN), r.uniform(.8, 1.25))
        curl = .30 if old else .13
        b.add([(0, -.10 * s, -.30 * s)] + [(x * s, curl * s * (abs(x) + max(0, -z - .4) * .6), z * s) for x, z in IVY],
            [(0, i + 1, (i + 1) % 8 + 1) for i in range(8)], mat, k)
    b.color = None


def fairy_lights(b, r, path, per_m=16, off=.02):
    """Warm pin lights on a green flex along a line."""
    P = [Vector(p) for p in path]
    out = []
    for p, q in zip(P, P[1:]):
        n = max(1, round((q - p).length * per_m))
        for i in range(n):
            d = Vector((r.uniform(-.8, .8), -1.0, r.uniform(-.6, .7))).normalized()
            out.append((p.lerp(q, (i + r.random()) / n) + d * off * r.uniform(.4, 1.3), d))
    xmas.pin_lights(b, out, r)


def bunting(b, r, p0, p1, sag, n=15, size=.12):
    """Cotton pennants on a tape."""
    line = catenary(p0, p1, sag, n * 2)
    cloth = G.finish('felt')
    b.tube(line, .0016, G.finish('card'), seg=4)
    for i in range(n):
        a, c = Vector(line[2 * i]), Vector(line[2 * i + 2])
        e = (c - a) * .10
        a, c = a + e, c - e
        b.color = G.shade(r.choice(('#B5402E', '#E0B044', '#2F6E7A', '#EFE4CB', '#4E7A48', '#C9782F', '#7A3550')), r.uniform(.85, 1.1))
        tip = (a + c) / 2 + Vector((r.uniform(-.01, .01), r.uniform(-.03, .01), -size * r.uniform(.92, 1.08)))
        b.add([a, c, tip], [(0, 1, 2)], cloth)
    b.color = None


# --------------------------------------------------------------------------
# toys
# --------------------------------------------------------------------------
def pepper_pot(b, m, h=.42, body='#8B9094', dark='#17181B', stud='#2B5F8A', lens='#F0B24A'):
    """Tall tin robot in the shape of a pepper pot: studded skirt, slatted collar, pierced dome, one eye on a stalk."""
    k, toy = m @ S(h), G.finish('toy')
    n = 12
    half = math.pi / n
    G.tint(b, dark); b.lathe([(.265, 0), (.275, .012), (.275, .045), (.255, .052)], toy, k @ R('Z', 15), seg=n, smooth=False)
    G.tint(b, body); b.lathe([(.245, .050), (.168, .520)], toy, k @ R('Z', 15), seg=n, smooth=False, cap=False)
    G.tint(b, stud)
    for j in range(5):
        z = .105 + j * .088
        rad = (.245 - .077 * (z - .05) / .47) * math.cos(half)
        for i in range(n): b.sphere((0, -rad, z), .0245 - .0018 * j, toy, k @ R('Z', i * 30), seg=8, rings=4, squash=(1, .8, 1))
    G.tint(b, dark); b.lathe([(.178, .515), (.186, .522), (.186, .545), (.172, .552)], toy, k, seg=24)
    G.tint(b, body); b.lathe([(.166, .550), (.160, .705)], toy, k, seg=24, cap=False)
    G.tint(b, '#C2A24E')
    for i in range(18): b.box(-.009, .009, -.170, -.158, .565, .695, toy, k @ R('Z', i * 20 + 10))
    G.tint(b, dark)
    b.lathe([(.172, .700), (.178, .708), (.178, .722), (.150, .730), (.150, .752), (.168, .758), (.168, .770), (.150, .776)], toy, k, seg=24)
    G.tint(b, body); b.lathe([(.152, .774), (.150, .820), (.136, .880), (.106, .930), (.060, .964), (.0, .975)], toy, k, seg=24)
    G.tint(b, dark)
    for q, c in ((.0, 1), (.052, 6), (.094, 10)):                   # the holes of the pepper pot
        for i in range(c):
            a = 2 * math.pi * i / c
            z = .9755 - 3.6 * q * q - .02 * (q > .09)
            b.lathe([(.0085, 0), (0, .001)], toy, k @ T(q * math.cos(a), q * math.sin(a), z) @ R('Z', math.degrees(a)) @ R('Y', 480 * q), seg=7, cap=False)
    b.tube([(0, -.14, .835), (0, -.30, .858)], .011, toy, k, seg=8)
    for y in (-.20, -.225, -.25):
        b.lathe([(.026, -.003), (.026, .003)], toy, k @ T(0, y, .858 + (y + .30) * .144) @ R('X', 90), seg=14)
    b.sphere((0, -.315, .860), .030, toy, k, seg=14, rings=8)
    G.tint(b, lens); b.sphere((0, -.330, .861), .019, G.finish('china'), k, seg=12, rings=6)
    for s in (-1, 1):
        b.lathe([(.022, 0), (.026, .03), (.018, .055), (0, .062)], G.finish('china'), k @ T(s * .100, -.02, .915) @ R('Y', s * 28), seg=10)
    G.tint(b, dark); b.tube([(-.075, -.150, .625), (-.105, -.290, .600)], .010, toy, k, seg=8)
    b.tube([(.075, -.150, .625), (.080, -.330, .640)], .009, toy, k, seg=8)
    b.lathe([(.034, 0), (.030, .012), (.008, .016)], toy, k @ T(.080, -.330, .640) @ R('X', 85), seg=12)
    b.color = None


def thinned(b, piece, ratio):
    """Append a builder, spending fewer triangles on its sculpted parts."""
    parts = {}
    for face, slot, colour in zip(piece.f, piece.mi, piece.fc): parts.setdefault((slot, colour), []).append(face)
    for (slot, colour), faces in parts.items():
        used = sorted({i for f in faces for i in f})
        at = {i: j for j, i in enumerate(used)}
        v, f = [piece.v[i] for i in used], [(at[q[0]], at[q[i]], at[q[i + 1]]) for q in faces for i in range(1, len(q) - 1)]
        if len(f) > 2000: v, f = G._simplify(np.array(v), np.array(f), ratio)
        b.color = colour
        b.add([tuple(q) for q in v], f, piece.mats[slot], smooth=True)
    b.color = None


def duffel_bear(b, m, h=.34, turn=0.0, coat='#2C5C9A', scarf='#B0302A'):
    """Teddy bear dressed for the weather."""
    k = m @ R('Z', turn)
    bear = Mesh('bear')
    G.teddy_bear(bear, k, h, '#9A6A38')
    thinned(b, bear, .68)
    u = h / 1.06
    V3 = np.float32
    torso = lambda P: G.fuse([G.ell(P, (0, .02, .36), (.285, .255, .32)), G.cap(P, (0, .02, .30), (0, .02, .17), .27, .30)], .05)

    def cloth(P):
        d = np.maximum(torso(P), np.maximum(P[:, 2] - .665, .125 - P[:, 2]))
        d = G.cut(d, G.block(P, (0, -.34, .25), (.012, .20, .30), .004), .012)
        d = G.fuse([d] + [np.maximum(G.cap(P, (s * .215, -.02, .54), (s * .335, -.14, .29), .112, .100), .245 - P[:, 2]) for s in (-1, 1)], .03)
        return G.join(d, G.ell(P, (0, .20, .62), (.20, .12, .13)), .03) + .006 * G.shag(P, 16)
    G.model(b, k, f'duffel coat {coat}', [('coat', cloth, (-.50, -.40, .08), (.50, .40, .80), .018, 2400, 'felt', coat)], u)
    G.tint(b, '#E9DDBE')
    for z in (.50, .39, .28):
        P = V3([(.0, -.05 - .001 * j, z) for j in range(400)])
        y = float(P[np.argmax(torso(P) > .006)][1])
        b.tube([(-.055 * u, y * u, z * u), (.055 * u, y * u, (z + .004) * u)], .013 * u, G.finish('toy'), k, seg=6)
    G.tint(b, scarf)
    b.tube([(.185 * math.cos(a) * u, (.0 + .165 * math.sin(a)) * u, (.640 + .018 * math.sin(a * 3)) * u) for a in [i * math.pi / 12 for i in range(24)]],
        .046 * u, G.finish('felt'), k, seg=8, closed=True)
    xmas.ribbon(b, [k @ Vector((x * u, y * u, z * u)) for x, y, z in ((.09, -.18, .64), (.10, -.27, .56), (.115, -.285, .44), (.125, -.27, .33))], .085 * u,
        k.to_3x3() @ Vector((1, .1, 0)), G.finish('felt'), 2)
    b.color = None


def police_box(b, m, h=.17):
    """Toy telephone box of the kind that once stood at London corners."""
    k, toy = m @ S(h / 2.5), G.finish('toy')
    blue = '#1E3F78'
    G.tint(b, blue)
    b.bevel_box(-.52, .52, -.52, .52, 0, .10, toy, .02, k)
    b.bevel_box(-.46, .46, -.46, .46, .10, 2.02, toy, .02, k)
    for x in (-1, 1):
        for y in (-1, 1): b.bevel_box(x * .47 - .05, x * .47 + .05, y * .47 - .05, y * .47 + .05, .10, 2.06, toy, .015, k)
    for z0, z1, w in ((2.04, 2.10, .53), (2.10, 2.17, .47), (2.17, 2.25, .38)): b.bevel_box(-w, w, -w, w, z0, z1, toy, .015, k)
    for a in range(4):
        q = k @ R('Z', a * 90)
        G.tint(b, '#0E1420'); b.bevel_box(-.43, .43, -.505, -.44, 1.86, 2.02, toy, .01, q)
        G.tint(b, '#E9ECE6'); b.box(-.34, .34, -.509, -.50, 1.91, 1.97, toy, q)
        for s in (-1, 1):
            for j in range(3):
                b.color = G.shade(blue, .62)
                b.box(s * .21 - .15, s * .21 + .15, -.468, -.455, .22 + j * .42, .54 + j * .42, toy, q)
            G.tint(b, '#F3E9C4'); b.box(s * .21 - .15, s * .21 + .15, -.470, -.455, 1.48, 1.78, toy, q)
            G.tint(b, blue)
            for t in (-.05, .05): b.box(s * .21 + t - .010, s * .21 + t + .010, -.478, -.465, 1.48, 1.78, toy, q)
            b.box(s * .21 - .15, s * .21 + .15, -.478, -.465, 1.62, 1.64, toy, q)
    G.tint(b, '#DDE6EE'); b.lathe([(.055, 2.25), (.055, 2.38), (.030, 2.41)], G.finish('china'), k, seg=10)
    G.tint(b, blue); b.lathe([(.075, 2.40), (.0, 2.47)], toy, k, seg=10)
    b.color = None


def pop_up(b, m, w=.17, h=.25):
    """Open book with a paper castle standing out of the fold. w is the width of a page, h its height."""
    paper = G.finish('card')
    G.tint(b, '#6A1F2A'); b.bevel_box(-w - .006, w + .006, -h / 2 - .005, h / 2 + .005, 0, .004, G.finish('cloth'), .001, m)
    G.tint(b, '#EFE6CE'); b.box(-w, w, -h / 2, h / 2, .004, .010, G.finish('pages'), m)
    G.tint(b, '#6F9A55')
    b.poly([(-w * .98, -h * .48, .0106), (w * .98, -h * .48, .0106), (w * .98, h * .10, .0106), (0, h * .24, .0106), (-w * .98, h * .05, .0106)], paper, m)
    G.tint(b, '#D9C28E')
    b.poly([(-.030, -h * .48, .011), (.028, -h * .48, .011), (.012, -h * .20, .011), (.020, 0, .011), (-.004, 0, .011), (-.012, -h * .22, .011)], paper, m)

    def cut(colour, pts, y):
        G.tint(b, colour); b.poly([(x, y, z + .010) for x, z in pts], paper, m)

    def tower(x, y, wide, tall, wall, roof):
        cut(wall, ((x - wide, 0), (x + wide, 0), (x + wide, tall), (x - wide, tall)), y)
        cut(roof, ((x - wide * 1.35, tall), (x + wide * 1.35, tall), (x, tall + wide * 3.4)), y - .001)
        for j in range(2):
            z = tall * (.45 + .28 * j)
            cut('#3A2F48', ((x - wide * .25, z), (x + wide * .25, z), (x + wide * .25, z + wide * .6), (x, z + wide * .85), (x - wide * .25, z + wide * .6)),
                y - .002)
    cut('#9FBAD0', [(-.150, 0), (.150, 0)] + [(.150 * math.cos(a), .085 + .115 * math.sin(a)) for a in [math.pi * i / 14 for i in range(15)]], h * .30)
    for x, y, wide, tall, wall, roof in ((-.062, .055, .016, .105, '#D8CDB8', '#A33A2E'), (.066, .055, .015, .090, '#CFC2AA', '#2F5A8E'),
            (0, .040, .024, .140, '#E6DCC8', '#A33A2E'), (-.100, .030, .012, .060, '#CFC2AA', '#2F5A8E'), (.104, .032, .012, .066, '#D8CDB8', '#A33A2E')):
        tower(x, y, wide, tall, wall, roof)
    wall = [(-.105, 0), (.105, 0), (.105, .040)] + [(.105 - .0105 * i, .040 + (.010 if (i // 2) % 2 else 0)) for i in range(1, 20)] + [(-.105, .040)]
    cut('#DDD2BC', wall, .012)
    cut('#4A2F22', ((-.012, 0), (.012, 0), (.012, .018), (0, .028), (-.012, .018)), .011)
    for x, s in ((-.135, .055), (-.112, .040), (.130, .058), (.108, .038), (.150, .040)):
        for j in range(3):
            cut(('#2F5F3A', '#3C7445', '#4F8A50')[j], ((x - s * (.42 - .1 * j), s * (.2 + .25 * j)), (x + s * (.42 - .1 * j), s * (.2 + .25 * j)),
                (x, s * (.75 + .28 * j))), -.035 - .001 * j + .02 * (s < .05))
    b.color = None


def humming_top(b, m, h=.12):
    """Striped tin top, fallen over on its side."""
    k, toy = m @ T(0, 0, .040) @ R('Y', 62) @ T(0, 0, -.045) @ S(h), G.finish('toy')
    prof = [(.0, 0), (.03, .05), (.20, .20), (.42, .36), (.50, .44), (.42, .53), (.22, .64), (.05, .70), (.035, .92)]
    for (p, q), c in zip(zip(prof, prof[1:]), ('#C9A24A', '#B5342A', '#E9DDBE', '#2F6E8E', '#E0B044', '#B5342A', '#E9DDBE', '#C9A24A')):
        G.tint(b, c); b.lathe([p, q], toy, k, seg=24, cap=False)
    G.tint(b, '#7A2A1E'); b.sphere((0, 0, .95), .06, toy, k, seg=10, rings=6)
    b.color = None


def blocks(b, m, r, letters='ABC', a=.042):
    """Wooden alphabet blocks, the last one on top of the others."""
    for i, c in enumerate(letters):
        n = len(letters) - 1
        k = m @ (T((i - (n - 1) / 2) * a * 1.12, r.uniform(-.006, .006), 0) if i < n else T(a * .1, .002, a)) @ R('Z', r.uniform(-16, 16))
        G.tint(b, '#D9B983'); b.bevel_box(-a / 2, a / 2, -a / 2, a / 2, 0, a, G.finish('toy'), .003, k)
        for j in (-1, 0):
            q = k @ T(0, 0, a / 2) @ R('Z', j * 90) @ T(0, -a / 2 - .0002, 0) @ R('X', 90)
            signs.Drawing([dict(t=c, face='LibreBaskervilleB', cap=a * .62, at=(0, 0), ink=('#A8281E', '#24508A', '#2F6B3F', '#C27A1E')[i % 4])],
                'block').lay(b, q, vinyl=True)
    b.color = None


def tin_drum(b, m, rad=.065, h=.075):
    """Toy drum with its cords and sticks."""
    toy = G.finish('toy')
    G.tint(b, '#A8281E'); b.lathe([(rad, .008), (rad, h - .008)], toy, m, seg=28, cap=False)
    for z in (0, h - .012):
        G.tint(b, '#24508A')
        b.lathe([(rad * 1.04, z), (rad * 1.06, z + .003), (rad * 1.06, z + .010), (rad * 1.02, z + .012)], toy, m, seg=28, cap=False)
    G.tint(b, '#EFE7D2'); b.lathe([(rad, h - .003), (0, h - .002)], toy, m, seg=28, cap=False)
    n = 9
    b.tube([(rad * 1.05 * math.cos(math.pi * i / n), rad * 1.05 * math.sin(math.pi * i / n), .010 if i % 2 else h - .010) for i in range(2 * n)], .0016,
        G.finish('card'), m, seg=4, closed=True)
    for y in (-.012, .014):
        b.tube([(-.055, y, h + .003), (.075, y * -1.5, h + .006)], .0030, G.finish('pine'), m, seg=6)
        b.sphere((.075, y * -1.5, h + .006), .0055, G.finish('pine'), m, seg=8, rings=5)
    b.color = None


def airship(b, m, length=.62, skin='#8A6236'):
    """Model airship hanging by two wires, nose to the left."""
    k = m @ S(length)
    G.tint(b, skin)
    prof = [(.0, -.50), (.055, -.47), (.115, -.38), (.150, -.22), (.158, -.02), (.140, .18), (.095, .36), (.040, .47), (0, .50)]
    b.lathe(prof, G.finish('leather'), k @ R('Y', 90), seg=14)
    G.tint(b, '#4A3420')
    for i in range(7):
        a = math.pi * 2 * i / 7
        b.tube([(z, (q + .001) * math.cos(a), (q + .001) * math.sin(a)) for q, z in prof[1:-1]], .0028, G.finish('leather'), k, seg=3)
    G.tint(b, '#7A2A1E')
    for a in range(4):
        b.add([(.26, 0, .115), (.47, 0, .035), (.52, 0, .15), (.40, 0, .175)], [(0, 1, 2, 3)], G.finish('toy'), k @ R('X', 45 + a * 90))
    G.tint(b, '#B58A4A'); b.bevel_box(-.10, .12, -.035, .035, -.225, -.165, G.finish('toy'), .012, k)
    b.color = None
    for x in (-.16, .18): b.tube([(x, 0, .145), (x * .4, 0, .90)], .0015, G.finish('iron'), k, seg=3)


# --------------------------------------------------------------------------
# no. 16, Marchpane
# --------------------------------------------------------------------------
@shop(16, 'Marchpane')
def marchpane(w):
    """Children's books on every ledge, ivy with pin lights, a bear in a blue coat, a tin robot, the yellow poster."""
    b, r = w.front, w.r
    pine = G.finish('pine')
    face = lambda x, y, z, name, size, turn, tilt=11, stand='wire': G.face_book(b, w.on(x, y, z, turn), *titles(name), size, tilt, stand=stand)
    # open shelves standing on the back of the deck, one long board over them
    for x0, x1, levels in ((.40, .90, (1.09, 1.36, 1.60)), (.98, 1.60, (1.12, 1.44)), (1.66, 2.10, (1.30, 1.56))):
        for x in (x0, x1): b.bevel_box(x - .009, x + .009, .48, .66, w.deck, 1.785, pine, .002)
        for z in levels: board(b, x0, x1, .475, .665, z, pine, .016)
    board(b, .30, 2.32, .46, .68, 1.803, pine, .020)
    G.book_row(b, w.on(.65, .56, 1.09), .47, r, (.18, .235), (.10, .13), 'cloth', .97)
    G.book_row(b, w.on(.65, .56, 1.36), .47, r, (.17, .215), (.10, .13), 'children', .86)
    G.book_row(b, w.on(1.80, .56, 1.30), .25, r, (.17, .225), (.10, .13), 'children', .97)
    tin_drum(b, w.on(.54, .55, 1.60, 20))
    G.book_stack(b, w.on(.76, .56, 1.60, 8), r, 4, 'children', h=(.15, .19), d=(.11, .13))
    G.book_stack(b, w.on(1.80, .56, 1.56, -5), r, 4, 'children', h=(.17, .22), d=(.12, .14))
    G.framed(b, w.on(2.01, .60, 1.30, -6), G.picture('butterflies'), .145, style='gilt', stand='lean')
    for x, z, name, size, turn in ((1.075, 1.12, 'Snow Queen', .235, 5), (1.24, 1.12, 'Household', .22, -3), (1.41, 1.12, 'Goblin', .20, 2),
            (1.545, 1.12, 'Christmas Carol', .175, -9), (1.10, 1.44, 'Peter Pan', .24, 4), (1.275, 1.44, 'Canterbury', .215, -5),
            (1.49, 1.44, 'Looking-Glass', .225, -2), (2.00, 1.56, 'Nonsense', .20, -4)):
        face(x, .575, z, name, size, turn, r.uniform(8, 13), 'wire' if r.random() < .5 else None)
    # posters and small pictures on the long board and beside the slanting window
    poster(b, w.on(.02, .60, 1.86, -9) @ R('X', -3), .56, *titles('Night Before'))
    poster(b, w.on(.06, .66, .98, -8) @ R('X', -4), .50, *titles('Jungle'))
    marchpane_poster(b, w.on(1.60, .655, 1.803, -1) @ R('X', -4), .74)
    for x, y, key, wide, style, turn in ((.52, .60, 'pantomime', .20, 'black', 5), (1.86, .56, 'racehorse', .27, 'black', -6),
            (1.10, .60, 'moon', .23, 'oak', 3)):
        G.framed(b, w.on(x, y, 1.803, turn), G.picture(key), wide, style=style, stand='lean')
    face(.76, .57, 1.803, 'Alice', .24, -4)
    # on the deck: standing books, the pop-up behind the two small toys, a yacht, the bear and the robot
    G.tint(b, '#1C3329'); b.bevel_box(.50, 1.30, .32, .47, w.deck, w.deck + .085, G.finish('felt'), .004)
    b.color = None
    step = w.deck + .085
    for x, y, name, size, turn in ((.585, .385, 'Secret Garden', .25, 6), (.785, .40, 'Wind in the Willows', .265, -4), (.99, .38, 'Treasure', .235, 3),
            (1.19, .405, 'Child', .25, -6)):
        face(x, y, step, name, size, turn, r.uniform(9, 13))
    for x, name, turn in ((.61, 'Railway', 3), (.80, 'Possum', -5), (1.01, 'Curiosity', 6), (1.20, 'Lamplighter', -4)):
        face(x, .225, w.deck + .028, name, .205, turn, 46, None)
    board(b, .52, 1.29, .16, .24, w.deck + .026, pine, .026)
    pop_up(b, w.on(1.60, .43, w.deck + .062, -3) @ R('X', 16))
    b.bevel_box(1.44, 1.76, .33, .53, w.deck, w.deck + .040, pine, .003)
    G.pond_yacht(b, w.on(2.17, .38, None, 8), .50)
    police_box(b, w.on(1.90, .44, None, 16), .175)
    duffel_bear(b, w.on(.34, .28), .34, 14)
    robot = G.piece('Pepper-pot robot', pepper_pot)
    w.again(robot, w.on(.10, .42, None, 12) @ S(1.12))
    w.again(robot, w.on(1.05, w.back - .33, 2.005, 14) @ S(3.05))
    humming_top(b, w.on(2.02, .19, None, -30))
    blocks(b, w.on(2.20, .17, None, 9), r)
    G.ticket(b, w.on(1.345, .30, None, 8), 0, .062)
    G.ticket(b, w.on(.90, .345, step, -6), 3, .070)
    # ivy up the shelf ends, along the board and thick on the right; pin lights through it
    left, middle = [(.41, .44, 1.0), (.38, .43, 1.5), (.42, .45, 2.1), (.37, .44, 2.75)], [(.95, .45, .98), (.93, .43, 1.45), (.96, .44, 1.9), (.92, .44, 2.7)]
    top, right = [(.30, .45, 1.80), (1.0, .45, 1.79), (1.62, .45, 1.80), (2.32, .45, 1.81)], [(2.36, .42, 1.22), (2.30, .38, 1.7), (2.36, .36, 2.3),
        (2.28, .40, 2.95), (2.10, .46, 3.2)]
    for path, per_m, spread, dry in ((left, 135, .068, .38), (middle, 135, .066, .34), (top, 85, .038, .12), (right, 260, .115, .30)):
        ivy(b, r, path, per_m, spread, (.034, .064), dry)
    for x0, x1 in ((.07, 1.24), (1.98, 2.42)):
        sill = [(x0, .078, w.deck + .070), (x0 * .7 + x1 * .3, .085, w.deck + .086), (x0 * .3 + x1 * .7, .080, w.deck + .066), (x1, .078, w.deck + .078)]
        ivy(b, r, sill, 125, .034, (.030, .050), .10, 2, True)
        fairy_lights(w.lit, r, sill, 9, .02)
    for path in (left, middle, right): fairy_lights(w.lit, r, path, 12, .05)
    bunting(b, r, (.08, .30, 3.10), (2.42, .30, 3.02), .20)
    # the cool strip on the sill is only a glow from below, the books are lit from the head of the window
    w.lit.box(.16, 2.34, .112, .120, w.deck, w.deck + .007, M.glow('LED strip, cool', temp=5200, strength=8, sample=False, camera=3.5))
    w.trim('sill strip', .10)            # anything more burns out the small toys right behind it
    w.head_strip(25, 3000)
    w.light('pin lights', (1.25, .03, 1.50), 7, 2500, size=.30)
    marchpane_room(w)


def marchpane_poster(b, m, wide):
    """The shop's yellow poster, the same picture as its hanging sign."""
    q = next(s for s in signs.data()['signs'] if s['name'] == 'Marchpane')
    k = wide / q['size'][0]
    h = q['size'][1] * k
    G.tint(b, '#15130F'); b.bevel_box(-wide / 2, wide / 2, -.004, 0, 0, h, G.finish('card'), .001, m)
    b.color = None
    signs.Drawing(q['items'], 'poster').lay(b, m @ T(0, -.0045, h / 2) @ R('X', 90) @ S(k), vinyl=True)


def marchpane_room(w):
    """Orange boards, books to the ceiling, the big robot in its corner and an airship under the lamp."""
    b, r = w.room, w.r
    orange = M.plain('#E08A28', .6, name='Matchboard, orange', var=.12)
    boards(b, w.left, w.right, w.back - .020, 1.60, w.top, orange, None)
    boards(b, .75, w.back, w.right - .016, 1.60, w.top, orange, None, axis='y')
    boards(b, .95, w.back, w.left, 1.60, w.top, orange, None, axis='y')
    for x, wide in ((-.75, 1.20), (.50, 1.20), (1.75, 1.20)):
        bookcase(b, w.wall('back', x, FLOOR), wide, 1.92, .26, 6, r, 'pine', r.choice(('children', 'cloth')))
    for y in (1.35, 2.45): bookcase(b, w.wall('right', y, FLOOR), 1.05, 2.20, .24, 7, r, 'pine', 'cloth')
    airship(b, w.on(1.75, 2.0, 2.72, 24), .62)
    bookcase(b, w.wall('left', 1.62, FLOOR), 1.10, 2.10, .24, 7, r, 'pine', 'children')
    bookcase(b, w.wall('left', 2.72, FLOOR), .95, 2.10, .24, 7, r, 'pine', 'cloth')
    poster(b, w.wall('left', 1.65, 2.32) @ T(0, -.018, 0), .56, *titles('Peter Pan'))
    G.framed(b, w.hang('back', 1.98, 2.18), G.picture('playbill'), .52, style='black')
    G.framed(b, w.hang('back', -.15, 2.22), G.picture('gale'), .72, style='oak')
    G.framed(b, w.hang('right', 1.45, 2.42) @ T(0, -.018, 0), G.picture('nocturne'), .60, style='black')
    # a table with the last parcels before the holiday, and the lamp somebody left on
    b.bevel_box(-.95, .05, 1.95, 2.55, .74, .78, G.finish('mahogany'), .006)
    for x in (-.90, 0): b.bevel_box(x - .025, x + .025, 2.0, 2.5, FLOOR, .74, G.finish('mahogany'), .004)
    parcel(b, w.on(-.62, 2.2, .78, 14), .30, .22, .06)
    parcel(b, w.on(-.60, 2.2, .842, -8), .22, .16, .045, '#2F5A4A', '#E3C15A')
    G.book_stack(b, w.on(-.18, 2.25, .78, 6), r, 5, 'children')
    G.table_lamp(w.lit, w.on(-.36, 2.40, .78), 'drum', .52)
    door_card(w, (.26, .13), (('CLOSED', 'LibreCaslonText', .040, .065),), .02, paper='#1B1A1A', ink='#EFE9DA')


# --------------------------------------------------------------------------
# no. 14, Alice Through The Looking Glass
# --------------------------------------------------------------------------
def flamingo(b, m, h=.72, pink='#F0909C'):
    """Pink felt flamingo on one leg, looking to the left."""
    neck = ((-.125, .625, .062), (-.205, .665, .046), (-.240, .750, .036), (-.190, .845, .031), (-.140, .920, .029), (-.170, .985, .031), (-.235, .990, .038))
    V3 = lambda q: (q[0], 0, q[1])

    def bird(P):
        body = G.fuse([G.ell(P, (.02, 0, .600), (.175, .090, .108)), G.cap(P, (.12, 0, .605), (.30, 0, .520), .072, .016)], .05) + .007 * G.shag(P, 26)
        d = G.join(body, G.fuse([G.cap(P, V3(p), V3(q), p[2], q[2]) for p, q in zip(neck, neck[1:])], .02), .05)
        return G.join(d, G.cap(P, (-.255, 0, .985), (-.312, 0, .940), .028, .019), .012)
    G.model(b, m, f'flamingo {pink}', [('bird', bird, (-.36, -.12, .44), (.34, .12, 1.05), .011, 2600, 'felt', pink)], h)
    k = m @ S(h)
    leg = G.finish('toy')
    G.tint(b, '#17130F'); b.tube([(-.300, 0, .948), (-.336, 0, .905), (-.330, 0, .866)], [.021, .017, .004], leg, k, seg=8)
    for s in (-1, 1): b.sphere((-.248, s * .034, .998), .008, G.finish('china'), k, seg=8, rings=5)
    G.tint(b, '#C9566A'); b.tube([(.03, .02, .52), (.045, .02, .28), (.02, .02, .012)], .0095, leg, k, seg=7)
    b.tube([(.04, -.03, .52), (.15, -.03, .37), (.05, -.03, .26)], .009, leg, k, seg=7)
    for a in (-28, 0, 28):
        b.tube([(.02, .02, .010), (.02 - .085 * math.cos(math.radians(a)), .02 + .085 * math.sin(math.radians(a)), .006)], [.009, .004], leg, k, seg=5)
    b.color = None


def white_rabbit(b, m, h=.27, coat='#8E1F2A'):
    """Rabbit in a waistcoat, standing up and looking at his watch."""
    torso = lambda P: G.ell(P, (0, .02, .27), (.150, .130, .235))
    fur = lambda P: G.fuse([torso(P), G.ell(P, (0, -.01, .575), (.112, .108, .115)), G.ell(P, (0, -.105, .545), (.056, .045, .042)),
        G.ell(P, (0, .16, .16), (.05, .05, .05))] + [G.cap(P, (s * .045, .015, .66), (s * .085, .035, .93), .036, .030) for s in (-1, 1)]
        + [G.cap(P, (s * .135, .0, .40), (s * .095, -.150, .36), .042, .036) for s in (-1, 1)]
        + [G.cap(P, (s * .075, .02, .05), (s * .085, -.13, .035), .052, .038) for s in (-1, 1)], .03) + .004 * G.shag(P, 44)
    vest = lambda P: G.cut(np.maximum(torso(P) - .012, np.maximum(P[:, 2] - .475, .20 - P[:, 2])), G.block(P, (0, -.16, .46), (.045, .10, .10), .01), .01)
    G.model(b, m, 'white rabbit', [('fur', fur, (-.22, -.24, -.02), (.22, .24, 1.0), .013, 2200, 'felt', '#E9E4D8'),
        ('vest', vest, (-.20, -.18, .18), (.20, .18, .50), .012, 700, 'felt', coat)], h)
    k = m @ S(h)
    G.tint(b, '#2A1712')
    for s in (-1, 1): b.sphere((s * .048, -.103, .605), .014, G.finish('china'), k, seg=8, rings=6)
    G.tint(b, '#C98A8A'); b.sphere((0, -.150, .556), .014, G.finish('felt'), k, seg=8, rings=5)
    G.tint(b, '#D9B25A')
    for z in (.36, .29, .23): b.sphere((0, -.128 + (z - .36) * .06, z), .011, G.finish('gilt'), k, seg=8, rings=5)
    b.color = None
    b.lathe([(.050, -.008), (.055, 0), (.050, .008)], G.finish('gilt'), k @ T(.105, -.205, .375) @ R('X', 62), seg=18)


CHESSMEN = dict(                                                   # profiles, turned; the height of a king is 1
    pawn=[(.21, 0), (.21, .05), (.17, .10), (.09, .18), (.07, .30), (.13, .33), (.07, .36), (.115, .42), (.08, .49), (0, .50)],
    rook=[(.23, 0), (.23, .06), (.18, .11), (.11, .20), (.10, .40), (.16, .45), (.16, .60), (.11, .60), (.11, .54), (0, .54)],
    bishop=[(.23, 0), (.23, .06), (.18, .11), (.09, .22), (.07, .46), (.13, .50), (.07, .53), (.11, .61), (.07, .72), (.02, .745), (.025, .77), (0, .78)],
    queen=[(.25, 0), (.25, .06), (.20, .12), (.10, .24), (.075, .60), (.15, .65), (.08, .69), (.15, .86), (.10, .87), (.03, .89), (.035, .91), (0, .92)],
    king=[(.25, 0), (.25, .06), (.20, .12), (.105, .24), (.08, .62), (.16, .67), (.09, .71), (.15, .85), (.14, .875), (.03, .90), (0, .90)],
    knight=[(.23, 0), (.23, .06), (.18, .11), (.13, .18), (.12, .20), (0, .20)],
)


def chessman(b, m, kind, colour, h=.115):
    """One chess piece; h is the height of a king."""
    k = m @ S(h)
    G.tint(b, colour)
    mt = G.finish('toy')
    b.lathe(CHESSMEN[kind], mt, k, seg=16)
    if kind == 'king':
        b.box(-.018, .018, -.018, .018, .89, 1.0, mt, k)
        b.box(-.050, .050, -.018, .018, .935, .965, mt, k)
    if kind == 'knight':
        p = [(-.12, .20), (.13, .20), (.12, .36), (.09, .50), (.02, .60), (-.02, .67), (-.05, .60), (-.12, .54), (-.20, .44), (-.18, .38), (-.08, .42),
            (-.05, .36), (-.11, .27)]
        for y in (-.055, .055): b.add([(x, y, z) for x, z in p], [tuple(range(13)) if y < 0 else tuple(range(12, -1, -1))], mt, k)
        b.add([(x, y, z) for y in (-.055, .055) for x, z in p], [(i, 13 + i, 13 + (i + 1) % 13, (i + 1) % 13) for i in range(13)], mt, k)
    b.color = None


def chess_board(b, m, r, a=.36):
    """A game broken off half way, red against white."""
    c = a / 8
    wd = G.finish('darkoak')
    b.bevel_box(-a / 2 - .018, a / 2 + .018, -a / 2 - .018, a / 2 + .018, 0, .018, wd, .003, m)
    for i in range(8):
        for j in range(8):
            G.tint(b, '#D9CDB0' if (i + j) % 2 else '#7A1E20')
            x, y = -a / 2 + i * c, -a / 2 + j * c
            b.quad((x, y, .0184), (x + c, y, .0184), (x + c, y + c, .0184), (x, y + c, .0184), G.finish('toy'), m)
    red, white = '#8E1C1F', '#EBE3D0'
    for kind, colour, i, j in (('queen', red, 3, 2), ('king', white, 5, 1), ('knight', white, 2, 1), ('pawn', white, 1, 0), ('pawn', red, 4, 4),
            ('pawn', red, 6, 3), ('bishop', red, 1, 5), ('rook', white, 7, 5), ('king', red, 4, 7), ('queen', white, 6, 6), ('knight', red, 2, 6),
            ('pawn', white, 5, 5)):
        chessman(b, m @ T(-a / 2 + (i + .5) * c + r.uniform(-.003, .003), -a / 2 + (j + .5) * c + r.uniform(-.003, .003), .0185) @ R('Z',
            r.uniform(0, 360) if kind != 'knight' else r.choice((-20, 160))), kind, colour)


def playing_card(b, m, face, w=.064):
    """Card in the plane y = 0 standing on its lower edge; face 0 queen of hearts, 1 ace of spades, 2 five of diamonds, None the back."""
    h = w * 1.42
    back = G.bit('tarot_back', None, 3)
    W = G.bit(f'card_{face}', None, 3) if face is not None else back
    b.quad((-w / 2, -.0003, 0), (w / 2, -.0003, 0), (w / 2, -.0003, h), (-w / 2, -.0003, h), G.bits(), m, G._corners(W))
    b.quad((w / 2, .0003, 0), (-w / 2, .0003, 0), (-w / 2, .0003, h), (w / 2, .0003, h), G.bits(), m, G._corners(back))


def house_of_cards(b, m, r, storeys=3, w=.064):
    """Leaning cards with flat ones between the storeys."""
    h = w * 1.42
    t = 16
    lift, half = h * math.cos(math.radians(t)), h * math.sin(math.radians(t))
    for s in range(storeys):
        n = storeys - s
        z = s * (lift + .0016)
        for i in range(n):
            x = (i - (n - 1) / 2) * half * 2
            for q in (-1, 1):
                playing_card(b, m @ T(x + q * half, 0, z) @ R('Y', q * -t) @ R('Z', 90 * q + r.uniform(-2, 2)), r.randrange(3), w)
            if i < n - 1: playing_card(b, m @ T(x + half, h / 2, z + lift + .0008) @ R('X', 90), None, w)


def cup_and_saucer(b, m, colour='#F0ECE0', rim='#C9A24E'):
    """China cup on its saucer."""
    ch = G.finish('china')
    G.tint(b, colour); b.lathe([(.022, 0), (.048, .006), (.066, .012), (.064, .013), (.0, .006)], ch, m, seg=22)
    b.lathe([(.016, .006), (.020, .012), (.036, .030), (.041, .052), (.039, .052), (.033, .028), (.0, .013)], ch, m, seg=20)
    b.tube([(.039, 0, .046), (.058, 0, .046), (.056, 0, .026), (.034, 0, .022)], .0024, ch, m, seg=5)
    G.tint(b, rim)
    b.tube([(.041 * math.cos(a), .041 * math.sin(a), .0523) for a in [i * math.pi / 10 for i in range(20)]], .0010, ch, m, seg=3, closed=True)
    b.color = None


def mirror(b, m, w=.95, h=1.45, mat='giltwood'):
    """Arched looking-glass in a carved frame, back on y = 0."""
    mt = G.finish(mat)
    n = 18
    spring = h - w * .32
    line = [(-w / 2, 0), (w / 2, 0), (w / 2, spring * .5), (w / 2, spring)] + [(w / 2 * math.cos(math.pi * i / n), spring + w * .32 * math.sin(math.pi * i / n))
        for i in range(1, n)] + [(-w / 2, spring), (-w / 2, spring * .5)]
    ring = lambda o, y: [(x * (1 - 2 * o / w), -y, h / 2 + (z - h / 2) * (1 - 2 * o / h)) for x, z in line]
    k = len(line)
    steps = ((0, 0), (0, .030), (.018, .048), (.040, .052), (.062, .030), (.078, .026), (.088, .010))
    b.add([p for q in steps for p in ring(*q)], [(j * k + i, j * k + (i + 1) % k, (j + 1) * k + (i + 1) % k, (j + 1) * k + i) for j in range(len(steps) - 1)
        for i in range(k)], mt, m, True)
    b.poly(ring(.086, .012), M.metal('Old looking-glass', '#CDD0CA', .045), m)
    b.poly([(x, 0, z) for x, _, z in ring(.0, 0)][::-1], G.finish('darkoak'), m)
    for x, z, a, s in ((0, h - .02, 0, .15), (-.13, h - .035, -38, .10), (.13, h - .035, 38, .10), (-w / 2 + .03, spring + .02, -62, .10),
            (w / 2 - .03, spring + .02, 62, .10), (-w / 2 + .04, .04, -140, .09), (w / 2 - .04, .04, 140, .09)):
        G._acanthus(b, m @ T(x, -.045, z) @ R('Y', a), s, mt, 7, 170)


def gem(b, p, size, long=1.0, m=None):
    """Cut drop: eight facets."""
    x, y, z = p
    s, l = size, size * long
    b.add([(x + s, y, z), (x, y + s, z), (x - s, y, z), (x, y - s, z), (x, y, z + l * .7), (x, y, z - l)],
        [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (1, 0, 5), (2, 1, 5), (3, 2, 5), (0, 3, 5)], G.finish('crystal'), m)


def chandelier(w, at, rad=.31, arms=8):
    """Small crystal chandelier with candle bulbs, strung with drops, hanging from the ceiling."""
    b, m = w.room, T(*at)
    cr, br = G.finish('crystal'), G.finish('brass')
    tip = [(rad * math.cos(2 * math.pi * i / arms), rad * math.sin(2 * math.pi * i / arms), .02) for i in range(arms)]
    top = [(.075 * math.cos(2 * math.pi * i / arms), .075 * math.sin(2 * math.pi * i / arms), .36) for i in range(arms)]
    b.lathe([(0, -.13), (.030, -.10), (.045, -.06), (.020, -.02), (.055, .02), (.028, .08), (.018, .16), (.040, .22), (.020, .30), (.075, .355), (.080, .365),
        (.0, .37)], cr, m, seg=12)
    b.tube([(0, 0, .36), (0, 0, w.top - at[2])], .004, br, m, seg=6)
    b.lathe([(.05, w.top - at[2] - .03), (.055, w.top - at[2])], br, m, seg=16)
    for i, (x, y, z) in enumerate(tip):
        c, s = x / rad, y / rad
        b.tube([(q * c, q * s, v) for q, v in ((.03, .03), (rad * .3, -.035), (rad * .65, -.055), (rad * .92, -.025), (rad, .0))], .0055, cr, m, seg=6)
        b.lathe([(.006, -.004), (.034, .006), (.036, .010), (.010, .010)], cr, m @ T(x, y, z), seg=12)
        G.tint(b, '#EFE6CC'); b.lathe([(.0085, .010), (.0085, .075), (0, .076)], G.finish('china'), m @ T(x, y, z), seg=8, cap=False)
        w.lit.lathe([(.006, .076), (.0125, .090), (.0085, .108), (0, .128)], M.glow('Candle bulb', temp=2650, strength=70, sample=False, camera=14),
            m @ T(x, y, z), seg=8, cap=False)
        u = tip[(i + 1) % arms]
        for q in catenary((x, y, z), u, .07, 10)[1:-1]: gem(b, q, .0065, 1.2, m)
        for q in catenary(top[i], (x, y, z), .05, 14)[1:]: gem(b, q, .0060, 1.1, m)
        for a in (0, 120, 240):
            gem(b, (x + .033 * math.cos(math.radians(a)), y + .033 * math.sin(math.radians(a)), z - .026), .0085, 2.4, m)
        gem(b, (.5 * (x + u[0]), .5 * (y + u[1]), -.085), .010, 2.6, m)
        gem(b, (x * .22, y * .22, -.10), .009, 2.4, m)
    gem(b, (0, 0, -.165), .020, 1.6, m)
    b.color = None


def bottle(b, m, h=.12, liquid='#7A3F8E', label=('DRINK', 'ME')):
    """Little stoppered bottle with a paper label tied to its neck."""
    G.tint(b, liquid)
    b.lathe([(.22 * h, 0), (.26 * h, .02 * h), (.26 * h, .48 * h), (.20 * h, .60 * h), (.085 * h, .68 * h), (.080 * h, .84 * h), (.105 * h, .86 * h),
        (.105 * h, .89 * h)], G.finish('china'), m, seg=20)
    b.lathe([(.06 * h, .88 * h), (.085 * h, .95 * h), (.05 * h, 1.0 * h), (0, 1.0 * h)], G.finish('crystal'), m, seg=12)
    w = h * .48
    card(b, m @ T(0, -.27 * h, .10 * h), w, w * .80, [(t, 'LibreCaslonText', w * .20, w * (.28 + .30 * i)) for i, t in enumerate(label)], '#EFE4C6')


@shop(14, 'Alice Through The Looking Glass')
def alice(w):
    """Both Alice books in many editions, a flamingo, red and white chessmen, cards in the air, mirror and chandelier."""
    b, r = w.front, w.r
    steel = M.metal('Shelf wire', '#B9BBBC', .3)
    glass = G.finish('dome')
    face = lambda x, y, z, name, size, turn=0, tilt=10, stand='wire': G.face_book(b, w.on(x, y, z, turn), *titles(name), size, tilt, stand=stand)
    # glass shelf on wires at eye level
    z = 1.555
    b.quad((.34, .34, z), (2.06, .34, z), (2.06, .60, z), (.34, .60, z), glass)
    b.box(.34, 2.06, .338, .342, z - .007, z + .001, M.plain('#B9D2C6', .12, name='Cut edge of glass', var=0))
    z += .002
    for x in (.40, 2.00):
        for y in (.36, .58): b.tube([(x, y, z - .02), (x, y, w.top)], .0016, steel, seg=4)
    for x, name, size, turn in ((.47, 'Alice', .185, 6), (.63, 'Looking-Glass', .225, -4), (1.24, 'Alice', .255, 3), (1.44, 'Nonsense', .20, -6)):
        face(x, .46, z, name, size, turn)
    G.book_row(b, w.on(.86, .47, z), .22, r, (.17, .215), (.10, .13), 'cloth', .98)
    G.framed(b, w.on(1.06, .48, z, 4), G.picture('rose'), .125, style='gilt', stand='lean')
    G.ticket(b, w.on(1.53, .38, z, -8), 0, .065)
    flamingo(b, w.on(1.80, .47, z, 8), .74)
    # on the deck, from left to right
    G.book_row(b, w.on(.28, .42), .36, r, (.215, .225), (.12, .15), 'cloth', .99)
    hat = w.on(.30, .42, w.deck + .228, 16)
    G.top_hat(b, hat)
    card(b, hat @ T(.052, -.103, .030) @ R('Y', 12) @ R('X', -12), .052, .040,
        (('In this style', 'LibreCaslonItalic', .0062, .012), ('10/6', 'LibreCaslonText', .0135, .028)), '#EFE6CC')
    hung(b, w.on(.53, .30, None, 9) @ R('X', -13), 'butterflies', .30, 'white', .05)
    G.glass_dome(b, w.on(.19, .19), r, .25, .13, 'clock')
    white_rabbit(b, w.on(.62, .16, None, -14), .24)
    cat_print(b, w.on(1.12, .44, None, -2) @ R('X', -12))
    house_of_cards(b, w.on(.91, .21, None, 42), r, 3, .070)
    G.tea_pot(b, w.on(1.19, .20, None, 14), .135, colour='#E9EEEF')
    for i, (dx, turn) in enumerate(((0, 0), (.010, 70), (-.007, 190))):
        cup_and_saucer(b, w.on(1.42 + dx, .17, w.deck + i * .046, turn) @ R('X', 5 * i), ('#F0ECE0', '#DDE6EA', '#F2DEDC')[i])
    chess_board(b, w.on(1.74, .27, None, -9), r, .33)
    bottle(b, w.on(2.02, .14, None, -10), .125)
    for i in range(7):
        playing_card(b, w.on(.36 + i * .020, .155 + .010 * math.sin(i * .5), w.deck + .0012 + i * .0004) @ R('X', -90) @ R('Y', i * 8 - 24),
            i % 3 if i % 2 else 0)
    G.book_stack(b, w.on(1.62, .57, None, 4), r, 5, 'antiquarian', h=(.19, .25))
    poster(b, w.on(2.26, .52, None, -14) @ R('X', -6), .50, *titles('Looking-Glass'), frame='#3B6E9A')
    G.pocket_watch(b, w.on(2.20, .24, None, -20))
    # cards and paper leaves on threads, spots on their pole
    maple = [(q * math.sin(math.radians(a)), q * math.cos(math.radians(a))) for q,
        a in ((1, 0), (.42, 26), (.86, 52), (.38, 80), (.66, 112), (.30, 150), (.55, 180), (.30, 210), (.66, 248), (.38, 280), (.86, 308), (.42, 334))]
    for i in range(24):
        x, y, z = .42 + i * .088 + r.uniform(-.04, .04), r.uniform(.24, .60), r.uniform(1.95, 3.05)
        b.tube([(x, y, z), (x, y, w.top)], .0005, G.finish('card'), seg=3)
        turn = w.on(x, y, z, r.uniform(-60, 60)) @ R('Y', r.uniform(-9, 9))
        if i % 2: playing_card(b, turn @ T(0, 0, -.091), r.randrange(3))
        else:
            G.tint(b, r.choice(('#8E3A9A', '#3E8A4A', '#C9A24E', '#B5402E')))
            b.poly([(.034 * u, 0, .034 * v - .034) for u, v in maple], G.finish('card'), turn)
            b.color = None
    spot_pole(w, .10, .15, (1.98, 2.32, 2.62, 2.88), ((1.5, .10, 1.2), (1.7, .02, 1.7), (1.4, .12, 1.8), (1.6, .05, 2.2)), '#C9CACB', .05, .85)
    w.head_strip(20, 3200, 1.1)
    alice_room(w)


def cat_print(b, m, w=.60):
    """The grinning cat of the hanging sign as a framed print."""
    q = next(s for s in signs.data()['signs'] if s['name'].startswith('Alice'))['items']
    h = w * .78
    G._rings(b, m, w, h, [(0, 0), (0, .016), (.006, .020), (.018, .012), (.020, .003)], G.finish('giltwood'))
    G.tint(b, '#EFEADC')
    b.quad((-w / 2 + .02, -.003, .02), (w / 2 - .02, -.003, .02), (w / 2 - .02, -.003, h - .02), (-w / 2 + .02, -.003, h - .02), G.finish('cardglass'), m)
    b.color = None
    signs.Drawing([dict(q[0], size=.165, inks={'ground': '#EFEADC'}), dict(t='We’re all mad here', face='LibreCaslonItalic', cap=.013, at=(0, -h * .39),
        ink='black')], 'print').lay(b, m @ T(0, -.0034, h * .54) @ R('X', 90), vinyl=True)


def alice_room(w):
    """White bookcases down the left wall, the gilt looking-glass, chandelier and a blue paper lantern."""
    b, r = w.room, w.r
    for y in (1.62, 2.72):
        bookcase(b, w.wall('left', y, FLOOR), 1.05, 2.18, .32, 6, r, 'white', r.choice(('cloth', 'antiquarian')))
    ivy(b, r, [(.10, 1.15, 2.34), (.16, 1.10, 1.95), (.13, 1.12, 1.62)], 60, .07, (.04, .07), .05)
    ivy(b, r, [(.0, 1.2, 2.32), (.05, 2.2, 2.34)], 40, .06, (.04, .07), .05, 1)
    for y, z, key, wide, frame in ((1.75, 2.42, 'lady', .52, 'gilt'), (2.55, 2.44, 'vanitas', .44, 'black')):
        hung(b, w.hang('left', y, z), key, wide, frame)
    chest(b, w.wall('back', 1.72, FLOOR), 1.30, .42, .86, 3, 2)
    mirror(b, w.wall('back', 1.72, FLOOR + .88), 1.0, 1.50)
    G.vase(b, w.on(1.18, w.back - .22, FLOOR + .86), 'ginger', .24)
    G.book_stack(b, w.on(2.16, w.back - .22, FLOOR + .86, 20), r, 4, 'antiquarian')
    hung(b, w.hang('back', .70, 1.55), 'tulip', .46, 'thin', .05)
    bookcase(b, w.wall('right', 2.55, FLOOR), 1.50, 2.18, .32, 6, r, 'white', 'cloth')
    hung(b, w.hang('right', 1.35, 1.50), 'playbill', .50, 'black', .04)
    door_card(w, (.22, .15), (('Closed', 'LibreCaslonItalic', .024, .055), ('back on 2 January', 'LibreCaslonText', .0095, .100)), .03, 1.44)
    chandelier(w, (1.86, 1.55, 2.42))
    w.light('chandelier', (1.86, 1.55, 2.55), 9, 2700, size=.24)
    G.tint(b, '#2F6FA8')
    b.lathe([(.0, -.15)] + [(.15 * math.cos(a), .15 * math.sin(a)) for a in [math.pi * (i / 10 - .5) for i in range(1, 10)]] + [(0, .15)], G.finish('card'),
        T(.62, 1.05, 2.72), seg=26, smooth=False, cap=False)
    b.color = None
    b.tube([(.62, 1.05, 2.87), (.62, 1.05, w.top)], .001, G.finish('card'), seg=3)
    table(b, w.on(1.15, 2.0, FLOOR, 3), 1.10, .60, .76, 'darkoak')
    parcel(b, w.on(.90, 1.98, FLOOR + .76, 12), .26, .20, .07, '#EDE6D6', '#2F6FA8')
    laptop(b, w.on(1.42, 2.0, FLOOR + .76, -12))
    wrapping(b, w.on(1.14, 1.90, FLOOR + .76, 8))
    flex(w.front, ((.10, .15, w.deck + .012), (.18, .10, w.deck + .004), (.05, .30, w.deck + .004), (.06, .55, w.deck + .004), (.02, .68, w.deck - .10)))


# --------------------------------------------------------------------------
# no. 12, Christopher St James
# --------------------------------------------------------------------------
PASTE = ('#B3223A', '#1F6FA8', '#2E8A5A', '#E8E9EC', '#7A3FA0', '#D98A2B', '#E9EEF4', '#17151A')  # colours of the paste stones


def hoop(b, m, rad, thick, mat, seg=18, sides=5):
    """Ring or bangle in the plane z = 0."""
    b.tube([(rad * math.cos(2 * math.pi * i / seg), rad * math.sin(2 * math.pi * i / seg), 0) for i in range(seg)], thick, mat, m, seg=sides, closed=True)


def stone(b, m, size, colour, seg=8):
    """Faceted paste stone lying face up."""
    G.tint(b, colour); b.lathe([(size, 0), (size * .90, size * .38), (size * .42, size * .62)], G.finish('china'), m, seg=seg, smooth=False)
    b.color = None


def ring_tray(b, m, r, cols=6, rows=3, pad='#1A1720'):
    """Velvet pad with finger rings standing in its slits."""
    px, py = .034, .040
    w, d = cols * px + .02, rows * py + .02
    G.tint(b, pad); b.bevel_box(-w / 2, w / 2, -d / 2, d / 2, 0, .016, G.finish('velvet'), .004, m)
    b.color = None
    for i in range(cols):
        for j in range(rows):
            if r.random() < .12: continue
            k = m @ T((i - (cols - 1) / 2) * px, (j - (rows - 1) / 2) * py, .020) @ R('Z', r.uniform(-14, 14))
            hoop(b, k @ R('X', 90), .0092, .0011, G.finish(r.choice(('gilt', 'silver'))), 10, 3)
            stone(b, k @ T(0, 0, .0095), r.uniform(.0035, .0065), r.choice(PASTE), 6)


def brooch(b, m, r, size=.022):
    """Star or flower of paste stones lying on its back."""
    n = r.choice((5, 6, 8))
    c = r.choice(PASTE)
    b.lathe([(size * .8, 0), (size * .6, .003)], G.finish('silver'), m, seg=n * 2)
    stone(b, m @ T(0, 0, .003), size * .34, r.choice(PASTE))
    for i in range(n): stone(b, m @ R('Z', 360 * i / n) @ T(size * .68, 0, .0015), size * .24, c)


def bead_rope(b, m, colour, length=.30, size=.0055):
    """Long string of beads dropped in a loose coil."""
    n = int(length * 2.2 / size)
    G.tint(b, colour)
    p, a, x, y = [], 0.0, 0.0, 0.0
    for i in range(n):
        a += .30 + .16 * math.sin(i * .21)
        x += size * 1.9 * math.cos(a)
        y += size * 1.9 * math.sin(a)
        p.append((x, y))
    mx, my = sum(q[0] for q in p) / n, sum(q[1] for q in p) / n
    for i, (x, y) in enumerate(p):
        b.sphere((x - mx, y - my, size * (1 + .5 * (i % 23 > 19))), size, G.finish('china'), m, seg=6, rings=3)
    b.color = None


def tiara(b, m, rad=.075):
    """Stage tiara of paste stones, highest over the forehead."""
    g = G.finish('silver')
    n = 15
    arcs = [math.radians(-90 + (i / (n - 1) - .5) * 230) for i in range(n)]
    b.tube([(rad * math.cos(a), rad * math.sin(a), 0) for a in arcs], .0022, g, m, seg=6)
    for i, a in enumerate(arcs):
        t = 1 - abs(i / (n - 1) - .5) * 2
        h = .012 + .050 * t ** 1.4
        k = m @ T(rad * math.cos(a), rad * math.sin(a), 0) @ R('Z', math.degrees(a) + 90)
        b.tube([(0, 0, 0), (0, -.002, h)], .0014, g, k, seg=5)
        stone(b, k @ T(0, -.002, h) @ R('X', 90), .0050 + .0045 * t, '#E9EEF4' if i % 2 else '#1F6FA8')
        if i % 2 == 0 and i < n - 1: b.tube([(0, 0, h * .3), (.010, -.002, h * .75), (.017, 0, h * .45)], .0010, g, k, seg=4)


def necklace_bust(b, m, h=.32, stones=('#C21A32', '#D9DCE2'), velvet='#141116', bib=3):
    """Velvet shop bust with shoulders and a collar of paste stones; bib is the number of rows on the breast."""
    form = lambda P: np.maximum(G.fuse([G.cap(P, (0, .03, 1.0), (0, .04, .66), .105, .130), G.ell(P, (0, .03, .50), (.40, .150, .170)),
        G.ell(P, (0, .0, .24), (.300, .180, .36))], .09), np.maximum(-P[:, 2], P[:, 2] - .985))
    G.model(b, m, f'necklace bust {velvet}', [('bust', form, (-.46, -.24, -.02), (.46, .26, 1.02), .026, 1100, 'velvet', velvet)], h)
    g = G.finish('gilt')
    for j in range(bib):
        n = 15 + 2 * j
        deep, wide = .30 + .085 * j, .150 + .038 * j
        for i in range(n):
            t = i / (n - 1) * 2 - 1
            q = 1 - abs(t)
            x, z = wide * math.sin(t * 1.5) * (1 + .25 * q), .80 - deep * q ** .85
            P = np.float32([(x, -.26 + .001 * k, z) for k in range(280)])
            hit = form(P) < .006
            if not hit.any(): continue
            y = float(P[np.argmax(hit)][1])
            s = (.013 + .016 * q) * (1 if j == bib - 1 else .75)
            k = m @ T(x * h, y * h, z * h) @ R('X', 90 - 18 * (j > 0))
            b.lathe([(s * h * 1.25, 0), (s * h * 1.1, .004 * h)], g, k, seg=8, cap=False)
            stone(b, k @ T(0, 0, .003 * h), s * h, stones[(i + j) % len(stones)], 7)


def wing(b, m, h=.62, side=1):
    """Folded angel's wing carved in limed wood, three rows of hanging feathers; side 1 opens to the right."""
    mt = M.wood('Limed oak', '#A39C8C', '#6F6A60', .55)
    for row, (n, drop, long, wide, y) in enumerate(((7, .02, .92, .062, 0), (7, .02, .56, .058, -.014), (6, .02, .30, .052, -.028))):
        for i in range(n):
            t = i / (n - 1)
            a = math.radians(3 + 20 * t)
            x, z = .035 + .25 * t * (1 - .1 * row), .97 - drop - .16 * t * t
            d = Vector((math.sin(a), 0, -math.cos(a)))
            s = Vector((d.z, 0, -d.x))
            ln = long * (1 - .38 * t ** 1.5)
            edge = ((0, -.42), (0, .42), (.70, .5), (.93, .32), (1.0, 0), (.93, -.32), (.70, -.5))
            p = [Vector((x, y - .001 * i, z)) + d * ln * q + s * wide * u for q, u in edge]
            mid = Vector((x, y - .018, z)) + d * ln * .6
            v = [(side * q.x * h, q.y * h, q.z * h) for q in (*p, mid)]
            f = [(7, j, (j + 1) % 7) for j in range(7)]
            b.add(v, [q[::-1] for q in f] if side > 0 else f, mt, m)
    arm = G.spline3([(.030, -.030, .62), (.022, -.034, .84), (.060, -.036, .965), (.160, -.032, .985), (.300, -.026, .845)], 5)
    b.tube([(side * x * h, y * h, z * h) for x, y, z in arm], [h * (.012 + .016 * math.sin(math.pi * i / (len(arm) - 1)) ** .8) for i in range(len(arm))], mt,
        m, seg=8)


def twigs(b, r, x0, x1, y, z, mat, n=9):
    """Bare white branches fixed along the head of the window."""
    def grow(p, d, ln, rad, depth):
        q = p + d * ln
        mid = p.lerp(q, .5) + Vector((r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1))) * ln * .10
        b.tube([p, mid, q], [rad, rad * .85, rad * .7], mat, seg=4)
        if depth:
            for _ in range(2 if depth > 1 else 3):
                grow(p.lerp(q, r.uniform(.45, 1.0)), (d + Vector((r.uniform(-.9, .9), r.uniform(-.5, .5), r.uniform(-.8, .6)))).normalized(),
                    ln * r.uniform(.5, .72), rad * .62, depth - 1)
    for i in range(n):
        grow(Vector((x0 + (x1 - x0) * (i + r.random()) / n, y + r.uniform(-.05, .15), z)),
            Vector((r.uniform(-1, 1), r.uniform(-.1, .2), r.uniform(-.35, .10))).normalized(), r.uniform(.22, .34), .0052, 2)


def cut_paper(b, m, w, h, shapes, frame='giltwood', fw=.022):
    """Poster made of flat coloured shapes in a frame. shapes: (colour, points in 0..1 from the lower left)."""
    G._rings(b, m, w, h, [(0, 0), (0, .016), (fw * .5, .020), (fw, .010), (fw, .003)], G.finish(frame))
    paper = G.finish('cardglass')
    for i, (c, pts) in enumerate(shapes):
        G.tint(b, c); b.poly([(-w / 2 + fw + x * (w - 2 * fw), -.003 - .00006 * i, fw + z * (h - 2 * fw)) for x, z in pts], paper, m)
    b.color = None


ROUND = lambda cx, cz, rx, rz, a0=0, a1=360, n=18: [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
    cz + rz * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + (a1 - a0 < 360))]
FULL = ((0, 0), (1, 0), (1, 1), (0, 1))
BLUE_LADY = [('#24478E', FULL), ('#14264E', ((.05, 0), (.50, .62), (.95, 0))),
    ('#E9E2D0', ((.20, .60), (.34, .60), (.50, .30), (.66, .60), (.80, .60), (.55, .02), (.45, .02))),
    ('#0F1526', ((.10, .62), (.36, .56), (.44, .40), (.30, .40))), ('#0F1526', ((.90, .62), (.64, .56), (.56, .40), (.70, .40))),
    ('#EFD9C2', ((.46, .56), (.56, .56), (.55, .72), (.47, .72))), ('#EFD9C2', ROUND(.50, .79, .085, .085)),
    ('#EFD9C2', ((.42, .80), (.385, .775), (.42, .755))), ('#17131A', ROUND(.53, .82, .105, .088, -60, 170)), ('#C23A3A', ROUND(.60, .755, .018, .014))]
RED_DANCER = [('#A8221F', FULL), ('#C23B28', ROUND(.50, .50, .44, .33)), ('#EFE3CC', ((.46, .52), (.54, .52), (.56, .70), (.44, .70))),
    ('#EFE3CC', ROUND(.50, .755, .052, .044)), ('#EFE3CC', ((.44, .70), (.18, .82), (.17, .79), (.45, .65))),
    ('#EFE3CC', ((.56, .70), (.82, .79), (.83, .76), (.55, .65))), ('#F3EBDA',
    ((.50, .60), (.80, .40), (.66, .37), (.60, .31), (.50, .37), (.38, .31), (.32, .38), (.18, .40))),
    ('#EFE3CC', ((.47, .38), (.52, .38), (.50, .12), (.47, .12))), ('#EFE3CC', ((.54, .38), (.58, .37), (.80, .25), (.78, .22))),
    ('#17131A', ROUND(.50, .785, .055, .030, 0, 180))]


@shop(12, 'Christopher St James')
def jewels(w):
    """Stage jewellery in glass cases glowing violet, necklaces on black busts, pleated lamps, wings, posters, white twigs."""
    b, r = w.front, w.r
    violet, pink = M.glow('LED strip, violet', col='#9A48FF', strength=16, sample=False, camera=1.5), M.glow('LED strip, pink', col='#FF57C8', strength=14,
        sample=False, camera=1.5)
    # low glass cases on the back of the deck, lit along their feet, busts on and between them
    for x, wide, h, light in ((.44, .52, .19, violet), (1.42, .60, .22, pink), (2.12, .46, .17, violet)):
        k = w.on(x, .49)
        glass_case(b, k, wide, .26, h, (), 'silver', .0045)
        w.lit.box(x - wide / 2 + .02, x + wide / 2 - .02, .372, .378, w.deck + .004, w.deck + .011, light)
        G.tint(b, '#2A2136'); b.box(-wide / 2 + .01, wide / 2 - .01, -.12, .12, .001, .012, G.finish('velvet'), k)
        b.color = None
        ring_tray(b, k @ T(-wide * .22, .02, .012), r, 5, 3)
        for i in range(3):
            brooch(b, k @ T(wide * (.10 + .13 * i), r.uniform(-.05, .05), .013), r)
        hoop(b, k @ T(wide * .16, .06, .040) @ R('X', 72), .032, .0042, G.finish('gilt'))
        hoop(b, k @ T(wide * .34, .04, .038) @ R('X', 66) @ R('Y', 20), .030, .0055, G.finish('silver'))
    for x, y, z, h, stones, velvet, bib, turn in ((.19, .46, .20, .29, ('#DDE2EA', '#3E8FB5'), '#141116', 2, 14),
            (.86, .46, 0, .36, ('#D01F38', '#8E1024'), '#141116', 3, 4), (1.86, .52, 0, .34, ('#17151A', '#33303A'), '#CFC4B8', 2, -8),
            (2.31, .44, .18, .27, ('#1F9FA8', '#E3C15A'), '#141116', 3, -16)):
        necklace_bust(b, w.on(x, y, w.deck + z, turn), h, stones, velvet, bib)
    cushion = w.on(1.42, .49, w.deck + .222)
    G.tint(b, '#5A1E6E'); b.sphere((0, 0, .025), .10, G.finish('velvet'), cushion, seg=16, rings=8, squash=(1.1, .85, .32))
    b.color = None
    tiara(b, cushion @ T(0, .01, .052) @ R('X', 12))
    # near the glass: trays, bangles and ropes of beads, with room left for one small ring box
    ring_tray(b, w.on(.42, .16, None, 6) @ R('X', 8), r, 7, 3, '#3A1E4A')
    ring_tray(b, w.on(1.62, .15, None, -5) @ R('X', 8), r, 6, 3, '#1A1720')
    for i, (x, y) in enumerate(((.13, .15), (.19, .22), (1.36, .20), (2.06, .16), (2.12, .22), (2.02, .24))):
        hoop(b, w.on(x, y, w.deck + .006 + .010 * (i % 2)) @ R('X', 5 * (i % 3)), .033, .0058, G.finish(('gilt', 'silver', 'brass')[i % 3]))
    bead_rope(b, w.on(.70, .15), '#E9DFD6', .24)
    bead_rope(b, w.on(1.88, .14), '#B3122E', .20, .0048)
    bead_rope(b, w.on(2.30, .17), '#E7E9EE', .24)
    for x, y in ((.62, .25), (1.44, .11), (1.78, .22), (2.20, .10), (.28, .09)):
        brooch(b, w.on(x, y, None, r.uniform(0, 90)), r, r.uniform(.017, .026))
    twigs(b, r, .15, 2.35, .30, 3.36, M.plain('#CFC9BE', .7, name='Twig, painted white'))
    w.head_strip(11, 3500, 1.0)
    jewel_room(w)


def jewel_room(w):
    """Counter with two pleated lamps, a tall lit cabinet, wings, a carved mirror and the two posters."""
    b, r = w.room, w.r
    chest(b, w.on(.55, 1.42, FLOOR), 1.25, .46, 1.04, 4, 3, 'white')
    top = FLOOR + 1.04
    for x, y, h in ((.50, 1.18, .62), (.98, 1.24, .50)): G.table_lamp(w.lit, w.on(x, y, top), 'pleated', h)
    for x, s, c in ((.10, 1, ('#B55FD0', '#E3E1EA')), (.74, -1, ('#D01F38', '#17151A'))):
        necklace_bust(b, w.on(x, 1.16, top, 10 * s), .32, c, '#141116', 2)
    mirror(b, w.on(1.18, 1.62, 1.02, -6), .62, 1.05, 'darkoak')
    for x, t, q in ((.17, 6, -1), (.19, -6, 1), (1.54, 8, -1), (1.56, -4, 1)):
        wing(b, w.on(x, 1.52, 1.44, t), .68, q)
    b.box(-.2, 1.8, 1.56, 1.60, FLOOR, 1.44, M.plain('#8F86A0', .7, name='Screen, lilac'))
    k = w.on(2.05, 1.25, FLOOR)
    shelves = (.55, .85, 1.15, 1.42)
    glass_case(b, k, .72, .40, 1.72, shelves, 'silver', .008)
    violet = M.glow('LED strip, violet', col='#9A48FF', strength=16, sample=False, camera=1.5)
    for z in shelves:
        w.lit.box(2.05 - .33, 2.05 + .33, 1.434, 1.440, FLOOR + z + .010, FLOOR + z + .018, violet)
        for i in range(5):
            x = (i - 2) * .125 + r.uniform(-.02, .02)
            q = k @ T(x, r.uniform(-.09, .06), z + .001) @ R('Z', r.uniform(-20, 20))
            pick = r.randrange(4)
            if pick == 0:
                G.tint(b, r.choice(('#17151A', '#5A1E2E', '#C9A24E', '#24305A')))
                b.bevel_box(-.045, .045, -.025, .025, 0, .070, G.finish('leather'), .008, q)
                b.color = None
                hoop(b, q @ T(0, 0, .072) @ R('X', 90), .024, .0022, G.finish('gilt'), 14, 4)
            elif pick == 1: hoop(b, q @ T(0, 0, .036) @ R('X', 80), .034, .006, G.finish(r.choice(('gilt', 'silver'))))
            elif pick == 2: brooch(b, q @ T(0, 0, .034) @ R('X', 72), r, .030)
            else:
                G.tint(b, r.choice(('#7A1E22', '#2E5A6A', '#D9CFC4')))
                b.lathe([(x * .13, z * .13) for x, z in G.VASES['bottle'][1:-1]], G.finish('china'), q, seg=14)
                b.color = None
    for x, key in ((-.20, 'nocturne'), (.05, 'pantomime'), (.22, 'daisy')):
        hung(b, k @ T(x, -.02, 1.725) @ R('X', -8), key, .19, 'white')
    cut_paper(b, w.wall('right', 1.02, 1.92), .60, .84, BLUE_LADY)
    cut_paper(b, w.wall('back', -.05, 1.72), .84, 1.18, RED_DANCER, 'ebony')
    signs.Drawing([dict(t='BAL MASQUÉ', face='Limelight', cap=.085, at=(0, 0), w=.66, ink='#EFE3CC')], 'dance').lay(b,
        w.wall('back', -.05, 2.76) @ T(0, -.012, 0) @ R('X', 90), vinyl=True)
    for i, (y, z) in enumerate(((.62, 1.55), (.82, 1.36), (.60, 1.20), (.86, 1.02), (1.10, 1.50))):
        G.framed_bit(b, w.hang('right', y, z), f'miniature_{(2, 5, 8, 10, 13)[i]}', .16)
    hung(b, w.hang('right', 2.1, 1.75), 'lady', .50, 'gilt')
    cut_paper(b, w.wall('left', 1.35, 1.35), .66, .92, [('#1F4A7A', FULL), ('#C23B28', ROUND(.5, .56, .40, .28)),
        ('#EFE3CC', ((.30, .20), (.70, .20), (.60, .62), (.50, .84), (.40, .62))), ('#17131A', ((.10, .06), (.90, .06), (.90, .14), (.10, .14)))])
    for y, key in ((2.05, 'nocturne'), (2.75, 'pantomime')): hung(b, w.hang('left', y, 1.45), key, .52, 'black')


# --------------------------------------------------------------------------
# no. 10, Serhat Ahmet
# --------------------------------------------------------------------------
def plate(b, m, r, rad=.13, wide=1.0, posies=3, rim='#C9A24E', seg=30):
    """Porcelain plate with painted flowers, lying face up; wide stretches it to an oval dish."""
    k = m @ S(rad * wide, rad, rad)
    ch = G.finish('china')
    G.tint(b, '#F2EEE4')
    b.lathe([(0, .02), (.55, .02), (.60, .0), (.66, .02), (.97, .19), (1.0, .215), (.96, .215), (.68, .075), (.58, .055), (0, .055)], ch, k, seg=seg)
    G.tint(b, rim)
    b.tube([(.985 * math.cos(a), .985 * math.sin(a), .218) for a in [i * 2 * math.pi / seg for i in range(seg)]], .010, ch, k, seg=3, closed=True)
    if not posies:
        b.color = None
        return
    for x, y, z, s in [(0, .02, .060, .13)] + [(.80 * math.cos(a), .80 * math.sin(a), .150, .055) for a in [.6 + 6.28 * i / posies for i in range(posies)]]:
        for i in range(4 if s > .1 else 1):
            q = k @ T(x + (r.uniform(-1, 1) * s if s > .1 else 0), y + (r.uniform(-1, 1) * s if s > .1 else 0), z) @ R('Z', r.uniform(0, 90))
            G.tint(b, '#5E8A4A')
            for a in (20, 150, 260):
                b.poly([(0, 0, 0), (s * .9, s * .28, .001), (s * 1.5, 0, 0), (s * .9, -s * .28, .001)], ch, q @ R('Z', a))
            for j, c in enumerate((r.choice(('#B8487E', '#8E5AA8', '#D97A3A', '#C23A4E')), '#E9C35A')):
                G.tint(b, c)
                w = s * (.72 - .45 * j)
                b.poly([(w * (1 + .22 * math.cos(5 * a)) * math.cos(a), w * (1 + .22 * math.cos(5 * a)) * math.sin(a), .002 + .001 * j)
                    for a in [2 * math.pi * t / 15 for t in range(15)]], ch, q)
    b.color = None


def tureen(b, m, h=.17):
    """Lidded oval tureen with two handles."""
    k = m @ S(h * 1.25, h, h)
    ch = G.finish('china')
    G.tint(b, '#F2EEE4')
    b.lathe([(.34, 0), (.36, .04), (.24, .12), (.42, .24), (.60, .42), (.62, .56), (.66, .60), (.62, .62), (.50, .72), (.26, .84), (.10, .88), (.05, .91),
        (.09, .96), (.0, 1.0)], ch, k, seg=26)
    for s in (-1, 1): b.tube([(s * .58, 0, .52), (s * .76, 0, .56), (s * .76, 0, .40), (s * .54, 0, .36)], .030, ch, k, seg=6)
    G.tint(b, '#B8487E')
    for a in (-1.2, -1.75, -2.2):
        b.sphere((.46 * math.cos(a), .46 * math.sin(a), .44), .055, ch, k, seg=6, rings=4, squash=(1, 1, .8))
    b.color = None


def porcelain(b, m, r, h):
    """One small thing for a cabinet shelf: a figure, a vase, a dish on edge or a gilt box."""
    pick = r.randrange(5)
    if pick < 2: G.figure(b, m, r.choice(('lampbearer', 'walker')), h * .85, 'parian', r.uniform(-30, 30), 320)
    elif pick == 2:
        G.tint(b, r.choice(('#F2EEE4', '#24407E', '#B5562A', '#2E6E5A')))
        prof = G.VASES[r.choice(('baluster', 'ginger', 'urn'))]
        b.lathe([(x * h * .8, z * h * .8) for x, z in prof], G.finish('china'), m, seg=14)
        b.color = None
    elif pick == 3: plate(b, m @ T(0, .02, h * .42) @ R('X', 78), r, h * .42, 1.0, 0, seg=16)
    else:
        G.tint(b, '#F0E9DA'); b.bevel_box(-h * .3, h * .3, -h * .18, h * .18, 0, h * .32, G.finish('china'), .01, m)
        G.tint(b, '#C9A24E'); b.bevel_box(-h * .31, h * .31, -h * .19, h * .19, h * .32, h * .40, G.finish('china'), .008, m)
        b.color = None


@shop(10, 'Serhat Ahmet')
def serhat(w):
    """A row of painted plates close behind the perforated shutter, cabinets of figures against green walls."""
    b, room, r = w.front, w.room, w.r
    made = [G.piece(f'Painted plate {i + 1}', plate, rng('plate', i), *q) for i, q in enumerate(((.125, 1.0, 3), (.165, 1.28, 4), (.105, 1.0, 3)))]
    for x, y, i, turn in ((.26, .40, 0, 8), (.46, .33, 2, 4), (.72, .42, 0, -3), (1.03, .36, 1, 2), (1.72, .37, 1, -3), (2.02, .42, 0, -5), (2.24, .33, 2, -12),
            (2.43, .44, 0, -26)):
        rad = (.125, .165, .105)[i]
        w.again(made[i], w.on(x, y, None, turn) @ R('X', -13) @ T(0, 0, rad * .99) @ R('X', 90))
    for x, y, i in ((.40, .20, 2), (.80, .22, 2), (1.12, .20, 2), (1.68, .20, 2), (2.12, .20, 2), (2.36, .22, 2)):
        w.again(made[i], w.on(x, y, None, r.uniform(0, 360)))
    tureen(b, w.on(1.37, .36, None, 5))
    G.tint(b, '#17181C'); b.bevel_box(-.07, .07, -.004, .004, 0, .15, G.finish('toy'), .001, w.on(.10, .30, None, 10) @ R('X', -12))
    b.color = None
    # cabinets lit from inside, a tall covered vase on a marble column, two things on the wall
    bulb = M.glow('Cabinet bulb', temp=2800, strength=50, sample=False, camera=10)
    for x, y, turn, wide in ((.62, 1.75, 24, .95), (1.62, 2.35, 0, .95), (2.62, 2.30, -6, .90)):
        k = w.on(x, y, FLOOR, turn)
        levels = (.42, .78, 1.14, 1.50)
        glass_case(room, k, wide, .36, 1.86, levels, 'brass', .009)
        room.bevel_box(-wide / 2, wide / 2, -.18, .18, 0, .10, G.finish('brass'), .004, k)
        for z in levels:
            for i in range(4):
                porcelain(room, k @ T((i - 1.5) * wide * .23 + r.uniform(-.025, .025), r.uniform(-.06, .06), z + .001), r, r.uniform(.17, .25))
            for s in (-1, 1): w.lit.sphere((s * (wide / 2 - .03), -.13, z + .30), .009, bulb, k, seg=8, rings=5)
    room.lathe([(.15, 0), (.15, .05), (.11, .08), (.085, .12), (.080, .80), (.11, .84), (.16, .86), (.16, .90)],
        M.plain('#5A2A22', .15, name='Marble, red', var=.6), w.on(3.28, 1.75, FLOOR), seg=20)
    G.vase(room, w.on(3.28, 1.75, FLOOR + .90), 'baluster', .62, '#B5562A', True)
    plate(room, w.wall('back', 1.2, 2.22) @ R('X', 90), r, .16)
    hung(room, w.hang('back', 2.2, 2.02), 'flowers', .46, 'gilt')
    hung(room, w.hang('right', 1.6, 1.5), 'lady', .50, 'gilt')
    hung(room, w.hang('right', 2.4, 1.7), 'flowers', .42, 'gilt')
    w.light('cabinets', (2.10, 1.25, 2.55), 20, 2800, (2.2, 2.3, 1.3), kind='SPOT', size=.06, cone=120)
    w.light('green walls', (1.35, .72, 3.25), 480, 3100, (1.45, 3.4, 1.70), kind='SPOT', size=.12, cone=120, blend=1.0)
    w.trim('behind the shutter', 14)


# --------------------------------------------------------------------------
# no. 8, Sotheran's
# --------------------------------------------------------------------------
def tier(b, m, w, h, d, wood):
    """One step of a plywood stand: a tread, a back board of height h and two cheeks cut on the slant."""
    t = .015
    b.bevel_box(-w / 2, w / 2, 0, d, -t, 0, wood, .0015, m)
    b.bevel_box(-w / 2, w / 2, d, d + t, -t, h, wood, .0015, m)
    for s in (-1, 1):
        x = s * (w / 2 + t / 2)
        p = ((0, -t), (d + t, -t), (d + t, h), (d * .55, h * .62), (0, .035))
        v = [(x + q, y, z) for q in (-t / 2, t / 2) for y, z in p]
        b.add(v, [(4, 3, 2, 1, 0), (5, 6, 7, 8, 9)] + [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)], wood, m)


@shop(8, 'Sotheran’s')
def sotherans(w):
    """Rare books face out on two small staircases of plywood and a taller block between them."""
    b, r = w.front, w.r
    ply = M.wood('Birch plywood, oiled', '#C08A4E', '#A06E38', .42)
    face = lambda x, y, z, name, size, turn=0, tilt=9, stand='wire': G.face_book(b, w.on(x, y, w.deck + z, turn), *titles(name), size, tilt, stand=stand)
    for x, turn in ((.62, 1.5), (1.86, -1.5)):
        for j, (wide, h) in enumerate(((1.04, .36), (.86, .35), (.62, .40))):
            tier(b, w.on(x, .07 + .165 * j, w.deck + .016 + .345 * j, turn), wide, h, .165, ply)
        b.box(-.29, .29, 0, .30, 0, .69, ply, w.on(x, .41, None, turn))
    tier(b, w.on(1.25, .43, w.deck + 1.045), .40, .46, .17, ply)
    b.bevel_box(1.07, 1.43, .48, .61, w.deck, w.deck + 1.03, ply, .002)
    for x, j, name, size, turn in ((.24, 0, 'Raven', .245, 6), (.50, 0, 'Sonnets', .185, -3), (.94, 0, 'Bleak', .24, -7), (1.50, 0, 'Dalloway', .235, 5),
            (1.68, 0, 'Prufrock', .175, -2), (2.06, 0, 'Invisible', .22, 3), (2.26, 0, 'Orlando', .235, -8), (.35, 1, 'British Birds', .265, 4),
            (1.62, 1, 'Kew', .215, 6), (2.10, 1, 'Scarlet', .235, -4), (.50, 2, 'Pepys', .21, 5), (.74, 2, 'Songs of Inn', .235, -6),
            (1.25, 3, 'Mozart', .235, 2)):
        face(x, .165 + .165 * min(j, 2), .018 + .345 * j if j < 3 else 1.047, name, size, turn)
    mounted(b, w.on(.78, .30, w.deck + .363, -3) @ R('X', -11), 'bankside', .36)
    G.open_book(b, w.on(1.86, .515, w.deck + .735, 4) @ R('X', 34), r, .22)
    G.ticket(b, w.on(.37, .10, w.deck + .018, 8), 0, .060)
    G.ticket(b, w.on(1.83, .11, w.deck + .018, -6), 1, .060)
    closed_card(b, w.on(1.24, .12, None, -3), .155, 12)
    # the room: old bindings to the ceiling, a desk with the last parcel, prints on the right
    room = w.room
    for x, wide in ((-.62, 1.40), (.86, 1.40), (2.10, 1.0)):
        bookcase(room, w.wall('back', x, FLOOR), wide, 2.42, .30, 7, r, 'darkoak', 'antiquarian', .12)
    bookcase(room, w.wall('left', 2.25, FLOOR), 1.60, 2.42, .30, 7, r, 'darkoak', 'antiquarian', .12)
    G.tint(b, '#A98A5C'); b.lathe([(.008, 0), (.032, 0), (.032, .52), (.008, .52)], G.finish('card'), w.on(1.24, .36) @ R('X', -4), seg=14)
    b.color = None
    flex(room, ((2.42, .86, w.top - .05), (2.52, .80, w.top - .16), (2.60, .84, w.top - .34), (2.68, .92, w.top - .20), (2.70, 1.0, w.top)), '#E3E1DA')
    parcel(b, w.on(1.24, .22, None, 6), .13, .09, .035, '#9A7650', '#C9BFA6')
    bookcase(room, w.wall('right', 2.55, FLOOR), 1.45, 2.10, .28, 6, r, 'white', 'cloth')
    hung(room, w.hang('right', 1.30, 1.50), 'cathedral', .52, 'black', .05)
    hung(room, w.hang('right', .80, 1.55), 'rosewindow', .40, 'black', .04)
    table(room, w.on(.35, 1.95, FLOOR, 4), 1.35, .65, .76)
    monitor(room, w.on(.62, 2.0, FLOOR + .76, 170))
    chair(room, w.on(.40, 2.55, FLOOR, 180))
    parcel(room, w.on(-.10, 1.88, FLOOR + .76, 10), .34, .26, .09)
    G.archive_box(room, w.on(2.10, 1.1, FLOOR + 1.02, 8), r, .30, .10, .24)
    G.tray_of_prints(room, w.on(1.98, 1.30, FLOOR + .80, -8), r, .52, .34, 10)
    chest(room, w.on(2.0, 1.50, FLOOR), .80, .45, .80, 4, 1, 'darkoak')
    door_card(w, (.20, .15), (('CLOSED', 'LibreCaslonText', .020, .055), ('until 2 January', 'LibreCaslonItalic', .011, .098)), -.03, 1.62)
    G.table_lamp(w.lit, w.on(-.05, 2.12, FLOOR + .76), 'banker', .38)
    w.light('desk lamp', (-.05, 2.05, FLOOR + 1.10), 4, 2700, size=.06)
    w.head_strip(46, 3100, 1.1)


def mounted(b, m, key, w, card_='#EFEADD'):
    """Print in a white mount, unframed, leaning on something. Returns its height."""
    i = G.picture(key)
    g = w * .12
    h = (w - 2 * g) / G.picture_aspect(i) + 2.2 * g
    G.tint(b, card_); b.box(-w / 2, w / 2, -.003, 0, 0, h, G.finish('card'), m)
    b.color = None
    G.panel(b, m, -w / 2 + g, w / 2 - g, g * 1.2, h - g, -.0034, G.print_paper('loose'),
        G._window(G.PICTURES['pictures'][i]['rect'], G.PICTURES['size'], None, 2))
    return h


# --------------------------------------------------------------------------
# no. 6, Tenderbooks
# --------------------------------------------------------------------------
INKED = ('#D9481C', '#C2202A', '#EFEBE0', '#17161A', '#E3B52E', '#1E4FA3', '#E9A9B4', '#3E8E6A', '#F1EFE8', '#8FC1D4', '#5B3A7E', '#B9B6AC')
WORDS = ('PAPER', 'NOISE', 'FIELD', 'SALT', 'ROOMS', 'ZERO', 'LIGHT', 'NOTES', 'OPEN', 'SLOW', 'GREY', 'FORMS', 'WALLS', 'PAGES')


def art_book(b, m, r, w=.17, h=.23, thick=.014, lean=9):
    """Artist's book face out: flat colour, a shape or two, perhaps one word."""
    k = m @ R('X', -lean)
    sheet = M.vcol('Art book covers', rough=.40, coat=.25)
    base = r.choice(INKED)
    other = r.choice([c for c in INKED if c != base])
    third = r.choice([c for c in INKED if c not in (base, other)])
    lift = [0]
    G.tint(b, base); b.box(-w / 2, w / 2, -thick, 0, 0, h, sheet, k, skip=('z+', 'x+'))
    G.tint(b, '#E9E3D2')
    b.box(-w / 2 + .001, w / 2 - .001, -thick + .001, -.001, .001, h - .001, G.finish('pages'), k, skip=('y-', 'y+', 'x-', 'z-'))

    def flat(colour, pts):
        lift[0] += 1
        G.tint(b, colour); b.poly([(-w / 2 + x * w, -thick - .00005 * lift[0], z * h) for x, z in pts], sheet, k)
    box = lambda x0, z0, x1, z1: ((x0, z0), (x1, z0), (x1, z1), (x0, z1))
    a = w / h
    pick = r.randrange(8)
    if pick == 0: flat(other, ROUND(.5, .45, .34, .34 * a, n=22))
    elif pick == 1:
        for i in range(6):
            flat(other if i % 2 else third, box(0, .10 + .10 * i, 1, .15 + .10 * i))
    elif pick == 2:
        for i in range(3):
            for j in range(3):
                flat(r.choice(INKED), box(.10 + .28 * i, .12 + .20 * j, .34 + .28 * i, .29 + .20 * j))
    elif pick == 3:                                                 # grey photograph, printed small
        flat('#8E8C86', box(.12, .22, .88, .74))
        flat('#5A5853', ((.12, .22), (.88, .22), (.88, .40), (.55, .48), (.12, .36)))
        flat('#D6D3CA', ROUND(.64, .60, .08, .08 * a))
        flat('#26252A', ((.30, .22), (.42, .22), (.40, .52), (.32, .52)))
    elif pick == 4: flat(other, ((0, 0), (1, 0), (1, .62), (0, .30)))
    elif pick == 5:
        flat(other, box(.08, .06, .92, .94))
        flat(base, ROUND(.5, .5, .20, .30, n=16))
    elif pick == 6:
        for i in range(5):
            for j in range(4):
                flat(other, ROUND(.18 + .16 * i, .20 + .14 * j, .045, .045 * a, n=8))
    else:
        flat(other, box(.0, .70, 1, 1))
        flat(third, box(.62, .10, .90, .34))
    if r.random() < .62:
        dark = sum(srgb(base)[:3]) > .9
        signs.Drawing([dict(t=r.choice(WORDS), face=r.choice(('ArimoB', 'ArimoB', 'Oswald', 'Arimo')), cap=w * r.uniform(.12, .20),
            at=(0, h * (.86 if pick != 7 else .55)), ink='#141316' if dark else '#F1EEE6')], 'cover').lay(b, k @ T(0, -thick - .0010, 0) @ R('X', 90),
            vinyl=True)
    b.color = None


@shop(6, 'Tenderbooks')
def tenderbooks(w):
    """Five low tiers of pale plywood crowded with artists' books, a white glazed screen behind, the upper half left empty."""
    b, r = w.front, w.r
    ply = M.wood('Pale plywood', '#D8BC90', '#C2A272', .5)
    x0, x1 = .42, 2.14
    for j in range(5):
        y, z = .13 + .095 * j, w.deck + .150 * j
        a, c = x0 + .02 * j, x1 - .03 * j
        if j:
            board(b, a, c, y - .035, y + .075, z, ply, .014)
            b.bevel_box(a, c, y - .037, y - .029, z - .002, z + .016, ply, .001)
        x = a + .03
        while x < c - .14:
            wide = r.uniform(.135, .205)
            high = min(.30, wide * r.uniform(1.18, 1.45))
            if x + wide > c - .01: break
            if r.random() < .93:
                art_book(b, w.on(x + wide / 2, y + .040, z + .001, r.uniform(-3, 3)), r, wide, high, r.uniform(.008, .022), r.uniform(6, 11))
            x += wide + r.uniform(.004, .05)
    for x in (x0 - .012, x1 + .012):
        b.prism_z([(0, 0), (.014, 0), (.014, .50), (0, .50)], w.deck, w.deck + .012, ply, T(x - .007, .09, 0))
        b.add([(x + q, y, z) for q in (-.007, .007) for y, z in ((.09, w.deck), (.59, w.deck), (.59, w.deck + .66), (.52, w.deck + .66), (.09, w.deck + .05))],
            [(4, 3, 2, 1, 0), (5, 6, 7, 8, 9)] + [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)], ply)
    # magazines left in piles, a price list, the card for the holiday
    z = 0
    for i in range(9):
        G.tint(b, r.choice(('#17161A', '#E9E5DA', '#17161A', '#8E8C86')))
        b.bevel_box(-.105, .105, -.14, .14, z, z + .010, G.finish('cloth'), .001, w.on(.21, .30, None, r.uniform(-9, 9)))
        z += .0104
    for i in range(5):
        G.tint(b, r.choice(INKED))
        b.bevel_box(-.10, .10, -.13, .13, i * .0114, i * .0114 + .011, G.finish('cloth'), .001, w.on(2.32, .26, None, r.uniform(-14, 14)))
    b.color = None
    closed_card(b, w.on(2.30, .46, None, -14), .22, 10)
    w.head_strip(40, 3600, 1.1)
    # white screen with three glazed lights, open above
    white = M.plain('#E3DDCD', .55, name='Screen paint, white', var=.08)
    y = .80
    n = 3
    b.bevel_box(-.10, 2.46, y - .02, y + .03, 2.13, 2.27, white, .004)
    b.bevel_box(-.10, 2.46, y - .02, y + .03, w.deck - .05, w.deck + .16, white, .004)
    for i in range(n + 1):
        x = -.06 + 2.48 * i / n
        b.bevel_box(x - .055, x + .055, y - .018, y + .028, w.deck, 2.16, white, .004)
    for i in range(n):
        x = -.06 + 2.48 * i / n
        b.quad((x + .05, y, w.deck + .15), (x + .777, y, w.deck + .15), (x + .777, y, 2.14), (x + .05, y, 2.14), G.finish('dome'))
    tender_room(w)


def tender_room(w):
    """Pale room with low shelves of new books, framed prints and the till."""
    b, r = w.room, w.r
    for y in (1.55, 2.65): bookcase(b, w.wall('left', y, FLOOR), 1.05, 1.95, .28, 6, r, 'white', 'modern', bare=.25)
    for x in (.70, 1.85): bookcase(b, w.wall('back', x, FLOOR), 1.10, 1.10, .28, 3, r, 'white', 'modern', bare=.3)
    for x, key, wide in ((.55, 'tulip', .42), (1.10, 'moon', .42), (1.72, 'nocturne', .62), (2.35, 'ionic', .40)):
        hung(b, w.hang('back', x, 1.48), key, wide, 'white', .05)
    table(b, w.on(1.55, 1.85, FLOOR, -3), 1.5, .75, .74, 'pine')
    stool(b, w.on(.55, 1.55, FLOOR), .45)
    for i in range(7):
        G.book_stack(b, w.on(.98 + i * .19, 1.80 + r.uniform(-.12, .12), FLOOR + .74, r.uniform(-10, 10)), r, r.randrange(2, 7), 'modern')
    bookcase(b, w.wall('right', 2.3, FLOOR), 1.6, 1.95, .26, 6, r, 'white', 'modern', bare=.2)
    chair(b, w.on(2.7, 2.6, FLOOR, 150), 'pine')
    hung(b, w.hang('right', 1.25, 1.55), 'thistle', .40, 'white', .05)
    door_card(w, (.19, .24), (('Tenderbooks', 'ArimoB', .013, .045), ('Tuesday to Saturday', 'Arimo', .0085, .085), ('11 to 6', 'Arimo', .0085, .105),
        ('Closed for Christmas', 'ArimoB', .0085, .150), ('back on 2 January', 'Arimo', .0085, .170)), -.02, 1.46)


# --------------------------------------------------------------------------
# picture galleries: easels, painted pictures, plants
# --------------------------------------------------------------------------
def studio_easel(b, m, h=1.7, ledge=.20, lean=9, wood='pine', half=.27, grip=None):
    """Studio easel with a tall mast; grip is the height of the clamp that holds the picture from above.
    Returns the place where a picture stands on its ledge."""
    wd = G.finish(wood)
    k = m @ R('X', -lean)
    b.bevel_box(-.024, .024, -.012, .014, .06, h, wd, .003, k)
    b.bevel_box(-half, half, -.055, .010, ledge - .030, ledge, wd, .003, k)
    b.bevel_box(-half, half, -.055, -.045, ledge, ledge + .012, wd, .002, k)
    if grip: b.bevel_box(-.035, .035, -.052, .016, grip, grip + .045, wd, .003, k)
    for s in (-1, 1): b.tube([(s * half * .95, .020, 0), (s * half * .55, .020, h * .55)], .016, wd, k, seg=4, smooth=False)
    b.bevel_box(-half * .6, half * .6, .010, .030, h * .53, h * .57, wd, .002, k)
    b.tube([(0, h * .10, h * .54), (0, h * .10 + h * .30, 0)], .015, wd, m, seg=4, smooth=False)
    return k @ T(0, -.012, ledge)


def label(b, m, w=.09):
    """Small typed label beside a picture."""
    G.tint(b, '#F1EDE2'); b.box(-w / 2, w / 2, -.002, 0, 0, w * .62, G.finish('card'), m)
    G.tint(b, '#4A463E')
    for i in range(4):
        b.box(-w * .38, w * (.10 + .22 * (i % 2)), -.0024, -.002, w * (.46 - .12 * i), w * (.485 - .12 * i), G.finish('card'), m)
    b.color = None


def canvas(name, wide, high, paint):
    """Material of a picture painted by paint(x, y), arrays with x 0..1 across and y upwards in the same unit, colours as seen on a screen."""
    old = bpy.data.materials.get(name)
    if old: return old
    X, Y = np.meshgrid((np.arange(wide) + .5) / wide, (np.arange(high) + .5) / wide)
    px = np.ones((high, wide, 4), np.float32)
    px[..., :3] = np.clip(paint(X, Y), 0, 1)
    im = bpy.data.images.new(name, wide, high)
    im.pixels.foreach_set(px.ravel())
    im.pack()
    return M.picture(name, im, .42, coat=.35)


def silver_teapot(X, Y):
    """A silver teapot on a white cloth with a striped border, traced from a solid model."""
    n = X.size
    ray = np.float32((0, .985, -.174))
    P = np.stack([(X.ravel() - .5) * 1.5, np.full(n, -1.2), (Y.ravel() - .37) * 1.5 + .36], 1).astype(np.float32)
    spout = (((.24, 0, .20), (.38, 0, .27), .060, .040), ((.38, 0, .27), (.47, 0, .385), .040, .026), ((.47, 0, .385), (.52, 0, .395), .026, .024))
    feet = ((-.17, -.13), (.17, -.13), (-.15, .14), (.15, .14))
    pot = lambda Q: G.fuse([G.ell(Q, (0, 0, .235), (.300, .300, .165)), G.drum(Q, (0, 0, .352), .205, .018, .01), G.ell(Q, (0, 0, .372), (.185, .185, .070)),
        G.ell(Q, (0, 0, .465), (.030, .030, .030))] + [G.cap(Q, *q) for q in spout] + [G.ell(Q, (x, y, .035), (.036, .036, .040)) for x, y in feet], .022)
    grip = lambda Q: np.min([G.cap(Q, (a[0], 0, a[1]), (c[0], 0, c[1]), .024) for a, c in zip(HANDLE, HANDLE[1:])]
        + [G.ell(Q, (0, 0, .505), (.032, .032, .018))], 0)

    def slope(fn, Q, e=.003):
        g = np.stack([fn(Q + d) - fn(Q - d) for d in np.eye(3, dtype=np.float32) * e], 1)
        return g / np.maximum(np.linalg.norm(g, axis=1), 1e-6)[:, None]

    def table_cloth(x, y):
        """Colour of the cloth: white, going grey into the distance, stripes across the left corner."""
        col = np.float32((.90, .90, .89)) - .10 * np.clip((y + .7) / 1.6, 0, 1)[:, None]
        u = x + .30 * y
        k = np.floor((u + .7) * 34) % 3
        band = (u > -.66) & (u < -.42)
        return np.where((band & (k == 0))[:, None], np.float32((.72, .16, .20)), np.where((band & (k == 2))[:, None], np.float32((.30, .42, .34)), col))
    t = np.zeros(n, np.float32)
    live = np.flatnonzero(np.abs(P[:, 0]) < .62)
    solid = np.zeros(n, bool)
    for _ in range(70):                                             # walk every ray up to the silver, the ebony or the table
        q = P[live] + ray * t[live, None]
        d = np.minimum(pot(q), grip(q))
        down = q[:, 2] / .174
        solid[live[d < .004]] = True
        go = (d >= .004) & (down > 0)
        live = live[go]
        t[live] += np.minimum(d[go], down[go] + .004) * .85
        if not len(live): break
    flat = P - ray * (P[:, 2:] / ray[2])
    shade = np.clip(1.25 - np.hypot(flat[:, 0] - .06, (flat[:, 1] - .02) * 1.1) / .36, 0, .75)[:, None]
    wall = np.float32((.80, .81, .82)) + .06 * X.ravel()[:, None]
    col = np.where((flat[:, 1] > .52)[:, None], wall, table_cloth(flat[:, 0], flat[:, 1]) * (1 - .42 * shade))
    hit = P + ray * t[:, None]
    metal = np.flatnonzero(solid & (pot(hit) < grip(hit)))
    black = np.flatnonzero(solid & (pot(hit) >= grip(hit)))
    N = slope(pot, hit[metal])
    m = ray - 2 * (N @ ray)[:, None] * N
    up = m[:, 2]
    env = np.interp(up, (-1, -.55, -.12, .02, .16, .45, .8, 1), (.55, .82, .88, .16, .30, .78, .97, .70)) + .05 * np.sin(m[:, 0] * 7 + 4 * up)
    # the cloth again, bent by the silver
    seen = hit[metal] - m * (hit[metal, 2:] / np.minimum(up, -.05)[:, None])
    low = np.clip((-.08 - up) / .10, 0, 1)[:, None]
    col[metal] = env[:, None] * (1 - low) + low * env[:, None] * 1.05 * table_cloth(seen[:, 0], seen[:, 1]) / .90
    col[black] = (.05 + .5 * np.clip(slope(grip, hit[black]) @ np.float32((-.35, -.5, .79)), 0, 1) ** 18)[:, None]
    return col.reshape(*X.shape, 3)


HANDLE = G.spline3(((-.25, .27), (-.34, .385), (-.45, .425), (-.53, .36), (-.51, .24), (-.41, .165), (-.26, .165)), 4)


def green_tree(r):
    """Shapes for a bright modern painting of a tree by the water."""
    out = [('#7FC6BE', FULL), ('#A9DACB', ((0, .55), (1, .62), (1, .80), (0, .74))), ('#E7A8B0', ((0, 0), (1, 0), (1, .24), (.55, .33), (0, .26))),
        ('#D9778A', ((0, 0), (1, 0), (1, .10), (.4, .16), (0, .09))), ('#5E86B8', ((0, .26), (.55, .33), (1, .24), (1, .36), (.5, .42), (0, .35))),
        ('#5A3550', ((.44, .12), (.55, .12), (.52, .45), (.60, .70), (.55, .71), (.49, .50), (.40, .68), (.36, .67), (.45, .44)))]
    for i in range(90):
        a, q = r.uniform(0, 6.3), r.random() ** .5
        x, z, s = .48 + .42 * q * math.cos(a), .66 + .27 * q * math.sin(a), r.uniform(.025, .075) * (1.4 if i < 30 else 1)
        out.append((r.choice(('#1F7A4A', '#2F9A55', '#57B85E', '#0F5A44', '#8FD06A', '#C9E27A')),
            [(min(1, max(0, x + s * (1 + .25 * math.sin(3 * t + i)) * math.cos(t) * 1.1)), min(1, max(0, z + s * math.sin(t) * .8)))
            for t in [i + 6.283 * j / 7 for j in range(7)]]))
    return out


def dark_jug():
    """Shapes for a still life: black jug, cut branch and scissors on cream."""
    line = lambda p, q, w: ((p[0] - w, p[1]), (p[0] + w, p[1]), (q[0] + w * .6, q[1]), (q[0] - w * .6, q[1]))
    ring = lambda cx, cz, a, c: [ROUND(cx, cz, a, c, n=14), ROUND(cx, cz, a * .62, c * .62, n=14)]
    out = [('#E9DDC2', FULL), ('#DCCBA8', ((0, 0), (1, 0), (1, .20), (0, .24))), ('#C9B48C', ROUND(.30, .20, .19, .045)),
        ('#18171A', ((.20, .18), (.38, .18), (.42, .30), (.41, .46), (.35, .58), (.36, .68), (.38, .72), (.22, .72), (.19, .77), (.17, .72), (.22, .66),
        (.23, .58), (.17, .46), (.16, .30)))]
    out += [('#18171A', ring(.435, .50, .070, .125)[0]), ('#E9DDC2', ring(.435, .50, .070, .125)[1]),
        ('#3E3B40', ((.21, .26), (.235, .24), (.235, .48), (.215, .44))), ('#4A3A28', line((.30, .71), (.40, .93), .007)),
        ('#4A3A28', line((.36, .84), (.29, .95), .005))]
    out += [('#7A8A5A', ROUND(x, z, .026, .016, n=8)) for x, z in ((.40, .94), (.43, .89), (.29, .96), (.26, .92), (.35, .90), (.38, .84))]
    out += [('#26252A', q) for q in (ring(.66, .26, .045, .065)[0], ring(.78, .24, .045, .065)[0])] + [('#DCCBA8', q) for q in (ring(.66, .26, .045, .065)[1],
        ring(.78, .24, .045, .065)[1])] + [('#26252A', ((.67, .31), (.695, .30), (.80, .66), (.785, .66))),
        ('#26252A', ((.755, .29), (.78, .30), (.67, .66), (.655, .65)))]
    return out


def poinsettia(b, m, r, h=.34, pot='#8E1F22'):
    """Red poinsettia in a foil-wrapped pot."""
    G.tint(b, pot); b.lathe([(.050, 0), (.066, .085), (.074, .095), (.066, .096), (0, .088)], G.finish('china'), m, seg=14, smooth=False)
    leaf = M.vcol('Ivy leaves', rough=.36, coat=.25)

    def star(p, turn, n, ln, wd, col, droop):
        for i in range(n):
            k = m @ T(*p) @ R('Z', turn + 360 * i / n + r.uniform(-9, 9)) @ R('Y', droop + r.uniform(-9, 9))
            b.color = G.shade(r.choice(col), r.uniform(.8, 1.2))
            s = ln * r.uniform(.85, 1.1)
            b.add([(0, 0, 0), (s * .45, -wd, .004), (s, 0, -.010), (s * .45, wd, .004), (s * .45, 0, -.008)], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)],
                leaf, k)
    for i in range(7):
        a, q = i * 2.4, (.0 if i == 0 else .085)
        p = (q * math.cos(a), q * math.sin(a), h * (.92 if i == 0 else r.uniform(.66, .86)))
        G.tint(b, '#4E6338'); b.tube([(0, 0, .08), (p[0] * .6, p[1] * .6, p[2] * .6), p], .0030, G.finish('card'), m, seg=4)
        star((p[0], p[1], p[2] - .045), i * 40, 6, .085, .026, GREEN, 28)
        star(p, i * 30, 7, .080, .022, ('#C2182B', '#D0263A', '#A81224'), 12)
        star((p[0], p[1], p[2] + .010), i * 30 + 25, 5, .050, .014, ('#D93A48', '#C2182B'), -8)
        G.tint(b, '#E3C15A')
        for j in range(3):
            b.sphere((p[0] + .006 * math.cos(j * 2.1), p[1] + .006 * math.sin(j * 2.1), p[2] + .014), .0035, G.finish('card'), m, seg=5, rings=3)
    b.color = None


def fireplace(b, m, w=1.15, h=1.12):
    """Black cast-iron chimneypiece, cold grate, mantel shelf at height h."""
    k = M.plain('#15161A', .35, name='Cast iron, blackleaded', var=.2)
    b.bevel_box(-w / 2 - .06, w / 2 + .06, -.24, 0, h - .045, h, k, .008, m)
    b.bevel_box(-w / 2, w / 2, -.17, 0, h - .22, h - .045, k, .006, m)
    for s in (-1, 1):
        b.bevel_box(s * w / 2 - s * .20, s * w / 2, -.17, 0, 0, h - .22, k, .008, m)
        b.bevel_box(s * w / 2 - s * .15, s * w / 2 - s * .05, -.185, -.16, .16, h - .30, k, .006, m)
    b.box(-w / 2 + .20, w / 2 - .20, -.05, 0, 0, h - .22, M.plain('#5A1A14', .2, name='Hearth tiles, oxblood'), m)
    b.box(-.22, .22, -.12, -.049, .0, .62, M.plain('#050506', .8, name='Soot'), m)
    for i in range(7): b.tube([(-.18 + i * .06, -.13, .10), (-.18 + i * .06, -.15, .26)], .006, k, m, seg=5)


def fir_tree(w, x, y, z, h=1.05):
    """Small dressed tree: fir sprigs from the Christmas library, pin lights, glass balls, a tin star."""
    r = rng('tree', w.no)
    places, pins = [], []
    UP = Vector((0, 0, 1))
    span = lambda t: .30 * h * (1 - t) ** .9 + .03
    b = w.room
    G.tint(b, '#5A3A22'); b.tube([(x, y, z), (x, y, z + h)], [.018, .006], G.finish('card'), seg=6)
    G.tint(b, '#B89A5E'); b.lathe([(.11, 0), (.13, .16), (.12, .17), (0, .15)], G.finish('felt'), T(x, y, z), seg=12)
    n = 420
    for i in range(n):
        t = (i / n) ** .85
        a = i * 2.39996
        d = Vector((math.cos(a), math.sin(a), -.18 + .9 * t * t)).normalized()
        at = Vector((x, y, z + .20 + (h - .22) * t))
        deep = i % 3 == 0
        places.append((at + d * span(t) * (r.uniform(.15, .35) if deep else r.uniform(.55, .85)), xmas.aim(d, UP, r.uniform(-.6, .6)),
            r.uniform(.75, 1.05) * (1.15 - .5 * t), r.randrange(len(xmas.SPRIGS))))
        if i % 8 == 0: pins.append((at + d * span(t) * 1.12, d))
        if i % 21 == 10:
            G.tint(b, r.choice(('#A8182A', '#C9A24E', '#C9A24E', '#24508A', '#D9D6CC')))
            b.sphere(at + d * (span(t) * 1.05 + .01) - UP * .03, r.uniform(.018, .027), G.finish('china'), seg=12, rings=8)
    b.color = None
    b.lathe([(0, -.004), (.045, 0), (0, .004)], G.finish('gilt'), T(x, y, z + h + .03) @ R('X', 90), seg=5, smooth=False)
    xmas.pin_lights(w.lit, pins, r)
    xmas.scatter(f'Small fir tree, {w.name}', coll('INTERIORS'), xmas.fir_parts(True), places, w.m)


def gallery_rail(w, x0, x1, y, z, aims, body='#131315'):
    """Black ceiling rail with small spots; their light comes from the ceiling lamps of rooms.py."""
    w.room.box(x0, x1, y - .014, y + .014, z - .022, z, M.plain(body, .4, name=f'Spot fitting {body.upper()}', var=.05))
    n = len(aims)
    for i, a in enumerate(aims): spot_head(w, (x0 + (x1 - x0) * (i + .5) / n, y, z - .075), a, .95, body, 2900)


# --------------------------------------------------------------------------
# nos. 2 and 4, Darnley Fine Art
# --------------------------------------------------------------------------
@shop(2, 'Darnley Fine Art, east')
def darnley_east(w):
    """A bright modern tree on the easel, a white globe behind it, gilt landscapes leaning at the back, a small dressed fir."""
    b, room, r = w.front, w.room, w.r
    k = studio_easel(b, w.on(1.02, .42, None, 5), 1.38, .22, 10, 'darkoak', grip=.905)
    cut_paper(b, k @ R('Y', .6), .84, .68, green_tree(r), 'giltwood', .040)
    label(b, w.on(1.10, .20, None, 4) @ R('X', -20))
    mounted(b, w.on(1.98, .36, None, -13) @ R('X', -12), 'calm', .64)
    G.framed(b, w.on(.36, .44, None, 14), G.picture('abbey'), .44, style='swept', stand='lean')
    G.framed(b, w.on(2.25, .56, None, -20), G.picture('gale'), .54, style='gilt', stand='lean')
    G.ticket(b, w.on(1.62, .16, None, -8), 1, .07)
    closed_card(b, w.on(.62, .20, None, 9), .19, 14)
    for x, y, n in ((.16, .22, 3), (2.34, .20, 2)):                 # bulbs in water, not yet in flower
        G.tint(b, '#7A4A5E'); b.sphere((x, y, w.deck + .115), .028, G.finish('card'), seg=10, rings=6)
        b.color = None
        b.lathe([(.034, 0), (.040, .02), (.034, .075), (.020, .092), (.030, .118)], G.finish('dome'), w.on(x, y), seg=16, cap=False)
        for i in range(n + 2):
            G.tint(b, '#5E8E3E')
            a = i * 1.7
            b.tube([(x, y, w.deck + .13), (x + .010 * math.cos(a), y + .010 * math.sin(a), w.deck + .20),
                (x + .026 * math.cos(a), y + .026 * math.sin(a), w.deck + r.uniform(.24, .31))], [.006, .007, .002], G.finish('china'), seg=5)
    b.color = None
    spot_pole(w, 2.40, .10, (1.42, 1.74, 2.02), ((1.1, .30, 1.3), (1.2, .45, 1.4), (1.6, .9, 1.5)), '#E3E1DA', .06, 1.25)
    # green velvet on a brass rail, low behind the right half
    n = 44
    top = [(1.36 + 1.10 * i / n, .78 + .020 * math.sin(i * 1.15) + .006 * math.sin(i * .5), 1.52) for i in range(n + 1)]
    G.tint(b, '#1F4A34')
    b.add(top + [(x + .004 * math.sin(i), y + .012 * math.sin(i * 1.15), w.deck) for i, (x, y, _) in enumerate(top)],
        [(i, i + 1, n + 2 + i, n + 1 + i) for i in range(n)], G.finish('velvet'), smooth=True)
    b.color = None
    b.tube([(1.32, .78, 1.53), (2.50, .78, 1.53)], .007, G.finish('brass'), seg=8)
    # the room
    table(room, w.on(1.15, 1.75, FLOOR), 2.5, .45, .86, 'darkoak')
    for x, key, wide, turn in ((.18, 'valley', .66, 5), (.80, 'calm', .56, -4), (1.40, 'moonlight', .60, 3), (1.98, 'fruit', .54, -6), (2.42, 'gale', .50, 8)):
        hung(room, w.on(x, 1.76, FLOOR + .86, turn) @ R('X', -12), key, wide, 'gilt')
    fireplace(room, w.wall('back', .35, FLOOR))
    G.bust(room, w.on(.30, w.back - .14, FLOOR + 1.12, 8), 'goddess', .34, M.plain('#C9A858', .55, name='Ochre plaster'), tris=2400)
    G.figure(room, w.on(-.10, w.back - .13, FLOOR + 1.12), 'lampbearer', .30, M.plain('#B06A4A', .7, name='Terracotta'), tris=900)
    hung(room, w.hang('back', .35, 1.62), 'valley', .82, 'gilt')
    for x, z, key, wide in ((1.42, 1.72, 'scholar', .42), (1.98, 1.66, 'flowers', .44), (2.44, 1.80, 'lady', .34), (-.75, 1.60, 'gentleman', .44)):
        hung(room, w.hang('back', x, z), key, wide, 'gilt')
        label(room, w.wall('back', x + wide * .7, z))
    for y, z, key, wide in ((1.10, 1.52, 'moonlight', .56), (1.80, 1.62, 'vanitas', .40), (2.55, 1.50, 'calm', .66)):
        hung(room, w.hang('right', y, z), key, wide, 'gilt')
    for y, z, key, wide in ((1.15, 1.48, 'gentleman', .44), (1.75, 1.60, 'flowers', .46), (2.45, 1.46, 'moonlight', .72)):
        hung(room, w.hang('left', y, z), key, wide, 'gilt')
    fir_tree(w, -.62, 1.75, FLOOR, 1.62)
    at = (1.34, .95, 2.06)
    room.tube([(at[0], at[1], FLOOR), (at[0], at[1], 1.95)], .010, G.finish('brass'), seg=8)
    room.lathe([(.13, 0), (.13, .012), (.02, .025)], G.finish('brass'), w.on(at[0], at[1], FLOOR), seg=20)
    w.lit.sphere(at, .095, M.glow('Opal globe', temp=2650, strength=16, sample=False, camera=2.6), seg=24, rings=14)
    w.light('globe', at, 9, 2700, size=.095)
    w.head_strip(32, 3000, 1.2)


@shop(4, 'Darnley Fine Art, west')
def darnley_west(w):
    """A landscape in a wide cream frame, a big mounted drawing, a bearded scholar behind, small gilt pictures up every wall."""
    b, room, r = w.front, w.room, w.r
    k = studio_easel(b, w.on(.92, .40, None, 4), 1.05, .12, 11, 'darkoak', .30, .85)
    hung(b, k, 'valley', .98, 'cream')
    mounted(b, w.on(1.82, .42, None, -9) @ R('X', -11), 'cathedral', .60)
    hung(b, w.on(.26, .52, None, 16) @ R('X', -9), 'music', .40, 'thin', .05)
    G.framed(b, w.on(2.28, .32, None, -18), G.picture('rose'), .34, style='gilt', stand='lean', lean=12)
    for x, y in ((.44, .16), (1.50, .18)): label(b, w.on(x, y, None, r.uniform(-9, 9)) @ R('X', -24), .10)
    G.horse(b, w.on(1.42, .24, None, -12), .17, 'bronze', 1700)
    closed_card(b, w.on(2.12, .13, None, -8), .19, 14)
    spot_pole(w, 2.42, .10, (1.52, 1.86), ((1.1, .35, 1.25), (1.7, .5, 1.3)), '#E3E1DA', .06, 1.25)
    k = studio_easel(room, w.on(1.60, 1.20, FLOOR, -6), 2.30, 1.30, 8, 'darkoak')
    G.framed(room, k, G.picture('scholar'), .70, style='swept')
    # small pictures hung close, a desk with a dark screen, a blue vase
    for x, z, key, wide in ((-1.0, 1.42, 'gale', .44), (-1.02, 1.92, 'lady', .32), (-.55, 1.50, 'fruit', .42), (-.50, 1.98, 'moonlight', .46),
            (-.05, 1.44, 'abbey', .34), (.02, 2.12, 'calm', .46), (.42, 1.52, 'gentleman', .36), (.55, 2.10, 'vanitas', .30), (.98, 1.46, 'gale', .50),
            (1.02, 2.02, 'valley', .52), (2.02, 1.40, 'flowers', .36), (2.06, 2.05, 'fruit', .46), (2.46, 1.62, 'lady', .30)):
        hung(room, w.hang('back', x, z), key, wide, 'gilt')
    for y, z, key, wide in ((.98, 1.40, 'abbey', .34), (1.02, 1.98, 'calm', .40), (1.50, 1.36, 'moonlight', .46), (1.48, 1.92, 'gentleman', .34),
            (2.02, 1.42, 'vanitas', .36), (2.05, 2.05, 'gale', .48), (2.62, 1.44, 'fruit', .52), (2.65, 2.02, 'scholar', .34)):
        hung(room, w.hang('right', y, z), key, wide, 'gilt')
    for y, z, key, wide in ((1.10, 1.36, 'lady', .36), (1.12, 1.92, 'gale', .44), (1.66, 1.34, 'valley', .52), (1.68, 1.88, 'vanitas', .34),
            (2.30, 1.40, 'calm', .56), (2.32, 1.98, 'fruit', .46), (2.95, 1.62, 'flowers', .42)):
        hung(room, w.hang('left', y, z), key, wide, 'gilt')
    turned_away(room, w.on(2.28, 1.55, FLOOR, -28) @ R('X', -11), .82, .66)
    flex(b, ((2.42, .10, w.deck + .01), (2.30, .13, w.deck + .004), (2.05, .09, w.deck + .004), (1.98, .30, w.deck + .004), (2.20, .60, w.deck + .004),
        (2.24, .70, w.deck - .20)), '#D9D6CC')
    table(room, w.on(.30, 2.35, FLOOR), 1.5, .70, .76, 'darkoak')
    monitor(room, w.on(.62, 2.30, FLOOR + .76, 175))
    laptop(room, w.on(-.10, 2.25, FLOOR + .76, 8))
    chair(room, w.on(.35, 2.95, FLOOR, 180))
    G.table_lamp(w.lit, w.on(-.28, 2.40, FLOOR + .76), 'banker', .40)
    room.bevel_box(1.98, 2.30, 1.90, 2.22, FLOOR, 1.22, M.plain('#C9C6BA', .6, name='Plinth paint, pale'), .004)
    G.vase(room, w.on(2.14, 2.06, 1.22), 'urn', .52, '#1F3F9A')
    parcel(room, w.on(-.62, 2.3, FLOOR + .76, -6), .30, .22, .05, '#A88A5E', '#EFE6D2', False)
    w.light('desk lamp', (-.28, 2.30, FLOOR + 1.10), 6, 2700, size=.06)
    w.head_strip(42, 2950, 1.2)


# --------------------------------------------------------------------------
# no. 18, Emanuel von Baeyer
# --------------------------------------------------------------------------
def lectern(b, m, w=.86, d=.50, front=.36, back=.62):
    """Sage-painted display desk with a sloping lid and an open shelf below."""
    p = M.plain('#8C9A84', .6, name='Display desk, sage', var=.08)
    t = .02
    for s in (-1, 1):
        x = s * (w / 2 - t / 2)
        q = ((-d / 2, 0), (d / 2, 0), (d / 2, back), (-d / 2, front))
        b.add([(x + e, y, z) for e in (-t / 2, t / 2) for y, z in q], [(3, 2, 1, 0), (4, 5, 6, 7)]
            + [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)], p, m)
    b.box(-w / 2, w / 2, d / 2 - t, d / 2, 0, back, p, m)
    b.box(-w / 2, w / 2, -d / 2, d / 2, 0, t, p, m)
    a = math.degrees(math.atan2(back - front, d))
    b.bevel_box(-w / 2 - .02, w / 2 + .02, -.03, math.hypot(d, back - front) + .01, 0, .022, p, .003, m @ T(0, -d / 2, front) @ R('X', a))
    return m @ T(0, -d / 2, front + .022) @ R('X', a)


@shop(18, 'Emanuel von Baeyer')
def baeyer(w):
    """A sparse print gallery left almost dark: one black print on a sage desk, three catalogues, a large blue work at the back."""
    b, room, r = w.front, w.room, w.r
    top = lectern(b, w.on(.76, .40, None, 4), .86, .46, .30, .54)
    G.tint(b, '#EDE8DA')
    k = top @ T(.02, .20, .004) @ R('X', -40)
    b.box(-.20, .20, -.003, 0, 0, .36, G.finish('card'), k)
    b.color = None
    G.panel(b, k, -.105, .105, .085, .295, -.0036, G.bits(), G.bit('miniature_8'))
    for x, c, wide in ((.50, '#26262B', .17), (.72, '#C2453A', .15), (.93, '#7A1F2A', .14)):
        G.tint(b, c)
        q = w.on(x, .20, w.deck + .022, r.uniform(-5, 5)) @ R('X', -16)
        b.bevel_box(-wide / 2, wide / 2, -.010, 0, 0, wide * 1.32, G.finish('cloth'), .001, q)
        G.tint(b, '#E9E3D4'); b.box(-wide * .30, wide * .30, -.0106, -.010, wide * .88, wide * 1.10, G.finish('card'), q)
    b.color = None
    mounted(b, w.on(1.62, .46, None, -6) @ R('X', -12), 'rosewindow', .44)
    hung(b, w.on(2.18, .44, None, -16) @ R('X', -10), 'ionic', .46, 'black', .05)
    closed_card(b, w.on(1.95, .15, None, -7), .20, 14)
    G.book_stack(b, w.on(1.30, .30, None, 8), r, 3, 'modern', h=(.24, .29), d=(.18, .21))
    lectern(room, w.on(1.45, 1.45, FLOOR, -14), .62, .50, .80, 1.02)
    hung(room, w.hang('left', 1.62, 1.18), 'england', .92, 'oak', .10)
    hung(room, w.hang('back', .42, 1.20), 'antiquary', .62, 'black', .08)
    # the blue work: scraps of cut paper on a night-blue sheet
    shapes = [('#1B3654', FULL)] + [(r.choice(('#0E1E33', '#2F5A7E', '#7FA6BC', '#C9D3D2', '#17283E', '#A88A5A', '#4E7A94', '#101820')),
        [(min(.97, max(.03, x + s * math.cos(a + t))), min(.98, max(.02, z + s * .7 * math.sin(a + t))))
        for t in ((.5, 2.2, 3.7, 5.4) if i % 3 else (0, .8, 1.6, 2.4, 3.1, 3.9, 4.7, 5.5))]) for i in range(95) for x, z, s,
        a in ((r.random(), r.random(), r.uniform(.03, .11), r.uniform(0, 6.3)),)]
    cut_paper(room, w.wall('back', 1.62, .72), 1.15, 1.68, shapes, 'ebony', .012)
    for i, key in enumerate(('cathedral', 'ionic', 'moon', 'titlepage', 'survey', 'rosewindow', 'thistle', 'music', 'playbill', 'peony')):
        hung(room, w.hang('right', 1.05 + .50 * (i % 5), 1.12 + .66 * (i // 5)), key, .40, 'oak' if i // 5 else 'thin', .05)
    chair(room, w.on(2.75, 2.35, FLOOR, 140))
    room.lathe([(.10, 0), (.12, .02), (.12, .36), (.105, .37), (.105, .03), (0, .03)], M.plain('#2A2C2E', .5, name='Paper bin'), w.on(2.05, 1.9, FLOOR), seg=16)
    w.head_strip(14, 3200, 1.1)


# --------------------------------------------------------------------------
# no. 20, Colin Narbeth & Son
# --------------------------------------------------------------------------
def note_board(b, m, r, w, h, wide=.145, back='#ECE9DF'):
    """Banknotes in clear sleeves on a white board, a price slip under some. Back on y = 0."""
    G.tint(b, back); b.box(-w / 2, w / 2, -.010, 0, 0, h, G.finish('card'), m)
    high = wide * .5
    cols, rows = int((w - .01) / (wide + .004)), int((h - .01) / (high + .015))
    for i in range(cols):
        for j in range(rows):
            if r.random() < .06: continue
            k = m @ T(-w / 2 + (i + .5) * w / cols + r.uniform(-.003, .003), -.0104, .016 + j * (h - .02) / rows) @ R('Y', r.uniform(-1.2, 1.2))
            s = r.uniform(.88, 1.0)
            G.panel(b, k, -wide * s / 2, wide * s / 2, 0, high * s, -.0004, G.bits('glass'), G.bit(f'note_{r.randrange(4)}'))
            if r.random() < .55:
                G.tint(b, r.choice(('#F6F3EA', '#F3E9A8')))
                b.quad((-.016, -.0016, -.011), (.016, -.0016, -.011), (.016, -.0016, -.001), (-.016, -.0016, -.001), G.finish('card'), k)
    b.color = None


def diamond_mesh(b, m, w, z0, z1, pitch, mat):
    """Steel mesh of crossing diagonals in the plane y = 0, x from 0 to w, in a flat frame."""
    h = z1 - z0
    for i in range(1, int((w + h) / pitch)):
        s = i * pitch
        x, z, u, v = min(s, w), max(0, s - w), max(0, s - h), min(s, h)
        b.tube([(x, 0, z0 + z), (u, 0, z0 + v)], .0021, mat, m, seg=3)
        b.tube([(w - x, .004, z0 + z), (w - u, .004, z0 + v)], .0021, mat, m, seg=3)
    for e in ((0, .016, z0, z1), (w - .016, w, z0, z1), (0, w, z0, z0 + .016), (0, w, z1 - .016, z1)):
        b.box(e[0], e[1], -.004, .006, e[2], e[3], mat, m)


def worn_coin(metal):
    """Coin seen through a plastic window: half paint, half metal, so that it reads in front of a dark street."""
    tint = dict(silver='#D9D8D2', bronze='#A9703E', gold='#E3B95C')[metal]
    name = f'Coin in a holder, {metal}'
    old = bpy.data.materials.get(name)
    if old: return old
    m, g = material(name)
    c, _ = g.image(G._image('ephemera.jpg'), g.uv(), ext='EXTEND')
    g.surface(g.principled(Base_Color=g.mix(1.0, c, srgb(tint), 'MULTIPLY') * 1.5, Metallic=.35, Roughness=.36))
    return m


def coin_page(b, m, r, w, h, cell=.052):
    """White cards with a coin behind a round window, in rows."""
    G.tint(b, '#D9DCD8'); b.box(-w / 2, w / 2, -.006, 0, 0, h, G.finish('card'), m)
    cols, rows = int(w / (cell + .003)), int(h / (cell + .003))
    n = 10
    for i in range(cols):
        for j in range(rows):
            if r.random() < .05: continue
            k = m @ T(-w / 2 + (i + .5) * w / cols, -.0064, (j + .5) * h / rows)
            c = cell / 2
            G.tint(b, '#F4F2EA'); b.quad((-c, 0, -c), (c, 0, -c), (c, 0, c), (-c, 0, c), G.finish('card'), k)
            q = r.uniform(.010, .018)
            W = G.bit(f'coin_{r.randrange(4)}')
            v = [(q * math.cos(2 * math.pi * t / n), -.0012, q * math.sin(2 * math.pi * t / n)) for t in range(n)]
            b.add(v, [tuple(range(n))], worn_coin(r.choice(('silver', 'silver', 'bronze', 'gold'))), k,
                uvs=[[(W[0] + (W[2] - W[0]) * (.5 + x / q * .49), W[1] + (W[3] - W[1]) * (.5 + z / q * .49)) for x, _, z in v]])
    b.color = None


def ribbon_board(b, m, r, w, h, rows=7):
    """Medals and ribbon bars pinned in rows on an orange board."""
    b.bevel_box(-w / 2, w / 2, -.012, 0, 0, h, M.wood('Orange plywood', '#B9743A', '#96562A', .5), .003, m)
    n = int(w / .046)
    vel, disc = G.finish('velvet'), [worn_coin(q) for q in ('silver', 'bronze', 'gold')]
    for j in range(rows):
        z = (j + .5) * h / rows
        for i in range(n):
            x = -w / 2 + (i + .5) * w / n
            q = G.RIBBONS[r.randrange(len(G.RIBBONS))]
            a = .013
            for t, c in enumerate(q):
                G.tint(b, c)
                b.quad((x - a + 2 * a * t / len(q), -.0145, z), (x - a + 2 * a * (t + 1) / len(q), -.0145, z),
                    (x - a + 2 * a * (t + 1) / len(q), -.0145, z + .034), (x - a + 2 * a * t / len(q), -.0145, z + .034), vel, m)
            v = [(x + .014 * math.cos(2 * math.pi * t / 10), -.0165, z - .015 + .014 * math.sin(2 * math.pi * t / 10)) for t in range(10)]
            W = G.bit(f'coin_{r.randrange(4)}')
            b.add(v, [tuple(range(10))], r.choice(disc), m, uvs=[[(W[0] + (W[2] - W[0]) * (.5 + .49 * math.cos(2 * math.pi * t / 10)),
                W[1] + (W[3] - W[1]) * (.5 + .49 * math.sin(2 * math.pi * t / 10))) for t in range(10)]])
    b.color = None


@shop(20, 'Colin Narbeth & Son')
def narbeth(w):
    """Banknotes in sleeves, cards of coins and rows of medals packed to eye level under cold tubes."""
    b, r = w.front, w.r
    white = G.finish('white')
    # boards standing on the back of the deck
    board(b, .02, 2.44, .52, .66, w.deck + .10, white, .10)
    lift = w.deck + .10
    note_board(b, w.on(.34, .60, lift, 5) @ R('X', -6), r, .60, .86)
    coin_page(b, w.on(.93, .60, lift, 1) @ R('X', -6), r, .50, .74)
    note_board(b, w.on(1.42, .61, lift, -2) @ R('X', -6), r, .44, .92, .135, '#E4E1D4')
    ribbon_board(b, w.on(1.96, .60, lift, -5) @ R('X', -6), r, .58, .98)
    # white pyramid with small cards on its steps, a case of medals, trays, albums
    for j in range(6):
        b.bevel_box(-.20 + .032 * j, .20 - .032 * j, -.11 + .018 * j, .11 - .018 * j, j * .062, (j + 1) * .062, white, .002, w.on(.52, .30, None, 4))
        for i in range(6 - j):
            G.panel(b, w.on(.52, .30, None, 4), -.18 + .032 * j + i * .062, -.126 + .032 * j + i * .062, j * .062 + .008, j * .062 + .052, -.1115 + .018 * j,
                G.bits(), G.bit(f'tarot_{(i * 3 + j) % 10}' if (i + j) % 3 else f'miniature_{(i + j) % 16}'))
    G.medal_case(b, w.on(1.10, .36, None, 2), r, .62, .30, 2, '#1B2440')
    G.medal_case(b, w.on(1.72, .33, None, -6), r, .40, .25, 2, '#4A1420')
    G.coin_tray(b, w.on(1.36, .15, None, 3), r, 7, 3)
    coin_page(b, w.on(2.16, .20, None, -9) @ R('X', -62), r, .36, .24, .044)
    note_board(b, w.on(.20, .24, None, 12) @ R('X', -58), r, .30, .24)
    for i in range(5):
        G.tint(b, ('#1F3A2A', '#5A1E22', '#22304E', '#1F3A2A', '#2A2A2C')[i])
        b.bevel_box(-.13, .13, -.09, .09, i * .036, i * .036 + .034, G.finish('leather'), .004, w.on(2.30, .42, None, r.uniform(-6, 6)))
    b.color = None
    G.face_book(b, w.on(2.33, .36, w.deck + .182, -10), *titles('Coins'), .215, 12)
    G.face_book(b, w.on(.84, .22, None, 6), *titles('Orders'), .20, 14)
    closed_card(b, w.on(1.62, .10, None, -5), .17, 16)
    for i in range(8):
        note = w.on(.30 + i * .27, .62, 1.86 + .10 * (i in (4, 5)), r.uniform(-4, 4)) @ R('X', -5)
        G.framed_bit(b, note, f'note_{(i * 3) % 4}', .235, 'black', .012) if i % 3 else G.framed_bit(b, note, f'note_{i % 4}', .225, 'oak', .012)
    w.head_strip(24, 4400, 1.2)
    narbeth_room(w)


def narbeth_room(w):
    """Framed notes up the walls, box files, a counter with a lamp left off, folding mesh behind the side window."""
    b, r = w.room, w.r
    for i in range(14):
        G.framed_bit(b, w.hang('right', .95 + .36 * (i % 5) + r.uniform(-.03, .03), 1.18 + .42 * (i // 5) + .10 * (i % 5) * .6), f'note_{r.randrange(4)}',
            r.uniform(.26, .34), r.choice(('black', 'black', 'oak')), .022)
    for i in range(12):
        G.framed_bit(b, w.hang('left', 1.15 + .42 * (i % 4), 1.20 + .34 * (i // 4)), f'note_{r.randrange(4)}', r.uniform(.28, .36), r.choice(('black', 'oak')),
            .022)
    for x, z, key, wide in ((.10, 2.05, 'survey', .40), (.62, 2.02, 'playbill', .42), (1.14, 2.10, 'titlepage', .36), (1.66, 2.10, 'england', .40),
            (2.20, 2.06, 'moon', .36), (-.55, 2.0, 'world', .56)):
        hung(b, w.hang('back', x, z), key, wide, 'black', .02)
    for x in (.30, 1.45): bookcase(b, w.wall('back', x, FLOOR), 1.12, 1.86, .30, 5, r, 'white', 'modern', bare=0)
    for i in range(9):
        G.archive_box(b, w.on(2.10 + (i % 3) * .165, w.back - .16, FLOOR + .02 + .33 * (i // 3) + .75), r, .15, .31, .24)
    door_card(w, (.24, .17), (('SHOP CLOSED', 'ArimoB', .017, .045), ('Coins, notes and medals', 'Arimo', .0085, .085),
        ('open again 2 January', 'Arimo', .0085, .110)), .04, 1.68)
    chest(b, w.on(2.27, w.back - .02, FLOOR), .60, .36, .76, 5, 1, 'darkoak')
    b.bevel_box(-1.10, .30, 1.60, 2.05, FLOOR, 1.0, G.finish('white'), .006)
    b.quad((-1.12, 1.58, 1.004), (.32, 1.58, 1.004), (.32, 2.07, 1.004), (-1.12, 2.07, 1.004), M.plain('#1F3A2A', .8, name='Counter baize'))
    G.coin_tray(b, w.on(-.10, 1.80, 1.012), r, 6, 3, slope=0)
    p, q = Vector((.0, .10, 0)), Vector((-.29, .76, 0))
    side = T(*p) @ R('Z', math.degrees(math.atan2(q.y - p.y, q.x - p.x)))
    diamond_mesh(b, side, (q - p).length, .86, 2.66, .075, G.finish('iron'))


# --------------------------------------------------------------------------
# nos. 22 and 24, Panter & Hall
# --------------------------------------------------------------------------
@shop(22, 'Panter & Hall, east')
def panter_east(w):
    """The jug and scissors on an easel, two empty gilt frames hung as diamonds with pin lights, poinsettias, gilt pictures on dark walls."""
    b, room, r = w.front, w.room, w.r
    k = studio_easel(b, w.on(1.18, .44, None, 2), 1.76, .44, 8, 'darkoak', grip=1.145)
    cut_paper(b, k, 1.02, .70, dark_jug(), 'oak', .030)
    hung(b, k @ T(0, -.004, .752), 'valley', .66, 'gilt')
    for x, y, key, wide, frame, turn in ((.44, .34, 'lady', .32, 'white', 8), (1.74, .32, 'tulip', .27, 'gilt', -5), (2.02, .36, 'vanitas', .36, 'gilt', -12),
            (.78, .22, 'daisy', .22, 'thin', 5)):
        hung(b, w.on(x, y, None, turn) @ R('X', -12), key, wide, frame, .025 if key in ('tulip', 'daisy') else 0)
    poinsettia(b, w.on(.15, .28), r, .34)
    poinsettia(b, w.on(2.36, .40, w.deck + .30), r, .36)
    b.bevel_box(2.24, 2.48, .28, .52, w.deck, w.deck + .30, G.finish('darkoak'), .003)
    label(b, w.on(1.52, .16, None, -6) @ R('X', -22))
    closed_card(b, w.on(1.30, .12, None, 3), .20, 14)
    for x, y, z, a, turn in ((.52, .36, 2.52, .62, 3), (2.02, .34, 2.22, .52, -4)):  # empty frames
        q = T(x, y, z) @ R('Y', 45 + turn) @ T(0, 0, -a / 2)
        fw = .055
        G._rings(b, q, a, a, [(0, 0), (0, .022), (.016, .032), (.036, .020), (fw, .012), (fw, 0)], G.finish('giltwood'))
        c = [T(x, y, z) @ R('Y', 45 + turn) @ Vector((sx * (a / 2 - .03), -.030, sz * (a / 2 - .03))) for sx,
            sz in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))]
        fairy_lights(w.lit, r, c, 12, .012)
        top = max(c, key=lambda p: p.z)
        b.tube([top, (x, y, w.top)], .0009, G.finish('iron'), seg=3)
    # brown parcels of catalogues behind the easel with the end of the light string thrown over them
    for x, y, z, s, turn in ((.92, .56, 0, 1.0, 4), (1.42, .57, 0, 1.0, -7), (1.10, .57, .20, .9, -3)):
        parcel(b, w.on(x, y, w.deck + z, turn), .42 * s, .20, .20, '#7E5F3E', '#C9A24E', False)
    fairy_lights(w.lit, r, [(.70, .44, w.deck + .04), (.85, .43, w.deck + .20), (1.05, .43, w.deck + .10), (1.30, .43, w.deck + .24), (1.55, .43, w.deck + .06),
        (1.80, .22, w.deck + .02), (2.05, .20, w.deck + .02)], 24, .012)
    # the room: gilt frames on brown walls
    for y, z, key, wide in ((.88, 1.35, 'flowers', .34), (.90, 1.95, 'fruit', .44), (1.38, 1.32, 'abbey', .38), (1.42, 1.96, 'lady', .36),
            (1.92, 1.36, 'gale', .54), (1.95, 1.98, 'vanitas', .36), (2.52, 1.34, 'scholar', .40), (2.58, 1.98, 'calm', .56), (3.02, 1.60, 'gentleman', .34)):
        hung(room, w.hang('right', y, z), key, wide, 'gilt')
    for y, z, key, wide in ((1.15, 1.40, 'calm', .56), (1.18, 1.98, 'lady', .38), (1.90, 1.38, 'scholar', .44), (2.55, 1.46, 'gale', .66)):
        hung(room, w.hang('left', y, z), key, wide, 'gilt')
    for x, z, key, wide in ((-1.0, 1.36, 'moonlight', .50), (-.95, 1.92, 'fruit', .44), (-.30, 1.34, 'gentleman', .42), (.28, 1.80, 'valley', .62),
            (.26, 1.30, 'gale', .54), (.95, 1.34, 'flowers', .42), (1.50, 1.42, 'moonlight', .62), (1.52, 1.98, 'calm', .56), (2.25, 1.38, 'abbey', .50)):
        hung(room, w.hang('back', x, z), key, wide, 'gilt')
        label(room, w.wall('back', x + wide * .66, z), .07)
    table(room, w.on(.40, 2.0, FLOOR), 1.30, .60, .76, 'darkoak')
    G.table_lamp(w.lit, w.on(.05, 2.05, FLOOR + .76), 'drum', .50)
    G.book_stack(room, w.on(.62, 1.95, FLOOR + .76), r, 5, 'modern')
    gallery_rail(w, .2, 2.3, 1.75, 2.98, ((2.7, 1.4, 1.7), (.3, 3.3, 1.6), (1.0, 3.3, 1.6), (2.7, 2.2, 1.7), (1.5, 3.3, 1.6)))
    w.light('pin lights', (1.25, .14, 1.45), 2.6, 2500, size=.30)
    w.head_strip(32, 2900, 1.3)


@shop(24, 'Panter & Hall, west')
def panter_west(w):
    """The silver teapot on a tall easel, a dark picture left, a gilt sketch right, bright walls hung to the ceiling."""
    b, room, r = w.front, w.room, w.r
    k = studio_easel(b, w.on(1.24, .46, None, -1), 1.86, .16, 7, 'pine', .34, .99)
    hung(b, k, (canvas('Silver teapot, oil on canvas', 600, 435, silver_teapot), 600 / 435), 1.12, 'white')
    label(b, w.on(1.22, .20, None, 3) @ R('X', -20), .10)
    q = w.on(.36, .34, None, 9) @ R('X', -11)
    hung(b, q, 'nocturne', .62, 'black', .012, .52)
    G._rings(b, q, .70, .60, [(0, 0), (0, .05), (.03, .055), (.05, .02)], G.finish('ebony'))
    G.framed(b, w.on(2.12, .36, None, -13), G.picture('antiquary'), .42, style='gilt', mount=.02, stand='lean', lean=12)
    G.tint(b, '#EDEAE0')
    for i in range(8):
        b.box(-.105, .105, -.075, .075, i * .004, i * .004 + .0036, G.finish('card'), w.on(1.72, .16, None, r.uniform(-8, 8)))
    b.color = None
    closed_card(b, w.on(.80, .15, None, 5), .20, 14)
    G.ticket(b, w.on(1.98, .15, None, -7), 2, .07)
    # the room: easel with the red peony, a round gold picture, frames to the ceiling, spots on a black rail
    for x, y, key, wide, turn in ((.92, 1.45, 'peony', .66, 6), (2.0, 1.75, 'flowers', .54, -8)):
        hung(room, studio_easel(room, w.on(x, y, FLOOR, turn), 2.05, 1.22, 8, 'pine'), key, wide, 'thin')
    for y, z, key, wide, frame in ((.72, 1.30, 'thistle', .46, 'thin'), (1.22, 1.62, 'gentleman', .34, 'gilt'), (1.25, 1.08, 'fruit', .40, 'black'),
            (1.72, 1.80, 'peony', .36, 'black'), (1.74, 1.16, 'abbey', .38, 'gilt'), (2.30, 1.52, 'tulip', .48, 'thin'), (2.85, 1.18, 'scholar', .40, 'gilt'),
            (2.86, 1.86, 'moonlight', .52, 'black')):
        hung(room, w.hang('left', y, z), key, wide, frame)
    for x, z, key, wide, frame in ((.28, 1.20, 'lady', .42, 'gilt'), (.30, 1.92, 'calm', .52, 'gilt'), (1.42, 1.46, 'racehorse', .78, 'gilt'),
            (1.45, .95, 'gale', .52, 'black'), (2.72, 2.05, 'fruit', .50, 'gilt'), (3.25, 1.50, 'flowers', .46, 'black')):
        hung(room, w.hang('back', x, z), key, wide, frame)
        label(room, w.wall('back', x + wide * .66, z), .07)
    q = w.wall('back', 2.42, 1.36)
    G._rings(room, q @ T(0, 0, -.36), .72, .72, [(0, 0), (0, .02), (.02, .02), (.02, .004)], G.finish('ebony'))
    room.lathe([(.32, .010), (0, .012)], M.gold('Moon gold leaf', rough=.30, col='#D9B25A'), q @ R('X', 90), seg=40, cap=False)
    G.tint(room, '#1A1A1E')
    room.poly([(-.34, -.006, -.34), (.34, -.006, -.34), (.34, -.006, .34), (-.34, -.006, .34)], G.finish('card'), q)
    room.color = None
    for y, z, key, wide in ((1.30, 1.40, 'vanitas', .42), (1.85, 1.10, 'survey', .40), (1.88, 1.74, 'gentleman', .38), (2.45, 1.35, 'nocturne', .72),
            (2.50, 1.95, 'valley', .56)):
        hung(room, w.hang('right', y, z), key, wide, 'black')
    table(room, w.on(2.9, 2.55, FLOOR), .95, .60, .76, 'pine')
    G.tray(room, w.on(2.85, 2.50, FLOOR + .76), .40, .28, 'oval', 'silver', False)
    glass = G.finish('dome')
    for i in range(5):
        room.lathe([(.028, 0), (.004, .006), (.0035, .075), (.026, .110), (.030, .145), (.024, .175)], glass,
            w.on(2.74 + (i % 3) * .085, 2.45 + (i // 3) * .09, FLOOR + .768), seg=12, cap=False)
    stool(room, w.on(.62, 2.35, FLOOR))
    turned_away(room, w.on(3.05, 1.75, FLOOR, -40) @ R('X', -10), .90, .72)
    flex(room, ((2.50, 1.35, 2.95), (2.62, 1.33, 2.86), (2.66, 1.30, 3.05), (2.58, 1.34, 3.30), (2.60, 1.36, w.top)))
    gallery_rail(w, .3, 2.5, 1.35, 2.96, ((.0, 1.2, 1.7), (.9, 1.5, 1.6), (2.0, 1.8, 1.6), (3.6, 1.6, 1.6)))
    gallery_rail(w, .3, 2.5, 2.35, 2.96, ((.0, 2.4, 1.6), (.8, 3.3, 1.7), (1.5, 3.3, 1.7), (2.4, 3.3, 1.5), (3.6, 2.3, 1.6)))
    w.head_strip(34, 3000, 1.3)


# --------------------------------------------------------------------------
def dress(numbers):
    """Dress some of the shops."""
    coll('INTERIORS')
    for no in numbers:
        name, fn = SHOPS[no]
        w = Window(no, name)
        fn(w)
        w.close()
    signs.Face.forget()


def build():
    dress(SHOPS)
