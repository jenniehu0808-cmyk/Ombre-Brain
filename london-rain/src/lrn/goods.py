"""Things that stand in the windows of booksellers, print and antique dealers.

A library: other modules arrange these. Every function takes a core.Mesh
builder `b` and a 4x4 placement `m`, then sizes, and where chance plays a part
a random stream `r`. All pieces share one simple local frame:

    origin at the middle of the base, +X right, -Y towards the street, +Z up.

Pictures and other flat things have their back on y = 0, ready for a wall.
Lamps return `Lamp` records (position and direction already placed by `m`);
`light(lamp, name, collection)` turns one into a real Blender light.

To repeat a piece cheaply, build it once with `piece()` and place the mesh with
core.instance(). `catalogue()` lays everything out on a table.

The printed matter (covers, pictures, spines, small things) comes from the
sheets in data/, drawn by the draw_*.py scripts next to them.
"""
import math
import os
from typing import NamedTuple

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import layout as L
from . import mats as M
from .core import Mesh, R, S, T, coll, kelvin, link, rng, srgb
from .nodes import material

COVERS = L.load('covers.json')
PICTURES = L.load('artworks.json')
BITS = L.load('ephemera.json')
BANDS = BITS['bands']                       # raised bands on leather spines, fraction from the head
SPINES = (32, 4)                            # columns and rows of the spine sheet
IDENTITY = Matrix.Identity(4)

# ink and lettering-piece colours that the spine shader can choose from
INKS = ('#C9A04E', '#17130F', '#F1EADB', '#A8261C', '#1E2E55', '#C9C8C0', '#E9BE3A', '#1F4030')
LABELS = ('#6E1A16', '#1F3A2A', '#15110F', '#9A6A3A', '#EFE8D8', '#E3B73E', '#2F5A8E', '#D2622A')
METALLIC_INKS = (0, 5)

# cells: range of designs on the spine sheet; ink and label: indices above
PALETTES = {
    'antiquarian': dict(cells=(0, 32), bulge=.20, bands=True, ink=(0,), label=(0, 0, 0, 1, 2, 2, 3), sets=.62,
                        cols=('#5C3620', '#6E4426', '#7D5230', '#4A2A18', '#3A2116', '#8A623A', '#2E1C12', '#6A241C', '#7A2A20', '#26382C', '#1F2B42',
                        '#93714A', '#B59A6E', '#4E3322'),
                        edges=('#CDBB94', '#BFA878', '#B4926A', '#9A4A34', '#C9A24E')),
    'cloth': dict(cells=(32, 64), bulge=.15, bands=False, ink=(0, 0, 0, 0, 1, 2), label=(2,), sets=.30,
                  cols=('#1F3A4E', '#27463A', '#5A1E22', '#6E2B26', '#2B2A33', '#4A5A3A', '#7A5A2E', '#8A3A24', '#33505E', '#1E1D20', '#6A6A5A',
                  '#A08A5A', '#3B2F4A', '#5E6E78', '#8E8468'),
                  edges=('#D9CCAA', '#CFBE96', '#E0D4B4')),
    'modern': dict(cells=(64, 118), bulge=.07, bands=False, ink=None, label=None, sets=.01,
                   cols=('#EDE7D8', '#E6DCC4', '#F2EFE6', '#D9C49A', '#C23B2C', '#1E1D22', '#1F3B5A', '#E3B53A', '#D8D4CA', '#6E8E94', '#8E2A2E',
                   '#2E5A4A', '#C97A3A', '#A9B4B2', '#B7A27C', '#4A3A5A'),
                   edges=('#EEE6D2', '#F2ECDC', '#E3D8BC')),
    'children': dict(cells=(118, 128), bulge=.10, bands=False, ink=None, label=None, sets=.14,
                     cols=('#C2352B', '#E3B53A', '#2F6F8E', '#3E7A4A', '#E07A3A', '#F1E6CB', '#7FB0B8', '#8E3A5A', '#24406E', '#D98A9A', '#B8C46A'),
                     edges=('#EEE6D2', '#F2ECDC')),
}


class Lamp(NamedTuple):
    """Where a light source sits and what it gives. cone 0 shines all round."""
    pos: Vector
    dir: Vector
    watts: float
    kelvin: float
    radius: float = .03
    cone: float = 0.0


def light(lamp, name, collection):
    """Real Blender light for a Lamp. The name gets the house prefix 'L '."""
    l = bpy.data.lights.new('L ' + name, 'SPOT' if lamp.cone else 'POINT')
    l.energy, l.color, l.shadow_soft_size = lamp.watts, kelvin(lamp.kelvin), lamp.radius
    if lamp.cone:
        l.spot_size, l.spot_blend = math.radians(lamp.cone), .7
    ob = bpy.data.objects.new(l.name, l)
    ob.matrix_world = Matrix.Translation(lamp.pos) @ lamp.dir.to_track_quat('-Z', 'Y').to_matrix().to_4x4()
    return link(ob, collection)


def _lamp(m, at, aim, *rest):
    """Lamp from a local position and direction."""
    return Lamp(m @ Vector(at), (m.to_3x3() @ Vector(aim)).normalized(), *rest)


def piece(name, fn, *args, smooth=40, **kw):
    """Build something once and return its Blender mesh, for core.instance()."""
    me = bpy.data.meshes.get(name)
    if me is None:
        b = Mesh(name); fn(b, IDENTITY, *args, **kw); me = b.to_mesh(auto_smooth=smooth)
    return me


# --------------------------------------------------------------------------
# atlases and materials
# --------------------------------------------------------------------------
def _image(name, data=False):
    im = bpy.data.images.get(name)
    if im is None:
        im = bpy.data.images.load(os.path.join(L.DATA, name)); im.name = name
        if data: im.colorspace_settings.name = 'Non-Color'
        im.pack()
    return im


def _mat(name, build):
    """Named material, built on first use."""
    old = bpy.data.materials.get(name)
    if old: return old
    m, g = material(name); g.surface(build(g)); return m


def spine_cloth():
    """Spines: gilt or ink lettering and labels over the book's own colour.
    The whole part of u picks the ink, the whole part of v the label."""
    def build(g):
        uv = g.uv(); c, _ = g.image(_image('spines.png', True), uv); ink, lab, tone = c.x, c.y, c.z
        pick = lambda k, cols: g.ramp(((k + .5) / 8.0), [(i / 8, srgb(h)) for i, h in enumerate(cols)], 'CONSTANT')
        k = uv.x.floor(); gilt, silver = (g.math('LESS_THAN', (k - float(i)).abs(), .5) for i in METALLIC_INKS); leaf = ink * gilt.max(silver)
        base = g.mix(lab, g.attr('Col'), pick(uv.y.floor(), LABELS)) * (tone * 1.7 + .15)
        rub = M._atlas(g, uv.x * 9.0, uv.y * 3.0, 1.0)[1]                    # leaf worn off in places
        ink = ink * (1.0 - rub.smooth(.62, .95) * .7)
        return g.principled(Base_Color=g.mix(ink, base, pick(k, INKS)), Metallic=leaf * .9, Roughness=g.mixf(ink, .52, .30),
                            Coat_Weight=.12, Coat_Roughness=.35)
    return _mat('Book spines', build)


def cover_print(kind):
    """Front boards: stamped cloth whose gold is real metal, or jackets in clear sleeves."""
    cloth = kind in ('cloth', 'leather')

    def build(g):
        c, _ = g.image(_image('covers.jpg'), g.uv(), ext='EXTEND')
        if cloth:
            d = (c - tuple(srgb('#CFA24A')[:3])).length(); leaf = d.smooth(.22, .08)
            return g.principled(Base_Color=c, Metallic=leaf * .9, Roughness=g.mixf(leaf, .62, .28))
        p, n, u, v, tu, tv, up = M._planar(g); w = M._atlas(g, u, v, 1.7, .3)
        wavy = M._tilt(g, n, tu, tv, (w[0] - .5) * .10, (w[1] - .5) * .05)
        return g.principled(Base_Color=c, Roughness=.5, Coat_Weight=.85, Coat_Roughness=.06, Coat_Normal=wavy)
    return _mat('Stamped cloth covers' if cloth else 'Jackets in clear sleeves', build)


def print_paper(finish='glazed'):
    """Pictures from the artwork sheet: glazed, varnished, loose, or in a sleeve."""
    kw = dict(glazed=dict(Roughness=.6, Coat_Weight=1.0, Coat_Roughness=.02), oil=dict(Roughness=.42, Coat_Weight=.45, Coat_Roughness=.16),
              loose=dict(Roughness=.7), sleeve=dict(Roughness=.6, Coat_Weight=.9, Coat_Roughness=.07))[finish]

    def build(g):
        c, _ = g.image(_image('artworks.jpg'), g.uv(), ext='EXTEND')
        if finish in ('oil', 'sleeve'):
            p, n, u, v, tu, tv, up = M._planar(g); a = M._atlas(g, u, v, 9.0 if finish == 'oil' else 1.4)
            q = .10 if finish == 'oil' else .07; kw['Coat_Normal'] = M._tilt(g, n, tu, tv, (a[1] - .5) * q, (a[0] - .5) * q)
        return g.principled(Base_Color=c, **kw)
    return _mat({'glazed': 'Prints under glass', 'oil': 'Oil paint, varnished', 'loose': 'Loose prints', 'sleeve': 'Prints in sleeves'}[finish],
            build)


def bits(finish='paper'):
    """Small printed things: on paper, under glass, or struck in metal."""
    tint = dict(silver='#E3E1DA', gold='#E6BE66', bronze='#A9764A').get(finish)

    def build(g):
        c, _ = g.image(_image('ephemera.jpg'), g.uv(), ext='EXTEND')
        if tint: return g.principled(Base_Color=g.mix(1.0, c, srgb(tint), 'MULTIPLY') * 1.7, Metallic=1.0, Roughness=.30)
        return g.principled(Base_Color=c, Roughness=.6 if finish == 'paper' else .4, Coat_Weight=0.0 if finish == 'paper' else 1.0,
                Coat_Roughness=.02)
    return _mat({'paper': 'Small prints', 'glass': 'Small prints under glass', 'silver': 'Struck silver', 'gold': 'Struck gold',
            'bronze': 'Struck bronze'}[finish], build)


def carved(name, col, hollow, rough=.4, coat=.0, metallic=0.0, worn=None, grime=.25):
    """Sculptor's surface: grime in the hollows, polish or bare metal on the ridges."""
    def build(g):
        p, n, u, v, tu, tv, up = M._planar(g); a = M._atlas(g, u, v, 2.6); k = g.geo('Pointiness')
        c = g.mix(k.smooth(.50, .44) * .85 + a[0].smooth(.6, 1.0) * grime, srgb(col), srgb(hollow))
        if worn: c = g.mix(k.smooth(.515, .57) * .8, c, srgb(worn))
        return g.principled(Base_Color=c, Metallic=metallic, Roughness=rough + (a[1] - .5) * .14 - k.smooth(.51, .57) * .12, Coat_Weight=coat,
                Coat_Roughness=.08)
    return _mat(name, build)


def plastic(name, rough, coat=0.0, sheen=0.0):
    """Coloured by b.color: china glaze, toy paint, cloth, leather, fur."""
    def build(g):
        return g.principled(Base_Color=g.attr('Col'), Roughness=rough, Coat_Weight=coat, Coat_Roughness=.05, Sheen_Weight=sheen, Sheen_Roughness=.4)
    return _mat(name, build)


FINISHES = dict(
    marble=lambda: carved('White marble', '#E4DFD3', '#8F8570', .32, .15),
    plaster=lambda: carved('Library plaster', '#D8CBAA', '#6A5C42', .62),
    parian=lambda: carved('Parian ware', '#EDE9DF', '#B9B09C', .42, .1),
    bronze=lambda: carved('Old bronze', '#3E2A1A', '#16110C', .36, .2, .75, '#9A6A38'),
    verdigris=lambda: carved('Green bronze', '#33463A', '#141C17', .45, .1, .6, '#8A6A40'),
    gilt=lambda: carved('Gilt bronze', '#C39443', '#4A2E14', .30, 0, .95, '#E3BE6E'),
    giltwood=lambda: carved('Gilded wood', '#BC8E42', '#5A2A18', .38, 0, .88, '#7A3A22'),
    ivory=lambda: carved('Old ivory', '#E6D9B8', '#8E7650', .35, .2),
    silver=lambda: carved('Sterling silver', '#DAD8D2', '#4A463E', .13, 0, 1.0, '#F1EFEA', .04),
    brass=lambda: M.gold('Brass', rough=.22, col='#C9A24A'),
    iron=lambda: M.metal('Blackened steel', '#1A1A1C', .4),
    oak=lambda: M.wood('Oak, honey', '#7A4C24', '#4A2A12'),
    darkoak=lambda: M.wood('Dark oak'),
    mahogany=lambda: M.wood('Mahogany, polished', '#5A2616', '#33120A', .22),
    pine=lambda: M.wood('Shelf pine', '#B58A55', '#8E6638', .5),
    white=lambda: M.plain('#D9D4C6', .5, name='Shelf paint, white'),
    ebony=lambda: M.plain('#100E0D', .22, name='Ebonised wood', var=.05),
    velvet=lambda: plastic('Velvet', .95, 0, .7),
    china=lambda: plastic('Glazed china', .16, 1.0),
    toy=lambda: plastic('Toy paint', .34, .35),
    felt=lambda: plastic('Felt and fur', .95, 0, .5),
    leather=lambda: plastic('Worn leather', .42, .15),
    card=lambda: plastic('Mount card', .8),
    cardglass=lambda: plastic('Mount card under glass', .8, 1.0),
    cloth=lambda: M.vcol(),
    pages=lambda: M.vcol('Page edges', rough=.85),
    dome=lambda: M.shop_glass('Thin glass', beads=0.0, tint='#F7F9F6'),
    crystal=lambda: M.clear_glass(),
    amethyst=lambda: M.clear_glass('Amethyst', ior=1.54, rough=.03, col='#C9A4F0'),
)


def finish(f):
    """A material, or the name of one in FINISHES."""
    return FINISHES[f]() if isinstance(f, str) else f


def tint(b, c):
    b.color = srgb(c) if isinstance(c, str) else c


def shade(c, k):
    """Linear colour lightened or darkened by a factor."""
    return tuple(min(1.0, max(0.0, x * k)) for x in (srgb(c) if isinstance(c, str) else c)[:3])


# --------------------------------------------------------------------------
# flat pictures cut from the sheets
# --------------------------------------------------------------------------
def _window(rect, size, aspect=None, trim=1.0):
    """UV corners of a pixel rectangle, cropped about its middle to an aspect (width / height)."""
    (x0, y0, x1, y1), (W, H) = rect, size
    x0, y0, x1, y1 = x0 + trim, y0 + trim, x1 - trim, y1 - trim; w, h = x1 - x0, y1 - y0
    if aspect:
        if w / h > aspect: q = (w - h * aspect) / 2; x0, x1 = x0 + q, x1 - q
        else: q = (h - w / aspect) / 2; y0, y1 = y0 + q, y1 - q
    return x0 / W, 1 - y1 / H, x1 / W, 1 - y0 / H


def _corners(w):
    return [(w[0], w[1]), (w[2], w[1]), (w[2], w[3]), (w[0], w[3])]


def bit(name, aspect=None, trim=1.0):
    """UV window of a small thing on the ephemera sheet."""
    return _window(BITS['cells'][name], BITS['size'], aspect, trim)


def cover_window(i):
    n, W, H = COVERS['columns'], 1.0 / COVERS['columns'], 1.0 / COVERS['rows']; c, r_ = i % n, i // n
    e = .0006; return c * W + e, 1 - (r_ + 1) * H + e, (c + 1) * W - e, 1 - r_ * H - e


def covers(*kinds):
    """Indices of the covers of some kinds: 'jacket', 'cloth', 'paper', 'leather'."""
    return [i for i, c in enumerate(COVERS['covers']) if not kinds or c['kind'] in kinds]


def cover_named(words):
    """Index of the first cover whose title contains the words."""
    return next(i for i, c in enumerate(COVERS['covers']) if words.lower() in c['title'].lower())


def pictures(*kinds):
    """Indices of the pictures of some kinds: 'map', 'botanical', 'oil', 'engraving', 'print', 'playbill', 'titlepage', 'music'."""
    return [i for i, p in enumerate(PICTURES['pictures']) if not kinds or p['kind'] in kinds]


def picture(key):
    """Index of a picture by its key, for example 'london' or 'moonlight'."""
    return next(i for i, p in enumerate(PICTURES['pictures']) if p['key'] == key)


def picture_aspect(i):
    x0, y0, x1, y1 = PICTURES['pictures'][i]['rect']; return (x1 - x0) / (y1 - y0)


def panel(b, m, x0, x1, z0, z1, y, mat, window):
    """Upright picture facing the street."""
    b.quad((x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1), mat, m, _corners(window))


# --------------------------------------------------------------------------
# modelling clay: smooth solids from signed distances
# --------------------------------------------------------------------------
def ell(P, c, r):
    """Ellipsoid."""
    q = (P - np.float32(c)) / np.float32(r); k = np.linalg.norm(q, axis=1); g = np.linalg.norm(q / np.float32(r), axis=1)
    return k * (k - 1) / np.maximum(g, 1e-6)


def cap(P, a, b, r0, r1=None):
    """Rounded, tapering limb from a to b."""
    a, b = np.float32(a), np.float32(b); r1 = r0 if r1 is None else r1; d = b - a
    t = np.clip(((P - a) @ d) / (d @ d), 0, 1); return np.linalg.norm(P - a - t[:, None] * d, axis=1) - (r0 + (r1 - r0) * t)


def block(P, c, r, k=.02):
    """Rounded box: centre, half sizes, edge radius."""
    q = np.abs(P - np.float32(c)) - np.float32(r) + k; return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - k


def drum(P, c, r, h, k=.01):
    """Upright cylinder with softened edges: radius r, half height h."""
    q = P - np.float32(c); a = np.stack([np.hypot(q[:, 0], q[:, 1]) - r + k, np.abs(q[:, 2]) - h + k], 1)
    return np.linalg.norm(np.maximum(a, 0), axis=1) + np.minimum(a.max(1), 0) - k


def join(a, b, k):
    """Smooth union."""
    h = np.clip(.5 + .5 * (b - a) / k, 0, 1); return b + (a - b) * h - k * h * (1 - h)


def cut(a, b, k):
    """Carve b out of a."""
    return -join(-a, b, k)


def fuse(parts, k):
    d = parts[0]
    for p in parts[1:]: d = join(d, p, k)
    return d


