"""Christmas in the court: garland swags with chandeliers, a dressed shopfront,
wreaths and a small lit fir.

Each swag is an X in plan: four fat arms of evergreen run from fixings on the
first-floor walls to one chandelier over the middle of the court. Positions and
sizes are measured on a photograph of December 2019 and checked against 2016,
2023 and 2024. The coloured festoon of older photographs has gone, so it is not
here. Fir is instanced: a garland object is only a cloud of points that a small
node group dresses with sprigs from the parts collection.
"""
import math

import bpy
from mathutils import Matrix, Quaternion, Vector

from . import facade as FA
from . import layout as L
from . import mats as M
from . import shopfront as SF
from .core import Mesh, R, S, T, bezier, catenary, coll, instance, kelvin, link, rng, srgb
from .nodes import V, material
from .street import z_at

UP = Vector((0, 0, 1))
GOLDEN = math.radians(137.508)

# --- swags, east to west (the numbering of groups.py) ----------------------
# hub: the ring where the wires meet. south, north: x and z of the two eye
# bolts on each upper wall; sound_height() nudges them on to flat masonry.
# turn, tilt: how the chandelier happens to hang, in degrees.
SWAGS = [
    dict(hub=(32.05, -.10, 6.03), south=((33.40, 6.22), (30.19, 6.14)), north=((33.91, 6.16), (30.71, 6.25)), turn=2.0, tilt=(.8, -.5)),
    dict(hub=(13.42, .00, 5.83), south=((15.10, 5.94), (11.95, 5.99)), north=((15.90, 5.92), (11.79, 5.97)), turn=-3.5, tilt=(-1.0, .9)),
    dict(hub=(2.51, .05, 5.83), south=((3.30, 6.12), (-1.88, 6.04)), north=((6.09, 6.07), (1.80, 6.15)), turn=13.0, tilt=(1.9, -1.6)),
    dict(hub=(-9.91, .09, 5.83), south=((-9.30, 6.27), (-14.50, 6.33)), north=((-5.73, 6.31), (-9.83, 6.24)), turn=4.0, tilt=(-.6, -1.1)),
    dict(hub=(-35.25, .19, 5.73), south=((-32.75, 6.28), (-37.25, 6.33)), north=((-32.05, 6.35), (-38.15, 6.27)), turn=-1.5, tilt=(1.2, .7)),
]
EYE = .055                  # the eye bolts stand this far off the wall
BARE = (.25, .33)           # share of each wire left bare next to the wall
SAG = (.33, .42)            # dip of a garland arm below its chord
GARLAND_R = .162            # reach of the needles from the core
SPRIGS_PER_M = 134
PINS_PER_M = 75

# --- chandelier, measured down from the hook it hangs on ------------------
ARMS = 6
RING = .420                 # radius of the ring of candles: 1.08 m over the pans
PAN = (.120, -.305)         # drip pan: radius, height of its rim
CANDLE = (.0525, .195)      # fat resin candle: radius, height
HOOK = .070                 # from the hub ring down to the chandelier's own loop

# --- fir sprigs -----------------------------------------------------------
# length and side shoots (place on the stem, angle, length); bush: how far the
# needles spread out of the flat; sweep: bend sideways, droop: bend down.
SPRIG = .155
SPRIGS = [
    dict(length=.158, shoots=((.26, 50, .080), (.40, -46, .078), (.62, 40, .046)), bush=.45, sweep=.010, droop=.018),
    dict(length=.140, shoots=((.32, -52, .070), (.52, 44, .060)), bush=.60, sweep=-.014, droop=.010),
    dict(length=.170, shoots=((.22, 48, .066), (.34, -52, .084), (.55, 46, .058), (.68, -40, .040)), bush=.35, sweep=.006, droop=.026),
    dict(length=.120, shoots=((.38, 46, .062), (.44, -50, .058)), bush=.85, sweep=.0, droop=.006),
    dict(length=.165, shoots=((.46, -42, .070),), bush=.70, sweep=.022, droop=.030),
    dict(length=.148, shoots=((.20, -54, .074), (.30, 52, .076), (.58, -44, .050)), bush=.50, sweep=-.008, droop=.014),
]
NEEDLE = .0285              # length, width and spacing of a fir needle
NEEDLE_W = .0037
NEEDLE_GAP = .0021
TUFTS_PER_M = 210           # coarse dark tufts that fill the inside of a garland


# --------------------------------------------------------------------------
# materials
# --------------------------------------------------------------------------
def needles():
    return M.foliage('Fir needles', a='#4B6942', b='#26412A')


def heart_dark():
    return M.plain('#070D08', .95, name='Garland heart')


def green_flex():
    return M.plain('#0C1A10', .5, name='Light string flex')


def black_flex():
    return M.plain('#0B0B0C', .42, name='Rubber flex')


def _glow_strength(g, full, seen, reach):
    """Strength of a small emitter. The camera gets `seen`, dim enough to keep
    its colour. Mirrors, glass and anything within `reach` metres get `full`.
    Diffuse surfaces further off get nothing: the lamps light those, and tiny
    bulbs hit by chance would only pepper them with noise."""
    lp = g.node('ShaderNodeLightPath')
    far = V(g, lp.outputs['Is Diffuse Ray']) * (V(g, lp.outputs['Ray Length']) > reach)
    return g.mixf(V(g, lp.outputs['Is Camera Ray']), full * (1.0 - far), seen)


