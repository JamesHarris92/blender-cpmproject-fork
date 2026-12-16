# Blockbench CPM Plugin → Blender CPM Studio Feature Audit

Audit date: 2026-12-16  
Blender add-on branch: `feature/guided-workspace-overhaul`  
Audited branch head: `35cac2c4c9d36574aec104845a1aa74226293dfc`  
Upstream: `tom5454/CustomPlayerModels`, Blockbench plugin source under `Web/src/blockbench/java`, shared editor under `CustomPlayerModels/src/shared/java`.  
CPM format baseline: 0.6.28 / project format version 1.

This is a Blockbench-integration feature audit, not a replacement for `CPM_FEATURE_MATRIX.md` or `CPM_0.6.28_PARITY_AUDIT.md`. Those documents already contain the deeper CPM schema, round-trip, and Blender implementation status. This document maps the complete authoring experience exposed by the Blockbench CPM integration to the Blender add-on.

## Status key

- **Implemented** — a Blender-native equivalent is present in the audited branch.
- **Partial** — some functionality exists, but workflow, parity, or verification is incomplete.
- **Missing** — no equivalent was found in the audited branch.
- **Host equivalent** — Blockbench supplies this through its general editor; Blender already has a native equivalent, so we should integrate rather than clone it.
- **Out of scope** — Minecraft runtime or external-service functionality that should not be recreated inside a Blender authoring add-on.
- **Needs verification** — source indicates the feature exists, but its current Blender implementation or exact behavior needs a focused test.

## 1. Project and format integration

| Blockbench CPM capability | Blender CPM Studio status | Notes |
|---|---|---|
| Open/import `.cpmproject` | Implemented | Import pipeline, project-instance isolation, archive preflight and validation. |
| Save/export `.cpmproject` | Implemented | Atomic export, archive preservation, export validation and re-import coverage. |
| New CPM project | Implemented | Classic/slim project creation and initial skin/vanilla roots exist. |
| Save As / recent project lifecycle | Implemented | Persistent recent paths and dirty-state tracking are present. |
| CPM-specific model format preset | Partial | Blender has CPM project setup and working scale; Blockbench format capabilities are registered directly with its host. Blender should have an explicit CPM workspace/project profile rather than imitate a Blockbench format preset. |
| Format-aware import/export warnings | Implemented | Validation and safety report exist; exact UX can be improved. |
| CPM custom properties in host inspector | Implemented/Partial | Typed root/child/project/animation fields exist, but some advanced fields remain raw JSON or partially previewed. |
| CPM-specific visual behavior | Partial | Glow, recolor, visibility and animation channels have Blender previews; Minecraft runtime equivalence is not claimed. |
| Legacy Blockbench plugin conversion | Missing / low priority | Upstream has an old-plugin conversion path. Only needed if real legacy Blockbench CPM files need migration. |
| Reload plugin / embedded CPM editor / view-in-embedded-editor | Out of scope for direct cloning | Blender is the host. We should expose Blender-native CPM Studio panels and a round-trip bridge only if a concrete interoperability use case warrants it. |

## 2. Model hierarchy and geometry authoring

| Blockbench CPM capability | Blender CPM Studio status | Notes |
|---|---|---|
| Vanilla player roots and custom CPM roots | Implemented | Six vanilla roots and all 12 known custom root types are supported. |
| Create root groups / armor / cape / elytra / item-hold / parrot groups | Implemented | Root-group creation, item-hold positions and parrot positions have dedicated operators. |
| Create cube elements | Implemented | CPM cube creation with dimensions, hierarchy and fresh storeID. |
| Nested groups/cubes | Implemented | Model Tree and nested hierarchy import/export. |
| Select hierarchy elements | Implemented | Native CPM Model Tree selects objects into the inspector. |
| Rename, duplicate, delete, reparent | Implemented | Safe subtree operations and identity handling exist. |
| Lock/unlock, visibility, editor visibility | Implemented | CPM properties and Blender controls are mapped. |
| Multi-select hierarchy operations | Partial | Blender multi-selection exists; CPM-aware bulk editing/action parity needs a deliberate pass. |
| Element names, name colors, generated/template markers | Implemented | Metadata controls and preservation exist. |
| Position, rotation, size, offset/pivot | Partial | Position/rotation/box size and safe leaf pivot tools exist; rotated/scaled pivot cases remain guarded. |
| Mesh scale, render scale, MC scale | Implemented/Partial | Separate scale fields and operators exist; some nested/root-scale cases remain constrained. |
| Mirror editing | Implemented | Hierarchy symmetry and mirrored child creation are implemented. |
| Disable vanilla animation per group | Implemented | CPM root property is exposed. |
| CPM copy-transform effect | Partial | Typed settings and Blender driver preview exist; behavior remains an approximation of CPM runtime. |
| CPM item-renderer assignment | Partial | All eight slots are exposed; actual in-game item rendering is not reproduced. |
| Arbitrary mesh / non-cube authoring | Deliberately constrained | CPM cube format is not arbitrary mesh geometry. Keep Blender-native authoring conveniences only where they can be safely converted/baked or explicitly rejected. |

