"""The rest of the city, as quiet mass: every building between Cecil Court and
the Royal Festival Hall, the river, the trees, and the line of the walk.

Heights come from OpenStreetMap tags where they exist and are estimates where
they do not; this is a backdrop until each block gets its own turn.
"""
import math

from mathutils import Vector
from mathutils.geometry import tessellate_polygon

from . import layout as L
from . import mats as M
from .core import Mesh, R, T, coll, kelvin, rng, srgb
from .nodes import V, material


def city_wall(name='City walls', lit=.045):
    """Dark masonry with a grid of windows, a few of them lit."""
    import bpy
    old = bpy.data.materials.get(name)
    if old: return old
    m, g = material(name)
    p, n, u, v, tu, tv, up = M._planar(g)
    cw, ch = 2.7, 3.45
    cx, cy = (u / cw).floor(), (v / ch).floor()
    fx, fy = (u / cw).fract(), (v / ch).fract()
    r = g.white(g.comb(cx, cy, g.obj_random() * 57.0), dims='3D', color=True)
    win = fx.smooth(.24, .27) * fx.smooth(.72, .69) * fy.smooth(.26, .29) * fy.smooth(.84, .81) * (1.0 - up)
    s1, s2, s3, _ = M._atlas(g, u, v, .03)
    base = g.mix(s1, srgb('#3B3029'), srgb('#5B5146'))
    col = g.mix(win, base, srgb('#0C0E11'))
    on = g.math('LESS_THAN', r.x, lit) * win
    warm = g.mix(r.y, tuple(kelvin(2400)) + (1,), tuple(kelvin(4000)) + (1,))
    g.surface(g.principled(Base_Color=col, Roughness=g.mixf(win, .55, .12), Emission_Color=warm, Emission_Strength=on * (.35 + r.z * 1.6)))
    m.cycles.emission_sampling = 'NONE'
    return m


def city_roof(name='City roofs, wet'):
    import bpy
    old = bpy.data.materials.get(name)
    if old: return old
    m, g = material(name)
    p, n, u, v, tu, tv, up = M._planar(g)
    s1, s2, s3, _ = M._atlas(g, u, v, .05)
    f1, f2, f3, _ = M._atlas(g, u, v, .4)
    pud = s1.smooth(.62, .70)
    col = g.mix(s2, srgb('#2C2F33'), srgb('#4A4C4E'))
    g.surface(g.principled(Base_Color=col * .8, Roughness=g.mixf(pud, .38, .06), Coat_Weight=.6, Coat_Roughness=g.mixf(pud, .25, .03)))
    return m


# The blocks at both ends are modelled in corners.py, so the backdrop is trimmed
# round them. (x0, y0, x1, y1): keep only what lies beyond the given line; and
# areas where whole buildings go.
BEYOND = [((44, -45, 68, 45), 68, 1), ((-84, -55, -58, 55), -84, -1)]
GONE = [(22.5, 11, 40, 26.4), (28, -32.3, 40, -16), (-43, -35.6, -28, -17), (-43, 18.5, -27, 25.2)]


def _cut(ring, x, keep):
    """Part of a ring on one side of the line x = const (keep +1: larger x)."""
    out = []
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        a, b = (x0 - x) * keep >= 0, (x1 - x) * keep >= 0
        if a: out.append([x0, y0])
        if a != b: t = (x - x0) / (x1 - x0); out.append([x, y0 + (y1 - y0) * t])
    return out


def _trim(it):
    """The building with the modelled street ends taken out of it, or None."""
    xs, ys = [p[0] for p in it['o']], [p[1] for p in it['o']]
    bb = (min(xs), min(ys), max(xs), max(ys)); size = max(1e-6, (bb[2] - bb[0]) * (bb[3] - bb[1]))
    share = lambda q: max(0, min(bb[2], q[2]) - max(bb[0], q[0])) * max(0, min(bb[3], q[3]) - max(bb[1], q[1])) / size
    if any(share(q) > .5 for q in GONE): return None
    for q, x, keep in BEYOND:
        if share(q) > 0:
            o = _cut(it['o'], x, keep)
            if len(o) < 3 or max(p[0] for p in o) - min(p[0] for p in o) < .5: return None
            it = dict(it, o=o, i=[r for r in (_cut(h, x, keep) for h in it['i']) if len(r) > 2])
    return it


