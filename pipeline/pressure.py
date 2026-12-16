"""Palm pose and unilateral contact response for the fitted left thigh, in metres."""
import math
import json

import bpy
import numpy as np
from mathutils import Quaternion,Vector

digits=('thumb','index','middle','ring','little')
levels=('proximal','intermediate','distal')
X,Y,Z=Vector((1,0,0)),Vector((0,1,0)),Vector((0,0,1))


def rotate(axis,angle):
    return Quaternion(axis,math.radians(angle))


def ease(t):
    t=min(1,max(0,t))
    return t*t*(3-2*t)


def trajectory(t):
    t=t%2.4
    # Approach, drift up the surface, relax, press again and lift clear.
    press=ease(t/.47)-.14*ease((t-.71)/.27)+.14*ease((t-.99)/.28)-ease((t-1.42)/.16)
    glide=ease((t-.34)/1.01)-ease((t-1.67)/.73)
    return press,glide


def joint(bone,delta,parent):
    bind=bone.bone.matrix_local.to_quaternion()
    bone.rotation_mode='QUATERNION'
    bone.rotation_quaternion=bind.inverted()@parent.inverted()@delta@bind


def pose(arm,p,t):
    bones=arm.pose.bones
    upper,fore,hand=[bones[k+'.L'] for k in ('upper_arm','lower_arm','hand')]
    root,elbow,wrist=[b.bone.head_local for b in (upper,fore,hand)]
    hip=bones['upper_leg.L'].bone.head_local
    press,glide=trajectory(t)
    turn=rotate(Z,p['azimuth'])
    target=Vector((hip.x,hip.y,p['height']*.001))+turn@Vector((
        (p['reach']+(25 if p['azimuth']<-45 else 47)*(1-press))*.001,(p['along']-11*glide)*.001,(.013 if p['azimuth']<-45 else .022)*glide))
    palm=turn@rotate(Y,90+p['tilt']-6*(1-press))@rotate(Z,p['sweep'])
    a,b=(elbow-root).length,(wrist-elbow).length
    length=(target-root).length
    assert abs(a-b)<length<a+b,(a,b,length)
    axis=(target-root).normalized()
    u=(a*a-b*b+length*length)/(2*length)
    pole=Vector((.95,.28 if p["azimuth"]<-45 else .78,0))
    mid=root+axis*u+(pole-axis*axis.dot(pole)).normalized()*math.sqrt(a*a-u*u)
    base=(elbow-root).rotation_difference(mid-root)
    tangent=(target-mid).normalized()
    lower=(base@(wrist-elbow)).rotation_difference(tangent)@base
    # Share pronation with the upper arm before the three roll drivers.
    def project(v):
        return (v-tangent*v.dot(tangent)).normalized()
    v,w=project(lower@Z),project(palm@Z)
    share=math.atan2(tangent.dot(v.cross(w)),v.dot(w))*.43
    base=Quaternion((mid-root).normalized(),share)@base
    lower=Quaternion(tangent,share)@lower
    joint(upper,base,Quaternion())
    joint(fore,lower,base)
    joint(hand,palm,lower)
    for d,digit in enumerate(digits):
        parent=palm
        for j,level in enumerate(levels):
            angle=p['bend'][d]+((0,6,12) if d==0 else (0,13,21))[j]
            fan=(0,4,1,-2,-7)[d]
            rot=palm@rotate(Y,angle)@rotate(Z,fan)
            joint(bones[digit+'_'+level+'.L'],rot,parent)
            parent=rot
    return target,palm,math.degrees(tangent.angle(palm@(bones['middle_proximal.L'].bone.head_local-wrist)))


def prepare(arm):
    # Detach only the finger sliders in this take, keeping the editable source intact.
    for curve in list(arm.animation_data.drivers):
        if any(d+'_' in curve.data_path for d in digits) and '.L' in curve.data_path:
            arm.animation_data.drivers.remove(curve)
    arm['CurlR']=.21
    return [arm.pose.bones[k+'.L'] for k in ['upper_arm','lower_arm','hand']+
            [d+'_'+level for d in digits for level in levels]]

