"""Make the three source rigs consistent without applying a pose to their bind mesh."""
import math
import json
from pathlib import Path
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Quaternion
from mathutils.kdtree import KDTree



DIGITS = ('thumb','index','middle','ring','little')
JOINTS = ('proximal','intermediate','distal')
EYES = ((.0344,1.333,-.239),(.042,1.532,-.160),(.0428,1.499,-.141))

def smooth(x):
    x=max(0,min(1,x))
    return x*x*(3-2*x)

def write_weights(obj, v, pairs):
    pairs=sorted(((w,n) for n,w in pairs.items() if w>.0001),reverse=True)[:4]
    total=sum(w for w,n in pairs)
    assert total>0
    for g in list(v.groups):
        obj.vertex_groups[g.group].remove([v.index])
    for w,n in pairs:
        (obj.vertex_groups.get(n) or obj.vertex_groups.new(name=n)).add([v.index],w/total,'REPLACE')

def hand_fit(body,arm,report):
    # Split coarse triangles where they span a flexion crease, preserving loop UVs.
    mesh=body.data
    bm=bmesh.new()
    bm.from_mesh(mesh)
    wrists={side:abs(arm.data.bones['hand.'+side].head_local.x) for side in 'LR'}
    edges=[e for e in bm.edges if abs(e.verts[0].co.x)>min(wrists.values())+.038 and e.calc_length()>.007]
    if edges:
        bmesh.ops.subdivide_edges(bm,edges=edges,cuts=1,use_grid_fill=True,use_single_edge=True)
    import contours
    contours.subdivide(bm,arm,report)
    # A partially split polygon can otherwise triangulate across a collinear
    # joint midpoint in FBX. Choose diagonals now, while UVs are still loops.
    bmesh.ops.triangulate(bm,faces=list(bm.faces),quad_method='BEAUTY',ngon_method='BEAUTY')
    from mathutils.geometry import area_tri
    tiny=[f for f in bm.faces if area_tri(*(v.co for v in f.verts))<1e-11]
    if tiny: bmesh.ops.delete(bm,geom=tiny,context='FACES')
    report['discardedBodySlivers']=len(tiny)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    report['splitHandEdges']=len(edges)
    contours.polish(mesh,arm,report)
    groups=body.vertex_groups
    by_digit={}
    for v in mesh.vertices:
        if abs(v.co.x)<min(wrists.values())+.01: continue
        mass={}
        for g in v.groups:
            name=groups[g.group].name
            if name.split('_')[0] in DIGITS:
                key=name.split('_')[0]+name[-2:]
                mass[key]=mass.get(key,0)+g.weight
        if not mass: continue
        key=max(mass,key=mass.get)
        if mass[key]>.025:
            by_digit.setdefault(key,[]).append((v,mass[key]))
    bpy.context.view_layer.objects.active=arm
    bpy.ops.object.mode_set(mode='EDIT')
    adjustments={}
    for key,section in by_digit.items():
        d,side=key.split('.')
        names=[d+'_'+j+'.'+side for j in JOINTS]
        chain=[arm.data.edit_bones[n] for n in names]
        pts=[b.head.copy() for b in chain]+[chain[-1].tail.copy()]
        axis=(pts[3]-pts[0]).normalized()
        length=(pts[3]-pts[0]).length
        # The generated distal tips often stop in the nail bed. Fit cross-section
        # centres locally, without dragging one digit toward its neighbour.
        coords=[(v,(v.co-pts[0]).dot(axis),w) for v,w in section]
        end=max(t for v,t,w in coords if w>.45)
        stops=[0,.45*end,.765*end,end]
        delta=[]
        for k,stop in enumerate(stops):
            target=pts[0]+axis*stop
            band=[v.co.copy() for v,t,w in coords if abs(t-stop)<.006 and w>.4]
            if band:
                avg=sum(band,Vector())/len(band)
                off=avg-target
                target+=.8*(off-axis*axis.dot(off))
            delta.append(round((pts[k]-target).length*1000,2))
            pts[k]=target
        adjustments[key]=delta
        for k,b in enumerate(chain):
            b.head=pts[k]
            b.tail=pts[k+1]
            b.align_roll(Vector((0,-.55 if d=='thumb' else 0,1)))
        for v,t,old in coords:
            # Flexion transitions limited to the adjacent phalanges.
            a=smooth((t+.016)/.028) if d=='thumb' else smooth((t+.020)/.036)
            if t<.005: a=.65*old+.35*a
            b=smooth(.5+(t-stops[1])/.021)
            c=smooth(.5+(t-stops[2])/.017)
            write_weights(body,v,{'hand.'+side:1-a,names[0]:a*(1-b),names[1]:a*b*(1-c),names[2]:a*b*c})
    bpy.ops.object.mode_set(mode='OBJECT')
    # Prune low-mass donor weights across the body midplane. At a finger
    # web, return neighbouring-digit weight to the palm rather than its sibling.
    fixed_side=fixed_web=0
    for vertex in mesh.vertices:
        if abs(vertex.co.x)<.03: continue
        side='L' if vertex.co.x>0 else 'R'
        raw={groups[g.group].name:g.weight for g in vertex.groups}
        cleaned={n:w for n,w in raw.items() if not n.endswith(('.L','.R')) or n.endswith('.'+side)}
        if len(cleaned)<len(raw): fixed_side+=1
        digits={n.split('_')[0] for n in cleaned if n.split('_')[0] in DIGITS}
        if len(digits)>1:
            fixed_web+=1
            best=max(digits,key=lambda d:sum(w for n,w in cleaned.items() if n.startswith(d+'_')))
            for n in list(cleaned):
                if n.split('_')[0] in digits-{best}:
                    palm='hand.'+side
                    cleaned[palm]=cleaned.get(palm,0)+cleaned.pop(n)
        if cleaned!=raw: write_weights(body,vertex,cleaned)
    report['sideCorrections']=fixed_side
    report['webCorrections']=fixed_web
    report['jointDisplacementMM']=adjustments
    assert len(adjustments)==10

