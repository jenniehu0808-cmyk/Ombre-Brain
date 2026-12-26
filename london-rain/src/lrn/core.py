"""Core geometry helpers for the London rain-night scene.

Conventions
-----------
* 1 Blender unit = 1 metre, Z up.
* WORLD frame : X = east, Y = north, origin at British National Grid
  (530030, 180747), Z = 0 at the paving in the middle of Cecil Court.
  Every future block of the walk uses this same frame, so blocks join up.
* COURT frame : u = along the street from Charing Cross Road (west) to
  St Martin's Lane (east), v = across it (north positive), z up. Block 01 is
  modelled axis-aligned in this frame and one parent empty rotates it into the
  world (see layout.py).

Geometry is accumulated in `Mesh` builders (plain vertex / face lists with a
material index per face) and turned into one Blender mesh at the end. That is
far faster than bpy.ops and keeps object counts low.
"""
import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Vector


# --------------------------------------------------------------------------
# collections / objects
# --------------------------------------------------------------------------
def coll(name, parent=None):
    """Get or create a collection by name."""
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def link(obj, collection):
    if isinstance(collection, str):
        collection = coll(collection)
    collection.objects.link(obj)
    return obj


def instance(mesh_or_obj, collection, name=None, matrix=None, loc=None, rot=None, scale=None):
    """Linked duplicate (shares mesh data, costs nothing in memory)."""
    data = mesh_or_obj.data if isinstance(mesh_or_obj, bpy.types.Object) else mesh_or_obj
    ob = bpy.data.objects.new(name or data.name, data)
    if matrix is not None:
        ob.matrix_world = matrix
    if loc is not None:
        ob.location = loc
    if rot is not None:
        ob.rotation_euler = rot
    if scale is not None:
        ob.scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
    return link(ob, collection)


def T(x=0.0, y=0.0, z=0.0):
    return Matrix.Translation((x, y, z))


def R(axis, deg):
    return Matrix.Rotation(math.radians(deg), 4, axis)


def S(x, y=None, z=None):
    y = x if y is None else y
    z = x if z is None else z
    return Matrix.Diagonal((x, y, z, 1.0))


