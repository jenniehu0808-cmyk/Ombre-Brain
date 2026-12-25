"""Small helper for previews: blender -b -P preview.py -- <module.func> <out.png> <camx,y,z> <tx,ty,tz> <lens> <w> <h> <spp> [lights]"""
import sys,time,math,importlib
sys.path.insert(0, __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..', 'src'))
import bpy
from mathutils import Vector
a=sys.argv[sys.argv.index('--')+1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
from lrn.core import *; from lrn import mats as M
sc=bpy.context.scene
for spec in a[0].split('+'):
    mod,fn=spec.rsplit('.',1); t=time.time(); getattr(importlib.import_module('lrn.'+mod),fn)(); print('BUILD',spec,round(time.time()-t,1),'s',flush=True)
cam=bpy.data.cameras.new('c'); cam.lens=float(a[4]); co=bpy.data.objects.new('c',cam); sc.collection.objects.link(co); sc.camera=co
p=Vector([float(q) for q in a[2].split(',')]); q=Vector([float(q) for q in a[3].split(',')]); co.location=p; co.rotation_euler=(q-p).to_track_quat('-Z','Y').to_euler()
mode=a[8] if len(a)>8 else 'day'
wd=bpy.data.worlds.new('w'); sc.world=wd; bg=[n for n in wd.node_tree.nodes if n.type=='BACKGROUND'][0]
if mode=='day': bg.inputs[0].default_value=(.75,.85,1,1); bg.inputs[1].default_value=1.0
else: bg.inputs[0].default_value=(.10,.13,.24,1); bg.inputs[1].default_value=.12
for s in (a[9:] if len(a)>9 else []):
    x,y,z,e,k=[float(v) for v in s.split(',')]; l=bpy.data.lights.new('l','POINT'); l.energy=e; l.color=kelvin(k); l.shadow_soft_size=.12; o=bpy.data.objects.new('l',l); o.location=(x,y,z); sc.collection.objects.link(o)
r=sc.render; r.engine='CYCLES'; r.resolution_x,r.resolution_y=int(a[5]),int(a[6]); c=sc.cycles; c.samples=int(a[7]); c.use_denoising=True; c.max_bounces=5; c.transparent_max_bounces=12; c.sample_clamp_indirect=8
import os
r.threads_mode='FIXED'; r.threads=int(os.environ.get('LRN_THREADS','2'))
v=sc.view_settings; v.view_transform='AgX'; v.look='AgX - Medium High Contrast'
if mode!='day': v.use_white_balance=True; v.white_balance_temperature=4200
r.filepath=a[1] if a[1].startswith('/') else __import__('os').path.abspath(a[1]); t=time.time(); bpy.ops.render.render(write_still=True)
print('RENDER',round(time.time()-t,1),'s tris',sum(len(o.data.polygons) for o in sc.objects if o.type=='MESH'))
