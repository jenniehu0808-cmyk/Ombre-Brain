"""The 1890s shopfront kit, one builder for every bay.

Local shop frame (see layout.bay_matrix): facing the shop, +X right, +Y into
the building, +Z up, origin on the pilaster-face plane at the bay centre.
Outwards, towards the street, is -Y.
"""
import math

from mathutils import Matrix, Vector

from . import layout as L
from . import mats as M
from .core import Mesh, R, S, T, arc, bezier, coll, rng

OPEN = .30                  # opening starts this far in from the party line
FY = .17                    # glass / window frame plane
MOUTH = 1.17                # width of the doorway recess at the pavement
DW = .84                    # width of door plus frame
RD = 1.02                   # recess depth (door plane)


def board(no):
    """Bottom and top of the sloping name board of a shop, as (y, z)."""
    return L.dim(no)['board']


def geom(no, spec=None):
    """All the numbers other modules need about one shop (local frame).

    `win` is the main window, `win2` the second one of a double-width bay
    (door in the middle), `doorx` the door with its frame, `dside` the flat
    cheek of the doorway opposite the canted window return.
    """
    b = L.BAY[no]; spec = spec if spec is not None else L.shops()[no]
    h = b['w'] / 2
    xl, xr = -h + OPEN, h - OPEN
    door = spec.get('door', 'R'); win2 = None
    if door == 'C':
        a, rec, c = spec['split']; k = (xr - xl) / (a + rec + c)
        win = (xl, xl + a * k); win2 = (xl + (a + rec) * k, xr); dside = win2[0]
        dx = (dside - DW - .06, dside - .06); hand = 'R'
    elif door == 'R':
        win = (xl, xr - MOUTH); dx = (xr - DW, xr); dside = xr; hand = 'R'
    else:
        win = (xl + MOUTH, xr); dx = (xl, xl + DW); dside = xl; hand = 'L'
    return dict(half=h, xl=xl, xr=xr, door=door, hand=hand, sgn=1 if hand == 'R' else -1, win=win, win2=win2, doorx=dx, dside=dside, fy=FY, rd=RD,
                sill=L.dim(no)['sill'], head=L.dim(no)['head'], corner=win[1] if hand == 'R' else win[0], inner=dx[0] if hand == 'R' else dx[1])


# --------------------------------------------------------------------------
# little joinery tools
# --------------------------------------------------------------------------
def mould(b, pts, x0, x1, mat, m=None, back=.10):
    """Extrude an exposed (y, z) polyline, listed bottom to top, along X."""
    prof = list(pts) + [(back, pts[-1][1]), (back, pts[0][1])]
    b.extrude(prof[::-1], x0, x1, mat, m)


def collar(b, x0, x1, y0, y1, steps, mat, m=None, top=True, bottom=True):
    """Moulding that wraps a rectangular post. steps: [(outset, z), ...]."""
    v = []
    for o, z in steps:
        v += [(x0 - o, y0 - o, z), (x1 + o, y0 - o, z), (x1 + o, y1, z), (x0 - o, y1, z)]
    F = []
    for i in range(len(steps) - 1):
        a, c = i * 4, i * 4 + 4
        for k in range(4):
            k2 = (k + 1) % 4
            F.append((a + k, a + k2, c + k2, c + k))
    if bottom: F.append((3, 2, 1, 0))
    if top:
        n = len(steps) * 4 - 4
        F.append((n, n + 1, n + 2, n + 3))
    b.add(v, F, mat, m)


def frame(b, x0, x1, z0, z1, y, w, d, mat, m=None, bead=None):
    """Picture-frame of four bars around an opening; optional gilt bead."""
    for a in ((x0, x0 + w, z0, z1), (x1 - w, x1, z0, z1), (x0 + w, x1 - w, z0, z0 + w), (x0 + w, x1 - w, z1 - w, z1)):
        b.bevel_box(a[0], a[1], y - d, y + d, a[2], a[3], mat, .006, m)
    if bead is not None:
        q = .014
        for a in ((x0 + w, x0 + w + q, z0 + w, z1 - w), (x1 - w - q, x1 - w, z0 + w, z1 - w),
                  (x0 + w, x1 - w, z0 + w, z0 + w + q), (x0 + w, x1 - w, z1 - w - q, z1 - w)):
            b.box(a[0], a[1], y - d - .006, y - d + .02, a[2], a[3], bead, m)


def panel(b, x0, x1, z0, z1, y, mat, m=None, depth=.018, border=.045):
    """Raised-and-fielded timber panel, facing -Y."""
    v = []
    for o, yy in ((0, y), (border * .35, y + depth), (border, y + depth), (border * 1.6, y + .003)):
        v += [(x0 + o, yy, z0 + o), (x1 - o, yy, z0 + o), (x1 - o, yy, z1 - o), (x0 + o, yy, z1 - o)]
    F = [(i * 4 + k, i * 4 + (k + 1) % 4, i * 4 + 4 + (k + 1) % 4, i * 4 + 4 + k) for i in range(3) for k in range(4)] + [(12, 13, 14, 15)]
    b.add(v, F, mat, m)


