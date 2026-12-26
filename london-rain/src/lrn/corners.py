"""The four corner buildings of the court, and everything seen beyond them.

CORNER BUILDINGS   red-brick mansion blocks with the shops that turn the
                   corners: Lipman & Sons (south-west), Street Burger
                   (north-west), Chipotle (north-east), Freed (south-east).
BEYOND THE COURT   the far sides of St Martin's Lane and Charing Cross Road,
                   street lamps, bare plane trees and one parked taxi.

Every stretch of wall is modelled in its own frame, as seen from the street:
x runs to the right, y into the building, z up. `Flat` and `Bow` lay that frame
along a straight or a curved piece of the plan.
"""
import math
import os

import bpy
from mathutils import Matrix, Vector

from . import layout as L
from . import mats as M
from .core import Mesh, R, S, T, bezier, coll, instance, kelvin, link, rng, spiral, srgb
from .nodes import material
from .shopfront import collar, frame, mould, panel

CORNERS, BEYOND = 'CORNER BUILDINGS', 'BEYOND THE COURT'

# --- plan outlines (court frame), left to right as seen from the street. The
# court fronts follow the survey in layout.py: shopfronts just behind the
# pilaster faces of the central blocks, brickwork in line with theirs.
FRONT = L.FACE + .05
SW = ((L.S_BLOCK[0], -FRONT), (-39.70, -FRONT), (-41.90, -4.80), (-41.90, -17.30))
NW = ((-41.90, 19.00), (-41.90, 5.00), (-40.40, FRONT), (L.N_BLOCK[0], FRONT))
NE = ((L.N_BLOCK[1], FRONT), (36.00, FRONT), (37.50, 5.00), (37.50, 11.10))
SE = ((39.60, -16.20), (39.60, -4.60), (37.80, -FRONT), (L.S_BLOCK[1], -FRONT))
WALL = L.WALL - FRONT                   # upper brickwork stands this far behind the shopfront line
SINK = .006                             # the buildings stand this deep in the paving
REVEAL = .15                            # depth of the window reveals

LANE_X, ROAD_X = 57.0, -70.0            # far building lines: St Martin's Lane, Charing Cross Road


# --------------------------------------------------------------------------
# plan geometry
# --------------------------------------------------------------------------
class Flat:
    """Straight wall from plan point p (left, seen from the street) to q."""

    def __init__(self, p, q):
        self.p, self.q = Vector(p), Vector(q)
        d = self.q - self.p
        self.w = d.length
        self.m = Matrix.Translation((*p, 0)) @ Matrix.Rotation(math.atan2(d.y, d.x), 4, 'Z')

    def at(self, x, y=0.0, z=0.0):
        """Local frame at a point of the wall."""
        return self.m @ T(x, y, z)

    def put(self, b, piece):
        b.merge(piece, self.m)

    def part(self, x0, x1, y=0.0):
        """Plan line of the stretch x0 to x1."""
        return [tuple(self.at(x, y).translation.xy) for x in (x0, x1)]

    def path(self, y=0.0, steps=()):
        """Plan line at depth y. steps: (x0, x1, out) stretches that stand forward."""
        pts = [(0.0, y)]
        for x0, x1, out in steps:
            pts += [(x0, y), (x0, y - out), (x1, y - out), (x1, y)]
        pts.append((self.w, y))
        out = []
        for x, d in pts:
            if not out or (Vector((x, d)) - Vector(out[-1])).length > 1e-4:
                out.append((x, d))
        if len(out) > 2 and abs(out[0][0] - out[1][0]) < 1e-4: out.pop(0)
        if len(out) > 2 and abs(out[-1][0] - out[-2][0]) < 1e-4: out.pop()
        return [tuple((self.m @ Vector((x, d, 0)))[:2]) for x, d in out]


class Bow:
    """Wall that swells out as an arc between two plan points."""

    def __init__(self, p, q, sag):
        p, q = Vector(p), Vector(q)
        d = q - p
        c = d.length
        d.normalize()
        self.r = (c * c / 4 + sag * sag) / (2 * sag)
        self.c = (p + q) / 2 + Vector((-d.y, d.x)) * (self.r - sag)
        self.a0 = math.atan2(p.y - self.c.y, p.x - self.c.x)
        self.w = 2 * math.asin(c / 2 / self.r) * self.r

    def pt(self, x, y=0.0):
        a = self.a0 + x / self.r
        return self.c.x + (self.r - y) * math.cos(a), self.c.y + (self.r - y) * math.sin(a)

    def at(self, x, y=0.0, z=0.0):
        a = self.a0 + x / self.r
        px, py = self.pt(x, y)
        return Matrix.Translation((px, py, z)) @ Matrix.Rotation(a + math.pi / 2, 4, 'Z')

    def put(self, b, piece):
        piece.v = [(*self.pt(x, y), z) for x, y, z in piece.v]
        b.merge(piece)

    def path(self, y=0.0, n=14):
        return [self.pt(self.w * i / n, y) for i in range(n + 1)]


def sweep(b, path, prof, mat, smooth=False):
    """Moulding [(outset, z), ...], listed bottom to top, mitred along a plan path."""
    P = [Vector(p) for p in path]
    n, k = len(P), len(prof)
    v = []
    for i, p in enumerate(P):
        o = Vector((0, 0))
        for a, c in ((i - 1, i), (i, i + 1)):
            if 0 <= a and c < n:
                d = (P[c] - P[a]).normalized()
                o += Vector((d.y, -d.x))
        o *= 2 / o.length_squared if 0 < i < n - 1 else 1
        v += [(p.x + o.x * u, p.y + o.y * u, z) for u, z in prof]
    b.add(v, [(i * k + j, i * k + k + j, i * k + k + j + 1, i * k + j + 1) for i in range(n - 1) for j in range(k - 1)], mat, smooth=smooth)
    b.add(v, [tuple(range(k)), tuple(range(n * k - 1, (n - 1) * k - 1, -1))], mat)


def string_course(z, h=.15, out=.11):
    """Profile of a moulded stone string, underside at z."""
    return [(-.02, z), (out * .3, z), (out * .35, z + h * .22), (out * .7, z + h * .34), (out * .85, z + h * .52), (out, z + h * .58),
        (out, z + h * .84), (-.02, z + h)]


def cornice(z, h, out):
    """Profile of a main cornice: bed mould, soffit, corona, gutter lip."""
    return [(-.02, z), (out * .10, z), (out * .12, z + h * .14), (out * .24, z + h * .22), (out * .28, z + h * .34), (out * .34, z + h * .38),
            (out * .80, z + h * .44), (out * .82, z + h * .62), (out * .90, z + h * .70), (out, z + h * .86), (out, z + h * .95), (-.02, z + h)]


# --------------------------------------------------------------------------
# materials of this block
# --------------------------------------------------------------------------
def brick(name, a, b, c, mortar='#7A6856', gloss=.55, length=.225, height=.0725, stain=1.0):
    """Matt facing brick laid along the UV map, so that bows and splays keep their bond."""
    def build(nm):
        m, g = material(nm)
        ctl = g.group(M.rain_control())
        uv, n = g.uv(), g.normal()
        u, z = uv.x, uv.y
        mort, rnd, edge = M._brick(g, u, z, length, height, .007)
        s1, s2, s3, _ = M._atlas(g, u, z, .17, .2)
        f1, f2, f3, _ = M._atlas(g, u, z, 3.1, .6)
        col = g.ramp(rnd.x, [(0.0, srgb(c)), (.3, srgb(a)), (.75, srgb(b)), (1.0, srgb(a))])
        col = g.mix(f2.smooth(.55, .95) * .3 * stain, col, srgb('#4A2A20'))
        col = g.mix((s1.smooth(.5, .95) * .45 + s3.smooth(.6, .95) * .2) * stain, col, srgb('#3C2C22'))
        col = g.mix(mort, col, srgb(mortar))
        col = g.mix(ctl['Wetness'] * .38, col, col * .45)
        nb = g.bump(edge.smooth(0.0, .007) * .003 + f1 * .0012 + rnd.y * .0008, 1.0, 1.0, n)
        g.surface(g.principled(Base_Color=col, Roughness=g.mixf(mort, gloss + rnd.y * .12, .9), IOR=1.5, Normal=nb,
                               Coat_Weight=ctl['Wetness'] * .12, Coat_Roughness=.45, Coat_IOR=1.33))
        return m
    return M._get(name, build)


def pot_clay():
    """Terracotta of the chimney pots."""
    return M.red_brick('Chimney pot clay', a='#B98873', b='#C99A8C', c_='#9A6A58', gloss=.6)


def stack_brick():
    """Red brick of the tall stacks."""
    return M.red_brick('Chimney brick, red', a='#7E3426', b='#94452F', c_='#5A241A', gloss=.6)


def orange_brick():
    """Brighter brick of the party-wall stack."""
    return M.red_brick('Chimney brick, orange', a='#A04C2C', b='#B05A36', c_='#7E3820', gloss=.55)


def slates():
    """Roofing slate, wet."""
    return M.stone('Welsh slate', '#3F444B', '#26292E', .4, 1.5)


def pipe_iron():
    """Black-painted downpipes."""
    return M.iron('Pipe iron', col='#14161A', rough=.36)


def gutter_iron():
    """Black-painted gutters."""
    return M.iron('Gutter iron', col='#14161A', rough=.36)


def step_stone():
    """Worn stone of the thresholds."""
    return M.stone('Step stone', '#A39B88', '#5F594C', .5)


def cream_stone():
    """Dressings painted over in cream."""
    return M.stone('Painted stone dressings, cream', '#C9BFA6', '#8A7E66', .5)


def unlit():
    """A room with nobody in."""
    return M.plain('#14120F', .9, name='Unlit room')


def sign_black():
    """Black lettering."""
    return M.plain('#0D0D0D', .3, name='Sign black')


def sign_white():
    """White lettering."""
    return M.plain('#DEDCD4', .35, name='Sign white', var=.05)


def handle_steel():
    """Brushed steel of handles and hinges."""
    return M.metal('Steel hinge', '#9A9C9A', .4)


def room_glow(name, temp, strength):
    """Lamplight on a wall behind a window: a soft pool, falling off to the corners."""
    def build(nm):
        m, g = material(nm)
        uv = g.uv()
        dx, dy = uv.x - .46, uv.y - .74
        pool = (1.0 - (dx * dx * 2.6 + dy * dy * 1.5).sqrt()).max(0.0)
        g.surface(g.emission(tuple(kelvin(temp)) + (1.0,), (pool * pool * 1.15 + .12) * strength))
        m.cycles.emission_sampling = 'NONE'
        return m
    return M._get(name, build)


def cloth(name, col, sheer=.0, gloss=.75):
    """Fabric that lets some light through; `sheer` is the share of open weave."""
    def build(nm):
        m, g = material(nm)
        fold = M._atlas(g, *M._planar(g)[2:4], .9)[0]
        c = g.mix(fold.smooth(.3, .9) * .35, srgb(col), tuple(x * .5 for x in srgb(col)[:3]))
        body = g.mix_shader(.35, g.principled(Base_Color=c, Roughness=gloss), g.bsdf('Translucent', Color=c))
        g.surface(g.mix_shader(sheer, body, g.bsdf('Transparent')) if sheer else body)
        return m
    return M._get(name, build)


# --------------------------------------------------------------------------
# masonry
# --------------------------------------------------------------------------
def masonry(b, x0, x1, z0, z1, holes, mat, y=0.0, step=None):
    """Sheet of brickwork facing the street, with rectangular holes (x0, x1, z0, z1).
    `step` subdivides it so that it can be bent round a bow."""
    inside = [h for h in holes if h[0] < x1 and h[1] > x0 and h[2] < z1 and h[3] > z0]
    xs = {x0, x1}
    for h in inside: xs |= {max(h[0], x0), min(h[1], x1)}
    if step: xs |= {x0 + (x1 - x0) * i / math.ceil((x1 - x0) / step) for i in range(math.ceil((x1 - x0) / step))}
    zs = sorted({z0, z1} | {max(h[2], z0) for h in inside} | {min(h[3], z1) for h in inside})
    xs = sorted(xs)
    solid = lambda x, z: not any(h[0] < x < h[1] and h[2] < z < h[3] for h in inside)
    for za, zb in zip(zs, zs[1:]):
        run = None
        for xa, xb in list(zip(xs, xs[1:])) + [(x1, None)]:
            ok = xb is not None and solid((xa + xb) / 2, (za + zb) / 2)
            if run is not None and (not ok or step):
                b.add([(run, y, za), (xa, y, za), (xa, y, zb), (run, y, zb)], [(0, 1, 2, 3)], mat, uvs=[[(run, za), (xa, za), (xa, zb), (run, zb)]])
                run = None
            if ok and run is None: run = xa


def pier(b, x0, x1, z0, z1, mat, out=.11, y=0.0):
    """Brick pilaster standing `out` in front of the wall face, bond wrapped round it."""
    f, k = y - out, y + .02
    for xa, ya, xb, yb, ua, ub in ((x0, k, x0, f, x0 - out, x0), (x0, f, x1, f, x0, x1), (x1, f, x1, k, x1, x1 + out)):
        b.add([(xa, ya, z0), (xb, yb, z0), (xb, yb, z1), (xa, ya, z1)], [(0, 1, 2, 3)], mat, uvs=[[(ua, z0), (ub, z0), (ub, z1), (ua, z1)]])


def reveal(b, h, side, head, sill, depth=REVEAL, y=0.0):
    """Jambs, soffit and sloping sill of an opening."""
    x0, x1, z0, z1 = h
    for x, a, c in ((x0, y, y + depth), (x1, y + depth, y)):
        b.add([(x, a, z0), (x, c, z0), (x, c, z1), (x, a, z1)], [(0, 1, 2, 3)], side, uvs=[[(x + a, z0), (x + c, z0), (x + c, z1), (x + a, z1)]])
    b.quad((x0, y + depth, z1), (x1, y + depth, z1), (x1, y, z1), (x0, y, z1), head)
    b.quad((x0, y - .01, z0 - .012), (x1, y - .01, z0 - .012), (x1, y + depth, z0 + .012), (x0, y + depth, z0 + .012), sill)


def chimney(b, x0, x1, y0, y1, z0, z1, mat, pot, dress=None, pots=4, m=None):
    """Tall stack with oversailing courses and clay pots."""
    r = rng('stack', x0, y0)
    b.box(x0, x1, y0, y1, z0, z1, mat, m)
    for z in (z1 - .95, z1 - .36):
        collar(b, x0, x1, y0, y1, [(0, z - .04), (.05, z), (.05, z + .08), (.10, z + .11), (.10, z + .20), (.02, z + .24)], dress or mat, m,
            top=False)
        b.box(x0 - .10, x1 + .10, y1 - .001, y1 + .10, z + .08, z + .20, dress or mat, m)
    b.box(x0 - .06, x1 + .06, y0 - .06, y1 + .06, z1 - .10, z1, dress or mat, m)
    along = (x1 - x0) > (y1 - y0)
    for i in range(pots):
        t = (i + .5) / pots
        px, py = (x0 + (x1 - x0) * t, (y0 + y1) / 2) if along else ((x0 + x1) / 2, y0 + (y1 - y0) * t)
        h = r.uniform(.42, .72)
        b.lathe([(.13, 0), (.12, .06), (.10, h * .8), (.125, h * .86), (.125, h), (.09, h)], pot, (m or Matrix()) @ T(px, py, z1), seg=10)


# --------------------------------------------------------------------------
# lettering
# --------------------------------------------------------------------------
def glyphs(text, font, size=1.0, depth=.0, spacing=1.0, res=2):
    """Text as (vertices, faces), centred on x, baseline at y = 0, capital height about .7 size."""
    cu = bpy.data.curves.new('lettering', 'FONT')
    cu.font = bpy.data.fonts.load(os.path.join(L.FONTS, font + '.ttf'), check_existing=True)
    cu.body, cu.size, cu.resolution_u, cu.extrude = text, size, res, depth / 2
    cu.align_x, cu.space_character = 'CENTER', spacing
    ob = bpy.data.objects.new('lettering', cu)
    me = bpy.data.meshes.new_from_object(ob)
    out = [tuple(v.co) for v in me.vertices], [tuple(p.vertices) for p in me.polygons]
    bpy.data.objects.remove(ob); bpy.data.meshes.remove(me); bpy.data.curves.remove(cu)
    return out


def lettering(b, text, font, height, mat, m, depth=.004, width=None, spacing=1.0, res=2):
    """Capitals `height` tall on the local x-z plane, facing -y. `width` squeezes or stretches to fit."""
    v, f = glyphs(text, font, 1.0, 0.0, spacing, res)
    xs, ys = [p[0] for p in v], [p[1] for p in v]
    k = height / (max(ys) - min(ys))
    kx = width / (max(xs) - min(xs)) if width else k
    x0 = (max(xs) + min(xs)) / 2
    b.add([((x - x0) * kx, -depth, (y - min(ys)) * k) for x, y, z in v], f, mat, m)


def ring_text(b, text, font, height, radius, mid, mat, m, flip=False, gap=1.0):
    """Letters set round a circle on the local x-z plane, centred on angle `mid` (degrees)."""
    sets = [glyphs(ch, font, 1.0, res=1) if ch != ' ' else ([(0, 0, 0), (.22, 0, 0)], []) for ch in text]
    k = height / .70
    wide = [(max(p[0] for p in v) - min(p[0] for p in v) + .11 * gap) * k for v, f in sets]
    a = math.radians(mid) + (-1 if flip else 1) * sum(wide) / radius / 2
    for (v, f), w in zip(sets, wide):
        a -= (-1 if flip else 1) * w / radius / 2
        turn = a + math.pi / 2 if flip else a - math.pi / 2
        place = m @ T(radius * math.cos(a), 0, radius * math.sin(a)) @ Matrix.Rotation(-turn, 4, 'Y')
        cx = (max(p[0] for p in v) + min(p[0] for p in v)) / 2
        b.add([((x - cx) * k, -.003, y * k - height / 2) for x, y, z in v], f, mat, place)
        a -= (-1 if flip else 1) * w / radius / 2


# --------------------------------------------------------------------------
# windows and the rooms behind them
# --------------------------------------------------------------------------
def white_paint():
    """White window joinery."""
    return M.paint('#D6D4CB', name='Joinery paint, white', rough=.36, beads=.3, wear=.4)


def bars(b, cells, y0, y1, mat, fine):
    """Joinery members given as (x0, x1, z0, z1); bevelled where a camera comes close."""
    for x0, x1, z0, z1 in cells:
        if fine: b.bevel_box(x0, x1, y0, y1, z0, z1, mat, .005)
        else: b.box(x0, x1, y0, y1, z0, z1, mat, skip=('y+',))


def sash(name, w, h, cols, rows, fine, meet=.5):
    """Box sash window with glazing bars. Origin bottom centre, facing -y."""
    b = Mesh(name)
    wh, gl = white_paint(), M.old_glass()
    X, f, s = w / 2, .052, .042
    bars(b, [(-X, -X + f, 0, h), (X - f, X, 0, h), (-X + f, X - f, h - f, h)], .0, .11, wh, fine)
    bars(b, [(-X, X, -.02, .05)], -.03, .11, wh, fine)
    a0, a1, zm = -X + f, X - f, h * meet
    for y, za, zb in ((.028, zm - .02, h - f), (.066, .05, zm + .022)):
        bars(b, [(a0, a0 + s, za, zb), (a1 - s, a1, za, zb), (a0 + s, a1 - s, za, za + s * 1.2), (a0 + s, a1 - s, zb - s, zb)], y - .018, y + .018,
            wh, False)
        gx0, gx1, gz0, gz1 = a0 + s, a1 - s, za + s * 1.2, zb - s
        for i in range(1, cols):
            x = gx0 + (gx1 - gx0) * i / cols
            b.box(x - .010, x + .010, y - .014, y + .012, gz0, gz1, wh, skip=('y+', 'z+', 'z-'))
        for j in range(1, rows):
            z = gz0 + (gz1 - gz0) * j / rows
            b.box(gx0, gx1, y - .014, y + .012, z - .010, z + .010, wh, skip=('y+', 'x+', 'x-'))
        b.quad((gx0, y, gz0), (gx1, y, gz0), (gx1, y, gz1), (gx0, y, gz1), gl)
    if fine:
        for x in (a0 + s / 2, a1 - s / 2):
            b.lathe([(.006, -.055), (.014, -.02), (.010, 0)], wh, T(x, .028, zm - .02), seg=6)
    return b.to_mesh(auto_smooth=35)


def casement(name, w, h, cols, rows, fine, col='#D6D4CB'):
    """Fixed or hinged lights in one plane, `cols` across and `rows` high."""
    b = Mesh(name)
    wh = white_paint() if col == '#D6D4CB' else M.paint(col, rough=.35, beads=.3, wear=.2)
    X, f = w / 2, .055
    bars(b, [(-X, -X + f, 0, h), (X - f, X, 0, h), (-X + f, X - f, h - f, h), (-X + f, X - f, 0, f)], .02, .09, wh, fine)
    gx, gh = (w - 2 * f) / cols, (h - 2 * f) / rows
    bars(b, [(-X + f + gx * i - .022, -X + f + gx * i + .022, f, h - f) for i in range(1, cols)]
         + [(-X + f, X - f, f + gh * j - .018, f + gh * j + .018) for j in range(1, rows)], .03, .08, wh, False)
    b.quad((-X + f, .05, f), (X - f, .05, f), (X - f, .05, h - f), (-X + f, .05, h - f), M.old_glass())
    return b.to_mesh(auto_smooth=35)


ROOM_TONES = {'lit warm': (2550, 2.1), 'lit amber': (2200, 1.5), 'lit pale': (3000, 2.8), 'lit dim': (2350, .65)}      # kelvin, strength


def room(name, w, h, kind, r, spread):
    """What shows behind the glass at night: a box of dark or lamplit room and its curtains.
    `spread` is how far the room runs on past the sides of the opening."""
    b = Mesh(name)
    x0, x1, d = -w / 2 + .03, w / 2 - .03, 1.5
    a, c, lo, hi = x0 - spread, x1 + spread, -spread, h + spread
    if kind in ROOM_TONES:
        temp, strength = ROOM_TONES[kind]
        wall, ceil = room_glow(f'Room, {kind}', temp, strength), room_glow(f'Ceiling, {kind}', temp + 150, strength * 1.25)
    else:
        wall = ceil = unlit()
    b.quad((a, d, lo), (c, d, lo), (c, d, hi), (a, d, hi), wall, uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
    b.quad((a, .12, hi), (a, d, hi), (c, d, hi), (c, .12, hi), ceil, uv=[(.1, .4), (.1, .9), (.9, .9), (.9, .4)])
    for x, u in ((a, 0), (c, 1)):
        b.quad((x, .12, lo), (x, d, lo), (x, d, hi), (x, .12, hi), wall, uv=[(u, .1), (u, .1), (u, .8), (u, .8)])
    if kind in ROOM_TONES and h > 1.2:                                    # a shaded lamp hanging in the middle of the room
        z, x = h * r.uniform(.70, .80), r.uniform(-.15, .15) * w
        b.lathe([(.17, z - .10), (.10, z + .10)], M.glow('Lampshade', temp=2350, strength=4.0, sample=False), T(x, .95, 0), seg=14, cap=False)
        b.box(x - .004, x + .004, .946, .954, z + .10, hi, M.plain('#0C0B0A', .6, name='Cable'))
    dress = {'lit warm': 'curtains', 'lit amber': 'blind', 'lit pale': 'net', 'lit dim': 'curtains'}.get(kind, kind)
    if dress == 'curtains':
        c = cloth('Lined curtain', r.choice(['#7A4B33', '#6A5A48']))
        for sx in (-1, 1):
            n, spread = 9, r.uniform(.16, .30) * w
            pts = [(sx * (w / 2 - .03 - spread * i / n), .15 + .03 * (i % 2)) for i in range(n + 1)]
            b.add([(x, y, .05) for x, y in pts] + [(x, y, h - .05) for x, y in pts], [(i, i + 1, n + 2 + i, n + 1 + i) for i in range(n)], c,
                smooth=True)
    elif dress == 'blind':
        z = h * r.uniform(.30, .72)
        c = cloth('Roller blind, holland', '#A99B7C')
        b.quad((x0, .14, z), (x1, .14, z), (x1, .14, h), (x0, .14, h), c)
        b.box(x0, x1, .13, .15, z - .014, z + .010, c)
    elif dress == 'net':
        c = cloth('Net curtain, grey with age', '#A8A294', sheer=.30)
        n = 24
        pts = [(x0 + (x1 - x0) * i / n, .15 + .013 * math.sin(i * 1.7)) for i in range(n + 1)]
        b.add([(x, y, .03) for x, y in pts] + [(x, y, h - .03) for x, y in pts], [(i, i + 1, n + 2 + i, n + 1 + i) for i in range(n)], c, smooth=True)
    return b.to_mesh(auto_smooth=None)


class Windows:
    """Window and room meshes, made once per size and repeated as linked duplicates.
    `fine` adds bevels for close views; `made` lets several buildings share one stock."""

    def __init__(self, collection, fine, made=None):
        self.c, self.fine, self.made = collection, fine, {} if made is None else made

    def _get(self, key, make):
        if key not in self.made: self.made[key] = make()
        return self.made[key]

    def put(self, m, w, h, key, cols=1, rows=1, style=sash, kind=None, spread=.2, **kw):
        """Fill an opening whose bottom centre is the origin of m."""
        w, h = round(w, 2), round(h, 2)
        r = rng('room', *key)
        kind = kind or r.choice(['dark', 'dark', 'dark', 'net', 'net', 'blind', 'curtains'])
        word = ('' if self.fine else 'Far ') + ('sash' if style is sash else 'casement')
        v = r.randint(0, 1)
        me = self._get((style.__name__, w, h, cols, rows), lambda: style(f'{word.capitalize()} {w:.2f} x {h:.2f}, {cols * rows} pane', w, h, cols,
            rows, self.fine, **kw))
        bk = self._get(('room', w, h, kind, v, spread), lambda: room(f'Room behind, {kind} {w:.2f} x {h:.2f}', w, h, kind, rng('back', w, h, kind, v),
            spread))
        instance(me, self.c, matrix=m)
        instance(bk, self.c, matrix=m)


# --------------------------------------------------------------------------
# facade assembly
# --------------------------------------------------------------------------
def inset(plan, d):
    """The same outline set back d into the building."""
    P = [Vector(p) for p in plan]
    out = []
    for i, p in enumerate(P):
        o = Vector((0, 0))
        for a, c in ((i - 1, i), (i, i + 1)):
            if a >= 0 and c < len(P):
                t = (P[c] - P[a]).normalized()
                o += Vector((-t.y, t.x))
        o *= 2 / o.length_squared if 0 < i < len(P) - 1 else 1
        out.append(tuple(p + o * d))
    return out


def chain(*paths):
    """Join plan paths end to end, dropping doubled points."""
    out = []
    for path in paths:
        for p in path:
            if not out or (Vector(p) - Vector(out[-1])).length > 1e-3: out.append(p)
    return out


def band(z, h, out):
    """Flat stone course."""
    return [(-.02, z), (out, z), (out, z + h), (-.02, z + h)]


def storeys(b, W, wall, bays, floors, z0, z1, mat, st, key, step=None, lit=None, blind=()):
    """Brickwork of one stretch of wall with its window openings.

    bays: (centre, width) of each opening; floors: (sill, head) of each storey.
    Openings listed in `blind` as (floor, bay) are left solid."""
    p = Mesh('piece')
    cells = [(fi, i, (x - w / 2, x + w / 2, sill, head)) for fi, (sill, head) in enumerate(floors) for i,
        (x, w) in enumerate(bays) if (fi, i) not in blind]
    masonry(p, 0, wall.w, z0, z1, [h for _, _, h in cells], mat, step=step)
    for fi, i, h in cells:
        reveal(p, h, mat, st, st)
        x0, x1, sill, head = h
        W.put(wall.at((x0 + x1) / 2, REVEAL - .05, sill), x1 - x0 - .01, head - sill, (*key, fi, i), kind=(lit or {}).get((fi, i)))
    wall.put(b, p)


def ribbon(b, pts, t, y0, y1, mat, m=None):
    """Coping: a strip of thickness t laid on a polyline of the x-z plane."""
    P = [Vector(p) for p in pts]
    v = []
    for i, p in enumerate(P):
        o = Vector((0, 0))
        for a, c in ((i - 1, i), (i, i + 1)):
            if a >= 0 and c < len(P):
                d = (P[c] - P[a]).normalized()
                o += Vector((-d.y, d.x))
        o = o * (min(2 / max(o.length_squared, 1e-6), 1.6) if 0 < i < len(P) - 1 else 1) * t
        v += [(p.x, y0, p.y), (p.x + o.x, y0, p.y + o.y), (p.x + o.x, y1, p.y + o.y), (p.x, y1, p.y)]
    n = len(P)
    b.add(v, [(4 * i + j, 4 * i + 4 + j, 4 * i + 4 + (j + 1) % 4, 4 * i + (j + 1) % 4) for i in range(n - 1) for j in range(4)] + [(0, 1, 2, 3),
        (4 * n - 1, 4 * n - 2, 4 * n - 3, 4 * n - 4)], mat, m)


def shaped_gable(b, m, xc, w, z, h, face, st, window=None):
    """Curved Flemish gable with stone coping, ball and a small opening. m: wall frame."""
    a = w / 2
    left = [(-a, z), (-a, z + h * .16)] + [(-a + a * .34 * (1 - math.cos(t)),
        z + h * .16 + h * .30 * math.sin(t)) for t in [math.pi / 2 * i / 7 for i in range(1, 8)]]
    left += [(-a * .52, z + h * .56)] + [(-a * .52 + a * .20 * math.sin(t),
        z + h * .56 + h * .10 * (1 - math.cos(t))) for t in [math.pi / 2 * i / 4 for i in range(1, 5)]]
    top = [(a * .32 * -math.cos(t), z + h * .70 + a * .32 * math.sin(t)) for t in [math.pi * i / 12 for i in range(13)]]
    pts = [(xc + x, zz) for x, zz in left + top + [(-x, zz) for x, zz in left[::-1]]]
    n = len(pts)
    b.add([(x, -.02, q) for x, q in pts] + [(x, .30, q) for x, q in pts], [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))], face, m,
          uvs=[[pts[i] for i in range(n - 1, -1, -1)], pts])
    ribbon(b, pts[1:-1], .075, -.10, .36, st, m)
    zt = z + h * .70 + a * .32 + .07
    b.lathe([(.10, 0), (.11, .05), (.05, .09), (.05, .16), (.13, .26), (.13, .33), (.05, .44), (0, .50)], st, m @ T(xc, .13, zt), seg=12)
    for s in (-1, 1):
        b.lathe([(.09, 0), (.10, .05), (.05, .09), (.12, .20), (.10, .31), (0, .38)], st, m @ T(xc + s * (a - .08), .13, z + h * .16 + .06), seg=10)
    if window:
        r = window
        b.lathe([(r + .13, 0), (r + .13, .05), (r + .05, .09), (r, .05), (r, 0)], st, m @ T(xc, -.02, z + h * .36) @ R('X', 90), seg=28, cap=False)
        b.lathe([(0, .012), (r, .012)], M.old_glass(), m @ T(xc, -.02, z + h * .36) @ R('X', 90), seg=28, cap=False)
        b.box(-r, r, -.05, -.02, -.012, .012, white_paint(), m @ T(xc, 0, z + h * .36))
        b.box(-.012, .012, -.05, -.02, -r, r, white_paint(), m @ T(xc, 0, z + h * .36))


