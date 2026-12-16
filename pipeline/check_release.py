"""Inspect the Git index or committed tree without reading any ignored model files."""
import csv
import io
import json
from pathlib import PurePosixPath as Path
import re
import struct
import subprocess
import sys

def git(*args):
    return subprocess.check_output(['git', *args])

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def frames(webp,expected):
    require(webp[:4]==b'RIFF' and webp[8:12]==b'WEBP', 'Invalid WebP')
    require(struct.unpack_from('<I',webp,4)[0]==len(webp)-8, 'Truncated WebP')
    offset,count=12,0
    durations=[]
    repeat=None
    while offset<len(webp):
        require(offset+8<=len(webp),'Incomplete WebP chunk')
        tag,size=struct.unpack_from('<4sI',webp,offset)
        start=offset+8
        require(start+size<=len(webp),'Truncated WebP chunk')
        if tag==b'ANIM':
            require(size==6,'Missing animation header')
            repeat=struct.unpack_from('<H',webp,start+4)[0]
        if tag==b'ANMF':
            require(size>16,'Missing frame payload')
            durations.append(int.from_bytes(webp[start+12:start+15],'little'))
        count+=tag in (b'ANMF',b'VP8 ',b'VP8L')
        offset+=8+size+size%2
    require(offset==len(webp),'Corrupt WebP')
    if expected>1:
        fps={32:16,48:15,72:30,96:30}[expected]
        require(len(durations)==expected and repeat==0,'Incomplete animation or missing loop')
        require(all(abs(ms*fps-1000)<fps for ms in durations),'Unexpected frame duration')
        require(abs(sum(durations)-1000*expected/fps)<=1,'Incorrect animation duration')
    return count

require(git('branch','--show-current').strip()==b'dev/anime-showcase','Unexpected branch')
tree='HEAD' if '--head' in sys.argv else git('write-tree').decode().strip()
records=git('ls-tree','-rlz',tree).decode().strip('\0').split('\0')
files={}
for record in records:
    meta,name=record.split('\t',1)
    mode,kind,oid,size=meta.split()
    require(mode in ('100644','100755') and kind=='blob',name)
    p=Path(name)
    require(name.startswith(('Unity/Assets/','Unity/Packages/','Unity/ProjectSettings/','pipeline/','docs/'))
            or name in ('.gitignore','.gitattributes','README.md'),name)
    require(not {'.local-ref','Local','Library','Temp','Build','local-assets','.github','Logs','UserSettings'}.intersection(p.parts),name)
    image=name.startswith('docs/previews/')
    require(int(size)<(1_900_000 if image else 1_500_000),name)
    if image:
        require(p.suffix=='.webp',name)
    else:
        require(p.suffix.lower() in ('.md','.cs','.hlsl','.shader','.asset','.unity','.meta','.mat','.prefab',
            '.txt','.csv','.json','.ps1','.py') or name in ('.gitattributes','.gitignore'),name)
    require(not name.endswith(('/ornaments.py','/wardrobe.webp')),name)
    files[name]=(oid,int(size))

def read(name):
    return git('cat-file','blob',files[name][0])

def rows(name):
    return list(csv.DictReader(io.StringIO(read('docs/verification/'+name).decode())))

for doc in ('README.md','docs/PIPELINE.md'):
    md=read(doc).decode()
    for link in re.findall(r'\]\(([^)]+)\)',md):
        if link.startswith(('https://','#')):continue
        path=(Path(doc).parent/link.split('#')[0]).as_posix()
        if path.startswith('docs/../'):path=path[8:]
        require(path in files or any(s.startswith(path.rstrip('/')+'/') for s in files),link)
gallery={p for p in files if p.startswith('docs/previews/')}
required={'thigh-touch-softq','blender-thigh-softq','flexion','deformation','hands','palms',
          'player-response','blender-response','arm-detail','flow','rowan-orbit'}
require(all('docs/previews/'+key+'.webp' in gallery for key in required),'Incomplete character gallery')
embedded=set(re.findall(r'!\[[^]]*\]\((docs/previews/[^)]+)\)',read('README.md').decode()))
require(embedded==gallery and len(gallery)>=20, f'Unlinked or missing previews: {embedded^gallery}')
for name in sorted(gallery):
    expected=72 if name.endswith("-softq.webp") else 96 if name.endswith('-response.webp') else 48 if name.endswith('-motion.webp') else 32 if Path(name).stem in ('fire','weather') else 1
    require(frames(read(name),expected)==expected,name)
    print(f'{files[name][1]:8,d} B   {expected:2d} frames   {name}')

reloads=rows('reload.csv')
summary=rows('summary.csv')
names=['Vesper','Aurelia','Rowan']
for table in (reloads,summary):
    require([r['Character'] for r in table]==names,'Missing measurement')