def reduce_lash(obj):
    # Unsubdivide the four over-tessellated lash strips and transfer all
    # deformations at retained points, including unilateral blinks.
    m=obj.data
    tree=KDTree(len(m.vertices))
    for v in m.vertices: tree.insert(v.co,v.index)
    tree.balance()
    keys={k.name:[p.co.copy() for p in k.data] for k in m.shape_keys.key_blocks}
    obj.shape_key_clear()
    bm=bmesh.new()
    bm.from_mesh(m)
    bmesh.ops.unsubdivide(bm,verts=list(bm.verts),iterations=4)
    bm.to_mesh(m)
    bm.free()
    m.update()
    ids=[tree.find(v.co)[1] for v in m.vertices]
    for name,points in keys.items():
        shape=obj.shape_key_add(name=name,from_mix=False)
        coords=np.array([points[i][:] for i in ids])
        if 'Upper' in obj.name:
            # Fit the lower contour independently for open, blink and smile.
            # Keep the lid contact edge and the small tips at the outer corner.
            x=np.abs(coords[:,0])
            z=coords[:,2].copy()
            lower=np.array([z[abs(x-t)<.0006].min() for t in x])
            # Beyond the canthus the lower return of the wing folds under
            # the lid. Continue the upper arc instead of following that fold.
            outer=np.median(lower[abs(x-.057)<.001])
            opening=smooth((outer-1.492)/.012)
            for j,t in enumerate(x):
                wing=smooth((t-.056)/.004)
                arc=outer+(.12-.56*opening)*(t-.057)+.004*smooth((t-.064)/.012)
                border=lower[j]*(1-wing)+arc*wing
                coords[j,2]=z[j]-.62*max(0,z[j]-border)
        for point,co in zip(shape.data,coords): point.co=co
    # FBX reads the base mesh, while Blender's viewport evaluates Basis.
    # Keep both rest positions identical, including when no morph is playing.
    for v,point in zip(m.vertices,m.shape_keys.key_blocks[0].data):
        v.co=point.co
    m.update()