def massing(skip_court=True):
    d = L.load('context.json')
    wall, roof = city_wall(), city_roof()
    b = Mesh('City massing')
    for it in d['buildings']:
        if skip_court and it['court']: continue
        if it['n'] == 'London Eye' or (it['p'] and 505 < it['o'][0][0] < 560 and -915 < it['o'][0][1] < -765): continue   # a wheel, not a wall: see eye()
        it = _trim(it)
        if it is None: continue
        rings = [it['o']] + it['i']
        z0, z1 = it['b'], it['h']
        area = sum(a[0] * c[1] - c[0] * a[1] for a, c in zip(it['o'], it['o'][1:] + it['o'][:1])) / 2
        polys = []
        for k, rg in enumerate(rings):
            s = sum(a[0] * c[1] - c[0] * a[1] for a, c in zip(rg, rg[1:] + rg[:1]))
            rg = rg if (s > 0) == (k == 0) else rg[::-1]
            n = len(rg)
            b.add([(x, y, z0) for x, y in rg] + [(x, y, z1) for x, y in rg], [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], wall)
            polys.append([Vector((x, y, 0)) for x, y in rg])
        flat = [q for p in polys for q in p]
        tri = tessellate_polygon(polys)
        up = lambda t: ((flat[t[1]] - flat[t[0]]).cross(flat[t[2]] - flat[t[0]])).z > 0
        b.add([(q.x, q.y, z1) for q in flat], [t if up(t) else t[::-1] for t in tri], roof)
    ob = b.to_object('CITY (backdrop)', auto_smooth=None)
    landmarks()
    return ob


def landmarks():
    """The few silhouettes that make the skyline London."""
    st = M.stone('Portland stone, city', '#B9B4A6', '#6E6A60', .6, .3); lead = M.lead()
    b = Mesh('Landmarks')
    # St Martin-in-the-Fields: tower and steeple over the west portico
    x, y = 40.0, -206.0
    b.box(x - 4.5, x + 4.5, y - 4.5, y + 4.5, 0, 27, st)
    b.box(x - 3.9, x + 3.9, y - 3.9, y + 3.9, 27, 36, st)
    b.lathe([(3.6, 36), (3.6, 42), (3.0, 42.5), (2.6, 46), (1.7, 50), (.7, 56), (.15, 60)], st, T(x, y, 0), seg=8, smooth=False)
    # Nelson's Column
    b.box(-20, -10, -333, -323, 0, 5, st)
    b.lathe([(1.9, 5), (1.75, 40), (2.6, 42.5), (2.6, 44), (.7, 45), (.55, 50), (.2, 51.6)], st, T(-15, -328, 0), seg=16)
    # London Coliseum: tower and globe
    b.box(73, 80, -92, -85, 20, 33, st)
    b.lathe([(3.4, 33), (3.0, 37), (1.8, 38.5), (1.7, 40)], st, T(76.5, -88.5, 0), seg=16)
    b.sphere((76.5, -88.5, 41.6), 1.7, M.glow('Coliseum globe', temp=3000, strength=3.0, sample=False), seg=20, rings=12)
    b.to_object('CITY (backdrop)')
    eye(); bridge(); festival_hall(); far_city()


def eye():
    """The London Eye, from its outline on the map: 120 m across, hub at 69 m."""
    b = Mesh('London Eye'); st = M.paint('#D8DBDE', name='White steel', rough=.4, beads=0, wear=0, grime=.1); led = M.glow('London Eye lamps', col='#FF6A78', strength=2.2, sample=False); pod = M.glow('London Eye capsules', temp=3600, strength=1.1, sample=False)
    c, u, n = Vector((525.2, -839.4, 69.0)), Vector((-.156, -.988, 0)), Vector((.988, -.156, 0)); up = Vector((0, 0, 1))
    at = lambda a, r, k=0.0: c + u * (r * math.cos(a)) + up * (r * math.sin(a)) + n * k
    N = 96
    for r, k, w, mt in ((60.0, -2.2, .34, led), (60.0, 2.2, .34, led), (56.6, 0.0, .30, st)): b.tube([tuple(at(2 * math.pi * i / N, r, k)) for i in range(N)], w, mt, seg=6, closed=True)
    for i in range(64):
        a = 2 * math.pi * i / 64; b.tube([tuple(at(a, 1.6, 4.0 * (-1) ** i)), tuple(at(a, 56.8))], .055, st, seg=3)
        if i % 2 == 0: b.sphere(tuple(at(a, 63.4)), 2.6, pod, seg=10, rings=8)
    b.tube([tuple(c - n * 5), tuple(c + n * 9)], 1.7, st, seg=12)
    for q in (-1, 1): b.tube([tuple(c + n * 7), tuple(Vector((c.x, c.y, 0)) + n * 33 + u * (15 * q))], [1.0, 1.5], st, seg=10)
    for q in (-1, 1): b.tube([tuple(c + n * 9), tuple(Vector((c.x, c.y, 0)) + n * 78 + u * (4 * q))], .16, st, seg=4)
    b.to_object('CITY (backdrop)')


