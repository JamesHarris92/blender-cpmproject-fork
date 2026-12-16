# CPM Blender add-on — current handoff

Updated: 2026-12-16  
Repository: `JamesHarris92/blender-cpmproject-fork`  
Active continuation branch: `feature/guided-workspace-overhaul` (based on `rebuild/six-batch`)  
CPM reference: `tom5454/CustomPlayerModels` v0.6.28, commit `d7981b502b64916ca116b74d32d85d797f4e52c8`  
Blender target: 5.3.0

## Goal and working rules

The 1.0 goal is real CPM 0.6.28 **project-authoring parity inside Blender**, not merely an importer/exporter or preservation of opaque JSON. Blender is the editable source of truth; export is a validated conversion to `.cpmproject`.

Minecraft-only runtime integrations (networking, in-game player rendering, server plugins and mod-loader integration) are outside this Blender authoring target.

- Work only on `rebuild/six-batch`; do not touch `main` or `development`.
- Inspect the current matrix, audit and handoffs before continuing. Do not redo accepted batches or repeat stale implementation.
- Inspect pinned CPM source before inventing format semantics.
- User handles Android testing; do not block development on it or claim Android validation from desktop/static tests.
- Keep user updates concise. A 👍 means continue.
- Distinguish implementation, static CI, Blender runtime tests, Android tests and release acceptance. Never claim a test passed unless it actually ran.
- Keep a concise handoff updated after meaningful milestones; downloadable handoff every five meaningful changes.

## Source of truth and project documents

- `docs/CPM_FEATURE_MATRIX.md`: live acceptance checklist. A feature is complete only with native Blender editing, export and round-trip verification. Preserved-only fields do not count.
- `docs/CPM_0.6.28_PARITY_AUDIT.md`: pinned upstream source audit and feature inventory.
- `docs/BLOCKBENCH_CPM_PLUGIN_PARITY_AUDIT.md`: Blockbench CPM plugin + shared editor feature inventory mapped against the current Blender branch, including the requested Free/Incremental transform snapping specification.
- `docs/ROADMAP.md`: batch plan and release gates.
- `docs/BATCH11A_HANDOFF.md`: project/player settings and safety.
- `docs/BATCH11B_HANDOFF.md`: lifecycle, safety profiles, description/icon, keymaps, texture/UV, model tree and diagnostics.
- `docs/BATCH9_HANDOFF.md`, `docs/BATCH10_HANDOFF.md`: accepted prior batch scope and limitations.

## Accepted implementation checkpoints

- Batches 1–6: import/export foundation, archive safety/preservation, editable geometry/metadata, texture/material basics, animation foundations and real Death Claw round-trip.
- Batch 7: element inspector, hierarchy operations, cube creation/resize, scale/rscale, safe leaf pivot tools. Root scaling, nested-parent scaling and arbitrary topology remain limited.
- Batch 8A: box/singleTex/per-face UV restore, face visibility and grid metadata.
- Batch 9: animation document lifecycle, metadata, frame/component authoring, interpolation bake paths and animation test controls. Continuous CPM runtime arbitration/rendering remains approximate.
- Batch 10: templates, typed arguments, nested geometry generation, tags and model utilities. Live HTTPS fetch was not validated because of DNS restrictions; embedded template textures are retained but not decoded into preview materials.
- Batch 11A: all CPM project/player property controls and safety estimate.
- Batch 11B: global safety profiles, nine configurable keymaps, New Classic/Slim, Open/Save/Save As/recent projects, dirty-state checks, description/icon editor, animated texture region authoring, texture sheet/UV tools, Model Tree and diagnostics.

## Latest installable package checkpoint

Latest implementation source: CopyTransform editor `76bf72c772104bb0aa56f1f75965939df2638ab8`; preview refresh `63ae7910923599cf178708006faca3fb450e0760`; unknown-field test `008c8b29f57a6d09ac475f8e1c33df22ca97c1d0`; offset/MC Scale remain included  
Branch: `rebuild/six-batch`  
GitHub Actions run: `49553792839` (source and regression-script syntax compilation plus exact-branch package succeeded)  
Artifact ID: `16885433390`  
Artifact: `cpmproject-addon-45465191dcf003969eb0a6f8cc04859e830cab7e`  
SHA-256: `83acc5c984b32ad5fcbc5c348754d8421bab7d7e2b04deef02c9b3a7f08b2809`

