# CPMProject Blender Add-on — Batch 3 Handoff

## Baseline
- Branch: `rebuild/six-batch`
- Batch 2 passing baseline: `2f73ba4e0b3a1b2e1876e3b983e0dd9a9f615972`
- Batch 2 report v4: zero unedited round-trip differences; movement, rotation, object scaling, hiding, sibling order, and archive preservation passed.
- Do not start Batch 4 until Batch 3 is tested and accepted.

## Batch 3 changes currently committed
- `process_single_tex()` imports CPM `singleTex` UV mode by assigning the same square region to all six cube faces; it honors `textureSize`.
- Per-face UV import now treats omitted directions in `faceUV` as hidden faces in Blender.
- Import stores baseline UV coordinates and per-face visibility so export can distinguish unchanged geometry from edits.
- Export detects UV edits and converts the current Blender UV map to CPM per-face UV rectangles, including face rotation.
- Export detects face visibility changes and omits hidden directions from the CPM `faceUV` map.
- CPM `scale` (mesh scale) and `rscale` (render scale) are preserved as separate custom properties and combined for the Blender viewport preview.
- Existing custom properties for `itemRenderer`, `copyTransform`, `rscale`, `scale`, `singleTex`, `faceUV`, and geometry flags remain editable/preserved; empty item-renderer/copy-transform values can clear those source fields.

## Latest commit
- `642db4625d7467dd29b038cb01bb6ec6e12518c8`
- Message: `fix: honor CPM texture size in single-texture UV mode`

## Important limitations / next work
- Blender's `MeshPolygon.hide` behavior must be verified in Blender 5.3 with a real import/export cycle.
- UV export is rectangular per-face UV; arbitrary non-rectangular UV islands are not representable by CPM cube face UV data.
- Copy-transform and item-renderer values are preserved as editable metadata; the add-on does not emulate CPM's runtime item rendering or live transform-copy effect inside Blender.
- CPM's per-face hidden-face semantics are represented by omitted `faceUV` directions, not a new JSON field.
- Need test a model containing: `singleTex`, `textureSize > 1`, rotated per-face UVs, at least one omitted/hidden face, `scale` and `rscale` not equal to 1, `itemRenderer`, and `copyTransform`.
- Also verify plain round-trip still reports zero differences and edited UV/face visibility changes only affect intended fields.
- No Blender runtime test has been performed yet. Do not call Batch 3 passed until the user tests it.

## CI
- Added `rebuild/six-batch` to the syntax-validation workflow's push branch filter.
- The workflow run for commit `d33a880484cac3c5ff2116048dce3c11e94b965c` completed successfully. It ran Python `compileall`; it is not a Blender runtime test.