def back_and_roof(b, plan, back, z, mat, roof):
    """Rear and party walls, and a lead flat behind the parapet, so that the block is whole from every side."""
    ring = list(plan) + list(back)
    n = len(ring)
    k = len(plan)
    b.add([(x, y, zz) for zz in (0, z) for x, y in ring], [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(k - 1, n)], mat)
    b.add([(x, y, z - .35) for x, y in ring], [tuple(range(n))], roof)


def rainwater_pipe(b, m, x, z0, z1, mat, r=.045, hopper=True, y=-.09, shoe=.12):
    """Cast-iron downpipe with sockets, ears and a hopper head. m: wall frame."""
    b.tube([(x, y - shoe, z0), (x, y, z0 + .14), (x, y, z1)], r, mat, m, seg=10)
    z = z0 + .5
    while z < z1 - .3:
        b.tube([(x, y, z), (x, y, z + .09)], r + .014, mat, m, seg=10)
        b.box(x - r - .05, x + r + .05, y + .02, .01, z + .02, z + .065, mat, m)
        z += 1.83
    if hopper:
        b.add([(x - .09, y - .10, z1 - .04), (x + .09, y - .10, z1 - .04), (x + .09, 0, z1 - .04), (x - .09, 0, z1 - .04),
               (x - .18, y - .18, z1 + .22), (x + .18, y - .18, z1 + .22), (x + .18, 0, z1 + .22), (x - .18, 0, z1 + .22)],
              [(3, 2, 1, 0), (0, 1, 5, 4), (1, 2, 6, 5), (3, 0, 4, 7), (4, 5, 6, 7)], mat, m)
        b.box(x - .20, x + .20, y - .20, 0, z1 + .22, z1 + .27, mat, m)


def name_plate(b, m, w=.92, h=.42):
    """City of Westminster street nameplate, centre of its lower edge at m."""
    face = M.paint('#D9D7CE', name='Enamel, street plate', rough=.18, beads=.6, wear=0, grime=.3)
    ink, red = sign_black(), M.plain('#A31C1E', .35, name='Street plate red')
    b.bevel_box(-w / 2, w / 2, -.022, .012, 0, h, face, .006, m)
    lettering(b, 'CECIL', 'ArimoB', .115, ink, m @ T(-w * .24, -.022, h * .62), width=.33)
    lettering(b, 'COURT', 'ArimoB', .115, ink, m @ T(-w * .20, -.022, h * .27), width=.40)
    lettering(b, 'WC2', 'ArimoB', .115, red, m @ T(w * .27, -.022, h * .27), width=.27)
    lettering(b, 'CITY OF WESTMINSTER', 'Arimo', .034, red, m @ T(0, -.022, h * .08), width=w * .72, res=1)


# --------------------------------------------------------------------------
# shopfront pieces
# --------------------------------------------------------------------------
def glazing(b, x0, x1, z0, z1, y, fr, glass, transom=None, top=1, lights=1, f=.055, d=.04, m=None):
    """Shop window: frame, transom and bars around plain sheets of glass."""
    frame(b, x0, x1, z0, z1, y, f, d, fr, m)
    a0, a1, c0, c1 = x0 + f, x1 - f, z0 + f, z1 - f
    if transom:
        b.bevel_box(a0, a1, y - d - .01, y + d, transom - .035, transom + .035, fr, .006, m)
    zl = transom - .035 if transom else c1
    for i in range(1, lights):
        x = a0 + (a1 - a0) * i / lights
        b.bevel_box(x - .024, x + .024, y - d * .8, y + d * .8, c0, zl, fr, .005, m)
    if transom:
        for i in range(1, top):
            x = a0 + (a1 - a0) * i / top
            b.bevel_box(x - .018, x + .018, y - d * .8, y + d * .8, transom + .035, c1, fr, .005, m)
    b.quad((a0, y, c0), (a1, y, c0), (a1, y, c1), (a0, y, c1), glass, m)


def louvres(b, x0, x1, z0, z1, y, mat, pitch=.052, m=None):
    """Ventilator of sloping slats in a stallriser."""
    b.box(x0, x1, y + .03, y + .05, z0, z1, M.plain('#050505', .9, name='Vent dark'), m)
    n = int((z1 - z0) / pitch)
    for i in range(n):
        z = z0 + (z1 - z0) * i / n
        b.add([(x0, y, z), (x1, y, z), (x1, y + .035, z + pitch * .72), (x0, y + .035, z + pitch * .72), (x0, y + .004, z - .008),
            (x1, y + .004, z - .008)],
              [(0, 1, 2, 3), (4, 5, 1, 0)], mat, m)


def shell(b, x0, x1, y0, y1, z0, z1, wall, floor=None, ceil=None, m=None):
    """Inside faces of a room, open towards the street."""
    b.quad((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1), wall, m)
    b.quad((x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1), wall, m)
    b.quad((x1, y1, z0), (x1, y0, z0), (x1, y0, z1), (x1, y1, z1), wall, m)
    b.quad((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), floor or wall, m)
    b.quad((x0, y1, z1), (x1, y1, z1), (x1, y0, z1), (x0, y0, z1), ceil or wall, m)


def lamp(collection, name, kind, watts, temp, place, size=.1, aim=None, spread=None, blend=.6):
    """A real light. place and aim are court coordinates."""
    li = bpy.data.lights.new(name, kind)
    li.energy, li.color = watts, kelvin(temp)
    if kind == 'AREA':
        li.shape, li.size, li.size_y = 'RECTANGLE', size[0], size[1]
    else:
        li.shadow_soft_size = size
    if kind == 'SPOT': li.spot_size, li.spot_blend = math.radians(spread), blend
    ob = link(bpy.data.objects.new(name, li), collection)
    ob.location = place
    if aim is not None: ob.rotation_euler = (Vector(aim) - Vector(place)).to_track_quat('-Z', 'Y').to_euler()
    ob.visible_camera = False
    return ob


# --------------------------------------------------------------------------
# goods for the windows
# --------------------------------------------------------------------------
def loft(b, rings, n, mat, m=None, power=2.4, cap=True):
    """Closed body through superellipse rings (z, half width, half depth, y centre)."""
    v = []
    for z, a, c, y in rings:
        for k in range(n):
            t = 2 * math.pi * k / n
            cs, sn = math.cos(t), math.sin(t)
            v.append((a * math.copysign(abs(cs) ** (2 / power), cs), y + c * math.copysign(abs(sn) ** (2 / power), sn), z))
    F = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(len(rings) - 1) for k in range(n)]
    b.add(v, F, mat, m, smooth=True)
    if cap: b.add(v, [tuple(reversed(range(n))), tuple(range((len(rings) - 1) * n, len(rings) * n))], mat, m)


JACKET = [(.00, .262, .150, .0), (.10, .258, .150, .0), (.26, .222, .130, .0), (.36, .214, .124, .0), (.50, .242, .142, .005),
    (.62, .252, .140, .010),
          (.69, .244, .124, .014), (.74, .205, .100, .016), (.775, .135, .080, .018), (.80, .070, .066, .018)]


def dinner_jacket(name, cloth_col, facing='#0A0A0B', tie='#0A0A0B', shirt='#E4E1D8'):
    """Headless display form in evening dress on a turned stand. Origin at the foot."""
    b = Mesh(name)
    jk = M.plain(cloth_col, .82, name='Barathea ' + cloth_col, var=.12)
    satin = M.plain(facing, .28, name='Satin facing ' + facing, var=.05)
    lin = M.plain(shirt, .7, name='Dress shirt, white', var=.05); bow = M.plain(tie, .35, name='Bow tie ' + tie, var=.05)
    pole = M.metal('Brass stand', '#8C6A35', .3)
    m = T(0, 0, .62)
    loft(b, JACKET, 20, jk, m)
    loft(b, [(.785, .062, .060, .018), (.86, .056, .056, .016), (.885, .050, .050, .016), (.895, .015, .015, .016)], 12, lin, m)
    def front(x, z, lift):
        for (za, a0, c0, y0), (zb, a1, c1, y1) in zip(JACKET, JACKET[1:]):
            if za <= z <= zb:
                t = (z - za) / (zb - za); a, c, y = a0 + (a1 - a0) * t, c0 + (c1 - c0) * t, y0 + (y1 - y0) * t
                return y - c * max(0.0, 1 - min(1.0, abs(x) / a) ** 2.4) ** (1 / 2.4) - lift
        return -.05
    zs = [.36 + .43 * i / 9 for i in range(10)]
    def strip(inner, outer, mat, lift):
        for s in (-1, 1):
            v = [(s * f(z), front(f(z), z, lift), z) for z in zs for f in (inner, outer)]
            F = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(9)]
            b.add(v, F if s > 0 else [q[::-1] for q in F], mat, m, smooth=True)
    vee = lambda z: .004 + .078 * ((z - .36) / .43) ** .8                 # shirt front between the lapels
    lapel = lambda z: vee(z) + (.070 * math.sin(math.pi * min(1, (z - .36) / .30) / 2) if z < .655 else .046 - .10 * (z - .655))
    strip(lambda z: 0.0, vee, lin, .006)
    strip(vee, lapel, satin, .012)
    for z in (.42, .50, .58):
        b.sphere((0, front(0, z, .008), z), .006, satin, m, seg=6, rings=4)
    for s in (-1, 1):                                                     # butterfly bow, sleeves with a line of cuff
        b.add([(0, front(0, .775, .020), .792), (s * .062, front(.03, .775, .018), .812), (s * .066, front(.03, .775, .018), .764),
            (0, front(0, .775, .020), .780)], [(0, 1, 2, 3) if s < 0 else (3, 2, 1, 0)], bow, m)
        b.tube([(s * .215, .015, .715), (s * .262, .010, .60), (s * .286, -.008, .38), (s * .282, -.045, .19), (s * .268, -.078, .055)],
            [.050, .066, .056, .050, .046], jk, m, seg=10)
        b.tube([(s * .268, -.078, .055), (s * .266, -.082, .038)], .041, lin, m, seg=10)
        b.sphere((s * .075, front(.075, .33, .004), .30), .009, satin, m, seg=8, rings=5)
    b.add([(.105, front(.12, .60, .010), .585), (.150, front(.15, .60, .010), .590), (.147, front(.15, .60, .012), .622),
        (.128, front(.13, .60, .012), .612), (.112, front(.12, .60, .012), .628)], [(0, 1, 2, 3, 4)], lin, m)
    b.lathe([(.15, 0), (.15, .012), (.05, .035), (.016, .06), (.016, .60), (.03, .62)], pole, seg=16)
    return b.to_mesh(auto_smooth=45)


def shoe_mesh(name, col, length=.29, heel=.022, rough=.12):
    """One laced dress shoe, toe towards -y."""
    b = Mesh(name)
    mt = M.plain(col, rough, name='Patent leather ' + col, var=.0)
    st = [(-.5, .012, .020), (-.47, .036, .034), (-.38, .046, .042), (-.22, .050, .052), (-.05, .042, .078), (.12, .036, .094), (.30, .037, .096),
        (.45, .034, .092), (.5, .022, .080)]
    n = 10
    v = []
    for t, a, h in st:
        for k in range(n + 1):
            q = math.pi * k / n
            v.append((a * math.cos(q), t * length, heel * .6 + h * math.sin(q) ** .7))
    b.add(v, [(i * (n + 1) + k, i * (n + 1) + k + 1, (i + 1) * (n + 1) + k + 1, (i + 1) * (n + 1) + k) for i in range(len(st) - 1) for k in range(n)],
        mt, smooth=True)
    b.prism_z([(a * s, t * length) for s, rng_ in ((1, st), (-1, st[::-1])) for t, a, h in rng_], 0, heel * .6,
        M.plain('#1A1410', .5, name='Shoe sole'))
    return b.to_mesh(auto_smooth=50)


def suit_rail(b, x0, x1, y, z, m, r, cols=('#101114', '#16181D', '#0B0B0D', '#23201C')):
    """A rail of hanging jackets, seen edge-on in the dark of a shop."""
    b.tube([(x0, y, z), (x1, y, z)], .014, M.metal('Chrome rail', '#9A9C9E', .25), m, seg=8)
    x = x0 + .06
    while x < x1 - .06:
        c = M.plain(r.choice(cols), .85, var=.2)
        t, dz, w = r.uniform(.018, .032), r.uniform(-.03, .03), r.uniform(.20, .24)
        b.add([(x - t, y - w, z - .14 + dz), (x + t, y - w, z - .14 + dz), (x + t * .4, y, z - .05), (x - t * .4, y, z - .05),
            (x + t, y + w, z - .14 + dz), (x - t, y + w, z - .14 + dz),
               (x - t, y - w * .92, z - .92 + dz), (x + t, y - w * .92, z - .92 + dz), (x + t, y + w * .92, z - .92 + dz),
                   (x - t, y + w * .92, z - .92 + dz)],
              [(0, 1, 2, 3), (3, 2, 4, 5), (6, 7, 1, 0), (5, 4, 8, 9), (7, 8, 4, 2, 1), (9, 6, 0, 3, 5)], c, m)
        x += r.uniform(.055, .085)


def roller_shutter(b, x0, x1, z0, z1, y, mat, m=None):
    """Closed steel roller shutter with its bottom rail."""
    n = int((z1 - z0) / .085)
    prof = []
    for i in range(n):
        z = z0 + .10 + (z1 - z0 - .10) * i / n
        h = (z1 - z0 - .10) / n
        prof += [(y, z), (y - .016, z + h * .25), (y - .016, z + h * .65), (y, z + h * .92)]
    k = len(prof)
    b.add([(x0, a, z) for a, z in prof] + [(x1, a, z) for a, z in prof], [(i, k + i, k + i + 1, i + 1) for i in range(k - 1)], mat, m)
    b.bevel_box(x0, x1, y - .03, y + .02, z0, z0 + .10, mat, .008, m)
    for x in (x0, x1): b.box(x - .03, x + .03, y - .05, y + .03, z0, z1, mat, m)


# --------------------------------------------------------------------------
# south-west: Lipman & Sons
# --------------------------------------------------------------------------
SW_FLOORS = [(4.78, 6.75), (8.25, 10.25), (11.35, 13.00), (14.20, 15.45)]
SW_COURT = [(1.30, 1.0), (2.80, 1.0), (4.20, 1.0), (6.45, 1.0), (8.55, 1.0), (10.15, 1.0)]
SW_STREET = [(1.35, 1.0), (3.02, 1.0), (4.95, 1.0), (6.35, 1.0), (7.75, 1.0), (9.75, 1.0), (11.15, 1.0)]
SW_PIERS = [(.0, .60), (4.86, 5.76), (7.05, 7.95), (10.76, 11.36)]
SW_STREET_PIERS = [(.10, .72), (3.66, 4.30), (8.42, 9.08), (11.86, 12.5)]


def lipman_upper(b, W):
    """Four storeys of crimson brick and cream bands, swelling into a round bay over the corner."""
    br = brick('Crimson brick', '#7C2D1D', '#943C26', '#561F15', mortar='#6F5A49')
    st = cream_stone()
    rub = M.stone('Rubbed brick panel', '#75291E', '#471A13', .6)
    plan = inset(SW, WALL)
    court, splay, street = (Flat(p, q) for p, q in zip(plan, plan[1:]))
    bow = Bow(plan[1], plan[2], .62)
    top = SW_FLOORS[-1][1] + .30
    storeys(b, W, court, SW_COURT, SW_FLOORS, 4.42, top, br, st, ('SW', 'court'), lit={(1, 1): 'lit warm', (2, 4): 'lit amber'})
    storeys(b, W, street, SW_STREET, SW_FLOORS, 4.42, top, br, st, ('SW', 'street'), lit={(0, 2): 'lit pale', (2, 5): 'lit warm'})
    storeys(b, W, bow, [(.50, .62), (bow.w / 2, 1.0), (bow.w - .50, .62)], SW_FLOORS[1:], SW_FLOORS[0][1], top, br, st, ('SW', 'bow'), step=.22,
        lit={(0, 1): 'lit amber'})
    low = Mesh('piece')
    masonry(low, 0, splay.w, 4.42, SW_FLOORS[0][1] + .1, [], br)
    splay.put(b, low)
    for wall, spans in ((court, SW_PIERS), (street, SW_STREET_PIERS)):
        p = Mesh('piece')
        for x0, x1 in spans: pier(p, x0, x1, 4.42, top, br)
        for i, (x, w) in enumerate(SW_COURT if wall is court else SW_STREET):
            for (_, head), (sill, _) in zip(SW_FLOORS, SW_FLOORS[1:]):            # moulded panel under each upper window
                za, zb = head + .57, sill - .24
                for q in ((x - .46, x + .46, za, za + .035), (x - .46, x + .46, zb - .035, zb), (x - .46, x - .425, za, zb),
                    (x + .425, x + .46, za, zb)):
                    p.box(q[0], q[1], -.022, .01, q[2], q[3], rub, skip=('y+',))
                p.box(x - .17, x + .17, -.03, .01, za + .09, zb - .09, rub, skip=('y+',))
        wall.put(b, p)
    c_path, s_path = court.path(steps=[(a, c, .11) for a, c in SW_PIERS]), street.path(steps=[(a, c, .11) for a, c in SW_STREET_PIERS])
    line, base = chain(c_path, bow.path(), s_path), chain(c_path, splay.path(), s_path)
    sweep(b, base, string_course(4.56, .22, .15), st)
    for i, (sill, head) in enumerate(SW_FLOORS):
        sweep(b, line, band(head, .34, .03), st)
        if i < len(SW_FLOORS) - 1:
            sweep(b, line, string_course(head + .34, .16, .12), st)
            sweep(b, line, string_course(SW_FLOORS[i + 1][0] - .17, .17, .12), st)
    sweep(b, line, cornice(top, .62, .48), st)
    # soffit of the bay and the fluted shell that carries it
    z = SW_FLOORS[0][1]
    ring = bow.path(-.03)
    b.add([(x, y, z) for x, y in ring], [tuple(range(len(ring) - 1, -1, -1))], st)
    corbel_shell(b, splay.m @ T(splay.w / 2, 0, 0), .40, 1.12, .10, .60, z - .58, z, 17, st)
    # parapet, gables, stacks
    for wall in (court, bow, street):
        p = Mesh('piece')
        masonry(p, 0, wall.w, top + .60, top + 1.35, [], br, y=.10, step=.3 if wall is bow else None)
        wall.put(b, p)
    sweep(b, chain(court.path(.10), bow.path(.10), street.path(.10)), string_course(top + 1.35, .16, .09), st)
    shaped_gable(b, court.m @ T(0, .06, 0), 8.0, 3.4, top + .60, 3.0, br, st, window=.34)
    shaped_gable(b, street.m @ T(0, .06, 0), 6.4, 3.6, top + .60, 3.2, br, st, window=.36)
    stack, pot = stack_brick(), pot_clay()
    chimney(b, .12, .92, .5, 3.4, top, 21.0, stack, pot, st, 5, court.m)
    chimney(b, 4.9, 6.1, 3.4, 4.2, top, 20.4, stack, pot, st, 4, court.m)
    chimney(b, 11.2, 12.1, 1.2, 4.0, top, 20.8, stack, pot, st, 5, street.m)
    back_and_roof(b, chain(court.path(.02), splay.path(.02), street.path(.02)), [(-28.30, -17.20)], top + 1.2, M.stock_brick(), M.lead())
    ir = pipe_iron()
    rainwater_pipe(b, court.m @ T(0, -.11, 0), 5.05, 4.95, top - .1, ir)
    rainwater_pipe(b, court.m @ T(0, -.11, 0), 5.52, 4.62, top - .1, ir, r=.055, hopper=False)
    rainwater_pipe(b, street.m, 4.42, 4.7, top - .1, ir)
    # flagpole leaning out of the bay
    b.tube([tuple(bow.at(bow.w * .36) @ Vector(q)) for q in ((0, .1, 8.2), (0, -.35, 10.0), (0, -.72, 11.6))], [.045, .040, .030], white_paint(),
        seg=8)
    oculus(b, splay.m @ T(splay.w / 2, 0, 5.52), st)
    name_plate(b, court.m @ T(10.98, -.13, 4.98), w=.86)


def corbel_shell(b, m, w0, w1, s0, s1, z0, z1, flutes, mat):
    """Half-round bowl with gadroons, growing out of a flat wall to carry a bay."""
    rows, n = 9, flutes * 4
    v = []
    for i in range(rows + 1):
        t = i / rows
        q = math.sin(t * math.pi / 2)
        w, s, z = w0 + (w1 - w0) * q, s0 + (s1 - s0) * q, z0 + (z1 - z0) * (1 - math.cos(t * math.pi / 2)) ** .9
        for k in range(n + 1):
            a = math.pi * k / n
            f = 1 + .055 * (abs(math.sin(flutes * a)) - .5) * (1 if t < .93 else 0)
            v.append((-w * f * math.cos(a), -s * f * math.sin(a), z))
    b.add(v, [(i * (n + 1) + k, i * (n + 1) + k + 1, (i + 1) * (n + 1) + k + 1, (i + 1) * (n + 1) + k) for i in range(rows) for k in range(n)], mat,
        m, smooth=True)
    b.add(v[:n + 1], [tuple(range(n, -1, -1))], mat, m)


def oculus(b, m, st):
    """Oval window in a carved cartouche with scrolls, over the corner door. m: centre of the light."""
    rx, rz, n = .42, .47, 40
    prof = [(.0, .06), (.0, -.05), (.045, -.09), (.085, -.10), (.10, -.07), (.155, -.07), (.17, -.12), (.215, -.13), (.235, -.09), (.235, .0)]
    v = [((rx + o) * math.cos(2 * math.pi * k / n), y, (rz + o) * math.sin(2 * math.pi * k / n)) for o, y in prof for k in range(n)]
    b.add(v, [(i * n + (k + 1) % n, i * n + k, (i + 1) * n + k, (i + 1) * n + (k + 1) % n) for i in range(len(prof) - 1) for k in range(n)], st, m,
        smooth=True)
    disc = lambda y, s: [(rx * s * math.cos(2 * math.pi * k / n), y, rz * s * math.sin(2 * math.pi * k / n)) for k in range(n)]
    b.add(disc(.03, 1), [tuple(range(n))], M.old_glass(), m)
    b.add(disc(.30, 1.1), [tuple(range(n))], unlit(), m)
    wh = white_paint()
    for x0, x1, z0, z1 in ((-.20, -.176, -.21, .21), (.176, .20, -.21, .21), (-.20, .20, -.21, -.186), (-.20, .20, .186, .21),
                           (-.012, .012, .21, .46), (-.012, .012, -.46, -.21), (-.42, -.20, -.012, .012), (.20, .42, -.012, .012)):
        b.box(x0, x1, .0, .03, z0, z1, wh, m)
    # stepped back-plate
    half = [(0, -1.06), (.98, -1.06), (.98, -.62), (.84, -.62), (.84, -.36), (.70, -.36), (.70, -.14), (.60, -.14)]
    pts = half + [(-x, z) for x, z in half[::-1]]
    k = len(pts)
    b.add([(x, -.055, z) for x, z in pts] + [(x, .02, z) for x,
        z in pts], [tuple(range(k))] + [(i, k + i, k + (i + 1) % k, (i + 1) % k) for i in range(k)], st, m)
    for s in (-1, 1):                                                     # scrolls and leaves, carved in low relief
        for cx, cz, r0, a0, a1 in ((.66, -.48, .17, 100, -560), (.42, -.86, .14, 200, 760), (.80, -.86, .10, 60, -420), (.18, -.80, .09, -20, 420)):
            sp = [(s * x, -.062, z) for x, z in spiral(cx, cz, r0, r0 * .12, a0, a1, 26)]
            b.tube(sp, [.030 - .020 * i / 26 for i in range(27)], st, m, seg=6)
        for cx, cz, a in ((.55, -.70, 40), (.90, -.70, 100), (.30, -.98, 10), (.62, -.99, -10), (.74, -.27, 80), (.08, -.94, 75)):
            b.sphere((0, 0, 0), .075, st, m @ T(s * cx, -.055, cz) @ Matrix.Rotation(math.radians(-a * s), 4, 'Y'), seg=8, rings=5,
                squash=(1.5, .5, .55))
    b.bevel_box(-.13, .13, -.17, .02, .66, .92, st, .02, m)


