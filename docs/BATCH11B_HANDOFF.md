# Batch 11B handoff — safety profiles, keymaps and project creation

Reference: CPM 0.6.28, upstream commit `d7981b502b64916ca116b74d32d85d797f4e52c8`.
Branch: `rebuild/six-batch`.
Starting point: Batch 11A handoff and current parity audit.

## Implemented

- Added a Blender add-on preferences model for CPM's global safety profile.
- Added built-in OFF, LOW, MEDIUM and HIGH presets using the exact CPM 0.6.28 values:
  - model loading enabled/disabled;
  - animated texture allowance;
  - maximum texture dimension;
  - maximum model-link size (KiB);
  - maximum cube count.
- Added custom profile create, edit and delete controls with persisted user preferences.
- Added a CPM workspace panel for the global profile and its editable custom values.
- Kept this configuration in Blender add-on preferences, not in the exported `.cpmproject`.
- Deliberately did not invent friend/player/server identities or overrides: those CPM controls depend on Minecraft runtime identity/network context and have no direct Blender authoring equivalent.

### Project lifecycle

- Added CPM workspace controls for Open, Save, Save As, New Classic and New Slim.
- Import now records the absolute current project path and filename; Export/Save As updates the current path after a successful export.
- Save writes to the last opened/exported path, and falls back to the Save As file selector for a new project.
- New-project creation resets the current path so the first Save opens Save As.
- Recent projects are persisted in add-on preferences (up to 10, deduplicated by absolute path) and shown in the CPM workspace. Open Recent uses the same replace/cleanup path as normal Open; entries can be removed.
- Open, Open Recent and New compare current authorable CPM state with the saved fingerprint and ask for confirmation only when changes are detected; invalid/unreadable state is treated as dirty.
- New Classic/Slim project test passed against the Death Claw fixture: six vanilla roots, 64x64 white editable skin, classic 4-unit and slim 3-unit arm widths, export/re-import config checks, and preservation of an unrelated Blender object.
- Replacing a loaded project removed old CPM objects, old skin image, and stale project data without deleting unrelated scene objects.

### Dirty-state detection and replacement protection

- Added a fast project fingerprint over CPM scene properties, imported object transforms/custom properties/mesh topology/UVs/hidden faces, Actions and F-curve signatures, editable JSON Text datablocks, and project texture/icon pixel data.
- Import and successful Save/Save As establish a clean baseline; new projects remain unsaved until their first successful save.
- Open, Open Recent and New check the fingerprint and ask for confirmation only when authorable CPM data has changed. Invalid/unreadable project state is treated as dirty.
- The first implementation serialized the full project to a temporary ZIP on every check and proved too slow; replaced it with an in-memory fingerprint. Death Claw fingerprinting measured about two seconds in this desktop test environment.
- Opaque preserved archive payload Text blocks are deliberately excluded from the fingerprint to avoid scanning large base64 payloads. They remain byte-preserved by import/export and are not exposed as normal editable authoring controls.
- CPM image export now restores each image's original `filepath_raw` and `file_format` after temporary PNG writes. This prevents edited images from retaining a deleted temp path and breaking later dirty-state checks. Save delegates to the canonical Export operator so save-path tracking, preview restoration and clean-baseline handling stay unified.

### Description and model icon authoring

- Added a CPM workspace panel for model name, description text, exact CPM copy-protection choices (normal, uuid_lock, cloneable), preview-camera zoom/look/position and icon controls.
- Scene RNA controls read/write the same CPM project fields; editing creates a native `description.json` Text datablock when the project did not already contain one.
- The full JSON editor opens that Text datablock in Blender's Text Editor and synchronizes visible fields first, preserving unknown JSON keys.
- Added validated 256x256 PNG icon replacement, an Image Editor handoff for pixel editing, and optional icon removal.
- Invalid icon dimensions are rejected without replacing the currently assigned icon. Export omits `desc_icon.png` when explicitly removed; untouched imported icon bytes remain preserved by the existing archive path.

### CPM authoring keymaps

- Added nine configurable Blender keymap entries corresponding to CPM 0.6.28 defaults for supported operations: add cube (Ctrl+N), delete, visibility (V), lock (L), pivot center (I), copy/paste animation frame (Alt+C/Alt+V), and copy/paste animation component (Ctrl+C/Ctrl+V).
- Bindings are registered in Blender's add-on key configuration, displayed through the standard Keymap UI in add-on preferences, and removed cleanly when the add-on is disabled.
- CPM camera navigation, mouse gizmos and transform-mode shortcuts are not duplicated because Blender already owns those interactions or no equivalent CPM operator exists.

