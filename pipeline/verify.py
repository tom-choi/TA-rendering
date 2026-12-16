"""Reopen the actual saved Blender assets and test the interactive solver and drivers."""
from pathlib import Path
import json
import math
import sys
import bpy
from mathutils import Vector, Quaternion

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import springs
from refine import grip_target
import compliance
import response
import numpy as np
from mathutils.bvhtree import BVHTree
work=here.parent/'.local-ref'/'work'

class SurfaceAudit:
    """Check evaluated triangles, separately counting sewn/rigid attachment faces."""
    def __init__(self,scene):
        self.objects={o.name:o for o in scene.objects if o.type=='MESH' and
                      (o.name=='Body' or o.name.startswith('Spring_') or o.name=='Hair')}
        self.mobile={}
        for name,o in self.objects.items():
            weights=[sum(g.weight for g in v.groups if o.vertex_groups[g.group].name.startswith('Spring_'))
                     for v in o.data.vertices]
            self.mobile[name]=[sum(weights[j] for j in p.vertices)>.5*len(p.vertices) for p in o.data.polygons]
        self.pairs=[(name,'Body') for name in self.objects if name!='Body']
        self.pairs+=[(a,b) for a in self.objects if 'hair' in a.lower()
                     for b in self.objects if 'cape' in b]
        self.report={a+' / '+b:dict(movingFaces=0,attachmentFaces=0,peakFrame=0) for a,b in self.pairs}

    def sample(self,frame):
        dg=bpy.context.evaluated_depsgraph_get()
        trees={name:BVHTree.FromObject(o,dg) for name,o in self.objects.items()}
        for a,b in self.pairs:
            row=self.report[a+' / '+b]
            faces={i for i,j in trees[a].overlap(trees[b])}
            moving=sum(self.mobile[a][i] for i in faces)
            if moving>row['movingFaces']:
                row.update(movingFaces=moving,peakFrame=frame)
                obj=self.objects[a].evaluated_get(dg).data
                hot=[obj.polygons[i].center for i in faces if self.mobile[a][i]]
                print('CROSSING',a,b,frame,moving,tuple(round(c*1000,1) for c in sum(hot,Vector())/moving),flush=True)
            row['attachmentFaces']=max(row['attachmentFaces'],len(faces)-moving)


