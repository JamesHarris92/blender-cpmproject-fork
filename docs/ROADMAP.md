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

### 2. Geometry and hierarchy\n- Root-part rotations and visibility now round-trip through Blender object transforms; validate on Android with non-zero rotations.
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

The source-level audit is recorded in [CPM_0.6.28_PARITY_AUDIT.md](CPM_0.6.28_PARITY_AUDIT.md). It pins upstream CPM 0.6.28 at d7981b502b64916ca116b74d32d85d797f4e52c8 and confirms the project codec remains version 1. The audit separates file-format support from native editing, viewport/runtime equivalence and Android validation.

- Batch 7: geometry, hierarchy, transforms and complete element inspector.
- Batch 8: texture sheets, UV, paint tools, animated texture authoring and baking.
- Batch 9: complete animation authoring, metadata, interpolation and test environment.
- Batch 10: external templates, typed arguments, generators, tags and model utilities.
- Batch 11: project/player settings, safety, full workflow UI, optimization and Android release gates.

Do not start by assuming the older feature matrix is authoritative: it contains stale contradictory rows. Use the 0.6.28 audit as the current categorized plan, then reconcile the matrix as implementation progresses.

## Milestone status — 2026-12-14

- [x] Batch 9 — Blender animation authoring implementation and desktop regression accepted.
- [ ] Batch 10 — external templates, typed arguments, generators, tags and model utilities.
- [ ] Batch 11 — project/player settings, safety, complete workflow UI, optimization and release gates.

Batch 9 final test details, installable artifact hash and explicit runtime-preview limitations are recorded in `BATCH9_HANDOFF.md`. Final tested source: `796f2a2beb9a4b6b246770eed44295ddc03eba64`. This is a Blender 5.3.0 desktop/headless result; Android install/performance validation remains an explicit release gate, not an inferred pass.


## Batch 10 checkpoint — 2026-12-14

- [x] 10A external HTTPS template loader, bounded asynchronous fetch, cancellation, 24-hour cache, CPM typed argument editor, `templates.json` persistence, and native item/block/entity/biome tag editor.
- [ ] 10B template geometry application/generation, built-in model utilities, undo/regeneration and full round-trip regression.
- CI compile/package and ZIP integrity passed for 10A. Blender runtime registration and Android behavior remain unverified; see `BATCH10_HANDOFF.md`.
