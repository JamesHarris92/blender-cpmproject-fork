# CPM base-feature compatibility matrix

Reference: CPM source repository `tom5454/CustomPlayerModels`, pinned to release 0.6.28 commit `d7981b502b64916ca116b74d32d85d797f4e52c8`. The project codec reports `.cpmproject` version 1. This matrix is the acceptance checklist for Blender-native authoring parity; Minecraft-only runtime integrations are outside the Blender add-on scope.

**Status definitions**
- [x] Verified implementation and round-trip coverage exists.
- [~] Source data is retained/passed through, but is not yet editable as a Blender-native feature.
- [ ] Not implemented or not yet verified.
- [!] Requires format/runtime investigation or a fixture before implementation.

A feature is not complete merely because its JSON survives in an opaque Text datablock. Completion requires editable representation, export, and a round-trip fixture.

## Project container and metadata
- [x] ZIP container and `config.json` version 1 import/export foundation.
- [~] Unknown config fields retained through source-config preservation.
- [~] Unknown archive members retained byte-for-byte through archive-entry preservation (large base64 Text datablocks need mobile memory validation).
- [x] Atomic, validated export and duplicate-entry/path collision tests (Blender 5.3 Batch 6 fixtures).
- [x] Unsupported-version detection and clear compatibility report (version 1 only; errors reported by the import operator).
- [ ] Full preservation tests for every known project file.
- [~] New classic/slim project creation initializes six vanilla roots and a 64x64 editable skin; Open, Save, Save As and persistent recent-project history track paths and round-trip. Dirty-state fingerprints cover CPM geometry, transforms, UVs, Actions, editable JSON, images and project properties; opaque preserved archive payloads are excluded.

## Geometry, roots, hierarchy, transforms
- [x] Six vanilla roots: head, body, left/right arms, left/right legs import and new-project creation; Classic/default arms are 4 units and Slim arms are 3.
- [x] CPM custom roots: cape, left/right elytra, helmet/body/arms/leggings/legs/feet armor roots; all 12 known root types passed Blender 5.3 import/material/export fixtures.
- [~] Duplicate root IDs are matched by source element index and repeated imports are isolated by import-instance ID; complete unique `storeID` diagnostics remain.
- [~] Nested CPM hierarchy authoring: reparent, duplicate/delete subtrees, add child cubes, and template-generated nesting are implemented; deep rotated/custom-root stress coverage remains incomplete.
- [x] Native CPM Model Tree lists root and nested cube hierarchy and selects elements into the inspector; synthetic Blender 5.3 runtime selection/diagnostics fixture passed.
- [~] Position/rotation controls, supported leaf-cube box-size commit, child mesh/render scale, safe leaf pivot centering, separate CPM offset editing and CPM MC Scale geometry editing are implemented. Root scaling, nested-parent scaling and rotated/scaled pivot edits remain guarded; new offset/MC Scale controls await exact-artifact Blender 5.3 regression.
- [x] Mirror behavior and slim/default skin geometry (classic/default arms are 4 units; slim arms are 3; unknown skin types follow CPM default behavior).
- [x] Root editor visibility (`showInEditor`) and child hidden/editor-visibility state are separate CPM properties with Blender viewport/render controls and source-JSON export.
- [x] Root/child lock, names, name color and generated/template metadata are exposed through the inspector; hierarchy and template operations preserve their source metadata.
- [x] CPM cube face topology/winding and per-face UV rotation are preserved for supported six-quad cubes; geometry commit rejects topology changes instead of silently converting them.
- [x] Root groups and texture-sheet association; all 12 known CPM root types passed sheet-assignment fixtures.
- [x] Non-cube geometry / unsupported mesh reporting (topology, modifiers, Edit Mode vertex edits, and unsupported root scaling fail clearly rather than being silently lost).
- [~] Root and nested position/rotation edits round-trip. Native Apply Root Scale bakes positive uniform root scale into descendant positions, sizes, offsets, MC Scale and preserved per-face UVs. A typed CPM mesh/render scale editor now supports parent elements with nested children by updating the explicit CPM scale baseline; arbitrary parent object-scale deltas and nonuniform root scale remain guarded, with new operations awaiting Blender runtime verification.

