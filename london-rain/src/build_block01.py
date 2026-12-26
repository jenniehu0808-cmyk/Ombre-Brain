"""Build block 01, Cecil Court on Christmas night, from nothing.

    blender -b --factory-startup -P src/build_block01.py -- [--save out.blend] [--skip rain,context] [--only a,b]
            [--shot 01 --out img.png --scale .5 --spp 64 --frame 37]
"""
import argparse
import importlib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

ORDER = ['street', 'facade', 'shopfront', 'corners', 'rooms', 'interiors_n', 'interiors_s', 'signs', 'lamps', 'xmas', 'leaves', 'secrets', 'rainfall', 'context']


def rainfall():
    from lrn import layout as L, rain as RN, shopfront as SF
    RN.falling_rain((-46, 46, -3.25, 3.25, 0, 17), count=62000, name='Rain, whole court')
    RN.splashes([(-20, 20, -L.FACE + .05, L.FACE - .05, .006)], per_m2=17, name='Splashes on the paving')
    edges = []
    for side, blk in (('N', L.N_BLOCK), ('S', L.S_BLOCK)):
        s = 1 if side == 'N' else -1
        lip = min(SF.CORNICE[side]); board = L.DIM[side]['board'][0]            # cornice nosing, then the foot of the fascia
        edges.append(((blk[0], s * (L.FACE + lip[0]), lip[1] - .004), (blk[1], s * (L.FACE + lip[0]), lip[1] - .004)))
        edges.append(((blk[0], s * (L.FACE + board[0] - .02), board[1] - .05), (blk[1], s * (L.FACE + board[0] - .02), board[1] - .05)))
    RN.drips(edges, per_m=5.0, name='Drops along the cornices')
    from lrn import corners, lamps, xmas
    RN.drips(corners.drip_edges(), per_m=3.5, name='Drops along the corner shops', seed=4)
    RN.drips(lamps.drip_edges(), per_m=9, name='Drops on the street furniture', seed=2)
    RN.drips(xmas.drip_edges(), per_m=6, name='Drops on the Christmas lights', seed=3)


NOTES = """伦敦雨夜 01 · Cecil Court · 2026.12.25 20:58

看
  Z → Rendered。第一次要等它把几何和纹理读完，之后就快了。
  嫌慢：Render Properties → Device 选 GPU Compute（灰的就先去 Preferences → System，在 Metal 下面勾上显卡），
  视口采样先调到 32。
  换机位：右上角 Outliner → CAMERAS，选一个，View → Cameras → Set Active Object as Camera。

玩
  下雨：拖时间线。雨丝、水花、水洼里的圈都会动。
  雨停：Outliner 里关掉 RAIN。
  地干：Shader Editor 打开节点组 RAIN CONTROL，把 Wetness 拖到 0。
  关灯：每盏灯都叫 "L ..."，搜一下名字就能找到。
  圣诞过完了：关掉 CHRISTMAS。

先别看
  LITTLE THINGS。十样小东西，自己走一遍更好找。
"""


def tidy_file():
    """What the file looks like when it is opened: the street through the first camera, and a note to read."""
    t = bpy.data.texts.new('READ ME 先看这里'); t.write(NOTES)
    for scr in bpy.data.screens:
        for ar in scr.areas:
            for sp in ar.spaces:
                if sp.type != 'VIEW_3D': continue
                sp.region_3d.view_perspective = 'CAMERA'; sp.clip_end = 4000; sp.overlay.show_floor = sp.overlay.show_axis_x = sp.overlay.show_axis_y = False
                sp.overlay.show_extras = False; sp.shading.type = 'SOLID'; sp.shading.color_type = 'MATERIAL'
    for name in ('LITTLE THINGS',):
        c = bpy.data.collections.get(name)
        if c: c.color_tag = 'COLOR_06'


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--save'); a.add_argument('--skip', default=''); a.add_argument('--only', default='')
    a.add_argument('--shot'); a.add_argument('--out'); a.add_argument('--scale', type=float, default=1.0)
    a.add_argument('--spp', type=int, default=128); a.add_argument('--frame', type=int, default=37)
    a.add_argument('--threads', type=int, default=0); a.add_argument('--exposure', type=float)
    o = a.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    from lrn import light
    skip = set(o.skip.split(',')); only = set(filter(None, o.only.split(',')))
    for name in ORDER:
        if name in skip or (only and name not in only): continue
        t = time.time()
        if name == 'rainfall':
            rainfall()
        else:
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lrn', name + '.py')
            if not os.path.exists(path):
                print('SKIP', name, '(module not there yet)'); continue
            mod = importlib.import_module('lrn.' + name); mod.build()
            if name == 'street': mod.ends()
        print(f'BUILD {name} {time.time() - t:.1f}s', flush=True)
    light.sky(); light.cameras(); light.render_settings(o.spp, o.threads)
    sc = bpy.context.scene
    n = sum(len(ob.data.polygons) for ob in bpy.data.objects if ob.type == 'MESH')
    print('OBJECTS', len(bpy.data.objects), 'FACES (unique+linked)', n, 'LIGHTS', sum(ob.type == 'LIGHT' for ob in bpy.data.objects))
    if o.save:
        tidy_file()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(o.save), compress=True)
        print('SAVED', o.save, os.path.getsize(o.save) // 1024 // 1024, 'MB')
    if o.shot:
        light.use_camera(o.shot, o.scale); sc.frame_set(o.frame)
        if o.exposure is not None: sc.view_settings.exposure = o.exposure
        sc.render.filepath = os.path.abspath(o.out); t = time.time(); bpy.ops.render.render(write_still=True)
        print(f'RENDER {o.shot} {time.time() - t:.1f}s')


main()
