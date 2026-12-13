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


## Latest continuation — Blender 5.3 installation, synthetic regression, and measured export profile

- Reinstalled Blender 5.3.0 from the user-provided Linux archive.
- Retrieved the exact branch package from CI and tested Blender's actual add-on installer. The initial package layout was rejected by Blender because the add-on `__init__.py` was at the ZIP root.
- Fixed `.github/workflows/validate.yml` to package the add-on inside a folder. A subsequent install + enable test passed in Blender 5.3.0. The package step also excludes `__pycache__` and `*.pyc` files. Workflow run 245 passed; tested branch commit `41e5f98a3d8d9ccf9f932a295a0cd43c4fa7d073`.
- Exact packaged add-on successfully registered its import/export operators and animation UI properties after installation.
- Synthetic animation round-trip passed: edited location, rotation, scale, visibility, color, animation priority, and `anim_enc.json` settings exported and re-imported correctly.
- Animation diagnostics passed edge fixtures for duplicate IDs, unresolved IDs, malformed component records, zero-duration multi-frame clips, and interpolation mapping. Duplicate IDs are reported rather than silently treated as unique.
- Texture preview passed horizontal and vertical strip fixtures, including interpolation. The original source image pixels remained unchanged; preview materials switched to the preview copy and restored the base image when disabled.
- Lifecycle checks passed: add-on register/unregister/re-register, Preview/Stop operators, and idempotent texture-handler registration/removal.
- Synthetic stress fixture matched the Death Claw animation scale: 173 scene objects (170 target-like objects plus fixture bookkeeping), 223 Actions, 66 animation files, 51 unique storeIDs, and 12,856 component records. Untouched export matched all source animation JSON semantically; editing all 223 Actions exported changes successfully.
- Measured export comparison in Blender 5.3.0 against exact older CI artifact `0462bf111e0cb09ddca0560c8a6b149cb768875f`:
  - Unchanged animation export: 14.231 s baseline → 0.655 s optimized (about 95.4% faster).
  - Export with all 223 Actions edited / 12,856 component records sampled: 15.199 s baseline → 2.212 s optimized (about 85.4% faster).
  - Peak process RSS: 306,484 KB baseline vs 308,296 KB optimized (about 0.6% higher).
  - These are repeatable synthetic stress measurements, not Death Claw project measurements. The older baseline also predates some diagnostics/UI additions, so do not extrapolate the import timing.
- Full real Death Claw project regression remains pending because the project file was not included with the Blender upload. Android validation also remains pending.
- Do not mark Batch 5 complete until the real Death Claw round-trip/edited regression, real-project memory/time profile, and final full regression pass are complete.


## Follow-up — direct-install artifact and full operator-path fixture
- The CI artifact was further simplified so the downloaded artifact itself contains the add-on package folder and can be installed directly in Blender; the artifact no longer contains a nested ZIP. The workflow removes generated `__pycache__` directories and `*.pyc` files after compilation.
- Workflow run 249 passed for commit `34d9e551d35f771134a9d17638be02486a72ff88`. The exact downloaded artifact `cpmproject-addon-final.zip` was installed and enabled in Blender 5.3.0.
- Full operator-path synthetic project test passed using the installed artifact: import operator → edit animation transform/priority and `anim_enc.json` → export operator → verify preserved unknown binary payload byte-for-byte → re-import exported project → verify edited Action values and metadata.
- This closes the package-install and minimal end-to-end operator-path gates. It does not replace the real Death Claw full-project regression, which still requires the original test model.


## Batch 5 completion — real Death Claw regression and channel-preserving export

- User supplied the real `death_claw.cpmproject`; the exact latest CI artifact from commit `4382d292750e0eb1f0b0b096ed40d78eef89d0f5` was installed and enabled in Blender 5.3.0.
- Untouched real-project import/export/re-import checks:
  - Import: 3.188 s; export: 0.828 s.
  - Peak process RSS: 357,692 KB.
  - Imported 173 objects (171 meshes), 223 animation Actions, 150 Text datablocks, 3 images, and 3 materials.
  - 223 Actions across the real project; validation reported zero duplicate IDs, zero unresolved component records, and zero malformed records.
  - All 76 non-directory archive payloads retained; 75 payloads byte-identical and `config.json` semantically identical. No missing or added payloads.
  - Skin PNG SHA-256 unchanged.
- Edited real-project regression:
  - Edited only the final X location key of the Running animation Action and changed animation priority to 7.
  - Exported in 0.849 s, re-imported, and verified the edited position and metadata.
  - After the per-curve preservation fix, the only JSON differences were the intended `/frames/6/components/0/pos/x` and `/priority`; all untouched rotation/scale/visibility/color values remained exactly unchanged.
  - Peak process RSS: 362,292 KB.
- Per-curve fidelity fix:
  - Import now records a baseline signature for each Action F-curve.
  - Export compares curves individually and rewrites only changed CPM channels. Unedited values in a changed Action remain exactly as stored in the source JSON.
  - Backward compatibility remains for older Actions that only contain the original whole-Action signature.
- Final latest-artifact Blender 5.3 regression:
  - [x] Real Death Claw untouched archive round-trip.
  - [x] Real Death Claw edited animation/metadata export and re-import.
  - [x] Full synthetic transform/rotation/scale/visibility/color/priority/encoding edit test.
  - [x] Duplicate/unresolved/malformed ID, zero-duration, interpolation, vertical texture preview, and handler lifecycle edge tests.
  - [x] Stress test: 223 Actions, 66 animation files, 51 storeIDs, 12,856 component records. Untouched export 0.674 s; all-Actions-edited export 1.804 s.
  - [x] Exact-source CI compile/package workflow passed, run 254.
- **Batch 5 status:** accepted for Blender 5.3.0 after real-project and synthetic regression. Android device usability/performance validation remains an external follow-up, not a claim of completed testing.
