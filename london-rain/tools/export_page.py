"""Pack a layered shot for the browser: one small image per light group, a map
of depth / standing water / which light a pixel belongs to, and the AgX colour
table, so a page can switch every lamp on and off.

    python export_page.py shot01 outdir --levels levels.json [--width 864]
"""
import argparse
import json
import math
import os
import re
import sys

import cv2
import numpy as np

import darkroom as D

LUT = 32
LOG0, LOG1 = -12.0, 6.5


def survey():
    """Pier positions and lamp positions, read straight out of the scene's own source."""
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'lrn')
    t = open(os.path.join(src, 'layout.py'), encoding='utf-8').read(); i = t.index('N_BAYS'); j = t.index('N_BLOCK')
    ns = {}; exec(t[i:j], ns)
    lamps = {int(n): (float(x), float(y)) for n, x, y in re.findall(r"dict\(no=(\d), end='\w+', at=\((-?[\d.]+), (-?[\d.]+)\)", open(os.path.join(src, 'lamps.py'), encoding='utf-8').read())}
    return dict(ns['PIERS'], lamps=lamps)


def anchor(g, piers):
    """A point in the court that stands for a light group."""
    if g.startswith('gas'): return (*piers['lamps'][int(g[4:])], 4.5)
    if g.startswith('swag'): return (32.05, 13.42, 2.51, -9.91, -35.25)[int(g[5:]) - 1], 0.0, 5.45
    if g.startswith('shop'):
        no = int(g[5:]); s = 'N' if no % 2 == 0 else 'S'; i = (no - 2) // 2 if s == 'N' else (no - 1) // 2
        return .5 * (piers[s][i] + piers[s][i + 1]), 3.1 if s == 'N' else -3.1, 2.1
    return {'flats': (4.0, 3.3, 8.6), 'east end': (30.0, 2.9, 2.2), 'west end': (-34.0, 2.9, 2.2), 'sky': (60.0, -1.4, 29.0)}.get(g)


def owners(s, names, piers):
    """Index map: which light would you be touching here?"""
    x, y, z = [s.pos[..., i] for i in range(3)]
    ix = {n: i + 1 for i, n in enumerate(names)}
    out = np.zeros((s.h, s.w), np.uint8)
    side = np.abs(y) > 2.75
    far = s.depth > 300
    for n in names:
        if n.startswith('shop'):
            no = int(n[5:]); nside = no % 2 == 0; P = piers['N' if nside else 'S']; i = (no - 2) // 2 if nside else (no - 1) // 2
            m = side & ((y > 0) == nside) & (z > .25) & (z < 4.5) & (x > P[i + 1]) & (x < P[i])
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
    for n in names:                                       # lamps win over what is behind them, with a generous halo
        if n.startswith('gas') or n.startswith('swag'):
            m = (out == ix[n]).astype(np.uint8)
            if m.any(): out[cv2.dilate(m, np.ones((9, 9), np.uint8), iterations=2) > 0] = ix[n]
    return out


