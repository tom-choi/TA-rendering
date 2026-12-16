"""Fit anatomical secondary controls to the original surfaces in bind space."""
from collections import Counter
import json
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

CONFIG=Path(__file__).resolve().parents[1]/'Unity/Assets/Meridian/Resources/Compliance.json'


def add_controls(arm,index,profile):
    bpy.context.view_layer.objects.active=arm
    bpy.ops.object.mode_set(mode='EDIT')
    bones=arm.data.edit_bones
    for side,sign in [('.L',1),('.R',-1)]:
        upper,fore,hand=[bones[n+side] for n in ('upper_arm','lower_arm','hand')]
        # Locate the elbow at the centre of the arm section under the trim.
        pivot=fore.head.copy()
        pivot.z=(1.182,1.317,1.265)[index]
        upper.tail=fore.head=pivot
        for bone in (upper,fore,hand):
            bone.align_roll(Vector((0,0,1)))
        helper=bones.new('Elbow'+side)
        helper.parent=upper
        helper.head=fore.head
        helper.tail=fore.head+.15*fore.vector
        helper.roll=fore.roll
        for j in range(1,4):
            roll=bones.new('ForeRoll'+str(j)+side)
            roll.parent=fore
            roll.head=fore.head+fore.vector*(.31*j)
            roll.tail=roll.head+.07*fore.vector
            roll.roll=fore.roll
        for part in profile:
            key=part['key']
            parent={'Breast':'upperChest' if index==0 else 'chest',
                    'Glute':'hips','ThighSoft':'upper_leg'+side,'SleeveSoft':'upper_arm'+side}[key]
            point=Vector(part['centre'])*.001
            point.x*=sign
            root=bones.new(key+side)
            root.parent=bones[parent]
            root.head=point
            root.tail=point+Vector((0,.029 if key=='Glute' else -.029,0))
            root.align_roll(Vector((0,0,1)))
            if key=='Breast':
                tip=bones.new('BreastTip'+side)
                tip.parent=root
                tip.head=root.tail
                tip.tail=tip.head+Vector((0,-.019,0))
                # Parent at the endpoint without locking the delayed translation.
                tip.use_connect=False
                tip.roll=root.roll
    bpy.ops.object.mode_set(mode='OBJECT')
    for side in ('.L','.R'):
        elbow=arm.pose.bones['Elbow'+side]
        copy=elbow.constraints.new('COPY_ROTATION')
        copy.target=arm
        copy.subtarget='lower_arm'+side
        copy.owner_space=copy.target_space='LOCAL'
        copy.influence=.5
        limit=arm.pose.bones['hand'+side].constraints.new('LIMIT_ROTATION')
        limit.owner_space='LOCAL'
        limit.use_limit_x=limit.use_limit_y=limit.use_limit_z=True
        limit.min_x,limit.max_x=-.98,.98
        limit.min_y,limit.max_y=-1.92,1.92
        limit.min_z,limit.max_z=-.52,.52
        for j in range(1,4):
            roll=arm.pose.bones['ForeRoll'+str(j)+side]
            roll.rotation_mode='XYZ'
            d=roll.driver_add('rotation_euler',1).driver
            var=d.variables.new()
            var.name='twist'
            var.type='TRANSFORMS'
            target=var.targets[0]
            target.id=arm
            target.bone_target='hand'+side
            target.transform_type='ROT_Y'
            target.transform_space='LOCAL_SPACE'
            target.rotation_mode='SWING_TWIST_Y'
            d.expression=f'twist*{j}/3'
    bpy.context.view_layer.update()


def smooth(x):
    t=min(1,max(0,x))
    return t*t*(3-2*t)


def arm_field(w,p,bones,side):
    upper,fore,hand=[n+side for n in ('upper_arm','lower_arm','hand')]
    arm=w.get(upper,0)+w.get(fore,0)
    if arm+w.get(hand,0)<.1:return
    a=bones[fore].head_local
    axis=bones[hand].head_local-a
    d=(p-a).dot(axis)/axis.length
    if d<-.10:return
    if d>axis.length+.025:return
    # Smooth the hinge through an intermediate frame. Fade donor thumb
    # influence out of the wrist, but keep original palm and digit webs.
    split=smooth(.5+(d-axis.length-.002)/.063)
    extra=0
    if d>axis.length-.046:
        u=smooth((d-axis.length-.004)/.026)
        for k in list(w):
            if k.startswith('thumb_'):
                extra+=w[k]*(1-u)
                w[k]*=u
    mass=sum(w.pop(k,0.) for k in (upper,fore,hand))+extra
    if mass<.0001:return
    w[hand]=mass*split
    mass*=1-split
    hinge=smooth(.5+d/.095)*2
    w[upper]=mass*max(0,1-hinge)
    w['Elbow'+side]=mass*(1-abs(1-hinge))
    twist=3*smooth((d/axis.length-.065)/.79)
    for i in range(4):
        key=fore if i==0 else 'ForeRoll'+str(i)+side
        w[key]=mass*max(0,hinge-1)*max(0,1-abs(i-twist))


