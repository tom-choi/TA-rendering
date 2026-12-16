"""Read the Unity pose stream and intersect the evaluated triangles with Blender's BVH."""
import json
from pathlib import Path
import struct
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parent))
import response
import touch


def read(f,n):
    block=f.read(n)
    if len(block)!=n: raise EOFError(f.name)
    return block


def verify_grip(folder):
    """Check the chest hand at the same instant as the orbital still."""
    source=folder/'grip.bin'
    # Boundaries between forearm and glove in the original T poses, in metres.
    wrist={'Vesper':-.48,'Aurelia':-.56,'Rowan':-.53}[folder.name]
    surfaces={}
    with source.open('rb') as f:
        while prefix:=f.read(1):
            assert 0<prefix[0]<128
            key=read(f,prefix[0]).decode('utf8')
            n,count=struct.unpack('<ii',read(f,8))
            data=np.frombuffer(read(f,n*16),'<f4').reshape(-1,4)
            indices=np.frombuffer(read(f,count*4),'<i4').reshape(-1,3)
            assert indices.min()>=0 and indices.max()<n and np.isfinite(data).all()
            xyz=data[:,:3]
            if key=='Body':
                lateral=data[indices,3].mean(axis=1)
                fingers=indices[lateral<wrist]
                assert len(fingers)>0
                hand=BVHTree.FromPolygons(xyz.tolist(),fingers.tolist(),all_triangles=True)
                points=xyz[np.unique(fingers)]
                indices=indices[abs(lateral)<.21]
            surfaces[key]=BVHTree.FromPolygons(xyz.tolist(),indices.tolist(),all_triangles=True)
    assert 'Body' in surfaces
    if folder.name=='Rowan': assert any('chest_bow' in key for key in surfaces)
    if folder.name!='Aurelia': assert any('cape' in key for key in surfaces)
    result={}
    for label,tree in surfaces.items():
        distance=min(tree.find_nearest(p)[3] for p in points)
        result[label]=dict(overlappingTrianglePairs=len(hand.overlap(tree)),
                           nearestVertexMM=round(1000*distance,3))
    print('PLAYER REACH',folder.name,result,flush=True)
    assert not any(r['overlappingTrianglePairs'] for r in result.values()),result
    assert min(r['nearestVertexMM'] for r in result.values())<3,result
    (folder/'grip.json').write_text(json.dumps(result,indent=2))
    source.unlink()


