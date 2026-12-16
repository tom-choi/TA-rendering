"""Compare the same material points through a bend, independent of viewing angle."""
import csv
import json
from pathlib import Path
from mathutils.bvhtree import BVHTree

import numpy as np


class Fingers:
    """Check separate digit surfaces, leaving mixed web triangles at the palm."""
    def __init__(self,body,rest=None,tris=None):
        from mathutils.kdtree import KDTree
        mesh=body.data
        digits=('thumb','index','middle','ring','little','hand')
        if rest is None:
            rest=np.array([v.co[:] for v in mesh.vertices])
            tris=[p.vertices[:] for p in mesh.polygons]
            def indices(ids):return ids
        else:
            # Unity splits UV seams and may reorder vertices. UV1 and UV2
            # carry Blender coordinates so the test can recover ownership.
            tree=KDTree(len(mesh.vertices))
            for v in mesh.vertices:tree.insert(v.co,v.index)
            tree.balance()
            def indices(ids):
                for i in ids:
                    _,idx,d=tree.find(rest[i])
                    assert d<.0001,d
                    yield idx
        self.parts={}
        tris=np.asarray(tris)
        lateral=rest[tris,0].mean(1)
        for side,sign in (('L',1),('R',-1)):
            wrist=body.parent.data.bones['hand.'+side].head_local.x
            ids,faces=np.unique(tris[(lateral-wrist)*sign>-.02].ravel(),return_inverse=True)
            faces=faces.reshape(-1,3)
            labels=[]
            for i in indices(ids):
                v=mesh.vertices[i]
                joint=body.vertex_groups[max(v.groups,key=lambda g:g.weight).group].name
                labels.append(next((j for j,d in enumerate(digits) if joint.startswith(d)),6))
            groups=np.asarray(labels)[faces]
            self.parts[side]=[]
            for j in range(6):
                points,t=np.unique(faces[(groups==j).all(1)].ravel(),return_inverse=True)
                assert len(points)>5,(side,j)
                self.parts[side].append((ids[points],t.reshape(-1,3).tolist()))
        self.bind=self.sample(rest)

    def sample(self,xyz):
        report={}
        for side,pieces in self.parts.items():
            trees=[BVHTree.FromPolygons(xyz[ids].tolist(),faces,all_triangles=True) for ids,faces in pieces]
            pairs=sum(len(trees[i].overlap(trees[j])) for j in range(1,5) for i in range(j))
            palms=sum(len(trees[i].overlap(trees[5])) for i in range(1,5))
            report[side]=dict(digitPairs=pairs,palmPairs=palms,thumbBasePairs=len(trees[0].overlap(trees[5])))
        return report


class ChestLayers:
    """Track contact between connected patches of the source torso.

    Seams, insets and trim are already interleaved in the bind mesh. Report
    changes to individual intersecting triangles as well as first contacts
    between previously disjoint pieces. Neither is a penetration depth.
    """
    def __init__(self,name,rest,triangles):
        profiles=json.loads((Path(__file__).resolve().parents[1]/'Unity/Assets/Meridian/Resources/Compliance.json').read_text())['profiles']
        parts=next(p['parts'] for p in profiles if p['name']==name)
        zone=next(p for p in parts if p['key']=='Breast')
        p=rest*1000
        p[:,0]=abs(p[:,0])
        box=(abs(p-zone['centre'])<np.array(zone['width'])+8).all(1)
        tris=np.asarray(triangles)
        tris=tris[box[tris].any(1)]
        self.ids,indices=np.unique(tris.ravel(),return_inverse=True)
        self.tris=indices.reshape(-1,3).tolist()
        _,weld=np.unique(np.round(rest[self.ids],5),axis=0,return_inverse=True)
        self.alias=[set(t) for t in weld.ravel()[self.tris].tolist()]
        links=list(range(len(weld)))
        def root(i):
            while i!=links[i]:
                links[i]=links[links[i]]
                i=links[i]
            return i
        for t in self.alias:
            a,*tail=t
            for b in tail:links[root(a)]=root(b)
        self.group=[root(next(iter(t))) for t in self.alias]
        self.initial=self.overlaps(rest)
        self.joins=self.layers(self.initial)
        self.report=dict(triangles=len(self.tris),patches=len(set(self.group)),
                         bindTrianglePairs=len(self.initial),peakAdditionalPairs=0,
                         peakNewPatchContacts=0)

    def overlaps(self,xyz):
        tree=BVHTree.FromPolygons(xyz[self.ids].tolist(),self.tris,all_triangles=True)
        return {(i,j) for i,j in tree.overlap(tree) if i<j and self.alias[i].isdisjoint(self.alias[j])}

    def layers(self,pairs):
        return {tuple(sorted((self.group[i],self.group[j]))) for i,j in pairs if self.group[i]!=self.group[j]}

    def sample(self,xyz):
        extra=self.overlaps(xyz)-self.initial
        row=self.report
        row['peakAdditionalPairs']=max(row['peakAdditionalPairs'],len(extra))
        row['peakNewPatchContacts']=max(row['peakNewPatchContacts'],len(self.layers(extra)-self.joins))