# --------------------------------------------------------------------------
# mesh builder
# --------------------------------------------------------------------------
class Mesh:
    """Accumulates polygons. All primitives take an optional 4x4 `m`."""

    def __init__(self, name):
        self.name = name
        self.v = []
        self.f = []
        self.mi = []          # material index per face
        self.sm = []          # smooth flag per face
        self.uv = None        # optional dict face_index -> list of uv
        self.mats = []        # bpy materials in slot order
        self._mat_ix = {}
        self.color = None     # current face colour (linear RGB), stored as attribute 'Col'
        self.fc = []

    # materials ------------------------------------------------------------
    def mat(self, material):
        key = material.name if material is not None else None
        if key not in self._mat_ix:
            self._mat_ix[key] = len(self.mats)
            self.mats.append(material)
        return self._mat_ix[key]

    # raw ------------------------------------------------------------------
    def add(self, verts, faces, material, m=None, smooth=False, uvs=None):
        base = len(self.v)
        if m is not None:
            verts = [m @ Vector(p) for p in verts]
        self.v.extend((float(p[0]), float(p[1]), float(p[2])) for p in verts)
        k = self.mat(material)
        flip = m is not None and m.to_3x3().determinant() < 0
        f0 = len(self.f)
        for fc in faces:
            fc = [base + i for i in fc]
            if flip:
                fc.reverse()
            self.f.append(fc)
            self.mi.append(k)
            self.sm.append(smooth)
            self.fc.append(self.color)
        if uvs is not None:
            if self.uv is None:
                self.uv = {}
            for j, u in enumerate(uvs):
                self.uv[f0 + j] = list(reversed(u)) if flip else u
        return base

    # primitives -----------------------------------------------------------
    def box(self, x0, x1, y0, y1, z0, z1, material, m=None, skip=()):
        """Axis-aligned box. skip: any of 'x-','x+','y-','y+','z-','z+'."""
        if x0 > x1: x0, x1 = x1, x0
        if y0 > y1: y0, y1 = y1, y0
        if z0 > z1: z0, z1 = z1, z0
        v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        sides = {'z-': (0, 3, 2, 1), 'z+': (4, 5, 6, 7), 'y-': (0, 1, 5, 4),
                 'x+': (1, 2, 6, 5), 'y+': (2, 3, 7, 6), 'x-': (3, 0, 4, 7)}
        self.add(v, [f for k, f in sides.items() if k not in skip], material, m)

    def bevel_box(self, x0, x1, y0, y1, z0, z1, material, b=0.008, m=None):
        """Box with small chamfers on every edge: catches highlights at night."""
        if x0 > x1: x0, x1 = x1, x0
        if y0 > y1: y0, y1 = y1, y0
        if z0 > z1: z0, z1 = z1, z0
        b = min(b, (x1 - x0) * .45, (y1 - y0) * .45, (z1 - z0) * .45)
        v = []
        ix = {}
        for sx in (0, 1):
            for sy in (0, 1):
                for sz in (0, 1):
                    X, Y, Z = (x0, x1)[sx], (y0, y1)[sy], (z0, z1)[sz]
                    dx, dy, dz = (b, -b)[sx], (b, -b)[sy], (b, -b)[sz]
                    ix[sx, sy, sz, 'x'] = len(v); v.append((X, Y + dy, Z + dz))
                    ix[sx, sy, sz, 'y'] = len(v); v.append((X + dx, Y, Z + dz))
                    ix[sx, sy, sz, 'z'] = len(v); v.append((X + dx, Y + dy, Z))
        F = []
        q = lambda *k: F.append(tuple(ix[i] for i in k))
        q((0,0,0,'x'),(0,0,1,'x'),(0,1,1,'x'),(0,1,0,'x')); q((1,0,0,'x'),(1,1,0,'x'),(1,1,1,'x'),(1,0,1,'x'))
        q((0,0,0,'y'),(1,0,0,'y'),(1,0,1,'y'),(0,0,1,'y')); q((0,1,0,'y'),(0,1,1,'y'),(1,1,1,'y'),(1,1,0,'y'))
        q((0,0,0,'z'),(0,1,0,'z'),(1,1,0,'z'),(1,0,0,'z')); q((0,0,1,'z'),(1,0,1,'z'),(1,1,1,'z'),(0,1,1,'z'))
        for a in (0, 1):
            for c in (0, 1):
                e = lambda k1, k2, o: q(*(k1 + k2 if o else list(reversed(k1 + k2))))
                e([(a,c,0,'x'),(a,c,1,'x')], [(a,c,1,'y'),(a,c,0,'y')], (a == c) == False)
                e([(a,0,c,'x'),(a,1,c,'x')], [(a,1,c,'z'),(a,0,c,'z')], a == c)
                e([(0,a,c,'y'),(1,a,c,'y')], [(1,a,c,'z'),(0,a,c,'z')], (a == c) == False)
        for sx in (0, 1):
            for sy in (0, 1):
                for sz in (0, 1):
                    t = [(sx,sy,sz,'x'), (sx,sy,sz,'y'), (sx,sy,sz,'z')]
                    if (sx + sy + sz) % 2 == 1: t.reverse()
                    q(*reversed(t))
        self.add(v, F, material, m)

    def quad(self, a, b, c, d, material, m=None, uv=None):
        self.add([a, b, c, d], [(0, 1, 2, 3)], material, m, uvs=[uv] if uv else None)

    def poly(self, pts, material, m=None):
        self.add(pts, [tuple(range(len(pts)))], material, m)

    def extrude(self, profile, p0, p1, material, m=None, closed=True, caps=True, smooth=False):
        """Extrude a 2D profile [(a, b), ...] along local X from p0 to p1.

        a maps to Y, b maps to Z. A counter-clockwise profile seen from +X
        (Y to the right, Z up) gives outward normals.
        """
        n = len(profile)
        v = [(p0, a, b) for a, b in profile] + [(p1, a, b) for a, b in profile]
        F = []
        rng = range(n) if closed else range(n - 1)
        for i in rng:
            j = (i + 1) % n
            F.append((i, j, n + j, n + i))
        if p1 < p0:
            F = [tuple(reversed(f)) for f in F]
        self.add(v, F, material, m, smooth)
        if caps and closed:
            c0 = tuple(reversed(range(n))); c1 = tuple(range(n, 2 * n))
            if p1 < p0:
                c0, c1 = tuple(reversed(c0)), tuple(reversed(c1))
            self.add(v, [c0, c1], material, m)

    def prism_z(self, pts, z0, z1, material, m=None, caps=True, smooth=False):
        """Vertical prism from a counter-clockwise plan polygon."""
        n = len(pts)
        v = [(x, y, z0) for x, y in pts] + [(x, y, z1) for x, y in pts]
        F = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        self.add(v, F, material, m, smooth)
        if caps:
            self.add(v, [tuple(reversed(range(n))), tuple(range(n, 2 * n))], material, m)

    def lathe(self, prof, material, m=None, seg=24, smooth=True, cap=True):
        """Revolve [(radius, z), ...] about local Z (list from bottom to top)."""
        v, F, rings = [], [], []
        for r, z in prof:
            if r < 1e-6:
                rings.append([len(v)]); v.append((0, 0, z))
            else:
                ring = []
                for k in range(seg):
                    a = 2 * math.pi * k / seg
                    ring.append(len(v)); v.append((r * math.cos(a), r * math.sin(a), z))
                rings.append(ring)
        for A, B in zip(rings, rings[1:]):
            for k in range(seg):
                k2 = (k + 1) % seg
                if len(A) == 1 and len(B) == 1:
                    continue
                if len(A) == 1:
                    F.append((A[0], B[k2], B[k]))
                elif len(B) == 1:
                    F.append((A[k], A[k2], B[0]))
                else:
                    F.append((A[k], A[k2], B[k2], B[k]))
        self.add(v, F, material, m, smooth)
        if cap:
            C = []
            if len(rings[0]) > 1: C.append(tuple(reversed(rings[0])))
            if len(rings[-1]) > 1: C.append(tuple(rings[-1]))
            if C: self.add(v, C, material, m)

    def tube(self, pts, r, material, m=None, seg=8, closed=False, smooth=True, taper=None):
        """Round tube along a polyline. r may be a number or a list per point."""
        P = [Vector(p) for p in pts]
        n = len(P)
        if n < 2:
            return
        rr = [r] * n if isinstance(r, (int, float)) else list(r)
        if taper:
            rr = [a * taper(i / (n - 1)) for i, a in enumerate(rr)]
        tang = []
        for i in range(n):
            a = P[(i - 1) % n] if (closed or i > 0) else P[i]
            b = P[(i + 1) % n] if (closed or i < n - 1) else P[i]
            t = b - a
            tang.append(t.normalized() if t.length > 1e-9 else Vector((0, 0, 1)))
        up = Vector((0, 0, 1)) if abs(tang[0].z) < .9 else Vector((1, 0, 0))
        nrm = (up - tang[0] * up.dot(tang[0])).normalized()
        v = []
        for i in range(n):
            nrm = (nrm - tang[i] * nrm.dot(tang[i]))
            nrm = nrm.normalized() if nrm.length > 1e-6 else tang[i].orthogonal().normalized()
            bi = tang[i].cross(nrm)
            for k in range(seg):
                a = 2 * math.pi * k / seg
                v.append(P[i] + (nrm * math.cos(a) + bi * math.sin(a)) * rr[i])
        F = []
        for i in range(n if closed else n - 1):
            j = (i + 1) % n
            for k in range(seg):
                k2 = (k + 1) % seg
                F.append((i * seg + k, i * seg + k2, j * seg + k2, j * seg + k))
        self.add(v, F, material, m, smooth)
        if not closed:
            self.add(v, [tuple(reversed(range(seg))), tuple(range((n - 1) * seg, n * seg))], material, m)

    def sphere(self, c, r, material, m=None, seg=12, rings=8, squash=(1, 1, 1)):
        prof = [(r * math.sin(math.pi * i / rings), -r * math.cos(math.pi * i / rings)) for i in range(rings + 1)]
        prof[0] = (0, -r); prof[-1] = (0, r)
        mm = T(*c) @ S(*squash)
        self.lathe(prof, material, (m @ mm) if m is not None else mm, seg=seg, cap=False)

    def merge(self, other, m=None):
        """Append another builder (optionally transformed)."""
        base = len(self.v)
        if m is None:
            self.v.extend(other.v)
        else:
            self.v.extend(tuple(m @ Vector(p)) for p in other.v)
        flip = m is not None and m.to_3x3().determinant() < 0
        remap = [self.mat(x) for x in other.mats]
        f0 = len(self.f)
        for f, k, s in zip(other.f, other.mi, other.sm):
            f = [base + i for i in f]
            self.f.append(f[::-1] if flip else f)
            self.mi.append(remap[k]); self.sm.append(s)
        self.fc.extend(other.fc)
        if other.uv:
            if self.uv is None: self.uv = {}
            for j, u in other.uv.items():
                self.uv[f0 + j] = u[::-1] if flip else u

    # output ---------------------------------------------------------------
    def to_mesh(self, auto_smooth=None, weld=False):
        me = bpy.data.meshes.new(self.name)
        nf = len(self.f)
        co = np.asarray(self.v, dtype=np.float32).reshape(-1)
        me.vertices.add(len(self.v)); me.vertices.foreach_set('co', co)
        tot = np.fromiter((len(f) for f in self.f), dtype=np.int32, count=nf)
        start = np.zeros(nf, dtype=np.int32)
        if nf: start[1:] = np.cumsum(tot)[:-1]
        loops = np.fromiter((i for f in self.f for i in f), dtype=np.int32, count=int(tot.sum()))
        me.loops.add(len(loops)); me.loops.foreach_set('vertex_index', loops)
        me.polygons.add(nf); me.polygons.foreach_set('loop_start', start)
        me.polygons.foreach_set('material_index', np.asarray(self.mi, dtype=np.int32))
        me.polygons.foreach_set('use_smooth', np.asarray(self.sm, dtype=bool))
        for mt in self.mats:
            me.materials.append(mt)
        if self.uv:
            lay = me.uv_layers.new(name='UVMap')
            buf = np.zeros((len(loops), 2), dtype=np.float32)
            for j, u in self.uv.items():
                s = start[j]
                buf[s:s + len(u)] = u
            lay.data.foreach_set('uv', buf.reshape(-1))
        if any(c is not None for c in self.fc):
            at = me.attributes.new('Col', 'FLOAT_COLOR', 'CORNER')
            per = np.array([(*(c or (.5, .5, .5))[:3], 1.0) for c in self.fc], dtype=np.float32)
            at.data.foreach_set('color', np.repeat(per, tot, axis=0).reshape(-1))
        me.update(calc_edges=True)
        me.validate(clean_customdata=False)
        if auto_smooth is not None:
            me.set_sharp_from_angle(angle=math.radians(auto_smooth))
        return me

    def to_object(self, collection, matrix=None, auto_smooth=35, name=None):
        me = self.to_mesh(auto_smooth=auto_smooth)
        ob = bpy.data.objects.new(name or self.name, me)
        if matrix is not None:
            ob.matrix_world = matrix
        return link(ob, collection)