### New classic/slim project creation

- Added Classic and Slim project-creation buttons to the CPM workspace.
- Generates a CPM v1 archive with the six vanilla roots (head, body, left/right arms, left/right legs), correct classic/slim arm geometry, default project/player settings and an editable 64x64 opaque-white skin PNG.
- Imports through the same validated CPM importer used for real projects, so the new model gets normal CPM object metadata, materials, UVs and export behavior.
- When replacing an existing CPM project, removes only objects/data belonging to previous CPM import IDs and preserves unrelated Blender scene objects.
- Cleans stale editable/archive Text datablocks, imported Actions, orphaned meshes/materials/images and disables the old animated-texture preview before replacement.
- Sets blank description/tag/template/animation document defaults for the new project.
- The new-project operator checks the saved-state fingerprint and asks for confirmation only when the loaded CPM project has unsaved authoring changes.

## Registration fix discovered during validation

Installing/enabling the exact add-on package exposed an existing registration error in `template_tools.register()`: it iterated `bpy.data.scenes` while Blender runs add-on registration with restricted data access. Removed eager scene iteration; template scene values are initialized lazily by the existing panel/operators. This restores package enablement in Blender 5.3.0.

## Verification

Blender 5.3.0:
- Exact CI package installed and enabled successfully after the registration fix.
- Add-on preferences entry appeared and global profile defaulted to MEDIUM.
- Custom profile creation copied MEDIUM's values exactly.
- All custom values were editable.
- A second custom profile could be created; deleting the selected profile left the other profile intact.
- Death Claw regression imported 170 CPM-tagged model objects, edited project settings, exported and re-opened `config.json`; unknown fields survived.
- Export size was 148 KiB and the CPM safety estimate ran successfully (LOW).
- ZIP integrity passed.
- New-project regression: Death Claw was replaced by a six-root Classic project (4-unit arms), then a six-root Slim project (3-unit arms); both exported and re-opened with the correct skinType and six roots.
- Open/Save/Save As regression: importing Death Claw recorded its path; Classic project Save As set the path; Save rewrote that file; Slim Save As updated its path. All returned FINISHED.
- Recent-project regression: import, Save As, Save and Save As produced a deduplicated three-entry history; Open Recent replaced the current project and cleaned old CPM data; remove-entry worked. Preferences were saved and reloaded in a fresh Blender process with the recent path intact.
- Description regression: imported a fixture with unknown JSON fields and a 256x256 icon; edited name/description/copy protection/camera vectors; verified JSON synchronization and unknown-field preservation; replaced the icon, rejected a 128x128 replacement without losing the valid icon, then removed the icon from the exported archive.
- Dirty-state regression: a fresh import was clean; description edits and mesh transforms were detected as dirty; Save As/Save restored a clean baseline; new projects were dirty until saved. The test passed on the current Death Claw fixture.
- Edited-image save regression: skin and description-icon pixels were changed, exported, and their original Blender image paths/formats were verified restored; subsequent dirty-state checks and Save succeeded.
- Final exact-package test set passed: safety profiles/keymaps, project creation/Open/Save/Save As/recent history/dirty transitions, description/icon authoring, and Death Claw regression (170 objects, 148 KiB export, LOW safety estimate).
- Full post-description regression: safety profiles/keymaps, recent projects, and Death Claw settings/export/safety tests passed on the current package. Death Claw remained 170 CPM-tagged objects, export 148 KiB, safety estimate LOW.
- New-project cleanup removed the old imported skin image and CPM objects while preserving a separate user-created Blender object.
- Safety-profile/keymap regression: default MEDIUM, custom profile create/edit/delete, all nine keymaps registered, and keymaps removed on add-on disable.
- Death Claw settings/export/safety regression still passed after the lifecycle work; 170 CPM-tagged objects imported, export measured 148 KiB, safety estimate LOW.
- GitHub Actions run 49520124861 passed source compilation and exact-branch packaging for the Save/image-path fix.

Exact package:
- Artifact ID: 16867598912.
- File: `cpmproject-addon-batch11b-save-final.zip`.
- SHA-256: `74f3565ba5c0ef2377b3169e41d3a66fca02485c8cb4bf2fd8ed69725edf2103`.

