"""The storeys above the shops: glazed brick, terracotta quoins, sashes in
stone frames, spandrels, cornice, attic, dormers, gables, chimneys and pipes.

The two blocks are different buildings and nothing lines up across the court:
the north floors sit half a metre higher, only the north has gables, dormers
and downpipes, only the south has red string bands and window bays that stand
proud of the wall. Heights and widths follow the facade survey.
"""
import math

from . import layout as L
from . import mats as M
from .core import Mesh, R, S, T, bezier, coll, instance, kelvin, rng, srgb
from .nodes import V, material
from .shopfront import collar, mould

QUOIN, REVEAL = .23, .125
STOREYS = {
    'S': dict(floors=[dict(sill=4.31, head=6.46), dict(sill=7.64, head=9.74), dict(sill=10.91, head=12.93)], cornice=(13.25, 13.77), base=3.99, proud=.11, bands=(5.83, 9.10)),
    'N': dict(floors=[dict(sill=5.09, head=6.99), dict(sill=8.21, head=10.21), dict(sill=11.39, head=13.45)], cornice=(13.70, 14.15), base=4.56, proud=.012, bands=()),
}
RIDGE = 20.0


def _group(no, off, lw, mulls):
    b = L.BAY[no]
    return dict(no=no, x=b['cx'] + off, lw=lw, mulls=mulls, n=len(mulls) + 1, w=lw * (len(mulls) + 1) + sum(mulls))


def groups(side):
    """Window groups of one side, east to west. `off` is measured from the
    centre of the shop below; the four-light groups straddle a pier."""
    if side == 'N':
        wide = {22, 20, 14, 12, 6, 4}
        return [_group(no, 0.0, .90 if no in wide else .77, [.19]) for no in range(2, 25, 2)]
    two, three, four = (.75, [.19]), (.67, [.225, .225]), (.65, [.19, .56, .19])
    rows = [(1, -.52, two), (3, .38, three), (5, .27, two), (7, -.38, two), (9, -.45, three), (11, .28, two), (13, -.54, two), (15, .02, two), (17, .05, two), (19, 1.64, two), (21, 2.76, four), (23, 1.67, four), (25, -.02, two), (27, -.16, two)]
    return [_group(no, off, *k) for no, off, k in rows]


def lights(g, sign=1):
    """Left edges of the lights of a group, in the local frame of its wall."""
    x = sign * g['x'] - g['w'] / 2; out = []
    for i in range(g['n']):
        out.append(x)
        x += g['lw'] + (g['mulls'][::sign][i] if i < g['n'] - 1 else 0)
    return out


# --------------------------------------------------------------------------
# sash windows (instanced)
# --------------------------------------------------------------------------
def sash_mesh(w, h, name):
    """Box sash with moulded meeting rail and horns. Origin bottom centre,
    faces -Y; glass included."""
    b = Mesh(name)
    wh = M.paint('#D8D5CA', name='Sash paint, old white', rough=.36, beads=.3, wear=.8)
    gl = M.old_glass()
    x0, x1 = -w / 2, w / 2
    f = .058
    for a in ((x0, x0 + f, 0, h), (x1 - f, x1, 0, h), (x0 + f, x1 - f, h - f, h)):
        b.bevel_box(a[0], a[1], .0, .12, a[2], a[3], wh, .005)
    b.bevel_box(x0, x1, -.035, .12, -.02, .055, wh, .008)
    mid = h * .50; s = .046
    a0, a1 = x0 + f, x1 - f
    for y, za, zb in ((.028, mid - .02, h - f), (.068, .055, mid + .025)):
        for q in ((a0, a0 + s, za, zb), (a1 - s, a1, za, zb), (a0 + s, a1 - s, za, za + s * (1.0 if y < .05 else 1.6)), (a0 + s, a1 - s, zb - s, zb)):
            b.bevel_box(q[0], q[1], y - .018, y + .018, q[2], q[3], wh, .004)
        b.quad((a0 + s, y, za + s), (a1 - s, y, za + s), (a1 - s, y, zb - s), (a0 + s, y, zb - s), gl)
    for x in (a0 + s * .5, a1 - s * .5):                       # sash horns
        b.lathe([(.010, 0), (.014, -.02), (.006, -.055)][::-1], wh, T(x, .028, mid - .02), seg=6)
    return b.to_mesh(auto_smooth=35)


TONES = {'lit warm': (2550, 1.15), 'lit amber': (2250, .85), 'lit pale': (3100, .95), 'lit dim': (2400, .42)}
PAPERS = ('#E9D9B8', '#C9CDAE', '#D9BBA2', '#BFC8C8', '#E3CDA0')


