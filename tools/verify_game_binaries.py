#!/usr/bin/env python3
"""Run production binary verification against a Steam fixture and altered copies."""
import argparse,json,subprocess,tempfile,shutil
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--game',type=Path,required=True);a=p.parse_args()
repo=Path(__file__).resolve().parents[1]
source=(repo/'memoria-patch-source/FF9DepthVRFieldRenderer.cs').read_text()
start=source.index('        private static Boolean VerifySupportedGameBinaries()');end=source.index('        public static Vector2 RemapSbsPointerPosition',start)
code='''using System;using System.IO;using System.Security.Cryptography;
static class Application {public static string dataPath;}
static class Log {public static void Message(string m){}}
class Test {
'''+source[start:end]+'''
static void Main(string[] args){
 Application.dataPath=Path.Combine(args[0],"x64/FF9_Data");
 if(!VerifySupportedGameBinaries())throw new Exception("supported Steam fixture rejected");
 foreach(var file in Directory.GetFiles(args[0],"*",SearchOption.AllDirectories)){
 var bytes=File.ReadAllBytes(file);File.WriteAllText(file,"altered");
 if(VerifySupportedGameBinaries())throw new Exception("altered binary accepted: "+file);
 File.Delete(file);if(VerifySupportedGameBinaries())throw new Exception("missing binary accepted");
 File.WriteAllBytes(file,bytes);
 }
 if(!VerifySupportedGameBinaries())throw new Exception("restored fixture rejected");
 Console.WriteLine("PASS: production runtime accepts supported binaries; rejects each modified or missing binary");
}}
'''
with tempfile.TemporaryDirectory(prefix='ffix-integrity-') as tmp:
    root=Path(tmp);game=root/'game'
    for entry in json.loads((repo/'installer/supported-game-binaries.json').read_text())['files']:
        assert entry['sha256'] in code and entry['path'] in code
        dest=game/entry['path'];dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(a.game/entry['path'],dest)
    (root/'Test.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework></PropertyGroup></Project>')
    (root/'Program.cs').write_text(code)
    subprocess.run(['dotnet','run','--project',str(root/'Test.csproj'),'--verbosity','quiet','--',str(game)],check=True)
