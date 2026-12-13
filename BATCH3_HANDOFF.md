# CPMProject Blender Add-on — Batch 3 Handoff

## Baseline
- Branch: `rebuild/six-batch`
- Batch 2 passing baseline: `2f73ba4e0b3a1b2e1876e3b983e0dd9a9f615972`
- Batch 2 report v4: zero unedited round-trip differences; movement, rotation, object scaling, hiding, sibling order, and archive preservation passed.
- Batch 3 file-interchange tests completed in Blender 5.3.0 headless; Batch 4 may proceed. CPM runtime preview for item rendering/copy-transform is not implemented in Blender.

## Batch 3 changes currently committed
- `process_single_tex()` imports CPM `singleTex` UV mode by assigning the same square region to all six cube faces; it honors `textureSize`.
- Per-face UV import now treats omitted directions in `faceUV` as hidden faces in Blender.
- Import stores baseline UV coordinates and per-face visibility so export can distinguish unchanged geometry from edits.
- Export detects UV edits and converts the current Blender UV map to CPM per-face UV rectangles, including face rotation.
- Export detects face visibility changes and omits hidden directions from the CPM `faceUV` map.
- CPM `scale` (mesh scale) and `rscale` (render scale) are preserved as separate custom properties and combined for the Blender viewport preview. Export only rewrites them when changed, retaining original JSON number types on untouched fields.
- Existing custom properties for `itemRenderer`, `copyTransform`, `rscale`, `scale`, `singleTex`, `faceUV`, and geometry flags remain editable/preserved; empty item-renderer/copy-transform values can clear those source fields.

## Latest commits
- `66a1fa9cd8ace17ef4d17f96927def74d1a76464` — record imported texture pixel baseline.
- `3215991e51bd6aefd3f53f8d138561ef4f66bb26` — preserve original PNG bytes when untouched; use `Image.save()` for edits instead of color-managed `save_render()`.
- `b0cd1c58d66a73d494fd6cb65eca864ab628b68a` — preserve untouched scale/rscale numeric types and avoid inventing empty `children` keys.
- `908941f7ffce1854cd86d34a623e4af3d98dbc51` — preserve original project `scaling` numeric type when unchanged.
- `d234a35b0f71e0cf6da4286c94ecea738ded93b3` — match CPM single-texture UV box sizing, including zero-axis geometry.

## Blender 5.3.0 test results
- Real project `death_claw.cpmproject`: import ~1.2 s; export ~0.2 s in headless Blender.
- Unedited `config.json`: semantic comparison has **0 differences** (including value types and absent-vs-empty keys).
- Unedited `skin.png`: byte-for-byte identical after export (9,474 bytes; same SHA-256).
- Modified skin: a one-pixel edit exports with only that pixel changed; no scene color-management shift across the rest of the image.
- Synthetic Batch 3 fixture: `singleTex`, `textureSize > 1`, zero-axis/fractional singleTex sizing, per-face UV, UV rotation edits, hidden-face edits, non-default `scale`/`rscale`, valid `itemRenderer` slot values, and a valid `copyTransform` source `storeID` were imported, exported, and re-imported.
- Re-import confirmed hidden-face state and edited properties persisted. Synthetic fixture unedited round-trip also had 0 semantic config differences and exact skin bytes.
- GitHub Actions syntax-validation workflow passed on the latest branch commit; this is not a CPM/Minecraft runtime test.

## Important limitations / next work
- Blender 5.3 `MeshPolygon.hide` behavior is verified by import/export/re-import; omitted CPM `faceUV` directions correctly hide faces.
- UV export is rectangular per-face UV; arbitrary non-rectangular UV islands are not representable by CPM cube face UV data.
- Copy-transform and item-renderer values are preserved as editable metadata; the add-on does not emulate CPM's runtime item rendering or live transform-copy effect inside Blender.
- CPM's per-face hidden-face semantics are represented by omitted `faceUV` directions, not a new JSON field.
- Need test a model containing: `singleTex`, `textureSize > 1`, rotated per-face UVs, at least one omitted/hidden face, `scale` and `rscale` not equal to 1, `itemRenderer`, and `copyTransform`.
- Also verify plain round-trip still reports zero differences and edited UV/face visibility changes only affect intended fields.
- No Blender runtime test has been performed yet. Do not call Batch 3 passed until the user tests it.

## CI
- Added `rebuild/six-batch` to the syntax-validation workflow's push branch filter.
- The workflow run for commit `d33a880484cac3c5ff2116048dce3c11e94b965c` completed successfully. It ran Python `compileall`; it is not a Blender runtime test.