# --------------------------------------------------------------------------
# pilasters and consoles
# --------------------------------------------------------------------------
def pilaster(b, side, x, white, m0, hood_mat=None, gilt=None, no=0, bracket=True):
    """Pier, console and round hood on a party line at local x."""
    d = L.DIM[side]; m = m0 @ T(x, 0, 0); h = d['shaft'] / 2; k = (d['foot'] - d['shaft']) / 2; p = d['plinth']
    b.bevel_box(-h, h, 0, .55, 0, d['top'] + .02, white, .010, m)
    collar(b, -h, h, 0, .5, [(k + .01, 0), (k + .01, p - .085), (k + .017, p - .075), (k + .017, p - .050), (k, p - .028), (.010, p - .006), (0, p)], white, m)
    (_south_console if side == 'S' else _north_console)(b, m, h, white, hood_mat, gilt, bracket)


def _south_console(b, m, h, white, hood_mat, timber, bracket):
    collar(b, -h, h, 0, .5, [(0, 2.52), (.014, 2.53), (.020, 2.55), (.014, 2.57), (0, 2.58)], white, m)
    collar(b, -h, h, 0, .5, [(0, 2.965), (.011, 2.975), (.011, 3.000), (.026, 3.022), (.048, 3.062), (.056, 3.075), (.056, 3.118), (.068, 3.128), (.068, 3.162)], white, m)
    if not bracket: return                                           # hidden behind the continuous name board
    mould(b, CORNICE['S'], -.35, .35, white, m, back=.30)
    # a pair of scrolled brackets with a slot of bare timber between them
    prof = [(.0, 3.160), (-.068, 3.160), (-.072, 3.194), (-.089, 3.257), (-.116, 3.319), (-.154, 3.377), (-.196, 3.433), (-.217, 3.494), (-.226, 3.560), (-.224, 3.643), (-.229, 3.722), (-.229, 3.762)]
    for xa, xb in ((-h - .004, -h + .180), (h - .180, h + .004)):
        mould(b, prof, xa, xb, white, m, back=.12)
        collar(b, xa, xb, -.229, .1, [(0, 3.688), (.012, 3.695), (.012, 3.722), (.022, 3.732), (.022, 3.760)], white, m)
    mould(b, [(y + .060, z) for y, z in prof], -h + .180, h - .180, timber or white, m, back=.12)
    # stilted half-round drum standing behind the cornice edge, white rim
    r, z0, st = .254, 4.02, .126
    out = [(-r, z0), (-r, z0 + st)] + [(-r * math.cos(math.radians(a)), z0 + st + r * math.sin(math.radians(a))) for a in range(12, 180, 12)] + [(r, z0 + st), (r, z0)]
    y0 = -.200
    _arch(b, out, y0, .12, hood_mat or white, m, M.lead())
    ring = lambda f: [(px * f, z0 + st + (pz - z0 - st) * f if pz > z0 + st else pz) for px, pz in out]
    ri, ro = ring(.86), ring(.955)
    for i in range(len(out) - 1):
        b.quad((ro[i][0], y0 - .004, ro[i][1]), (ri[i][0], y0 - .004, ri[i][1]), (ri[i + 1][0], y0 - .004, ri[i + 1][1]), (ro[i + 1][0], y0 - .004, ro[i + 1][1]), white, m)


