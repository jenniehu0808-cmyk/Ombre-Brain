"""Build one block of the walk (02 to 06) on its own, in the shared court frame.

    blender -b --factory-startup -P src/build_block.py -- --block 02 --save 02.blend
            [--only a,b] [--skip context,rain] [--shot 01 --out x.png --scale .4 --spp 32]

A block is a package src/blkNN: its __init__ holds the constants below, its
modules each expose build(). Block 01, Cecil Court, has build_block01.py.
"""
import argparse
import importlib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--block', required=True); a.add_argument('--save'); a.add_argument('--only', default=''); a.add_argument('--skip', default='')
    a.add_argument('--shot'); a.add_argument('--out'); a.add_argument('--scale', type=float, default=1.0); a.add_argument('--spp', type=int, default=64)
    a.add_argument('--threads', type=int, default=0); a.add_argument('--frame', type=int, default=37)
    o = a.parse_args(sys.argv[sys.argv.index('--') + 1:])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    from lrn import context, light, rain
    B = importlib.import_module('blk' + o.block); sc = bpy.context.scene; sc['block'] = o.block
    skip, only = set(filter(None, o.skip.split(','))), set(filter(None, o.only.split(',')))
    for name in B.ORDER:
        if name in skip or (only and name not in only): continue
        t = time.time(); importlib.import_module(f'blk{o.block}.{name}').build(); print(f'BUILD {name} {time.time() - t:.1f}s', flush=True)
    if 'context' not in skip:                      # the rest of the city, minus what this block models itself
        context.GONE[:] = B.GONE; context.BEYOND[:] = B.BEYOND
        context.build()
    if 'rain' not in skip:
        for i, (box, count) in enumerate(B.RAIN): rain.falling_rain(box, count=count, name=f'Rain {i + 1}')
    light.MOON_BEARING_FROM_AXIS, light.MOON_ALTITUDE = B.MOON; light.CAMERAS.clear(); light.CAMERAS.update(B.CAMERAS)
    light.sky(); light.cameras(); light.render_settings(o.spp, o.threads)
    print('OBJECTS', len(bpy.data.objects), 'LIGHTS', sum(ob.type == 'LIGHT' for ob in bpy.data.objects))
    if o.save:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(o.save), compress=True); print('SAVED', o.save, os.path.getsize(o.save) // 1024 // 1024, 'MB')
    if o.shot:
        light.use_camera(o.shot, o.scale); sc.frame_set(o.frame); sc.render.filepath = os.path.abspath(o.out); t = time.time()
        bpy.ops.render.render(write_still=True); print(f'RENDER {o.shot} {time.time() - t:.1f}s')


main()
