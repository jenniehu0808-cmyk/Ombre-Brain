"""Shared, procedural, *wet* material library.

Every outdoor material reads one node group called "RAIN CONTROL":
    Wetness  0 = dry night, 1 = soaked      (the one knob to turn)
    Time     seconds, driven by the timeline (animates ripples and runnels)
    Ripples  strength of the rain rings in standing water

Materials use court-frame object coordinates (the block is built axis-aligned
at the origin, so generated/world position is safe to use everywhere).
"""
import bpy

from .core import srgb, kelvin
from .nodes import Graph, V, material, new_group
from .textures import DEPTH0, DEPTH1, SLOPE, tex

_cache = {}
RC = 'RAIN CONTROL'


def _get(name, builder):
    if name in _cache:
        try:
            _cache[name].name
            return _cache[name]
        except ReferenceError:
            pass
    m = builder(name)
    _cache[name] = m
    return m


# --------------------------------------------------------------------------
# control group + helpers
# --------------------------------------------------------------------------
def rain_control(wet=1.0, ripples=1.0):
    t = bpy.data.node_groups.get(RC)
    if t:
        return t
    g, I, finish = new_group(RC, [], [('Wetness', 'Float'), ('Time', 'Float'), ('Ripples', 'Float')])
    w = g.value(wet, 'Wetness')
    tm = g.value(0.0, 'Time')
    r = g.value(ripples, 'Ripples')
    d = tm.s.driver_add('default_value').driver
    d.type = 'SCRIPTED'
    d.expression = 'frame / 24.0'
    return finish(Wetness=w, Time=tm, Ripples=r)


def _ctl(g):
    return g.group(rain_control())


TILE_BEADS, TILE_AGG, TILE_RIP = .5, .62, 1.28


def _atlas(g, u, v, scale, shift=0.0):
    """Four tileable noise fields in one lookup: soft, crisp, runs, cells."""
    c, al = g.image(tex('noise'), g.comb(u * scale + shift, v * scale + shift * .37, 0.0), interp='Linear')
    return c.x, c.y, c.z, al


def _planar(g):
    """Dominant-plane coordinates for any face: (u, v), tangents, flags.
    Upright faces give (along, height); faces looking up give (x, y)."""
    p = g.position(); n = g.normal()
    side = g.math('GREATER_THAN', n.x.abs(), n.y.abs())
    up = g.math('GREATER_THAN', n.z.abs(), .72)
    u = g.mixf(up, g.mixf(side, p.x, p.y), p.x)
    v = g.mixf(up, p.z, p.y)
    tu = g.mixv(up, g.mixv(side, (1, 0, 0), (0, 1, 0)), (1, 0, 0))
    tv = g.mixv(up, (0, 0, 1), (0, 1, 0))
    return p, n, u, v, tu, tv, up


def _slope(c, full):
    """Undo the square-root companding of an 8-bit slope channel."""
    x = c * 2.0 - 1.0
    return x * x.abs() * full


def _tilt(g, n, tu, tv, su, sv):
    """Shading normal from surface slopes along the two tangents."""
    return (n - tu * su - tv * sv).norm()


def ripple_group():
    """Rain rings from the looping flipbook. Slope output (x, y)."""
    name = 'RainRipples'
    t = bpy.data.node_groups.get(name)
    if t:
        return t
    g, I, finish = new_group(name, [('Vector', 'Vector', (0, 0, 0)), ('Time', 'Float', 0.0), ('Amount', 'Float', 1.0)],
                             [('Slope', 'Vector')])
    tot = None
    for k, (sc, ox, oy, dt, swap) in enumerate(((1.0, .0, .0, .0, False), (1.37, .37, .61, .43, True))):
        fr = ((I['Time'] + dt).fract() * 24.0).floor()
        col = fr % 6.0
        row = (fr / 6.0).floor()
        x, y = (I['Vector'].y, I['Vector'].x) if swap else (I['Vector'].x, I['Vector'].y)
        q = g.comb((x * (sc / TILE_RIP) + ox).fract(), (y * (sc / TILE_RIP) + oy).fract(), 0.0)
        uv = g.comb((q.x + col) / 6.0, (q.y + row) / 4.0, 0.0)
        c, _ = g.image(tex('ripples'), uv, interp='Linear')
        sx, sy = _slope(c.x, SLOPE['ripples']), _slope(c.y, SLOPE['ripples'])
        s = g.comb(sy, sx, 0.0) if swap else g.comb(sx, sy, 0.0)
        tot = s if tot is None else tot + s
    return finish(Slope=tot * I['Amount'])