def _north_console(b, m, h, white, _, bronze, bracket):
    h2 = .262; bz = bronze or white
    b.box(-h + .004, h - .004, .004, .55, 3.46, 4.50, white, m)       # the pier carries on behind the console
    collar(b, -h, h, 0, .5, [(0, 3.415), (.010, 3.425), (.010, 3.445), (.022, 3.455), (.022, 3.475)], white, m)
    for k in (-1, 0, 1):                                             # three little teeth under the ledge
        b.add([(k * .155 - .052, -.058, 3.490), (k * .155 + .052, -.058, 3.490), (k * .155 + .052, .0, 3.490), (k * .155 - .052, .0, 3.490),
               (k * .155 - .020, -.040, 3.585), (k * .155 + .020, -.040, 3.585), (k * .155 + .020, 0, 3.585), (k * .155 - .020, 0, 3.585)],
              [(0, 1, 5, 4), (1, 2, 6, 5), (3, 0, 4, 7), (3, 2, 1, 0)], bz, m)
    collar(b, -h2, h2, -.050, .1, [(.0, 3.578), (.022, 3.588), (.026, 3.612), (.020, 3.632), (0, 3.638)], white, m)
    curve = [(-.070, 3.630), (-.074, 3.700), (-.077, 3.780), (-.080, 3.860), (-.086, 3.938), (-.095, 4.014), (-.110, 4.080), (-.131, 4.138), (-.150, 4.170), (-.174, 4.198), (-.204, 4.222), (-.246, 4.242), (-.296, 4.258)]
    mould(b, [curve[0]] + [(y + .034, z) for y, z in curve[1:-1]] + [curve[-1]], -h2 + .01, h2 - .01, bz, m, back=.12)
    for xa, xb in ((-h2, -.163), (-.117, -.023), (.023, .117), (.163, h2)):             # a mostly white face with three narrow slots
        mould(b, curve, xa, xb, white, m, back=.12)
    mould(b, curve[:2], -h2, h2, white, m, back=.12); mould(b, curve[8:], -h2, h2, white, m, back=.12)
    for x in (-.140, 0, .140):                                       # round heads to the slots
        zt = curve[8][1]; n = 8; pts = [(x + .023 * math.cos(math.pi * k / n), zt - .030 + .030 * math.sin(math.pi * k / n)) for k in range(n + 1)]
        y_ = curve[7][0] - .004; b.add([(px, y_ - .012, pz) for px, pz in pts] + [(x + .023, y_ - .012, zt + .006), (x - .023, y_ - .012, zt + .006)], [tuple(range(n, -1, -1)) + (n + 1, n + 2)], white, m)
    collar(b, -h2, h2, -.285, .1, [(.010, 4.255), (.026, 4.268), (.026, 4.300), (.040, 4.314), (.040, 4.346), (.055, 4.360), (.055, 4.396), (.068, 4.410), (.068, 4.448), (.046, 4.462), (.046, 4.490)], white, m)
    # block with stepped flanks under a round hood; a bronze ball in the face
    y0, y1, zc, r = -.300, .12, 4.885, .272
    for k in range(5):
        o = (.0, .020, .036, .020, .0)[k]
        b.bevel_box(-h2 - o, h2 + o, y0 + .05, y1, 4.485 + k * .078, 4.485 + (k + 1) * .078 - .008, white, .006, m)
    b.box(-h2, h2, y0 + .015, y1, 4.480, zc + .02, white, m)
    out = [(-r, zc - .03)] + [(-r * math.cos(math.radians(a)), zc + r * math.sin(math.radians(a))) for a in range(0, 181, 12)] + [(r, zc - .03)]
    _arch(b, out, y0 + .02, y1, white, m, M.lead())
    ro = [(-(r + .022) * math.cos(math.radians(a)), zc + (r + .022) * math.sin(math.radians(a))) for a in range(0, 181, 12)]
    ri = [(-(r - .045) * math.cos(math.radians(a)), zc + (r - .045) * math.sin(math.radians(a))) for a in range(0, 181, 12)]
    n = len(ro)
    v = [(p, y0 - .012, q) for p, q in ro] + [(p, y0 - .012, q) for p, q in ri] + [(p, y0 + .06, q) for p, q in ro] + [(p, y0 + .06, q) for p, q in ri]
    F = []
    for i in range(n - 1):
        F += [(i, n + i, n + i + 1, i + 1), (i + 1, 2 * n + i + 1, 2 * n + i, i), (n + i, 3 * n + i, 3 * n + i + 1, n + i + 1)]
    b.add(v, F, M.lead(), m)                                         # lead dressed over the front edge of the hood
    for s in (-1, 1):                                                # moulded shoulders either side at the spring of the arch
        for o, za, zb in ((.050, zc - .075, zc - .050), (.075, zc - .050, zc - .022), (.092, zc - .022, zc + .004)): b.bevel_box(min(s * (h2 - .01), s * (h2 + o)), max(s * (h2 - .01), s * (h2 + o)), y0 + .03, y1, za, zb, white, .005, m)
    b.sphere((0, y0 + .022, zc - .070), .132, bz, m, seg=28, rings=16, squash=(1, .72, 1))
    b.lathe([(.176, 0), (.172, .014), (.150, .016), (.146, 0)], white, m @ T(0, y0 + .016, zc - .070) @ R('X', 90), seg=32, cap=False)


def _arch(b, outline, y0, y1, mat, m, topmat):
    """Extrude an arch outline (x, z) from y0 to y1; lead on the curved top."""
    n = len(outline)
    v = [(x, y0, z) for x, z in outline] + [(x, y1, z) for x, z in outline]
    b.add(v, [tuple(range(n - 1, -1, -1))], mat, m)
    side = [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]
    b.add(v, side[:1] + side[-1:], mat, m)
    b.add([(x * 1.02, y0 - .012, z + .004) for x, z in outline] + [(x * 1.02, y1, z + .004) for x, z in outline],
          [(n + i, n + i + 1, i + 1, i)[::-1] for i in range(1, n - 2)], topmat, m, smooth=True)