def lipman_shop(b, home):
    """Dress-hire shop: green piers, white window frames, cream name board wrapped round the corner."""
    court, splay, street = (Flat(p, q) for p, q in zip(SW, SW[1:]))
    r = rng('lipman')
    green = M.paint('#2B3A55', rough=.22); pier = M.paint('#C8C8CB', name='Pier paint, pale grey', rough=.3); cream = M.paint('#EBE9E2', name='White sign panel', rough=.22, beads=.6, wear=0, grime=.5)
    wh, glass, ink = white_paint(), M.shop_glass(), sign_black()
    st = cream_stone()
    ply = M.plain('#8E7450', .5, name='Window bed, ply')
    dark = M.plain('#1B1A17', .85, name='Dark shop')
    pale = M.plain('#B9B4A4', .8, name='Shop wall, off-white')
    steel = M.metal('Kiosk shutter steel', '#77797B', .45)

    # --- court side: the old front with pilasters, then the 1960s piers
    m = court.m
    for x0, x1 in ((.03, .52), (1.58, 2.08)):
        b.bevel_box(x0, x1, -.05, .5, 0, 4.12, green, .008, m)
        collar(b, x0, x1, -.05, .3, [(.05, 0), (.05, .40), (.056, .41), (.056, .435), (.03, .46), (.03, .50), (.012, .53), (0, .54)], green, m)
        collar(b, x0, x1, -.05, .3, [(0, 3.12), (.014, 3.13), (.014, 3.18), (0, 3.19), (0, 3.36), (.02, 3.38), (.03, 3.42), (.055, 3.48),
            (.065, 3.50), (.065, 3.56), (.08, 3.57), (.08, 3.62), (.0, 3.64)], green, m)
    b.box(.5, 4.35, .02, .3, 3.62, 4.12, green, m)
    old = Flat((0, 0), (4.36, 0))
    sweep_m(b, old.path(steps=((.0, .55, .06), (1.55, 2.11, .06))), [(.0, 4.08), (.05, 4.09), (.06, 4.15), (.12, 4.18), (.22, 4.27), (.24, 4.29),
        (.24, 4.36), (.28, 4.38), (.28, 4.42), (-.02, 4.47)], st, m)
    red = M.stone('Red terracotta', '#5E1B17', '#2E0F0D', .5)
    for x0, x1 in ((.60, 1.52), (2.16, 4.30)):                            # scalloped terracotta apron above the old cornice
        b.box(x0, x1, .03, .08, 4.44, 4.60, red, m)
        n = max(2, int((x1 - x0) / .30))
        for i in range(n):
            xc = x0 + (x1 - x0) * (i + .5) / n
            b.tube([(xc + .15 * math.cos(math.radians(a)), .022, 4.585 - .10 * math.sin(math.radians(a))) for a in range(0, 181, 20)], .016, red, m,
                seg=5)
    for x in (.28, 1.83):
        b.bevel_box(x - .24, x + .24, -.10, .1, 4.42, 4.66, st, .012, m)
    # side entrance behind its iron gate
    ir = M.iron()
    b.box(.52, .56, .0, 1.0, 0, 3.62, green, m); b.box(1.54, 1.58, .0, 1.0, 0, 3.62, green, m); b.box(.52, 1.58, 1.0, 1.1, 0, .30, green, m)
    glazing(b, .56, 1.54, .10, 3.55, .98, wh, glass, transom=2.75, m=m)
    shell(b, .50, 1.60, .98, 2.2, .04, 3.6, pale, dark, m=m)
    for i in range(10):
        x = .60 + .90 * i / 9
        b.tube([(x, .06, .08), (x, .06, 1.38)], .010, ir, m, seg=6)
        b.lathe([(.010, 0), (.024, .03), (.0, .13)], ir, m @ T(x, .06, 1.38), seg=6, cap=False)
    for z in (.10, .52, 1.26): b.box(.57, 1.53, .048, .072, z, z + .035, ir, m)

    windows = [(2.08, 4.35, 3), (5.15, 6.20, 2), (7.05, 10.00, 3)]
    for x0, x1, top in windows:
        glazing(b, x0, x1, .60, 3.62, .10, wh, glass, transom=2.86, top=top, f=.06, m=m)
        mould(b, [(.02, .50), (-.03, .52), (-.045, .55), (-.045, .59), (.04, .615)], x0, x1, wh, m, back=.2)
        b.box(x0, x1, .10, .22, 0, .52, green, m)
        for v0, v1 in ((x0 + .12, x0 + .12 + (x1 - x0 - .30) / 2), (x1 - .12 - (x1 - x0 - .30) / 2, x1 - .12)):
            louvres(b, v0, v1, .10, .44, .065, green, m=m)
        b.box(x0 + .02, x1 - .02, .14, 1.15, .55, .60, ply, m)
        for x in (x0 + .03, x1 - .03): b.quad((x, .14, .6), (x, 1.15, .6), (x, 1.15, 3.6), (x, .14, 3.6), pale, m)
    for x0, x1 in ((4.35, 5.15), (6.20, 7.05), (10.00, court.w)):           # laminated piers with their joint line
        b.bevel_box(x0, x1, -.10, .4, .0, .997, pier, .006, m); b.bevel_box(x0, x1, -.10, .4, 1.003, 3.66, pier, .006, m)
    shell(b, 2.05, 11.35, 1.15, 5.0, .04, 3.75, dark, M.wood(), pale, m=m)
    for z in (1.95, 3.05):
        suit_rail(b, 2.3, 6.8, 2.4, z, m, r); suit_rail(b, 7.0, 11.0, 2.9, z, m, r)

    # --- the corner: double doors set back under the board
    s = splay.m
    mid = splay.w / 2
    d0, d1 = mid - .73, mid + .73
    for x0, x1 in ((-.02, d0), (d1, splay.w + .02)):
        b.bevel_box(x0, x1, -.10, .8, 0, .997, pier, .006, s); b.bevel_box(x0, x1, -.10, .8, 1.003, 3.66, pier, .006, s)
    b.box(d0, d1, .62, .72, 2.36, 2.95, green, s)
    b.box(d0, d1, -.05, .9, -.02, .045, step_stone(), s)
    glazing(b, d0, d1, 2.95, 3.62, .66, wh, glass, m=s)
    for x0, x1 in ((d0 + .02, mid), (mid, d1 - .02)):
        glazing(b, x0, x1, .06, 2.36, .66, M.paint('#1A1B1A', rough=.3), glass, transom=1.02, f=.075, m=s)
    for x in (mid - .06, mid + .06):
        b.tube([(x, .60, .95), (x, .585, .99), (x, .585, 1.40), (x, .60, 1.44)], .012, M.gold('Brass', rough=.22, col='#C9A24A'), s, seg=8)
    b.bevel_box(mid - .37, mid + .37, .30, .64, 2.42, 2.84, M.paint('#B9B7AE', name='Air conditioner, grey', rough=.4), .02, s)
    louvres(b, mid - .32, mid + .20, 2.47, 2.79, .285, M.plain('#8D8B84', .5), pitch=.03, m=s)
    shell(b, .3, splay.w - .3, .72, 2.4, .04, 3.7, dark, M.wood(), pale, m=s)

    # --- Charing Cross Road side
    t = street.m
    for x0, x1, top in ((.70, 3.05, 3), (3.55, 4.55, 2)):
        glazing(b, x0, x1, .60, 3.62, .10, wh, glass, transom=2.86, top=top, f=.06, m=t)
        mould(b, [(.02, .50), (-.03, .52), (-.045, .55), (-.045, .59), (.04, .615)], x0, x1, wh, t, back=.2)
        b.box(x0, x1, .10, .22, 0, .52, green, t); louvres(b, x0 + .15, x1 - .15, .10, .44, .065, green, m=t)
        b.box(x0 + .02, x1 - .02, .14, 1.0, .55, .60, ply, t)
    for x0, x1 in ((-.02, .70), (3.05, 3.55), (4.55, 5.00)):
        b.bevel_box(x0, x1, -.10, .4, .0, .997, pier, .006, t); b.bevel_box(x0, x1, -.10, .4, 1.003, 3.66, pier, .006, t)
    shell(b, .55, 4.75, 1.0, 3.2, .04, 3.75, dark, M.wood(), pale, m=t)
    suit_rail(b, .8, 4.6, 2.2, 2.0, t, r)
    for x0, x1 in ((5.05, 5.45), (6.45, 6.85)):                           # stone doorway to the chambers above
        b.bevel_box(x0, x1, -.08, .5, 0, 3.55, st, .012, t)
        collar(b, x0, x1, -.08, .3, [(.05, 0), (.05, .32), (.02, .38), (0, .40)], st, t)
        collar(b, x0, x1, -.08, .3, [(0, 3.30), (.03, 3.36), (.06, 3.46), (.06, 3.55)], st, t)
    b.box(5.0, 6.9, -.05, .5, 3.55, 4.15, st, t)
    mould(b, [(-.05, 4.10), (-.10, 4.14), (-.18, 4.24), (-.20, 4.34), (-.02, 4.42)], 5.0, 6.92, st, t, back=.3)
    arch = [(5.45, 2.6)] + [(5.95 - .5 * math.cos(math.radians(a)), 2.6 + .5 * math.sin(math.radians(a))) for a in range(0, 181, 12)] + [(6.45, 2.6)]
    b.add([(x, .0, z) for x, z in arch] + [(6.45, 0, 3.6), (5.45, 0, 3.6)], [tuple(range(len(arch))) + (len(arch), len(arch) + 1)], st, t)
    ribbon(b, arch[1:-1], .09, -.05, .3, st, t)
    b.box(5.45, 6.45, .30, .34, 0, 3.2, M.plain('#0D0C0B', .8, name='Doorway dark'), t)
    panel(b, 5.5, 5.93, .2, 2.4, .29, green, t)
    panel(b, 5.97, 6.4, .2, 2.4, .29, green, t)
    for x0, x1, col in ((6.95, 9.70, '#22282B'), (9.95, 12.35, '#3A2620')):   # two kiosks, shutters down
        fr = M.paint(col)
        for a in (x0, x1): b.bevel_box(a - .12, a + .12, -.06, .4, 0, 4.1, fr, .01, t)
        b.box(x0, x1, -.10, .3, 3.30, 4.05, fr, t)
        mould(b, [(-.10, 4.05), (-.16, 4.10), (-.26, 4.22), (-.26, 4.30), (-.02, 4.42)], x0 - .12, x1 + .12, st, t, back=.3)
        roller_shutter(b, x0 + .12, x1 - .12, .02, 3.30, .10, steel, t)

    # --- the board, one mitred box from the third pier round to the side street
    line = [court.at(4.35).translation.xy, SW[1], SW[2], street.at(5.02).translation.xy]
    sweep(b, line, [(-.02, 3.62), (.40, 3.62), (.40, 4.46), (-.02, 4.46)], cream)
    lip = M.paint('#23241F', name='Sign edge, dark', rough=.4)
    for z in (3.60, 4.45): sweep(b, line, [(.30, z), (.415, z), (.415, z + .03), (.30, z + .03)], lip)
    for q, xs in ((court, (4.36, 8.0)), (splay, (.0, mid, splay.w)), (street, (.02, 2.5, 5.0))):
        for x in xs: b.box(x - .006, x + .006, -.404, -.39, 3.63, 4.45, lip, q.m)
    lettering(b, 'FORMAL WEAR', 'ArimoB', .30, ink, m @ T(7.95, -.402, 3.88), width=4.45, spacing=1.35)
    lettering(b, 'LIPMAN & SONS', 'ArimoB', .285, ink, s @ T(mid, -.402, 3.87), width=2.16)
    for x in (-.02, splay.w + .02): lettering(b, '22', 'ArimoB', .085, ink, s @ T(x, -.402, 4.30))
    lettering(b, 'LIPMAN & SONS', 'ArimoB', .285, ink, t @ T(1.72, -.402, 3.87), width=2.5)
    for z, word in ((4.12, 'MENS'), (3.80, 'WEAR')): lettering(b, word, 'ArimoB', .15, ink, t @ T(3.95, -.402, z))
    b.sphere((4.22, -.02, 3.52), .055, M.paint('#8E1512', rough=.2), m, seg=12, rings=8, squash=(1, .8, .8))

    # --- evening dress on stands, shoes and boxes in the window beds
    C = coll(f'{home.name}, inside', home)
    black = dinner_jacket('Dinner jacket, black', '#0C0C0E'); ivory = dinner_jacket('Dinner jacket, ivory', '#CFC6AE', facing='#B9B097')
    olive = dinner_jacket('Smoking jacket, olive velvet', '#2C2C18', facing='#17170E')
    wine = dinner_jacket('Smoking jacket, wine', '#5C0F18', facing='#160507')
    red_tie = dinner_jacket('Dinner jacket, red bow', '#101013', tie='#8E1018')
    shoe = shoe_mesh('Patent shoe', '#060606')
    for me, x, y, turn, k in ((olive, 7.55, .72, 12, .98), (red_tie, 8.22, .46, -8, .93), (ivory, 8.86, .80, 6, 1.03), (black, 9.55, .52, -20, 1.0),
                              (black, 5.72, .55, 10, .98), (wine, 2.72, .75, 14, 1.0), (black, 3.40, .50, -6, .96), (ivory, 3.98, .80, -18, 1.0)):
        instance(me, C, matrix=m @ T(x, y, .60) @ R('Z', turn) @ S(k))
    for me, x, y, turn in ((black, 1.25, .55, 8), (red_tie, 1.95, .72, -5), (olive, 2.62, .50, -14), (black, 4.02, .55, 0)):
        instance(me, C, matrix=t @ T(x, y, .60) @ R('Z', turn))
    box = M.plain('#D8D3C4', .6, name='Shirt box, white'); lid = M.plain('#33201A', .4, name='Leather case')
    for wall, spans in ((court, windows), (street, ((.70, 3.05, 3), (3.55, 4.55, 2)))):
        for x0, x1, _ in spans:
            x = x0 + .22
            while x < x1 - .25:
                q = wall.m @ T(x, r.uniform(.24, .34), .60) @ R('Z', r.uniform(-25, 25))
                pick = r.random()
                if pick < .5:
                    for side in (-.055, .055): instance(shoe, C, matrix=q @ T(side, 0, 0))
                elif pick < .75: b.bevel_box(-.16, .16, -.11, .11, 0, r.uniform(.05, .09), box, .004, q)
                else: b.bevel_box(-.10, .10, -.07, .07, 0, .055, lid, .006, q)
                x += r.uniform(.26, .42)
    for x in (7.7, 8.5, 9.3):                                             # track spots; the middle one is on
        b.tube([(x, .24, 3.56), (x, .24, 3.46)], .008, wh, m, seg=6)
        b.lathe([(.035, 0), (.04, .02), (.04, .11), (.02, .13)], wh, m @ T(x, .22, 3.48) @ R('X', 196), seg=12)
    b.tube([(7.4, .24, 3.56), (9.7, .24, 3.56)], .014, wh, m, seg=6)
    lamp(home, 'L Lipman window spot', 'SPOT', 320, 3000, m @ Vector((8.5, .26, 3.36)), .035, aim=m @ Vector((8.62, .85, 1.45)), spread=84)


def sweep_m(b, path, prof, mat, m):
    """`sweep` in a wall frame instead of the plan."""
    p = Mesh('piece')
    sweep(p, path, prof, mat)
    b.merge(p, m)


# --------------------------------------------------------------------------
# ornament
# --------------------------------------------------------------------------
def leaf(b, m, w, h, out, mat):
    """Acanthus leaf rising from the origin and curling over towards -y."""
    rows = ((0, .62, .0), (.18, .95, .05), (.30, .80, .08), (.46, 1.0, .12), (.60, .82, .20), (.76, .92, .36), (.90, .66, .66), (.97, .44, .92),
        (.90, .22, 1.12))
    v = [(x * w * s, -o * out - c, t * h) for t, s, o in rows for x, c in ((-.5, -.006), (-.25, .006), (0, .014), (.25, .006), (.5, -.006))]
    b.add(v, [(5 * i + k, 5 * i + k + 1, 5 * i + 6 + k, 5 * i + 5 + k) for i in range(len(rows) - 1) for k in range(4)], mat, m, smooth=True)


def volute(b, m, r, mat, turns=1.6, thick=.022, side=1):
    """Scroll in the local x-z plane, outer end at the top."""
    pts = [(side * x, 0, z) for x, z in spiral(0, 0, r, r * .16, 90, 90 - 360 * turns, 22)]
    b.tube(pts, [thick * (1 - .45 * i / 22) for i in range(23)], mat, m, seg=6)
    b.sphere((0, 0, 0), r * .24, mat, m, seg=8, rings=5)


def capital_mesh(name, w, d, h, mat, flowers=False):
    """Corinthian pilaster capital, w wide and d deep. Origin at the bottom of the bell, on the wall plane."""
    b = Mesh(name)
    X = w / 2
    b.box(-X + .02, X - .02, -d + .02, .0, 0, h * .86, mat)
    collar(b, -X, X, -d, 0, [(0, -.03), (.018, -.022), (.022, -.010), (.018, .002), (0, .010)], mat, None)
    for z, n, lh, out, off in ((0, 3, h * .46, .07, 0), (h * .20, 4, h * .52, .10, .5)):
        for i in range(n):
            x = -X + w * (i + .5) / n
            leaf(b, T(x, -d + .01, z), w / n * 1.12, lh, out, mat)
        for s in (-1, 1): leaf(b, T(s * (X - .01), -d / 2, z) @ R('Z', 90 * s), d * 1.05, lh, out, mat)
    for s in (-1, 1):
        q = T(s * (X + .035), -d - .035, h * .72) @ R('Z', -45 * s)
        volute(b, q, h * .15, mat, thick=.020, side=s)
        b.tube([tuple(q @ Vector((s * -.10, .02, -h * .22))), tuple(q @ Vector((s * -.10, .0, h * .05))), tuple(q @ Vector((0, 0, h * .15)))], .015,
            mat, seg=6)
        volute(b, T(s * w * .10, -d - .025, h * .74), h * .085, mat, thick=.013, side=-s)
    n = 10                                                                # abacus with hollowed sides
    edge = [(-X - .07 + (w + .14) * i / n, -d - .075 + .045 * math.sin(math.pi * i / n)) for i in range(n + 1)] + [(X + .07, 0), (-X - .07, 0)]
    b.prism_z(edge, h * .88, h * .94, mat); b.prism_z([(x * 1.03, y - .012 if y < 0 else 0) for x, y in edge], h * .94, h, mat)
    b.sphere((0, -d - .045, h * .92), h * .10, mat, seg=10, rings=6, squash=(1, .6, 1))
    if flowers:
        for x, z in ((-.12, .62), (.10, .58), (0, .74), (.0, .46)):
            for k in range(5):
                a = 2 * math.pi * k / 5
                b.sphere((x * w * 1.6 + .030 * math.cos(a), -d - .075, h * z + .030 * math.sin(a)), .021, mat, seg=6, rings=4, squash=(1, .6, 1))
            b.sphere((x * w * 1.6, -d - .092, h * z), .014, mat, seg=6, rings=4)
    return b.to_mesh(auto_smooth=40)


def grotesque(name, mat):
    """Bearded mask with a leaf beard, of the kind Victorian ironfounders sold by the dozen. Faces -y, origin between the eyes."""
    b = Mesh(name)
    b.sphere((0, .015, .0), .118, mat, seg=20, rings=14, squash=(.92, .86, 1.16))
    b.tube([(0, -.092, .034), (0, -.118, -.006), (0, -.142, -.040), (0, -.112, -.056)], [.013, .017, .026, .012], mat, seg=9)
    b.sphere((0, -.092, -.098), .030, mat, seg=10, rings=6, squash=(1.2, .7, .5))
    for s in (-1, 1):
        at = lambda *q: (s * q[0], q[1], q[2])
        # scowling brow
        b.tube([at(.006, -.106, .026), at(.034, -.114, .038), at(.066, -.098, .060), at(.092, -.062, .058)], [.012, .019, .017, .008], mat, seg=8)
        b.sphere(at(.040, -.080, .012), .021, mat, seg=10, rings=7)
        b.tube([at(.018, -.094, .004), at(.040, -.103, -.006), at(.064, -.086, .006)], .006, mat, seg=5)
        b.sphere(at(.060, -.066, -.036), .040, mat, seg=10, rings=7, squash=(.9, .8, 1.0))
        b.sphere(at(.023, -.124, -.044), .015, mat, seg=8, rings=5)
        # moustache running out into scrolls
        b.tube([at(.006, -.128, -.066), at(.040, -.126, -.074), at(.078, -.104, -.102), at(.104, -.088, -.150)], [.012, .023, .020, .012], mat, seg=8)
        volute(b, T(*at(.128, -.084, -.176)), .040, mat, turns=1.5, thick=.013, side=s)
        for a, z, ln in ((205, -.085, .20), (228, -.060, .19), (252, -.030, .16)):
            leaf(b, T(*at(.030, -.066, z)) @ R('Y', s * -a), .085, ln, .035, mat)
        for a, ln in ((14, .115), (44, .110), (74, .095)):  # hair brushed up in locks
            leaf(b, T(*at(.030, -.052, .072)) @ R('Y', s * a), .062, ln, .045, mat)
    leaf(b, T(0, -.080, -.100) @ R('Y', 180), .090, .235, .045, mat); leaf(b, T(0, -.058, .086), .066, .110, .050, mat)
    return b.to_mesh(auto_smooth=50)


def console_cap(b, m, mat, top, w=.60, d=.50, h=.33):
    """Arched cap on the shop cornice: concave shoulders rising to a roll that runs back to the wall. m: its foot, on the wall plane."""
    X, zr, rr = w / 2, h + .075, .128
    side = [(X, 0), (X, .05)] + [(X - (X - .115) * math.sin(math.radians(a)), .05 + (h - .05) * (1 - math.cos(math.radians(a)))) for a in range(15,
        91, 15)]
    roll = [(rr * math.cos(math.radians(a)), zr + rr * math.sin(math.radians(a))) for a in range(-20, 201, 20)]
    out = side + roll + [(-x, z) for x, z in side[::-1]]
    n = len(out)
    b.add([(x, -d, z) for x, z in out] + [(x, .12, z) for x, z in out], [(i, n + i, n + i + 1, i + 1) for i in range(n - 1)], top, m, smooth=True)
    b.add([(x * .97, -d + .07, z) for x, z in out], [tuple(range(n))], mat, m)
    ribbon(b, out[::-1], .022, -d - .012, -d + .075, mat, m)
    b.bevel_box(-X - .03, X + .03, -d - .03, .12, -.02, .045, mat, .012, m)


def stone_window(p, W, wall, x, w, sill, head, st, key, lights=1, transom=None, top=None, jamb=.17, lintel=.26, ears=False, hood=False, kind=None,
    out=.035, mull=.15):
    """Window in a stone surround with mullions and an optional transom; fills it with sashes. p is in the wall frame."""
    x0, x1 = x - w / 2, x + w / 2
    for a, c in ((x0 - jamb, x0), (x1, x1 + jamb)): p.bevel_box(a, c, -out, REVEAL + .03, sill - .02, head + .01, st, .008)
    p.bevel_box(x0 - jamb, x1 + jamb, -out - .004, REVEAL + .03, head, head + lintel, st, .008)
    p.bevel_box(x0 - jamb - .05, x1 + jamb + .05, -out - .07, REVEAL, sill - .13, sill, st, .016)
    if ears:
        for a, c in ((x0 - jamb - .15, x0 - jamb + .01), (x1 + jamb - .01, x1 + jamb + .15)):
            p.bevel_box(a, c, -out + .004, .05, head - .10, head + lintel, st, .008)
            p.bevel_box(a, c, -out + .004, .05, sill - .12, sill + .30, st, .008)
    if hood:
        mould(p, [(-.03, head + lintel), (-.07, head + lintel + .02), (-.08, head + lintel + .06), (-.15, head + lintel + .10),
            (-.15, head + lintel + .15), (-.02, head + lintel + .19)], x0 - jamb - .06, x1 + jamb + .06, st, back=.05)
    lw = (w - mull * (lights - 1)) / lights
    zt = transom or head
    for i in range(lights - 1):
        a = x0 + lw + i * (lw + mull)
        p.bevel_box(a, a + mull, -out * .5, REVEAL + .03, sill, zt if top == 1 else head, st, .014)
    if transom: p.bevel_box(x0, x1, -out * .5, REVEAL + .03, transom - .06, transom + .06, st, .012)
    for i in range(lights):
        xc = x0 + lw / 2 + i * (lw + mull)
        k = kind or rng('kind', *key).choice(['dark', 'dark', 'net', 'blind', None])
        W.put(wall.at(xc, REVEAL - .05, sill), lw - .01, (transom - .06 if transom else head) - sill, (*key, i), kind=k)
        if transom:
            W.put(wall.at(xc, REVEAL - .04, transom + .06), lw - .01, head - transom - .06, (*key, i, 't'), cols=top or 1, style=casement,
                kind='dark' if not (k or '').startswith('lit') else k)


def lead_top(b, path, z, out, mat):
    """Lead apron dressed over a string course."""
    sweep(b, path, [(out + .006, z - .012), (out + .008, z + .004), (-.02, z + .035)], mat)


# --------------------------------------------------------------------------
# north-west: Street Burger
# --------------------------------------------------------------------------
NW_FLOORS = [(4.98, 7.72, 6.92), (9.10, 11.40, 10.72), (12.35, 14.0, None)]            # sill, head, transom
NW_COURT = [(3.35, 1.45, 1), (8.35, 2.45, 3)]                                           # centre, width, lights
NW_STREET = [(2.5, 2.45, 3), (6.05, 1.45, 1), (9.35, 1.45, 1)]
NW_BAY = (12.35, 1.35)                  # where the corner bay leaves the street wall and the court wall
NW_OUT = .36                            # how far it stands forward


