# Batch 7 handoff — element inspector milestone

Updated: 2026-12-13
Repository: https://github.com/JamesHarris92/blender-cpmproject-fork
Branch: rebuild/six-batch
Implementation commit: 5fb3681b8f0ac84100ca892b7a3b40471d1f2831
Documentation commit: b7238728a277a81ce3cba67932796d3cabc307b3
Upstream parity target: CPM 0.6.28 (see docs/CPM_0.6.28_PARITY_AUDIT.md)

## Implemented

- Added an Element Properties panel under the CPM sidebar.
- Panel automatically appears for imported CPM root and child elements.
- Root controls expose CPM name, storeID, name color, editor visibility, lock state, vanilla-animation disable, custom-part and duplicate-root flags.
- Added a Duplicate CPM Element operation. It duplicates the selected cube and its entire descendant hierarchy, assigns fresh non-colliding storeIDs, preserves parent relationships and copies mesh data independently.
- Child controls expose CPM name, storeID, editor visibility, lock state, name color, mesh scale, render scale, texture enablement/size, color, glow, recolor, hidden, single-texture, extrude, item renderer, per-face UV JSON and copyTransform JSON.
- Position and rotation controls are exposed for roots and children; child preview scale is exposed separately.
- Source JSON preservation and existing export validation remain the mechanism for retaining/validating advanced JSON data.

## Exact build and tests

Build: cpmproject-addon-batch7-hierarchy-tools.zip
SHA-256: 74bf85ad52c47de3b3e96c7cbfa878b01a786fd2a56b3d1d102b771144e44293

Tests run with Blender 5.3.0 headless:
- Add-on ZIP installed using Blender's Preferences add-on installer.
- Installed module enabled successfully.
- New sidebar panel registered successfully.
- Real Death Claw project import: 173 objects, 223 Actions, 150 Text datablocks.
- Selected child element passes panel polling and exposes all 18 expected editable metadata controls.
- Fake-layout property draw smoke test exercised all 18 property bindings.
- Duplicated a 147-element nested subtree from the Death Claw project; every copied element received a unique storeID and retained its parent-child structure.
- Exported the duplicated subtree and verified all 147 new storeIDs and elements were present in config.json.
- Installed and enabled the exact milestone ZIP using Blender Preferences, then disabled it cleanly.
- Real Death Claw export succeeded.
- Config semantic comparison passed.
- All non-directory archive members retained; 76 file payloads present in both archives; every non-config payload byte-identical. The source archive contains one directory entry that the exporter omits.
- Add-on unregister lifecycle passed.
- GitHub Actions source validation passed: run 49118933549.

Import time in the first inspector regression: 7.222 s.
Export time in the first inspector regression: 1.686 s.
The install/duplicate-subtree test also passed with the 147-element copy.

These are desktop/headless Blender 5.3.0 results. No Android UI, performance, or install test has been performed.

## Next work

Continue Batch 7:
1. Add safe hierarchy operations (create/rename/reparent/lock/visibility); subtree duplication is now implemented and tested.
2. Complete source-versioned root/child property inventory and missing field bindings.
3. Resolve root and nested scaling through CPM-compatible transform math; retain guards until round-trip fixtures pass.
4. Add real geometry fixtures and tests for pivots, offsets, rotations, nested transforms, and custom roots.


## Follow-on hierarchy tools — 2026-12-13

Implementation commit: dac7adfcc5c0b64eda1bbb76d85f8ed791e57b8d

Added to the CPM sidebar:
- Visibility toggle writes the CPM hidden flag into the element source JSON and applies Blender viewport/render visibility.
- Lock toggle writes CPM lock metadata and applies Blender's selection lock.
- Reparent operation accepts one selected child and an active CPM parent from the same import; it preserves the child's world transform and rejects ancestor cycles.

Validation:
- GitHub Actions source validation for dac7adfcc5c0b64eda1bbb76d85f8ed791e57b8d completed successfully.
- These new operators have not yet been exercised in Blender runtime or round-trip tested. The earlier ZIP and desktop tests above apply to commit 5fb3681, not this follow-on commit.
- No Android test has been performed.