## Texture-sheet and UV authoring continuation — 2026-12-15

Implemented on the continuing Batch 11B branch:
- Added a Texture Sheets and UV panel for skin, list icon, cape and elytra.
- Paint opens the assigned image in Blender's Image Editor paint mode; Edit UVs opens the UV Editor and enters mesh Edit Mode for the active CPM mesh.
- Added editable per-sheet logical UV grid dimensions and the CPM custom-grid flag. The editor preserves unknown keys in each size object and unknown texture settings.
- Added a CPM-pixel UV offset operator. Positive U moves right; positive CPM V moves down (negative Blender UV Y). Export detects the UV change and serializes the resulting per-face UV data.
- Added exporter validation for all four editable sheets: positive logical dimensions, CPM's 8192px per-dimension limit, exact image/grid dimensions when custom grid is off, and matching image/grid aspect ratio when custom grid is on. The exporter updates non-custom logical grid dimensions to match the image; it never resizes the image.
- Added `tests/batch11b_texture_sheet_validation_smoke.py` covering image limits, custom-grid aspect rejection, grid editing/persistence and UV pixel offsets.
- Animated texture regions remain integrated with the same sheet settings; their existing per-region unknown JSON preservation remains in place.

Reference check: CPM 0.6.28 `ETextures.MAX_TEX_SIZE` is 8192; editable sheets are SKIN, LIST_ICON, CAPE and ELYTRA. Armor1/armor2 are generated/non-editable sheets. CPM custom-grid export already requires matching image/grid aspect ratio for skin; the new helper applies that rule consistently to all editable sheets.

### Current verification boundary

- GitHub Actions run `49540143544` passed source compilation and exact-branch packaging for commit `84f2147e0cdbda90267dcf20b39f99a729d40f38`.
- Downloaded exact package ZIP integrity passed; local Python compileall passed.
- Artifact ID: `16879642262`; package SHA-256: `1eb0072e7d28ed1e36e059e1a0829ee543b6230af94745b90360f0a187e15d5c`.
- The new Blender 5.3 runtime smoke test has been added but not executed in this environment. Do not mark the texture resolution/grid/UI rows complete until it passes on the exact installable artifact.

## Model tree and diagnostics continuation — 2026-12-15

Implemented:
- Added a Blender-native Model Tree panel that lists the active CPM import's root parts and nested child cubes in hierarchy order. Clicking a row selects the corresponding Blender object for inspection/editing.
- Added a Validation and Diagnostics panel with a generated `CPM_Diagnostics_Report` Text datablock.
- Diagnostics cover root-index duplication, invalid source JSON, missing/invalid child storeIDs, duplicate storeIDs, missing/ambiguous `copyTransform` targets, unsupported mesh topology, missing UV maps, active modifiers, unsupported root/parent scaling, root-count mismatches, texture-sheet dimension/grid errors, and malformed editable project documents.
- Added `tests/batch11b_workspace_diagnostics_smoke.py` for a synthetic hierarchy, element selection, clean diagnostics report and missing copyTransform target.

### Additional box-UV authoring

- Added a native CPM box-UV dialog for selected child cubes: editable U/V offsets and mirror state.
- Regenerates the standard box UV layout using the same `process_uv`/ `process_single_tex` code used by CPM import.
- Existing per-face UV overrides are protected: the operation refuses to replace them unless the user explicitly enables “Replace Per-Face UV Overrides”.
- Updates source JSON and UV baselines so a box-UV edit exports as CPM `u`, `v`, `mirror` fields rather than unnecessarily emitting a new `faceUV` map.
- Extended `tests/batch11b_texture_sheet_validation_smoke.py` to cover U/V/mirror changes and explicit per-face override replacement.

### Per-face UV authoring continuation

- Added a per-face UV editor for the six CPM cube directions.
- Supports rectangle start/end coordinates, rotation (0/90/180/270), Auto UV sizing based on CPM cube dimensions, deleting a face UV entry (which hides that face), and copying the selected face definition to all six directions.
- When no `faceUV` object exists, the editor derives the starting rectangles from the current Blender UV map so editing one face does not hide the other faces.
- Preserves unknown fields in existing per-face records and updates both CPM source JSON and Blender UV/hidden-face baselines.
- Fixed UV tools to read `cpm_skin_size` as Blender's array-valued Scene property rather than assuming it was JSON text.
- Extended `tests/batch11b_texture_sheet_validation_smoke.py` for box UV, mirror, per-face rectangle, rotation, Auto UV, delete/copy, and non-destructive override replacement.