def burger_upper(b, W):
    """Three tall storeys: red brick, cream-painted stone windows and a canted bay over the splay."""
    br = brick('Red brick, Charing Cross Road', '#86361F', '#A04729', '#602616', mortar='#7C6551')
    st = M.paint('#CFC7B2', name='Stone, painted cream', rough=.42, beads=.3, wear=.2, grime=.8)
    ld = M.lead()
    plan = inset(NW, WALL)
    street, splay, court = (Flat(p, q) for p, q in zip(plan, plan[1:]))
    top = 14.35
    for wall, bays, side, x0, x1, lit in ((street, NW_STREET, 'street', 0, NW_BAY[0], {(1, 1): 'lit warm', (2, 0): 'lit dim'}),
                                          (court, NW_COURT, 'court', NW_BAY[1], court.w, {(1, 0): 'lit warm', (2, 1): 'lit amber'})):
        p = Mesh('piece')
        holes = [(x - w / 2, x + w / 2, sill, head) for x, w, _ in bays for sill, head, _ in NW_FLOORS]
        masonry(p, x0, x1, 4.55, top, holes, br)
        for i, (x, w, n) in enumerate(bays):
            for fi, (sill, head, tr) in enumerate(NW_FLOORS):
                stone_window(p, W, wall, x, w, sill, head, st, ('NW', side, fi, i), lights=n, transom=tr, top=2 if n == 1 else 1, hood=fi < 2,
                    kind=lit.get((fi, i)))
        wall.put(b, p)
    # the bay: three cream faces with panelled strips, brick between the storeys
    bay = inset(NW, WALL - NW_OUT)
    a, d = street.at(NW_BAY[0], -NW_OUT).translation.xy, court.at(NW_BAY[1], -NW_OUT).translation.xy
    ring = [street.at(NW_BAY[0]).translation.xy, a, bay[1], bay[2], d, court.at(NW_BAY[1]).translation.xy]
    faces = [Flat(p, q) for p, q in zip(ring, ring[1:])]
    for k, wall in enumerate(faces):
        p = Mesh('piece')
        if k in (0, 4):
            masonry(p, 0, wall.w, 4.55, top, [], st)
        else:
            w = {1: .92, 2: 1.18, 3: .74}[k]
            x = wall.w / 2
            masonry(p, 0, wall.w, 4.55, top, [(x - w / 2, x + w / 2, s, h) for s, h, _ in NW_FLOORS], st)
            for fi, (sill, head, tr) in enumerate(NW_FLOORS):
                stone_window(p, W, wall, x, w, sill, head, st, ('NW', 'bay', fi, k), transom=tr, top=2, jamb=.10, lintel=.16,
                    kind={(0, 2): 'lit amber'}.get((fi, k)))
                for e in (.02, wall.w - .02):                             # moulded strips at the angles
                    s = 1 if e < 1 else -1
                    p.bevel_box(min(e, e + s * .20), max(e, e + s * .20), -.05, .02, sill - .05, head + .12, st, .012)
                    p.bevel_box(min(e + s * .05, e + s * .15), max(e + s * .05, e + s * .15), -.062, 0, sill + .25, head - .25, st, .010)
                    p.bevel_box(min(e, e + s * .22), max(e, e + s * .22), -.075, .02, head - .02, head + .12, st, .014)
        wall.put(b, p)
    line = chain(street.path()[:1], ring, court.path()[-1:])
    for sill, head, _ in NW_FLOORS[:2]:
        z = head + .52
        sweep(b, line, string_course(z, .13, .10), st); sweep(b, line, string_course(z + .42, .13, .10), st)
        for wall in faces:                                                # brick frieze between the two strings
            p = Mesh('piece'); masonry(p, 0, wall.w, z + .10, z + .44, [], br, y=-.02); wall.put(b, p)
    sweep(b, line, cornice(top, .80, .62), st); lead_top(b, line, top + .80, .62, gutter_iron())
    sweep(b, line, [(.52, top + .80), (.64, top + .80), (.64, top + .92), (.52, top + .92)], gutter_iron())
    # attic of brick behind the gutter, gables and stacks
    for wall in (street, splay, court):
        p = Mesh('piece'); masonry(p, 0, wall.w, top + .7, top + 2.6, [], br, y=.12); wall.put(b, p)
    sweep(b, chain(street.path(.12), splay.path(.12), court.path(.12)), string_course(top + 2.6, .18, .12), st)
    shaped_gable(b, street.m @ T(0, .08, 0), 3.1, 3.9, top + 1.6, 3.6, br, st, window=.42)
    shaped_gable(b, court.m @ T(0, .08, 0), 8.35, 3.7, top + 1.6, 3.5, br, st, window=.42)
    shaped_gable(b, splay.m @ T(0, .02, 0), splay.w / 2, 2.2, top + 2.4, 2.4, br, st, window=.26)
    stack, pot = stack_brick(), pot_clay()
    chimney(b, 11.9, 12.7, .45, 3.6, top, 21.4, stack, pot, st, 5, court.m); chimney(b, 5.2, 6.3, 3.2, 4.0, top, 20.6, stack, pot, st, 4, court.m)
    chimney(b, .2, 1.1, .6, 3.2, top, 21.0, stack, pot, st, 4, street.m)
    back_and_roof(b, chain(street.path(.02), splay.path(.02), court.path(.02)), [(-27.55, 18.6)], top + 2.4, M.stock_brick(), ld)
    cream_pipe = M.paint('#C9C2AE', rough=.4)
    rainwater_pipe(b, street.m, 11.55, 5.15, top - .15, cream_pipe); rainwater_pipe(b, court.m, 11.35, 5.0, top - .15, pipe_iron())
    name_plate(b, court.m @ T(1.98, -.015, 5.35), w=.86)


def block_sign(b, m, k=1.0, back=False):
    """STREET over BURGER, black letters on two white slabs. m: middle of the sign, facing -y."""
    face = M.plain('#DAD8D0', .35, name='Sign slab, white', var=.05); ink = sign_black()
    for z, word, dx in ((.02, 'STREET', .02), (-.29, 'BURGER', -.02)):
        b.bevel_box(-.42 * k + dx, .42 * k + dx, -.05, .0, z * k, (z + .27) * k, face, .006, m)
        for side in ((0, 180) if back else (0,)):
            lettering(b, word, 'Oswald', .185 * k, ink, m @ T(dx, -.025, 0) @ R('Z', side) @ T(0, -.025, (z + .045) * k), width=.72 * k, spacing=1.12)
    b.bevel_box(-.26 * k, .26 * k, -.045, -.005, -.36 * k, -.325 * k, face, .004, m)


def folded_awning(b, m, x0, x1, z, metal_, dark, pale, r):
    """Awning wound in for the night: cassette, front rail, elbow arms and a wet striped valance."""
    b.bevel_box(x0, x1, -.30, -.02, z, z + .15, metal_, .012, m)
    b.tube([(x0 + .02, -.33, z + .05), (x1 - .02, -.33, z + .05)], .032, metal_, m, seg=10)
    for x in (x0 + .25, x1 - .25):
        s = 1 if x < (x0 + x1) / 2 else -1
        b.tube([(x, -.10, z - .03), (x + s * .75, -.17, z - .05), (x + s * .06, -.27, z - .03)], .018, metal_, m, seg=8)
    n = int((x1 - x0) / .075)
    hang = [(x0 + (x1 - x0) * i / n, .012 * math.sin(i * .9) + r.uniform(-.006, .006)) for i in range(n + 1)]
    for i in range(n):
        (xa, wa), (xb, wb) = hang[i], hang[i + 1]
        b.add([(xa, -.345, z + .04), (xb, -.345, z + .04), (xb, -.352 + wb, z - .16 + wb), (xa, -.352 + wa, z - .16 + wa)], [(3, 2, 1, 0)],
            dark if i % 2 else pale, m, smooth=True)


def burger_shop(b, home):
    """Restaurant painted black from pavement to cornice, awning in, chairs up."""
    street, splay, court = (Flat(p, q) for p, q in zip(NW, NW[1:]))
    r = rng('burger')
    blk = M.paint('#0F1011', name='Black shopfront paint', rough=.30); glass, ld = M.shop_glass(), M.lead()
    tile = M.paint('#0B0C0E', rough=.12)
    m = court.m
    doors = [(1.05, 3.55), (4.15, 6.45), (7.05, 9.35)]
    # piers and fascia, one continuous belt round the corner
    for wall, spans in ((court, ((-.02, 1.05), (3.55, 4.15), (6.45, 7.05), (9.35, 9.95), (11.45, court.w))),
        (splay, ((-.02, .40), (splay.w - .40, splay.w + .02))),
                        (street, ((0, .8), (4.2, 5.0), (8.3, 9.1), (12.9, 14.02)))):
        for x0, x1 in spans:
            b.bevel_box(x0, x1, -.02, .5, .36, 3.50, blk, .010, wall.m)
            b.bevel_box(x0 - .02, x1 + .02, -.045, .5, 0, .36, tile, .010, wall.m)
    line = chain(street.path(), splay.path(), court.path())
    sweep(b, line, [(-.3, 3.36), (.02, 3.36), (.02, 3.48), (.05, 3.50), (.05, 3.56), (.03, 3.58), (.03, 4.20), (.06, 4.22), (.08, 4.27), (.14, 4.33),
        (.26, 4.42), (.34, 4.47), (.36, 4.50), (.36, 4.58), (.40, 4.60), (.40, 4.66), (.36, 4.68)], blk)
    sweep(b, line, [(.37, 4.675), (.37, 4.69), (-.08, 4.74)], ld)
    mask = grotesque('Mask, black', blk)
    for wall, x in ((court, 5.80), (court, 12.50), (street, 4.60), (street, .45)):
        q = wall.m @ T(x, 0, 4.60)
        console_cap(b, q, blk, blk)
        for y, z, wd in ((-.06, 4.18, .50), (-.12, 4.27, .54), (-.28, 4.40, .58)):
            b.bevel_box(-wd / 2, wd / 2, y - .13, .1, z - 4.60, z - 4.60 + .14, blk, .015, q)
        instance(mask, home, matrix=q @ T(0, -.44, .335) @ S(1.18))
    # folding windows
    def leaves(q, x0, x1, n):
        for i in range(n):
            a, c = x0 + (x1 - x0) * i / n, x0 + (x1 - x0) * (i + 1) / n
            glazing(b, a + .004, c - .004, .92, 3.36, .16, blk, glass, f=.062, d=.030, m=q)
            b.box(a + .03, c - .03, .128, .19, .62, .92, blk, q); panel(b, a + .05, c - .05, .20, .84, .128, blk, q)
        b.box(x0, x1, .125, .5, 0, .20, tile, q)
        b.bevel_box(x0, x1, .02, .20, .84, .92, blk, .012, q)
    for x0, x1 in doors: leaves(m, x0, x1, 4)
    for x0, x1, n in ((.8, 4.2, 5), (5.0, 8.3, 5), (9.1, 12.9, 6)): leaves(street.m, x0, x1, n)
    for q, x0, x1 in ((m, 9.95, 11.45), (splay.m, .40, splay.w - .40)):
        zc = (x0 + x1) / 2
        for a, c in ((x0, zc), (zc, x1)): glazing(b, a + .01, c - .01, .06, 2.45, .34, blk, glass, transom=.95, f=.085, m=q)
        glazing(b, x0, x1, 2.48, 3.36, .34, blk, glass, m=q)
        for s in (-1, 1):
            b.tube([(zc + s * .06, .28, .92), (zc + s * .06, .24, .98), (zc + s * .06, .24, 1.5), (zc + s * .06, .28, 1.56)], .013, handle_steel(), q,
                seg=8)
        b.box(x0, x1, -.04, .5, -.02, .06, step_stone(), q)
    # blinds, signs, menu case
    steel = M.metal('Awning arm, dark', '#33363A', .4)
    dark, pale = M.plain('#0E0F10', .9, name='Awning canvas, black'), M.plain('#8E8C86', .9, name='Awning canvas, pale stripe')
    folded_awning(b, m, .92, 4.10, 3.42, steel, dark, pale, r); folded_awning(b, m, 4.20, 9.45, 3.42, steel, dark, pale, r)
    block_sign(b, m @ T(1.75, -.045, 3.95), .92)
    block_sign(b, splay.m @ T(splay.w / 2, -.045, 3.95), .92)
    block_sign(b, street.m @ T(8.7, -.045, 3.95), .92)
    b.tube([(10.0, -.02, 4.32), (10.0, -.92, 4.32)], .016, steel, m, seg=8)
    block_sign(b, m @ T(10.0, -.48, 3.97) @ R('Z', 90) @ T(0, .025, 0), .88, back=True)
    for y in (-.25, -.72): b.tube([(10.0, y, 4.32), (10.0, y, 4.20)], .008, steel, m, seg=6)
    b.bevel_box(-.02 + 10.0, 10.02, -.10, .0, 4.22, 4.42, steel, .006, m)
    b.bevel_box(.30, .78, -.075, .0, 1.18, 1.82, steel, .008, m)
    b.quad((.335, -.078, 1.22), (.745, -.078, 1.22), (.745, -.078, 1.78), (.335, -.078, 1.78), M.plain('#C9BFA0', .5, name='Menu card'), m)
    for z, k in ((1.70, .30), (1.62, .24), (1.56, .30), (1.50, .20), (1.44, .28), (1.38, .26), (1.32, .18)):
        b.box(.54 - k / 2, .54 + k / 2, -.080, -.078, z, z + .016, M.plain('#2A2520', .6, name='Menu type'), m)
    burger_room(b, court, street, home, r)


def bistro_chair(name, mat):
    """Bent-metal cafe chair; origin on the floor under the seat."""
    b = Mesh(name)
    b.bevel_box(-.18, .18, -.18, .18, .44, .46, mat, .008)
    for sx in (-1, 1):
        b.tube([(sx * .20, -.20, 0), (sx * .165, -.16, .44)], .012, mat, seg=6)
        b.tube([(sx * .20, .22, 0), (sx * .165, .16, .44), (sx * .165, .21, .84)], .012, mat, seg=6)
    b.tube([(-.165, .21, .82), (-.10, .24, .86), (.10, .24, .86), (.165, .21, .82)], .012, mat, seg=6)
    b.bevel_box(-.06, .06, .205, .220, .46, .84, mat, .004)
    return b.to_mesh(auto_smooth=40)


def burger_room(b, court, street, home, r):
    """Dining room after closing: tables, upturned chairs, a bar with one row of bulbs left on."""
    m = court.m
    wall, floor, ceil = M.plain('#1C1A18', .8, name='Dining room wall'), M.wood('Worn floorboards', '#3A2616', '#20140B', .45), M.plain('#0F0F10', .8,
        name='Dining room ceiling')
    shell(b, .3, 11.4, .55, 6.4, .05, 3.6, wall, floor, ceil, m)
    shell(b, .9, 12.8, .55, 3.2, .05, 3.6, wall, floor, ceil, street.m)
    top, steel = M.plain('#2B2320', .35, name='Dark table top'), M.metal('Chair steel', '#6B6E70', .35)
    b.bevel_box(2.0, 9.6, 4.6, 5.2, .05, 1.10, M.wood('Bar front', '#3B2516', '#1F120A', .4), .02, m)
    b.bevel_box(1.9, 9.7, 4.5, 5.3, 1.10, 1.16, top, .01, m)
    for z in (1.55, 1.95, 2.35): b.box(2.2, 9.4, 6.05, 6.35, z, z + .03, top, m)
    for i in range(46):                                                   # bottles on the back shelves
        x, z = r.uniform(2.3, 9.3), r.choice([1.58, 1.98, 2.38])
        h = r.uniform(.22, .30)
        b.lathe([(.036, 0), (.036, h * .62), (.013, h * .78), (.013, h)], M.plain(r.choice(['#1E3A22', '#3A2A12', '#4B4A40', '#5A1A14']), .15,
            var=.05), m @ T(x, 6.18, z), seg=8)
    C = coll(f'{home.name}, inside', home)
    chair = bistro_chair('Cafe chair', steel)
    for x, y in ((1.9, 1.35), (3.1, 1.45), (4.9, 1.30), (6.1, 1.45), (7.9, 1.35), (9.0, 1.50), (3.6, 3.1), (6.3, 3.0), (8.6, 3.1)):
        b.lathe([(.22, 0), (.22, .015), (.03, .04), (.03, .70)], steel, m @ T(x, y, .05), seg=12)
        b.bevel_box(-.34, .34, -.34, .34, 0, .035, top, .006, m @ T(x, y, .76) @ R('Z', r.uniform(-4, 4)))
        for s in (-1, 1):
            instance(chair, C, matrix=m @ T(x + s * .17, y + r.uniform(-.05, .05), 1.26) @ R('Z', r.uniform(-20, 20) + 90 * s) @ R('X', 180))
    wire, bulb = M.plain('#0C0B0A', .6, name='Cable'), M.glow('Filament bulb, dim', temp=2050, strength=22, sample=False)
    for x in (2.6, 4.4, 6.2, 8.0):
        b.tube([(x, 4.75, 3.6), (x, 4.75, 2.42)], .006, wire, m, seg=5)
        b.lathe([(.0, 0), (.045, .035), (.05, .06), (.02, .12), (.02, .16)], bulb, m @ T(x, 4.75, 2.27), seg=10, cap=False)
    lamp(home, 'L Street Burger bar', 'POINT', 42, 2150, m @ Vector((5.3, 4.45, 2.35)), .15)
    lamp(home, 'L Street Burger corner', 'POINT', 9, 2250, street.m @ Vector((11.4, 1.9, 2.7)), .12)


# --------------------------------------------------------------------------
# north-east: Chipotle
# --------------------------------------------------------------------------
NE_FLOORS = [(5.16, 7.26, None), (8.42, 10.30, None), (11.62, 13.20, None)]
NE_COURT = [(1.62, .95, 1), (4.55, 2.00, 2), (8.25, 2.00, 2)]
NE_STREET = [(3.80, 2.00, 2)]
NE_BAY = (10.30, 1.45)
NE_OUT = .42
CHIPOTLE_PAINT = '#D9D4C9'              # off-white stone colour in July 2026; dark grey until the 2020s ('#2E3338')


def scroll_relief(b, m, w, h, mat, y=0.0, n=2):
    """Panel of carved scrollwork: mirrored spirals with leaves, low relief facing -y. m: panel centre."""
    for s in (-1, 1):
        for k in range(n):
            cx, cz, rad = w * (.13 + .24 * k), h * (.10 if k % 2 else -.10), h * (.34 - .04 * k)
            a0 = 90 if k % 2 else 270
            pts = [(s * (cx + (x - cx)), y - .012, z) for x, z in spiral(cx, cz, rad, rad * .16, a0, a0 + (430 if k % 2 else -430), 18)]
            b.tube(pts, [.017 - .009 * i / 18 for i in range(19)], mat, m, seg=5)
            b.sphere((s * cx, y - .012, cz), rad * .22, mat, m, seg=6, rings=4, squash=(1, .6, 1))
            for a in (30, 150, 260):
                px, pz = cx + rad * 1.05 * math.cos(math.radians(a)), cz + rad * 1.05 * math.sin(math.radians(a))
                b.sphere((0, 0, 0), h * .10, mat, m @ T(s * px, y - .008, pz) @ Matrix.Rotation(math.radians(-a * s), 4, 'Y'), seg=6, rings=4,
                    squash=(1.5, .30, .60))
    b.sphere((0, y - .02, 0), h * .13, mat, m, seg=8, rings=5, squash=(.8, .6, 1.4))


def modillions(b, wall, z, gap, mat, x0=0.0, x1=None, out=.42, h=.16):
    """Row of small brackets under a cornice."""
    x1 = x1 or wall.w
    n = max(1, round((x1 - x0) / gap))
    for i in range(n):
        x = x0 + (x1 - x0) * (i + .5) / n
        b.bevel_box(x - .055, x + .055, -out, .0, z, z + h, mat, .012, wall.at(0))


def mansard(b, plan, z0, z1, y0, y1, slate, roof, back):
    """Steep slated roof standing behind a parapet, with a lead flat on top."""
    lo, hi = inset(plan, y0), inset(plan, y1)
    for (a, c), (d, e) in zip(zip(lo, lo[1:]), zip(hi, hi[1:])):
        b.quad((*a, z0), (*c, z0), (*e, z1), (*d, z1), slate)
    b.add([(*p, z1) for p in list(hi) + list(back)], [tuple(range(len(hi) + len(back)))], roof)
    ends = [(lo[-1], hi[-1], back[0]), (back[-1], hi[0], lo[0])]
    for tri in ends:
        b.add([(*tri[0], z0), (*tri[1], z1 if tri[1] in hi else z0), (*tri[2], z0 if tri[2] in lo else z1), (*tri[2], z0)], [(0, 1, 2, 3)], slate)


def dormer(b, W, wall, x, w, sill, head, st, key, y=0.0, kind=None, gable=True):
    """Stone-fronted dormer with a small pediment, standing on the cornice."""
    p = Mesh('piece')
    X = w / 2 + .20
    masonry(p, x - X, x + X, sill - .45, head + .24, [(x - w / 2, x + w / 2, sill, head)], st, y=y)
    for a, c in ((x - X - .04, x - w / 2), (x + w / 2, x + X + .04)): p.bevel_box(a, c, y - .05, y + 1.8, sill - .45, head + .24, st, .012)
    p.bevel_box(x - X - .10, x + X + .10, y - .12, y + 1.8, head + .24, head + .38, st, .02)
    p.bevel_box(x - w / 2 - .06, x + w / 2 + .06, y - .08, y + .1, sill - .10, sill, st, .012)
    if gable:
        pts = [(x - X - .08, head + .38), (x + X + .08, head + .38), (x, head + .38 + X * .80)]
        p.add([(a, y - .06, z) for a, z in pts] + [(a, y + 1.8, z) for a, z in pts], [(0, 1, 2), (0, 2, 5, 3), (2, 1, 4, 5)], st)
        ribbon(p, [pts[0], pts[2], pts[1]], .07, y - .13, y + 1.8, st)
        p.lathe([(.05, 0), (.09, .08), (.06, .18), (0, .26)], st, T(x, y, pts[2][1] + .05), seg=8)
    wall.put(b, p)
    W.put(wall.at(x, y + .08, sill), w - .01, head - sill, key, kind=kind, spread=0)


def chipotle_upper(b, W):
    """Red brick with pale stone window cases and a two-storey terracotta oriel on the splay."""
    br = brick("Orange-red brick, St Martin's Lane", '#8E3D26', '#A54D30', '#6A2A19', mortar='#8A7560')
    st = M.paint('#CDBCA6', name='Stone, painted ivory', rough=.45, beads=.3, wear=.2, grime=.8)
    tc = M.stone('Pink terracotta', '#B58C74', '#7A5646', .5)
    ld, slate = M.lead(), slates()
    plan = inset(NE, WALL)
    court, splay, street = (Flat(p, q) for p, q in zip(plan, plan[1:]))
    top = 14.05
    for wall, bays, side, lit in ((court, NE_COURT, 'court', {(1, 1): 'lit warm', (2, 0): 'lit dim', (0, 2): None}),
        (street, NE_STREET, 'street', {(0, 0): 'lit amber'})):
        p = Mesh('piece')
        masonry(p, 0, wall.w, 4.60, top, [(x - w / 2, x + w / 2, a, c) for x, w, _ in bays for a, c, _ in NE_FLOORS], br)
        for i, (x, w, n) in enumerate(bays):
            for fi, (sill, head, tr) in enumerate(NE_FLOORS):
                stone_window(p, W, wall, x, w, sill, head, st, ('NE', side, fi, i), lights=n, ears=True, kind=lit.get((fi, i)))
        wall.put(b, p)
    p = Mesh('piece')
    masonry(p, 0, splay.w, 4.60, top, [(splay.w / 2 - .55, splay.w / 2 + .55, *NE_FLOORS[2][:2])], br)
    stone_window(p, W, splay, splay.w / 2, 1.10, *NE_FLOORS[2][:2], st, ('NE', 'splay', 2), ears=True)
    splay.put(b, p)
    # oriel
    out = inset(NE, WALL - NE_OUT)
    ring = [court.at(NE_BAY[0]).translation.xy, court.at(NE_BAY[0], -NE_OUT).translation.xy, out[1], out[2],
        street.at(NE_BAY[1], -NE_OUT).translation.xy, street.at(NE_BAY[1]).translation.xy]
    faces = [Flat(p, q) for p, q in zip(ring, ring[1:])]
    ztop = 10.86
    for k, wall in enumerate(faces):
        p = Mesh('piece')
        if k in (0, 4):
            masonry(p, 0, wall.w, 4.60, ztop, [], tc)
        else:
            w, x = {1: .80, 2: 1.25, 3: .80}[k], wall.w / 2
            masonry(p, 0, wall.w, 4.60, ztop, [(x - w / 2, x + w / 2, a, c) for a, c, _ in NE_FLOORS[:2]], tc)
            for fi, (sill, head, _) in enumerate(NE_FLOORS[:2]):
                stone_window(p, W, wall, x, w, sill, head, tc, ('NE', 'oriel', fi, k), jamb=.09, lintel=.14, transom=head - .55, top=2,
                    kind={(1, 2): 'lit pale'}.get((fi, k)))
                for e, s in ((.0, 1), (wall.w, -1)):                      # carved strips on the angles, on little corbels
                    a, c = sorted((e, e + s * .20))
                    p.bevel_box(a, c, -.07, .02, sill - .10, head + .16, tc, .012)
                    for j in range(7):
                        z = sill + .10 + (head - sill - .1) * j / 6.5
                        p.sphere(((a + c) / 2, -.075, z), .062, tc, seg=7, rings=5, squash=(1, .55, 1.25))
                        p.sphere(((a + c) / 2, -.085, z + .12), .034, tc, seg=6, rings=4, squash=(1, .6, 1))
                    p.bevel_box(a - .02, c + .02, -.12, .02, head + .14, head + .26, tc, .016)
                    p.bevel_box(a, c, -.10, .02, sill - .26, sill - .10, tc, .03)
            scroll_relief(p, T(x, -.005, 7.90), min(1.5, wall.w * .8), .42, tc, n=1 if wall.w < 1.6 else 2)
        wall.put(b, p)
    line, flat = chain(court.path()[:1], ring, street.path()[-1:]), chain(court.path(), splay.path(), street.path())
    b.add([(*q, 4.72) for q in ring], [tuple(range(len(ring) - 1, -1, -1))], tc)
    for z in (7.62, 8.02): sweep(b, line, string_course(z, .16, .13), st); lead_top(b, line, z + .16, .13, ld)
    for path in (court.part(0, NE_BAY[0]), street.part(NE_BAY[1], street.w)):
        sweep(b, path, string_course(10.86, .16, .13), st); lead_top(b, path, 11.02, .13, ld)
    sweep(b, ring, cornice(ztop, .48, .34), tc); lead_top(b, ring, ztop + .48, .34, ld)
    b.add([(*q, ztop + .46) for q in ring], [tuple(range(len(ring)))], ld)
    for k in (1, 2, 3):                                                   # pierced parapet over the oriel
        q = faces[k]
        n = round(q.w / .24)
        for i in range(n):
            b.lathe([(.05, 0), (.045, .03), (.07, .12), (.05, .24), (.035, .30), (.05, .34)], tc, q.at(q.w * (i + .5) / n, .02, ztop + .48), seg=8)
        b.bevel_box(-.02, q.w + .02, -.06, .10, ztop + .82, ztop + .92, tc, .015, q.m)
    sweep(b, flat, cornice(top, .86, .60), st)
    for wall in (court, splay, street): modillions(b, wall, top + .24, .42, st, out=.44, h=.13)
    gut = gutter_iron()
    sweep(b, flat, [(.48, top + .84), (.62, top + .84), (.62, top + .97), (.48, top + .97)], gut)
    # roof: slates, stone dormers, one shaped gable, the orange party-wall stack
    mansard(b, plan, top + .80, 17.3, .30, 1.75, slate, ld, [(36.0, 11.1), (24.3, 10.8)])
    back_and_roof(b, chain(court.path(.02), splay.path(.02), street.path(.02)), [(24.30, 10.80)], top + .85, M.stock_brick(), ld)
    for i, x in enumerate((2.3, 5.2, 8.4)):
        dormer(b, W, court, x, .95, 15.50, 16.95, st, ('NE', 'dormer', i), y=.10, kind='lit dim' if i == 1 else None)
    dormer(b, W, street, 3.8, .95, 15.50, 16.95, st, ('NE', 'dormer', 9), y=.10)
    shaped_gable(b, splay.m @ T(0, .06, 0), splay.w / 2, 2.0, top + .86, 3.0, br, st, window=.28)
    stack, pot = orange_brick(), pot_clay()
    chimney(b, .04, .84, .28, 3.5, top, 20.9, stack, pot, stack, 5, court.m)
    chimney(b, 6.5, 7.6, 3.6, 4.4, top + 2, 20.3, stack, pot, stack, 4, court.m)
    ir = pipe_iron()
    rainwater_pipe(b, court.m, 6.15, 5.0, top - .1, ir)
    for x in (6.55, 6.95): b.bevel_box(x - .03, x + .03, -.035, .01, 5.3, 6.95, ir, .008, court.m)       # iron straps of the old sign
    name_plate(b, court.m @ T(9.85, -.015, 5.05), w=.80)


def iron_pier(b, m, x, grey, cap, home):
    """Ironfounder's pier: panelled pedestal, fluted shaft, flower capital, flared neck. x is its centre."""
    q = m @ T(x, 0, 0)
    X = .28
    b.bevel_box(-X, X, -.07, .4, 0, 1.18, grey, .010, q)
    collar(b, -X, X, -.07, .3, [(.03, 0), (.03, .15), (.012, .18), (0, .19)], grey, q)
    collar(b, -X, X, -.07, .3, [(0, 1.14), (.014, 1.15), (.026, 1.19), (.026, 1.30), (.014, 1.34), (.0, 1.36), (-.012, 1.40), (-.050, 1.60),
        (-.050, 1.63), (-.034, 1.66), (-.034, 1.69), (-.052, 1.72), (-.062, 1.76)], grey, q, bottom=False)
    n, w, y0 = 5, .44, -.012
    pts = [(w / 2, .3), (-w / 2, .3), (-w / 2, y0)]
    for i in range(n):                                                    # five flutes
        cx = -w / 2 + .055 + (w - .11) * (i + .5) / n
        pts += [(cx + .024 * -math.cos(math.radians(a)), y0 + .020 * math.sin(math.radians(a))) for a in range(0, 181, 30)]
    pts.append((w / 2, y0))
    b.prism_z([(x_, y_) for x_, y_ in pts], 1.76, 3.40, grey, q)
    for z0, z1 in ((1.76, 1.94), (3.34, 3.42)): b.bevel_box(-w / 2 - .002, w / 2 + .002, y0 - .003, .3, z0, z1, grey, .004, q)
    instance(cap, home, matrix=q @ T(0, 0, 3.40))
    b.bevel_box(-.25, .25, -.10, .3, 3.70, 4.00, grey, .010, q)
    collar(b, -.25, .25, -.10, .3, [(0, 3.86), (.015, 3.88), (.02, 3.92), (.04, 3.96), (.05, 3.97), (.05, 4.01)], grey, q)
    b.add([(-.21, -.08, 4.01), (.21, -.08, 4.01), (.21, .2, 4.01), (-.21, .2, 4.01), (-.27, -.24, 4.40), (.27, -.24, 4.40), (.27, .2, 4.40),
        (-.27, .2, 4.40)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (3, 0, 4, 7), (4, 5, 6, 7), (3, 2, 1, 0)], grey, q)