def smooth_step(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def shag(P, f, k=0.0):
    """Irregular lumps for curls and fur, about -1 to 1."""
    x, y, z = P[:, 0] * f, P[:, 1] * f, P[:, 2] * f
    return np.sin(x + 1.3 * np.sin(z * .71 + k) + .4 * y) * np.sin(z * 1.13 + 1.7 * np.sin(x * .61 + k) + .5 * y)


def moved(fn, at=(0, 0, 0), scale=1.0, yaw=0.0, pitch=0.0, roll=0.0):
    """A part turned, scaled and set in place."""
    q = np.array((R('Z', yaw) @ R('X', pitch) @ R('Y', roll)).to_3x3(), np.float32)
    return lambda P: fn((P - np.float32(at)) @ q / scale) * scale


def _field(fn, lo, hi, h, k=4):
    """Sample a distance on a grid, looking closely only near the surface."""
    lo = np.float32(lo); n = np.ceil((np.float32(hi) - lo) / (h * k)).astype(int) + 1
    grid = lambda a: np.stack(np.meshgrid(*a, indexing='ij'), -1).reshape(-1, 3).astype(np.float32)
    C = fn(grid([lo[i] + np.arange(n[i]) * h * k for i in range(3)])).reshape(n); near = np.zeros(n - 1, bool)
    for d in np.ndindex(2, 2, 2): near |= np.abs(C[tuple(slice(q, n[i] - 1 + q) for i, q in enumerate(d))]) < 2.0 * h * k
    F = np.repeat(np.repeat(np.repeat(C[:-1, :-1, :-1], k, 0), k, 1), k, 2)
    where = np.argwhere(np.repeat(np.repeat(np.repeat(near, k, 0), k, 1), k, 2))
    F[tuple(where.T)] = fn(lo + where.astype(np.float32) * h); return F, lo


def _skin(F, lo, h):
    """Surface nets: a mesh of quads round the zero level of a sampled field."""
    s = F < 0; n = np.array(F.shape); tot = np.zeros(n - 1, np.int8)
    for d in np.ndindex(2, 2, 2): tot += s[tuple(slice(q, n[i] - 1 + q) for i, q in enumerate(d))]
    live = (tot > 0) & (tot < 8)
    ix = np.full(n - 1, -1)
    ix[live] = np.arange(live.sum())
    pos = np.zeros((live.sum(), 3))
    cnt = np.zeros(live.sum())
    quads = []
    for ax in range(3):
        u, v = (ax + 1) % 3, (ax + 2) % 3; d = np.eye(3, dtype=int)[ax]
        a, z = [slice(None)] * 3, [slice(None)] * 3; a[ax], z[ax] = slice(0, -1), slice(1, None)
        e = np.argwhere(s[tuple(a)] != s[tuple(z)]); e = e[(e[:, u] > 0) & (e[:, u] < n[u] - 1) & (e[:, v] > 0) & (e[:, v] < n[v] - 1)]
        f0, f1 = F[tuple(e.T)], F[tuple((e + d).T)]; p = e + (f0 / (f0 - f1))[:, None] * d; ring = []
        for du, dv in ((0, 0), (-1, 0), (-1, -1), (0, -1)):
            q = e.copy(); q[:, u] += du; q[:, v] += dv; k = ix[tuple(q.T)]; np.add.at(pos, k, p); np.add.at(cnt, k, 1); ring.append(k)
        ring = np.stack(ring, 1); back = ~s[tuple(e.T)]; ring[back] = ring[back][:, ::-1]; quads.append(ring)
    return lo + pos / cnt[:, None] * h, np.concatenate(quads)


def _simplify(v, f, ratio):
    """Spend triangles where the form turns (Blender's collapse decimation)."""
    me = bpy.data.meshes.new('clay'); me.from_pydata(v.tolist(), [], f.tolist()); ob = bpy.data.objects.new('clay', me)
    bpy.context.scene.collection.objects.link(ob); mod = ob.modifiers.new('thin', 'DECIMATE'); mod.ratio = ratio
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    q = ev.to_mesh()
    co = np.empty(len(q.vertices) * 3, np.float32)
    q.vertices.foreach_get('co', co)
    faces = [tuple(p.vertices) for p in q.polygons]; ev.to_mesh_clear(); bpy.data.objects.remove(ob); bpy.data.meshes.remove(me)
    return co.reshape(-1, 3), faces


_clay = {}


def sculpt(key, fn, lo, hi, step, tris=6000):
    """Mesh of a distance function inside a box; remembered by key."""
    if key not in _clay:
        F, o = _field(fn, lo, hi, step); v, f = _skin(F, o, step); _clay[key] = _simplify(v, f, min(1.0, tris / (2 * len(f))))
    return _clay[key]


def model(b, m, key, parts, unit):
    """Add sculpted parts, [(name, function, low corner, high corner, step, triangles, material, colour)], scaled by unit."""
    q = m @ S(unit)
    for name, fn, lo, hi, step, tris, mat, c in parts:
        v, f = sculpt((key, name), fn, lo, hi, step, tris)
        if c: tint(b, c)
        b.add(v.tolist(), f, finish(mat), q, smooth=True)
    b.color = None


# --------------------------------------------------------------------------
# books
# --------------------------------------------------------------------------
def _spine_uv(cell, ink, label):
    """Function (u, v) in 0..1 -> UV on the spine sheet, carrying ink and label choices."""
    c, r_ = cell % SPINES[0], cell // SPINES[0]
    return lambda u, v: ((c + .02 + .96 * u) / SPINES[0] + ink, 1 - (r_ + 1) / SPINES[1] + (.002 + .996 * v) / SPINES[1] + label)


def book(b, m, t, h, d, col, cell=40, ink=0, label=0, edge='#D9CCAA', bulge=.15, bands=False):
    """One upright book, spine to the street. Its foot runs from x 0 to t, the joint of the spine is y 0."""
    n, q, cl, pg = 5, .0030, finish('cloth'), finish('pages'); uv = _spine_uv(cell, ink, label); c = srgb(col) if isinstance(col, str) else col
    rows = [(0, .0012), (.003, 0)] + ([(z, o) for f in reversed(BANDS) for z, o in ((h * (1 - f) - .0050, 0), (h * (1 - f), .0021),
            (h * (1 - f) + .0050, 0))] if bands else []) + [(h - .003, 0), (h, .0012)]
    v, faces, uvs = [], [], []
    for j, (z, o) in enumerate(rows):
        s = -1 if j in (0, len(rows) - 1) else 1                                # softened head and tail
        for i in range(n + 1):
            u = i / n; a = 1 - (2 * u - 1) ** 2; v.append((t * u, -(bulge * t * a) - s * o * (a ** .5 if s > 0 else 1), z))
    for j in range(len(rows) - 1):
        for i in range(n):
            k = j * (n + 1) + i
            faces.append((k, k + 1, k + n + 2, k + n + 1))
            z0, z1 = rows[j][0] / h, rows[j + 1][0] / h
            uvs.append([uv(i / n, z0), uv((i + 1) / n, z0), uv((i + 1) / n, z1), uv(i / n, z1)])
    b.color = c; b.add(v, faces, spine_cloth(), m, True, uvs)
    k = (len(rows) - 1) * (n + 1); b.add([v[k + i] for i in range(n + 1)] + [(t, .003, h), (0, .003, h)], [tuple(range(n + 3))], cl, m)
    for x0, x1, out in ((0, q, 0), (t - q, t, 1)):
        xo, xi = (x0, x1) if not out else (x1, x0)
        w = [(xo, 0, 0), (xo, d, 0), (xo, d, h), (xo, 0, h), (xi, 0, h), (xi, d, h), (xi, d, h - .005), (xi, 0, h - .005), (xi, d, 0)]
        f = [(1, 0, 3, 2), (3, 4, 5, 2), (4, 7, 6, 5), (1, 2, 5, 8)]; b.add(w, f if not out else [g[::-1] for g in f], cl, m)
    tint(b, edge)
    z = h - .0035
    b.add([(q, .001, z), (t - q, .001, z), (t - q, d - .004, z), (q, d - .004, z), (q, d - .004, 0), (t - q, d - .004, 0)],
            [(0, 1, 2, 3), (4, 3, 2, 5)], pg, m)
    b.color = None


def _ink_for(r, lum):
    """An ink and a label that both read against a jacket of this brightness."""
    return (r.choice((2, 2, 2, 6, 0)), r.choice((0, 1, 2, 6))) if lum < .22 else (r.choice((1, 1, 3, 4, 7)), r.choice((4, 4, 5)))


def _volumes(r, width, h, d, palette):
    """Books for a run of shelf, matched sets included: [(thickness, height, depth, keyword arguments)]."""
    P = PALETTES[palette]; out, x = [], 0.0
    while x < width:
        n = r.choice((2, 3, 3, 4, 5, 6, 8)) if r.random() < P['sets'] else 1
        hh = h[0] + (h[1] - h[0]) * r.betavariate(2.2, 2.0)
        dd = min(d[1], max(d[0], hh * r.uniform(.60, .72)))
        t0 = r.uniform(.014, .036) * (1.15 if palette == 'antiquarian' else .85 if palette == 'children' else 1.0) * (.8 + .4 * hh / h[1])
        c = r.choice(P['cols'])
        cell = r.randrange(*P['cells'])
        base = shade(c, r.uniform(.72, 1.18))
        lum = sum(base) / 3
        ink, lab = (r.choice(P['ink']), r.choice(P['label'])) if P['ink'] else _ink_for(r, lum)
        if palette == 'cloth' and lum > .25 and ink == 2: ink = 1
        edge = r.choice(P['edges'])
        for _ in range(n):
            t = t0 * r.uniform(.90, 1.10)
            if x + t > width: return out
            out.append((t, hh + r.uniform(-.0012, .0012), dd, dict(col=shade(base, r.uniform(.90, 1.08)), cell=cell, ink=ink, label=lab, edge=edge,
                    bulge=P['bulge'] * r.uniform(.8, 1.2), bands=P['bands'] and r.random() < .9)))
            x += t + .0006
    return out


def book_row(b, m, width, r, h=(.17, .27), d=(.12, .17), palette='antiquarian', fill=.95):
    """Upright books filling a width; some lean into the gaps, a few lie on top.

    Origin at the middle of the row; spines stand near y = -d[1] / 2. fill is
    the share of the width taken by books. Returns the height of the tallest.
    """
    vols = _volumes(r, width * fill, h, d, palette); y0 = -d[1] / 2; spare = width - sum(v[0] for v in vols) - .0006 * len(vols)
    x, i, n, level, top = -width / 2, 0, len(vols), [], 0.0
    lean_at = sorted(r.sample(range(1, n), min(n - 1, r.choice((1, 1, 2))))) if n > 5 and spare > .012 else []
    while i < n:
        t, hh, dd, kw = vols[i]; back = r.uniform(0, .006) + (.012 if r.random() < .06 else 0); top = max(top, hh)
        if i in lean_at:
            gap = min(spare * r.uniform(.35, .8), hh * .30); spare -= gap; a = math.asin(min(.30, gap / max(.05, min(hh, vols[i - 1][1])))); x += gap
            for _ in range(r.choice((1, 2, 2, 3))):                              # a few volumes slump together
                if i >= n: break
                t, hh, dd, kw = vols[i]
                book(b, m @ T(x, y0 + r.uniform(0, .004), 0) @ R('Y', -math.degrees(a)), t, hh, dd, **kw)
                x += t / math.cos(a) + .0006
                i += 1
            x += .001; continue
        book(b, m @ T(x, y0 + back, 0) @ R('Z', r.uniform(-.5, .5)), t, hh, dd, **kw); level.append((x, x + t, hh)); x += t + .0006; i += 1
    if len(level) > 9 and r.random() < .45:                                        # the odd pile on top
        k = r.randrange(0, len(level) - 8); run = level[k:k + 9]; z = max(q[2] for q in run) + .001; xm = (run[0][0] + run[-1][1]) / 2
        for t, hh, dd, kw in _volumes(r, r.uniform(.03, .07), (h[0] * .9, h[0] * 1.1), d, palette):
            book(b, m @ T(xm + r.uniform(-.012, .012), y0 + r.uniform(.004, .02), z + t) @ R('Z', r.uniform(-5, 5)) @ T(-hh / 2, 0, 0) @ R('Y', 90),
                    t, hh, dd, **kw)
            z += t + .0004
    return top


def book_stack(b, m, r, n=4, palette='cloth', cover=None, h=(.18, .26), d=(.13, .17)):
    """Books lying flat, spines to the street, biggest at the bottom. cover puts a jacket
    face up on top. Returns the height of the pile."""
    P = PALETTES[palette]; z = 0.0; sizes = sorted((r.uniform(*h) for _ in range(n)), reverse=True)
    for hh in sizes:
        t = r.uniform(.016, .042)
        c = shade(r.choice(P['cols']), r.uniform(.75, 1.15))
        ink, lab = (r.choice(P['ink']), r.choice(P['label'])) if P['ink'] else _ink_for(r, sum(c) / 3)
        dd = min(d[1], max(d[0], hh * .68))
        q = m @ T(r.uniform(-.012, .012), r.uniform(-.008, .008), z + t) @ R('Z', r.uniform(-7, 7))
        book(b, q @ T(hh / 2, -dd / 2, -t) @ R('Y', -90), t, hh, dd, c, r.randrange(*P['cells']), ink, lab, r.choice(P['edges']), P['bulge'],
                P['bands'])
        z += t + .0005
    if cover is not None:
        hh = sizes[-1] * .95
        face_book(b, m @ T(0, 0, z + .001) @ R('Z', r.uniform(-8, 8)) @ T(0, -hh / 2, 0) @ R('X', -90), cover, hh, 0, stand=None)
        z += .022
    return z


def face_book(b, m, cover_index, size=.22, tilt=14, thick=.022, stand='wire'):
    """A book standing face out. size is its height, tilt how far it leans back in degrees.

    stand: 'wire' (brass easel), 'block' (a wooden wedge) or None when it leans
    on something or lies down. Returns (width, height).
    """
    c = COVERS['covers'][cover_index]
    h, w = size, size * COVERS['aspect']
    q = .003
    cl, pg = finish('cloth'), finish('pages')
    board = shade(c['board'], .9)
    k = m @ T(0, 0, .004 if stand else 0) @ R('X', -tilt); x0, x1 = -w / 2, w / 2; b.color = board
    b.bevel_box(x0, x1, -thick, -thick + q, 0, h, cl, .0008, k); b.bevel_box(x0, x1, -q, 0, 0, h, cl, .0008, k)
    prof = [(x0 - .10 * thick * math.sin(math.pi * i / 6) - .0005, -thick * i / 6) for i in range(7)]
    b.add([(x, y, 0) for x, y in prof] + [(x, y, h) for x, y in prof], [(i + 1, i, 7 + i, 8 + i) for i in range(6)], cl, k, True)
    b.add([(x, y, h) for x, y in prof] + [(x0 + .004, -thick, h), (x0 + .004, 0, h)], [(0, 1, 2, 3, 4, 5, 6, 7, 8)], cl, k)
    tint(b, '#E3D6B6'); b.box(x0 + .002, x1 - .004, -thick + q, -q, .003, h - .003, pg, k, skip=('y-', 'y+', 'x-')); b.color = None
    panel(b, k, x0, x1, 0, h, -thick - .0004, cover_print(c['kind']), cover_window(cover_index))
    if stand == 'wire':
        br = finish('brass')
        for s in (-1, 1):
            x = s * w * .30; f = k @ Vector((x, -thick - .010, .004)); g = k @ Vector((x, .003, h * .62)); inv = m.inverted(); f, g = inv @ f, inv @ g
            b.tube([(x, f.y, f.z + .014), (x, f.y, .0018), (x, .012, .0018), (g.x, g.y, g.z), (x, g.y + .055, .0018)], .0013, br, m, seg=5)
    elif stand == 'block':                                                        # wedge under the back board and a lip in front
        t = math.radians(max(8, tilt)); c, s = math.cos(t), math.sin(t); wd = finish('pine'); y0, y1 = .012, max(.05, h * .62 * s); f = -thick * c
        b.extrude([(y0, 0), (y1, 0), (y1, y1 * c / s + .003), (y0, y0 * c / s + .003)], -w * .30, w * .30, wd, m)
        b.bevel_box(-w * .34, w * .34, f - .006, y0 + .004, 0, .0038, wd, .001, m)
        b.bevel_box(-w * .34, w * .34, f - .006, f - .001, 0, thick * s + .003, wd, .001, m)
    return w, h


def open_book(b, m, r, size=.24, plate=True, rest=18):
    """Open volume on a sloping rest: size is the height of the page."""
    h, w = size, size * .667
    k = m @ T(0, 0, (h / 2 + .005) * math.sin(math.radians(rest))) @ R('X', rest)
    left, right = r.choice((('page_plate', 'page_chapter'), ('page_plain', 'page_verse'), ('page_plate', 'page_plain')) if plate else (('page_plain',
            'page_chapter'), ('page_verse', 'page_plain')))
    n = 12
    lift = lambda u, t: t * (1 - (1 - min(1.0, u * 5.0)) ** 2) * (1 - .30 * u) + .004
    for s, name, t in ((-1, left, .020), (1, right, .014)):
        W = bit(name)
        xs = [w * (i / n) ** 1.25 for i in range(n + 1)]
        v = [(s * x, -h / 2, lift(x / w, t)) for x in xs] + [(s * x, h / 2, lift(x / w, t)) for x in xs]
        f, uv = [], []
        for i in range(n):
            a, c = xs[i] / w, xs[i + 1] / w
            ua, uc = (W[0] + (W[2] - W[0]) * a, W[0] + (W[2] - W[0]) * c) if s > 0 else (W[2] - (W[2] - W[0]) * a, W[2] - (W[2] - W[0]) * c)
            f.append((i, i + 1, n + 2 + i, n + 1 + i) if s > 0 else (i + 1, i, n + 1 + i, n + 2 + i))
            q = [(ua, W[1]), (uc, W[1]), (uc, W[3]), (ua, W[3])]
            uv.append(q if s > 0 else [q[1], q[0], q[3], q[2]])
        b.add(v, f, bits(), k, True, uv); tint(b, '#D9CBA6'); e = [(s * x, -h / 2, z) for x in xs for z in (.003, lift(x / w, t))]
        b.add(e, [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) if s > 0 else (2 * i + 2, 2 * i, 2 * i + 1, 2 * i + 3) for i in range(n)], finish('pages'),
                k)
        z = lift(1, t)
        b.add([(s * w, -h / 2, .003), (s * w, h / 2, .003), (s * w, h / 2, z), (s * w, -h / 2, z)], [(0, 1, 2, 3) if s > 0 else (3, 2, 1, 0)],
                finish('pages'), k)
    tint(b, r.choice(('#4A1E1A', '#1F3040', '#26382C', '#5C3620')))
    b.bevel_box(-w - .005, w + .005, -h / 2 - .005, h / 2 + .005, 0, .0032, finish('leather'), .001, k)
    tint(b, '#7A1E22')
    b.tube([(.004, h / 2, .010), (.006, 0, .014), (.003, -h / 2, .012), (.008, -h / 2 - .035, .004)], .0016, finish('velvet'), k, seg=4)
    b.color = None
    a = math.radians(rest)
    wd = finish('mahogany')
    y = h * .30
    b.bevel_box(-w * .7, w * .7, -h * .10, h * .42, 0, .006, wd, .002, m)
    b.bevel_box(-w * .5, w * .5, y, y + .012, .004, (h / 2 + y) * math.tan(a) - .004, wd, .002, m)


def _wall_of(b, m, w, h, d, wood):
    b.bevel_box(-w / 2, -w / 2 + .022, -d / 2, d / 2, 0, h, wood, .003, m); b.bevel_box(w / 2 - .022, w / 2, -d / 2, d / 2, 0, h, wood, .003, m)


def bookcase(b, m, w, h, d, shelves, r, wood='pine', palette='antiquarian'):
    """Filled bookcase with its back at y = d / 2. shelves counts the rows of books.

    Rows differ in height and fullness; now and then books stand face out, a
    row stops short for a pile or a box, or a small bust keeps its end.
    Returns the shelf heights.
    """
    wd = finish(wood); _wall_of(b, m, w, h, d, wd); x0, x1 = -w / 2 + .022, w / 2 - .022; W = x1 - x0; plinth = .07 if h > 1 else .02
    b.box(x0, x1, d / 2 - .012, d / 2, .0, h, wd, m); b.bevel_box(x0, x1, -d / 2 + .012, -d / 2 + .030, 0, plinth, wd, .002, m)
    b.bevel_box(-w / 2 - .012, w / 2 + .012, -d / 2 - .012, d / 2, h - .004, h + .022, wd, .004, m)
    share = [1.22 - .34 * i / max(1, shelves - 1) + r.uniform(-.04, .04) for i in range(shelves)]
    clear = h - plinth - .022 * shelves
    zs, z = [], plinth
    for i in range(shelves):
        b.bevel_box(x0, x1, -d / 2 + .004, d / 2 - .012, z, z + .020, wd, .0025, m @ R('Y', r.uniform(-.12, .12)))
        z += .021
        zs.append(z)
        gap = clear * share[i] / sum(share)
        hh = (min(.17, gap * .66), min(.30, gap - .022)); dd = (d * .52, d * .78); q = m @ T(0, -d / 2 + .018 + dd[1] / 2, z); kind = r.random()
        if kind < .62 or W < .4: book_row(b, q, W - .004, r, hh, dd, palette, r.uniform(.88, .985))
        elif kind < .80:                                                          # a face-out book closes the row
            size = min(.24, gap - .03)
            cw = size * COVERS['aspect'] + .03
            side = r.choice((-1, 1))
            book_row(b, q @ T(-side * cw / 2, 0, 0), W - cw - .01, r, hh, dd, palette, .97)
            pick = covers('cloth', 'leather', 'paper') if palette in ('antiquarian', 'cloth') else covers('jacket')
            face_book(b, m @ T(side * (W / 2 - cw / 2), -d / 2 + .06, z), r.choice(pick), size, 11, stand='wire')
        elif kind < .92:
            pw = .24
            side = r.choice((-1, 1))
            book_row(b, q @ T(-side * pw / 2, 0, 0), W - pw - .02, r, hh, dd, palette, .97)
            at = m @ T(side * (W / 2 - pw / 2), -d / 2 + .10, z)
            top = book_stack(b, at, r, r.choice((3, 4, 5)), palette, h=(.16, .21))
            if gap - top > .16 and r.random() < .6:
                bust(b, at @ T(0, 0, top), r.choice(tuple(BUSTS)), min(.17, gap - top - .02), r.choice(('plaster', 'parian', 'bronze')), tris=2600)
        else:
            pw = .20
            side = r.choice((-1, 1))
            book_row(b, q @ T(-side * pw / 2, 0, 0), W - pw - .02, r, hh, dd, palette, .96)
            archive_box(b, m @ T(side * (W / 2 - pw / 2), -d / 2 + .12, z), r, .15, min(.24, gap - .03), .17)
        z += gap
    return zs


def archive_box(b, m, r, w=.15, h=.24, d=.18):
    """Solander box or slipcase with a paper label."""
    tint(b, shade(r.choice(('#26382C', '#1F2B42', '#4A1E1A', '#2B2A2C', '#7A6A4E')), r.uniform(.8, 1.1)))
    b.bevel_box(-w / 2, w / 2, -d / 2, d / 2, 0, h, finish('cloth'), .003, m)
    b.color = None
    panel(b, m, -w * .32, w * .32, h * .62, h * .62 + w * .32, -d / 2 - .0006, bits(), bit(f'ticket_{r.randrange(2)}'))


def tray_of_prints(b, m, r, w=.50, d=.36, n=22, kinds=('botanical', 'engraving', 'map', 'print', 'titlepage', 'music')):
    """Browser box: mounted prints in clear sleeves, leaning back one behind another."""
    wd = finish('darkoak'); lo, hi = .10, .19; pick = [i for i in pictures(*kinds) if picture_aspect(i) < 1] if w < .45 else pictures(*kinds)
    b.bevel_box(-w / 2, w / 2, -d / 2, d / 2, 0, .012, wd, .002, m)
    b.bevel_box(-w / 2, w / 2, -d / 2, -d / 2 + .012, .010, lo, wd, .002, m)
    b.bevel_box(-w / 2, w / 2, d / 2 - .012, d / 2, .010, hi, wd, .002, m)
    for s in (-1, 1):
        x = s * (w / 2 - .006)
        b.add([(x + o, y, z) for o in (-.006, .006) for y, z in ((-d / 2, .01), (d / 2, .01), (d / 2, hi), (-d / 2, lo))],
                [(3, 2, 1, 0), (4, 5, 6, 7), (2, 3, 7, 6)], wd, m)
    step = (d - .10) / n; y = d / 2 - .060
    for i in range(n):                                                             # back to front, so the first is in full view
        a = r.choice(pick)
        ar = picture_aspect(a)
        ph = r.uniform(.26, .33) if ar < 1 else r.uniform(.22, .27)
        pw = min(w - .05, ph * (ar + .10 if ar < 1 else 1.30))
        k = m @ T(r.uniform(-1, 1) * (w - pw - .04) / 2, y, .014) @ R('X', -(9 + 9 * i / n) + r.uniform(-1.2, 1.2)) @ R('Y', r.uniform(-.7, .7))
        tint(b, r.choice(('#EDE6D4', '#E6DCC2', '#F1ECDF', '#D9CDB0'))); b.box(-pw / 2, pw / 2, 0, .0024, 0, ph, finish('card'), k); b.color = None
        if i >= n - 4 or r.random() < .25:
            g = .032
            panel(b, k, -pw / 2, pw / 2, 0, ph, -.0012, finish('dome'), (0, 0, 1, 1))
            panel(b, k, -pw / 2 + g, pw / 2 - g, g * 1.15, ph - g, -.0004, print_paper('sleeve'),
                    _window(PICTURES['pictures'][a]['rect'], PICTURES['size'], (pw - 2 * g) / (ph - 2.15 * g)))
        y -= step