def validate(name):
    folder=work/name
    bpy.ops.wm.open_mainfile(filepath=str(folder/(name+'.blend')),load_ui=False)
    arm=bpy.data.objects['Armature']
    scene=bpy.context.scene
    scene.render.fps=30
    scene.frame_start=1
    scene.frame_end=91
    # Check hand targets in armature space on the saved file. A local-bone
    # direction here would silently give a different grip after reloading.
    grip_checks=0
    body=bpy.data.objects['Body']
    fingers=response.Fingers(body)
    checks={'bind':fingers.bind}
    handMesh=np.empty(len(body.data.vertices)*3,dtype='f')
    for side,sign in [('L',1),('R',-1)]:
        for control in ['Curl','Point']:
            arm[control+side]=1.
            arm.update_tag()
            bpy.context.view_layer.update()
            for i,digit in enumerate(['thumb','index','middle','ring','little']):
                for j,level in enumerate(['proximal','intermediate','distal']):
                    bone=arm.pose.bones[f'{digit}_{level}.{side}']
                    actual=(bone.tail-bone.head).normalized()
                    if i==1 and control=='Point':
                        expected=(bone.bone.tail_local-bone.bone.head_local).normalized()
                    else:
                        expected=grip_target(arm['ModelIndex'],sign,i,j).normalized()
                    assert actual.dot(expected)>.9999,(name,control,bone.name,actual,expected)
                    grip_checks+=1
            body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices.foreach_get('co',handMesh)
            sample=fingers.sample(handMesh.reshape(-1,3))[side]
            assert sample['digitPairs']==sample['palmPairs']==0,(name,control,side,sample)
            assert sample['thumbBasePairs']<=fingers.bind[side]['thumbBasePairs'],(name,control,side,sample)
            checks.setdefault(control,{})[side]=sample
            arm[control+side]=0.
            arm.update_tag()
            bpy.context.view_layer.update()
    # Build a separate, editable test action. Leave the FBX bind pose intact.
    for f in range(1,92,5):
        t=(f-1)*math.tau/90
        for joint,angle,axis in [('chest',math.sin(t)*.22,(0,0,1)),('head',.19*math.cos(2*t),(0,0,1)),
                                  ('upper_arm.L',.59+.24*math.sin(2*t),(0,1,0)),
                                  ('upper_arm.R',-.59+.24*math.sin(2*t),(0,1,0)),
                                  ('lower_arm.L',-.65-.5*math.sin(2*t),(0,0,1)),
                                  ('lower_arm.R',.65-.5*math.sin(2*t),(0,0,1)),
                                  ('hand.L',.9*math.sin(t),(1,0,0)),('hand.R',-.9*math.sin(t),(1,0,0))]:
            b=arm.pose.bones[joint]
            b.rotation_mode='QUATERNION'
            roll=b.bone.matrix_local.to_quaternion()
            b.rotation_quaternion=roll.inverted()@Quaternion(axis,angle)@roll
            b.keyframe_insert(data_path='rotation_quaternion',frame=f)
        for key,value in {'CurlL':.5-.5*math.cos(t),'SpreadR':math.sin(t),
                          'Blink':float(f==31),'Smile':.14*(1-math.cos(t))}.items():
            arm[key]=value
            arm.keyframe_insert(data_path='["'+key+'"]',frame=f)
    contacts={}
    links=springs.install(arm,contacts)
    assert links
    audit=SurfaceAudit(scene)
    body=bpy.data.objects['Body']
    sections=response.Sections(folder,np.array([v.co[:] for v in body.data.vertices]))
    evaluated=np.empty(len(body.data.vertices)*3,dtype='f')
    peak=0;bad=0
    for f in range(1,92):
        scene.frame_set(f)
        bpy.context.view_layer.update()
        audit.sample(f)
        body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices.foreach_get('co',evaluated)
        sections.sample(evaluated.reshape(-1,3))
        for bone,axis,limit in links:
            angle=bone.rotation_quaternion.angle
            peak=max(angle,peak)
            if not math.isfinite(angle) or angle>math.radians(28)+.0001: bad+=1
        if f==31:
            shapes=bpy.data.objects['Head'].data.shape_keys.key_blocks
            assert (shapes.get('EA_blink') or shapes.get('VRM_blink')).value>.98
            assert abs(arm.pose.bones['middle_intermediate.L'].rotation_euler.x)>.3
    assert peak>.001 and not bad
    assert contacts['maxResidualMM']<.01,contacts
    assert not any(row['movingFaces'] for row in audit.report.values()),audit.report
    result=dict(name=name,contacts=contacts,surfaces=audit.report,frames=91,links=len(links),gripChecks=grip_checks,peakDegrees=round(math.degrees(peak),4),failures=bad)
    result['sections']=sections.result()
    result['fingers']=checks
    (folder/'motion.json').write_text(json.dumps(result,indent=2))
    print('SOLVER',result,flush=True)
    scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'motion.blend'),compress=True)
    draw_rig(scene,arm,folder,name)


def workbench(scene):
    scene.render.engine='BLENDER_WORKBENCH'
    scene.render.film_transparent=False
    scene.display.shading.light='STUDIO'
    scene.display.shading.studio_light='paint.sl'
    # Rowan's face and irises have coplanar reverse faces. Match their
    # Unity culling so the inner shell cannot win the Workbench depth test.
    scene.display.shading.show_backface_culling=bpy.data.objects['Armature']['ModelIndex']==2
    scene.display.shading.color_type='TEXTURE'
    scene.display.shading.show_cavity=True
    scene.display.shading.cavity_type='WORLD'
    scene.display.shading.show_specular_highlight=False
    scene.display.shading.background_type='WORLD'
    scene.world=scene.world or bpy.data.worlds.new('Rig backdrop')
    scene.world.color=(.028,.04,.075)
    scene.view_settings.view_transform='Standard'
    for ob in scene.objects:
        if ob.type=='MESH':
            for m in ob.data.materials:
                if m and m.node_tree:
                    tex=next((n for n in m.node_tree.nodes if n.type=='TEX_IMAGE'),None)
                    if tex:
                        m.node_tree.nodes.active=tex
    camera=bpy.data.objects.new('Proof lens',bpy.data.cameras.new('Orthographic'))
    scene.collection.objects.link(camera)
    scene.camera=camera
    camera.data.type='ORTHO'
    camera.data.ortho_scale=1.86
    camera.location=(0,-4,.87)
    camera.rotation_euler=(math.pi/2,0,0)
    scene.render.resolution_percentage=100
    scene.render.resolution_x=scene.render.resolution_y=1152
    scene.render.image_settings.file_format='PNG'


