# Batch 9 handoff — animation authoring

Target reference: CPM 0.6.28, upstream commit `d7981b502b64916ca116b74d32d85d797f4e52c8`.
Branch: `rebuild/six-batch`.

## Implemented in this milestone (2026-12-14)

### Animation document authoring
- Create a new animation JSON document with a unique archive path, editable Text datablock, metadata defaults, and configurable duration/initial frame count.
- Animation browser includes mapped editable animation documents even before they have imported Actions.
- Duplicate an existing animation document with independent Action copies and muted NLA tracks; preserves strip settings and action slots.
- Edit animation metadata including name, duration, priority, loop, additive, interpolator, group, layer defaults, order, property/command flags, layer control, max value, value interpolation, must-finish, and hidden.
- Duration changes scale keyframe and handle timing, then adjust related NLA strip endpoints. Action metadata is synchronized for exporter metadata handling.

## Exact artifacts and test status

### Animation duplication + metadata editor
- Commit: `cdd0671062a55aac13d5c4801db96fac16bc036b`
- CI run 49249938748 passed (Python compile and exact-branch packaging).
- Artifact: `cpmproject-addon-batch9b-animation-metadata-group.zip`
- SHA-256: `c401fb0d777b49e4f26277640b2390a5ea16fef06d3a144caf70418f87002f53`
- Blender 5.3.0 Death Claw regression: 173 objects, 223 imported Actions, 150 Text datablocks.
- Duplicated animation with five Actions; verified independent action copies.
- Changed duration 1500 ms to 3000 ms; sampled keyframe range changed from 1–37 to 1–73 (frame 1 fixed, remaining range doubled).
- Set group metadata and verified it in exported JSON.
- Exported and re-imported in a fresh Blender process; 173 objects, 228 Actions, 75 animation documents; metadata and duplicate document retained.

### Create animation document
- Commit: `c9ac1ec8e7298bd978c0544e3e0245cd24dc9f3d`
- CI run 49250462238 passed (Python compile and exact-branch packaging).
- Artifact: `cpmproject-addon-batch9c-create-animation.zip`
- SHA-256: `0945a427e4b6d46bf532c69d8048484d5eaca47eba17ec9220cccf9f4d337e0d`
- Blender 5.3.0 Death Claw regression: created four-frame Test Gesture, edited metadata, exported archive, verified the new animation member and metadata, then fresh-process re-imported successfully.
- Fresh re-import: 173 objects, 223 existing Actions, 75 animation documents.

## Remaining Batch 9 work
- Full frame editor: add/delete/copy/paste frames and components, paste-to-all, mirror, reverse, clear, navigation and scrubbing.
- Exact CPM interpolation evaluation and preview parity (constant, linear, trig, spline and loop variants).
- Setup/finish staged animation relationships and safe link/rename/delete operations.
- Property/value/command animation authoring, custom layer defaults and controls, and anim_enc.json workflows.
- CPM-like test environment: poses/gestures, progress, held-item slots, effects, parrots and custom layer sliders/toggles.
- Verify animated texture interaction and full animation lifecycle/performance.

## Boundaries
- These are Blender 5.3.0 desktop/headless tests, not Android validation.
- Creating a document with empty component arrays establishes the archive/document workflow; it does not yet provide keyframe/component authoring.
- Do not mark Batch 9 complete until frame editing, interpolation, staged/layer behavior and the test environment meet the roadmap acceptance criteria.

## Batch 9D — frame editing foundation — 2026-12-14

- Commit: `dca569969a4313b4151996ef5902d582508dcee2`
- CI run 49251295555 passed; exact branch source packaged.
- Artifact: `cpmproject-addon-batch9d-frame-tools.zip`
- SHA-256: `7330783183279378fc5421a7f283bcb3e71d0e08f79f33dcaceb2c52ba448d73`

Added:
- Frame index navigation in the animation panel.
- Add frame after current frame, duplicating the current frame's component data.
- Delete selected frame, with a guard preventing an animation from reaching zero frames.
- Copy/paste complete frame component data using a scene-level clipboard.
- Reverse frame order while keeping the selected frame mapped to its new index.
- Clear the selected frame's component list.

Blender 5.3.0 Death Claw tests:
- Imported 173 objects and 223 Actions.
- Exercised add, copy, clear, paste, reverse and delete against a synthetic four-frame animation document.
- Verified last-frame deletion is rejected.
- Exported and fresh-process re-imported; frame order/content survived.
- Fresh-process result: 173 objects and 219 Actions after the fixture's test component list was reduced.
- Verified Blender 5.3.0 recognizes all UI icons used by the frame controls.