def room_light(kind, paper):
    """Papered wall of a room with one lamp on: bright near the lamp, dusk in the corners.
    The UV map is the distance from the lamp in metres."""
    temp, st = TONES[kind]

    def build(nm):
        m, g = material(nm)
        uv = g.uv(); fall = 1.0 / (1.0 + (uv.x * uv.x + uv.y * uv.y) * 2.6)
        stripe = .86 + .14 * (uv.x * 52.0).sin().smooth(-.2, .2)
        k, p = kelvin(temp), srgb(paper)[:3]; col = tuple(a_ * b_ for a_, b_ in zip(k, p)) + (1,)
        g.surface(g.emission(col, (.055 + fall) * stripe * st * 1.5))
        return m
    return M._get(f'Room light, {kind}, {paper}', build)


def upstairs(b, q0, x0, x1, sill, head, y0, kind, key):
    """One lived-in room behind all the lights of a window group, so every window shows another part of it."""
    r = rng('room', *key); paper = r.choice(PAPERS); wall = room_light(kind, paper); d = r.uniform(1.7, 2.6)
    a, c, lo, hi, y1 = x0 - r.uniform(.2, .9), x1 + r.uniform(.2, .9), sill - .62, head + .34, y0 + d
    lx, ly, style = r.uniform(x0 + .15, x1 - .15), y0 + r.uniform(.55, d - .45), r.choice(('table', 'table', 'standard', 'pendant')); lz = {'table': sill + r.uniform(.22, .42), 'standard': sill + .78, 'pendant': head - .32}[style]
    for ps, uv in ((((a, y1, lo), (c, y1, lo), (c, y1, hi), (a, y1, hi)), lambda q: (q[0] - lx, q[2] - lz)),
                   (((a, y0, lo), (a, y1, lo), (a, y1, hi), (a, y0, hi)), lambda q: (q[1] - ly + .4 * (lx - a), q[2] - lz)),
                   (((c, y1, lo), (c, y0, lo), (c, y0, hi), (c, y1, hi)), lambda q: (q[1] - ly + .4 * (c - lx), q[2] - lz)),
                   (((a, y1, hi), (c, y1, hi), (c, y0, hi), (a, y0, hi)), lambda q: (q[0] - lx, q[1] - ly + .4 * (hi - lz)))):
        b.add(list(ps), [(0, 1, 2, 3)], wall, q0, uvs=[[uv(q) for q in ps]])
    b.quad((a, y0, lo), (c, y0, lo), (c, y1, lo), (a, y1, lo), M.plain('#2A1C12', .7, name='Room floor, dark'), q0)
    shade = M.glow('Lampshade upstairs', temp=2450, strength=5.0, sample=False); wd = M.plain('#3B2616', .35, name='Furniture, old brown', var=.3)
    if style == 'pendant':
        b.sphere((lx, ly, lz), .13, M.glow('Paper globe upstairs', temp=2600, strength=3.4, sample=False), q0, seg=20, rings=12); b.box(lx - .004, lx + .004, ly - .004, ly + .004, lz + .12, hi, wd, q0)
    else:
        b.lathe([(.125, -.09), (.080, .09)], shade, q0 @ T(lx, ly, lz), seg=20, cap=False); b.lathe([(.012, lo - lz if style == 'standard' else -.34), (.010, -.06)], M.gold('Brass, tarnished', rough=.45, col='#8C7440'), q0 @ T(lx, ly, lz), seg=8)
        if style == 'table': b.bevel_box(lx - .30, lx + .30, ly - .22, ly + .22, lz - .38, lz - .34, wd, .01, q0)
    n = r.randint(1, 3)
    for i in range(n):                                             # pictures in thin gilt frames, never level
        px, pz, w, h = r.uniform(a + .3, c - .3), r.uniform(sill + .75, head - .25), r.uniform(.22, .42), r.uniform(.20, .36); q = q0 @ T(px, y1 - .02, pz) @ R('Y', r.uniform(-1.5, 1.5))
        b.bevel_box(-w / 2, w / 2, -.02, .0, -h / 2, h / 2, M.gold('Frame gilding, rubbed', rough=.46, col='#94794A'), .008, q); b.box(-w / 2 + .03, w / 2 - .03, -.024, -.019, -h / 2 + .03, h / 2 - .03, M.plain(r.choice(('#5B6B62', '#7A6248', '#46525E', '#8A7A5C')), .5, name='Picture upstairs'), q)
    if r.random() < .75:                                           # bookcase, half full
        bx, bw = r.choice((a + .45, c - .45)), .78; b.box(bx - bw / 2, bx + bw / 2, y1 - .26, y1 - .01, lo, sill + 1.05, wd, q0)
        for k in range(5):
            x = bx - bw / 2 + .04; z = sill - .42 + k * .29
            while x < bx + bw / 2 - .08:
                t, hh = r.uniform(.018, .045), r.uniform(.17, .23)
                if r.random() < .9: b.box(x, x + t, y1 - .285, y1 - .20, z, z + hh, M.plain(r.choice(('#7A2E22', '#2F4A3E', '#B08D4F', '#28344E', '#CDBF9F', '#5C3A5A')), .6, name='Spine upstairs'), q0)
                x += t + .003
    if r.random() < .7:                                            # the round back of an armchair
        ax, ay = r.uniform(x0, x1), y0 + r.uniform(.5, 1.0); v = [(ax + .34 * math.cos(math.pi * i / 14), ay, sill - .12 + .42 * math.sin(math.pi * i / 14) ** .7) for i in range(15)]
        b.add([(px, ay - .05, pz) for px, _, pz in v] + [(px, ay + .09, pz) for px, _, pz in v], [tuple(range(14, -1, -1)), tuple(range(15, 30))] + [(i, i + 1, 16 + i, 15 + i) for i in range(14)], M.plain('#6E4A2E', .8, name='Armchair, brown', var=.25), q0)