def iris(head):
    m=head.data
    base=next(i for i,s in enumerate(m.materials) if s.name.endswith('_Iris_Left'))
    indices=[i for i,s in enumerate(m.materials) if '_Iris_' in s.name]
    # UV0 held source atlas coordinates even for the two standalone iris files.
    for p in m.polygons:
        if p.material_index not in indices: continue
        p.material_index=base
        for l in p.loop_indices:
            x,y,z=m.vertices[m.loops[l].vertex_index].co
            m.uv_layers[0].data[l].uv=(.5+(abs(x)-.0428)/.024,.5+(z-1.499)/.0295)
    for i in sorted(set(indices)-{base},reverse=True): m.materials.pop(index=i)
    while len(m.uv_layers)>1: m.uv_layers.remove(m.uv_layers[-1])

def sculpt(index,o):
    m=o.data
    hair='hair' in o.name.lower()
    face=o.name=='Head'
    if hair:
        # Add volume at the outer locks while leaving the fringe, pins and
        # contacts at the shoulders in their original positions.
        for v in m.vertices:
            x,y,z=v.co
            t=smooth((abs(x)-.067)/.065)*smooth((z-EYES[index][1]+.15)/.13)
            # One small end of the left tail is stored on Hair, with its
            # meeting edge on the separate long-hair object.
            tail_piece=index==2 and o.name=='Hair' and any(
                'Hair_Long_' in o.vertex_groups[g.group].name for g in v.groups)
            if index==2 and ('long' in o.name or tail_piece):
                t=.7*smooth((1.58-z)/.23)
                # Sweep the main tails behind the collar. Preserve the curled
                # face-framing tendrils as a separate layer in front of it.
                lower=smooth((1.509-z)/.161)
                side=sum(g.weight for g in v.groups if 'Hair_Side_' in o.vertex_groups[g.group].name)
                # The rear mass must clear the *back* edge of the mantle even
                # on a head turn. Blend continuously into the untouched roots.
                rear=max(.072,.181-.61*y)+.056*smooth((1.33-z)/.13)
                # A turned head brings a rear curl across the shoulder blade.
                # Ease away from the cape while keeping the tied roots fixed.
                rear+=.047*smooth((1.48-z)/.16)
                v.co.y+=lower*((1-side)*rear-side*.126)
                v.co.x+=math.copysign(.023,x)*side*lower
                v.co.x+=x*lower*(1-side)*.065
            if index==2 and o.name=='Hair' and not tail_piece:
                # Clear the return of the short fringe from the neck.
                relief=smooth((1.493-z)/.061)*smooth((.086-abs(x))/.026)
                # The high collar meets the outward turn of the short lock.
                v.co.z+=.007*smooth((1.46-z)/.053)*smooth((abs(x)-.045)/.04)
                v.co.x+=math.copysign(.029*relief,x)
                v.co.y-=.018*relief*smooth((-y-.034)/.04)
            v.co.x+=x*t*(.045,.055,.04)[index]
            if index==0:
                if y>-.18: v.co.y+=.008*t
                # Lift the collar edge without sweeping the cheek locks into the iris.
                cheek=smooth((z-1.25)/.055)*smooth((-y-.172)/.046)
                v.co.z+=.031*smooth((1.352-z)/.119)*(1-.90*cheek)
            if index==1:
                if x<-.05 and y<-.1: v.co.z+=.004*t
                v.co.z+=.018*smooth((1.51-z)/.109)
                # Trim the inner edge of the bob to the neck opening.
                r=math.hypot(x,y+.079)
                ease=smooth((1.506-z)/.062)
                if r>.0001:
                    width=.062+.019*smooth((1.478-z)/.078)
                    extra=(math.sqrt(r*r+width*width*.94)-r)*ease*smooth((.16-r)/.085)
                    v.co.x+=x/r*extra
                    v.co.y+=(y+.079)/r*extra
    if index==0 and 'cape' in o.name:
        for v in m.vertices:
            x,y,z=v.co
            t=smooth((1.17-z)/.45)
            v.co.y+=t*(.013*math.sin(25*x)+.005*math.sin(48*x)+.024*smooth((.28-abs(x))/.16))
            v.co.x*=1-.035*t
    if index==1 and 'back-strap' in o.name:
        for v in m.vertices:
            v.co.y+=.026*smooth((1.065-v.co.z)/.082)
    if index==2 and 'cape' in o.name:
        for v in m.vertices:
            x,y,z=v.co
            # Ease the rear panel off the puff sleeve and keep a margin
            # behind the legs as the centre and the outer fans swing apart.
            back=smooth((y+.029)/.052)
            sleeve=smooth((abs(x)-.135)/.09)*smooth((1.335-z)/.09)
            v.co.y+=back*(.042*sleeve+(.044+.009*math.cos(x*38))*smooth((1.16-z)/.34))
            v.co.y+=.023*sleeve*smooth((.055-y)/.058)*smooth((y+.014)/.035)
            # A small arch above the upper arm keeps the shoulder flap
            # clear at the top of the dance pose.
            flap=smooth((abs(x)-.149)/.073)*smooth((z-1.195)/.077)
            front=smooth((-y-.055)/.052)
            v.co.z+=(.024+.012*front)*flap
            v.co.y-=.018*front*flap
    if index==2 and 'bow' in o.name:
        for v in m.vertices:
            x,y,z=v.co
            if 'chest' in o.name:
                v.co.y-=.014*smooth((1.31-z)/.07)
            elif abs(x)>.12:
                t=smooth((.986-z)/.074)
                v.co.x+=math.copysign(.028*t,x)
                v.co.y-=.009*t
    m.update()
    if hair or face:
        # Spherical shading normals avoid small planar shadows under the nose.
        z0=EYES[index][1]
        y0=(-.154,-.066,-.04)[index]
        normals=[]
        for v in m.vertices:
            x,y,z=v.co
            radial=Vector((x,(y-y0)*1.45,(z-z0)*.58)).normalized()
            mix=.28 if hair else .88*smooth((y0-y)/.05)*smooth((.105-abs(x))/.028)
            normals.append(v.normal.lerp(radial,mix).normalized())
        m.normals_split_custom_set_from_vertices(normals)