def softness(w,p,parts,side,is_sleeve):
    x,y,z=abs(p.x)*1000,p.y*1000,p.z*1000
    for part in parts:
        k=part['key']
        cx,cy,cz=part['centre']
        rx,ry,rz=part['width']
        if abs(x-cx)>=rx or abs(z-cz)>=rz or abs(y-cy)>=ry:continue
        # Keep the sternum, clavicle, perineum, knee, sleeve seams and inner
        # rib cage pinned. Parts sharing an atlas use the same spatial field.
        if k=='Breast':
            radial=((x-cx)/rx)**2+((z-cz)/rz)**2
            gain=.91*smooth((1-radial)/.72)*smooth((x-5)/29)*smooth((cy+ry*.8-y)/(.95*ry))
            gain*=smooth((cz+rz-z)/(.6*rz))
            tip=smooth((cy+12-y)/54)*.70
        elif k=='Glute':
            r=((x-cx)/rx)**2+((z-cz)/rz)**2+((y-cy)/ry)**2
            gain=.84*smooth((1-r)*1.45)*smooth((x-5)/41)*smooth((y-cy+105)/78)
            source='hips'
        elif k=='ThighSoft':
            gain=.76*smooth((1-abs(z-cz)/rz)*1.55)*smooth((x-27)/38)
            gain*=smooth((1-abs(x-cx)/rx)*3)*smooth((1-abs(y-cy)/ry)*3)
            source='upper_leg'+side
        elif is_sleeve:
            gain=.7*smooth((1-abs(x-cx)/rx)*1.65)*smooth(((y-cy)**2+(z-cz)**2-650)/1130)
            tip=0
        else:continue
        if gain<.001:continue
        # Split only the existing parent contribution. The compliant mass
        # must not pull the pelvis forward when the thigh rotates.
        if k in ('Glute','ThighSoft'):
            if w.get(source,0)>0:
                w[k+side]=gain*w[source]
                w[source]*=1-gain
            continue
        for j in w:w[j]*=1-gain
        w[k+side]=gain*(1-tip)
        if tip:w['BreastTip'+side]=gain*tip
        return


def smooth_normals(mesh,index):
    # Resolve shared lighting on split atlas borders without erasing hard
    # bevels, trim or garment folds. Filter the normals, never the silhouette.
    def unit(a):return a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-10)
    p=np.array([v.co[:] for v in mesh.vertices])
    n=np.array([v.normal[:] for v in mesh.vertices])
    _,ids=np.unique(np.round(p,5),axis=0,return_inverse=True)
    ids=ids.ravel()
    accum=np.zeros((ids.max()+1,3))
    np.add.at(accum,ids,n)
    shared=unit(accum)[ids]
    n=unit(np.where((n*shared).sum(1,keepdims=True)>.54,shared,n))
    edges=ids[np.array([e.vertices[:] for e in mesh.edges])]
    a,b=np.concatenate([edges,edges[:,::-1]]).T
    average=unit(accum)
    for _ in range(3):
        weight=np.clip(((average[a]*average[b]).sum(axis=1)-.38)*1.75,0,1)
        values=average*2.5
        np.add.at(values,a,average[b]*weight[:,None])
        average=unit(values)
    mix=(.40,.65,.61)[index]*np.clip(((n*average[ids]).sum(axis=1)-.7)*4,0,1)
    corrected=unit(n+(average[ids]-n)*mix[:,None])
    mesh.normals_split_custom_set_from_vertices(corrected.tolist())


def fit(index,arm,body,report,write,seams):
    profile=json.loads(CONFIG.read_text())['profiles'][index]
    assert profile['name']==report['name']
    bpy.data.texts.load(str(CONFIG))
    controls=set(arm.data.bones.keys())
    add_controls(arm,index,profile['parts'])
    helpers=set(arm.data.bones.keys())-controls
    m=body.data
    sleeve={i for f in m.polygons if m.materials[f.material_index].name.endswith('_Outfit')
            for i in f.vertices} if index==2 else set()
    import contours
    for v in m.vertices:
        side='.L' if v.co.x>=0 else '.R'
        w={body.vertex_groups[g.group].name:g.weight for g in v.groups}
        arm_field(w,v.co,arm.data.bones,side)
        hip=contours.pelvis(w,v.co,arm.data.bones,side)
        softness(w,v.co,profile['parts'],side,v.index in sleeve)
        if hip or any(key in helpers for key in w):write(body,v,w)
    report.setdefault('reconciledSplits',{})['Body']=seams(body)
    counts=Counter()
    for v in m.vertices:
        for g in v.groups:
            key=body.vertex_groups[g.group].name
            if key in helpers and g.weight>.001:counts[key]+=1
    assert set(counts)==helpers,helpers-set(counts)
    report['helperVertices']=dict(sorted(counts.items()))
    modifier=next(mod for mod in body.modifiers if mod.type=='ARMATURE')
    modifier.use_deform_preserve_volume=True
    report['dualQuaternionBody']=modifier.use_deform_preserve_volume
    report['armRig']={b.name:dict(pivotMM=[round(1000*x,2) for x in b.head_local],
        dorsalAxis=[round(x,5) for x in b.matrix_local.to_3x3().col[2]])
        for b in arm.data.bones if b.name.startswith(('upper_arm.','lower_arm.','hand.','shoulder.'))}
    m.update()
    smooth_normals(m,index)