def back_mesh(w, h, kind, name, r):
    """What shows behind the glass: dark room, blind, curtains or a lit room."""
    b = Mesh(name)
    x0, x1 = -w / 2 + .05, w / 2 - .05
    dark = M.plain('#14120F', .9, name='Unlit room')
    if kind.startswith('lit'):
        pull = r.uniform(.10, .30)
        for sx in (-1, 1):                                       # drawn-back curtains
            c = M.plain('#7A4B33', .9, name='Curtain, lined', var=.3)
            pts = [(sx * (w / 2 - .02 - (pull if sx < 0 else .38 - pull) * w * i / 7), .16 + .025 * (i % 2)) for i in range(8)]
            v = [(px, py, .06) for px, py in pts] + [(px * 1.0, py, h - .04) for px, py in pts]
            b.add(v, [(i, i + 1, 9 + i, 8 + i) for i in range(7)], c, smooth=True)
    else:
        b.quad((x0, .62, 0), (x1, .62, 0), (x1, .62, h), (x0, .62, h), dark)
        for x in (x0, x1): b.quad((x, .12, 0), (x, .62, 0), (x, .62, h), (x, .12, h), dark)
    if kind in ('venetian', 'lit pale'):
        sl = M.plain('#C9C3B2', .5, name='Venetian slats')
        n = int(h / .048); lo = r.choice([0, 0, .35]) * h
        for i in range(n):
            z = .05 + i * .048
            if z < lo or z > h - .05: continue
            b.add([(x0, .125, z), (x1, .125, z), (x1, .155, z + .030), (x0, .155, z + .030)], [(0, 1, 2, 3)], sl)
    elif kind == 'blind':
        z = h * r.uniform(.25, .7)
        b.quad((x0, .135, z), (x1, .135, z), (x1, .135, h), (x0, .135, h), M.plain('#B9AE93', .85, name='Roller blind'))
        b.box(x0, x1, .125, .145, z - .012, z + .012, M.plain('#B9AE93', .85, name='Roller blind'))
    elif kind == 'net':
        c = M.plain('#8F897A', .9, name='Net curtain')
        pts = [(x0 + (x1 - x0) * i / 26, .14 + .012 * math.sin(i * 1.7)) for i in range(27)]
        b.add([(px, py, .03) for px, py in pts] + [(px, py, h - .03) for px, py in pts], [(i, i + 1, 28 + i, 27 + i) for i in range(26)], c, smooth=True)
    return b.to_mesh(auto_smooth=None)


KINDS = ['venetian', 'venetian', 'blind', 'net', 'dark', 'dark', 'dark', 'net']
# Christmas night: a handful of flats with someone in. (side, group index from the east, floor)
LIT = {('S', 1, 0): 'lit warm', ('S', 3, 1): 'lit warm', ('S', 8, 0): 'lit amber', ('S', 11, 2): 'lit warm', ('S', 6, 2): 'lit dim', ('N', 1, 2): 'lit warm', ('N', 5, 1): 'lit amber',
       ('N', 9, 0): 'lit warm', ('N', 3, 1): 'lit warm', ('N', 3, 2): 'lit amber', ('S', 1, 2): 'lit pale', ('S', 12, 1): 'lit warm'}


