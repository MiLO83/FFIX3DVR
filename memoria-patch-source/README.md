# FF9DepthVR Memoria source integration

This directory contains the renderer, a reviewable engine-hook diff, and exact upstream pins. It replaces the previous undocumented dependency on a local Windows Memoria checkout. It does not contain game DLLs or a new binary IPS patch.

## Reviewed targets

| Target | Commit | Managed compilation |
| --- | --- | --- |
| Stable `v2026.11.09` | `677c77c6928141bf2fe909df3b3446b4c194893c` | Passed |
| Canary, December 6, 2026 | `8886a2339de5c2c489ed5f1bcf90efdcad92c8f5` | Passed |

Checked December 8, 2026 against [upstream releases](https://github.com/Albeoris/Memoria/releases). The old comparison baseline was `f45f81416ae99af6d712442672b6a59f2169f29e`. Canary tags move; use the full pinned commit. This installer pins the Canary revision.

## Prepare a source checkout

Run from the FFIX3DVR repository with Git and Python 3 available:

```sh
git clone https://github.com/Albeoris/Memoria.git .external/Memoria
git -C .external/Memoria checkout --detach 677c77c6928141bf2fe909df3b3446b4c194893c
python3 tools/prepare_memoria_source.py .external/Memoria
python3 tools/prepare_memoria_source.py .external/Memoria --apply
```

The first command checks without editing. `--apply` applies `memoria-hooks.patch` and copies the renderer into the checkout. It refuses unreviewed revisions, existing renderer files, and edits to affected files. Use a fresh checkout/worktree for reapplication. Unrelated local files are preserved. No game installation is modified.

For canary, substitute its pinned commit before applying. The same hook patch applies to both targets.

## Compile verification

Requires a dotnet SDK, Python 3, and a legitimately owned FFIX installation. Example for WSL:

```sh
python3 tools/verify_memoria_compile.py .external/Memoria \
  --managed '/mnt/c/Program Files (x86)/Steam/steamapps/common/FINAL FANTASY IX/x64/FF9_Data/Managed' \
  --output .external/compile-stable
```

The verifier downloads pinned Newtonsoft.Json 13.0.4 from NuGet (net20), or accepts `--newtonsoft /path/to/Newtonsoft.Json.dll`. It compiles the actual upstream project source lists for XInputDotNetPure, UnityEngine.UI, Memoria.Prime, and Assembly-CSharp with Roslyn and the game's Unity/.NET references. Logs and DLLs remain in the requested output directory.

This is a **managed compilation check**, not a complete release build: it does not build SaXAudio/native plugins, the launcher, patcher, or installer. Do not copy these outputs over a stock game and expect a complete Memoria installation. Use upstream's documented full-build workflow for a complete custom Memoria distribution. No runtime binary has been installed by this update.

Checks:

```sh
python3 -m unittest discover -s tools -p test_prepare_memoria_source.py -v
python3 tools/verify_mod_activation.py
python3 tools/verify_movie_uv.py
```

The activation test requires SDK 10 and executes the actual activation property with controlled configuration and manifest IO. It covers disabled/other mods, missing/malformed/valid manifests, case/trailing separators, and restart-only caching. Source-preparation tests cover clean checks, application, repeat application, unreviewed revisions, local edits, unrelated files, ignored renderer files, and patch failure.

## Mod toggle and asset layout

Keep the folder name **FF9DepthVR**. Enable or disable it in Memoria's mod manager, then restart the game. The corresponding setting is membership in `[Mod] FolderNames` in `Memoria.ini`; preserve other enabled mods and their priorities when editing manually.

```text
FINAL FANTASY IX/
  FF9DepthVR/
    StreamingAssets/
      Data/
        FF9DepthVR/
          manifest.json
          scenes/...
          fmv-depth/...
```

The public depth dataset is not already this complete runtime pack; its manifest/layout must be exported for the renderer. Existing local exporter/runtime packs use the layout above. For `ModFileList.txt`, use `Data/FF9DepthVR/...` paths without the `StreamingAssets/` prefix.

Activation requires both the enabled mod name and a successfully parsed manifest with scene entries. An absent or malformed pack leaves stock behavior active. Leftover files outside the enabled mod cannot activate it by themselves. Disabled hooks do not attach stereo cameras, consume F7/F8/F9, remap pointer coordinates, or change actor/SPS/movie rendering. The guard is cached until process exit: this is not live hot-unloading of Unity components. F9 still cycles views while the mod is enabled; it does not unload the mod.

To disable automatic Memoria version checks, set this in the **game root `Settings.ini`**, not `Memoria.ini`:

```ini
[Memoria]
CheckUpdates = False
```

This disables the launcher's automatic stable/canary checks. Manual update actions remain available. A future upstream update can overwrite custom engine hooks, so rebuild/review against a new pin before upgrading this experimental runtime.

## Why this still needs engine integration

Memoria's `ScriptsLoader` loads `Memoria.Scripts.<mod-folder>.dll`, but recognizes battle/ability/status scripts and a fixed set of overload interfaces. Loading a DLL alone does not initialize arbitrary MonoBehaviours. There are no supported callbacks for all of this renderer's field-ready, post-smoothing, SPS projection, UI projection/pointer input, and movie lifecycle work.

A normal asset mod plus conditional engine hooks works now at the source/compile level. A standalone runtime mod needs either upstream lifecycle/render extension APIs and a startup entry point, or a separate compatible runtime interception loader. Neither is implemented here. No Harmony/bootstrap dependency has been silently introduced.

## Validation limits

Both pinned source trees compile with the user's local FFIX references. The hooks are reconstructed from the historical integration notes and reviewed against current source; they are not claimed to reproduce the old IPS binary byte for byte. In-game validation is still outstanding: disabled/enabled startup, field/camera transitions, actors/shadows/SPS, masks, dialogue and battle targets, both-eye mouse/touch input, F9/controller turbo behavior, and movie play/stop/skip/scene changes. Existing experimental visual edge cases are not resolved merely by a successful compile.

## Installer build and December 8 FMV audit

`tools/build_release_runtime.py` builds the patched Assembly-CSharp against the exact official Canary release dependencies and preserves its assembly identity. `tools/package_installer.py` generates the IPS delta and bundles the field depth assets used by this runtime without raw game DLLs or original color images. The Windows bootstrap bundles official Memoria Canary 2026-12-06 with SHA256 `6c7390d732479851631479c824856dd1d93f5637b0f4aa8482741ea64e551e26`. Recognized stock and official v2026.11.09 runtimes are upgraded; matching Canary is reused. Unknown runtimes are rejected.

The native movie reader now crops the decoded picture rectangle inside its padded plane and uses the same negative-Y UV scale/offset as `MovieMaterial.CalculateUVScaleOffset`. It reads Alpha8 luminance explicitly, including uniform frames. The UV test executes the production conversion helpers against asymmetric crop corners, a 1365-pixel picture in a 1376-pixel frame, invalid bounds, and constant alpha values. This is not a GPU/in-game visual test.

The existing FMV encoder used `-vsync 0` extraction: held frames and granule-timestamp gaps were omitted. `tools/theora_depth.py` and `tools/prepare_fmv_release.py` reconstruct those holds from the original movie packet timestamps and final duration without regenerating or recompressing the depth pixels. Native decode acceptance and timestamps are verified after remuxing. The tool requires Linux libtheoradec/libogg plus ffprobe. On the local dataset this restores 262 holds across 10 streams, bringing all 60 playback lengths into agreement.

**Visual approval remains false.** Both FFmpeg diagnostics and native-decoded sample pictures exposed block artifacts in decoded FMV depth videos; the original PNG renders were not available to establish the cause. The native library can return success while displaying corrupt pixels. Neither timestamp repair nor a passing decoder return code fixes or certifies this. Local comparison sheets containing original game color stay outside the public repository. See `docs/fmv-validation-2026-12-08.json` for the publishable report. The installer prerelease uses the explicitly selected field-3D/native-FMV scope. Both eyes receive identical native movie projection and pose; FMV depth data is excluded from the installer and preserved in the separate dataset release. It includes the official Canary 2026-12-06 patcher and uses a delta built against its exact dependencies.

Installer integration was exercised in disposable Windows fixtures: check-only/no writes, forced mid-install failure/rollback, normal install, repeat install, corrupt payload rejection, unsupported runtime rejection, and a stock-game bootstrap through the official Memoria patcher all passed. The real game installation was not changed during those tests. The bootstrap test uses a local Windows copy of the verified patcher, matching the installer's Windows-local patcher cache; launching it directly from a WSL UNC path stalled and was stopped.

Future generation now uses presentation-duration frame counts and constant-rate extraction with held frames preserved. New and cached encoded depth streams must also pass a strict FFmpeg decode check. A synthetic sparse-timestamp regression covers hold preservation and lossless timeline repair; it does not certify the existing visually corrupted streams.

The installer and runtime also verify the Steam executable/library fingerprints in `installer/supported-game-binaries.json`. The Memoria runtime and normal mod assets are excluded from this game-binary gate. Altered or missing checked files prevent installation or disable FF9DepthVR at startup; the gate is cached until restart. This is not tamper-proof DRM or proof of ownership. `tools/verify_game_binaries.py` exercises the production verifier on supported, changed and missing files.