def strips(bases, out, piers):
    """The two unrolled sides: a wide picture each, and where every shop falls on it (0..1)."""
    r = []
    for b in bases:
        m = json.load(open(b + '.json')); PV = np.array(m['proj']) @ np.array(m['view']); side = 'N' if m['view'][0][0] > 0 else 'S'
        im = cv2.imread(b + '.png'); f = {'N': 'north.webp', 'S': 'south.webp'}[side]; cv2.imwrite(os.path.join(out, f), im, [cv2.IMWRITE_WEBP_QUALITY, 86])
        marks = []
        for i, (a, c) in enumerate(zip(piers[side], piers[side][1:])):
            q = PV @ np.array([(a + c) / 2, 3.17 if side == 'N' else -3.17, 1.5, 1.0]); marks.append([(2 if side == 'N' else 1) + 2 * i, round(float((q[0] / q[3] + 1) / 2), 4)])
        r.append(dict(f=f, side=side, w=im.shape[1], h=im.shape[0], marks=marks)); print(f, im.shape[1], 'x', im.shape[0], os.path.getsize(os.path.join(out, f)) // 1024, 'KB')
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('base'); ap.add_argument('out'); ap.add_argument('--levels', required=True); ap.add_argument('--width', type=int, default=864); ap.add_argument('--quality', type=int, default=80)
    ap.add_argument('--piers', help='json with N and S pier positions; read from the scene source if left out')
    ap.add_argument('--strips', nargs='*', default=[], help='developed base names of the two unrolled sides')
    o = ap.parse_args()
    os.makedirs(o.out, exist_ok=True)
    sc = json.load(open(o.levels)); lv = sc['levels']; look = sc['look']; piers = json.load(open(o.piers)) if o.piers else survey()
    s = D.Shot(o.base); W = o.width; H = round(s.h * W / s.w)
    M = D.white_balance(look['kelvin'], look.get('tint', 6)).T * 2 ** look['exposure']
    names = [n for n in s.g if s.g[n].max() > 1e-4]
    order = [g for note in sc['order'] for g in note]
    names.sort(key=lambda n: order.index(n) if n in order else -1 if n == 'sky' else 99)
    layers = []; total = 0
    for i, n in enumerate(names):
        k = lv.get(n, lv.get('*', 1.0))
        a = s.g[n] * k
        mist = s.mist({'*': 0.0, n: k}) * look['mist'] if n in s.sources else 0
        a = np.maximum((a + mist) @ M, 0)
        a = cv2.resize(a, (W, H), interpolation=cv2.INTER_AREA)
        scale = float(np.clip(np.percentile(a, 99.98), .02, 14.0))
        q = (np.sqrt(np.clip(a / scale, 0, 1)) * 255 + .5).astype(np.uint8)
        f = f"l{i:02d}.webp"; cv2.imwrite(os.path.join(o.out, f), q[..., ::-1], [cv2.IMWRITE_WEBP_QUALITY, o.quality]); sz = os.path.getsize(os.path.join(o.out, f)); total += sz
        p = anchor(n, piers); d = dict(name=n, file=f, scale=round(scale, 5))
        if p is not None:
            u, v, w = s.project(np.array([p], np.float32))
            u, v, w = float(u[0]) / s.w, float(v[0]) / s.h, float(w[0])
            vis = False
            if w > 0 and 0 < u < 1 and 0 < v < 1:
                r = np.linalg.norm(np.array(p) - s.eye); vis = bool(s.depth[int(v * s.h), int(u * s.w)] > r * .86) or n == 'sky'
            d.update(at=[round(u, 4), round(v, 4)], seen=vis, front=w > 0)
        layers.append(d)
    # map: red = standing water on the ground, green = log distance, blue = owner
    h2, w2 = H // 2, W // 2
    ground = (s.nrm[..., 2] > .8) & (s.pos[..., 2] < .25) & (s.depth < 300)
    wat = np.clip((s.puddle - .12) / .88, 0, 1) * .75 + .25
    r = cv2.resize((wat * ground).astype(np.float32), (w2, h2), interpolation=cv2.INTER_AREA)
    g = cv2.resize(np.clip(np.log2(np.clip(s.depth, .25, 250) / .25) / 10, 0, 1).astype(np.float32), (w2, h2), interpolation=cv2.INTER_AREA)
    b = cv2.resize(owners(s, names, piers), (w2, h2), interpolation=cv2.INTER_NEAREST)
    cv2.imwrite(os.path.join(o.out, 'map.png'), np.dstack([b, (g * 255).astype(np.uint8), (r * 255).astype(np.uint8)]), [cv2.IMWRITE_PNG_COMPRESSION, 9])
    # AgX as a strip of 32 slices, log2 input
    v = 2.0 ** (LOG0 + (LOG1 - LOG0) * np.arange(LUT) / (LUT - 1)); v[0] = 0
    R, G, B = np.meshgrid(v, v, v, indexing='ij')
    cube = np.stack([R, G, B], -1).astype(np.float32).transpose(1, 2, 0, 3)          # row = g, slice = b, column = r
    strip = D.View()(cube.reshape(LUT, LUT * LUT, 3).copy())
    cv2.imwrite(os.path.join(o.out, 'agx.png'), (strip[..., ::-1] * 255 + .5).astype(np.uint8), [cv2.IMWRITE_PNG_COMPRESSION, 9])
    PV = s.P @ s.V
    meta = dict(size=[W, H], layers=layers, eye=[round(float(q), 4) for q in s.eye], inv=[round(float(q), 7) for q in np.linalg.inv(PV).T.reshape(-1)], lut=LUT, log=[LOG0, LOG1], glow=look['glow'],
                order=sc['order'], fpx=round(float(s.P[1, 1]) * .5, 5), slope=[[round(float(q), 5) for q in s.V[i, :2]] for i in (0, 1, 2)])
    if o.strips: meta['strips'] = strips(o.strips, o.out, piers)
    json.dump(meta, open(os.path.join(o.out, 'shot.json'), 'w'), separators=(',', ':'))
    print(len(layers), 'layers', total // 1024, 'KB; seen:', [l['name'] for l in layers if l.get('seen')])


if __name__ == '__main__':
    main()
