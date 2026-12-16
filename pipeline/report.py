"""Collect compact, measured evidence. Deliberately omit machine paths and user data."""
import csv
import json
import math
from pathlib import Path
import re
import subprocess

root=Path(__file__).resolve().parents[1]
work=root/'.local-ref/work'
out=root/'docs/verification'
out.mkdir(exist_ok=True,parents=True)

def rows(path):
    with path.open() as stream:
        return {row[next(iter(row))]:row for row in csv.DictReader(stream)}
def load(path):
    return json.loads(path.read_text())
def parity(a,b):
    cmd=['ffmpeg','-v','error','-i',str(a),'-i',str(b),'-filter_complex','ssim=stats_file=-','-f','null','-']
    stats=subprocess.check_output(cmd,text=True)
    return float(re.search(r'All:([\d.]+)',stats).group(1))

unity=rows(work/'unity.csv')
runtime=rows(work/'playback/player.csv')
results=[]
comparison=[]
contactRows=[]
for name in ('Vesper','Aurelia','Rowan'):
    folder=work/name
    detail=load(folder/'audit.json')
    detail['blenderMotion']=load(folder/'motion.json')
    detail['blenderSettle']=load(folder/'settle.json')
    detail['vertexGroups']=load(folder/'sides.json')
    assert detail['originalMeshesOnly']
    assert {m['mesh'] for m in detail['before']['meshes']}=={m['mesh'] for m in detail['after']['meshes']}
    regions=['Breast','ThighSoft','Glute']+(['SleeveSoft'] if name=='Rowan' else [])
    helpers=regions+['BreastTip','Elbow','ForeRoll1','ForeRoll2','ForeRoll3']
    expected={key+side for key in helpers for side in ('.L','.R')}
    assert detail['dualQuaternionBody'] and set(detail['helperVertices'])==expected
    assert min(detail['helperVertices'].values())>0
    assert detail['after']['bones']==detail['before']['bones']+len(expected)
    assert int(unity[name]['softRegions'])==len(regions)*2
    if name=='Vesper':
        assert detail['restoredJawTriangles']==32 and detail['neckFitVertices']>0
    for side in ('.L','.R'):
        # Clavicles have their own frame. The three limb frames should
        # agree on dorsal direction in the bind pose.
        axes=[detail['armRig'][key+side]['dorsalAxis'] for key in ('upper_arm','lower_arm','hand')]
        assert all(math.dist(axis,[0,0,1])<.25 for axis in axes),(name,side,axes)
    assert 0<float(unity[name]['wristDegrees'])<=42.01
    assert 0<float(unity[name]['forearmRollDegrees'])<=105.01
    assert 0<float(unity[name]['elbowDegrees'])<125
    assert len(detail['strandFields'])>0
    assert float(unity[name]['maxResidualMM'])<.01
    assert float(runtime[name]['maxResidualMM'])<.01
    assert int(unity[name]['capsules'])==int(runtime[name]['capsules'])==detail['blenderMotion']['contacts']['capsules']
    detail['unity']=unity[name]
    detail['playback']=runtime[name]
    detail['editorPlayerSSIM']=parity(folder/'parity.png',work/'playback'/(name+'.png'))
    assert detail['editorPlayerSSIM']>.98, 'Inspect divergent editor/player captures'
    assert int(unity[name]['triangles'])==detail['after']['triangles']
    assert unity[name]['valid']==unity[name]['human']=='True'
    player=work/'playback'/name
    shots=['EyesStudio','GemStudio','HairStudio','FullStudio','FabricStudio',
           'BeautyStudio','BeautySky','BeautyRain','BeautySunset']
    for shot in shots+[f'{i:03d}' for i in range(48)]:
        assert (player/(shot+'.jpg')).stat().st_size>10_000
    for i in range(96):
        assert (player/f'settle-{i:03d}.jpg').stat().st_size>10_000
        assert (folder/f'response/{i:03d}.png').stat().st_size>10_000
    for label in ('motion','settle','poses'):
        detail['player'+label.title()]=load(player/(label+'-surfaces.json'))
    for i in range(72):
        assert (player/f'touch-{i:03d}.jpg').stat().st_size>10_000
        assert (folder/f'touch/{i:03d}.png').stat().st_size>10_000
    detail['blenderTouch']=load(folder/'touch.json')
    detail['playerTouch']=load(player/'touch-surfaces.json')
    replay=detail['blenderTouch']['replay']
    assert replay['frames']==72 and max(replay['peakErrorMM'],replay['gapErrorMM'])<.02,(name,replay)
    assert len(replay['flexion'])==(6 if name=='Rowan' else 4) and min(replay['flexion'].values())>.9
    for engine in ('blender','player'):
        take=detail[engine+'Touch']
        assert take['frames']==len(take['samples'])==72 and take['pressed']>=24
        assert take['trianglePairs']==0 and take['maxPressGapMM']<1
        assert take['thumbMountPeak']<=take['thumbMountBind']
        assert 8<take['peakMM']<19 and 1<take['lipMM']<6 and .99<take['recoveryRatio']<1.01
        assert take['releaseCrestMM']>.4 and take['endMM']<.02
        assert not any(r['movingFaces'] for r in take['surfaces'].values()),(name,take['surfaces'])
        contactRows.append([name,engine]+[take[k] for k in ('frames','pressed','peakMM','lipMM',
            'releaseCrestMM','maxPressGapMM','trianglePairs','endMM')])
    # Only publish the aggregate checks. Keep the solver traces in the local takes.
    a,b=[detail[engine+'Touch'].pop('samples') for engine in ('blender','player')]
    difference=max(abs(x[1]-y[1]) for x,y in zip(a,b))
    assert difference<.25,(name,difference)
    detail['contactMaxDepthDifferenceMM']=round(difference,5)
    detail['playerReach']=load(player/'grip.json')
    assert not any(r['overlappingTrianglePairs'] for r in detail['playerReach'].values())
    assert min(r['nearestVertexMM'] for r in detail['playerReach'].values())<3
    for key,frames in [('blenderMotion',91),('blenderSettle',96),('playerMotion',48),('playerSettle',96),('playerPoses',10),('playerTouch',72)]:
        take=detail[key]
        assert take['frames']==frames
        table=take['surfaces']
        assert table and not any(r['movingFaces'] for r in table.values()),(name,table)
        if key!='blenderSettle':
            assert len(take['sections'])==6
            for section,r in take['sections'].items():
                assert .93<r['minRatio']<=r['maxRatio']<1.08,(name,key,section,r)
                if key!='playerPoses':assert r['maxStep']<.01
    assert detail['playerPoses']['armCorePairs']==[0]*10
    for key,count in [('blenderMotion',3),('playerPoses',11)]:
        hands=detail[key]['fingers']
        assert len(hands)==count
        for state,rowsForPose in hands.items():
            for side in 'LR':
                row=rowsForPose[side]
                assert row['digitPairs']==row['palmPairs']==0,(name,key,state,side,row)
                assert row['thumbBasePairs']<=hands['bind'][side]['thumbBasePairs'],(name,key,state,side,row)
    assert min(detail['blenderSettle']['tipLagMM'].values())>.1
    for key in ('blenderSettle','playerSettle'):
        assert detail[key]['chestLayers']['peakNewPatchContacts']==0,(name,key,detail[key]['chestLayers'])
    reference=load(folder/'samples.json')
    with (player/'settle.csv').open() as stream:
        playerSamples=list(csv.DictReader(stream))
    for part in regions:
        for suffix in ('.L','.R'):
            k=part+suffix
            b=detail['blenderSettle']['response'][k]
            u=detail['playerSettle']['response'][k]
            for r in (b,u):
                assert r['peakMM']>.1 and r['endMM']<.03 and r['peakStrain']<.03,(name,k,r)
                assert r['minVerticalMM']<0<r['maxVerticalMM']
            rms=u['forwardVerticalRmsMM']
            assert rms<(.4 if part=='SleeveSoft' else .2),(name,k,rms)
            tracks=[[r[k][:3] for r in reference],
                    [[float(r[d]) for d in 'xyz'] for r in playerSamples if r['part']==k]]
            for r,track in zip((b,u),tracks):
                assert len(track)==96
                # First sample following the last excursion above 0.1 mm.
                last=max(i for i,v in enumerate(track) if math.hypot(*v)>=.1)
                hold=[v[2] for i,v in enumerate(track) if (i+1)/30>1.94]
                r['settledAtSeconds']=round((last+2)/30,4)
                r['reboundRangeMM']=[round(min(hold),4),round(max(hold),4)]
                assert last<94 and r['settledAtSeconds']<2.8
                if part=='Breast':assert min(hold)<0<max(hold)
            comparison.append([name,k,b['peakMM'],u['peakMM'],b['endMM'],u['endMM'],rms,
                               b['settledAtSeconds'],u['settledAtSeconds']])
    detail['playerCaptures']={'stills':shots,'orbitFrames':48,'settleFrames':96,'touchFrames':72}
    assert len(list((folder/'sequence').glob('???.png')))==48
    for mesh in detail['after']['meshes']:
        assert not (mesh['unweighted'] or mesh['nonUnit'] or mesh['invalidUV'] or mesh['outOfRangeUV'])
        assert mesh['maxInfluences']<=4
        assert mesh['tinyTriangles']==detail.get('openedByMorph',{}).get(mesh['mesh'],0)
    (out/(name+'.json')).write_text(json.dumps(detail,indent=2)+'\n')
    p=runtime[name]
    results.append([name,detail['before']['triangles'],int(unity[name]['triangles']),detail['after']['bones'],
                    unity[name]['simulatedLinks'],p['fps'],p['p50ms'],p['p95ms'],detail['editorPlayerSSIM']])
with (out/'summary.csv').open('w',newline='') as stream:
    writer=csv.writer(stream,lineterminator='\n')
    writer.writerow(['Character','Source triangles','Final triangles','Bones','Spring links','Player FPS','Median ms','95th percentile ms','Editor/player SSIM'])
    writer.writerows(results)
with (out/'response.csv').open('w',newline='') as stream:
    writer=csv.writer(stream,lineterminator='\n')
    writer.writerow(['Character','Region','Blender peak mm','Player peak mm','Blender final mm','Player final mm','Forward and vertical RMS difference mm','Blender settled at s','Player settled at s'])
    writer.writerows(comparison)
with (out/'contact.csv').open('w',newline='') as stream:
    writer=csv.writer(stream,lineterminator='\n')
    writer.writerow(['Character','Engine','Frames','Loaded frames','Peak mm','Lip mm','Return crest mm',
                     'Largest loaded gap mm','Hand-thigh triangle pairs','Final mm'])
    writer.writerows(contactRows)
for row in results:print(*row)
