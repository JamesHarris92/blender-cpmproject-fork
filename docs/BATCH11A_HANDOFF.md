# Batch 11A handoff — CPM project/player settings and safety

Reference: CPM 0.6.28, upstream commit `d7981b502b64916ca116b74d32d85d797f4e52c8`.
Branch: `rebuild/six-batch`.
Implementation commit: `7497fdd0fff1829a01b5355505309a70f296672e`.
Latest docs/roadmap commit: `98b3a7ecdaf61bfab1c87cef6c496386b840dbf2`.

## Implemented

### Native project/player settings editor
- Added a native Blender settings dialog under the CPM sidebar.
- Covers CPM 0.6.28 `PropertiesLoaderV1` fields:
  - skin type (classic/default or slim), entity scaling and model ID;
  - hide-head-if-skull, remove-armor-offset, remove-bed-offset and invisible-glow toggles;
  - all 24 non-entity `ScalingOptions` values in `scalingEx`;
  - render position, rotation and scale vectors;
  - left/right first-person hand position, rotation and scale vectors.
- Compared property keys, zero-disabled behavior and ranges against upstream `ScalingOptions`: enabled options use 0.01–10, health uses 0.1–4, and zero disables the option.
- Unknown `scalingEx` and first-person hand fields are preserved when editing and exporting.

### CPM safety estimate
- Added a CPM safety report using the pinned 0.6.28 MEDIUM/LOW/NONE thresholds.
- Checks animated texture regions in `config.json` texture-sheet `anim` metadata, largest imported CPM texture dimension, model element count, and compressed export size.
- Export now records the completed archive size in KiB for the next safety report.
- The report is explicitly an editor safety estimate, not Minecraft runtime validation. Export size reflects the last completed export; export again after edits to refresh it.

## Verification

Blender 5.3.0 headless, using the exact CI artifact for implementation commit `7497fdd0...` and the supplied Death Claw fixture:
- Add-on registration and unregistration passed.
- Death Claw imported: 173 scene objects.
- Edited settings exported into `config.json`; asserted skin type, model ID, entity scaling, scalingEx values, render vector and first-person hand vector.
- Unknown `scalingEx` and hand fields survived the settings edit and export.
- Export size was recorded as 148 KiB for this fixture.
- Safety report generated LOW for the exported fixture.
- Synthetic non-empty `textures.skin.anim` metadata was detected and caused the MEDIUM profile check to fail as expected.
- Exact-branch CI Python compilation and package creation passed.

CI:
- Run: `49505726893` (success).
- Artifact ID: `16862136093`.
- Artifact: `cpmproject-addon-7497fdd0fff1829a01b5355505309a70f296672e`.
- SHA-256: `ee385079eef7752f549995d3935eab83f00681234b047688b2851a670cdc424f`.

## Batch 11B follow-up — 2026-12-15

The following Batch 11B authoring features have since been implemented and regression-tested:
- Global OFF/LOW/MEDIUM/HIGH and custom safety profiles in Blender add-on preferences. Friend/player/server overrides are Minecraft runtime concepts and remain outside the Blender authoring scope.
- Nine configurable Blender-native keymaps for supported CPM geometry, visibility, lock, pivot and animation copy/paste operations; broader mapping remains partial.
- New Classic/Slim, Open, Save, Save As, persistent recent projects and serialized dirty-state confirmation.
- Native description editor for name, text, preview camera and copy protection; validated 256x256 icon replace/edit/remove workflow.
- Project lifecycle and dirty-state tests, description/icon round-trip tests, and Death Claw regression on the exact installable package.

See `BATCH11B_HANDOFF.md` for exact implementation, remaining work, CI run and package SHA-256.

## Remaining parity work

- Complete discoverable Blender workspace for model tree, properties, textures, UV, animation, templates, tags, settings, validation and export.
- Broader keybind parity and export-option coverage.
- Full diagnostics, malformed-project recovery and remaining optimization work.
- Dirty-state fingerprint currently excludes opaque preserved archive payload Text blocks, which remain byte-preserved but are not normal editable controls.

Android validation remains the user's device-side test and is not inferred from desktop success. Batch 11A is only the settings/safety portion of the parity push; neither Batch 11A nor 11B completes CPM Blender authoring parity or 1.0.