# --------------------------------------------------------------------------
# busts
# --------------------------------------------------------------------------
def head(P, nose=1.0, jaw=1.0, age=0.0, cheek=0.0):
    """Human head, one unit tall: face to -Y, chin at z -.50, crown at +.51, neck included."""
    d = ell(P, (0, .06, .14), (.345, .42, .37))
    d = join(d, ell(P, (0, -.10, -.16), (.255 * jaw, .27, .34)), .10)
    d = join(d, ell(P, (0, -.235, -.415), (.100 * jaw, .100, .080)), .09)
    d = join(d, cap(P, (0, .10, -.30), (0, .17, -.85), .165, .20), .06)
    for s in (-1, 1):
        if cheek: d = join(d, ell(P, (s * .125, -.185, -.245), (.085, .085 + .03 * cheek, .11)), .09)
        d = join(d, ell(P, (s * .160, -.205, -.090), (.080, .075, .062)), .09)
        d = join(d, cap(P, (s * .235 * jaw, .02, -.22), (s * .12 * jaw, -.19, -.385), .065), .09)
    d = join(d, cap(P, (-.125, -.318, .050), (.125, -.318, .050), .036), .05)
    for s in (-1, 1):
        d = cut(d, ell(P, (s * .122, -.375, -.018), (.074, .070, .044)), .035)
        d = join(d, ell(P, (s * .118, -.285, -.020), (.048, .046, .042)), .006)
        d = join(d, cap(P, (s * .065, -.322, .006), (s * .172, -.292, .000), .014), .012)
        if age: d = cut(d, cap(P, (s * .060, -.36, -.215), (s * .115, -.31, -.32), .022 * age), .020)
        d = cut(join(d, ell(P, (s * .335, .05, -.055), (.034, .074, .102)), .02), ell(P, (s * .372, .035, -.045), (.022, .042, .066)), .012)
    d = join(d, cap(P, (0, -.330, .030), (0, -.330 - .110 * nose, -.150), .024, .036), .035)
    d = join(d, ell(P, (0, -.335 - .112 * nose, -.158), (.040, .040, .034)), .02)
    for s in (-1, 1): d = join(d, ell(P, (s * .040, -.395, -.170), (.026, .036, .024)), .018)
    d = join(d, ell(P, (0, -.312, -.285), (.105, .062, .085)), .05)
    d = join(d, ell(P, (0, -.364, -.262), (.072, .024, .017)), .012)
    d = join(d, ell(P, (0, -.360, -.302), (.062, .026, .020)), .012)
    return cut(d, cap(P, (-.082, -.380, -.281), (.082, -.380, -.281), .007), .010)


def hair(P, lift=.045, line=.02, curl=.012, freq=28.0):
    """Hair over the skull, cut back to a hairline."""
    d = ell(P, (0, .085, .155), (.350 + lift, .425 + lift, .372 + lift)); d = np.maximum(d, -(1.16 * P[:, 1] + P[:, 2] + line) / 1.53)
    return d + curl * np.sin(P[:, 0] * freq + 6 * np.sin(P[:, 2] * 7 + P[:, 1] * 5)) * np.sin(P[:, 2] * freq * .7 + P[:, 1] * 9)


def chest(P, w=.44, z=-1.00, deep=.33):
    """Shoulders and breast, rounded off below as a bust is."""
    d = join(cap(P, (-w, .17, z - .02), (w, .17, z - .02), .225), ell(P, (0, .07, z - .28), (.50, deep, .46)), .18)
    d = join(d, cap(P, (0, .16, -.55), (0, .18, z), .185, .28), .18)
    return -join(-d, -ell(P, (0, .06, z + .10), (.80, .52, .58)), .05)


def _composer(P):
    """Eighteenth-century musician: side rolls, queue and lace at the throat."""
    d = join(head(P, 1.0, .97, 0, .5), hair(P, .060, .01, .012, 22), .012)
    for s in (-1, 1):
        for z in (-.04, -.17): d = join(d, cap(P, (s * .345, -.05, z), (s * .335, .22, z), .070), .02)
    d = join(d, cap(P, (0, .44, .05), (0, .46, -.72), .11, .06), .05); d = join(d, chest(P), .06)
    d = join(d, cap(P, (0, .09, -.66), (0, .10, -.74), .235, .25) + .010 * np.sin(P[:, 2] * 46), .03)
    d = join(d, ell(P, (0, -.215, -.92), (.115, .10, .20)) + .018 * np.sin(P[:, 2] * 34 + 2 * np.sin(P[:, 0] * 14)), .03)
    for s in (-1, 1):
        d = join(d, cap(P, (s * .20, -.12, -.78), (s * .13, -.30, -1.42), .070, .055), .03)
        d = join(d, cap(P, (s * .24, .04, -.70), (s * .20, .22, -.72), .070), .03)
    return d


def _maestro(P):
    """Stormy hair, high collar, broad brow."""
    h = hair(P, .115, .055, .0, 1) + .050 * shag(P, 11) + .014 * shag(P, 31, 1)
    d = join(head(P, .92, 1.06, .5, .3), h, .02)
    d = join(d, chest(P, .47), .06)
    d = join(d, cap(P, (0, .09, -.64), (0, .11, -.76), .235, .27), .03)
    d = join(d, ell(P, (0, -.20, -.80), (.12, .08, .10)) + .010 * np.sin(P[:, 0] * 40), .03)
    for s in (-1, 1):
        d = join(d, cap(P, (s * .22, -.10, -.70), (s * .10, -.31, -1.40), .095, .060), .025)
        d = join(d, cap(P, (s * .255, -.02, -.62), (s * .21, .24, -.60), .055, .060), .03)
    return d


def _poet(P):
    """Curls and an open shirt under a cloak."""
    d = join(head(P, .98, .92, 0, .3), hair(P, .075, .06, 0, 1) + .034 * shag(P, 17) + .010 * shag(P, 40, 2), .02); d = join(d, chest(P, .44), .06)
    for s in (-1, 1): d = join(d, moved(lambda Q: ell(Q, (0, 0, 0), (.15, .030, .115)), (s * .17, -.12, -.74), 1, s * 28, 22, s * 26)(P), .02)
    fold = np.maximum(chest(P, .47) - .045, P[:, 2] + .84 - .62 * P[:, 0]) + .020 * np.sin(P[:, 2] * 22 - P[:, 0] * 20 + 2 * np.sin(P[:, 0] * 5))
    return join(d, fold, .03)


def _philosopher(P):
    """Bearded ancient in a himation."""
    d = head(P, 1.08, 1.0, 1.0)
    d = join(d, np.maximum(hair(P, .060, -.02, 0, 1), P[:, 2] - .34) + .024 * shag(P, 20), .02)
    q = fuse([ell(P, (0, -.235, -.56), (.19, .14, .22))] + [cap(P, (s * .28, -.01, -.16), (s * .13, -.22, -.48), .062, .10) for s in (-1,
            1)] + [cap(P, (s * .150, -.305, -.31), (0, -.400, -.228), .022, .038) for s in (-1, 1)], .05)
    d = join(d, q + .024 * shag(P, 22) + .010 * shag(P, 48, 2), .02); d = join(d, chest(P, .46), .06)
    robe = np.maximum(chest(P, .49) - .050, P[:, 2] + .92 + .85 * P[:, 0]) + .026 * np.sin(P[:, 2] * 19 + P[:, 0] * 23 + 1.5 * np.sin(P[:, 0] * 4))
    return join(d, robe, .03)


def _goddess(P):
    """Classical head with a chignon and a braid round the crown."""
    d = join(head(P, .86, .88, 0, .8), hair(P, .050, .075, .016, 17), .012)
    d = join(d, ell(P, (0, .50, .10), (.19, .20, .18)) + .012 * shag(P, 24), .05)
    q = P - np.float32((0, .06, .40))
    y, z = q[:, 1] * .94 + q[:, 2] * .34, -q[:, 1] * .34 + q[:, 2] * .94
    d = join(d, np.hypot(np.hypot(q[:, 0], y * .86) - .285, z) - .040 + .014 * np.sin(np.arctan2(q[:, 0], y) * 26 + z * 40), .015)
    d = join(d, chest(P, .40, -1.0, .30), .06)
    robe = np.maximum(chest(P, .43, -1.0, .31) - .035, P[:, 2] + 1.08 - .45 * np.abs(P[:, 0]) ** 1.3 * 1.6) + .018 * np.sin(P[:,
            0] * 26 + 3 * np.sin(P[:, 2] * 5))
    return join(d, robe, .03)


def _general(P):
    """Officer with whiskers, stiff collar and epaulettes."""
    d = join(head(P, 1.08, 1.02, .5), hair(P, .040, .02, .010, 30), .015)
    d = join(d, fuse([cap(P, (s * .125, -.330, -.285), (0, -.398, -.232), .016, .030) for s in (-1, 1)] + [cap(P, (s * .31, -.06, -.06),
            (s * .24, -.13, -.36), .045, .060) for s in (-1, 1)], .02) + .008 * shag(P, 40), .02)
    d = join(d, chest(P, .47), .06); d = join(d, drum(P, (0, .115, -.68), .245, .13, .03), .02)
    for s in (-1, 1):
        d = join(d, ell(P, (s * .50, .16, -.80), (.20, .17, .045)), .015)
        d = join(d, fuse([cap(P, (s * .50 + .15 * math.cos(a), .16 + .14 * math.sin(a), -.82), (s * .52 + .17 * math.cos(a), .16 + .16 * math.sin(a),
                -.98), .022) for a in np.linspace(math.pi, 2 * math.pi, 7)], .006), .01)
    sash = np.maximum(np.abs(chest(P, .47) - .010) - .014, np.abs(P[:, 0] * .8 + P[:, 2] * .6 + .74) - .075); d = join(d, sash, .01)
    for i in range(4): d = join(d, ell(P, (.02, -.27 - .015 * i, -.92 - .11 * i), (.026, .030, .026)), .005)
    return join(d, ell(P, (.20, -.24, -1.10), (.060, .030, .060)), .006)


BUSTS = dict(composer=_composer, maestro=_maestro, poet=_poet, philosopher=_philosopher, goddess=_goddess, general=_general)


def bust(b, m, kind='composer', h=.28, mat='plaster', turn=0.0, tris=9000):
    """Portrait bust on a turned socle. kind: one of BUSTS; mat: a finish name or a material."""
    u = h / 2.36
    k = m @ R('Z', turn)
    model(b, k @ T(0, 0, 1.76 * u), ('bust', kind, tris), [('bust', BUSTS[kind], (-.80, -.62, -1.56), (.80, .72, .70), .034 if tris <= 3000 else .020,
            tris, mat, None)], u)
    prof = [(.30, 0), (.30, .045), (.285, .060), (.265, .075), (.27, .085), (.215, .11), (.155, .16), (.130, .215), (.135, .265), (.165, .30),
            (.185, .312), (.185, .335), (.15, .345)]
    b.lathe([(q * u, z * u) for q, z in prof], finish(mat), k @ T(0, .05 * u, 0), seg=28)


# --------------------------------------------------------------------------
# standing figures and animals
# --------------------------------------------------------------------------
def _at(k, *q):
    """Head for a figure of unit height, turned by q = (yaw, pitch)."""
    return moved(k, (0, -.004, .932), .128, *q)


def _limbs(P, arms, legs=()):
    """Smoothly jointed arms and legs: chains of (x, y, z, radius)."""
    return fuse([fuse([cap(P, p[:3], q[:3], p[3], q[3]) for p, q in zip(c, c[1:])], .018) for c in list(arms) + list(legs)], .012)


TRUNK = lambda P: fuse([ell(P, (0, .002, .725), (.098, .066, .105)), ell(P, (0, .004, .60), (.068, .050, .085)),
        ell(P, (0, .008, .525), (.088, .066, .070)), cap(P, (-.088, .006, .792), (.088, .006, .792), .036),
        cap(P, (0, .012, .80), (0, .010, .86), .026)], .045)


def _gown(P, hem=.155, folds=11, sway=.0):
    """Dress falling in folds from the breast to the ground."""
    z = np.clip(P[:, 2], 0, .7); t = 1 - z / .62; x, y = P[:, 0] - sway * t, P[:, 1] - .006; a = np.arctan2(x, y); q = np.hypot(x, y * 1.12)
    rad = .066 + (hem - .066) * np.clip(t, 0, 1) ** 1.35 + .013 * np.clip(t, 0, 1) * np.sin(a * folds + 2.2 * np.sin(a * 2) + 5 * z)
    return np.maximum((q - rad) * .72, np.maximum(-P[:, 2] + .012, P[:, 2] - .66))


def _lampbearer(P):
    """Woman in classical dress lifting a lamp."""
    d = join(TRUNK(P), _gown(P), .03)
    d = join(d, _limbs(P, [((.105, .008, .785, .030), (.150, -.015, .885, .025), (.120, -.050, 1.010, .018)),
            ((-.108, .008, .785, .030), (-.150, .010, .645, .024), (-.105, -.060, .560, .018))]), .018)
    d = join(d, join(_at(lambda Q: join(head(Q, .86, .88, 0, .8), hair(Q, .075, .075, .014, 17), .012), 14, -4)(P),
            ell(P, (.010, .066, .952), (.026, .028, .026)), .01), .012)
    d = join(d, np.maximum(ell(P, (0, -.002, .70), (.112, .082, .125)), P[:, 2] - .795) + .006 * np.sin(P[:, 0] * 130 + 60 * P[:, 2]), .012)
    d = join(d, fuse([ell(P, (.118, -.060, 1.045), (.036, .046, .020)), cap(P, (.118, -.10, 1.055), (.118, -.115, 1.062), .012),
            drum(P, (.118, -.056, 1.070), .012, .012, .004)], .008), .008)
    return join(d, drum(P, (0, 0, .010), .165, .012, .006), .01)


def _walker(P):
    """Gentleman out in the weather: tall hat, long coat, cane."""
    coat = lambda Q: np.maximum(cap(Q, (0, .012, .60), (.012, .030, .24), .086, .135) + .006 * np.sin(np.arctan2(Q[:, 0], Q[:, 1]) * 9 + 14 * Q[:,
            2]), .235 - Q[:, 2])
    d = join(join(TRUNK(P) - .012, coat(P), .03), _limbs(P, [((.118, .010, .785, .036), (.158, .002, .640, .030), (.150, -.085, .530, .024)),
            ((-.118, .010, .785, .036), (-.160, .012, .640, .030), (-.148, -.040, .510, .024))],
            [((-.045, .0, .30, .045), (-.050, -.012, .045, .034)), ((.050, .035, .30, .045), (.058, .045, .050, .034))]), .014)
    d = join(d, fuse([ell(P, (-.052, -.040, .026), (.030, .060, .024)), ell(P, (.062, .020, .026), (.030, .060, .024))], .01), .012)
    d = join(d, _at(lambda Q: fuse([head(Q, 1.12, .95, .8), hair(Q, .05, .0, .012, 30), join(drum(Q, (0, .09, .62), .345, .34, .03),
            drum(Q, (0, .08, .300), .54, .022, .02), .04)], .012), -16, -2)(P), .012)
    for s in (-1, 1): d = join(d, cap(P, (s * .058, -.052, .810), (s * .020, -.082, .640), .022, .014), .012)
    d = join(d, cap(P, (0, .014, .83), (0, .010, .852), .046), .015)
    d = join(d, cap(P, (.150, -.090, .545), (.185, -.115, .030), .0075), .004)
    return join(d, block(P, (0, 0, .011), (.145, .125, .013), .008), .01)


def _dancer(P):
    """Nineteen-twenties dancer on one toe."""
    d = join(TRUNK(P), _limbs(P, [((.100, .004, .790, .028), (.215, -.010, .840, .021), (.310, -.035, .930, .014)),
            ((-.100, .004, .790, .028), (-.215, .010, .770, .021), (-.315, .000, .845, .014))],
            [((-.030, .004, .50, .054), (-.018, -.006, .27, .034), (-.004, .010, .070, .020), (-.004, -.015, .022, .014)),
            ((.045, .004, .50, .054), (.175, -.050, .470, .036), (.225, .040, .300, .021), (.245, .055, .235, .013))]), .02)
    return join(d, _at(lambda Q: head(Q, .86, .86, 0, .8), 22, -14)(P), .012)


def _dancer_dress(P):
    skirt = np.maximum(np.abs(np.hypot(P[:, 0] - .01, P[:, 1]) - (.075 + .55 * np.clip(.56 - P[:, 2], 0, .3)) - .010 * np.sin(np.arctan2(P[:, 0],
            P[:, 1]) * 13)) - .009, np.abs(P[:, 2] - .485) - .075) * .8
    d = join(np.maximum(TRUNK(P) - .006, np.maximum(P[:, 2] - .765, .50 - P[:, 2])), skirt, .012)
    return np.minimum(d, _at(lambda Q: join(hair(Q, .055, .09, .006, 40), drum(Q, (0, .05, .22), .40, .035, .02), .01), 22, -14)(P))


FIGURES = dict(lampbearer=(_lampbearer, 1.09), walker=(_walker, 1.06))


def figure(b, m, kind='lampbearer', h=.30, mat='bronze', turn=0.0, tris=7000):
    """Standing statuette in one material: 'lampbearer', 'walker', or the two-part 'dancer' in ivory and bronze on onyx."""
    k = m @ R('Z', turn)
    if kind == 'dancer':
        u = h / 1.16
        b.lathe([(.12 * u, 0), (.12 * u, .02 * u), (.075 * u, .035 * u), (.062 * u, .13 * u), (.085 * u, .145 * u), (.085 * u, .16 * u)],
                M.plain('#1F3A2E', .12, name='Green onyx', var=.5), k, seg=8, smooth=False)
        model(b, k @ T(0, 0, .16 * u), 'dancer', [('body', _dancer, (-.36, -.12, -.01), (.36, .12, 1.02), .0075, tris * .6, 'ivory', None),
                ('dress', _dancer_dress, (-.24, -.22, .38), (.24, .22, 1.02), .0062, tris, mat, None)], u)
        return
    fn, top = FIGURES[kind]; model(b, k, ('figure', kind, tris), [(kind, fn, (-.24, -.20, -.02), (.24, .20, 1.16), .0080, tris, mat, None)], h / top)


def officer(b, m, h=.34, coat='#24407E', turn=0.0):
    """Painted china officer leaning by a white pedestal, as made in Staffordshire."""
    legs = lambda P: _limbs(P, [], [((-.042, .0, .52, .056), (-.050, -.014, .30, .038), (-.050, .0, .24, .036)),
            ((.048, .0, .52, .056), (.060, -.006, .30, .038), (.062, .008, .24, .036))])
    boots = lambda P: fuse([cap(P, (-.050, .0, .262), (-.050, .006, .060), .040, .030), ell(P, (-.054, -.036, .040), (.028, .062, .022)),
            cap(P, (.062, .008, .262), (.064, .014, .060), .040, .030), ell(P, (.072, -.024, .040), (.028, .062, .022))], .012)
    body = lambda P: fuse([np.maximum(TRUNK(P) - .010, .50 - P[:, 2]),
            _limbs(P, [((.112, .010, .785, .036), (.165, .012, .650, .030), (.075, -.075, .605, .024)),
            ((-.112, .010, .785, .036), (-.172, .000, .660, .030), (-.165, -.030, .545, .024))]),
            np.maximum(cap(P, (0, .045, .56), (.0, .055, .30), .085, .095), -P[:, 1] + .018)], .016)
    trim = lambda P: np.min([np.maximum(np.abs(TRUNK(P) - .012) - .005, np.abs(P[:, 0] * .72 + P[:, 2] * .69 - .505) - .016),
            ell(P, (-.118, .008, .822), (.040, .034, .012)), ell(P, (.118, .008, .822), (.040, .034, .012)),
            drum(P, (0, .010, .846), .038, .016, .006)], 0)
    face = lambda P: join(_at(lambda Q: head(Q, 1.0, 1.0, .3, .4), -12, 0)(P),
            fuse([ell(P, (.068, -.084, .600), (.022, .018, .018)), ell(P, (-.163, -.036, .520), (.020, .020, .024))], .01), .004)
    locks = lambda P: _at(lambda Q: np.minimum(hair(Q, .05, .02, .012, 30),
            fuse([cap(Q, (s * .125, -.335, -.285), (0, -.40, -.232), .018, .030) for s in (-1, 1)], .01)), -12, 0)(P)
    stand_ = lambda P: fuse([block(P, (.0, .02, .012), (.175, .115, .016), .012), ell(P, (.0, .03, .03), (.16, .10, .030)),
            block(P, (-.150, .035, .25), (.045, .045, .235), .008), block(P, (-.150, .035, .490), (.058, .058, .016), .006),
            block(P, (-.150, .035, .060), (.058, .058, .022), .006)], .01)
    B = ((-.24, -.18, -.01), (.24, .18, .90))
    model(b, m @ R('Z', turn), 'officer', [('legs', legs, *B, .009, 900, 'china', '#F1EFE6'), ('boots', boots, *B, .008, 1100, 'china', '#17151A'),
            (f'coat {coat}', body, *B, .008, 2400, 'china', coat), ('trim', trim, *B, .006, 1200, 'china', '#D9B25A'),
            ('face', face, (-.20, -.14, .49), (.12, .10, 1.02), .006, 2200, 'china', '#F0CDB4'),
            ('locks', locks, (-.08, -.09, .84), (.08, .09, 1.02), .006, 900, 'china', '#2A1C14'),
            ('stand', stand_, *B, .010, 1200, 'china', '#F4F2EA')], h)