def roundel(b, m, rad, faces=2):
    """Red enamel disc with lettering round the rim and a pepper in the middle. m: centre, facing -y."""
    red = M.paint('#9E1B1E', name='Enamel, red', rough=.16, beads=.7, wear=0, grime=.3); blk = sign_black(); white = sign_white()
    disc = lambda r0, r1, y, mat, q: b.lathe([(r1, y), (r0, y)] if r0 else [(r1, y), (0, y)], mat, q @ R('X', 90), seg=48, cap=False)
    b.lathe([(rad - .01, -.028), (rad, -.018), (rad, .018), (rad - .01, .028)], red, m @ R('X', 90), seg=48)
    for k in range(faces):
        q = m @ R('Z', 180 * k)
        disc(rad * .60, rad * .635, .0295, white, q); disc(0, rad * .60, .0292, blk, q); disc(rad * .955, rad * .975, .0295, white, q)
        t = q @ T(0, -.029, 0)
        ring_text(b, 'CHIPOTLE', 'ArimoB', rad * .20, rad * .795, 90, white, t, gap=1.6)
        ring_text(b, 'MEXICAN GRILL', 'ArimoB', rad * .15, rad * .795, 270, white, t, flip=True, gap=1.3)
        body = [(rad * x, -.004, rad * z) for x, z in bezier((.10, .22), (-.42, .20), (-.20, -.52), (.26, -.36), 16)]
        b.tube(body, [rad * (.020 + .110 * math.sin(math.pi * min(1, .10 + i / 16) ** 1.2) ** .8) for i in range(17)], white, t @ S(1, .06, 1),
            seg=10)
        b.tube([(rad * .10, -.004, rad * .22), (rad * .20, -.004, rad * .30), (rad * .22, -.004, rad * .44)], rad * .028, white, t @ S(1, .06, 1),
            seg=6)


def chipotle_shop(b, home):
    """Iron-and-timber front with tall panes, masks on the cornice and a red roundel. Stone white since 2026."""
    court, splay, street = (Flat(p, q) for p, q in zip(NE, NE[1:]))
    grey = M.paint(CHIPOTLE_PAINT, name='Shopfront paint, stone white', rough=.26); foot = M.paint('#4A4D4B', name='Plinth paint, dark grey', rough=.3)
    pale = M.paint('#CFCABE', name='Capital paint, stone white', rough=.4)
    glass, ld, r = M.shop_glass(), M.lead(), rng('chipotle')
    cap = capital_mesh('Iron capital with flowers', .42, .10, .30, pale, flowers=True)
    m = court.m
    piers = {0: (.34, 2.28, 8.02, 11.28), 1: (), 2: (.42, 5.72)}
    walls = (court, splay, street)
    for k, wall in enumerate(walls):
        for x in piers[k]: iron_pier(b, wall.m, x, grey, cap, home)
    # entablature: sign strip, bead, frieze, cornice breaking forward over the piers
    brk = {0: [(x - .30, x + .30, .14) for x in piers[0]], 2: [(x - .30, x + .30, .14) for x in piers[2]]}
    belt = chain(court.path(), splay.path(), street.path())
    sweep(b, belt, [(-.45, 3.44), (-.05, 3.44), (-.05, 3.78), (-.02, 3.79), (.0, 3.82), (.0, 3.86), (-.03, 3.88), (-.03, 4.36), (-.02, 4.40)], grey)
    sweep(b, chain(court.path(steps=brk[0]), splay.path(), street.path(steps=brk[2])),
          [(-.05, 4.36), (.0, 4.37), (.02, 4.42), (.08, 4.46), (.10, 4.50), (.20, 4.54), (.22, 4.57), (.22, 4.66), (.27, 4.68), (.27, 4.74),
              (.22, 4.76)], grey)
    sweep(b, chain(court.path(steps=brk[0]), splay.path(), street.path(steps=brk[2])), [(.235, 4.755), (.235, 4.77), (-.20, 4.82)], ld)
    mask = grotesque('Mask, stone white', M.paint('#CDC8BC', name='Mask paint, stone white', rough=.34))
    for wall, x in ((court, .34), (court, 2.28), (court, 8.02), (street, 5.72)):
        q = wall.m @ T(x, -.06, 4.74)
        console_cap(b, q, grey, ld); instance(mask, home, matrix=q @ T(0, -.44, .335) @ S(1.18))
    for x, turn in ((.02, 20), (splay.w - .02, -20)):                     # big acanthus scrolls under the corner
        q = splay.m @ T(x, -.10, 4.16) @ R('Z', turn)
        for s in (-1, 1): volute(b, q @ T(s * .09, 0, 0) @ R('Z', 90), .17, pale, thick=.045, side=1)
        leaf(b, q @ T(0, .0, -.50), .34, .52, .20, pale); leaf(b, q @ T(0, .04, -.30), .30, .40, .26, pale)
    # windows
    def light(q, x0, x1, bars_=()):
        for a, c in ((x0, x0 + .10), (x1 - .10, x1)):
            b.bevel_box(a, c, .02, .26, .56, 3.46, grey, .010, q)
            b.bevel_box(a + .03, c - .03, .005, .1, .7, 3.4, grey, .008, q)
        cuts = [x0 + .10, *bars_, x1 - .10]
        for a, c in zip(cuts, cuts[1:]):
            glazing(b, a + .02, c - .02, .74, 3.46, .16, grey, glass, transom=2.42 if c - a > 1.5 else None, f=.05, d=.03, m=q)
        for x in bars_:
            b.bevel_box(x - .08, x + .08, .02, .26, .56, 3.46, grey, .010, q)
            for d in (-.045, .0, .045): b.bevel_box(x + d - .012, x + d + .012, .005, .05, .8, 3.35, grey, .006, q)
        mould(b, [(.10, .56), (.0, .57), (-.03, .60), (-.03, .66), (.02, .72), (.06, .75)], x0, x1, grey, q, back=.3)
        b.box(x0, x1, .10, .3, 0, .57, grey, q); b.box(x0, x1, .05, .1, 0, .16, foot, q)
        n = max(1, round((x1 - x0) / 1.4))
        for i in range(n): panel(b, x0 + (x1 - x0) * i / n + .06, x0 + (x1 - x0) * (i + 1) / n - .06, .20, .52, .10, grey, q)
    light(m, 2.56, 7.74, (5.15,)); light(m, 8.30, 11.00); light(street.m, .72, 5.44, (3.08,))
    b.box(.62, 2.0, .24, .3, 0, 3.46, grey, m)                            # service door with louvres
    b.bevel_box(.70, 1.92, .16, .25, .06, 2.42, grey, .01, m); b.bevel_box(.62, 2.0, .08, .3, 2.42, 2.52, grey, .01, m)
    panel(b, .80, 1.82, .22, 1.0, .155, grey, m); louvres(b, .80, 1.82, 1.12, 2.32, .14, grey, m=m); louvres(b, .72, 1.90, 2.58, 3.38, .18, grey, m=m)
    q = splay.m                                                           # corner doors
    c = splay.w / 2
    for x0, x1 in ((.22, c), (c, splay.w - .22)): glazing(b, x0 + .01, x1 - .01, .05, 2.42, .42, grey, glass, transom=.95, f=.085, m=q)
    glazing(b, .22, splay.w - .22, 2.45, 3.46, .42, grey, glass, m=q)
    for x in (.0, splay.w - .22): b.bevel_box(x, x + .22, .0, .6, 0, 3.46, grey, .012, q)
    for s in (-1, 1):
        b.tube([(c + s * .06, .36, .92), (c + s * .06, .32, .98), (c + s * .06, .32, 1.5), (c + s * .06, .36, 1.56)], .013, handle_steel(), q, seg=8)
    b.box(.2, splay.w - .2, -.02, .6, -.02, .05, step_stone(), q)
    # small outlined name on the strip, metal wall lights, roundel on its arm
    white = sign_white()
    for wall, x in ((court, 3.75), (court, 6.4), (court, 9.65), (street, 2.0)):
        lettering(b, 'CHIPOTLE', 'ArimoB', .115, white, wall.m @ T(x, .047, 3.55), width=.72)
        k = [(-.44, .0), (-.42, -.075), (.42, -.075), (.44, .0), (.44, .10), (.42, .175), (-.42, .175), (-.44, .10)]
        b.tube([(x + a, .044, 3.555 + z + .01) for a, z in k], .008, white, wall.m, seg=5, closed=True)
    al = M.metal('Brushed aluminium', '#A8AAAC', .3)
    for x in (2.28, 8.02): b.bevel_box(x - .16, x + .16, -.17, -.02, 2.36, 2.56, al, .008, m)
    x, y = 1.98, -.62
    b.bevel_box(x - .02, x + .02, -1.08, .02, 4.02, 4.07, grey, .006, m); b.bevel_box(x - .05, x + .05, -.02, .02, 3.92, 4.17, grey, .006, m)
    for d in (-.25, .25): b.tube([(x, y + d, 4.03), (x, y + d, 3.82)], .008, grey, m, seg=6)
    roundel(b, m @ T(x, y, 3.44) @ R('Z', 90), .42)
    chipotle_room(b, court, street, home, r)


def chipotle_room(b, court, street, home, r):
    """Counter, stools and serving line, with everything lit: the one place in the street
    that says it is open tonight, until eleven."""
    m = court.m
    ply, stock, dark = M.wood('Oiled plywood', '#A8783C', '#8A5E2C', .45), M.stock_brick(), M.plain('#23272A', .7, name='Dining room, slate')
    steel, floor = M.metal('Counter steel', '#A6A8A8', .28), M.wood('Worn floorboards', '#3A2616', '#20140B', .45)
    shell(b, .3, 11.2, .45, 6.6, .04, 3.7, dark, floor, dark, m); shell(b, .5, 5.8, .45, 3.0, .04, 3.7, dark, floor, dark, street.m)
    b.box(2.5, 11.1, .5, 3.0, 3.30, 3.34, ply, m)
    for i in range(34):                                                   # drilled ceiling board
        for j in range(8):
            b.lathe([(.035, 0), (0, 0)], M.plain('#050505', .9, name='Vent dark'), m @ T(2.75 + i * .245, .75 + j * .28, 3.296) @ R('X', 180), seg=8,
                cap=False)
    for x in (5.15, 8.02): b.box(x - .22, x + .22, .42, .95, .04, 3.3, stock, m)
    b.bevel_box(3.0, 10.4, 1.65, 2.35, .92, .98, steel, .008, m); b.box(3.05, 10.35, 1.72, 2.28, .04, .92, steel, m)
    seat = M.plain('#9A6A34', .35, name='Bent-ply stool seat')
    st = Mesh('Counter stool')
    st.lathe([(.19, 0), (.19, .012), (.04, .03), (.03, .05), (.03, .66)], steel, seg=14)
    st.lathe([(.17, .66), (.185, .68), (.185, .72), (.165, .745), (0, .75)], seat, seg=20)
    me = st.to_mesh(auto_smooth=40)
    C = coll(f'{home.name}, inside', home)
    for i in range(11): instance(me, C, matrix=m @ T(3.3 + i * .66 + r.uniform(-.04, .04), 1.32, .04))
    b.bevel_box(3.2, 10.2, 1.84, 2.12, 2.48, 2.66, steel, .01, m)
    b.quad((3.3, 1.87, 2.478), (10.1, 1.87, 2.478), (10.1, 2.09, 2.478), (3.3, 2.09, 2.478),
        M.glow('Strip light over the counter', temp=3000, strength=26, sample=False), m)
    for x in (3.6, 6.7, 9.8): b.tube([(x, 1.98, 2.66), (x, 1.98, 3.3)], .008, steel, m, seg=6)
    b.bevel_box(2.6, 10.6, 4.3, 5.0, .04, 1.0, M.plain('#17191B', .5, name='Serving counter front'), .01, m)
    b.bevel_box(2.5, 10.7, 4.25, 5.1, 1.0, 1.05, steel, .008, m)
    b.box(2.6, 10.6, 6.45, 6.5, 1.0, 2.6, M.glazed_brick('Kitchen tile, white', base='#DAD8CE', L=.15, H=.075), m)
    red, white = M.plain('#8A2A16', .45, name='Menu board, chilli red'), sign_white()
    for x in (4.2, 6.4, 8.6):
        b.bevel_box(x - .95, x + .95, 4.55, 4.60, 2.45, 3.05, red, .006, m)
        for j in range(5): b.box(x - .8, x - .8 + r.uniform(.5, 1.3), 4.545, 4.55, 2.92 - j * .095, 2.945 - j * .095, white, m)
    for i in range(9):                                                    # downlights in the drilled board
        for j in (.95, 2.35):
            b.lathe([(.055, 0), (0, 0)], M.glow('Ceiling downlight', temp=3000, strength=60, sample=False), m @ T(3.1 + i * .92, j, 3.294) @ R('X', 180), seg=12, cap=False)
    lamp(home, 'L Chipotle counter', 'AREA', 130, 3000, m @ Vector((6.7, 1.98, 2.46)), (6.4, .2))
    lamp(home, 'L Chipotle ceiling', 'AREA', 210, 3000, m @ Vector((6.8, 1.65, 3.26)), (8.0, 1.8))
    lamp(home, 'L Chipotle serving line', 'AREA', 90, 3200, m @ Vector((6.6, 4.7, 3.5)), (7.6, .5))


# --------------------------------------------------------------------------
# south-east: Freed of London
# --------------------------------------------------------------------------
SE_FLOORS = [(5.12, 7.00, 6.40), (8.26, 10.16, 9.50), (10.98, 12.56, None)]
SE_COURT = [(1.95, 1.62, 2), (5.15, 2.46, 3), (8.62, 2.46, 3)]                          # x runs from the corner to the party wall
SE_STREET = [(2.0, 2.46, 3), (5.6, 2.46, 3), (9.2, 2.46, 3)]
FREED_PAINT = '#869484'                 # sage green in July 2026; white until 2024 or so ('#D3D0C6')
FREED_ARCHES = ((1.95, .80, 2.52, .80), (6.18, 2.22, 2.28, 1.02))                       # centre, half width, springing, rise
FREED_PIERS = ((.55, .52), (3.22, .60), (4.06, .0), (8.62, .62))                       # (left edge, width) along the court


def freed_upper(b, W):
    """Orange brick banded with buff stone, mullioned windows, a round bay on a fluted bowl at the corner."""
    br = brick("Rubbed red brick, St Martin's Lane", '#96432A', '#AD5534', '#6F2F1C', mortar='#9A8468', height=.0700)
    st = M.stone('Buff stone dressings, corner block', '#B59C76', '#6E5C42', .55)
    ld = M.lead()
    plan = inset(SE, WALL)
    street, splay, court = (Flat(p, q) for p, q in zip(plan, plan[1:]))
    bow = Bow(plan[1], plan[2], .58)
    top = 13.05
    for wall, bays, side, lit in ((court, SE_COURT, 'court', {(1, 2): 'lit warm', (2, 1): 'lit pale', (0, 0): 'curtains'}),
        (street, SE_STREET, 'street', {(1, 1): 'lit amber', (0, 0): 'lit warm'})):
        p = Mesh('piece')
        masonry(p, 0, wall.w, 4.38, top, [(x - w / 2, x + w / 2, a, c) for x, w, _ in bays for a, c, _ in SE_FLOORS], br)
        for i, (x, w, n) in enumerate(bays):
            for fi, (sill, head, tr) in enumerate(SE_FLOORS):
                stone_window(p, W, wall, x, w, sill, head, st, ('SE', side, fi, i), lights=n, transom=tr, top=1, jamb=.10, lintel=.10, out=.02,
                    mull=.17, kind=lit.get((fi, i)))
            p.box(x - w / 2 - .10, x + w / 2 + .10, -.03, .02, 4.40, 4.90, st, skip=('y+',))             # stone aprons
            for z0, z1 in ((7.72, 8.02), (10.36, 10.74)): p.box(x - w / 2 - .10, x + w / 2 + .10, -.025, .02, z0, z1, st, skip=('y+',))
        edges = sorted([0, wall.w] + [q for x, w, _ in bays for q in (x - w / 2 - .10, x + w / 2 + .10)])
        for x0, x1 in zip(edges[::2], edges[1::2]):                       # bands across the brick piers, pilaster strips
            for z in (6.30, 9.42): p.box(x0, x1, -.024, .02, z, z + .24, st, skip=('y+',))
            if x1 - x0 > .9: pier(p, x0 + .16, x1 - .16, 4.40, top, br, out=.07)
        wall.put(b, p)
    scroll_relief(b, court.m @ T(1.95, -.032, 4.65), 1.6, .42, st, n=2)
    name_plate(b, court.m @ T(.62, -.10, 4.46), w=.80, h=.40)
    # corner: round bay for two storeys, flat wall with one window above it
    zb = 10.90
    storeys(b, W, bow, [(.46, .56), (bow.w / 2, .92), (bow.w - .46, .56)], [f[:2] for f in SE_FLOORS[:2]], 4.10, zb, br, st, ('SE', 'bow'), step=.2,
        lit={(0, 1): 'lit warm'})
    p = Mesh('piece')
    masonry(p, 0, splay.w, 4.10, top, [(splay.w / 2 - .5, splay.w / 2 + .5, *SE_FLOORS[2][:2])], br)
    stone_window(p, W, splay, splay.w / 2, 1.0, *SE_FLOORS[2][:2], st, ('SE', 'splay', 2), jamb=.12, lintel=.12)
    splay.put(b, p)
    arc_ = bow.path()
    for x in (.0, .92, bow.w - .92, bow.w):                               # stone uprights between the lights of the bay
        for sill, head, _ in SE_FLOORS[:2]: b.bevel_box(-.09, .09, -.05, .05, sill - .1, head + .1, st, .015, bow.at(min(max(x, .06), bow.w - .06)))
    corbel_shell(b, splay.m @ T(splay.w / 2, 0, 0), .16, 1.10, .05, .58, 3.16, 4.10, 15,
        M.paint(FREED_PAINT, name='Freed stone paint', rough=.4, beads=.3, wear=.3))
    b.add([(*q, 4.10) for q in bow.path(-.05)], [tuple(range(14, -1, -1))], st)
    for z, h, o in ((4.10, .16, .06), (4.94, .20, .14), (7.06, .16, .10), (8.08, .18, .14), (10.24, .16, .08)):
        sweep(b, arc_, string_course(z, h, o), st)
    for k in range(5): scroll_relief(b, bow.at(bow.w * (k + .5) / 5, -.01, 4.60), .50, .36, st, n=1)
    sweep(b, arc_, cornice(zb - .10, .46, .32), st); lead_top(b, arc_, zb + .36, .32, ld)
    b.add([(*q, zb + .34) for q in arc_], [tuple(range(15))], ld)
    sweep(b, bow.path(.10), [(-.05, zb + .3), (.06, zb + .3), (.06, zb + .72), (.12, zb + .76), (.12, zb + .84), (-.05, zb + .86)], st)
    for k in range(4): b.lathe([(.07, 0), (.05, .05), (.10, .16), (.08, .26), (0, .34)], st, bow.at(bow.w * (k + .5) / 4, .06, zb + .86), seg=10)
    # strings and the two heavy cornices
    full = chain(street.path(), splay.path(), court.path())
    for path in (street.path(), court.path()):
        sweep(b, path, string_course(4.90, .20, .13), st); sweep(b, path, cornice(7.10, .56, .40), st); lead_top(b, path, 7.66, .40, ld)
        sweep(b, path, string_course(8.06, .18, .12), st); sweep(b, path, string_course(10.78, .18, .12), st)
    for wall in (street, court): modillions(b, wall, 7.24, .46, st, out=.28, h=.10)
    sweep(b, full, band(top - .22, .22, .03), st); sweep(b, full, cornice(top, .92, .72), st); lead_top(b, full, top + .92, .72, ld)
    for wall in (street, splay, court): modillions(b, wall, top + .24, .40, st, out=.52, h=.15)
    # attic: brick with stone bands, round-headed gables
    for wall in (street, splay, court):
        p = Mesh('piece'); masonry(p, 0, wall.w, top + .8, top + 2.3, [], br, y=.16)
        for z in (top + 1.2, top + 1.75): p.box(0, wall.w, .14, .17, z, z + .16, st)
        wall.put(b, p)
    sweep(b, chain(street.path(.16), splay.path(.16), court.path(.16)), string_course(top + 2.3, .18, .12), st)
    for wall, x, w in ((court, 3.0, 3.6), (court, 8.0, 3.8), (street, 2.6, 3.8), (street, 8.0, 3.8)):
        shaped_gable(b, wall.m @ T(0, .13, 0), x, w, top + 1.2, 3.7, br, st)
        dormer(b, W, wall, x, 1.05, top + 1.25, top + 2.75, st, ('SE', 'gable', wall is court, x), y=.06, gable=False,
            kind='lit warm' if (wall is court and x < 5) else None)
    shaped_gable(b, splay.m @ T(0, .10, 0), splay.w / 2, 2.1, top + 2.2, 2.4, br, st, window=.26)
    stack = M.red_brick('Chimney brick, plum', a='#5C3A30', b='#6B463A', c_='#44281F', gloss=.6); pot = pot_clay()
    quoin = orange_brick()
    chimney(b, 9.98, 10.82, .5, 3.8, top, 21.9, stack, pot, st, 5, court.m)
    for x0, x1 in ((9.96, 10.12), (10.70, 10.84)): b.box(x0, x1, .48, .62, top, 20.9, quoin, court.m)
    chimney(b, 5.0, 6.2, 3.4, 4.2, top + 1, 20.6, stack, pot, st, 4, court.m)
    chimney(b, .3, 1.3, .8, 3.4, top + 1, 20.9, stack, pot, st, 4, street.m)
    back_and_roof(b, chain(street.path(.02), splay.path(.02), court.path(.02)), [(26.95, -14.4), (28.0, -16.15)], top + 2.2, M.stock_brick(), ld)


def arched_front(b, m, x0, x1, arches, z1, mat, y, depth, joint, key):
    """Wall panel pierced by elliptical arches, with cut voussoirs and a keystone over each."""
    n = 28
    x = x0
    for xc, a, spring, rise in arches:
        b.quad((x, y, 0), (xc - a, y, 0), (xc - a, y, z1), (x, y, z1), mat, m)
        pts = [(xc - a * math.cos(math.pi * i / n), spring + rise * math.sin(math.pi * i / n)) for i in range(n + 1)]
        v = [(px, y, pz) for px, pz in pts] + [(px, y, z1) for px, _ in pts]
        b.add(v, [(i, i + 1, n + 2 + i, n + 1 + i) for i in range(n)], mat, m)
        rim = [(xc - a, 0)] + pts + [(xc + a, 0)]
        k = len(rim)
        b.add([(px, y, pz) for px, pz in rim] + [(px, y + .06, pz) for px, pz in rim] , [(i, i + 1, k + i + 1, k + i)[::-1] for i in range(k - 1)],
            mat, m)
        soft = [(xc + (px - xc) * (1 - .055 / a), pz - (.055 if pz > spring else 0)) for px, pz in rim]         # stepped inner order
        b.add([(px, y + .06, pz) for px, pz in rim] + [(px, y + .06, pz) for px, pz in soft] + [(px, y + depth, pz) for px, pz in soft],
              [(i, i + 1, k + i + 1, k + i)[::-1] for i in range(k - 1)] + [(k + i, k + i + 1, 2 * k + i + 1, 2 * k + i)[::-1] for i in range(k - 1)],
                  mat, m, smooth=True)
        cuts = max(6, int(a * 7))
        for i in range(1, cuts):                                          # joints between the voussoirs
            t = math.pi * i / cuts
            if abs(t - math.pi / 2) < .12: continue
            px, pz = xc - a * math.cos(t), spring + rise * math.sin(t)
            d = Vector((-math.cos(t) / a, math.sin(t) / rise)).normalized()
            ln = min(.62, (z1 - .30 - pz) / max(d.y, .25))
            if ln > .12:
                q = m @ T(px + d.x * ln / 2, y, pz + d.y * ln / 2) @ Matrix.Rotation(math.atan2(d.x, d.y), 4, 'Y')
                b.box(-.008, .008, -.003, .01, -ln / 2 + .03, ln / 2, joint, q)
        zc = spring + rise
        b.add([(xc - .07, y - .10, zc - .06), (xc + .07, y - .10, zc - .06), (xc + .11, y - .13, zc + .34), (xc - .11, y - .13, zc + .34),
               (xc - .07, y + .1, zc - .06), (xc + .07, y + .1, zc - .06), (xc + .11, y + .1, zc + .34), (xc - .11, y + .1, zc + .34)],
              [(0, 1, 2, 3), (1, 5, 6, 2), (4, 0, 3, 7), (3, 2, 6, 7), (5, 1, 0, 4)], key, m)
        x = xc + a
    b.quad((x, y, 0), (x1, y, 0), (x1, y, z1), (x, y, z1), mat, m)


def arched_window(b, m, xc, a, spring, rise, y, blk, glass, sill=.62, mulls=(), transom=None):
    """Black timber window filling an arch, on a pierced iron grating."""
    n = 28
    a, rise = a - .06, rise - .06
    top = lambda x: spring + rise * math.sqrt(max(0.0, 1 - ((x - xc) / a) ** 2))
    pts = [(xc - a, sill)] + [(xc - a * math.cos(math.pi * i / n), spring + rise * math.sin(math.pi * i / n)) for i in range(n + 1)] + [(xc + a,
        sill)]
    ribbon(b, pts, -.085, y - .05, y + .05, blk, m)
    b.add([(x, y, z) for x, z in pts], [tuple(range(len(pts) - 1, -1, -1))], glass, m)
    for x in mulls: b.bevel_box(x - .04, x + .04, y - .05, y + .05, sill, top(x), blk, .008, m)
    if transom:
        w = a * math.sqrt(max(0, 1 - max(0, (transom - spring) / rise) ** 2))
        b.bevel_box(xc - w, xc + w, y - .045, y + .045, transom - .03, transom + .03, blk, .008, m)
    mould(b, [(y - .06, sill - .10), (y - .14, sill - .08), (y - .14, sill - .02), (y - .08, sill + .02)], xc - a - .05, xc + a + .05, blk, m,
        back=y + .1)
    b.box(xc - a, xc + a, y - .02, y + .02, 0, sill - .1, M.plain('#050505', .9, name='Vent dark'), m)
    b.box(xc - a, xc + a, y - .07, y + .0, .0, .07, blk, m)
    k = int(2 * a / .085)
    for i in range(k):                                                    # lattice of lozenges
        x = xc - a + 2 * a * (i + .5) / k
        for s in (-1, 1):
            b.add([(x - .042 * s - .007, y - .035, .07), (x - .042 * s + .007, y - .035, .07), (x + .042 * s + .007, y - .035, sill - .1),
                (x + .042 * s - .007, y - .035, sill - .1)], [(0, 1, 2, 3)], blk, m)
    for z in (.20, .36): b.box(xc - a, xc + a, y - .04, y - .03, z, z + .014, blk, m)


