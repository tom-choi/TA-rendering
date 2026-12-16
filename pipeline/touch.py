"""Record the hand contact take on each original outfit, with evaluated surface checks."""
from pathlib import Path
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import pressure
from verify import workbench, SurfaceAudit, work
from response import Fingers


def save_result(folder,result):
    # A restart during replay must leave the previous measurement readable.
    path=folder/'touch.json'
    temp=path.with_suffix('.json.tmp')
    with temp.open('w',encoding='utf-8') as stream:
        json.dump(result,stream,indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(path)


class Gap:
    def __init__(self,rest,tris,wrist,hip):
        def region(mask):
            ids,indices=np.unique(tris[mask],return_inverse=True)
            return ids,indices.reshape(-1,3).tolist()
        # Separate the actual triangles in bind space before the hand comes down.
        p=rest[tris].mean(axis=1)
        self.patch=region((p[:,0]>.045)&(p[:,0]<.233)&(p[:,2]<hip+.126)&(p[:,2]>hip-.29))
        self.hand=region(p[:,0]>wrist-.02)
        self.pads=np.flatnonzero(rest[:,0]>wrist+.094)

    def sample(self,pts):
        def tree(subset):
            ids,faces=subset
            return BVHTree.FromPolygons(pts[ids].tolist(),faces,all_triangles=True)
        thigh,hand=tree(self.patch),tree(self.hand)
        # Search the whole distal surface. Limit the broad phase by the
        # best point already found, not by a predicted contact location.
        nearest=1.
        for pt in pts[self.pads]:
            _,_,_,distance=thigh.find_nearest(pt,nearest)
            if distance is not None:nearest=min(distance,nearest)
        return [len(hand.overlap(thigh)),round(nearest*1000,4)]


def summarize(rows):
    a=np.array(rows)
    assert np.isfinite(a).all()
    pressed=a[:,0]>5
    peak=int(a[:,1].argmax())
    return dict(frames=len(a),pressed=int(pressed.sum()),peakFrame=peak,
                peakMM=round(float(a[:,1].max()),4),lipMM=round(float(a[pressed,2].max()),4),
                peakDisplacedML=round(float(a[:,3].max()),4),
                recoveryRatio=round(float(a[pressed,4].sum()/a[pressed,3].sum()),5),
                releaseCrestMM=round(float(a[49:,2].max()),4),
                endMM=round(float(max(a[-1,1:3])),5),trianglePairs=int(a[:,6].max()),
                maxPressGapMM=round(float(a[pressed,7].max()),4),
                samples=[[round(float(v),5) for v in r] for r in rows])


def take(name,p):
    folder=work/name
    bpy.ops.wm.open_mainfile(filepath=str(folder/(name+'.blend')),load_ui=False)
    arm=bpy.data.objects['Armature']
    body=bpy.data.objects['Body']
    scene=bpy.context.scene
    scene.render.fps=30
    scene.render.fps_base=1
    scene.frame_start=1
    scene.frame_end=72
    bones=pressure.prepare(arm)
    workbench(scene)
    camera=scene.camera
    camera.data.ortho_scale=.294
    scene.render.resolution_x=500
    scene.render.resolution_y=544
    (folder/'touch').mkdir(exist_ok=True)
    contact=pressure.Contact(arm,body,p)
    pivot=arm.data.bones['upper_leg.L'].head_local
    gap=Gap(contact.rest,np.array([f.vertices[:] for f in body.data.polygons]),
            arm.data.bones['hand.L'].head_local.x,pivot.z)
    fingers=Fingers(body)
    audit=SurfaceAudit(scene)
    rows=[]
    angles=[]
    mounts=[]
    quick='--quick' in sys.argv
    normal=Vector(contact.normal)
    tangent=Vector((normal.y,-normal.x,0))
    focus=pivot+normal*(.089 if name=='Vesper' else .112)
    focus.z=p['height']*.001-(.091 if name=='Vesper' else .110)
    for frame in range(72):
        t=frame/30
        scene.frame_set(frame+1)
        _,_,angle=pressure.pose(arm,p,t)
        angles.append(angle)
        if not quick:
            for b in bones:b.keyframe_insert(data_path='rotation_quaternion',frame=frame+1)
        bpy.context.view_layer.update()
        row=contact.step(1/30)
        bpy.context.view_layer.update()
        xyz=contact.evaluate()
        row+=gap.sample(xyz)
        hand=fingers.sample(xyz)['L']
        assert hand['digitPairs']==hand['palmPairs']==0,(name,frame,hand)
        mounts.append(hand['thumbBasePairs'])
        rows.append(row)
        if not quick or frame in (0,15,30,42,50):audit.sample(frame)
        if row[6]:print('OVERLAP',name,frame,row[6],row[7],flush=True)
        if quick and frame not in (0,16,42,49):continue
        direction=tangent+normal*(.32+.09*math.sin(math.tau*t/2.4))+Vector((0,0,.065))
        camera.location=focus+direction*2
        camera.rotation_euler=(-direction).to_track_quat('-Z','Y').to_euler()
        scene.render.filepath=str(folder/'touch'/f'{frame:03}.png')
        bpy.ops.render.render(write_still=True)
        if not quick:
            camera.keyframe_insert(data_path='location',frame=frame+1)
            camera.keyframe_insert(data_path='rotation_euler',frame=frame+1)
            # A portable scrub cache in the local take. No auto-run or
            # external Python dependency is required when the artist opens it.
            if max(row[1:3])>.001:
                cache=body.shape_key_add(name=f'Contact_{frame:03}',from_mix=False)
                coords=np.empty(contact.rest.shape,np.float32)
                contact.key.data.foreach_get('co',coords.ravel())
                cache.data.foreach_set('co',coords.ravel())
                for j,v in enumerate((0,1,0)):
                    cache.value=v
                    cache.keyframe_insert(data_path='value',frame=frame+j)
    result=summarize(rows)
    result.update(wristDegrees=round(max(angles),3),surfaces=audit.report,
                  thumbMountPeak=max(mounts),thumbMountBind=fingers.bind['L']['thumbBasePairs'])
    print('CONTACT',name,{k:v for k,v in result.items() if k not in ('samples','surfaces')},flush=True)
    if quick:return
    save_result(folder,result)
    body.shape_key_remove(contact.key)
    bpy.data.texts.load(str(here/'pressure.py'))
    bpy.context.preferences.filepaths.save_version=0
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'thigh-touch.blend'),compress=True)