class Contact:
    """A one-sided height constraint in the lateral tangent plane.

    Samples are the moving glove/skin vertices themselves. Each candidate
    contributes a paraboloid tangent to its pad. The innermost envelope drives
    compression. Partition the unsigned projected area across the outer lip.
    """
    def __init__(self,arm,body,p):
        self.body=body
        self.p=p
        src=np.array([v.co[:] for v in body.data.vertices])
        self.rest=src
        rot=rotate(Z,p['azimuth'])
        self.axes=np.array(rot.to_matrix())
        self.normal=self.axes[:,0]
        root=arm.data.bones['upper_leg.L'].head_local
        wrist=arm.data.bones['hand.L'].head_local.x
        # Include the lateral hip, shorts, thigh and any shared trim.
        self.ids=np.flatnonzero((src[:,0]>.096)&(src[:,0]<.22)&
                                (src[:,2]<root.z+.045)&(src[:,2]>root.z-.255))
        self.hand=np.flatnonzero(src[:,0]>wrist+.016)
        faces=np.array([f.vertices[:] for f in body.data.polygons])
        a,b,c=src[faces.T]
        projected=abs(np.cross(b-a,c-a)@self.normal)/6
        self.area=np.bincount(faces.ravel(),np.repeat(projected,3),minlength=len(src))[self.ids]
        self.surface=src[self.ids]@self.axes
        self.temp=np.empty(src.shape,np.float32)
        self.x=np.zeros(len(self.ids))
        self.v=self.x.copy()
        self.key=body.shape_key_add(name='PadContact',from_mix=False)
        self.key.value=1

    def evaluate(self):
        m=self.body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        m.vertices.foreach_get('co',self.temp.ravel())
        return self.temp

    def step(self,dt,reset=False):
        xyz=self.evaluate()
        q=self.surface
        cloud=xyz[self.hand]@self.axes
        cloud=cloud[(cloud[:,0]<q[:,0].max()+.042)&(cloud[:,2]<q[:,2].max()+.047)]
        depth=np.full(len(q),-.1)
        # Bound the support before visiting samples. Only points within
        # the collision margin can win the lower envelope.
        if len(cloud):
            keep=np.flatnonzero((q[:,0]>cloud[:,0].min()-.042)&(q[:,2]>cloud[:,2].min()-.061))
            a,b,c=q[keep].T
            field=depth[keep]
            for x,y,z in cloud:
                field=np.maximum(field,a-x-23*((b-y)**2+(c-z)**2))
            depth[keep]=field
        # A rounded positive part avoids a crease at zero load.
        d=depth+.00062
        indent=np.where(d>=.003,d,np.maximum(0,d+.003)**2/.012)
        lip=np.clip((-d-.001)/.013,0,1)*np.clip((d+.042)/.024,0,1)
        lip=lip*lip*(3-2*lip)
        lip*=np.clip((self.rest[self.ids,0]-.096)/.017,0,1)
        volume=self.area@indent
        ring=lip*min(.006,volume/max(1e-10,self.area@lip))
        goal=ring-indent
        if reset:
            self.x=goal.copy()
            self.v.fill(0)
        else:
            omega=math.tau*self.p['rate']
            drag=self.p['damping']*omega
            wd=math.sqrt(omega*omega-drag*drag)
            decay=math.exp(-drag*dt)
            c,s=math.cos(wd*dt),math.sin(wd*dt)/wd
            u=self.x-goal
            self.x=goal+decay*(u*(c+drag*s)+self.v*s)
            self.v=decay*(self.v*(c-drag*s)-u*(omega*omega*s))
            hit=(indent>0)&(self.x>-indent)
            self.x[hit]=-indent[hit]
            self.v[hit]=np.minimum(0,self.v[hit])
            # Keep the loaded core seated while allowing the free lip and
            # released surface to overshoot on the damped return.
            hold=(depth>.001)&(self.x<-indent-.00018)
            self.x[hold]=-indent[hold]-.00018
            self.v[hold]=np.maximum(0,self.v[hold])
        positions=self.rest.copy()
        positions[self.ids]+=self.x[:,None]*self.normal
        self.key.data.foreach_set('co',np.ascontiguousarray(positions,np.float32).ravel())
        self.body.data.update()
        return [float(v) for v in (depth.max()*1000,-self.x.min()*1000,self.x.max()*1000,
                                    volume*1e6,(self.area@ring)*1e6,self.x[indent.argmax()]*1000)]
