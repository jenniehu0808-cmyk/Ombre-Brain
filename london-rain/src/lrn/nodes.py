"""A tiny expression language for shader node trees.

    g = Graph(material.node_tree)
    p = g.object_coords()
    n = g.noise(p * 3.0, detail=4)
    h = (p.x * 0.2 + n).fract()

Every `V` wraps one output socket; arithmetic creates Math / VectorMath nodes.
"""
import bpy


def _is_v(a):
    return isinstance(a, V)


class V:
    """A value (float, vector or colour socket) inside a Graph."""
    __slots__ = ('g', 's')

    def __init__(self, g, s):
        self.g, self.s = g, s

    @property
    def vec(self):
        return self.s.type in {'VECTOR', 'RGBA'}

    def _bin(self, op, o, rev=False):
        a, b = (o, self) if rev else (self, o)
        is_vec = self.vec or (_is_v(o) and o.vec) or isinstance(o, (tuple, list))
        if is_vec:
            if op == 'MULTIPLY' and not (_is_v(o) and o.vec) and not isinstance(o, (tuple, list)) and not rev:
                return self.g.vmath('SCALE', self, scale=o)
            if op == 'MULTIPLY' and rev and not isinstance(o, (tuple, list)) and not (_is_v(o) and o.vec):
                return self.g.vmath('SCALE', self, scale=o)
            fix = lambda q: q if (_is_v(q) and q.vec) or isinstance(q, (tuple, list)) else (self.g.comb(q, q, q) if _is_v(q) else (q, q, q))
            return self.g.vmath(op, fix(a), fix(b))
        return self.g.math(op, a, b)

    def __add__(self, o): return self._bin('ADD', o)
    def __radd__(self, o): return self._bin('ADD', o, True)
    def __sub__(self, o): return self._bin('SUBTRACT', o)
    def __rsub__(self, o): return self._bin('SUBTRACT', o, True)
    def __mul__(self, o): return self._bin('MULTIPLY', o)
    def __rmul__(self, o): return self._bin('MULTIPLY', o, True)
    def __truediv__(self, o): return self._bin('DIVIDE', o)
    def __rtruediv__(self, o): return self._bin('DIVIDE', o, True)
    def __pow__(self, o): return self.g.math('POWER', self, o)
    def __neg__(self): return self * -1.0
    def __gt__(self, o): return self.g.math('GREATER_THAN', self, o)
    def __lt__(self, o): return self.g.math('LESS_THAN', self, o)
    def __mod__(self, o): return self.g.math('FLOORED_MODULO', self, o)

    def abs(self): return self.g.vmath('ABSOLUTE', self) if self.vec else self.g.math('ABSOLUTE', self)
    def floor(self): return self.g.vmath('FLOOR', self) if self.vec else self.g.math('FLOOR', self)
    def fract(self): return self.g.vmath('FRACTION', self) if self.vec else self.g.math('FRACT', self)
    def sin(self): return self.g.math('SINE', self)
    def cos(self): return self.g.math('COSINE', self)
    def sqrt(self): return self.g.math('SQRT', self)
    def exp(self): return self.g.math('EXPONENT', self)
    def min(self, o): return self.g.math('MINIMUM', self, o)
    def max(self, o): return self.g.math('MAXIMUM', self, o)
    def clamp(self): return self.g.math('ADD', self, 0.0, clamp=True)
    def length(self): return self.g.vmath('LENGTH', self)
    def norm(self): return self.g.vmath('NORMALIZE', self)
    def dot(self, o): return self.g.vmath('DOT_PRODUCT', self, o)
    def smooth(self, a, b, lo=0.0, hi=1.0): return self.g.maprange(self, a, b, lo, hi, 'SMOOTHSTEP')
    def map(self, a, b, lo=0.0, hi=1.0): return self.g.maprange(self, a, b, lo, hi)

    @property
    def x(self): return self.g.sep(self)[0]
    @property
    def y(self): return self.g.sep(self)[1]
    @property
    def z(self): return self.g.sep(self)[2]