# --------------------------------------------------------------------------
# doors and gates
# --------------------------------------------------------------------------
def door(b, x0, x1, y, z0, wood, frm, glass, brass, m, r, head, bead=None, solid=False):
    """Half-glazed panelled door in its frame, with fanlight above."""
    f = .055
    ztop = 2.33; zhead = head - .06
    for xa, xb in ((x0, x0 + f), (x1 - f, x1)):
        b.bevel_box(xa, xb, y - .05, y + .05, z0, zhead, frm, .006, m)
    b.bevel_box(x0, x1, y - .06, y + .05, ztop, ztop + .075, frm, .008, m)
    b.bevel_box(x0, x1, y - .05, y + .05, zhead, zhead + .06, frm, .006, m)
    b.quad((x0 + f, y, ztop + .075), (x1 - f, y, ztop + .075), (x1 - f, y, zhead), (x0 + f, y, zhead), glass, m)
    a0, a1 = x0 + f + .004, x1 - f - .004
    st = .095; mid = .92
    for xa, xb, za, zb in ((a0, a0 + st, z0 + .01, ztop), (a1 - st, a1, z0 + .01, ztop), (a0 + st, a1 - st, z0 + .01, z0 + .22), (a0 + st, a1 - st, mid, mid + .13), (a0 + st, a1 - st, ztop - .11, ztop)):
        b.bevel_box(xa, xb, y - .022, y + .022, za, zb, wood, .004, m)
    panel(b, a0 + st, a1 - st, z0 + .22, mid, y - .008, wood, m)
    if solid:
        panel(b, a0 + st, a1 - st, mid + .13, ztop - .11, y - .008, wood, m)
    else:
        b.quad((a0 + st, y, mid + .13), (a1 - st, y, mid + .13), (a1 - st, y, ztop - .11), (a0 + st, y, ztop - .11), glass, m)
        if bead is not None:
            frame(b, a0 + st - .001, a1 - st + .001, mid + .129, ztop - .109, y - .012, .012, .012, bead, m)
    side = a1 - st * .5 if r.random() < .5 else a0 + st * .5
    b.bevel_box(side - .02, side + .02, y - .034, y - .02, 1.02, 1.24, brass, .003, m)
    b.sphere((side, y - .062, 1.10), .026, brass, m, seg=14, rings=8)
    b.bevel_box((a0 + a1) / 2 - .115, (a0 + a1) / 2 + .115, y - .032, y - .02, .955, 1.015, brass, .003, m)


def gate_bars(b, x0, x1, y, iron, m, h=1.78, n=9, curl=False):
    """Iron gate across the doorway recess: verticals, rails, brace, spikes."""
    b.bevel_box(x0, x0 + .028, y - .014, y + .014, .03, h + .06, iron, .003, m); b.bevel_box(x1 - .028, x1, y - .014, y + .014, .03, h + .06, iron, .003, m)
    for z in (.10, .98, h - .12):
        b.bevel_box(x0, x1, y - .009, y + .009, z, z + .032, iron, .003, m)
    for k in range(1, n + 1):
        x = x0 + (x1 - x0) * k / (n + 1)
        zt = h - .02 if not curl else h - .06
        b.tube([(x, y, .10), (x, y, zt)], .0075, iron, m, seg=6)
        if curl:
            b.tube([(x + .028 * math.sin(a), y, zt + .028 - .028 * math.cos(a)) for a in [i * .42 for i in range(12)]], .006, iron, m, seg=5)
        else:
            b.lathe([(.0075, 0), (.014, .012), (.0, .075)], iron, m @ T(x, y, zt), seg=8, cap=False)
    b.tube([(x0 + .02, y - .012, .12), (x1 - .02, y - .012, .96)], .008, iron, m, seg=6)
    xm = (x0 + x1) / 2
    b.bevel_box(xm - .045, xm + .045, y - .03, y + .03, .99, 1.09, iron, .006, m)


def gate_concertina(b, x0, x1, y, iron, m, h=1.95):
    """Folding lattice gate, drawn across."""
    n = max(5, int((x1 - x0) / .105))
    for k in range(n + 1):
        x = x0 + (x1 - x0) * k / n
        b.bevel_box(x - .009, x + .009, y - .011, y + .011, .05, h, iron, .003, m)
        b.lathe([(.009, 0), (.013, .010), (0, .062)], iron, m @ T(x, y, h), seg=6, cap=False)
    for z0 in (.22, .78, 1.34):
        for k in range(n):
            xa, xb = x0 + (x1 - x0) * k / n, x0 + (x1 - x0) * (k + 1) / n
            for q in (0, 1):
                za, zb = (z0, z0 + .28) if q else (z0 + .28, z0)
                b.tube([(xa, y - .013, za), (xb, y - .013, zb)], .0055, iron, m, seg=5)
                b.tube([(xa, y - .013, za + .28), (xb, y - .013, zb + .28)], .0055, iron, m, seg=5)
    b.bevel_box(x0, x1, y - .012, y + .012, .03, .055, iron, .003, m)


def shutter_grille(b, x0, x1, z0, z1, y, steel, m):
    """Brick-bond security grille seen behind some windows at night."""
    px, pz = .155, .078
    nz = int((z1 - z0) / pz)
    for j in range(nz + 1):
        z = z1 - j * pz
        b.box(x0, x1, y - .003, y + .003, z - .0045, z + .0045, steel, m)
        if j == nz: break
        off = (j % 2) * .5
        for i in range(int((x1 - x0) / px) + 1):
            x = x0 + (i + off) * px
            if x0 + .01 < x < x1 - .01:
                b.box(x - .0045, x + .0045, y - .003, y + .003, z - pz, z, steel, m)


