"""Small things to find. Half of them belong to the history of the street.

* A cake, with one slice cut, in a lit first-floor window on the south side:
  in December 1923 a poet gave a small Christmas party in a flat up there.
* A gramophone in a lit window on the north side, where a 1930s dance-band
  singer had rooms.
* A pale cloaked figure on the south roof, under an umbrella: an actress who
  lived in the block liked to walk up there and called it walking on the ramparts.
* Five marbles on the paving outside no. 9, about where the doorstep of a
  lodging house stood in 1764. The eight-year-old lodger played marbles.
* A cat keeping dry in a doorway.
The rest are toys and trinkets in the windows, and one umbrella.
"""
import math

from mathutils import Vector

from . import facade as F
from . import layout as L
from . import mats as M
from .core import Mesh, R, S, T, bezier, coll, kelvin, link, rng, srgb
from .shopfront import FY, geom
from .street import z_at


def _flat(side, group, floor):
    """Matrix at the sill of a flat window, looking in from the court."""
    g = F.groups(side)[group]; k = F.lights(g, 1 if side == 'N' else -1)[(g['n'] - 1) // 2]
    return L.side_matrix(side, 0, L.WALL) @ T(k + g['lw'] / 2, F.REVEAL + .20, F.STOREYS[side]['floors'][floor]['sill'] + .03)


def _light_on(ob, at, watts, temp=2500, group='flats', size=.03):
    """A small warm lamp that lights one thing only, so that it can be recognised from the street."""
    import bpy
    d = bpy.data.lights.new('L on ' + ob.name, 'POINT'); d.energy, d.color, d.shadow_soft_size = watts, kelvin(temp), size
    l = link(bpy.data.objects.new('L on ' + ob.name, d), 'LITTLE THINGS'); l.location = at; l.lightgroup = group
    l.visible_camera = l.visible_glossy = l.visible_transmission = False
    c = bpy.data.collections.new('Only ' + ob.name); c.objects.link(ob); l.light_linking.receiver_collection = c


def cake():
    b = Mesh('Christmas cake, one slice gone'); m = _flat('S', 1, 0)
    ice = M.plain('#EFEBDD', .35, name='Royal icing', var=.05); crumb = M.plain('#3B1D10', .9, name='Fruit cake'); plate = M.plain('#E9E6DC', .15, name='China, white', var=.03)
    rib = M.plain('#8E1620', .5, name='Ribbon, red'); steel = M.metal('Table silver', '#CFCFCB', .18)
    b.box(-.30, .30, -.02, .24, -.03, .0, M.wood(), m)
    b.lathe([(.05, 0), (.045, .012), (.018, .03), (.016, .10), (.022, .112), (.018, .124), (.018, .185), (.10, .20), (.155, .207), (.157, .213), (.0, .211)], plate, m @ T(-.02, .10, 0), seg=36)
    a0, n = math.radians(48), 40                              # the cut slice opens towards the street
    pts = [(.118 * math.cos(-math.pi / 2 + a0 / 2 + (2 * math.pi - a0) * i / n), .118 * math.sin(-math.pi / 2 + a0 / 2 + (2 * math.pi - a0) * i / n)) for i in range(n + 1)]
    k = m @ T(-.02, .10, .213) @ R('Z', 38)
    b.add([(x, y, .002) for x, y in pts] + [(x, y, .088) for x, y in pts], [(i, i + 1, n + 2 + i, n + 1 + i) for i in range(n)], ice, k, smooth=True)
    b.add([(x, y, .021) for x, y in [(px * 1.012, py * 1.012) for px, py in pts]] + [(px * 1.012, py * 1.012, .047) for px, py in pts], [(i, i + 1, n + 2 + i, n + 1 + i) for i in range(n)], rib, k, smooth=True)
    b.add([(0, 0, .088)] + [(x, y, .088) for x, y in pts], [(0, i + 1, i + 2) for i in range(n)], ice, k)
    for q in (pts[0], pts[-1]):
        b.add([(0, 0, .002), (q[0], q[1], .002), (q[0], q[1], .078), (0, 0, .078)], [(0, 1, 2, 3), (3, 2, 1, 0)], crumb, k)
        b.add([(0, 0, .078), (q[0], q[1], .078), (q[0], q[1], .088), (0, 0, .088)], [(0, 1, 2, 3), (3, 2, 1, 0)], ice, k)
    r = rng('holly')
    for i in range(3): b.sphere((.012 * math.cos(i * 2.1), .012 * math.sin(i * 2.1), .094), .0065, rib, k, seg=10, rings=6)
    lf = M.plain('#1E4A2A', .35, name='Holly leaf')
    for i in range(4):
        q = k @ T(0, 0, .090) @ R('Z', 40 + i * 90 + r.uniform(-15, 15))
        b.add([(.008, 0, 0), (.022, -.010, .003), (.044, 0, .006), (.022, .010, .003)], [(0, 1, 2, 3)], lf, q)
    b.box(-.012, .012, -.10, .02, .002, .004, steel, m @ T(.19, .10, .0) @ R('Z', 24)); b.bevel_box(-.010, .010, .02, .11, .0, .012, M.plain('#EDE4C8', .3, name='Bone handle'), .003, m @ T(.19, .10, .0) @ R('Z', 24))
    b.lathe([(.055, 0), (.075, .010), (.076, .013), (0, .008)], plate, m @ T(-.22, .11, 0), seg=28)
    _light_on(b.to_object('LITTLE THINGS'), m @ Vector((.16, -.12, .58)), 13)


def gramophone():
    b = Mesh('Gramophone by the window'); m = _flat('N', 5, 1) @ T(0, .06, 0) @ R('Z', 38)
    oak = M.wood('Oak, honey', '#7A4C24', '#4A2A12'); brass = M.gold('Brass', rough=.22, col='#C9A24A'); black = M.plain('#0B0B0C', .25, name='Shellac', var=.05)
    b.box(-.40, .40, -.12, .26, -.03, 0, oak, m)
    b.bevel_box(-.17, .17, -.16, .18, .0, .035, oak, .008, m); b.bevel_box(-.155, .155, -.145, .165, .035, .13, oak, .006, m); b.bevel_box(-.17, .17, -.16, .18, .13, .150, oak, .008, m)
    b.lathe([(.128, 0), (.130, .003), (.128, .006), (.0, .006)], black, m @ T(0, .01, .155), seg=48); b.lathe([(.042, 0), (.042, .0008)], M.plain('#7C1420', .5, name='Record label'), m @ T(0, .01, .1615), seg=28)
    neck = bezier((.0, .15, .17), (.0, .26, .30), (-.02, .20, .42), (-.03, .06, .46), 14)
    b.tube(neck, [.012 + .020 * (i / 14) ** 1.5 for i in range(15)], brass, m, seg=14)
    axis = m @ T(-.03, .06, .46) @ R('Z', 8) @ R('X', 78)
    prof = [(.032 + .20 * t ** 2.4, .30 * t) for t in [i / 14 for i in range(15)]]
    n = 27                                                        # fluted morning-glory horn
    v = []
    for rr, z in prof:
        for k in range(n * 2):
            a = math.pi * k / n; v.append((rr * (1 + .055 * (rr / .23) * (1 if k % 2 else -1)) * math.cos(a), rr * (1 + .055 * (rr / .23) * (1 if k % 2 else -1)) * math.sin(a), z))
    w = n * 2
    b.add(v, [(i * w + k, i * w + (k + 1) % w, (i + 1) * w + (k + 1) % w, (i + 1) * w + k) for i in range(14) for k in range(w)], brass, axis, smooth=True)
    b.tube([(.155, .02, .08), (.215, .02, .08), (.215, .02, .03), (.25, .02, .03)], .006, brass, m, seg=8)
    _light_on(b.to_object('LITTLE THINGS'), _flat('N', 5, 1) @ Vector((-.16, -.11, .50)), 6)


def cloak(x=25.5):
    """Someone out for a walk along the leads, under an umbrella, where the
    south roof ends: from the middle of the court the moon is just beside her."""
    b = Mesh('Figure on the ramparts'); m = L.side_matrix('S', x, L.WALL + .02, 16.63) @ R('Z', 34)
    c = M.plain('#B9BCC0', .9, name='Grey wool', var=.25); n, h = 72, 34
    v = []
    for j in range(h + 1):
        t = j / h; z = 1.42 * t; rad = .30 * (1 - t) ** 1.35 + .150 * (1 - abs(t - .86) * 1.1) + .02
        for k in range(n):
            a = 2 * math.pi * k / n
            fold = .11 * (1 - t) ** 1.1 * math.sin(9 * a + 2.2 * math.sin(2 * a) + 2.4 * t) + .06 * (1 - t) * math.sin(4 * a + 3 * t)
            r = rad * (1 + fold * 1.7); blow = .16 * (1 - t) ** 1.8 * (.6 + .4 * math.cos(a + .6))        # the wind has got under it
            v.append((r * math.cos(a) - blow * 1.6, r * .80 * math.sin(a) - blow * .35, z + (.10 * blow + .025 * math.sin(5 * a + 1)) * (1 - t)))
    b.add(v, [(j * n + k, j * n + (k + 1) % n, (j + 1) * n + (k + 1) % n, (j + 1) * n + k) for j in range(h) for k in range(n)], c, m, smooth=True)
    b.sphere((0, 0, 1.54), .108, c, m, seg=22, rings=16, squash=(.98, 1.02, 1.18)); b.sphere((-.050, -.020, 1.535), .076, M.plain('#CBB9A4', .7, name='Face in shadow'), m, seg=16, rings=12, squash=(.9, .85, 1.15))
    for q in (-1, 1): b.sphere((-.03 + .09 * q, .02 * q, .035), .05, M.plain('#17130F', .4, name='Boot leather'), m, seg=10, rings=8, squash=(1.7, .8, .7))
    b.bevel_box(-.55, .55, -.12, .42, -.075, .0, M.stone('Buff stone dressings', '#C3AC88', '#6E5B3E', .6), .012, L.side_matrix('S', x, L.WALL + .02, 16.63))      # the coping she stands on
    hand = (-.17, -.10, 1.18); b.tube([(-.02, -.12, 1.27), (-.11, -.15, 1.10), hand], [.052, .045, .030], c, m, seg=10)
    u = m @ T(*hand) @ R('Y', -9) @ R('X', 7); silk = M.paint('#101114', name='Umbrella silk, black', rough=.4, beads=1.0, wear=0, grime=.1); st = M.metal('Umbrella steel', '#B9B9B4', .25)
    b.tube([(0, 0, -.10), (0, 0, .98)], .006, st, u, seg=8); w, rings, ribs = [], 9, 8
    for i in range(rings + 1):
        t = i / rings; ro = .54 * math.sin(t * 1.18) / math.sin(1.18); zz = .95 - .30 * (1 - math.cos(t * 1.18)) / (1 - math.cos(1.18))
        for k in range(ribs * 6):
            a = 2 * math.pi * k / (ribs * 6); f = k % 6 / 6; dip = math.sin(math.pi * f)                    # cloth hangs in between the ribs
            w.append((ro * (1 - .085 * t * dip) * math.cos(a), ro * (1 - .085 * t * dip) * math.sin(a), zz + .030 * t * t * dip))
    q = ribs * 6
    b.add(w, [(i * q + k, i * q + (k + 1) % q, (i + 1) * q + (k + 1) % q, (i + 1) * q + k) for i in range(rings) for k in range(q)], silk, u, smooth=True)
    for k in range(ribs): a = 2 * math.pi * k / ribs; b.tube([(.02 * math.cos(a), .02 * math.sin(a), .62), (.27 * math.cos(a), .27 * math.sin(a), .87)], .0022, st, u, seg=4)
    b.to_object('LITTLE THINGS')


def marbles():
    """Five of them, where the old doorstep was."""
    b = Mesh('Marbles'); r = rng('marbles')
    glass = M.clear_glass('Marble glass', ior=1.5)
    for (dx, dy), col in zip(((0, 0), (.058, .031), (-.047, .066), (.021, -.083), (.187, -.052)), ('#2F6FB5', '#C4482C', '#E0B030', '#3C9A63', '#D8D4C6')):
        x, y = 10.02 + dx, -.31 + dy; rad = r.uniform(.0076, .0092); z = z_at(x, y) + rad - .0006
        b.sphere((x, y, z), rad, glass, seg=28, rings=18)
        core = M.plain(col, .35, name='Marble swirl ' + col, var=.02); q = T(x, y, z) @ R('Z', r.uniform(0, 360)) @ R('X', r.uniform(20, 70))
        for s in range(3):                                         # twisted ribbon inside
            p = [(rad * .42 * math.sin(t * math.pi) * math.cos(t * 5 + s * 2.1), rad * .42 * math.sin(t * math.pi) * math.sin(t * 5 + s * 2.1), rad * .84 * (2 * t - 1)) for t in [i / 16 for i in range(17)]]
            b.tube(p, rad * .10, core, q, seg=5)
    b.to_object('LITTLE THINGS')


def cat(no=14):
    """Sitting in the dry of a doorway, watching the rain."""
    g = geom(no); s = g['sgn']; x = (g['doorx'][0] + g['doorx'][1]) / 2 - s * .22
    m = L.bay_matrix(no) @ T(x, .52, .032) @ R('Z', 20 * s) @ S(1.04)
    b = Mesh('Cat keeping dry'); fur = M.plain('#5E4C3A', .75, name='Tabby fur, brown', var=.55); pale = M.plain('#CDBB9E', .8, name='Tabby fur, pale', var=.3); dark = M.plain('#241B14', .8, name='Tabby stripes', var=.2)
    b.sphere((0, .045, .105), .098, fur, m, seg=22, rings=14, squash=(.88, 1.05, 1.08)); b.sphere((0, .0, .175), .070, fur, m, seg=20, rings=14, squash=(.86, .92, 1.35))
    b.sphere((0, -.030, .150), .046, pale, m, seg=16, rings=10, squash=(.9, .7, 1.4))
    b.sphere((0, -.022, .287), .052, fur, m, seg=22, rings=14, squash=(1.04, .95, .90)); b.sphere((0, -.062, .272), .021, pale, m, seg=14, rings=8, squash=(1.1, .9, .75))
    for q in (-1, 1):
        b.add([(q * .049, -.016, .308), (q * .010, -.022, .330), (q * .038, .008, .320), (q * .040, -.022, .381)], [(0, 1, 3), (1, 2, 3), (2, 0, 3), (3, 1, 0), (3, 2, 1), (3, 0, 2)], fur, m)
        b.sphere((q * .0215, -.0635, .294), .0088, M.plain('#A9B84C', .06, name='Cat eye, green', var=0), m, seg=12, rings=8, squash=(1, .6, 1)); b.sphere((q * .0215, -.0688, .294), .0062, M.plain('#050505', .05, name='Pupil', var=0), m, seg=8, rings=6, squash=(.62, .6, 1.25))
        b.tube([(q * .030, -.028, .125), (q * .030, -.052, .055), (q * .030, -.060, .012)], [.021, .016, .015], fur, m, seg=10); b.sphere((q * .030, -.072, .012), .018, pale, m, seg=12, rings=8, squash=(.9, 1.25, .65))
        for w in range(3): b.tube([(q * .012, -.074, .271 + w * .003), (q * .058, -.080, .262 + w * .013)], .0004, pale, m, seg=3)
    b.tube([(.03, .12, .03), (.10, .10, .018), (.125, .02, .016), (.09, -.06, .016), (.03, -.095, .016)], [.019, .019, .018, .016, .011], fur, m, seg=10)
    for i in range(5):                                             # stripes over the back and round the tail
        z_ = .085 + .036 * i; w_ = .090 - .008 * i; b.tube([(w_ * math.sin(t_) * 1.0, .052 - .012 * i + .080 * math.cos(t_) * (1 - .09 * i), z_ + .018 * math.cos(t_)) for t_ in [(-1.25 + 2.5 * j / 10) for j in range(11)]], .0042, dark, m, seg=5)
    for q in (.2, .5, .8): b.sphere((.03 + .075 * math.sin(q * 3), .11 - .19 * q, .021), .0195, dark, m, seg=10, rings=6, squash=(.8, .5, .95))
    for q in (-1, 0, 1): b.tube([(q * .012, -.046, .336), (q * .015, -.020, .341)], .0024, dark, m, seg=5)
    _light_on(b.to_object('LITTLE THINGS'), m @ Vector((.16, -.62, .80)), 5.5, 2700, 'shop 14')


def _window_spot(no, u, depth, dz=0.0, turn=0.0):
    """A place on the display deck: u from 0 (left) to 1 (right) across the window."""
    g = geom(no); a, c = g['win']
    return L.bay_matrix(no) @ T(a + .1 + (c - a - .2) * u, FY + .08 + depth, g['sill'] + dz) @ R('Z', turn)


def block_toy(no=16):
    """A small orange toy built of blocks, with two square eyes."""
    b = Mesh('Orange block toy'); m = _window_spot(no, .60, .10, .0, 9); u = .0098
    o = M.plain('#B3431D', .42, name='Toy paint, orange', var=.05); k = M.plain('#191512', .3, name='Toy paint, black', var=0)
    c = lambda x0, x1, z0, z1, y0=-2.2, y1=2.2, mt=o: b.bevel_box(x0 * u, x1 * u, y0 * u, y1 * u, z0 * u, z1 * u, mt, .0011, m)
    c(-5, 5, 2, 9); c(-7, -5, 4, 6, -1.4, 1.4); c(5, 7, 4, 6, -1.4, 1.4)
    for x in (-4.4, -2.2, 1.2, 3.4): c(x, x + 1.0, 0, 2.05, -1.3, 1.3)
    for x in (-3.0, 2.0): c(x, x + 1.05, 5.4, 7.4, -2.42, -2.0, k)
    b.to_object('LITTLE THINGS')


def potato(no=16):
    """A soft toy potato leaning on the block toy's shoulder."""
    b = Mesh('Soft toy potato'); m = _window_spot(no, .685, .13, .034, -14) @ R('Y', -7)
    p = M.plain('#8C5F2B', .95, name='Plush, potato', var=.35); cord = M.plain('#6E4A28', .95, name='Corduroy, brown', var=.3); k = M.plain('#120D0A', .15, name='Bead eye', var=0)
    b.sphere((0, 0, .062), .056, p, m, seg=34, rings=24, squash=(.98, .74, 1.20)); b.sphere((.010, .004, .098), .040, p, m, seg=26, rings=18, squash=(1.0, .78, .95))
    for q in (-1, 1):
        b.sphere((q * .0150, -.0405, .073), .0036, k, m, seg=12, rings=8)
        b.tube([(q * .022, -.004, .010), (q * .024, -.012, -.014), (q * .024, -.034, -.022)], [.0110, .0105, .0095], cord, m, seg=10); b.sphere((q * .024, -.040, -.020), .0125, cord, m, seg=12, rings=8, squash=(.9, 1.2, .9))
    b.tube([(-.0085, -.0418, .064), (-.004, -.0425, .0605), (.0, -.0426, .0595), (.004, -.0425, .0605), (.0085, -.0418, .064)], .0009, k, m, seg=5)
    for i in range(6):
        a = i * 2.4; b.sphere((.034 * math.cos(a), -.030 + .008 * math.sin(a * 1.7), .058 + .040 * math.sin(a)), .0020, cord, m, seg=8, rings=5, squash=(1.3, .5, .8))
    b.to_object('LITTLE THINGS')


def daisy_ring(no=12):
    """An open ring box: white petals, warm centre."""
    b = Mesh('Daisy ring in its box'); m = _window_spot(no, .42, .045, .0, -6) @ S(1.3)
    box = M.plain('#1B2440', .7, name='Ring box leather', var=.2); vel = M.plain('#12323A', .95, name='Velvet, deep green-blue', var=.15); au = M.gold('Yellow gold', rough=.18, col='#E2B457'); wh = M.plain('#F7F4EA', .12, name='White enamel', var=0)
    b.bevel_box(-.027, .027, -.025, .025, 0, .020, box, .003, m); b.box(-.023, .023, -.021, .021, .020, .0212, vel, m); b.bevel_box(-.023, .023, -.003, .003, .021, .0245, vel, .001, m)
    lid = m @ T(0, .025, .021) @ R('X', -18); b.bevel_box(-.027, .027, 0, .014, 0, .050, box, .003, lid); b.box(-.023, .023, -.0004, .0, .004, .046, vel, lid)
    q = m @ T(0, 0, .0315) @ R('X', 90)
    b.tube([(.0088 * math.cos(a), .0088 * math.sin(a), 0) for a in [i * math.pi / 18 for i in range(36)]], .00085, au, q, seg=8, closed=True)
    f = m @ T(0, -.0015, .0415) @ R('X', 62)
    for ring, (nn, rr, ln, tw) in enumerate(((13, .0030, .0068, 0), (13, .0028, .0056, 13.8))):
        for i in range(nn):
            k = f @ R('Z', 360 * i / nn + tw) @ T(rr, 0, .0004 + ring * .0006) @ R('Y', -9 - ring * 7)
            b.sphere((ln / 2, 0, 0), ln / 2, wh, k, seg=10, rings=6, squash=(1, .30, .13))
    b.sphere((0, 0, .0010), .0029, au, f, seg=18, rings=10, squash=(1, 1, .6))
    for i in range(24):                                            # pollen, set on the golden angle
        a = i * 2.39996; rr = .00052 * math.sqrt(i); b.sphere((rr * math.cos(a), rr * math.sin(a), .0026), .00042, au, f, seg=6, rings=4)
    _light_on(b.to_object('LITTLE THINGS'), m @ Vector((-.05, -.10, .16)), .10, 3000, 'shop 12', .01)


def umbrella(at=(-2.72, -2.995), lean=10.0, turn=192.0):
    """Someone left an umbrella, furled, dripping, within easy reach."""
    b = Mesh('Umbrella, left for whoever needs it'); x, y = at
    m = T(x, y, z_at(x, y)) @ R('Z', turn) @ R('X', -lean)
    silk = M.paint('#7A0F22', name='Umbrella silk, dark rose', rough=.42, beads=1.0, wear=0, grime=.1); wd = M.wood('Malacca cane', '#8A4F24', '#5A2E12', .25); st = M.metal('Umbrella steel', '#B9B9B4', .25); au = M.gold('Brass', rough=.22, col='#C9A24A')
    b.lathe([(0, 0), (.0035, .004), (.0045, .05), (.0055, .062)], au, m, seg=12)
    n = 8; h = 26; v = []; w = n * 6
    for j in range(h + 1):
        t = j / h; rad = .010 + .026 * math.sin(math.pi * min(1, t * .62 + .06)) + .004 * t
        for k in range(w):
            a = 2 * math.pi * k / w; f = 1 + .30 * (.35 + .65 * t) * math.cos(n * a + 5.2 * t); v.append((rad * f * math.cos(a + 1.5 * t), rad * f * math.sin(a + 1.5 * t), .055 + .60 * t))
    b.add(v, [(j * w + k, j * w + (k + 1) % w, (j + 1) * w + (k + 1) % w, (j + 1) * w + k) for j in range(h) for k in range(w)], silk, m, smooth=True)
    b.lathe([(.024, .47), (.0265, .474), (.0265, .492), (.024, .496)], silk, m, seg=20)
    for k in range(n):
        a = 2 * math.pi * k / n + 1.5; b.sphere((.030 * math.cos(a), .030 * math.sin(a), .662), .0032, st, m, seg=8, rings=6)
    b.lathe([(.0055, .64), (.0055, .74), (.0095, .745), (.0095, .775), (.0085, .78)], st, m, seg=14)
    hook = [(0, 0, .775), (0, 0, .835)] + [(0, -.036 + .036 * math.cos(q), .835 + .036 * math.sin(q)) for q in [i * math.pi / 12 for i in range(1, 13)]] + [(0, -.072, .815)]
    b.tube(hook, .0095, wd, m, seg=14); b.sphere((0, -.072, .812), .0098, au, m, seg=12, rings=8)
    b.to_object('LITTLE THINGS')


def build():
    coll('LITTLE THINGS')
    for f in (cake, gramophone, cloak, marbles, cat, block_toy, potato, daisy_ring, umbrella):
        f()