class Sashes:
    def __init__(self):
        self.s = {}; self.b = {}

    def put(self, m, w, h, kind, key):
        k = (round(w, 3), round(h, 3))
        if k not in self.s: self.s[k] = sash_mesh(w, h, f'Sash {k[0]:.2f}x{k[1]:.2f}')
        r = rng('back', *key); v = r.randint(0, 2)
        kb = (*k, kind, v)
        if kb not in self.b: self.b[kb] = back_mesh(w, h, kind, f'Behind sash, {kind} {k[1]:.2f} {v}', rng('bk', *kb))
        instance(self.s[k], 'UPPER WINDOWS', matrix=m); instance(self.b[kb], 'UPPER WINDOWS', matrix=m)


# --------------------------------------------------------------------------
# central blocks
# --------------------------------------------------------------------------
def block(side):
    x0, x1 = L.N_BLOCK if side == 'N' else L.S_BLOCK
    H = STOREYS[side]; FL, CO, PR = H['floors'], H['cornice'], H['proud']
    white = M.glazed_brick('Glazed brick, north', base='#E0DAC8', bond='english') if side == 'N' else M.glazed_brick('Glazed brick, south', base='#D8CCA8', bond='flemish')
    org = M.red_brick('Quoin brick, north', a='#A9826A', b='#B99A82', c_='#8F6C56') if side == 'N' else M.red_brick('Quoin brick, south', a='#B97C52', b='#C3946F', c_='#9C623F')
    st = M.stone('Buff stone dressings', '#C3AC88', '#6E5B3E', .6); grey = M.stone('Sill stone', '#8F8574', '#4E4437', .62)
    dark = M.stone('Main cornice stone', '#6B5A48', '#3A3027', .6); pale = M.stone('Cornice fillet', '#C9BDA4', '#8C7E66', .6); gut = M.iron('Gutter iron', col='#14161A', rough=.36)
    b = Mesh(f'Upper facade {side}'); flats = Mesh(f'Rooms upstairs {side}'); sash = Sashes(); sg = 1 if side == 'N' else -1
    m = L.side_matrix(side, 0, L.WALL)                              # facing the wall: x runs left to right
    a0, a1 = sorted((sg * x0, sg * x1))
    G = sorted(groups(side), key=lambda g: sg * g['x'])
    span = lambda g: (sg * g['x'] - g['w'] / 2 - QUOIN, sg * g['x'] + g['w'] / 2 + QUOIN)
    edges = [span(g) for g in G]; order = {g['no']: i for i, g in enumerate(groups(side))}
    zb = H['base']
    cuts = [a0] + [q for e in edges for q in e] + [a1]
    for k in range(0, len(cuts), 2):                                 # glazed-brick piers
        p, q = cuts[k], cuts[k + 1]
        if q - p < .02: continue
        b.quad((p, 0, zb), (q, 0, zb), (q, 0, CO[0]), (p, 0, CO[0]), white, m)
        for z in H['bands']: b.box(p, q, -.004, .02, z, z + .151, org, m)
    q0 = m @ T(0, -PR, 0); back = PR + REVEAL + .02
    for g, (e0, e1) in zip(G, edges):
        gi = order[g['no']]; xs = lights(g, sg)
        for fi, fl in enumerate(FL):
            sill, head = fl['sill'], fl['head']; top = CO[0] if fi == 2 else FL[fi + 1]['sill']
            low = zb if fi == 0 else sill - .14
            for qa, qb in ((e0, e0 + QUOIN), (e1 - QUOIN, e1)): b.box(qa, qb, 0, back, low, head + (.22 if fi < 2 else .0), org, q0)
            _sill(b, q0, e0 - .05, e1 + .05, sill, back, grey if fi == 0 else st)
            if fi == 0: b.box(e0, e1, .003, back, zb, sill - .14, org, q0)
            _frame(b, q0, xs, g, sill, head, back, st, org, sg)
            b.bevel_box(e0 + (QUOIN - .001 if fi < 2 else 0), e1 - (QUOIN - .001 if fi < 2 else 0), -.003, back + .02, head, head + .22, st, .012, q0)
            if LIT.get((side, gi, fi)): upstairs(flats, q0, xs[0], xs[-1] + g['lw'], sill, head, back + .02, LIT[(side, gi, fi)], (side, gi, fi))
            for k, xa in enumerate(xs):
                kind = LIT.get((side, gi, fi)) or rng('kind', side, gi, fi).choice(KINDS)
                if kind.startswith('lit') and g['n'] > 2 and k == 2: kind = 'net'
                sash.put(q0 @ T(xa + g['lw'] / 2, back - .055, sill), g['lw'] - .024, head - sill, kind, (side, gi, fi, k))
                if kind.startswith('lit'):                               # mastic round the frame, or lamplight leaks past it
                    for xs_ in (xa, xa + g['lw']): b.box(xs_ - .016, xs_ + .016, back - .046, back - .008, sill, head, st, q0)
            if fi == 2: continue
            hz = head + .22                                          # hood, then the spandrel with sunk panels
            mould(b, [(0, hz), (-.020, hz + .008), (-.020, hz + .022), (-.042, hz + .042), (-.042, hz + .058), (0, hz + .070)], e0 - .04, e1 + .04, st, q0, back=.10)
            za, zc = hz + .070, top - .14; b.box(e0, e1, .0, back, za, zc, org, q0)
            pw = (e1 - e0 - .12 * (g['n'] + 1)) / g['n']; p0, p1 = za + .16, zc - .13
            for k in range(g['n']):
                pa = e0 + .12 + k * (pw + .12)
                b.quad((pa, -.0015, p0), (pa + pw, -.0015, p0), (pa + pw, -.0015, p1), (pa, -.0015, p1), white, q0)
                for r_ in ((pa, pa + pw, p0 - .018, p0), (pa, pa + pw, p1, p1 + .018), (pa - .018, pa, p0 - .018, p1 + .018), (pa + pw, pa + pw + .018, p0 - .018, p1 + .018)):
                    b.box(r_[0], r_[1], -.010, .004, r_[2], r_[3], st, q0)
    # main cornice: dark cove, one pale fillet, cast-iron gutter
    c0, c1 = CO; k = c1 - c0; p = .28 if side == 'N' else .31
    mould(b, [(0, c0), (-.03, c0 + .01), (-.03, c0 + .16 * k), (-.07, c0 + .26 * k), (-.13, c0 + .40 * k)], a0, a1, dark, m, back=.14)
    mould(b, [(-.13, c0 + .40 * k), (-p + .09, c0 + .44 * k), (-p + .09, c0 + .60 * k), (-p + .10, c0 + .64 * k)], a0, a1, pale, m, back=.14)
    mould(b, [(-p + .10, c0 + .62 * k), (-p + .05, c0 + .66 * k), (-p + .015, c0 + .76 * k), (-p, c0 + .90 * k), (-p, c1), (-p + .03, c1 + .005), (.30, c1 + .02)], a0, a1, gut, m, back=.34)
    b.to_object('UPPER FACADES'); flats.to_object('UPPER WINDOWS')
    r = Mesh(f'Roof and attic {side}')
    (_attic_north if side == 'N' else _attic_south)(r, m, a0, a1, G, edges, sg, sash, white, st, org, gut)
    pipes(r, side, m, a0, a1, edges)
    r.to_object('UPPER FACADES')