def _beads(g, u, v, amount):
    """Rain beads and runnels: (slope u, slope v, mask)."""
    c, _ = g.image(tex('beads'), g.comb(u / TILE_BEADS, v / TILE_BEADS, 0.0), interp='Linear')
    return _slope(c.x, SLOPE['beads']) * amount, _slope(c.y, SLOPE['beads']) * amount, c.z.smooth(.02, .2) * amount


def _wall_uv(g):
    p = g.position(); n = g.normal()
    side = g.math('GREATER_THAN', n.x.abs(), n.y.abs())
    return g.mixf(side, p.x, p.y), p.z, p, n, g.mixv(side, (1, 0, 0), (0, 1, 0))


def _brick(g, along, z, L, H, joint, bond='running', soft=.0012):
    """Brickwork. Returns mortar mask (1 = joint), per-brick random colour and
    distance to the nearest edge. Bonds: running, flemish (header and stretcher
    in every course) or english (courses of headers and stretchers in turn)."""
    row = (z / H).floor()
    fz = z - row * H
    odd = row % 2.0
    if bond == 'flemish':
        P = L * 1.5; a = along + odd * (P * .5)
        c = (a / P).floor(); f = a - c * P; hd = g.math('LESS_THAN', f, L * .5)
        ex = g.mixf(hd, (f - L * .5).min(P - f), f.min(L * .5 - f)); col = c * 2.0 + hd
    elif bond == 'english':
        w = g.mixf(odd, L, L * .5); a = along + odd * (L * .25)
        col = (a / w).floor(); f = a - col * w; ex = f.min(w - f)
    else:
        a = along + odd * (L * .5); col = (a / L).floor(); f = a - col * L; ex = f.min(L - f)
    e = ex.min(fz.min(H - fz))
    mortar = 1.0 - e.smooth(joint * .5 - soft, joint * .5 + soft)
    rnd = g.white(g.comb(col, row, 7.0), dims='3D', color=True)
    return mortar, rnd, e


# --------------------------------------------------------------------------
# masonry
# --------------------------------------------------------------------------
def glazed_brick(name='Glazed brick, cream', base='#E9DDB4', L=.230, H=.0762, bond='running'):
    def build(nm):
        m, g = material(nm); c = _ctl(g)
        a, z, p, n, tu = _wall_uv(g)
        mort, rnd, e = _brick(g, a, z, L, H, .0055, bond)
        s1, s2, s3, _ = _atlas(g, a, z, .16)
        f1, f2, f3, _ = _atlas(g, a, z, 2.3, .31)
        bs = srgb(base)[:3]; sh = lambda k, y=1.0: tuple(min(1.0, c * k * (y if i == 2 else 1.0)) for i, c in enumerate(bs))
        tone = g.ramp(rnd.x, [(0.0, sh(.68, .80)), (.18, sh(.86, .90)), (.55, sh(1.0)), (.86, sh(1.12, 1.08)), (1.0, sh(.82, .78))])
        soot = s1.smooth(.5, .95)
        col = g.mix(soot * .5 + s3.smooth(.55, .95) * .3, tone, srgb('#8F8157'))
        col = g.mix(f2.smooth(.6, .95) * .25, col, srgb('#A8986A'))        # crazing
        col = g.mix(mort, col, srgb('#6E6652'))
        rough = g.mixf(mort, .07 + rnd.y * .09 + soot * .2, .85)
        # every glazed brick sits at its own slight angle, so the wall sparkles
        su = (rnd.x - .5) * .06 + (f1 - .5) * .05
        sv = (rnd.y - .5) * .06 + (f3 - .5) * .05
        nn = _tilt(g, n, tu, (0, 0, 1), su, sv)
        nb = g.bump(e.smooth(0.0, .006) * .0022, 1.0, 1.0, nn)
        g.surface(g.principled(Base_Color=col, Roughness=rough * (1.0 - .35 * c['Wetness']), IOR=1.5, Normal=nb,
                               Coat_Weight=c['Wetness'] * .35, Coat_Roughness=.05, Coat_IOR=1.33))
        return m
    return _get(name, build)


