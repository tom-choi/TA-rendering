"""Local retessellation and pose-space correctives on the existing body atlas."""
import bmesh
import numpy as np
from mathutils import Vector


def subdivide(bm,arm,report):
    # Split both sides of a UV seam by deciding on edge endpoints in rest space.
    # Keep the fine contact lattice confined to the outside of the thigh.
    root=arm.data.bones['upper_leg.L'].head_local
    wrist=arm.data.bones['hand.L'].head_local.x
    # Some source charts end a few microns apart. Smoothing either open
    # boundary independently would create a visible slit. Merge only matching
    # points of different materials. Loop UVs and genuine cuffs stay separate.
    boundary=[v for v in bm.verts if v.is_boundary and abs(v.co.z-root.z)<.28 and abs(v.co.x)<.23]
    from mathutils.kdtree import KDTree
    tree=KDTree(len(boundary))
    for i,v in enumerate(boundary):tree.insert(v.co,i)
    tree.balance()
    weld={}
    for i,v in enumerate(boundary):
        for _,j,d in tree.find_range(v.co,.000035):
            other=boundary[j]
            if j>=i or other in weld:continue
            if {f.material_index for f in v.link_faces}.isdisjoint(f.material_index for f in other.link_faces):
                weld[v]=other
                break
    if weld:bmesh.ops.weld_verts(bm,targetmap=weld)
    report['closedAtlasSplits']=len(weld)
    counts=[]
    for level in range(4):
        limits={}
        for v in bm.verts:
            x,y,z=v.co
            x=abs(x)
            h=root.z-z
            if x<.22 and -.09<h<.258:
                pad=x>.105 and .018<h<.228 and abs(y-root.y+.018)<.113
                limits[v]=.0058 if pad else .014 if h<.165 else .022
            elif -.068<x-wrist<.012:
                limits[v]=.009
        edges=[e for e in bm.edges if e.calc_length()>min(limits.get(v,1) for v in e.verts)]
        if not edges:break
        bmesh.ops.subdivide_edges(bm,edges=edges,cuts=1,use_grid_fill=True,use_single_edge=True)
        bmesh.ops.triangulate(bm,faces=[f for f in bm.faces if len(f.verts)>3])
        counts.append(len(edges))
    report['contourEdgeSplits']=counts


def polish(mesh,arm,report):
    # Smooth coincident points together without welding charts or moving UVs.
    # Attenuate smoothing across steep trim, and bound the net rest displacement.
    src=np.array([v.co[:] for v in mesh.vertices])
    p,idx,ids=np.unique(np.round(src,6),axis=0,return_index=True,return_inverse=True)
    ids=ids.ravel()
    normals=np.zeros_like(p)
    np.add.at(normals,ids,[v.normal[:] for v in mesh.vertices])
    normals/=np.maximum(1.e-8,np.linalg.norm(normals,axis=1)[:,None])
    edges=ids[np.array([e.vertices[:] for e in mesh.edges])]
    i,j=np.unique(np.vstack([edges,edges[:,::-1]]),axis=0).T
    bones=arm.data.bones
    hip=bones['upper_leg.L'].head_local
    x,y,z=p.T
    mask=np.clip((.164-abs(z-hip.z+.062))/.054,0,1)*np.clip((.228-abs(x))/.045,0,1)
    mask*=np.clip((abs(x)-.012)/.028,0,1)
    strength=np.clip((np.sum(normals[i]*normals[j],axis=1)-.32)*2,0,1)[:,None]
    denom=np.zeros((len(p),1))
    np.add.at(denom,i,strength)
    start=p.copy()
    for _ in range(9):
        avg=np.zeros_like(p)
        np.add.at(avg,i,strength*(p[j]-p[i]))
        diff=avg/np.maximum(denom,1)
        p+=mask[:,None]*(.32*diff+.32*normals*np.sum(diff*normals,axis=1)[:,None])
    delta=p-start
    delta*=np.minimum(1,.0038/np.maximum(1e-8,np.linalg.norm(delta,axis=1)))[:,None]
    # Restore volume just above the wrist rather than enlarging the fingers.
    for side,sign in [('L',1),('R',-1)]:
        hand=np.array(bones['hand.'+side].head_local)
        axis=hand-np.array(bones['lower_arm.'+side].head_local)
        axis/=np.linalg.norm(axis)
        s=(start-hand)@axis
        radius=start-hand-s[:,None]*axis
        t=np.exp(-((s+.034)/.057)**2)*np.clip((.006-s)/.024,0,1)
        t*=np.clip((.058-np.linalg.norm(radius,axis=1))/.02,0,1)
        delta+=radius*t[:,None]*.085
    mesh.vertices.foreach_set('co',np.ascontiguousarray(src+delta[ids],np.float32).ravel())
    mesh.update()
    report['contourPolishVertices']=int((np.linalg.norm(delta[ids],axis=1)>.00001).sum())