def _sill(b, q0, x0, x1, z, back, mat):
    mould(b, [(0, z - .14), (-.028, z - .128), (-.028, z - .100), (-.056, z - .070), (-.075, z - .058), (-.075, z - .022), (-.008, z + .004)], x0, x1, mat, q0, back=back)


def _frame(b, q0, xs, g, z0, z1, back, st, quoin, sg):
    """Stone mullions and reveals between the quoins of one group."""
    for i, xa in enumerate(xs[:-1]):
        a, c = xa + g['lw'], xs[i + 1]
        if c - a > .4:                                               # the brick pier inside a four-light group
            b.box(a, c, .0, back, z0, z1, quoin, q0)
            for e in (a, c): b.box(e - .012, e + .012, .01, back, z0, z1, st, q0)
        else: b.bevel_box(a, c, .002, back + .02, z0, z1, st, .018, q0)
    for xe in (xs[0], xs[-1] + g['lw']): b.box(xe - .012, xe + .012, .01, back, z0, z1, st, q0)


# --------------------------------------------------------------------------
# roofs
# --------------------------------------------------------------------------
def _stack(b, m, x, y, w, d, z0, z1, brick, face, pots, r, string=None):
    """Chimney stack with a string band, moulded cap and clay pots."""
    b.box(x - w / 2, x + w / 2, y, y + d, z0, z1 - .30, brick, m)
    if face is not None: b.box(x - w / 2, x + w / 2, y - .012, y, z0, z1 - .30, face, m)
    if string: collar(b, x - w / 2, x + w / 2, y, y + d, [(.0, string), (.05, string + .03), (.05, string + .10), (0, string + .13)], brick, m)
    collar(b, x - w / 2, x + w / 2, y, y + d, [(0, z1 - .34), (.04, z1 - .30), (.04, z1 - .24), (.09, z1 - .18), (.09, z1 - .08), (.05, z1 - .05), (.05, z1)], face or brick, m)
    n = max(3, int(w / .30))
    for i in range(n):
        for j in (0, 1):
            if r.random() < .12: continue
            b.lathe([(.115, 0), (.105, .06), (.088, .30), (.108, .33), (.108, .39), (.082, .39)], pots, m @ T(x - w / 2 + .17 + i * (w - .34) / (n - 1), y + d * (.3 + .4 * j), z1) @ R('Y', r.uniform(-2, 2)), seg=12)


