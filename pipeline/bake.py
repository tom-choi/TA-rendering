"""Deterministic CPU bakes. Vertex rays followed by triangle rasterisation into UV0."""
from collections import defaultdict
from math import pi, sin, cos, sqrt
import struct
import zlib

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

def png(path,values):
    # Data texture, no colour transform. Blender UV origin is bottom left.
    pixels=(np.clip(values[::-1],0,1)*255+.5).astype('u1')
    h,w,c=pixels.shape
    def chunk(t,data):
        return struct.pack('>I',len(data))+t+data+struct.pack('>I',zlib.crc32(t+data))
    rows=np.zeros((h,w*c+1),'u1')
    rows[:,1:]=pixels.reshape(h,-1)
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',w,h,8,{1:0,3:2,4:6}[c],0,0,0))+
                     chunk(b'IDAT',zlib.compress(rows.tobytes(),3))+chunk(b'IEND',b''))

def unit(a):
    return a/np.maximum(1e-8,np.linalg.norm(a,axis=-1,keepdims=True))

def shade(mesh,tree):
    co=np.array([v.co for v in mesh.vertices],dtype='f')
    n=np.array([v.normal for v in mesh.vertices],dtype='f')
    edge=np.array([e.vertices[:] for e in mesh.edges])
    a,b=np.concatenate((edge,edge[:,::-1])).T
    smooth=n.copy()
    for _ in range(3):
        avg=np.zeros_like(n)
        np.add.at(avg,a,smooth[b])
        smooth=unit(unit(avg)+smooth)
    bend=np.zeros(len(n))
    np.add.at(bend,a,(unit(co[a]-co[b])*n[a]).sum(1))
    curvature=np.clip(.5+1.6*bend/np.maximum(1,np.bincount(a,minlength=len(n))),0,1)
    tangent=unit(np.cross(n,np.where((np.abs(n[:,2:3])>.92),[0,1,0],[0,0,1])))
    bitangent=np.cross(n,tangent)
    ao=np.zeros(len(n))
    bent=n.copy()
    thickness=np.zeros(len(n))
    for i in range(16):
        # Cosine-weighted, low-discrepancy hemisphere, 7.5 cm occluder radius.
        r=sqrt((i+.5)/16)
        d=n*sqrt(1-r*r)+r*(tangent*cos(2.399963*i)+bitangent*sin(2.399963*i))
        for j,(p,normal,ray) in enumerate(zip(co,n,d)):
            start=Vector(p)+Vector(normal)*.00055
            hit=tree.ray_cast(start,Vector(ray),.075)[3]
            visibility=1 if hit is None else min(1,hit/.075)
            ao[j]+=visibility/16
            bent[j]+=ray*visibility
            if i==0:
                far=tree.ray_cast(Vector(p)-Vector(normal)*.00035,-Vector(normal),.12)[3]
                thickness[j]=1 if far is None else far/.12
    return co,n,smooth,curvature,ao,unit(bent),thickness