Known caution: reparent currently updates Blender parenting and cpm_index while preserving the visual world transform. The source JSON transform conversion and CPM export hierarchy semantics still require a real-project round-trip test before this operation is considered fully parity-safe.


Follow-up correction in 1034135fce7b56e1d9bab2e71f5f566c171a5bfb: root visibility now toggles CPM's `showInEditor` / `cpm_root_show_in_editor` field, while child visibility continues to toggle `hidden` / `cpm_hidden`. This avoids exporting a non-CPM hidden field for root elements. CI validation was queued at handoff update time; runtime verification remains outstanding.


## Batch 7B — hierarchy editor operations and installable package — 2026-12-13

Implementation commit: 5454877fc4589c842c1c48f8ec21efd04e50d161
Packaging correction commit: 38921a3e6f1ccb3bffd475ba5986bca647b7a72f
CI source validation: run 357 completed successfully.

Added:
- Apply CPM Name dialog; updates Blender object name, cpm_name, and source JSON name together.
- Delete CPM Element; deletes the selected CPM element and CPM-owned descendants, then compacts sibling cpm_index values.
- Sidebar exposes rename and delete alongside duplicate, visibility, lock, and reparent.
- Fixed CI artifact folder naming to use importable Python module name `blender_cpmproject_addon`. The CI artifact is now directly installable in Blender Preferences.

Exact CI artifact:
- File: cpmproject-addon-batch7b-ci.zip
- SHA-256: 82413c8d610a2f236c7c46343cf4d66afda1d7e58ba040341618e8ea7c070dc0

Runtime test on Blender 5.3.0 using the exact CI artifact:
- Preferences installer installed the ZIP and enabled module `blender_cpmproject_addon`.
- Imported the supplied Death Claw project (173 total scene objects; 170 CPM child-source objects).
- Tested child visibility toggle and source JSON synchronization; toggled back.
- Tested lock toggle and Blender hide_select; toggled back.
- Reparented a CPM child to a non-descendant CPM element, confirmed its world matrix remained unchanged.
- Renamed a CPM element and verified the source JSON name.
- Duplicated a 4-element CPM subtree; checked unique storeIDs.
- Deleted that 4-element duplicate subtree; verified its IDs were removed.
- Exported successfully; archive validation found 76 members and six top-level config elements.
- Re-imported the exported project successfully (170 CPM source objects).
- Add-on registration and runtime operator calls passed.

Limitations:
- This is Blender 5.3.0 desktop/headless validation, not Android validation.
- Reparent has been exercised and round-tripped on Death Claw, but broader fixtures for custom roots, deep rotated hierarchies, and parent scale remain outstanding.
- Root/nested scaling and full geometry/pivot authoring are still open Batch 7 work.
- Batch 8–11 parity is not yet complete.


## Root inspector controls — 2026-12-13

Implementation commit: 49b5ae0275203af11e5be060e22e72abfd99f2c8
CI run 360 passed.

The root Element Properties panel now exposes explicit Toggle Visibility and Toggle Lock controls, matching the child-element controls. Root visibility writes CPM `showInEditor`; root lock writes CPM `locked`.

Exact CI artifact:
- `cpmproject-addon-batch7b-root-controls.zip`
- SHA-256: `8212d8b299e298411dd0c50a15d30f5f596f33f7d4db0a24f3a5290e84a529a1`

The exact artifact was installed/enabled through Blender 5.3.0 Preferences. Root visibility and lock were toggled and restored, with source JSON assertions. The full child visibility/lock/reparent/rename/duplicate/delete test suite and Death Claw export/re-import were rerun and passed. No Android test.


## Batch 7C/7D — CPM cube authoring — 2026-12-14

Latest implementation commit: 72923000d85bc57a76ca12797299974a75c72323
CI run 363 passed; exact-source installable artifact produced.