def _slates(b, m, a0, a1, y0, z0, yr, zr, slate, brick):
    b.quad((a0, y0, z0), (a1, y0, z0), (a1, yr, zr), (a0, yr, zr), slate, m)
    b.quad((a0, yr, zr), (a1, yr, zr), (a1, 9.4, zr - 3.2), (a0, 9.4, zr - 3.2), slate, m)
    b.quad((a0, 9.4, zr - 3.2), (a0, 9.4, 0), (a1, 9.4, 0), (a1, 9.4, zr - 3.2), brick, m)
    for x, f in ((a0, (4, 3, 2, 1, 0)), (a1, (0, 1, 2, 3, 4))):
        b.add([(x, 0, 3.9), (x, 9.4, 3.9), (x, 9.4, zr - 3.2), (x, yr, zr), (x, y0, z0)], [f], brick, m)


def _attic_north(b, m, a0, a1, G, edges, sg, sash, white, st, org, gut):
    red = M.wall_brick('Attic brick, north'); stock = M.stock_brick('Stock brick, chimneys'); slate = M.stone('Welsh slate', '#3F444B', '#26292E', .4, 1.5)
    pots = M.red_brick('Chimney pot clay', a='#B98873', b='#C99A8C', c_='#9A6A58', gloss=.6); pale = M.stone('Gable stone', '#D9CDB4', '#8D8068', .6)
    r = rng('attic north'); z0 = 14.0
    b.quad((a0, .34, z0), (a1, .34, z0), (a1, .34, 16.45), (a0, .34, 16.45), red, m)
    mould(b, [(.34, 16.40), (.20, 16.46), (.20, 16.56), (.12, 16.64), (.12, 16.76), (.18, 16.80)], a0, a1, gut, m, back=.7)
    _slates(b, m, a0, a1, .30, 16.78, 3.6, RIDGE, slate, stock)
    gabled = {18, 16, 10, 8}
    for g, (e0, e1) in zip(G, edges):
        if g['no'] in gabled: continue
        two = g['no'] in (22, 14, 6); w = .95 if two else .62; c = (e0 + e1) / 2; xs = [c - w + .06, c + .06] if two else [c - .40]; lw = w - .12 if two else .80
        for xa, xb in [(c - w - .16, xs[0])] + ([(xs[0] + lw, xs[1])] if two else []) + [(xs[-1] + lw, c + w + .16)]: b.box(xa, xb, -.01, .5, z0, 16.32, pale, m)
        b.box(c - w - .16, c + w + .16, -.01, .5, z0, 14.42, pale, m)
        for xa in xs: sash.put(m @ T(xa + lw / 2, .10, 14.42), lw - .02, 1.88, r.choice(['dark', 'net', 'venetian']), ('attic', g['no'], round(xa, 2)))
        collar(b, c - w - .16, c + w + .16, -.01, 1.6, [(0, 16.30), (.05, 16.36), (.05, 16.52), (.10, 16.58), (.13, 16.66), (.13, 16.76)], pale, m)
        t = [(c - w - .28, 16.76), (c + w + .28, 16.76), (c + .05, 17.92), (c, 18.02), (c - .05, 17.92)]
        b.add([(x, -.04, z) for x, z in t] + [(x, .34, z) for x, z in t], [tuple(range(5)), tuple(range(9, 4, -1))] + [(i, 5 + i, 5 + (i + 1) % 5, (i + 1) % 5) for i in range(5)], pale, m)
        b.add([(c - w - .16, .3, 14.0), (c - w - .16, 2.2, 16.7), (c - w - .16, .3, 16.7), (c + w + .16, .3, 14.0), (c + w + .16, 2.2, 16.7), (c + w + .16, .3, 16.7)], [(0, 1, 2), (3, 5, 4)], red, m)
        b.quad((c - w - .28, .3, 16.78), (c, .3, 17.98), (c, 2.4, 18.9), (c - w - .28, 1.6, 18.0), slate, m); b.quad((c, .3, 17.98), (c + w + .28, .3, 16.78), (c + w + .28, 1.6, 18.0), (c, 2.4, 18.9), slate, m)
    by = {g['no']: e for g, e in zip(G, edges)}
    for l, rr in ((18, 16), (10, 8)):                                # the two big stone gables
        x0, x1 = by[l][0] - .10, by[rr][1] + .10; c = (x0 + x1) / 2; h = (x1 - x0) / 2
        wins = [(by[l][0] + QUOIN + .15, 1.0), (by[rr][1] - QUOIN - 1.15, 1.0)]
        cuts = [x0, wins[0][0], wins[0][0] + 1.0, wins[1][0], wins[1][0] + 1.0, x1]
        for i in (0, 2, 4): b.box(cuts[i], cuts[i + 1], -.03, .9, z0, 16.6, pale, m)
        for xa, lw in wins:
            b.box(xa, xa + lw, -.03, .9, z0, 14.45, pale, m); sash.put(m @ T(xa + lw / 2, .10, 14.45), lw - .03, 2.12, r.choice(['dark', 'net']), ('gable', l, round(xa, 2)))
        collar(b, x0, x1, -.03, .9, [(0, 16.55), (.06, 16.62), (.06, 16.72), (.12, 16.80), (.12, 16.90)], pale, m)
        pts = [(x0, 16.9), (x1, 16.9), (x1, 17.35), (c + h * .78, 17.55), (c + h * .62, 18.2), (c + h * .56, 19.42), (c - h * .56, 19.42), (c - h * .62, 18.2), (c - h * .78, 17.55), (x0, 17.35)]
        n = len(pts)
        b.add([(x, -.03, z) for x, z in pts] + [(x, .8, z) for x, z in pts], [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)], pale, m)
        collar(b, c - h * .56, c + h * .56, -.03, .8, [(0, 19.36), (.07, 19.42), (.07, 19.50), (.14, 19.58), (.14, 19.68)], pale, m)
        for k in (-1, 1):                                            # broken curved pediment on the blank centre
            arcp = [(c + k * (.95 - .72 * math.sin(math.radians(t))), 17.05 + .62 * math.sin(math.radians(t)) ** .8 + .10) for t in range(0, 91, 9)]
            b.tube([(x, -.07, z) for x, z in arcp], .055, pale, m, seg=8)
        b.box(c - 1.0, c + 1.0, -.085, 0, 17.02, 17.14, pale, m); b.box(c - .32, c + .32, -.06, 0, 17.2, 18.1, pale, m); b.sphere((c, -.05, 18.22), .13, pale, m, seg=16, rings=10)
        _stack(b, m, c, 1.1, 1.5, 1.2, 16.5, 20.8, stock, None, pots, r, string=19.9)


