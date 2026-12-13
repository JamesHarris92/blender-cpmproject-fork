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