def raster(uv,attr,size):
    uv=np.clip(uv,0,1)*size-.5
    lo=np.ceil(uv.min(1)).astype(int)
    ext=np.floor(uv.max(1)).astype(int)-lo+1
    order=np.argsort(ext.prod(1))
    tex=np.zeros((size,size,attr.shape[-1]),'f')
    used=np.zeros((size,size),bool)
    # Bucket by bounding box area to bound the temporary arrays.
    for power in range(22):
        area=ext.prod(1)[order]
        bucket=order[(area>=2**power)&(area<2**(power+1))]
        step=max(1,262144//(2**power))
        for k in range(0,len(bucket),step):
            ids=bucket[k:k+step]
            w,h=ext[ids].T
            lengths=w*h
            t=np.repeat(ids,lengths)
            linear=np.arange(len(t))-np.repeat(lengths.cumsum()-lengths,lengths)
            x=lo[t,0]+linear%ext[t,0]
            y=lo[t,1]+linear//ext[t,0]
            a,b,c=uv[t].transpose(1,0,2)
            def cross(s,t):return s[:,0]*t[:,1]-s[:,1]*t[:,0]
            d=np.stack((x,y),1)-a
            det=cross(b-a,c-a)
            nz=abs(det)>1e-8
            det[~nz]=1
            s=cross(d,c-a)/det
            r=cross(b-a,d)/det
            valid=(s>=-1e-5)&(r>=-1e-5)&(r+s<=1.00001)&nz
            f=attr[t[valid]]
            s=s[valid,None];r=r[valid,None]
            tex[y[valid],x[valid]]=f[:,0]*(1-r-s)+f[:,1]*s+f[:,2]*r
            used[y[valid],x[valid]]=True
    # Four-texel gutter, no wrap across the atlas edge.
    for _ in range(4):
        ys,xs=np.nonzero(used)
        for dy,dx in [(0,1),(0,-1),(1,0),(-1,0)]:
            yy=np.clip(ys+dy,0,size-1)
            xx=np.clip(xs+dx,0,size-1)
            free=~used[yy,xx]
            tex[yy[free],xx[free]]=tex[ys[free],xs[free]]
            used[yy[free],xx[free]]=True
    return tex

def field(index,dest):
    # Signed distance to a stylised cheek terminator in head projection.
    # Mirror U in the shader when the key crosses the nose.
    y,x=np.mgrid[-1:1:1024j,-1:1:1024j]
    jaw=1-.25*np.clip(-y,0,1)**2
    nose=np.exp(-((y+.21)/.105)**2)
    cheek=np.exp(-((y+.34)/.17)**2)
    bridge=np.exp(-((y+.08)/.32)**2)
    width=(.81,.87,.84)[index]
    curve=.115*nose-.047*cheek+.04*bridge
    distance=(x-curve)/(width*jaw*np.sqrt(1+np.gradient(curve,2/1023,axis=0)**2))
    png(dest/'Face_DataSDF.png',np.stack((.5+.46*distance,.5+.46*distance[:,::-1],nose*np.exp(-(x/.1)**2)),axis=-1))

def run(index,objects,work,dest):
    folder=work/'bakes'
    folder.mkdir(exist_ok=True)
    field(index,dest)
    verts=[]; triangles=[]
    for o in objects:
        m=o.data
        m.calc_loop_triangles()
        offset=len(verts)
        verts.extend([v.co.copy() for v in m.vertices])
        triangles.extend(tuple(offset+i for i in t.vertices) for t in m.loop_triangles)
    tree=BVHTree.FromPolygons(verts,triangles,all_triangles=True)
    parts=defaultdict(list)
    for o in objects:
        m=o.data
        print('Tracing',o.name,flush=True)
        co,n,smooth,curv,ao,bent,thick=shade(m,tree)
        flow=np.zeros_like(co)
        shift=np.full(len(co),.5)
        if 'StrandXY' in m.uv_layers:
            ids=np.array([l.vertex_index for l in m.loops])
            flow[ids,:2]=np.array([l.uv[:] for l in m.uv_layers['StrandXY'].data])
            flow[ids,2]=np.array([l.uv.y for l in m.uv_layers['BindDepth'].data])
            import hair
            shift=hair.shifts[o.name]
        tri=np.array([t.vertices[:] for t in m.loop_triangles])
        loops=np.array([t.loops[:] for t in m.loop_triangles])
        uv=np.array([l.uv[:] for l in m.uv_layers[0].data],dtype='f')[loops]
        dp=co[tri[:,1:]]-co[tri[:,:1]]
        dt=uv[:,1:]-uv[:,:1]
        sign=np.sign(dt[:,0,0]*dt[:,1,1]-dt[:,1,0]*dt[:,0,1])[:,None]
        tangent=unit((dp[:,0]*dt[:,1,1:]-dp[:,1]*dt[:,0,1:])*sign)
        s=smooth[tri]
        t=unit(tangent[:,None]-s*(tangent[:,None]*s).sum(2,keepdims=True))
        b=np.cross(s,t)*sign[:,None]
        detail=np.stack([(n[tri]*axis).sum(2) for axis in [t,b,s]],axis=2)
        attrs=np.column_stack((n*.5+.5,ao,np.clip((co+[.9,.4,0])/[1.8,.8,1.8],0,1),curv,
                               bent*.5+.5,thick,flow*.5+.5,shift))
        data=np.concatenate((attrs[tri],.5+.5*detail),axis=-1).astype('f')
        mat=np.array([t.material_index for t in m.loop_triangles])
        for j,material in enumerate(m.materials):
            ids=mat==j
            if ids.any():
                key=material.name.split('_',1)[-1]
                parts[key].append((uv[ids],data[ids]))
    for key,sections in parts.items():
        size=1024 if key in ['Face','Hair','Outfit','Skin','Upper_Body','Lower_Body','Arms','Legs','Torso','Cape','Accessories'] else 256
        tex=raster(np.concatenate([p[0] for p in sections]),np.concatenate([p[1] for p in sections]),size)
        alpha=(tex[:,:,:3].sum(axis=2,keepdims=True)>0).astype('f')
        png(folder/(key+'_WorldNormal_AO.png'),tex[:,:,:4])
        png(folder/(key+'_Position_Curvature.png'),tex[:,:,4:8])
        png(folder/(key+'_BentNormal_Thickness.png'),tex[:,:,8:12])
        png(folder/(key+'_Normal_Opacity.png'),np.concatenate([tex[:,:,16:],alpha],2))
        if size==1024: png(dest/(key+'_DataMask.png'),tex[:,:,[3,7,11]])
        if key=='Hair':
            tex[alpha[:,:,0]==0,12:16]=(.5,.5,.5,.5)
            png(dest/'Hair_DataFlow.png',tex[:,:,12:16])
        print('Baked',key,size,flush=True)
