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