def perforated_shutter(b, x0, x1, z0, z1, y, m):
    """Roller shutter with punched slats: the lit room glows through the holes."""
    b.quad((x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1), _shutter_material(), m)
    st = M.metal('Shutter steel', '#C9C8BE', .4)
    b.bevel_box(x0, x1, y - .02, y + .02, z0 - .03, z0 + .02, st, .006, m)


def _shutter_material():
    import bpy
    from .nodes import V, material
    old = bpy.data.materials.get('Perforated shutter')
    if old: return old
    mt, g = material('Perforated shutter')
    p = g.position()
    u, v = p.x * (1 / .026), p.z * (1 / .022)
    row = v.floor()
    fx = (u + (row % 2.0) * .5).fract() - .5; fz = v.fract() - .5
    hole = (g.comb(fx * 1.18, fz, 0.0).length()).smooth(.30, .26)
    slat = ((p.z * (1 / .088)).fract() - .5).abs().smooth(.44, .5)
    n = g.vmath('NORMALIZE', g.normal() + g.comb(0.0, 0.0, ((p.z * (1 / .088)).fract() - .5) * .5))
    body = g.principled(Base_Color=g.mix(slat, (.60, .59, .54, 1), (.16, .16, .15, 1)), Metallic=.4, Roughness=.42, Normal=n)
    g.surface(g.mix_shader(hole, body, V(g, g.node('ShaderNodeBsdfTransparent').outputs[0])))
    return mt


def railing(b, x0, x1, y, iron, m, h=1.74):
    """Iron rails across the lower window, scrolls and spears along the top."""
    b.bevel_box(x0, x1, y - .010, y + .010, h - .12, h - .085, iron, .003, m); b.bevel_box(x0, x1, y - .010, y + .010, .30, .335, iron, .003, m)
    n = int((x1 - x0) / .115)
    for k in range(n + 1):
        x = x0 + (x1 - x0) * k / n
        b.tube([(x, y, .10), (x, y, h - .10)], .0065, iron, m, seg=6)
        if k % 2:
            b.lathe([(.0065, 0), (.012, .015), (0, .09)], iron, m @ T(x, y, h - .09), seg=6, cap=False)
        else:
            for q in (-1, 1):
                b.tube([(x + q * (.030 - .030 * math.cos(a)), y, h - .09 + .030 * math.sin(a) + .012 * a) for a in [i * .45 for i in range(10)]], .0045, iron, m, seg=5)


