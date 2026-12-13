# CPM base-feature compatibility matrix

Reference: CPM source repository `tom5454/CustomPlayerModels`, inspected at master commit `129b76fc7561fb0947107fe45a954881ac774921`. The project codec currently reports `.cpmproject` version 1. This matrix is the acceptance checklist for the Blender bridge, not a claim that these features are implemented.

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
- [ ] Atomic, validated export and duplicate-entry/path collision tests.
- [ ] Unsupported-version detection and clear compatibility report.
- [ ] Full preservation tests for every known project file.

## Geometry, roots, hierarchy, transforms
- [~] Six vanilla roots: head, body, left/right arms, left/right legs (basic import).
- [ ] CPM custom roots: cape, left/right elytra, helmet/body/arms/leggings/legs/feet armor roots.
- [ ] Duplicated vanilla roots and custom root IDs with stable unique `storeID` mapping.
- [ ] Arbitrary nested cube hierarchy.
- [ ] Root and child position, rotation, pivot/offset, size, mesh scale, runtime scale and MC scale.
- [ ] Mirror behavior and slim/default skin geometry.
- [ ] Root/child visibility and editor visibility as separate properties.
- [ ] Locking, naming, name color, generated/template state.
- [ ] Exact cube face topology, face winding and per-face UV rotation.
- [ ] Root groups and texture-sheet association.
- [ ] Non-cube geometry / unsupported mesh reporting (CPM's serialized element model is cube-oriented).
- [ ] Correct transforms when parent objects are moved, rotated, or scaled in Blender.

## CPM element properties
- [ ] Root: `customPart`, `dup`, `storeID`, `showInEditor`, `locked`, `disableVanillaAnim`, `name`, `nameColor`.
- [~] Child base fields: `texture`, `offset`, `pos`, `rotation`, `size`, `u`, `v`, `color`, `mirror`, `mcScale` (coverage remains incomplete).\n- [x] Child `scale` (mesh scale) and `rscale` (render scale): separate editable properties, combined viewport preview, edit/export and unchanged-type preservation verified in Blender 5.3.\n- [x] `textureSize` and `singleTex`: UV import matches CPM's ceil-rounded texture-box sizing, including zero-axis geometry and texture-size multipliers.
- [ ] Child render flags: `glow`, `recolor`, `hidden`, `singleTex`, `extrude`.
- [~] Child behavior: `itemRenderer` slot strings and `copyTransform` source `storeID`/flags are editable metadata and round-trip correctly; their CPM runtime effects are not simulated in Blender.
- [ ] Child identity/organization: `storeID`, `locked`, `nameColor`, nested `children`.
- [x] Per-face `faceUV` rectangles, face rotation, UV edit export and omitted-direction hidden-face semantics verified in Blender 5.3.\n- [~] `autoUV` is retained, but independent CPM runtime behavior is not fully verified.
- [~] `itemRenderer` slot values verified against CPM's `ItemSlot` enum; full defaults and all property enum values remain under investigation.
- [ ] Unknown future properties preserved without clobbering known editable values.

## Texture sheets and UV
- [x] Skin image import, packed image/material, UV-grid handling, and byte-exact untouched texture round-trip; edited PNG export avoids scene color management.
- [ ] Skin sheet: dimensions, custom grid, animation regions, frame time/count, direction and interpolation.
- [ ] Cape sheet and cape texture.
- [x] Elytra sheet import/material association and byte-exact round-trip verified.
- [x] List icon sheet (8x8) import and byte-exact round-trip verified.
- [~] Optional armor1/armor2 sheet import and armor root-group material association verified; CPM-generated/default-sheet behavior still needs runtime comparison.
- [ ] Per-element texture enable/disable and texture size behavior.
- [~] Basic alpha links, recolor multiply preview, and glow emission preview implemented. Blender 5.3 node tests verified alpha links survive base/recolor/glow variants using BLENDED mode; PNG API test verified transparent/semitransparent/opaque alpha import and edited-alpha save. CPM 1.21.11 uses Minecraft entityTranslucent, motivating the BLENDED setting. Full add-on archive fixture and CPM runtime equivalence remain.
- [~] Base image materials and per-element glow/recolor material previews implemented, with a selected-object refresh control; other CPM render behaviors remain.
- [ ] Non-destructive bake from Blender materials/nodes to CPM-supported assets.
- [ ] CPM resolution limits and custom-grid aspect rules enforced per sheet; never silently resize.

## Batch 4 progress (Blender 5.3.0)\n- [x] Auxiliary texture sheets and model icon import/export tested with byte-exact preservation when untouched.\n- [x] Edited cape/icon PNG export tested without color-management shifts.\n- [x] Cape, elytra, and armor root-to-material assignments tested.\n- [~] Recolor/glow node previews and template JSON preservation are implemented; targeted alpha shader/PNG tests pass, but full add-on alpha archive fixture, runtime fidelity, live property updates, baking, and template generation remain.\n\n## Animation system
- [~] Original animation JSON files are retained in archive pass-through only.
- [ ] Animation file families: vanilla poses (`v_`), custom poses (`c_`), gestures and special groups (`g_`).
- [ ] Animation metadata: name/type, additive, duration, priority, loop, interpolator, layer default, order, property/group/command flags, layer control, max value, value interpolation, must-finish and hidden.
- [ ] Frame/component data keyed by stable element `storeID`.
- [ ] Per-frame position, rotation, color, visibility and scale.
- [ ] Blender Actions/keyframes representation and export back to CPM frame data.
- [ ] Animation encoding: free skin layers and default layer values in `anim_enc.json`.
- [ ] Correct support for interpolation modes, loop modes, timing and animation ordering.
- [ ] Animated textures on all supported sheets.
- [ ] Animation preview/scrubbing in Blender and validation for missing/duplicate store IDs.

## Project properties and player behavior
- [~] Raw config fields retained.
- [ ] Skin type (default/slim) and custom-skin-type behavior.
- [ ] Entity scaling and all `scalingEx` options.
- [ ] Render position, rotation and scale.
- [ ] First-person left/right hand position, rotation and scale.
- [ ] Remove bed offset, remove armor offset, hide head if skull, invisible glow.
- [ ] Model ID and other version-specific settings.
- [ ] Validate numeric ranges and CPM defaults.

## Descriptions, tags, templates
- [~] Archive members retained; description/tags/templates JSON are editable Blender Text datablocks. Template links and generated geometry are not yet applied.
- [ ] `description.json`: name, description, camera zoom/look/position and copy-protection mode.
- [ ] `desc_icon.png`: exact 256x256 icon handling.
- [ ] `tags/items.json`, `blocks.json`, `entities.json`, `biomes.json`.
- [ ] `templates.json`: template definitions, generated elements, parameters and part references.
- [ ] `template_settings.json`: texture setting, argument types/data and display element IDs.
- [ ] Template-generated geometry, texture generation and stable storeID links.
- [ ] Copy-transform effect settings and source/destination references.

## Batch 3 Blender 5.3 validation\n- [x] Real Death Claw project unedited round-trip: zero semantic `config.json` differences, exact original `skin.png` bytes, and all non-config file payloads preserved.\n- [x] Edited skin export: a one-pixel edit changes only that pixel; no scene color-management conversion is applied.\n- [x] Synthetic fixture: `singleTex`, `textureSize > 1`, zero-axis single-texture sizing, non-default `scale`/`rscale`, valid `itemRenderer`, valid `copyTransform`, UV edits/rotation and hidden-face edits all survived export and re-import.\n- [~] `itemRenderer` and `copyTransform` are file-format compatible directives; Blender does not reproduce CPM's in-game rendering/animation effects. CPM runtime loading remains an external end-to-end check.\n\n## Validation and release gates
For each feature group:
1. Build or obtain a CPM-generated fixture that exercises it.
2. Import to Blender and verify editable data/scene behavior.
3. Modify a representative value in Blender.
4. Export and validate the CPM JSON/archive structure.
5. Re-import and compare semantics, not just file bytes.
6. Open/run the result in CPM where the feature requires runtime behavior.
7. Test Blender 5.3 Android memory and UI behavior before calling it mobile-ready.

**Current conclusion:** the bridge is an import/export foundation with opaque preservation for several unimplemented project files. It is not yet base-CPM feature complete. No user testing is requested until the matrix has been worked through and the release gates are met.