def red_brick(name='Terracotta brick, orange', a='#A9623A', b='#C27C4C', c_='#8B4A2C', gloss=.42, L=.230, H=.0762, mortar='#75604A', film=.5, film_rough=.16):
    def build(nm):
        m, g = material(nm); c = _ctl(g)
        u, z, p, n, tu = _wall_uv(g)
        mort, rnd, e = _brick(g, u, z, L, H, .006)
        s1, s2, s3, _ = _atlas(g, u, z, .17, .2)
        f1, f2, f3, _ = _atlas(g, u, z, 3.1, .6)
        col = g.ramp(rnd.x, [(0.0, srgb(c_)), (.3, srgb(a)), (.75, srgb(b)), (1.0, srgb(a))])
        col = g.mix(f2.smooth(.55, .95) * .35, col, srgb('#5E3322'))
        col = g.mix(s1.smooth(.5, .95) * .45 + s3.smooth(.6, .95) * .2, col, srgb('#4A3526'))
        col = g.mix(mort, col, srgb(mortar))
        col = g.mix(c['Wetness'] * .38, col, col * .45)
        nn = _tilt(g, n, tu, (0, 0, 1), (rnd.x - .5) * .035 + (f1 - .5) * .10, (rnd.y - .5) * .035 + (f2 - .5) * .10)
        nb = g.bump(e.smooth(0.0, .006) * .003, 1.0, 1.0, nn)
        g.surface(g.principled(Base_Color=col, Roughness=g.mixf(mort, gloss + rnd.y * .12, .9), IOR=1.5, Normal=nb,
                               Coat_Weight=c['Wetness'] * film, Coat_Roughness=film_rough, Coat_IOR=1.33))
        return m
    return _get(name, build)


def wall_brick(name='Red wall brick'):
    """Matt red brick of the corner mansion blocks."""
    return red_brick(name, a='#7E3324', b='#97432C', c_='#62281D', gloss=.6, H=.0725, mortar='#8A7A66', film=.12, film_rough=.45)


def stock_brick(name='London stock brick'):
    return red_brick(name, a='#7D6A48', b='#93804F', c_='#51452F', gloss=.7, H=.075, mortar='#8E8672', film=.12, film_rough=.45)


def stone(name='Buff stone', col='#B39B72', dark='#6A5A40', rough=.62, scale=1.0):
    def build(nm):
        m, g = material(nm); c = _ctl(g)
        p, n, u, v, tu, tv, up = _planar(g)
        s1, s2, s3, _ = _atlas(g, u, v, .45 * scale, .11)
        f1, f2, f3, _ = _atlas(g, u, v, 5.0 * scale, .7)
        cc = g.mix(s1.smooth(.35, .9) * .7 + s3.smooth(.5, .95) * .35, srgb(col), srgb(dark))
        cc = g.mix(f2.smooth(.6, .95) * .25, cc, srgb('#D8C8A0'))
        cc = g.mix(c['Wetness'] * .45, cc, cc * .42)
        nn = _tilt(g, n, tu, tv, (f1 - .5) * .16, (f2 - .5) * .16)
        g.surface(g.principled(Base_Color=cc, Roughness=rough - .18 * c['Wetness'], Normal=nn,
                               Coat_Weight=c['Wetness'] * .45, Coat_Roughness=.2, Coat_IOR=1.33))
        return m
    return _get(name, build)


