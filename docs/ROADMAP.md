# Development roadmap

Target: a Blender-native CPM authoring workflow, with Blender's scene remaining the editable source of truth and .cpmproject export treated as a validated conversion.

## Compatibility baseline
- First implementation target: Blender 5.3 on Android, while avoiding unnecessary desktop-only dependencies.
- CPM project container: ZIP archive with config.json and optional texture assets such as skin.png.
- The upstream CPM Blockbench codec currently inspected identifies its project codec as version 1. The codec is an implementation reference, not a substitute for checking CPM runtime behavior.
- Preserve unknown config fields and unrecognized archive members wherever possible. Never silently normalize or discard data.

## Work phases
### 0. Format research and regression fixtures
- Document project container, element hierarchy, box UV and per-face UV representations.
- Build fixtures: vanilla six-part model, custom child cubes, nested children, faceUV model, non-default skin dimensions, missing texture, and multi-texture project.
- Verify behavior against CPM itself before claiming compatibility.

### 1. Reliable import/export foundation
- Validate ZIP contents and JSON structure before touching the Blender scene.
- Import without destructive scene-wide operations; organize imported objects and retain source metadata.
- Preserve project-level settings and per-element fields through a round trip.
- Make missing textures and unsupported features explicit warnings, not crashes.
- Export atomically and validate the resulting archive.

### 2. Geometry and hierarchy
- Root-part rotations and visibility now round-trip through Blender object transforms; validate on Android with non-zero rotations.
- Stable coordinate/pivot mapping, parent transforms, visibility, mirror, MC scale, and cube dimensions.
- Distinguish core player parts from custom root groups and nested children.
- Detect unsupported mesh topology/modifiers rather than exporting misleading bounding boxes.

### 3. UV, texture, and baking
- Preserve the project's declared skinSize, texture dimensions, custom-grid flag, and UV coordinates.
- Support both box UV and per-face faceUV layouts.
- Do not invent texture resolutions or silently resize. Any resolution conversion must be explicit and format-validated.
- Keep Blender materials procedural and editable; bake a CPM-compatible export image non-destructively.
- Research additional CPM texture slots and alpha/emission behavior before implementing them.

### 4. Animation and advanced CPM data
- Inspect CPM's actual animation representation and runtime constraints.
- Map Blender actions, armatures, pivots, and keyframes only where a lossless or clearly documented conversion exists.
- Preserve unimplemented CPM metadata unchanged.

### 5. Blender workflow and UI
- Add an Android-friendly CPM workspace/panel with import, validation, texture/bake, animation, and export tools.
- Keep controls compact and avoid expensive automatic operations on low-memory devices.

## Release gates
A feature is not marked complete until:
1. A fixture imports without errors.
2. The Blender scene retains the expected hierarchy, transforms, UVs, and textures.
3. Exported config and archive are structurally valid.
4. Re-importing the export does not lose supported data.
5. Unsupported data is preserved or reported clearly.
6. The add-on is tested in the target Blender version; static syntax checks alone are not a runtime test.

## CPM 0.6.28 audit and parity batches 7–11

The source-level audit is recorded in CPM_0.6.28_PARITY_AUDIT.md. It pins upstream CPM 0.6.28 at d7981b502b64916ca116b74d32d85d797f4e52c8 and confirms the project codec remains version 1. The audit separates file-format support from native editing, viewport/runtime equivalence and Android validation.

- Batch 7: geometry, hierarchy, transforms and complete element inspector.
- Batch 8: texture sheets, UV, paint tools, animated texture authoring and baking.
- Batch 9: complete animation authoring, metadata, interpolation and test environment.
- Batch 10: external templates, typed arguments, generators, tags and model utilities.
- Batch 11A: complete project/player property editing and CPM editor-safety checks.
- Batch 11B: remaining safety profiles/keybinds, project lifecycle, full Blender workflow UI, diagnostics, optimization and final release gates.

The feature matrix has since been reconciled against this audit and the Batch 7–11B handoffs. Continue updating both as verified implementation changes; do not count preserved-only fields as native authoring parity.

## Milestone status — 2026-12-15