### Verification boundary

- Latest source includes offset/MC Scale implementation commit `31d88f6ea6078e14461e972158477ebc1e6dca06`, importer fields `4ef51fe911e8c45298c8f502718af6f55717c9a9`, inspector controls `d1b948ff500567a3923476519801ce08ba650e4b`, and regression coverage `4c5db7e82aff1af65f7599bf3e5aa7a16f96c199`.
- Latest implementation source commit: `008c8b29f57a6d09ac475f8e1c33df22ca97c1d0`; CopyTransform preview refresh: `63ae7910923599cf178708006faca3fb450e0760`.
- Latest material-bake matrix commit: `45465191dcf003969eb0a6f8cc04859e830cab7e`; GitHub Actions run `49553792839` passed source compilation, all regression-script syntax compilation and exact-branch packaging.
- Downloaded exact package ZIP integrity and local Python compileall passed.
- Latest artifact ID: `16885433390`; artifact package SHA-256: `83acc5c984b32ad5fcbc5c348754d8421bab7d7e2b04deef02c9b3a7f08b2809`.
- Animated-texture, texture-grid/UV, and model-tree/diagnostics Blender 5.3 smoke scripts are syntax-checked by CI but have not been executed in Blender in this environment. Do not mark these matrix entries complete until runtime verification and Death Claw regression pass.

## Item-renderer authoring continuation — 2026-12-15

- Inspected CPM 0.6.28 `com.tom.cpl.util.ItemSlot`: LEFT_HAND, RIGHT_HAND, HEAD, ANY_SLOT, TOOL_SLOT, LEFT_SHOULDER, RIGHT_SHOULDER and API_SLOT.
- Added a native enum dialog for all eight `itemRenderer` values in the element inspector.
- Supports removing the optional property and explicitly keeping an unknown pre-existing value; selected values synchronize to source JSON and continue through export validation.
- Added a regression case for unknown-value preservation, setting `left_hand`, and removing the property.

## Offset and MC Scale authoring continuation — 2026-12-15

- Pinned CPM 0.6.28 source confirms the editable vector limit is `Vec3f.MAX_POS = 48`; MC Scale uses the same ±48 range.
- Added native offset controls. CPM offset changes move the Blender child object using the CPM-to-Blender axis mapping, update the offset in source JSON, and shift the import-position baseline by the same delta so position edits remain independent.
- Added native MC Scale controls. The operator applies the CPM `add_cube` geometry rule: expands/contracts each cube dimension by the MC Scale value around the original cube center, preserves UVs, refreshes the mesh baseline, and recalculates singleTex UVs when required.
- Rejects zero/inverted dimensions, unsupported topology, enabled modifiers, shape keys and missing UV maps when singleTex UV regeneration is required.
- Import now exposes `cpm_offset` and `cpm_mc_scale`; both controls are present in the Element Properties panel.
- `tests/batch11b_workspace_diagnostics_smoke.py` now covers independent offset/location state and MC Scale bounds/center behavior.

## CopyTransform authoring continuation — 2026-12-15

- Added a native typed CopyTransform dialog with dynamic source selection from active-project root/child storeIDs.
- Exposes position/rotation/render-scale X/Y/Z channels, visibility, color, additive mode and multiplier.
- Supports removing the effect and preserving unresolved/unknown existing source IDs via “Keep Existing”.
- Updates both `cpm_copy_transform` and source JSON, preserving unknown effect fields. Writes both `r` and `color` color flags because pinned CPM 0.6.28 loader/serializer use both spellings.
- Added a preview refresh routine that removes old drivers, restores underlying base transforms/colors, rebuilds drivers from the new effect, reruns reference validation and reapplies visibility.
- Added regression syntax coverage for source selection, axis flags, visibility, additive/multiplier, unknown-field preservation, and driver cleanup/base-transform restoration when the effect is removed.

## Typed texture-property authoring continuation — 2026-12-15

- Added an element-inspector dialog for texture enablement, textureSize (0–64), singleTex, recolor, glow and RGB color.
- Synchronizes all values into the child source JSON and Blender custom properties while preserving unknown fields.
- Rebuilds CPM box/singleTex UV mapping when textureSize or singleTex mode changes (including while the texture is temporarily disabled); per-face UV overrides remain authoritative.
- Refreshes the per-element material preview after changes, including flat-color, recolor and glow modes.
- Extended the workspace/diagnostics smoke script to exercise singleTex UV generation, recolor/glow material node creation, RGB serialization and textureSize=0 flat-color mode.