def render_paint(name='Painted stucco, white', col='#D9D6CB'):
    return paint(col, name=name, rough=.42, beads=.35)


# --------------------------------------------------------------------------
# paint, metal
# --------------------------------------------------------------------------
def paint(hexcol, name=None, rough=.24, beads=.8, wear=.5, grime=.5, film=.45):
    """Gloss oil paint on wood or iron, beaded with rain. film: how wet it is between
    the drops; boards that lean back under a cornice stay nearly dry."""
    name = name or 'Paint ' + hexcol.upper()

    def build(nm):
        m, g = material(nm); c = _ctl(g)
        p, n, u, v, tu, tv, up = _planar(g)
        base = srgb(hexcol)
        s1, s2, s3, _ = _atlas(g, u, v, .35, .5)
        f1, f2, f3, _ = _atlas(g, u, v, 4.0, .9)
        col = g.mix(s1.smooth(.3, .9) * .35, base, tuple(x * .6 for x in base[:3]))
        dirt = s2.smooth(.6, .95) * grime
        col = g.mix(dirt * .45, col, srgb('#2B261D'))
        low = p.z.smooth(.9, .05)
        fl = f2.smooth(.80, .86) * low * wear                     # knocks near the ground
        col = g.mix(fl, col, srgb('#6B655A'))
        bu, bv, bm = _beads(g, u, v, c['Wetness'] * beads)
        dry = 1.0 - up
        nb = _tilt(g, n, tu, tv, (f1 - .5) * .035 + (f3 - .5) * .03, (f1 - .5) * .025)
        nw = _tilt(g, nb, tu, tv, bu * dry, bv * dry)
        g.surface(g.principled(Base_Color=col, Roughness=g.mixf(fl, rough + dirt * .25, .7), IOR=1.5, Normal=nb,
                               Coat_Weight=(bm * dry).max(c['Wetness'] * film), Coat_Roughness=.03 + s1 * .05, Coat_IOR=1.33,
                               Coat_Normal=nw))
        return m
    return _get(name, build)


def pier_paint(hexcol='#E2DFD8'):
    """Many coats of white gloss on the stone piers: plain, a little lumpy, thin runs
    of rain from the caps down, dirt only near the foot and under the mouldings."""
    def build(nm):
        m, g = material(nm); c = _ctl(g)
        p, n, u, v, tu, tv, up = _planar(g)
        r1, r2, r3, _ = _atlas(g, u, v * .06, 2.6, .3); f1, f2, f3, _ = _atlas(g, u, v, 3.2, .9); s1, s2, s3, _ = _atlas(g, u, v, .5, .1)
        foot = p.z.smooth(.55, .02); runs = r1.smooth(.60, .92) * (.35 + .65 * p.z.smooth(1.2, 3.4)) + r2.smooth(.72, .95) * .5
        base = srgb(hexcol); col = g.mix((runs * .32).min(1.0), base, srgb('#8E8A7E'))
        col = g.mix(foot * f2.smooth(.35, .9) * .55, col, srgb('#5E574A')); chip = f3.smooth(.90, .93) * p.z.smooth(1.1, .1)
        col = g.mix(chip, col, srgb('#8C8069'))
        bu, bv, bm = _beads(g, u, v, c['Wetness'] * .5); dry = 1.0 - up
        nb = _tilt(g, n, tu, tv, (f1 - .5) * .05 + (s1 - .5) * .05, (s2 - .5) * .03); nw = _tilt(g, nb, tu, tv, bu * dry, bv * dry)
        g.surface(g.principled(Base_Color=col, Roughness=.30 + foot * .2, IOR=1.5, Normal=nb, Coat_Weight=(bm * dry).max(c['Wetness'] * .30), Coat_Roughness=.05, Coat_IOR=1.33, Coat_Normal=nw))
        return m
    return _get('Pier paint ' + hexcol.upper(), build)