def draw_rig(scene,arm,folder,name):
    workbench(scene)
    camera=scene.camera
    # Record actual evaluated geometry on the moving action before drawing bones.
    for f in range(1,92):
        scene.frame_set(f)
        if f not in (12,39,67):continue
        camera.location=(2.2,3.5,1.12)
        camera.rotation_euler=(Vector((0,0,1.04))-camera.location).to_track_quat('-Z','Y').to_euler()
        camera.data.ortho_scale=1.94 if name=='Vesper' else 1.52
        scene.render.resolution_x=scene.render.resolution_y=824
        scene.render.filepath=str(folder/f'swing{f}.png')
        bpy.ops.render.render(write_still=True)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    camera.location=(0,-4,.87)
    camera.rotation_euler=(math.pi/2,0,0)
    camera.data.ortho_scale=1.86
    scene.render.resolution_x=scene.render.resolution_y=1152
    for group,colour in [('body',(.15,1,.93,1)),('spring',(1,.43,.055,1)),('finger',(1,.87,.29,1))]:
        curves=bpy.data.curves.new(group,'CURVE')
        curves.dimensions='3D'
        curves.bevel_depth=.002 if group=='finger' else .003
        curves.bevel_resolution=2
        material=bpy.data.materials.new(group)
        material.diffuse_color=colour
        curves.materials.append(material)
        scene.collection.objects.link(bpy.data.objects.new(group,curves))
        for b in arm.pose.bones:
            kind='spring' if b.name.startswith(('Spring','ThighSoft','SleeveSoft','Breast')) else 'finger' if b.name.split('_')[0] in ('thumb','index','middle','little','ring') else 'body'
            if kind!=group or b.name=='root':continue
            h,t=b.head,b.tail
            middle=h.lerp(t,.23)
            width=Vector((h.z-t.z,0,t.x-h.x))*.091
            points=[h,middle+width,t,middle-width,h]
            line=curves.splines.new('POLY')
            line.points.add(4)
            for p,co in zip(line.points,points): p.co=(co.x,-.8,co.z,1)
    scene.render.filepath=str(folder/'rig.png')
    bpy.ops.render.render(write_still=True)


def dip(t,start,length):
    u=min(1,max(0,(t-start)/length))
    return math.sin(math.pi*u)**2


