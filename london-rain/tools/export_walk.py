"""data/context.json -> page/walk.json: the footprints near the walk, trimmed
for the browser. Map data (c) OpenStreetMap contributors, ODbL."""
import json
import os
import sys

from shapely.geometry import LineString, Polygon, box
from shapely.validation import make_valid

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
d = json.load(open(os.path.join(R, 'data', 'context.json')))
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(R, 'page', 'walk.json')
route = LineString(d['route'])
x0, y0, x1, y1 = route.bounds
B = (round(x0 - 130), round(y0 - 180), round(x1 + 90), round(y1 + 205)); area = box(*B)          # a little taller than wide, like the frame it is drawn in


def rings(p, tol):
    p = make_valid(Polygon(p)).intersection(area).simplify(tol)
    flat = [q for g in (p.geoms if hasattr(p, 'geoms') else [p]) for q in (g.geoms if hasattr(g, 'geoms') else [g])]
    return [[[round(x), round(y)] for x, y in q.exterior.coords[:-1]] for q in flat if q.geom_type == 'Polygon' and q.area > 60]


b = [r for i in d['buildings'] if not i['p'] or i['h'] > 8 for r in rings(i['o'], 1.2)]
w = [r for p in d['water'] for r in rings(p, 1.5)]
stops = [dict(s, name=s['name'].replace("'", '\u2019')) for s in d['stops']]          # the page sets its apostrophes curly
json.dump(dict(box=B, b=b, water=w, route=[[round(x), round(y)] for x, y in route.simplify(1).coords], stops=stops), open(out, 'w'), separators=(',', ':'), ensure_ascii=False)
print(len(b), 'buildings', len(w), 'water', os.path.getsize(out) // 1024, 'KB')
