"""Web gallery from the Blender Workbench, Unity editor and Windows player captures."""
from pathlib import Path
import subprocess


root=Path(__file__).resolve().parents[1]
work=root/'.local-ref/work'
gallery=root/'docs/previews'
gallery.mkdir(parents=True,exist_ok=True)
names=['Vesper','Aurelia','Rowan']
def ff(*cmd):
    subprocess.run(['ffmpeg','-v','error','-y',*map(str,cmd)],check=True)
def sheet(key,inputs,columns,width,quality=91):
    assert len(inputs)%columns==0
    args=[];filters=[];labels=[]
    for i,src in enumerate(inputs):
        path=work/(src if src.endswith('.jpg') else src+'.png')
        if not path.is_file():raise FileNotFoundError(path)
        args+=['-i',path]
        filters.append(f'[{i}:v]scale={width}:-2:flags=lanczos,setsar=1,format=yuv444p[a{i}]')
        labels.append(f'[a{i}]')
    if len(inputs)>1:
        filters.append(''.join(labels)+f'xstack=inputs={len(inputs)}:grid={columns}x{len(inputs)//columns}[out]')
    else:filters.append('[a0]null[out]')
    dst=gallery/(key+'.webp')
    ff(*args,'-filter_complex',';'.join(filters),'-map','[out]','-frames:v','1','-c:v','libwebp','-quality',quality,dst)
    print(dst.name,dst.stat().st_size)
def group(key,shots,width):
    sheet(key,[n+'/'+shot for shot in shots for n in names],3,width)
def cast(n):
    sheet(n.lower()+'-orbit',[n+'/orbital'],1,1920,93)
    states='Neutral A I U E O Blink Wink Smile Happy Sad Shy Surprised Gaze'.split()
    sheet(n.lower()+'-face',[n+'/ex'+s for s in states],7,280)
    dst=gallery/(n.lower()+'-motion.webp')
    for width,quality in [(624,77),(544,70),(480,62)]:
        ff('-framerate','15','-i',work/n/'sequence/%03d.png','-frames:v','48',
           '-vf',f'scale={width}:-2:flags=lanczos','-c:v','libwebp_anim','-loop','0','-quality',quality,dst)
        if dst.stat().st_size<1_800_000:break
    print(dst.name,dst.stat().st_size)
def strip(key):
    args=[]
    for n in names:
        args.extend(['-framerate','16','-i',work/n/key/'%03d.png'])
    dst=gallery/(key+'.webp')
    for w,q in [(1056,78),(936,71),(840,64)]:
        ff(*args,'-frames:v','32','-filter_complex',f'[0:v][1:v][2:v]hstack=inputs=3,scale={w}:-2:flags=lanczos',
           '-c:v','libwebp_anim','-loop','0','-quality',q,dst)
        if dst.stat().st_size<1_800_000:break
    print(dst.name,dst.stat().st_size)
def pressure(engine):
    args=[]
    blender=engine=='blender'
    for n in names:
        frames=work/n/'touch/%03d.png' if blender else work/'playback'/n/'touch-%03d.jpg'
        args+=['-framerate','30','-i',frames]
    dst=gallery/(('blender-thigh' if blender else 'thigh-touch')+'-softq.webp')
    for w,q in [(458,88),(412,85),(380,82),(342,78),(300,75)]:
        crop='' if blender else 'crop=992:1080,'
        layers=[f'[{i}:v]{crop}scale={w}:-2:flags=lanczos,setsar=1[c{i}]' for i in range(3)]
        layers.append('[c0][c1][c2]hstack=inputs=3,format=yuv420p')
        ff(*args,'-frames:v','72','-filter_complex',';'.join(layers),
           '-c:v','libwebp_anim','-loop','0','-quality',q,dst)
        if dst.stat().st_size<1_850_000:break
    print(dst.name,dst.stat().st_size)


def response(engine):
    args=[]
    blender=engine=='blender'
    for n in names:
        frames=work/n/'response/%03d.png' if blender else work/'playback'/n/'settle-%03d.jpg'
        args+=['-framerate','30','-i',frames]
    dst=gallery/(engine+'-response.webp')
    for w,q in [(350,76),(310,71),(278,64),(244,59),(218,54)]:
        crop='' if blender else 'crop=1032:1080,'
        graph=[f'[{i}:v]{crop}scale={w}:-2:flags=lanczos,setsar=1[c{i}]' for i in range(3)]
        graph.append('[c0][c1][c2]hstack=inputs=3,format=yuv420p')
        ff(*args,'-frames:v','96','-filter_complex',';'.join(graph),
           '-c:v','libwebp_anim','-loop','0','-quality',q,dst)
        if dst.stat().st_size<1_800_000:break
    print(dst.name,dst.stat().st_size)

for name in names:cast(name)
pressure('blender')
if all((work/'playback'/n/'touch-071.jpg').exists() for n in names):
    pressure('player')
response('blender')
if all((work/'playback'/n/'settle-095.jpg').exists() for n in names):
    response('player')
for key in ['fire','weather']:strip(key)
sheet('light-controls',[name+'/'+shot for name in names for shot in ('keyOnly','plusRim','plusFill','plusFog')],4,440)
group('fitting',['quarter','side','back'],460)
group('portraits',['beauty'],640)
group('full-length',['full'],640)
group('outfit-comparison',['source','sourceFit'],562)
group('model-comparison',['face','comparison'],540)
group('blender-rigs',['rig'],612)
group('fabric',['fabric','rearMotion'],580)
group('flow',['strand','strandLit'],525)
if all((work/'playback'/n/'047.jpg').exists() for n in names):
    sheet('player',[f'playback/{n}/{shot}.jpg' for shot in ['003','022','040'] for n in names],3,596)
group('materials',['detailEyes','detailHair','detailGem'],620)
ff('-i',gallery/'materials.webp','-i',gallery/'fabric.webp','-filter_complex',
   '[1:v]scale=1860:-2[cloth];[0:v][cloth]vstack=inputs=2','-q:v','2',work/'materialcheck.jpg')
group('lighting',['skyStudio','skyRain','skySky','skySunset'],582)
group('hands',['handOpen','handPoint','handFist','handReach','handLoose'],438)
group('palms',['palmPoint','palmFist','palmReach','contact','palmLoose'],450)
group('deformation',['crouch','crouchFront','crouchSide'],498)
group('flexion',['flex','lift'],546)
group('arm-detail',['arms','balance'],586)
group('motion',['sequence/000','sequence/016','sequence/032'],510)
sheet('maps',['Vesper/bakes/Hair_WorldNormal_AO','Aurelia/bakes/Face_Position_Curvature',
              'Rowan/bakes/Outfit_BentNormal_Thickness','Vesper/bakes/Upper_Body_Normal_Opacity',
              '../../Unity/Assets/Local/Rowan/Hair_DataFlow','../../Unity/Assets/Local/Aurelia/Face_DataSDF'],3,437)
for file in gallery.iterdir():
    if file.stat().st_size>1_900_000: raise ValueError(file)
