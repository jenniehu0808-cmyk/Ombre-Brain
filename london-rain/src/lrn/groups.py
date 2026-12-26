"""Light groups: every lamp, window and chandelier renders to its own layer,
so the street can be relit afterwards without rendering again.

Group names: 'sky', 'gas 1', 'gas 2', 'swag 1' (east) .. 'swag 5' (west), 'shop 01' .. 'shop 27',
'flats', 'east end', 'west end', and from the air 'city', 'landmarks', 'walk'.
"""
import bpy

from . import layout as L

SWAGS = (32.05, 13.42, 2.51, -9.91, -35.25)   # chandelier hubs, east to west


def _nearest(x, xs):
    return min(range(len(xs)), key=lambda i: abs(xs[i] - x))


def _shop_at(x, y):
    side = 'N' if y > 0 else 'S'
    for b in L.BAYS:
        if b['side'] == side and b['x0'] <= x <= b['x1']:
            return b['no']


def _where(ob):
    p = ob.matrix_world.translation
    if p.length < .01 and ob.type == 'MESH' and ob.data.vertices:
        bb = [ob.matrix_world @ __import__('mathutils').Vector(c) for c in ob.bound_box]
        p = sum(bb, __import__('mathutils').Vector()) / 8
    return p


def name_for(ob, col):
    p = _where(ob)
    if col == 'STREET FURNITURE':
        if abs(p.y) > 2.9:
            no = _shop_at(p.x, p.y)
            return f'shop {no:02d}' if no else 'flats'
        return 'gas 2' if p.x > 0 else 'gas 1'
    if col == 'CHRISTMAS':
        if abs(p.y) > 2.6 and p.z < 4.6:
            no = _shop_at(p.x, p.y)
            if no: return f'shop {no:02d}'
        return f'swag {_nearest(p.x, SWAGS) + 1}'
    if col in ('UPPER WINDOWS', 'UPPER FACADES'): return 'flats'
    if col == 'STREET':
        return 'flats'
    if col in ('CORNER BUILDINGS', 'BEYOND THE COURT'):
        return 'east end' if p.x > 0 else 'west end'
    if ob.name.startswith('Walk markers'): return 'walk'
    if ob.name.startswith(('London Eye', 'Golden Jubilee', 'Royal Festival', 'Landmarks')): return 'landmarks'
    if col.startswith('CITY'): return 'city'
    return None


def _emits(ob):
    if ob.type == 'LIGHT': return True
    if ob.type != 'MESH': return False
    for m in ob.data.materials:
        if m and m.node_tree and any(n.type == 'EMISSION' or (n.type == 'BSDF_PRINCIPLED' and (n.inputs['Emission Strength'].is_linked or n.inputs['Emission Strength'].default_value > 0)) for n in m.node_tree.nodes):
            return True
    return False


def assign():
    """Tag every emitter that has no group yet and register the groups.

    Block 01 has its own names (above). In any other block an object says which
    light it belongs to with a custom property, ob['light'] = 'coliseum'; without
    one it goes by the name of its top-level collection."""
    sc = bpy.context.scene; own = sc.get('block', '01') != '01'
    used = set()
    for col in sc.collection.children:
        for ob in col.all_objects:
            g = getattr(ob, 'lightgroup', '')
            if not g and _emits(ob):
                g = (ob.get('light') or (name_for(ob, col.name) if col.name.startswith(('CITY', 'WALK')) else None) or col.name.lower()) if own else (name_for(ob, col.name) or 'flats')
                ob.lightgroup = g
            if g: used.add(g)
    if sc.world: sc.world.lightgroup = 'sky'; used.add('sky')
    vl = sc.view_layers[0]
    have = {q.name for q in vl.lightgroups}
    for g in sorted(used - have): vl.lightgroups.add(name=g)
    return sorted(used)
