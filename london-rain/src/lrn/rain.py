"""Falling rain, splashes and drips, all as animated Geometry Nodes.

Everything loops through scene time, so scrubbing the timeline makes it rain.
Node group inputs (count, wind, length ...) are exposed on the modifiers.
"""
import math

import bpy
from mathutils import Vector

from .core import Mesh, coll, link, rng, T
from .mats import rain_control
from .nodes import Graph, V, material


# --------------------------------------------------------------------------
# materials
# --------------------------------------------------------------------------
def streak_material(name='Rain streak', opacity=.34):
    """A falling drop smeared by the shutter: mostly see-through, scatters
    light forwards, brightest against a lamp."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, g = material(name)
    tr = g.node('ShaderNodeBsdfTransparent')
    tl = g.bsdf('Translucent', Color=(1, 1, 1, 1))
    gl = g.bsdf('Glossy', Color=(1, 1, 1, 1), Roughness=.35)
    r = g.obj_random()
    body = g.mix_shader(.35, tl, gl)
    lw = g.node('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = .4
    edge = 1.0 - V(g, lw.outputs['Facing'])
    lp = g.node('ShaderNodeLightPath')
    seen = V(g, lp.outputs['Is Camera Ray']).max(V(g, lp.outputs['Is Glossy Ray']))
    g.surface(g.mix_shader(edge * opacity * (.45 + r * .55) * seen, V(g, tr.outputs[0]), body))
    return m


def drop_material(name='Water drop'):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, g = material(name)
    s = g.principled(Base_Color=(1, 1, 1, 1), Roughness=0.0, IOR=1.333, Transmission_Weight=1.0)
    t = g.node('ShaderNodeBsdfTransparent')
    lp = g.node('ShaderNodeLightPath')
    g.surface(g.mix_shader(V(g, lp.outputs['Is Shadow Ray']), s, V(g, t.outputs[0])))
    return m


# --------------------------------------------------------------------------
# source meshes
# --------------------------------------------------------------------------
def _hidden():
    c = coll('Rain parts (instanced)')
    c.hide_render = True
    c.hide_viewport = True
    return c


def streak_mesh():
    b = Mesh('rain streak')
    b.lathe([(0, -.5), (.45, -.40), (.5, -.1), (.38, .25), (0, .5)], streak_material(), seg=5, cap=False)
    return b.to_object(_hidden(), auto_smooth=None)


def splash_meshes(stages=6, variants=3):
    """Crown splashes: a flipbook of a few ages, several variants of each."""
    out = []
    c = coll('Splash stages', _hidden())
    c.hide_render = True
    mat = drop_material()
    for v in range(variants):
        for s in range(stages):
            r = rng('splash', v)
            t = (s + .5) / stages
            b = Mesh(f'splash {s:02d}-{v}')
            n = r.randint(9, 15)
            for k in range(n):
                a = 2 * math.pi * (k + r.uniform(-.25, .25)) / n
                sp = r.uniform(.55, 1.15); up = r.uniform(.7, 1.3)
                T_ = t * .17
                x = (.004 + .20 * sp * T_)
                z = .95 * up * T_ - 4.9 * T_ * T_
                if z < -.001: continue
                rad = r.uniform(.0006, .0016) * (1.15 - .4 * t)
                st = 1 + 1.6 * max(0, (.95 * up - 9.8 * T_))
                b.sphere((x * math.cos(a), x * math.sin(a), max(z, .0008)), rad, mat, seg=6, rings=4, squash=(1, 1, st))
            if t < .42:                       # crown wall
                h = .010 * math.sin(math.pi * min(1, t / .42)); R = .004 + .020 * t
                b.lathe([(R * .82, 0), (R * .95, h * .6), (R * 1.12, h)], mat, seg=14, cap=False)
            if .45 < t < .9:                  # rebound jet
                h = .020 * math.sin(math.pi * (t - .45) / .45)
                b.lathe([(.0022, 0), (.0012, h * .5), (.0009, h), (0, h * 1.08)], mat, seg=7, cap=False)
                b.sphere((0, 0, h * 1.3 + .002), .0014, mat, seg=7, rings=5)
            ob = b.to_object(c, auto_smooth=None)
            ob.data.name = ob.name
            out.append(ob)
    return c, stages, variants


# --------------------------------------------------------------------------
# geometry nodes
# --------------------------------------------------------------------------
class GN(Graph):
    """Geometry-node flavour of the expression graph."""

    def n(self, typ, **p):
        return self.node(typ, **p)

    def rand(self, lo, hi, seed, vec=False, idx=None):
        n = self.n('FunctionNodeRandomValue', data_type='FLOAT_VECTOR' if vec else 'FLOAT')
        n.inputs['Min'].default_value = lo; n.inputs['Max'].default_value = hi
        n.inputs['Seed'].default_value = seed
        if idx is not None: self.set(n.inputs['ID'], idx)
        return V(self, n.outputs[0])

    def index(self):
        return self.out(self.n('GeometryNodeInputIndex'))

    def time(self):
        n = self.n('GeometryNodeInputSceneTime')
        return V(self, n.outputs['Seconds'])


def _tree(name, ins):
    old = bpy.data.node_groups.get(name)
    if old: bpy.data.node_groups.remove(old)
    t = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    t.is_modifier = True
    t.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    for nm, ty, dv in ins:
        s = t.interface.new_socket(nm, in_out='INPUT', socket_type='NodeSocket' + ty)
        if dv is not None: s.default_value = dv
    t.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    g = GN(t)
    gi = g.n('NodeGroupInput'); go = g.n('NodeGroupOutput')
    I = {o.name: V(g, o) for o in gi.outputs if o.name}
    return t, g, I, go


def _inst(g, points, obj=None, collection=None, pick=None, rot=None, scale=None):
    n = g.n('GeometryNodeInstanceOnPoints')
    g.set(n.inputs['Points'], points)
    if obj is not None:
        o = g.n('GeometryNodeObjectInfo'); o.inputs['Object'].default_value = obj
        g.set(n.inputs['Instance'], V(g, o.outputs['Geometry']))
    if collection is not None:
        o = g.n('GeometryNodeCollectionInfo'); o.inputs['Collection'].default_value = collection
        o.inputs['Separate Children'].default_value = True; o.inputs['Reset Children'].default_value = True
        g.set(n.inputs['Instance'], V(g, o.outputs[0]))
        n.inputs['Pick Instance'].default_value = True
        g.set(n.inputs['Instance Index'], pick)
    if rot is not None: g.set(n.inputs['Rotation'], rot)
    if scale is not None: g.set(n.inputs['Scale'], scale)
    return g.out(n)


def _points(g, count, pos, keep=None):
    n = g.n('GeometryNodePoints')
    g.set(n.inputs['Count'], count); g.set(n.inputs['Position'], pos)
    p = g.out(n)
    if keep is not None:
        d = g.n('GeometryNodeDeleteGeometry', domain='POINT')
        g.set(d.inputs['Geometry'], p); g.set(d.inputs['Selection'], keep)
        p = g.out(d)
    return p


def falling_rain(box, count=26000, name='Rain', wind=(.9, .25), speed=8.2, shutter=1 / 45, width=.0013, collection='RAIN'):
    """box = (x0, x1, y0, y1, z0, z1) in the court frame."""
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name)); link(ob, collection)
    t, g, I, go = _tree('GN ' + name, [('Count', 'Int', count), ('Speed m/s', 'Float', speed), ('Shutter s', 'Float', shutter),
                                       ('Drop width', 'Float', width), ('Wind', 'Vector', (wind[0], wind[1], 0.0))])
    x0, x1, y0, y1, z0, z1 = box
    H = z1 - z0
    tm = g.time()
    sp = g.rand(.72, 1.18, 4) * I['Speed m/s']
    u = g.rand(0.0, 1.0, 1); v = g.rand(0.0, 1.0, 2); w = g.rand(0.0, 1.0, 3)
    fall = (w * H + sp * tm) % H
    z = z1 - fall
    gust = (tm * .7 + u * 3.0).sin() * .18 + 1.0
    wx = I['Wind'].x * gust; wy = I['Wind'].y * gust
    air = fall / sp
    x = x0 + ((u * (x1 - x0) + wx * air) % (x1 - x0))
    y = y0 + ((v * (y1 - y0) + wy * air) % (y1 - y0))
    pts = _points(g, I['Count'], g.comb(x, y, z))
    L = sp * I['Shutter s']
    ang = g.comb(g.math('ARCTANGENT', wy / sp), g.math('ARCTANGENT', wx / sp) * -1.0, 0.0)
    r = g.rand(.55, 1.35, 6)
    inst = _inst(g, pts, obj=streak_mesh(), rot=ang * -1.0, scale=g.comb(I['Drop width'] * r, I['Drop width'] * r, L))
    g.set(go.inputs[0], inst)
    md = ob.modifiers.new('Rain', 'NODES'); md.node_group = t
    ob.visible_shadow = False
    ob.visible_diffuse = False
    return ob


def splashes(rects, per_m2=26.0, name='Splashes', life=.17, collection='RAIN', z=0.0):
    """rects: [(x0, x1, y0, y1, z), ...] flat areas that catch the rain."""
    c, stages, variants = splash_meshes()
    for i, (x0, x1, y0, y1, zz) in enumerate(rects):
        nm = f'{name} {i:02d}'
        ob = bpy.data.objects.new(nm, bpy.data.meshes.new(nm)); link(ob, collection)
        n = max(1, int((x1 - x0) * (y1 - y0) * per_m2))
        t, g, I, go = _tree('GN ' + nm, [('Count', 'Int', n), ('Life s', 'Float', life), ('Size', 'Float', 1.0)])
        tm = g.time()
        ph = g.rand(0.0, 1.0, 11 + i)
        q = tm / I['Life s'] + ph
        cyc = q.floor(); age = q - cyc
        idx = g.index()
        rn = g.n('FunctionNodeRandomValue', data_type='FLOAT_VECTOR')
        rn.inputs['Min'].default_value = (0, 0, 0); rn.inputs['Max'].default_value = (1, 1, 1)
        g.set(rn.inputs['ID'], idx * 7919.0 + cyc); rn.inputs['Seed'].default_value = 77 + i
        r3 = V(g, rn.outputs[0])
        pos = g.comb(x0 + r3.x * (x1 - x0), y0 + r3.y * (y1 - y0), zz)
        pts = _points(g, I['Count'], pos)
        var = (r3.z * variants).floor()
        # collection children sort by name: 'splash SS-V' -> stage major
        pick = (age * float(stages)).floor() * float(variants) + var
        inst = _inst(g, pts, collection=c, pick=pick, rot=g.comb(0, 0, r3.z * 40.0),
                     scale=I['Size'] * (.55 + g.rand(0.0, 1.0, 31 + i) * .95))
        g.set(go.inputs[0], inst)
        md = ob.modifiers.new('Splashes', 'NODES'); md.node_group = t
        ob.visible_shadow = False


def drips(edges, per_m=7.0, name='Hanging drops', collection='RAIN', seed=1, big=1.0):
    """Drops gathering along lower edges plus the odd one letting go.
    edges: [((x, y, z), (x, y, z)), ...]"""
    r = rng('drips', seed)
    b = Mesh(name)
    mat = drop_material()
    for a, c in edges:
        a, c = Vector(a), Vector(c); L = (c - a).length
        for _ in range(int(L * per_m) + (1 if r.random() < (L * per_m) % 1 else 0)):
            p = a.lerp(c, r.random()); s = r.uniform(.0014, .0034) * big
            b.lathe([(0, -s * 1.7), (s * .72, -s * 1.25), (s * .92, -s * .55), (s * .62, .0), (s * .3, s * .45), (0, s * .6)], mat,
                    T(p.x, p.y, p.z), seg=8, cap=False)
            if r.random() < .10:              # one that has just let go
                d = r.random() ** 2 * 2.2; ln = .05 + .06 * math.sqrt(d)
                b.lathe([(0, -.5 * ln), (s * .55, -.35 * ln), (s * .55, .3 * ln), (0, .5 * ln)], streak_material(), T(p.x, p.y, p.z - d - .02), seg=5, cap=False)
    ob = b.to_object(collection, auto_smooth=None)
    ob.visible_shadow = False
    return ob
