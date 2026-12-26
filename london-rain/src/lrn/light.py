"""Sky, cameras and render settings for a wet night.

The sky is overcast. The bright patch in the cloud is where the moon really
stood on 25 December 2026 at 20:58 GMT: on the court's own axis, 26 degrees up
over the St Martin's Lane end, 95 per cent lit and at its nearest of the year.
"""
import math

import bpy
from mathutils import Vector

from .core import coll, srgb
from .nodes import Graph, V

MOON_BEARING_FROM_AXIS = -1.4            # degrees, minus = towards the south side
MOON_ALTITUDE = 26.0


def moon_direction():
    a, e = math.radians(MOON_BEARING_FROM_AXIS), math.radians(MOON_ALTITUDE)
    return Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)))


def sky(strength=.065, moon=2.1):
    sc = bpy.context.scene
    w = bpy.data.worlds.new('Rain cloud over the West End'); sc.world = w
    if w.node_tree is None: w.use_nodes = True
    w.node_tree.nodes.clear()
    g = Graph(w.node_tree)
    d = V(g, g.node('ShaderNodeTexCoord').outputs['Generated']).norm()
    up = d.z
    # flat cloud base: project the view ray on to a ceiling
    h = up.max(.03)
    q = g.comb(d.x / h, d.y / h, 0.0)
    n1 = g.noise(q * .55 + (3.1, 1.7, 0.0), 1.0, detail=6, rough=.58, dist=.35)
    n2 = g.noise(q * 1.9 + (9.0, 4.0, 0.0), 1.0, detail=5, rough=.6)
    cl = (n1 * .7 + n2 * .3).smooth(.30, .72)
    cl = g.mixf(up.smooth(.03, .16), .42, cl)                          # cloud detail dissolves in the murk near the horizon
    horizon = (1.0 - up.max(0.0)) ** 5.0
    m = moon_direction()
    c = d.dot(tuple(m)).max(0.0)
    halo = c ** 9.0 * .16 + c ** 70.0 * .42 + c ** 900.0 * .9
    zenith = g.mix(cl, srgb('#141C33'), srgb('#2C3858'))
    glow = g.mix(cl, srgb('#5B4A44'), srgb('#8A6A55'))                 # sodium and LED spill on the cloud base
    col = g.mix(horizon * .8, zenith, glow)
    col = col * (.55 + cl * .9)
    moonc = srgb('#B9C8E8')
    lit = halo * (.35 + cl * 1.1) * moon
    tot = g.mix(1.0, col, g.mix(1.0, moonc, g.comb(lit, lit, lit), 'MULTIPLY'), 'ADD')
    bg = g.node('ShaderNodeBackground')
    g.set(bg.inputs['Color'], tot)
    s = g.value(strength, 'Sky brightness'); g.set(bg.inputs['Strength'], s)
    out = g.node('ShaderNodeOutputWorld'); g.set(out.inputs['Surface'], V(g, bg.outputs[0]))
    w.cycles.sampling_method = 'MANUAL'; w.cycles.sample_map_resolution = 512
    return w


