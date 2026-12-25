"""The storeys above the shops: white glazed brick, terracotta quoins, paired
and triple sashes, spandrels, cornice, attic, chimneys, pipes and wires.
"""
import math

from . import layout as L
from . import mats as M
from .core import Mesh, R, S, T, bezier, coll, instance, rng
from .shopfront import collar, mould

# storeys: window sill line and head line above the paving (metres), measured
# from two panoramas and the 2016 elevation, good to a few centimetres
FLOORS = [
    dict(sill=4.56, head=6.46),          # first floor
    dict(sill=7.64, head=9.74),          # second
    dict(sill=10.99, head=12.93),        # third, up to the main cornice
]
CORNICE = (13.23, 13.95)
ATTIC = dict(sill=14.30, head=16.30)
PARAPET = 16.95
LIGHT_W, MULL, QUOIN = .66, .21, .25
REVEAL = .17

# window groups along each side in court x: (centre, lights). Filled from the
# survey when available, otherwise by the observed rhythm.
GROUPS = {'N': None, 'S': None}


def group_width(n):
    return n * LIGHT_W + (n - 1) * MULL


def groups(side):
    """Window groups of one side, east to west: [(court x, lights), ...]."""
    if GROUPS[side]:
        return GROUPS[side]
    P = L.PIERS[side]; out = []
    if side == 'S':
        # (lights, offset from the shop centre towards the west)
        rhythm = [(2, .25), (3, .45), (2, 0), (2, 0), (3, .45), (2, -.30), (2, 0), (2, 0), (3, .45), (3, 0), (3, 0), (2, -.1), (2, 0), (2, 0)]
    else:
        rhythm = [(2, 0)] * (len(P) - 1)
    for i in range(len(P) - 1):
        n, o = rhythm[i % len(rhythm)]
        out.append((.5 * (P[i] + P[i + 1]) - o, n))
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


def back_mesh(w, h, kind, name, r):
    """What shows behind the glass: dark room, blind, curtains or a lit room."""
    b = Mesh(name)
    x0, x1 = -w / 2 + .05, w / 2 - .05
    dark = M.plain('#14120F', .9, name='Unlit room')
    if kind.startswith('lit'):
        temp, st = {'lit warm': (2500, 3.4), 'lit amber': (2150, 2.0), 'lit pale': (3300, 2.6), 'lit dim': (2300, .8)}[kind]
        wall = M.glow('Room light ' + kind, temp=temp, strength=st, sample=True)
        b.quad((x0, .75, .1), (x1, .75, .1), (x1, .75, h), (x0, .75, h), wall)
        for sx in (-1, 1):                                       # drawn-back curtains
            c = M.plain('#7A4B33', .9, name='Curtain, lined', var=.3)
            pts = [(sx * (w / 2 - .02 - .20 * i / 7), .16 + .025 * (i % 2)) for i in range(8)]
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
LIT = {('S', 3, 1): 'lit warm', ('S', 8, 0): 'lit amber', ('S', 11, 2): 'lit warm', ('S', 6, 2): 'lit dim', ('N', 1, 2): 'lit warm', ('N', 5, 1): 'lit amber',
       ('N', 9, 0): 'lit warm', ('N', 7, 2): 'lit dim', ('S', 1, 2): 'lit pale', ('N', 10, 2): 'lit pale', ('S', 12, 1): 'lit warm', ('N', 3, 3): 'lit dim', ('S', 9, 3): 'lit warm'}


class Sashes:
    def __init__(self):
        self.s = {}; self.b = {}

    def put(self, m, w, h, kind, key):
        k = (round(w, 3), round(h, 3))
        if k not in self.s: self.s[k] = sash_mesh(w, h, f'Sash {k[0]:.2f}x{k[1]:.2f}')
        r = rng('back', *key); v = r.randint(0, 2)
        kb = (*k, kind, v if not kind.startswith('lit') else 0)
        if kb not in self.b: self.b[kb] = back_mesh(w, h, kind, f'Behind sash, {kind} {k[1]:.2f} {v}', rng('bk', *kb))
        instance(self.s[k], 'UPPER WINDOWS', matrix=m); instance(self.b[kb], 'UPPER WINDOWS', matrix=m)