class Sections:
    def __init__(self,folder,points):
        # FBX preserves the bind coordinates in UV1 and UV2 in metres.
        rig=json.loads((Path(__file__).resolve().parents[1]/'.local-ref/work'/folder.name/'audit.json').read_text())['armRig']
        self.pairs={}
        self.ranges={}
        xyz=np.asarray(points)*1000
        for side in ('.L','.R'):
            sign=1 if side=='.L' else -1
            elbow=abs(rig['lower_arm'+side]['pivotMM'][0])
            hand=abs(rig['hand'+side]['pivotMM'][0])
            for label,d in [('elbow',elbow),('forearm',.5*(elbow+hand)),('wrist',hand-17)]:
                # Duplicate seam points cannot over-weight the measurement.
                band=np.flatnonzero(abs(xyz[:,0]*sign-d)<8)
                pts,ids=np.unique(np.round(xyz[band],2),axis=0,return_index=True)
                if len(pts)<6:
                    band=np.flatnonzero(abs(xyz[:,0]*sign-d)<12)
                    pts,ids=np.unique(np.round(xyz[band],2),axis=0,return_index=True)
                assert len(pts)>=4,(label,side,len(pts))
                dist=np.linalg.norm(pts[:,None]-pts[None,:],axis=-1)
                i,j=np.where(np.triu(dist)>.72*dist.max())
                key=label+side
                self.pairs[key]=(band[ids[i]],band[ids[j]],dist[i,j]*.001)
                self.ranges[key]=[]

    def sample(self,xyz):
        for key,(i,j,width) in self.pairs.items():
            ratio=np.median(np.linalg.norm(xyz[i]-xyz[j],axis=-1)/width)
            self.ranges[key].append(float(ratio))

    def result(self):
        return {key:dict(pairs=len(self.pairs[key][0]),minRatio=round(min(r),4),maxRatio=round(max(r),4),
                         maxStep=round(max(abs(np.diff(r)),default=0),5))
                for key,r in self.ranges.items()}


def summarize(records,hz):
    result={}
    for key in records[0]:
        values=np.array([row[key] for row in records])
        travel=np.linalg.norm(values[:,:3],axis=1)
        assert np.isfinite(values).all() and np.max(abs(values[:,3]-1))<.03,key
        result[key]=dict(peakMM=round(float(max(travel)),4),
                         peakStepMM=round(float(max(np.linalg.norm(np.diff(values[:,:3],axis=0),axis=1))),4),
                         minVerticalMM=round(float(min(values[:,2])),4),
                         maxVerticalMM=round(float(max(values[:,2])),4),
                         endMM=round(float(travel[-1]),5),
                         peakStrain=round(float(max(abs(values[:,3]-1))),6),
                         peakTime=round((1+int(np.argmax(travel)))/hz,4))
    return result


def read_samples(path):
    rows=[]
    with path.open() as stream:
        for r in csv.DictReader(stream):
            i=int(r['frame'])
            if i==len(rows):rows.append({})
            rows[i][r['part']]=[float(r[k]) for k in ('x','y','z','height')]
    return rows
