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

PW = .64                    # pilaster width
OPEN = PW / 2 + .015        # opening starts this far in from the party line
FY = .17                    # glass / window frame plane
MOUTH = 1.16                # width of the doorway recess at the pavement
DW = .84                    # width of door plus frame
RD = 1.02                   # recess depth (door plane)

# sloping name board, (y, z) bottom and top of its face
FAS0, FAS1 = (-.115, 3.655), (-.375, 4.175)
FLAT_Y = -.30               # face of the continuous Goldsboro board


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
                sill=L.Z['sill'], head=L.Z['head'], corner=win[1] if hand == 'R' else win[0], inner=dx[0] if hand == 'R' else dx[1])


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
    """Pilaster, console and round hood on a party line at local x."""
    z = L.Z; m = m0 @ T(x, 0, 0)
    h = PW / 2
    leadm = M.lead()
    b.bevel_box(-h, h, 0, .55, 0, z['cap0'] + .01, white, .010, m)
    collar(b, -h, h, 0, .5, [(.045, 0), (.045, .445), (.052, .455), (.052, .478), (.030, .505), (.012, .53), (0, .535)], white, m)
    collar(b, -h, h, 0, .5, [(0, 2.775), (.016, 2.785), (.022, 2.805), (.016, 2.825), (0, 2.835)], white, m)
    collar(b, -h, h, 0, .5, [(0, 3.235), (.012, 3.245), (.012, 3.275), (.028, 3.30), (.052, 3.345), (.060, 3.36), (.060, 3.405), (.072, 3.415), (.072, 3.455)], white, m)
    if not bracket:                                                  # hidden behind a continuous name board
        return
    if side == 'S':
        # a pair of scrolled brackets with a slot of bare timber between them
        prof = [(.0, 3.455), (-.045, 3.455), (-.052, 3.53)] + bezier((-.052, 3.53), (-.058, 3.80), (-.17, 3.92), (-.29, 4.03), 9)[1:] \
            + bezier((-.29, 4.03), (-.36, 4.09), (-.415, 4.115), (-.425, 4.165), 5)[1:] + [(-.41, 4.20)]
        for xa, xb in ((-h - .005, -h + .195), (h - .195, h + .005)):
            mould(b, prof, xa, xb, white, m, back=.12)
            collar(b, xa, xb, -.425, .1, [(0, 4.165), (.014, 4.172), (.014, 4.20)], white, m)
        inner = [(y + .055, zz) for y, zz in prof]
        mould(b, inner, -h + .195, h - .195, gilt or white, m, back=.12)
        # hood: stilted half-round, white rim
        r = .235; z0 = 4.44; st = .09
        out = [(-r, z0), (-r, z0 + st)] + [(-r * math.cos(math.radians(a)), z0 + st + r * math.sin(math.radians(a))) for a in range(12, 180, 12)] + [(r, z0 + st), (r, z0)]
        _arch(b, out, -.50, .13, hood_mat or white, m, leadm)
        ri = [(px * .86, z0 + st + (pz - z0 - st) * .86 if pz > z0 + st else pz) for px, pz in out]
        ro = [(px * .955, z0 + st + (pz - z0 - st) * .955 if pz > z0 + st else pz) for px, pz in out]
        for i in range(len(out) - 1):
            b.quad((ro[i][0], -.504, ro[i][1]), (ri[i][0], -.504, ri[i][1]), (ri[i + 1][0], -.504, ri[i + 1][1]), (ro[i + 1][0], -.504, ro[i + 1][1]), white, m)
    else:
        # single fluted console over three little drops
        h2 = .275
        curve = bezier((-.055, 3.60), (-.062, 3.86), (-.18, 4.02), (-.36, 4.13), 11)
        for k in (-1, 0, 1):                                        # guttae
            b.add([(k * .16 - .055, -.075, 3.515), (k * .16 + .055, -.075, 3.515), (k * .16 + .055, .0, 3.515), (k * .16 - .055, .0, 3.515),
                   (k * .16 - .022, -.055, 3.605), (k * .16 + .022, -.055, 3.605), (k * .16 + .022, 0, 3.605), (k * .16 - .022, 0, 3.605)],
                  [(0, 1, 5, 4), (1, 2, 6, 5), (3, 0, 4, 7), (3, 2, 1, 0)], gilt or white, m)
        collar(b, -h2, h2, -.055, .1, [(0, 3.455), (.02, 3.46), (.02, 3.50), (.034, 3.505), (.034, 3.515)], white, m)
        collar(b, -h2, h2, -.055, .1, [(.022, 3.60), (.022, 3.625), (0, 3.635)], white, m)
        back = [(y + .038, zz) for y, zz in curve]
        mould(b, [(-.055, 3.60)] + back[1:-1] + [curve[-1]], -h2 + .01, h2 - .01, gilt or white, m, back=.12)
        bars = [(-h2, -h2 + .075), (-.125, -.055), (.055, .125), (h2 - .075, h2)]
        for xa, xb in bars:
            mould(b, curve, xa, xb, white, m, back=.12)
        i1, i2 = 2, 9                                               # solid below and above the flutes
        mould(b, curve[:i1 + 1], -h2, h2, white, m, back=.12); mould(b, curve[i2:], -h2, h2, white, m, back=.12)
        w = h2 + .012
        collar(b, -h2, h2, -.36, .1, [(.0, 4.12), (.022, 4.135), (.022, 4.17), (.040, 4.185), (.040, 4.22), (.058, 4.235), (.058, 4.275), (.075, 4.29), (.075, 4.33), (.05, 4.345)], white, m)
        # block with stepped flanks, then the round hood with its ball
        y0, y1 = -.47, .13
        for k in range(4):                                          # flanks only: the face stays plain
            o = (.0, .022, .040, .022)[k]
            b.bevel_box(-h2 - o, h2 + o, y0 + .05, y1, 4.345 + k * .072, 4.345 + (k + 1) * .072 - .008, white, .006, m)
        b.box(-h2, h2, y0 + .02, y1, 4.34, 4.66, white, m)
        r = h2 + .012; z0 = 4.645
        out = [(-r, z0 - .02)] + [(-r * math.cos(math.radians(a)), z0 + r * math.sin(math.radians(a))) for a in range(0, 181, 12)] + [(r, z0 - .02)]
        _arch(b, out, y0 + .03, y1, white, m, leadm)
        # raised arch rim
        ro = [(-(r + .02) * math.cos(math.radians(a)), z0 + (r + .02) * math.sin(math.radians(a))) for a in range(0, 181, 12)]
        ri = [(-(r - .045) * math.cos(math.radians(a)), z0 + (r - .045) * math.sin(math.radians(a))) for a in range(0, 181, 12)]
        n = len(ro)
        v = [(p, y0 - .012, q) for p, q in ro] + [(p, y0 - .012, q) for p, q in ri] + [(p, y0 + .06, q) for p, q in ro] + [(p, y0 + .06, q) for p, q in ri]
        F = []
        for i in range(n - 1):
            F += [(i, n + i, n + i + 1, i + 1), (i + 1, 2 * n + i + 1, 2 * n + i, i), (n + i, 3 * n + i, 3 * n + i + 1, n + i + 1)]
        b.add(v, F, white, m)
        b.sphere((0, y0 + .025, z0 - .0), .098, gilt or white, m, seg=24, rings=14, squash=(1, .80, 1))
        b.lathe([(.125, 0), (.122, .012), (.104, .014), (.10, 0)], white, m @ T(0, y0 + .03, z0) @ R('X', 90), seg=24, cap=False)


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
def door(b, x0, x1, y, z0, wood, frm, glass, brass, m, r, panes=1, bead=None, solid=False):
    """Half-glazed panelled door in its frame, with fanlight above."""
    f = .055
    ztop = 2.36; zhead = L.Z['head'] - .06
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
    g = geom(no, sp); m = L.bay_matrix(no); r = rng('shop', no); z = L.Z
    b = Mesh(f'Shopfront {no:02d}')
    wood = M.paint(sp['wood']); frm = M.paint(sp.get('frame', '#DAD8CF')); fas = M.paint(sp.get('fascia', sp['wood']))
    bead = M.gold() if sp.get('bead') else None
    glass = M.shop_glass(); brass = M.gold('Brass', rough=.22, col='#C9A24A'); iron = M.iron(); ceil = M.paint('#CFCCC2', name='Soffit paint', rough=.4, beads=0)
    xl, xr, (d0, d1) = g['xl'], g['xr'], g['doorx']
    lo, hi = -g['half'], g['half']; sill, head = z['sill'], z['head']; f = .055
    tr = sp.get('transom')
    if sp.get('flat_board'):
        _flat_board(b, lo, hi, fas, wood, m)
    else:
        _sloping_board(b, lo, hi, xl, xr, fas, wood, m)
    _cornice(b, lo, hi, wood, m, r)
    b.box(xl, xr, -.045, RD + .05, head + .055, head + .10, ceil, m)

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
    door(b, d0 + (.03 if g['hand'] == 'L' else 0), d1 - (.03 if g['hand'] == 'R' else 0), RD, .075, M.paint(sp.get('doorc', sp['wood'])), wood, glass, brass, m, r, bead=bead, solid=sp.get('door_solid', False))
    if g['win2']:                                                    # lining either side of a centred door
        b.box(ix - .0, d0, RD - .03, RD + .03, 0, head, wood, m)
    gt = sp.get('gate'); gx = (min(cx, ds) + .06, max(cx, ds) - .035); gy = FY - .03
    gi = M.paint(sp['gatec'], rough=.3) if sp.get('gatec') else iron
    if gt == 'bars': gate_bars(b, gx[0], gx[1], gy, gi, m, h=sp.get('gate_h', 1.72))
    elif gt == 'curl': gate_bars(b, gx[0], gx[1], gy, gi, m, h=sp.get('gate_h', 1.85), curl=True)
    elif gt == 'concertina': gate_concertina(b, gx[0], gx[1], gy, gi, m, h=sp.get('gate_h', 1.62))
    b.to_object('SHOPFRONTS')
    return g


