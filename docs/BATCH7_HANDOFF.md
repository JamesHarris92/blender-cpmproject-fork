# Batch 7 handoff — element inspector milestone

Updated: 2026-12-13
Repository: https://github.com/JamesHarris92/blender-cpmproject-fork
Branch: rebuild/six-batch
Implementation commit: 9733815227a92c384c6e89d7cc6ae13c65da87b4
Documentation commit: b7238728a277a81ce3cba67932796d3cabc307b3
Upstream parity target: CPM 0.6.28 (see docs/CPM_0.6.28_PARITY_AUDIT.md)

## Implemented

- Added an Element Properties panel under the CPM sidebar.
- Panel automatically appears for imported CPM root and child elements.
- Root controls expose CPM name, storeID, name color, editor visibility, lock state, vanilla-animation disable, custom-part and duplicate-root flags.
- Child controls expose CPM name, storeID, editor visibility, lock state, name color, mesh scale, render scale, texture enablement/size, color, glow, recolor, hidden, single-texture, extrude, item renderer, per-face UV JSON and copyTransform JSON.
- Position and rotation controls are exposed for roots and children; child preview scale is exposed separately.
- Source JSON preservation and existing export validation remain the mechanism for retaining/validating advanced JSON data.

## Exact build and tests

Build: cpmproject-addon-batch7-element-inspector.zip
SHA-256: 6899612cd3e908003a3fdff580acd60b6575f6988dee76b57ef067428c297be3

Tests run with Blender 5.3.0 headless:
- Add-on ZIP installed using Blender's Preferences add-on installer.
- Installed module enabled successfully.
- New sidebar panel registered successfully.
- Real Death Claw project import: 173 objects, 223 Actions, 150 Text datablocks.
- Selected child element passes panel polling and exposes all 18 expected editable metadata controls.
- Fake-layout property draw smoke test exercised all 18 property bindings.
- Real Death Claw export succeeded.
- Config semantic comparison passed.
- All non-directory archive members retained; 76 file payloads present in both archives; every non-config payload byte-identical. The source archive contains one directory entry that the exporter omits.
- Add-on unregister lifecycle passed.
- GitHub Actions source validation passed: run 49118058420.

Import time in this test run: 7.222 s.
Export time in this test run: 1.686 s.

These are desktop/headless Blender 5.3.0 results. No Android UI, performance, or install test has been performed.

## Next work

Continue Batch 7:
1. Add safe hierarchy operations (create/duplicate/rename/reparent/lock/visibility).
2. Complete source-versioned root/child property inventory and missing field bindings.
3. Resolve root and nested scaling through CPM-compatible transform math; retain guards until round-trip fixtures pass.
4. Add real geometry fixtures and tests for pivots, offsets, rotations, nested transforms, and custom roots.