def iron(name='Black iron', col='#0B0B0C', rough=.27):
    return paint(col, name=name, rough=rough, beads=1.0, wear=.2, grime=.3)


def gold(name='Gold leaf', rough=.36, col='#C2974A', metal=.92):
    """metal: 1 for polished brass; about a third for old gilt lettering, which has to be
    readable from a board that leans over a dark road and has nothing bright to mirror."""
    def build(nm):
        m, g = material(nm)
        p, n, u, v, tu, tv, up = _planar(g)
        f1, f2, f3, _ = _atlas(g, u, v, 7.0)
        c1 = g.mix(f2.smooth(.5, .95) * .4, srgb(col), srgb('#8E6220'))
        g.surface(g.principled(Base_Color=c1, Metallic=metal, Roughness=rough + f1 * .15,
                               Normal=_tilt(g, n, tu, tv, (f1 - .5) * .12, (f2 - .5) * .12)))
        return m
    return _get(name, build)


def lead(name='Lead flashing'):
    def build(nm):
        m, g = material(nm); c = _ctl(g)
        p, n, u, v, tu, tv, up = _planar(g)
        s1, s2, s3, _ = _atlas(g, u, v, .9)
        rip = g.group(ripple_group(), Vector=p, Time=c['Time'], Amount=c['Wetness'] * .7)['Slope']
        col = g.mix(s1.smooth(.2, .9), srgb('#5A5E60'), srgb('#8B8F8E'))
        nn = _tilt(g, n, tu, tv, (s1 - .5) * .22 + rip.x * up, (s2 - .5) * .22 + rip.y * up)
        g.surface(g.principled(Base_Color=col * .6, Metallic=.35, Roughness=.42 - .2 * c['Wetness'], Normal=nn,
                               Coat_Weight=c['Wetness'] * .8, Coat_Roughness=.06, Coat_IOR=1.33))
        return m
    return _get(name, build)


def metal(name, col='#8A8C8E', rough=.35, metallic=1.0):
    def build(nm):
        m, g = material(nm)
        p, n, u, v, tu, tv, up = _planar(g)
        f1, f2, f3, _ = _atlas(g, u, v, 3.0)
        g.surface(g.principled(Base_Color=srgb(col), Metallic=metallic, Roughness=rough + (f1 - .5) * .15))
        return m
    return _get(name, build)


# --------------------------------------------------------------------------
# glass
# --------------------------------------------------------------------------
def shop_glass(name='Shop window glass', beads=.85, tint='#F4F7F2'):
    """Plate glass as a single sheet: see-through without noise, mirrors by
    fresnel, carries rain beads that bend the light behind them."""
    def build(nm):
        m, g = material(nm); c = _ctl(g)
        p, n, u, v, tu, tv, up = _planar(g)
        s1, s2, s3, _ = _atlas(g, u, v, .5)
        bu, bv, bm = _beads(g, u, v, c['Wetness'] * beads)
        nflat = _tilt(g, n, tu, tv, (s1 - .5) * .012, (s2 - .5) * .008)
        nb = _tilt(g, nflat, tu, tv, bu, bv)
        trans = g.node('ShaderNodeBsdfTransparent'); trans.inputs[0].default_value = srgb(tint)
        tr = V(g, trans.outputs[0])
        gl = g.bsdf('Glossy', Color=(1, 1, 1, 1), Roughness=.012, Normal=nb)
        lens = g.bsdf('Refraction', Color=(1, 1, 1, 1), Roughness=.0, IOR=1.33, Normal=nb)
        body = g.mix_shader(bm * .9, tr, lens)
        fr = g.fresnel(1.5, nflat)
        lp = g.node('ShaderNodeLightPath')
        thru = V(g, lp.outputs['Is Shadow Ray']).max(V(g, lp.outputs['Is Diffuse Ray']))
        g.surface(g.mix_shader(thru, g.mix_shader(fr * 1.25, body, gl), tr))
        return m
    return _get(name, build)