def bulb(name, middle, edge, full, seen, reach=.25):
    """Material of a tiny bulb, hot in the middle and deeper in colour at its
    edge. seen: strengths the camera sees in the middle and at the edge."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, g = material(name)
    lw = g.node('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = .5
    rim = V(g, lw.outputs['Facing'])
    g.surface(g.emission(g.mix(rim, middle, edge), _glow_strength(g, full, g.mixf(rim, *seen), reach)))
    m.cycles.emission_sampling = 'NONE'
    return m


def pin_glow(cold=False):
    """Warm white LED; one in forty-odd is a cold white flasher, as in 2019."""
    if cold:
        return bulb('Pin light, cold white', kelvin(8500), kelvin(12000), 57, (6.6, 1.8))
    return bulb('Pin light, warm white', kelvin(2900), kelvin(2150), 95, (11.0, 3.0))


def candle_wax():
    """Resin candle lit from inside: brightest low down, deep amber at the
    dripping rim. AgX bleaches amber above a strength of about 1, hence the dim
    camera value; the wax is dark so that a lamp close by cannot whiten it."""
    name = 'Candle wax, lit'
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, g = material(name)
    h = g.uv().y
    lw = g.node('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = .30
    col = g.ramp(h, [(.0, srgb('#FFB640')), (.55, srgb('#FFA526')), (1.0, srgb('#FF8C10'))])
    st = g.mixf(h.smooth(.10, 1.0), 1.05, .42) * (1.0 - V(g, lw.outputs['Facing']) * .5)
    g.surface(g.principled(Base_Color=(.12, .05, .006, 1), Roughness=.4, Coat_Weight=.4, Coat_Roughness=.12,
                           Emission_Color=col, Emission_Strength=_glow_strength(g, st * 6.0, st, .8)))
    m.cycles.emission_sampling = 'NONE'
    return m


# --------------------------------------------------------------------------
# parts library and the node group that places parts on points
# --------------------------------------------------------------------------
def parts(name):
    """A sub-collection of the hidden parts library."""
    lib = coll('Christmas parts (instanced)', coll('CHRISTMAS'))
    lib.hide_render = lib.hide_viewport = True
    return coll(name, lib)


def _placer(source):
    """Node group: put part number `kind` on every point, turned and sized."""
    name = f'Place {source.name.lower()} on points'
    t = bpy.data.node_groups.get(name)
    if t:
        return t
    t = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    t.is_modifier = True
    t.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    t.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')

    def node(kind, x, y):
        n = t.nodes.new(kind); n.location = (x, y)
        return n
    gi, go = node('NodeGroupInput', 0, 200), node('NodeGroupOutput', 620, 0)
    place, src = node('GeometryNodeInstanceOnPoints', 400, 0), node('GeometryNodeCollectionInfo', 0, 60)
    src.inputs['Collection'].default_value = source
    src.inputs['Separate Children'].default_value = src.inputs['Reset Children'].default_value = True
    place.inputs['Pick Instance'].default_value = True
    t.links.new(gi.outputs[0], place.inputs['Points'])
    t.links.new(src.outputs[0], place.inputs['Instance'])
    for i, (attr, typ, sock) in enumerate((('kind', 'INT', 'Instance Index'), ('turn', 'QUATERNION', 'Rotation'), ('size', 'FLOAT', 'Scale'))):
        a = node('GeometryNodeInputNamedAttribute', 180, -120 - 150 * i)
        a.data_type = typ; a.inputs['Name'].default_value = attr
        t.links.new(a.outputs[0], place.inputs[sock])
    t.links.new(place.outputs[0], go.inputs[0])
    return t


def scatter(name, collection, source, places, matrix=None):
    """One object that shows a part at each place: [(position, quaternion, size, kind), ...]."""
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(places))
    me.vertices.foreach_set('co', [c for p in places for c in p[0]])
    me.attributes.new('turn', 'QUATERNION', 'POINT').data.foreach_set('value', [c for p in places for c in p[1]])
    me.attributes.new('size', 'FLOAT', 'POINT').data.foreach_set('value', [p[2] for p in places])
    me.attributes.new('kind', 'INT', 'POINT').data.foreach_set('value', [p[3] for p in places])
    ob = bpy.data.objects.new(name, me)
    if matrix is not None:
        ob.matrix_world = matrix
    link(ob, collection)
    ob.modifiers.new(source.name, 'NODES').node_group = _placer(source)
    return ob


def aim(y, z, roll=0.0):
    """Rotation taking local +Y to y and local +Z as near to z as it can."""
    y = y.normalized()
    x = y.cross(z)
    x = x.normalized() if x.length > 1e-5 else y.orthogonal().normalized()
    q = Matrix((x, y, x.cross(y))).transposed().to_quaternion()
    return q @ Quaternion((0, 1, 0), roll)


def ribbon(b, pts, wide, across, mat, cuts=3):
    """Flat strip through pts. wide: one width or one per point; across: its
    width direction, one or one per point."""
    n = len(pts)
    W = wide if isinstance(wide, list) else [wide] * n
    A = across if isinstance(across, list) else [across] * n
    v = [Vector(p) + Vector(a).normalized() * w * (j / cuts - .5) for p, a, w in zip(pts, A, W) for j in range(cuts + 1)]
    k = cuts + 1
    b.add(v, [(k * i + j, k * i + j + 1, k * i + k + j + 1, k * i + k + j) for i in range(n - 1) for j in range(cuts)], mat, smooth=True)


# --------------------------------------------------------------------------
# fir
# --------------------------------------------------------------------------
def _needles(b, r, pts, mat, bush, fine, start=.06):
    """Flat needles combed to both sides of a stem and swept towards its tip.
    fine: four-point needles with a bend, for greenery seen at eye level;
    otherwise plain slivers, half the triangles for the same cover."""
    P = [Vector(p) for p in pts]
    seg = [(q - p).length for p, q in zip(P, P[1:])]
    total = sum(seg)
    n = int(total * (1 - start) / NEEDLE_GAP)
    v, F = [], []
    for i in range(n + 4):
        t = min(start + (1 - start) * (i + r.uniform(-.3, .3)) / n, 1.0)
        d, k = t * total, 0
        while k < len(seg) - 1 and d > seg[k]:
            d -= seg[k]; k += 1
        tan = (P[k + 1] - P[k]).normalized()
        p = P[k] + tan * d
        side = tan.cross(UP).normalized() * (1 if i % 2 else -1)
        top = side.cross(tan) * (1 if i % 2 else -1)
        rise = r.uniform(-.55, 1.0) * bush * 1.5 + .22
        out = side * math.cos(rise) + top * math.sin(rise)
        lean = math.radians((66 - 34 * t + r.uniform(-9, 9)) if i < n else r.uniform(4, 24))
        way = tan * math.cos(lean) + out * math.sin(lean)
        ln = NEEDLE * (.66 + .5 * math.sin(math.pi * min(1, t * .8 + .14))) * r.uniform(.82, 1.12)
        flat = way.cross(top + out * r.uniform(-.7, .7)).normalized() * (NEEDLE_W / 2)
        k = len(v)
        if fine:
            mid = p + way * ln * .5 + top * ln * r.uniform(.02, .10)
            v += [p, mid + flat * .9, mid - flat * .9, p + way * ln]
            F += [(k, k + 1, k + 2), (k + 1, k + 3, k + 2)]
        else:
            v += [p + flat, p - flat, p + way * ln]
            F.append((k, k + 1, k + 2))
    b.add(v, F, mat)


def sprig(k, spec, fine):
    """Fir sprig: base at the origin, stem along +Y, upper side +Z."""
    r = rng('sprig', k)
    b = Mesh(f'Fir sprig {k + 1}, {"near" if fine else "overhead"}')
    green, twig = needles(), M.plain('#2C2A18', .8, name='Fir twig')
    n, ln = 5 if fine else 3, spec['length']

    def stem(t):
        return Vector((spec['sweep'] * t * t, ln * t, .012 * math.sin(2.2 * t) - spec['droop'] * t * t))

    def wood(pts, thick):
        """Round twig close by, a flat strip where nobody can see it."""
        if fine:
            b.tube(pts, thick, twig, seg=3)
        else:
            ribbon(b, pts, [2.2 * q for q in thick], (1, 0, 0) if abs(pts[-1].x) < .03 else (0, 1, 0), twig, cuts=1)

    main = [stem(i / n) for i in range(n + 1)]
    wood(main, [.0017 - .0009 * i / n for i in range(n + 1)])
    _needles(b, r, main, green, spec['bush'], fine)
    for t, ang, sl in spec['shoots']:
        p, a = stem(t), math.radians(ang)
        d = Vector((math.sin(a), math.cos(a), r.uniform(-.10, .16)))
        e = p + d * sl * .5
        shoot = [p, e, e + (d + Vector((-math.sin(a) * .22, .10, -.12))) * sl * .5]
        wood(shoot, [.0012, .0009, .0006])
        _needles(b, r, shoot, green, spec['bush'], fine, start=.10)
    return b


def tuft(k):
    """Coarse spray of needles that only ever shows as depth between sprigs."""
    r = rng('tuft', k)
    b = Mesh(f'Fir tuft {k + 1}, inside')
    v, F = [], []
    for i in range(18):
        a = i * GOLDEN; c = r.uniform(.25, .95)
        d = Vector((math.cos(a) * c, 1.0, math.sin(a) * c)).normalized()
        w = d.orthogonal().normalized() * r.uniform(.0019, .0029)
        p = Vector((0, r.uniform(0, .03), 0))
        v += [p + w, p - w, p + d * r.uniform(.042, .068)]
        F.append((3 * i, 3 * i + 1, 3 * i + 2))
    b.add(v, F, M.foliage('Fir needles, inside', a='#1A3320', b='#0D1D12'))
    return b


def fir_parts(fine=False):
    """The sprigs every garland, wreath and tree is made of, then two tufts."""
    c = parts('Fir sprigs, near' if fine else 'Fir sprigs, overhead')
    if not c.objects:
        for k, spec in enumerate(SPRIGS):
            sprig(k, spec, fine).to_object(c, auto_smooth=None, name=f'Fir {k + 1} {"near" if fine else "overhead"}')
        for k in range(2):
            tuft(k).to_object(c, auto_smooth=None, name=f'Fir {len(SPRIGS) + k + 1} inside {"near" if fine else "overhead"}')
    return c


# --------------------------------------------------------------------------
# dressing a line: fir, pin lights, core
# --------------------------------------------------------------------------
class Line:
    """A polyline measured by length, with a frame that keeps 'up' up."""

    def __init__(self, pts):
        self.p = [Vector(q) for q in pts]
        self.at = [0.0]
        for a, c in zip(self.p, self.p[1:]):
            self.at.append(self.at[-1] + (c - a).length)
        self.length = self.at[-1]

    def __call__(self, s):
        """(point, tangent, up-ish normal, sideways normal) at distance s."""
        s = min(max(s, 0.0), self.length)
        k = next((i for i in range(1, len(self.at) - 1) if self.at[i] > s), len(self.at) - 1) - 1
        a, c = self.p[k], self.p[k + 1]
        t = (c - a).normalized()
        u = UP - t * t.z
        u = u.normalized() if u.length > .15 else (Vector((0, 1, 0)) - t * t.y).normalized()
        return a.lerp(c, (s - self.at[k]) / max(self.at[k + 1] - self.at[k], 1e-9)), t, u, t.cross(u)


def fir_along(line, radius, r, per_m=SPRIGS_PER_M, tufts=TUFTS_PER_M, ahead=.75, clear=None):
    """Places for sprigs around a line. radius(t) is the reach of the needles,
    ahead the share that points along the line, clear(p) vetoes a tip."""
    out = []
    for i in range(int(line.length * tufts)):
        p, t, u, w = line((i + r.random()) / tufts)
        a = i * GOLDEN
        rad = u * math.cos(a) + w * math.sin(a)
        size = radius((i + .5) / tufts / line.length) / .105 * r.uniform(.75, 1.1)
        out.append((p + rad * .012, aim(rad + t * r.uniform(-1.1, 1.1), UP, r.uniform(0, 6)), size, len(SPRIGS) + i % 2))
    for i in range(int(line.length * per_m)):
        s = (i + r.random()) / per_m
        p, t, u, w = line(s)
        a = i * GOLDEN + r.uniform(-.6, .6)
        rad = u * math.cos(a) + w * math.sin(a)
        reach = radius(s / line.length) * r.uniform(.80, 1.17)
        lean = math.radians(r.uniform(14, 62)) * (1 if r.random() < ahead else -1)
        way = (rad * math.cos(lean) + t * math.sin(lean) - UP * .12).normalized()
        base = p + rad * reach * r.uniform(.0, .22)
        size = min(max(reach / (SPRIG * max(way.dot(rad), .42)), .42), 1.42) * r.uniform(.9, 1.06)
        if clear and not clear(base + way * SPRIG * size):
            continue
        out.append((base, aim(way, rad, r.gauss(0, .55)), size, r.randrange(len(SPRIGS))))
    return out


def pins_along(line, radius, r, per_m=PINS_PER_M, clear=None):
    """Places for pin lights: [(base, direction), ...] in order along the wire."""
    out = []
    for i in range(int(line.length * per_m)):
        s = (i + r.random()) / per_m
        p, t, u, w = line(s)
        a = r.uniform(0, 2 * math.pi)
        rad = u * math.cos(a) + w * math.sin(a)
        q = p + rad * radius(s / line.length) * r.uniform(.78, 1.08)
        if clear is None or clear(q):
            out.append((q, (rad + t * r.uniform(-.7, .7) + u * r.uniform(-.3, .3)).normalized()))
    return out


def pin_lights(b, places, r):
    """LED pins on their green flex: socket, clear cap, wire to the next one."""
    warm, cold, flex = pin_glow(), pin_glow(cold=True), green_flex()
    prev = None
    for q, d in places:
        m = T(*q) @ aim(d, UP).to_matrix().to_4x4() @ R('X', -90)
        b.lathe([(.0021, -.010), (.0027, .0)], flex, m, seg=5, cap=False)
        b.lathe([(.0025, .0), (.0033, .0025), (.0031, .0060), (.0, .0085)], cold if r.random() < .022 else warm, m, seg=6, cap=False)
        tail = q - d * .010
        if prev is not None and (tail - prev).length < .30:
            sink = (prev + tail) / 2 - d * r.uniform(.015, .035) - UP * r.uniform(.0, .012)
            b.tube([prev, prev.lerp(sink, .7), sink, tail], .0010, flex, seg=3)
        prev = tail


def core(b, line, radius, r):
    """Dark, lumpy heart of a garland, so daylight does not shine through it."""
    n = max(3, int(line.length / .07))
    pts = [line(line.length * i / n)[0] for i in range(n + 1)]
    rr = [radius(i / n) * r.uniform(.24, .36) * (.35 if i in (0, n) else 1) for i in range(n + 1)]
    b.tube(pts, rr, heart_dark(), seg=6, smooth=False)


def masonry():
    """What the garland lamps are allowed to light: walls and woodwork, not the fir they hang in."""
    c = bpy.data.collections.get('Lit by the garlands')
    if c is None:
        c = bpy.data.collections.new('Lit by the garlands')
        for n in ('UPPER FACADES', 'UPPER WINDOWS', 'SHOPFRONTS', 'SIGNS', 'CORNER BUILDINGS', 'STREET'): c.children.link(coll(n))
    return c


def spared(ob=None):
    """Everything except the chandeliers themselves: their own hidden lamp would bleach pans and candles."""
    c = bpy.data.collections.get('Not lit by the chandelier lamps') or bpy.data.collections.new('Not lit by the chandelier lamps')
    if ob is not None and ob.name not in c.objects:
        c.objects.link(ob)
        for q in c.collection_objects: q.light_linking.link_state = 'EXCLUDE'
    return c


def lamp(name, collection, place, watts, temp, radius=.05, strip=None, walls=False):
    """Light standing in for a cluster of tiny bulbs: a point at a position, or
    a strip of the given length on a matrix. Glass, puddles and the camera see
    the bulbs themselves, never this lamp. walls: light the masonry only."""
    d = bpy.data.lights.new('L ' + name, 'AREA' if strip else 'POINT')
    d.energy, d.color = watts, kelvin(temp)
    if strip:
        d.shape, d.size, d.size_y = 'RECTANGLE', strip, radius
    else:
        d.shadow_soft_size = radius
    ob = link(bpy.data.objects.new('L ' + name, d), collection)
    ob.matrix_world = place if strip else T(*place)
    ob.visible_camera = ob.visible_transmission = ob.visible_glossy = False
    if walls: ob.light_linking.receiver_collection = masonry()
    elif name.startswith('Chandelier'): ob.light_linking.receiver_collection = spared()
    return ob


# --------------------------------------------------------------------------
# small glass
# --------------------------------------------------------------------------
def along(p, d):
    """Matrix that stands local +Z on point p in direction d."""
    return T(*p) @ aim(Vector(d), UP if abs(Vector(d).normalized().z) < .95 else Vector((1, 0, 0))).to_matrix().to_4x4() @ R('X', -90)


def leaf(b, p, d, ln, mat):
    """Little cut leaf: a long flat octahedron pointing along d."""
    m = along(p, d)
    w, k = ln * .24, ln * .08
    b.add([(0, 0, 0), (w, 0, ln * .38), (0, k, ln * .42), (-w, 0, ln * .38), (0, -k, ln * .42), (0, 0, ln)],
          [(0, 2, 1), (0, 3, 2), (0, 4, 3), (0, 1, 4), (5, 1, 2), (5, 2, 3), (5, 3, 4), (5, 4, 1)], mat, m)


# --------------------------------------------------------------------------
# chandelier
# --------------------------------------------------------------------------
def candle(b, m, r, wax, brass):
    """Chunky resin candle with a molten, dripping rim, base at z = 0."""
    rad, h = CANDLE
    seg = 20
    runs = [(r.uniform(0, 360), r.uniform(.25, .75), r.uniform(9, 17)) for _ in range(5)]
    lip = [r.uniform(-.006, .005) for _ in range(5)]
    rows = [0, .03, .2, .4, .55, .68, .79, .88, .95, 1.0]
    v, uv = [], []
    for t in rows:
        for k in range(seg):
            a = 360 * k / seg
            out = sum(.0034 * math.exp(-((a - c + 180) % 360 - 180) ** 2 / (2 * wd * wd)) * min(1, max(0, (t - 1 + ln) / .12)) for c, ln, wd in runs)
            q = rad * (1.0 + .02 * math.sin(3 * math.radians(a) + 5 * t)) + out - (.002 if t == 0 else 0)
            z = h * t + (sum(lip[j] * math.sin((j + 1) * math.radians(a) + j) for j in range(5)) * t * t if t > .8 else 0)
            v.append((q * math.cos(math.radians(a)), q * math.sin(math.radians(a)), z)); uv.append((k / seg, t))
    n = len(rows)
    for q, dz, t in ((.80, .001, .98), (.62, -.010, .9), (.34, -.013, .85)):            # the hollow round the wick
        for k in range(seg):
            a = 2 * math.pi * k / seg
            v.append((rad * q * math.cos(a), rad * q * math.sin(a), h + dz + lip[1] * math.sin(2 * a) * .4)); uv.append((k / seg, t))
    F = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(n + 2) for k in range(seg)]
    F.append(tuple((n + 2) * seg + k for k in range(seg)))
    b.add(v, F, wax, m, smooth=True, uvs=[[uv[i] for i in f] for f in F])
    b.lathe([(rad + .001, -.004), (rad + .007, -.002), (rad + .0075, .012), (rad + .004, .015), (rad + .001, .012)], brass, m, seg=20, cap=False)


def arm_line():
    """Centre line of one arm in its own (radius, height) plane: out from the
    foot of the stem, down, then up under the drip pan."""
    z = PAN[1] - .024
    return bezier((.018, 0, -.500), (.060, 0, -.585), (.140, 0, -.640), (.235, 0, -.632), 14) \
        + bezier((.235, 0, -.632), (.345, 0, -.620), (RING + .020, 0, -.500), (RING, 0, z), 16)[1:]


def twig(b, r, p, d, ln, mat, pins, leaves=3, wire=.0017, light=.5):
    """Short curved twig from p along d, with metal leaves, a bud, and now and
    then a micro light."""
    d = d.normalized(); side = d.cross(UP); side = side.normalized() if side.length > .05 else Vector((1, 0, 0)); up = side.cross(d)
    bend = (side * r.uniform(-1, 1) + up * r.uniform(-.2, 1)) * .30
    pts = [p + (d * t + bend * t * t) * ln for t in (0, .35, .7, 1)]
    b.tube(pts, [wire, wire * .9, wire * .75, wire * .55], mat, seg=4)
    for i in range(leaves):
        t = (i + .8) / leaves; q = p + (d * t + bend * t * t) * ln; a = r.uniform(0, 6.28)
        out = side * math.cos(a) + up * math.sin(a)
        leaf(b, q, (d * .8 + out * .9).normalized(), r.uniform(.020, .038), mat)
    tip = pts[-1]
    b.sphere(tuple(tip), r.uniform(.0032, .0050), mat, seg=6, rings=4)
    if r.random() < light: pins.append((tip.lerp(pts[-2], r.uniform(0, .8)) + up * .004, (up + d * .5).normalized()))


def chandelier_mesh():
    """The one chandelier all five swags share, after the close views of 2016,
    2019 and 2023: champagne-gilt metal, no glass at all. Six arms wound with
    leafy twigs and about two hundred micro lights carry six fat resin candles.
    Origin at its hanging loop."""
    me = bpy.data.meshes.get('Chandelier')
    if me:
        return me
    r = rng('chandelier')
    b = Mesh('Chandelier')
    gilt = M.gold('Champagne gilt', rough=.30, col='#D9B860')
    brass = M.gold('Old brass, dull', rough=.44, col='#A9853F')
    wax = candle_wax()
    pins = []

    # loop, cap, and a stem of twisted canes
    b.tube([(.017 * math.cos(a), 0, -.017 + .017 * math.sin(a)) for a in [2 * math.pi * i / 16 for i in range(16)]], .0036, gilt, seg=6, closed=True)
    b.lathe([(.009, -.066), (.021, -.060), (.024, -.052), (.017, -.044), (.007, -.038), (.0045, -.032)], gilt, seg=18)
    for i in range(8):
        a0 = 2 * math.pi * i / 8; tw = r.uniform(2.6, 4.2) * r.choice((1, 1, 1, -1))
        pts = []
        for j in range(15):
            t = j / 14; a = a0 + tw * t; rad = .010 + .010 * math.sin(math.pi * min(1, t * 1.15)) + .004 * t
            pts.append((rad * math.cos(a), rad * math.sin(a), -.060 - .455 * t))
        b.tube(pts, r.uniform(.0036, .0056), gilt, seg=6)
    b.lathe([(.0, -.565), (.010, -.560), (.024, -.545), (.034, -.525), (.034, -.505), (.026, -.492), (.014, -.486)], gilt, seg=20)
    for i in range(26):                                       # lights and leaves wound up the stem
        a, z = i * GOLDEN, -.09 - .40 * i / 26
        d = Vector((math.cos(a), math.sin(a), .25))
        twig(b, r, d * .018 + UP * z, d + UP * r.uniform(-.2, .7), r.uniform(.028, .055), gilt, pins, leaves=2, light=.9)

    # crooks that curl over at the top, like the handles of six umbrellas
    for i in range(6):
        ro = R('Z', 60 * i + 28 + r.uniform(-7, 7)); h = r.uniform(-.012, .014)
        cr = bezier((.012, 0, -.250), (.020, 0, -.055 + h), (.070, 0, .035 + h), (.112, 0, -.028 + h), 12) + bezier((.112, 0, -.028 + h), (.128, 0, -.055 + h), (.122, 0, -.088 + h), (.100, 0, -.082 + h), 6)[1:]
        b.tube([ro @ Vector(p) for p in cr], [.0046 - .0022 * j / (len(cr) - 1) for j in range(len(cr))], gilt, seg=6)
        for j in (5, 9, 13, 17):
            t = (Vector(cr[j]) - Vector(cr[j - 1])).normalized()
            twig(b, r, ro @ Vector(cr[j]), ro.to_3x3() @ (t + Vector((0, r.uniform(-1, 1), r.uniform(-.6, .4)))), r.uniform(.025, .045), gilt, pins, leaves=2, light=.75)

    line = arm_line()
    path = Line(line)
    for k in range(ARMS):
        az = 360 * k / ARMS + r.uniform(-2.0, 2.0)
        m = R('Z', az) @ R('Y', r.uniform(-1.2, 1.2))
        at = lambda s: tuple(m @ Vector(p) if i == 0 else m.to_3x3() @ Vector(p) for i, p in enumerate(path(s)))
        b.tube([m @ Vector(p) for p in line], [.0088 - .0022 * i / (len(line) - 1) for i in range(len(line))], gilt, seg=8)
        for turns, ph, rad, wire in ((4.2, r.uniform(0, 6), .0118, .0021), (6.4, r.uniform(0, 6), .0128, .0012)):   # two vines wind round it
            coil = []
            for i in range(60):
                p, t, u, w = at(path.length * (.03 + .93 * i / 59)); a = ph + 2 * math.pi * turns * i / 59
                coil.append(p + (u * math.cos(a) + w * math.sin(a)) * rad * (1 + .25 * math.sin(i * .9 + ph)))
            b.tube(coil, wire, gilt, seg=4)
        for i in range(27):
            p, t, u, w = at(path.length * (.10 + .84 * (i + r.random()) / 27)); a = r.uniform(0, 2 * math.pi)
            rad = u * math.cos(a) + w * math.sin(a)
            twig(b, r, p + rad * .008, rad + t * r.uniform(.2, 1.3), r.uniform(.030, .072), gilt, pins, leaves=r.choice((2, 3, 3, 4)), light=.86)
        for i in range(6):                                    # loose spray under the pan, curling back in
            p, t, u, w = at(path.length * r.uniform(.70, .93))
            twig(b, r, p, m.to_3x3() @ Vector((r.uniform(-1.2, .5), r.uniform(-1, 1), r.uniform(.0, .9))), r.uniform(.070, .125), gilt, pins, leaves=5, wire=.0021, light=1.0)
        if r.random() < .7:                                   # and a stray end hanging below the belly
            p = at(path.length * r.uniform(.36, .52))[0]
            twig(b, r, p, Vector((r.uniform(-.4, .4), r.uniform(-.4, .4), -1)), r.uniform(.035, .055), gilt, pins, leaves=3, light=1.0)

        rim, z = PAN                                          # drip pan and candle
        c = m @ Vector((RING, 0, z))
        dish = T(*c) @ R('X', r.uniform(-2.2, 2.2)) @ R('Y', r.uniform(-2.2, 2.2))
        b.lathe([(.007, -.036), (.013, -.032), (.013, -.024), (.034, -.0195), (.070, -.0125), (.100, -.0050), (rim - .002, -.0015), (rim, .0014), (rim - .002, .0030),
                 (rim - .006, .0012), (.098, -.0022), (.068, -.0092), (.034, -.0160), (0, -.0172)], brass, dish, seg=36, cap=False)
        candle(b, dish @ T(0, 0, -.012) @ R('Z', r.uniform(0, 360)), r, wax, brass)
    for p, d in pins:
        m = along(p, d)
        b.lathe([(.0022, .0), (.0031, .0022), (.0029, .0052), (.0, .0074)], pin_glow(), m, seg=6, cap=False)
    print('chandelier:', len(pins), 'micro lights,', len(b.f), 'faces')
    me = b.to_mesh(auto_smooth=32)
    return me


def hang(k):
    """Placing matrix of the chandelier of swag k."""
    s = SWAGS[k]
    return T(*s['hub']) @ T(0, 0, -HOOK) @ R('X', s['tilt'][0]) @ R('Y', s['tilt'][1]) @ R('Z', s['turn'])


# --------------------------------------------------------------------------
# swags
# --------------------------------------------------------------------------
def on_bay(side, x):
    """True where a window bay, not a plain brick pier, stands at x."""
    return any(abs(x - g['x']) < g['w'] / 2 + FA.QUOIN for g in FA.groups(side))


def face_at(side, x):
    """|y| of the upper wall at x."""
    return L.WALL - (FA.STOREYS[side]['proud'] if on_bay(side, x) else 0.0)


def sound_height(side, x, z):
    """Height nearest to z where a bolt finds flat masonry. Any height will do
    on a pier; a window bay offers its lintel or the spandrel above it."""
    if not on_bay(side, x):
        return z
    floors, foot = FA.STOREYS[side]['floors'], L.BASE[side]
    lintel, sill = foot + floors[0]['head'], foot + floors[1]['sill']
    bands = ((lintel + .04, lintel + .18), (lintel + .38, sill - .18))
    return min((min(max(z, a), b) for a, b in bands), key=lambda q: abs(q - z))


def pier_near(side, x):
    """x of the nearest clear spot on a brick pier for a small box."""
    spots = (x + s * (.17 + .04 * i) for i in range(80) for s in (1, -1))
    return next(q for q in spots if not (on_bay(side, q - .08) or on_bay(side, q + .08)))


def arms_of(k):
    """The four wires of swag k and the garland hung on each:
    [(eye of the wall bolt, hub, garland line), ...]."""
    s = SWAGS[k]; r = rng('swag', k)
    hub = Vector(s['hub'])
    out = []
    for wall, sign in (('south', -1), ('north', 1)):
        for x, z in s[wall]:
            side = wall[0].upper()
            a = Vector((x, sign * (face_at(side, x) - EYE), sound_height(side, x, z)))
            t0 = r.uniform(*BARE)
            tip = a.lerp(hub, t0) - UP * .02
            end = hub + (a - hub).normalized() * .07 - UP * .09
            sag = r.uniform(*SAG)
            wob = [r.uniform(-1, 1) for _ in range(4)]
            pts = []
            for i, p in enumerate(catenary(tip, end, sag, 30)):
                t = i / 30
                edge = math.sin(math.pi * t)
                off = Vector((wob[0] * math.sin(5 * t + wob[1]), 0, wob[2] * math.sin(8 * t + wob[3]))) * .022 * edge
                pts.append(Vector(p) + off)
            out.append((a, hub, Line(pts)))
    return out


def swag_radius(r):
    """Reach of the needles along an arm: thin tip, full belly, slimmer at the hub."""
    ph = [r.uniform(0, 6.28) for _ in range(3)]
    full = GARLAND_R * r.uniform(.96, 1.08)

    def f(t):
        belly = min(1.0, .30 + 2.6 * t) * (1.0 - .24 * max(0.0, (t - .72) / .28))
        return full * belly * (1 + .09 * math.sin(11 * t + ph[0]) + .07 * math.sin(23 * t + ph[1]) + .04 * math.sin(41 * t + ph[2]))
    return f


def ring(b, p, axis, rad, wire, mat, seg=14, stretch=1.0):
    """Torus round p; stretched upwards it makes a chain link."""
    m = along(p, axis)
    b.tube([(rad * math.cos(2 * math.pi * i / seg), rad * stretch * math.sin(2 * math.pi * i / seg), 0) for i in range(seg)], wire, mat, m, seg=6, closed=True)


def rigging(k, r):
    """Steel wires, wall fixings, the hub, and the black flex that feeds it all."""
    b = Mesh(f'Swag {k + 1} wires and fixings')
    steel, fix = M.metal('Steel wire', '#7C7F82', .34), M.metal('Galvanised steel', '#8E9294', .42)
    flex = black_flex()
    arms = arms_of(k)
    hub = arms[0][1]
    ring(b, hub, UP, .030, .0042, fix, seg=20)
    for i in range(int((HOOK - .005) / .0265)):               # short chain down to the chandelier
        ring(b, hub - UP * (.018 + .0265 * i), Vector((1, 1 - 2 * (i % 2), 0)), .0088, .0021, fix, stretch=1.85, seg=12)
    boxes = [pier_near('N' if a.y > 0 else 'S', a.x) for a, _, _ in arms]
    feed = min(range(4), key=lambda j: abs(boxes[j] - arms[j][0].x))
    for j, (a, _, line) in enumerate(arms):
        d = (hub - a).normalized()
        end = hub - d * .030
        side = math.copysign(1, a.y); face = a.y + side * EYE
        # eye bolt on its plate, turnbuckle, wire with a ferrule at each end
        b.bevel_box(a.x - .030, a.x + .030, face, face - side * .007, a.z - .030, a.z + .030, fix, .002)
        b.tube([(a.x, face, a.z), (a.x, a.y + side * .012, a.z)], .0055, fix, seg=8)
        ring(b, a, Vector((0, 0, 1)), .0125, .0038, fix)
        b.lathe([(.0028, .008), (.0028, .040), (.0072, .043), (.0084, .052), (.0084, .118), (.0072, .127), (.0028, .130), (.0028, .165)], fix, along(a, d), seg=10)
        p0 = a + d * .175
        ring(b, a + d * .172, d.cross(UP), .0085, .0020, fix, seg=10)
        b.tube(catenary(p0, end, .014, 10), .0017, steel, seg=5)
        for q in (p0 + d * .028, end - d * .034):
            b.tube([q - d * .009, q + d * .009], .0042, fix, seg=8)
        ring(b, end + d * .004, d.cross(UP), .0085, .0020, fix, seg=10)
        # garland tied to the wire, and the loose tail of its light string
        tip = line.p[0]
        ring(b, tip + UP * .008, d, .017, .0016, flex, seg=10)
        ring(b, tip + d * .012 + UP * .008, d + UP * .2, .018, .0016, flex, seg=10)
        if j != feed and r.random() < .6:
            ln = r.uniform(.10, .19); q = tip + d * .05 - UP * .05
            tail = [q, q + Vector((r.uniform(-.03, .03), r.uniform(-.03, .03), -.04)), q + Vector((r.uniform(-.04, .04), r.uniform(-.03, .03), -ln))]
            b.tube(tail, .0024, flex, seg=5)
            b.lathe([(.004, 0), (.0072, .004), (.0072, .034), (.0045, .042), (.0045, .052)], flex, along(tail[2], tail[2] - tail[1]), seg=8)
        if j == feed:
            _supply(b, r, a, end, boxes[j], flex, fix)
    # spare flex coiled and tied under the hub, then down the chain
    c = hub + Vector((.035, -.03, -.012))
    b.tube([c + Vector((.048 * math.cos(q) + r.uniform(-.004, .004), .016 * math.sin(q * .5) + r.uniform(-.003, .003), .040 * math.sin(q) - .030)) for q in [i * .42 for i in range(47)]], .0032, flex, seg=5)
    b.tube([c, hub + Vector((.014, 0, -.045)), hub + Vector((-.012, .008, -.085)), hub + Vector((.010, .004, -HOOK - .05))], .0032, flex, seg=5)
    return b


def _supply(b, r, a, end, x, flex, fix):
    """Weatherproof box on a brick pier at x; from it a flex that follows the
    wall to the bolt and is then lashed along the wire."""
    side, s = ('N', 1) if a.y > 0 else ('S', -1)
    w, z = s * L.WALL, a.z - .20
    foot = L.BASE[side] + FA.STOREYS[side]['base'] + .08
    grey = M.plain('#2A2C2D', .5, name='Junction box')
    b.bevel_box(x - .055, x + .055, w, w - s * .050, z - .065, z + .065, grey, .008)
    b.bevel_box(x - .048, x + .048, w - s * .050, w - s * .056, z - .058, z + .058, grey, .003)
    b.tube([(x, w - s * .02, z - .065), (x + .004, w - s * .012, z - .40), (x - .006, w - s * .012, z - .95), (x, w - s * .02, foot)], .0055, flex, seg=6)
    for q in (z - .22, z - .74, z - 1.25):
        b.bevel_box(x - .013, x + .013, w, w - s * .019, q, q + .012, fix, .002)
    m = max(3, int(abs(a.x - x) / .09))
    pts = [Vector((x, w - s * .03, z + .065))]
    for i in range(1, m):
        q = x + (a.x - x) * i / m
        pts.append(Vector((q, s * (face_at(side, q) - .016), a.z - .095 - .012 * math.sin(math.pi * i / m) + r.uniform(-.004, .004))))
    n = int((end - a).length / r.uniform(.34, .42))
    for i in range(n):
        p, q = a.lerp(end, (i + .5) / n), a.lerp(end, (i + 1) / n)
        ring(b, p - UP * .003, end - a, .0055, .0011, flex, seg=8)
        pts += [p - UP * .006, q - UP * r.uniform(.014, .045)]
    b.tube(pts, .0036, flex, seg=6)


def swag_lamps(k):
    """(name, position, watts, kelvin, radius) of the lamps of one swag."""
    n, hub = k + 1, Vector(SWAGS[k]['hub'])
    mid = [line(line.length * .55)[0] for a, h, line in arms_of(k)]
    out = [(f'Chandelier {n}', hub - UP * (HOOK + .17), 38, 2900, .16)]
    for side, p, q in (('south', *mid[:2]), ('north', *mid[2:])):
        c = (p + q) / 2 - UP * .10; out.append((f'Garland {n} {side}', Vector((c.x, math.copysign(1.55, c.y), c.z)), 55, 2700, .20))
    return out


def off_the_flames(k):
    """Test that keeps greenery away from the candles of swag k."""
    back = hang(k).inverted()
    step = 2 * math.pi / ARMS

    def clear(p):
        q = back @ p
        if q.z > PAN[1] + CANDLE[1] + .11 or q.z < PAN[1] - .05:
            return True
        a = round(math.atan2(q.y, q.x) / step) * step
        return math.hypot(q.x - RING * math.cos(a), q.y - RING * math.sin(a)) > (.074 if q.z > PAN[1] + .03 else PAN[0])
    return clear


def swag(k):
    """One pair of garlands with its wires, lights and chandelier."""
    n = k + 1
    c = coll(f'Swag {n}', coll('CHRISTMAS'))
    r = rng('swag dressing', k)
    clear = off_the_flames(k)
    fir, pins = [], []
    heart = Mesh(f'Garland {n} heart')
    for a, hub, line in arms_of(k):
        rad = swag_radius(r)
        fir += fir_along(line, rad, r, clear=clear)
        pins.append(pins_along(line, rad, r, clear=clear))
        core(heart, line, rad, r)
    scatter(f'Garland {n} fir', c, fir_parts(), fir)
    heart.to_object(c, auto_smooth=None)
    b = Mesh(f'Garland {n} pin lights')
    for p in pins:
        pin_lights(b, p, r)
    b.to_object(c, auto_smooth=None)
    rigging(k, rng('rigging', k)).to_object(c)
    spared(instance(chandelier_mesh(), c, name=f'Chandelier {n}', matrix=hang(k)))
    for name, p, watts, temp, rad in swag_lamps(k):
        lamp(name, c, p, watts, temp, rad, walls=name.startswith('Garland'))


# --------------------------------------------------------------------------
# gilt ornaments
# --------------------------------------------------------------------------
def petal(b, m, ln, wide, mat, r, curl=.30):
    """Veined, folded leaf of gilt cloth lying along local +Y."""
    nu, nv = 13, 4
    ph, v = r.uniform(0, 6), []
    for i in range(nu + 1):
        t = i / nu
        w = ln * wide * (math.sin(math.pi * t ** .72) ** .8 if i < nu else .015)
        for j in range(nv + 1):
            q = 2 * j / nv - 1
            z = ln * (.20 * t - curl * t * t) + abs(q) * w * .30 + ln * .015 * math.cos(25 * (t - .30 * abs(q))) * abs(q) + ln * .035 * math.sin(6 * t + ph) * q
            v.append((q * w, t * ln, z))
    k = nv + 1
    b.add(v, [(i * k + j, i * k + j + 1, (i + 1) * k + j + 1, (i + 1) * k + j) for i in range(nu) for j in range(nv)], mat, m, smooth=True)


def ornament_parts():
    """Poinsettias, baubles, berries, glitter sprays, leaves and cones.
    All face local +Z and hang towards local -Y."""
    c = parts('Garland ornaments')
    if c.objects:
        return c
    cloth = M.gold('Gilt cloth', rough=.40, col='#E6D09C')
    glitter = M.gold('Gold glitter', rough=.26, col='#C49A45')
    copper = M.gold('Champagne berries', rough=.34, col='#B58E62')
    twig = M.plain('#3A2A1A', .7, name='Ornament twig')

    def done(b, n):
        b.to_object(c, auto_smooth=None, name=f'Ornament {n} {b.name.lower()}')
    for k in (0, 1):
        r = rng('poinsettia', k)
        b = Mesh('Poinsettia')
        for i in range(6):
            petal(b, R('Z', 60 * i + r.uniform(-9, 9)) @ R('X', r.uniform(-4, 14)), r.uniform(.080, .100), .32, cloth, r)
        for i in range(5):
            petal(b, T(0, 0, .006) @ R('Z', 72 * i + 31 + r.uniform(-9, 9)) @ R('X', r.uniform(16, 34)), r.uniform(.046, .060), .29, cloth, r, .2)
        for i in range(7):
            b.sphere((.007 * math.cos(i * 2.4), .007 * math.sin(i * 2.4), .012 + r.uniform(0, .003)), .0038, glitter, seg=7, rings=5)
        done(b, k + 1)
    for k, rad in ((2, .031), (3, .024)):                       # glitter baubles
        r = rng('bauble', k)
        b = Mesh('Bauble')
        n, seg = 14, 26
        v = [(0, 0, -rad)] + [(q * math.sin(e) * math.cos(a), q * math.sin(e) * math.sin(a), -q * math.cos(e))
                              for e in [math.pi * i / n for i in range(1, n)] for a in [2 * math.pi * j / seg for j in range(seg)] for q in [rad * r.uniform(.982, 1.0)]] + [(0, 0, rad)]
        F = [(0, 1 + (j + 1) % seg, 1 + j) for j in range(seg)] + [(1 + i * seg + j, 1 + i * seg + (j + 1) % seg, 1 + (i + 1) * seg + (j + 1) % seg, 1 + (i + 1) * seg + j) for i in range(n - 2) for j in range(seg)] \
            + [(len(v) - 1, 1 + (n - 2) * seg + j, 1 + (n - 2) * seg + (j + 1) % seg) for j in range(seg)]
        b.add(v, F, glitter, R('X', 90))
        b.lathe([(.0052, 0), (.0056, .001), (.0052, .007), (.0030, .008)], copper, T(0, rad - .001, 0) @ R('X', -90), seg=10)
        b.tube([(.0032 * math.cos(q), rad + .009 + .0032 * math.sin(q), 0) for q in [i * .7 for i in range(9)]], .0006, copper, seg=4, closed=True)
        done(b, k + 1)
    r = rng('berries')
    b = Mesh('Berries')
    for i in range(9):
        a, q = i * GOLDEN, .0042 * math.sqrt(i) * 1.6
        p = Vector((q * math.cos(a), q * math.sin(a) - .010, .016 - i * .0012 + r.uniform(-.002, .002)))
        b.tube([(0, .012, 0), tuple(p)], .0008, twig, seg=3)
        b.sphere(p, r.uniform(.0066, .0084), copper, seg=10, rings=7)
    done(b, 5)
    r = rng('spray')
    b = Mesh('Glitter spray')
    for i in range(7):
        a = math.radians(-90 + r.uniform(-62, 62))
        d = Vector((math.cos(a), math.sin(a), r.uniform(.05, .6))).normalized() * r.uniform(.045, .085)
        b.tube([(0, 0, 0), tuple(d * .5 + Vector((0, .004, .002))), tuple(d)], .0007, twig, seg=3)
        for j in range(9):
            p = d * (.35 + .65 * j / 8) + Vector((r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1))) * .0055
            b.sphere(p, r.uniform(.0023, .0036), copper if j % 3 else glitter, seg=5, rings=3)
    done(b, 6)
    r = rng('gilt leaf')
    b = Mesh('Leaves')
    for a, ln in ((172, .064), (214, .050)):
        petal(b, R('Z', a) @ R('X', 12), ln, .25, glitter, r, .35)
    done(b, 7)
    r = rng('cone')
    b = Mesh('Pine cone')
    bark = M.plain('#4B3320', .55, name='Cone scales')
    b.lathe([(0, -.052), (.008, -.048), (.013, -.028), (.010, -.006), (0, 0)], bark, R('X', -90), seg=8, cap=False)
    for i in range(52):
        t = i / 51; a = i * GOLDEN
        rad = .0075 + .0125 * math.sin(math.pi * (.16 + .80 * t)) ** .8
        m = R('X', -90) @ T(0, 0, -.004 - .046 * t) @ R('Z', math.degrees(a)) @ T(rad * .45, 0, 0) @ R('Y', 32 - 46 * t)
        w, ln = .0052 * (1.15 - .5 * abs(t - .4)), rad * .78
        b.add([(0, -w * .5, -.0008), (0, w * .5, -.0008), (ln, w, .0), (ln, -w, .0), (ln * 1.08, 0, .0022), (ln * .9, -w * .8, .0024), (ln * .9, w * .8, .0024)],
              [(0, 3, 2, 1), (3, 4, 2), (0, 5, 3), (1, 2, 6), (0, 1, 6, 5), (5, 6, 4), (3, 5, 4), (2, 4, 6)], bark, m)
    done(b, 8)
    return c


# --------------------------------------------------------------------------
# no. 5: garland round the window and the door
# --------------------------------------------------------------------------
def shopfront_garland(no=5):
    """Dense lit garland under the name board and two slimmer ones hanging down
    with gilt poinsettias, at the door edge of the window and against the pier.
    Built in the shop's own frame."""
    c = coll(f'No. {no} shopfront garland', coll('CHRISTMAS'))
    g = SF.geom(no, L.shops()[no]); m = L.bay_matrix(no)
    r = rng('shop garland', no)
    y, top = g['fy'] - .155, g['head'] + .005             # in front of the window head, under the name board
    pins, heart = Mesh(f'No. {no} garland pin lights'), Mesh(f'No. {no} garland heart')
    row, drops, orn = [], [], []

    def run(fir, pts, rad, per_m, pin_m, ahead=.75):
        line = Line(pts)
        ph = r.uniform(0, 6)
        f = lambda t: rad * (min(1.0, .55 + 7 * min(t, 1 - t))) * (1 + .10 * math.sin(17 * t + ph) + .07 * math.sin(39 * t + 2 * ph))
        keep = lambda p: p.z < top + .125 and p.y < g['fy'] - (.05 if g['win'][0] < p.x < g['win'][1] else .02)
        fir.extend(fir_along(line, f, r, per_m=per_m, tufts=150, ahead=ahead, clear=keep))
        pin_lights(pins, pins_along(line, f, r, per_m=pin_m), r)
        core(heart, line, f, r)
        return line
    x0, x1 = g['xl'] + .03, g['xr'] - .03
    n = 26
    run(row, [(x0 + (x1 - x0) * i / n, y + .010 * math.sin(i * 1.3), top - .018 * math.sin(math.pi * ((i / n * 5) % 1)) + r.uniform(-.006, .006)) for i in range(n + 1)], .108, 120, 72)
    for x, rad, zz, pm in ((g['corner'] + .015 * g['sgn'], .094, (top - .03, .56), 44), (g['xr'] - .075, .082, (top - .06, .50), 38)):
        sway = r.uniform(0, 6)
        line = run(drops, [(x + .016 * math.sin(2.1 * z + sway), y + .008 * math.sin(3.7 * z + sway), z) for z in [zz[0] + (zz[1] - zz[0]) * i / 24 for i in range(25)]], rad, 80, pm, ahead=.9)
        for hook in (-.018, .022):                              # wire hooks over the soffit moulding
            pins.tube([(x + hook, y + .01, zz[0] - .06), (x + hook * .8, y, zz[0] + .06), (x + hook * .4, y + .04, top + .10)], .0018, green_flex(), seg=5)
        # ornaments, top to bottom, in the order the photograph shows them
        order = (2, 0, 4, 3, 5, 6, 1, 4, 7, 5, 0, 6, 4, 2, 5, 1, 7, 4, 3)
        for i, kind in enumerate(order):
            s = line.length * (i + .55 + r.uniform(-.18, .18)) / len(order)
            p, t, u, w = line(s)
            big = kind < 2
            side = r.uniform(-.85, .85) if big else r.choice((-1, 1)) * r.uniform(.35, .95)
            face = Vector((side, -1.0, r.uniform(-.1, .28) if big else r.uniform(-.2, .3))).normalized()
            size = r.uniform(.92, 1.10)
            orn.append((p + face * rad * (1.04 if big else .94), aim(UP - face * face.z, face, 0) @ Quaternion((0, 0, 1), r.uniform(-.7, .7)), size, kind))
    scatter(f'No. {no} garland fir, row', c, fir_parts(), row, m)
    scatter(f'No. {no} garland fir, drops', c, fir_parts(True), drops, m)
    scatter(f'No. {no} garland ornaments', c, ornament_parts(), orn, m)
    pins.to_object(c, matrix=m, auto_smooth=None)
    heart.to_object(c, matrix=m, auto_smooth=None)
    # one strip for the row under the name board, one weak lamp for the drops
    lamp(f'No. {no} garland, top', c, m @ T((x0 + x1) / 2, y - .17, top - .09) @ R('X', 125), 6, 2600, strip=x1 - x0)
    lamp(f'No. {no} garland, drops', c, m @ Vector((g['corner'] + .12, y - .70, .62 * top)), 6, 2600, .12)


