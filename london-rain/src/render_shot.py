"""Render one camera of a built .blend to a layered EXR for the darkroom.

    blender -b block.blend -P src/render_shot.py -- --shot 01 --out shot01 --scale 1 --spp 256 [--rain] [--border x0,x1,y0,y1]

Writes <out>.exr (one layer per light group plus position, normal, puddle
mask) and <out>.json (camera and light positions for rain and mist).
"""
import argparse
import json
import os
import sys
import time

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lrn import groups, light

a = argparse.ArgumentParser()
a.add_argument('--shot', required=True); a.add_argument('--out', required=True); a.add_argument('--scale', type=float, default=1.0)
a.add_argument('--spp', type=int, default=256); a.add_argument('--rain', action='store_true'); a.add_argument('--threads', type=int, default=0)
a.add_argument('--border'); a.add_argument('--ripples', type=float); a.add_argument('--adaptive', type=float, default=.02); a.add_argument('--res'); a.add_argument('--seed', type=int, default=0)
o = a.parse_args(sys.argv[sys.argv.index('--') + 1:])

sc = bpy.context.scene; vl = sc.view_layers[0]; r = sc.render
cam = light.use_camera(o.shot, o.scale)
if o.res: r.resolution_x, r.resolution_y = [int(v) for v in o.res.split('x')]
for ob in bpy.data.objects:                      # the string of lamps along the walk belongs to the aerial view
    if ob.name.startswith('Walk markers'): ob.hide_render = not cam.name.startswith('06')
if not o.rain:                                   # rain is added in the darkroom, lit by the same lamps
    for n in ('RAIN',):
        c = bpy.data.collections.get(n)
        if c: c.hide_render = True
if o.ripples is not None:
    bpy.data.node_groups['RAIN CONTROL'].nodes['Ripples'].outputs[0].default_value = o.ripples
names = groups.assign()
sc.cycles.seed = o.seed; sc.cycles.samples = o.spp; sc.cycles.use_denoising = False; sc.cycles.adaptive_threshold = o.adaptive
if o.threads: r.threads_mode = 'FIXED'; r.threads = o.threads
vl.use_pass_position = True; vl.use_pass_normal = True; vl.use_pass_diffuse_color = True; vl.use_pass_glossy_color = False
if 'puddle' not in [q.name for q in vl.aovs]:
    q = vl.aovs.add(); q.name = 'puddle'; q.type = 'VALUE'
if o.border:
    r.use_border = True; r.use_crop_to_border = False
    r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = [float(v) for v in o.border.split(',')]
im = r.image_settings
im.media_type = 'MULTI_LAYER_IMAGE'; im.file_format = 'OPEN_EXR_MULTILAYER'; im.color_depth = '16'; im.exr_codec = 'ZIP'
r.filepath = os.path.abspath(o.out) + '.exr'; r.use_file_extension = False

dg = bpy.context.evaluated_depsgraph_get()
lights = []
for ob in sc.objects:
    if ob.type == 'LIGHT' and not ob.hide_render and ob.data.type != 'SUN':
        p = ob.matrix_world.translation; d = ob.matrix_world.to_quaternion() @ Vector((0, 0, -1))
        lights.append(dict(name=ob.name, group=ob.lightgroup, type=ob.data.type, at=list(p), dir=list(d), power=ob.data.energy, color=list(ob.data.color)[:3],
                           cone=getattr(ob.data, 'spot_size', 0)))
P = cam.calc_matrix_camera(dg, x=r.resolution_x, y=r.resolution_y)
meta = dict(shot=cam.name, res=[r.resolution_x, r.resolution_y], view=[list(q) for q in cam.matrix_world.inverted()], proj=[list(q) for q in P], pos=list(cam.matrix_world.translation), groups=names, lights=lights)
json.dump(meta, open(os.path.abspath(o.out) + '.json', 'w'))
t = time.time(); bpy.ops.render.render(write_still=True)
print(f'SHOT {cam.name} {r.resolution_x}x{r.resolution_y} {o.spp}spp groups {len(names)} lights {len(lights)} in {time.time() - t:.0f}s')