def old_glass(name='Upper sash glass'):
    """Dark, slightly wavy sash glass for the storeys above."""
    def build(nm):
        m, g = material(nm); c = _ctl(g)
        p, n, u, v, tu, tv, up = _planar(g)
        s1, s2, s3, _ = _atlas(g, u, v, .7)
        bu, bv, bm = _beads(g, u, v, c['Wetness'] * .35)
        nb = _tilt(g, n, tu, tv, (s1 - .5) * .05 + bu, (s2 - .5) * .03 + bv)
        trans = g.node('ShaderNodeBsdfTransparent'); trans.inputs[0].default_value = srgb('#CDD6CF')
        gl = g.bsdf('Glossy', Color=(1, 1, 1, 1), Roughness=.02, Normal=nb)
        fr = g.fresnel(1.55, nb)
        g.surface(g.mix_shader(fr * 1.4, V(g, trans.outputs[0]), gl))
        return m
    return _get(name, build)


def clear_glass(name='Crystal', ior=1.55, rough=0.0, col='#FFFFFF'):
    def build(nm):
        m, g = material(nm)
        s = g.principled(Base_Color=srgb(col), Roughness=rough, IOR=ior, Transmission_Weight=1.0)
        t = g.node('ShaderNodeBsdfTransparent')
        lp = g.node('ShaderNodeLightPath')
        g.surface(g.mix_shader(V(g, lp.outputs['Is Shadow Ray']), s, V(g, t.outputs[0])))
        return m
    return _get(name, build)