## 3. Transform interaction and snapping

**Important distinction:** the CPM plugin's own position panel provides numeric size, offset, rotation, position and mesh-scale fields. The interactive drag gizmos and transform snapping are largely supplied by Blockbench itself, not by a CPM-only snap implementation. We should adopt the useful Blockbench-style interaction as a Blender-native CPM Studio feature.

| Capability | Blender CPM Studio status | Notes |
|---|---|---|
| Free movement | Host equivalent | Blender already provides unconstrained transforms. |
| Incremental movement snap | Missing | Add CPM Studio transform mode toggle. |
| Free scaling | Host equivalent | Blender already provides unconstrained scaling. |
| Incremental size/scale snap | Missing | Snap resulting CPM dimensions, not merely arbitrary Blender scale factors. |
| Adjustable position increment | Missing | Independent X/Y/Z values, with a linked/unlinked option. |
| Adjustable size increment | Missing | Independent dimension increments, with a linked/unlinked option. |
| Quick toggle between Free and Incremental | Missing | Put the toggle in the CPM Studio Model workspace header/transform tools, not buried in preferences. |
| Numeric inspector respects active mode | Missing | Numeric entry should remain exact by default; offer an explicit snap/round action or a clear preference so typing a precise value is not unexpectedly altered. |
| Axis-constrained transforms | Host equivalent | Reuse Blender transform constraints. |
| Local/world transform orientation | Host equivalent | Reuse Blender transform orientations; expose CPM coordinate interpretation clearly. |

### Proposed snap design

- Two modes: **Free** and **Incremental**.
- One-click toggle in the Model stage and available while transforming.
- Separate increments for **Position** and **Dimensions**; optional per-axis values and a link-all-axes toggle.
- Suggested initial defaults: position 1 CPM unit and dimensions 1 CPM unit. Keep them editable; do not hard-code the assumptions into geometry/export code.
- Snap to an absolute grid in the active transform space, avoiding cumulative rounding drift.
- For size edits, snap the resulting CPM box dimensions while preserving the opposite face/pivot behavior selected by the user.
- Apply to viewport move and scale interactions; do not silently quantize manually typed inspector values.
- Keep rotation snapping separate as a future optional setting; it was not part of the requested initial feature.
- Respect the project's Blender Working Scale so one displayed Blender unit does not accidentally become one CPM unit.
- Ensure mirrored pairs and hierarchy transforms receive the same quantized result, and ensure export/re-import preserves the snapped CPM values.

## 4. Texture, UV and painting

| Blockbench CPM capability | Blender CPM Studio status | Notes |
|---|---|---|
| Skin texture import/reload/reset | Partial | Import/reload and texture-sheet management exist; full reset UX should be checked. |
| Multiple CPM texture sheets | Implemented | Skin, list icon, cape, elytra and optional armor sheets are handled. |
| Texture sheet selection and root association | Implemented | Sheet/root association and material setup exist. |
| Texture resolution/custom grid | Implemented | Logical grids, aspect validation and 8192px guard exist. |
| Box UV editing | Implemented | CPM-pixel UV controls, mirror and grid tools exist. |
| Per-face UV editing | Implemented | Face rectangles, rotation, Auto UV, delete/copy and hidden-face handling exist. |
| UV move/resize/rotate in viewport | Partial | UV Editor handoff and native controls exist; compare interaction parity and usability. |
| UV map export | Implemented/Needs verification | A dedicated UV-map export operator exists; compare layered/selected output options and resulting image layout. |
| 3D paint mode | Host equivalent / Partial | Blender Texture Paint exists; CPM-aware sheet selection, active-element behavior and mobile usability need polish. |
| 2D paint editor | Host equivalent / Partial | Blender Image Editor exists; CPM-specific handoff is present. |
| Pen/brush | Host equivalent | Blender brush tools can supply this; ensure the active CPM image and UVs are correctly connected. |
| Eraser | Host equivalent | Blender paint tools. |
| Fill/bucket | Host equivalent / Partial | Blender tools can supply this; CPM-compatible alpha/color behavior should be checked. |
| Color picker | Host equivalent | Blender picker can be reused. |
| Brush size and alpha | Host equivalent | Blender brush controls; expose helpful CPM Studio shortcuts/presets if needed. |
| Palette / color controls | Partial | CPM color and recolor controls exist; a project palette workflow is not confirmed. |
| Skin layers / second layer generation | Implemented | Vanilla skin-layer generation, second-layer creation and armor-layer generation have dedicated operators. |
| Animated texture regions | Implemented/Partial | Native region authoring and preview exist for skin/list icon/cape/elytra; verify all sheets and CPM runtime equivalence. |
| Texture reset/default armor generation and stitching | Partial | Imported/default sheets and associations exist; CPM-generated/default-sheet behavior needs comparison. |
| Material-to-CPM texture bake | Implemented | Non-destructive bake for supported Principled workflows; unsupported node graphs are rejected. |

