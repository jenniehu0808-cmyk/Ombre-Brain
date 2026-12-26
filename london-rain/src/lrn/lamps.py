"""Street furniture: the two listed gas lamps with their roundels, the litter
bins beside them, wall lanterns, two plaques, and a bicycle that nobody has
come back for.

The lamps are measured on photographs of 2012 to 2026 with the 450 mm roundel
as the yardstick: 3.4 m of cast iron with a steel tube above it, 4.66 m to the
brim, 5.17 m to the finial. Single photographs give 4.8 to 5.0 m, so allow five
per cent. Sizes are metres above the paving at the lamp.
Bin, roundel, bicycle, light and drips all follow the lamp they belong to.
"""
import math
import os

import bpy
from mathutils import Matrix, Vector

from . import layout as L
from . import mats as M
from .core import Mesh, R, S, T, bezier, coll, instance, kelvin, link, rng, srgb
from .nodes import V, material
from .shopfront import geom
from .street import z_at

ROOT = 'STREET FURNITURE'

# --- gas lamps ------------------------------------------------------------
# looks: way the roundel and the painted number face (+1 east, -1 west).
# arm: side of the long ladder arm (+1 north). turn, lean: degrees off true.
LAMPS = (
    dict(no=2, end='east', at=(15.62, -.22), looks=1, arm=1, sign=.45, sign_z=2.650, turn=2.0, lean=(.45, -.30)),
    dict(no=1, end='west', at=(-14.55, .02), looks=-1, arm=-1, sign=.60, sign_z=2.570, turn=-2.5, lean=(-.35, .40)),
)
GLOBE_Z = 4.545                         # middle of the mantle cluster
MANTLES = 6
GAS_WATTS, GAS_KELVIN = 320, 2800
REFLECTOR = 380                         # radiance of the lit enamel dish round the burner
ARM_Y = .2285                           # the two lantern arms stand this far either side

# turned profiles, (radius, height), bottom to top
FOOT = [(.150, -.05), (.158, .000), (.160, .018), (.155, .045), (.143, .085), (.134, .125), (.1295, .150), (.1335, .155), (.1348, .163),
        (.1305, .171), (.1338, .178), (.1330, .188), (.1275, .195)]
DRUM = [(.1275, .195), (.1255, .32), (.1235, .45), (.1213, .60), (.1203, .660), (.1240, .663), (.1246, .669), (.1240, .675), (.1200, .678),
        (.1193, .744), (.1230, .747), (.1236, .752), (.1230, .757), (.1190, .760), (.1185, .800), (.1212, .803), (.1222, .808), (.1195, .813),
        (.1198, .821), (.1232, .826), (.1240, .834), (.1210, .843), (.1080, .849), (.0975, .853), (.0955, .858)]
BULB = [(.0955, .858), (.1060, .862), (.1150, .870), (.1203, .882), (.1216, .895), (.1192, .910), (.1122, .923), (.1020, .931), (.0925, .935),
        (.0912, .938), (.0936, .941), (.0936, .949), (.0878, .952), (.0886, .957), (.0858, .962), (.0752, .965), (.0725, .969), (.0738, .973)]
BELL = [(.0738, .973), (.0800, .976), (.0890, .981), (.0965, .988), (.1025, .997), (.1062, 1.008), (.1078, 1.020), (.1078, 1.032), (.1062, 1.045),
        (.1034, 1.059), (.0998, 1.073), (.0958, 1.088), (.0917, 1.103), (.0874, 1.118), (.0836, 1.133)]
BAND = [(.0836, 1.133), (.0858, 1.135), (.0862, 1.139), (.0845, 1.143), (.0790, 1.145), (.0762, 1.158), (.0792, 1.160), (.0797, 1.164), (.0782, 1.168),
        (.0738, 1.170)]
LEAFY = [(.0738, 1.170), (.0712, 1.186), (.0688, 1.202), (.0665, 1.218), (.0643, 1.234), (.0622, 1.250), (.0603, 1.266), (.0586, 1.282), (.0572, 1.298),
         (.0562, 1.312)]
ROSETTES = [(.0562, 1.312), (.0600, 1.3135), (.0606, 1.317), (.0600, 1.3205), (.0555, 1.322), (.0550, 1.345), (.0596, 1.3465), (.0602, 1.350),
            (.0596, 1.3535), (.0553, 1.355)]
FLUTED = [(.0553, 1.355), (.0551, 1.372), (.0550, 1.390), (.0551, 1.408), (.0553, 1.420), (.0556, 1.430)]
BALLS = [(.0556, 1.430), (.0610, 1.432), (.0668, 1.436), (.0678, 1.441), (.0668, 1.446), (.0590, 1.450), (.0572, 1.462), (.0572, 1.482), (.0600, 1.489),
         (.0668, 1.492), (.0681, 1.498), (.0668, 1.504), (.0600, 1.507), (.0565, 1.511)]
SLEEVE = [(.0565, 1.511), (.0563, 1.532), (.0562, 1.552), (.0560, 1.572), (.0558, 1.586), (.0556, 1.598), (.0550, 1.608)]
SHAFT = [(.0550, 1.608), (.0535, 1.612), (.0532, 1.648), (.0550, 1.650), (.0553, 1.654), (.0550, 1.658), (.0530, 1.660), (.0515, 1.85), (.0495, 2.10),
         (.0477, 2.40), (.0464, 2.70), (.0462, 2.828)]
COLLARS = [(.0462, 2.828), (.0490, 2.831), (.0508, 2.838), (.0490, 2.845), (.0466, 2.848), (.0466, 2.902), (.0492, 2.905), (.0508, 2.912), (.0492, 2.919),
           (.0452, 2.923), (.0445, 3.000), (.0445, 3.028), (.0464, 3.031), (.0464, 3.037), (.0449, 3.039), (.0449, 3.044), (.0468, 3.047), (.0468, 3.053),
           (.0455, 3.057), (.0470, 3.066), (.0520, 3.071), (.0545, 3.082), (.0540, 3.092), (.0525, 3.100), (.0525, 3.112), (.0545, 3.120), (.0545, 3.131),
           (.0520, 3.141), (.0470, 3.147), (.0432, 3.155), (.0418, 3.168), (.0425, 3.182), (.0462, 3.194), (.0540, 3.204), (.0632, 3.210), (.0658, 3.214),
           (.0640, 3.218), (.0565, 3.226), (.0505, 3.238), (.0480, 3.254), (.0484, 3.268), (.0570, 3.272), (.0615, 3.279), (.0618, 3.286), (.0580, 3.293),
           (.0535, 3.296), (.0530, 3.345), (.0560, 3.349), (.0615, 3.353), (.0624, 3.361), (.0598, 3.369), (.0480, 3.376), (.0365, 3.380), (.0342, 3.386)]
TUBE = [(.0342, 3.386), (.0338, 3.728), (.0440, 3.731), (.0530, 3.735), (.0545, 3.743), (.0520, 3.751), (.0500, 3.757), (.0520, 3.763), (.0600, 3.768),
        (.0625, 3.776), (.0630, 3.800), (.0670, 3.806), (.0720, 3.812), (.0720, 3.822)]
RIBBON = (1.672, 2.800, .30, -1.72)     # the pair of cast ribbons: from, to, rise per turn, start (clear of the number)

# the lantern
BOX = (.085, 3.838, 4.135)              # half width, bottom, top of the control box
SHELL = [(.3190, 4.6490), (.3240, 4.6515), (.3250, 4.6560), (.3225, 4.6590), (.2900, 4.6650), (.1960, 4.6790), (.1910, 4.6810), (.1890, 4.6860),
         (.1870, 4.7050), (.1700, 4.7580), (.1665, 4.7620), (.1610, 4.7630), (.1420, 4.7730), (.1090, 4.7870), (.1060, 4.7900), (.1065, 4.7980),
         (.1035, 4.8020), (.0975, 4.8060), (.0965, 4.8120), (.0960, 4.9650)]
CAP = [(.1010, 4.9430), (.1080, 4.9340), (.1170, 4.9320), (.1225, 4.9370), (.1240, 4.9480), (.1235, 4.9640), (.1225, 4.9760), (.1235, 4.9790),
       (.1285, 4.9810), (.1290, 4.9860), (.1285, 5.0360), (.1300, 5.0390), (.1318, 5.0430), (.1318, 5.0530), (.1300, 5.0580), (.1220, 5.0610),
       (.0600, 5.0740), (.0340, 5.0780), (.0335, 5.0880), (.0300, 5.0910), (.0120, 5.0940), (.0090, 5.1010), (.0095, 5.1080), (.0170, 5.1150),
       (.0205, 5.1290), (.0200, 5.1430), (.0160, 5.1570), (.0085, 5.1680), (0, 5.1720)]
GLOBE = [(0, 4.3880), (.0180, 4.3895), (.0420, 4.3960), (.0700, 4.4110), (.0960, 4.4350), (.1185, 4.4680), (.1355, 4.5070), (.1475, 4.5490), (.1540, 4.5880),
         (.1555, 4.6130), (.1530, 4.6310), (.1500, 4.6440)]

# --- things beside the lamps ----------------------------------------------
# Offsets are from the lamp. Both bins stand on its west side, not quite square.
BINS = (dict(lamp=0, at=(-2.68, -.28), turn=-6.0), dict(lamp=1, at=(-1.50, -.04), turn=4.5))
BIN = (.92, .48, .93, 1.165)            # length, depth, height of the body, top of the slopes
LABELS = {                              # cut-outs of data/bin_labels.jpg: x, y, width, height
    'litter': (0, 0, 560, 200), 'stub': (580, 0, 170, 200), 'pink': (770, 0, 100, 90), 'gig': (770, 110, 180, 90), 'white': (890, 0, 100, 90),
    'glass': (0, 220, 480, 205), 'paper': (500, 220, 480, 205), 'plastic': (0, 435, 480, 205), 'cans': (500, 435, 480, 205)}
BIKE = dict(lamp=0, heading=168.0, lean=7.5, steer=-32.0, column=(-.03, .2473))  # column: the lamp seen from the bicycle


# --------------------------------------------------------------------------
# materials
# --------------------------------------------------------------------------
def lamp_iron():
    """Black gloss over a century of older coats."""
    return M.iron('Lamp iron, many coats', col='#0A0B0B', rough=.21)


def picture_file(name):
    """Image from the data folder, packed into the .blend."""
    im = bpy.data.images.load(os.path.join(L.DATA, name), check_existing=True)
    if not im.packed_file:
        im.pack()
    return im


def wet_print(name, file, rough=.34):
    """A printed face out in the rain: the picture under beads and runnels."""
    def build(nm):
        m, g = material(nm); c = M._ctl(g)
        p, n, u, v, tu, tv, up = M._planar(g)
        col, _ = g.image(picture_file(file), g.uv(), ext='EXTEND')
        bu, bv, bm = M._beads(g, u, v, c['Wetness'])
        g.surface(g.principled(Base_Color=col, Roughness=rough, Coat_Weight=bm.max(c['Wetness'] * .4), Coat_Roughness=.04, Coat_IOR=1.33,
                               Coat_Normal=M._tilt(g, n, tu, tv, bu, bv)))
        return m
    return M._get(name, build)


def _round_uv(g):
    """For turned glass whose UVs are metres round and along the surface."""
    uv, n = g.uv(), g.normal()
    tu = g.vmath('CROSS_PRODUCT', (0, 0, 1), n).norm()
    return uv.x, uv.y, n, tu, g.vmath('CROSS_PRODUCT', n, tu)


