"""What the wind brings in from Charing Cross Road: wet plane leaves, a few
twigs and seed balls, and the odd scrap of paper.

They lie where water and draughts leave them: along the repair strip, against
the plinths, in the corners of doorways, a couple afloat in the puddles.
"""
import math

from . import layout as L
from . import mats as M
from .core import Mesh, R, S, T, coll, instance, rng, srgb
from .nodes import material
from .street import TRENCH, water, z_at

COL = 'LEAVES'
LOBES = ((0, 1.0, 31), (50, .93, 28), (-50, .93, 28), (103, .72, 30), (-103, .72, 30))      # angle from the tip, reach, half width


def leaf_material():
    """Dead leaf, soaked: colour from the mesh, a skin of water on top."""
    def build(nm):
        m, g = material(nm)
        a = g.attr('Col'); n = g.noise(g.position() * 260.0, 1.0, detail=2)
        g.surface(g.principled(Base_Color=a * (.75 + n * .5), Roughness=.42, Coat_Weight=1.0, Coat_Roughness=.07, Coat_IOR=1.33, Normal=g.bump(n, .25, .0006)))
        return m
    return M._get('Plane leaf, wet', build)


def leaf_mesh(k):
    """A London plane leaf, about 14 cm across: five toothed lobes, veins, a curl."""
    r = rng('plane leaf', k); b = Mesh(f'Plane leaf {k}'); mt = leaf_material()
    size = r.uniform(.056, .088); n, rings = 144, 6
    hue = r.choice(((.150, .066, .020), (.190, .090, .024), (.105, .048, .018), (.225, .125, .030), (.080, .040, .018)))
    curl, twist, ph = r.uniform(.05, .34), r.uniform(-.25, .25), r.uniform(0, 6)
    bent = [q[1] * r.uniform(.88, 1.10) for q in LOBES]
    out = []
    for i in range(n):
        a = -180 + 360 * i / n; e = .47
        for (c, _, w), ln in zip(LOBES, bent):
            d = abs(a - c) / w
            if d < 1.3: e = max(e, .47 + (ln - .47) * math.exp(-(2.15 * d) ** .95) + .040 * math.sin(math.pi * min(1, d)) * max(0, math.sin(d * 9.5 + ph)))      # pointed, a few coarse teeth
        if abs(a) > 150: e *= .50 + .50 * (180 - abs(a)) / 30                                   # notch at the stalk
        out.append(e)
    v, col = [(0, 0, 0)], [tuple(c * 1.5 for c in hue)]
    for j in range(1, rings + 1):
        t = j / rings
        for i in range(n):
            a = math.radians(-180 + 360 * i / n); q = out[i] * t * size; x, y = q * math.sin(a), q * math.cos(a)
            vein = max(math.exp(-(math.degrees(a) - c) ** 2 / (2 * (2.6 / max(t, .25)) ** 2)) for c, _, _ in LOBES)
            z = curl * q * q / size * (1.2 + math.sin(2 * a + ph)) + twist * x * y / size + .0016 * math.sin(9 * a + ph) * t * t + .0011 * vein * (1 - t)
            v.append((x, y, z + .0012)); s = .74 + .52 * vein * (1 - .5 * t) - .22 * t * t + .10 * math.sin(5 * a + 3 * t + ph); col.append(tuple(max(.004, c * s) for c in hue))
    F = [(0, 1 + (i + 1) % n, 1 + i) for i in range(n)] + [(1 + (j - 1) * n + i, 1 + (j - 1) * n + (i + 1) % n, 1 + j * n + (i + 1) % n, 1 + j * n + i) for j in range(1, rings) for i in range(n)]
    b.add(v, F, mt, smooth=True)
    b.tube([(0, -.012, .002), (.002, -.035, .003), (-.003, -.062, .002 + .01 * curl)], [.0016, .0013, .0011], M.plain('#3A2410', .5, name='Leaf stalk'), seg=5)
    me = b.to_mesh(auto_smooth=None)
    at = me.attributes.get('Col') or me.attributes.new('Col', 'FLOAT_COLOR', 'POINT')
    if at.domain == 'POINT':
        for i, c in enumerate(col): at.data[i].color = (*c, 1.0)
    return me


def _spots():
    """Places for leaves: [(x, y, how far it may lift)], thick in some corners, bare in others."""
    r = rng('leaf spots'); out = []
    for _ in range(26): out.append((r.uniform(-34, 40), r.gauss(sum(TRENCH) / 2, .16), .4))               # the lowest line of the court
    for _ in range(12): out.append((r.uniform(-36, 40), r.uniform(-1.9, 1.9), .8))                         # loose in the road
    for side in ('N', 'S'):
        s = 1 if side == 'N' else -1
        for i, x in enumerate(L.PIERS[side]):
            if r.random() < .62:                                                                          # drifts against the west face of a pier
                for _ in range(r.choice((1, 1, 2, 3, 5))): out.append((x - r.uniform(.30, .62), s * (L.FACE - r.uniform(-.02, .22)), 1.2))
    out += [(-7.62, -.62, .2), (-5.02, -.47, .2), (-6.02, .10, .1), (9.10, .42, .1), (6.42, -.36, .2), (-11.2, -.52, .2)]   # at the puddles
    return out


def build():
    coll(COL)
    r = rng('leaves'); kinds = [leaf_mesh(k) for k in range(7)]
    for x, y, lift in _spots():
        q = r.random() * lift
        m = T(x, y, z_at(x, y) + .0006) @ R('Z', r.uniform(0, 360)) @ R('X', r.uniform(-9, 9) * q) @ R('Y', r.uniform(-9, 9) * q) @ S(r.uniform(.85, 1.15))
        if q > .9 and r.random() < .5: m = m @ T(0, 0, .010) @ R('X', 180)                                  # some land face down
        instance(r.choice(kinds), COL, matrix=m)
    b = Mesh('Twigs and seed balls'); bark = M.plain('#2A2016', .6, name='Plane twig', var=.3); ball = M.plain('#4A3820', .95, name='Plane seed ball', var=.3)
    for _ in range(22):
        x, y = r.uniform(-36, 40), r.choice((r.gauss(.04, .3), r.uniform(-3.0, 3.0))); z = z_at(x, y) + .003; a = r.uniform(0, 6.28); ln = r.uniform(.05, .17)
        p = [(x + ln * t * math.cos(a) + r.uniform(-.006, .006), y + ln * t * math.sin(a) + r.uniform(-.006, .006), z + .002 * r.random()) for t in (0, .3, .62, 1)]
        b.tube(p, [.0021, .0019, .0015, .0009], bark, seg=5)
    for x, y in ((-8.35, .71), (-4.4, -1.35), (3.1, .62), (-16.8, -.9), (12.4, 1.3)): b.sphere((x, y, z_at(x, y) + .011), .0125, ball, seg=14, rings=9)
    b.to_object(COL)
