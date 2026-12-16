"""Run from Blender's text editor to enable secondary motion on the refined rigs."""
import json
import math
import bpy
from mathutils import Vector,Quaternion


def closest(p,a,b):
    axis=b-a
    return a+axis*max(0,min(1,(p-a).dot(axis)/axis.length_squared))


def install(arm,stats=None,response=None):
    if response is None:response=bpy.data.texts['compliance.py'].as_module().Response(arm)
    state={}
    last=[None]
    links=[]
    capsules=[]
    config=json.loads(bpy.data.texts['Contacts.json'].as_string())['profiles'][arm['ModelIndex']]
    for c in config['volumes']:
        joint=arm.pose.bones[c['bone']]
        inv=joint.bone.matrix_local.inverted()
        a,b=Vector(c['a'])*.001,Vector(c['b'])*.001
        capsules.append((joint,inv@a,inv@b,a,b,c['r']*.001))
    if stats is None: stats={}
    stats.update(capsules=len(capsules),projections=0,maxResidualMM=0.)
    properties={}
    for b in arm.pose.bones:
        if not b.name.startswith('Spring_') or not b.children: continue
        tip=b.children[0].bone.head_local
        axis=b.bone.matrix_local.inverted()@tip
        if axis.length<.0001: continue
        key=b.name.lower()
        long_hair=any(s in key for s in ('hair_long','hair_rear','hair_bang_outer','hair_outer'))
        small=any(s in key for s in ('bell','bang','collar','bowloop'))
        cloth='cape' in key or 'strap' in key or 'ribbon' in key
        cap=2 if key.endswith('anchor') else 3.1 if long_hair else 5 if small else 9 if cloth else 12
        fitted=any(s in key for s in ('shoulder','strap','hip_ribbon','chest_ribbon','hair_side'))
        if fitted: cap=min(4.5,cap)
        if 'chest_ribbon' in key and key.endswith('_01'): cap=1.5  # sewn below the clasp
        if 'spring_cape_' in key and arm['ModelIndex']==2:
            cap=min(3.2,cap)  # six short links share a single broad panel
        if long_hair: cap=min(2.35,cap)
        if 'cape_center' in key or 'inner' in key: cap=min(5,cap)
        tail=key.startswith('spring_tail_')
        if tail:cap=min(3.5 if key[-2:]<='04' else 5.5,cap)
        if 'bob_' in key or 'sidehair' in key: cap=min(5.5,cap)
        stiffness=235 if fitted else 258 if long_hair else 226 if small else 105 if cloth else 149
        drag=14 if fitted else 13 if long_hair else 12 if small else 9.6 if cloth else 10.4
        if tail:stiffness,drag=212,14
        padding=.036 if tail and key[-2:]>='06' else .012 if cloth else .006
        # Surface-mounted accessories may begin inside a coarse proxy.
        # Preserve their authored offset; never eject them from the mount.
        radii=[max(0,min(r+padding,(tip-closest(tip,a,end)).length-.001))
               for _,_,_,a,end,r in capsules]
        properties[b.name]=stiffness,radii,drag
        links.append((b,axis,math.radians(cap)))

    def meridian_update(scene,depsgraph=None):
        current=scene.frame_current
        if last[0]==current: return
        jump=last[0] is None or current!=last[0]+1
        last[0]=current
        frame_time=scene.render.fps_base/scene.render.fps
        steps=min(6,max(1,math.ceil(90*frame_time)))
        dt=min(1/60,frame_time/steps)
        active=response.step(frame_time,jump)
        volumes=[(active.get(b.name,b.matrix)@a,active.get(b.name,b.matrix)@end) for b,a,end,*_ in capsules]
        for sub in range(steps):
            time=current*frame_time-(steps-1-sub)*dt
            matrices={}
            for bone,axis,limit in links:
                parent=bone.parent
                bind=matrices.get(parent.name,parent.matrix)@parent.bone.matrix_local.inverted()@bone.bone.matrix_local
                goal=bind@axis
                root=bind.translation
                previous,now=state.get(bone.name,(goal,goal))
                if jump and not sub: previous=now=goal
                stiffness,radii,drag=properties[bone.name]
                wind=Vector((-math.sin(time*4+root.z*2),-math.cos(time*3-root.x*7)*.49,-.15))
                force=(goal-now)*stiffness+wind*axis.length*arm.get('Wind',14.)
                candidate=now+(now-previous)*math.exp(-drag*dt)+force*dt*dt
                inv=bind.inverted()
                near=[]
                for (a,b),radius in zip(volumes,radii):
                    if (goal-closest(goal,a,b)).length < radius+axis.length*math.radians(28)+.001:
                        near.append((a,b,radius))
                for iteration in range(24):
                    target=inv@candidate
                    rot=axis.rotation_difference(target if target.length>.000001 else axis)
                    # Allow a contact to push a link beyond its soft spring
                    # cone, bounded by the separate mechanical safety stop.
                    stop=math.radians(28) if iteration else limit
                    if rot.angle>stop: rot=Quaternion(rot.axis,stop)
                    candidate=bind@(rot@axis)
                    depth=0.
                    for a,b,radius in near:
                        sep=candidate-closest(candidate,a,b)
                        if sep.length>=radius: continue
                        depth=max(depth,radius-sep.length)
                        if iteration<23:
                            # Intersect the link sphere with the contact sphere
                            # centred on the capsule axis. Repeat for a sliding contact.
                            centre=candidate-sep-root
                            d=centre.length
                            r=axis.length
                            c=max(-1,min(1,(r*r+d*d-(radius+.00002)**2)/max(1e-10,2*d*r)))
                            u=centre.normalized()
                            v=candidate-root
                            tangent=v-u*v.dot(u)
                            if tangent.length<1e-7: tangent=u.orthogonal()
                            candidate=root+r*(u*c+tangent.normalized()*math.sqrt(1-c*c))
                            stats['projections']+=1
                    if depth==0: break
                if depth*1000>stats['maxResidualMM']:
                    stats.update(maxResidualMM=depth*1000,limitingLink=bone.name)
                matrices[bone.name]=bind@rot.to_matrix().to_4x4()
                state[bone.name]=(now,matrices[bone.name]@axis)
                if sub==steps-1:
                    bone.rotation_mode='QUATERNION'
                    bone.rotation_quaternion=rot
    handlers=bpy.app.handlers.frame_change_post
    for fn in list(handlers):
        if fn.__name__=='meridian_update':handlers.remove(fn)
    handlers.append(meridian_update)
    return links


if __name__=='__main__':
    print('Meridian links',len(install(bpy.data.objects['Armature'])))