def _sloping_board(b, lo, hi, xl, xr, fas, wood, m):
    """Name board leaning out between the consoles, with its mouldings."""
    a, c = FAS0, FAS1
    y, z = a
    mould(b, [(y + .07, z - .155), (y + .03, z - .15), (y + .03, z - .11), (y + .015, z - .10), (y - .003, z - .07), (y - .013, z - .04), (y - .013, z - .01), a], xl - .02, xr + .02, wood, m, back=.12)
    mould(b, [a, c], xl - .02, xr + .02, fas, m, back=.12)
    n = Vector((0, a[1] - c[1], c[0] - a[0])).normalized()
    for t0, t1, dd in ((.0, .05, .014), (.95, 1.0, .014)):
        p, q = [Vector((0, a[0] + (c[0] - a[0]) * t, a[1] + (c[1] - a[1]) * t)) for t in (t0, t1)]
        mould(b, [(p.y, p.z), (p.y + n.y * dd, p.z + n.z * dd), (q.y + n.y * dd, q.z + n.z * dd), (q.y, q.z)], xl, xr, wood, m, back=.0)


def _flat_board(b, lo, hi, fas, wood, m):
    """One upright board running unbroken across several shops."""
    z0, z1 = FAS0[1] - .10, FAS1[1] - .02
    b.box(lo - .001, hi + .001, FLAT_Y, .12, z0, z1, fas, m)
    for za in (z0, z1 - .05): b.bevel_box(lo - .001, hi + .001, FLAT_Y - .018, FLAT_Y + .01, za, za + .05, wood, .006, m)


