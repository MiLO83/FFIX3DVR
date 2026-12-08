#!/usr/bin/env python3
"""Exercise the real PowerShell installer in disposable Windows game fixtures.

Run under WSL. Uses real official/runtime binaries but a tiny asset fixture; full
asset counts and hashes are checked by package_installer.py separately.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--candidate',type=Path,required=True)
p.add_argument('--official',type=Path,required=True)
p.add_argument('--game',type=Path,required=True)
p.add_argument('--patcher',type=Path,required=True)
a=p.parse_args()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def win(p):return subprocess.check_output(['wslpath','-w',str(Path(p).resolve())],text=True).strip()
def psquote(s):return "'"+s.replace("'","''")+"'"
parent=Path('/mnt/c/Users/rxcam/AppData/Local/Temp')
with tempfile.TemporaryDirectory(prefix='FFIX3DVR-installer-test-',dir=parent) as temp:
    root=Path(temp); package=root/'package'; package.mkdir(); game=root/'game'
    meta=json.loads((a.candidate/'package.json').read_text())
    (package/'Memoria').mkdir()
    shutil.copyfile(a.patcher,package/'Memoria/Memoria.Patcher.exe')
    for name in ('Install-FFIX3DVR.ps1','runtime.ips'):shutil.copyfile(a.candidate/name,package/name)
    asset=package/'FF9DepthVR/StreamingAssets/Data/FF9DepthVR/manifest.json'; asset.parent.mkdir(parents=True)
    asset.write_text('{"scenes":[]}')
    meta.update(fieldCount=0,fmvCount=0,files=[{'path':f.relative_to(package).as_posix(),'sha256':sha(f)} for f in package.rglob('*') if f.is_file()])
    (package/'package.json').write_text(json.dumps(meta))
    shutil.copytree(a.official,game)
    for entry in meta['gameBinaries']:
        dest=game/entry['path'];dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(a.game/entry['path'],dest)
    managed=game/'x64/FF9_Data/Managed'
    for f in (a.game/'x64/FF9_Data/Managed').glob('*.dll'):
        if not (managed/f.name).exists():shutil.copyfile(f,managed/f.name)
    dll=managed/'Assembly-CSharp.dll'; memoria=game/'Memoria.ini'; settings=game/'Settings.ini'
    memoria.write_text('[Mod]\nFolderNames = "OtherMod"\nPriorities = "OtherMod"\n[Custom]\nKeep = yes\n')
    settings.write_text('[Memoria]\nCheckUpdates = True\n[Settings]\nKeep = yes\n')
    oldmod=game/'FF9DepthVR';oldmod.mkdir();(oldmod/'old.txt').write_text('original mod')
    def run(extra=(),expected=0,wrapper=None):
        command=['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass']
        if wrapper:command+=['-Command',wrapper]
        else:command+=['-File',win(package/'Install-FFIX3DVR.ps1'),'-GamePath',win(game),*extra]
        result=subprocess.run(command,capture_output=True,text=True,timeout=300)
        if (result.returncode==0)!=(expected==0):
            raise AssertionError(result.stdout+'\n'+result.stderr)
        return result
    original=(sha(dll),memoria.read_bytes(),settings.read_bytes())
    for entry in meta['gameBinaries']:
        binary=game/entry['path'];original_binary=binary.read_bytes();binary.write_bytes(b'altered Steam/game binary')
        run(expected=1);assert original==(sha(dll),memoria.read_bytes(),settings.read_bytes())
        binary.write_bytes(original_binary)
    binary=game/meta['gameBinaries'][0]['path'];saved=binary.read_bytes();binary.unlink();run(expected=1);binary.write_bytes(saved)
    print('PASS: modified or missing game/Steam binaries rejected before writes; Memoria remains supported',flush=True)
    run(['-WhatIf']);assert original==(sha(dll),memoria.read_bytes(),settings.read_bytes())
    assert not list(game.glob('.ff9depthvr-stage-*')) and not (game/'.ff9depthvr-backups').exists()
    print('PASS: WhatIf performs no writes',flush=True)
    # Force a failure after runtime/config writes, then verify all rollback paths.
    wrapper='''function Copy-Item { param([string]$LiteralPath,[string]$Destination,[switch]$Recurse,[switch]$Force)
if ($LiteralPath -like '*stage-*Settings.ini') { throw 'injected test failure' }
Microsoft.PowerShell.Management\\Copy-Item @PSBoundParameters
}
& SCRIPT -GamePath GAME
'''.replace('SCRIPT',psquote(win(package/'Install-FFIX3DVR.ps1'))).replace('GAME',psquote(win(game)))
    run(expected=1,wrapper=wrapper)
    assert original==(sha(dll),memoria.read_bytes(),settings.read_bytes())
    assert (oldmod/'old.txt').read_text()=='original mod'
    print('PASS: injected commit failure restores runtime, configuration and prior mod',flush=True)
    run();assert sha(dll)==meta['targetSha256']
    assert 'FolderNames = "FF9DepthVR", "OtherMod"' in memoria.read_text()
    assert 'CheckUpdates = False' in settings.read_text() and 'Keep = yes' in settings.read_text()
    assert (game/'FF9DepthVR/StreamingAssets/Data/FF9DepthVR/manifest.json').exists()
    print('PASS: install enables mod, preserves other mods/settings, disables update checks',flush=True)
    run();assert memoria.read_text().count('"FF9DepthVR"')==2
    print('PASS: repeat install does not duplicate enabled mod entries',flush=True)
    before=(sha(dll),memoria.read_bytes(),settings.read_bytes())
    asset.write_text('tampered');run(expected=1)
    assert before==(sha(dll),memoria.read_bytes(),settings.read_bytes());asset.write_text('{"scenes":[]}')
    print('PASS: corrupt payload rejected without changing game',flush=True)
    dll.write_bytes(b'unknown version');run(expected=1);assert dll.read_bytes()==b'unknown version'
    print('PASS: unknown runtime rejected',flush=True)
    # Separate stock fixture: exercise official bootstrap, not only preinstalled Memoria.
    game=root/'stock';managed=game/'x64/FF9_Data/Managed';managed.mkdir(parents=True)
    shutil.copytree(a.game/'x64/FF9_Data/Managed',managed,dirs_exist_ok=True)
    for entry in meta['gameBinaries']:
        dest=game/entry['path'];dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(a.game/entry['path'],dest)
    shutil.copyfile(a.game/'FF9_Launcher.exe',game/'FF9_Launcher.exe')
    (game/'StreamingAssets').mkdir(); dll=managed/'Assembly-CSharp.dll'
    local_patcher=root/'Memoria.Patcher.exe'
    shutil.copyfile(a.patcher,local_patcher)
    run()
    assert sha(dll)==meta['targetSha256']
    assert 'CheckUpdates = False' in (game/'Settings.ini').read_text(encoding='utf-8-sig')
    assert 'FF9DepthVR' in (game/'Memoria.ini').read_text(encoding='utf-8-sig')
    print('PASS: stock fixture bootstraps bundled pinned official Canary and installs active mod',flush=True)
print('All Windows installer integration checks passed. No real game installation was changed.')