def verify(folder,label):
    source=folder/(label+'.bin')
    with source.open('rb') as f:
        meshes={}
        for _ in range(struct.unpack('<i',read(f,4))[0]):
            # All source object names fit in one BinaryWriter prefix byte.
            length=read(f,1)[0]
            assert 0<length<128
            key=read(f,length).decode('utf8')
            vertices,count=struct.unpack('<ii',read(f,8))
            if key=='Body':
                rest=np.frombuffer(read(f,vertices*12),'<f4').reshape(-1,3)
                sections=response.Sections(folder,rest)
            indices=np.frombuffer(read(f,count*4),'<i4').reshape(-1,3)
            weights=np.frombuffer(read(f,vertices*4),'<f4')
            assert indices.min()>=0 and indices.max()<vertices
            meshes[key]=(vertices,indices.tolist(),weights[indices].mean(axis=1)>.5)
        pairs=[(name,'Body') for name in meshes if name!='Body']
        pairs+=[(a,b) for a in meshes if 'hair' in a.lower() for b in meshes if 'cape' in b]
        result={a+' / '+b:dict(movingFaces=0,attachmentFaces=0,peakFrame=None) for a,b in pairs}
        count={'settle':96,'motion':48,'poses':10,'touch':72}[label]
        arms=rest[meshes['Body'][1],0].mean(axis=1)
        arm_limit={'Vesper':.291,'Aurelia':.351,'Rowan':.364}[folder.name]
        arm_tris=np.array(meshes['Body'][1])[abs(arms)>arm_limit].tolist()
        core_tris=np.array(meshes['Body'][1])[abs(arms)<.195].tolist()
        contacts=[]
        if label in ('poses','touch'):
            sourceRig=Path(__file__).resolve().parents[1]/'.local-ref/work'/folder.name/(folder.name+'.blend')
            bpy.ops.wm.open_mainfile(filepath=str(sourceRig),load_ui=False)
            fingers=response.Fingers(bpy.data.objects['Body'],rest,meshes['Body'][1])
            hands={'bind':fingers.bind}
            if label=='touch':
                bones=bpy.data.objects['Armature'].data.bones
                gap=touch.Gap(rest,np.array(meshes['Body'][1]),bones['hand.L'].head_local.x,
                              bones['upper_leg.L'].head_local.z)
                pressure=np.loadtxt(folder/'pressure.csv',delimiter=',').tolist()
                mounts=[]
        if label=='settle':layers=response.ChestLayers(folder.name,rest,meshes['Body'][1])
        for frame in range(count):
            trees={}
            coords={}
            for name,(n,tris,_) in meshes.items():
                p=np.frombuffer(read(f,n*12),'<f4').reshape(-1,3)
                assert np.isfinite(p).all() and np.abs(p).max()<4
                coords[name]=p
                trees[name]=BVHTree.FromPolygons(p.tolist(),tris,all_triangles=True)
            sections.sample(coords['Body'])
            if label=='settle':layers.sample(coords['Body'])
            if label=='touch':
                pressure[frame]+=gap.sample(coords['Body'])
                pad=fingers.sample(coords['Body'])['L']
                assert pad['digitPairs']==pad['palmPairs']==0,(folder.name,frame,pad)
                mounts.append(pad['thumbBasePairs'])
            if label=='poses':
                hands[str(frame)]=fingers.sample(coords['Body'])
                pts=coords['Body'].tolist()
                arm=BVHTree.FromPolygons(pts,arm_tris,all_triangles=True)
                core=BVHTree.FromPolygons(pts,core_tris,all_triangles=True)
                contacts.append(len(arm.overlap(core)))
            for a,b in pairs:
                row=result[a+' / '+b]
                faces={i for i,j in trees[a].overlap(trees[b])}
                moving=[i for i in faces if meshes[a][2][i]]
                if len(moving)>row['movingFaces']:
                    row.update(movingFaces=len(moving),peakFrame=frame)
                    verts=[idx for j in moving for idx in meshes[a][1][j]]
                    print(folder.name,a,b,frame,len(moving),'centre mm',
                          np.round(coords[a][verts].mean(axis=0)*1000).astype(int),flush=True)
                row['attachmentFaces']=max(row['attachmentFaces'],len(faces)-len(moving))
        assert f.read(1)==b'' and pairs
    samples=response.read_samples(folder/(label+'.csv'))
    assert len(samples)==count
    stats=dict(frames=count,surfaces=result,sections=sections.result())
    if label=='poses':
        stats['armCorePairs']=contacts
        stats['fingers']=hands
        print('POSES',folder.name,contacts,flush=True)
    elif label=='touch':
        stats.update(touch.summarize(pressure),thumbMountBind=fingers.bind['L']['thumbBasePairs'],
                     thumbMountPeak=max(mounts))
        print('TOUCH',folder.name,{k:v for k,v in stats.items() if k not in ('samples','surfaces','sections')},flush=True)
    else:stats['response']=response.summarize(samples,30 if label=='settle' else 15)
    if label=='settle':
        stats['chestLayers']=layers.report
        other=Path(__file__).resolve().parents[1]/'.local-ref/work'/folder.name/'samples.json'
        ref=json.loads(other.read_text())
        assert len(ref)==len(samples)
        for part,row in stats['response'].items():
            deltas=np.array([np.subtract(b[part][1:3],u[part][1:3]) for b,u in zip(ref,samples)])
            row['forwardVerticalRmsMM']=round(float(np.sqrt((deltas**2).mean())),5)
    (folder/(label+'-surfaces.json')).write_text(json.dumps(stats,indent=2))
    print('PLAYER SURFACES',folder.name,label,sum(r['movingFaces'] for r in result.values()),flush=True)
    if '--editor' not in sys.argv and not any(r['movingFaces'] for r in result.values()):
        source.unlink()  # only this probe's temporary stream


work=Path(__file__).resolve().parents[1]/'.local-ref/work'
if '--editor' not in sys.argv: work/='playback'
for model in ('Vesper','Aurelia','Rowan'):
    if '--editor' not in sys.argv: verify_grip(work/model)
    for label in (("touch",) if "--touch" in sys.argv else ("poses",) if "--poses" in sys.argv else ("poses","motion","settle","touch")):
        verify(work/model,label)