def _horse(P, pose=0):
    """Horse in profile, head to -X, withers near 1.5. pose 1 stretches the legs out for rockers."""
    d = join(ell(P, (0, 0, 1.22), (.60, .235, .265)), ell(P, (-.40, 0, 1.21), (.31, .24, .32)), .14)
    d = join(d, ell(P, (.46, 0, 1.27), (.35, .255, .30)), .14)
    d = join(d, cap(P, (-.56, 0, 1.36), (-.94, 0, 1.86), .225, .110), .14)
    d = join(d, cap(P, (-.97, 0, 1.91), (-1.30, 0, 1.55), .112, .058), .06)
    d = join(d, ell(P, (-1.04, 0, 1.78), (.125, .066, .115)), .05)
    d = join(d, ell(P, (-1.295, 0, 1.555), (.062, .050, .058)), .03)
    d = cut(d, cap(P, (-1.36, -.05, 1.51), (-1.24, -.05, 1.50), .006), .01)
    for s in (-1, 1):
        y = s * .125
        d = join(d, cap(P, (-.955, s * .045, 1.98), (-.955, s * .058, 2.12), .036, .008), .02)
        d = cut(d, ell(P, (-1.085, s * .098, 1.835), (.030, .018, .022)), .01)
        f = 0 if s < 0 else .13
        fore, hind = ([(-.47 - f, 1.10, .100), (-.49 - f, .62, .055), (-.485 - f, .56, .042), (-.485 - f, .17, .033), (-.53 - f, .06, .046)],
                [(.56 + f, 1.12, .175), (.55 + f, .80, .095), (.735 + f, .54, .052), (.68 + f, .17, .036),
                (.635 + f, .06, .046)]) if not pose else ([(-.44, 1.08, .110), (-.74, .84, .062), (-.94, .56, .042), (-1.02, .42, .046)],
                [(.54, 1.10, .180), (.62, .80, .100), (.92, .60, .050), (1.00, .42, .048)])
        for c, k in ((fore, .05), (hind, .06)):
            d = join(d, fuse([cap(P, (p[0], y, p[1]), (q[0], y, q[1]), p[2], q[2]) for p, q in zip(c, c[1:])], .03), k)
    return d


def _mane(P):
    return join(cap(P, (-.60, 0, 1.66), (-.90, 0, 2.02), .062, .050), cap(P, (-.95, 0, 2.05), (-1.05, 0, 1.93), .036, .02), .02) + .016 * shag(P, 34)


def _tail(P):
    return join(cap(P, (.78, .02, 1.42), (.92, .02, 1.20), .050, .070), cap(P, (.92, .02, 1.20), (.96, .02, .62), .080, .030),
            .05) + .012 * np.sin(P[:, 0] * 55 + P[:, 2] * 5)


def horse(b, m, h=.26, mat='bronze', tris=6500):
    """Standing horse on a plinth, facing left."""
    u = h / 2.24
    whole = lambda P: join(join(join(_horse(P), _mane(P), .02), _tail(P), .02),
            fuse([ell(P, (x + f, s * .125, .035), (.070, .056, .050)) for s, f in ((-1, 0), (1, .13)) for x, f in ((-.545, -f), (.62, f))], .005),
            .02)
    model(b, m @ T(0, 0, .10 * u), 'horse', [('horse', whole, (-1.42, -.34, -.03), (1.10, .34, 2.16), .034, tris, mat, None)], u)
    b.bevel_box(-1.02 * u, 1.10 * u, -.34 * u, .34 * u, 0, .11 * u, finish(mat), .012 * u, m)


def rocking_horse(b, m, h=.62):
    """Dapple-grey nursery horse on bow rockers, facing left."""
    u = h / 2.30; k = m @ T(0, 0, .16 * u); g = '#C9C8C0'
    model(b, k, 'rocking horse', [('horse', lambda P: _horse(P, 1), (-1.42, -.34, .30), (1.12, .34, 2.16), .036, 5200, 'toy', g),
            ('mane', _mane, (-1.12, -.12, 1.5), (-.5, .12, 2.14), .030, 1200, 'felt', '#E9E4D4'),
            ('tail', _tail, (.7, -.12, .5), (1.1, .16, 1.52), .030, 900, 'felt', '#E9E4D4')], u)
    for s in (-1, 1): tint(b, '#15110F'); b.sphere((-1.085 * u, s * .096 * u, 1.835 * u), .024 * u, finish('china'), k, seg=8, rings=6)
    r = rng('dapples')
    tint(b, '#7A7A74')
    for _ in range(46):                                                            # dapples, laid on the flank
        x, z = r.uniform(-.55, .68), r.uniform(1.10, 1.44)
        y = .245 * math.sqrt(max(0, 1 - ((z - 1.24) / .33) ** 2))
        s = r.choice((-1, 1))
        b.lathe([(r.uniform(.022, .042) * u, 0), (0, .003 * u)], finish('toy'), k @ T(x * u, s * y * u, z * u) @ R('X',
                s * -90 + (z - 1.24) * 120 * s), seg=7, cap=False)
    tint(b, '#8E1F22')
    b.sphere((0, 0, 1.455 * u), .20 * u, finish('leather'), k, seg=16, rings=8, squash=(1.15, 1.05, .42))
    tint(b, '#4A2412')
    b.tube([(.30 * u * math.cos(a), .255 * u * math.sin(a), (1.23 + .01 * math.cos(a)) * u) for a in [i * math.pi / 12 for i in range(24)]], .012 * u,
            finish('leather'), k @ T(.03 * u, 0, 0) @ R('Y', 90) @ T(-1.23 * u, 0, -1.23 * u), seg=5, closed=True)
    tint(b, '#5A1418')
    b.tube([(-1.24 * u, -.07 * u, 1.62 * u), (-.98 * u, -.165 * u, 1.56 * u), (-.66 * u, -.235 * u, 1.52 * u), (-.40 * u, -.235 * u, 1.53 * u),
            (-.10 * u, -.10 * u, 1.58 * u)], .010 * u, finish('leather'), k, seg=5)
    b.tube([(-1.20 * u, .064 * math.cos(a) * u, (1.66 + .064 * math.sin(a)) * u) for a in [i * math.pi / 6 for i in range(12)]], .010 * u,
            finish('leather'), k, seg=5, closed=True)
    for s in (-1, 1):
        tint(b, '#2E5A4A')
        y = s * .155 * u
        p = [(1.42 * u * math.sin(a), .47 * u - .40 * u * math.cos(a * 1.35)) for a in [-.98 + i * .098 for i in range(21)]]
        q = [(x, z + .085 * u) for x, z in p]
        b.add([(x, y - .035 * u, z) for x, z in p + q] + [(x, y + .035 * u, z) for x, z in p + q],
                [(i, i + 1, 22 + i, 21 + i) for i in range(20)] + [(43 + i, 42 + i, 63 + i, 64 + i) for i in range(20)] + [(21 + i, 22 + i, 64 + i,
                63 + i) for i in range(20)] + [(i + 1, i, 42 + i, 43 + i) for i in range(20)], finish('toy'), m)
    for x in (-1.02, -.35, .35, 1.02):
        b.bevel_box((x - .06) * u, (x + .06) * u, -.20 * u, .20 * u, (.20 + .25 * x * x) * u, (.245 + .25 * x * x) * u, finish('toy'), .008 * u, m)
    b.color = None


def _buddha(P):
    """Seated figure, hands folded in the lap, on a lotus."""
    leg = fuse([cap(P, (s * .14, .02, .30), (s * .45, -.10, .27), .140, .125) for s in (-1, 1)] + [cap(P, (.45, -.10, .26), (-.14, -.35, .245), .112,
            .078), cap(P, (-.45, -.10, .26), (.14, -.32, .305), .112, .078)], .08)
    body = fuse([ell(P, (0, .06, .42), (.27, .20, .22)), ell(P, (0, .045, .66), (.255, .180, .23)), ell(P, (0, .050, .86), (.345, .150, .115)),
            cap(P, (0, .06, .92), (0, .045, 1.08), .085)], .10)
    d = join(leg, body, .09)
    arms = [fuse([cap(P, (s * .325, .055, .85), (s * .385, .015, .60), .100, .084), cap(P, (s * .385, .015, .60), (s * .10, -.265, .400), .084,
            .054)], .05) for s in (-1, 1)]
    d = join(d, fuse(arms + [ell(P, (0, -.285, .400), (.135, .080, .046))], .035), .04)
    skull = lambda Q: fuse([head(Q, .82, .98, 0, 1.0), ell(Q, (0, .12, .44), (.19, .20, .15))] + [cap(Q, (s * .345, .05, -.10), (s * .335, .03, -.30),
            .040, .034) for s in (-1, 1)], .03)
    d = join(d, moved(skull, (0, .035, 1.245), .350, 0, -9)(P), .02)
    curls = moved(lambda Q: np.maximum(np.minimum(ell(Q, (0, .085, .155), (.365, .44, .388)), ell(Q, (0, .12, .45), (.205, .215, .165))),
            -(1.16 * Q[:, 1] + Q[:, 2] - .02) / 1.53) - .010 * np.abs(np.sin(Q[:, 0] * 40) * np.sin(Q[:, 2] * 40 + Q[:, 1] * 30)), (0, .035, 1.245),
            .350, 0, -9)(P)
    d = join(d, curls, .008)
    # robe over the left shoulder, pleats running down to the lap
    fold = .006 * np.sin((P[:, 2] - .75 * P[:, 0]) * 58) * smooth_step(P[:, 2], .36, .50)
    robe = np.maximum(join(body, leg, .09) - .020 - fold, P[:, 2] - .56 - 1.05 * (P[:, 0] + .04))
    d = join(d, robe, .012)
    a = np.arctan2(P[:, 0], P[:, 1])
    q = np.hypot(P[:, 0], P[:, 1] * 1.18)
    for z, rad, ph in ((.120, .575, 0), (.050, .605, math.pi / 14)):
        c = np.abs(np.cos(a * 7 + ph)) ** .6
        d = join(d, np.hypot(np.maximum(q - rad * (.86 + .10 * c), 0), (P[:, 2] - z) * .8) - .040 * c - .006, .010)
    return join(d, drum(P, (0, .0, .115), .51, .070, .03), .02)


def buddha(b, m, h=.24, mat='gilt', tris=8000):
    """Seated Buddha on a lotus base."""
    model(b, m, 'buddha', [('buddha', _buddha, (-.72, -.62, -.02), (.72, .62, 1.52), .020, tris, mat, None)], h / 1.46)


def teddy_bear(b, m, h=.30, fur='#A07A48', turn=0.0):
    """Old jointed mohair bear, sitting."""
    body = lambda P: (fuse([ell(P, (0, .02, .36), (.235, .20, .29)), ell(P, (0, .0, .80), (.225, .205, .200)),
            ell(P, (0, -.185, .755), (.095, .110, .080))] + [ell(P, (s * .185, .02, .975), (.080, .040, .078)) for s in (-1, 1)] + [cap(P,
            (s * .215, -.02, .54), (s * .345, -.15, .27), .083, .066) for s in (-1,
            1)] + [fuse([cap(P, (s * .150, -.03, .13), (s * .235, -.41, .115), .115, .082), ell(P, (s * .24, -.47, .165), (.080, .055, .115))],
            .04) for s in (-1, 1)], .035) + .010 * shag(P, 60) + .006 * shag(P, 130, 2)) * .85
    k = m @ R('Z', turn)
    model(b, k, f'bear {fur}', [('bear', body, (-.46, -.58, -.02), (.46, .28, 1.10), .017, 6500, 'felt', fur)], h / 1.06)
    u = h / 1.06
    fl = finish('felt')
    tint(b, '#D9C49A')
    for s in (-1, 1):
        b.sphere((s * .24 * u, -.518 * u, .165 * u), .070 * u, fl, k, seg=14, rings=8, squash=(.92, .20, 1.25))
        b.sphere((s * .352 * u, -.192 * u, .235 * u), .046 * u, fl, k, seg=12, rings=6, squash=(1, .6, 1.1))
    tint(b, '#120D0A')
    for s in (-1, 1): b.sphere((s * .078 * u, -.186 * u, .855 * u), .021 * u, finish('china'), k, seg=12, rings=8)
    b.sphere((0, -.292 * u, .790 * u), .032 * u, fl, k, seg=12, rings=6, squash=(1.25, .6, .8))
    b.tube([(0, -.300 * u, .770 * u), (0, -.296 * u, .735 * u)], .005 * u, fl, k, seg=5)
    b.tube([(-.045 * u, -.284 * u, .715 * u), (0, -.298 * u, .735 * u), (.045 * u, -.284 * u, .715 * u)], .005 * u, fl, k, seg=5)
    tint(b, '#7A1A24')
    [b.sphere((s * .055 * u, -.205 * u, .60 * u), .05 * u, finish('velvet'), k, seg=10, rings=6, squash=(1.15, .45, .72)) for s in (-1, 1)]
    b.sphere((0, -.215 * u, .60 * u), .020 * u, finish('velvet'), k, seg=8, rings=6)
    b.color = None


# --------------------------------------------------------------------------
# pictures
# --------------------------------------------------------------------------
def _rings(b, m, w, h, prof, mat, bulge=None, n=1):
    """Mitred moulding: profile points (inset from the outer edge, height off the wall) swept round w x h.
    bulge(t) lets the outer edge swell; n points are then spent on each side."""
    v = []; N = 4 * n; deep = max(o for o, _ in prof) or 1.0
    for o, y in prof:
        a, c, e, g = -w / 2 + o, w / 2 - o, o, h - o
        side = [((a, e), (c, e), (0, -1)), ((c, e), (c, g), (1, 0)), ((c, g), (a, g), (0, 1)), ((a, g), (a, e), (-1, 0))]
        for p, q, out in side:
            for i in range(n):
                t = i / n
                k = bulge(t) * (1 - o / deep) if bulge else 0
                v.append((p[0] + (q[0] - p[0]) * t + out[0] * k, -y, p[1] + (q[1] - p[1]) * t + out[1] * k))
    b.add(v, [(j * N + i, j * N + (i + 1) % N, (j + 1) * N + (i + 1) % N, (j + 1) * N + i) for j in range(len(prof) - 1) for i in range(N)], mat, m,
            smooth=n > 1)


def _beading(b, m, w, h, o, y, pitch, mat):
    """Run of pearls round a frame, cheap little pyramids."""
    v, f = [], []; x0, x1, z0, z1 = -w / 2 + o, w / 2 - o, o, h - o
    for p, q in (((x0, z0), (x1, z0)), ((x1, z0), (x1, z1)), ((x1, z1), (x0, z1)), ((x0, z1), (x0, z0))):
        n = max(2, int(math.hypot(q[0] - p[0], q[1] - p[1]) / pitch)); s = pitch * .42
        for i in range(n):
            t = (i + .5) / n
            x, z = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
            k = len(v)
            v += [(x - s, -y, z), (x, -y, z - s), (x + s, -y, z), (x, -y, z + s), (x, -y - s, z)]
            f += [(k, k + 1, k + 4), (k + 1, k + 2, k + 4), (k + 2, k + 3, k + 4), (k + 3, k, k + 4)]
    b.add(v, f, mat, m)


def _acanthus(b, m, s, mat, lobes=7, spread=150):
    """Carved leaf fan in the plane of a frame, pointing up (+Z) and raised towards the street."""
    v, f = [], []
    for i in range(lobes):
        a = math.radians((i / (lobes - 1) - .5) * spread)
        L_ = s * (1 - .30 * abs(i / (lobes - 1) - .5) * 2)
        c, d = math.sin(a), math.cos(a)
        k = len(v)
        wd = s * .17
        y = -.004 - .10 * s * (1 - abs(i / (lobes - 1) - .5))
        v += [(0, y * .5, 0), (c * L_ * .55 - d * wd, y * .3, d * L_ * .55 + c * wd), (c * L_, y * .5, d * L_),
                (c * L_ * .55 + d * wd, y * .3, d * L_ * .55 - c * wd), (c * L_ * .55, y - .16 * s, d * L_ * .55)]
        f += [(k + 1, k, k + 4), (k, k + 3, k + 4), (k + 3, k + 2, k + 4), (k + 2, k + 1, k + 4)]
    b.add(v, f, mat, m); b.sphere((0, -.10 * s, .02 * s), .16 * s, mat, m, seg=8, rings=5)


FRAMES = dict(                                                                    # width of the moulding and its section (across 0..1, height 0..1)
    black=(.024, .020, [(0, 0), (0, .75), (.10, .92), (.34, 1.0), (.58, .86), (.70, .55), (.80, .55), (.84, .70)], 'ebony'),
    oak=(.050, .024, [(0, 0), (0, .80), (.05, .92), (.62, .92), (.68, .70), (.90, .55)], 'oak'),
    gilt=(.062, .040, [(0, 0), (0, .55), (.05, .72), (.13, .80), (.20, .78), (.26, .92), (.36, 1.0), (.46, .92), (.56, .62), (.68, .46), (.78, .44),
    (.82, .56), (.88, .56)], 'giltwood'),
    swept=(.085, .055, [(0, 0), (0, .40), (.06, .62), (.16, .78), (.26, .94), (.36, 1.0), (.46, .90), (.60, .52), (.74, .38), (.80, .46), (.86, .48)],
    'giltwood'),
)


def framed(b, m, art_index, w, h=None, style='gilt', mount=None, stand=None, lean=11):
    """Framed picture; w and h are the outer size of the frame, h follows the picture when omitted.

    style: 'gilt', 'black', 'oak' or 'swept'. Works on paper get a card mount
    (mount is its width in metres, 0 for none) and lie under glass; oils are
    varnished and framed close. stand: None hangs flat on a wall at y = 0,
    'easel' sets it on a small wooden easel, 'lean' tips it back on its foot.
    Returns (width, height, depth).
    """
    p = PICTURES['pictures'][art_index]
    oil = p['kind'] == 'oil'
    ar = picture_aspect(art_index)
    fw, deep, prof, mat = FRAMES[style]
    k_ = min(1.25, max(.45, w / .55))
    fw, deep = fw * k_, deep * k_
    mt = finish(mat)
    if mount is None: mount = 0 if oil else .13 * min(w - 2 * fw, (h or w) - 2 * fw)
    if h is None: h = (w - 2 * fw - 2 * mount) / ar + 2 * fw + 2.2 * mount
    k = m
    if stand: k = m @ T(0, 0, .045 if stand == 'easel' else 0) @ R('X', -lean)
    swell = (lambda t: fw * .42 * (math.exp(-((t - .5) / .10) ** 2) + math.exp(-(t / .09) ** 2) + math.exp(-((1 - t) / .09) ** 2))) if style == 'swept' else None
    _rings(b, k, w, h, [(o * fw, y * deep) for o, y in prof], mt, swell, 26 if swell else 1)
    s0 = prof[-1][0] * fw
    inner = fw
    y0 = prof[-1][1] * deep
    _rings(b, k, w, h, [(s0, y0), (inner, y0 * .55), (inner, .003)], finish('giltwood') if style != 'oak' else M.gold())      # gilt sight edge
    if style in ('gilt', 'swept'): _beading(b, k, w, h, fw * .73, deep * (.45 if style == 'gilt' else .39), .0105 * k_, mt)
    if style == 'swept':
        for x, z, a in ((-1, 0, -135), (1, 0, 135), (1, 1, 45), (-1, 1, -45)):
            _acanthus(b, k @ T(x * (w / 2 - fw * .42), -deep * .75, h * z + fw * (.42 if z == 0 else -.42)) @ R('Y', a), fw * .92, mt, 7, 190)
        for x, z, a in ((0, 0, 180), (1, .5, 90), (0, 1, 0), (-1, .5, -90)):
            _acanthus(b, k @ T(x * (w / 2 - fw * .40), -deep * .75, h * z + (fw * .40 if z == 0 else -fw * .40 if z == 1 else 0)) @ R('Y', a),
                    fw * .70, mt, 7, 160)
    b.quad((-w / 2 + .004, -.001, .004), (-w / 2 + .004, -.001, h - .004), (w / 2 - .004, -.001, h - .004), (w / 2 - .004, -.001, .004),
            finish('darkoak'), k)
    x, z0, z1 = w / 2 - inner, inner, h - inner; y = -.0035
    if mount:
        tint(b, '#EFE8D6')
        a, c = x - mount, z0 + mount * 1.12
        d = z1 - mount
        q = [(-x, y, z0), (x, y, z0), (x, y, z1), (-x, y, z1), (-a, y, c), (a, y, c), (a, y, d), (-a, y, d)]
        b.add(q, [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)], finish('cardglass'), k)
        tint(b, '#FFFDF6')
        g = .0022
        b.add([q[i + 4] for i in range(4)] + [(sx * (a - g), y + .0018, sz) for sx, sz in ((-1, c + g), (1, c + g), (1, d - g), (-1, d - g))],
                [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)], finish('cardglass'), k)
        if style != 'black':                                                      # wash line of a French mount
            tint(b, '#A98A4A')
            e = mount * .22
            _rings(b, k @ T(0, 0, c - e), 2 * (a + e), d - c + 2 * e, [(0, .0038), (.0012, .0038)], finish('cardglass'))
        b.color = None; x, z0, z1, y = a - g, c + g, d - g, y + .0018
    panel(b, k, -x, x, z0, z1, y, print_paper('oil' if oil else 'glazed'), _window(p['rect'], PICTURES['size'], 2 * x / (z1 - z0), 2))
    if stand == 'easel': easel(b, m, w, h * math.cos(math.radians(lean)), lean)
    return w, h, deep


def easel(b, m, w=.35, h=.45, lean=11):
    """Small table easel for a picture of the given size."""
    wd = finish('mahogany'); t = math.tan(math.radians(lean)); top = min(h * .92, h - .02) + .05
    for s in (-1, 1): b.tube([(s * w * .36, .010, 0), (s * .012, top * t + .012, top)], .0065, wd, m, seg=6)
    b.tube([(0, top * t + .016, top - .03), (0, top * t + .14 + h * .22, 0)], .0065, wd, m, seg=6)
    b.bevel_box(-w * .36, w * .36, -.050, .004, .036, .046, wd, .002, m)
    b.bevel_box(-w * .36, w * .36, -.050, -.044, .044, .054, wd, .001, m)
    b.sphere((0, top * t + .012, top + .006), .009, wd, m, seg=8, rings=6)


