"""Check side-specific human influences in rest space, independently from normalization."""
from pathlib import Path
import json
import bpy

work=Path(__file__).resolve().parents[1]/'.local-ref/work'
for name in ['Vesper','Aurelia','Rowan']:
    folder=work/name
    bpy.ops.wm.open_mainfile(filepath=str(folder/(name+'.blend')),load_ui=False)
    body=bpy.data.objects['Body']
    rig=bpy.data.objects['Armature']
    bad_side=[];bad_digit=[]
    finger_counts={b.name:0 for b in rig.data.bones if b.name.split('_')[0] in ('thumb','index','middle','ring','little')}
    for v in body.data.vertices:
        if abs(v.co.x)<.03:continue
        digit=set()
        for w in v.groups:
            if w.weight<.001:continue
            key=body.vertex_groups[w.group].name
            if key.endswith(('.L','.R')) and not key.startswith('Spring'):
                if (v.co.x>0)!=(key[-1]=='L'):bad_side.append((v.index,key,w.weight))
            if key in finger_counts:
                digit.add(key.split('_')[0])
                finger_counts[key]+=1
        if len(digit)>1:bad_digit.append(v.index)
    print(name,'opposite',len(bad_side),'digit crossings',len(bad_digit),bad_side[:4])
    assert len(finger_counts)==30 and min(finger_counts.values())>0
    assert not bad_side and not bad_digit
    data={'oppositeSide':len(bad_side),'multiDigit':len(bad_digit),'fingerVertices':finger_counts}
    (folder/'sides.json').write_text(json.dumps(data,indent=2))