Exact downloaded ZIP integrity and local Python compileall passed. These are package/static checks, **not Blender runtime tests**.

New regression scripts syntax-compiled by CI but not yet executed in Blender 5.3 during the latest continuation:
- `tests/batch11b_animated_texture_regions_smoke.py`
- `tests/batch11b_texture_sheet_validation_smoke.py`
- `tests/batch11b_workspace_diagnostics_smoke.py`

The current execution environment did not have the previously used Blender 5.3 binary available. Do not mark these new feature rows complete until the scripts run against the exact installable package and Death Claw regression passes.

## Current remaining parity priorities

1. Run the latest package in Blender 5.3.0 with the supplied Death Claw fixture and all Batch 11B smoke scripts; fix runtime issues before accepting the new UI.
2. Implement and test non-destructive baking from editable Blender materials/nodes to CPM-supported texture sheets.
3. Complete dedicated texture painting and UV authoring parity beyond the new Image Editor/UV Editor handoffs, logical grid controls and pixel-offset operator.
4. Run Blender regression for the new offset, MC Scale, itemRenderer and UV authoring controls; only the operator implementations and syntax checks are currently verified.
5. Uniform root scaling and explicit mesh/render scale on nested parents now have dedicated apply paths; remaining transform work is arbitrary untracked parent scale and rotated/scaled pivot semantics.
6. Complete known project-file/archive preservation coverage, workspace discoverability, diagnostics/recovery and measured memory/performance checks. A Model Tree and diagnostics report are implemented but still need Blender runtime verification.
7. Reconcile every remaining feature-matrix row and run final exact-artifact import/edit/export/fresh-import tests before calling 1.0 complete.

Do not label 1.0 complete while any required matrix feature remains partial, open or unverified.


## Blockbench CPM plugin parity audit — 2026-12-16

- Added `docs/BLOCKBENCH_CPM_PLUGIN_PARITY_AUDIT.md` on `feature/guided-workspace-overhaul`.
- Inspected the upstream Blockbench integration, codec, import/export conversion, visual hooks, project generator, animation wizard, embedded editor bridge, and shared CPM editor panels for transforms, drawing, hierarchy, UVs, textures, animation and test preview.
- Compared the feature groups with the existing live matrix and current branch modules. Existing generators (root groups, item-hold positions, parrots, second skin layer, armor layers, UV export, additive-animation repair and model conversion) are credited as implemented rather than re-added to the backlog.
- Important distinction: the CPM plugin's numeric position panel does not implement the interactive transform snapping. Blockbench's host supplies much of that interaction. Blender CPM Studio's new proposed feature is a native **Free / Incremental** toggle with independent adjustable position and dimension increments, absolute-grid snapping, and mirrored/hierarchy consistency.
- This was a documentation/audit change only. No addon code was changed and no new Blender runtime tests were run.
- Audit commit: `2f4918ec5e9cba8eda758af93532ea2178e4d113`.


## Corrected Blockbench core-editor audit — 2026-12-16

- User clarified that the requested benchmark is **Blockbench's core application/editor**, not its CPM plugin. The earlier plugin-focused audit was the wrong scope.
- Replaced `docs/BLOCKBENCH_CPM_PLUGIN_PARITY_AUDIT.md` with a full Blockbench editor comparison covering interface/modes, viewport/navigation, selection, modeling/transforms, hierarchy/pivots, UV tools, texture painting, animation/timeline, display/reference tools and extensibility.
- The comparison distinguishes native Blender capabilities from CPM Studio integration gaps. It does not propose rebuilding Blender's native editors.
- Highest-priority candidate gaps include CPM Free/Incremental transform snapping, dedicated vertex snap, inflate/deflate, curated CPM modeling toolbar, paint/palette workflow, UV convenience tools, animation optimize/retarget/merge, and mode-aware workspace presets.
- Audit source: official Blockbench Overview & Tips and API/module documentation. This is a source/documentation audit; no addon implementation or Blender runtime tests were performed.
- Corrected audit commit: `818de8859e3ff884337a4174ed4e8026a658586b`.