# --------------------------------------------------------------------------
# door wreaths, potted fir
# --------------------------------------------------------------------------
def window_fir(no):
    """Unlit fir round the windows of a shop, as at Watkins in December 2025: across the
    head, down the upper third, a tuft in each lower corner and over the door, with
    matt gold and silver baubles about a hand's length apart."""
    c = coll(f'No. {no} window fir', coll('CHRISTMAS')); g = SF.geom(no, L.shops()[no]); m = L.bay_matrix(no); r = rng('window fir', no)
    y = g['fy'] - .085; heart, ball = Mesh(f'No. {no} fir heart'), Mesh(f'No. {no} baubles'); fir = []
    gold, silver = M.gold('Bauble, matt gold', rough=.40, col='#C79A45', metal=.8), M.metal('Bauble, matt silver', '#C6C8C8', .38)

    def run(pts, rad, step=.27, back=g['fy'] - .015):
        line = Line(pts); ph = r.uniform(0, 6)
        f = lambda t: rad * min(1.0, .5 + 6 * min(t, 1 - t)) * (1 + .11 * math.sin(17 * t + ph) + .07 * math.sin(41 * t + 2 * ph))
        fir.extend(fir_along(line, f, r, per_m=100, tufts=150, ahead=.8, clear=lambda p: p.y < back)); core(heart, line, f, r)
        s = step * r.uniform(.3, .8)
        while s < line.length:
            p = line(s)[0]; q = r.uniform(.019, .031); ball.sphere(tuple(p + Vector((r.uniform(-.02, .02), -rad * .82, r.uniform(-.5, .3) * rad))), q, r.choice((gold, gold, silver)), seg=16, rings=10); s += step * r.uniform(.75, 1.3)
    for a, e in filter(None, (g['win'], g['win2'])):
        top, sill, n = g['head'] - .05, g['sill'], 18; drop = (top - sill) * .34
        run([(a + .05 + (e - a - .10) * i / n, y, top - .035 * math.sin(math.pi * ((i / n * 3) % 1))) for i in range(n + 1)], .080)
        for x in (a + .06, e - .06): run([(x + .012 * math.sin(4 * i), y, top - drop * i / 8) for i in range(9)], .062)
        for x, s in ((a + .06, 1), (e - .06, -1)): run([(x, y, sill + .34), (x + s * .01, y, sill + .16), (x + s * .07, y, sill + .085), (x + s * .24, y, sill + .075), (x + s * .36, y, sill + .07)], .058, .16)
    d0, d1 = g['doorx']; run([(d0 + (d1 - d0) * i / 10, g['rd'] - .085, 2.40 + .05 * math.sin(math.pi * i / 10)) for i in range(11)], .066, back=g['rd'] - .03)
    scatter(f'No. {no} window fir', c, fir_parts(), fir, m); heart.to_object(c, matrix=m, auto_smooth=None); ball.to_object(c, matrix=m)


