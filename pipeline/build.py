"""Blender entry point. Read one original per invocation, never save over the source."""
import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent
SOURCES = [
    '2a21c772-1480-4777-80c8-1a46938c4253/work/character.blend',
    '94322cc8-3a51-4dd5-8f94-44ba7ed37099/exports/toon-lookdev/golden-toon.blend',
    'fdd9c927-b98a-417f-8c87-63078b88f870/exports/avatar.blend',
]
NAMES = ['Vesper', 'Aurelia', 'Rowan']
parser = argparse.ArgumentParser()
parser.add_argument('projects', type=Path)
parser.add_argument('index', type=int, choices=[1, 2, 3])
parser.add_argument('--baseline', action='store_true')
parser.add_argument('--skip-textures', action='store_true')
parser.add_argument('--no-bake', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
idx = args.index-1
name = NAMES[idx]
variant = name + ('Source' if args.baseline else '')
work = ROOT / '.local-ref' / 'work' / name
dest = ROOT / 'Unity' / 'Assets' / 'Local' / name
for folder in [work, dest]:
    folder.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.open_mainfile(filepath=str(args.projects / SOURCES[idx]), load_ui=False)
scene = bpy.context.scene
arm = next(o for o in scene.objects if o.type == 'ARMATURE')
arm.name = 'Armature'
arm.animation_data_clear()
for b in arm.pose.bones:
    b.matrix_basis = Matrix.Identity(4)
scene.frame_set(1)
bpy.context.view_layer.update()
meshes = [o for o in scene.objects if o.type == 'MESH' and not o.hide_render]
for o in meshes + [arm]:
    o.hide_select = o.hide_viewport = False
    o.hide_set(False)

def stats():
    report = dict(bones=len(arm.data.bones), meshes=[], materials=set(), triangles=0)
    for obj in meshes:
        m = obj.data
        m.calc_loop_triangles()
        groups = {g.index for g in obj.vertex_groups if g.name in arm.data.bones}
        weights = [[g.weight for g in v.groups if g.group in groups and g.weight>0] for v in m.vertices]
        tri = len(m.loop_triangles)
        report['materials'].update(s.name for s in obj.material_slots)
        report['triangles'] += tri
        uv = m.uv_layers.active
        report['meshes'].append(dict(mesh=obj.name, vertices=len(m.vertices), triangles=tri,
            unweighted=sum(not w for w in weights), nonUnit=sum(abs(sum(w)-1)>1e-5 for w in weights),
            maxInfluences=max(map(len, weights)), noUV=not uv,
            invalidUV=sum(not all(np.isfinite(list(t.uv))) for t in uv.data) if uv else len(m.loops),
            outOfRangeUV=sum(min(t.uv)<-.00001 or max(t.uv)>1.00001 for t in uv.data) if uv else 0,
            tinyTriangles=sum(t.area<1e-12 for t in m.loop_triangles),
            shapes=len(m.shape_keys.key_blocks)-1 if m.shape_keys else 0))
    report['materials'] = sorted(report['materials'])
    return report

report = {'name':name,'source':SOURCES[idx], 'before':stats()}
source_bones=set(arm.data.bones.keys())
aliases = {'Material.003':'Outfit','Anchor Facial Skin MToon':'Face','Anchor Continuous Mouth MToon':'Lips',
           'Anchor Soft Brown Lashes MToon':'Lashes', 'Anchor Clean White Sclera MToon':'Sclera',
           'Anchor Recessed Oral MToon':'Cavity', 'Anchor Soft Tongue MToon':'Tongue'}
materials = {}
for o in meshes:
    m = o.data
    for mod in list(o.modifiers):
        if mod.type != 'ARMATURE':
            o.modifiers.remove(mod)
    if m.shape_keys:
        m.shape_keys.animation_data_clear()
        for k in m.shape_keys.key_blocks:
            k.value = 0
        if o.name!='Head' and idx==1:
            o.shape_key_clear()
    if o.parent:
        world = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = world
    m.transform(o.matrix_world, shape_keys=True)
    o.matrix_world = Matrix.Identity(4)
    o.parent = arm
    o.matrix_parent_inverse = Matrix.Identity(4)
    for i in reversed(range(len(m.materials))):
        mat = m.materials[i]
        if not any(p.material_index==i for p in m.polygons):
            m.materials.pop(index=i)
            continue
        if mat in materials:
            continue
        key = aliases.get(mat.name,mat.name.replace('Golden Toon / ','').replace('Material_','').replace('Original Art Iris ','Iris_').replace('head_hair','hair').replace('body_','').title())
        if key=='Head': key='Face'
        images = [n.image for n in mat.node_tree.nodes if n.type=='TEX_IMAGE' and n.image] if mat.node_tree else []
        if images and not args.skip_textures:
            im = images[0]
            out = dest / (key+'.png')
            if not out.exists():
                # Keep the source colorspace. Copy the encoded bytes where possible.
                data = im.packed_file.data if im.packed_file else Path(bpy.path.abspath(im.filepath)).read_bytes()
                if data[:2]==b'\xff\xd8':
                    out=out.with_suffix('.jpg')
                if data[:2] in (b'\xff\xd8',b'\x89P'):
                    out.write_bytes(data)
                else:
                    im.save(filepath=str(out))
        mat.name = name+'_'+key
        materials[mat] = key
    if not m.uv_layers:
        layer = m.uv_layers.new(name='UVMap')
        for l in m.loops:
            p=m.vertices[l.vertex_index].co
            layer.data[l.index].uv=(p.x*4+0.5, (p.z-1.45)*10)
    m.update()

if not args.baseline:
    import refine
    refine.run(idx, arm, meshes, work, report)
    if {m['mesh'] for m in report['before']['meshes']} != {o.name for o in meshes}:
        raise ValueError('The original mesh inventory must be preserved')
    additions=set(arm.data.bones.keys())-source_bones
    if additions!=set(report['helperVertices']) or not source_bones.issubset(arm.data.bones.keys()):
        raise ValueError('Expected only weighted arm and compliant tissue helpers')
    report['originalMeshesOnly']=True
    if not args.no_bake:
        import bake
        bake.run(idx, meshes, work, dest)
    report['after'] = stats()
    # A sealed mouth can intentionally have zero area in the neutral pose.
    from mathutils.geometry import area_tri
    for obj in meshes:
        m=obj.data
        if not m.shape_keys: continue
        delta=max((p.co-v.co).length for p,v in zip(m.shape_keys.key_blocks[0].data,m.vertices))
        report.setdefault('basisDeltaMM',{})[obj.name]=round(delta*1000,6)
        if delta>.00001: raise ValueError((obj.name,'FBX/Basis mismatch',delta))
        flat=[t.vertices[:] for t in m.loop_triangles if t.area<1e-12]
        if flat:
            report.setdefault('openedByMorph',{})[obj.name]=sum(
                any(area_tri(*(k.data[j].co for j in ids))>1e-12 for k in m.shape_keys.key_blocks)
                for ids in flat)
    for row in report['after']['meshes']:
        if row['unweighted'] or row['nonUnit'] or row['maxInfluences']>4 or row['invalidUV'] or row['outOfRangeUV']:
            raise RuntimeError(row)
    (work/'audit.json').write_text(json.dumps(report, indent=2))
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(work/(name+'.blend')), compress=True)
else:
    (work/'source.json').write_text(json.dumps(report, indent=2))

bpy.ops.object.select_all(action='DESELECT')
for o in meshes+[arm]:
    o.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.context.view_layer.update()
bpy.ops.export_scene.fbx(filepath=str(dest/(variant+'.fbx')), use_selection=True,
    object_types={'ARMATURE','MESH'}, axis_forward='-Z', axis_up='Y',
    apply_scale_options='FBX_SCALE_ALL', use_mesh_modifiers=False, use_armature_deform_only=False,
    use_custom_props=False, add_leaf_bones=False, bake_anim=False, path_mode='STRIP',
    embed_textures=False, use_triangles=True)
print('EXPORTED', variant)
