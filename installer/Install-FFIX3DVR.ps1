param(
    [string]$GamePath,
    [string]$MemoriaPatcher,
    [switch]$WhatIf
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2

function Get-Hash([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Get-IniValue([string]$Text, [string]$Section, [string]$Key) {
    $inside = $false
    foreach ($line in ($Text -split '\r?\n')) {
        if ($line -match '^\s*\[([^]]+)\]') { $inside = $Matches[1] -ieq $Section }
        elseif ($inside -and $line -match ('^\s*' + [regex]::Escape($Key) + '\s*=\s*(.*)$')) { return ($Matches[1] -split ';',2)[0].Trim() }
    }
    return ''
}
function Set-IniValue([string]$Text, [string]$Section, [string]$Key, [string]$Value) {
    $lines = [Collections.Generic.List[string]]::new()
    $inside = $false; $foundSection = $false; $written = $false
    foreach ($line in ($Text -split '\r?\n')) {
        if ($line -match '^\s*\[([^]]+)\]') {
            if ($inside -and -not $written) { $lines.Add("$Key = $Value"); $written = $true }
            $inside = $Matches[1] -ieq $Section
            if ($inside) { $foundSection = $true }
        }
        if ($inside -and $line -match ('^\s*' + [regex]::Escape($Key) + '\s*=')) {
            if (-not $written) { $lines.Add("$Key = $Value"); $written = $true }
        } else { $lines.Add($line) }
    }
    if (-not $foundSection) { $lines.Add("[$Section]") }
    if (-not $written) { $lines.Add("$Key = $Value") }
    return ($lines -join "`r`n")
}
function Enable-ModList([string]$Value) {
    $names = @([regex]::Matches($Value, '"[^"]*"|[^,]+') | ForEach-Object { $_.Value.Trim().Trim('"') } | Where-Object { $_ -and $_ -ine 'FF9DepthVR' })
    return ((@('FF9DepthVR') + $names | ForEach-Object { '"' + $_ + '"' }) -join ', ')
}
function Write-Utf8([string]$Path, [string]$Text) { [IO.File]::WriteAllText($Path, $Text, [Text.UTF8Encoding]::new($false)) }
function Resolve-Game {
    if ($GamePath) { return (Resolve-Path -LiteralPath $GamePath).Path }
    $candidates = @((Get-Location).Path)
    foreach ($key in @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 377840', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 377840')) {
        $entry = Get-ItemProperty -LiteralPath $key -ErrorAction SilentlyContinue
        if ($entry -and $entry.InstallLocation) { $candidates += $entry.InstallLocation }
    }
    $candidates += (Join-Path ${env:ProgramFiles(x86)} 'Steam\steamapps\common\FINAL FANTASY IX')
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath (Join-Path $candidate 'x64\FF9_Data\Managed\Assembly-CSharp.dll'))) { return $candidate }
    }
    throw 'Could not find FFIX. Run Install-FFIX3DVR.ps1 -GamePath "your FINAL FANTASY IX folder".'
}