## 5. Animation authoring and preview

| Blockbench CPM capability | Blender CPM Studio status | Notes |
|---|---|---|
| CPM animation format and animation files | Implemented | CPM animation documents map to Actions/NLA and export. |
| New animation wizard | Implemented | Blender document creation and metadata editor exist. |
| Animation families: vanilla poses, custom poses, gestures, layers, value layers, setup and finish | Implemented | Lifecycle and metadata coverage exist. |
| Animation name/type/loop/duration | Implemented | Native metadata controls. |
| Additive, priority, order, group | Implemented | Native metadata controls. |
| Layer control/default/max value | Implemented | Native metadata controls. |
| Property/command/must-finish/hidden flags | Implemented | Native metadata controls; runtime execution is not Blender's responsibility. |
| Keyframes for position/rotation/scale | Implemented | Blender Actions and export mapping. |
| Visibility and color keyframes | Implemented | Blender Action channels and preview. |
| Frame add/delete/copy/paste/reverse/clear | Implemented | Frame editor operations exist. |
| Component-level frame editing | Implemented | Transform/color/visibility editing and copy/paste/mirror operations exist. |
| Timeline scrubbing and preview | Implemented/Partial | Blender timeline and CPM preview controls exist; exact runtime semantics remain approximate. |
| CPM interpolation types | Partial | All audited interpolation modes have a bake/evaluator path; continuous CPM runtime behavior is not identical to Blender F-curves. |
| Animation test panel: vanilla pose, gesture, left/right held items | Partial | CPM test panel and controls exist; rendering fidelity is limited by Blender preview. |
| Effects, parrots, custom layers and value sliders | Partial | Test controls exist; Minecraft-only effects/rendering are approximated or not reproduced. |
| Animation encoding/free skin layers | Implemented | anim_enc data is editable/exported. |
| CPM animation channels in Blockbench timeline | Host equivalent | Blender Actions/F-curves are the native equivalent; do not recreate Blockbench's timeline. |

## 6. Templates, generators and project metadata

| Blockbench CPM capability | Blender CPM Studio status | Notes |
|---|---|---|
| Load/create templates | Partial | Template definitions/settings are editable and retained; remote retrieval/execution is not fully implemented. |
| Typed template arguments | Partial | Template argument metadata exists; complete generation/application needs work. |
| Generate template geometry | Missing/Partial | Existing generated elements can be preserved; full remote/custom template generation remains open. |
| Template texture settings | Partial | Metadata and references are editable; embedded template textures are not fully decoded for preview. |
| Template display elements and part assignment | Implemented | StoreID mapping and round-trip support exist. |
| Description name/text/camera settings/copy protection | Implemented | Native properties and panel. |
| 256x256 model icon | Implemented | Validated import/replacement/edit/removal workflow. |
| Tags (items/blocks/entities/biomes) | Implemented | Editable structured data. |
| Project properties and render transforms | Implemented | Typed project settings cover audited fields. |
| CPM safety profiles and export-size/texture/element warnings | Implemented/Partial | Global profiles and safety report exist; exact per-player/server settings are runtime-specific. |
| Keybinds | Partial | Nine Blender-native CPM keymap operators exist; full CPM keybind parity and camera/mouse settings are not present. |
| Error log | Partial | Blender diagnostics/reporting exists; not the same as CPM runtime error log. |
| Paste manager / model browser / in-game test connection | Out of scope or Missing | Not required for offline Blender authoring; consider only if a concrete workflow demands it. |

## 7. Blockbench host features that should be reused, not copied

These are provided by Blockbench's general editor rather than uniquely implemented by the CPM plugin. Blender already has corresponding systems; CPM Studio should integrate with them.