def driver(owner,prop,arm,controls,expr,index=-1):
    curve=owner.driver_add(prop,index) if index>=0 else owner.driver_add(prop)
    d=curve.driver
    for var,key in zip('abcdefgh',controls):
        v=d.variables.new()
        v.name=var
        v.targets[0].id=arm
        v.targets[0].data_path='["'+key+'"]'
    d.expression=expr

GRIPS=json.loads((Path(__file__).resolve().parents[1]/'Unity/Assets/Meridian/Resources/Grips.json').read_text())


def grip_target(index,sign,digit,joint):
    # Convert the Unity rest-hand frame into Blender axes.
    profile=GRIPS['profiles'][index]
    if digit==0:
        x,y,z=profile['thumb'][joint*3:joint*3+3]
        return Vector((sign*x,-z,y))
    k=(digit-1)*3+joint
    a=math.radians(profile['bend'][k])
    return Vector((sign*math.cos(a),-profile['fan'][k],-math.sin(a)))


def controls(arm,meshes,index):
    # Pose sliders survive a Blender save and require no auto-run permission.
    face=['A','I','U','E','O','Blink','WinkL','WinkR','Happy','Sad','Surprise','Smile','Shy','Jaw','GazeX','GazeY','Brows','Blush']
    for key in face+['CurlL','CurlR','SpreadL','SpreadR','PointL','PointR']:
        arm[key]=0.0
        arm.id_properties_ui(key).update(min=-1 if key.startswith(('Gaze','Spread')) else 0,max=1)
    for side in 'LR':
        sign=1 if side=='L' else -1
        for i,digit in enumerate(DIGITS):
            # Solve the same grip as Unity in each phalanx's own roll frame.
            # Blender uses +Z up, -Y forward and +X for the left hand.
            parent=Quaternion()
            for j,joint in enumerate(JOINTS):
                b=arm.pose.bones[digit+'_'+joint+'.'+side]
                b.rotation_mode='XYZ'
                target=grip_target(index,sign,i,j)
                rest=b.bone.matrix_local.to_quaternion()
                current=parent@(b.bone.tail_local-b.bone.head_local)
                rotation=current.rotation_difference(target)@parent
                euler=(rest.inverted()@parent.inverted()@rotation@rest).to_euler('XYZ')
                parent=rotation
                for axis,rad in enumerate(euler):
                    weight='a*(1-b)' if i==1 else 'max(a,b)'
                    fan=(.33,.17,.04,-.08,-.24)[i]*sign if axis==2 and not j else 0
                    driver(b,'rotation_euler',arm,['Curl'+side,'Point'+side,'Spread'+side],
                           f'({weight})*({rad:.8f})+c*({fan:.5f})',axis)
        b=arm.pose.bones['eye.'+side]
        b.rotation_mode='XYZ'
        driver(b,'rotation_euler',arm,['GazeX'],'a*0.18',2)
        driver(b,'rotation_euler',arm,['GazeY'],'a*0.14',0)
    mapping={}
    for key,label in zip(['aa','ih','ou','ee','oh'],'AIUEO'):
        mapping[key]=([label,'Jaw'],'min(1,a+b*.68)' if key=='aa' else 'a')
    mapping.update({'blink':(['Blink'],'a'),'blink_L':(['WinkL'],'a'),'blink_R':(['WinkR'],'a'),
                    'blinkLeft':(['WinkL'],'a'),'blinkRight':(['WinkR'],'a'),
                    'happy':(['Happy','Smile'],'min(1,a+.42*b)'), 'sad':(['Sad'],'a'),
                    'surprised':(['Surprise'],'a'), 'relaxed':(['Shy'],'a*.55'),
                    'browInnerUp':(['Brows'],'a'), 'cheekPuff':(['Blush'],'a*.34')})
    for p,label in [('happy','Happy'),('sad','Sad'),('surprised','Surprise'),('relaxed','Shy')]:
        for suffix in [p+'_mouth',p+'_eye','brow_'+p]:
            mapping[suffix]=([label],'a')
    mapping['happy_mouth']=(['Happy','Smile','Shy'],'min(1,a+b+.3*c)')
    mapping['brow_surprised']=(['Surprise','Brows'],'min(1,a+b)')
    for obj in meshes:
        if not obj.data.shape_keys: continue
        blocks=obj.data.shape_keys.key_blocks
        for k in blocks:
            key=k.name.removeprefix('EA_').removeprefix('VRM_')
            if key in mapping:
                props,expr=mapping[key]
                driver(k,'value',arm,props,expr)
        if obj.name=='Head':
            for axis in 'XY':
                for sign in [-1,1]:
                    k=obj.shape_key_add(name='Gaze'+axis+('Plus' if sign==1 else 'Minus'),from_mix=False)
                    cx,cz,cy=EYES[index]
                    for v in k.data:
                        x,y,z=v.co
                        r=((abs(x)-cx)/.024)**2+((z-cz)/.015)**2
                        weight=smooth((1.25-r)/.85)*smooth((cy+.022-y)/.016)
                        v.co[0 if axis=='X' else 2]+=sign*.003*weight
                    driver(k,'value',arm,['Gaze'+axis],f'max(0,a*{sign})')
            k=obj.shape_key_add(name='Cheek',from_mix=False)
            for v in k.data:
                x,y,z=v.co
                weight=math.exp(-((abs(x)-.048)/.025)**2-((z-EYES[index][1]+.034)/.016)**2)
                v.co.y-=.002*weight
            driver(k,'value',arm,['Blush','Shy'],'min(1,a+b)')
    arm.show_in_front=True
    arm.data.display_type='STICK'
    for label,test in [('Face',lambda b:b.name.startswith('eye')),('Secondary',lambda b:b.name.startswith(('Spring','Breast','ThighSoft','SleeveSoft'))),
                       ('Fingers',lambda b:b.name.split('_')[0] in DIGITS)]:
        collection=arm.data.collections.new(label)
        for b in arm.data.bones:
            if test(b): collection.assign(b)