# name: (position, target, lens mm, (width, height), exposure, f-stop, focus target or None)
CAMERAS = {
    '01 East, towards the moon': ((-9.2, -.60, 1.52), (12.0, .26, 1.56), 25, (1440, 1800), 0.0, 5.6, (4.0, 0, 1.5)),        # level, so the walls stand upright
    '02 Look down': ((-8.98, -.33, 1.50), (-6.27, -.30, .0), 60, (1440, 1800), 0.0, 16.0, (2.83, -.2, -5.04)),          # same spot, head bowed: chandelier and moon in one puddle
    '03 West, towards the bookshops': ((11.2, .55, 1.50), (-10.0, -.25, 2.90), 24, (1920, 1200), 0.0, 5.6, (2.0, 0, 1.4)),
    '04 Marchpane window': ((-7.75, -1.42, 1.48), (-8.42, 3.4, 1.80), 29.5, (1440, 1800), 0.0, 2.8, (-8.0, 3.36, 1.6)),
    '05 Look up': ((-5.70, .25, 1.40), (2.51, .05, 5.29), 45, (1440, 1800), 0.0, 4.0, (2.4, 0, 5.4)),
    '06 The walk, from the air': ((-235, 14, 205), (300, -186, 99), 20.5, (1440, 1800), 0.0, 8.0, None),
    '10 The street twice': ((-7.52, -.34, .155), (0.0, .02, .56), 22, (1440, 1800), 0.0, 11.0, (-4.2, -.2, .4)),                 # crouching at the edge of the same puddle
    '09 Under the second gas lamp': ((12.15, .95, 1.50), (15.62, -.24, 2.58), 22, (1440, 1800), 0.0, 4.0, (15.4, -.2, 2.2)),
    # three things nobody finds from the other places
    '11 Jeweller, after hours': ((.60, 1.50, 1.42), (1.00, 3.5, 1.40), 38, (1440, 1800), 0.0, 5.6, (.92, 3.46, .90)),
    '12 Someone is still up': ((-.60, -2.90, 8.78), (.42, 3.6, 9.12), 62, (1440, 1800), 0.0, 5.6, (.40, 3.5, 9.0)),
    '13 Five of them': ((10.72, -.35, .105), (10.02, -.30, .085), 42, (1440, 1800), 0.0, 5.6, (10.06, -.31, .015)),
    # the two sides unrolled: flat, to scale, seen from the middle of the court. A negative lens is the width of an orthographic view in metres.
    '07 North side, unrolled': ((-1.60, .82, 3.12), (-1.60, 3.20, 2.77), -54.0, (6480, 744), 0.0, 8.0, None),
    '08 South side, unrolled': ((.0, -1.27, 3.11), (.0, -3.20, 2.82), -57.0, (6840, 744), 0.0, 8.0, None),
}


def cameras():
    c = coll('CAMERAS')
    for name, (p, t, lens, res, ex, f, foc) in CAMERAS.items():
        cd = bpy.data.cameras.new(name); cd.clip_start = .02; cd.clip_end = 6000            # the City stands three kilometres off
        if lens < 0: cd.type = 'ORTHO'; cd.ortho_scale = -lens
        else: cd.lens = lens
        cd.sensor_width = 36; cd.sensor_fit = 'AUTO'
        ob = bpy.data.objects.new(name, cd); c.objects.link(ob)
        ob.location = p; ob.rotation_euler = (Vector(t) - Vector(p)).to_track_quat('-Z', 'Y').to_euler()
        if foc:
            cd.dof.use_dof = True; cd.dof.aperture_fstop = f
            d = Vector(foc) - Vector(p); fwd = ob.rotation_euler.to_matrix() @ Vector((0, 0, -1)); cd.dof.focus_distance = d.dot(fwd)
        ob['resolution'] = list(res)
    bpy.context.scene.camera = c.objects[next(iter(CAMERAS))]


def use_camera(prefix, scale=1.0):
    sc = bpy.context.scene
    ob = next(o for o in coll('CAMERAS').objects if o.name.startswith(prefix))
    sc.camera = ob
    w, h = ob['resolution']
    sc.render.resolution_x, sc.render.resolution_y = int(w * scale), int(h * scale)
    return ob


def render_settings(samples=128, threads=0):
    sc = bpy.context.scene; r = sc.render; c = sc.cycles
    r.engine = 'CYCLES'
    c.samples = samples; c.use_adaptive_sampling = True; c.adaptive_threshold = .02; c.adaptive_min_samples = 24
    c.use_denoising = True; c.denoiser = 'OPENIMAGEDENOISE'
    c.max_bounces = 8; c.diffuse_bounces = 3; c.glossy_bounces = 5; c.transmission_bounces = 8; c.transparent_max_bounces = 32
    c.sample_clamp_indirect = 6.0; c.sample_clamp_direct = 0.0; c.blur_glossy = .3
    c.caustics_reflective = False; c.caustics_refractive = False
    c.use_light_tree = True
    r.use_persistent_data = True; r.film_transparent = False
    if threads: r.threads_mode = 'FIXED'; r.threads = threads
    v = sc.view_settings
    v.view_transform = 'AgX'; v.look = 'AgX - High Contrast'; v.exposure = 1.9
    v.use_white_balance = True; v.white_balance_temperature = 3700; v.white_balance_tint = -6
    r.fps = 24; sc.frame_start = 1; sc.frame_end = 240; sc.frame_set(37)