# --------------------------------------------------------------------------
# one shop
# --------------------------------------------------------------------------
def shop(no, sp):
    """Build the joinery of one bay (between its piers)."""
    g = geom(no, sp); m = L.bay_matrix(no); r = rng('shop', no)
    b = Mesh(f'Shopfront {no:02d}')
    wood = M.paint(sp['wood']); frm = M.paint(sp.get('frame', '#DAD8CF')); fc = sp.get('fascia', sp['wood']); fas = M.paint(fc, name='Name board ' + fc.upper(), rough=.42, beads=0, film=.07)
    bead = M.gold() if sp.get('bead') else None
    glass = M.shop_glass(); brass = M.gold('Brass', rough=.22, col='#C9A24A'); iron = M.iron(); ceil = M.paint(sp['wood'], name='Soffit ' + sp['wood'].upper(), rough=.36, beads=0, film=.05)
    xl, xr, (d0, d1) = g['xl'], g['xr'], g['doorx']
    lo, hi = -g['half'], g['half']; sill, head = g['sill'], g['head']; f = .055
    tr = sp.get('transom')
    side = L.BAY[no]['side']
    if sp.get('flat_board'):
        flat = lambda n: L.shops().get(n, {}).get('flat_board')       # runs on over a pier only where the next shop shares it
        _flat_board(b, lo if flat(no - 2) else xl, hi if flat(no + 2) else xr, fas, wood, m)
    else:
        _sloping_board(b, board(no), xl, xr, head, fas, wood, m)
    flat = lambda n: L.shops().get(n, {}).get('flat_board')            # on the south the cornice over each pier is painted white with the pier
    ca, cb = (0 if side == 'N' or (flat(no) and flat(q)) else .35 for q in (no - 2, no + 2))
    _cornice(b, side, lo, hi, wood, m, r, ca, cb)
    b.box(xl, xr, .12, RD + .05, head + .055, head + .10, ceil, m)

    # --- timber jambs between the outer edges of the front and the stone piers
    for s, e in ((-1, xl), (1, xr)):
        p = s * (g['half'] - L.dim(no)['shaft'] / 2 + .004); b.box(min(p, e - s * .004), max(p, e - s * .004), .012, FY + .05, 0, head + .06, wood, m)

    # --- front windows
    for i, win in enumerate(filter(None, (g['win'], g['win2']))):
        w0, w1 = win; gx0, gx1 = w0 + f, w1 - f
        b.box(w0, w1, FY - .05, FY + .05, head, head + .06, frm, m)
        frame(b, w0, w1, sill, head, FY, f, .045, frm, m, bead)
        lights = [(sill + f, head - f)] if not tr else [(sill + f, tr - .02), (tr + .03, head - f)]
        if tr: b.bevel_box(gx0, gx1, FY - .04, FY + .04, tr - .025, tr + .035, frm, .006, m)
        for za, zb in lights:
            b.quad((gx0, FY, za), (gx1, FY, za), (gx1, FY, zb), (gx0, FY, zb), glass, m)
        _corner_fillets(b, gx0, gx1, head - f, FY, frm, m)
        _lattice_vent(b, gx0, gx1, head - f - .088, FY, frm, m)
        flap = sp.get('flap') if i == 0 else sp.get('flap2')
        _stallriser(b, m @ T(0, FY - .045, 0), w0, w1, sill, wood, frm, sp.get('panels', 2) if i == 0 else 1, louvre=sp.get('riser') == 'louvre' and i == 0)
        b.box(w0, w1, FY - .03, FY + .30, sill - .06, sill - .03, frm, m)
        if flap: _folded_shelf(b, m, w0, w1, flap)
        gr = sp.get('grille')
        if gr == 'bricks': shutter_grille(b, gx0, gx1, sill + .05, head - .05, FY + .10, M.metal('Grille steel', '#8D9092', .35), m)
        elif gr == 'rods': rod_grille(b, gx0, gx1, sill + .05, head - .05, FY + .10, M.metal('Grille steel', '#8D9092', .35), m)
        if sp.get('shutter') == 'perforated': perforated_shutter(b, gx0, gx1, sill + .04, head - .05, FY + .11, m)
        if sp.get('railing') and i == 0: railing(b, w0 + .02, w1 - .02, FY - .12, iron, m, sp['railing'])
        if sp.get('awning'): awning(b, w0, w1, sp['awning'], m, r)

    # --- canted light into the doorway: local frame along the splay
    cx, ix, yb = g['corner'], g['inner'], RD - .04
    p0, p1 = Vector((cx, FY, 0)), Vector((ix, yb, 0))
    if g['hand'] == 'L': p0, p1 = p1, p0
    d = p1 - p0; ln = d.length; ca = m @ Matrix.Translation(p0) @ Matrix.Rotation(math.atan2(d.y, d.x), 4, 'Z')
    frame(b, .02, ln - .01, sill, head, 0, .045, .035, frm, ca, bead)
    for za, zb in ([(sill + .045, head - .045)] if not tr else [(sill + .045, tr - .02), (tr + .03, head - .045)]):
        b.quad((.065, 0, za), (ln - .055, 0, za), (ln - .055, 0, zb), (.065, 0, zb), glass, ca)
    if tr: b.bevel_box(.065, ln - .055, -.03, .03, tr - .025, tr + .035, frm, .006, ca)
    _stallriser(b, ca @ T(0, -.02, 0), .0, ln, sill, wood, frm, 1)

    # --- doorway: flat cheek, threshold, door, gate drawn across for the holiday
    ds = g['dside']; s_ = -1 if g['hand'] == 'R' else 1
    b.box(ds, ds + s_ * .03, FY - .02, RD + .05, 0, head + .06, wood, m)
    for zz in (.30, 1.25, 2.25): b.box(ds + s_ * .03, ds + s_ * .042, FY + .08, RD - .08, zz, zz + .05, wood, m)
    px = (min(cx, ds), max(cx, ds))
    tz = M.ground('Terrazzo', '#9A8F73', None, None, micro=.10, film_rough=.10, agg_scale=1.0, spots=False, darken=.55)
    b.box(px[0], px[1], .02, RD + .05, -.02, .028, tz, m)
    b.bevel_box(d0, d1, RD - .10, RD + .06, .0, .075, M.stone('Step stone', '#A39B88', '#5F594C', .5), .01, m)
    door(b, d0 + (.03 if g['hand'] == 'L' else 0), d1 - (.03 if g['hand'] == 'R' else 0), RD, .075, M.paint(sp.get('doorc', sp['wood'])), wood, glass, brass, m, r, head, bead=bead, solid=sp.get('door_solid', False))
    for qa, qb in ((min(ix, ds), d0), (d1, max(ix, ds))):            # lining on either side of the door frame, so no light creeps past
        if qb - qa > .002: b.box(qa - .004, qb + .004, RD - .03, RD + .045, 0, head + .06, wood, m)
    gt = sp.get('gate'); gx = (min(cx, ds) + .06, max(cx, ds) - .035); gy = FY - .03
    gi = M.paint(sp['gatec'], rough=.3) if sp.get('gatec') else iron
    if gt == 'bars': gate_bars(b, gx[0], gx[1], gy, gi, m, h=sp.get('gate_h', 1.72))
    elif gt == 'curl': gate_bars(b, gx[0], gx[1], gy, gi, m, h=sp.get('gate_h', 1.85), curl=True)
    elif gt == 'concertina': gate_concertina(b, gx[0], gx[1], gy, gi, m, h=sp.get('gate_h', 1.62))
    b.to_object('SHOPFRONTS')
    return g


