"""Retain references from tracked scene YAML to locally regenerated models and textures."""
import argparse
import json
import re
from pathlib import Path

HERE=Path(__file__).resolve().parent
local=HERE.parent/'Unity/Assets/Local'
registry=HERE/'local-guids.json'
parser=argparse.ArgumentParser()
parser.add_argument('--record',action='store_true',help='Maintainer only. Record GUIDs for updated YAML.')
args=parser.parse_args()
if args.record:
    guids={}
    for meta in sorted(local.rglob('*.meta')):
        target=meta.with_suffix('')
        if not target.is_file():continue
        guid=re.search(r'^guid: ([0-9a-f]{32})$',meta.read_text(),re.M).group(1)
        guids[target.relative_to(local).as_posix()]=guid
        if target.suffix == '.fbx':
            (HERE / 'importers' / meta.name).write_text(meta.read_text(), newline='\n')
    if len(guids)!=len(set(guids.values())) or len(guids)<30:
        raise ValueError('Incomplete or duplicated local GUID set')
    registry.write_text(json.dumps(guids,indent=2)+'\n')
else:
    for name,guid in json.loads(registry.read_text()).items():
        target=local/name
        if not target.is_file():
            raise FileNotFoundError(f'Generate both baseline and refined assets first: {name}')
        meta=target.with_name(target.name+'.meta')
        if not meta.exists():
            # A GUID-only .meta uses legacy defaults in Unity 6, including
            # cube texture shape and a different FBX node ID algorithm.
            if target.suffix == '.fbx':
                kind = target.name
            else:
                kind = 'Data' if '_Data' in target.name else 'Paint'
            settings = (HERE / 'importers' / (kind+'.meta')).read_text()
            settings = settings.replace('guid: GUID', 'guid: '+guid)
            if f'guid: {guid}' not in settings.splitlines():
                raise ValueError(f'Unexpected model GUID for {target.name}')
            meta.write_text(settings, newline='\n')
        elif f'guid: {guid}' not in meta.read_text().splitlines():
            raise RuntimeError(f'Close Unity and resolve the local metadata conflict at {meta}')
        elif target.suffix=='.fbx':
            # Upgrading an existing checkout can retain Unity's old generated
            # skeleton even after the FBX is replaced. Refresh the skeleton
            # block alone, keeping all other local importer settings intact.
            text=meta.read_text()
            if not target.stem.endswith('Source') and ('    - name: Glute.L' not in text or
                    re.search(r'(?m)^    - name: (Atelier_|Spring_(Skirt|Cuff)_|Prism$)',text)):
                template=(HERE/'importers'/meta.name).read_text()
                block=re.compile(r'^    skeleton:.*?(?=^    armTwist:)',re.M|re.S)
                replacement=block.search(template)
                if not replacement or not block.search(text):
                    raise RuntimeError(f'Cannot refresh skeleton for {target.name}')
                meta.write_text(block.sub(lambda _:replacement.group(),text),newline='\n')