def miniature(b, m, index, h=.12, style='black', ring=True):
    """Oval miniature or silhouette: 'black' lacquer panel frame with a brass bezel and hanger, 'gilt' plain oval, or 'stand' on a strut."""
    a, c = h * (.27 if style == 'black' else .40), h * (.34 if style == 'black' else .50)
    z = h * .5
    br = finish('brass')
    n = 28
    W = bit(f'miniature_{index % 16}', None, 3)
    if style == 'black':
        w = h * .86; b.bevel_box(-w / 2, w / 2, -.012, 0, 0, h, finish('ebony'), .0025, m); y = -.0125
        if ring:
            b.tube([(.010 * math.cos(t), -.006, h + .010 + .010 * math.sin(t)) for t in [i * math.pi / 6 for i in range(12)]], .0016, br, m, seg=5,
                    closed=True)
            b.sphere((0, -.006, h + .001), .005, br, m, seg=8, rings=5)
    else:
        a, c, y = a * .89, c * .89, -.006
        b.lathe([(1.0, 0), (1.0, .7), (.0, .7)], finish('ebony'), m @ T(0, 0, z) @ R('X', 90) @ S(a, c, .008), seg=n)
    k = m @ T(0, y, z) @ R('X', 90)
    ov = lambda q, up: [(q * a * math.cos(2 * math.pi * i / n), q * c * math.sin(2 * math.pi * i / n), up) for i in range(n)]
    v = ov(1.12, 0) + ov(1.10, .0030) + ov(1.02, .0045) + ov(.97, .0022)
    b.add(v, [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(3) for i in range(n)],
            br if style != 'gilt' else finish('giltwood'), k, True)
    f = ov(.985, .0020)
    b.add(f, [tuple(range(n))], bits('glass'), k, uvs=[[(W[0] + (W[2] - W[0]) * (.5 + p[0] / a * .495),
            W[1] + (W[3] - W[1]) * (.5 + p[1] / c * .495)) for p in f]])
    if style == 'stand': b.tube([(0, .006, h * .7), (0, h * .42, .002)], .0018, br, m, seg=5)


def framed_bit(b, m, name, w, style='black', mount=.018):
    """One of the small printed things (a banknote, a card) in a narrow frame."""
    x0, y0, x1, y1 = BITS['cells'][name]
    fw, deep, prof, mat = FRAMES[style]
    fw, deep = fw * .6, deep * .7
    h = (w - 2 * fw - 2 * mount) * (y1 - y0) / (x1 - x0) + 2 * fw + 2 * mount
    _rings(b, m, w, h, [(o * fw, y * deep) for o, y in prof] + [(fw, .003)], finish(mat))
    x = w / 2 - fw
    tint(b, '#2A3A30' if style == 'black' else '#EFE8D6')
    b.quad((-x, -.003, fw), (x, -.003, fw), (x, -.003, h - fw), (-x, -.003, h - fw), finish('cardglass'), m)
    b.color = None
    panel(b, m, -x + mount, x - mount, fw + mount, h - fw - mount, -.0036, bits('glass'), bit(name)); return w, h


def ticket(b, m, i=0, w=.075):
    """Folded price or notice card: 0 first edition, 1 engraving, 2 please ring, 3 closed for Christmas."""
    h = w * .5
    k = m @ R('X', -24)
    tint(b, '#F1E9D4')
    b.box(-w / 2, w / 2, 0, .0006, 0, h, finish('card'), k)
    b.box(-w / 2, w / 2, 0, .0006, 0, h, finish('card'), m @ T(0, 2 * h * math.sin(math.radians(24)), 0) @ R('X', 24))
    b.color = None
    panel(b, k, -w / 2, w / 2, 0, h, -.0003, bits(), bit(f'ticket_{i % 4}'))


# --------------------------------------------------------------------------
# china and silver
# --------------------------------------------------------------------------
def _turned(b, m, prof, mat, seg=32, uv=None, around=3, up=1.0):
    """Lathe with the china pattern wrapped round it. uv: window of the pattern on the sheet."""
    if uv is None: b.lathe(prof, mat, m, seg=seg); return
    v, f, q = [], [], []; W = uv; circ = 2 * math.pi * max(r_ for r_, _ in prof); n = len(prof)
    for r_, z in prof: v += [(r_ * math.cos(2 * math.pi * i / seg), r_ * math.sin(2 * math.pi * i / seg), z) for i in range(seg)]
    for j in range(n - 1):
        a, c = prof[j][1] / circ * around * up, prof[j + 1][1] / circ * around * up
        base = math.floor(min(a, c) + 1e-6)
        a, c = min(1, a - base), min(1, c - base)
        for i in range(seg):
            u0 = i * around / seg
            s = math.floor(u0 + 1e-6)
            u0, u1 = u0 - s, min(1, u0 - s + around / seg)
            f.append((j * seg + i, j * seg + (i + 1) % seg, (j + 1) * seg + (i + 1) % seg, (j + 1) * seg + i))
            x = lambda u: W[0] + (W[2] - W[0]) * u
            y = lambda t: W[1] + (W[3] - W[1]) * t
            q.append([(x(u0), y(a)), (x(u1), y(a)), (x(u1), y(c)), (x(u0), y(c))])
    b.add(v, f, mat, m, True, q)


VASES = dict(                                                                     # radius and height over a unit height
    baluster=[(.0, .0), (.17, .0), (.175, .03), (.155, .08), (.16, .16), (.20, .32), (.25, .48), (.275, .62), (.27, .72), (.22, .82), (.13, .885),
    (.105, .93), (.115, .97), (.15, 1.0), (.14, 1.0), (.095, .94)],
    ginger=[(.0, .0), (.24, .0), (.245, .02), (.27, .10), (.33, .28), (.37, .46), (.365, .60), (.31, .74), (.22, .82), (.17, .845), (.17, .88)],
    bottle=[(.0, .0), (.16, .0), (.165, .03), (.20, .10), (.27, .22), (.285, .33), (.24, .45), (.14, .55), (.075, .66), (.055, .80), (.060, .92),
    (.085, .985), (.080, 1.0), (.045, .95)],
    urn=[(.0, .0), (.20, .0), (.20, .05), (.12, .08), (.06, .14), (.065, .20), (.10, .26), (.20, .38), (.255, .55), (.27, .72), (.23, .80),
    (.24, .84), (.31, .89), (.32, .92), (.29, .93), (.20, .86)],
)


def vase(b, m, kind='baluster', h=.30, colour=None, lid=False):
    """Porcelain vase: blue and white by default, or a plain glaze with gilt lines when a colour is given."""
    prof = [(x * h, z * h) for x, z in VASES[kind]]
    pat = colour is None
    mat = bits('glass') if pat else finish('china')
    tint(b, colour or '#EEF1F1')
    _turned(b, m, prof, mat, 36, bit('porcelain', None, 0) if pat else None, 3)
    neck = next((r_, z) for r_, z in prof[::-1] if z < h * (.90 if kind != 'ginger' else .87))
    if not pat:
        for z in (.03, .80):
            rr = np.interp(z * h, [p[1] for p in prof[:12]], [p[0] for p in prof[:12]])
            b.tube([(rr * math.cos(a), rr * math.sin(a), z * h) for a in [i * math.pi / 16 for i in range(32)]], .0011 * h / .25, finish('gilt'), m,
                    seg=4, closed=True)
    if lid or kind == 'ginger':
        z = h * (.88 if kind == 'ginger' else 1.0)
        q = neck[0] if kind == 'ginger' else h * .15
        b.lathe([(q * 1.12, z), (q * 1.14, z + .02 * h), (q * .95, z + .055 * h), (q * .45, z + .085 * h), (.02 * h, z + .095 * h),
                (.035 * h, z + .12 * h), (.02 * h, z + .145 * h), (0, z + .15 * h)], finish('china'), m, seg=32)
    b.color = None


def tray(b, m, w=.46, d=.33, shape='scallop', mat='silver', upright=True, handles=False):
    """Silver tray or salver: 'scallop' (pie-crust rim), 'oval' or 'round'. upright leans it back on a plate stand."""
    n = 144; waves = 10 if shape == 'scallop' else 0; mt = finish(mat); a, c = w / 2, (w if shape == 'round' else d) / 2
    edge = lambda t: 1.0 - .055 * (1 - abs(math.cos(t * waves / 2)) ** .55) if waves else 1.0
    v = []
    for q, z in ((0, .0), (.70, .0), (.76, .0015), (.80, .008), (.93, .0125), (.97, .0165), (1.0, .0145), (1.005, .010), (.95, .006)):
        v += [(a * q * (edge(t) if q > .7 else 1) * math.cos(t), c * q * (edge(t) if q > .7 else 1) * math.sin(t),
                z) for t in [2 * math.pi * i / n for i in range(n)]]
    k = m @ T(0, .0, c + .004) @ R('X', 90 - 14) if upright else m @ T(0, 0, .006)
    b.add(v[n:], [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(7) for i in range(n)], mt, k, True)
    b.add(v[n:2 * n], [tuple(range(n))], mt, k)
    if handles:
        for s in (-1, 1):
            b.tube(spline3([(s * (a * .96), -c * .34, .012), (s * (a + .026), -c * .28, .020), (s * (a + .040), 0, .023),
                    (s * (a + .026), c * .28, .020), (s * (a * .96), c * .34, .012)], 5), .0045, mt, k, seg=8)
    if upright:
        [b.tube([(s * a * .4, -.030, .010), (s * a * .4, -.020, .001), (s * a * .4, .05, .001), (s * a * .4, .02 + c * .30, c * 1.1),
                (s * a * .4, .10 + c * .3, .001)], .0018, finish('iron'), m, seg=5) for s in (-1, 1)]


def candlestick(b, m, h=.23, mat='brass', candle=True, square=False):
    """Turned candlestick, with a part-burnt candle. Returns the position of the wick."""
    mt = finish(mat)
    prof = [(.200, 0), (.205, .02), (.185, .035), (.190, .05), (.150, .075), (.075, .105), (.050, .14), (.065, .165), (.050, .19), (.040, .24),
            (.045, .40), (.060, .55), (.082, .63), (.075, .67), (.045, .70), (.050, .74), (.040, .80), (.050, .84), (.075, .865), (.115, .875),
            (.115, .895), (.062, .90), (.060, .985), (.078, .99), (.078, 1.0), (.050, 1.0)]
    if square: b.bevel_box(-.21 * h, .21 * h, -.21 * h, .21 * h, 0, .045 * h, mt, .006 * h, m)
    b.lathe([(r_ * h, z * h) for r_, z in (prof if not square else [(r_, z) for r_, z in prof if z > .04])], mt, m, seg=28); z = h
    if candle:
        tint(b, '#EFE4C8')
        z = h + .62 * h
        b.lathe([(.046 * h, h * .92), (.044 * h, z - .01), (.040 * h, z - .002), (.030 * h, z - .006), (0, z - .008)], finish('china'), m, seg=14)
        tint(b, '#17130F')
        b.tube([(0, 0, z - .008), (.001, 0, z + .006)], .0008, finish('card'), m, seg=4)
        b.color = None
    return m @ Vector((0, 0, z + .012))


def candelabrum(b, m, h=.40, mat='silver'):
    """Three-light candelabrum."""
    mt = finish(mat); candlestick(b, m, h * .66, mat, False); z = h * .66; arm = h * .36
    for s in (-1, 1):
        b.tube(spline3([(0, 0, z * 1.02), (s * arm * .30, 0, z * .90), (s * arm * .66, 0, z * .88), (s * arm * .95, 0, z * 1.02),
                (s * arm, 0, z * 1.14)], 6), .0052, mt, m, seg=8)
        b.tube(spline3([(s * arm * .30, 0, z * .90), (s * arm * .40, 0, z * 1.04), (s * arm * .56, 0, z * 1.03), (s * arm * .54, 0, z * .95),
                (s * arm * .46, 0, z * .97)], 5), .0032, mt, m, seg=6)
    for x, y in ((-arm, z * 1.14), (0, z * 1.22), (arm, z * 1.14)):
        if not x: b.lathe([(.007, z), (.012, z * 1.05), (.006, z * 1.10), (.010, z * 1.22)], mt, m, seg=14)
        b.lathe([(.004, 0), (.024, .004), (.025, .007), (.012, .008), (.012, .030), (.016, .031), (.010, .032)], mt, m @ T(x, 0, y), seg=20)
        tint(b, '#EFE4C8')
        b.lathe([(.0095, .028), (.0092, .15), (.0, .149)], finish('china'), m @ T(x, 0, y), seg=12)
        b.color = None


def _pot(b, m, h, prof, mt, spout, handle, dark, finial=True):
    b.lathe([(r_ * h, z * h) for r_, z in prof], mt, m, seg=32)
    b.tube([(x * h, 0, z * h) for x, z in spline3(spout[0], 5)],
            [q * h for q in np.interp(np.linspace(0, 1, (len(spout[0]) - 1) * 5 + 1), np.linspace(0, 1, len(spout[1])), spout[1])], mt, m, seg=10)
    b.tube([(x * h, 0, z * h) for x, z in spline3(handle, 5)], .022 * h, dark, m, seg=8)
    for x, z in (handle[0], handle[-1]): b.sphere((x * h, 0, z * h), .030 * h, mt, m, seg=10, rings=6)
    if finial:
        z = prof[-1][1] * h
        b.lathe([(.012 * h, z - .004 * h), (.020 * h, z + .012 * h), (.034 * h, z + .035 * h), (.022 * h, z + .062 * h), (0, z + .072 * h)], dark, m,
                seg=12)


def spline3(pts, n=6):
    """Smooth curve through points of any dimension (Catmull-Rom)."""
    P = [np.array(p, float) for p in pts]; P = [2 * P[0] - P[1]] + P + [2 * P[-1] - P[-2]]; out = []
    for a, c, d, e in zip(P, P[1:], P[2:], P[3:]):
        out += [tuple(.5 * (2 * c + (d - a) * t + (2 * a - 5 * c + 4 * d - e) * t * t + (3 * c - a - 3 * d + e) * t ** 3)) for t in [i / n for i in range(n)]]
    return out + [tuple(P[-2])]


def coffee_pot(b, m, h=.27, mat='silver'):
    """Baluster coffee pot, spout to the right."""
    prof = [(.17, 0), (.18, .02), (.15, .04), (.12, .06), (.13, .075), (.20, .13), (.245, .22), (.25, .30), (.22, .42), (.175, .56), (.155, .68),
            (.165, .755), (.175, .765), (.175, .785), (.150, .80), (.13, .85), (.075, .895), (.0, .91)]
    _pot(b, m, h, prof, finish(mat), ([(.20, .26), (.30, .34), (.335, .50), (.385, .66), (.42, .70)], [.065, .050, .036, .026, .022]),
            [(-.165, .70), (-.30, .76), (-.42, .68), (-.40, .50), (-.32, .38), (-.22, .32)], finish('ebony'))


def tea_pot(b, m, h=.15, mat='silver', colour=None):
    """Round teapot in silver, or china when a colour is given."""
    if colour: tint(b, colour); mt = dark = finish('china')
    else: mt, dark = finish(mat), finish('ebony')
    prof = [(.30, 0), (.31, .03), (.28, .06), (.36, .12), (.52, .26), (.58, .42), (.55, .56), (.42, .70), (.30, .76), (.31, .785), (.29, .80),
            (.24, .84), (.12, .885), (0, .90)]
    _pot(b, m, h, prof, mt, ([(.48, .28), (.70, .36), (.80, .54), (.92, .72), (1.0, .74)], [.11, .085, .060, .045, .040]),
            [(-.46, .66), (-.72, .74), (-.92, .60), (-.86, .38), (-.54, .28)], dark)
    if colour:
        b.tube([(.585 * h * math.cos(a), .585 * h * math.sin(a), .42 * h) for a in [i * math.pi / 16 for i in range(32)]], .008 * h, finish('gilt'),
                m, seg=4, closed=True)
        b.color = None


def bowl(b, m, r_=.10, h=.07, mat='silver', foot=True, lobes=0):
    """Footed bowl; lobes flute its side, as on a Monteith or rose bowl."""
    mt = finish(mat)
    n = 72
    prof = ([(.50, 0), (.52, .05), (.40, .12), (.34, .18)] if foot else [(.45, 0)]) + [(.62, .26), (.84, .42), (.97, .66), (1.0, .92), (1.04, 1.0),
            (1.0, 1.0), (.94, .90), (.88, .60), (.60, .32), (.0, .26)]
    v = [((q * r_ * (1 + (.035 * math.cos(t * lobes) if .6 < q and z > .3 else 0))) * math.cos(t),
            (q * r_ * (1 + (.035 * math.cos(t * lobes) if .6 < q and z > .3 else 0))) * math.sin(t), z * h) for q,
            z in prof for t in [2 * math.pi * i / n for i in range(n)]]
    b.add(v, [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(len(prof) - 1) for i in range(n)], mt, m,
            True)


def goblet(b, m, h=.18, mat='silver', cup=True):
    """Goblet, or a two-handled trophy cup and cover."""
    mt = finish(mat)
    prof = [(.22, 0), (.23, .02), (.20, .035), (.09, .07), (.045, .12), (.065, .18), (.045, .23), (.055, .30), (.16, .38), (.215, .52), (.225, .68),
            (.215, .80), (.235, .82), (.22, .825), (.20, .78), (.19, .55), (.10, .40)]
    b.lathe([(q * h, z * h) for q, z in prof], mt, m, seg=30)
    if cup:
        b.lathe([(.235 * h, .82 * h), (.225 * h, .845 * h), (.17 * h, .89 * h), (.07 * h, .93 * h), (.03 * h, .945 * h), (.045 * h, .975 * h),
                (.02 * h, 1.005 * h), (0, 1.01 * h)], mt, m, seg=30)
        for s in (-1, 1):
            b.tube([(s * q * h, 0, z * h) for q, z in spline3([(.215, .74), (.33, .82), (.385, .70), (.32, .52), (.20, .47)], 5)], .016 * h, mt, m,
                    seg=8)


def tea_set(b, m, mat='silver', colour=None):
    """Teapot, cream jug and sugar basin on a tray, or two china cups with it when a colour is given."""
    tray(b, m, .44, .30, 'oval', mat, False, True)
    up = m @ T(0, 0, .009)
    tea_pot(b, up @ T(-.07, .02, 0) @ R('Z', -12), .145, mat, colour)
    mt = finish(mat) if not colour else finish('china')
    tint(b, colour or '#FFFFFF')
    b.lathe([(.022, 0), (.024, .003), (.018, .008), (.032, .026), (.034, .045), (.024, .064), (.030, .080), (.027, .080), (.020, .062)], mt,
            up @ T(.105, .055, 0), seg=22)
    b.tube([(q, 0, z) for q, z in spline3([(-.026, .072), (-.048, .076), (-.052, .050), (-.034, .032)], 5)], .0028, mt, up @ T(.105, .055, 0), seg=6)
    if colour:
        for x, y in ((.09, -.065), (.0, -.095)):
            b.lathe([(.020, 0), (.045, .006), (.060, .011), (.058, .012), (.0, .006)], mt, up @ T(x, y, 0), seg=28)
            b.lathe([(.014, .006), (.018, .012), (.034, .030), (.038, .048), (.036, .048), (.030, .028), (.0, .014)], mt, up @ T(x, y, 0), seg=24)
            b.tube([(q, 0, z) for q, z in spline3([(.036, .044), (.052, .044), (.050, .026), (.030, .022)], 4)], .0022, mt,
                    up @ T(x, y, 0) @ R('Z', -40), seg=6)
    else: bowl(b, up @ T(.10, -.055, 0), .042, .050, mat, True, 8)
    b.color = None


# --------------------------------------------------------------------------
# instruments
# --------------------------------------------------------------------------
def globe(b, m, r_=.15, turn=-70, wood='mahogany'):
    """Table globe in a brass meridian on a turned stand; turn brings a longitude to the front."""
    wd, br = finish(wood), finish('brass')
    z = r_ * 2.05
    n, k = 48, 24
    W = bit('globe', None, 1)
    q = m @ T(0, 0, z) @ R('Y', 23.4) @ R('Z', turn - 90)
    v = [(r_ * math.cos(math.pi * (j / k - .5)) * math.cos(2 * math.pi * i / n),
            r_ * math.cos(math.pi * (j / k - .5)) * math.sin(2 * math.pi * i / n),
            r_ * math.sin(math.pi * (j / k - .5))) for j in range(k + 1) for i in range(n + 1)]
    u = lambda i, j: (W[0] + (W[2] - W[0]) * i / n, W[1] + (W[3] - W[1]) * j / k); N = n + 1
    b.add(v, [(j * N + i, j * N + i + 1, (j + 1) * N + i + 1, (j + 1) * N + i) for j in range(k) for i in range(n)], bits('glass'), q, True,
            [[u(i, j), u(i + 1, j), u(i + 1, j + 1), u(i, j + 1)] for j in range(k) for i in range(n)])
    ring = [(1.055 * r_, -.004), (1.10 * r_, -.004), (1.10 * r_, .004), (1.055 * r_, .004)]
    b.lathe(ring + ring[:1], br, m @ T(0, 0, z) @ R('X', 90), seg=56, cap=False)
    for s in (-1, 1):
        b.lathe([(.05 * r_, 0), (.035 * r_, .06 * r_), (0, .07 * r_)], br, m @ T(0, 0, z) @ R('Y', 23.4 + (0 if s > 0 else 180)) @ T(0, 0, r_ * 1.0),
                seg=10)
    b.lathe([(1.13 * r_, z - .010), (1.42 * r_, z - .010), (1.42 * r_, z + .004), (1.13 * r_, z + .004), (1.13 * r_, z - .010)], wd, m, seg=48,
            cap=False)
    for i in range(4):
        a = m @ R('Z', 45 + i * 90) @ T(1.28 * r_, 0, 0)
        b.lathe([(.055 * r_, .0), (.075 * r_, .10 * r_), (.045 * r_, .20 * r_), (.070 * r_, .50 * r_), (.095 * r_, .72 * r_), (.050 * r_, .84 * r_),
                (.060 * r_, 1.10 * r_), (.085 * r_, 1.60 * r_), (.055 * r_, 1.80 * r_), (.075 * r_, z - .010)], wd, a, seg=12)
        b.bevel_box(-1.28 * r_, 0, -.05 * r_, .05 * r_, .24 * r_, .36 * r_, wd, .004, a)
    b.lathe([(.13 * r_, .20 * r_), (.17 * r_, .30 * r_), (.10 * r_, .42 * r_), (.075 * r_, .80 * r_), (.12 * r_, z - r_ * 1.12)], wd, m, seg=16)


