# CPMProject Blender Add-on — Batch 5 Handoff

## Baseline
- Active branch: `rebuild/six-batch`.
- Batch 4 accepted on Blender 5.3.0; its texture/material code is unchanged in this pass.
- Batch 5 is in progress. Do not mark accepted until the animation integration fixtures pass.

## Initial implementation
- Reads CPM `animations/*.json` documents already exposed as editable Blender Text datablocks.
- Resolves animation component `storeID` values to imported root/child objects, including CPM's implicit fixed IDs for the six vanilla roots when those IDs are omitted from `config.json`.
- Creates one Blender 5.3 Action per animation/component object, with location, rotation, scale, visibility, and RGB color channels.
- Adds muted NLA tracks so imported animations do not unexpectedly alter the base model when the project opens. Actions remain available for editing in Blender's Action/NLA editors.
- Stores animation metadata on the Action as editable `cpm_meta_*` custom properties.
- Exposes `anim_enc.json` free skin layers and default layer values as editable Scene custom properties.
- Exports edited Action samples back into the original CPM animation frame/component records and syncs the editable skin-layer encoding values back into `anim_enc.json`.

## Important implementation notes
- CPM frame samples are distributed over the animation duration in milliseconds using the Blender scene FPS.
- CPM position/rotation coordinates are converted to the add-on's Blender axis convention; export applies the inverse mapping so edited Y/Z values retain the correct signs.
- Original animation file paths and non-editable/unknown JSON fields are retained.
- Each imported Action stores a curve signature; unchanged actions are skipped during export so source frame values retain exact JSON precision.
- Animation-level metadata is exported once per animation (not once per component), avoiding metadata being overwritten by a later component's Action.
- CPM animation-level interpolation metadata is preserved; Blender preview curves currently use linear transform interpolation and constant visibility/color interpolation. Runtime interpolation equivalence is not yet established.
- Animation Actions are imported for storeIDs that resolve to an imported object. Unresolved storeIDs remain in source JSON unchanged.

## Acceptance tests still required
1. Compile latest branch source and install the packaged add-on in Blender 5.3.0.
2. Import the real Death Claw project and verify animation count, Action count, component/storeID coverage, and NLA tracks.
3. Export an untouched project and compare all animation JSON semantically (no transform/metadata drift).
4. Edit one component's position, rotation, scale, visibility, and color keyframes; export and re-import; verify all values.
5. Edit animation metadata and `anim_enc.json` skin-layer settings; verify export/re-import.
6. Test an animation with missing/unresolved storeIDs and sparse component frames.
7. Inspect memory/time impact on the large real project.
8. Confirm Blender 5.3 Android usability before claiming mobile readiness.

## Known limits / not yet claimed
- No custom animation browser/operator or dedicated CPM animation UI yet; users access Actions/NLA tracks through Blender's editors.
- No automatic selection/activation of a specific animation; imported NLA tracks are muted by default.
- CPM runtime interpolation, layers, commands, property animations, and skin-layer runtime behavior are not simulated.
- Texture animation playback remains a separate deferred feature.

## Blender 5.3 integration results — exact branch package
- Exact add-on source packaged by CI from commit `0462bf111e0cb09ddca0560c8a6b149cb768875f`; GitHub validation/compile workflow passed.
- Real Death Claw project: 74 animation JSON files total; 66 contain frame arrays. Import created 223 Actions and 223 muted NLA tracks. Import took about 2.3 seconds and export about 24.5 seconds in headless Blender 5.3.0.
- Coverage: 12,856 animation component records across 51 unique storeIDs; all resolved to imported objects. The 170 imported objects with CPM storeIDs had zero duplicate IDs after adding implicit vanilla-root IDs.
- Untouched real-project import → export: all 74 animation JSON files had zero semantic differences.
- Edited real-project fixture: position, rotation, scale, visibility, color and animation priority were edited in Blender, exported, and verified in the CPM JSON. A separate import of the edited archive restored the edited Action channels and metadata.
- Synthetic `anim_enc.json` fixture: edited `freeLayers` and `defaultValues` Scene properties exported correctly.
- These are desktop/headless Blender 5.3.0 tests. Android performance/usability and CPM runtime equivalence have not been verified.

## Current acceptance boundary
- The tested Action/channel import-export scope and editable skin-layer encoding are working on the real-project fixture.
- Eight Death Claw animation JSON files have metadata but no non-empty `frames` array; they remain preserved as editable JSON documents and do not generate Actions.
- Animation transform preview currently uses linear Blender keyframe interpolation; visibility and color use constant interpolation. CPM animation-level interpolation/loop/layer/command/property behavior is preserved as metadata but not simulated.
- No dedicated animation browser or animation-selection UI yet; imported NLA tracks are muted by default to protect the base pose.
- Animated texture playback and Android-specific performance validation remain outstanding.


## Continuation — animation UI, texture preview, and export optimization
- Added a CPM animation selector and Preview/Stop controls in the CPM sidebar. Preview unmutes only the selected animation's NLA tracks; Stop mutes CPM tracks again.
- Added non-destructive animated-texture preview for supported configured sheets, including horizontal/vertical frame strips and interpolated frame sampling. Preview uses separate image data and does not modify the original imported skin image.
- Blender keyframe interpolation is mapped from CPM metadata for supported modes (linear, constant, sine, and Bézier approximation). This is a Blender preview approximation, not a claim of exact CPM runtime interpolation.
- Targeted Blender 5.3 tests passed for texture preview preserving original image pixels and export preserving the original PNG byte-for-byte while preview is active. Targeted interpolation tests passed.
- Export optimization commit `bf1e8473610585d8ea3e91b63efbbd2319cb6e5f`: build a per-Action F-curve lookup once and reuse it while sampling frame/component records, instead of repeatedly calling `fcurves.find()` in the inner loop. This is a structural optimization; a fresh before/after Blender timing and memory profile is still required before quantifying the gain.
- GitHub Actions source compilation and exact-source package job passed for `bf1e847` (run 49089065783). Full Blender 5.3 regression suite and Android testing still need to be rerun against this exact commit.
- Do not claim Batch 5 complete yet. Remaining gates: full Death Claw round-trip and edited animation regression on this exact source, metadata/interpolation edge fixtures, lifecycle/handler cleanup tests, and measured import/export/memory profile. Then optimize based on measurements and rerun all regressions.
