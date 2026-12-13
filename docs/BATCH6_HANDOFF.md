# Batch 6 handoff — implementation in progress

Updated: 2026-12-13
Repository: https://github.com/JamesHarris92/blender-cpmproject-fork
Active branch: `rebuild/six-batch`
Latest implementation commit: `86131e4f603206fa8a61541d0c3e73a1f5d0a699`
Latest CI run: [317 — success](https://github.com/JamesHarris92/blender-cpmproject-fork/actions/runs/49099861714)
Exact CI artifact: `cpmproject-addon-86131e4f603206fa8a61541d0c3e73a1f5d0a699` (artifact ID `16670066949`)

## Batch 6 direction and order

The agreed order is:
1. Geometry and hierarchy.
2. CPM element properties and project/player settings.
3. Descriptions, tags, and templates.
4. Archive safety and compatibility.
5. Full regression and performance pass.

The comprehensive sidebar GUI redesign is explicitly deferred until after Batch 6 implementation. Do not divert effort into the full UI before the underlying feature pass is complete.

## Implemented in this continuation

- Unknown non-custom root IDs are represented as flagged Empty placeholders with an import warning; unsupported `customPart` and duplicated-root types are rejected before scene mutation. All 12 CPM-defined custom root types are supported.
- Duplicate root IDs continue to be matched by source element index.
- Each import receives a unique import-instance ID. Export selects only roots from the active import, preventing stale objects from earlier imports in the same scene from being exported.
- Animation import and export are scoped to the active import instance. Old Actions from earlier project imports cannot bind to new project objects or overwrite the current project's animation JSON.
- New non-default root and child properties can be exported even when those keys were absent in the source JSON. Existing default-valued keys remain present; absent default-valued keys are not invented.
- Unchanged property scalar types are preserved (for example, integer-valued child color and string-valued storeID).
- Emptying the editable `modelId` now removes the original value on export.
- Export debug printing removed.
- ZIP input validation rejects duplicate file paths, path traversal/absolute paths, encrypted entries, symlinks, excessive entry counts, and malformed archive structure before scene mutation.
- CPM config validation now rejects unsupported project versions, invalid skin dimensions, malformed child-list structures, excessive hierarchy depth/counts, unknown `customPart` root types, and unsupported duplicated-root types before scene mutation.
- Import operator reports failures in Blender instead of propagating an uncaught exception.
- Description, tags, templates, animation-encoding, and animation JSON documents are structurally validated on export. Invalid documents are rejected before the destination is replaced.
- Edited entity/scalingEx values are range-checked against CPM limits; first-person hand position/rotation/scale vectors must be finite. Empty or malformed settings JSON is handled explicitly.
- `copyTransform` metadata is schema-validated, unresolved/ambiguous `storeID` references are reported, and location/rotation/scale copy channels preview through Blender drivers. Base transforms are retained separately so export writes the underlying CPM values, not evaluated driver results. `itemRenderer` values are checked against CPM slot names while unknown existing values are preserved unchanged.
- Export writes to a temporary file in the destination directory, re-opens and validates the completed archive/config, then uses atomic `os.replace`. A failed validation leaves the prior destination untouched.
- All 12 CPM-defined custom root types (cape, elytra, armor roots) were fixture-tested for import and texture-sheet association.
- Classic/default player arm proxies now use 4-unit arm widths; slim uses 3. Unknown skin types follow CPM's default/classic behavior.
- Project-wide defaults are no longer invented in untouched exports when the source omitted them; explicitly present keys remain editable. This covers skin type, offset/glow toggles, `scalingEx`, `firstPersonHand`, and texture settings. Edited entity/scalingEx values are range-checked, first-person vectors are finite-checked, and empty/invalid JSON is handled explicitly.\n- `removeArmorOffset` default now follows CPM's rule: false when any root is duplicated, true otherwise, unless explicitly set.
- Invalid-size `desc_icon.png` files are not exposed as editable images; the original archive payload is retained. Editable icons must be exactly 256x256.
- Imported mesh baselines detect unsupported Edit Mode vertex changes. Export now fails clearly rather than silently losing those changes. Scaling a nested parent is also guarded to avoid hierarchy divergence.
- Root object scaling is rejected because CPM root records have no root-scale field; users must scale child elements instead.
- Nested parent scaling is rejected until its effect on CPM descendants can be represented without changing hierarchy semantics.

## Validation performed on exact CI artifact

Blender: 5.3.0 headless.

Synthetic fixtures passed:
- All 12 known CPM custom roots, correct sheet/material associations, nested children, root transform edits, and duplicate root IDs.
- Unknown non-custom root placeholders and rejection of invalid customPart/duplicated root IDs.
- Re-importing a second project with colliding IDs; export used only the active import instance.
- Clearing `modelId`.
- Duplicate ZIP path, traversal path, absolute path rejection; valid archive import.
- Adding non-default root/child properties that were absent from source JSON.
- No invented default root/child property keys on untouched export.
- Preservation of original JSON scalar types.
- Animation Action import/export isolation between repeated imports with colliding storeIDs.
- CopyTransform position/rotation/scale driver preview, additive and non-additive multipliers, source-animation-driven updates, and export preservation of target base transforms.
- Mesh vertex edit detection.
- Slim/default/unknown skin type arm geometry (3/4/4 units).
- Root-scale rejection.
- Config/version/hierarchy validation before scene mutation.
- Description/tag/template/animation document schema checks, `copyTransform` validation/reference diagnostics and transform preview, `itemRenderer` validation, and project setting range/finite-vector validation, including real export tests that reject invalid settings and preserve the previous destination.
- Atomic export failure preserving an existing destination, including invalid document/settings JSON.
- Duplicate-root-dependent `removeArmorOffset` defaults.
- Invalid 128x128 icon preservation and exact 256x256 icon round-trip.

Real Death Claw project, exact artifact:
- Import: 3.215 s.
- Export: 0.867 s.
- Peak process RSS: 359,700 KB.

Animation stress fixture (223 Actions / 12,856 component records / 66 animation files / 173 objects):
- Import: 2.07 s.
- Unchanged export: 0.67 s.
- All-actions-changed export: 1.78 s.
- Peak process RSS: 304,856 KB.
- Comparable Batch 5 baseline in the same test harness: 1.98 s import, 0.68 s unchanged export, 1.81 s changed export; no material Batch 6 performance regression.
- Scene: 170 objects, 223 Actions, 150 Text datablocks, 3 images, 3 materials.
- All non-directory archive payload names retained.
- `config.json` semantically identical.
- Animation, description, tag, template, and encoding JSON semantically identical.
- All non-JSON payloads byte-identical.

These are desktop/headless Blender 5.3.0 results. Android runtime/performance validation has not been performed for Batch 6.

## Remaining Batch 6 work

- Complete geometry edge-case coverage: duplicate/storeID diagnostics, remaining parent-scale semantics, and additional real-project coverage. Mirror/face topology regression coverage from Batch 4 remains in place.
- Finish any remaining project/player setting parity work. Current settings JSON is editable and validated, but the later sidebar pass still needs native per-field controls.
- Map description fields to native Blender data while preserving unknown description JSON; current description JSON is editable as a Text datablock and schema-validated.
- Map validated tag JSON into native Blender data if needed; current tag JSON is editable as Text datablocks and schema-validated.
- Implement or explicitly scope template definitions/settings and generated-template geometry; raw JSON preservation alone is not feature completion.
- Finish CPM `copyTransform` preview parity for visibility and unsupported color/material modes; position/rotation/scale and initial supported color material paths are implemented. Add dedicated fixtures before marking color parity complete.
- Continue optimizing only against measured Blender 5.3 profiles, then rerun all exact-artifact regressions.
- Do not start the full sidebar GUI redesign until the user-requested Batch 6 pass is complete.

## Important limitations

- Mesh vertex edits in Edit Mode are detected and rejected; they are not yet converted back into CPM cube geometry.
- Root scale is detected and rejected; CPM root records do not expose a root-scale field.
- `copyTransform` position/rotation/scale channels are previewed with Blender drivers. Visibility and color copy is now wired to per-element material drivers for supported untextured/recolor material modes; dedicated fixture coverage and broader material-mode parity are still pending. Visibility copy remains metadata-only.
- Templates, tags, and description documents are currently retained as editable JSON Text datablocks; their schemas are validated, but templates are not loaded from external links or applied to generate geometry, and tags/description fields are not yet mapped to native Blender data.
- No Android validation claim is made for these Batch 6 changes.


## 2026-12-13 continuation — copyColor animation regression

- Found a dependency-chain issue in the copyColor material preview: material drivers read the target's driven custom property, which did not reliably propagate subsequent source animation updates.
- Fixed the material drivers to read the source element's `cpm_anim_color_rgb` property directly. The target's own CPM color property remains driven for authoring/export state.
- Blender 5.3.0 headless fixture: animated source color changes across frames and updates target material RGB correctly; flat-color and recolor tint fixtures also pass.
- Re-ran the supplied Death Claw project after the fix: import 3.506 s, export 0.901 s; 173 Blender objects, 223 Actions, 150 Text datablocks. All 76 archive entries retained, no missing/added entries, and `config.json` semantically identical.
- Fix commit: `8950767f88e4fd091cbbc9eb7619a40e04940eb7`. CI run 319 passed; artifact ID `16673662332`, ZIP SHA-256 `91d905cce58443cc60345f89ee8335cb8fe0be13fac2eea039dbb8d85b7037ce`. Dedicated broader material-mode coverage and remaining Batch 6 implementation/regression work are still pending. Do not mark Batch 6 complete.


## 2026-12-13 continuation — legacy copyTransform color key

- CPM runtime source at the feature-matrix reference commit reads the color-copy flag from `r`, while the editor serializer writes `color`. The add-on now accepts both spellings for preview and validates either as a boolean, without rewriting the source JSON.
- Blender 5.3.0 headless fixture using legacy `r: true`: source RGB propagated to the target flat-color material; preview summary recorded the color channel.
- CI run 323 passed on commit `8a503ee583cf13d6cbd16d786bb483aef4a74631`; artifact ID `16674472270` (`cpmproject-addon-copytransform-legacy-color`).
- This addresses the legacy color-flag spelling only. `copyTransform` visibility preview and broader color/material modes remain unfinished; Batch 6 remains in progress.