def telescope(b, m, length=.62, rise=16):
    """Brass library telescope on a pillar and claw, pointing up to the right."""
    br, lea = finish('brass'), finish('leather'); z = length * .52
    b.lathe([(.024, .0), (.026, .06), (.016, .075), (.013, .10), (.013, z - .07), (.018, z - .05), (.012, z - .03), (.020, z - .012)], br,
            m @ T(0, 0, .035), seg=16)
    for i in range(3):
        a = m @ R('Z', 90 + i * 120)
        b.tube(spline3([(.016, 0, .075), (.060, 0, .070), (.105, 0, .030), (.150, 0, .009)], 5), .0065, br, a, seg=8)
        b.sphere((.150, 0, .009), .009, br, a, seg=10, rings=6)
    k = m @ T(0, 0, z + .050) @ R('Y', 90 - rise); L_ = length; tint(b, '#3A1C12')
    b.lathe([(.0, -.42 * L_), (.017, -.42 * L_), (.019, -.40 * L_), (.013, -.385 * L_), (.0125, -.32 * L_), (.0165, -.315 * L_), (.0165, -.22 * L_),
            (.0205, -.215 * L_), (.0205, -.10 * L_), (.0245, -.095 * L_), (.0245, -.08 * L_)], br, k, seg=22)
    b.lathe([(.0240, -.08 * L_), (.0240, .40 * L_)], lea, k, seg=22, cap=False)
    b.lathe([(.0245, .40 * L_), (.0245, .44 * L_), (.0275, .445 * L_), (.0275, .515 * L_), (.0295, .52 * L_), (.0295, .53 * L_), (.026, .53 * L_),
            (.025, .49 * L_)], br, k, seg=22, cap=False)
    b.lathe([(.026, .492 * L_), (0, .500 * L_)], finish('dome'), k, seg=22, cap=False)
    b.color = None
    b.bevel_box(-.016, .016, -.030, .030, -.032, -.020, br, .003, m @ T(0, 0, z + .050))
    [b.bevel_box(-.012, .012, s * .030 - .003, s * .030 + .003, -.030, .012, br, .002, m @ T(0, 0, z + .050)) for s in (-1, 1)]


def gramophone(b, m, s=1.0, wood='oak'):
    """Horn gramophone with a record on the turntable, horn towards the street."""
    k = m @ S(s); wd, br = finish(wood), finish('brass'); blk = M.plain('#0B0B0C', .25, name='Shellac', var=.05)
    b.bevel_box(-.17, .17, -.17, .17, 0, .030, wd, .008, k)
    b.bevel_box(-.155, .155, -.155, .155, .030, .135, wd, .006, k)
    b.bevel_box(-.172, .172, -.172, .172, .135, .155, wd, .008, k)
    for x in (-1, 1):
        b.prism_z([(x * .150 + .010 * math.cos(a), -.150 + .010 * math.sin(a)) for a in [i * math.pi / 5 for i in range(10)]], .030, .135, wd, k)
    q = k @ T(0, -.010, .158) @ R('Z', 34)
    b.lathe([(.128, 0), (.130, .003), (.128, .0055), (.045, .0052)], blk, q, seg=56, cap=False)
    W = bit('label')
    n = 28
    v = [(.045 * math.cos(2 * math.pi * i / n), .045 * math.sin(2 * math.pi * i / n), .0058) for i in range(n)]
    b.add(v, [tuple(range(n))], bits(), q, uvs=[[(W[0] + (W[2] - W[0]) * (.5 + x / .092), W[1] + (W[3] - W[1]) * (.5 + y / .092)) for x, y, _ in v]])
    b.lathe([(.003, .005), (.003, .013), (0, .014)], br, q, seg=8)
    neck = spline3([(0, .160, .160), (0, .215, .230), (0, .235, .330), (0, .185, .420), (0, .095, .452)], 6)
    b.tube(neck, [.012 + .020 * (i / (len(neck) - 1)) ** 1.4 for i in range(len(neck))], br, k, seg=14)
    b.tube(spline3([(0, .150, .178), (.030, .100, .192), (.052, .030, .186), (.058, -.020, .172)], 5), .0065, br, k, seg=8)
    b.lathe([(.022, -.006), (.024, 0), (.022, .006)], br, k @ T(.060, -.030, .176) @ R('Y', 90), seg=20)
    n, rows = 54, 18; ax = k @ T(0, .100, .450) @ R('X', 100); v = []                       # fluted morning-glory horn
    for j in range(rows + 1):
        t = j / rows; rr, zz = .030 + .205 * t ** 2.3, .330 * t - .030 * max(0, t - .86) / .14
        for i in range(n):
            a = 2 * math.pi * i / n
            w = 1 + .085 * t ** 1.5 * abs(math.sin(4.5 * a)) ** .6
            v.append((rr * w * math.cos(a), rr * w * math.sin(a), zz))
    b.add(v, [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(rows) for i in range(n)], br, ax, True)
    b.tube([(.155, .03, .085), (.215, .03, .085), (.215, .03, .035)], .0055, br, k, seg=8)
    b.lathe([(.009, 0), (.011, .02), (.008, .042), (0, .044)], wd, k @ T(.215, .03, .035) @ R('Y', 90), seg=12)


def pocket_watch(b, m, r_=.026, mat='gilt', stand=True):
    """Open-faced watch, hanging in a small ebonised stand with its chain, or lying face up."""
    mt = finish(mat); k = m @ T(0, -.012, .052) @ R('X', 78) if stand else m @ T(0, 0, .0065); n = 36; W = bit('watch')
    b.lathe([(0, -.0060), (.55 * r_, -.0055), (.90 * r_, -.0048), (1.0 * r_, -.001), (1.0 * r_, .002), (.93 * r_, .0050), (.88 * r_, .0050),
            (.88 * r_, .0040)], mt, k, seg=n, cap=False)
    v = [(.89 * r_ * math.cos(2 * math.pi * i / n), .89 * r_ * math.sin(2 * math.pi * i / n), .0042) for i in range(n)]
    b.add(v, [tuple(range(n))], bits('glass'), k, uvs=[[(W[0] + (W[2] - W[0]) * (.5 + x / r_ * .552),
            W[1] + (W[3] - W[1]) * (.5 + y / r_ * .552)) for x, y, _ in v]])
    b.lathe([(.0035, 0), (.0035, .006), (.0060, .007), (.0060, .013), (0, .014)], mt, k @ T(0, r_ * .98, 0) @ R('X', -90), seg=12)
    b.tube([(.0085 * math.cos(a), r_ + .0125 + .0085 * math.sin(a), 0) for a in [i * math.pi / 8 for i in range(16)]], .0012, mt, k, seg=6,
            closed=True)
    if stand:
        eb = finish('ebony')
        b.lathe([(.040, 0), (.041, .005), (.034, .009), (.010, .012)], eb, m, seg=24)
        b.tube(spline3([(0, .018, .008), (0, .026, .060), (0, .014, .098), (0, -.010, .100)], 5), .0032, eb, m, seg=8)
        p = spline3([(0, -.010, .096), (.022, -.016, .060), (.040, -.024, .016), (.030, -.052, .003), (.0, -.060, .003), (-.040, -.050, .003)], 9)
    else: p = spline3([(0, r_ + .02, .003), (.030, r_ + .035, .003), (.055, r_ + .005, .003), (.050, -.030, .003), (.080, -.045, .003)], 9)
    for i, c in enumerate(p):
        b.tube([(c[0] + .0018 * math.cos(a), c[1] + .0018 * math.sin(a) * (1 if i % 2 else .3),
                c[2] + .0018 * math.sin(a) * (.3 if i % 2 else 1)) for a in [j * math.pi / 3 for j in range(6)]], .0005, mt, m, seg=3, closed=True)


# --------------------------------------------------------------------------
# medals, coins and hats
# --------------------------------------------------------------------------
RIBBONS = (('#7A1F2B', '#24386B', '#7A1F2B'), ('#1E3F2C', '#E9E2CC', '#1E3F2C'), ('#24386B', '#C9A24A', '#24386B', '#C9A24A', '#24386B'),
        ('#A8281E', '#E9E2CC', '#24386B', '#E9E2CC', '#A8281E'), ('#4E2A66',), ('#C9792C', '#1E1D22', '#C9792C', '#1E1D22', '#C9792C'),
           ('#24386B', '#E9E2CC', '#A8281E'), ('#8E1F26',), ('#3E6E8E', '#E3C15A', '#3E6E8E'),
           ('#E9E2CC', '#24386B', '#E9E2CC', '#24386B', '#E9E2CC'), ('#5A7A3A', '#E3B53A', '#A8281E'))


def coin(b, m, r_=.014, face=0, mat='silver', edge=.0022):
    """Coin or medal lying face up."""
    n = 24
    W = bit(f'coin_{face % 4}')
    c = finish({'silver': 'silver', 'gold': 'gilt', 'bronze': 'bronze'}[mat])
    b.lathe([(r_, 0), (r_, edge)], c, m, seg=n, cap=False)
    v = [(r_ * math.cos(2 * math.pi * i / n), r_ * math.sin(2 * math.pi * i / n), edge) for i in range(n)]
    b.add(v, [tuple(range(n))], bits(mat), m, uvs=[[(W[0] + (W[2] - W[0]) * (.5 + x / r_ * .49), W[1] + (W[3] - W[1]) * (.5 + y / r_ * .49)) for x, y,
            _ in v]])


def medal(b, m, r, size=.018, ribbon=None, mat=None):
    """Medal on its ribbon, flat against the plane y = 0; the origin is the foot of the disc."""
    rb = RIBBONS[r.randrange(len(RIBBONS)) if ribbon is None else ribbon % len(RIBBONS)]
    w, h0, h1 = size * 1.75, size * 2.35, size * 4.6
    mt = mat or r.choice(('silver', 'silver', 'bronze', 'gold'))
    vel = finish('velvet')
    for i, c in enumerate(rb):
        x0, x1 = -w / 2 + w * i / len(rb), -w / 2 + w * (i + 1) / len(rb)
        tint(b, c)
        b.add([(x0, -.0015, h0), (x1, -.0015, h0), (x1, -.0045, (h0 + h1) / 2), (x0, -.0045, (h0 + h1) / 2), (x1, -.0015, h1), (x0, -.0015, h1)],
                [(0, 1, 2, 3), (3, 2, 4, 5)], vel, m)
    c = finish({'silver': 'silver', 'gold': 'gilt', 'bronze': 'bronze'}[mt])
    b.bevel_box(-w * .54, w * .54, -.0045, -.0008, h0 - .0022, h0 + .0008, c, .0006, m)
    b.bevel_box(-w * .54, w * .54, -.0040, -.0008, h1 - .0015, h1 + .0015, c, .0006, m)
    b.lathe([(.0022, 0), (.0028, .004), (.0018, .009)], c, m @ T(0, -.0022, size * 1.96), seg=8)
    if r.random() < .22:                                                           # a cross instead of a disc
        for a in range(4):
            k = m @ T(0, -.0010, size) @ R('Y', a * 90)
            b.add([(-.0022, 0, 0), (.0022, 0, 0), (size * .55, 0, size), (-size * .55, 0, size), (0, -.0030, size * .5)],
                    [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], c, k)
        b.sphere((0, -.0028, size), size * .28, c, m, seg=12, rings=6, squash=(1, .4, 1))
    else: coin(b, m @ T(0, -.0005, size) @ R('X', 90), size, r.randrange(4), mt, .0028)
    b.color = None


def medal_case(b, m, r, w=.36, h=.26, rows=2, lining='#4A1420', upright=True):
    """Glazed case lined with velvet, medals in rows. upright props it at a slant."""
    k = m @ R('X', -16) if upright else m @ R('X', -90)
    fw = .016
    _rings(b, k, w, h, [(0, 0), (0, .034), (.003, .037), (fw - .003, .037), (fw, .034), (fw, .006)], finish('mahogany'))
    tint(b, lining)
    b.quad((-w / 2 + fw, -.006, fw), (w / 2 - fw, -.006, fw), (w / 2 - fw, -.006, h - fw), (-w / 2 + fw, -.006, h - fw), finish('velvet'), k)
    b.color = None
    gh = (h - 2 * fw) / rows; size = min(.019, gh / 5.3); n = max(2, int((w - 2 * fw) / (size * 2.5)))
    for j in range(rows):
        for i in range(n):
            if r.random() < .93:
                medal(b, k @ T((i - (n - 1) / 2) * (w - 2 * fw - .010) / n + r.uniform(-.0012, .0012), -.0068,
                        fw + j * gh + (gh - size * 4.6) / 2) @ R('Y', r.uniform(-1.6, 1.6)), r, size)
    b.quad((-w / 2 + fw, -.033, fw), (w / 2 - fw, -.033, fw), (w / 2 - fw, -.033, h - fw), (-w / 2 + fw, -.033, h - fw), finish('dome'), k)
    if upright: b.bevel_box(-.02, .02, .0, .006, 0, h * .62, finish('mahogany'), .001, m @ T(0, h * .30, 0) @ R('X', 9))


def coin_tray(b, m, r, cols=7, rows=5, pitch=.036, slope=14, lining='#1F3A2A'):
    """Mahogany collector's tray, every coin in its own round hollow."""
    w, d = cols * pitch + .02, rows * pitch + .02
    t = math.radians(slope)
    k = m @ T(0, 0, (d / 2 + .008) * math.sin(t) + .012 * math.cos(t)) @ R('X', slope)
    wd = finish('mahogany')
    b.bevel_box(-w / 2 - .008, w / 2 + .008, -d / 2 - .008, d / 2 + .008, -.012, .001, wd, .002, k)
    for a in ((-w / 2 - .008, -w / 2, -d / 2 - .008, d / 2 + .008), (w / 2, w / 2 + .008, -d / 2 - .008, d / 2 + .008),
            (-w / 2, w / 2, -d / 2 - .008, -d / 2), (-w / 2, w / 2, d / 2, d / 2 + .008)):
        b.bevel_box(*a, 0, .007, wd, .0015, k)
    tint(b, lining)
    b.quad((-w / 2, -d / 2, .0016), (w / 2, -d / 2, .0016), (w / 2, d / 2, .0016), (-w / 2, d / 2, .0016), finish('velvet'), k)
    b.color = None
    for j in range(rows):
        for i in range(cols):
            q = k @ T((i - (cols - 1) / 2) * pitch, (j - (rows - 1) / 2) * pitch, .0018)
            tint(b, shade(lining, .35))
            b.lathe([(pitch * .45, 0), (pitch * .43, .0003)], finish('velvet'), q, seg=16)
            b.color = None
            if r.random() < .93:
                coin(b, q @ T(0, 0, .0004) @ R('Z', r.uniform(-25, 25)), r.choice((.0095, .0115, .0135, .0145, .0155)), r.randrange(4),
                        r.choice(('silver', 'silver', 'gold', 'bronze', 'bronze')))


def peaked_cap(b, m, crown='#8A7F5A', band='#7A1F22', badge='gilt'):
    """Officer's peaked cap, on a low stand; crown and band take any colours (navy: '#F1EEE2', '#14161E')."""
    n = 48
    fl = finish('felt')
    q = m @ T(0, 0, .045) @ R('X', 7)
    b.lathe([(.055, 0), (.050, .012), (.030, .018), (.028, .060), (.0, .062)], finish('ebony'), m, seg=20)
    oval = lambda rr, z, up=0: [(rr * .92 * math.cos(t), rr * 1.08 * math.sin(t), z + up * max(0,
            -math.sin(t)) ** 1.2) for t in [2 * math.pi * i / n for i in range(n)]]
    tint(b, band)
    v = oval(.088, .0) + oval(.089, .042)
    b.add(v, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], fl, q, True)
    tint(b, crown)
    v = oval(.090, .042) + oval(.103, .062, .020) + oval(.120, .078, .038) + oval(.1225, .083, .040) + oval(.117, .087, .037) + oval(.060, .084, .016)
    b.add(v, [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(5) for i in range(n)] + [tuple(range(5 * n,
            6 * n))], fl, q, True)
    tint(b, band)
    b.tube(oval(.1235, .0835, .040), .0016, fl, q, seg=5, closed=True)
    tint(b, '#0E0D0D')
    a0 = [math.radians(200 + 140 * i / 20) for i in range(21)]
    taper = [math.sin(math.pi * i / 20) ** .55 for i in range(21)]
    e = lambda f, z: [(.088 * .92 * (1 + f * g) * math.cos(t), .088 * 1.08 * math.sin(t) * (1 + f * g * 1.5), .004 - z * g) for g,
            t in zip(taper, a0)]
    v = e(0, 0) + e(.19, .011) + e(.37, .030)
    b.add(v, [(j * 21 + i, (j + 1) * 21 + i, (j + 1) * 21 + i + 1, j * 21 + i + 1) for j in range(2) for i in range(20)], finish('china'), q, True)
    b.add([(x, y, z - .0022) for x, y, z in v], [(j * 21 + i + 1, (j + 1) * 21 + i + 1, (j + 1) * 21 + i,
            j * 21 + i) for j in range(2) for i in range(20)], finish('leather'), q, True)
    b.tube([(.090 * .92 * math.cos(t), .090 * 1.09 * math.sin(t), .007 + .003 * math.sin(math.pi * i / 20)) for i, t in enumerate(a0)], .0035,
            finish('leather'), q, seg=6)
    g = finish(badge)
    [b.sphere((.091 * .92 * math.cos(t), .091 * 1.08 * math.sin(t), .008), .006, g, q, seg=8, rings=6) for t in (a0[0], a0[-1])]
    b.sphere((0, -.097, .024), .013, g, q, seg=14, rings=8, squash=(1, .35, 1.1))
    _acanthus(b, q @ T(0, -.096, .018), .020, g, 7, 260)
    b.sphere((0, -.097, .044), .0065, g, q, seg=10, rings=6, squash=(1.1, .4, 1))
    b.color = None


def top_hat(b, m, h=.145, colour='#141316'):
    """Silk top hat with a grosgrain band and a rolled oval brim."""
    n = 56
    tint(b, colour)
    sk = plastic('Hat silk', .28, .5, .3)
    oval = lambda rr, z, roll=0: [(rr * .90 * math.cos(t), rr * 1.10 * math.sin(t),
            z + roll * math.cos(t) ** 2) for t in [2 * math.pi * i / n for i in range(n)]]
    P = [(.088, .010, 0), (.120, .004, .016), (.142, .004, .030), (.146, .008, .034), (.143, .012, .036), (.120, .010, .020), (.092, .014, .002),
            (.088, .024, 0), (.086, .060, 0), (.087, .100, 0), (.093, h - .008, 0), (.092, h - .002, 0), (.086, h, 0), (.0001, h + .001, 0)]
    v = [p for q in P for p in oval(*q)]
    b.add(v, [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(len(P) - 1) for i in range(n)], sk, m, True)
    tint(b, '#0A090B')
    v = oval(.0895, .014) + oval(.0880, .052)
    b.add(v, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], finish('leather'), m, True)
    b.color = None