## CPM element properties
- [x] Root `customPart`, `dup`, `storeID`, `showInEditor`, `locked`, `disableVanillaAnim`, `name` and `nameColor` controls are implemented and exercised through the element inspector/hierarchy fixtures.
- [~] Child base fields: `texture`, `color`, `pos`, `rotation`, `size`, `u`, `v`, `mirror`, `offset`, `mcScale`, `scale`, `rscale`. Texture/color, transform/box-size, U/V/mirror, offset, MC Scale and explicit mesh/render scale now have typed Blender controls, including for nested parents; new authoring operators still need exact-artifact Blender 5.3 regression.
- [x] Child `scale` (mesh scale) and `rscale` (render scale): separate editable properties, combined viewport preview, edit/export and unchanged-type preservation verified in Blender 5.3.
- [x] `textureSize` and `singleTex`: UV import matches CPM's ceil-rounded texture-box sizing, including zero-axis geometry and texture-size multipliers. A typed element dialog now edits texture enablement, textureSize, singleTex, recolor, glow and RGB color, regenerating UVs when box/singleTex mode changes; new dialog regression awaits Blender runtime.
- [x] Child render flags: `glow`, `recolor`, `hidden`, `singleTex`, `extrude` (including adding non-default properties absent from the source JSON). Texture/singleTex/recolor/glow/color now have a typed dialog with material-preview refresh; hidden/extrude remain direct inspector fields.
- [~] Child behavior: `itemRenderer` has a native enum for all eight CPM slots; `copyTransform` has a typed native editor for source `storeID`, position/rotation/scale axes, visibility, color, additive and multiplier, with unknown fields preserved and Blender preview-driver refresh. Runtime rendering remains approximate and new editor regression is pending.
- [x] Child `storeID`, lock and name-color controls plus nested-child hierarchy operations; subtree duplication assigns unique IDs and preserves parent links.
- [x] Per-face `faceUV` rectangles, face rotation, UV edit export and omitted-direction hidden-face semantics verified in Blender 5.3. A native panel now edits per-face start/end, rotation, Auto UV, delete and copy-to-all; new panel/runtime regression is pending.
- [~] Native per-face editor exposes `autoUV` and computes face rectangles from CPM cube dimensions using the audited direction rules; CPM editor/runtime behavior still needs exact Blender/CPM fixture verification.
- [x] `itemRenderer` slot authoring exposes all eight pinned CPM `ItemSlot` values in a native enum dialog; unknown existing values can be explicitly kept and export validates the selected slot. In-game rendering remains outside Blender preview parity.
- [~] Unknown future properties are retained through source JSON/archive preservation while known fields remain editable; not every unknown property has a native Blender control.

## Texture sheets and UV
- [x] Skin image import, packed image/material, UV-grid handling, and byte-exact untouched texture round-trip; edited PNG export avoids scene color management.
- [x] Skin custom-grid metadata, editable logical grids for all supported sheets, custom-grid aspect-ratio rejection, and the 8192px per-dimension limit passed Blender 5.3 runtime fixtures.
- [x] Cape sheet import/material, byte-exact untouched round-trip, and edited alpha-channel export/re-import verified in Blender 5.3.
- [x] Elytra sheet import/material association and byte-exact round-trip verified.
- [x] List icon sheet (8x8) import and byte-exact round-trip verified.
- [~] Optional armor1/armor2 sheet import and armor root-group material association verified; CPM-generated/default-sheet behavior still needs runtime comparison.
- [x] Per-element texture disable and `textureSize=0` flat-color preview/export/re-import verified; flat CPM RGB, recolor and glow flags survive.
- [x] Alpha links, smooth BLENDED transparency, recolor multiply preview, and glow emission preview passed Blender 5.3 full add-on fixture tests, including transparent/semitransparent/opaque samples and edited-alpha export/re-import. CPM 1.21.11 uses Minecraft entityTranslucent. In-game visual equivalence remains untested.
- [~] Base image materials and per-element glow/recolor material previews implemented, with a selected-object refresh control; other CPM render behaviors remain.
- [x] Non-destructive Cycles bake creates a new skin image from supported Principled-based material base colors and alpha, preserves existing unused skin pixels, converts rectangular UVs to faceUV, updates CPM texture fields and retains original materials as backups. Blender 5.3 runtime fixture passed animated-sheet rejection, RGBA/partial-alpha bake, material backup and render-engine restoration. Unsupported node graphs, non-rectangular UVs, modifiers and shape keys are rejected.
- [x] CPM 8192px limit and per-sheet custom-grid aspect validation passed Blender 5.3 runtime fixtures. Invalid images/grids are rejected without resizing or mutating the authored grid.
- [~] Texture-sheet panel exposes Blender Image Editor Paint/UV Editor handoffs, logical grid editing, CPM-pixel UV offset, box U/V/mirror editing, per-face UV editing and validation. Grid/UV operations passed Blender 5.3 runtime fixtures; Blender-native painting is used rather than recreating CPM's bespoke brush UI.