def close_jaw(head,report):
    # The underside of Vesper's chin has a second, serrated opening in
    # front of the neck socket. Keep the socket and every facial morph.
    mesh=head.data
    bm=bmesh.new()
    bm.from_mesh(mesh)
    rim=[e for e in bm.edges if e.is_boundary and
         all(v.co.z<1.265 and v.co.y<-.195 for v in e.verts)]
    vertices={v for e in rim for v in e.verts}
    assert len(rim)==len(vertices)==34
    uv=bm.loops.layers.uv.active
    atlas={v:[l[uv].uv.copy() for l in v.link_loops] for v in vertices}
    centre=[v for v in vertices if abs(v.co.x)<.0005]
    face,=bmesh.ops.holes_fill(bm,edges=rim,sides=0)['faces']
    # The centreline is a UV seam. Complete each island with its own
    # boundary coordinates so the patch never samples across the atlas.
    other,_=bmesh.utils.face_split(face,*centre)
    tris=bmesh.ops.triangulate(bm,faces=[face,other])['faces']
    for f in tris:
        f.smooth=True
        pick=max if f.calc_center_median().x>0 else min
        for loop in f.loops:
            loop[uv].uv=pick(atlas[loop.vert],key=lambda p:p.x)
    assert len(tris)==32 and all(f.normal.z<0 for f in tris)
    report['restoredJawTriangles']=len(tris)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def collar_fit(body,report):
    # Let the high cowl sit below the bob without flattening the curved cut.
    m=body.data
    trim={i for p in m.polygons if m.materials[p.material_index].name.endswith('_Accessories')
          for i in p.vertices}
    fitted=0
    for i in trim:
        v=m.vertices[i]
        # Both layers of the shoulder fold need the same moving frame.
        # A depth cutoff here makes one side turn inside out on arm lift.
        v.co.z-=.019*smooth((v.co.z-1.199)/.065)
        x,y,z=v.co
        side='.L' if x>=0 else '.R'
        shoulder=smooth((abs(x)-.078)/.074)*smooth((-.073-y)/.064)
        write_weights(body,v,{'upperChest':1-shoulder,'upper_arm'+side:shoulder})
    # Tuck the top loop into the underside of the jaw. Isolate the whole
    # neck from gaze and turn its open edge with the head.
    for v in m.vertices:
        x,y,z=v.co
        if v.index in trim or z<=1.246 or abs(x)>.038:continue
        t=smooth((z-1.246)/.035)
        # The mouth cavity drops behind the chin on the wide vowel.
        # Keep the high rear loop, but stop below the cavity in front.
        v.co.z+=.016*t*(1-smooth((-y-.172)/.026))
        v.co.y+=.014*t*smooth((-y-.162)/.04)
        v.co.x*=1-.12*t
        write_weights(body,v,{'neck':1-t,'head':t})
        fitted+=1
    report['neckFitVertices']=fitted
    m.update()