# --------------------------------------------------------------------------
# curiosities
# --------------------------------------------------------------------------
def glass_dome(b, m, r, h=.34, w=.17, inside='posy'):
    """Glass shade on an ebonised foot. inside: 'posy' (wax flowers), 'clock' (a small skeleton clock), a bust kind, or None."""
    eb = finish('ebony')
    R_ = w / 2
    b.lathe([(R_ + .014, 0), (R_ + .015, .006), (R_ + .010, .012), (R_ + .012, .018), (R_ + .004, .024), (0, .024)], eb, m, seg=40)
    up = m @ T(0, 0, .024)
    body = h - .024 - R_
    b.lathe([(R_, 0), (R_, body)] + [(R_ * math.cos(a), body + R_ * math.sin(a)) for a in [i * math.pi / 20 for i in range(1, 10)]] + [(0,
            body + R_)], finish('dome'), up, seg=40, cap=False)
    b.sphere((0, 0, body + R_ + .006), .008, finish('dome'), up, seg=12, rings=8)
    if inside == 'posy':
        tint(b, '#EFEDE4')
        b.lathe([(.020, 0), (.022, .004), (.012, .012), (.018, .035), (.026, .055), (.022, .056), (.0, .05)], finish('china'), up, seg=20)
        for i in range(26):
            a, q = r.uniform(0, 360), R_ * .72 * r.random() ** .5
            z = .070 + (body + R_ * .4 - .09) * (1 - (q / R_) ** 1.5) * r.uniform(.55, 1.0)
            p = Vector((q * math.cos(math.radians(a)), q * math.sin(math.radians(a)), z))
            tint(b, '#4E6338')
            b.tube([(0, 0, .05), (p.x * .4, p.y * .4, .05 + (z - .05) * .5), tuple(p)], .0009, finish('card'), up, seg=4)
            c = r.choice(('#C9566A', '#E9C9B8', '#E3B75A', '#8E4A72', '#EFE6D6', '#B5432E'))
            s = r.uniform(.011, .019)
            face = up @ T(*p) @ R('Z', a) @ R('Y', r.uniform(35, 70))
            for j in range(3):                                                    # three whorls of folded petals
                tint(b, shade(c, .75 + .16 * j)); q, e = s * (1.0 - .24 * j), s * .40
                for i_ in range(5):
                    b.add([(0, 0, 0), (-e, .10 * s, q * .55), (0, .28 * s, q), (e, .10 * s, q * .55), (0, -.06 * s, q * .5)],
                            [(0, 4, 1), (1, 4, 2), (2, 4, 3), (3, 4, 0)], finish('card'), face @ R('Z', i_ * 72 + j * 30) @ R('X', -(70 - j * 24)))
            tint(b, '#E3C15A'); b.sphere(tuple(p), s * .22, finish('card'), up, seg=6, rings=4)
        tint(b, '#3E5A34')
        for i in range(16):
            a = r.uniform(0, 360)
            q = up @ T(0, 0, r.uniform(.055, .11)) @ R('Z', a) @ R('Y', r.uniform(35, 75))
            b.add([(0, 0, .01), (.007, -.002, .028), (0, 0, .055), (-.007, -.002, .028)], [(0, 1, 2, 3), (3, 2, 1, 0)], finish('card'), q)
    elif inside == 'clock':
        g = finish('gilt')
        b.bevel_box(-.042, .042, -.020, .020, 0, .012, M.plain('#E6E1D6', .3, name='White marble slab', var=.2), .002, up)
        [b.tube(spline3([(s * .034, 0, .012), (s * .026, 0, .05), (s * .034, 0, .09), (s * .012, 0, .135)], 5), .004, g, up, seg=8) for s in (-1, 1)]
        W = bit('clock')
        n = 32
        k = up @ T(0, -.012, .092) @ R('X', 90)
        v = [(.031 * math.cos(2 * math.pi * i / n), .031 * math.sin(2 * math.pi * i / n), .003) for i in range(n)]
        b.add(v, [tuple(range(n))], bits('glass'), k, uvs=[[(W[0] + (W[2] - W[0]) * (.5 + x / .063), W[1] + (W[3] - W[1]) * (.5 + y / .063)) for x, y,
                _ in v]])
        b.lathe([(.031, 0), (.034, .002), (.032, .005), (.030, .004)], g, k, seg=n, cap=False)
        for x, z, q in ((0, .092, .024), (.012, .055, .017), (-.012, .040, .013)):
            b.lathe([(q, -.0012), (q, .0012)], finish('brass'), up @ T(x, .004, z) @ R('X', 90), seg=24)
            [b.box(-.0012, .0012, -.0012, .0012, q, q + .0022, finish('brass'), up @ T(x, .004, z) @ R('Y', i * 15)) for i in range(24)]
        b.tube([(0, .010, .085), (0, .010, .030)], .0010, g, up, seg=4)
        b.lathe([(.010, -.003), (.010, .003)], g, up @ T(0, .010, .026) @ R('X', 90), seg=18)
        b.sphere((0, 0, .148), .009, g, up, seg=12, rings=8)
    elif inside: bust(b, up, inside, body + R_ * .55, 'parian')
    b.color = None


def crystal_cluster(b, m, r, size=.16, mat='amethyst', n=26):
    """Crystals growing out of a lump of rock."""
    model(b, m, 'matrix rock', [('rock', lambda P: ell(P, (0, 0, .10), (.50, .38, .20)) + .045 * shag(P, 9) + .020 * shag(P, 22, 1), (-.7, -.6, -.02),
            (.7, .6, .45), .035, 900, M.plain('#5E564C', .9, name='Matrix rock', var=.5), None)], size)
    mt = finish(mat)
    for i in range(n):
        q = r.random() ** .6
        a = r.uniform(0, 360)
        lean = q * r.uniform(28, 52)
        L_ = size * r.uniform(.35, .80) * (1.15 - .65 * q)
        w = L_ * r.uniform(.11, .17)
        k = m @ T(size * .36 * q * math.cos(math.radians(a)), size * .27 * q * math.sin(math.radians(a)), size * (.20 - .10 * q)) @ R('Z', a) @ R('Y',
                lean) @ R('Z', r.uniform(0, 60))
        t = L_ * r.uniform(.72, .84)
        f = [r.uniform(.8, 1.2) for _ in range(6)]
        p = [(w * f[j] * math.cos(j * math.pi / 3), w * f[j] * math.sin(j * math.pi / 3)) for j in range(6)]
        v = [(x, y, -.01) for x, y in p] + [(x * .94, y * .94, t + r.uniform(-.06, .06) * L_) for x,
                y in p] + [(w * r.uniform(-.2, .2), w * r.uniform(-.2, .2), L_)]
        b.add(v, [(j, (j + 1) % 6, 6 + (j + 1) % 6, 6 + j) for j in range(6)] + [(6 + j, 6 + (j + 1) % 6, 12) for j in range(6)] + [(5, 4, 3, 2, 1,
                0)], mt, k)


def singing_bowl(b, m, r_=.075, mat='bronze'):
    """Hammered bowl on a ring cushion, its striker beside it."""
    tint(b, '#7A1E2A')
    b.lathe([(.030, .002), (.052, 0), (.070, .010), (.074, .022), (.062, .034), (.040, .034), (.028, .022)], finish('velvet'), m, seg=28)
    tint(b, '#C9A24A')
    b.tube([(.0745 * math.cos(a), .0745 * math.sin(a), .021) for a in [i * math.pi / 14 for i in range(28)]], .0022, finish('velvet'), m, seg=5,
            closed=True)
    b.color = None
    p = [(.0, .030), (.45, .031), (.72, .042), (.90, .062), (1.0, .092), (1.0, .118), (.985, .122), (.955, .120), (.95, .092), (.85, .066),
            (.66, .050), (.0, .040)]
    b.lathe([(q * r_, z * r_ / .075) for q, z in p], carved('Hammered bell bronze', '#8E6430', '#3A2410', .30, .1, .9, '#D0A050'), m, seg=40)
    k = m @ T(r_ * 1.05, -r_ * .75, .011) @ R('Z', 38) @ R('Y', 90)
    b.lathe([(.006, -.075), (.0075, -.070), (.0065, .0), (.0065, .020)], finish('mahogany'), k, seg=12)
    tint(b, '#4A2A1A')
    b.lathe([(.0065, .018), (.0105, .022), (.0110, .066), (.0060, .074), (0, .075)], finish('leather'), k, seg=14)
    b.color = None