## Uniform root-scale application — 2026-12-15

- Added a root inspector action to apply positive uniform scale to all descendant CPM objects.
- Bakes the scale into descendant local positions, mesh vertices, CPM `pos`/`offset`/`size`/`mcScale`, and import-position baselines, then resets root scale to 1.
- Converts existing UV layouts to per-face `faceUV` overrides before scaling so texture coordinates remain visually fixed; existing faceUV data is preserved.
- Handles nested descendants, helper objects and shared meshes. Rejects nonuniform/negative/zero scale, unsupported cube topology, active modifiers and shape-key meshes.
- Added smoke coverage for scaling a root, preserving a separate unsaved position delta, source-field/mesh scaling, faceUV preservation, export round-trip, and nonuniform-scale rejection.
- Nested child-parent scale application remains a separate limitation.

## Nested-parent CPM scale authoring — 2026-12-15

- Extended the existing CPM mesh/render scale apply operator to support parent elements with nested children.
- Added a typed scale dialog for CPM `scale` (meshScale) and `rscale` vectors, with finite/range checks and an apply action that updates Blender scale plus `cpm_import_scale` baseline.
- This keeps parent scaling represented as explicit CPM fields; the exporter still rejects arbitrary manual object-scale deltas on parents that have not been applied through the CPM scale controls.
- Diagnostics now distinguishes an applied CPM parent scale baseline from an untracked Blender scale edit.
- Added a nested-cube fixture that applies a parent meshScale of 2 and verifies parent scale/rscale plus child-local position survive export.

## Root-scale UV safety guard — 2026-12-15

- Before converting a standard UV layout into CPM per-face rectangles, the root-scale operator now verifies each visible face is an axis-aligned rectangular UV island.
- Non-rectangular UVs are rejected before any scene mutation rather than being approximated by a bounding box.
- UV conversion is only required for texture-active elements; flat-color/texture-disabled elements can still have root scale applied without unnecessary UV conversion.
- The workspace smoke fixture re-enables a texture before applying root scale so the faceUV preservation/export path is exercised.

## Non-destructive material-to-skin bake — 2026-12-15

- Added a Material Baking panel and Cycles operator that bakes all active-project CPM mesh materials into a new skin image.
- Uses diffuse color-only bake plus a separate Principled Alpha-to-emission bake, then combines the alpha pass into the final RGBA image.
- Starts from a copy of the existing skin sheet when present, preserving unused pixels; otherwise creates a sheet at the logical skin-grid dimensions. No resizing is performed.
- Captures current rectangular UVs as per-face `faceUV` overrides, preserving existing unknown per-face fields while locking the baked UV coordinates.
- Converts elements to texture-backed CPM fields (`texture=true`, `textureSize=1`, `singleTex=false`, `recolor=false`, white tint) while preserving glow settings.
- Original materials remain as Blender datablock backups; new base/material previews use the baked image.
- Preflight rejects animated skin sheets, non-Principled output graphs, non-rectangular UVs, modifiers, shape keys and unsupported topology. Failure paths restore original material slots, source properties, scene image references, render settings and selection state.
- Added `tests/batch11b_material_bake_smoke.py`, covering animation rejection, bake execution, RGBA output, faceUV export data and original-material retention.
- **Runtime status:** the bake test has been added and syntax-compiled, but has not yet been executed in Blender 5.3.0. The current CI workflow validates Python syntax and package integrity only.

## Remaining Batch 11B

- Broader keybind parity for CPM camera/mouse/gizmo and editor transform-mode controls that do not map directly to existing Blender operators.
- Broader lifecycle polish and a decision on whether raw preserved archive payload edits require detection beyond the editable project fingerprint.
- Complete discoverable workspace and actionable validation/diagnostics.
- Additional recovery and performance work.
- Global profile runtime enforcement is not claimed; CPM's original profile checks govern Minecraft model-loading contexts, not Blender project authoring.

Additional verification: nine keymap entries registered in Blender 5.3.0 and were all removed on add-on disable; ZIP package installation/enablement passed after the registration fix.

This is a Batch 11B checkpoint, not 1.0 parity.


## Blender 5.3 install and Death Claw reproduction — 2026-12-16