def fit_mantle(arm):
    # Follow the folded shoulder seam above the puff sleeve. The original
    # front chain ran through the elbow, and the tail tips ended in the cape.
    bpy.context.view_layer.objects.active=arm
    bpy.ops.object.mode_set(mode='EDIT')
    bones=arm.data.edit_bones
    for side,sign in [('L',1),('R',-1)]:
        for key,points in [
            ('Chest_Ribbon',[(45,-186,1264),(37,-240,1227)]),
            ('Shoulder_Front',[(234,-108,1362),(305,-90,1347)]),
            ('Shoulder_Back',[(236,28,1362),(310,20,1340)]),
            ('Hair_Long',[(150,19,1528),(164,82,1441),(185,153,1354),(190,183,1267),(182,192,1180)]),
            ('Hair_Side',[(86,-94,1480),(80,-159,1400),(94,-201,1318)])]:
            chain='Spring_'+key+'_'+side+'_'
            for j,(x,y,z) in enumerate(points):
                bones[chain+f'{j+1:02d}'].tail=Vector((sign*x,y,z))*.001
            tip=bones[chain+'End']
            tip.tail=tip.head+(tip.head-tip.parent.head).normalized()*.009
    bpy.ops.object.mode_set(mode='OBJECT')

def seam_weights(obj):
    # Keep split normals and UVs. Reconcile skinning only at coincident
    # points on the same moving mesh, never between clothing and the body.
    splits={}
    for v in obj.data.vertices:
        splits.setdefault(tuple(round(x,6) for x in v.co),[]).append(v)
    changed=0
    for seam in splits.values():
        if len(seam)<2: continue
        sets=[{obj.vertex_groups[g.group].name:g.weight for g in v.groups} for v in seam]
        if all(w==sets[0] for w in sets): continue
        merged={key:sum(w.get(key,0) for w in sets)/len(sets) for key in set().union(*sets)}
        for v in seam: write_weights(obj,v,merged)
        changed+=len(seam)
    return changed

