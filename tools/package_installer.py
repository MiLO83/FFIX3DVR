#!/usr/bin/env python3
"""Build a local installer candidate with all depth assets; never publish it.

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
if sha(base)!='a21dd0f7516fc318fb820d5e3eb61a53a29379cdf8c90d4a0a3c9332a2fb46aa': raise ValueError('Wrong Memoria base')
if sha(a.patcher)!='2c8ca404c9ccb517e50bb2a8852aa2dea780755b4399143b3ab9ac61a2704f2b': raise ValueError('Wrong official patcher')
subprocess.run(['node',str(ROOT/'tools/create_runtime_ips_patch.mjs'),'--base',str(base.resolve()),'--target',str(a.runtime.resolve()),'--out',str(stage),'--patch-name','runtime.ips','--version',VERSION],check=True)
(stage/'patches.json').unlink()
for name in ('Install-FFIX3DVR.ps1','Install-FFIX3DVR.cmd','MEMORIA-LICENSE.txt'):
    shutil.copyfile(ROOT/'installer'/name,stage/name)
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
<Description>Experimental field depth renderer. FMV depth visual validation is pending.</Description>
</Mod>\n''')
(mod/'ModFileList.txt').write_text('\n'.join(p.relative_to(mod/'StreamingAssets').as_posix() for p in sorted((mod/'StreamingAssets').rglob('*')) if p.is_file())+'\n')
requirements=[]
for file in sorted((a.official/'x64/FF9_Data/Managed').glob('*.dll')):
    if file.name!='Assembly-CSharp.dll': requirements.append({'path':file.relative_to(a.official).as_posix(),'sha256':sha(file)})
shutil.copytree(ROOT/'memoria-patch-source',stage/'source')
shutil.copyfile(ROOT/'docs/fmv-validation-2026-12-08.json',stage/'FMV-VALIDATION.json')
status='UNRELEASED CANDIDATE: FMV depth failed visual review. Gameplay testing remains pending.'
(stage/'README.txt').write_text(f'''FFIX3DVR {VERSION}\n\n{status}\n\nIncludes 674 field depth maps, 674 camera files, 674 walkmeshes and 60 FMV depth streams. No original game color assets or raw game DLLs are included.\n\nClose FFIX and its launcher. Extract this entire archive and run Install-FFIX3DVR.cmd. For a custom location: Install-FFIX3DVR.cmd -GamePath "C:\\your\\FINAL FANTASY IX". Use -WhatIf to verify without installation. A recognized stock installation bootstraps the pinned official Memoria v2026.11.09 download (~92 MB); an already-installed matching Memoria is reused. Other versions are rejected.\n\nThe installer backs up the existing runtime, config, and mod folder; enables FF9DepthVR; and disables automatic Memoria version checks. Disable FF9DepthVR in the mod manager and restart for stock rendering. Official Memoria remains installed. Backups are in .ff9depthvr-backups under the game directory.\n\nF9 cycles view mode. This is experimental; compilation and installer tests do not establish gameplay correctness. Do not distribute this candidate as a verified runtime release.\n''')
meta={'version':VERSION,'releaseStatus':'blocked-fmv-visual-review','statusNote':status,'fieldCount':674,'fmvCount':60,'memoriaVersion':'v2026.11.09',
      'patcherUrl':'https://github.com/Albeoris/Memoria/releases/download/v2026.11.09/Memoria.Patcher.exe',
      'patcherSha256':sha(a.patcher),'baseSha256':sha(base),'vanillaSha256':sha(a.vanilla),'targetSha256':sha(a.runtime),'targetLength':a.runtime.stat().st_size,'requirements':requirements,
      'files':[{'path':f.relative_to(stage).as_posix(),'sha256':sha(f),'size':f.stat().st_size} for f in sorted(stage.rglob('*')) if f.is_file()]}
(stage/'package.json').write_text(json.dumps(meta,indent=2)+'\n')
archive=Path(str(stage)+'.zip')
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for f in sorted(stage.rglob('*')):
        if f.is_file():z.write(f,f.relative_to(stage))
archive.with_suffix('.zip.sha256').write_text(sha(archive)+'  '+archive.name+'\n')
print('Created local candidate:',archive)