def settle(name):
    folder=work/name
    bpy.ops.wm.open_mainfile(filepath=str(folder/(name+'.blend')),load_ui=False)
    arm=bpy.data.objects['Armature']
    bones=arm.pose.bones
    scene=bpy.context.scene
    scene.render.fps=30
    scene.render.fps_base=1
    scene.frame_start=1
    scene.frame_end=97
    feet=[bones['foot.'+s].bone.head_local for s in 'LR']
    hips=bones['hips']
    hips.rotation_mode='QUATERNION'
    def pose(key,degrees,axis=(1,0,0)):
        bone=bones[key]
        bone.rotation_mode='QUATERNION'
        basis=bone.bone.matrix_local.to_quaternion()
        bone.rotation_quaternion=basis.inverted()@Quaternion(axis,math.radians(degrees))@basis
        bone.keyframe_insert(data_path='rotation_quaternion',frame=frame)
    for frame in range(1,98):
        t=(frame-1)/30
        p=dip(t,.23,.92)+.69*dip(t,1.28,.66)
        # Both feet stay planted. Solve the hip offset from rest segment
        # vectors to keep these timings comparable to Performer.Settle.
        compensation=Vector()
        for s,sign,foot in zip('LR',[1,-1],feet):
            upper=bones['upper_leg.'+s].bone.head_local
            knee=bones['lower_leg.'+s].bone.head_local
            shank=Quaternion((1,0,0),math.radians(25*p))
            compensation+=foot-upper-shank.inverted()@(knee-upper)-shank@(foot-knee)
            pose('upper_leg.'+s,-25*p)
            pose('lower_leg.'+s,50*p)
            pose('foot.'+s,-25*p)
            pose('upper_arm.'+s,sign*(56-6*p),(0,1,0))
            pose('lower_arm.'+s,-sign*(39+31*p),(0,0,1))
            pose('hand.'+s,sign*(16+28*p))
            arm['Curl'+s]=.15+.15*p
            arm.keyframe_insert(data_path='["Curl'+s+'"]',frame=frame)
        hips.location=hips.bone.matrix_local.to_quaternion().inverted()@(compensation*.5)
        hips.keyframe_insert(data_path='location',frame=frame)
        pose('chest',8*p)
        head=bones['head']
        head.rotation_mode='QUATERNION'
        basis=head.bone.matrix_local.to_quaternion()
        a=Quaternion((1,0,0),math.radians(8*p))
        turn=Quaternion((0,0,1),math.radians(12*p))@Quaternion((1,0,0),math.radians(-5*p))
        head.rotation_quaternion=basis.inverted()@a.inverted()@turn@a@basis
        head.keyframe_insert(data_path='rotation_quaternion',frame=frame)
    arm.animation_data.action.name='Two knee bends and settle'
    scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'settle.blend'),compress=True)
    stats={}
    tissue=compliance.Response(arm,record=True)
    links=springs.install(arm,stats,tissue)
    audit=SurfaceAudit(scene)
    if '--pulse' not in sys.argv:
        workbench(scene)
        camera=scene.camera
        camera.location=(2.8,-3.8,1.2)
        camera.rotation_euler=(Vector((0,-.08,1.055))-camera.location).to_track_quat('-Z','Y').to_euler()
        camera.data.ortho_scale=1.51
        scene.render.resolution_x=504
        scene.render.resolution_y=594
        (folder/'response').mkdir(exist_ok=True)
    body=bpy.data.objects['Body']
    body.data.calc_loop_triangles()
    layers=response.ChestLayers(name,np.array([v.co[:] for v in body.data.vertices]),
                                [t.vertices[:] for t in body.data.loop_triangles])
    evaluated=np.empty(len(body.data.vertices)*3,dtype='f')
    tipTravel={s:0. for s in ('BreastTip.L','BreastTip.R')}
    for f in range(1,98):
        scene.frame_set(f)
        bpy.context.view_layer.update()
        audit.sample(f)
        if f>1:
            body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices.foreach_get('co',evaluated)
            layers.sample(evaluated.reshape(-1,3))
        for key in tipTravel:
            # Blender silently ignores translation on connected child bones.
            tip=bones[key]
            parent=tip.parent
            rest=parent.bone.matrix_local.inverted()@tip.bone.matrix_local
            measured=(parent.matrix@rest).inverted()@tip.matrix
            assert (measured.translation-tip.location).length<.000005,(name,key,f)
            tipTravel[key]=max(tipTravel[key],round(measured.translation.length*1000,5))
        if f>1 and '--pulse' not in sys.argv:
            scene.render.filepath=str(folder/'response'/f'{f-2:03}.png')
            bpy.ops.render.render(write_still=True)
    records=tissue.records[-96:]
    assert len(records)==96
    assert min(tipTravel.values())>.1,tipTravel
    result=dict(frames=len(records),contacts=stats,surfaces=audit.report,response=response.summarize(records,30),
                tipLagMM=tipTravel,chestLayers=layers.report)
    (folder/'settle.json').write_text(json.dumps(result,indent=2))
    (folder/'samples.json').write_text(json.dumps(records))
    print('SETTLE',name,stats,{k:v['peakMM'] for k,v in result['response'].items()},flush=True)
    assert stats['maxResidualMM']<.01,stats
    assert not any(row['movingFaces'] for row in audit.report.values()),audit.report
    assert all(row['peakMM']>.1 and row['endMM']<.03 for row in result['response'].values())
    assert len(links)==json.loads((folder/'motion.json').read_text())['links']


if __name__=='__main__':
    for name in ['Vesper','Aurelia','Rowan']:
        if '--pulse' not in sys.argv:validate(name)
        settle(name)