# --------------------------------------------------------------------------
# ground
# --------------------------------------------------------------------------
def ground(name, dry, puddle_img=None, uv_scale=None, micro=1.0, film_rough=.15, darken=.27, spots=True, agg_scale=1.0):
    """Wet ground. The film of water is patchy: thin and matt over the grit here, a
    near-mirror there, over relief from single stones up to dips half a metre wide,
    so a light never makes one smooth streak. puddle_img: float image whose red channel is standing
    water depth in metres (negative = proud of the water); uv_scale is the
    (x0, y0, w, h) window of the court frame that the image covers."""
    def build(nm):
        m, g = material(nm); c = _ctl(g)
        p = g.position(); n = g.normal()
        x, y = p.x, p.y
        b1, b2, b3, _ = _atlas(g, x, y, .13)
        m1, m2, m3, _ = _atlas(g, x, y, 1.1, .4)
        q1, q2, q3, _ = _atlas(g, x, y, .46, .7)
        ag, ai = g.image(tex('agg'), g.comb(x * (agg_scale / TILE_AGG), y * (agg_scale / TILE_AGG), 0.0))
        dark = tuple(q * .7 for q in srgb(dry)[:3]); light = tuple(min(1, q * 2.1) for q in srgb(dry)[:3])
        col = g.mix(b1.smooth(.25, .85), srgb(dry), dark)
        col = g.mix(ai.smooth(.72, 1.0) * .4 + m2.smooth(.6, 1.0) * .2, col, light)
        hgt = ag.z * .004 * micro
        su, sv = _slope(ag.x, SLOPE['agg']) * micro, _slope(ag.y, SLOPE['agg']) * micro
        if spots:                                   # trodden chewing gum, a London constant
            flat = g.comb(x, y, 0.0) * 2.6
            pos = g.voronoi(flat, 1.0, out='Position', dims='2D')
            rn = g.white(pos, dims='3D', color=True)
            d = (flat - g.comb(pos.x, pos.y, 0.0)).length() / (.022 + rn.x * .03)
            gum = d.smooth(1.0, .75) * g.math('LESS_THAN', rn.y, .42)
            col = g.mix(gum * .8, col, srgb('#7C7970'))
            su, sv, hgt = su * (1.0 - gum * .8), sv * (1.0 - gum * .8), hgt * (1.0 - gum * .5)
        if puddle_img is not None:
            x0, y0, w, h = uv_scale
            dep, _ = g.image(puddle_img, g.comb((x - x0) / w, (y - y0) / h, 0.0), interp='Linear', ext='EXTEND')
            depth = dep.x * (DEPTH1 - DEPTH0) + DEPTH0
        else:
            depth = (b1 - .72) * .02
        wet = c['Wetness']
        lvl = depth + (wet - 1.0) * .02
        pud = (lvl - hgt * .55).smooth(-.0004, .0016)            # stones poke through shallow water
        wetc = g.mix(wet, col, col * darken)
        wetc = g.mix(pud, wetc, col * (darken * .5))
        rip = g.group(ripple_group(), Vector=p, Time=c['Time'], Amount=c['Ripples'])['Slope']
        k = g.mixf(wet, .8, .5)
        nb = _tilt(g, n, (1, 0, 0), (0, 1, 0), su * k * (1.0 - pud), sv * k * (1.0 - pud))
        # the film rounds the stones off; standing water is a mirror with rings
        aov = g.node('ShaderNodeOutputAOV'); aov.aov_name = 'puddle'
        g.set(aov.inputs['Value'], .12 + pud * .88)                # read back when ripples are animated in post
        film = (q3 * .6 + m3 * .4).smooth(.34, .66)                                                  # 1 = a proper film of water, 0 = grit showing through
        kx = su * g.mixf(film, .55, .30) + (q1 - .5) * .17 + (m1 - .5) * .09; ky = sv * g.mixf(film, .55, .30) + (q2 - .5) * .10 + (m2 - .5) * .06
        fx = g.mixf(pud, kx + rip.x * .4, rip.x + (m1 - .5) * .012)
        fy = g.mixf(pud, ky + rip.y * .4, rip.y + (m2 - .5) * .008)
        nf = _tilt(g, n, (1, 0, 0), (0, 1, 0), fx, fy)
        nf = g.bump(pud.smooth(.04, .55), .55, .0022, nf)                                            # the water stands up a little where it meets the stones
        g.surface(g.principled(Base_Color=wetc, Roughness=g.mixf(wet, .85, g.mixf(pud, .42 + film_rough, .5)), IOR=1.45, Specular_IOR_Level=g.mixf(wet, .5, .22), Normal=nb,
                               Coat_Weight=wet * g.mixf(pud, .42 + film * .55, 1.0), Coat_Roughness=g.mixf(pud, .035 + (1.0 - film) * (.10 + film_rough * .8), .006), Coat_IOR=1.33,
                               Coat_Normal=nf))
        return m
    return _get(name, build)


def prism_glass(name='Pavement prism', glow=0.0, col='#BFD6C4'):
    """Cellar-light lens set in the pavement: worn, greenish, lit from below."""
    nm_ = name if glow == 0 else f'{name} lit {glow:g}'

    def build(nm):
        m, g = material(nm); c = _ctl(g)
        p, n, u, v, tu, tv, up = _planar(g)
        f1, f2, f3, _ = _atlas(g, u, v, 5.0)
        rip = g.group(ripple_group(), Vector=p, Time=c['Time'], Amount=c['Wetness'] * .5)['Slope']
        nn = _tilt(g, n, tu, tv, (f1 - .5) * .12 + rip.x * up, (f2 - .5) * .12 + rip.y * up)
        cc = g.mix(f2.smooth(.4, .95) * .6, srgb(col), srgb('#5E6B5C'))
        kw = dict(Base_Color=cc * .5, Roughness=.12 + f1 * .15, IOR=1.52, Normal=nn, Coat_Weight=c['Wetness'], Coat_Roughness=.03, Coat_IOR=1.33)
        if glow:
            kw.update(Emission_Color=g.mix(f1.smooth(.2, .9), srgb('#FFD3A0'), srgb('#D79A55')), Emission_Strength=glow)
        g.surface(g.principled(**kw))
        m.cycles.emission_sampling = 'NONE' if glow < 3 else 'AUTO'
        return m
    return _get(nm_, build)