- 3D viewport navigation, gizmos, axis constraints and transform orientations.
- Outliner hierarchy, selection, multi-selection, grouping and context menus.
- Cube creation, duplicate/delete and standard mesh editing.
- UV Editor, texture paint, image editor, color picker and brush settings.
- Animation timeline, keyframes, interpolation/graph editing.
- Undo/redo, keyboard shortcuts, tool search and workspace/layout management.
- Project save dialogs, file browser and image import/export.

The missing work is not to rebuild those systems. It is to make them CPM-aware, predictable, and discoverable inside the six-stage CPM Studio workspace.

## 8. Highest-priority gaps for review

1. **Transform snap system** — free/incremental toggle, independent adjustable position and dimension increments, absolute-grid behavior, mirrored/hierarchy consistency.
2. **Model authoring completeness** — root creation shortcuts, multi-select editing, robust pivot behavior, nested/root transform edge cases.
3. **Template execution** — fetch/import, typed arguments, generate/regenerate geometry, template textures and stable storeID assignment.
4. **Texture authoring polish** — CPM-aware paint handoff, reset/default sheet behavior, paint/fill/eraser workflows, UV interaction parity.
5. **Animation preview fidelity** — clearly identify approximations and close the remaining gaps between Blender preview and CPM runtime.
6. **CPM-specific quick tools** — most core generators already exist (root groups, item-hold positions, parrots, second skin layer, armor layers, UV export, additive-animation repair and model conversion); audit exact defaults, UX and parity rather than rebuilding them.
7. **Workflow polish** — complete stage panels, contextual actions, keymaps, warnings and beginner/advanced presentation.

## 9. Source files inspected

Blockbench integration:
- `Web/src/blockbench/java/com/tom/cpm/blockbench/PluginStart.java`
- `Web/src/blockbench/java/com/tom/cpm/blockbench/BBActions.java`
- `Web/src/blockbench/java/com/tom/cpm/blockbench/format/CPMCodec.java`
- `Web/src/blockbench/java/com/tom/cpm/blockbench/format/CPMVisuals.java`
- `Web/src/blockbench/java/com/tom/cpm/blockbench/format/ProjectGenerator.java`
- `Web/src/blockbench/java/com/tom/cpm/blockbench/format/AnimationWizard.java`
- `Web/src/blockbench/java/com/tom/cpm/blockbench/convert/ProjectConvert.java`
- `Web/src/blockbench/java/com/tom/cpm/blockbench/convert/BlockbenchImport.java`
- `Web/src/blockbench/java/com/tom/cpm/blockbench/convert/BlockbenchExport.java`
- `Web/src/blockbench/java/com/tom/cpm/blockbench/ee/EmbeddedEditorHandler.java`

Shared CPM editor:
- `CustomPlayerModels/src/shared/java/com/tom/cpm/shared/editor/gui/PosPanel.java`
- `CustomPlayerModels/src/shared/java/com/tom/cpm/shared/editor/gui/DrawToolsPanel.java`
- `CustomPlayerModels/src/shared/java/com/tom/cpm/shared/editor/gui/TreePanel.java`
- `CustomPlayerModels/src/shared/java/com/tom/cpm/shared/editor/gui/UVPanel.java`
- `CustomPlayerModels/src/shared/java/com/tom/cpm/shared/editor/gui/PerfaceUVPanel.java`
- `CustomPlayerModels/src/shared/java/com/tom/cpm/shared/editor/gui/TextureEditorPanel.java`
- `CustomPlayerModels/src/shared/java/com/tom/cpm/shared/editor/gui/AnimPanel.java`
- `CustomPlayerModels/src/shared/java/com/tom/cpm/shared/editor/gui/AnimTestPanel.java`
- `CustomPlayerModels/src/shared/java/com/tom/cpm/shared/editor/gui/popup/CopyTransformSettingsPopup.java`
- `CustomPlayerModels/src/shared/java/com/tom/cpm/shared/editor/gui/popup/ExportUVMapPopup.java`
- `CustomPlayerModels/src/shared/java/com/tom/cpm/shared/gui/panel/SettingsPanel.java`

Blender comparison:
- `docs/CPM_FEATURE_MATRIX.md`
- `docs/CPM_0.6.28_PARITY_AUDIT.md`
- `docs/GUI_SYMMETRY_OVERHAUL_HANDOFF.md`
- Current add-on modules under `io_scene_cpmproject/`.

**Audit limitations:** source-level feature mapping only. This is not a fresh Blockbench Android hands-on test, nor a new Blender runtime test. The existing matrix's documented Blender 5.3 fixtures remain the evidence for completed Blender items. Android validation remains with the user.