Added:
- Add CPM Cube action available when an imported root or child is selected.
- Dialog for element name and independent width, height, and depth values (0.001–256).
- Uses the add-on's existing CPM cube builder, preserving its expected six-quad cube topology and face/UV layout.
- Initializes fresh unique storeID, CPM source JSON, display/render metadata, mesh/UV/face-visibility baselines, import transform baselines, and sibling hierarchy index.
- New cube is created at the selected parent's local origin so its initial transform matches the zero position/offset/rotation in source JSON.
- Root and child inspectors both expose Add Cube.

Exact CI artifact:
- `cpmproject-addon-batch7d-cube-dimensions.zip`
- SHA-256: `f4722b2f23306c3c82b1e13c753a29634267a9714f77c912210c3a061a610e99`

Blender 5.3.0 desktop/headless tests against the exact artifact:
- Preferences installation and add-on enable succeeded.
- Imported Death Claw and created a child cube under the selected root.
- Verified 8 vertices, 6 quad faces, fresh storeID 6, and CPM metadata/baselines.
- Created non-unit dimensions (2 × 3 × 4) and verified those exact dimensions in exported config.json.
- Export succeeded; the created element was present exactly once in the config hierarchy.
- Fresh Blender process installed the same artifact and re-imported the exported project; created cube, parent relationship, and storeID were retained.
- GitHub Actions Python source compilation and packaging passed.

Remaining Batch 7 work:
- Full edit-mode geometry authoring and safe topology conversion.
- Pivot/origin editing with correct CPM offset math.
- Complete scale/transform semantics for nested elements and roots.
- More complex rotated/deep hierarchy regression fixtures.

Android validation is intentionally deferred to the user's own device testing.

## Batch 7E — safe box geometry authoring — 2026-12-14

Implementation commits:
- 56852c701c68cc2806a9d46b0d6206059815ceed — store original child face topology.
- b50c5182642c494495fea4bd6b31451d9341688a — add Commit Box Geometry operator and inspector control.
- CI run 367 passed; exact CI artifact tested.

Added:
- Commit Box Geometry converts vertex edits on an original CPM cube into CPM size and offset values.
- Accepts only the original six-quad topology and an axis-aligned rectangular box with exactly eight corner vertices.
- Preserves face order and UV mapping; refuses topology changes and non-box geometry rather than exporting lossy data.
- Converts CPM axes correctly (Blender local X/Z/-Y) and accounts for mcScale.
- Updates source JSON and mesh baseline together so export recognizes the intentional geometry edit.

Exact CI artifact:
- `cpmproject-addon-batch7e-geometry-commit.zip`
- SHA-256: `2d7f1add4c37c84ed5266813c170868a0e3ea8894c3dffe194b815f0627e4268`

Blender 5.3.0 desktop/headless tests against exact artifact:
- Preferences install and add-on enable passed.
- Death Claw body.001 geometry reshaped to width 12 and shifted locally; operator wrote size.x=12 and offset.x=-3.
- Exported config contained the updated geometry values; a fresh Blender process re-imported the archive and reproduced width 12.
- mcScale fixture belly_upper (mcScale 0.5) reshaped; size.x=16.375 and offset.x=-7.1875 exported correctly; fresh re-import reproduced the expected 16.875 Blender-space width (including mcScale).
- Removing a face from the original topology was rejected with the expected guard message.
- CI Python compilation and exact-source ZIP packaging passed.

Scope remains deliberately limited to axis-aligned rectangular CPM cube geometry with unchanged face topology. Arbitrary mesh topology, bevels, non-box shapes, and pivot/origin editing remain outstanding. Android testing is deferred to the user.

## Batch 7F — CPM scale preview and export — 2026-12-14

Implementation commits:
- e0783e152f02beb83d83aebbe13eef5c73b429d9 — export non-default scale/rscale keys even when absent in source.
- 4295d2bc911dde93dc880ecae856158c64a3c15a — add Apply CPM Scale Properties operator.
- CI run 371 passed and produced the exact artifact.

