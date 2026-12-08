#!/usr/bin/env python3
"""Build only the FF9DepthVR runtime against pinned official Memoria dependencies.

The installer bootstraps the complete official release, then applies a hash-locked
IPS delta. This tool never redistributes raw game/runtime DLLs.
"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import re

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--checkout', type=Path, required=True)
p.add_argument('--official-managed', type=Path, required=True)
p.add_argument('--game-managed', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
root, official, game, out = (x.resolve() for x in (a.checkout, a.official_managed, a.game_managed, a.output))
revision = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
if revision != '8886a2339de5c2c489ed5f1bcf90efdcad92c8f5': raise ValueError('Release build requires pinned Canary Memoria')
base = official / 'Assembly-CSharp.dll'
if hashlib.sha256(base.read_bytes()).hexdigest() != '7f1cdd1d2e2958a1c4c31c710550bdecf0387de05047a59cd827b32eb5a4be79':
    raise ValueError('Incorrect official Memoria base')
repo = Path(__file__).resolve().parents[1]
renderer = root / 'Assembly-CSharp/Memoria/FF9DepthVR/FF9DepthVRFieldRenderer.cs'
if renderer.read_bytes() != (repo / 'memoria-patch-source/FF9DepthVRFieldRenderer.cs').read_bytes():
    raise ValueError('Prepared renderer differs from repository source')
if out == game or game in out.parents: raise ValueError('Output must be outside game Managed directory')
out.mkdir(parents=True, exist_ok=True)
info = (root / 'Assembly-CSharp/Properties/AssemblyInfo.cs').read_text(encoding='utf-8-sig')
assert 'AssemblyVersion("1.1.*")' in info
(out / 'AssemblyInfo.cs').write_text(info.replace('AssemblyVersion("1.1.*")', 'AssemblyVersion("1.1.9836.21304")'))
ns = {'m':'http://schemas.microsoft.com/developer/msbuild/2003'}
project = root / 'Assembly-CSharp/Assembly-CSharp.csproj'; tree=ET.parse(project)
references = [game / n for n in ('mscorlib.dll','System.dll','System.Core.dll','UnityEngine.dll','Assembly-CSharp-firstpass.dll')]
references += [official / n for n in ('Memoria.Prime.dll','UnityEngine.UI.dll','XInputDotNetPure.dll','Newtonsoft.Json.dll','System.Runtime.Serialization.dll')]
arguments = ['-nologo','-target:library','-nostdlib+','-unsafe+','-langversion:latest','-optimize+','-deterministic+',
             '-define:TRACE','-nowarn:0169,0414,0649,0618,0108,8632',f'-out:"{out / "Assembly-CSharp.dll"}"']
arguments += [f'-r:"{path}"' for path in references]
for node in tree.findall('.//m:Compile',ns):
    relative=node.attrib['Include'].replace('\\','/')
    path=out/'AssemblyInfo.cs' if relative=='Properties/AssemblyInfo.cs' else project.parent/relative
    arguments.append(f'"{path}"')
for node in tree.findall('.//m:EmbeddedResource',ns):
    relative=node.attrib['Include']; path=project.parent/relative.replace('\\','/')
    arguments.append(f'-resource:"{path}",Assembly-CSharp.'+relative.replace('\\','.'))
rsp=out/'release.rsp'; rsp.write_text('\n'.join(arguments))
sdk=subprocess.check_output(['dotnet','--list-sdks'],text=True).splitlines()[-1]
m=re.fullmatch(r'(\S+) \[(.+)\]',sdk); compiler=Path(m[2])/m[1]/'Roslyn/bincore/csc.dll'
subprocess.run(['dotnet',str(compiler),'@'+str(rsp)],check=True)
print('Built against official Canary dependencies:',out/'Assembly-CSharp.dll')