# --------------------------------------------------------------------------
# central blocks
# --------------------------------------------------------------------------
def block(side):
    x0, x1 = L.N_BLOCK if side == 'N' else L.S_BLOCK
    s = 1 if side == 'N' else -1
    white = M.glazed_brick(); org = M.red_brick(); st = M.stone('Bath stone dressings', '#B79E74', '#6E5B3E', .6)
    plum = M.red_brick('Plum brick band', a='#6E4636', b='#7C5240', c_='#573629', gloss=.35)
    dark = M.paint('#2A2622', name='Gutter and cornice paint', rough=.4)
    W = L.WALL; RV = REVEAL
    G = groups(side)
    b = Mesh(f'Upper facade {side}')
    sash = Sashes()
    # work in the local "facing the wall" frame so that x runs left to right
    m = L.side_matrix(side, 0, W)
    lx = (lambda x: x) if side == 'N' else (lambda x: -x)
    gs = sorted([(lx(c), n, i) for i, (c, n) in enumerate(G)])
    a0, a1 = sorted((lx(x0), lx(x1)))
    levels = FLOORS + [dict(ATTIC, attic=True)]
    zb = 4.40
    edges = []
    for c, n, i in gs:
        w = group_width(n) / 2 + QUOIN
        edges.append((c - w, c + w))
    # piers between groups: white brick from the shop cornice to the main cornice
    cuts = [a0] + [q for e in edges for q in e] + [a1]
    for k in range(0, len(cuts), 2):
        p, q = cuts[k], cuts[k + 1]
        if q - p < .02: continue
        for za, zb_ in ((zb, CORNICE[0]), (CORNICE[1], PARAPET - .28)):
            b.quad((p, 0, za), (q, 0, za), (q, 0, zb_), (p, 0, zb_), white, m)
        for f in FLOORS[:2]:                                    # plum band at meeting-rail height
            zc = f['sill'] + (f['head'] - f['sill']) * .56
            b.box(p, q, -.004, .02, zc, zc + .15, plum, m)
    for (c, n, gi), (e0, e1) in zip(gs, edges):
        gw = group_width(n)
        for fi, fl in enumerate(levels):
            sill, head = fl['sill'], fl['head']; h = head - sill
            attic = fl.get('attic')
            top = levels[fi + 1]['sill'] if fi + 1 < len(levels) else PARAPET - .28
            if fi == 2: top = CORNICE[0]
            low = zb if fi == 0 else (CORNICE[1] if attic else sill - .12)
            # quoins
            for qa, qb in ((e0, e0 + QUOIN), (e1 - QUOIN, e1)):
                b.box(qa, qb, -.012, RV, low if fi == 0 or attic else sill - .0, head + .02, org, m)
            # moulded sill
            ps = [(-.012, sill - .13), (-.05, sill - .115), (-.05, sill - .085), (-.085, sill - .06), (-.105, sill - .05), (-.105, sill - .018), (-.02, sill + .004)]
            mould(b, ps, e0 - .05, e1 + .05, st, m, back=RV)
            if fi == 0:
                b.box(e0, e1, -.010, .05, zb, sill - .13, org, m)
            # mullions, head
            xx = c - gw / 2
            for k in range(n - 1):
                xm = xx + (k + 1) * LIGHT_W + k * MULL
                b.bevel_box(xm, xm + MULL, -.010, RV + .02, sill, head, st, .018, m)
            b.bevel_box(e0 + QUOIN - .001, e1 - QUOIN + .001, -.014, RV + .02, head, head + .17, st, .012, m)
            b.box(e0, e0 + QUOIN, -.012, RV, head + .0, head + .17, org, m); b.box(e1 - QUOIN, e1, -.012, RV, head, head + .17, org, m)
            # reveals
            for k in range(n):
                xa = xx + k * (LIGHT_W + MULL)
                b.box(xa - .012, xa + .012, .0, RV, sill, head, st, m); b.box(xa + LIGHT_W - .012, xa + LIGHT_W + .012, .0, RV, sill, head, st, m)
                kind = LIT.get((side, gi, fi)) or rng('kind', side, gi, fi).choice(KINDS)
                if kind.startswith('lit') and n == 3 and k == 1 and rng('gap', gi).random() < .3: kind = 'net'
                sash.put(m @ T(xa + LIGHT_W / 2, RV - .05, sill), LIGHT_W - .024, h, kind, (side, gi, fi, k))
            # string over the head, then the spandrel with its white panels
            if not attic:
                hz = head + .17
                mould(b, [(-.014, hz), (-.05, hz + .02), (-.05, hz + .045), (-.085, hz + .075), (-.085, hz + .10), (-.01, hz + .125)], e0 - .04, e1 + .04, st, m, back=.10)
                za, zb2 = hz + .125, (top - .13 if fi < 2 else top)
                if zb2 - za > .16:
                    b.box(e0, e1, -.010, .08, za, zb2, org, m)
                    pw = (e1 - e0 - .12 * (n + 1)) / n
                    for k in range(n):
                        pa = e0 + .12 + k * (pw + .12)
                        if zb2 - za > .34:
                            b.quad((pa, -.0118, za + .10), (pa + pw, -.0118, za + .10), (pa + pw, -.0118, zb2 - .09), (pa, -.0118, zb2 - .09), white, m)
                            for q in ((pa, pa + pw, za + .085, za + .10), (pa, pa + pw, zb2 - .09, zb2 - .075), (pa - .015, pa, za + .085, zb2 - .075), (pa + pw, pa + pw + .015, za + .085, zb2 - .075)):
                                b.box(q[0], q[1], -.022, -.008, q[2], q[3], st, m)
            else:
                b.box(e0, e1, -.010, .10, head + .17, PARAPET - .28, org, m)
    # main cornice and gutter
    c0, c1 = CORNICE
    cor = [(-.0, c0), (-.06, c0 + .01), (-.06, c0 + .06), (-.11, c0 + .10), (-.18, c0 + .15), (-.18, c0 + .18), (-.26, c0 + .21), (-.33, c0 + .26), (-.36, c0 + .30), (-.36, c0 + .37), (-.33, c0 + .40), (.02, c1)]
    mould(b, cor, a0, a1, dark, m, back=.12)
    # parapet: moulded coping
    b.box(a0, a1, -.012, .22, PARAPET - .30, PARAPET - .10, st, m)
    mould(b, [(-.012, PARAPET - .10), (-.07, PARAPET - .08), (-.07, PARAPET - .03), (-.02, PARAPET)], a0, a1, st, m, back=.26)
    roof(b, side, m, a0, a1, gs, edges, st, white, org)
    pipes(b, side, m, a0, a1, edges)
    b.to_object('UPPER FACADES')