def _cornice(b, lo, hi, wood, m, r):
    y, z = FAS1; top = z + .243
    cor = [(y, z), (y - .04, z + .003), (y - .04, z + .030), (y - .063, z + .037), (y - .063, z + .060), (y - .075, z + .087), (y - .107, z + .125), (y - .130, z + .140), (y - .130, z + .170), (y - .157, z + .177), (y - .157, z + .230), (y - .145, top)]
    mould(b, cor, lo, hi, wood, m, back=.12)
    leadm = M.lead(); e = y - .170; w = .12                          # lead flashing falling away from the wall
    b.add([(lo, e, top - .018), (hi, e, top - .018), (hi, e, top + .006), (lo, e, top + .006), (hi, w, top + .115), (lo, w, top + .115), (lo, e + .025, top - .02), (hi, e + .025, top - .02)], [(0, 1, 2, 3), (3, 2, 4, 5), (6, 7, 1, 0)], leadm, m)
    k = lo + r.uniform(.5, 1.2)
    while k < hi - .2:
        b.tube([(k, e - .003, top - .003), (k, e + .005, top + .017), (k, w, top + .126)], .011, leadm, m, seg=6); k += r.uniform(1.2, 1.9)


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
    n = 54; y0, z0, y1, z1 = -.06, 3.60, -.06 - reach, 3.46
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
            white = M.paint(sp.get('pilaster', '#E2DFD8'), rough=.30)
            b = Mesh(f'Pier {side}{i:02d}')
            hood = M.paint(sp.get('hood', '#8E9190'), rough=.35) if side == 'S' else None
            gilt = M.gold('Bronze paint', rough=.38, col='#A07A3E') if side == 'N' else M.paint('#7A5A3A', name='Bare timber, ochre', rough=.55)
            pilaster(b, side, 0, white, L.side_matrix(side, x), hood, gilt, no, bracket=not specs.get(no, {}).get('flat_board') or i in (0, len(P) - 1))
            b.to_object('SHOPFRONTS')


def build():
    sp = L.shops()
    coll('SHOPFRONTS')
    for no in L.BAY:
        shop(no, sp[no])
    pilasters(sp)
