"""The rooms behind the shop windows, empty but lit.

Each shop is a real space: boarded walls, floor, ceiling, a display deck
behind the glass. What stands in it is arranged in interiors_n / interiors_s.
All lights of a shop belong to the light group 'shop NN'.
"""
import math

import bpy
from mathutils import Matrix, Vector

from . import layout as L
from . import mats as M
from .core import Mesh, R, T, coll, kelvin, link, rng, srgb
from .shopfront import FY, RD, geom

DEPTH = 3.55                # back wall
DECK = .62                  # depth of the display deck behind the glass


def ceiling(no):
    return L.dim(no)['head'] + .08


def group(no):
    return f'shop {no:02d}'


def lamp(no, name, at, watts, temp=2900, kind='POINT', aim=None, size=.05, cone=70, blend=.6, colour=None):
    """Add a light in the local frame of a shop. aim: local target for spots/areas."""
    m = L.bay_matrix(no)
    l = bpy.data.lights.new(f'L {no:02d} {name}', kind)
    l.energy = watts; l.color = srgb(colour)[:3] if colour else kelvin(temp)
    if kind == 'AREA':
        l.shape = 'RECTANGLE'; l.size, l.size_y = size if isinstance(size, (tuple, list)) else (size, size)
    else:
        l.shadow_soft_size = size
    if kind == 'SPOT': l.spot_size = math.radians(cone); l.spot_blend = blend
    ob = bpy.data.objects.new(l.name, l)
    p = m @ Vector(at)
    if aim is not None:
        ob.matrix_world = Matrix.Translation(p) @ ((m @ Vector(aim)) - p).to_track_quat('-Z', 'Y').to_matrix().to_4x4()
    else:
        ob.location = p
    link(ob, 'INTERIORS'); ob.lightgroup = group(no)
    return ob


def boards(b, x0, x1, y, z0, z1, mat, m, pitch=.115, axis='x'):
    """Tongue-and-groove lining: flat boards with a shadow groove between them."""
    n = max(1, round((x1 - x0) / pitch)); w = (x1 - x0) / n
    for i in range(n):
        a, c = x0 + i * w + .003, x0 + (i + 1) * w - .003
        if axis == 'x': b.box(a, c, y, y + .015, z0, z1, mat, m, skip=('y+', 'z-', 'z+'))
        else: b.box(y, y + .015, a, c, z0, z1, mat, m, skip=('z-', 'z+'))


def room(no, sp):
    g = geom(no, sp); m = L.bay_matrix(no); CEIL = ceiling(no)
    b = Mesh(f'Room {no:02d}')
    h = g['half'] - .06
    wall = M.plain(sp.get('wall', '#D9CDB0'), .7, name=f"Wall paint {sp.get('wall', '#D9CDB0').upper()}", var=.12)
    floor = M.wood(sp.get('floor', 'Dark oak') if isinstance(sp.get('floor'), str) else 'Dark oak')
    cc = sp.get('ceil', '#DEDACB'); white = M.plain(cc, .75, name='Ceiling paint ' + cc.upper(), var=.1); skirt = M.plain('#BDB6A2', .5, name='Skirting')
    y0 = FY + .05
    b.quad((-h, y0, .06), (h, y0, .06), (h, DEPTH, .06), (-h, DEPTH, .06), floor, m)
    b.quad((-h, y0, CEIL), (-h, DEPTH, CEIL), (h, DEPTH, CEIL), (h, y0, CEIL), white, m)
    if sp.get('boarded', no % 3 == 0):
        boards(b, -h, h, DEPTH, .06, CEIL, wall, m)
    else:
        b.quad((-h, DEPTH, .06), (h, DEPTH, .06), (h, DEPTH, CEIL), (-h, DEPTH, CEIL), wall, m)
    b.box(-h, h, DEPTH - .02, DEPTH, .06, .24, skirt, m)
    for s in (-1, 1):
        x = s * h
        b.add([(x, y0, .06), (x, DEPTH, .06), (x, DEPTH, CEIL), (x, y0, CEIL)], [(0, 1, 2, 3) if s > 0 else (3, 2, 1, 0)], wall, m)
    # display deck behind the glass
    dk = M.plain(sp.get('deck', '#8A7350'), .55, name=f"Display deck {sp.get('deck', '#8A7350').upper()}")
    for a, c in filter(None, (g['win'], g['win2'])):
        b.bevel_box(a + .02, c - .02, y0, y0 + DECK, g['sill'] - .05, g['sill'] - .005, dk, .004, m)
        b.box(a + .02, c - .02, y0 + DECK - .02, y0 + DECK, .06, g['sill'] - .05, dk, m)
    # inside of the wall over the window, so light does not leak
    b.box(-h, h, y0 - .02, y0, g['head'] + .02, CEIL, white, m)
    ob = b.to_object('INTERIORS')
    return ob, g


