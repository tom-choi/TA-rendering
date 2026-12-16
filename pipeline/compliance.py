"""Exact damped response to anchor velocity changes. Included in the saved Blender rig."""
import json
import math
import bpy
from mathutils import Vector


class Response:
    def __init__(self,arm,record=False):
        profile=json.loads(bpy.data.texts['Compliance.json'].as_string())['profiles'][arm['ModelIndex']]
        self.parts={}
        self.state={}
        self.records=[] if record else None
        for part in profile['parts']:
            for side in ('.L','.R'):
                key=part['key']+side
                b=arm.pose.bones[key]
                parent=b.parent
                rel=parent.bone.matrix_local.inverted()@b.bone.matrix_local
                tip=arm.pose.bones['BreastTip'+side] if part['key']=='Breast' else None
                self.parts[key]=(part,b,rel,tip)

    def step(self,dt,jump):
        matrices={}
        record={}
        for key,(p,b,rel,tip) in self.parts.items():
            frame=b.parent.matrix@rel
            anchor=frame.translation
            basis=frame.to_quaternion()
            if jump or key not in self.state or (anchor-self.state[key][0]).length>.16:
                self.state[key]=(anchor,Vector(),Vector(),Vector(),Vector())
            last,speed,offset,velocity,delay=self.state[key]
            current=(anchor-last)/dt
            velocity-=(current-speed)*p['gain']
            omega=math.tau*p['hz']
            drag=p['damping']*omega
            wd=math.sqrt(omega*omega-drag*drag)
            decay=math.exp(-drag*dt)
            c=math.cos(wd*dt)
            s=math.sin(wd*dt)/wd
            u=offset*(c+drag*s)+velocity*s
            velocity=decay*(velocity*(c-drag*s)-offset*(omega*omega*s))
            local=basis.inverted()@(decay*u)
            radii=Vector(p['limits'])*.001
            # Ellipsoid of travel in the moving rib/limb frame. The posterior
            # stop is closer, so compression cannot pull a top through the ribs.
            if local.y<0:radii.y=.001*p['inward']
            size=Vector((local[i]/radii[i] for i in range(3))).length
            if size>1:
                local/=size
                normal=basis@Vector((local[i]/radii[i]**2 for i in range(3))).normalized()
                velocity-=normal*max(0,velocity.dot(normal))
            offset=basis@local
            delay=delay.lerp(local,1-math.exp(-27*dt))
            self.state[key]=(anchor,current,offset,velocity,delay)
            vertical=1+p['squash']*local.z/radii.z
            cross=1/math.sqrt(vertical)
            b.location=local
            b.scale=(cross,cross,vertical)
            if tip:tip.location=.42*(delay-local)
            matrices[key]=frame@b.matrix_basis
            if self.records is not None:
                record[key]=[round(1000*x,5) for x in local]+[round(vertical,7)]
        if self.records is not None:self.records.append(record)
        return matrices