def bow(b, m, r, mat):
    """Butterfly bow: two lifted loops, a knot, two short splayed tails.
    Faces local -Y, centre at the knot."""
    q = Mesh('bow')
    for s in (-1, 1):
        pts, ac, wd = [], [], []
        for i in range(19):
            a = 2 * math.pi * i / 18
            far = math.sin(a / 2)
            pts.append((s * .058 * (1 - math.cos(a)), -.010 - .034 * math.sin(a) * (1 + .4 * far), .010 * math.sin(a)))
            ac.append((-s * .42 * far, .35 * math.sin(a), 1)); wd.append(.017 + .046 * far ** 1.3)
        loop = Mesh('loop'); ribbon(loop, pts, wd, ac, mat)
        q.merge(loop, R('Y', -s * r.uniform(9, 19)))
        ln, k = r.uniform(.120, .150), r.uniform(.55, .75)
        tail, ac = [], []
        for i in range(13):
            u = i / 12
            tail.append((s * (.006 + k * ln * u), -.012 - .020 * math.sin(math.pi * u) - .010 * math.sin(8 * u + s) * u, -ln * u))
            ac.append((1, .6 * math.sin(4 * u + s) * u, s * k))
        ribbon(q, tail, [.015 + .040 * (i / 12) ** .8 for i in range(13)], ac, mat)
    q.sphere((0, -.024, 0), .0155, mat, seg=12, rings=8, squash=(1.0, .8, 1.25))
    b.merge(q, m)