def pelvis(w,p,bones,side):
    leg='upper_leg'+side
    pivot=bones[leg].head_local
    h=pivot.z-p.z
    if not -.082<h<.198 or abs(p.x)>.23:return False
    mass=w.get('hips',0)+w.get(leg,0)
    if mass<.35:return False
    def smooth(x):
        u=min(1,max(0,x))
        return u*u*(3-2*u)
    # Let the posterior fold roll off later than the anterior hip. Using
    # a common spatial field keeps the hem and the underlying layer together.
    back=smooth((p.y-pivot.y+.043)/.138)
    inner=smooth((.056-abs(p.x))/.05)
    t=smooth((h+.066-.087*back-.045*inner)/(.139+.025*back))
    mix=smooth((h+.082)/.04)*smooth((.198-h)/.04)*smooth(abs(p.x)/.035)
    w[leg]=(1-mix)*w.get(leg,0)+mix*mass*t
    w['hips']=mass-w[leg]
    return True


def correctives(body,arm,report):
    mesh=body.data
    body.shape_key_add(name='Basis',from_mix=False)
    p=np.array([v.co[:] for v in mesh.vertices])
    for side,sign in [('L',1),('R',-1)]:
        for prefix,joint,direction,scale in [('HipFold','upper_leg',-1,1.55),('KneeFold','lower_leg',1,1.2)]:
            bone=arm.data.bones[joint+'.'+side]
            x,y,z=(p-np.array(bone.head_local)).T
            outward=np.clip(sign*p[:,0]/.048,0,1)
            if prefix=='HipFold':
                radial=np.exp(-((z+.090)/.079)**2-(x/.114)**2)
                back=np.clip((y+.025)/.124,0,1)
                back=back*back*(3-2*back)
                # Return lost height and depth under flexion, and allow the
                # compressed front to expand sideways toward the outside seam.
                d=np.stack([.145*x,.024*back,-.017*back+.006*(1-back)],axis=1)
            else:
                radial=np.exp(-(z/.082)**2-(x/.081)**2)
                d=np.stack([.125*x,-.013*np.clip(-y/.048,0,1),.003*np.tanh(z/.046)],axis=1)
            delta=d*(radial*outward)[:,None]
            delta[np.linalg.norm(delta,axis=1)<.00001]=0
            key=body.shape_key_add(name=prefix+'_'+side,from_mix=False)
            key.data.foreach_set('co',np.ascontiguousarray(p+delta,np.float32).ravel())
            report.setdefault('flexionTargets',{})[key.name]=int(np.any(delta,axis=1).sum())
            driver=key.driver_add('value').driver
            axis=bone.matrix_local.to_quaternion().inverted()@Vector((direction,0,0))
            terms=[]
            for letter,weight in zip('xyz',axis):
                var=driver.variables.new()
                var.name=letter
                var.type='TRANSFORMS'
                t=var.targets[0]
                t.id=arm
                t.bone_target=bone.name
                t.transform_space='LOCAL_SPACE'
                t.rotation_mode='QUATERNION'
                t.transform_type='ROT_'+letter.upper()
                terms.append(f'{letter}*{weight*scale:.7f}')
            driver.expression='min(1,max(0,'+'+'.join(terms)+'))'


def ribbon_clearance(objects,body):
    # Offset the hanging ribbon from the raised leg. Retain the knot and run
    # this correction before its existing spring-chain skinning.
    for ob in objects:
        if 'hip_bow_' not in ob.name:continue
        side,sign=('R',-1) if 'right' in ob.name else ('L',1)
        ob.shape_key_add(name='Basis',from_mix=False)
        key=ob.shape_key_add(name='BowLift_'+side,from_mix=False)
        for pt in key.data:
            t=min(1,max(0,(.989-pt.co.z)/.048))
            pt.co.x+=sign*.041*t*t*(3-2*t)
        d=key.driver_add('value').driver
        v=d.variables.new()
        v.name='bend'
        v.targets[0].id_type='KEY'
        v.targets[0].id=body.data.shape_keys
        v.targets[0].data_path='key_blocks["HipFold_'+side+'"].value'
        d.expression='max(0,(bend-.62)/.38)**2'