def pointe_shoe(name, satin, sole):
    """Satin ballet shoe standing on its box, sole towards +y; origin at the tip."""
    b = Mesh(name)
    st = [(.0, .020, .017, .0), (.012, .027, .023, .0), (.05, .034, .031, -.002), (.09, .037, .033, -.003), (.13, .032, .028, .002),
        (.17, .025, .022, .008), (.205, .025, .021, .008), (.228, .020, .017, .006), (.236, .008, .007, .006)]
    loft(b, st, 14, satin, power=2.2)
    b.add([(x * w, .024 + .010 * math.sin(z * 14), z) for z, w in ((.06, .010), (.11, .016), (.16, .011), (.20, .012)) for x in (-1, 1)],
        [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(3)], sole)
    b.add([(.020 * math.cos(2 * math.pi * k / 10), -.028 + .004 * math.sin(4 * math.pi * k / 10),
        .135 + .048 * math.sin(2 * math.pi * k / 10)) for k in range(10)], [tuple(range(10))], M.plain('#6B4B3C', .8, name='Shoe lining'))
    return b.to_mesh(auto_smooth=50)


def tutu(name, col, bodice, r, layers=6, rad=.46):
    """Classical pancake tutu on a dress form: boned bodice and layers of pleated net."""
    b = Mesh(name)
    net, sat = cloth('Tulle ' + col, col, sheer=.42, gloss=.9), M.plain(bodice, .35, name='Bodice satin ' + bodice, var=.1)
    body = [(.86, .165, .105, .0), (.93, .125, .088, .0), (.99, .118, .084, .0), (1.08, .145, .104, -.006), (1.16, .160, .125, -.012),
        (1.215, .150, .100, -.006)]
    loft(b, body, 20, sat)
    linen = M.plain('#B9A98C', .8, name='Dress form, linen')
    loft(b, [(1.21, .148, .092, .0), (1.27, .140, .070, .0), (1.32, .090, .055, .0), (1.345, .052, .048, .0), (1.42, .048, .046, .0),
        (1.43, .02, .02, .0)], 16, linen)
    for s in (-1, 1): b.tube([(s * .085, -.105, 1.205), (s * .098, -.075, 1.29), (s * .100, .0, 1.335), (s * .085, .075, 1.27)], .008, sat, seg=5)
    seg = 96
    for k in range(layers):
        z0, tilt, R0 = .885 - .012 * k, .05 - .040 * k, rad * (1 - .055 * k) if k else rad
        v = []
        ph = r.uniform(0, 6)
        for j, t in enumerate((0, .35, .7, 1.0)):
            for i in range(seg):
                a = 2 * math.pi * i / seg
                rr = .145 + (R0 - .145) * t
                w = .016 * t * math.sin(a * 24 + ph + k) + .008 * t * math.sin(a * 7 + ph * 2)
                v.append((rr * math.cos(a), rr * .98 * math.sin(a), z0 + tilt * t - .05 * t * t + w))
        b.add(v, [(j * seg + i, j * seg + (i + 1) % seg, (j + 1) * seg + (i + 1) % seg, (j + 1) * seg + i) for j in range(3) for i in range(seg)],
            net, smooth=True)
    b.lathe([(.16, 0), (.16, .012), (.05, .035), (.015, .06), (.015, .88)], M.metal('Brass stand', '#8C6A35', .3), seg=16)
    gem = M.plain('#E6DFC8', .15, name='Sequins', metallic=.6)
    for i in range(26):
        b.sphere((.11 * math.sin(i * 2.4) * (1 - .3 * (i % 3)), -.108 - .012 * (i % 2), .95 + .24 * (i / 26)), .006, gem, seg=5, rings=3)
    return b.to_mesh(auto_smooth=60)


def freed_shop(b, home):
    """White-painted stone with black joints, bronze capitals and black timber arches; dancewear in soft light."""
    street, splay, court = (Flat(p, q) for p, q in zip(SE, SE[1:]))
    white = M.paint(FREED_PAINT, name='Freed stone paint', rough=.4, beads=.3, wear=.3)
    blk = M.paint('#0C0C0D', name='Black joinery paint', rough=.24)
    bronze = M.gold('Bronze paint, capitals', rough=.42, col='#7A5426'); tan = M.stone('Keystone, buff', '#A88D62', '#6B583A', .55)
    glass, ld, r, joint = M.shop_glass(), M.lead(), rng('freed'), M.plain('#17171A', .7, name='Joint, black')
    m = court.m
    cap = {w: capital_mesh(f'Bronze capital {w:.2f}', w, .13, .40, bronze) for w in (.52, .60, .62)}

    def rusticated(q, x, w):
        """Pilaster of white blocks with black joints, bronze capital, plain shaft and impost."""
        b.bevel_box(x - .035, x + w + .035, -.165, .3, 0, .37, blk, .012, q)
        collar(b, x, x + w, -.13, .2, [(.035, .36), (.030, .39), (.012, .42), (.0, .44)], blk, q)
        z, h = .44, .328
        for i in range(5):
            b.bevel_box(x, x + w, -.13, .2, z, z + h - .034, white, .014, q)
            b.box(x + .012, x + w - .012, -.108, .2, z + h - .036, z + h + .002, joint, q)
            z += h
        b.bevel_box(x + .02, x + w - .02, -.115, .2, z - .034, z + .02, white, .006, q)
        instance(cap[w], home, matrix=q @ T(x + w / 2, .0, z + .02))
        b.bevel_box(x + .02, x + w - .02, -.115, .2, z + .42, 3.90, white, .012, q)
        collar(b, x + .02, x + w - .02, -.115, .2, [(0, 3.72), (.012, 3.74), (.016, 3.79), (.05, 3.85), (.065, 3.88), (.065, 3.93)], white, q)

    # court side
    w0, w1 = FREED_ARCHES
    arched_front(b, m, .0, 9.24, FREED_ARCHES, 3.62, white, .02, .34, joint, tan)
    arched_window(b, m, *w0, .20, blk, glass, mulls=(w0[0] - .26,), transom=2.50)
    arched_window(b, m, *w1, .20, blk, glass, mulls=(w1[0] - .88, w1[0] + .88), transom=2.62)
    for x, w in FREED_PIERS:
        if w and x < 8: rusticated(m, x, w)
    rusticated(m, 8.62, .62)
    for i in range(9):                                                    # rusticated strip with the drainpipe between the twin piers
        z = .42 + .328 * i
        b.bevel_box(2.86, 3.24, -.02, .1, z, z + .294, white, .010, m); b.box(2.88, 3.24, .0, .1, z + .29, z + .33, joint, m)
    b.box(2.84, 3.24, -.05, .1, 0, .42, blk, m)
    rainwater_pipe(b, m, 3.04, .38, 4.0, white, r=.036, hopper=False, y=-.065, shoe=.02)
    # doorway to the upper floors, under a shell
    x0, x1 = 9.24, court.w
    b.bevel_box(x1 - .22, x1, -.03, .5, 0, 3.0, white, .012, m); b.bevel_box(x0, x0 + .12, -.0, .5, 0, 3.0, white, .012, m)
    xc, hw = (x0 + .12 + x1 - .22) / 2, (x1 - .22 - x0 - .12) / 2
    b.bevel_box(x0 + .05, x1 - .05, -.16, .4, 2.62, 2.76, white, .02, m)
    ribs, rows = 11, 7
    v = []
    for j in range(rows + 1):
        t = j / rows
        for i in range(ribs * 4 + 1):
            a = math.pi * i / (ribs * 4)
            f = 1 + .07 * abs(math.cos(ribs * a)) * t
            v.append((xc - hw * .92 * t * f * math.cos(a), .32 - .36 * t * t + .02 * abs(math.cos(ribs * a)) * t,
                2.80 + hw * .92 * t * f * math.sin(a)))
    k = ribs * 4 + 1
    b.add(v, [(j * k + i, (j + 1) * k + i, (j + 1) * k + i + 1, j * k + i + 1) for j in range(rows) for i in range(k - 1)], bronze, m, smooth=True)
    half = [(xc - hw * 1.0 * math.cos(math.radians(a)), 2.78 + hw * 1.0 * math.sin(math.radians(a))) for a in range(0, 181, 9)]
    ribbon(b, half, .15, -.10, .35, white, m)
    b.add([(p, .02, z) for p, z in half] + [(x1, .02, 2.78), (x1, .02, 3.95), (x0, .02, 3.95), (x0, .02, 2.78)],
        [tuple(range(len(half))) + tuple(range(len(half), len(half) + 4))], white, m)
    b.bevel_box(xc - .08, xc + .08, -.16, .1, 2.76 + hw, 3.08 + hw, tan, .02, m)
    b.box(x0 + .12, x1 - .22, .50, .54, 0, 2.65, blk, m); frame(b, x0 + .12, x1 - .22, .05, 2.64, .46, .07, .05, white, m)
    for i in range(3):
        for j in range(5): glazing(b, x0 + .20 + i * .325, x0 + .515 + i * .325, .90 + j * .33, 1.22 + j * .33, .45, white, glass, f=.022, d=.02, m=m)
    panel(b, x0 + .22, x1 - .31, .15, .84, .43, white, m)
    # entablature: frieze and cornice round the corner, broken forward over the piers
    spans = [(.0, 1.12, .10), (2.80, 3.92, .10), (8.56, 9.30, .10)]
    belt = chain(street.path(), splay.path(), court.path())
    sweep(b, belt, [(-.05, 3.58), (.0, 3.60), (.0, 3.66), (-.02, 3.68), (-.02, 3.92)], white)
    sweep(b, chain(street.path(), splay.path(), court.path(steps=spans)), [(-.02, 3.90), (.02, 3.91), (.04, 3.96), (.12, 4.04), (.16, 4.10),
        (.26, 4.13), (.28, 4.16), (.28, 4.27), (.33, 4.30), (.36, 4.36), (.36, 4.40), (.30, 4.42)], white)
    sweep(b, chain(street.path(), splay.path(), court.path(steps=spans)), [(.31, 4.412), (.31, 4.43), (-.1, 4.50)], ld)
    # corner door under the bowl
    s = splay.m
    b.box(-.02, .34, .0, .5, 0, 3.7, white, s)
    b.box(splay.w - .34, splay.w + .02, .0, .5, 0, 3.7, white, s)
    b.box(.34, splay.w - .34, .0, .5, 3.05, 3.7, white, s)
    c = splay.w / 2
    for a, e in ((.34, c), (c, splay.w - .34)): glazing(b, a + .005, e - .005, .05, 2.40, .30, blk, glass, transom=.80, f=.08, m=s)
    glazing(b, .34, splay.w - .34, 2.43, 3.05, .30, blk, glass, m=s); b.box(.3, splay.w - .3, -.05, .5, -.02, .05, step_stone(), s)
    for e in (-1, 1):
        b.tube([(c + e * .06, .25, .95), (c + e * .06, .22, 1.0), (c + e * .06, .22, 1.4), (c + e * .06, .25, 1.45)], .012,
            M.gold('Brass', rough=.22, col='#C9A24A'), s, seg=8)
    # St Martin's Lane side repeats the arches
    t = street.m
    far = ((2.6, 1.75, 2.30, .98), (6.6, 1.35, 2.35, .95), (9.75, .80, 2.52, .80))
    arched_front(b, t, 0, street.w, far, 3.62, white, .02, .34, joint, tan)
    for xc_, a, sp, ri in far:
        arched_window(b, t, xc_, a, sp, ri, .20, blk, glass, mulls=(xc_ - a * .4, xc_ + a * .4) if a > 1 else (xc_ - .26,), transom=2.6)
    for x, w in ((.10, .60), (4.55, .52), (8.22, .52), (10.85, .52)): rusticated(t, x, w)
    # hanging sign on its scrolled bracket
    y = -.60
    x = 8.92
    ir, gilt = M.iron(), M.gold()
    b.bevel_box(x - .02, x + .02, -.16, -.12, 2.52, 3.62, ir, .005, m); b.bevel_box(x - .018, x + .018, -1.02, -.13, 3.17, 3.21, ir, .005, m)
    b.lathe([(.0, 0), (.03, .03), (.012, .06), (.012, .09)], ir, m @ T(x, -.14, 3.62), seg=8)
    b.tube([(x, -.15, 2.82), (x, -.40, 3.17)], .012, ir, m, seg=6)
    for cy, rad, turns in ((-.34, .13, 1.7), (-.60, .10, 1.7), (-.82, .07, 1.6)):
        volute(b, m @ T(x, cy, 3.23 + rad) @ R('Z', 90), rad, gilt if cy > -.5 else ir, turns=turns, thick=.012)
    for d in (-.20, .20): b.bevel_box(x - .012, x + .012, y + d - .022, y + d + .022, 3.02, 3.18, ir, .004, m)
    q = m @ T(x, y, 2.40) @ R('Z', 90)
    b.bevel_box(-.31, .31, -.045, .045, 0, .62, M.paint('#0B0B0C', name='Freed sign, black', rough=.2, beads=.6, wear=0, grime=.3), .010, q)
    let = sign_white()
    for k in (0, 180):
        e = q @ R('Z', k) @ T(0, -.046, 0)
        lettering(b, 'REED', 'ArimoB', .105, let, e @ T(.045, 0, .30), width=.345)
        lettering(b, 'F', 'ArimoB', .105, let, e @ T(-.185, 0, .30), width=.08)
        b.box(-.235, .235, -.005, .0, .425, .445, let, e); b.box(-.235, -.212, -.005, .0, .300, .445, let, e)
        lettering(b, 'OF LONDON', 'Arimo', .052, let, e @ T(0, 0, .205), width=.42, spacing=1.2)
    b.bevel_box(5.25, 5.55, -.02, .06, 3.70, 3.82, M.paint('#B9B7AE', name='Air conditioner, grey', rough=.4), .01, m)
    freed_window(b, court, street, splay, home, r)


def freed_window(b, court, street, splay, home, r):
    """Pointe shoes on ribbons, two tutus, framed prints: the one shop at this end with its lights on."""
    m, C = court.m, coll(f'{home.name}, inside', home)
    wall, floor, ceil = M.plain('#C9BCA4', .8, name='Shop wall, warm white', var=.1), M.wood('Pale oak boards', '#9A7A50', '#7A5C38',
        .4), M.plain('#CFC7B6', .8, name='Shop ceiling')
    shell(b, .85, 10.6, .30, 4.6, .55, 3.55, wall, floor, ceil, m)
    shell(b, .4, 11.2, .30, 2.6, .55, 3.55, wall, floor, ceil, street.m); shell(b, .1, splay.w - .1, .36, 1.4, .05, 3.55, wall, floor, ceil, splay.m)
    b.box(2.80, 3.90, .25, 1.6, .55, 3.55, wall, m)
    b.box(4.0, 8.4, .28, 1.30, .55, .66, M.plain('#D8D2C4', .6, name='Display plinth, white'), m)
    b.box(1.2, 2.7, .28, 1.10, .55, .66, M.plain('#D8D2C4', .6, name='Display plinth, white'), m)
    pink, blush, black = M.plain('#C98F86', .30, name='Ballet satin, pink', var=.1), M.plain('#D3A79A', .30, name='Ballet satin, blush',
        var=.1), M.plain('#141214', .3, name='Ballet satin, black')
    red = M.plain('#8E1420', .3, name='Ballet satin, red'); sole = M.plain('#A98B68', .7, name='Shoe leather')
    shoes = [pointe_shoe('Pointe shoe, pink', pink, sole), pointe_shoe('Pointe shoe, blush', blush, sole),
        pointe_shoe('Pointe shoe, black', black, sole), pointe_shoe('Pointe shoe, red', red, sole)]
    ribbon_ = cloth('Satin ribbon, pink', '#CF9C92')
    rail = M.metal('Chrome rail', '#9A9C9E', .25)
    b.tube([(4.15, .62, 3.12), (8.25, .62, 3.12)], .010, rail, m, seg=6)
    for i in range(9):                                                    # pairs hung by their ribbons at different heights
        x, z = 4.38 + i * .46 + r.uniform(-.06, .06), r.uniform(1.75, 2.45)
        me = r.choice([0, 0, 0, 1, 1, 3, 2])
        for s in (-1, 1):
            tilt, dz = r.uniform(4, 16) * s, r.uniform(-.05, .05)
            instance(shoes[me], C, matrix=m @ T(x + s * .035, .60 + s * .02, z + dz) @ R('Z', r.uniform(-35, 35)) @ R('Y', tilt))
            px = [(x + s * (.035 + .02 * math.sin(k * 1.1)), .60 + s * .02 + .012 * math.cos(k * 1.7),
                z + dz + .18 + (3.10 - z - dz - .18) * k / 9) for k in range(10)]
            b.add([(a + e, c, d) for a, c, d in px for e in (-.008, .008)], [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(9)], ribbon_, m)
    white_t, rose = tutu('Tutu, white', '#D9D6CE', '#C9C3B4', rng('tutu', 1)), tutu('Tutu, rose', '#D2A6A2', '#A9545C', rng('tutu', 2))
    small = tutu('Practice tutu, black', '#1B1A1D', '#121114', rng('tutu', 3), layers=4, rad=.40)
    instance(rose, C, matrix=m @ T(7.55, .98, .66) @ R('Z', 12))
    instance(white_t, C, matrix=m @ T(4.75, 1.02, .66) @ R('Z', -14))
    instance(small, C, matrix=m @ T(1.95, .92, .66) @ R('Z', 5) @ S(.96))
    instance(white_t, C, matrix=street.m @ T(2.4, 1.0, .60)); instance(rose, C, matrix=street.m @ T(6.6, 1.0, .60))
    for x, y in ((5.55, .55), (5.72, .50), (6.10, .62), (6.26, .56), (6.62, .52), (6.80, .60), (8.02, .50), (8.18, .58), (1.45, .55), (1.60, .50),
        (2.42, .48), (2.52, .56)):
        q = m @ T(x, y, .66 + .030) @ R('Z', r.uniform(-60, 60)) @ R('X', -90)
        instance(r.choice(shoes), C, matrix=q)
    for x, y, z in ((5.60, .85, .20), (6.20, .95, .34), (6.75, .88, .22)):
        b.bevel_box(x - .16, x + .16, y - .14, y + .14, .66, .66 + z, M.plain('#D8D2C4', .6, name='Display plinth, white'), .006, m)
        for s in (-1, 1): instance(shoes[0 if x < 6.5 else 1], C, matrix=m @ T(x + s * .045, y, .66 + z) @ R('Z', 14 * s) @ R('Y', 3 * s))
    # back wall: shelves of shoe boxes and framed dancers
    ink, card = M.plain('#2A2623', .6, name='Print, dark tone'), M.plain('#D8CDB6', .6, name='Print, paper')
    for j in range(5):
        z = .75 + j * .46
        b.box(1.2, 10.4, 4.25, 4.58, z, z + .025, floor, m)
        x = 1.3
        while x < 10.2:
            w = r.uniform(.17, .20)
            if r.random() < .86:
                for q in range(r.choice([2, 3, 3])):
                    b.box(x, x + w, 4.27, 4.56, z + .03 + q * .115, z + .135 + q * .115,
                        M.plain(r.choice(['#C7A79C', '#D6CFC0', '#B98C84', '#CFC6B4']), .7, var=.08), m)
            x += w + .02
    for x, z, w, h in ((4.55, 2.35, .52, .74), (8.05, 2.25, .46, .66)):
        q = m @ T(x, 1.42, z)
        b.tube([(0, 0, h / 2), (0, 0, 3.55 - z)], .004, rail, q, seg=5)
        b.bevel_box(-w / 2, w / 2, -.012, .012, -h / 2, h / 2, frame_black(), .006, q)
        b.quad((-w / 2 + .035, -.014, -h / 2 + .035), (w / 2 - .035, -.014, -h / 2 + .035), (w / 2 - .035, -.014, h / 2 - .035),
            (-w / 2 + .035, -.014, h / 2 - .035), card, q)
        dancer = [(-.02, .20), (.0, .24), (.02, .20), (.03, .12), (.02, .05), (.13, .02), (.15, -.02), (.03, -.02), (.02, -.22), (.0, -.27),
            (-.015, -.22), (-.02, -.05), (-.16, .10), (-.17, .08), (-.05, -.02), (-.03, .05), (-.10, .20), (-.12, .19), (-.04, .11)]
        b.add([(px * w * 1.9, -.0155, pz * h * 1.25) for px, pz in dancer], [tuple(range(len(dancer)))], ink, q)
    lamp(home, 'L Freed main window', 'AREA', 62, 3000, m @ Vector((6.2, .95, 3.48)), (3.9, .45))
    lamp(home, 'L Freed corner window', 'AREA', 15, 3000, m @ Vector((1.95, .80, 3.40)), (1.1, .35))


def frame_black():
    """Black picture frames."""
    return M.plain('#141110', .4, name='Picture frame, black')


# --------------------------------------------------------------------------
# across the two streets: generic terrace fronts
# --------------------------------------------------------------------------
def trim_white():
    """White stucco trim of the far fronts."""
    return M.paint('#CFCCC1', name='Stucco trim, white', rough=.45, beads=.3, wear=.1, grime=.7)


def far_shop(b, m, w, top, paint, r, glow=None, stucco=None, awning=None, x0=0.0):
    """Ground floor for the middle distance: piers, stallriser, dark glass, name board and cornice."""
    pt, glass, dark = M.paint(paint), M.old_glass(), unlit()
    n = max(1, round((w - x0) / 3.1))
    for i in range(n + 1):
        x = x0 + (w - x0) * i / n
        b.box(max(x0, x - .22), min(w, x + .22), -.10, .3, 0, top - .10, pt, m); b.box(max(x0, x - .26), min(w, x + .26), -.14, .3, 0, .45, pt, m)
    door = r.randrange(n)
    for i in range(n):
        a, c = x0 + (w - x0) * i / n + .22, x0 + (w - x0) * (i + 1) / n - .22
        cuts = [(a, a + 1.05, .08), (a + 1.05, c, .62)] if i == door else [(a, c, .62)]
        for a_, c_, z in cuts:
            b.box(a_, c_, .02, .16, 0, z, pt, m)
            for q in ((a_, a_ + .06), (c_ - .06, c_), ((a_ + c_) / 2 - .025, (a_ + c_) / 2 + .025)): b.box(q[0], q[1], .04, .14, z, top - .72, pt, m)
            b.box(a_, c_, .04, .14, top - 1.42, top - 1.36, pt, m)
            b.quad((a_, .10, z), (c_, .10, z), (c_, .10, top - .72), (a_, .10, top - .72), glass, m)
    b.quad((x0, 2.0, 0), (w, 2.0, 0), (w, 2.0, top), (x0, 2.0, top), room_glow(f'Closed shop, night light {glow}', glow, .16) if glow else dark, m,
        uv=[(-.2, -.1), (1.1, -.1), (1.1, 1), (-.2, 1)])
    if glow:
        bulb = M.glow('Night-light bulb', temp=2400, strength=9, sample=False)
        for i in range(int((w - x0) / .9)):
            b.sphere((x0 + .5 + i * .9 + r.uniform(-.1, .1), 1.5, top - 1.35 + r.uniform(-.12, .05)), .045, bulb, m, seg=6, rings=4)
    b.quad((x0, 2.0, top), (w, 2.0, top), (w, .1, top), (x0, .1, top), dark, m)
    b.quad((x0, .1, .02), (w, .1, .02), (w, 2.0, .02), (x0, 2.0, .02), dark, m)
    b.box(x0, w, -.12, .3, top - .72, top - .14, pt, m)
    mould(b, [(-.12, top - .16), (-.18, top - .12), (-.28, top - .03), (-.30, top + .02), (-.30, top + .08), (.0, top + .14)], x0, w, stucco or pt, m,
        back=.3)
    if awning:
        folded_awning(b, m, x0 + .5, w - .4, top - .90, pt, M.plain(awning[0], .9), M.plain(awning[1], .9), r)


def terrace(b, W, wall, spec, key):
    """Plain street front from a table of dimensions.

    floors (sill, head); axes window centres; w width; panes (cols, rows) per sash;
    dress None | 'case' | 'arch' | 'round'; strings (z, h, out); top wall height;
    roof 'flat' | 'mansard' | 'gable'; depth of the block; lit {(floor, axis): kind}."""
    r = rng('terrace', *key)
    face, trim = spec['face'], spec.get('trim') or trim_white()
    floors, axes, top, wd = spec['floors'], spec['axes'], spec['top'], spec['w']
    z0, m = spec.get('z0', 4.3), wall.m
    p = Mesh('piece')
    masonry(p, 0, wall.w, z0, top, [(x - wd / 2, x + wd / 2, a, c) for a, c in floors for x in axes], face)
    for fi, (sill, head) in enumerate(floors):
        case = spec.get('dress')
        case = case[fi] if isinstance(case, (list, tuple)) else case
        for i, x in enumerate(axes):
            x0, x1 = x - wd / 2, x + wd / 2
            reveal(p, (x0, x1, sill, head), face if case in (None, 'arch') else trim, face if case == 'arch' else trim, trim, depth=.12)
            if case in ('case', 'round'):
                for a, c in ((x0 - .20, x0), (x1, x1 + .20)): p.box(a, c, -.05, .02, sill - .04, head + .20, trim, skip=('y+',))
                if case == 'case': p.box(x0, x1, -.05, .02, head, head + .20, trim, skip=('y+',))
                else:
                    pts = [(x - (wd / 2 + .10) * math.cos(math.pi * k / 10), head + (wd / 2 + .10) * math.sin(math.pi * k / 10)) for k in range(11)]
                    ribbon(p, pts, .16, -.06, .02, trim); p.add([(a, -.02, c) for a, c in pts], [tuple(range(10, -1, -1))], trim)
            elif case == 'arch':
                p.add([(x0, -.004, head), (x1, -.004, head), (x1 + .14, -.004, head + .28), (x0 - .14, -.004, head + .28)], [(0, 1, 2, 3)],
                    spec.get('gauged') or M.red_brick('Gauged brick arch', a='#8C6A48', b='#9C7853', c_='#6E5138', gloss=.7, L=.075, H=.30))
            p.box(x0 - .10, x1 + .10, -.09, .10, sill - .10, sill, trim)
            W.put(wall.at(x, .08, sill), wd - .01, head - sill, (*key, fi, i), *spec.get('panes', (1, 1)), kind=spec.get('lit', {}).get((fi, i)))
    wall.put(b, p)
    ends = wall.path()
    for z, h, o in spec.get('strings', ()): sweep(b, ends, string_course(z, h, o), trim)
    if spec.get('cornice'):
        z, h, o = spec['cornice']
        sweep(b, ends, cornice(z, h, o), trim)
        if spec.get('blocks'): modillions(b, wall, z + h * .28, .55, trim, out=o * .75, h=h * .16)
    sweep(b, ends, [(-.02, top), (.05, top), (.05, top + .08), (-.30, top + .10)], trim)
    # body, roof, stacks
    d, slate = spec.get('depth', 9.0), slates()
    stock, pot = M.stock_brick(), pot_clay()
    b.box(0, wall.w, .02, d, 0, top - .25, stock, m, skip=('y-', 'z-', 'z+'))
    b.quad((0, .02, top - .25), (wall.w, .02, top - .25), (wall.w, d, top - .25), (0, d, top - .25),
        M.stone('Roof asphalt', '#454543', '#262625', .5), m)
    if spec.get('roof') == 'mansard':
        zt = top + 2.3
        b.add([(0, .35, top - .1), (wall.w, .35, top - .1), (wall.w, 1.35, zt), (0, 1.35, zt), (0, d, zt), (wall.w, d, zt), (0, d, top - .3),
            (wall.w, d, top - .3), (0, .35, top - .3), (wall.w, .35, top - .3)],
              [(0, 1, 2, 3), (3, 2, 5, 4), (4, 5, 7, 6), (8, 0, 3, 4, 6), (9, 7, 5, 2, 1)], slate, m)
        for i, x in enumerate(spec.get('dormers', axes)):
            dormer(b, W, wall, x, .85, top + .62, top + 1.72, trim, (*key, 'dormer', i), y=.42, gable=False)
        ridge = zt
    elif spec.get('roof') == 'gable':
        shaped_gable(b, m, wall.w / 2, wall.w * .62, top, 3.4, face, trim, window=.36); ridge = top
    else: ridge = top
    for x in spec.get('stacks', (wall.w - .35,)):
        chimney(b, max(0, x - .35), min(wall.w, x + .35), 1.6, 4.2, top - .3, ridge + r.uniform(1.3, 2.2), stock, pot, None, 4, m)