def wreath(no):
    """Fir wreath with a dark red ribbon, hung on the door inside the porch."""
    c = coll('Door wreaths', coll('CHRISTMAS'))
    g = SF.geom(no, L.shops()[no]); r = rng('wreath', no)
    dx = sum(g['doorx']) / 2 - .015 * g['sgn']
    hook, mid = 2.275, 1.87                                  # brass hook on the top rail, middle of the wreath
    m = L.bay_matrix(no) @ T(dx + r.uniform(-.008, .008), g['rd'] - .075, mid) @ R('Y', r.uniform(-4, 4))
    rad = .150
    loop = Line([(rad * math.sin(a), .012 * math.sin(3 * a), rad * math.cos(a)) for a in [2 * math.pi * i / 40 for i in range(41)]])
    reach = lambda t: .094 * (1 + .12 * math.sin(2 * math.pi * 3 * t + no) + .08 * math.sin(2 * math.pi * 7 * t))
    fir = fir_along(loop, reach, r, per_m=170, tufts=170, ahead=1.0, clear=lambda p: p.y < .048)
    scatter(f'Wreath, no. {no}, fir', c, fir_parts(True), fir, m)
    b = Mesh(f'Wreath, no. {no}, ribbon')
    red = M.plain('#560C14', .34, name='Dark red satin', var=.25)
    b.tube([loop(loop.length * i / 24)[0] for i in range(24)], .020, heart_dark(), seg=6, closed=True, smooth=False)
    bow(b, T(.012, -.082, rad + .012) @ R('Y', r.uniform(-7, 7)), r, red)
    top = hook - mid
    ribbon(b, [(0, .030, rad - .02), (.001, .014, rad + .05), (0, .036, top - .05), (0, .048, top)], .030, (1, 0, 0), red)
    b.lathe([(.004, 0), (.004, .012), (.009, .014), (.009, .018), (.003, .020)], M.gold('Brass', rough=.22, col='#C9A24A'), T(0, .052, top - .012) @ R('X', 90), seg=10)
    b.to_object(c, matrix=m)