def _attic_south(b, m, a0, a1, G, edges, sg, sash, white, st, org, gut):
    stock = M.stock_brick('Stock brick, chimneys'); slate = M.stone('Welsh slate', '#3F444B', '#26292E', .4, 1.5); pots = M.red_brick('Chimney pot clay', a='#B98873', b='#C99A8C', c_='#9A6A58', gloss=.6)
    r = rng('attic south'); z0 = 13.75; back = .11 + REVEAL
    b.quad((a0, .06, z0), (a1, .06, z0), (a1, .06, 15.80), (a0, .06, 15.80), white, m)
    mould(b, [(.06, 15.74), (-.10, 15.78), (-.18, 15.84), (-.24, 15.90), (-.24, 15.97), (-.10, 16.0)], a0, a1, gut, m, back=.5)
    _slates(b, m, a0, a1, .15, 15.98, 5.4, RIDGE, slate, stock)
    for g, (e0, e1) in zip(G, edges):
        xs = lights(g, sg); q0 = m @ T(0, -.02, 0)
        for qa, qb in ((e0 + .04, xs[0]), (xs[-1] + g['lw'], e1 - .04)): b.box(qa, qb, 0, .9, z0, 16.10, st, q0)
        _frame(b, q0, xs, g, 14.05, 16.07, .14, st, org, sg)
        b.box(e0 + .04, e1 - .04, .0, .5, z0, 14.05, st, q0); b.box(xs[0], xs[-1] + g['lw'], .0, .14, 15.33, 15.45, st, q0)
        for xa in xs:
            k = r.choice(['dark', 'dark', 'net', 'venetian'])
            sash.put(q0 @ T(xa + g['lw'] / 2, .10, 14.05), g['lw'] - .024, 1.28, k, ('attic', g['no'], round(xa, 2))); sash.put(q0 @ T(xa + g['lw'] / 2, .10, 15.45), g['lw'] - .024, .62, 'dark', ('attic up', g['no'], round(xa, 2)))
        b.box(e0 + .04, e1 - .04, -.005, .9, 16.07, 16.30, st, q0)
        collar(b, e0 + .04, e1 - .04, -.005, 1.2, [(0, 16.28), (.05, 16.34), (.05, 16.42), (.11, 16.50), (.11, 16.60)], st, q0)
        b.quad((e0, .0, 16.60), (e1, .0, 16.60), (e1, 2.2, 17.55), (e0, 2.2, 17.55), slate, q0)
        for x, f in ((e0 + .04, (0, 1, 2)), (e1 - .04, (2, 1, 0))): b.add([(x, .1, 15.9), (x, .1, 16.6), (x, 1.9, 17.4)], [f], stock, q0)
    mids = [(edges[i][1] + edges[i + 1][0]) / 2 for i in range(len(edges) - 1)]
    for x in (-20.4, -14.6, -9.5, -3.1, 4.4, 11.8, 15.6, 19.7):       # stacks rise off the wide piers
        q = min(mids, key=lambda k: abs(k - sg * x)); _stack(b, m, q, -.02, 1.1, 1.2, 15.6, 20.0, stock, st, pots, r, string=18.8)