$package = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'package.json') -Raw | ConvertFrom-Json
$game = Resolve-Game
foreach ($binary in $package.gameBinaries) {
    $path = Join-Path $game $binary.path
    if (-not (Test-Path -LiteralPath $path) -or (Get-Hash $path) -ne $binary.sha256) {
        throw "Unsupported or modified game binary: $($binary.path). Verify game files through Steam, then reinstall. Memoria/mod assets are allowed. No files changed."
    }
}
$dll = Join-Path $game 'x64\FF9_Data\Managed\Assembly-CSharp.dll'
if (-not (Test-Path -LiteralPath $dll)) { throw "Missing game assembly: $dll" }
$currentHash = Get-Hash $dll
$bootstrap = ($currentHash -eq $package.vanillaSha256) -or ($package.bootstrapHashes -contains $currentHash)
if (-not $bootstrap -and $currentHash -ne $package.baseSha256 -and $currentHash -ne $package.targetSha256) {
    throw "Unsupported Assembly-CSharp.dll ($currentHash). Install Memoria $($package.memoriaVersion) first. No files changed."
}
foreach ($process in @(Get-Process -Name 'FF9','FF9_Launcher' -ErrorAction SilentlyContinue)) {
    if ($process.Path -and $process.Path.StartsWith($game, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Close FFIX and its launcher before installing.'
    }
}
Write-Host "Verifying complete package ($($package.fieldCount) fields, $($package.fmvCount) FMV depth streams)..."
foreach ($entry in $package.files) {
    $relative = [string]$entry.path
    if ([IO.Path]::IsPathRooted($relative) -or $relative -match '(^|[/\\])\.\.([/\\]|$)') { throw 'Unsafe package path.' }
    $path = Join-Path $PSScriptRoot $relative
    if (-not (Test-Path -LiteralPath $path) -or (Get-Hash $path) -ne $entry.sha256) { throw "Missing or damaged package file: $relative" }
}
if ($WhatIf) {
    Write-Host "Verified. Would install to: $game"
    if ($bootstrap) { Write-Host "Would install bundled pinned Memoria $($package.memoriaVersion)." }
    Write-Host 'Would back up runtime/config/mod, install the depth pack, enable FF9DepthVR, and disable automatic Memoria update checks.'
    return
}

if ($bootstrap) {
    if (-not $MemoriaPatcher) {
        $cache = Join-Path $env:TEMP 'FFIX3DVR-downloads'
        New-Item -ItemType Directory -Force -Path $cache | Out-Null
        $MemoriaPatcher = Join-Path $cache ('Memoria-' + $package.patcherSha256.Substring(0,16) + '.exe')
        if (-not (Test-Path -LiteralPath $MemoriaPatcher) -or (Get-Hash $MemoriaPatcher) -ne $package.patcherSha256) {
            $bundled = Join-Path $PSScriptRoot $package.bundledPatcher
            if (-not (Test-Path -LiteralPath $bundled) -or (Get-Hash $bundled) -ne $package.patcherSha256) { throw 'Bundled Memoria patcher missing or damaged.' }
            # Execute from Windows-local cache even when the archive is on a WSL/network path.
            Copy-Item -LiteralPath $bundled -Destination $MemoriaPatcher -Force
        }
    }
    if ((Get-Hash $MemoriaPatcher) -ne $package.patcherSha256) { throw 'Incorrect Memoria installer version/hash.' }
    Write-Host "Installing official Memoria $($package.memoriaVersion)..."
    # The upstream -update two-argument mode runs synchronously without launching
    # the game or waiting for console input. Verify files; upstream exit code alone
    # is not a reliable success signal.
    $launcher = Join-Path $game 'FF9_Launcher.exe'
    $p = Start-Process -FilePath $MemoriaPatcher -ArgumentList @('-update', ('"' + $launcher + '"')) -Wait -PassThru
    if ((Get-Hash $dll) -ne $package.baseSha256) { throw 'Official Memoria installation did not produce the expected runtime.' }
}
foreach ($requirement in $package.requirements) {
    $path = Join-Path $game $requirement.path
    if (-not (Test-Path -LiteralPath $path) -or (Get-Hash $path) -ne $requirement.sha256) {
        throw "Memoria dependency mismatch: $($requirement.path). Reinstall the pinned official Memoria release."
    }
}

Add-Type -TypeDefinition @'
using System;
using System.IO;
public static class FFIX3DVRPatch {
    public static byte[] Apply(byte[] source, byte[] patch, int length) {
        if (patch.Length < 8 || System.Text.Encoding.ASCII.GetString(patch, 0, 5) != "PATCH") throw new InvalidDataException("Invalid IPS header");
        byte[] result = new byte[length]; Array.Copy(source, result, Math.Min(source.Length, length));
        int cursor = 5; bool ended = false;
        while (cursor + 3 <= patch.Length) {
            int offset = (patch[cursor] << 16) | (patch[cursor+1] << 8) | patch[cursor+2]; cursor += 3;
            if (offset == 0x454f46) { ended = true; break; }
            if (cursor + 2 > patch.Length) throw new InvalidDataException("Truncated IPS size");
            int size = (patch[cursor] << 8) | patch[cursor+1]; cursor += 2;
            if (size == 0) {
                if (cursor + 3 > patch.Length) throw new InvalidDataException("Truncated IPS run");
                size = (patch[cursor] << 8) | patch[cursor+1]; byte value = patch[cursor+2]; cursor += 3;
                if (size == 0 || offset > length - size) throw new InvalidDataException("IPS run out of bounds");
                for (int i=0; i<size; i++) result[offset+i] = value;
            } else {
                if (cursor > patch.Length - size || offset > length - size) throw new InvalidDataException("IPS data out of bounds");
                Array.Copy(patch, cursor, result, offset, size); cursor += size;
            }
        }
        if (!ended || cursor != patch.Length) throw new InvalidDataException("Invalid IPS end marker");
        return result;
    }
}
'@
$identifier = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [Guid]::NewGuid().ToString('N').Substring(0,8)
$stage = Join-Path $game ('.ff9depthvr-stage-' + $identifier)
$backup = Join-Path $game ('.ff9depthvr-backups\' + $identifier)
$mod = Join-Path $game 'FF9DepthVR'
$memoria = Join-Path $game 'Memoria.ini'; $settings = Join-Path $game 'Settings.ini'
New-Item -ItemType Directory -Path $stage | Out-Null
$installedMod = $false; $backedUp = $false; $movedOldMod = $false
try {
    Write-Host 'Staging complete depth pack...'
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'FF9DepthVR') -Destination (Join-Path $stage 'FF9DepthVR') -Recurse
    $bytes = [IO.File]::ReadAllBytes($dll)
    if ((Get-Hash $dll) -ne $package.targetSha256) {
        $bytes = [FFIX3DVRPatch]::Apply($bytes, [IO.File]::ReadAllBytes((Join-Path $PSScriptRoot 'runtime.ips')), [int]$package.targetLength)
    }
    $stagedDll = Join-Path $stage 'Assembly-CSharp.dll'
    [IO.File]::WriteAllBytes($stagedDll, $bytes)
    if ((Get-Hash $stagedDll) -ne $package.targetSha256) { throw 'Patched runtime hash mismatch.' }
    $ini = [IO.File]::ReadAllText($memoria)
    foreach ($key in @('FolderNames','Priorities')) { $ini = Set-IniValue $ini 'Mod' $key (Enable-ModList (Get-IniValue $ini 'Mod' $key)) }
    Write-Utf8 (Join-Path $stage 'Memoria.ini') $ini
    $settingsText = if (Test-Path -LiteralPath $settings) { [IO.File]::ReadAllText($settings) } else { '' }
    Write-Utf8 (Join-Path $stage 'Settings.ini') (Set-IniValue $settingsText 'Memoria' 'CheckUpdates' 'False')
    New-Item -ItemType Directory -Path $backup -Force | Out-Null
    Copy-Item -LiteralPath $dll -Destination (Join-Path $backup 'Assembly-CSharp.dll')
    Copy-Item -LiteralPath $memoria -Destination (Join-Path $backup 'Memoria.ini')
    $hadSettings = Test-Path -LiteralPath $settings
    if ($hadSettings) { Copy-Item -LiteralPath $settings -Destination (Join-Path $backup 'Settings.ini') }
    $backedUp = $true
    if (Test-Path -LiteralPath $mod) { Move-Item -LiteralPath $mod -Destination (Join-Path $backup 'FF9DepthVR'); $movedOldMod = $true }
    Move-Item -LiteralPath (Join-Path $stage 'FF9DepthVR') -Destination $mod; $installedMod = $true
    Copy-Item -LiteralPath $stagedDll -Destination $dll -Force
    Copy-Item -LiteralPath (Join-Path $stage 'Memoria.ini') -Destination $memoria -Force
    Copy-Item -LiteralPath (Join-Path $stage 'Settings.ini') -Destination $settings -Force
    Write-Utf8 (Join-Path $backup 'restore.json') (@{ gamePath=$game; hadSettings=$hadSettings; hadMod=$movedOldMod; installedRuntime=$package.targetSha256 } | ConvertTo-Json)
    Write-Host "Installed $($package.version). FF9DepthVR is enabled; automatic Memoria update checks are off."
    Write-Host "Backup: $backup"
    Write-Host 'Restart the game. F9 cycles the view. Disable FF9DepthVR in the mod manager and restart to return to stock rendering.'
    Write-Host $package.statusNote
} catch {
    if ($backedUp) {
        Copy-Item -LiteralPath (Join-Path $backup 'Assembly-CSharp.dll') -Destination $dll -Force
        Copy-Item -LiteralPath (Join-Path $backup 'Memoria.ini') -Destination $memoria -Force
        if ($hadSettings) { Copy-Item -LiteralPath (Join-Path $backup 'Settings.ini') -Destination $settings -Force }
        elseif (Test-Path -LiteralPath $settings) { Remove-Item -LiteralPath $settings }
        if ($installedMod -and (Test-Path -LiteralPath $mod)) { Remove-Item -LiteralPath $mod -Recurse -Force }
        if ($movedOldMod) { Move-Item -LiteralPath (Join-Path $backup 'FF9DepthVR') -Destination $mod }
    }
    throw
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
}