- Reproduced the reported incomplete add-on enablement using the supplied Blender 5.3.0 Linux build and the exact branch package.
- Root cause: `CPMEditCopyTransform.source_store_id` used `default="KEEP"` on a callback-backed dynamic `EnumProperty`. Blender 5.3 rejects string defaults for callback-backed enum items. Changed the default to index `0`, which selects the first stable item (`KEEP`).
- Hardened animated-texture editor unregistration so partial registration/disable does not attempt to unregister classes without `bl_rna`.
- Clean-profile install/enable now registers the Copy Transform operator and the animated-texture, texture-sheet/UV, and main CPM workspace panels. Add-on disable completes without an exception.
- Imported the supplied Death Claw project successfully: 173 scene objects. Export completed to a 150,566-byte CPM archive; ZIP integrity passed (76 entries).
- Ran the animated-texture Blender 5.3 smoke fixture after the fixes: PASS. It covers imported skin/cape regions, add/reorder, frame timing/count, bounds and overlap validation, preservation of unknown JSON fields, preview toggle, export, and re-import of the synthetic fixture.
- Exact branch source fixes: `91ec8545fb302d0ed3bbab1aa86e841dfe7a66ee` and `ba6c50ccde5c27230477faa15b873e0c62d6b22d`.
- The latest GitHub Actions Blender job could not download Blender from download.blender.org (HTTP 403), so its Blender smoke step did not execute. Local tests above used the user-supplied Blender 5.3.0 archive. The earlier job reached the animated-texture PASS marker but failed during add-on unregistration before the cleanup fix.
- Death Claw import/export was verified, but a second full Death Claw import in the same process was not completed; do not treat that as a verified fresh-project round-trip yet.

This fixes the concrete Blender 5.3 registration blocker. It does not close the remaining Batch 11B or overall 1.0 parity work.


## Final batch / 1.0 verification pass — 2026-12-16

### Runtime defects found and fixed
- Material baking called `texture_sheet_tools._texture_settings(scene)` after the helper had been extended to require the project config argument. It now passes an empty config object; the scene's imported `cpm_texture_settings` remains the authoritative per-sheet settings source.
- The material-bake rejection smoke now handles Blender 5.3's behavior of raising `RuntimeError` when an operator reports an ERROR and returns CANCELLED.
- The texture-grid aspect-ratio regression fixture previously used a 64x32 grid against a 128x64 image, which is a valid matching ratio. It now uses 64x64 to exercise the intended rejection path and asserts the invalid grid remains unchanged.

Commits:
- Source fix: `c03f1832ba1b90ceee56a1a9ed2e5dae45d71fc6`
- Material-bake test fix: `dabf2383f931ee06a755680d7937786a85470e5a`
- Aspect-ratio fixture correction: `ff08d030e5b66ee9ff5aa453e8b92aeb263972a7`
- Invalid-grid unchanged-state assertion correction: `abd49a1069b59f7bff221e85de8c0022909c063c`

### Blender 5.3.0 local runtime results
Using the supplied Blender 5.3.0 binary and the branch package with the material-bake source fix:
- Material bake: PASS. Animated-skin rejection leaves the original material and scene image references intact; successful Cycles bake creates a 64x64 RGBA skin, preserves partial alpha, updates CPM texture/faceUV data, retains the original material backup, and restores the render engine.
- Texture sheets/UV: PASS. Custom logical grids, invalid aspect rejection, 8192px limit, CPM-pixel UV offsets, box U/V/mirror editing, per-face UV edit/rotation/Auto UV/delete/copy, and protection of existing faceUV overrides.
- Model tree/diagnostics: PASS. Synthetic hierarchy selection and diagnostics report generation completed with no unexpected errors.
- Description/icon: PASS. Description metadata and unknown fields survive edits/export; 256x256 icon replacement/edit/removal and invalid-size rejection work.
- Safety profiles/keymaps: PASS. Custom profile create/edit/remove and all nine keymaps register and unregister.
- Animated texture regions: PASS on the prior exact-package run; skin/cape region authoring, unknown-field preservation, preview toggle, export and synthetic re-import completed.
- Death Claw: import 173 objects; export 150,566 bytes; ZIP integrity clean with 76 entries. A fresh import of that export also completed with 173 objects in the same Blender process. This confirms the earlier apparent re-import hang was slow animation serialization/import work, not a deadlock; no full semantic-diff claim is made from this run.

