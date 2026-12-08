#!/usr/bin/env python3
"""Execute the actual renderer activation gate with controlled configuration/assets.

Requires dotnet SDK 10. Stubs only Memoria config, manifest IO and logging; the
activation code is extracted unchanged from the renderer. No Unity/game needed.
"""
from pathlib import Path
import subprocess
import tempfile

source = (Path(__file__).resolve().parents[1] / 'memoria-patch-source/FF9DepthVRFieldRenderer.cs').read_text()
start = source.index('        private static Boolean? _enabled;')
end = source.index('        private static Boolean VerifySupportedGameBinaries()', start)
gate = source[start:end]
harness = r'''
using System;
using System.Collections.Generic;
static class Configuration { public static class Mod { public static string[] FolderNames; } }
static class Log { public static void Message(string message) {} }
static class ActivationTest {
    static Dictionary<string, int> ScenesByMapName = new Dictionary<string, int>();
    static int manifestReads;
    static int scenario;
    static bool binariesValid = true;
    static bool VerifySupportedGameBinaries() { return binariesValid; }
    static void EnsureManifestLoaded() {
        manifestReads++;
        if (scenario == 2) { ScenesByMapName["partial"] = 1; throw new Exception("bad manifest"); }
        if (scenario == 1) ScenesByMapName["scene"] = 1;
    }
    // The production gate is inserted here, without rewriting its logic.
__GATE__
    static void Check(string label, string[] folders, int assets, bool expected, int reads) {
        _enabled = null; ScenesByMapName.Clear(); manifestReads = 0; scenario = assets;
        Configuration.Mod.FolderNames = folders;
        if (IsEnabled != expected || manifestReads != reads) throw new Exception(label);
        if (IsEnabled != expected || manifestReads != reads) throw new Exception(label + " cache");
        if (assets == 2 && ScenesByMapName.Count != 0) throw new Exception("partial manifest retained");
        Console.WriteLine("PASS: " + label);
    }
    public static void Main() {
        Check("disabled, even with leftover assets", new string[0], 1, false, 0);
        Check("other mods do not activate VR", new[] { "MoguriFiles", "Other/FF9DepthVR" }, 1, false, 0);
        Check("enabled with missing pack", new[] { "FF9DepthVR" }, 0, false, 1);
        Check("enabled with malformed pack", new[] { "FF9DepthVR" }, 2, false, 1);
        Check("enabled with valid pack", new[] { "MoguriFiles", "FF9DepthVR" }, 1, true, 1);
        Check("case and trailing separator", new[] { "ff9depthvr\\" }, 1, true, 1);
        binariesValid = false;
        Check("modified game binaries disable mod", new[] { "FF9DepthVR" }, 1, false, 0);
        binariesValid = true;
        Check("supported game permits Memoria mod", new[] { "FF9DepthVR" }, 1, true, 1);
        Configuration.Mod.FolderNames = new string[0];
        if (!IsEnabled) throw new Exception("activation changed without restart");
        Console.WriteLine("PASS: activation remains fixed until restart");
    }
}
'''.replace('__GATE__', gate)
with tempfile.TemporaryDirectory(prefix='ffix3dvr-activation-') as directory:
    root = Path(directory)
    (root / 'Activation.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework></PropertyGroup></Project>')
    (root / 'Program.cs').write_text(harness)
    subprocess.run(['dotnet', 'run', '--project', str(root / 'Activation.csproj'), '--verbosity', 'quiet'], check=True)