def potted_fir(no=8):
    """Small lit fir in a clay pot, standing against the pier beside the door."""
    c = coll('Potted fir', coll('CHRISTMAS'))
    g = SF.geom(no, L.shops()[no]); r = rng('potted fir', no)
    foot = L.bay_matrix(no) @ Vector((g['sgn'] * (g['xr'] + .10), -.345, 0))
    m = T(foot.x, foot.y, z_at(foot.x, foot.y) + .002) @ R('Z', 20) @ R('X', 1.6)
    pot = Mesh('Potted fir pot')
    clay, soil = M.stone('Clay pot', col='#8E4E33', dark='#5B2F1F', rough=.6, scale=2.0), M.plain('#15100B', .95, name='Potting soil')
    pot.lathe([(.108, 0), (.114, .004), (.142, .218), (.146, .222), (.163, .226), (.166, .232), (.168, .272), (.165, .279), (.156, .280), (.150, .274), (.146, .240)], clay, seg=36, cap=False)
    pot.lathe([(.0, .0), (.108, 0)], clay, seg=36, cap=False)
    pot.lathe([(.148, .246), (.10, .252), (.03, .258), (0, .259)], soil, seg=20, cap=False)
    h0, h1 = .25, 1.13
    trunk = [(.004 * math.sin(5 * t), .004 * math.cos(4 * t), h0 + (h1 - h0) * t) for t in [i / 8 for i in range(9)]]
    bark = M.plain('#3B2C1E', .85, name='Fir bark')
    pot.tube(trunk, [.0130 - .0105 * i / 8 for i in range(9)], bark, seg=8)
    pot.tube([(.10, .12, .262), (.15, .135, .284), (.185, .14, .20), (.18, .16, .03), (.30, .22, .006), (.46, .28, .010)], .0030, black_flex(), seg=6)
    fir, pins = [], []
    span = lambda z: .300 * (1 - (z - .34) / (h1 - .30)) ** .82 + .02          # half-width of the tree at height z
    z, k = .345, 0
    while z < h1 - .06:
        n = max(3, round(8 - 5.0 * (z - .34) / (h1 - .34)))
        for i in range(n):
            a = 2 * math.pi * (i + r.uniform(-.18, .18)) / n + k * 1.1
            out = Vector((math.cos(a), math.sin(a), 0)); ln = span(z) * r.uniform(.86, 1.10)
            up = .16 + .75 * (z - .34) / (h1 - .34)
            p0 = Vector((0, 0, z + r.uniform(-.012, .012)))
            bough = Line([p0, p0 + out * ln * .5 + UP * ln * up * .35, p0 + out * ln * .88 + UP * ln * up * .80])
            pot.tube(bough.p, [.0042, .0030, .0016], bark, seg=5)
            pairs = max(2, int(ln / .058))
            for j in range(pairs):
                p, t, u, w = bough(bough.length * (.30 + .62 * j / (pairs - 1)))
                for s in (-1, 1):
                    way = (t * .85 + w * s * r.uniform(.55, .95) + u * r.uniform(-.12, .22)).normalized()
                    fir.append((p, aim(way, u, r.uniform(-.35, .35)), min(1.05, .26 + ln * 2.6) * r.uniform(.8, 1.05) * (1.12 - .45 * j / pairs), r.randrange(len(SPRIGS))))
            p, t, u, w = bough(bough.length)
            fir.append((p - t * .02, aim(t, u), min(.95, .30 + ln * 2.8) * r.uniform(.85, 1.05), r.randrange(len(SPRIGS))))
        z += r.uniform(.082, .100) * (1 - .30 * (z - .34) / (h1 - .34)); k += 1
    for i in range(3):
        fir.append((Vector(trunk[-2]) + UP * .035 * i, aim(UP + Vector((r.uniform(-.2, .2), r.uniform(-.2, .2), 0)), Vector((1, 0, 0)), i * 2.0), .62, 3))
    for i in range(125):
        t = (i + .5) / 125; z = .37 + (h1 - .37) * t; a = i * .52
        d = Vector((math.cos(a), math.sin(a), .15))
        pins.append((Vector((0, 0, z)) + d * span(z) * r.uniform(.72, .98), d.normalized()))
    scatter('Potted fir needles', c, fir_parts(True), fir, m)
    pot.to_object(c, matrix=m)
    b = Mesh('Potted fir pin lights')
    pin_lights(b, pins, r)
    b.to_object(c, matrix=m, auto_smooth=None)
    lamp('Potted fir', c, m.translation + Vector((0, math.copysign(.32, -foot.y), .62)), 2, 2700, .10)