class Graph:
    def __init__(self, tree, clear=False):
        self.t = tree
        self._sep = {}
        self._k = 0
        if clear:
            tree.nodes.clear()

    # plumbing -------------------------------------------------------------
    def node(self, typ, **props):
        n = self.t.nodes.new(typ)
        n.location = ((self._k % 24) * 190, -(self._k // 24) * 260)
        self._k += 1
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def set(self, sock, val):
        if val is None:
            return
        if _is_v(val):
            self.t.links.new(val.s, sock)
        elif isinstance(val, bpy.types.NodeSocket):
            self.t.links.new(val, sock)
        else:
            if sock.type == 'RGBA' and isinstance(val, (tuple, list)) and len(val) == 3:
                val = tuple(val) + (1.0,)
            if sock.type in {'RGBA', 'VECTOR'} and isinstance(val, (int, float)):
                val = (val, val, val, 1.0)[:4 if sock.type == 'RGBA' else 3]
            sock.default_value = val

    def out(self, node, i=0):
        return V(self, node.outputs[i])

    # maths ----------------------------------------------------------------
    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.node('ShaderNodeMath', operation=op, use_clamp=clamp)
        for i, q in enumerate((a, b, c)):
            if q is not None:
                self.set(n.inputs[i], q)
        return self.out(n)

    def vmath(self, op, a, b=None, scale=None, c=None):
        n = self.node('ShaderNodeVectorMath', operation=op)
        self.set(n.inputs[0], a)
        if b is not None: self.set(n.inputs[1], b)
        if c is not None: self.set(n.inputs[2], c)
        if scale is not None: self.set(n.inputs['Scale'], scale)
        return self.out(n, 1 if op in {'LENGTH', 'DOT_PRODUCT', 'DISTANCE'} else 0)

    def sep(self, v):
        key = (v.s.node.name, v.s.identifier)
        if key not in self._sep:
            n = self.node('ShaderNodeSeparateXYZ')
            self.set(n.inputs[0], v)
            self._sep[key] = tuple(V(self, o) for o in n.outputs)
        return self._sep[key]

    def comb(self, x=0.0, y=0.0, z=0.0):
        n = self.node('ShaderNodeCombineXYZ')
        for i, q in enumerate((x, y, z)):
            self.set(n.inputs[i], q)
        return self.out(n)

    def maprange(self, v, a, b, lo=0.0, hi=1.0, interp='LINEAR'):
        n = self.node('ShaderNodeMapRange', interpolation_type=interp, clamp=True)
        for i, q in enumerate((v, a, b, lo, hi)):
            self.set(n.inputs[i], q)
        return self.out(n)

    # inputs ---------------------------------------------------------------
    def object_coords(self, obj=None):
        n = self.node('ShaderNodeTexCoord')
        if obj is not None:
            n.object = obj
        return V(self, n.outputs['Object'])

    def position(self):
        return V(self, self.node('ShaderNodeNewGeometry').outputs['Position'])

    def normal(self):
        return V(self, self.node('ShaderNodeNewGeometry').outputs['Normal'])

    def geo(self, name):
        return V(self, self.node('ShaderNodeNewGeometry').outputs[name])

    def uv(self):
        return V(self, self.node('ShaderNodeTexCoord').outputs['UV'])

    def attr(self, name, out='Color', typ='GEOMETRY'):
        n = self.node('ShaderNodeAttribute', attribute_name=name, attribute_type=typ)
        return V(self, n.outputs[out])

    def obj_random(self):
        return V(self, self.node('ShaderNodeObjectInfo').outputs['Random'])

    def value(self, v, name=None):
        n = self.node('ShaderNodeValue')
        n.outputs[0].default_value = v
        if name:
            n.name = n.label = name
        return self.out(n)

    # textures -------------------------------------------------------------
    def noise(self, vec, scale=1.0, detail=2.0, rough=.5, dist=0.0, dims='3D', w=None, color=False, norm=True):
        n = self.node('ShaderNodeTexNoise', noise_dimensions=dims)
        n.normalize = norm
        if vec is not None and 'Vector' in n.inputs: self.set(n.inputs['Vector'], vec)
        if w is not None: self.set(n.inputs['W'], w)
        self.set(n.inputs['Scale'], scale); self.set(n.inputs['Detail'], detail)
        self.set(n.inputs['Roughness'], rough); self.set(n.inputs['Distortion'], dist)
        return self.out(n, 1 if color else 0)

    def voronoi(self, vec, scale=1.0, feature='F1', out='Distance', dims='3D', w=None, randomness=1.0, metric='EUCLIDEAN'):
        n = self.node('ShaderNodeTexVoronoi', voronoi_dimensions=dims, feature=feature)
        if feature not in {'DISTANCE_TO_EDGE', 'N_SPHERE_RADIUS'}:
            n.distance = metric
        self.set(n.inputs['Vector'], vec)
        if w is not None: self.set(n.inputs['W'], w)
        self.set(n.inputs['Scale'], scale); self.set(n.inputs['Randomness'], randomness)
        return V(self, n.outputs[out])

    def white(self, vec=None, w=None, dims='3D', color=False):
        n = self.node('ShaderNodeTexWhiteNoise', noise_dimensions=dims)
        if vec is not None: self.set(n.inputs['Vector'], vec)
        if w is not None: self.set(n.inputs['W'], w)
        return V(self, n.outputs['Color' if color else 'Value'])

    def image(self, img, vec=None, interp='Linear', ext='REPEAT'):
        n = self.node('ShaderNodeTexImage', image=img, interpolation=interp, extension=ext)
        if vec is not None: self.set(n.inputs['Vector'], vec)
        return V(self, n.outputs['Color']), V(self, n.outputs['Alpha'])

    # colour ---------------------------------------------------------------
    def ramp(self, fac, stops, interp='LINEAR'):
        n = self.node('ShaderNodeValToRGB')
        cr = n.color_ramp; cr.interpolation = interp
        while len(cr.elements) < len(stops): cr.elements.new(.5)
        for e, (p, c) in zip(cr.elements, stops):
            e.position = p
            e.color = tuple(c) + (1.0,) if len(c) == 3 else c
        self.set(n.inputs[0], fac)
        return self.out(n)

    def mix(self, fac, a, b, blend='MIX'):
        n = self.node('ShaderNodeMix', data_type='RGBA', blend_type=blend)
        n.clamp_factor = True
        self.set(n.inputs[0], fac); self.set(n.inputs[6], a); self.set(n.inputs[7], b)
        return self.out(n, 2)

    def mixf(self, fac, a, b):
        n = self.node('ShaderNodeMix', data_type='FLOAT'); n.clamp_factor = True
        self.set(n.inputs[0], fac); self.set(n.inputs[2], a); self.set(n.inputs[3], b)
        return self.out(n, 0)

    def mixv(self, fac, a, b):
        n = self.node('ShaderNodeMix', data_type='VECTOR'); n.clamp_factor = True
        self.set(n.inputs[0], fac); self.set(n.inputs[4], a); self.set(n.inputs[5], b)
        return self.out(n, 1)

    # shading --------------------------------------------------------------
    def bump(self, height, strength=1.0, distance=0.01, normal=None):
        n = self.node('ShaderNodeBump')
        self.set(n.inputs['Strength'], strength); self.set(n.inputs['Distance'], distance)
        self.set(n.inputs['Height'], height)
        if normal is not None: self.set(n.inputs['Normal'], normal)
        return self.out(n)

    def fresnel(self, ior=1.45, normal=None):
        n = self.node('ShaderNodeFresnel'); self.set(n.inputs['IOR'], ior)
        if normal is not None: self.set(n.inputs['Normal'], normal)
        return self.out(n)

    def bsdf(self, typ, **inputs):
        n = self.node('ShaderNodeBsdf' + typ)
        for k, v in inputs.items():
            self.set(n.inputs[k.replace('_', ' ')], v)
        return V(self, n.outputs[0])

    def principled(self, **inputs):
        n = self.node('ShaderNodeBsdfPrincipled')
        for k, v in inputs.items():
            self.set(n.inputs[k.replace('_', ' ')], v)
        return V(self, n.outputs[0])

    def emission(self, color, strength):
        n = self.node('ShaderNodeEmission')
        self.set(n.inputs[0], color); self.set(n.inputs[1], strength)
        return self.out(n)

    def mix_shader(self, fac, a, b):
        n = self.node('ShaderNodeMixShader')
        self.set(n.inputs[0], fac); self.set(n.inputs[1], a); self.set(n.inputs[2], b)
        return self.out(n)

    def add_shader(self, a, b):
        n = self.node('ShaderNodeAddShader')
        self.set(n.inputs[0], a); self.set(n.inputs[1], b)
        return self.out(n)

    def surface(self, sh, displacement=None, volume=None):
        n = self.node('ShaderNodeOutputMaterial')
        self.set(n.inputs['Surface'], sh)
        if volume is not None: self.set(n.inputs['Volume'], volume)
        if displacement is not None: self.set(n.inputs['Displacement'], displacement)
        return n

    # groups ---------------------------------------------------------------
    def group(self, tree, **inputs):
        n = self.node('ShaderNodeGroup'); n.node_tree = tree
        for k, v in inputs.items():
            self.set(n.inputs[k.replace('_', ' ')], v)
        return {o.name: V(self, o) for o in n.outputs if o.name}


def new_group(name, ins, outs):
    """Create a shader node group. ins/outs: [(name, 'Float'|'Vector'|'Color', default)]."""
    old = bpy.data.node_groups.get(name)
    if old:
        bpy.data.node_groups.remove(old)
    t = bpy.data.node_groups.new(name, 'ShaderNodeTree')
    for nm, ty, dv in ins:
        s = t.interface.new_socket(nm, in_out='INPUT', socket_type='NodeSocket' + ty)
        if dv is not None: s.default_value = dv
    for nm, ty in outs:
        t.interface.new_socket(nm, in_out='OUTPUT', socket_type='NodeSocket' + ty)
    g = Graph(t)
    gi = g.node('NodeGroupInput'); go = g.node('NodeGroupOutput')
    I = {o.name: V(g, o) for o in gi.outputs if o.name}

    def finish(**kw):
        for k, v in kw.items():
            g.set(go.inputs[k.replace('_', ' ')], v)
        return t
    return g, I, finish


def material(name):
    """New node material, cleared. Returns (material, Graph)."""
    m = bpy.data.materials.get(name)
    if m:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    m.node_tree.nodes.clear()
    return m, Graph(m.node_tree)
