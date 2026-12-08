> **Known display issue — investigation ongoing (2026-12-08):** A Steam installation testing this release shows a white screen at the title menu and during opening movies. The issue also occurred after substituting the unmodified bundled Canary runtime; the cause has not yet been isolated. A Direct3D 11 comparison produced a magenta display and is not a confirmed workaround. This installer has not passed in-game validation. We recommend waiting for a verified fix before installing. Existing backups and release assets remain available.

# FFIX3DVR

https://youtu.be/EIp4YJxWL2s

FFIX3DVR is a depth-map dataset and experimental 3D/VR research project for Final Fantasy IX.

The experimental Windows installer includes pinned Memoria Canary, the field 3D runtime, and all field depth assets used by this runtime. Native FMVs are duplicated into both SBS eyes; FMV depth displacement is disabled while decoded-image artifacts are investigated.

[Download the Canary installer prerelease](https://github.com/MiLO83/FFIX3DVR/releases/tag/v0.3.0-preview.1). Extract the entire ZIP and run `Install-FFIX3DVR.cmd` with the game and launcher closed. For another location, run `Install-FFIX3DVR.cmd -GamePath "C:\your\FINAL FANTASY IX"`. Installation enables the mod and disables automatic Memoria update checks.

The runtime source is also published in the [Memoria fork](https://github.com/MiLO83/Memoria/tree/ffix3dvr), with upstream history preserved and [build instructions](https://github.com/MiLO83/Memoria/blob/ffix3dvr/FFIX3DVR/README.md). This repository continues to host the assets and installers.

## Memoria source update (2026-12-08)

The experimental runtime integration has been reconstructed and compile-checked against **Memoria v2026.11.09** and the **2026-12-06 canary**. See [source preparation and verification](memoria-patch-source/README.md) and the [updated comparison](docs/memoria-stock-vs-ffix3dvr-annotated-comparison.md). The installer is an experimental prerelease; in-game validation remains pending. The separate dataset below remains available.

The runtime hooks now activate only when **FF9DepthVR is enabled in Memoria's mod list and a valid depth manifest is available**. Disable the mod and restart to use stock rendering and controls. Assets stay in the normal `FF9DepthVR/StreamingAssets/Data/FF9DepthVR/` mod folder. The engine hooks still require a custom Memoria build; stock Memoria does not expose all the required rendering hooks to script DLL mods.

The historical `runtime-patch/*.ips` files are **not** updates for these Memoria versions. Do not use them to install this source update.

## Canary installer

The installer bundles the complete official **Memoria Canary 2026-12-06** patcher (source `8886a2339de5c2c489ed5f1bcf90efdcad92c8f5`), all **674 field depth maps**, and camera/walkmesh metadata. Unused FMV depth streams are excluded from this installer. It bootstraps a recognized stock game or official Memoria v2026.11.09 without downloading dependencies, applies a hash-checked runtime delta, enables FF9DepthVR, preserves other mod settings, and turns automatic Memoria version checks off. Matching Canary installs are reused; unknown runtimes are rejected. Installer and runtime check the supported Steam executable and Steam library fingerprints, rejecting changed or missing files while allowing Memoria and normal mod assets. This is a binary-integrity check, not proof of ownership; unsupported legitimate game revisions may also be rejected. The FF9DepthVR stage backs up runtime/config/mod files and rolls back on failure; the official Canary bootstrap uses upstream's own backups.

Normal movie playback is copied into both SBS eye viewports with matching projection and pose. FMV depth streams remain preserved in the separate dataset release and are not included in this installer. Sample depth-video decodes showed block artifacts; the cause and condition of the unavailable original PNG renders remain unconfirmed. Timeline repair restores 262 omitted held frames across 10 streams but does not address image artifacts. The [validation report](docs/fmv-validation-2026-12-08.json) records the audit separately from this approved native-FMV release scope.

Installer sources are in `installer/`; the package builder is `tools/package_installer.py`. F9 cycles the view. Disable FF9DepthVR in Memoria's mod manager and restart to return to stock rendering. Compilation and automated installer/camera tests are complete; gameplay, movie transitions and headset presentation still need in-game validation.

## Current Public Package

Download the current depth-map dataset from GitHub Releases:

- [FF9 Depth Map Dataset 2026-06-05](https://github.com/MiLO83/FFIX3DVR/releases/tag/v2026.06.05-depth-dataset)

Archive:

```text
FF9-depth-maps-dataset-20260605.zip
```

Verified package stats:

```text
Field depth maps:      674
Field camera metadata: 674
Field walkmesh data:   674
FMV depth streams:      60
Archive size:           1,008,603,351 bytes
SHA256:                 1AD1C89458B7DB11A499B6006743B5119FEFEBE208635670AAC9F1BBC5ECEC13
```

This package is not an installable mod. It is intended for researchers, Memoria contributors, Square Enix, or future implementers who want to build a clean renderer around the generated depth data.

## What Is Included

- `field/manifest.json` - sanitized field-depth manifest.
- `field/scenes/*/depth.png` - one generated field-background depth map per exported scene.
- `field/scenes/*/cameras.json` - extracted camera metadata where available.
- `field/scenes/*/walkmesh.json` - extracted walkmesh metadata where available.
- `fmv/*/*_depth.bytes` - packed depth streams for generated FMVs.
- `fmv/*/spec.json` and `fmv/*/progress.json` - FMV depth-stream metadata.
- `dataset-summary.json` and `checksums-sha256.txt` for verification.

## What Is Not Included

The dataset intentionally excludes copyrighted game/color assets and runtime patch files:

- Original Final Fantasy IX color background plates.
- Original FMV color frames or movie files.
- Raw generated PNG frame dumps.
- ERP/outpainted color panoramas.
- Gaussian splat/PLY/KSPLAT color assets.
- Patched `Assembly-CSharp.dll` binaries.
- IPS patches.
- Memoria mod/install scaffolding.
- Steam game files.

Use the dataset only with a legitimately owned copy of Final Fantasy IX and/or compatible assets supplied by the user.

## Status

Field background depth generation is complete for the current exported scene set: 674 scenes.

FMV depth generation is packaged as 60 depth-only streams. These do not include the original FMV videos; color playback must come from the user's own game install.

The earlier FF9DepthVR runtime work explored:

- Depth-reconstructed field backgrounds.
- SBS 3D and compare views.
- Actor, shadow, candle/fire, dialogue, and battle UI alignment.
- Mouse/right-stick/head-tracking style camera look.
- Experimental FMV depth playback.

That runtime branch proved the idea is possible, but it also exposed unstable edge cases around field masks, actor compositing, FMV field transitions, SBS camera state, and Memoria version compatibility. The new Canary installer remains experimental; these areas still require gameplay validation.

## Implementation Notes

Future renderers should treat the field depth maps as aligned to the original 2D field plates from the user's game install. The included camera and walkmesh JSON files are intended to help reconstruct projection, actor grounding, and collision alignment.

FMV depth should be driven as synchronized animated depth data alongside the original FMV color stream. FMV field backgrounds with actors or walkmesh interaction will need per-frame projection against the FMV depth stream.

Any future gameplay mod should be manually reviewed against current Memoria source before release. The historical runtime patches in this repository are research material, not a supported install path.

## Repository Layout

- `viewer/` - local browser depth gallery and WebXR-oriented preview code.
- `tools/` - extraction, depth, packaging, and verification scripts.
- `memoria-patch-source/` - experimental FF9DepthVR Memoria patch source from the paused runtime attempt.
- `runtime-patch/` - historical patch packaging work; not part of the current public dataset handoff.
- `artifacts/` - local generated outputs; sanitized releases exclude copyrighted/color-derived assets.

## Verifying The Dataset

After downloading the release ZIP:

```powershell
Get-FileHash .\FF9-depth-maps-dataset-20260605.zip -Algorithm SHA256
Expand-Archive .\FF9-depth-maps-dataset-20260605.zip -DestinationPath .\FF9-depth-maps-dataset-20260605
Get-Content .\FF9-depth-maps-dataset-20260605\dataset-summary.json
```

The SHA256 hash should match:

```text
1AD1C89458B7DB11A499B6006743B5119FEFEBE208635670AAC9F1BBC5ECEC13
```

## Credits

- Project creator and testing: MiLO83.
- AI coding collaborator: Cody.


## Local project attribution

See [Project credits](PROJECT-CREDITS.md) for M(y/i)les Cameron Johnston (MiLO83)’s project-specific contribution and the distinction from upstream work.
