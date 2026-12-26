"""Pack a layered shot for the browser: one small image per light group, a map
of depth / standing water / which light a pixel belongs to, and the AgX colour
table, so a page can switch every lamp on and off.

    python export_page.py shot01 outdir --levels levels.json [--width 864]
                          [--strips shot07 shot08] [--pictures 'shot03.png|caption|full' film.mp4 ...]

Also written: dark.jpg (the street before the first lamp, seen while the page
loads), still.jpg (everything lit, for browsers without WebGL), north.webp and
south.webp (the two sides unrolled) and pictures.js (the gallery; its captions
come from page/words.js unless one is given here).
"""
import argparse
import ast
import inspect
import json
import math
import os
import re
import shutil

import cv2
import numpy as np
from scipy.ndimage import map_coordinates

import darkroom as D

LUT = 32
LOG0, LOG1 = -12.0, 6.5
GAMMA = .25                                # layers are stored as fourth roots: the wet road is very dark, and VP8 has few steps down there
LUMA = np.array([.2126, .7152, .0722], np.float32)
HERE = os.path.dirname(os.path.abspath(__file__))
SRC, DATA = os.path.join(HERE, '..', 'src', 'lrn'), os.path.join(HERE, '..', 'data')


# --------------------------------------------------------------------------
# the plan of the court, read straight out of the scene's own source
# --------------------------------------------------------------------------
def survey():
    """Pier positions, lamp positions, the plane of the fronts and the hanging signs."""
    t = open(os.path.join(SRC, 'layout.py'), encoding='utf-8').read(); i = t.index('N_BAYS'); j = t.index('N_BLOCK')
    ns = {}; exec(t[i:j], ns)
    lamps = {int(n): (float(x), float(y)) for n, x, y in re.findall(r"dict\(no=(\d), end='\w+', at=\((-?[\d.]+), (-?[\d.]+)\)", open(os.path.join(SRC, 'lamps.py'), encoding='utf-8').read())}
    signs = json.load(open(os.path.join(DATA, 'signs.json'), encoding='utf-8'))['signs']
    return dict(ns['PIERS'], lamps=lamps, face=float(re.search(r'^FACE = ([\d.]+)', t, re.M)[1]), signs=[q for q in signs if q.get('fitted', True)])


def camera(name, w, h):
    """View and projection of a camera of src/lrn/light.py, for pictures that came without their .json."""
    tree = ast.parse(open(os.path.join(SRC, 'light.py'), encoding='utf-8').read())
    cams = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == 'CAMERAS')
    p, t, lens = next(v[:3] for k, v in cams.items() if k.startswith(name))
    f = np.subtract(t, p) / np.linalg.norm(np.subtract(t, p)); r = np.cross(f, (0, 0, 1.0)); r /= np.linalg.norm(r); R = np.stack([r, np.cross(r, f), -f])
    V = np.eye(4); V[:3, :3] = R; V[:3, 3] = -R @ np.array(p, float)
    big = max(w, h); P = np.diag([2 * big / w, 2 * big / h, -1, 1]) if lens < 0 else np.diag([2 * lens / 36 * big / w, 2 * lens / 36 * big / h, -1, 0.0])
    if lens < 0: P[0, 0] /= -lens; P[1, 1] /= -lens
    else: P[3, 2] = -1
    return V, P