# --------------------------------------------------------------------------
# light emitters
# --------------------------------------------------------------------------
def glow(name, temp=None, col=None, strength=20.0, sample=True, camera=None):
    """Emitter. temp in kelvin or explicit hex colour. camera: optional
    different strength seen directly by the camera (keeps bulbs from clipping)."""
    def build(nm):
        m, g = material(nm)
        cc = tuple(kelvin(temp)) + (1.0,) if temp else srgb(col)
        if camera is None:
            g.surface(g.emission(cc, strength))
        else:
            lp = g.node('ShaderNodeLightPath')
            st = g.mixf(V(g, lp.outputs['Is Camera Ray']), strength, camera)
            g.surface(g.emission(cc, st))
        m.cycles.emission_sampling = 'AUTO' if sample else 'NONE'
        return m
    return _get(name, build)


# --------------------------------------------------------------------------
# generic interior stuff
# --------------------------------------------------------------------------
def plain(hexcol, rough=.6, name=None, metallic=0.0, spec=.5, var=.15):
    name = name or f'Plain {hexcol.upper()} r{rough:g}'

    def build(nm):
        m, g = material(nm)
        p, n, u, v, tu, tv, up = _planar(g)
        a = _atlas(g, u, v, .8)[0]
        c = srgb(hexcol)
        col = g.mix(a.smooth(.3, .95) * var * 2.0, c, tuple(x * .55 for x in c[:3]))
        g.surface(g.principled(Base_Color=col, Roughness=rough, Metallic=metallic, Specular_IOR_Level=spec))
        return m
    return _get(name, build)


def wood(name='Dark oak', a='#4A2C18', b='#2A170C', rough=.4):
    def build(nm):
        m, g = material(nm)
        p, n, u, v, tu, tv, up = _planar(g)
        r = _atlas(g, v, u, 1.3)[2]
        col = g.mix(r.smooth(.2, .85), srgb(a), srgb(b))
        g.surface(g.principled(Base_Color=col, Roughness=rough))
        return m
    return _get(name, build)


def vcol(name='Book cloth', attr='Col', rough=.55, coat=.0):
    """Colour from a mesh attribute; used for books, prints, small goods."""
    def build(nm):
        m, g = material(nm)
        a = g.attr(attr)
        g.surface(g.principled(Base_Color=a, Roughness=rough, Coat_Weight=coat, Coat_Roughness=.2))
        return m
    return _get(name, build)


def picture(name, img, rough=.35, emit=0.0, coat=0.0):
    """Flat artwork or sign face from a packed image using the UV map."""
    def build(nm):
        m, g = material(nm)
        col, al = g.image(img, g.uv(), ext='EXTEND')
        kw = dict(Base_Color=col, Roughness=rough, Coat_Weight=coat, Coat_Roughness=.05)
        if emit:
            kw.update(Emission_Color=col, Emission_Strength=emit)
        g.surface(g.principled(**kw))
        return m
    return _get(name, build)


def foliage(name='Fir needles', a='#16301B', b='#0B1A0F'):
    def build(nm):
        m, g = material(nm); c = _ctl(g)
        r = g.obj_random()
        col = g.mix(r, srgb(a), srgb(b))
        g.surface(g.principled(Base_Color=col, Roughness=.42 - .15 * c['Wetness'], Coat_Weight=c['Wetness'] * .6,
                               Coat_Roughness=.08, Coat_IOR=1.33))
        return m
    return _get(name, build)