- [x] Batch 9 — Blender animation authoring implementation and desktop regression accepted.
- [x] Batch 10 — implementation and Blender 5.3.0 desktop regression checkpoint packaged; one live HTTPS verification remains blocked by DNS in the execution environment.
- [x] Batch 11A — project/player settings and CPM safety report implemented and desktop-smoke-tested.
- [x] Batch 11B — final authoring workflow, diagnostics and Blender 5.3 desktop acceptance completed for the 1.0 candidate. Android validation remains a separate device-side gate.
  - [x] Global safety profile preferences: built-in OFF/LOW/MEDIUM/HIGH profiles, custom profile create/edit/delete, persistence and CPM workspace controls; Minecraft identity-specific overrides remain out of Blender scope.
  - [x] Nine configurable Blender keymap entries for CPM cube creation, deletion, visibility, locking, pivot centering and animation frame/component copy-paste; camera navigation, mouse gestures and transform gizmos use Blender-native controls.
  - [x] Fixed add-on enable-time registration failure caused by iterating `bpy.data.scenes` while Blender restricts data access.

Batch 9 final test details, installable artifact hash and explicit runtime-preview limitations are recorded in BATCH9_HANDOFF.md. This is a Blender 5.3.0 desktop/headless result; Android install/performance validation remains an explicit release gate, not an inferred pass.

## Batch 10 checkpoint — 2026-12-15

- [x] 10A external HTTPS template loader, bounded asynchronous fetch, cancellation, 24-hour cache, CPM typed argument editor, templates.json persistence, and native item/block/entity/biome tag editor.
- [x] 10B template geometry application, nested generation, COLOR/TEX bindings, local template conversion, argument/display-element authoring, stable regeneration and model utilities (skin/second/armor layers, mirroring, UV reset, item-renderer slots and additive-strip repair).
- [x] Blender 5.3.0 desktop regression against Death Claw, export/fresh-import checks, synthetic armor-root tests, and package registration passed.
- [ ] Live remote HTTPS fetch remains unverified: the worker/cache/validation flow passed with a mocked response, but the direct request failed DNS resolution. See BATCH10_HANDOFF.md for exact tests and limitations.
- Android testing remains the user's separate device-side release gate.

## Batch 11 split — parity-first scope

**11A (implemented):**
- Native editable controls for all CPM 0.6.28 project/player properties from `PropertiesLoaderV1`.
- Typed editing for every `scalingEx` option and all render/first-person transform vectors.
- CPM-style MEDIUM/LOW/NONE safety estimate using animated texture metadata, CPM texture dimensions, model element count and measured compressed export size.
- Unknown project property fields remain preserved through edits and export.

**11B (final batch — desktop acceptance complete):**
- [x] Global OFF/LOW/MEDIUM/HIGH and editable custom safety profiles.
- [x] Nine configurable Blender-native CPM authoring keymaps; Blender-native navigation and transform gizmos cover camera/mouse/editor transform controls.
- [x] New Classic/Slim, Open/Recent, Save/Save As, dirty-state protection and recent-project persistence; Death Claw-backed lifecycle regression passed.
- [x] Native description/camera/copy-protection editor, full JSON editor, and 256x256 icon replace/edit/remove.
- [x] Texture-sheet and UV workflow: logical grids, custom-grid validation, 8192px guard, CPM-pixel offsets, box U/V/mirror, per-face UV/rotation/Auto UV/delete/copy, Paint/UV Editor handoffs.
- [x] Native Model Tree and Validation/Diagnostics panels; hierarchy selection and synthetic error reporting passed.
- [x] Material-to-skin Cycles bake with alpha, UV metadata and non-destructive material backup.
- [x] Blender 5.3.0 exact-branch CI passed all six Batch 11B integration fixtures; exact installable artifact and digest are recorded in BATCH11B_HANDOFF.md.

**Documented 1.0 boundaries (not hidden as completed features):**
- Live external HTTPS template retrieval has worker/cache/mock coverage but was not verified against a live remote endpoint in the restricted test environment; embedded template texture payloads are preserved but not all decoded into Blender preview materials.
- Blender's Image Editor provides the paint workflow; CPM's bespoke brush UI is not recreated.
- Arbitrary mesh topology, modifiers, shape keys, nonuniform root scale and rotated/scaled pivot editing remain guarded/rejected.
- Blender animation preview approximates Minecraft runtime arbitration and side effects; priority/mustFinish sequencing, property/command effects and actual held-item/effect/parrot rendering are not simulated.
- Opaque preserved archive payload text is byte-preserved but excluded from the fast dirty-state fingerprint; authorable CPM state is fingerprinted.
- Android install, usability, memory and performance remain the user's device-side release gate.

The 1.0 acceptance target is CPM 0.6.28 **Blender authoring parity** for project-editor features, not merely saved-data preservation. Minecraft runtime integrations (networking, player rendering, server plugins and mod-loader integration) are explicitly outside the add-on parity target.