def bay(no):
    """(side, index of its eastern pier) of a shop."""
    return ('N', (no - 2) // 2) if no % 2 == 0 else ('S', (no - 1) // 2)


def anchor(g, piers):
    """A point in the court that stands for a light group."""
    if g.startswith('gas'): return (*piers['lamps'][int(g[4:])], 4.5)
    if g.startswith('swag'): return (32.05, 13.42, 2.51, -9.91, -35.25)[int(g[5:]) - 1], 0.0, 5.45
    if g.startswith('shop'):
        s, i = bay(int(g[5:])); return .5 * (piers[s][i] + piers[s][i + 1]), 3.1 if s == 'N' else -3.1, 2.1
    return {'flats': (4.0, -3.3, 8.6), 'east end': (30.0, 2.9, 2.2), 'west end': (-34.0, 2.9, 2.2), 'sky': (60.0, -1.4, 29.0)}.get(g)


def owners(s, names, piers, lv):
    """Index map: which light would you be touching here?"""
    x, y, z = [s.pos[..., i] for i in range(3)]
    ix = {n: i + 1 for i, n in enumerate(names)}
    out = np.zeros((s.h, s.w), np.uint8)
    deep = np.abs(y); side = deep > 2.75; far = s.depth > 300
    for n in names:
        if n.startswith('shop'):
            sd, i = bay(int(n[5:])); P = piers[sd]
            m = side & ((y > 0) == (sd == 'N')) & (z > .25) & (z < 4.5) & (x > P[i + 1]) & (x < P[i])
        elif n.startswith('gas'):
            a = anchor(n, piers); m = (np.hypot(x - a[0], y - a[1]) < .42) & (z > .1)
        elif n.startswith('swag'):
            a = anchor(n, piers); m = (np.abs(x - a[0]) < 3.0) & (np.abs(y) < 3.0) & (z > 4.7) & (z < 6.6)
        elif n == 'flats': m = side & (z > 4.5) & (z < 19) & (np.abs(x) < 27.5)
        elif n == 'east end': m = (x > 27.5) & (z > .3) & ~far
        elif n == 'west end': m = (x < -28.5) & (z > .3) & ~far
        elif n == 'sky': m = far
        else: continue
        out[m] = ix[n]
    own = out.copy()                                      # a ring only ever goes on the lamp, the chandelier or the glass itself
    for n in names:
        if n.startswith('shop'):
            sd, i = bay(int(n[5:])); m = own == ix[n]; g = m & (z > .7) & (z < 3.6) & (x > piers[sd][i + 1] + .32) & (x < piers[sd][i] - .32)
            if g.sum() > 40: own[m & ~g] = 0
    for q in piers.get('signs', []):                      # a hanging sign belongs to the shop named on it, which may be either side of the pier
        n = f"shop {q['no']:02d}"; sd, i = q['pier'][0], int(q['pier'][1:]); d = piers['face'] - deep
        if n in ix: out[(np.abs(x - piers[sd][i]) < .32) & ((y > 0) == (sd == 'N')) & (d > .06) & (d < q['out'] + q['size'][0] + .12) & (z > q['z'] - .06) & (z < q['bar'] + .2)] = ix[n]
    for sd in 'NS':                                       # whatever else sticks out of a front goes with the bay it is in
        for i, (a, b) in enumerate(zip(piers[sd], piers[sd][1:])):
            n = f"shop {(2 if sd == 'N' else 1) + 2 * i:02d}"
            if n in ix: out[(out == 0) & (deep > 1.9) & ((y > 0) == (sd == 'N')) & (z > .25) & (z < 4.5) & (x > b) & (x <= a)] = ix[n]
    halo = np.full(out.shape, .014 * s.w, np.float32)     # lamps win over what is behind them, a little beyond their edges; the nearest one where two meet
    for n in names:
        if n.startswith(('gas', 'swag')) and (own == ix[n]).any():
            d = cv2.distanceTransform((own != ix[n]).astype(np.uint8), cv2.DIST_L2, 5); m = d < halo; out[m] = ix[n]; halo[m] = d[m]
    own[own != out] = 0                                   # not where a sign or a lamp hangs in front
    # the wet road belongs, spot by spot, to the lamp that would shine there most
    road = (s.nrm[..., 2] > .8) & (z < .25) & (s.depth < 300) & (out == 0); best = np.full(out.shape, 1e-4, np.float32); who = np.zeros_like(out)
    for n in names:
        if n in ('city', 'landmarks', 'walk'): continue
        a = cv2.GaussianBlur(s.g[n] @ LUMA * np.float32(lv.get(n, lv.get('*', 1.0))), (0, 0), .005 * s.w); m = a > best; best[m] = a[m]; who[m] = ix[n]
    out[road] = who[road]
    return out, own


# --------------------------------------------------------------------------
# what the page will make of the layers
# --------------------------------------------------------------------------
class Table:
    """The AgX view as the page has it: a cube of LUT steps over log2 light."""

    def __init__(self):
        v = 2.0 ** (LOG0 + (LOG1 - LOG0) * np.arange(LUT) / (LUT - 1)); v[0] = 0
        R, G, B = np.meshgrid(v, v, v, indexing='ij')
        cube = np.stack([R, G, B], -1).astype(np.float32).transpose(1, 2, 0, 3)      # row = g, slice = b, column = r
        self.strip = (D.View()(cube.reshape(LUT, LUT * LUT, 3).copy()) * 255 + .5).astype(np.uint8)
        self.cube = self.strip.reshape(LUT, LUT, LUT, 3).astype(np.float32) / 255

    def __call__(self, c):
        e = np.clip((np.log2(np.maximum(c, 1e-6)) - LOG0) / (LOG1 - LOG0), 0, 1) * (LUT - 1)
        at = np.stack([e[..., 1], e[..., 2], e[..., 0]]).reshape(3, -1)
        return np.stack([map_coordinates(self.cube[..., k], at, order=1) for k in range(3)], -1).reshape(c.shape)

    def write(self, path):
        cv2.imwrite(path, self.strip[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 9])


def develop(c, table, glow, boost):
    """The page's last shader without rain: glow, exposure, vignette, colour table. Keep the two alike."""
    b = sum(k * cv2.GaussianBlur(c, (0, 0), .55 * 2 ** l) for l, k in ((2, .30), (3.4, .25), (5, .20), (6.4, .15), (7.6, .10)))
    h, w = c.shape[:2]; y, x = np.mgrid[0:h, 0:w].astype(np.float32); r = ((x + .5) / w - .5) ** 2 + ((y + .5) / h - .5) ** 2
    return table((c * (1 - glow) + b * glow) * 2.0 ** boost * (1 - .34 * np.clip(r * 2, 0, 1) ** 1.2)[..., None])


def shine(a, mine, taken, gap):
    """Brightest spot of a light inside what belongs to it, clear of the rings that are already there: (x, y) or None."""
    h, w = mine.shape; m = mine.astype(np.float32)
    if m.sum() < 14: return None
    k = cv2.erode(m, np.ones((5, 5))); m = k if k.sum() > 40 else m                 # not on the very edge
    sg = w * .006; l = cv2.GaussianBlur((a @ LUMA) * m, (0, 0), sg) / np.maximum(cv2.GaussianBlur(m, (0, 0), sg), .05) * (m > .5)
    x, y = np.meshgrid(np.arange(w) / w, np.arange(h) / h); top = l.max()
    l = l * ((x > .03) & (x < .97) & (y > .03))
    for u, v in taken: l = l * (np.hypot(x - u, (y - v) * h / w) > gap)
    if l.max() < .3 * top: return None                    # only its dim edge is free: better no ring than a wrong one
    j, i = np.unravel_index(int(l.argmax()), l.shape); return i, j


# --------------------------------------------------------------------------
# pictures
# --------------------------------------------------------------------------
def strips(bases, out, piers):
    """The two unrolled sides: a wide picture each, and where every shop falls on it: [number, middle, width] with the whole picture as 1."""
    r = []
    for b in bases:
        im = cv2.imread(b + '.png'); h, w = im.shape[:2]
        if os.path.exists(b + '.json'): m = json.load(open(b + '.json')); V, P = np.array(m['view']), np.array(m['proj'])
        else: V, P = camera(re.search(r'(\d\d)[^\d]*$', os.path.basename(b))[1], w, h)
        side = 'N' if V[0][0] > 0 else 'S'; face = piers.get('face', 3.17) * (1 if side == 'N' else -1)
        u = lambda x: float((lambda q: (q[0] / q[3] + 1) / 2)(P @ V @ np.array([x, face, 1.5, 1.0])))
        ends = sorted((u(piers[side][0] + .62), u(piers[side][-1] - .62)))              # nothing was built beyond the last piers: end the picture there
        x0, x1 = max(0, round(ends[0] * w)), min(w, round(ends[1] * w)); im = im[:, x0:x1]; k = lambda x: (u(x) * w - x0) / (x1 - x0)
        f = {'N': 'north.webp', 'S': 'south.webp'}[side]; cv2.imwrite(os.path.join(out, f), im, [cv2.IMWRITE_WEBP_QUALITY, 88])
        marks = [[(2 if side == 'N' else 1) + 2 * i, round((k(a) + k(c)) / 2, 4), round(abs(k(a) - k(c)), 4)] for i, (a, c) in enumerate(zip(piers[side], piers[side][1:]))]
        r.append(dict(f=f, side=side, w=im.shape[1], h=im.shape[0], marks=marks)); print(f, im.shape[1], 'x', im.shape[0], os.path.getsize(os.path.join(out, f)) // 1024, 'KB')
    return sorted(r, key=lambda q: q['side'])


def pictures(items, out):
    """pictures.js for a list of 'file|caption|class'. The two digits of the camera at the end of a file name choose the
    caption in words.js; camera 06 is the view from the air, which goes with the walk. Films (.mp4) get a poster."""
    shots, air, used = [], None, set(); q = lambda v: json.dumps(v, ensure_ascii=False)
    for it in items:
        path, cap, cls = (it.split('|') + ['', ''])[:3]; stem, ext = os.path.splitext(os.path.basename(path)); film = ext.lower() in ('.mp4', '.webm')
        no = re.search(r'(\d\d)\D*$', stem); no = 'film' if film else no[1] if no else stem; f = 'v' + re.sub(r'\W+', '-', no)
        while f in used: f += 'x'                                                    # two pictures from one camera
        used.add(f)
        cap = q(cap) if cap else f'(WORDS.views||{{}})[{q(no)}]||""'
        if film:
            shutil.copy(path, os.path.join(out, f + ext.lower()))
            v = cv2.VideoCapture(path); n = v.get(cv2.CAP_PROP_FRAME_COUNT); v.set(cv2.CAP_PROP_POS_FRAMES, int(n * .82)); ok, im = v.read(); assert ok, path
        else: im = cv2.imread(path)
        assert im is not None, path
        h, w = im.shape[:2]; e = dict(f=f + (ext.lower() if film else '.jpg'), w=[w, h])
        if film: e['v'] = f + '.jpg'
        else:
            e['s'] = f + '-s.jpg'; k = min(1, 960 / w)
            cv2.imwrite(os.path.join(out, e['s']), cv2.resize(im, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 86, cv2.IMWRITE_JPEG_PROGRESSIVE, 1])
        cv2.imwrite(os.path.join(out, f + '.jpg'), im, [cv2.IMWRITE_JPEG_QUALITY, 91, cv2.IMWRITE_JPEG_PROGRESSIVE, 1])
        e['c'] = cls or ('full' if w > h * 1.2 else ''); e['t'] = cap
        if no == '06': air = e
        else: shots.append(e)
    tall = [e for e in shots if not e['c']]
    if len(tall) % 2 and len(tall) > 2:                                              # an odd one out: put the last three in one row
        for e in tall[-3:]: e['c'] = 'third'
    js = lambda e: '{' + ', '.join(f'{k}: {v if k == "t" else q(v)}' for k, v in e.items()) + '}'
    with open(os.path.join(out, 'pictures.js'), 'w', encoding='utf-8') as o:
        o.write('\n// The pictures of this edition, written by tools/export_page.py.\nWORDS.shots = [\n  ' + ',\n  '.join(map(js, shots)) + '\n];\n' + (f'WORDS.aerial = {js(air)};\n' if air else ''))
    print('pictures', [e['f'] for e in shots] + ([air['f']] if air else []))


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('base'); ap.add_argument('out'); ap.add_argument('--levels', required=True); ap.add_argument('--width', type=int, default=864); ap.add_argument('--quality', type=int, default=80)
    ap.add_argument('--piers', help='json with N and S pier positions; read from the scene source if left out')
    ap.add_argument('--strips', nargs='*', default=[], help='developed base names of the two unrolled sides')
    ap.add_argument('--pictures', nargs='*', default=[], help="gallery files, each 'file' or 'file|caption|class'")
    o = ap.parse_args()
    os.makedirs(o.out, exist_ok=True)
    sc = json.load(open(o.levels)); lv = sc['levels']; look = sc['look']; piers = json.load(open(o.piers)) if o.piers else survey()
    s = D.Shot(o.base); W = o.width; H = round(s.h * W / s.w); path = lambda f: os.path.join(o.out, f)
    if look.get('ground', 1) != 1: s.g = {k: s.dodge(v, look['ground']) for k, v in s.g.items()}
    film = {k: look.get(k, v.default) for k, v in inspect.signature(D.finish).parameters.items() if k in ('exposure', 'kelvin', 'tint', 'saturation')}      # what the score leaves out is as in the darkroom
    M = D.white_balance(film['kelvin'], film['tint']).T * 2 ** film['exposure'] @ (film['saturation'] * np.eye(3) + (1 - film['saturation']) * np.outer(LUMA, np.ones(3))).astype(np.float32)
    order = [g for note in sc['order'] for g in note]; boost = look.get('dark_boost', 1.1)
    names = sorted(s.g, key=lambda n: order.index(n) if n in order else -1 if n == 'sky' else 99)
    table = Table(); table.write(path('agx.png'))
    own, mine = [cv2.resize(m, (W, H), interpolation=cv2.INTER_NEAREST) for m in owners(s, names, piers, lv)]
    pos = cv2.resize(s.pos, (W, H), interpolation=cv2.INTER_NEAREST)
    layers = {}; total = 0; art = {}
    for i, n in enumerate(names):
        k = lv.get(n, lv.get('*', 1.0))
        mist = s.mist({'*': 0.0, n: k}) * look['mist'] if n in s.sources else 0
        a = cv2.resize(np.maximum((s.g[n] * k + mist) @ M, 0), (W, H), interpolation=cv2.INTER_AREA); d = layers[n] = dict(name=n)
        if n == 'sky':
            sky = a; dim = table(sky * 2 ** boost)
            cv2.imwrite(path('dark.jpg'), (develop(sky, table, look['glow'], boost)[..., ::-1] * 255 + .5).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 90])
        gain = cv2.GaussianBlur(np.abs(table((sky + a) * 2 ** boost) - dim).max(-1), (0, 0), W * .004) if n != 'sky' else np.ones((H, W))
        seen, most = np.percentile(gain, 99.8) * 255, gain.max() * 255
        if n == 'sky' or seen > 2 or most > 8:                                      # a light behind the camera that changes nothing here needs no image, a faint one no fine one
            scale = float(np.clip(np.percentile(a, 99.98), .001, 14.0)); f = f'l{i:02d}.webp'
            q = (np.clip(a / scale, 0, 1) ** GAMMA * 255 + .5).astype(np.uint8)
            cv2.imwrite(path(f), q[..., ::-1], [cv2.IMWRITE_WEBP_QUALITY, o.quality if seen > 20 or most > 60 else o.quality - 25]); total += os.path.getsize(path(f)); d.update(file=f, scale=round(scale, 6))
        art[n] = (a, gain)
    # where to touch: a ring on the brightest visible spot of every light that has one, nearest things first
    rings = []; size = {n: int((mine == i + 1).sum()) for i, n in enumerate(names)}
    for n in sorted(names, key=lambda n: (0 if n == 'gas 2' else 1 if n == 'swag 3' else 2 if n[:4] in ('gas ', 'swag') else 3 if n[:4] == 'shop' else 4, -size[n])):
        d = layers[n]; p = anchor(n, piers); a, gain = art[n]; m = mine == names.index(n) + 1; at = None
        if n != 'sky' and d.get('file'):
            for q in ([m & (pos[..., 1] < 0), m] if n == 'flats' else [m] if size[n] > .0009 * W * H or n[:4] != 'shop' else []):      # the story of the flats is about the south side
                at = shine(a, q, rings, .056)
                if at and gain[at[1], at[0]] * 255 >= 14: break
                at = None
            if at: rings.append((at[0] / W, at[1] / H)); d['ring'] = 1
            else: at = shine(a, m, [], 0)
            if at and gain[at[1], at[0]] * 255 < 6: at = None                        # it is in the picture, but too faint to be seen
        if at: d['at'] = [round(at[0] / W, 4), round(at[1] / H, 4)]; p = [float(q) for q in pos[at[1], at[0]]]
        if p is not None:
            v = s.V[:3, :3] @ np.array(p, np.float32) + s.V[:3, 3]
            d.update(p=[round(float(q), 2) for q in p], pan=round(float(v[0]) / max(1.0, math.hypot(v[0], v[2])), 2))
    # map: red = standing water on the ground, green = log distance, blue = owner
    h2, w2 = H // 2, W // 2
    ground = (s.nrm[..., 2] > .8) & (s.pos[..., 2] < .25) & (s.depth < 300)
    wat = np.clip((s.puddle - .12) / .88, 0, 1) * .75 + .25
    r = cv2.resize((wat * ground).astype(np.float32), (w2, h2), interpolation=cv2.INTER_AREA)
    g = cv2.resize(np.clip(np.log2(np.clip(s.depth, .25, 250) / .25) / 10, 0, 1).astype(np.float32), (w2, h2), interpolation=cv2.INTER_AREA)
    b = cv2.resize(own, (w2, h2), interpolation=cv2.INTER_NEAREST)
    cv2.imwrite(path('map.png'), np.dstack([b, (g * 255).astype(np.uint8), (r * 255).astype(np.uint8)]), [cv2.IMWRITE_PNG_COMPRESSION, 9])
    # everything lit, in the rain, for browsers that cannot do it themselves
    still = D.picture(s, D.View(), lv, rain=look['rain'], mist=look['mist'], glow=look['glow'], **film)
    cv2.imwrite(path('still.jpg'), cv2.resize(still, (W, H), interpolation=cv2.INTER_AREA)[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 88])
    PV = s.P @ s.V; flat = lambda m: [round(float(q), 7) for q in m.T.reshape(-1)]
    meta = dict(size=[W, H], layers=list(layers.values()), eye=[round(float(q), 4) for q in s.eye], inv=flat(np.linalg.inv(PV)), pv=flat(PV), lut=LUT, log=[LOG0, LOG1], glow=look['glow'], boost=boost,
                order=sc['order'], fpx=round(float(s.P[1, 1]) * .5, 5), slope=[[round(float(q), 5) for q in s.V[i, :2]] for i in (0, 1, 2)])
    if o.strips: meta['strips'] = strips(o.strips, o.out, piers)
    json.dump(meta, open(path('shot.json'), 'w'), separators=(',', ':'))
    if o.pictures: pictures(o.pictures, o.out)
    print(len(names), 'lights,', sum('file' in d for d in layers.values()), 'layers', total // 1024, 'KB')
    print('rings', [n for n, d in layers.items() if d.get('ring')]); print('seen', [n for n, d in layers.items() if 'at' in d and not d.get('ring')])


if __name__ == '__main__':
    main()
