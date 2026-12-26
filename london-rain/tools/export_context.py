"""OpenStreetMap extract -> data/context.json (court frame, metres).

usage: python export_context.py <osm_merged.json> [dsm.tif dtm.tif]
Buildings with holes, heights from tags or LiDAR where given, the Thames,
trees, and the walking route from Cecil Court to the Royal Festival Hall.
Map data (c) OpenStreetMap contributors, ODbL.
"""
import heapq
import json
import math
import os
import sys

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import linemerge, polygonize, unary_union

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'context.json')
E0, N0 = 530030.0, 180747.0
ANG = math.radians(3.4); OX, OY = 0.0, 3.0
TR = Transformer.from_crs(4326, 27700, always_xy=True)
AREA = box(-330, -860, 900, 330)

# surveyed or published heights for things the map leaves blank (metres)
KNOWN = {'St Martin-in-the-Fields': 17.5, 'Charing Cross Railway Station': 14.0, 'London Coliseum': 21.0, 'National Gallery': 17.0,
         'Royal Festival Hall': 26.0, 'Charing Cross Police Station': 20.0, 'Somerset House': 23.0, 'Savoy Hotel': 36.0, 'London Trocadero': 26.0}

d = json.load(open(sys.argv[1])); N, W, R = d['N'], d['W'], d['R']
_c = {}


def pt(i):
    i = str(i)
    if i not in _c:
        if i not in N: return None
        e, n = TR.transform(N[i]['lon'], N[i]['lat'])
        x, y = e - E0 - OX, n - N0 - OY
        _c[i] = (x * math.cos(ANG) + y * math.sin(ANG), -x * math.sin(ANG) + y * math.cos(ANG))
    return _c[i]


def height(t, area, seed):
    for k in ('height', 'building:height'):
        try: return float(t[k].replace('m', '').strip()), float(t.get('min_height', '0').replace('m', '') or 0)
        except (KeyError, ValueError): pass
    base = 0.0
    if 'building:levels' in t:
        try: return float(t['building:levels'].split(';')[0]) * 3.45 + 1.8 + float(t.get('roof:levels', 0) or 0) * 2.4, base
        except ValueError: pass
    if t.get('name') in KNOWN: return KNOWN[t['name']], base
    j = (seed * 2654435761 % 1000) / 1000.0
    return (5.0 if area < 30 else 11.0 + 9.0 * j if area < 250 else 16.0 + 7.0 * j), base


def ring(p):
    return [[round(a, 2), round(b, 2)] for a, b in list(p.coords)[:-1]]


items = []


def add(poly, t, oid, part):
    for p in (poly.geoms if poly.geom_type == 'MultiPolygon' else [poly]):
        if p.is_empty or p.area < 6 or not p.intersects(AREA): continue
        p = p.simplify(.25)
        h, b = height(t, p.area, oid)
        items.append(dict(o=ring(p.exterior), i=[ring(q) for q in p.interiors if Polygon(q).area > 4], h=round(h, 1), b=round(b, 1), n=t.get('name', ''), p=part, id=oid))


def assemble(rel):
    outs, inn = [], []
    for m in rel['members']:
        if m['type'] != 'way' or str(m['ref']) not in W: continue
        q = [pt(k) for k in W[str(m['ref'])]['nodes']]
        if None in q or len(q) < 2: continue
        (inn if m.get('role') == 'inner' else outs).append(LineString(q))
    if not outs: return None
    po = unary_union(list(polygonize(unary_union(outs))))
    if inn:
        for q in polygonize(unary_union(inn)): po = po.difference(q)
    return po


water = []
for r in R.values():
    t = r.get('tags', {})
    if 'building' in t or 'building:part' in t:
        p = assemble(r)
        if p is not None and not p.is_empty: add(p.buffer(0), t, r['id'], 'building:part' in t)
    if t.get('natural') == 'water' or t.get('waterway') == 'riverbank':
        p = assemble(r)
        if p is not None: water.append(p)
for w in W.values():
    t = w.get('tags', {})
    q = [pt(k) for k in w['nodes']]
    if None in q or len(q) < 4: continue
    if 'building' in t or 'building:part' in t: add(Polygon(q).buffer(0), t, w['id'], 'building:part' in t)

# a building outline whose parts are mapped in 3D gives way to its parts
parts = [Polygon(i['o']).buffer(0) for i in items if i['p']]
keep = []
for i in items:
    if not i['p']:
        P = Polygon(i['o']).buffer(0); cov = sum(P.intersection(q).area for q in parts if q.intersects(P))
        if cov > .55 * P.area: continue
    keep.append(i)
items = keep

# the central blocks and corners of the court are modelled in full elsewhere
court = Polygon([(-43, -24), (40.5, -24), (40.5, 16.5), (-43, 16.5)])
for i in items:
    P = Polygon(i['o']).buffer(0)
    i['court'] = P.intersection(court).area > .5 * P.area