def roof(b, side, m, a0, a1, gs, edges, st, white, org):
    """Slate behind the parapet, gablets, chimney stacks with pots."""
    slate = M.stone('Welsh slate', '#3F444B', '#26292E', .4, 1.5); potm = M.red_brick('Chimney pot clay', a='#9A5B3C', b='#A86848', c_='#7C4630', gloss=.6)
    stack = M.stock_brick()
    r = rng('roof', side)
    P = PARAPET
    b.quad((a0, .26, P - .25), (a1, .26, P - .25), (a1, 3.4, P + 2.1), (a0, 3.4, P + 2.1), slate, m)
    b.quad((a0, 3.4, P + 2.1), (a1, 3.4, P + 2.1), (a1, 9.5, P + 1.2), (a0, 9.5, P + 1.2), slate, m)
    b.quad((a0, 9.5, P + 1.2), (a1, 9.5, P + 1.2), (a1, 9.6, 0), (a0, 9.6, 0), stack, m)
    for x in (a0, a1):
        b.add([(x, 0, 4.4), (x, 9.5, 4.4), (x, 9.5, P + 1.2), (x, 3.4, P + 2.1), (x, .1, P)], [(0, 1, 2, 3, 4)], stack, m)
    # stacks sit on the party walls
    n = 5
    for k in range(n):
        x = a0 + (a1 - a0) * (k + .5 + r.uniform(-.12, .12)) / n
        w, d, y, zt = r.uniform(.9, 1.5), .62, r.uniform(1.0, 2.0), P + r.uniform(2.2, 3.3)
        b.box(x - w / 2, x + w / 2, y, y + d, P - .4, zt, stack, m)
        collar(b, x - w / 2, x + w / 2, y, y + d, [(0, zt - .34), (.05, zt - .30), (.05, zt - .22), (0, zt - .20), (0, zt - .10), (.07, zt - .06), (.07, zt)], stack, m)
        for q in range(max(2, int(w / .32))):
            px = x - w / 2 + .18 + q * (w - .36) / max(1, int(w / .32) - 1)
            b.lathe([(.11, 0), (.10, .05), (.085, .30), (.105, .33), (.105, .38), (.08, .38)], potm, m @ T(px, y + d / 2, zt), seg=12)
    # small stone gablets over some window groups
    for (c, nl, gi), (e0, e1) in zip(gs, edges):
        if (gi + (0 if side == 'S' else 1)) % 4 != 1: continue
        w = (e1 - e0) / 2 * .72
        pts = [(c - w, P - .04), (c + w, P - .04), (c + w * .86, P + .42), (c + w * .34, P + .62), (c, P + 1.05), (c - w * .34, P + .62), (c - w * .86, P + .42)]
        k = len(pts)
        b.add([(x, -.02, z) for x, z in pts] + [(x, .24, z) for x, z in pts], [tuple(range(k)), tuple(range(2 * k - 1, k - 1, -1))] + [(i, k + i, k + (i + 1) % k, (i + 1) % k) for i in range(k)], st, m)