def meeting_house(b, m, w):
    """Dark timber front with a pulvinated frieze; stone porch and gilt signboard on the right."""
    tb, st = M.paint('#1F1512', name='Dark varnished timber', rough=.32), M.stone('Porch stone, grey', '#7C7264', '#4A4338', .6)
    glass, gilt = M.old_glass(), M.gold()
    b.box(0, w, -.08, .3, 3.62, 4.22, tb, m); b.box(0, w, -.02, .3, 0, .42, tb, m)
    prof = [(-.08, 4.02), (-.14, 4.05), (-.20, 4.12), (-.21, 4.20), (-.19, 4.28), (-.15, 4.34), (-.26, 4.38), (-.40, 4.44), (-.40, 4.52), (.0, 4.60)]
    mould(b, prof, 0, w, tb, m, back=.3)
    for i in range(int(w / .30)):                                         # leaf swags on the frieze
        x = .15 + i * .30
        b.tube([(x + .15 * t, -.215, 4.24 - .09 * (1 - (2 * t - 1) ** 2)) for t in (0, .25, .5, .75, 1)], .016, tb, m, seg=5)
    b.quad((0, -.41, 4.525), (w, -.41, 4.525), (w, .02, 4.61), (0, .02, 4.61), M.lead(), m)
    px = w - 3.05                                                         # porch starts here
    for x0, x1 in ((.10, 1.55), (1.75, px - .35)):
        frame(b, x0, x1, .85, 3.55, .06, .08, .05, tb, m); b.quad((x0, .06, .9), (x1, .06, .9), (x1, .06, 3.5), (x0, .06, 3.5), glass, m)
        b.box(x0, x1, .0, .1, .42, .85, tb, m); panel(b, x0 + .08, x1 - .08, .47, .82, -.004, tb, m)
        b.box(x0, x1, .03, .09, 2.72, 2.79, tb, m)
        for k in (1, 2): b.box(x0 + (x1 - x0) * k / 3 - .02, x0 + (x1 - x0) * k / 3 + .02, .03, .09, .9, 3.5, tb, m)
    b.quad((0, 1.6, .4), (px, 1.6, .4), (px, 1.6, 3.7), (0, 1.6, 3.7), unlit(), m)
    for x in (.05, 1.65, px - .20): b.bevel_box(x - .12, x + .12, -.12, .2, 0, 3.66, tb, .012, m)
    # porch
    for x0, x1 in ((px, px + .42), (w - .42, w)): b.bevel_box(x0, x1, -.16, .5, 0, 3.05, st, .02, m)
    b.bevel_box(px, w, -.16, .5, 3.05, 3.42, st, .02, m)
    b.box(px, w, -.20, 1.3, -.02, .14, st, m)
    b.box(px - .1, w + .1, -.52, -.2, -.02, .06, st, m)
    for x in (px + .42, w - .42): b.box(x - .02, x + .02, .5, 1.2, .1, 3.05, st, m)
    b.quad((px + .42, 1.2, 3.05), (w - .42, 1.2, 3.05), (w - .42, .3, 3.05), (px + .42, .3, 3.05), st, m)
    door = M.wood('Mahogany doors', '#5B2B18', '#36170C', .3)
    xm = (px + w) / 2
    for x0, x1 in ((px + .44, xm - .44), (xm - .43, xm), (xm, xm + .43), (xm + .44, w - .44)):
        frame(b, x0, x1, .14, 3.02, 1.10, .085, .03, door, m)
        b.box(x0, x1, 1.07, 1.13, 1.02, 1.14, door, m)
        panel(b, x0 + .08, x1 - .08, .24, 1.0, 1.08, door, m)
        b.quad((x0 + .08, 1.1, 1.14), (x1 - .08, 1.1, 1.14), (x1 - .08, 1.1, 2.94), (x0 + .08, 1.1, 2.94), glass, m)
    b.quad((px + .4, 1.9, .1), (w - .4, 1.9, .1), (w - .4, 1.9, 3.1), (px + .4, 1.9, 3.1), room_glow('Vestibule lamp', 2700, 2.6), m,
        uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
    # signboard
    b.bevel_box(px - .05, w - .02, -.20, -.10, 3.50, 3.86, M.paint('#0C0D0E', name='Signboard, black', rough=.2, beads=.5, wear=0, grime=.3), .012, m)
    lettering(b, 'FRIENDS MEETING HOUSE', 'Cinzel', .155, gilt, m @ T((px + w) / 2 - .03, -.202, 3.60), width=2.62, spacing=1.12)
    ir = M.iron()                                                         # guard rail along the roof edge
    for i in range(6): b.tube([(w * i / 5.6, .45, 15.0), (w * i / 5.6, .45, 16.05)], .014, ir, m, seg=5)
    for z in (15.55, 16.05): b.tube([(0, .45, z), (w * 5 / 5.6, .45, z)], .012, ir, m, seg=5)
    card = M.plain('#C9CCD0', .5, name='Notice, white')
    for x, z in ((px + .21, 1.35), (px + .21, 1.85), (w - .21, 1.30), (w - .21, 1.82), (w - .21, 2.2)):
        b.box(x - .13, x + .13, -.175, -.16, z, z + .34, card, m)


def far_east(made):
    """East side of St Martin's Lane: the Friends Meeting House, its blue neighbour, and the rest of the terrace."""
    home = coll("St Martin's Lane, far side", coll(BEYOND))
    W = Windows(coll("St Martin's Lane, windows", home), False, made)
    stock = M.red_brick('London stock brick, sooty', a='#6A5638', b='#7C6643', c_='#403523', gloss=.7, H=.075, mortar='#7E7460')
    red, warm = M.red_brick("Red brick, St Martin's Lane", a='#7E3426', b='#94452F', c_='#5A241A', gloss=.6), M.stock_brick()
    stucco, ivory = M.render_paint('Painted stucco, white', '#C9C6BB'), M.render_paint('Painted stucco, ivory', '#BDB49C')
    georgian = [(5.45, 7.70), (8.85, 10.70), (11.98, 13.38)]
    rows = [
        (45.0, 36.8, "St Martin's Lane, stucco house", dict(face=ivory, z0=4.5, floors=[(5.3, 7.6), (8.9, 10.9), (12.1, 13.6)], axes=[1.4, 4.1, 6.8],
            w=1.15, dress='case', strings=[(4.7, .2, .16), (8.3, .2, .14)], cornice=(14.2, .6, .5), top=15.3, blocks=True, lit={(1, 1): 'lit warm'}),
            dict(paint='#1C1D1F', glow=2700)),
        (36.8, 30.8, "St Martin's Lane, Georgian house", dict(face=stock, z0=4.2, floors=[(4.9, 6.9), (8.0, 9.7), (10.7, 11.9)], axes=[1.1, 3.0, 4.9],
            w=1.0, panes=(3, 2), dress='arch', strings=[(4.35, .16, .10)], cornice=(12.7, .4, .28), top=13.6, roof='mansard',
            lit={(0, 2): 'lit amber'}), dict(paint='#3A1518')),
        (30.8, 23.6, "St Martin's Lane, tavern", dict(face=warm, z0=4.4, floors=[(5.1, 7.3), (8.4, 10.1)], axes=[1.3, 3.6, 5.9], w=1.15, panes=(3, 2),
            dress='case', strings=[(4.55, .18, .14)], cornice=(11.0, .5, .4), top=12.1, roof='mansard', lit={(0, 0): 'lit amber'}),
            dict(paint='#10231C', glow=2300)),
        (23.6, 20.1, "St Martin's Lane, narrow house", dict(face=stucco, z0=4.2, floors=[(4.9, 6.9), (8.0, 9.7), (10.7, 12.0)], axes=[.95, 2.55],
            w=.95, dress='case', strings=[(4.35, .16, .10)], cornice=(12.7, .5, .36), top=13.8, lit={(2, 0): 'lit pale'}), dict(paint='#26303A')),
        (20.1, 13.0, "St Martin's Lane, Victorian front", dict(face=red, z0=4.6, floors=[(5.4, 7.7), (8.9, 10.9), (12.1, 13.8)],
            axes=[1.2, 3.55, 5.9], w=1.2, dress=['round', 'case', 'case'], strings=[(4.8, .2, .14), (8.4, .2, .14), (11.6, .2, .14)],
            cornice=(14.4, .6, .5), top=15.4, roof='gable', lit={(1, 0): 'lit warm'}), dict(paint='#14181C', glow=2900)),
        (13.0, 6.6, "St Martin's Lane, brick house", dict(face=stock, z0=4.3, floors=georgian, axes=[1.15, 3.2, 5.25], w=1.02, panes=(3, 2),
            dress=['case', 'arch', 'arch'], strings=[(5.10, .16, .10), (11.70, .16, .08)], cornice=(14.0, .55, .35), top=14.9,
            lit={(1, 2): 'lit dim'}), dict(paint='#C4BFB0', glow=2600)),
        (6.6, -.8, 'Friends Meeting House', dict(face=stock, z0=4.45, floors=georgian, axes=[1.30, 3.50, 5.70], w=1.12, panes=(4, 2),
            dress=['case', 'arch', 'arch'], strings=[(5.22, .18, .12), (11.72, .20, .09)], cornice=(13.95, .62, .34), top=14.92, stacks=(7.0,),
            lit={(1, 1): 'lit pale', (1, 2): 'lit pale', (0, 0): 'curtains', (2, 2): 'net', (0, 2): 'net', (0, 1): 'net'}), None),
        (-.8, -5.7, 'Blue restaurant', dict(face=stock, z0=4.1, floors=[(4.42, 6.20), (7.68, 9.22), (10.55, 11.68)], axes=[1.55, 3.55], w=.98,
            dress='case', strings=[(4.18, .18, .12), (7.40, .18, .10), (10.26, .16, .09), (11.05, .09, .05)], cornice=(12.35, .82, .40), blocks=True,
            top=13.55, roof='mansard', depth=11, lit={(1, 1): 'lit dim', (0, 0): 'net', (0, 1): 'net'}),
            dict(paint='#1B2B45', awning=('#223A5C', '#C9C7BF'), glow=2500)),
        (-5.7, -10.4, 'White stucco house', dict(face=stucco, z0=4.1, floors=[(4.55, 6.55), (7.80, 9.45), (10.65, 11.75)], axes=[1.35, 3.35], w=1.0,
            panes=(2, 2), dress=['case', 'case', 'round'], strings=[(4.18, .18, .12), (7.40, .18, .12), (10.26, .16, .10)], cornice=(12.75, .75, .5),
            blocks=True, top=13.9, roof='mansard', lit={(0, 1): 'lit warm'}), dict(paint='#1B2B45', awning=('#223A5C', '#C9C7BF'), glow=2500)),
        (-10.4, -17.5, "St Martin's Lane, gault brick front", dict(face=warm, z0=4.5, floors=[(5.3, 7.5), (8.7, 10.6), (11.8, 13.3)],
            axes=[1.2, 3.55, 5.9], w=1.15, dress=['case', 'round', 'arch'], strings=[(4.7, .2, .14), (8.2, .18, .12)], cornice=(14.0, .6, .46),
            top=15.1, lit={(2, 1): 'lit warm'}), dict(paint='#4A1518', glow=2700)),
        (-17.5, -24.5, "St Martin's Lane, gabled front", dict(face=red, z0=4.6, floors=[(5.4, 7.6), (8.8, 10.7), (11.9, 13.5)], axes=[1.2, 3.5, 5.8],
            w=1.2, dress='case', strings=[(4.8, .2, .14), (8.3, .2, .14), (11.4, .2, .14)], cornice=(14.1, .6, .5), top=15.1, roof='gable',
            lit={(0, 1): 'lit amber'}), dict(paint='#101214')),
        (-24.5, -33.0, "St Martin's Lane, Italianate front", dict(face=ivory, z0=4.7, floors=[(5.6, 8.0), (9.3, 11.4), (12.6, 14.2)],
            axes=[1.4, 4.25, 7.1], w=1.25, dress=['round', 'case', 'case'], strings=[(4.9, .24, .2), (8.8, .2, .16), (12.0, .2, .14)],
            cornice=(15.0, .8, .65), blocks=True, top=16.4, lit={(1, 2): 'lit warm'}), dict(paint='#23262A', glow=2900)),
        (-33.0, -45.0, "St Martin's Lane, long brick terrace", dict(face=stock, z0=4.2, floors=[(4.9, 6.9), (8.0, 9.7), (10.7, 12.0)],
            axes=[1.3, 3.65, 6.0, 8.35, 10.7], w=1.05, panes=(3, 2), dress='arch', strings=[(4.35, .16, .10)], cornice=(12.8, .5, .3), top=13.7,
            roof='mansard', lit={(0, 3): 'lit warm', (2, 0): 'lit dim'}), dict(paint='#1E2A24')),
    ]
    street_row(W, home, LANE_X, rows, meeting_house)


def street_row(W, home, x, rows, special=None):
    """Set the fronts of a table side by side along the building line at x."""
    for y0, y1, name, spec, shop in rows:
        wall = Flat((x, y0), (x, y1))
        b, r = Mesh(name), rng('row', name)
        terrace(b, W, wall, spec, ('far', name))
        if shop: far_shop(b, wall.m, wall.w, spec['z0'] + .02, r=r, stucco=spec.get('trim'), **shop)
        elif special: special(b, wall.m, wall.w)
        b.to_object(home)


def hotel(b, W):
    """Pale stone-clad hotel slab: a tall block to the south, a lower one against the brick building."""
    face = brick('Stone cladding panels', '#C6BFB0', '#CDC7B9', '#BBB3A3', mortar='#6F695E', gloss=.42, length=1.26, height=.62, stain=.22)
    dark, black = M.paint('#1B1A1C', name='Window metal, dark', rough=.3, beads=.4), unlit()
    glow = room_glow('Hotel lobby', 2750, 1.1)
    base, step = 3.70, 3.10
    awake = {(8, 25.4): 'lit pale', (3, 25.4): 'lit warm', (5, 21.3): 'lit amber', (1, 9.9): 'lit warm', (4, 1.55): 'lit warm'}
    for y0, y1, floors, axes, z1 in ((-30.4, -2.9, 9, (2.3, 6.1, 9.9, 13.7, 17.5, 21.3, 25.4), 33.6), (-2.9, .3, 6, (1.55,), 24.4)):
        wall = Flat((ROAD_X, y0), (ROAD_X, y1))
        m = wall.m
        p = Mesh('piece')
        levels = [base + .30 + step * k for k in range(floors)]
        masonry(p, 0, wall.w, base, z1, [(x - 1.08, x + 1.08, z, z + 2.35) for z in levels for x in axes], face)
        for fi, z in enumerate(levels):
            for x in axes:
                reveal(p, (x - 1.08, x + 1.08, z, z + 2.35), face, face, dark, depth=.22)
                p.box(x - 1.08, x + 1.08, .16, .24, z, z + .92, dark, skip=('y+',))
                for a in (-.36, .36): p.box(x + a - .012, x + a + .012, .145, .18, z, z + .92, dark, skip=('y+',))
                W.put(wall.at(x, .13, z + .92), 2.16, 1.43, ('hotel', y0, x, z), cols=2, style=casement, kind=awake.get((fi, x)), col='#1B1A1C')
        wall.put(b, p)
        b.box(0, wall.w, .02, 14, base, z1 - .1, face, m, skip=('y-',)); b.box(-.02, wall.w + .02, -.05, 14, z1 - .1, z1 + .12, dark, m)
        b.box(0, wall.w, -.02, 6, base - .10, base, face, m)
        n = max(1, round(wall.w / 3.8))                                   # recessed glazed ground floor behind square columns
        for i in range(n + 1): b.box(wall.w * i / n - .26, wall.w * i / n + .26, .05, .6, 0, base, face, m)
        b.quad((0, 1.3, 0), (wall.w, 1.3, 0), (wall.w, 1.3, base), (0, 1.3, base), M.old_glass(), m)
        for i in range(n * 3 + 1): b.box(wall.w * i / n / 3 - .03, wall.w * i / n / 3 + .03, 1.24, 1.36, 0, base, dark, m)
        b.box(0, wall.w, 1.24, 1.36, 2.55, 2.63, dark, m)
        lit = (.35, .75) if y0 < -20 else None
        b.quad((0, 4.2, 0), (wall.w, 4.2, 0), (wall.w, 4.2, base), (0, 4.2, base), black, m)
        if lit:
            b.quad((wall.w * lit[0], 4.1, .1), (wall.w * lit[1], 4.1, .1), (wall.w * lit[1], 4.1, base - .1), (wall.w * lit[0], 4.1, base - .1), glow,
                m, uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
    m = Flat((ROAD_X, -30.4), (ROAD_X, -2.9)).m                           # glazed penthouse under a flat oversailing roof
    b.box(1.5, 26.0, 1.6, 12, 33.7, 36.4, M.old_glass(), m)
    b.box(1.6, 25.9, 1.9, 11.8, 33.7, 36.4, black, m)
    b.box(.4, 27.2, .5, 13, 36.4, 36.75, dark, m)


def yellow_house(b, W):
    """Yellow brick with plum brick frames running up to round heads, slate mansard above."""
    wall = Flat((ROAD_X, .3), (ROAD_X, 13.1))
    m = wall.m
    face = M.red_brick('Yellow stock brick', a='#A17F3E', b='#B28E48', c_='#80632F', gloss=.65, H=.075, mortar='#8A7A58')
    plum, trim = M.red_brick('Plum brick dressings', a='#43302F', b='#4F3937', c_='#33241F', gloss=.6, H=.075, mortar='#4A3D38'), trim_white()
    top, axes = 15.9, (2.35, 6.4, 10.45)
    floors = [(6.05, 7.85), (9.25, 10.95), (11.55, 13.25)]
    p = Mesh('piece')
    masonry(p, 0, wall.w, 3.9, top, [(x - 1.02, x + 1.02, a, c) for x in axes for a, c in floors], face)
    for i, x in enumerate(axes):
        for s in (-1, 1): p.box(x + s * 1.02, x + s * 1.40, -.05, .02, 5.85, 13.25, plum, skip=('y+',))
        for z in (5.62, 8.95, 11.15): p.box(x - 1.40, x + 1.40, -.05, .02, z, z + .24, plum, skip=('y+',))
        pts = [(x - 1.06 * math.cos(math.pi * k / 16), 13.25 + 1.06 * math.sin(math.pi * k / 16)) for k in range(17)]
        ribbon(p, pts, .34, -.05, .02, plum); p.box(x - 1.66, x + 1.66, -.07, .02, 13.12, 13.28, plum, skip=('y+',))
        p.add([(a, -.012, c) for a, c in pts], [tuple(range(16, -1, -1))], M.old_glass())
        for k in (3, 6, 10, 13):
            p.box(-.014, .014, -.03, -.01, .42, 1.02, trim, T(x, 0, 13.25) @ Matrix.Rotation(math.pi / 2 - math.pi * k / 16, 4, 'Y'))
        ribbon(p, [(x - .42 * math.cos(math.pi * k / 8), 13.25 + .42 * math.sin(math.pi * k / 8)) for k in range(9)], .03, -.03, -.01, trim)
        ribbon(p, pts, -.06, -.04, .0, trim)
        for fi, (sill, head) in enumerate(floors):
            reveal(p, (x - 1.02, x + 1.02, sill, head), face, trim, trim, depth=.12)
            W.put(wall.at(x, .06, sill), 2.03, head - sill, ('yellow', fi, i), cols=3, rows=2 if fi == 2 else 1, style=casement,
                kind={(0, 0): 'lit warm', (2, 1): 'lit dim', (1, 0): 'net'}.get((fi, i)))
    wall.put(b, p)
    line = wall.path()
    for z, h, o in ((4.55, .16, .08), (14.75, .14, .08), (15.35, .16, .10)): sweep(b, line, string_course(z, h, o), plum)
    slate = slates()
    zt = top + 2.9
    b.box(0, wall.w, .02, 10, 0, top - .1, M.stock_brick(), m, skip=('y-', 'z-'))
    b.add([(0, .2, top - .1), (wall.w, .2, top - .1), (wall.w, .85, zt), (0, .85, zt), (0, 3.6, zt + 1.6), (wall.w, 3.6, zt + 1.6), (0, 10, zt),
        (wall.w, 10, zt), (0, 10, top - .1), (wall.w, 10, top - .1)],
          [(0, 1, 2, 3), (3, 2, 5, 4), (4, 5, 7, 6), (0, 3, 4, 6, 8), (9, 7, 5, 2, 1)], slate, m)
    for i, x in enumerate(axes):
        dormer(b, W, wall, x, 1.25, top + .45, top + 1.75, trim, ('yellow', 'dormer', i), y=.12, gable=False, kind='lit dim' if i == 2 else 'net')
    chimney(b, 12.1, 12.8, 2, 4.8, top, zt + 3.0, M.stock_brick(), pot_clay(), None, 4, m)
    # ground floor: wide dark openings between brick piers
    dark, ir = M.plain('#0D0C0B', .8, name='Doorway dark'), M.iron()
    for x0, x1 in ((0, .55), (4.05, 4.75), (8.25, 8.95), (12.2, 12.8)): b.box(x0, x1, .0, .5, 0, 3.55, face, m)
    b.box(0, wall.w, .0, .5, 3.5, 3.92, face, m); b.box(0, wall.w, -.06, .02, 3.42, 3.6, plum, m)
    b.quad((0, 1.6, 0), (wall.w, 1.6, 0), (wall.w, 1.6, 3.6), (0, 1.6, 3.6), dark, m)
    for x0, x1 in ((.55, 4.05), (4.75, 8.25), (8.95, 12.2)):
        for i in range(5):
            x = x0 + (x1 - x0) * i / 4
            b.box(x - .035, x + .035, .24, .32, 0, 3.5, ir, m)
        b.box(x0, x1, .24, .32, 2.5, 2.58, ir, m)
        b.quad((x0, .28, .5), (x1, .28, .5), (x1, .28, 3.5), (x0, .28, 3.5), M.old_glass(), m)
        b.box(x0, x1, .2, .34, 0, .5, ir, m)
    b.quad((9.1, 1.4, .3), (12.0, 1.4, .3), (12.0, 1.4, 3.3), (9.1, 1.4, 3.3), room_glow('Closed shop, night light 2500', 2500, .16), m,
        uv=[(0, 0), (1, 0), (1, 1), (0, 1)])


def far_west(made):
    """West side of Charing Cross Road: hotel slab, yellow brick house, and older fronts either way."""
    home = coll('Charing Cross Road, far side', coll(BEYOND))
    W = Windows(coll('Charing Cross Road, windows', home), False, made)
    for name, make in (('Hotel, Charing Cross Road', hotel), ('Yellow brick house', yellow_house)):
        b = Mesh(name)
        make(b, W)
        b.to_object(home)
    red, stock = M.red_brick('Red brick, far side', a='#7E3426', b='#94452F', c_='#5A241A', gloss=.6), M.stock_brick()
    ivory, white = M.render_paint('Painted stucco, ivory', '#BDB49C'), M.render_paint('Painted stucco, white', '#C9C6BB')
    three = [(5.4, 7.7), (9.0, 11.0), (12.2, 13.9)]
    street_row(W, home, ROAD_X, [
        (-55.0, -46.4, 'Charing Cross Road, corner mansions', dict(face=red, z0=4.6, floors=three + [(15.0, 16.4)], axes=[1.4, 4.3, 7.2], w=1.35,
            dress='case', strings=[(4.8, .2, .16), (8.5, .2, .16), (11.7, .2, .14)], cornice=(17.0, .7, .6), top=18.2, roof='gable',
            lit={(1, 0): 'lit warm', (3, 2): 'lit dim'}), dict(paint='#17191C', glow=2800)),
        (-46.4, -36.8, 'Charing Cross Road, stucco front', dict(face=ivory, z0=4.7, floors=three, axes=[1.3, 3.65, 6.0, 8.3], w=1.25,
            dress=['round', 'case', 'case'], strings=[(4.9, .24, .2), (8.5, .2, .16)], cornice=(14.8, .8, .65), blocks=True, top=16.2,
            roof='mansard', lit={(0, 2): 'lit amber'}), dict(paint='#2B1416')),
        (-36.8, -30.4, 'Charing Cross Road, narrow front', dict(face=red, z0=4.6, floors=three, axes=[1.2, 3.2, 5.2], w=1.05, dress='case',
            strings=[(4.8, .2, .14), (8.4, .2, .14)], cornice=(14.6, .6, .5), top=15.8, roof='gable', lit={(2, 1): 'lit warm'}),
            dict(paint='#1A2620', glow=2600)),
        (13.1, 19.5, 'Corner tavern, Bear Street', dict(face=white, z0=4.3, floors=[(5.0, 7.0), (8.2, 10.0), (11.1, 12.5)], axes=[1.2, 3.2, 5.2],
            w=1.05, panes=(2, 2), dress='case', strings=[(4.45, .18, .14), (7.8, .18, .12)], cornice=(13.2, .6, .5), blocks=True, top=14.3,
            roof='mansard', lit={(1, 1): 'lit amber', (0, 0): 'lit warm'}), dict(paint='#13251D', glow=2250)),
        (19.5, 30.0, 'Charing Cross Road, stone front', dict(face=ivory, z0=4.8, floors=[(5.7, 8.2), (9.6, 11.8), (13.1, 14.9)],
            axes=[1.6, 5.25, 8.9], w=1.7, dress=['round', 'case', 'case'], strings=[(5.0, .24, .2), (9.0, .22, .18), (12.5, .2, .16)],
            cornice=(15.8, .9, .75), blocks=True, top=17.3, lit={(1, 2): 'lit pale'}), dict(paint='#202327', glow=2800)),
        (30.0, 43.0, 'Charing Cross Road, red and cream front', dict(face=red, z0=4.8, floors=[(5.7, 8.0), (9.4, 11.5), (12.8, 14.6)],
            axes=[1.5, 4.0, 6.5, 9.0, 11.5], w=1.35, dress=['round', 'case', 'round'], strings=[(5.0, .24, .2), (8.9, .22, .18), (12.2, .2, .16)],
            cornice=(16.2, .9, .75), blocks=True, top=17.6, roof='gable', lit={(0, 3): 'lit warm', (2, 1): 'lit amber'}),
            dict(paint='#3A1216', glow=2600)),
        (43.0, 55.0, 'Charing Cross Road, brick terrace', dict(face=stock, z0=4.3, floors=[(5.0, 7.0), (8.2, 9.9), (10.9, 12.2)],
            axes=[1.3, 3.65, 6.0, 8.35, 10.7], w=1.05, panes=(3, 2), dress='arch', strings=[(4.45, .16, .10)], cornice=(13.0, .5, .3), top=14.0,
            roof='mansard', lit={(1, 1): 'lit dim'}), dict(paint='#1D2327')),
    ])


# --------------------------------------------------------------------------
# street furniture of the two roads
# --------------------------------------------------------------------------
LAMPS = [                                # x, y of the columns; the lantern hangs at LAMP_Z
    (45.05, -2.70), (54.10, 13.5), (45.05, 27.0), (54.10, -18.5),
    (-65.30, 3.60), (-48.90, -11.8), (-48.90, 21.5), (-65.30, -21.0),
]
LAMP_Z = 7.85
LAMP_WATTS, LAMP_KELVIN = 1650, 3000


def lamp_column(name):
    """Black Westminster column: door base, tapering shaft, eight-sided lantern under a flat hood with a crown."""
    b = Mesh(name)
    ir, gilt = M.iron('Lamp column, black', col='#0A0A0B', rough=.22), M.gold()
    z = LAMP_Z
    b.lathe([(.20, 0), (.20, .10), (.165, .13), (.155, .20), (.155, 1.05), (.165, 1.08), (.165, 1.13), (.12, 1.20), (.10, 1.26), (.125, 1.30),
        (.125, 1.35), (.085, 1.42), (.078, 1.5), (.050, z - .95), (.058, z - .93), (.058, z - .88), (.048, z - .86), (.046, z - .52),
             (.075, z - .48), (.080, z - .44), (.050, z - .40), (.050, z - .36), (.110, z - .30), (.115, z - .27), (.05, z - .25)], ir, seg=20)
    b.lathe([(.128, 1.302), (.130, 1.31), (.130, 1.34), (.128, 1.348)], gilt, seg=20, cap=False)
    b.bevel_box(-.055, .055, -.166, -.14, .30, .92, ir, .006)
    for k in range(8):
        a = math.pi * 2 * (k + .5) / 8
        c, s = math.cos(a), math.sin(a)
        b.tube([(.10 * c, .10 * s, z - .27), (.155 * c, .155 * s, z - .20), (.215 * c, .215 * s, z + .16)], .009, ir, seg=5)
    b.lathe([(.225, z + .15), (.335, z + .165), (.345, z + .175), (.335, z + .19), (.20, z + .25), (.14, z + .33), (.13, z + .40), (.05, z + .43),
        (.03, z + .47)], ir, seg=24)
    b.lathe([(.06, z + .45), (.075, z + .47), (.07, z + .52), (.03, z + .53), (.02, z + .57), (.045, z + .62), (.0, z + .69)], gilt, seg=12,
        cap=False)
    return b.to_mesh(auto_smooth=40)


def lamp_bowl(name):
    """Frosted bowl of the lantern; seen by the camera only, the light object does the lighting."""
    b = Mesh(name)
    b.lathe([(.0, -.235), (.095, -.23), (.12, -.20), (.185, .14), (.17, .155), (.0, .155)],
        M.glow('Street lantern bowl', temp=LAMP_KELVIN, strength=42, sample=False), seg=20, cap=False)
    return b.to_mesh(auto_smooth=40)


def street_lamps():
    """Four lit columns in each of the two roads."""
    root = coll(BEYOND)
    C = coll('Street lamps', root)
    post, bowl = lamp_column('Westminster lamp column'), lamp_bowl('Lantern bowl')
    for i, (x, y) in enumerate(LAMPS):
        r = rng('lamp', i)
        q = T(x, y, 0) @ R('Z', r.uniform(0, 45)) @ R('X', r.uniform(-.5, .5)) @ R('Y', r.uniform(-.5, .5))
        instance(post, C, matrix=q)
        ob = instance(bowl, C, matrix=q @ T(0, 0, LAMP_Z))
        ob.visible_shadow = ob.visible_glossy = ob.visible_diffuse = False
        name, w, t = f"L Street lamp {'east' if x > 0 else 'west'} {i % 4 + 1}", LAMP_WATTS * r.uniform(.92, 1.06), LAMP_KELVIN + r.uniform(-90, 160)
        a = lamp(C, name, 'POINT', w, t, (x, y, LAMP_Z - .06), .13); a.visible_glossy = False
        b = lamp(C, name + ', in the wet', 'POINT', w * .28, t, (x, y, LAMP_Z - .06), .13); b.visible_diffuse = False      # what the road and the glass see of it: a lamp round the corner, not a floodlight


# --------------------------------------------------------------------------
# plane trees
# --------------------------------------------------------------------------
TREES = [                                # x, y, model, turn, scale; the first two lean across the end of the court
    (-47.65, -4.1, 0, 2, 1.0), (-47.7, 6.8, 2, 18, 1.04), (-47.9, 16.0, 1, -10, 1.07),
    (-48.0, -16.5, 1, 60, 1.04), (-48.1, 29.5, 0, 250, .97),
]
# per order of branching: segments, wander, pull towards the light, sides of the tube
ORDERS = [(13, .045, .00, 14), (12, .15, .075, 9), (8, .21, .10, 6), (5, .25, .10, 3), (2, .22, .16, 2)]


def plane_bark():
    """London plane: olive and grey plates flaking off to cream, darkened by rain."""
    def build(nm):
        m, g = material(nm)
        ctl = g.group(M.rain_control())
        p = g.position()
        n1, n2, n3 = g.noise(p * (1.0, 1.0, .55), 3.4, detail=3, rough=.6), g.noise(p, 9.0, detail=2), g.noise(p * (1, 1, .3), 38.0, detail=2)
        col = g.mix(n1.smooth(.44, .50), srgb('#4C4838'), srgb('#77705A'))
        col = g.mix(n1.smooth(.575, .60) * n2.smooth(.35, .5), col, srgb('#A89F82'))
        col = g.mix(ctl['Wetness'] * .5, col, col * .38)
        nb = g.bump(n1.smooth(.4, .62) * .012 + n3 * .006, 1.0, 1.0)
        g.surface(g.principled(Base_Color=col, Roughness=.68 - .22 * ctl['Wetness'], Normal=nb, Coat_Weight=ctl['Wetness'] * .45, Coat_Roughness=.22,
            Coat_IOR=1.33))
        return m
    return M._get('Plane tree bark', build)


def stick(b, pts, radii, sides, mat):
    """Open tapering tube, lighter than Mesh.tube: no end caps, one ring per point. Two sides make a flat strip."""
    n = len(pts)
    nrm = (pts[1] - pts[0]).orthogonal().normalized()
    v = []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        nrm = (nrm - t * nrm.dot(t)).normalized()
        bi = t.cross(nrm)
        v += [p + (nrm * math.cos(2 * math.pi * k / sides) + bi * math.sin(2 * math.pi * k / sides)) * radii[i] for k in range(sides)]
    b.add(v, [(i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k)
              for i in range(n - 1) for k in range(sides if sides > 2 else 1)], mat, smooth=True)


def plane_tree(name, seed):
    """A street plane in winter, about 15.5 m: leaning bole, sinuous limbs, upswept twigs, last year's seed balls."""
    r, b, bark = rng('plane', seed), Mesh(name), plane_bark()
    ball = M.plain('#3A2C1C', .9, name='Plane seed ball', var=.2)
    tips = []

    def grow(p, d, length, radius, order, taper=.30):
        """One axis: a wandering line that bends to the light. Returns its points, directions and radii."""
        n, wander, lift, sides = ORDERS[order]
        pts, dirs, rad = [p.copy()], [d.copy()], [radius]
        kink = Vector((r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, .5))) * wander * .7
        for i in range(n):
            if r.random() < .35: kink = Vector((r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, .5))) * wander * .7
            d = (d + kink * .6 + Vector((r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, .6))) * wander * .5 + Vector((0, 0, lift))).normalized()
            p = p + d * (length / n) * r.uniform(.88, 1.12)
            pts.append(p); dirs.append(d); rad.append(radius * (1 - (1 - taper) * (i + 1) / n))
        return pts, dirs, rad, sides

    def shoot(d, angle, roll):
        """Direction leaving an axis d at an angle, turned round it by roll."""
        a = d.orthogonal().normalized()
        a.rotate(Matrix.Rotation(roll, 3, d))
        return (d * math.cos(angle) + a * math.sin(angle)).normalized()

    def clothe(pts, dirs, rad, length, order):
        """Side branches of the next order along an axis, longest in its lower middle."""
        if order > 4: return
        gap = {2: .44, 3: .25, 4: .105}[order]
        n = max(2, int(length * .86 / gap))
        roll = r.uniform(0, 6.28)
        for k in range(n):
            t = .14 + .84 * (k + r.uniform(.2, .8)) / n
            i = min(int(t * (len(pts) - 1)), len(pts) - 2)
            q = pts[i].lerp(pts[i + 1], t * (len(pts) - 1) - i)
            roll += 2.4 + r.uniform(-.5, .5)
            ln = {2: r.uniform(1.8, 3.5), 3: r.uniform(.80, 1.55), 4: r.uniform(.30, .72)}[order] * (1.15 - .62 * t)
            rr = min(rad[i] * r.uniform(.42, .62), {2: .052, 3: .017, 4: .0062}[order])
            axis = grow(q, shoot(dirs[i], math.radians(r.uniform(34, 62)), roll), ln, rr, order)
            stick(b, axis[0], axis[2], axis[3], bark)
            if order == 4: tips.append(axis[0][-1])
            clothe(axis[0], axis[1], axis[2], ln, order + 1)

    lean = Vector((r.uniform(-.09, .09), r.uniform(-.09, .09), 1)).normalized()
    bole = grow(Vector((0, 0, -.12)), lean, r.uniform(6.6, 7.6), .235, 0, taper=.68)
    for i in range(3): bole[2][i] *= (1.42, 1.10, 1.02)[i]
    fine = []                                                             # the bole again with twice the rings, slightly fluted
    for i in range(len(bole[0]) - 1): fine += [bole[0][i], bole[0][i].lerp(bole[0][i + 1], .5)]
    stick(b, fine + [bole[0][-1]], [bole[2][min(i // 2, len(bole[2]) - 1)] * r.uniform(.96, 1.05) for i in range(len(fine) + 1)], 14, bark)
    limbs = []
    fork = r.uniform(0, 6.28)
    for k in range(4):                                                    # leaders carry the crown up
        limbs.append((bole[0][-1], shoot(bole[1][-1], math.radians(r.uniform(12, 40)), fork + k * 1.57 + r.uniform(-.3, .3)), r.uniform(6.2, 8.2),
            r.uniform(.090, .125)))
    for k in range(5):                                                    # long side limbs leave the bole lower down
        i = r.randint(7, len(bole[0]) - 3)
        limbs.append((bole[0][i], shoot(bole[1][i], math.radians(r.uniform(56, 82)), fork + 1.0 + k * 2.4 + r.uniform(-.4, .4)), r.uniform(5.2, 8.2),
            r.uniform(.070, .105)))
    for q, d, ln, rr in limbs:
        axis = grow(q, d, ln, rr, 1)
        stick(b, axis[0], axis[2], axis[3], bark)
        clothe(axis[0], axis[1], axis[2], ln, 2)
    for q in r.sample(tips, min(90, len(tips))):                          # seed balls on long stalks, one or two to a string
        z = 0.0
        for _ in range(r.choice([1, 1, 2])):
            z -= r.uniform(.05, .08)
            b.sphere((q.x, q.y, q.z + z), .0165, ball, seg=6, rings=4)
        stick(b, [q, q + Vector((.004, 0, z))], [.0016, .0012], 3, bark)
    return b.to_mesh(auto_smooth=None)


def plane_trees():
    """Five street trees from three models, each in its iron grating."""
    C = coll('Plane trees', coll(BEYOND))
    models = [plane_tree(f'London plane {chr(65 + k)}', k) for k in range(3)]
    pit = Mesh('Tree pits')
    grate, soil = M.iron('Cast iron, street', col='#3A3836', rough=.42), M.ground('Tree pit gravel', '#4A4034', None, None, micro=1.0, spots=False)
    for i, (x, y, k, turn, s_) in enumerate(TREES):
        instance(models[k], C, name=f'Plane tree {i + 1}', matrix=T(x, y, 0) @ R('Z', turn) @ S(s_))
        for a, c, d, e in ((-.62, .62, -.62, -.54), (-.62, .62, .54, .62), (-.62, -.54, -.54, .54), (.54, .62, -.54, .54)):
            pit.bevel_box(x + a, x + c, y + d, y + e, -.02, .012, grate, .004)
        pit.quad((x - .54, y - .54, .004), (x + .54, y - .54, .004), (x + .54, y + .54, .004), (x - .54, y + .54, .004), soil)
    pit.to_object(C)


# --------------------------------------------------------------------------
# parked taxi
# --------------------------------------------------------------------------
TAXI = (-51.55, -14.0, -.10)             # nose to the south, against the kerb
# body lines along the car, x forward from the middle: roof and bonnet, waist, half width at the waist, half width of the roof
CAB_TOP = [(-2.43, .98), (-2.40, 1.06), (-2.30, 1.20), (-2.16, 1.52), (-2.02, 1.72), (-1.80, 1.81), (-1.30, 1.865), (-.60, 1.88), (.10, 1.865),
    (.42, 1.81), (.62, 1.70), (.95, 1.43), (1.24, 1.19), (1.36, 1.145), (1.70, 1.115), (2.05, 1.06), (2.26, .985), (2.37, .88), (2.43, .72)]
CAB_WAIST = [(-2.43, .90), (-2.30, 1.02), (-1.0, 1.05), (.6, 1.03), (1.3, 1.02), (1.9, .98), (2.26, .90), (2.43, .66)]
CAB_WIDE = [(-2.43, .76), (-2.36, .83), (-2.1, .90), (-1.4, .935), (0, .937), (1.2, .93), (1.8, .90), (2.15, .84), (2.32, .74), (2.43, .60)]
CAB_ROOF = [(-2.43, .70), (-2.3, .70), (-2.0, .66), (-1.0, .68), (.3, .67), (.62, .68), (1.24, .80), (1.36, .80), (2.0, .73), (2.3, .60), (2.43, .50)]
AXLES, WHEEL = (-1.41, 1.575), .343


def along(table, x):
    """Linear reading of a (x, value) table."""
    for (a, va), (c, vc) in zip(table, table[1:]):
        if x <= c: return va + (vc - va) * max(0.0, (x - a) / (c - a))
    return table[-1][1]


def taxi(name):
    """Electric London cab: upright glasshouse, short bonnet, round lamps, unlit sign. x forward, wheels on z = 0."""
    b = Mesh(name)
    black = M.paint('#060607', name='Taxi paint, black', rough=.10, beads=1.0, wear=0, grime=.25)
    glass = M.shop_glass('Taxi glass, tinted', beads=.9, tint='#6F7B78')
    rubber, plastic = M.plain('#0B0B0B', .8, name='Tyre rubber'), M.plain('#131415', .55, name='Bumper plastic')
    alloy, chrome = M.metal('Wheel alloy', '#8E9193', .35), M.metal('Bright trim', '#C9CBCC', .15)
    xs = sorted({-2.43, -2.40, -2.34, -2.27, -2.16, -2.03, -1.95, -.92, -.60, -.35, -.19, -.11, .15, .36, .50, .62, .78, .95, 1.06, 2.05, 2.16, 2.26,
        2.33, 2.38, 2.43, -1.26, -1.18}
                | {round(a + k * .072, 3) for a in (-1.83, 1.155) for k in range(13)})
    rows = []
    for x in xs:
        zt, zw, w, wr = (along(t, x) for t in (CAB_TOP, CAB_WAIST, CAB_WIDE, CAB_ROOF))
        rail = zt - .09 * min(1, (zt - zw) / .6)
        half = [(w * .80, .23), (w * .955, .26), (w * .985, .42), (w, .66), (w * .995, zw - .10), (w * .968, zw),
            (w * .96 + (wr - w * .96) * .90, zw + (rail - zw) * .92),
                (wr * .965, rail + .03 * min(1, (zt - zw) / .6)), (wr * .80, zt - .014), (wr * .42, zt - .002), (0.0, zt)]
        ring = []
        for y, z in half:
            for ax in AXLES:                                              # clean edge for the wheel arches
                d = math.hypot(x - ax, z - WHEEL)
                if abs(d - .395) < .055 and z < .80 and abs(x - ax) < .40: z = WHEEL + math.sqrt(max(0, .395 ** 2 - (x - ax) ** 2))
            ring.append((x, y, z))
        rows.append(ring)
    n = len(rows[0])
    for s in (-1, 1):
        v = [(x, s * y, z) for ring in rows for x, y, z in ring]
        body, panes = [], []
        for i in range(len(xs) - 1):
            xm = (xs[i] + xs[i + 1]) / 2
            for j in range(n - 1):
                zm = (rows[i][j][2] + rows[i + 1][j + 1][2]) / 2
                if j < 4 and any(math.hypot(xm - ax, zm - WHEEL) < .392 for ax in AXLES): continue
                f = (i * n + j, i * n + n + j, i * n + n + j + 1, i * n + j + 1)
                side = j == 5 and -1.95 < xm < .95 and not (-1.26 < xm < -1.18 or -.19 < xm < -.11)
                ends = j >= 7 and (.50 < xm < 1.24 or -2.30 < xm < -2.04)
                (panes if side or ends else body).append(f if s < 0 else f[::-1])
        b.add(v, body, black, smooth=True)
        sunk = [tuple(Vector(q) + (Vector((q[0], 0, .95)) - Vector(q)).normalized() * .013) for q in v]         # glass sits behind its rubber
        b.add(sunk, panes, glass, smooth=True)
        for ring in (rows[0], rows[-1]): b.add([(x, s * y, z) for x, y, z in ring] + [(ring[0][0], 0, ring[0][2])], [tuple(range(n + 1))], black)
        for ax in AXLES:
            lip = [(ax + .405 * math.cos(math.radians(a)), s * (along(CAB_WIDE, ax + .405 * math.cos(math.radians(a))) * .992 + .004),
                WHEEL + .405 * math.sin(math.radians(a))) for a in range(-12, 193, 12)]
            b.tube(lip, .024, plastic, seg=6)
            q = T(ax, s * .80, WHEEL) @ R('X', 90 * s)                    # local z points inwards
            b.lathe([(.20, -.105), (.30, -.112), (.335, -.085), (.343, -.05), (.343, .06), (.33, .10), (.20, .11)], rubber, q, seg=36, cap=False)
            b.lathe([(.0, -.070), (.05, -.075), (.055, -.055), (.19, -.050), (.215, -.095), (.225, -.095), (.225, .05)], alloy, q, seg=36, cap=False)
            for k in range(10): b.bevel_box(.05, .205, -.016, .016, -.092, -.05, alloy, .005, q @ R('Z', 36 * k))
            b.lathe([(.40, .12), (.0, .12)], M.plain('#030303', .95, name='Wheel arch dark'), q, seg=24, cap=False)
        for x in (-1.22, -.15, 1.02):                                     # shut lines
            b.tube([(x + (.10 if x > 1 and k == 0 else 0), s * (along(CAB_WIDE, x) * f + .001), z) for k,
                (f, z) in enumerate(((.956, .27), (.986, .42), (1.0, .66), (.995, .94), (.968, along(CAB_WAIST, x))))], .0035,
                M.plain('#010101', .9, name='Shut line'), seg=4)
        for x in (-.98, .08): b.bevel_box(x - .09, x + .09, s * .925, s * .955, .885, .92, black, .008)
        b.sphere((1.02, s * 1.035, 1.13), .115, black, seg=12, rings=8, squash=(.62, .85, .95))
        b.tube([(1.02, s * .90, 1.06), (1.02, s * 1.0, 1.08)], .022, black, seg=6)
        q = T(2.325, s * .635, .78) @ R('Z', 16 * s) @ R('Y', 90)         # round head lamps
        b.lathe([(.120, -.03), (.120, .03), (.105, .045), (.100, .035)], chrome, q, seg=24, cap=False)
        b.lathe([(.102, .035), (.07, .058), (.0, .068)], M.clear_glass('Lamp lens'), q, seg=24, cap=False)
        b.lathe([(.10, .0), (.04, -.04), (.0, -.045)], chrome, q, seg=20, cap=False)
        b.bevel_box(-2.415, -2.33, s * .70 - .055, s * .70 + .055, .80, 1.06, M.paint('#4E0A0B', name='Tail lamp, unlit', rough=.08), .02)
        b.bevel_box(-2.36, 1.10, s * .905, s * .93, .27, .34, plastic, .01)
    for x0, x1, w in ((2.30, 2.46, .74), (-2.47, -2.30, .82)): b.bevel_box(x0, x1, -w, w, .26, .44, plastic, .04)
    b.bevel_box(2.36, 2.455, -.36, .36, .45, .90, chrome, .05); b.bevel_box(2.40, 2.462, -.325, .325, .48, .87, plastic, .03)
    for k in range(13): b.box(2.44, 2.472, -.30 + k * .05 - .008, -.30 + k * .05 + .008, .50, .85, chrome)
    yellow, white, ink = M.plain('#B99A1C', .35, name='Number plate, yellow'), M.plain('#CFCFC8', .35, name='Number plate, white'), sign_black()
    for x, turn, col in ((2.468, 90, white), (-2.475, -90, yellow)):
        q = T(x, 0, .56 if x < 0 else .34) @ R('Z', turn)
        b.bevel_box(-.26, .26, -.006, .012, 0, .11, col, .003, q); lettering(b, 'LN00 TXI', 'ArimoB', .068, ink, q @ T(0, -.006, .021), width=.42)
    b.bevel_box(-2.42, -2.36, -.45, .45, .74, .79, chrome, .01)
    q = T(.34, 0, 1.855) @ R('Z', 90)                                     # sign on the roof, switched off
    b.bevel_box(-.25, .25, -.075, .075, 0, .035, black, .01, q)
    b.bevel_box(-.235, .235, -.065, .065, .03, .165, M.plain('#8A6A2C', .3, name='Taxi sign, unlit amber'), .03, q)
    lettering(b, 'TAXI', 'ArimoB', .085, ink, q @ T(0, -.066, .055), width=.34)
    for y, a in ((.30, 24), (-.18, 24)): b.tube([(1.22, y, 1.205), (.98, y - .30, 1.415)], .008, plastic, seg=5)
    seat = M.plain('#1C1B1D', .7, name='Cab upholstery')
    b.box(-2.3, 2.3, -.8, .8, .22, .30, plastic); b.bevel_box(.95, 1.28, -.78, .78, .70, 1.03, plastic, .05)
    b.bevel_box(-1.45, -.92, -.72, .72, .42, .70, seat, .06); b.bevel_box(-1.62, -1.42, -.72, .72, .62, 1.30, seat, .06)
    b.bevel_box(.10, .60, -.62, -.12, .42, .72, seat, .06)
    b.bevel_box(-.02, .16, -.60, -.14, .66, 1.32, seat, .06)
    b.bevel_box(.0, .12, -.48, -.26, 1.34, 1.52, seat, .04)
    b.tube([(.80 + .07 * math.sin(a), -.37 + .18 * math.cos(a), 1.02 + .17 * math.sin(a)) for a in [math.pi * k / 9 for k in range(18)]], .014,
        plastic, seg=6, closed=True)
    return b.to_object(coll(BEYOND), auto_smooth=38, name=name)


def drip_edges():
    """Long lower edges where rain gathers and falls: [((x, y, z), (x, y, z)), ...] in court coordinates."""
    court, street, blind = Flat(SW[0], SW[1]), Flat(SW[2], SW[3]), Flat(NW[2], NW[3])
    board = [court.part(4.35, 5)[0], SW[1], SW[2], street.part(0, 5.02)[1]]
    runs = [('N', inset(NW, -.40), 4.60), ('N', inset(NE, -.27), 4.68), ('S', inset(SE, -.36), 4.30), ('S', inset(board, -.415), 3.60),
            ('S', court.part(0, 4.35, -.28), 4.36), ('N', blind.part(.92, 4.10, -.35), 3.26), ('N', blind.part(4.20, 9.45, -.35), 3.26)]
    return [((*p, z + L.BASE[side] - SINK), (*q, z + L.BASE[side] - SINK)) for side, path, z in runs for p, q in zip(path, path[1:])]


def next_doors(made):
    """The fronts that carry on round the corners, on this side of both streets."""
    home = coll('Round the corners', coll(CORNERS))
    W = Windows(coll('Round the corners, windows', home), False, made)
    red, stock = M.red_brick('Red brick, far side', a='#7E3426', b='#94452F', c_='#5A241A', gloss=.6), M.stock_brick()
    ivory, white = M.render_paint('Painted stucco, ivory', '#BDB49C'), M.render_paint('Painted stucco, white', '#C9C6BB')
    low, high = [(5.4, 7.6), (8.9, 10.9), (12.1, 13.8)], [(5.4, 7.7), (9.0, 11.0), (12.2, 13.9), (15.0, 16.4)]
    trim = dict(strings=[(4.8, .2, .15), (8.4, .2, .15), (11.6, .18, .12)], dress='case')
    street_row(W, home, NE[3][0], [
        (11.1, 18.7, "St Martin's Lane west side, red brick front", dict(trim, face=red, z0=4.6, floors=high, axes=[1.3, 3.8, 6.3], w=1.25,
            cornice=(16.9, .7, .55), top=18.0, roof='gable', depth=13, lit={(1, 1): 'lit warm'}), dict(paint='#1A2A22', glow=2600)),
        (18.7, 26.4, "St Martin's Lane west side, public house", dict(trim, face=stock, z0=4.6, floors=low, axes=[1.3, 3.85, 6.4], w=1.3,
            panes=(2, 2), cornice=(14.4, .7, .55), blocks=True, top=15.6, roof='mansard', depth=13, lit={(0, 2): 'lit amber', (1, 0): 'lit warm'}),
            dict(paint='#3A1518', glow=2250)),
    ])
    street_row(W, home, SE[0][0], [
        (-32.3, -24.2, "St Martin's Lane west side, stucco front", dict(trim, face=ivory, z0=4.6, floors=low, axes=[1.4, 4.05, 6.7], w=1.3,
            cornice=(14.4, .7, .55), blocks=True, top=15.6, depth=9, lit={(2, 1): 'lit dim'}), dict(paint='#23262A', glow=2800)),
        (-24.2, -16.2, "St Martin's Lane west side, brick front", dict(trim, face=stock, z0=4.6, floors=low, axes=[1.4, 4.0, 6.6], w=1.15,
            panes=(3, 2), cornice=(14.3, .6, .45), top=15.4, roof='mansard', depth=11, lit={(1, 2): 'lit warm'}), dict(paint='#14181C')),
    ])
    street_row(W, home, SW[3][0], [
        (-17.3, -26.5, 'Charing Cross Road east side, mansion block', dict(trim, face=red, z0=4.6, floors=high, axes=[1.5, 4.6, 7.7], w=1.45,
            cornice=(17.0, .8, .62), blocks=True, top=18.2, roof='gable', depth=13, lit={(0, 1): 'lit warm', (2, 2): 'lit amber'}),
            dict(paint='#101214', glow=2700)),
        (-26.5, -35.6, 'Charing Cross Road east side, tall red front', dict(trim, face=red, z0=4.6, floors=high, axes=[1.5, 4.55, 7.6], w=1.35,
            cornice=(17.2, .7, .55), top=18.4, roof='mansard', depth=9, lit={(1, 0): 'lit pale'}), dict(paint='#2B1416')),
    ])
    street_row(W, home, NW[0][0], [
        (25.2, 19.0, 'Charing Cross Road east side, narrow front', dict(trim, face=white, z0=4.6, floors=high, axes=[1.2, 3.1, 5.0], w=1.05,
            cornice=(16.9, .7, .55), top=18.0, roof='mansard', depth=13, lit={(2, 0): 'lit warm'}), dict(paint='#13251D', glow=2500)),
    ])


def corner_buildings():
    """The four blocks at the mouths of the court, each in its own collection and lifted on to the paving at its foot."""
    root, made, granite = coll(CORNERS), {}, M.stone('Granite plinth', '#7E7C78', '#454341', .5, 2.0)
    for name, side, plan, upper, shop in (
            ('Lipman & Sons', 'S', SW, lipman_upper, lipman_shop), ('Street Burger', 'N', NW, burger_upper, burger_shop),
            ('Chipotle', 'N', NE, chipotle_upper, chipotle_shop), ('Freed of London', 'S', SE, freed_upper, freed_shop)):
        home = coll(name, root)
        up, down = Mesh(f'{name}, upper floors'), Mesh(f'{name}, shop')
        upper(up, Windows(coll(f'{name}, windows', home), True, made))
        shop(down, home)
        sweep(down, plan, [(-.30, -.16), (.015, -.16), (.015, .004), (-.30, .004)], granite)      # the side streets lie lower than the court
        lift = L.BASE[side] - SINK
        for c in (home, *home.children_recursive):
            for ob in c.objects: ob.location.z += lift
        for b in (up, down):                                              # these stay at the origin: light groups go by position
            b.v = [(x, y, z + lift) for x, y, z in b.v]
            b.to_object(home)


def build():
    """Everything at both ends of the court."""
    corner_buildings()
    far = {}
    next_doors(far)
    far_east(far)
    far_west(far)
    street_lamps()
    plane_trees()
    taxi('Parked taxi').matrix_world = T(*TAXI) @ R('Z', -91.2)