def pipes(b, side, m, a0, a1, edges):
    """Rainwater pipes (north only) and a century of cables."""
    ir = M.iron('Pipe iron', col='#14161A', rough=.36); wire = M.plain('#0C0B0A', .6, name='Cable'); r = rng('pipes', side)
    H = STOREYS[side]
    if side == 'N':
        for no in (18, 12, 6):                                       # they land on the hoods between 18|20, 12|14, 6|8
            x = L.BAY[no]['x0'] + .05; z0, z1 = 5.22, H['cornice'][0] - .05
            b.tube([(x, -.085, z0 + .16), (x, -.085, z1 - .35)], .058, ir, m, seg=14); b.tube([(x, -.085, z0 + .18), (x - .02, -.10, z0 + .06), (x - .06, -.20, z0 - .04)], .058, ir, m, seg=14)
            z = z0 + .7
            while z < z1 - .5:
                b.tube([(x, -.085, z), (x, -.085, z + .10)], .074, ir, m, seg=14)
                b.box(x - .12, x + .12, -.05, .0, z + .02, z + .08, ir, m); z += 1.83
            b.add([(x - .10, -.17, z1 - .36), (x + .10, -.17, z1 - .36), (x + .10, 0, z1 - .36), (x - .10, 0, z1 - .36), (x - .19, -.26, z1 - .06), (x + .19, -.26, z1 - .06), (x + .19, 0, z1 - .06), (x - .19, 0, z1 - .06)],
                  [(0, 1, 5, 4), (1, 2, 6, 5), (3, 0, 4, 7), (3, 2, 1, 0), (4, 5, 6, 7)], ir, m)
    z = 8.05 if side == 'N' else 7.50; p = -H['proud'] - .022
    x = a0 + r.uniform(.5, 1.5); pts = []
    while x < a1 - .6:
        pts.append((x, p - r.random() * .02, z + r.uniform(-.05, .05))); x += r.uniform(1.0, 2.2)
    b.tube(pts, .008, wire, m, seg=5)
    for x in ((2.95, -4.5) if side == 'S' else (a0 + 9.0, a0 + 31.0)):
        q = min(pts, key=lambda t: abs(t[0] - x)); ln = r.uniform(1.6, 2.7)
        b.tube([q, (q[0] + .02, -.03, q[2] - ln * .5), (q[0] - .01, -.03, q[2] - ln), (q[0] - .01, .02, q[2] - ln - .03)], .007, wire, m, seg=5)
        for zz, hh in ((q[2], .06), (q[2] - ln - .03, .045)): b.bevel_box(q[0] - .05, q[0] + .035, -.055, .005, zz - hh, zz + hh, wire, .006, m)      # a box where it branches, another where it goes in


def build():
    coll('UPPER FACADES'); coll('UPPER WINDOWS')
    block('N'); block('S')