def globe_glass(name='Lamp globe, wet'):
    """Blown glass as a single wall: clear, mirroring at the edges, faintly
    clouded so the gaslight hangs in it. The brim keeps most of the rain off,
    so drops come in patches and gather towards the bottom."""
    def build(nm):
        m, g = material(nm); c = M._ctl(g)
        u, v, n, tu, tv = _round_uv(g)
        s1, s2, _, _ = M._atlas(g, u, v, 1.3, .3)
        patch = (s2 * .75 + v.smooth(.24, .02) * .42).smooth(.56, .74)
        bu, bv, bm = M._beads(g, u * .62, v * .62, c['Wetness'] * patch)
        nb = M._tilt(g, n, tu, tv, bu, bv)
        lw = g.node('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = .5
        edge = V(g, lw.outputs['Facing']) ** 4.0
        clear = g.bsdf('Transparent', Color=g.mix(edge, srgb('#F6F7F0'), srgb('#B9C2B0')))
        haze = g.bsdf('Translucent', Color=srgb('#FFF3DC'))
        lens = g.bsdf('Refraction', Color=(1, 1, 1, 1), Roughness=0.0, IOR=1.33, Normal=nb)
        gloss = g.bsdf('Glossy', Color=(1, 1, 1, 1), Roughness=.012, Normal=nb)
        wall = g.mix_shader(s1.smooth(.35, .95) * .006 + s2.smooth(.55, .95) * .005 + edge * .035 + .002, clear, haze)
        lp = g.node('ShaderNodeLightPath')
        thru = V(g, lp.outputs['Is Shadow Ray']).max(V(g, lp.outputs['Is Diffuse Ray']))
        g.surface(g.mix_shader(thru, g.mix_shader(g.fresnel(1.5, n) * 1.2, g.mix_shader(bm * .85, wall, lens), gloss), clear))
        return m
    return M._get(name, build)


def lit_enamel(name, temp, strength, seen):
    """Enamel close to the mantles. It lights the street with `strength`, but
    the camera and mirrors see `seen`, or it would drown the mantles."""
    def build(nm):
        m, g = material(nm); lp = g.node('ShaderNodeLightPath')
        looked_at = V(g, lp.outputs['Is Camera Ray']).max(V(g, lp.outputs['Is Glossy Ray'])).max(V(g, lp.outputs['Is Transmission Ray']))
        g.surface(g.emission(tuple(kelvin(temp)) + (1.0,), g.mixf(looked_at, strength, seen)))
        m.cycles.emission_sampling = 'FRONT'
        return m
    return M._get(name, build)


def lantern_glass(name='Lantern pane, clear', tint='#F4EBD6', haze=.05):
    """Old seeded glass of the wall lanterns: see-through, a little milky."""
    def build(nm):
        m, g = material(nm)
        p, n, u, v, tu, tv, up = M._planar(g)
        f1, f2, _, _ = M._atlas(g, u, v, 2.6, .2)
        clear = g.bsdf('Transparent', Color=srgb(tint))
        milk = g.bsdf('Translucent', Color=srgb(tint))
        gloss = g.bsdf('Glossy', Color=(1, 1, 1, 1), Roughness=.05, Normal=M._tilt(g, n, tu, tv, (f1 - .5) * .12, (f2 - .5) * .12))
        g.surface(g.mix_shader(g.fresnel(1.5, n), g.mix_shader(haze * (.5 + f1), clear, milk), gloss))
        return m
    return M._get(name, build)


def coloured_glow(name, strength):
    """Lit glass coloured by the mesh attribute, blotchy like old transfers."""
    def build(nm):
        m, g = material(nm)
        p, n, u, v, tu, tv, up = M._planar(g)
        s1, s2, _, _ = M._atlas(g, u, v, 3.7, .6)
        g.surface(g.emission(g.attr('Col'), (.45 + s1.smooth(.2, .8) * .9) * (1.0 - s2.smooth(.62, .8) * .6) * strength))
        m.cycles.emission_sampling = 'NONE'
        return m
    return M._get(name, build)


def carrier_bag(name='Striped carrier bag'):
    """Thin blue-striped plastic, wet, the street light glowing through it."""
    def build(nm):
        m, g = material(nm); c = M._ctl(g)
        u, v, n, tu, tv = _round_uv(g)
        f1, f2, _, _ = M._atlas(g, u, v, 5.0, .4)
        bu, bv, bm = M._beads(g, u, v, c['Wetness'])
        stripe = g.math('LESS_THAN', (u * 46.0).fract(), .42)
        col = g.mix(stripe, srgb('#D9DBD6'), srgb('#2C62A8'))
        nn = M._tilt(g, n, tu, tv, (f1 - .5) * .5, (f2 - .5) * .5)
        film = g.mix_shader(.5, g.bsdf('Diffuse', Color=col, Normal=nn), g.bsdf('Translucent', Color=col, Normal=nn))
        gloss = g.bsdf('Glossy', Color=(1, 1, 1, 1), Roughness=.13, Normal=M._tilt(g, nn, tu, tv, bu, bv))
        g.surface(g.mix_shader(g.fresnel(1.5, nn) * 1.6 + bm * .06, film, gloss))
        return m
    return M._get(name, build)


# --------------------------------------------------------------------------
# tools
# --------------------------------------------------------------------------
def polar(r, a, z):
    """Point at radius r and angle a (radians) round the axis."""
    return r * math.cos(a), r * math.sin(a), z


def radius_at(prof, z):
    """Radius of a turned profile at a height."""
    for (r0, z0), (r1, z1) in zip(prof, prof[1:]):
        if z0 <= z <= z1:
            return r0 + (r1 - r0) * (z - z0) / max(z1 - z0, 1e-9)
    return prof[-1][0]


def smooth(x, a, b):
    """Smooth step from 0 at a to 1 at b."""
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def carved(b, prof, relief, mat, m=None, seg=128):
    """Turned surface with cast ornament: relief(angle, z) is added to the radius."""
    ang = [2 * math.pi * k / seg for k in range(seg)]
    v = [polar(r + relief(a, z), a, z) for r, z in prof for a in ang]
    b.add(v, [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(len(prof) - 1) for k in range(seg)],
          mat, m, smooth=True)


def off_axis(a, n):
    """Angle from the nearest of n evenly spaced directions."""
    return ((a * n / (2 * math.pi) + .5) % 1.0 - .5) * 2 * math.pi / n


def ring_of(n, r, z, start=0.0):
    """Matrices of n places round the axis, +X pointing outwards."""
    return [Matrix.Rotation(start + 2 * math.pi * k / n, 4, 'Z') @ T(r, 0, z) for k in range(n)]


def sweep(b, path, out, section, mat, m=None, grow=None, closed=False, smooth_=False):
    """Run a cross-section [(across, outwards), ...] along a path. out: the
    outward direction, one for all points or one each; grow: scale per point."""
    P = [Vector(p) for p in path]; n, k = len(P), len(section)
    v = []
    for i, p in enumerate(P):
        a = P[i - 1] if i or closed else p
        c = P[(i + 1) % n] if i < n - 1 or closed else p
        t = (c - a).normalized()
        o = Vector(out[i] if hasattr(out[0], '__len__') else out)
        o = (o - t * o.dot(t)).normalized(); s = t.cross(o); q = grow[i] if grow else 1.0
        v += [p + s * (x * q) + o * (y * q) for x, y in section]
    F = [(i * k + j, (i + 1) % n * k + j, (i + 1) % n * k + (j + 1) % k, i * k + (j + 1) % k) for i in range(n if closed else n - 1) for j in range(k)]
    b.add(v, F, mat, m, smooth_)
    if not closed:
        b.add(v, [tuple(range(k)), tuple(reversed(range((n - 1) * k, n * k)))], mat, m)


def flat(w, t):
    """Flat bar section with its corners knocked off."""
    c = min(w, t) * .22
    return [(-w / 2 + c, -t / 2), (w / 2 - c, -t / 2), (w / 2, -t / 2 + c), (w / 2, t / 2 - c), (w / 2 - c, t / 2), (-w / 2 + c, t / 2), (-w / 2, t / 2 - c), (-w / 2, -t / 2 + c)]


def curl(cx, cy, r0, r1, a0, a1, n=40):
    """Volute in a plane: radius r0 at a0 degrees winding to r1 at a1."""
    return [(cx + r0 * (r1 / r0) ** (i / n) * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + r0 * (r1 / r0) ** (i / n) * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


_caps = {}


def glyphs(text, font, height=None, width=None, relief=0.0, res=3, spacing=1.0):
    """Lettering centred on the origin of the XY plane, as (vertices, faces).
    height is that of a capital; give width instead to fit a line."""
    def outline(s, size):
        cu = bpy.data.curves.new('lettering', 'FONT')
        cu.body, cu.size, cu.resolution_u, cu.space_character = s, size, res, spacing
        cu.font = bpy.data.fonts.load(os.path.join(L.FONTS, font + '.ttf'), check_existing=True)
        cu.align_x = cu.align_y = 'CENTER'
        cu.extrude = relief
        ob = bpy.data.objects.new('lettering', cu); me = ob.to_mesh()
        v = [tuple(q.co) for q in me.vertices]
        f = [tuple(p.vertices) for p in me.polygons if not relief or p.normal.z > -.5]     # nobody sees the backs
        ob.to_mesh_clear(); bpy.data.objects.remove(ob); bpy.data.curves.remove(cu)
        return v, f

    def span(v, i):
        return max(p[i] for p in v) - min(p[i] for p in v)
    if font not in _caps:
        _caps[font] = span(outline('H', 1.0)[0], 1)
    size = height / _caps[font] if height else width / span(outline(text, 1.0)[0], 0)
    return outline(text, size)


def letters(b, text, font, place, mat, m=None, **kw):
    """Lettering whose points are put where place(x, y, z) says."""
    v, f = glyphs(text, font, **kw)
    b.add([place(*p) for p in v], f, mat, m)


def shared(b, smooth_deg=35):
    """Finish a builder as mesh data that several objects can use."""
    return b.to_mesh(auto_smooth=smooth_deg)


# --------------------------------------------------------------------------
# gas lamp: the column
# --------------------------------------------------------------------------
def _saint(u, z):
    """Worn relief on the east side of the base, height in metres: under an
    arched label the saint, on horseback, cuts his cloak in two for a beggar."""
    def limb(x0, z0, x1, z1, r, h=1.0):
        dx, dz = x1 - x0, z1 - z0
        t = min(max(((u - x0) * dx + (z - z0) * dz) / (dx * dx + dz * dz), 0), 1)
        d = math.hypot(u - x0 - dx * t, z - z0 - dz * t) / r
        return h * .0058 * math.sqrt(1 - d * d) if d < 1 else 0.0
    rho = math.hypot(u, z - .498)
    h = -.0015
    if z > .55 and abs(u) < .108 and .115 < rho < .157:                       # the label
        edge = min(rho - .115, .157 - rho, .108 - abs(u))
        h = .0038 * smooth(edge, 0, .0025) + .0038 * (1 - smooth(edge, .0035, .0065)) * smooth(edge, 0, .002)
    elif .216 < z and abs(u) < .090 and rho < .110:                           # the framed field
        edge = min(.090 - abs(u), z - .216, .110 - rho)
        h = .0062 * smooth(edge, 0, .003) * (1 - smooth(edge, .007, .011)) + .0008
    if h < .002:
        body = [limb(-.024, .404, .034, .400, .0175), limb(-.028, .412, -.046, .448, .0095), limb(-.046, .450, -.064, .438, .0072),        # horse
                limb(.034, .398, .043, .348, .0072), limb(.043, .348, .036, .306, .0050), limb(.026, .392, .022, .345, .0068), limb(.022, .345, .029, .306, .0048),
                limb(-.024, .394, -.030, .345, .0066), limb(-.030, .345, -.025, .306, .0046), limb(-.030, .396, -.050, .372, .0062), limb(-.050, .372, -.044, .344, .0046),
                limb(.040, .410, .054, .384, .0060), limb(.054, .384, .050, .345, .0050),
                limb(.004, .424, .000, .470, .0112, 1.25), limb(-.003, .488, -.002, .491, .0082, 1.3), limb(.004, .422, -.010, .384, .0062, 1.4),  # rider
                limb(.004, .464, .026, .474, .0044, 1.3), limb(.026, .474, .036, .504, .0030, 1.2), limb(.008, .462, .036, .440, .0092), limb(.036, .440, .050, .412, .0075),
                limb(.064, .300, .064, .346, .0100), limb(.062, .364, .062, .366, .0074, 1.2), limb(.062, .344, .050, .378, .0045, 1.2),           # beggar
                limb(-.078, .298, .080, .298, .0045, .7)]
        h = max(h, *body)
    if z < .300:                                                              # below: a scroll nearly painted out
        h = max(h, .0026 * max(0.0, math.sin(u * 95 + 9 * math.sin(z * 60))) * smooth(z, .222, .235) * (1 - smooth(z, .275, .288)) * (abs(u) < .076))
    return h


def column():
    """Cast-iron St Martin's pattern column with its steel upper tube. Origin
    on the paving, relief facing +X."""
    b = Mesh('Gas lamp column')
    ir = lamp_iron(); worn = M.paint('#121311', name='Lamp iron, scuffed foot', rough=.42, beads=.7, wear=1.0, grime=1.0)
    b.lathe(FOOT, worn, seg=64, cap=False)
    b.lathe(DRUM, ir, seg=80, cap=False)
    b.lathe(BULB, ir, seg=64, cap=False)
    b.lathe(BAND, ir, seg=48, cap=False); b.lathe(ROSETTES, ir, seg=48, cap=False); b.lathe(BALLS, ir, seg=48, cap=False)
    b.lathe(SHAFT, ir, seg=48, cap=False); b.lathe(COLLARS, ir, seg=48, cap=False); b.lathe(TUBE, ir, seg=36, cap=False)
    # ribbed bell, leaves, flutes, a sleeve of upright tongues
    carved(b, BELL, lambda a, z: .0048 * math.exp(-(off_axis(a, 16) / .055) ** 2) * smooth(z, .982, 1.0) * (1 - smooth(z, 1.122, 1.133)), ir)

    def leaf(a, z):
        t = (z - 1.170) / .142; d = abs(off_axis(a, 8)); w = .92 * math.sqrt(max(t, 0)) * max(1 - t, 0) ** .8 * .9
        return .0034 * (1 - smooth(d, w * .8, w + .03)) * smooth(t, .02, .1) * (1 - smooth(t, .9, 1)) + .0013 * math.exp(-(d / .035) ** 2) * (t < .9)
    carved(b, LEAFY, leaf, ir)
    carved(b, FLUTED, lambda a, z: -.0021 * max(0, math.cos(16 * a)) ** .6 * smooth(z, 1.356, 1.366) * (1 - smooth(z, 1.412, 1.428)), ir)
    carved(b, SLEEVE, lambda a, z: .0021 * (1 - smooth(abs(off_axis(a, 16)), .13, .175)) * (1 - smooth(z + 1.6 * off_axis(a, 16) ** 2 * .22, 1.588, 1.603)), ir)
    # studs, zigzag and florets between the fillets of the drum
    for z, n in ((.7755, 42), (.6475, 42)):
        for m in ring_of(n, radius_at(DRUM, z) - .001, z):
            b.sphere((0, 0, 0), .0042, ir, m, seg=6, rings=4)
    zz = [polar(.1195, math.pi * k / 14, (.690, .731)[k % 2]) for k in range(28)]
    b.tube(zz, .0034, ir, seg=6, closed=True)
    for k, m in enumerate(ring_of(28, .1190, 0)):
        for dz, dy in ((0, -.0052), (0, .0052), (.0085, 0)):
            b.sphere((0, dy, .722 + dz * .8 if k % 2 == 0 else .698 - dz * .8), .0036, ir, m, seg=6, rings=4)
    for z, n, r, q in ((1.1765, 26, .0728, .0036), (1.3335, 10, .0545, .0050), (1.5185, 24, .0560, .0032), (1.6035, 16, .0548, .0040), (3.106, 24, .0522, .0036)):
        for m in ring_of(n, r, z):
            b.sphere((0, 0, 0), q, ir, m, seg=6, rings=4)
    for m in ring_of(8, .0668, 1.472, math.radians(11)):                       # the eight balls
        b.sphere((0, 0, 0), .0172, ir, m, seg=16, rings=10)
    # two ribbons winding up the shaft
    z0, z1, rise, first = RIBBON
    for start in (first, first + math.pi):
        pts, outs = [], []
        for i in range(132):
            z = z0 + (z1 - z0) * i / 131; a = start + 2 * math.pi * (z - z0) / rise
            pts.append(polar(radius_at(SHAFT, z) - .0008, a, z)); outs.append(polar(1, a, 0))
        sweep(b, pts, outs, [(-.0068, 0), (.0068, 0), (.0056, .0032), (.0036, .0022), (-.0036, .0022), (-.0056, .0032)], ir)
    # relief panel, wrapped on the drum, and its lettering
    nu, nz = 72, 108
    v = []
    for j in range(nz + 1):
        z = .205 + (.660 - .205) * j / nz
        for i in range(nu + 1):
            u = -.112 + .224 * i / nu; r = radius_at(DRUM, z)
            v.append(polar(r + _saint(u, z), u / r, z))
    b.add(v, [(j * (nu + 1) + i, j * (nu + 1) + i + 1, (j + 1) * (nu + 1) + i + 1, (j + 1) * (nu + 1) + i) for j in range(nz) for i in range(nu)], ir, smooth=True)

    def on_label(x, y, z):
        a = x / .137; rho = .1355 + y; u, h = rho * math.sin(a), .498 + rho * math.cos(a)
        r = radius_at(DRUM, h); return polar(r + .0044 + z, u / r, h)
    letters(b, 'ST MARTIN IN THE FIELDS', 'ArimoB', on_label, ir, width=.176, relief=.0016, res=2)
    # oval foundry plate, set screws of the tube socket
    for m in ring_of(1, .0655, 1.232, math.radians(62)):
        b.lathe([(.0200, -.004), (.0200, .0022), (.0185, .0032), (.0168, .0022), (0, .0022)], ir, m @ R('Y', 90) @ S(.58, 1.55, 1), seg=28, cap=False)
        for dz, s in ((.0034, 'W. SUGG & Co'), (-.0036, 'WESTMINSTER')):
            letters(b, s, 'ArimoB', lambda x, y, z, dz=dz: (.0024 + z, x, y + dz), ir, m, height=.0046, relief=.0006, res=1)
    for m in ring_of(3, .052, 3.320, math.radians(20)):
        b.lathe([(.0095, 0), (.0095, .005), (.0060, .007), (.0060, .016), (.0088, .017), (.0088, .024), (.0050, .026)], ir, m @ R('Y', 90), seg=8)
    b.sphere((.0425, -.012, 2.085), .021, ir, seg=16, rings=10, squash=(.75, 1, 1.15))  # a casting lump under the paint
    # bitumen run round the foot
    r = rng('lamp foot'); n = 40
    rad = [.205 + .035 * math.sin(2 * math.pi * k / n * 3 + 1) * r.random() + r.uniform(-.012, .012) for k in range(n)]
    b.add([polar(.145, 2 * math.pi * k / n, .010) for k in range(n)] + [polar(rad[k], 2 * math.pi * k / n, .0) for k in range(n)],
          [(k, n + k, n + (k + 1) % n, (k + 1) % n) for k in range(n)], M.ground('Bitumen seal', '#2B2A29', None, None, micro=.5, film_rough=.12, spots=False), smooth=True)
    return shared(b)


def ladder_rest():
    """Twin scrolls across the column and, on +Y only, the long leaf arm the
    lamplighter leaned his ladder on. Origin at the collar centre."""
    half = Mesh('half'); ir = lamp_iron()
    ridge = [(.0074, -.0134), (.0118, -.0108), (.0124, -.0080), (.0089, -.0050), (.0113, -.0022), (.0113, .0022), (.0089, .0050), (.0124, .0080), (.0118, .0108), (.0074, .0134)]
    section = ridge + [(-x, -y) for x, y in ridge]
    # bar, then the volute: from the bar out, down and round to the eye
    sweep(half, [(0, .040, 0), (0, .070, .002), (0, .095, .004), (0, .118, .001)], (0, 0, 1), section, ir, grow=(1.25, 1.1, 1.05, 1.0), smooth_=True)
    cy, cz, n = .111, -.076, 88
    turn = [(math.radians(94 - 734 * i / n), .0690 - .0540 * (i / n) ** .9) for i in range(n + 1)]
    coil = [(0, cy + .90 * r * math.cos(a), cz + r * math.sin(a)) for a, r in turn]
    sweep(half, coil, [(0, y - cy, z - cz) for _, y, z in coil], section, ir, grow=[1.0 - .46 * (i / n) for i in range(n + 1)], smooth_=True)
    half.sphere((0, cy, cz), .0125, ir, seg=16, rings=10, squash=(1.0, 1, 1))
    # husk where they meet, with the ear standing up from it
    for y, z, rr, a in ((.098, .009, .017, 30), (.117, .004, .019, -12), (.134, -.010, .016, -48)):
        half.sphere((0, 0, 0), rr, ir, T(0, y, z) @ R('X', a), seg=12, rings=8, squash=(.86, .62, 1.15))
    ear = bezier((0, .086, .006), (0, .099, .024), (0, .122, .028), (0, .123, .052), 8) + [(0, .118, .060), (0, .111, .060)]
    half.tube(ear, [.0150, .0145, .0140, .0132, .0122, .0110, .0100, .0092, .0086, .0074, .0050], ir, seg=8)

    def lobe(b, y, z, rr, deg, thick, wide):
        """One leaf lobe hanging from (y, z), with a raised crescent for its rim."""
        m = T(0, y, z) @ R('X', deg)
        b.sphere((0, 0, 0), rr, ir, m, seg=14, rings=10, squash=(thick, wide, 1.0))
        for s in (-1, 1):
            rim = [math.radians(-150 + 30 * k) for k in range(8)]
            b.tube([(s * rr * thick * .80, rr * wide * .60 * math.cos(a), rr * .66 * math.sin(a)) for a in rim], [.0012, .0024, .0030, .0032, .0032, .0028, .0022, .0010], ir, m, seg=6)
    # leaf under the volute, curling back to a small knob against the column
    for y, z, rr, a in ((.128, -.148, .0185, 40), (.105, -.158, .0200, 10), (.083, -.153, .0180, -22)):
        lobe(half, y, z, rr, a, .56, .80)
    half.tube([(0, .076, -.145), (0, .065, -.132), (0, .054, -.128), (0, .047, -.132)], (.0105, .0092, .0082, .0074), ir, seg=8)
    half.sphere((0, .050, -.134), .0125, ir, seg=12, rings=8)
    b = Mesh('Gas lamp ladder rest')
    b.merge(half); b.merge(half, S(1, -1, 1))
    # the arm: round rib on top, a web, and leaf lobes overlapping below
    rib = bezier((0, .120, -.002), (0, .200, .004), (0, .290, .020), (0, .352, .040), 14) + [(0, .370, .052), (0, .383, .068), (0, .385, .084), (0, .377, .095), (0, .366, .093)]
    b.tube(rib, [.0118 - .0030 * i / len(rib) for i in range(len(rib) - 5)] + [.0105, .0120, .0130, .0125, .0100], ir, seg=10)
    lower = [(.352, .024), (.330, .006), (.290, -.008), (.240, -.018), (.190, -.024), (.150, -.028)]
    web = [(y, z) for _, y, z in rib[:15]][::2] + lower
    k = len(web)
    b.add([(-.0045, y, z) for y, z in web] + [(.0045, y, z) for y, z in web],
          [tuple(range(k)), tuple(reversed(range(k, 2 * k)))] + [(i, k + i, k + (i + 1) % k, (i + 1) % k) for i in range(k)], ir)
    for i in range(5):
        lobe(b, .176 + i * .0365, -.022 + i * .0062 + (.005 if i == 4 else 0), .0330 - i * .0022, 50, .40, .82)
    return shared(b)


# --------------------------------------------------------------------------
# gas lamp: the lantern
# --------------------------------------------------------------------------
def stadium(w, h, n=8):
    """Outline with round ends, counter-clockwise, in (across, up)."""
    r = w / 2
    return [(r * math.cos(a), h / 2 - r + r * math.sin(a)) for a in (math.pi * k / n for k in range(n + 1))] + \
           [(-r * math.cos(a), -h / 2 + r - r * math.sin(a)) for a in (math.pi * k / n for k in range(n + 1))]


def control_box(b, ir):
    """The square box with the clockwork: domed SUGG cover facing +X, a hinged
    door with an arched head on the far side, a tap handle on the south."""
    w, z0, z1 = BOX
    b.bevel_box(-.074, .074, -.074, .074, 3.816, 3.830, ir, .004); b.bevel_box(-.080, .080, -.080, .080, 3.828, z0 + .004, ir, .004)
    b.bevel_box(-w, w, -w, w, z0, z1 - .018, ir, .006)
    b.bevel_box(-w - .005, w + .005, -w - .005, w + .005, z1 - .020, z1 - .008, ir, .004); b.bevel_box(-w + .012, w - .012, -w + .012, w - .012, z1 - .010, z1, ir, .004)
    # cover: flange plate, then a domed stadium
    zc = .5 * (z0 + z1) - .012
    b.bevel_box(w - .002, w + .005, -.070, .070, z0 + .012, z1 - .026, ir, .003)
    steps = [(0, .004), (0, .012), (.0035, .0205), (.010, .0280), (.020, .0335), (.033, .0365)]
    v = []
    for inset, x in steps:
        v += [(w + x, y, zc + z) for y, z in stadium(.112 - 2 * inset, .214 - 2 * inset)]
    n = len(v) // len(steps)
    F = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(len(steps) - 1) for k in range(n)]
    b.add(v, F + [tuple(range((len(steps) - 1) * n, len(steps) * n))], ir, smooth=True)
    letters(b, 'SUGG', 'ArimoB', lambda x, y, z: (w + .0365 - 3.2 * max(0, abs(x) - .022) ** 2 * 6 + z, x, zc + .034 + y), ir, width=.078, relief=.0030)
    for sy in (-1, 1):
        for zz in (z0 + .024, z1 - .040):
            b.sphere((w + .005, sy * .060, zz), .0062, ir, seg=8, rings=6, squash=(.7, 1, 1))
    # door with an arched head, hinge lugs and a knob
    zb = z0 + .128
    door = [(-.066, zb), (.066, zb), (.066, z1 - .050)] + [(.050 * math.cos(a), z1 - .050 + .018 * math.sin(a)) for a in (math.pi * k / 10 for k in range(11))] + [(-.066, z1 - .050)]
    k = len(door)
    for grow, x in ((1.0, .0065), (.86, .0085)):
        cz = .5 * (zb + z1 - .040); pts = [(y * grow, cz + (z - cz) * grow) for y, z in door]
        b.add([(-w - x, y, z) for y, z in pts] + [(-w + .002, y, z) for y, z in pts],
              [tuple(reversed(range(k)))] + [(i, (i + 1) % k, k + (i + 1) % k, k + i) for i in range(k)], ir)
    b.bevel_box(-w - .013, -w + .002, -.070, .070, zb - .010, zb + .001, ir, .003)
    for y in (-.063, .063):
        b.tube([(-w - .006, y - .012, z1 - .034), (-w - .006, y + .012, z1 - .034)], .0105, ir, seg=8)
        b.tube([(-w - .006, y - .010, zb - .008), (-w - .006, y + .010, zb - .008)], .0095, ir, seg=8)
    b.sphere((-w - .008, 0, zb - .020), .0085, ir, seg=8, rings=6)
    # tap handle and its spindle
    b.lathe([(.013, 0), (.013, .008), (.007, .010), (.007, .018)], ir, T(-.014, -w, 3.995) @ R('X', 90), seg=10)
    b.tube([(-.014, -w - .016, 4.022), (-.012, -w - .017, 3.985), (-.006, -w - .016, 3.950), (.002, -w - .016, 3.935)], (.0045, .0060, .0050, .0065), ir, seg=6)


def lantern_metal():
    """Everything iron and copper above the tube of an Upright Rochester."""
    b = Mesh('Gas lamp lantern'); ir = lamp_iron()
    control_box(b, ir)
    b.lathe(SHELL, ir, seg=72, cap=False); b.lathe(CAP, ir, seg=48, cap=False)
    # gallery that grips the globe, with three thumbscrews; burner cup
    b.lathe([(.1560, 4.6700), (.1560, 4.6380), (.1595, 4.6340), (.1660, 4.6330), (.1700, 4.6370), (.1715, 4.6480), (.1860, 4.6560), (.1880, 4.6700)], ir, seg=60, cap=False)
    for m in ring_of(3, .170, 4.6435, math.radians(38)):
        b.tube([(0, 0, 0), (.020, 0, 0)], .0040, ir, m, seg=6); b.bevel_box(.018, .023, -.008, .008, -.004, .004, ir, .0015, m)
    b.lathe([(.0740, 4.6420), (.0700, 4.6280), (.0640, 4.6200), (.0600, 4.6320), (0, 4.6340)], ir, seg=32, cap=False)
    z = 4.0945; bend = .100
    for s in (-1, 1):
        y1 = ARM_Y
        elbow = [(0, s * (y1 - bend + bend * math.sin(a)), z + bend * (1 - math.cos(a))) for a in (math.pi / 2 * k / 9 for k in range(10))]
        b.tube([(0, s * .086, z)] + elbow + [(0, s * y1, 4.722)], .0118, ir, seg=12)
        side = R('X', -90 * s)                                       # local +Z runs outwards from the box
        b.lathe([(.0275, 0), (.0275, .010), (.0215, .012), (.0215, .024), (.0165, .026), (.0165, .036), (.0122, .038)], ir, T(0, s * .084, z) @ side, seg=6, smooth=False)
        for zz in (4.232, 4.372):                                    # clamps
            b.lathe([(.0120, 0), (.0168, .001), (.0180, .004), (.0165, .007), (.0165, .013), (.0180, .016), (.0168, .019), (.0120, .020)], ir, T(0, s * y1, zz), seg=12, cap=False)
            b.bevel_box(-.005, .005, s * y1 - .026, s * y1 + .026, zz + .004, zz + .016, ir, .002)
        strap = flat(.0085, .0036)
        for inner in (-1, 1):                                        # thin side straps, curled over at the top
            y = s * (y1 + inner * .0225); top = 4.462 if inner > 0 else 4.408; d = s * inner; r = .0145
            hook = [(0, y + d * (r - r * math.cos(a) * (1 - .10 * a / math.pi)), top + r * math.sin(a) * (1 - .10 * a / math.pi)) for a in (math.radians(k * 26) for k in range(10))]
            start = [(0, y, 4.222), (0, y, 4.30), (0, y, 4.38)]
            sweep(b, start + hook, [(0, -d, 0)] * 3 + [(0, h[1] - y - d * r, h[2] - top) for h in hook], strap, ir)
        cy, cz = s * (y1 - .0755), 4.216                             # the big scroll inside each arm
        spin = curl(0, 0, .0530, .0065, 8, -575, 46)
        spin = [(0, cy + s * p, cz + q) for p, q in spin]
        lead_in = [(0, s * (y1 - .0195), 4.246)]
        path = lead_in + spin
        sweep(b, path, [(0, s, 0)] + [(0, p[1] - cy, p[2] - cz) for p in spin], strap, ir)
        b.lathe([(.0125, 4.676), (.0195, 4.678), (.0195, 4.690), (.0130, 4.693), (.0125, 4.716), (.0150, 4.718), (.0150, 4.728), (.0080, 4.734), (0, 4.736)],
                ir, T(0, s * y1, 0), seg=10, cap=False)
    # drain tap under one arm, by-pass pipe under the other
    b.lathe([(0, -.040), (.0035, -.032), (.0085, -.024), (.0060, -.014), (.0100, -.010), (.0100, 0)], ir, T(0, .132, z - .010), seg=8)
    pipe = bezier((0, -.128, z - .03), (0, -.129, z - .080), (0, -.104, z - .095), (0, -.0955, z - .130), 8)
    b.tube([(0, -.128, z - .008)] + pipe + [(0, -.0950, 3.915), (0, -.086, 3.905)], .0046, ir, seg=7)
    return shared(b)


def brim_enamel():
    """White vitreous enamel on the underside of the brim."""
    b = Mesh('Gas lamp enamel')
    sooty = M.paint('#5C574C', name='Lantern enamel, sooty', rough=.34, beads=0, wear=0, grime=1.0)
    b.lathe([(.1850, 4.6600), (.1960, 4.6705), (.2900, 4.6570), (.3180, 4.6500)], sooty, seg=72, cap=False)
    return shared(b)


def reflector():
    """Enamel dish round the burner. It throws back the third of the light that
    goes upwards, which is what reaches the ground close to the column."""
    b = Mesh('Gas lamp reflector')
    dish, rim = lit_enamel('Lantern reflector, lit', 2800, REFLECTOR, .34), lit_enamel('Lantern reflector, rim', 2700, REFLECTOR * .6, .16)
    b.lathe([(.0745, 4.6260), (.1000, 4.6290), (.1240, 4.6325)], dish, seg=36, cap=False)
    b.lathe([(.1240, 4.6325), (.1420, 4.6345), (.1490, 4.6290), (.1500, 4.6310), (.1495, 4.6400)], rim, seg=36, cap=False)
    return shared(b)


def globe():
    """Clear glass bowl; UVs run in metres round and up the glass."""
    b = Mesh('Gas lamp globe'); gl = globe_glass(); seg = 64
    run = [0.0]
    for (r0, z0), (r1, z1) in zip(GLOBE, GLOBE[1:]):
        run.append(run[-1] + math.hypot(r1 - r0, z1 - z0))
    v = [polar(r, 2 * math.pi * k / seg, z) for r, z in GLOBE for k in range(seg)]
    F, uv = [], []
    for i in range(len(GLOBE) - 1):
        for k in range(seg):
            q = [(i, k), (i, k + 1), (i + 1, k + 1), (i + 1, k)]
            F.append(tuple(a * seg + c % seg for a, c in q)); uv.append([(.98 * c / seg, run[a]) for a, c in q])
    b.add(v, F, gl, smooth=True, uvs=uv)
    return shared(b, None)


def mantles():
    """Six incandescent mantles hanging from their burner nozzles."""
    b = Mesh('Gas lamp mantles'); clay = M.plain('#B9A88C', .7, name='Burner clay')
    lit = M.glow('Gas mantle', temp=2550, strength=60, sample=False, camera=11)
    for k, m in enumerate(ring_of(MANTLES, .0420, GLOBE_Z, .3)):
        r = rng('mantle', k); m = m @ R('X', r.uniform(-4, 4)) @ R('Y', r.uniform(-3, 7))
        b.lathe([(0, -.0270), (.0055, -.0262), (.0104, -.0222), (.0136, -.0140), (.0144, -.0040), (.0138, .0070), (.0118, .0170), (.0088, .0230)], lit, m, seg=14, cap=False)
        b.lathe([(.0095, .0215), (.0102, .0240), (.0100, .0300), (.0070, .0330), (.0070, .0700)], clay, m, seg=10, cap=False)
    return shared(b, None)


def roundel(lamp):
    """No-cycling plate: printed face towards +X, bare black back, bolts, and the
    channels and steel bands that hold it to the shaft (axis at the origin)."""
    rad = lamp['sign'] / 2; b = Mesh(f"Gas lamp {lamp['no']} roundel")
    black = M.iron('Sign back, black', col='#0C0C0D', rough=.34); steel = M.metal('Stainless band', '#A9ACAE', .30)
    x = .078; n = 72
    face = wet_print(f"No cycling roundel, {lamp['end']}", f"roundel_{lamp['end']}.jpg")
    pts = [(rad * math.cos(2 * math.pi * k / n), rad * math.sin(2 * math.pi * k / n)) for k in range(n)]
    b.add([(x + .0032, p, q) for p, q in pts], [tuple(range(n))], face, uvs=[[(.5 + p / rad / 2 * .998, .5 + q / rad / 2 * .998) for p, q in pts]])
    b.lathe([(rad, 0), (rad + .0010, .0008), (rad + .0010, .0026), (rad - .0004, .0032)], black, T(x, 0, 0) @ R('Y', 90), seg=n, cap=False)
    b.add([(x, p, q) for p, q in pts], [tuple(reversed(range(n)))], black)
    up = rad * .70
    for z in (up, -up):
        b.bevel_box(x - .0195, x, -rad * .42, rad * .42, z - .012, z + .012, black, .002)       # channel
        r = .0480
        sweep(b, [polar(r, 2 * math.pi * k / 28, z) for k in range(28)], [polar(1, 2 * math.pi * k / 28, 0) for k in range(28)], flat(.0150, .0022), steel, closed=True)
        b.bevel_box(-.010, .012, -r - .013, -r + .001, z - .009, z + .009, steel, .002); b.tube([(-.014, -r - .007, z), (.017, -r - .007, z)], .0035, steel, seg=6)
        for y in (-.040 * lamp['sign'] / .45, .036 * lamp['sign'] / .45):
            b.lathe([(.0088, 0), (.0088, .0012), (.0066, .0016), (.0058, .0040), (.0030, .0056), (0, .0060)], steel, T(x + .0032, y, z + .004) @ R('Y', 90), seg=12, cap=False)
    return b


def numeral(lamp):
    """The lamp's number, painted on the shaft by hand, with a dash below it."""
    b = Mesh(f"Gas lamp {lamp['no']} number"); white = M.paint('#D5D3C8', name='Number paint, white', rough=.4, beads=.7, wear=0)
    r = radius_at(SHAFT, 1.835) + .0006
    letters(b, str(lamp['no']), 'ArimoB', lambda x, y, z: polar(r, .12 + x / r, 1.835 + y), white, height=.066, res=5)
    r = radius_at(SHAFT, 1.722) + .0005
    b.add([polar(r, .12 + a, 1.722 + dz) for a, dz in ((-.36, -.004), (-.10, -.0035), (.18, -.002), (.44, .001), (.40, .004), (.15, .0045), (-.12, .003), (-.38, .001))],
          [(0, 1, 6, 7), (1, 2, 5, 6), (2, 3, 4, 5)], white)
    return b


def lamp_matrix(lamp):
    """Foot of a lamp on the wet paving, turned and leaning as it stands."""
    x, y = lamp['at']
    return T(x, y, z_at(x, y)) @ R('Z', lamp['turn']) @ R('X', lamp['lean'][0]) @ R('Y', lamp['lean'][1])


def lamp_positions():
    """Court coordinates of the two globe centres, east lamp first."""
    return [tuple(lamp_matrix(q) @ Vector((0, 0, GLOBE_Z))) for q in LAMPS]


def point_light(name, at, watts, temp, size, collection):
    """One real light: watts, kelvin, radius in metres."""
    li = bpy.data.lights.new(name, 'POINT')
    li.energy, li.color, li.shadow_soft_size = watts, kelvin(temp), size
    ob = bpy.data.objects.new(name, li); ob.location = at
    return link(ob, collection)


def gas_lamps():
    """Both lamps share their castings; roundel, number and light are their own."""
    col, rest, metal, enamel, dish, glass, fire = column(), ladder_rest(), lantern_metal(), brim_enamel(), reflector(), globe(), mantles()
    for q in LAMPS:
        name = f"Gas lamp {q['no']}"; c = coll(f"{name}, {q['end']}", coll(ROOT)); m = lamp_matrix(q)
        instance(col, c, name + ' column', m)
        instance(rest, c, name + ' ladder rest', m @ T(0, 0, 3.107) @ R('Z', 0 if q['arm'] > 0 else 180))
        instance(metal, c, name + ' lantern', m)
        shade = instance(enamel, c, name + ' enamel', m)
        instance(dish, c, name + ' reflector', m)
        bowl = instance(glass, c, name + ' globe', m)
        gas = instance(fire, c, name + ' mantles', m)
        for ob in (shade, gas):
            ob.visible_diffuse = False                               # the light below stands in for their glow
        gas.visible_shadow = bowl.visible_shadow = False
        way = R('Z', 0 if q['looks'] > 0 else 180)
        roundel(q).to_object(c, m @ way @ T(0, 0, q['sign_z']) @ R('X', rng('sign', q['no']).uniform(-2.5, 2.5)))
        numeral(q).to_object(c, m @ way, auto_smooth=None)
        light = point_light(f"L gas lamp {q['no']}, {q['end']}", m @ Vector((0, 0, GLOBE_Z)), GAS_WATTS, GAS_KELVIN, .05, c)
        # a few centimetres from the mantles the white enamel would burn out and swallow the globe
        own = bpy.data.collections.get('Not lit by the gas lamps') or bpy.data.collections.new('Not lit by the gas lamps'); own.objects.link(shade)
        for k in own.collection_objects: k.light_linking.link_state = 'EXCLUDE'
        light.light_linking.receiver_collection = own


# --------------------------------------------------------------------------
# litter bins
# --------------------------------------------------------------------------
def octagon(o=0.0):
    """Plan of the bin with its cut corners, moved outwards by o, counter-clockwise."""
    x, y = BIN[0] / 2 + o, BIN[1] / 2 + o; c = .066 + .586 * o
    return [(x - c, -y), (x, -y + c), (x, y - c), (x - c, y), (-x + c, y), (-x, y - c), (-x, -y + c), (-x + c, -y)]


def loft(b, steps, mat, cap=False):
    """Skin through bin outlines given as (offset, height)."""
    v = [(x, y, z) for o, z in steps for x, y in octagon(o)]; n = len(steps)
    b.add(v, [(i * 8 + k, i * 8 + (k + 1) % 8, i * 8 + 8 + (k + 1) % 8, i * 8 + 8 + k) for i in range(n - 1) for k in range(8)] + ([tuple(range(n * 8 - 8, n * 8))] if cap else []), mat)


def sticker(b, key, mat, m, w):
    """Label from the printed sheet, w metres wide, centred on m (local +Z faces out)."""
    x, y, a, c = LABELS[key]; h = w * c / a
    b.quad((-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0), mat, m,
           uv=[(x / 1000, 1 - (y + c) / 640), ((x + a) / 1000, 1 - (y + c) / 640), ((x + a) / 1000, 1 - y / 640), (x / 1000, 1 - y / 640)])


def rubbish(b, r):
    """What Christmas Day left in the bin, seen through the openings."""
    papers = [M.plain('#B9B4A6', .8, name='Crumpled paper'), M.plain('#7C1A1E', .35, name='Gift wrap, red'),
              M.plain('#A58A4A', .4, name='Gift wrap, gold'), M.plain('#6E5A41', .85, name='Brown paper bag')]
    b.quad((-.38, -.17, .66), (.38, -.17, .66), (.38, .17, .66), (-.38, .17, .66), M.plain('#070707', .9, name='Inside of the bin'))
    for k in range(16):
        c = Vector((r.uniform(-.34, .34), r.uniform(-.13, .13), r.uniform(.68, .80))); q = r.uniform(.035, .075)
        ball = Mesh('paper'); ball.sphere((0, 0, 0), q, r.choice(papers), seg=9, rings=6)
        ball.v = [tuple(p * r.uniform(.62, 1.12) for p in v) for v in ball.v]
        ball.sm = [False] * len(ball.sm)
        b.merge(ball, T(*c) @ R('Z', r.uniform(0, 360)) @ R('X', r.uniform(0, 90)))
    b.lathe([(.027, 0), (.038, .095), (.040, .096), (.040, .100), (.036, .100), (.030, .012), (0, .010)],
            M.plain('#C9C5B8', .6, name='Paper cup'), T(-.20, -.10, .80) @ R('X', 38) @ R('Y', 24), seg=16)
    b.lathe([(.040, -.10), (.041, .03), (.030, .075), (.016, .110), (.0145, .170), (.017, .172), (.017, .185), (.013, .187)],
            M.paint('#10231A', name='Bottle glass, green', rough=.06, wear=0), T(.22, .06, .76) @ R('X', -28) @ R('Y', 30), seg=16)


def litter_bin(k):
    """Twin litter and recycling bin: cut corners, gilt bands, a hipped lid with
    two openings on either long side."""
    r = rng('litter bin', k); b = Mesh(f'Litter bin {k + 1}')
    body = M.paint('#0E0F10', name='Bin enamel, black', rough=.30, wear=.9, grime=.8); gilt = M.paint('#8A6B2A', name='Bin bands, old gold', rough=.38, beads=.5)
    zinc = M.paint('#6F7577', name='Bin lid cap, grey', rough=.42, beads=.4, wear=0); lime = M.paint('#86A51F', name='Recycling flap, lime', rough=.35, beads=.4, wear=0)
    grey = M.paint('#4C5052', name='Litter flap, grey', rough=.4, beads=.4, wear=0); hole = M.plain('#050505', .8, name='Bin opening'); steel = M.metal('Bin rivets', '#B7B9B8', .35)
    prints = wet_print('Bin labels', 'bin_labels.jpg', .42); white = M.paint('#A9A79C', name='Paint splashes', rough=.6, beads=.3, wear=0)
    L_, D_, H, top = BIN; X, Y = L_ / 2, D_ / 2
    loft(b, [(-.014, .0), (-.014, .028), (-.002, .032), (0, .036), (0, H),
             (-.006, H + .002), (-.006, H + .012), (.010, H + .014), (.014, H + .020), (.014, H + .042), (.008, H + .050)], body)
    for z in (.044, H - .072):                                             # pairs of gilt lines
        for dz in (0, .029):
            loft(b, [(0, z + dz), (.0022, z + dz + .001), (.0022, z + dz + .021), (0, z + dz + .022)], gilt)
        for x, y, a in [(s * X, u, 90 * s) for s in (-1, 1) for u in (-.115, -.085, .09, .12)] + [(u, s * Y, 90 - 90 * s) for s in (-1, 1) for u in (-.34, -.31, .0, .31, .34)]:
            for dz in (.011, .040):
                b.lathe([(.0042, .0018), (.0030, .0040), (0, .0048)], steel, T(x, y, z + dz) @ R('Z', a) @ R('X', 90) @ T(0, 0, 0), seg=6, cap=False)
    for s in (-1, 1):                                                      # door edge on either end
        for x, w, t, mt in ((-.098, .0055, .0008, hole), (-.090, .0100, .0030, body)):
            b.bevel_box(s * X - .001 * s, s * (X + t), s * x - w / 2, s * x + w / 2, .036, H, mt, .001)
    # lid: four slopes meeting under a low cap
    z0, z1, tx, ty = H + .050, top, .200, .080; o = octagon(.008); y0 = Y + .008; x0 = o[0][0]
    for s in (1, -1):
        m = R('Z', 0 if s > 0 else 180)
        P = lambda u, v, n=0.0: (u, -y0 + (y0 - ty) * v - n * (z1 - z0) / ln, z0 + (z1 - z0) * v + n * (y0 - ty) / ln)
        ln = math.hypot(y0 - ty, z1 - z0)
        b.add([P(-.056, 0), P(.056, 0), P(.056, 1), P(-.056, 1)], [(0, 1, 2, 3)], body, m)
        for e, rim in ((-1, grey), (1, lime)):
            outer = [(e * x0, 0), (e * .056, 0), (e * .056, 1), (e * tx, 1)]; cut = [(e * .335, .11), (e * .078, .11), (e * .078, .86), (e * .190, .86)]
            wide = [(e * .347, .065), (e * .066, .065), (e * .066, .905), (e * .186, .905)]
            q = [P(*c) for c in outer] + [P(*c) for c in wide]; lip = [P(*c) for c in wide] + [P(*c, .007) for c in wide] + [P(*c, .007) for c in cut] + [P(*c, -.10) for c in cut]
            ring = lambda i: [(i + j, i + (j + 1) % 4, i + 4 + (j + 1) % 4, i + 4 + j) for j in range(4)]
            turn = (lambda F: F) if e < 0 else (lambda F: [f[::-1] for f in F])
            b.add(q, turn(ring(0)), body, m); b.add(lip, turn(ring(0) + ring(4)), rim, m); b.add(lip, turn(ring(8)), rim if e > 0 else hole, m)
        b.add([P(-.040, .20, .003), P(.040, .20, .003), P(.040, .88, .003), P(-.040, .88, .003)], [(0, 1, 2, 3)], zinc, m)      # stub plate
        b.add([P(-.014, .52, .0036), P(.014, .52, .0036), P(.014, .70, .0036), P(-.014, .70, .0036)], [(0, 1, 2, 3)], hole, m)
        ex, ey = X + .008, o[1][1]
        b.add([(ex, ey, z0), (ex, -ey, z0), (tx, ty, z1), (tx, -ty, z1), (x0, -y0, z0), (x0, y0, z0)], [(0, 1, 2, 3), (4, 0, 3), (1, 5, 2)], body, m)
        for u in (-.30, -.10, .10, .30):
            b.lathe([(.0055, 0), (.0040, .0030), (0, .0038)], steel, m @ T(u, -Y - .014, H + .031) @ R('X', 90), seg=6, cap=False)
    a, c = tx + .012, ty + .012
    b.add([(x, y, z1 + dz) for dz in (-.004, .004) for x, y in ((-a, -c), (a, -c), (a, c), (-a, c))] + [(-.10, 0, z1 + .046), (.10, 0, z1 + .046)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 9, 8), (6, 7, 8, 9), (5, 6, 9), (7, 4, 8), (3, 2, 1, 0)], zinc)
    # labels on both long sides; a few have been stuck on by strangers
    for s in (1, -1):
        side = R('Z', 0 if s > 0 else 180) @ T(0, -Y - .0008, 0) @ R('X', 90)
        put = lambda key, x, z, w, turn=0.0, lift=0.0: sticker(b, key, prints, side @ T(x, z, lift) @ R('Z', turn + r.uniform(-.7, .7)), w)
        put('litter', -.232, H - .138, .292); put('stub', -.030, H - .138, .086)
        for i, key in enumerate(('glass', 'paper', 'plastic', 'cans')):
            put(key, .262, H - .138 - i * .108, .240)
        put('gig' if (s > 0) == (k == 0) else 'white', -.17 + .1 * r.random(), .40 + .12 * r.random(), .118, r.uniform(-14, 14), .0006)
    for s, key, y, z, w, a in ((1, 'pink', .05, .47, .085, 7), (-1, 'gig', -.03, .55, .135, -11)):
        sticker(b, key, prints, R('Z', 90 * s) @ T(y, -X - .0008, z) @ R('X', 90) @ R('Z', a + 9 * k), w)
    # scuffs and splashes of old paint
    for _ in range(95):
        s, long_ = r.choice((-1, 1)), r.random() < .45
        half = (X - .07) if long_ else (Y - .07); u, z = r.uniform(-half, half), .10 + (H - .22) * r.random() ** 1.5
        w, h = r.uniform(.0012, .0045), r.uniform(.0015, .0060) * (1 if r.random() < .75 else r.uniform(3, 9)); n = r.randint(5, 7)
        m = R('Z', (0 if s > 0 else 180) if long_ else 90 * s) @ T(u, -(Y if long_ else X) - .0004, z) @ R('X', 90) @ R('Z', r.uniform(-14, 14))
        b.add([(w * math.cos(2 * math.pi * i / n) * r.uniform(.6, 1.2), h * math.sin(2 * math.pi * i / n) * r.uniform(.6, 1.2), 0) for i in range(n)], [tuple(range(n))], white, m)
    rubbish(b, r)
    if k == 1:                                                             # somebody's last coffee, left out in the rain
        b.lathe([(.029, 0), (.041, .108), (.044, .109), (.044, .116), (.040, .119), (.040, .124), (0, .123)],
                M.plain('#B7A78C', .55, name='Coffee cup, kraft'), T(.045, .012, z1 + .040) @ R('X', 3), seg=20)
    return b


def bin_matrix(q):
    """Where a bin has been left, beside its lamp."""
    x, y = LAMPS[q['lamp']]['at']; x, y = x + q['at'][0], y + q['at'][1]
    return T(x, y, z_at(x, y)) @ R('Z', q['turn'])


# --------------------------------------------------------------------------
# bicycle
# --------------------------------------------------------------------------
WHEEL_R = .335
AXLE_R, AXLE_F, CRANK = Vector((-.440, 0, WHEEL_R)), Vector((.598, 0, WHEEL_R)), Vector((0, 0, .275))
HEAD, STEER = Vector((.378, 0, .850)), Vector((-.311, 0, .951))


def on_circle(c, q, degs, y=0.0):
    """Points on a circle round c in the plane of the frame, and the way outwards."""
    w = [math.radians(a) for a in degs]
    return [(c.x + q * math.cos(a), y, c.z + q * math.sin(a)) for a in w], [(math.cos(a), 0, math.sin(a)) for a in w]


def wheel(b, m, rubber, chrome, r):
    """Tyre, rim, crossed spokes and hub; the axle lies along local Y."""
    n = 52; ring = [2 * math.pi * k / n for k in range(n)]
    b.tube([(.3205 * math.cos(a), 0, .3205 * math.sin(a)) for a in ring], .0150, rubber, m, seg=8, closed=True)
    sweep(b, [(.3020 * math.cos(a), 0, .3020 * math.sin(a)) for a in ring], [(math.cos(a), 0, math.sin(a)) for a in ring],
          [(-.0105, .006), (-.0105, -.004), (-.006, -.008), (.006, -.008), (.0105, -.004), (.0105, .006)], chrome, m, closed=True, smooth_=True)
    for k in range(32):
        a = 2 * math.pi * (k + .5) / 32; s = 1 if k % 2 else -1; t = a + (1 if k % 4 < 2 else -1) * 1.15
        b.tube([(.0195 * math.cos(t), s * .029, .0195 * math.sin(t)), (.2960 * math.cos(a), s * .002, .2960 * math.sin(a))], .0011, chrome, m, seg=3)
    hub = [(.0110, 0), (.0120, .024), (.0225, .027), (.0225, .031), (.010, .033), (.010, .039), (.006, .040), (.006, .050)]
    b.lathe([(q, -z) for q, z in hub[:0:-1]] + hub, chrome, m @ R('X', 90), seg=14)
    a = r.uniform(0, 6.28)
    b.tube([(.294 * math.cos(a), 0, .294 * math.sin(a)), (.262 * math.cos(a), 0, .262 * math.sin(a))], .0032, rubber, m, seg=5)


def mudguard(b, c, a0, a1, mat, chrome, stays, m=None):
    """Rolled steel guard round a wheel centred on c, with its wire stays."""
    pts, out = on_circle(c, .352, [a0 + (a1 - a0) * i / 26 for i in range(27)])
    shell = [(-.0225, -.012), (-.0185, -.0025), (0, .0015), (.0185, -.0025), (.0225, -.012), (.0215, -.012), (.0175, -.0038), (0, 0), (-.0175, -.0038), (-.0215, -.012)]
    sweep(b, pts, out, shell, mat, m)
    for a in stays:
        a = math.radians(a)
        for s in (-1, 1):
            b.tube([(c.x + .010, s * .052, c.z), (c.x + .335 * math.cos(a), s * .027, c.z + .335 * math.sin(a))], .0020, chrome, m, seg=5)


def bicycle_mesh(steer):
    """A 1970s sports roadster, x forwards, y to its left, wheels on z = 0."""
    b = Mesh('Bicycle'); r = rng('bicycle')
    green = M.paint('#1B3D35', name='Bicycle paint, bottle green', rough=.17, wear=0, grime=.6); chrome = M.metal('Bicycle chrome', '#C6C8C9', .17)
    rubber = M.paint('#111110', name='Tyre rubber, wet', rough=.55, beads=.5, wear=0); black = M.paint('#0D0D0E', name='Bicycle guards, black', rough=.2, wear=0)
    grip = M.paint('#4A2C1A', name='Grips, brown', rough=.45, beads=.6, wear=0); cream = M.paint('#C9C2AC', name='Tail patch, cream', rough=.3, wear=0)
    red = M.paint('#7E0A0C', name='Rear reflector', rough=.08, wear=0); along = R('X', 90)
    # frame, with lugs
    seat = Vector((-.168, 0, .792))
    for p, q, t in ((CRANK, seat, .0143), ((-.160, 0, .770), (.384, 0, .831), .0127), (CRANK, (.408, 0, .757), .0143)):
        b.tube([p, q], t, green, seg=12)
    b.tube([HEAD + STEER * .012, HEAD - STEER * .128], .0165, green, seg=14)
    for t, z in ((.0205, .014), (.0205, -.130)):
        b.tube([HEAD + STEER * z, HEAD + STEER * (z + .013)], t, chrome, seg=14)
    for s in (-1, 1):
        b.tube([(-.010, s * .020, .277), (-.16, s * .036, .298), (-.428, s * .058, .335)], (.0100, .0092, .0070), green, seg=8)
        b.tube([(-.162, s * .015, .776), (-.215, s * .034, .688), (-.434, s * .058, .343)], .0072, green, seg=8)
        b.bevel_box(-.455, -.418, s * .058 - .002, s * .058 + .002, .322, .352, green, .001)
    b.tube([(-.226, -.034, .672), (-.226, .034, .672)], .0055, green, seg=6)
    b.lathe([(.0205, -.035), (.0215, -.031), (.0215, .031), (.0205, .035)], green, T(*CRANK) @ along, seg=16)
    b.tube([(-.156, 0, .755), (-.171, 0, .800)], .0172, green, seg=12); b.tube([(-.163, 0, .778), (-.198, 0, .884)], .0128, chrome, seg=10)
    # rear wheel, chain and cranks: the near crank points forwards, clear of the lamp
    wheel(b, T(*AXLE_R) @ R('Y', 13), rubber, chrome, r)
    mudguard(b, AXLE_R, 8, 204, black, chrome, (152, 196))
    pts, out = on_circle(AXLE_R, .3532, range(184, 204, 3))
    sweep(b, pts, out, [(-.0215, -.0075), (-.0185, -.0015), (0, .0022), (.0185, -.0015), (.0215, -.0075), (0, .0012)], cream)
    b.lathe([(.017, 0), (.018, .006), (.015, .011), (0, .013)], red, T(-.440 - .350, 0, .372) @ R('Y', -84), seg=16)
    y = -.045
    b.lathe([(.0700, -.0014), (.0925, -.0014), (.0925, .0014), (.0700, .0014), (.0700, -.0014)], chrome, T(0, y, CRANK.z) @ along, seg=44, cap=False)
    for k in range(5):
        a = 2 * math.pi * k / 5 + .5
        b.tube([(0, y, CRANK.z), (.074 * math.cos(a), y, CRANK.z + .074 * math.sin(a))], (.0085, .0050), chrome, seg=6)
    b.lathe([(.022, -.006), (.036, -.004), (.036, .004), (.022, .006)], chrome, T(AXLE_R.x, y, AXLE_R.z) @ along, seg=20)
    (p0, o0), (p1, o1) = on_circle(CRANK, .0925, range(-88, 93, 15), y), on_circle(AXLE_R, .037, range(92, 273, 20), y)
    sweep(b, p0 + p1, o0 + o1, [(-.0032, -.0036), (.0032, -.0036), (.0032, .0036), (-.0032, .0036)], M.metal('Chain, oiled', '#4A4640', .45), closed=True)
    for s, a in ((1, -14), (-1, 166)):
        a = math.radians(a); e = Vector((.168 * math.cos(a), s * .072, CRANK.z + .168 * math.sin(a)))
        b.tube([(0, s * .058, CRANK.z), (e.x * .5, s * .064, .5 * (CRANK.z + e.z)), e], (.0115, .0085, .0095), chrome, seg=8)
        b.tube([(e.x, s * .066, e.z), (e.x, s * .178, e.z)], .0045, chrome, seg=6)
        for dx in (-.030, .030):
            b.bevel_box(e.x + dx - .011, e.x + dx + .011, s * .088, s * .172, e.z - .010, e.z + .010, rubber, .003)
        for yy in (.086, .174):
            b.bevel_box(e.x - .044, e.x + .044, s * yy - .0012, s * yy + .0012, e.z - .009, e.z + .009, chrome, .0008)
    # saddle frame: two coil springs and the clamp, the rest is under the bag
    for s in (-1, 1):
        b.tube([(-.285 + .012 * math.cos(q), s * .045 + .012 * math.sin(q), .892 + .0050 * q / 1.2) for q in (i * .7 for i in range(18))], .0024, chrome, seg=5)
        b.tube([(-.285, s * .045, .890), (-.205, s * .020, .893), (-.075, s * .010, .915)], .0032, chrome, seg=5)
    b.bevel_box(-.212, -.182, -.020, .020, .876, .904, chrome, .004)
    # everything that steers
    f = Mesh('steering'); w = T(*AXLE_F) @ R('Y', 40)
    wheel(f, w, rubber, chrome, r)
    mudguard(f, AXLE_F, 34, 196, black, chrome, (150, 188))
    for s in (-1, 1):
        blade = bezier((.421, .712), (.475, .545), (.530, .372), (.598, .335), 9); spread = (.034, .040, .045, .049, .052, .053, .054, .054, .054, .054)
        f.tube([(x, s * q, z) for (x, z), q in zip(blade, spread)], [.0118 - .0052 * i / 9 for i in range(10)], green, seg=8)
        bar = [(x, s * q, z) for x, q, z in ((.425, 0, .930), (.432, .05, .932), (.438, .10, .940), (.434, .155, .948), (.416, .205, .952),
                                            (.383, .243, .952), (.340, .265, .949), (.290, .278, .945), (.245, .286, .941))]
        f.tube(bar, .0110, chrome, seg=10); f.tube(bar[5:] + [(.238, s * .287, .940)], (.0145, .0155, .0152, .0155, .0145), grip, seg=10)
        f.tube([(.418, s * .200, .952), (.416, s * .204, .934)], .0085, chrome, seg=8)
        f.tube([(.414, s * .206, .932), (.392, s * .236, .912), (.350, s * .259, .904), (.285, s * .272, .906)], (.0045, .0042, .0040, .0050), chrome, seg=6)
        f.tube(bezier((.418, s * .200, .932), (.52, s * .15, .90), (.52, s * .03, .84), (.447, s * .012, .745), 12), .0022, black, seg=5)
    f.tube([HEAD + STEER * .01, HEAD + STEER * .072], .0111, chrome, seg=10)
    f.tube([HEAD + STEER * .055, (.392, 0, .925), (.425, 0, .930)], (.0128, .0125, .0145), chrome, seg=10)
    f.tube([(.420, -.040, .722), (.420, .040, .722)], .0125, green, seg=8)
    f.lathe([(.024, 0), (.025, .003), (.022, .014), (.013, .021), (0, .023)], chrome, T(.436, -.092, .950) @ R('X', 8), seg=20)      # bell
    lamp = T(.455, 0, .802) @ R('Y', 86)                                    # dynamo head lamp, off
    f.lathe([(0, -.040), (.018, -.036), (.028, -.018), (.031, .010), (.033, .012), (.033, .017), (.029, .018)], black, lamp, seg=20, cap=False)
    f.lathe([(.029, .018), (.018, .0225), (0, .024)], M.metal('Head lamp lens', '#9FA6A6', .10), lamp, seg=20, cap=False)
    f.tube([(.428, 0, .738), (.446, 0, .772), (.448, 0, .790)], .0045, chrome, seg=6)
    b.merge(f, T(*HEAD) @ Matrix.Rotation(math.radians(steer), 4, STEER) @ T(*-HEAD))
    # gear and brake cables along the frame
    b.tube([(.36, .013, .838), (.10, .014, .806), (-.13, .014, .782), (-.20, .012, .73)], .0020, black, seg=5)
    b.tube([(.405, -.014, .748), (.05, -.017, .322), (-.02, -.024, .262), (-.40, -.058, .322)], .0018, black, seg=5)
    return b


def saddle_bag():
    """Carrier bag pulled over the saddle against the rain and knotted round
    the post: broad at the back, narrow over the nose, crumpled underneath.
    UVs are in metres and run across the saddle, so the stripes do too."""
    b = Mesh('Carrier bag over the saddle'); r = rng('carrier bag'); film = carrier_bag(); seg = 56
    ph = [r.uniform(0, 6.28) for _ in range(6)]
    # (size, drop below the crown, how far it is gathered towards the post, crumpling)
    rings = [(.02, 0, 0, 0), (.30, .001, 0, .2), (.58, .004, 0, .3), (.80, .010, 0, .5), (.94, .021, 0, .7), (1.00, .037, .02, .9), (1.01, .053, .05, 1.2), (.97, .068, .14, 1.7),
             (.86, .080, .34, 2.4), (.70, .089, .60, 3.0), (.52, .097, .84, 3.2), (.40, .106, 1.0, 3.2), (.43, .119, 1.0, 3.0), (.56, .134, 1.0, 3.0), (.60, .146, 1.0, 3.4)]
    v, uv = [], []
    for i, (q, drop, pull, fold) in enumerate(rings):
        for k in range(seg + 1):
            a = 2 * math.pi * (k % seg) / seg; c = math.cos(a)
            w = 1 + fold * (.016 * math.sin(7 * a + ph[0] + i * .2) + .020 * math.sin(11 * a + ph[1] + i * .5) + .013 * math.sin(19 * a + ph[2] - i * .4))
            x = (.142 * c + .008) * q * w; half = .078 - .056 * smooth(x, -.070, .118)              # plan of a sprung saddle
            y = math.sin(a) * half * q * w / max(math.sqrt(1 - min(.96, (x / .175) ** 2)), .6) * .92
            crown = .010 * smooth(x, -.02, -.12) - .012 * smooth(x, .04, .14) - .16 * y * y / .078         # raised rear, falling nose
            z = .046 + crown * (1 - pull) - drop + fold * .0020 * math.sin(5 * a + ph[3] + i) + .0035 * fold * math.sin(3 * a + ph[4]) * (pull > .3)
            x, y = x * (1 - .52 * pull) + .012 * pull, y * (1 - .30 * pull)
            v.append((x, y, z)); uv.append((.93 * x + .36 * y + .004 * math.sin(4 * a + ph[5]), .022 * i + .05 * a))
    n = seg + 1
    F = [((i + 1) * n + k, (i + 1) * n + k + 1, i * n + k + 1, i * n + k) for i in range(len(rings) - 1) for k in range(seg)]
    b.add(v, F, film, smooth=True, uvs=[[uv[q] for q in f] for f in F])
    for s, ln in ((-1, 1.0), (1, .8)):                                     # the two handles, knotted, ends loose
        pts = [(.040, s * .010, -.058), (.066, s * .024, -.052), (.084, s * .036, -.066), (.082, s * .038, -.066 - .022 * ln), (.070, s * .044, -.066 - .044 * ln)]
        q = [(x + dx * (1 - .25 * i / 4), y + dx * .3 * s, z) for i, (x, y, z) in enumerate(pts) for dx in (-.008, .008)]
        F = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(pts) - 1)]
        b.add(q, F, film, smooth=True, uvs=[[(.016 * (e % 2), .02 * (e // 2)) for e in f] for f in F])
    b.sphere((.038, 0, -.060), .0115, film, seg=10, rings=6, squash=(1, 1.3, .85))
    return b


def bike_matrix():
    """The bicycle leaning against its lamp column."""
    lx, ly = LAMPS[BIKE['lamp']]['at']; turn = R('Z', BIKE['heading'])
    o = Vector((lx, ly, 0)) - turn @ Vector((*BIKE['column'], 0))
    return T(o.x, o.y, z_at(o.x, o.y)) @ turn @ R('X', -BIKE['lean'])


def bicycle():
    """Locked to lamp 2 for days now: D-lock through the back wheel and the
    seat tube, its steel cable once round the foot of the column."""
    c = coll('Bicycle, locked to lamp 2', coll(ROOT)); m = bike_matrix()
    bicycle_mesh(BIKE['steer']).to_object(c, m)
    saddle_bag().to_object(c, m @ T(-.196, 0, .938) @ R('Y', 2), auto_smooth=None)
    b = Mesh('D-lock and cable')
    coat, yellow = M.paint('#0F0F11', name='Lock, black vinyl', rough=.30, beads=.8, wear=0), M.paint('#B98A16', name='Lock, yellow collar', rough=.35, wear=0)
    d = m @ T(-.050, 0, .505) @ R('Y', 5)                                  # x runs back along the lock
    bow = [(-.05 + .052 * math.sin(a), .052 * math.cos(a), 0) for a in (math.pi * k / 10 for k in range(11))]
    b.tube([(-.215, .052, 0)] + bow + [(-.215, -.052, 0)], .0076, coat, d, seg=10)
    b.tube([(-.215, -.085, 0), (-.215, .085, 0)], .0165, coat, d, seg=14)
    for y in (-.068, .068): b.tube([(-.215, y - .005, 0), (-.215, y + .005, 0)], .0172, yellow, d, seg=14)
    b.bevel_box(-.226, -.204, -.012, .012, -.0215, -.012, M.metal('Lock keyway', '#8B8D8E', .3), .002, d)
    # cable: from the shackle once round the drum and back, sagging on the far side
    q = lamp_matrix(LAMPS[BIKE['lamp']]); eye = q.inverted() @ d @ Vector((-.095, .062, 0)); a0 = math.atan2(eye.y, eye.x); r0 = math.hypot(eye.x, eye.y)
    path = []
    for k in range(49):
        t = k / 48; a = a0 + math.radians(4 + 352 * t); near = 1 - smooth(min(t, 1 - t), 0, .085)
        z = eye.z - .055 * math.sin(math.pi * t) ** .8 - .012 * t
        path.append(polar((radius_at(DRUM, z) + .0070) * (1 - near) + (r0 + .004) * near, a, z))
    b.tube(path, .0056, coat, q, seg=8)
    for k in (0, -1):                                                      # eyes and crimped ferrules
        p = Vector(path[k]); t = (Vector(path[1 if k == 0 else -2]) - p).normalized()
        b.tube([p, p + t * .026], .0082, M.metal('Cable ferrule', '#9C9E9E', .35), q, seg=8)
        b.tube([p - t * .016 + (t * math.cos(w) + Vector((0, 0, 1)) * math.sin(w)) * .0150 for w in (2 * math.pi * i / 14 for i in range(14))], .0052, coat, q, seg=6, closed=True)
    b.to_object(c)


# --------------------------------------------------------------------------
# wall lanterns
# --------------------------------------------------------------------------
def coach_lantern(name, r0, r1, h, crown):
    """Six-sided coach lantern on a wall bracket. Wall plane is y = 0, the
    lantern hangs towards -Y; origin level with the bottom of the glass."""
    b = Mesh(name); ir = M.iron('Lantern black', col='#0C0C0C', rough=.34); k = r1 / .088; cy = -(r1 + .055 * k)
    m = T(0, cy, 0); grown = lambda prof, z=0: [(r * k, z + q * k) for r, q in prof]
    hexa = lambda r, z: [polar(r, math.pi * i / 3, z) for i in range(6)]
    pan = grown([(0, -.062), (.0065, -.058), (.0095, -.048), (.0050, -.039), (.0090, -.034), (.0190, -.026)])
    pan += [(r0 * .72, -.014 * k), (r0 + .006, -.006), (r0 + .008, 0), (r0 + .002, .006)]
    roof = [(r1 + .001, h - .006), (r1 + .010, h)] + grown([(.106, .003), (.106, .009), (.072, .024), (.047, .047), (.031, .072), (.027, .082)], h)
    for prof in (pan, roof):
        b.lathe(prof, ir, m, seg=6, smooth=False, cap=False)
    t = h + .082 * k
    if crown:                                                              # pierced gallery and a turned finial
        b.lathe(grown([(.024, 0), (.034, .004), (.034, .010), (.026, .012), (.026, .026), (.033, .030), (.020, .046), (.009, .056), (.007, .066),
                       (.012, .073), (.0135, .082), (.010, .092), (.004, .100), (.003, .112), (0, .118)], t), ir, m, seg=12, cap=False)
        for q in ring_of(6, r1 + .012 * k, h + .006 * k): b.lathe(grown([(.0045, 0), (.0060, .007), (0, .020)]), ir, m @ q, seg=6, cap=False)
    else:
        b.lathe(grown([(.020, 0), (.023, .003), (.012, .009), (.008, .015), (.013, .022), (.013, .029), (.006, .036), (0, .039)], t), ir, m, seg=10, cap=False)
    for p, q in zip(hexa(r0, 0), hexa(r1, h)): b.tube([p, q], .0043 * k ** .5, ir, m, seg=5)
    lo, hi = hexa(r0 - .003, .004), hexa(r1 - .003, h - .004); gl = lantern_glass()
    b.add(lo + hi, [(i, (i + 1) % 6, 6 + (i + 1) % 6, 6 + i) for i in range(6)], gl, m)
    # candle lamp in its holder
    b.lathe([(.013, .0), (.013, h * .26), (.010, h * .28)], M.plain('#B9B3A2', .5, name='Candle sleeve'), m, seg=10, cap=False)
    bulb = [(.0085, 0), (.0150, .016), (.0165, .028), (.0130, .046), (.0060, .062), (0, .072)]
    b.lathe([(r, h * .28 + z) for r, z in bulb], M.glow('Lantern bulb', temp=2450, strength=30, sample=False, camera=11), m, seg=12, cap=False)
    # wall plate and scrolled bracket
    b.bevel_box(-.026 * k, .026 * k, -.009, 0, -.115 * k, .045, ir, .004)
    for z in (-.098 * k, .028): b.sphere((0, -.010, z), .0055, ir, seg=8, rings=5)
    arm = bezier((0, -.006, -.085 * k), (0, -.050 * k, -.100 * k), (0, cy * .92, -.105 * k), (0, cy, -.058 * k), 10)
    b.tube(arm, .0072 * k ** .5, ir, seg=8); b.tube([(0, y * k, z * k) for y, z in curl(-.034, -.066, .026, .006, -100, -460, 18)], .0044, ir, seg=6)
    if not crown:
        b.tube([(0, -.006, .030), (0, cy + r0, .006)], .0050, ir, seg=6)
    return b, m @ Vector((0, 0, h * .28 + .035))


def picture_lantern():
    """The old iron lantern of the children's bookshop: four tapered sides of
    picture panes, a row of cresting, the name in red over the front."""
    b = Mesh('Lantern, no. 16'); ir = M.iron('Lantern black', col='#0C0C0C', rough=.34); rust = M.paint('#4A1512', name='Lantern cresting, dark red', rough=.45, wear=0)
    lit = coloured_glow('Picture panes, lit', 1.7); r = rng('picture lantern')
    w0, w1, h, y1 = .108, .150, .285, -.022                                 # half widths, height, back plane
    cy = y1 - w1

    def side(a, u, z, out=0.0):
        """Point on one of the four sides: u from -1 to 1 across, z up."""
        w = w0 + (w1 - w0) * z / h + out
        return R('Z', a) @ Vector((u * (w0 + (w1 - w0) * z / h), -w, z)) + Vector((0, cy, 0))
    warm = ['#F0AE46', '#E89A34', '#DB8428', '#F2BC62', '#C96F22', '#E3A04C', '#B8642C', '#D28A3C']
    for a in (0, 90, -90):
        rows = [(.055, .155), (.170, .262)] if a == 0 else [(.022, .092), (.106, .176), (.190, .262)]
        cols = 3 if a == 0 else 2; bars = [-.88 + 1.76 * i / cols for i in range(cols + 1)]
        if a == 0: rows = [(.020, .098), (.166, .262)]
        for z0, z1 in rows:
            for u0, u1 in zip(bars, bars[1:]):
                b.color = srgb(r.choice(warm)); e = .05
                b.add([side(a, u0 + e, z0, -.004), side(a, u1 - e, z0, -.004), side(a, u1 - e, z1, -.004), side(a, u0 + e, z1, -.004)], [(0, 1, 2, 3)], lit)
        b.color = None
        edges = sorted({0.008} | {.5 * (p[1] + q[0]) for p, q in zip(rows, rows[1:])} | {h - .016})
        for z in edges: b.tube([side(a, -.97, z), side(a, .97, z)], .0062, ir, seg=5)
        for u in bars:
            for z0, z1 in rows: b.tube([side(a, u, z0 - .008), side(a, u, z1 + .008)], .0052, ir, seg=5)
    b.quad(side(0, -.92, .106, -.002), side(0, .92, .106, -.002), side(0, .92, .158, -.002), side(0, -.92, .158, -.002), M.plain('#0A0706', .5, name='Lantern name strip'))
    red = M.glow('Lantern name, red', col='#F0261C', strength=4.5, sample=False)
    letters(b, 'MARCHPANE', 'ArimoB', lambda x, y, z: side(0, x / (w0 + (w1 - w0) * .132 / h), .132 + y, .0005), red, width=.210, res=2)
    for sx in (-1, 1):
        for sy in (-1, 1): b.tube([(sx * w0, cy + sy * w0, 0), (sx * w1, cy + sy * w1, h)], .0085, ir, seg=6)
    b.bevel_box(-w0 - .010, w0 + .010, cy - w0 - .010, cy + w0 + .010, -.012, .004, ir, .003)
    b.lathe([(0, -.044), (.010, -.040), (.014, -.030), (.006, -.022), (.030, -.012)], ir, T(0, cy, 0), seg=10, cap=False)
    # eaves board pierced with little bars, then the hipped roof and its vent
    e = w1 + .012
    for a in (0, 90, -90, 180):
        q = T(0, cy, 0) @ R('Z', a)
        b.bevel_box(-e, e, -e - .003, -e + .003, h - .004, h + .004, ir, .001, q); b.bevel_box(-e, e, -e, -e + .002, h, h + .030, rust, .0008, q)
        for i in range(15): b.box(-e + .012 + i * (2 * e - .024) / 14 - .0028, -e + .012 + i * (2 * e - .024) / 14 + .0028, -e - .0035, -e, h + .004, h + .026, ir, q)
    g = e + .020; z = h + .030
    v = [(sx * k, cy + sy * k, zz) for k, zz in ((g, z), (g, z + .007), (.060, z + .062), (.045, z + .064), (.045, z + .086)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    b.add(v, [(i * 4 + k, i * 4 + (k + 1) % 4, i * 4 + 4 + (k + 1) % 4, i * 4 + 4 + k) for i in range(4) for k in range(4)] + [(3, 2, 1, 0)], ir)
    b.bevel_box(-.056, .056, cy - .056, cy + .056, z + .084, z + .094, ir, .003)
    b.bevel_box(-.060, .060, -.014, 0, .02, h + .055, ir, .004)               # fixed to the pier, cable looping to the doorway
    b.box(-.050, .050, y1 - .004, -.010, .06, .10, ir); b.box(-.050, .050, y1 - .004, -.010, h - .02, h + .02, ir)
    b.tube(slack((.045, -.030, -.004), (.300, -.012, -.030), .075), .0045, M.plain('#0C0B0A', .6, name='Cable'), seg=5)
    return b, Vector((0, cy, .14))


def slack(p, q, sag, n=14):
    """Cable hanging loosely between two points."""
    return [tuple(a + (c - a) * i / n for a, c in zip(p[:2], q[:2])) + (p[2] + (q[2] - p[2]) * i / n - sag * 4 * (i / n) * (1 - i / n),) for i in range(n + 1)]


def wall_lanterns():
    """Doorway lanterns of nos. 9 and 12 and the picture lantern of no. 16."""
    c = coll('Wall lanterns', coll(ROOT))

    def hang(b, glow, m, watts, temp, size=.018):
        ob = b.to_object(c, m); ob.name = b.name
        point_light('L ' + b.name[0].lower() + b.name[1:], m @ glow, watts, temp, size, c)
        return ob
    # no. 9: a pair, one on the flat cheek of the doorway, one on the window corner opposite
    m9, g = L.bay_matrix(9), geom(9)
    s = 1 if g['hand'] == 'R' else -1
    hang(*coach_lantern('Lantern, no. 9 doorway, pier side', .080, .128, .230, True), m9 @ T(g['dside'] - s * .030, .47, 2.44) @ R('Z', -90 * s) @ R('Y', .8), 22, 2350)
    p, q = Vector((g['corner'], g['fy'], 0)), Vector((g['inner'], g['rd'] - .04, 0)); d = (q - p).normalized()
    at = p + d * .040; n = Vector((d.y, -d.x, 0)) * s
    way = R('Z', math.degrees(math.atan2(n.y, n.x)) + 90)
    hang(*coach_lantern('Lantern, no. 9 doorway, window side', .080, .128, .230, True), m9 @ T(at.x + n.x * .036, at.y + n.y * .036, 2.42) @ way @ R('Y', -1.2), 22, 2350)
    # no. 12: a plain one on the flat cheek
    g = geom(12); s = 1 if g['hand'] == 'R' else -1
    hang(*coach_lantern('Lantern, no. 12 doorway', .050, .074, .150, False), L.bay_matrix(12) @ T(g['dside'] - s * .030, .52, 2.46) @ R('Z', -90 * s) @ R('Y', 1.0), 16, 2400)
    # no. 16: on the pier west of the shop, over the hanging sign
    b, glow = picture_lantern(); m = L.bay_matrix(16) @ T(-geom(16)['half'] + .085, 0, 2.955) @ R('Y', -.7)
    hang(b, glow + Vector((0, -.03, 0)), m, 6, 2400, .05).visible_shadow = False


# --------------------------------------------------------------------------
# plaques
# --------------------------------------------------------------------------
PLAQUE_R = .225
MOZART = (                              # line, width, height above the centre
    ('In a', .0386, .1337), ('building on this site', .200, .1050), ('W.A. MOZART', .229, .0694), ('and his family', .1436, .0291), ('lodged with barber John Couzin', .3250, -.0009),
    ('April-August 1764', .184, -.0343), ('the first London address', .247, -.0677), ('on their Grand Tour', .206, -.0999), ('of Europe', .101, -.1329))
FLICKER = (
    ('BETWEEN 1897-1915', .150, .1290), ('CECIL COURT', .165, .1080), ('BECAME THE HEART OF THE', .240, .0850),
    ('EARLY BRITISH FILM INDUSTRY', .276, .0660), ('AND WAS KNOWN AS', .180, .0470), ('FLICKER ALLEY', .205, .0240), ('BRITISH FILM PIONEERS CECIL', .272, .0005),
    ('HEPWORTH & JAMES WILLIAMSON', .304, -.0185), ('HAD OFFICES HERE, ALONGSIDE', .288, -.0375), ('INTERNATIONAL COMPANIES', .245, -.0565),
    ('SUCH AS GAUMONT', .170, -.0755), ('NORDISK AND', .122, -.0945), ('VITAGRAPH', .100, -.1135))


def plaque(name, field, ink, rings, lines, font, arcs, dome, relief, bolts=False):
    """Round plaque facing local +Z, x to the right, y up. arcs: ring lettering
    as (text, width, centre radius, +1 over the top or -1 along the bottom)."""
    b = Mesh(name)
    rise = lambda q: .010 + dome * (1 - (q / PLAQUE_R) ** 2)
    face = [PLAQUE_R * k / 14 for k in range(14, -1, -1)]
    b.lathe([(PLAQUE_R - .003, 0), (PLAQUE_R, .003), (PLAQUE_R, .0085)] + [(q, rise(q)) for q in face[:-1]] + [(0, rise(0))], field, seg=80, cap=False)
    for q0, q1 in rings:
        up = .0006 + relief
        b.lathe([(q1, rise(q1) - .001), (q1 - .0004, rise(q1) + up), (q0 + .0004, rise(q0) + up), (q0, rise(q0) - .001)], ink, seg=80, cap=False)
    for text, w, y in lines:
        letters(b, text, font, lambda x, dy, z, y=y: (x, y + dy, rise(math.hypot(x, y + dy)) + .0005 + relief + z), ink, width=w, relief=relief, res=1 if relief else 2)
    for text, w, q, s in arcs:
        def bent(x, dy, z, q=q, s=s):
            out = q + s * dy
            return out * math.sin(x / q), s * out * math.cos(x / q), rise(out) + .0005 + relief + z
        letters(b, text, font, bent, ink, width=w, relief=relief, res=1 if relief else 2)
    if bolts:
        for s in (-1, 1): b.sphere((s * .1945, 0, rise(.1945)), .0115, ink, seg=14, rings=8, squash=(1, 1, .55))
    return b


def plaques():
    """Mozart on the pier between nos. 9 and 11, the film pioneers at no. 27."""
    c = coll('Plaques', coll(ROOT)); up = R('X', 90)
    blue = M.paint('#123C82', name='Enamel, blue', rough=.10, beads=1.0, wear=0, grime=.25); white = M.paint('#DEDDD5', name='Enamel, white', rough=.12, beads=.6, wear=0, grime=.2)
    green = M.paint('#0D4A34', name='Westminster green', rough=.24, wear=0); cast = M.paint('#D8D6C8', name='Cast letters, white', rough=.30, beads=.6, wear=0)
    b = plaque('Mozart plaque', blue, white, ((.2140, .2250), (.1735, .1820)), MOZART, 'ArimoB', (("CECIL COURT TRADERS' ASSOCIATION", .405, .1980, 1),), .012, 0.0)
    b.to_object(c, L.side_matrix('S', L.PIERS['S'][5]) @ T(.01, -.001, 1.95) @ up @ R('Z', .8))
    b = plaque('Flicker Alley plaque', green, cast, ((.2165, .2250), (.1660, .1725)), FLICKER, 'LibreBaskervilleB',
               (('CITY OF WESTMINSTER', .335, .1945, 1), ("CECIL COURT TRADERS' ASSOCIATION", .375, .1945, -1)), .002, .0014, bolts=True)
    b.to_object(c, L.side_matrix('S', L.PIERS['S'][14]) @ T(.0, -.001, 1.83) @ up @ R('Z', -1.0))


# --------------------------------------------------------------------------
def drip_edges():
    """Long lower edges where rain gathers, as pairs of points in court metres."""
    out = []

    def add(m, pts):
        q = [tuple(round(v, 3) for v in m @ Vector(p)) for p in pts]; out.extend(zip(q, q[1:]))
    for lamp in LAMPS:
        m = lamp_matrix(lamp)
        add(m, [polar(.3215, 2 * math.pi * k / 16, 4.649) for k in range(17)])                                            # brim of the shade
        r = lamp['sign'] / 2; s = lamp['looks']
        add(m, [(s * .080, r * math.sin(a), lamp['sign_z'] - r * math.cos(a)) for a in (math.radians(k) for k in range(-50, 51, 20))])   # foot of the roundel
        add(m, [(0, lamp['arm'] * .16, 3.052), (0, lamp['arm'] * .34, 3.080)])                                            # ladder arm
    for q in BINS:
        o = octagon(.014); add(bin_matrix(q), [(x, y, BIN[2] + .020) for x, y in o + o[:1]])                              # rim of the lid
    return out


def build():
    """Everything in the collection STREET FURNITURE."""
    coll(ROOT)
    gas_lamps()
    bins = coll('Litter bins', coll(ROOT))
    for k, q in enumerate(BINS):
        litter_bin(k).to_object(bins, bin_matrix(q))
    bicycle(); wall_lanterns(); plaques()
