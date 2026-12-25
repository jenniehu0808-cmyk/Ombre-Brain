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
from .core import Mesh, T, coll, instance, kelvin, rng, srgb
from .nodes import V, material


def city_wall(name='City walls', lit=.13):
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


def massing(skip_court=True):
    d = L.load('context.json')
    wall, roof = city_wall(), city_roof()
    b = Mesh('City massing')
    for it in d['buildings']:
        if skip_court and it['court']: continue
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


def ground():
    d = L.load('context.json')
    b = Mesh('City ground')
    road = M.ground('Road asphalt', '#3E3D3C', None, None, micro=1.0, film_rough=.18)
    b.quad((-420, -960, -.16), (1000, -960, -.16), (1000, 420, -.16), (-420, 420, -.16), road)
    b.to_object('CITY (backdrop)')
    w = Mesh('Thames')
    m, g = material('River, night')
    p = g.position()
    c, _ = g.image(M.tex('noise'), g.comb(p.x * .021, p.y * .021, 0.0)); c2, _ = g.image(M.tex('noise'), g.comb(p.x * .11, p.y * .11, 0.0))
    n = ((0.0, 0.0, 1.0) + g.comb((c.x - .5) * .12 + (c2.x - .5) * .16, (c.y - .5) * .12 + (c2.y - .5) * .16, 0.0)) if False else g.vmath('NORMALIZE', g.comb((c.x - .5) * .12 + (c2.x - .5) * .16, (c.y - .5) * .12 + (c2.y - .5) * .16, 1.0))
    g.surface(g.principled(Base_Color=srgb('#141A1C'), Roughness=.08, IOR=1.33, Normal=n))
    for rg in d['water']:
        polys = [[Vector((x, y, 0)) for x, y in rg]]
        tri = tessellate_polygon(polys)
        w.add([(x, y, -.05) for x, y in rg], [t if (polys[0][t[1]] - polys[0][t[0]]).cross(polys[0][t[2]] - polys[0][t[0]]).z > 0 else t[::-1] for t in tri], m)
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
            q = a.lerp(c, (nxt - run) / L_ if L_ else 0); b.sphere((q.x, q.y, 1.2), .55, done if nxt < 50 else todo, seg=8, rings=6); nxt += 11.0
        run += L_
    return b.to_object('WALK (route markers)', auto_smooth=None)


def build():
    massing(); ground()