## Batch 4 progress (Blender 5.3.0)
- [x] Auxiliary texture sheets and model icon import/export tested with byte-exact preservation when untouched.
- [x] Edited cape/icon PNG export tested without color-management shifts.
- [x] Cape, elytra, and armor root-to-material assignments tested.
- [x] Recolor/glow preview refresh, all auxiliary sheet materials, template JSON preservation, alpha editing, and texture-disabled export/re-import passed Blender 5.3 fixture tests. Arbitrary shader baking and template-generated geometry/application remain deferred.

## Animation system
- [x] Animation documents support create/browse/duplicate/rename/delete across gesture, vanilla pose, custom pose, layer, value-layer, setup and finish families; metadata-only documents are still editable and unknown fields are preserved.
- [x] CPM animation families (`v_`, `c_`, `g_`) import to editable Actions/NLA and can be authored/exported; the Death Claw fixture created Actions for 66 animations.
- [x] Full known animation metadata is editable and exported: name/type, additive, duration, loop, interpolation, priority/order/group, property/command flags, layer controls/defaults, max value, value interpolation, must-finish and hidden-from-GUI.
- [x] Per-frame position, rotation, scale, visibility and color are represented as Blender Action channels and exported to CPM frame/component records; real-project untouched round-trip and edited export/re-import fixtures passed on Blender 5.3.0.
- [x] Blender Actions and muted NLA tracks are generated per animation/component object; 223 Actions/tracks were created for the Death Claw fixture.
- [x] `anim_enc.json` free skin layers/default values are exposed as editable Scene custom properties and written back; synthetic edit/export fixture passed.
- [x] StoreID resolution was verified on Death Claw: all 12,856 component records resolved with zero duplicate IDs across 170 imported objects. Native diagnostics report scans duplicate/missing/ambiguous IDs, copyTransform targets, mesh topology/modifiers, root/parent scale, editable JSON documents and texture sheets; synthetic Blender 5.3 diagnostics/report generation passed.
- [~] All seven audited CPM interpolation modes have a Blender-side evaluator and bake path; preview/baked F-curves remain approximations of continuous CPM runtime evaluation, and staged/loop/priority/property/command/layer runtime semantics are not equivalent.
- [~] Animated-texture preview is now initialized from imported `textures.*.anim` settings and can be refreshed live when regions are edited; skin/cape fixtures pass horizontal-strip/interpolation preview toggles, while every-sheet/runtime equivalence remains unverified.
- [x] Native animated-region authoring for skin/list_icon/cape/elytra: add/remove/reorder, frame time/count, display start/size, source start, horizontal/vertical strip and interpolation controls; bounds/overlap validation and unknown region/sheet-field preservation pass export/re-import tests.
- [x] Frame editor supports add/delete/copy/paste/reverse/clear/scrub and component editing; animation selector and Preview/Stop controls are implemented. Runtime rendering and Android usability remain separate limitations.
- [~] Animation test context exposes pose/gesture selection, progress controls, item-renderer slots, effects, parrots and custom-layer controls; actual Minecraft item/effect/parrot rendering and runtime arbitration are not reproduced.

