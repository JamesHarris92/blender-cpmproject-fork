# Batch 6 handoff — implementation in progress

Updated: 2026-12-13
Repository: https://github.com/JamesHarris92/blender-cpmproject-fork
Active branch: `rebuild/six-batch`
Latest implementation commit: `f86b0b8d7b1fd6cac00063fd07691c2275426e58`
Latest CI run: [289 — success](https://github.com/JamesHarris92/blender-cpmproject-fork/actions/runs/49098753692)
Exact CI artifact: `cpmproject-addon-f86b0b8d7b1fd6cac00063fd07691c2275426e58` (artifact ID `16670295203`)

## Batch 6 direction and order

The agreed order is:
1. Geometry and hierarchy.
2. CPM element properties and project/player settings.
3. Descriptions, tags, and templates.
4. Archive safety and compatibility.
5. Full regression and performance pass.

The comprehensive sidebar GUI redesign is explicitly deferred until after Batch 6 implementation. Do not divert effort into the full UI before the underlying feature pass is complete.

## Implemented in this continuation

- Unknown root IDs that are not represented by known CPM root geometry are represented as Empty hierarchy parents rather than silently discarded. Their children and root metadata remain exportable.
- Duplicate root IDs continue to be matched by source element index.
- Each import receives a unique import-instance ID. Export selects only roots from the active import, preventing stale objects from earlier imports in the same scene from being exported.
- Animation import and export are scoped to the active import instance. Old Actions from earlier project imports cannot bind to new project objects or overwrite the current project's animation JSON.
- New non-default root and child properties can be exported even when those keys were absent in the source JSON. Existing default-valued keys remain present; absent default-valued keys are not invented.
- Unchanged property scalar types are preserved (for example, integer-valued child color and string-valued storeID).
- Emptying the editable `modelId` now removes the original value on export.
- Export debug printing removed.
- ZIP input validation rejects duplicate file paths, path traversal/absolute paths, encrypted entries, symlinks, excessive entry counts, and malformed archive structure before scene mutation.
- CPM config validation now rejects unsupported project versions, invalid skin dimensions, malformed child-list structures, excessive hierarchy depth/counts, unknown `customPart` root types, and unsupported duplicated-root types before scene mutation.
- Import operator reports failures in Blender instead of propagating an uncaught exception.
- Export writes to a temporary file in the destination directory, re-opens and validates the completed archive/config, then uses atomic `os.replace`. A failed validation leaves the prior destination untouched.
- All 12 CPM-defined custom root types (cape, elytra, armor roots) were fixture-tested for import and texture-sheet association.\n- Classic/default player arm proxies now use 4-unit arm widths; slim uses 3. Unknown skin types follow CPM's default/classic behavior.
- Project-wide defaults are no longer invented in untouched exports when the source omitted them; explicitly present keys remain editable. This covers skin type, offset/glow toggles, `scalingEx`, `firstPersonHand`, and texture settings. Edited entity/scalingEx values are range-checked, first-person vectors are finite-checked, and empty/invalid JSON is handled explicitly.\n- `removeArmorOffset` default now follows CPM's rule: false when any root is duplicated, true otherwise, unless explicitly set.
- Invalid-size `desc_icon.png` files are not exposed as editable images; the original archive payload is retained. Editable icons must be exactly 256x256.
- Imported mesh baselines detect unsupported Edit Mode vertex changes. Export now fails clearly rather than silently losing those changes. Scaling a nested parent is also guarded to avoid hierarchy divergence.
- Root object scaling is rejected because CPM root records have no root-scale field; users must scale child elements instead.

## Validation performed on exact CI artifact

Blender: 5.3.0 headless.

Synthetic fixtures passed:
- Unknown custom root as Empty, nested children, metadata, root transform edits, and duplicate root IDs.
- Re-importing a second project with colliding IDs; export used only the active import instance.
- Clearing `modelId`.
- Duplicate ZIP path, traversal path, absolute path rejection; valid archive import.
- Adding non-default root/child properties that were absent from source JSON.
- No invented default root/child property keys on untouched export.
- Preservation of original JSON scalar types.
- Animation Action import/export isolation between repeated imports with colliding storeIDs.
- Mesh vertex edit detection.
- Slim/default/unknown skin type arm geometry (3/4/4 units).
- Root-scale rejection.
- Config/version/hierarchy validation before scene mutation.
- Atomic export failure preserving an existing destination.
- Duplicate-root-dependent `removeArmorOffset` defaults.
- Invalid 128x128 icon preservation and exact 256x256 icon round-trip.

Real Death Claw project, exact artifact:
- Import: 3.225 s.
- Export: 0.836 s.
- Peak process RSS: 359,528 KB.
- Scene: 170 objects, 223 Actions, 150 Text datablocks, 3 images, 3 materials.
- All non-directory archive payload names retained.
- `config.json` semantically identical.
- Animation, description, tag, template, and encoding JSON semantically identical.
- All non-JSON payloads byte-identical.

These are desktop/headless Blender 5.3.0 results. Android runtime/performance validation has not been performed for Batch 6.

## Remaining Batch 6 work

- Complete geometry edge-case coverage: CPM root-type fixtures, duplicate/storeID diagnostics, nested parent transform behavior, mirror/face topology regressions, and additional real-project coverage.
- Review and complete editable project/player settings, including the full `scalingEx` and `firstPersonHand` field sets and numeric validation.
- Map description fields to editable Blender data while preserving unknown description JSON.
- Parse/validate tags in CPM's actual `tags` schema rather than relying only on editable raw JSON Text datablocks.
- Implement or explicitly scope template definitions/settings and generated-template geometry; raw JSON preservation alone is not feature completion.
- Investigate and implement CPM `copyTransform` behavior or report it as metadata-only with clear validation.
- Continue optimizing only against measured Blender 5.3 profiles, then rerun all exact-artifact regressions.
- Do not start the full sidebar GUI redesign until the user-requested Batch 6 pass is complete.

## Important limitations

- Mesh vertex edits in Edit Mode are detected and rejected; they are not yet converted back into CPM cube geometry.
- Root scale is detected and rejected; CPM root records do not expose a root-scale field.
- `copyTransform` remains editable JSON metadata; its runtime effect is not simulated.
- Templates, tags, and description documents are currently retained as editable JSON Text datablocks, not yet fully mapped to native Blender data.
- No Android validation claim is made for these Batch 6 changes.