def bridge():
    """Hungerford railway bridge between the two white Golden Jubilee footbridges."""
    b = Mesh('Golden Jubilee Bridge'); iron = M.iron('Bridge iron', col='#3A3F42', rough=.5); wh = M.glow('Bridge pylon, floodlit', temp=4600, strength=.55, sample=False); deck = M.glow('Bridge deck, lamplit', temp=3800, strength=.40, sample=False)
    a, d, p = Vector((368.0, -425.8, 0)), Vector((.880, -.474, 0)), Vector((-.474, -.880, 0)); ln = 312.0
    q = lambda s, k, z: tuple(a + d * s + p * k + Vector((0, 0, z)))
    bar = lambda s0, s1, k0, k1, z0, z1, m: b.add([q(s, k, z) for z in (z0, z1) for s, k in ((s0, k0), (s0, k1), (s1, k1), (s1, k0))], [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], m)
    bar(-30, ln + 40, 6, 20, 7.2, 8.4, iron)
    for k in (6, 20): bar(-10, ln + 6, k - .3, k + .3, 8.4, 9.0, iron); bar(-10, ln + 6, k - .3, k + .3, 12.4, 13.0, iron)
    for i in range(46):
        s = -8 + i * 7.0
        for k in (6, 20): b.tube([q(s, k, 8.8), q(s + 7.0, k, 12.6)], .18, iron, seg=4); b.tube([q(s + 7.0, k, 8.8), q(s, k, 12.6)], .18, iron, seg=4)
    for k, o in ((0, -1), (26, 1)):                                      # the footbridges, downstream and upstream
        bar(-4, ln + 4, k - 2.35, k + 2.35, 8.3, 8.75, iron); bar(-4, ln + 4, k - 1.9, k + 1.9, 8.75, 8.80, deck)
        for i in range(7):
            s = 24 + i * 44.0; top = q(s, k + o * 8.5, 33.0); b.tube([q(s, k + o * 1.2, 1.0), q(s, k + o * 5.2, 18.0), top], [.48, .52, .16], wh, seg=8)
            for j in (-20, -14, -8, -3, 3, 8, 14, 20): b.tube([top, q(s + j, k - o * 1.9, 8.8)], .05, wh, seg=3)
    for s in (24, 68, 112, 156, 200, 244, 288): b.lathe([(2.6, -1), (2.6, 7.2)], M.stone('Portland stone, city', '#B9B4A6', '#6E6A60', .6, .3), T(*q(s, 13, 0)), seg=12)
    b.to_object('CITY (backdrop)')


def festival_hall():
    """Royal Festival Hall: the walk ends at its river front, so its lamps are on."""
    b = Mesh('Royal Festival Hall, first pass'); cop = M.plain('#5E7C6E', .5, name='Copper roof, green', var=.35); glass = M.glow('Festival Hall foyers', temp=2900, strength=3.0, sample=False); st = M.stone('Portland stone, city', '#B9B4A6', '#6E6A60', .6, .3)
    a, c = Vector((682, -580, 0)), Vector((727, -519, 0)); e = (c - a).normalized(); n = Vector((-e.y, e.x, 0)); w = (c - a).length; mid = (a + c) / 2
    q = lambda s, k, z: tuple(mid + e * s - n * k + Vector((0, 0, z)))          # k runs from the river front into the hall
    for i in range(15):                                                  # tall foyer windows over the terrace
        s0 = -w / 2 + 2 + i * (w - 4) / 15
        for z0, z1 in ((4.6, 8.6), (9.4, 14.6)): b.quad(q(s0 + .35, -.25, z0), q(s0 + (w - 4) / 15 - .35, -.25, z0), q(s0 + (w - 4) / 15 - .35, -.25, z1), q(s0 + .35, -.25, z1), glass)
    m = 18; arc = [(-26 + 52 * i / m, 24.0 + 8.0 * math.cos(math.pi * (i / m - .5)) ** .9) for i in range(m + 1)]
    b.add([q(s, 10, z) for s, z in arc] + [q(s, 60, z) for s, z in arc], [(i, i + 1, m + 2 + i, m + 1 + i) for i in range(m)] + [(i + 1, i, m + 1 + i, m + 2 + i) for i in range(m)], cop)
    for k in (10, 60): b.add([q(s, k, z) for s, z in arc] + [q(26, k, 22.0), q(-26, k, 22.0)], [tuple(range(m + 3)), tuple(range(m + 2, -1, -1))], st)
    b.to_object('CITY (backdrop)')


