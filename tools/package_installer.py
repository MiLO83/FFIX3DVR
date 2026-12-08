#!/usr/bin/env python3
"""Build the pinned Canary installer with all depth assets.

FMV visual approval is deliberately recorded as pending. Native decoder return
codes and correct frame timing alone are not sufficient to approve these assets.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]
VERSION='0.3.0-preview.1'
def sha(p):
    with Path(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--dataset',type=Path,required=True)
p.add_argument('--official',type=Path,required=True)
p.add_argument('--patcher',type=Path,required=True)
p.add_argument('--runtime',type=Path,required=True)
p.add_argument('--vanilla',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--fmv-dir',type=Path,help='Optional timeline-corrected FMV directory')
a=p.parse_args(); stage=a.output.resolve(); stage.mkdir(parents=True,exist_ok=False)
base=a.official/'x64/FF9_Data/Managed/Assembly-CSharp.dll'
if sha(base)!='7f1cdd1d2e2958a1c4c31c710550bdecf0387de05047a59cd827b32eb5a4be79': raise ValueError('Wrong Memoria base')
if sha(a.patcher)!='6c7390d732479851631479c824856dd1d93f5637b0f4aa8482741ea64e551e26': raise ValueError('Wrong official patcher')
subprocess.run(['node',str(ROOT/'tools/create_runtime_ips_patch.mjs'),'--base',str(base.resolve()),'--target',str(a.runtime.resolve()),'--out',str(stage),'--patch-name','runtime.ips','--version',VERSION],check=True)
(stage/'patches.json').unlink()
for name in ('Install-FFIX3DVR.ps1','Install-FFIX3DVR.cmd','MEMORIA-LICENSE.txt'):
    shutil.copyfile(ROOT/'installer'/name,stage/name)
(stage/'Memoria').mkdir()
shutil.copyfile(a.patcher,stage/'Memoria/Memoria.Patcher.exe')
shutil.copyfile(ROOT/'installer/MEMORIA-THIRD-PARTY-NOTICES.md',stage/'Memoria/THIRD-PARTY-NOTICES.md')
mod=stage/'FF9DepthVR'; data=mod/'StreamingAssets/Data/FF9DepthVR'; data.mkdir(parents=True)
manifest=json.loads((ROOT/'artifacts/memoria-mod/FF9DepthVR/StreamingAssets/Data/FF9DepthVR/manifest.json').read_text(encoding='utf-8-sig'))
manifest.pop('sourceIndex',None)
for scene in manifest['scenes']:
    scene.pop('colorCorrection',None)
    for name in ('depth.png','cameras.json','walkmesh.json'):
        src=a.dataset/'field/scenes'/scene['id']/name
        if not src.is_file(): raise ValueError(f'Missing field asset: {src}')
        dest=data/'scenes'/scene['id']/name; dest.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(src,dest)
    if not (data/'scenes'/scene['id']/'depth.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n'): raise ValueError('Invalid field PNG')
(data/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
streams=sorted((a.fmv_dir or a.dataset/'fmv').glob('*/*_depth.bytes'))
if len(manifest['scenes'])!=674 or len(streams)!=60: raise ValueError('Incomplete depth dataset')
for stream in streams:
    if not stream.read_bytes()[:4]==b'OggS': raise ValueError(f'Placeholder or invalid depth stream: {stream}')
    dest=data/'fmv-depth'/stream.parent.name; dest.mkdir(parents=True)
    shutil.copyfile(stream,dest/stream.name)
    spec=json.loads((stream.parent/'spec.json').read_text(encoding='utf-8-sig'))
    spec['sourceMovie']=stream.parent.name+'.bytes'
    (dest/'spec.json').write_text(json.dumps(spec,indent=2)+'\n')
(mod/'ModDescription.xml').write_text(f'''<Mod>
<Name>FF9 Depth VR</Name><Version>{VERSION}</Version><Author>MiLO83 + Cody</Author>
<InstallationPath>FF9DepthVR</InstallationPath><Category>Graphics</Category>
<Description>Experimental field depth renderer; native movies duplicated into both SBS eyes. FMV depth assets are included but inactive.</Description>
</Mod>\n''')
(mod/'ModFileList.txt').write_text('\n'.join(p.relative_to(mod/'StreamingAssets').as_posix() for p in sorted((mod/'StreamingAssets').rglob('*')) if p.is_file())+'\n')
requirements=[]
for file in sorted((a.official/'x64/FF9_Data/Managed').glob('*.dll')):
    if file.name!='Assembly-CSharp.dll': requirements.append({'path':file.relative_to(a.official).as_posix(),'sha256':sha(file)})
shutil.copytree(ROOT/'memoria-patch-source',stage/'source')
shutil.copyfile(ROOT/'docs/fmv-validation-2026-12-08.json',stage/'FMV-VALIDATION.json')
status='EXPERIMENTAL PRE-RELEASE: field 3D with native movies in both SBS eyes. FMV depth assets are bundled but inactive; their decode artifacts remain under investigation. In-game validation remains pending.'
(stage/'README.txt').write_text(f'''FFIX3DVR {VERSION}\n\n{status}\n\nIncludes 674 field depth maps, 674 camera files, 674 walkmeshes and 60 FMV depth streams. No original game color assets or raw game DLLs are included.\n\nClose FFIX and its launcher. Extract this entire archive and run Install-FFIX3DVR.cmd. For a custom location: Install-FFIX3DVR.cmd -GamePath "C:\\your\\FINAL FANTASY IX". Use -WhatIf to verify without installation. A recognized stock or official v2026.11.09 installation bootstraps the bundled official Memoria Canary (2026-12-06, 8886a23); an already-installed matching Canary is reused. No bootstrap download is required. The installer and runtime require supported Steam game executable/Steam library hashes; Memoria and mod assets are allowed. This integrity check is not proof of ownership. Other versions are rejected.\n\nThe installer backs up the existing runtime, config, and mod folder; enables FF9DepthVR; and disables automatic Memoria version checks. Disable FF9DepthVR in the mod manager and restart for stock rendering. Official Memoria remains installed. Backups are in .ff9depthvr-backups under the game directory.\n\nF9 cycles view mode. This is experimental; compilation and installer tests do not establish gameplay correctness. Movies retain their native color playback, duplicated into both eyes without depth displacement.\n''')
meta={'version':VERSION,'releaseStatus':'experimental-native-fmv','statusNote':status,'fieldCount':674,'fmvCount':60,'memoriaVersion':'Canary 2026-12-06 (8886a23)', 'memoriaCommit':'8886a2339de5c2c489ed5f1bcf90efdcad92c8f5', 'bundledPatcher':'Memoria/Memoria.Patcher.exe', 'bootstrapHashes':['a21dd0f7516fc318fb820d5e3eb61a53a29379cdf8c90d4a0a3c9332a2fb46aa'], 'fmvDepthEnabled':False, 'nativeMovieStereo':'identical full frame in both eyes',
      'patcherUrl':'https://github.com/Albeoris/Memoria/releases/download/canary/Memoria.Patcher.exe',
      'patcherSha256':sha(a.patcher),'baseSha256':sha(base),'vanillaSha256':sha(a.vanilla),'targetSha256':sha(a.runtime),'targetLength':a.runtime.stat().st_size,'requirements':requirements,'gameBinaries':json.loads((ROOT/'installer/supported-game-binaries.json').read_text())['files'],
      'files':[{'path':f.relative_to(stage).as_posix(),'sha256':sha(f),'size':f.stat().st_size} for f in sorted(stage.rglob('*')) if f.is_file()]}
(stage/'package.json').write_text(json.dumps(meta,indent=2)+'\n')
archive=Path(str(stage)+'.zip')
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for f in sorted(stage.rglob('*')):
        if f.is_file():z.write(f,f.relative_to(stage))
archive.with_suffix('.zip.sha256').write_text(sha(archive)+'  '+archive.name+'\n')
print('Created installer:',archive)