def _sloping_board(b, bd, xl, xr, head, fas, wood, m):
    """Name board leaning out between the consoles, with its mouldings."""
    a, c = bd; y, z = a
    b.box(xl - .02, xr + .02, FY - .06, .30, head + .02, z + .02, wood, m)
    mould(b, [(y + .040, z - .172), (y + .012, z - .165), (y + .012, z - .125), (y - .002, z - .115), (y - .016, z - .080), (y - .022, z - .045), (y - .022, z - .012), a], xl - .04, xr + .04, wood, m, back=.30)
    mould(b, [a, c], xl - .04, xr + .04, fas, m, back=.30)
    n = Vector((0, a[1] - c[1], c[0] - a[0])).normalized()
    for t0, t1 in ((.0, .055), (.945, 1.0)):
        p, q = [Vector((0, a[0] + (c[0] - a[0]) * t, a[1] + (c[1] - a[1]) * t)) for t in (t0, t1)]
        mould(b, [(p.y, p.z), (p.y + n.y * .013, p.z + n.z * .013), (q.y + n.y * .013, q.z + n.z * .013), (q.y, q.z)], xl, xr, wood, m, back=.05)


FLAT_Y = -.24               # face of the continuous Goldsboro board


def _flat_board(b, lo, hi, fas, wood, m):
    """One upright board running unbroken across three shops, over the piers."""
    z0, z1 = 3.17, 3.76
    b.box(lo - .001, hi + .001, FLAT_Y, .30, z0, z1, fas, m)
    for za in (z0, z1 - .05): b.bevel_box(lo - .001, hi + .001, FLAT_Y - .016, FLAT_Y + .01, za, za + .05, wood, .006, m)


CORNICE = {                 # exposed profile (y, z), bottom to top
    'S': [(-.171, 3.745), (-.345, 3.752), (-.345, 3.779), (-.358, 3.786), (-.358, 3.812), (-.366, 3.838), (-.382, 3.872), (-.396, 3.886), (-.396, 3.908), (-.408, 3.914), (-.408, 3.958), (-.400, 3.971)],
    'N': [(-.016, 4.190), (-.040, 4.196), (-.040, 4.226), (-.054, 4.234), (-.056, 4.268), (-.072, 4.306), (-.098, 4.352), (-.116, 4.368), (-.116, 4.400), (-.140, 4.414), (-.140, 4.524), (-.130, 4.539)],
}


def _cornice(b, side, lo, hi, wood, m, r, ca=0.0, cb=0.0):
    cor = CORNICE[side]; mould(b, cor, lo + ca, hi - cb, wood, m, back=.30)
    leadm = M.lead(); e, top = cor[-1][0] - .024, cor[-1][1]; w = .115    # lead flashing falling away from the wall
    b.add([(lo, e, top - .018), (hi, e, top - .018), (hi, e, top + .006), (lo, e, top + .006), (hi, w, top + .088), (lo, w, top + .088), (lo, e + .025, top - .02), (hi, e + .025, top - .02)], [(0, 1, 2, 3), (3, 2, 4, 5), (6, 7, 1, 0)], leadm, m)
    k = lo + r.uniform(.5, 1.2)
    while k < hi - .2:
        b.tube([(k, e - .003, top - .003), (k, e + .005, top + .017), (k, w, top + .099)], .011, leadm, m, seg=6); k += r.uniform(1.2, 1.9)


def _corner_fillets(b, x0, x1, z, y, mat, m, rad=.085):
    """Rounded top corners of the plate-glass openings."""
    for s, x in ((1, x0), (-1, x1)):
        pts = [(x, z)] + [(x + s * (rad - rad * math.sin(math.radians(a))), z - rad + rad * math.cos(math.radians(a))) for a in range(0, 91, 15)]
        pts = pts if s < 0 else pts[::-1]
        n = len(pts)
        b.add([(p, y - .038, q) for p, q in pts] + [(p, y + .038, q) for p, q in pts], [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)], mat, m)


def _lattice_vent(b, x0, x1, z, y, frm, m):
    """Pierced ventilator strip along the window head."""
    dark = M.paint('#2E2A22', name='Vent fretwork', rough=.5)
    b.box(x0, x1, y - .046, y - .036, z, z + .084, dark, m)
    n = max(4, int((x1 - x0) / .05)); w = (x1 - x0) / n
    for i in range(n):
        for a, c in (((0, 0), (1, 1)), ((0, 1), (1, 0))):
            b.tube([(x0 + (i + a[0]) * w, y - .050, z + .008 + a[1] * .068), (x0 + (i + c[0]) * w, y - .050, z + .008 + c[1] * .068)], .0035, frm, m, seg=4)