# --------------------------------------------------------------------------
# small curve library
# --------------------------------------------------------------------------
def arc(cx, cy, r, a0, a1, n=12):
    """2D arc points, angles in degrees."""
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def spiral(cx, cy, r0, r1, a0, a1, n=48):
    """2D spiral (log-like interpolation of radius), angles in degrees."""
    out = []
    for i in range(n + 1):
        t = i / n
        a = math.radians(a0 + (a1 - a0) * t)
        r = r0 * (r1 / r0) ** t
        out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def bezier(p0, p1, p2, p3, n=16):
    out = []
    for i in range(n + 1):
        t = i / n; s = 1 - t
        out.append(tuple(s ** 3 * a + 3 * s * s * t * b + 3 * s * t * t * c + t ** 3 * d
                         for a, b, c, d in zip(p0, p1, p2, p3)))
    return out


def catenary(p0, p1, sag, n=24):
    """Hanging line between two 3D points with the given mid sag (parabola)."""
    out = []
    for i in range(n + 1):
        t = i / n
        out.append((p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t,
                    p0[2] + (p1[2] - p0[2]) * t - sag * 4 * t * (1 - t)))
    return out


def rng(*key):
    """Deterministic random stream from any hashable key parts."""
    return random.Random('|'.join(str(k) for k in key))


def srgb(h, a=1.0):
    """'#rrggbb' -> linear RGBA tuple."""
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c) + (a,)


def kelvin(k):
    """Approximate linear sRGB colour of a black body (normalised to max 1)."""
    t = k / 100.0
    r = 255 if t <= 66 else 329.698727446 * (t - 60) ** -0.1332047592
    g = 99.4708025861 * math.log(t) - 161.1195681661 if t <= 66 else 288.1221695283 * (t - 60) ** -0.0755148492
    b = 255 if t >= 66 else (0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307)
    c = [min(max(x, 0), 255) / 255 for x in (r, g, b)]
    c = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]
    c[1] = min(1.0, c[1] * 1.09)                                   # the usual fit runs short of green, which turns gaslight pink
    mx = max(c)
    return tuple(x / mx for x in c)