# far landmarks: (metres east, north of the court from latitude and longitude, height, half width at foot, half width at top, sides)
FAR = {'The Shard': (2862, -723, 310, 34, 3, 4), '22 Bishopsgate': (3112, 400, 278, 27, 25, 4), 'Leadenhall Building': (3160, 334, 225, 26, 9, 4), '30 St Mary Axe': (3292, 389, 180, 25, 8, 12),
       '20 Fenchurch Street': (3070, 33, 160, 24, 29, 4), 'Tower 42': (3035, 478, 183, 22, 22, 6), '110 Bishopsgate': (3236, 578, 202, 20, 19, 4), 'The Scalpel': (3229, 256, 190, 22, 6, 4), '8 Bishopsgate': (3105, 350, 204, 20, 19, 4),
       'Tate Modern': (1968, -378, 99, 6, 5.5, 4), 'Oxo Tower': (1351, -300, 67, 5, 3.5, 4)}
THAMES = [(738, -311), (1100, -215), (1603, -240), (2016, -287), (2309, -394), (2754, -509), (3588, -826)]


def far_city():
    """Beyond Waterloo Bridge: loose blocks, the river running on, and the
    towers on their true bearings, half dissolved in rain."""
    r = rng('far city'); wall, roof = city_wall('City walls, far', lit=.07), city_roof(); b = Mesh('Far city')
    ca, sa = math.cos(math.radians(L.COURT_ANGLE)), math.sin(math.radians(L.COURT_ANGLE))
    turn = lambda e, n: (e * ca + n * sa, -e * sa + n * ca)

    def off_river(x, y):
        best = 1e9
        for (x0, y0), (x1, y1) in zip(THAMES, THAMES[1:]):
            t = max(0, min(1, ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / ((x1 - x0) ** 2 + (y1 - y0) ** 2))); best = min(best, math.hypot(x - x0 - t * (x1 - x0), y - y0 - t * (y1 - y0)))
        return best
    n = 0
    while n < 2600:
        x = 1000 + 2900 * r.random() ** 1.15; y = r.uniform(-1500, 1000)
        if n > 2250: x, y = r.uniform(640, 1100), r.uniform(-2000, -965)          # Lambeth, behind the wheel
        if off_river(x, y) < 150: continue
        h = r.uniform(13, 30) + (r.random() < .06) * r.uniform(8, 40); w, d = r.uniform(9, 26), r.uniform(9, 24); m = T(x, y, 0) @ R('Z', r.choice((0, 0, 12, -18, 31)))
        b.box(-w, w, -d, d, 0, h, wall, m); b.quad((-w, -d, h + .1), (w, -d, h + .1), (w, d, h + .1), (-w, d, h + .1), roof, m); n += 1
    glassy = city_wall('City walls, towers', lit=.26)
    for name, (e, nn, h, w0, w1, k) in FAR.items():
        x, y = turn(e, nn); b.lathe([(w0 * 1.3, 0), (w1 * 1.3, h)], glassy, T(x, y, 0) @ R('Z', 45), seg=k, smooth=False)
        b.sphere((x, y, h + 1.5), 1.6, M.glow('Aircraft warning lamp', col='#FF2A1A', strength=14, sample=False), seg=8, rings=6)
    x, y = turn(2037, 311); st = M.glow("St Paul's, floodlit", temp=3300, strength=.42, sample=False)
    b.box(-52, 52, -17, 17, 0, 34, st, T(x, y, 0)); b.lathe([(20, 34), (20, 52), (17.5, 53), (17.5, 62), (16.8, 66), (15, 74), (11, 81), (5, 86), (3, 87), (3, 97), (1.4, 101), (.4, 111)], st, T(x, y, 0), seg=24)
    for q in (-1, 1): b.lathe([(5.5, 0), (5.5, 45), (4, 52), (2.5, 58), (.4, 65)], st, T(x - 50, y + 13 * q, 0), seg=10)
    b.to_object('CITY (backdrop)')
    g = Mesh('Far streets'); g.quad((1000, -2200, -.17), (6200, -2200, -.17), (6200, 1800, -.17), (1000, 1800, -.17), street_floor()); g.quad((-420, 420, -.17), (1000, 420, -.17), (1000, 1800, -.17), (-420, 1800, -.17), street_floor()); g.quad((-420, -2200, -.17), (1000, -2200, -.17), (1000, -960, -.17), (-420, -960, -.17), street_floor()); g.to_object('CITY (backdrop)')