def bind_coordinates(obj,report):
    # UV1 and UV2 store the rest point in metres. Unlike object coordinates it
    # remains attached during skinning. All three avatars share this convention.
    m=obj.data
    while len(m.uv_layers)>1: m.uv_layers.remove(m.uv_layers[-1])
    xy=m.uv_layers.new(name='BindXZ',do_init=False)
    depth=m.uv_layers.new(name='BindDepth',do_init=False)
    co=np.empty(len(m.vertices)*3,np.float32)
    m.vertices.foreach_get('co',co)
    ids=np.empty(len(m.loops),np.int32)
    m.loops.foreach_get('vertex_index',ids)
    xyz=co.reshape(-1,3)[ids]
    xy.data.foreach_set('uv',np.ascontiguousarray(xyz[:,[0,2]]).ravel())
    data=xyz[:,[1,0]].copy()
    if 'hair' in obj.name.lower():
        import hair
        field=hair.trace(m,report)
        data[:,1]=field[ids,2]
        # FBX carries a second copy for mirrored islands and minified tips.
        strand=m.uv_layers.new(name='StrandXY',do_init=False)
        strand.data.foreach_set('uv',np.ascontiguousarray(field[ids,:2]).ravel())
        hair.shifts[obj.name]=field[:,3]
    m.uv_layers['BindDepth'].data.foreach_set('uv',np.ascontiguousarray(data).ravel())
    m.uv_layers.active_index=0
    m.uv_layers[0].active_render=True

def run(index,arm,meshes,work,report):
    body=next(o for o in meshes if o.name=='Body')
    head=next(o for o in meshes if o.name=='Head')
    hand_fit(body,arm,report)
    if index==0:
        close_jaw(head,report)
        collar_fit(body,report)
    if index==2:
        iris(head)
        fit_mantle(arm)
    for o in meshes:
        if 'Eyelashes' in o.name: reduce_lash(o)
        sculpt(index,o)
    import deform
    deform.fit(index,arm,body,report,write_weights,seam_weights)
    for o in meshes:
        if o.name.startswith('Spring_') or o.name=='Hair':
            report.setdefault('reconciledSplits',{})[o.name]=seam_weights(o)
        bind_coordinates(o,report)
        for v in o.data.vertices:
            pairs={o.vertex_groups[g.group].name:g.weight for g in v.groups
                   if o.vertex_groups[g.group].name in arm.data.bones and g.weight>.0001}
            if len(pairs)!=len(v.groups) or len(pairs)>4 or abs(sum(pairs.values())-1)>1e-6:
                write_weights(o,v,pairs)
    controls(arm,meshes,index)
    import contours
    contours.correctives(body,arm,report)
    if index==2:contours.ribbon_clearance(meshes,body)
    # Blender 5 creates new shape blocks at one. Export a neutral rest state.
    for obj in meshes:
        if obj.data.shape_keys:
            for shape in obj.data.shape_keys.key_blocks:
                shape.value=0.
    arm['Wind']=14.
    here=Path(__file__).resolve().parent
    arm['ModelIndex']=index
    bpy.data.texts.load(str(here/'springs.py'))
    bpy.data.texts.load(str(here/'compliance.py'))
    bpy.data.texts.load(str(here.parent/'Unity/Assets/Meridian/Resources/Contacts.json'))
    bpy.context.view_layer.update()