### Automated CI status
- Python syntax/package job passes.
- The Blender 5.3 CI job now downloads Blender successfully; previous failures were genuine test-fixture defects described above. The run for `abd49a1069b59f7bff221e85de8c0022909c063c` is the current full-suite run and must be checked before declaring the final package accepted.

### Remaining 1.0 boundaries
- Blender-native painting uses Blender's Image Editor paint workflow; it is not a clone of CPM's bespoke brush UI.
- Arbitrary mesh topology is rejected because CPM model elements serialize as supported cube geometry; rotated/scaled pivot editing and arbitrary untracked parent scale remain guarded.
- Continuous Minecraft runtime arbitration/rendering (property/command effects, priority/mustFinish sequencing, held items/effects/parrots) remains a preview approximation or external CPM runtime check.
- Live remote template fetch and embedded template texture preview remain separate verification/preview limitations.
- Android device usability/performance remains the user's device-side test and is not inferred from desktop Blender 5.3 tests.

This is a final-batch verification checkpoint, not yet the 1.0 release declaration. Close the remaining release gates and recheck CI before tagging/package delivery.


## Final-batch follow-up — operator registration and lifecycle regression

- Found that `CPMEditOffset` and `CPMEditMCScale` were implemented and displayed in the element inspector, but omitted from `element_tools.CLASSES`; Blender therefore never registered the operators. Added both classes to the registration tuple in commit `adb0224439d87e024832638289e7c76a39af7bd0`.
- Blender 5.3 local runtime check now passes both operators: offset edits synchronize CPM JSON, Blender location and position baseline independently; MC Scale updates mesh bounds around the original cube center and exports the CPM field.
- Ran the full New Classic/Slim and recent-project workflow against the supplied Death Claw fixture: import and recent-history tracking, dirty-state detection, New Classic (six roots, four-unit arms), save/export, New Slim (six roots, three-unit arms), Save, open recent, remove recent, and preservation of an unrelated Blender object all passed. Marker: `BATCH11B_NEW_PROJECT_RECENTS_PASS classic_roots=6 slim_roots=6`.
- The workspace regression's first export assertions were ordered before the later root-scale operation but expected already-scaled values. Corrected the pre-scale expected offset/position/size/MC Scale to the actual pre-root-scale values; later assertions continue to verify the doubled values after Apply Root Scale.
- Blender 5.3 raises `RuntimeError` for operators that report an ERROR and return CANCELLED. The nonuniform root-scale guard regression now explicitly accepts that Blender behavior and checks the intended rejection message.
- Exact branch CI is being rerun after these corrections. Do not mark the final suite accepted until the current Blender 5.3 job completes successfully.


## Final Batch 11B acceptance — Blender 5.3.0 — 2026-12-16

<badge>PASS</badge> Exact-branch GitHub Actions run `49724850950` completed successfully at commit `80ebcef0cfaa440b7264f80e90a2c3894a78b53b`.

- Python syntax/package job: PASS.
- Blender 5.3.0 integration job: PASS. All six runtime markers were present:
  - `BATCH11B_ANIMATED_TEXTURE_AUTHORING_PASS`
  - `BATCH11B_DESCRIPTION_ICON_PASS`
  - `BATCH11B_SAFETY_PROFILES_AND_KEYMAPS_PASS`
  - `BATCH11B_TEXTURE_SHEET_VALIDATION_PASS`
  - `BATCH11B_WORKSPACE_DIAGNOSTICS_PASS`
  - `BATCH11B_MATERIAL_BAKE_PASS`
- The test suite now exercises the previously unregistered offset/MC Scale operators, typed texture editing, root-scale conversion, nested-parent mesh/render scale, diagnostics, UV editing and material baking.
- Exact CI artifact ID: `16965094453`.
- Downloaded installable ZIP: `cpmproject-addon-1.0-candidate.zip`.
- ZIP size: 134,312 bytes. ZIP integrity: PASS.
- SHA-256: `100d331d1352be31367a50230551df96fa267146d2669d11cae6556d6c1c5bb6`.
- Re-tested that exact downloaded artifact locally in supplied Blender 5.3.0: material-bake fixture PASS; Death Claw-backed New Classic/Slim, dirty-state, save and recent-project workflow PASS.

The final-batch desktop acceptance gate is closed for Blender 5.3.0. This is a 1.0 desktop candidate; Android device testing and Minecraft in-game runtime equivalence remain separate, explicitly documented boundaries.