def replay(name):
    """Catch missing keys, rig drivers or cache dependencies after a cold open."""
    from mathutils import Quaternion
    folder=work/name
    bpy.ops.wm.open_mainfile(filepath=str(folder/'thigh-touch.blend'),load_ui=False)
    scene=bpy.context.scene
    body=bpy.data.objects['Body']
    bones=bpy.data.objects['Armature'].data.bones
    hip=bones['upper_leg.L'].head_local.z
    rest=np.array([v.co[:] for v in body.data.vertices])
    patch=(rest[:,0]>.096)&(rest[:,0]<.22)&(rest[:,2]<hip+.045)&(rest[:,2]>hip-.255)
    gap=Gap(rest,np.array([f.vertices[:] for f in body.data.polygons]),bones['hand.L'].head_local.x,hip)
    xyz=np.empty(rest.shape,np.float32)
    result=json.loads((folder/'touch.json').read_text())
    assert scene.frame_start==1 and scene.frame_end==len(result['samples'])==72
    errors=[]
    # Visit each frame once out of order so the previous solve cannot mask a
    # missing contact key or an unkeyed hand rotation.
    for frame in [(i*37)%72 for i in range(72)]:
        scene.frame_set(frame+1)
        dg=bpy.context.evaluated_depsgraph_get()
        body.evaluated_get(dg).data.vertices.foreach_get('co',xyz.ravel())
        sample=result['samples'][frame]
        peak=np.max(np.linalg.norm(xyz[patch]-rest[patch],axis=1))*1000
        pairs,distance=gap.sample(xyz)
        assert pairs==0,(name,frame,pairs)
        errors.append((abs(peak-max(sample[1:3])),abs(distance-sample[7])))
    peak_error,gap_error=np.max(errors,axis=0)
    assert max(peak_error,gap_error)<.02,(name,peak_error,gap_error)
    result['replay']=dict(frames=len(errors),peakErrorMM=round(float(peak_error),5),
                          gapErrorMM=round(float(gap_error),5))
    bpy.ops.wm.open_mainfile(filepath=str(folder/(name+'.blend')),load_ui=False)
    arm=bpy.data.objects['Armature']
    for side in ('R','L'):
        for joint,angle in [('upper_leg',-84),('lower_leg',102)]:
            bone=arm.pose.bones[joint+'.'+side]
            bind=bone.bone.matrix_local.to_quaternion()
            bone.rotation_mode='QUATERNION'
            bone.rotation_quaternion=bind.inverted()@Quaternion((1,0,0),math.radians(angle))@bind
    bpy.context.view_layer.update()
    targets={k.name:round(k.value,4) for obj in bpy.context.scene.objects
             if obj.name=='Body' or 'hip_bow_' in obj.name
             for k in obj.data.shape_keys.key_blocks if k.name.startswith(('HipFold_','KneeFold_','BowLift_'))}
    assert len(targets)==(6 if name=='Rowan' else 4) and min(targets.values())>.9,(name,targets)
    result['replay']['flexion']=targets
    print('REPLAY',name,result['replay'],flush=True)
    save_result(folder,result)


if __name__=='__main__':
    library=here.parent/'Unity/Assets/Meridian/Resources/Pressure.json'
    for character,profile in zip(('Vesper','Aurelia','Rowan'),json.loads(library.read_text())['profiles']):
        if '--replay' not in sys.argv:take(character,profile)
        if '--quick' not in sys.argv:replay(character)