Still outstanding: component-level editing/copy/paste, paste-to-all, mirror, frame scrubbing/playback integration, exact interpolation and CPM test environment. This is a frame-list editing foundation, not complete animation authoring.

---

# Batch 9 final acceptance — 2026-12-14

**Status:** Blender animation-authoring workflow complete for this batch. Engine-only behaviors are explicitly marked as preview approximations or preserved metadata, not claimed as runtime-equivalent.

## Final branch/build
- Branch: `rebuild/six-batch`
- Final tested commit: `796f2a2beb9a4b6b246770eed44295ddc03eba64`
- CI run: `49257777756` — passed (Python compile and exact-branch package).
- Installable add-on artifact: `cpmproject-addon-batch9-complete.zip`
- Artifact SHA-256: `c6d9cd3588b674f3a963286dfffa541e3978a302f0d5514cf949a6535fa2f41a`

## Completed authoring features
- Create, browse, duplicate, rename and safely delete CPM animation documents for gesture, vanilla pose, custom pose, layer, value-layer, setup and finish families.
- Preserve family prefixes and setup/finish target links through duplication and rename; block deletion of a base animation while linked stages remain.
- Edit animation metadata: name, duration, priority, loop, additive, interpolator, group, layer default, order, property/command flags, layer control, maximum value, value interpolation, must-finish and hidden.
- Preserve optional group semantics and unknown metadata fields; synchronize Action metadata and scale keyframe/handle timing plus NLA strip endpoints when duration changes.
- Edit frame lists: insert copied or empty frames, delete with a one-frame floor, copy/paste frames, reverse and clear.
- Author component records: add selected model elements to frames, edit position/rotation/scale/color/visibility, copy/paste to current or all frames, mirror, and delete current/all-frame records.
- Edit `anim_enc.json` free skin layers and default layer values while preserving unknown keys.
- Exact CPM interpolation evaluator for `no_interpolate`, `linear_single`, `linear_loop`, `trig_single`, `trig_loop`, `poly_single` and `poly_loop`; rotation unwrapping and natural-spline coefficients are precomputed before sample evaluation.
- CPM-like test panel with vanilla pose, left/right held-item pose, effect, parrot, custom layer toggles and value-layer sliders. Value layers use independent NLA strip-time positions.
- Snapshot/restore model transforms around test preview; exports temporarily isolate CPM NLA tracks so animated preview transforms cannot corrupt model geometry.

## Final regression results
Tested with Blender 5.3.0 headless and the real `death_claw.cpmproject`:
- Initial import: 173 objects, 223 Actions, 150 Text datablocks.
- Exercised all seven interpolation modes against a real multi-Action animation.
- Stress bake: 1,000 CPM frames, five component Actions, 60,000 ms duration, 1,441 Blender samples; completed in approximately 1.13 seconds in this test environment.
- Exercised frame/component add, edit, copy, paste-to-all, mirror, delete-current/delete-all, reverse, clear, and empty-frame authoring.
- Exercised all animation families, stage linking, rename propagation, linked-base deletion protection, and safe cleanup.
- Exercised test-context activation for standing, held-item poses, hurt effect, parrots, 18 toggle layers and 9 value layers.
- Exported while test tracks were active; verified the exporter restored the preview state and that stopping preview restored imported transforms.
- Archive round-trip: 90 ZIP members; fresh-process import: 173 objects, 233 Actions, 88 animation documents.
- Fresh-process test-context activation passed after re-import.
- CI compile/package checks passed.

## Explicit boundaries / remaining runtime gaps
- This is a Blender editor/test approximation, not the Minecraft runtime. Property/command flags and metadata are editable/preserved; their in-game side effects are not executed by Blender.
- Pose/held-item/effect/parrot controls activate matching imported vanilla-pose animation tracks when those files exist. They do not render Minecraft items, effects or parrot entities.
- Setup/finish links are preserved and related tracks can be activated, but Blender NLA does not reproduce CPM's complete staged scheduling, priority arbitration or `mustFinish` runtime behavior.
- Interpolation is baked at configurable Blender-frame sampling (1–4 samples per frame); color and visibility are sampled as discrete channels. This is a practical viewport preview, not continuous runtime evaluation.
- Existing animated-texture preview remains a separate timeline-driven feature; the Death Claw fixture did not contain animated texture sheets, so that interaction was not revalidated with this project.
- No Android install/performance validation is claimed. Full sidebar/workflow UI redesign remains Batch 11.

The earlier “Remaining Batch 9 work” and Batch 9D foundation notes above are historical checkpoints; this final acceptance section supersedes their status.