Added:
- Apply CPM Scale Properties synchronizes editable CPM mesh scale and render scale vectors into the Blender viewport.
- It updates the import-scale baseline so export does not double-bake the same scale change into cube dimensions.
- Export now writes non-default scale/rscale values even when those keys were absent in the original CPM element JSON.
- The operator is limited to leaf mesh elements; scaling a parent with descendants remains guarded.

Exact CI artifact:
- `cpmproject-addon-batch7f-scale-preview.zip`
- SHA-256: `062bbdb72c98c8a40cc33ad291350e2ce3cfa53c596ab690e6b6f1b0be5f580f`

Blender 5.3.0 desktop/headless tests against the exact artifact:
- Preferences install and add-on enable passed.
- Edited a Death Claw leaf element's scale properties to mesh scale (2,1,1) and render scale (1,1.5,1).
- Verified viewport object scale became (2,1.5,1), with import baseline updated.
- Simulated source elements where scale and rscale keys were absent; export correctly added both fields without changing base size.
- Fresh Blender process re-imported the exported project and restored object scale (2,1.5,1) and both CPM scale vectors.
- No Android test; user will test Android independently.

## Batch 7G — safe pivot centering — 2026-12-14

Implementation commits: 13cf258a9f8b02f4786b62f3cc594f539eaa285b through ea09f295c7edadab226353ee28f4f732b6e12e4e.
Latest CI source validation passed; exact artifact tested.

Added:
- Center CPM Pivot action for leaf CPM cube elements.
- Re-centers the geometry origin and synchronizes CPM pos/offset so the model's world-space geometry remains unchanged on export/re-import.
- Uses Blender's origin relocation with a scoped object-selection override for headless operation.
- Restricts operation to unchanged six-quad topology, zero local rotation, and unit object scale. Rotated/scaled elements are rejected rather than risking an incorrect pivot conversion.
- Shape-key meshes are also rejected.

Exact CI artifact:
- `cpmproject-addon-batch7g-pivot-final3.zip`
- SHA-256: `1237ac9fa1f34f36e1b733142c8d8f028b0b92aea4d6713de7ffec76ec306043`

Blender 5.3.0 desktop/headless tests:
- Installed exact artifact through Preferences.
- Centered the Death Claw chest_ruff pivot.
- Verified its world-space vertices were unchanged in Blender.
- Exported and re-imported in a fresh Blender process; local geometry center remained (0,0,0), and world-space vertices matched the pre-edit coordinates.
- Verified rotated element pivot operation is blocked with the expected guard.
- CI Python compilation and exact-source package generation passed.

Remaining: safe pivot support for rotated/scaled objects needs transform-aware fixtures; no Android testing.

## Batch 8A — restore CPM UVs and face visibility — 2026-12-14

Implementation commits:
- 4f20cf030bc0c37e31cf612d26f38e7db9528638 — expose source skin dimensions on the Blender Scene.
- 689ad8fdd3146be75867398e5afdab7bb385f97b — add Restore CPM UVs.
- 6d3b4992fbdd277b16fe8df7a9182885b08c5911 — allow textureSize zero according to the importer's singleTex behavior.
- CI run 374 passed; exact artifact tested.

Added:
- Scene stores CPM skin grid dimensions from config.json for UV tools.
- Restore CPM UVs re-applies the original source UV mapping for standard and singleTex cubes, then applies faceUV overrides and hidden-face state.
- The operator updates UV and face-visibility baselines after restoring, so the exporter does not treat the restored layout as a new edit.
- The operation validates cube topology and restores prior UV/face state if source UV application fails.

Exact CI artifact:
- `cpmproject-addon-batch8a-uv-restore-final.zip`
- SHA-256: `428420879a506455911a18aabebabb12dfca5accb099586f57d085c23ad94b95`

Blender 5.3.0 desktop/headless tests:
- Exact CI artifact installed and enabled through Preferences.
- Standard UV and faceUV fixtures were modified, restored, and compared to their original imported baselines.
- Synthetic singleTex fixture exercised the singleTex UV path with textureSize 2.
- Export preserved source faceUV values; fresh-process re-import of the exported Death Claw project passed.
- No Android testing; user will test independently.