def drip_edges():
    """Lower edges where rain gathers, for rain.drips(): the belly of every
    garland arm, and the pans and ball of every chandelier."""
    out = []
    for k in range(len(SWAGS)):
        for a, hub, line in arms_of(k):
            for t0, t1 in ((.30, .45), (.45, .60), (.60, .75)):
                p, q = line(line.length * t0)[0], line(line.length * t1)[0]
                out.append((tuple(p - UP * GARLAND_R * .92), tuple(q - UP * GARLAND_R * .92)))
        m = hang(k)
        for i in range(ARMS):
            a = 2 * math.pi * i / ARMS
            p = [m @ Vector((RING * math.cos(a) + PAN[0] * math.cos(q), RING * math.sin(a) + PAN[0] * math.sin(q), PAN[1] - .004)) for q in (a - .9, a + .9)]
            out.append((tuple(p[0]), tuple(p[1])))
        p = m @ Vector((0, 0, -.568))
        out.append((tuple(p), tuple(p + Vector((.004, 0, 0)))))
    return out


def build():
    """Everything Christmas, into the collection CHRISTMAS."""
    for k in range(len(SWAGS)):
        swag(k)
    shopfront_garland(5)
    for no in (9, 19):
        wreath(no)
    window_fir(19)
    potted_fir(8)