## Project properties and player behavior
- [~] Raw config fields retained.
- [x] Skin type (default/slim) and custom-skin-type behavior (unknown values follow CPM's classic/default fallback).
- [x] Entity scaling and every `scalingEx` option have typed controls; CPM zero-disabled and per-option ranges are validated.
- [x] Render position, rotation and scale have editable vector controls.
- [x] First-person left/right hand position, rotation and scale have editable vector controls.
- [x] Project toggles, skin type, model ID and duplicate-dependent `removeArmorOffset` are editable and exported.
- [x] CPM property ranges and defaults were compared with `PropertiesLoaderV1` and `ScalingOptions` from pinned 0.6.28 source; unknown `scalingEx` and hand fields remain preserved.
- [x] Global CPM OFF/LOW/MEDIUM/HIGH and custom safety profiles are editable/persisted in Blender preferences and used by the safety workflow; friend/player/server overrides are Minecraft-runtime-specific and excluded.
- [~] Blender-native CPM authoring keymaps: nine geometry/visibility/lock/pivot and animation copy/paste operators are configurable in Blender Keymap preferences; camera/mouse/gizmo modes remain Blender-native or unimplemented.

## Descriptions, tags, templates
- [x] Description, tag, and template JSON documents are exposed through Scene custom properties and retained as editable Text datablocks; unknown document fields are preserved.
- [x] `description.json`: name, description, camera zoom/look/position, and copy-protection mode map to Scene properties and export while preserving unknown fields.
- [x] Native Description panel exposes name, description, exact CPM copy-protection values and preview-camera controls; full `description.json` Text editing remains available and unknown fields survive UI synchronization/export.
- [x] Model icon authoring: replace with validated 256x256 PNG, edit in Blender's Image Editor, remove optional icon, and export/re-import; invalid dimensions are rejected and existing icons remain intact.
- [x] `desc_icon.png`: exact 256x256 import/export, validated replacement, Image Editor editing and explicit removal; invalid-size source icons remain preserved until replaced.
- [x] Tag JSON categories map to editable Scene JSON properties and round-trip with unknown fields preserved.
- [x] `templates.json` definitions and `template_settings.json` texture/argument/display-element data are editable and exported; argument parts and displayElems are linked to Blender objects by storeID.
- [x] `template_settings.json`: texture setting, argument types/data, display element IDs and per-argument part IDs are editable and round-trip tested.
- [~] HTTPS template retrieval, typed arguments, nested geometry generation/regeneration, local template conversion and stable storeID part/display assignment are implemented; live HTTPS fetch was not verified due DNS limits, and embedded template textures are preserved but not decoded for Blender preview.
- [x] Copy-transform effect settings and source/destination references; position/rotation/scale, visibility and color preview fixtures pass (including legacy `r` and editor `color` aliases).

## Batch 3 Blender 5.3 validation
- [x] Real Death Claw project unedited round-trip: zero semantic `config.json` differences, exact original `skin.png` bytes, and all non-config file payloads preserved.
- [x] Edited skin export: a one-pixel edit changes only that pixel; no scene color-management conversion is applied.
- [x] Synthetic fixture: `singleTex`, `textureSize > 1`, zero-axis single-texture sizing, non-default `scale`/`rscale`, valid `itemRenderer`, valid `copyTransform`, UV edits/rotation and hidden-face edits all survived export and re-import.
- [~] `itemRenderer` and `copyTransform` are file-format compatible directives; Blender does not reproduce CPM's in-game rendering/animation effects. CPM runtime loading remains an external end-to-end check.

## Validation and release gates
For each feature group:
1. Build or obtain a CPM-generated fixture that exercises it.
2. Import to Blender and verify editable data/scene behavior.
3. Modify a representative value in Blender.
4. Export and validate the CPM JSON/archive structure.
5. Re-import and compare semantics, not just file bytes.
6. Open/run the result in CPM where the feature requires runtime behavior.
7. Test Blender 5.3 Android memory and UI behavior before calling it mobile-ready.

**Current conclusion:** the add-on has native Blender authoring workflows across project lifecycle, hierarchy/geometry, textures/UV, animation, templates/tags, descriptions/settings, safety and diagnostics. Remaining `[~]` rows are explicit format/runtime approximations or unsupported edge cases, not unimplemented core workflows. Blender 5.3 desktop acceptance is separate from Android device validation and Minecraft in-game runtime equivalence.


## Batch 4 acceptance result (Blender 5.3.0)
- [x] Exact branch add-on package from CI artifact passed real Death Claw import → export → re-import (170 meshes; no missing file payloads; unchanged skin PNG byte-identical).
- [x] Synthetic full Batch 4 project passed untouched-asset preservation, all six sheet material alpha modes, cape/elytra/armor root mapping, alpha edit round-trip, texture=false/textureSize=0 with recolor+glow, editable template JSON, and custom-grid preservation/aspect-ratio guard.
- [~] CPM runtime visual comparison remains outstanding. Arbitrary Blender shader baking, template link resolution/generated geometry, and texture animation playback are deferred; opaque source metadata is preserved but those effects are not simulated.

**Batch 4 status:** implemented texture/material and template-document preservation scope is accepted on Blender 5.3.0. This does not claim full CPM feature completeness or in-game render equivalence.


## Batch 5 continuation (Blender 5.3.0)
- [~] Animation selector and Preview/Stop controls added to the CPM sidebar; selection activates only the chosen animation's NLA tracks.
- [~] Non-destructive animated-texture preview added for configured sheets; tests verified source image pixels and byte-exact export remain unchanged while preview is enabled.
- [~] Supported interpolation metadata maps to Blender preview keyframe modes; this is an approximation, not CPM runtime equivalence.
- [x] Export now builds per-Action F-curve lookup maps once and reuses them during frame/component sampling, avoiding repeated collection searches in the inner loop. Exact source compile/package CI passed on commit `bf1e847`; full Blender regression and measured before/after profiling are still required.
- [ ] Full regression suite against the optimized exact branch source, measured import/export/memory profiling, lifecycle cleanup tests, and Android usability validation.


## Batch 5 continuation — latest Blender 5.3 validation
- [x] Exact CI artifact installs and enables through Blender's add-on installer; package layout and cache-file exclusions fixed in workflow run 245, commit `41e5f98a3d8d9ccf9f932a295a0cd43c4fa7d073`.
- [x] Synthetic edit/export coverage: transform, visibility, color, animation priority, and `anim_enc.json` settings.
- [x] Synthetic edge coverage: duplicate/unresolved/malformed IDs, zero-duration multi-frame clips, and supported interpolation mapping.
- [x] Horizontal and vertical animated-texture preview fixtures; original image pixels remain unchanged and base texture is restored when preview is disabled.
- [x] Registration lifecycle, Preview/Stop operators, and texture handler idempotency/removal.
- [x] Stress fixture: 223 Actions, 66 animation files, 51 storeIDs, 12,856 component records. Untouched animation JSON semantics preserved; all edited Actions exported.
- [x] Measured synthetic export optimization against pre-optimization artifact `0462bf1`: unchanged export 14.231 s → 0.655 s (~95.4% faster); all-actions-edited export 15.199 s → 2.212 s (~85.4% faster). Peak RSS 306,484 KB → 308,296 KB (~0.6% higher). These figures are synthetic stress results, not real-project measurements.
- [ ] Real Death Claw regression and profiling against the latest installed package; test model was not included with the Blender upload.
- [ ] Android usability/performance validation.


## Batch 5 follow-up — installable artifact and operator-path integration
- [x] Final CI artifact is directly installable in Blender (folder structure preserved; generated Python cache files excluded); workflow run 249 passed on `34d9e55`.
- [x] Full minimal-project operator path: installed add-on import → animation/metadata/encoding edits → export → unknown binary payload byte-exact preservation → re-import and verify edited animation values.
- [ ] Real Death Claw regression/profile against the latest artifact; Android usability validation.


## Batch 5 final acceptance — Blender 5.3.0
- [x] Latest exact artifact installs and enables in Blender 5.3.0; CI run 254 passed on commit `4382d29`.
- [x] Real Death Claw untouched round-trip: 173 objects, 223 Actions; 76 payloads retained, 75 byte-identical, config semantically identical, skin PNG hash unchanged; zero animation ID/record validation errors.
- [x] Real Death Claw edited Action + priority exported and re-imported. Only intended JSON paths changed after per-curve baseline preservation.
- [x] Per-F-curve baseline signatures prevent unrelated channels in a modified Action from being rewritten.
- [x] Synthetic edits to transforms, visibility, color, metadata, and animation encoding; duplicate/unresolved/malformed ID diagnostics; zero-duration frames; interpolation; vertical texture preview; handler lifecycle.
- [x] Stress fixture: 223 Actions / 12,856 records; unchanged export 0.674 s; all Actions edited export 1.804 s.
- [ ] Android device usability/performance validation.
**Batch 5 is accepted for the Blender 5.3.0 target.** Android validation remains pending.


## Batch 6 continuation — implementation and regression status (2026-12-13)

- [x] Unknown non-custom root IDs are flagged Empty placeholders; invalid `customPart` and duplicated-root types are rejected before scene mutation.
- [x] Repeated imports use unique import-instance IDs; root export and animation import/export are isolated to the active project instance.
- [x] Root and child non-default properties can be added on export without inventing absent default-valued keys; unchanged scalar types are retained.
- [x] Empty `modelId` clears the field on export.
- [x] CPM ZIP preflight rejects duplicate paths, traversal/absolute paths, encrypted entries, symlinks, and excessive entry counts before scene mutation.
- [x] CPM config preflight checks version 1, positive finite skin dimensions, hierarchy node types, depth and element-count limits.
- [x] Export is written in the destination directory, reopened and validated, then atomically replaces the destination; failed validation leaves the previous destination intact.
- [x] CPM default `removeArmorOffset` behavior follows whether duplicated roots exist.
- [x] Real Death Claw regression on exact Batch 6 CI artifact: 170 objects, 223 Actions, 150 Text datablocks, 3 images, 3 materials; all non-directory archive payloads retained; config and editable JSON semantically identical; all other payloads byte-identical.
- [x] Synthetic fixtures cover custom roots, duplicate IDs, repeated-import isolation, new properties, default-property preservation, scalar types, animation isolation, mesh edit guard, uniform root scale application/nonuniform guard, explicit parent scale with nested child export, skin type, archive safety, config validation, atomic export, and icon sizing.
- [x] Nested root/child/grandchild position and rotation edits round-trip; nested-parent scaling is rejected until CPM parity is verified.
- [x] Description, tag, template, animation-encoding, and animation document schemas are validated on export; malformed documents are rejected before replacing the destination.
- [x] Edited entity/scalingEx values are range-checked, first-person hand vectors are finite-checked, and empty settings JSON clears optional config objects.
- [x] `copyTransform` metadata is schema-validated and unresolved/ambiguous storeID references are reported; `itemRenderer` values are checked against CPM slot names while unknown existing values are preserved.
- [x] `copyTransform` position, rotation, and scale channels preview through Blender drivers, including source animation updates; export preserves the target's underlying base transforms.
- [~] `copyTransform` visibility/color preview is implemented but still needs exact material-mode/runtime comparison; actual itemRenderer visual rendering remains outside Blender preview.
- [~] Template definitions/settings are structurally validated but external template loading and generated geometry remain limited; tags and description JSON have native authoring; copyTransform has native typed authoring/preview, while full parent-scale semantics remain outstanding.
- [ ] Android Blender 5.3 performance/usability validation for Batch 6.

- [x] All 12 CPM-defined custom root types passed Blender 5.3 import, root material/sheet association, and untouched export fixtures.
- [x] Omitted project-wide defaults (skin type, offset/glow toggles, scalingEx, firstPersonHand, and texture settings) are no longer invented on untouched export; original default-valued keys remain when present.

- [x] Animation stress regression: 223 Actions, 12,856 component records, 66 animation files, 173 objects; ~2.07 s import, ~0.67 s unchanged export, ~1.78 s export after all Actions were edited, ~305 MB peak RSS.


- [~] `copyTransform` preview accepts both CPM's legacy `r` and serializer `color` copy-color flag spellings; visibility preview and full material-mode parity remain incomplete.


## Batch 6 exact-artifact acceptance (Blender 5.3.0)
- [x] CI artifact from run 339 passed ZIP integrity and Blender headless import/export on the supplied Death Claw model: 173 objects, 223 Actions, 150 Text datablocks, 223 visibility curves; 76 archive entries retained; semantic config identical; every non-config payload byte-identical.
- [x] Dedicated copyVis fixtures: static visibility, parent/hidden state, direct Action and NLA visibility sampling, and hide-to-show playback.
- [x] Dedicated copyColor fixtures: flat, recolor, textured non-recolor, textured glow, source color changes, and shared-material isolation.
- [x] Description/tag/template native Scene property edits exported with unknown-field preservation; template displayElems and per-argument parts membership round-trip by storeID.
- [x] Invalid description/template settings rejected; handler registration/unregistration lifecycle verified.
- [~] External template URL resolution and execution of remote/custom geometry generators remain unsupported; existing generated elements and their template membership are imported/exported.
- [~] Android runtime, memory, rendering, and UI behavior have not been validated. The full sidebar GUI redesign remains the next stage.

**Batch 6 scope result:** import/export, editable project documents, copyTransform preview, validation, archive safety, and measured real-project round-trip are accepted on desktop/headless Blender 5.3.0. This does not mark the entire CPM feature matrix complete.

## Batch 7 progress — first UI and hierarchy milestone (2026-12-13)
- [x] Editable CPM Element Properties sidebar for imported roots and cube children.
- [x] Root and child identity, metadata, rendering flags, scale properties and advanced JSON fields surfaced in Blender UI.
- [x] Safe subtree duplication with fresh unique storeIDs and independent mesh copies.
- [x] Exact installable ZIP tested through Blender Preferences; Death Claw import/export and 147-element subtree duplication round-trip passed on Blender 5.3.0.
- [ ] Create-element workflow, rename/reparent/lock/visibility operations, full property inventory, root/nested scale parity, and geometry fixtures remain outstanding.
- [ ] Android installation/UI/performance validation remains outstanding.


## Batch 7B progress — hierarchy operations acceptance (2026-12-13)
- [x] CPM visibility toggle writes root `showInEditor` and child `hidden` to the correct source JSON fields.
- [x] CPM lock toggle updates CPM metadata and Blender selection locking.
- [x] Reparent operator preserves world transform and rejects ancestor/descendant cycles.
- [x] Rename operator synchronizes Blender object name, `cpm_name`, and source JSON.
- [x] Delete operator removes a selected CPM subtree and compacts sibling indices.
- [x] Exact CI-produced installable artifact installs/enables in Blender 5.3.0 Preferences.
- [x] Death Claw runtime checks passed for visibility, lock, reparent, rename, subtree duplicate, subtree delete, export and re-import.
- [ ] Create-element authoring, complete geometry/pivot tools, and root/nested scale parity remain open.
- [ ] Android install, UI and performance validation remain open.

- [x] Root Element Properties panel now exposes explicit visibility and lock controls; both were exercised against the Death Claw fixture and their CPM source JSON fields verified.

## Batch 7C/7D acceptance — CPM cube creation (Blender 5.3.0)
- [x] Create a CPM cube beneath an imported root or element.
- [x] Author element name and independent width/height/depth through a creation dialog.
- [x] Assign a fresh storeID and initialize CPM source JSON, hierarchy order, mesh signature, UV baseline, face-visibility baseline, and transform baselines.
- [x] Verify non-unit dimensions (2 × 3 × 4) in exported config.json.
- [x] Install exact CI artifact through Blender Preferences, enable add-on, import Death Claw, create element, export, and re-import in a fresh Blender process.
- [x] Verify created element appears once in exported hierarchy and survives re-import under the selected parent.
- [~] Arbitrary Edit Mode topology/vertex authoring, rotated/scaled pivot editing, nonuniform root scale and arbitrary untracked parent object-scale deltas remain unsupported; positive uniform root scale and explicit CPM mesh/render scaling on nested parents have dedicated apply paths.
- [ ] Android install/runtime/performance tests are deferred to user device testing.

## Batch 7E acceptance — rectangular CPM geometry editing (Blender 5.3.0)
- [x] Store per-element face topology baselines at import and creation.
- [x] Commit edited axis-aligned box vertices into CPM size and offset fields without changing face order or UV association.
- [x] Correctly map Blender local X/Z/-Y to CPM coordinates.
- [x] Account for mcScale when deriving CPM dimensions.
- [x] Verify Death Claw box resizing/offset edits survive export and fresh-process re-import.
- [x] Verify mcScale=0.5 box edit survives export and fresh-process re-import.
- [x] Reject changed face topology instead of silently exporting invalid geometry.
- [~] Arbitrary topology, bevels, non-box geometry, and pivot/origin editing remain unsupported.

## Batch 7F acceptance — CPM scale authoring (Blender 5.3.0)
- [x] Apply CPM mesh scale and render scale to the Blender viewport.
- [x] Update import-scale baseline to prevent duplicate scaling during export.
- [x] Export newly authored non-default scale/rscale keys even if absent in original element JSON.
- [x] Verify scale/rscale JSON export without modifying base cube dimensions.
- [x] Verify fresh-process re-import restores the combined scale vector.
- [~] Parent scaling with descendants remains guarded pending correct nested-transform semantics.

## Batch 7G acceptance — CPM pivot centering (Blender 5.3.0)
- [x] Center a leaf CPM cube pivot and synchronize CPM pos/offset.
- [x] Preserve world-space vertices through export and fresh-process re-import for zero-local-rotation/unit-scale elements.
- [x] Reject unsupported rotated/scaled elements and shape-key meshes.
- [~] Rotated/scaled pivot support remains outstanding; arbitrary topology remains unsupported.

## Batch 8A acceptance — UV restore and face visibility
- [x] Persist CPM skin grid dimensions from config.json for authoring tools.
- [x] Restore standard cube UV mapping from source CPM u/v/size/mirror fields.
- [x] Restore singleTex UV mapping and apply faceUV overrides.
- [x] Restore per-face hidden state and refresh UV/visibility baselines.
- [x] Verify standard, faceUV, and synthetic singleTex paths in Blender 5.3.0.
- [x] Verify export and fresh-process re-import of Death Claw after UV restoration.
- [~] Blender Image Editor paint/UV Editor handoffs, editable per-sheet logical UV grids, CPM-pixel UV offset, native U/V/mirror box-UV dialog and per-face UV editor (rectangle, rotation, Auto UV, delete/copy) are implemented; dedicated CPM drawing tools and non-destructive material baking remain outstanding, and the new UI smoke is not yet runtime-verified.

## Batch 9A–9C acceptance progress — animation document authoring (Blender 5.3.0)
- [x] Create a new animation document with unique path, metadata defaults, and configurable initial frame count.
- [x] Include editable Text-only animation documents in the animation browser.
- [x] Duplicate animation JSON with independent Action copies and NLA tracks.
- [x] Edit animation metadata including group and synchronize imported Action metadata.
- [x] Scale keyframe/handle timing and NLA strip endpoints when animation duration changes.
- [x] Death Claw test: duplicate a five-Action animation; edit duration and group; export and fresh-process re-import.
- [x] Death Claw test: create a four-frame animation document, edit metadata, export and fresh-process re-import.
- [~] Empty-frame document creation is not component/keyframe authoring; frame editor, exact interpolation, staged relationships, property/command channels and CPM test environment remain outstanding.
- [ ] Android usability/performance validation remains deferred to user device testing.

## Batch 9D acceptance progress — frame-list editing
- [x] Frame index navigation for selected CPM animation.
- [x] Add a frame after the current frame, copying its component data.
- [x] Delete selected frame while preserving at least one frame.
- [x] Copy/paste complete frame data through a scene clipboard.
- [x] Reverse frame order and preserve selected-frame identity.
- [x] Clear selected frame components.
- [x] Blender 5.3.0 Death Claw synthetic frame-list regression, export and fresh-process re-import.
- [~] Component-level editing, paste-to-all, mirror, frame scrubbing, exact interpolation and CPM test environment remain outstanding.

## Batch 9 final acceptance — 2026-12-14

- [x] Animation browser and document lifecycle: create, duplicate, rename, delete; all supported animation families.
- [x] Safe setup/finish stage linking, rename propagation, duplicate-link preservation and base-delete protection.
- [x] Complete exposed metadata editor, including group, float layer defaults, duration scaling and Action metadata sync.
- [x] Frame-list operations: add copied/empty, delete, copy, paste, reverse, clear and frame scrubbing.
- [x] Component authoring: add selected element, edit transforms/color/visibility, copy/paste current/all frames, mirror, delete current/all frames.
- [x] `anim_enc.json` free skin layers/default values with unknown-field preservation.
- [x] CPM interpolation bake: constant, linear, trig and natural-spline single/loop variants; rotation wrap handling.
- [x] Test panel: vanilla pose, left/right held-item pose, effects, parrots, custom layer toggles and value-layer sliders.
- [x] Test-preview transform snapshot/restore and export isolation while CPM NLA tracks are active.
- [x] Death Claw Blender 5.3.0 regression, all interpolation modes, export and fresh-process re-import.
- [x] Large animation stress test: 1,000 CPM frames / five Actions / 1,441 samples in ~1.13 seconds in the test environment.
- [x] CI syntax/package validation and exact-branch installable artifact.

**Final tested commit:** `796f2a2beb9a4b6b246770eed44295ddc03eba64`  
**Artifact SHA-256:** `c6d9cd3588b674f3a963286dfffa541e3978a302f0d5514cf949a6535fa2f41a`

**Status:** Batch 9 Blender authoring implementation accepted. The runtime-only limitations documented in `docs/BATCH9_HANDOFF.md` remain preview approximations/preserved-only, and Android validation is deferred. Do not mark Minecraft runtime parity or Android readiness as complete.

## Batch 11A acceptance — project/player settings and safety (Blender 5.3.0)
- [x] Native dialog exposes every project property in CPM 0.6.28 `PropertiesLoaderV1`: skin type, entity scaling, all 24 non-entity `scalingEx` values, render position/rotation/scale, left/right first-person hand position/rotation/scale, model ID and all CPM project toggles.
- [x] Scaling option keys, zero-disabled semantics and health's 0.1–4 range were checked against upstream `ScalingOptions`; other scaling options use CPM's 0.01–10 range when enabled.
- [x] Unknown `scalingEx` and first-person hand fields survive dialog edits and export.
- [x] Export records compressed project size in KiB; the safety report applies CPM 0.6.28 MEDIUM/LOW/NONE thresholds for animated textures, largest CPM texture dimension, model element count and compressed export size.
- [x] Animated texture detection reads `config.json` texture-sheet `anim` metadata; it does not infer from animation documents.
- [x] Death Claw Blender 5.3.0 smoke: import 173 objects; edit settings; export; assert edited settings and unknown fields in config.json; verify export-size measurement; verify safety report and synthetic animated-texture detection; register/unregister.
- [x] CI syntax compilation and exact-branch package validation passed.
- [~] Safety estimate is based on the last completed export size; edits after export require exporting again to refresh the measured size. This report is a CPM editor-safety estimate, not Minecraft runtime validation.
- [ ] Global/friend/player/server safety-profile management and keybind settings remain for Batch 11B.



## Final Batch 11B verification checkpoint — 2026-12-16

- [x] Blender 5.3 material-bake runtime regression: animated-sheet safety rejection, RGBA output, partial alpha, UV export metadata, original material backup and render-state restoration.
- [x] Blender 5.3 texture-sheet/UV runtime regression: logical grids, aspect mismatch, 8192px guard, CPM-pixel offsets, box UV/mirror, per-face rotation/Auto UV/delete/copy and override protection.
- [x] Blender 5.3 synthetic Model Tree and Validation/Diagnostics runtime regression.
- [x] Blender 5.3 description/icon and safety-profile/keymap runtime regressions.
- [x] Blender 5.3 animated-region runtime regression for skin/cape, unknown metadata preservation, preview toggles, export and synthetic re-import.
- [x] Death Claw import/export: 173 objects; 150,566-byte output; 76 ZIP entries; ZIP integrity clean. A fresh import of the output also completed with 173 objects in the same process.
- [ ] Final CI run against the exact branch HEAD must pass before publishing the 1.0 candidate artifact.
- [ ] Android device validation remains the user's separate device-side release gate.