motion=rows('response.csv')
require(len(motion)==20,'Expected one record for each driven region')
contacts=rows('contact.csv')
require(len(contacts)==6,'Missing hand contact measurements')
for cold,run in zip(reloads,summary):
    name=run['Character']
    data=json.loads(read(f'docs/verification/{name}.json'))
    require(float(cold['Editor to cold import SSIM'])>.98 and float(run['Editor/player SSIM'])>.98,name)
    regions=8 if name=='Rowan' else 6
    require(data['originalMeshesOnly'] and data['after']['bones']==data['before']['bones']+regions+10,name)
    require(data['dualQuaternionBody'] and len(data['helperVertices'])==regions+10 and min(data['helperVertices'].values())>0,name)
    require(int(data['unity']['softRegions'])==regions and float(data['unity']['wristDegrees'])<=42.01,name)
    require(float(data['unity']['forearmRollDegrees'])<=105.01 and float(data['unity']['elbowDegrees'])<125,name)
    require({m['mesh'] for m in data['before']['meshes']}=={m['mesh'] for m in data['after']['meshes']},name)
    require(data['strandFields'] and max(data['basisDeltaMM'].values())<=.01,name)
    require(data['playerCaptures']['orbitFrames']==48 and len(data['playerCaptures']['stills'])==9,name)
    require(data['closedAtlasSplits']>0 and len(data['flexionTargets'])==4,name)
    if name=='Vesper':
        require(data['restoredJawTriangles']==32 and data['neckFitVertices']>0,name)
    for field in data['strandFields'].values():
        require(field['roots']>0 and field['p95EdgeAngle']<=field['beforeTransportP95'],name)
    require(data['contactMaxDepthDifferenceMM']<.25,name)
    replay=data['blenderTouch']['replay']
    require(replay['frames']==72 and max(replay['peakErrorMM'],replay['gapErrorMM'])<.02,name)
    require(len(replay['flexion'])==(6 if name=='Rowan' else 4) and min(replay['flexion'].values())>.9,name)
    for engine in ('blender','player'):
        take=data[engine+'Touch']
        row=next(r for r in contacts if r['Character']==name and r['Engine']==engine)
        require(take['frames']==int(row['Frames'])==72 and take['pressed']==int(row['Loaded frames'])>=24,name)
        require('samples' not in take and int(row['Hand-thigh triangle pairs'])==0,name)
        for column,k in [('Lip mm','lipMM'),('Return crest mm','releaseCrestMM'),
                         ('Largest loaded gap mm','maxPressGapMM'),('Final mm','endMM')]:
            require(float(row[column])==take[k],(name,engine,k))
        require(float(row['Peak mm'])==take['peakMM'] and 8<take['peakMM']<19,name)
        require(take['trianglePairs']==0 and take['maxPressGapMM']<1 and take['thumbMountPeak']<=take['thumbMountBind'],name)
        require(1<take['lipMM']<6 and abs(1-take['recoveryRatio'])<.01,name)
        require(take['releaseCrestMM']>.4 and take['endMM']<.02,name)
        require(not any(r['movingFaces'] for r in take['surfaces'].values()),name)
    grip=data['playerReach']
    require('Body' in grip and all(r['overlappingTrianglePairs']==0 for r in grip.values()),name)
    require(min(r['nearestVertexMM'] for r in grip.values())<3,name)
    require(data['playerPoses']['armCorePairs']==[0]*10 and data['playerCaptures']['settleFrames']==96,name)
    for key,count in [('blenderMotion',91),('blenderSettle',96),('playerMotion',48),('playerSettle',96),('playerPoses',10),('playerTouch',72)]:
        table=data[key]['surfaces']
        require(data[key]['frames']==count and table and all(r['movingFaces']==0 for r in table.values()),name)
        if key!='blenderSettle':
            readings=data[key]['sections']
            require(len(readings)==6 and all(.93<r['minRatio']<=r['maxRatio']<1.08 for r in readings.values()),name)
            if key!='playerPoses':
                require(all(r['maxStep']<.01 for r in readings.values()),(name,key))
    for key,count in [('blenderMotion',3),('playerPoses',11)]:
        hands=data[key]['fingers']
        require(len(hands)==count,name)
        for samples in hands.values():
            for side in 'LR':
                row=samples[side]
                require(row['digitPairs']==row['palmPairs']==0 and row['thumbBasePairs']<=hands['bind'][side]['thumbBasePairs'],name)
    require(min(data['blenderSettle']['tipLagMM'].values())>.1,name)
    for key in ('playerSettle','blenderSettle'):
        require(data[key]['chestLayers']['peakNewPatchContacts']==0,name)
        response=data[key]['response']
        require(len(response)==regions and all(r['peakMM']>.1 and r['endMM']<.03 and r['peakStrain']<.03 for r in response.values()),name)
    recorded={row['Region']:row for row in motion if row['Character']==name}
    require(len(recorded)==regions,name)
    for part,r in data['playerSettle']['response'].items():
        b=data['blenderSettle']['response'][part]
        require(float(recorded[part]['Blender peak mm'])==b['peakMM'] and float(recorded[part]['Player peak mm'])==r['peakMM'],name)
        require(float(recorded[part]['Forward and vertical RMS difference mm'])==r['forwardVerticalRmsMM'],name)
        require(r['forwardVerticalRmsMM']<(.4 if part.startswith('SleeveSoft') else .2),name)
    for record in (data['unity'],data['playback'],data['blenderMotion']['contacts'],data['blenderSettle']['contacts']):
        require(int(record['capsules'])>=15 and float(record['maxResidualMM'])<.01,name)
    for file in (f'pipeline/importers/{name}.fbx.meta',f'Unity/Assets/Showcase/{name}.prefab'):
        require(not re.search(rb'Atelier_|Spring_(Skirt|Cuff)_|\bPrism\b',read(file)),file)
    require(data['unity']['human']==data['unity']['valid']=='True',name)
    require(int(run['Final triangles'])==data['after']['triangles']==int(data['unity']['triangles']),name)
    require(int(run['Spring links'])==data['blenderMotion']['links']==int(data['playback']['springLinks']),name)
    for ext in ('unity','prefab'):
        require(f'Unity/Assets/Showcase/{name}.{ext}' in files,name)
print('Verified',len(files),'files and',len(gallery),'previews.')
print('Largest files:',sorted(((v[1],p) for p,v in files.items()),reverse=True)[:5])
print('Total tree bytes:',sum(n for _,n in files.values()))