# --- walking graph
G = {}
FOOT = {'footway', 'pedestrian', 'steps', 'path', 'living_street', 'residential', 'service', 'unclassified', 'tertiary', 'secondary', 'primary', 'crossing', 'cycleway'}
for w in W.values():
    t = w.get('tags', {})
    if t.get('highway') not in FOOT or t.get('foot') == 'no' or t.get('access') in ('private', 'no') or t.get('indoor') == 'yes': continue
    ns = [k for k in w['nodes'] if pt(k)]
    for a, b in zip(ns, ns[1:]):
        L = math.dist(pt(a), pt(b)); G.setdefault(a, []).append((b, L)); G.setdefault(b, []).append((a, L))


def near(x, y):
    return min(G, key=lambda k: math.dist(pt(k), (x, y)))


def path(a, b):
    D = {a: 0.0}; prev = {}; Q = [(0.0, a)]
    while Q:
        c, u = heapq.heappop(Q)
        if u == b: break
        if c > D[u]: continue
        for v, L in G[u]:
            nd = c + L
            if nd < D.get(v, 1e18): D[v] = nd; prev[v] = u; heapq.heappush(Q, (nd, v))
    out = [b]
    while out[-1] != a: out.append(prev[out[-1]])
    return out[::-1], D[b]


def court_xy(lat, lon):
    e, n = TR.transform(lon, lat); x, y = e - E0 - OX, n - N0 - OY
    return x * math.cos(ANG) + y * math.sin(ANG), -x * math.sin(ANG) + y * math.cos(ANG)


VIA = [('Cecil Court', None, (0, 0)), ("St Martin's Lane", (51.51005, -0.12690), None), ('St Martin-in-the-Fields', (51.50893, -0.12715), None),
       ('Villiers Street', (51.50805, -0.12405), None), ('Golden Jubilee Bridge', (51.50703, -0.12220), None)]
pts = [xy or court_xy(*ll) for _, ll, xy in VIA]
route, stops, total = [], [dict(name=VIA[0][0], at=[0, 0], m=0)], 0.0
for k in range(len(pts) - 1):
    q, L = path(near(*pts[k]), near(*pts[k + 1])); total += L
    route += [[round(v, 1) for v in pt(i)] for i in q[(1 if route else 0):]]
    stops.append(dict(name=VIA[k + 1][0], at=route[-1], m=round(total)))
# last leg: the downstream footbridge, then the few steps to the hall
bridge = [pt(k) for k in W['4254120']['nodes']][::-1]
if math.dist(bridge[0], route[-1]) > math.dist(bridge[-1], route[-1]): bridge.reverse()
for a, b in zip(bridge, bridge[1:]): total += math.dist(a, b); route.append([round(v, 1) for v in b])
hall = court_xy(51.50592, -0.11740); total += math.dist(route[-1], hall); route.append([round(v, 1) for v in hall])
stops.append(dict(name='Royal Festival Hall', at=route[-1], m=round(total)))


def start_in_court(route, stops):
    """The map has no footway node inside the court, so the router sets off along
    the next street north. Begin on the court's own axis and count from its middle."""
    k = next(i for i, p in enumerate(route) if p[0] > 40 and abs(p[1]) < 3)
    ln = lambda q: sum(math.dist(a, b) for a, b in zip(q, q[1:]))
    off = ln(route[:k + 1]) - math.dist((0, 0), route[k])
    return [[-9.2, -.6], [0.0, 0.0]] + route[k:], [dict(s, m=round(s['m'] - off) if s['m'] else 0) for s in stops]


route, stops = start_in_court(route, stops); total = stops[-1]['m']

# the Thames: the extract only holds pieces of its banks, so close the shape
# between the two embankments across the area of interest
bank = [LineString([pt(k) for k in W[str(m['ref'])]['nodes']]) for m in R['28934']['members'] if m['type'] == 'way' and str(m['ref']) in W and None not in [pt(k) for k in W[str(m['ref'])]['nodes']]]
mid = LineString([pt(k) for k in W['857284757']['nodes'] if pt(k)])
river = mid.buffer(210, cap_style=2).intersection(AREA.buffer(60))
cells = [p for p in polygonize(unary_union([river.boundary] + bank)) if p.intersects(mid) and p.intersection(mid).length > 50]
water = [p for p in water if p.intersects(AREA)] + cells
print('river cells', len(cells), [round(p.area) for p in cells], 'banks', len(bank))

trees = []
for n in N.values():
    if n.get('tags', {}).get('natural') == 'tree':
        p = pt(n['id'])
        if p and AREA.contains(Point(p)): trees.append([round(p[0], 1), round(p[1], 1)])
wat = []
for p in water:
    p = p.intersection(AREA.buffer(200))
    for q in (p.geoms if hasattr(p, 'geoms') else [p]):
        if q.geom_type == 'Polygon' and q.area > 500: wat.append(ring(q.simplify(.5).exterior))
json.dump(dict(attribution='Map data (c) OpenStreetMap contributors, ODbL', buildings=items, water=wat, trees=trees, route=route, stops=stops), open(OUT, 'w'), separators=(',', ':'))
print(len(items), 'buildings', len(wat), 'water', len(trees), 'trees; route', round(total), 'm', stops, os.path.getsize(OUT) // 1024, 'KB')
