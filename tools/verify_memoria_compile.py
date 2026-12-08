#!/usr/bin/env python3
"""Compile-check a prepared checkout using the owner's FFIX references and Roslyn.

This checks managed code only, not native plugins, the installer, or gameplay.
Outputs stay in a separate local directory. Never copies anything into the game.
Requires Python 3 and a dotnet SDK. Downloads pinned Newtonsoft.Json if omitted.
"""
import argparse
import io
from pathlib import Path
import re
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

NS = {'m': 'http://schemas.microsoft.com/developer/msbuild/2003'}


def compile_check(checkout, managed, output, newtonsoft=None):
    checkout, managed, output = (Path(p).resolve() for p in (checkout, managed, output))
    if output == managed or managed in output.parents:
        raise ValueError('Compile outputs must be outside the game Managed directory.')
    for name in ('mscorlib.dll', 'System.dll', 'System.Core.dll', 'UnityEngine.dll', 'Assembly-CSharp-firstpass.dll'):
        if not (managed / name).is_file():
            raise ValueError(f'Missing game reference: {managed / name}')
    renderer = checkout / 'Assembly-CSharp/Memoria/FF9DepthVR/FF9DepthVRFieldRenderer.cs'
    if not renderer.is_file():
        raise ValueError('First run prepare_memoria_source.py --apply on this checkout.')
    sdks = subprocess.check_output(['dotnet', '--list-sdks'], text=True).splitlines()
    candidates = []
    for line in sdks:
        match = re.fullmatch(r'(\S+) \[(.+)\]', line)
        if match:
            candidates.append(Path(match[2]) / match[1] / 'Roslyn/bincore/csc.dll')
    if not candidates or not candidates[-1].is_file():
        raise ValueError('A dotnet SDK with Roslyn csc.dll is required.')
    compiler = candidates[-1]
    output.mkdir(parents=True, exist_ok=True)
    if newtonsoft:
        json_dll = Path(newtonsoft).resolve()
        if not json_dll.is_file():
            raise ValueError(f'Missing Newtonsoft.Json reference: {json_dll}')
    else:
        json_dll = output / 'Newtonsoft.Json.dll'
        # Always obtain the pinned dependency, avoiding stale DLLs in old output dirs.
        url = 'https://api.nuget.org/v3-flatcontainer/newtonsoft.json/13.0.4/newtonsoft.json.13.0.4.nupkg'
        print('Downloading Newtonsoft.Json 13.0.4 (net20) from NuGet.', flush=True)
        with urllib.request.urlopen(url, timeout=60) as response:
            package = zipfile.ZipFile(io.BytesIO(response.read()))
        json_dll.write_bytes(package.read('lib/net20/Newtonsoft.Json.dll'))
    base = [managed / n for n in ('mscorlib.dll', 'System.dll', 'System.Core.dll', 'UnityEngine.dll')]
    game_extra = [managed / 'Assembly-CSharp-firstpass.dll']
    generated = [output / 'XInputDotNetPure.dll', output / 'UnityEngine.UI.dll']
    projects = [
        ('Memoria.XInputDotNetPure', base),
        ('UnityEngine.UI', base),
        ('Memoria.Prime', base + game_extra + generated),
        ('Assembly-CSharp', base + game_extra + generated + [output / 'Memoria.Prime.dll', json_dll]),
    ]
    for name, references in projects:
        project = checkout / name / (name + '.csproj')
        tree = ET.parse(project)
        assembly = tree.find('.//m:AssemblyName', NS).text
        arguments = ['-nologo', '-target:library', '-nostdlib+', '-unsafe+', '-langversion:latest',
                     '-nowarn:0169,0414,0649,0618,0108,8632', f'-out:"{output / assembly}.dll"']
        arguments += [f'-r:"{p}"' for p in references]
        for node in tree.findall('.//m:Compile', NS):
            path = project.parent / node.attrib['Include'].replace('\\', '/')
            arguments.append(f'"{path}"')
        for node in tree.findall('.//m:EmbeddedResource', NS):
            relative = node.attrib['Include']
            path = project.parent / relative.replace('\\', '/')
            resource_name = assembly + '.' + relative.replace('\\', '.')
            arguments.append(f'-resource:"{path}",{resource_name}')
        response_file = output / (name + '.rsp')
        response_file.write_text('\n'.join(arguments))
        result = subprocess.run(['dotnet', str(compiler), '@' + str(response_file)], capture_output=True, text=True)
        log = output / (name + '.log')
        log.write_text(result.stdout + result.stderr)
        print(f'{name}: {"PASS" if result.returncode == 0 else "FAIL"} ({log})', flush=True)
        if result.returncode:
            print(result.stdout + result.stderr, file=sys.stderr)
            raise ValueError(f'Compile failed: {name}')
    print('Managed compilation passed. These outputs are NOT a complete Memoria installation.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout', type=Path)
    parser.add_argument('--managed', type=Path, required=True, help='Your FFIX x64/FF9_Data/Managed directory')
    parser.add_argument('--output', type=Path, required=True, help='Separate local verification output directory')
    parser.add_argument('--newtonsoft', type=Path, help='Optional existing Newtonsoft.Json 13.0.4 net20 DLL')
    args = parser.parse_args()
    try:
        compile_check(args.checkout, args.managed, args.output, args.newtonsoft)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