def pipes(b, side, m, a0, a1, edges):
    """Cast-iron rainwater pipes with hoppers, and a century of cables."""
    ir = M.iron('Pipe iron', col='#15140F', rough=.36); wire = M.plain('#0C0B0A', .6, name='Cable')
    r = rng('pipes', side)
    piers = [(edges[i][1], edges[i + 1][0]) for i in range(len(edges) - 1) if edges[i + 1][0] - edges[i][1] > .75]
    pick = [piers[int(k * len(piers))] for k in ((.12, .38, .64, .88) if side == 'N' else (.22, .72))]
    for p, q in pick:
        x = p + (q - p) * r.choice([.22, .78])
        z0, z1 = 4.62, CORNICE[0] - .05
        b.tube([(x, -.075, z0 + .12), (x, -.075, z1 - .35)], .046, ir, m, seg=12)
        b.tube([(x, -.075, z0 + .12), (x, -.09, z0 + .02), (x, -.18, z0 - .05)], .046, ir, m, seg=12)
        z = z0 + .5
        while z < z1 - .5:
            b.tube([(x, -.075, z), (x, -.075, z + .09)], .060, ir, m, seg=12)
            b.box(x - .10, x + .10, -.05, .0, z + .02, z + .07, ir, m); z += 1.82
        b.add([(x - .10, -.17, z1 - .36), (x + .10, -.17, z1 - .36), (x + .10, 0, z1 - .36), (x - .10, 0, z1 - .36), (x - .19, -.26, z1 - .06), (x + .19, -.26, z1 - .06), (x + .19, 0, z1 - .06), (x - .19, 0, z1 - .06)],
              [(0, 1, 5, 4), (1, 2, 6, 5), (3, 0, 4, 7), (3, 2, 1, 0), (4, 5, 6, 7)], ir, m)
        b.tube([(x, -.17, z1 - .06), (x, -.30, z1 + .06)], .04, ir, m, seg=8)
    # cables: long lazy horizontals with drops
    for z in ((6.95, 9.72) if side == 'S' else (7.05,)):
        x = a0 + r.uniform(.5, 3)
        pts = []
        while x < a1 - 1:
            pts.append((x, -.02 - r.random() * .02, z + r.uniform(-.06, .06))); x += r.uniform(1.0, 2.4)
        b.tube(pts, .008, wire, m, seg=5)
        for _ in range(5):
            q = r.choice(pts); ln = r.uniform(1.2, 2.6)
            b.tube([q, (q[0] + .02, -.03, q[2] - ln * .5), (q[0] - .01, -.03, q[2] - ln)], .007, wire, m, seg=5)
            b.bevel_box(q[0] - .05, q[0] + .05, -.07, 0, q[2] - .06, q[2] + .06, wire, .006, m)


def build():
    coll('UPPER FACADES'); coll('UPPER WINDOWS')
    block('N'); block('S')
