"""A welded analysis graph, independent of the painted UV islands and split normals."""
import heapq
import numpy as np

shifts={}


def unit(a):
    return a/np.maximum(1e-9,np.linalg.norm(a,axis=1,keepdims=True))


def trace(mesh,report):
    vertices=np.array([v.co[:] for v in mesh.vertices])
    _,first,ids=np.unique(np.rint(vertices*1e5),axis=0,return_index=True,return_inverse=True)
    ids=ids.ravel()
    p=vertices[first]
    edges=ids[np.array([e.vertices[:] for e in mesh.edges])]
    edges=np.unique(np.sort(edges,axis=1),axis=0)
    edges=edges[edges[:,0]!=edges[:,1]]
    a,b=np.concatenate((edges,edges[:,::-1])).T
    vec=p[b]-p[a]
    length=np.linalg.norm(vec,axis=1)
    graph=[[] for _ in p]
    for i,j,w in zip(a,b,length):
        graph[i].append((j,w))

    # Highest root in each connected lock. Distance runs round a curl even
    # when the point of the curl turns up again. Never follow UV island edges.
    dist=np.full(len(p),np.inf)
    roots=0
    for root in np.argsort(-p[:,2]):
        if np.isfinite(dist[root]): continue
        roots+=1
        dist[root]=0
        queue=[(0,root)]
        while queue:
            d,i=heapq.heappop(queue)
            if d>dist[i]: continue
            for j,w in graph[i]:
                if dist[j]>d+w:
                    dist[j]=d+w
                    heapq.heappush(queue,(dist[j],j))
    field=np.zeros_like(p)
    np.add.at(field,a,unit(vec)*((dist[b]-dist[a])/length)[:,None])
    normals=np.zeros_like(p)
    np.add.at(normals,ids,np.array([v.normal[:] for v in mesh.vertices]))
    normals=unit(normals)
    field=unit(field)
    for _ in range(9):
        for values in [field,normals]:
            neighbours=np.zeros_like(p)
            np.add.at(neighbours,a,values[b])
            values[:]=unit(values+unit(neighbours))
    field-=normals*(field*normals).sum(1,keepdims=True)
    field[np.linalg.norm(field,axis=1)<1e-6]=(0,0,-1)
    direction=unit(field)
    # Transport neighboring tangents into the local plane before averaging.
    # At a tight curl, blending raw XYZ vectors can cancel out the highlight.
    raw=np.sum(direction[a]*direction[b],axis=1)
    similarity=np.clip((np.sum(normals[a]*normals[b],axis=1)+.15)/1.15,0,1)
    for _ in range(4):
        adjacent=direction[b]
        local=unit(adjacent-normals[a]*np.sum(adjacent*normals[a],axis=1)[:,None])
        weight=similarity*np.clip((np.sum(direction[a]*local,axis=1)+.64)*.87,0,1)
        average=np.zeros_like(direction)
        np.add.at(average,a,local*weight[:,None])
        direction=unit(direction+.58*unit(average))
    assert np.isfinite(direction).all() and np.min(np.linalg.norm(direction,axis=1))>.9999
    dots=np.clip((direction[a]*direction[b]).sum(1),-1,1)
    report.setdefault('strandFields',{})[mesh.name]=dict(roots=roots,vertices=len(vertices),
        weldedSplits=len(vertices)-len(p),beforeTransportP95=round(float(np.percentile(
            np.degrees(np.arccos(np.clip(raw,-1,1))),95)),2),
        p95EdgeAngle=round(float(np.percentile(np.degrees(np.arccos(dots)),95)),2))
    # Use smooth object coordinates for shift. UV seams and overlapping
    # islands are disambiguated by the companion per-vertex direction.
    shift=.5+.17*np.sin(87*p[:,0]+18*p[:,1])+.08*np.sin(35*dist)
    return np.column_stack((direction,shift))[ids].astype('f')