def track(b, no, x0, x1, y, z, n, aims, watts, temp, r, black=True):
    """Ceiling track with small spot heads. aims: list of local targets."""
    m = L.bay_matrix(no)
    body = M.plain('#101012' if black else '#E6E4DC', .4, name='Track light, black' if black else 'Track light, white')
    b.box(x0, x1, y - .016, y + .016, z - .03, z, body, m)
    face = M.glow(f'Spot lamp {temp}', temp=temp, strength=60, sample=False, camera=14)
    for i in range(n):
        x = x0 + (x1 - x0) * (i + .5) / n + r.uniform(-.05, .05); p = Vector((x, y, z - .10)); t = Vector(aims[i % len(aims)])
        q = (t - p).to_track_quat('-Z', 'Y').to_matrix().to_4x4()
        k = m @ Matrix.Translation(p) @ q
        b.lathe([(.030, -.055), (.036, -.05), (.036, .045), (.018, .06), (0, .06)], body, k, seg=14, cap=False)
        b.lathe([(0, -.045), (.028, -.045)], face, k, seg=12, cap=False)
        b.tube([(x, y, z - .02), (x, y, z - .10)], .008, body, m, seg=6)
        lamp(no, f'spot {i + 1}', tuple(p + (t - p).normalized() * .07), watts, temp, 'SPOT', aim=tuple(t), size=.025, cone=52, blend=.7)


def lighting(no, sp, g):
    """Default lighting by the kind of glow the survey saw after hours."""
    b = Mesh(f'Light fittings {no:02d}'); r = rng('fit', no); CEIL = ceiling(no)
    a, c = g['win'][0], (g['win2'] or g['win'])[1]; cx = (a + c) / 2; w = c - a; k = sp.get('glow', 'warm')
    front = [(cx - w * .3, .55, 1.2), (cx, .6, 1.1), (cx + w * .3, .55, 1.25)]
    wall = [(cx - w * .4, DEPTH - .1, 1.9), (cx + w * .1, DEPTH - .1, 2.0), (cx + w * .5, DEPTH - .1, 1.8)]
    if k in ('warm', 'medium', 'dim'):
        q = dict(warm=1.0, medium=.62, dim=.24)[k]; t = sp.get('temp', dict(warm=2850, medium=3000, dim=3100)[k])
        track(b, no, a + .1, c - .1, 1.05, CEIL - .02, 4 if k != 'dim' else 2, front, 17 * q, t, r)
        if k != 'dim': track(b, no, a, c, 2.3, CEIL - .02, 3, wall, 13 * q, t, r)
        lamp(no, 'fill', (cx, 1.9, 2.9), 10 * q, t, 'AREA', aim=(cx, 1.9, 0), size=(1.8, 1.2))
    elif k == 'bright':
        t = sp.get('temp', 3400)
        track(b, no, a + .1, c - .1, .95, CEIL - .02, 5, front, 20, t, r, black=False)
        lamp(no, 'ceiling', (cx, 1.8, CEIL - .06), 48, t, 'AREA', aim=(cx, 1.8, 0), size=(2.2, 1.4))
    elif k == 'cold':
        tube = M.glow('Fluorescent tube', temp=4700, strength=26, sample=False, camera=9)
        for y in (.9, 2.1):
            b.tube([(a + .15, y, CEIL - .09), (c - .15, y, CEIL - .09)], .014, tube, L.bay_matrix(no), seg=8)
            b.box(a + .1, c - .1, y - .05, y + .05, CEIL - .065, CEIL - .01, M.plain('#E6E4DC', .4, name='Track light, white'), L.bay_matrix(no))
            lamp(no, f'tube {y}', (cx, y, CEIL - .11), 36, 4600, 'AREA', aim=(cx, y, 0), size=(w * .85, .08))
    elif k == 'violet':
        lamp(no, 'violet strip', (cx, .42, g['sill'] + .10), 16, kind='AREA', aim=(cx, 1.2, 1.5), size=(w * .8, .04), colour='#8A3BFF')
        lamp(no, 'pink strip', (cx, 1.0, 1.0), 9, kind='AREA', aim=(cx, 1.5, 2.4), size=(w * .7, .04), colour='#FF4FC0')
        lamp(no, 'table lamp', (cx - w * .3, 1.35, 1.55), 9, 2500, size=.09)
        track(b, no, a + .1, c - .1, 1.2, CEIL - .02, 4, wall, 6, 3600, r, black=False)
    elif k == 'mixed':
        lamp(no, 'sill strip', (cx, FY + .12, g['sill'] + .05), 3, 3000, 'AREA', aim=(cx, .9, 1.5), size=(w * .85, .03))
        lamp(no, 'globe', (cx - w * .25, 1.7, 2.75), 34, 2650, size=.14)
        b.sphere((cx - w * .25, 1.7, 2.75), .135, M.glow('Opal globe', temp=2650, strength=16, sample=False, camera=2.6), L.bay_matrix(no), seg=24, rings=14)
        b.tube([(cx - w * .25, 1.7, 2.9), (cx - w * .25, 1.7, CEIL)], .006, M.plain('#101012', .4, name='Track light, black'), L.bay_matrix(no), seg=6)
        track(b, no, a + .3, c - .3, .75, 2.98, 5, front, 5, 3000, r)
        lamp(no, 'doorway', ((g['doorx'][0] + g['doorx'][1]) / 2, .55, 3.34), 1.2, 2700, size=.06)
    elif k == 'shuttered':
        lamp(no, 'behind the shutter', (cx, 1.7, 2.7), 60, 3000, 'AREA', aim=(cx, .3, 1.6), size=(1.8, 1.0))
    elif k == 'night':
        lamp(no, 'night light', (cx + w * .2, 2.6, 2.4), 3.0, 2500, size=.05)
    if b.f:
        ob = b.to_object('INTERIORS'); ob.lightgroup = group(no)


def build():
    sp = L.shops()
    coll('INTERIORS')
    for no in L.BAY:
        _, g = room(no, sp[no])
        lighting(no, sp[no], g)