def tarot_spread(b, m, r, n=7, slope=16, cloth='#2A1A3E'):
    """Cards laid out on a cloth over a sloping board; the last few lie face down."""
    w, d = max(.34, n * .062), .26
    t = math.radians(slope)
    k = m @ T(0, 0, d / 2 * math.sin(t) + .012 * math.cos(t)) @ R('X', slope)
    tint(b, cloth)
    N = 14
    v = [(-w / 2 + w * i / N, -d / 2 + d * j / 8, .0022 * math.sin(i * 1.3 + j) * (1 if 0 < j < 8 else .3)) for j in range(9) for i in range(N + 1)]
    b.add(v, [(j * (N + 1) + i, j * (N + 1) + i + 1, (j + 1) * (N + 1) + i + 1, (j + 1) * (N + 1) + i) for j in range(8) for i in range(N)],
            finish('velvet'), k, True)
    b.color = None
    b.bevel_box(-w / 2 + .01, w / 2 - .01, -d / 2 + .01, d / 2 - .01, -.012, -.004, finish('darkoak'), .002, k)
    order = r.sample(range(10), min(10, n))
    cw, ch = .058, .102
    for i, c in enumerate(order[:n]):
        x = (i - (n - 1) / 2) * (w - .05) / n
        y = .010 * math.cos(i * 1.9) + (.045 if i % 2 else -.045) * (n > 5)
        q = k @ T(x, y, .0042 + i * .0002) @ R('Z', r.uniform(-5, 5) + (90 if i == n // 2 and n > 6 else 0))
        tint(b, '#EFE3C2')
        b.box(-cw / 2, cw / 2, -ch / 2, ch / 2, 0, .0004, finish('card'), q)
        b.color = None
        W = bit('tarot_back' if i >= n - 1 else f'tarot_{c}', None, 3)
        b.quad((-cw / 2, -ch / 2, .0006), (cw / 2, -ch / 2, .0006), (cw / 2, ch / 2, .0006), (-cw / 2, ch / 2, .0006), bits(), q, _corners(W))


def jewel_stand(b, m, r, h=.24, stone='#A32638', velvet='#17151A'):
    """Velvet neck stand with a necklace of cut stones."""
    u = h / 1.02
    bodice = lambda P: np.maximum(fuse([cap(P, (0, .02, .95), (0, .03, .62), .125, .150), ell(P, (0, .02, .36), (.36, .20, .34))], .16), -P[:, 2])
    model(b, m, 'neck stand', [('neck', bodice, (-.5, -.4, -.02), (.5, .4, 1.12), .032, 900, 'velvet', velvet)], u)
    g = finish('gilt')
    n = 30
    for i in range(n + 1):
        t = i / n * 2 - 1
        a = t * 2.1
        q = 1 - abs(t)
        x, z = .185 * math.sin(a) * (1 + .35 * q), .74 - .34 * q ** 1.4
        P = np.float32([(x, -.02 - .001 * j, z) for j in range(450)])
        y = float(P[np.argmax(bodice(P) > .004)][1])
        s = .010 + .020 * q ** 2
        k = m @ T(x * u, y * u, z * u)
        b.sphere((0, 0, 0), s * u * 1.15, g, k, seg=8, rings=4, squash=(1, .5, 1))
        tint(b, stone if i % 2 == 0 else '#EDEFF2')
        b.lathe([(s * u, 0), (s * u * .6, s * u * .5)], finish('china'), k @ R('X', 90), seg=8, smooth=False)
        if q > .72 and i % 2 == 0:
            b.lathe([(0, -s * u * 2.6), (s * u * .8, -s * u * 1.5), (s * u * .5, -s * u * .8), (0, -s * u * .6)], finish('china'), k @ T(0, -.002, 0),
                    seg=8, smooth=False)
    b.color = None


def pond_yacht(b, m, h=.72, sail='#B5502E'):
    """Gaff-rigged pond yacht with tan sails, on a cradle, bow to the left."""
    L_ = h * .86; n = 26; tint(b, '#1F3A52'); rows = []
    for j in range(7):
        t = j / 6; row = []
        for i in range(n + 1):
            x = -L_ / 2 + L_ * i / n
            q = i / n
            beam = L_ * .125 * math.sin(math.pi * (q * .86 + .10)) ** .7 * (1 if 0 < i < n else .05)
            sheer = .018 * (2 * q - 1) ** 2 * h / .7
            row.append((x + (.05 * L_ * (1 - t) * (1 if i > n / 2 else -.6)) * abs(2 * q - 1), beam * math.sin(math.pi / 2 * t) ** .55,
                    -.115 * h * (1 - t) ** 1.5 * math.sin(math.pi * (q * .8 + .1)) + sheer * t))
        rows.append(row)
    k = m @ T(0, 0, .26 * h)
    for s in (-1, 1):
        v = [(x, s * y, z) for row in rows for x, y, z in row]
        f = [(j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i) for j in range(6) for i in range(n)]
        b.add(v, f if s < 0 else [q[::-1] for q in f], finish('toy'), k, True)
    top = rows[-1]
    b.add([(x, -y, z - .003) for x, y, z in top] + [(x, y, z - .003) for x, y, z in top], [(i, i + 1, n + 2 + i, n + 1 + i) for i in range(n)],
            finish('pine'), k)
    [b.tube([(x, s * y, z) for x, y, z in top], .0035, finish('mahogany'), k, seg=5) for s in (-1, 1)]
    tint(b, '#7A1E22')
    b.add([(-.16 * L_, y, -.10 * h) for y in (-.004, .004)] + [(.20 * L_, y, -.10 * h) for y in (-.004, .004)] + [(.14 * L_, y,
            -.20 * h) for y in (-.008, .008)] + [(-.08 * L_, y, -.20 * h) for y in (-.008, .008)], [(0, 6, 4, 2), (1, 3, 5, 7), (6, 7, 5, 4)],
            finish('toy'), k)
    wd = finish('pine')
    mx = -.06 * L_
    b.tube([(mx, 0, -.01), (mx, 0, .70 * h)], [.0065, .0035], wd, k, seg=8)
    b.tube([(mx, 0, .055 * h), (.44 * L_, 0, .070 * h)], .0045, wd, k, seg=6)
    b.tube([(mx, 0, .47 * h), (.24 * L_, 0, .66 * h)], .004, wd, k, seg=6)
    b.tube([(-.46 * L_, 0, .012), (-.66 * L_, 0, .035)], .004, wd, k, seg=6)
    cv = finish('cloth')
    for c, pts in ((sail, ((mx + .008, .068 * h), (.43 * L_, .082 * h), (.235 * L_, .645 * h), (mx + .008, .465 * h))),
            (shade(sail, 1.12), ((-.64 * L_, .045 * h), (mx - .02, .075 * h), (mx - .006, .60 * h), (-.63 * L_, .052 * h))),
            (shade(sail, .92), ((mx + .004, .49 * h), (.225 * L_, .665 * h), (mx + .010, .695 * h), (mx + .004, .50 * h)))):
        tint(b, c); N = 6; v = []
        for j in range(N + 1):
            for i in range(N + 1):
                s, t = i / N, j / N
                p = [(1 - s) * (1 - t) * pts[0][a] + s * (1 - t) * pts[1][a] + s * t * pts[2][a] + (1 - s) * t * pts[3][a] for a in (0, 1)]
                v.append((p[0], -.035 * h * math.sin(math.pi * s) * math.sin(math.pi * min(1, t + .15)), p[1]))
        f = [(j * (N + 1) + i, j * (N + 1) + i + 1, (j + 1) * (N + 1) + i + 1, (j + 1) * (N + 1) + i) for j in range(N) for i in range(N)]
        b.add(v, f + [q[::-1] for q in f], cv, k, True)
    b.color = None
    [b.tube([(x0, y, z0), (mx, 0, .69 * h)], .0006, finish('ebony'), k, seg=3) for x0, y, z0 in ((-.65 * L_, 0, .035), (.0, -.10 * L_, 0),
            (.0, .10 * L_, 0), (.45 * L_, 0, .02))]
    for x in (-.20, .20): b.bevel_box(x * L_ - .008, x * L_ + .008, -.10 * L_, .10 * L_, 0, .16 * h, finish('mahogany'), .003, m)
    b.bevel_box(-.22 * L_, .22 * L_, -.012, .012, .0, .020, finish('mahogany'), .003, m)


def wall_bracket(b, m, w=.17, h=.24, mat='giltwood'):
    """Carved bracket shelf; the top is at z = 0 and its back on y = 0."""
    mt = finish(mat)
    b.lathe([(w * .50, 0), (w * .50, -.008), (w * .46, -.014), (w * .47, -.022), (w * .38, -.034)], mt, m, seg=28)
    b.lathe([(w * .36 * math.cos(t * 1.45) ** 1.3 + .010, -.034 - (h - .06) * t) for t in [i / 10 for i in range(11)]][::-1], mt, m, seg=24)
    b.sphere((0, 0, -h + .012), .018, mt, m, seg=14, rings=8)
    for i in range(5): _acanthus(b, m @ R('Z', -90 + (i - 2) * 42) @ T(w * .37, 0, -.080) @ R('Z', 90) @ R('X', 14), .052, mt, 5, 90)


# --------------------------------------------------------------------------
# toys
# --------------------------------------------------------------------------
def toy_theatre(b, m, w=.50, lit=True):
    """Paper theatre: printed proscenium, wings and backcloth on a wooden stage with a figure or two.
    Returns a small footlight Lamp."""
    h = w * .75
    fr = bit('theatre_front', None, 1)
    X = lambda q: -w / 2 + w * q
    Z = lambda q: .030 + h * (1 - q)
    u = lambda x, y: (fr[0] + (fr[2] - fr[0]) * x, fr[3] - (fr[3] - fr[1]) * y)
    d = w * .62
    wd = finish('darkoak')
    hole = (.145, .335, .855, .895)
    mt = bits()
    b.bevel_box(-w / 2 - .012, w / 2 + .012, -.03, d, 0, .030, wd, .003, m)
    b.box(-w / 2 + .01, w / 2 - .01, .003, d - .01, .030, .032, finish('pine'), m)
    for x0, y0, x1, y1 in ((0, 0, 1, hole[1]), (0, hole[3], 1, 1), (0, hole[1], hole[0], hole[3]), (hole[2], hole[1], 1, hole[3])):
        b.quad((X(x0), 0, Z(y1)), (X(x1), 0, Z(y1)), (X(x1), 0, Z(y0)), (X(x0), 0, Z(y0)), mt, m, [u(x0, y1), u(x1, y1), u(x1, y0), u(x0, y0)])
    for s, a, c in ((-1, 0, .145), (1, .855, 1)):                                          # drawn curtains hang just behind the arch
        q0, q1 = (.145, .30) if s < 0 else (.70, .855)
        b.quad((X(q0), .006, Z(.895)), (X(q1 if s < 0 else q1), .006, Z(.895)), (X(q1), .006, Z(.30)), (X(q0), .006, Z(.30)), mt, m,
                [u(q0, .88), u(q1, .88), u(q1, .34), u(q0, .34)])
    k = bit('theatre_back', None, 1)
    b.quad((X(.06), d - .03, .032), (X(.94), d - .03, .032), (X(.94), d - .03, h * .86), (X(.06), d - .03, h * .86), mt, m, _corners(k))
    for i in range(3):
        for s in (-1, 1):
            q = bit(f'wing_{(i + (s > 0)) % 4}', None, 2)
            xo = .305 - .035 * i
            x0, x1 = (-w * (xo + .15), -w * xo) if s < 0 else (w * xo, w * (xo + .15))
            y = d * (.22 + .22 * i)
            b.quad((x0, y, .032), (x1, y, .032), (x1, y, h * .80), (x0, y, h * .80), mt, m, _corners(q))
    for x, y, c, hat in ((-.055, .34, '#A8332A', '#E3B53A'), (.050, .40, '#2F5A8E', '#5A2A1C'), (.115, .55, '#5A7A3A', '#EFE3C2')):
        s = w * .30
        tint(b, c)
        b.lathe([(s * .16, 0), (s * .10, s * .28), (s * .055, s * .52)], finish('card'), m @ T(x * w * 2, y * d, .032), seg=10)
        tint(b, '#E9C3A2')
        b.sphere((x * w * 2, y * d, .032 + s * .62), s * .085, finish('card'), m, seg=10, rings=6)
        tint(b, hat)
        b.lathe([(s * .13, 0), (s * .07, s * .03), (s * .06, s * .12), (0, s * .13)], finish('card'), m @ T(x * w * 2, y * d, .032 + s * .68), seg=10)
    b.color = None
    if lit:
        g = M.glow('Toy theatre footlight', temp=2300, strength=9, sample=False)
        [b.lathe([(.006, 0), (.006, .008), (0, .012)], g, m @ T(-w * .30 + i * w * .10, -.014, .030), seg=8) for i in range(7)]
    return _lamp(m, (0, .05, h * .55), (0, .6, -.6), .35, 2300, .03)


def toy_soldiers(b, m, r, n=6, h=.105, pitch=.050):
    """Turned wooden guardsmen in a not quite straight line."""
    ty = finish('toy')
    for i in range(n):
        k = m @ T((i - (n - 1) / 2) * pitch + r.uniform(-.003, .003), r.uniform(-.006, .006), 0) @ R('Z', r.uniform(-16, 16)) @ S(h)
        put = lambda c, prof, at=(0, 0, 0), seg=14: (tint(b, c), b.lathe(prof, ty, k @ T(*at), seg=seg))
        put('#3E6B3A', [(.19, 0), (.19, .045), (.16, .055)])
        put('#1C2136', [(.085, .05), (.095, .20), (.105, .36)])
        put('#B3241F', [(.112, .36), (.120, .44), (.105, .60), (.085, .66)])
        put('#F1ECDF', [(.114, .395), (.118, .40), (.117, .425), (.113, .43)])
        put('#E8BE98', [(.045, .655), (.070, .69), (.076, .735), (.060, .78)])
        put('#120F10', [(.066, .755), (.098, .80), (.106, .90), (.090, .975), (.050, 1.0), (0, 1.0)])
        for s in (-1, 1):
            put('#B3241F', [(.030, 0), (.034, .10), (.036, .19), (.020, .225)], (s * .138, -.005, .40), 10)
            tint(b, '#E8BE98')
            b.sphere((s * .138, -.010, .385), .030, ty, k, seg=8, rings=5)
        tint(b, '#D9B25A')
        [b.sphere((0, -.112 + .003 * j, .46 + .045 * j), .010, ty, k, seg=6, rings=4) for j in range(4)]
        tint(b, '#2A1A12')
        [b.sphere((s * .026, -.071, .742), .0085, ty, k, seg=6, rings=4) for s in (-1, 1)]
        tint(b, '#6A4526')
        b.tube([(.150, -.045, .36), (.150, -.050, .92)], [.014, .008], ty, k, seg=6)
    b.color = None


# --------------------------------------------------------------------------
# lamps
# --------------------------------------------------------------------------
def shade_cloth(name, temp, strength):
    """Glowing lampshade: brightest round the bulb, pleated by the u coordinate."""
    def build(g):
        uv = g.uv()
        v = uv.y
        hot = (1.0 - ((v - .42) / .62).abs().min(1.0) ** 2.0) * .85 + .15
        pleat = ((uv.x * 6.2832).sin() * .5 + .5) * .30 + .70
        k = tuple(kelvin(temp)) + (1.0,)
        return g.add_shader(g.principled(Base_Color=srgb('#D9C49A'), Roughness=.9), g.emission(g.mix(hot, tuple(kelvin(temp - 500)) + (1.0,), k),
                hot * pleat * strength))
    m = _mat(name, build); m.cycles.emission_sampling = 'NONE'; return m


def _shade(b, m, r0, r1, z0, z1, mat, pleats=0, seg=48, curve=0.0):
    """Lampshade surface with u counting pleats and v rising from hem to top."""
    rows = 5; v, f, uv = [], [], []; seg = max(seg, pleats * 2)
    for j in range(rows + 1):
        t = j / rows; rr = r0 + (r1 - r0) * t - curve * math.sin(math.pi * t)
        for i in range(seg):
            a = 2 * math.pi * i / seg
            q = rr * (1 + (.018 if pleats and i % 2 else 0))
            v.append((q * math.cos(a), q * math.sin(a), z0 + (z1 - z0) * t))
    p = pleats or 1
    for j in range(rows):
        for i in range(seg):
            f.append((j * seg + i, j * seg + (i + 1) % seg, (j + 1) * seg + (i + 1) % seg, (j + 1) * seg + i))
            a, c = i * p / seg + .25, (i + 1) * p / seg + .25
            uv.append([(a, j / rows), (c, j / rows), (c, (j + 1) / rows), (a, (j + 1) / rows)])
    b.add(v, f, mat, m, True, uv)


def table_lamp(b, m, kind='pleated', h=.50, colour=None):
    """Lit table lamp. kind: 'pleated' silk on brass, 'china' vase with a plain shade, 'banker' green glass, 'drum' parchment on ebony.
    Returns its Lamp."""
    br = finish('brass')
    if kind == 'banker':
        b.bevel_box(-.075, .075, -.055, .055, 0, .020, br, .006, m)
        b.lathe([(.022, .02), (.012, .035), (.008, .06), (.008, h * .60), (.014, h * .63), (.008, h * .66)], br, m, seg=14)
        b.tube(spline3([(0, 0, h * .62), (0, .030, h * .78), (0, .015, h * .90), (0, -.030, h * .92)], 6), .006, br, m, seg=8)
        n = 20
        W = .125
        sec = [(-.066 * math.cos(a), h * .80 + .062 * math.sin(a) - .006) for a in [math.pi * i / n for i in range(n + 1)]]
        gr = _mat('Green cased glass, lit', lambda g: g.principled(Base_Color=srgb('#0F3D28'), Roughness=.10, Coat_Weight=1.0, Coat_Roughness=.03,
                Emission_Color=srgb('#1F8A50'), Emission_Strength=.10))
        wh = M.glow('Banker lamp lining', temp=2800, strength=5, sample=False)
        o = [(x, y - .030, z) for x in (-W, W) for y, z in sec]
        b.add(o, [(i + 1, i, n + 1 + i, n + 2 + i) for i in range(n)], gr, m, True)
        b.add([(x * .985, (y + .030) * .94 - .030, z - .003) for x, y, z in o], [(i, i + 1, n + 2 + i, n + 1 + i) for i in range(n)], wh, m, True)
        [b.add([(s * W, y - .030, z) for y, z in sec], [tuple(range(n, -1, -1)) if s > 0 else tuple(range(n + 1))], gr, m) for s in (-1, 1)]
        return _lamp(m, (0, -.030, h * .80), (0, -.15, -1), 12.0, 2800, .03, 150)
    if kind == 'china': vase(b, m, 'baluster', h * .56, colour or '#EFEBDD' if colour else None); top = h * .56
    elif kind == 'drum':
        b.lathe([(.070, 0), (.071, .010), (.050, .018), (.022, .030), (.016, .10), (.026, h * .28), (.018, h * .40), (.024, h * .47),
                (.010, h * .50)], finish('ebony'), m, seg=28)
        top = h * .50
    else:
        b.lathe([(.085, 0), (.086, .008), (.074, .014), (.076, .020), (.050, .032), (.022, .050), (.014, .075), (.024, .10), (.032, .14), (.022, .19),
                (.012, .22), (.016, .25), (.010, h * .56)], br, m, seg=32)
        top = h * .56
    b.tube([(0, 0, top - .01), (0, 0, h * .97)], .0035, br, m, seg=6)
    b.sphere((0, 0, h * .985), .009, br, m, seg=10, rings=6)
    g = M.glow('Lamp bulb', temp=2700, strength=26, sample=False)
    b.sphere((0, 0, h * .70), .021, g, m, seg=12, rings=8, squash=(1, 1, 1.25))
    R0, R1 = (h * .36, h * .17) if kind != 'drum' else (h * .27, h * .24)
    _shade(b, m, R0, R1, h * .56, h * .94, shade_cloth('Pleated silk shade' if kind == 'pleated' else 'Parchment shade', 2650,
            1.9 if kind == 'pleated' else 1.7), 56 if kind == 'pleated' else 0, curve=h * .035 if kind == 'pleated' else 0)
    tint(b, '#B89A5E' if kind == 'pleated' else '#2A2118')
    [b.tube([(q * math.cos(a), q * math.sin(a), z) for a in [i * math.pi / 20 for i in range(40)]], .0028, finish('velvet'), m, seg=5,
            closed=True) for q, z in ((R0 * 1.01, h * .56), (R1 * 1.01, h * .94))]
    b.color = None
    return _lamp(m, (0, 0, h * .72), (0, 0, -1), 9.0, 2650, .05)


def spotlight(b, m, aim, body=None, kelvins=3000, watts=20.0):
    """Track spot hanging from m, its barrel turned towards the local point aim. Returns its Lamp."""
    mt = body or M.plain('#D9D6CC', .4, name='Track fitting, white', var=.05)
    d = Vector(aim) - Vector((0, 0, -.075))
    d.normalize()
    b.bevel_box(-.014, .014, -.012, .012, -.022, 0, mt, .003, m)
    b.tube([(0, 0, -.02), (0, 0, -.060)], .005, mt, m, seg=8)
    k = m @ T(0, 0, -.075) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    b.lathe([(.018, -.045), (.026, -.040), (.028, -.010), (.030, .040), (.033, .058), (.029, .058), (.026, .040)], mt, k, seg=20)
    b.lathe([(.026, .041), (0, .036)], M.glow('Spotlight lens', temp=3000, strength=60, sample=False, camera=14), k, seg=20, cap=False)
    return Lamp(k @ Vector((0, 0, .060)), (m.to_3x3() @ d).normalized(), watts, kelvins, .022, 58)


def track(b, m, length=1.4, aims=((-.4, .2, -1.2), (0, .3, -1.4), (.4, .2, -1.2)), colour='#D9D6CC'):
    """Ceiling track (its top at z = 0) with one spot for every local aim point. Returns the Lamps."""
    mt = M.plain(colour, .4, name=f'Track fitting {colour.upper()}', var=.05)
    b.bevel_box(-length / 2, length / 2, -.017, .017, -.020, 0, mt, .002, m)
    n = len(aims)
    out = []
    for i, a in enumerate(aims):
        x = (i - (n - 1) / 2) * length / max(1, n) * .92
        out.append(spotlight(b, m @ T(x, 0, -.018), Vector(a) - Vector((x, 0, -.018)), mt))
    return out


def picture_light(b, m, w=.24, mat='brass', reach=.13):
    """Brass strip light over a picture; put m at the top of the frame, on the wall plane. Returns its Lamp."""
    mt = finish(mat)
    [b.tube(spline3([(s * w * .18, .0, .0), (s * w * .18, -.030, .055), (s * w * .18, -reach * .7, .075), (s * w * .18, -reach, .050)], 5), .0035, mt,
            m, seg=6) for s in (-1, 1)]
    n = 14
    a = [math.pi * (.02 + .96 * i / n) for i in range(n + 1)]
    k = m @ T(0, -reach, .036) @ R('X', -24)
    sec = [(-.017 * math.cos(t), .017 * math.sin(t)) for t in a]
    v = [(x, y, z) for x in (-w / 2, w / 2) for y, z in sec]
    b.add(v, [(i + 1, i, n + 1 + i, n + 2 + i) for i in range(n)] + [tuple(range(n + 1)), tuple(range(2 * n + 1, n, -1))], mt, k, True)
    b.quad((-w / 2 + .004, .0155, -.0005), (w / 2 - .004, .0155, -.0005), (w / 2 - .004, -.0155, -.0005), (-w / 2 + .004, -.0155, -.0005),
            M.glow('Picture light tube', temp=2700, strength=22, sample=False), k)
    return _lamp(k, (0, 0, -.012), (0, .55, -1), 7.0, 2700, .03, 140)


def globe_pendant(b, m, drop=.60, r_=.10, kelvins=2800, watts=30.0):
    """Opal glass globe on a rod; m is the point on the ceiling. Returns its Lamp."""
    br = finish('brass')
    b.lathe([(.045, -.022), (.050, -.010), (.050, 0)], br, m, seg=24)
    b.tube([(0, 0, 0), (0, 0, -drop + .02)], .0045, br, m, seg=8)
    b.lathe([(.034, -drop - .012), (.036, -drop + .006), (.022, -drop + .022), (.010, -drop + .038)], br, m, seg=24)
    b.sphere((0, 0, -drop - r_ * .93), r_, M.glow('Opal globe', temp=2800, strength=3.4, sample=False), m, seg=32, rings=20)
    return _lamp(m, (0, 0, -drop - r_ * .93), (0, 0, -1), watts, kelvins, r_ * 1.02)


def filament_bulb(b, m, drop=.45, size=1.0, kelvins=2200, watts=5.0):
    """Clear squirrel-cage bulb on a cloth flex. Returns its Lamp."""
    s = size
    tint(b, '#4A3A28')
    b.tube([(0, 0, 0), (.002, .001, -drop * .5), (0, 0, -drop)], .0026, finish('velvet'), m, seg=6)
    b.color = None
    b.lathe([(.015 * s, -drop - .045 * s), (.017 * s, -drop - .040 * s), (.017 * s, -drop - .012 * s), (.012 * s, -drop - .002 * s),
            (.005 * s, -drop + .004 * s)], finish('brass'), m, seg=18)
    z = -drop - .045 * s
    b.lathe([(0, z - .100 * s), (.006 * s, z - .099 * s), (.020 * s, z - .090 * s), (.030 * s, z - .068 * s), (.030 * s, z - .050 * s),
            (.022 * s, z - .026 * s), (.013 * s, z)], finish('dome'), m, seg=22, cap=False)
    g = M.glow('Carbon filament', temp=2150, strength=90, sample=False, camera=16)
    for i in range(6):
        a, c = i * math.pi / 3, (i + .5) * math.pi / 3
        b.tube([(.004 * s * math.cos(a), .004 * s * math.sin(a), z - .020 * s), (.010 * s * math.cos(a), .010 * s * math.sin(a), z - .045 * s),
                (.009 * s * math.cos(c), .009 * s * math.sin(c), z - .072 * s)], .0006 * s, g, m, seg=4)
    return _lamp(m, (0, 0, z - .050 * s), (0, 0, -1), watts, kelvins, .022 * s)


def shade_row(b, m, n=3, pitch=.34, colour='#1F4A36', drop=.42):
    """Row of enamelled cone shades on a brass rail, as over a print dealer's window. Returns the Lamps."""
    br = finish('brass')
    W = (n - 1) * pitch
    out = []
    b.tube([(-W / 2 - .08, 0, -drop), (W / 2 + .08, 0, -drop)], .008, br, m, seg=8)
    [b.tube([(x, 0, 0), (x, 0, -drop)], .004, br, m, seg=6) for x in (-W * .36, W * .36)]
    [b.sphere((s * (W / 2 + .085), 0, -drop), .013, br, m, seg=10, rings=6) for s in (-1, 1)]
    tint(b, colour)
    en = plastic('Lamp enamel', .22, .8)
    g = M.glow('Cone shade lining', temp=2750, strength=6, sample=False)
    for i in range(n):
        k = m @ T(-W / 2 + i * pitch, 0, -drop)
        b.lathe([(.012, -.012), (.018, -.020), (.018, -.045), (.030, -.052)], br, k, seg=16)
        b.lathe([(.128, -.142), (.124, -.136), (.072, -.090), (.030, -.052)], en, k, seg=36, cap=False)
        b.lathe([(.120, -.138), (.070, -.094), (.024, -.060)][::-1], g, k, seg=36, cap=False)
        b.sphere((0, 0, -.110), .022, M.glow('Lamp bulb', temp=2700, strength=26, sample=False), k, seg=12, rings=8)
        out.append(_lamp(k, (0, 0, -.118), (0, 0, -1), 14.0, 2750, .035, 128))
    b.color = None; return out


# --------------------------------------------------------------------------
# catalogue
# --------------------------------------------------------------------------
def catalogue():
    """The whole library on a stepped table, lit as a shop is, one named object to a piece."""
    c = coll('GOODS CATALOGUE'); r = rng('catalogue'); wall = .82

    def put(name, fn, x, y, z, *args, turn=0, **kw):
        b = Mesh(name); q = T(x, y, z) @ R('Z', turn); got = fn(b, IDENTITY, *args, **kw); b.to_object(c, q, 40)
        lamps = [p for p in (got if isinstance(got, list) else [got]) if isinstance(p, Lamp)]
        for i, p in enumerate(lamps): light(Lamp(q @ p.pos, q.to_3x3() @ p.dir, *p[2:]), name + (f' {i + 1}' if len(lamps) > 1 else ''), c)

    s = Mesh('Room and stepped table')
    cloth = M.plain('#3A2A22', .8, name='Table cloth, brown')
    paint = M.plain('#8E9A86', .75, name='Wall paint, sage')
    s.quad((-4.5, wall, 0), (4.5, wall, 0), (4.5, wall, 3), (-4.5, wall, 3), paint)
    s.quad((-4.5, -4, 0), (4.5, -4, 0), (4.5, wall, 0), (-4.5, wall, 0), finish('darkoak'))
    s.bevel_box(-3.5, 3.5, -.42, wall, .70, .80, cloth, .01); s.box(-3.4, 3.4, -.30, wall, 0, .70, cloth)
    for y0, z in ((.12, .95), (.46, 1.12)): s.bevel_box(-1.22, 3.5, y0, wall, .80, z, cloth, .008)
    s.to_object(c)
    fill = bpy.data.lights.new('L Catalogue fill', 'AREA')
    fill.shape = 'RECTANGLE'
    fill.size, fill.size_y, fill.energy, fill.color = 5.0, 1.2, 60, kelvin(3400)
    ob = link(bpy.data.objects.new(fill.name, fill), c)
    ob.matrix_world = Matrix.Translation((0, -2.6, 2.9)) @ Vector((0, 2.9, -1.7)).to_track_quat('-Z', 'Y').to_matrix().to_4x4()

    # books
    put('Bookcase, leather bindings', bookcase, -2.98, wall - .14, .80, .95, 1.42, .27, 5, rng('leather'), 'mahogany', 'antiquarian')
    put('Bookcase, dust jackets', bookcase, -1.92, wall - .14, .80, .95, 1.42, .27, 5, rng('jackets'), 'white', 'modern')
    for i, k in enumerate(('Alice', 'Christmas Carol', '84', 'Tarot', 'Possum', 'Rain', 'Curiosity Shop', 'Lamplighter', 'Dubliners')):
        put(f'Face-out book {i + 1}', face_book, -3.30 + i * .235, .40, .80, cover_named(k), r.uniform(.20, .235), r.uniform(11, 16),
                turn=r.uniform(-5, 5))
    for i, k in enumerate(('Sonnets', 'Mozart', 'Fly Fishing', 'Jane Eyre')):
        put(f'Book on a wedge {i + 1}', face_book, -2.55 + i * .20, .10, .80, cover_named(k), .185, 58, stand='block')
    put('Tray of prints', tray_of_prints, -3.12, -.02, .80, rng('tray'), .50)
    put('Open book', open_book, -2.62, -.20, .80, rng('open'))
    put('Book stack', book_stack, -2.12, -.20, .80, rng('stack'), 5, 'cloth', cover_named('Snow Queen'))
    put('Row of cloth books', book_row, -1.62, .06, .80, .42, rng('row'), (.16, .22), (.11, .15), 'children', .92)
    put('Archive box', archive_box, -1.30, -.18, .80, rng('box'), turn=-14)

    # sculpture, china and curiosities
    for i, (k, mat) in enumerate(zip(BUSTS, ('plaster', 'bronze', 'marble', 'plaster', 'parian', 'verdigris'))):
        put(f'Bust, {k}', bust, -1.08 + i * .235, .62, 1.12, k, .30 + .015 * (i % 3), mat, r.uniform(-14, 14))
    put('Lamp bearer', figure, -1.06, .30, .95, 'lampbearer', .34, 'bronze', 8)
    put('Man with a cane', figure, -.86, .30, .95, 'walker', .32, 'verdigris', -8)
    put('Dancer', figure, -.60, .30, .95, 'dancer', .33, 'gilt')
    put('China officer', officer, -.34, .30, .95, .33, turn=6)
    put('Bronze horse', horse, -.04, .30, .95, .23)
    put('Seated Buddha', buddha, .26, .30, .95, .25)
    put('Baluster vase', vase, -1.08, -.04, .80, 'baluster', .27)
    put('Ginger jar', vase, -.86, -.10, .80, 'ginger', .20)
    put('Bottle vase', vase, -.68, -.02, .80, 'bottle', .25, '#7A1E22')
    put('Urn vase', vase, -.49, -.12, .80, 'urn', .19, '#2E5A6A')
    put('Glass dome, wax flowers', glass_dome, -.27, -.04, .80, rng('dome'), .31)
    put('Glass dome, clock', glass_dome, -.05, -.06, .80, rng('dome 2'), .27, .145, 'clock')
    put('Crystals', crystal_cluster, .16, -.12, .80, rng('crystals'))
    put('Singing bowl', singing_bowl, .36, -.20, .80)
    put('Tarot cards', tarot_spread, -.70, -.32, .80, rng('tarot'), 7, 10)
    put('Necklace on a stand', jewel_stand, .46, .22, .95, rng('jewels'))

    # silver, instruments, medals
    put('Silver tray', tray, .62, .66, 1.12, .46, .33)
    put('Silver salver', tray, 1.00, .68, 1.12, .27, .27, 'round')
    put('Candelabrum', candelabrum, 1.26, .62, 1.12)
    put('Coffee pot', coffee_pot, .70, .30, .95)
    put('Trophy cup', goblet, .90, .32, .95, .21)
    put('Silver tea set', tea_set, 1.18, .28, .95)
    put('Rose bowl', bowl, .62, -.08, .80, .085, .07, lobes=12)
    put('Brass candlestick', candlestick, .78, .02, .80)
    put('China tea set', tea_set, .98, -.18, .80, 'silver', '#F1EDE2')
    put('Globe', globe, 1.62, .62, 1.12, .13)
    put('Telescope', telescope, 1.98, .68, 1.12, .54)
    put('Gramophone', gramophone, 1.72, .27, .95, .70, turn=14)
    put('Medal case', medal_case, 1.44, -.06, .80, rng('medals'), .34, .25)
    put('Coin tray', coin_tray, 1.36, -.30, .80, rng('coins'))
    put('Pocket watch', pocket_watch, 1.60, -.30, .80)
    put('Peaked cap', peaked_cap, 1.82, -.14, .80, turn=-14)
    put('Naval cap', peaked_cap, 2.10, -.18, .80, '#F1EEE2', '#14161E', turn=16)
    put('Top hat', top_hat, 2.10, .28, .95)
    put('Framed banknote', framed_bit, 1.70, .10, .80, 'note_1', .20)

    # toys
    put('Rocking horse', rocking_horse, 2.78, .62, 1.12, .60)
    put('Teddy bear', teddy_bear, 2.42, .30, .95, .30, turn=10)
    put('Toy theatre', toy_theatre, 2.80, .16, .95, .40, turn=-4)
    put('Pond yacht', pond_yacht, 3.14, -.10, .80, .50)
    put('Toy soldiers', toy_soldiers, 2.66, -.24, .80, rng('soldiers'), 7)
    put('Price ticket', ticket, 1.98, -.36, .80, 1)
    put('Christmas notice', ticket, 2.36, -.36, .80, 3)

    # walls
    for k, w, style, x, z in (('london', .54, 'black', -1.02, 1.78), ('valley', .62, 'swept', -.32, 1.76), ('peony', .32, 'oak', .24, 1.78),
            ('gentleman', .36, 'gilt', .66, 1.74), ('calm', .52, 'gilt', 1.18, 1.80), ('cathedral', .30, 'black', 1.68, 1.76),
            ('nocturne', .46, 'black', 2.62, 1.96)):
        put(f'Framed picture, {k}', framed, x, wall, z, picture(k), w, style=style)
    for i in range(6): put(f'Miniature {i + 1}', miniature, 2.02 + (i % 3) * .115, wall, 1.96 - .155 * (i // 3), i, .10)
    put('Moonlight on an easel', framed, 2.34, .54, 1.12, picture('moonlight'), .30, style='gilt', stand='easel')
    put('Wall bracket', wall_bracket, 3.22, wall, 2.18)
    put('Bust on the bracket', bust, 3.22, wall - .10, 2.18, 'goddess', .20, 'marble')

    # lights
    put('Table lamp, pleated', table_lamp, .42, .62, 1.12, 'pleated', .46)
    put('Table lamp, china', table_lamp, 3.28, .30, .95, 'china', .40)
    put('Table lamp, banker', table_lamp, -1.36, .22, .80, 'banker', .36)
    put('Table lamp, drum', table_lamp, 2.42, -.06, .80, 'drum', .34)
    put('Cone shades', shade_row, -2.45, .28, 2.90, 4, .42)
    put('Opal pendant', globe_pendant, 2.05, .20, 2.90, .42, .09)
    [put(f'Filament bulb {i + 1}', filament_bulb, 3.00 + i * .16, .05, 2.90, .34 + .08 * i) for i in range(3)]
    put('Picture light', picture_light, -.32, wall, 2.27, .28)
    put('Spot track', track, -.35, -.55, 2.90, 1.5, ((-.75, .85, -1.85), (-.20, .80, -1.95), (.35, .80, -2.0), (.90, .85, -1.85)))
    put('Spot track, right', track, 1.65, -.55, 2.90, 1.5, ((-.65, .85, -1.85), (.0, .75, -2.05), (.60, .80, -1.95), (1.15, .95, -1.75)))