def street_floor(name='City streets, lamplit and wet'):
    """Wet asphalt seen from above. The lamps are drawn as pools of light: one
    to every cell of a loose grid, and the buildings hide those that miss a street."""
    import bpy
    old = bpy.data.materials.get(name)
    if old: return old
    m, g = material(name)
    p = g.position(); sp = 23.0
    wet, _ = g.image(M.tex('noise'), g.comb(p.x * .013, p.y * .013, 0.0)); fine, _ = g.image(M.tex('noise'), g.comb(p.x * .19, p.y * .19, 0.0))
    warm, cool = tuple(kelvin(2500)) + (1,), tuple(kelvin(3900)) + (1,)
    tot = None
    for k, (ox, oy) in enumerate(((0.0, 0.0), (11.5, 11.5))):                   # two staggered grids of lamps
        cx, cy = ((p.x + ox) / sp).floor(), ((p.y + oy) / sp).floor(); r = g.white(g.comb(cx, cy, 3.0 + k), dims='3D', color=True)
        dx = p.x + ox - (cx + .5 + (r.x - .5) * .62) * sp; dy = p.y + oy - (cy + .5 + (r.y - .5) * .62) * sp; d2 = dx * dx + dy * dy
        pool = 1.0 / (1.0 + d2 / 14.0) ** 2.0 * (1.0 - (d2 / 130.0)).max(0.0) * (.12 + r.z ** 1.6 * 1.25)
        c = g.mix(r.y.smooth(.66, .82), warm, cool); c = g.mix(1.0, c, g.comb(pool, pool, pool), 'MULTIPLY')
        tot = c if tot is None else g.mix(1.0, tot, c, 'ADD')
    tot = g.mix(1.0, tot, g.comb(.10, .062, .034), 'ADD')
    sheen = .35 + wet.x * .9 + (fine.x - .5) * .5
    g.surface(g.principled(Base_Color=srgb('#2A2A2B'), Roughness=.16, Coat_Weight=.5, Coat_Roughness=.05, Emission_Color=tot, Emission_Strength=sheen * 1.0))
    m.cycles.emission_sampling = 'NONE'
    return m


def ground():
    d = L.load('context.json')
    b = Mesh('City ground')
    b.quad((-420, -960, -.16), (1000, -960, -.16), (1000, 420, -.16), (-420, 420, -.16), street_floor())
    b.to_object('CITY (backdrop)')
    w = Mesh('Thames')
    m, g = material('River, night')
    p = g.position()
    c, _ = g.image(M.tex('noise'), g.comb(p.x * .021, p.y * .021, 0.0)); c2, _ = g.image(M.tex('noise'), g.comb(p.x * .11, p.y * .11, 0.0))
    n = g.vmath('NORMALIZE', g.comb((c.x - .5) * .12 + (c2.x - .5) * .16, (c.y - .5) * .12 + (c2.y - .5) * .16, 1.0))
    g.surface(g.principled(Base_Color=srgb('#141A1C'), Roughness=.08, IOR=1.33, Normal=n))
    far = [(x, y + 118) for x, y in THAMES] + [(x, y - 118) for x, y in THAMES[::-1]]
    for z, rg in [(-.05, q) for q in d['water']] + [(-.10, far)]:
        polys = [[Vector((x, y, 0)) for x, y in rg]]
        tri = tessellate_polygon(polys)
        w.add([(x, y, z) for x, y in rg], [t if (polys[0][t[1]] - polys[0][t[0]]).cross(polys[0][t[2]] - polys[0][t[0]]).z > 0 else t[::-1] for t in tri], m)
    w.to_object('CITY (backdrop)', auto_smooth=None)


def walk_line(first=0):
    """The route as a string of small lamps: lit where a block is finished."""
    d = L.load('context.json')
    pts = [Vector((x, y, 0)) for x, y in d['route']]
    b = Mesh('Walk markers')
    done = M.glow('Walk marker, lit', temp=2600, strength=30, sample=False); todo = M.glow('Walk marker, to come', temp=2600, strength=1.6, sample=False)
    run = 0.0; nxt = 0.0
    for a, c in zip(pts, pts[1:]):
        L_ = (c - a).length
        while nxt <= run + L_:
            q = a.lerp(c, (nxt - run) / L_ if L_ else 0); z = 9.8 if 748 < nxt < 1066 else 1.2      # up on the bridge deck
            if nxt > 46: b.sphere((q.x, q.y, z), .55, todo, seg=8, rings=6)            # the finished block shines by itself
            nxt += 11.0
        run += L_
    return b.to_object('WALK (route markers)', auto_smooth=None)


def build():
    massing(); ground()
    w = walk_line(); w.hide_render = True; w.hide_set(True)              # shown only in the view from the air