def _stallriser(b, mm, xa, xb, sill, wood, frm, panels, louvre=False):
    """Moulded sill over a panelled or louvred base."""
    mould(b, [(-.02, sill - .17), (-.035, sill - .165), (-.035, sill - .13), (-.055, sill - .115), (-.085, sill - .075), (-.085, sill - .045), (-.065, sill - .03), (-.055, sill)], xa, xb, wood, mm, back=.10)
    b.box(xa, xb, .0, .10, .16, sill - .165, wood, mm)
    mould(b, [(-.045, .0), (-.045, .135), (-.030, .155), (-.012, .165)], xa, xb, wood, mm, back=.10)
    w = (xb - xa - .10) / panels
    for q in range(panels):
        a = xa + .05 + q * w + .03; c = a + w - .06
        for za, zb in ((.19, .235), (sill - .235, sill - .19)): b.box(a - .03, c + .03, -.012, .0, za, zb, wood, mm)
        b.box(a - .03, a + .015, -.012, 0, .19, sill - .19, wood, mm); b.box(c - .015, c + .03, -.012, 0, .19, sill - .19, wood, mm)
        if louvre and q == (panels - 1) // 2:
            n = int((sill - .48) / .042)
            for k in range(n): b.bevel_box(a + .02, c - .02, -.014, .012, .245 + k * .042, .268 + k * .042, wood, .004, mm)
        else:
            panel(b, a + .015, c - .015, .235, sill - .235, -.004, wood, mm, depth=.010, border=.03)


def _folded_shelf(b, m, w0, w1, col):
    """Book shelf of hardwood boards, hinged down flat for the night."""
    fl = M.paint(col, rough=.3); st = M.metal('Steel hinge', '#9A9C9A', .4)
    for q in range(3): b.bevel_box(w0 + .02, w1 - .02, FY - .150, FY - .112, .055 + q * .197, .055 + q * .197 + .186, fl, .006, m)
    for x in (w0 + .25, (w0 + w1) / 2, w1 - .25): b.bevel_box(x - .05, x + .05, FY - .156, FY - .13, .585, .640, st, .003, m)


def rod_grille(b, x0, x1, z0, z1, y, steel, m):
    """Close vertical rods behind the glass."""
    n = int((x1 - x0) / .055)
    for k in range(1, n): b.tube([(x0 + (x1 - x0) * k / n, y, z0), (x0 + (x1 - x0) * k / n, y, z1)], .005, steel, m, seg=5)
    for z in (z0 + .05, (z0 + z1) / 2, z1 - .05): b.box(x0, x1, y - .004, y + .004, z - .008, z + .008, steel, m)


def awning(b, x0, x1, col, m, r, reach=.30):
    """Scalloped canvas blind, wound in for the night with its valance hanging."""
    cv = M.plain(col, .85, name='Awning canvas', var=.35); ir = M.iron()
    n = 54; y0, z0, y1, z1 = .02, 3.66, .02 - reach, 3.52
    top, bot, hem = [], [], []
    for i in range(n + 1):
        x = x0 - .05 + (x1 - x0 + .10) * i / n
        w = .010 * math.sin(i * .9) + r.uniform(-.003, .003)
        top.append((x, y0, z0)); bot.append((x, y1 + w, z1 + w)); hem.append((x, y1 + w * 1.8 + .01, z1 - .20 - .045 * abs(math.sin(math.pi * i / n * 9))))
    k = n + 1
    b.add(top + bot + hem, [(i, k + i, k + i + 1, i + 1) for i in range(n)] + [(k + i, 2 * k + i, 2 * k + i + 1, k + i + 1) for i in range(n)], cv, m, smooth=True)
    b.tube([(x0 - .05, y1, z1), (x1 + .05, y1, z1)], .022, ir, m, seg=10)
    for x in (x0 - .05, x1 + .05):
        b.tube([(x, y0, z0 - .30), (x, y1, z1)], .011, ir, m, seg=6)


def pilasters(specs):
    """All party-line piers of both central blocks."""
    for side, P in L.PIERS.items():
        for i, x in enumerate(P):
            no = (2 if side == 'N' else 1) + 2 * min(i, len(P) - 2)
            sp = specs.get(no, {})
            white = M.pier_paint(sp.get('pilaster', '#E2DFD8'))
            b = Mesh(f'Pier {side}{i:02d}')
            hood = M.paint(sp.get('hood', '#8E9190'), rough=.35) if side == 'S' else None
            gilt = M.paint('#7A5238', name='Bronze paint, matt', rough=.55, beads=.3, grime=.4, film=.15) if side == 'N' else M.paint('#7A5A3A', name='Bare timber, ochre', rough=.55)
            k = (2 if side == 'N' else 1) + 2 * i; shared = all(specs.get(n, {}).get('flat_board') for n in (k - 2, k))     # behind the continuous board
            pilaster(b, side, 0, white, L.side_matrix(side, x), hood, gilt, no, bracket=not shared)
            b.to_object('SHOPFRONTS')


def build():
    sp = L.shops()
    coll('SHOPFRONTS')
    for no in L.BAY:
        shop(no, sp[no])
    pilasters(sp)
