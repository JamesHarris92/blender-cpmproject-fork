# Blockbench Core Editor → Blender CPM Studio Feature Audit

**Corrected audit scope:** Blockbench's own editor, not the Customizable Player Models plugin.  
Audit date: 2026-12-16  
Blender add-on branch: `feature/guided-workspace-overhaul`  
Audited branch head before this document update: `ffa3d3f01a4b0968268f091c1e7235e25965a37b`

## Purpose

Identify the useful capabilities of the Blockbench application itself and compare them with:
1. Blender's existing native tools;
2. the CPM Studio add-on's current integration of those tools;
3. functionality that is still missing and should be added to CPM Studio.

The goal is **Blockbench's convenient low-poly modeling workflow inside Blender**, not a second miniature 3D editor and not a copy of the CPM plugin. The CPM plugin remains relevant only as a format-compatibility reference.

## Status meanings

- **Native Blender** — Blender already has a capable equivalent. Do not recreate it; make sure CPM Studio exposes or documents the correct workflow.
- **Integrated** — the add-on already has a CPM-specific implementation or useful handoff.
- **Partial** — some pieces exist, but the Blockbench-style workflow is incomplete.
- **Missing** — no comparable CPM Studio feature was found in the audited source.
- **Format-limited** — useful as a Blender authoring feature, but CPM export cannot represent the result directly. Must be converted, baked, or rejected with a clear warning.
- **Out of scope** — Blockbench capability is specific to unrelated formats or online services and is not a CPM Studio requirement.

This is a source and documentation audit, not a claim that all Blender-native equivalents have been runtime-tested on the user's Android device.

## 1. Editor layout, modes and workflow

| Blockbench core feature | Blender / CPM Studio comparison | Status |
|---|---|---|
| Dedicated Edit, Paint, Animate and Display modes | CPM Studio has six guided stages in a sidebar, but they are not mutually exclusive editor modes that reconfigure the workspace/toolbars. Blender workspaces and modes provide the native foundation. | Partial |
| Mode-specific panels and toolbars | Six stage panels exist; no complete contextual toolset that changes with a dedicated modeling/painting/animation mode. | Partial |
| Customizable main toolbar | Blender tool shelf, toolbar and workspaces are native; CPM-specific quick toolbar is not implemented. | Native Blender / Missing CPM integration |
| Customizable sidebars/panels | Blender workspace and editor layout are native. CPM Studio stage panels exist. | Integrated / Native Blender |
| Hide/show sidebars quickly | Blender N-panel/T-panel toggles exist. No dedicated CPM Studio focus toggle found. | Native Blender |
| Status bar with active tool hints, model identifier, warnings and FPS | Blender status bar exists; CPM diagnostics report exists, but a persistent CPM-aware status strip is absent. | Partial |
| Context-sensitive numeric sliders | Blender property fields and operator panels exist; Blockbench's drag-on-number, modifier-step, click-to-type and double-click-reset interaction is not replicated as a unified CPM control. | Partial |
| Numeric expression inputs (e.g. add/subtract/multiply current values across selection) | Blender has Python expressions in some fields and multi-object editing, but no general safe CPM transform expression editor. | Missing |
| Searchable actions / tool discovery | Blender operator search exists. CPM-specific operators are not comprehensively discoverable through a curated command list. | Native Blender / Partial |
| Undo/redo and autosave/backup | Blender provides undo and save recovery facilities. CPM lifecycle adds dirty-state and save protection; no CPM-specific timed backup manager. | Native Blender / Partial |
| Mouse, trackpad and alternate keymaps | Blender has native keymap preferences; CPM add-on currently registers nine configurable CPM keymaps. | Integrated / Partial |
| Tool modifier hints | Blender shows some hints; no systematic CPM Studio tool hint system. | Partial |

## 2. Viewport, navigation and selection

| Blockbench core feature | Blender / CPM Studio comparison | Status |
|---|---|---|
| Orbit, pan, zoom | Native Blender viewport. | Native Blender |
| Preset camera/orbit directions | Blender numpad/view controls and orbit gizmo. | Native Blender |
| Multiple viewport navigation keymaps | Blender supports configurable keymaps; CPM does not need a duplicate camera controller. | Native Blender |
| Transform gizmos for move, resize and rotate | Native Blender gizmos. | Native Blender |
| Selection in viewport and hierarchy | Blender viewport and Outliner selection; CPM Model Tree adds CPM-aware hierarchy selection. | Integrated |
| Ctrl multi-select / Shift range select / group selection | Native Blender selection and Outliner; verify CPM multi-selection actions remain safe for mixed root/child selections. | Native Blender / Partial |
| Select elements by UV island | Blender UV Editor supports selection sync and linked selection; CPM-specific selection mapping is not surfaced as a guided action. | Partial |
| Select all / invert / linked / similar | Native Blender. | Native Blender |
| Sidebar hide/show and focus viewport | Native Blender. | Native Blender |
| Textured, solid and wireframe preview | Native Blender viewport shading modes. | Native Blender |
| Grid visibility and grid resolution | Blender overlays and snapping settings; no CPM-specific pixel-unit grid preset tied to project working scale. | Partial |
| Reference/background images and blueprint views | Blender background images/reference objects and image editor. No CPM Studio quick-add/reference manager found. | Native Blender / Partial |
| Screenshot/model preview angles | Blender camera/render tools and viewport screenshots; no CPM-specific preset screenshot utility. | Native Blender / Missing |
| Persistent model warnings in editor status | CPM diagnostics panel exists, not a compact always-visible status warning. | Partial |

## 3. Modeling and transform tools

| Blockbench core feature | Blender / CPM Studio comparison | Status |
|---|---|---|
| Add cube/cuboid | CPM cube creation operator exists. | Integrated |
| Resize cube using dedicated tool | Blender scale and edit tools; CPM-aware box-size constraints and local-scale operator exist. | Integrated / Partial |
| Move tool | Blender move gizmo and G/R shortcuts. | Native Blender |
| Rotate tool | Blender rotate gizmo and R shortcuts. | Native Blender |
| Pivot tool for interactive pivot placement | CPM safe leaf pivot-centering exists; dedicated viewport pivot manipulation equivalent is not complete. | Partial |
| Position/size/pivot/rotation sliders | CPM inspector and geometry operators exist; unified Blockbench-like numeric slider behavior is incomplete. | Partial |
| Free vs incremental movement and scaling | Blender snapping exists, but no dedicated CPM Studio one-toggle Free/Incremental behavior with independent CPM position and dimension increments. | **Missing — priority** |
| Configurable grid resolution | Blender snap increments are native; CPM Studio needs settings tied to CPM units and working scale. | Partial |
| Absolute grid snapping rather than cumulative rounding | Must be designed into CPM-specific transform snapping. | Missing |
| Independent position and dimension increments | Not found in current add-on. | Missing |
| Per-axis or linked increment controls | Not found in current add-on. | Missing |
| Scale/resize while preserving opposite face or chosen pivot | Blender pivot modes and transform orientations exist; CPM box editing needs a dedicated, reliable implementation. | Partial |
| Inflate/deflate uniformly on all axes while preserving UVs | Blender Alt+S Shrink/Fatten is a nearby host tool, but CPM cube inflate semantics and UV preservation are not exposed as a CPM operation. | Missing CPM integration |
| Center pivot to selection | Safe leaf pivot-centering exists; verify center-of-selection and root/nested cases. | Partial |
| Vertex Snap between two model vertices | Blender snapping can snap vertices/edges/faces; no dedicated CPM vertex-to-vertex pick tool or distance-measure mode found. | Partial / Missing CPM workflow |
| Vertex snap Move or Scale modes | No Blockbench-style two-click source/target vertex workflow. | Missing |
| Vertex snap distance/tape-measure readout | Blender Measure tool exists; no CPM Studio integrated measure workflow. | Native Blender / Missing integration |
| Global, local and bone transform spaces | Blender transform orientations, local/global modes and armature spaces. | Native Blender |
| 90-degree rotate actions that preserve per-face UV semantics | Blender rotate is native; CPM-specific discrete rotation with UV preservation needs an explicit operator and tests. | Partial |
| Flip/mirror selected elements on X/Y/Z | CPM hierarchy symmetry exists, including root hierarchy and paired child mirroring. Need one-shot flip/duplicate-and-rename UX parity and axis coverage review. | Integrated / Partial |
| Automatic left/right name swap on mirror | No general left/right naming swap tool identified. | Missing |
| Center selected geometry on chosen axis | Blender align tools exist; no CPM quick center operation. | Native Blender / Missing integration |
| Inflate/deflate to solve z-fighting | Blender geometry editing works; CPM-specific face/UV-safe operation absent. | Partial |
| Grouping, parenting, reparenting and hierarchy operations | Blender parenting and Outliner plus CPM Model Tree/subtree operations. | Integrated |
| Lock/hide/show groups and elements | Blender object controls plus CPM properties. | Integrated |
| Duplicate/delete/rename | Blender and CPM subtree operators. | Integrated |
| Mesh modeling (vertices, edges, faces) | Blender Edit Mode is substantially more capable than Blockbench mesh tools. CPM exporter currently expects supported cube topology and rejects unsupported topology. | Native Blender / Format-limited |
| Extrude, inset, loop cuts, bevel, merge, bridge, dissolve, knife, proportional editing | Native Blender mesh tools; CPM export requires conversion into supported CPM cubes or a clear unsupported-geometry warning. | Native Blender / Format-limited |
| Mesh element type support (mesh, locator, null, spline, texture mesh etc.) | Blender has meshes, empties, curves and other object types; CPM export support is narrower. | Native Blender / Format-limited |
| Model scaling and coordinate centering | Blender transforms and project working-scale anchor; CPM scale conversion paths exist. | Integrated |
| Background/reference image alignment | Blender reference images; no CPM wizard. | Native Blender / Partial |

### Requested snap system — concrete specification

This should be a CPM Studio feature, not just a pointer to Blender's generic snapping menu.

- A highly visible **Free / Incremental** toggle in the Model stage and transform toolbar.
- Free: no quantization.
- Incremental: quantize the resulting CPM position or CPM dimensions to an absolute grid.
- Independent Position and Dimensions increment values.
- Each increment can be linked across axes or configured separately for X/Y/Z.
- User can change increments without opening Preferences; retain them per project or as user defaults (implementation decision during design).
- Correctly convert between CPM units and Blender Working Scale.
- For resizing, preserve the selected pivot/opposite-face behavior; do not introduce center drift.
- Mirrored pairs and descendants must receive consistent results.
- Exact numeric typing should remain exact unless the user explicitly invokes snap/round; do not unexpectedly quantize typed values.
- Rotation snapping should be a separate option, not silently coupled to position/size.
- Suggested default increment: 1 CPM unit for position and dimensions, editable by the user.

## 4. Hierarchy, bones and pivots

| Blockbench core feature | Blender / CPM Studio comparison | Status |
|---|---|---|
| Tree Outliner | Blender Outliner and CPM Model Tree. | Integrated |
| Groups/bones and nested hierarchy | Blender object parenting and armatures; CPM hierarchy represented as objects and metadata. | Integrated |
| Bone parenting and child-follow behavior | Blender armatures; current CPM generated rig uses non-deforming bones and Child Of constraints. | Integrated / Partial |
| Rename, reorder, reparent, duplicate, delete | Blender and CPM subtree operations. | Integrated |
| Lock, visibility, editor visibility | Blender plus CPM-specific properties. | Integrated |
| Pivot editing | Blender origins and armature bone heads; CPM safe pivot tools. | Partial |
| Bone naming conventions and left/right naming | Blender supports naming; no CPM left/right auto-rename-on-mirror utility found. | Partial |
| Rig controls and IK | Blender armature/constraints; optional Rigify direction documented, generator not yet implemented. | Partial |
| Vertex snapping to connect parts | Blender native snap; dedicated Blockbench-like CPM workflow absent. | Partial |

## 5. UV editing

| Blockbench core feature | Blender / CPM Studio comparison | Status |
|---|---|---|
| Box UV and per-face UV | Both supported by CPM import/export and dedicated controls. | Integrated |
| UV editor with larger/full-view option | Blender UV Editor can be maximized or placed in another area; CPM Studio does not open a guided full-size UV workspace. | Native Blender / Partial |
| UV face tabs and face-specific editing | CPM per-face UV panel edits rectangles/rotation and Auto UV. | Integrated |
| UV position and scale controls | Blender UV Editor and CPM pixel offset; guided CPM UV controls are partial. | Partial |
| UV overlay for all elements | Blender UV overlays and selection sync; CPM-specific overlay preset not found. | Partial |
| Mirror UV X/Y | CPM mirror UV and symmetry helpers exist; explicit per-face X/Y mirror quick actions should be checked. | Partial |
| Rotate UV left/right | Per-face UV rotation supported; quick toolbar actions not confirmed. | Partial |
| Auto UV based on face dimensions | CPM Auto UV controls and calculations exist. | Integrated |
| Relative Auto UV | No separate equivalent found. | Missing |
| UV project from view | Blender UV Project unwrap is native; no CPM-friendly operator/guard for six-face CPM boxes. | Native Blender / Partial |
| Apply UV to all faces | CPM copy-to-all operation exists. | Integrated |
| Maximize UV to texture | Blender pack/scale tools; CPM quick action not identified. | Partial |
| Reset/remove face UV | CPM delete/copy/Auto UV controls; reset-face parity needs confirmation. | Partial |
| Move UV to cursor | Blender UV cursor/pivot tools; no CPM quick action identified. | Native Blender / Missing integration |
| Connect UV faces / merge UV vertices | Blender UV welding and stitching tools. | Native Blender |
| Snap UV to pixels | Blender UV snapping; CPM pixel grid/offset controls exist but no dedicated snap-selected-UV-to-CPM-pixels action identified. | Partial |
| Cycle/invert UV vertex order | No CPM utility found. | Missing |
| Move texture with UV | Blender UV/image workflows can accomplish this with setup; no CPM Studio toggle found. | Missing integration |
| UV map export/template | Dedicated UV map export exists. | Integrated |
| Cullface/tint per face | Not a general CPM project feature; don't add unless CPM format/runtime supports it. | Out of scope / Format-limited |

## 6. Texture painting and image tools

| Blockbench core feature | Blender / CPM Studio comparison | Status |
|---|---|---|
| Paint directly on 3D model | Blender Texture Paint mode. CPM texture sheets and materials are connected; mobile usability and guided handoff need work. | Native Blender / Partial integration |
| Paint in 2D UV/image editor | Blender Image Editor and Texture Paint. | Native Blender |
| Brush presets | Blender brush assets/settings; no CPM-specific presets. | Native Blender / Missing integration |
| Brush size, opacity, softness | Blender brush controls. | Native Blender |
| Paint bucket with multiple fill modes | Blender fill tools/add-ons; no curated CPM fill workflow found. | Partial |
| Eraser/transparency | Blender Texture Paint erase alpha and image editing. | Native Blender |
| Color picker / sample from model or reference | Blender picker and eyedropper. | Native Blender |
| HSV color picker | Blender color picker. | Native Blender |
| Color history | Blender UI may expose recent colors depending editor/version; no CPM-managed history. | Native Blender / Partial |
| Project palette | No CPM palette manager with import/export/generate/sort/load found. | Missing |
| Add sampled color to palette | No CPM palette workflow found. | Missing |
| Draw filled/hollow rectangle | Blender image paint tools and external image editor; no CPM-focused tool palette. | Native Blender / Partial |
| Draw filled/hollow ellipse | Blender image paint tools/external editor; no CPM-focused tool palette. | Native Blender / Partial |
| Gradient tool | Blender image editor/paint capabilities; no CPM-focused workflow. | Native Blender / Partial |
| Copy/cut/paste texture region | Blender image editor selection/copy; no CPM-specific paint-region workflow. | Native Blender / Partial |
| Brush line with Shift | Blender supports line/straight-line paint workflows depending tool. | Native Blender |
| Mirror painting across model | Blender symmetry/mirror painting support; no verified CPM project preset ensuring correct opposite UV/texture mapping. | Partial |
| Lock alpha | Blender alpha lock/paint settings; no CPM quick toggle. | Native Blender / Partial |
| Painting pixel grid overlay | Blender grid/UV overlays; CPM-specific paint-grid toggle absent. | Partial |
| Paint palette import/export/generate/sort | No CPM palette system. | Missing |
| Texture list, create/import texture | CPM sheet manager supports known CPM sheets; Blender image datablocks handle general textures. | Integrated |
| Live 3D preview while external editor paints | Blender image reload/paint workflow; live external-editor sync needs verification. | Partial |
| Animated texture authoring | CPM animated region editor exists. | Integrated |

## 7. Animation tools and timeline

| Blockbench core feature | Blender / CPM Studio comparison | Status |
|---|---|---|
| Animation list and create/import | CPM animation document lifecycle and import/export. | Integrated |
| Animation properties and duration | CPM metadata editor and Blender Actions/NLA. | Integrated |
| Position/rotation/scale keyframes | Blender Actions and F-curves. | Native Blender / Integrated |
| Keyframe panel with direct numeric transform entry | Blender N-panel and Dope Sheet; CPM component/frame editor exists. | Partial |
| Timeline keyframe view | Blender Dope Sheet/Action Editor. | Native Blender |
| Graph editor | Blender Graph Editor is more capable. | Native Blender |
| Switch between keyframe and graph views | Blender editor-type switch/workspaces. | Native Blender |
| Channel filters / hide empty channels | Blender channel filters and channel region. | Native Blender |
| Clear timeline / isolate selected bones | Blender channel visibility/isolation; CPM quick operation not found. | Native Blender / Partial |
| Animation markers | Blender timeline markers. | Native Blender |
| Playback speed | Blender playback settings; CPM Studio preview speed controls need confirmation. | Native Blender / Partial |
| Previous/next keyframe | Blender timeline navigation. | Native Blender |
| Play/stop animation | Blender timeline playback and CPM preview. | Integrated |
| Timecode entry and snapping | Blender current-frame controls; CPM frame editor. | Native Blender |
| Keyframe multi-select and box selection | Blender Dope Sheet. | Native Blender |
| Keyframe color coding | Blender keyframe types/markers; Blockbench's keyframe color organization is not a one-to-one requirement. | Native Blender / Partial |
| Copy/paste/reverse/clear frame operations | CPM frame editor implements these. | Integrated |
| Interpolation type editing | CPM interpolation metadata and bake evaluator; Blender F-curves. | Integrated / Partial runtime fidelity |
| Optimize animation/reduce keyframes | Blender simplify curves tools exist; no CPM-aware optimize operator found. | Missing integration |
| Retarget animation to other bones/elements | Blender retarget workflows/add-ons; CPM StoreID-based retargeting tool not found. | Missing |
| Merge animation clips | Blender NLA strips can combine; no CPM-specific merge operator found. | Missing integration |
| Bake IK animation | Blender bake action/visual keying; CPM rig-to-animation bake exists. | Integrated |
| Bake displayed pose into model/rest pose | CPM apply-rig-pose operator exists; exact one-frame bake workflow can be improved. | Integrated |
| Animation groups/controllers/states | CPM has animation families/layers, but Blockbench controllers may be format-specific. CPM runtime semantics should govern. | Format-limited |
| Animate effects/sounds/instructions | Not represented by the CPM target workflow currently; Minecraft/Bedrock-specific effects are not CPM Studio requirements. | Out of scope |
| Preview animations | Blender viewport plus CPM animation test panel. Minecraft runtime arbitration/rendering remains approximate. | Partial |

## 8. Display, references and presentation

| Blockbench core feature | Blender / CPM Studio comparison | Status |
|---|---|---|
| Display mode for hand, ground, GUI, frame, head and third-person slots | CPM project has render and first-person hand transforms, but Blockbench's Minecraft item-display slot system is a different format feature. | Format-limited |
| Slot transform presets and copy/paste | Could inspire reusable CPM render-transform presets where semantics match. | Partial / Candidate |
| Reference model preview | Blender can import/reference models; CPM-specific mannequin/armor-stand preview helper not identified. | Missing integration |
| Background blueprint/reference images | Blender reference images. | Native Blender |
| Preset camera angles and screenshot capture | Blender camera/render system; convenience operators could be added. | Native Blender / Candidate |
| Model view modes | Blender solid/material/rendered/wireframe. | Native Blender |

## 9. Plugin ecosystem and extensibility

| Blockbench core feature | Blender / CPM Studio comparison | Status |
|---|---|---|
| Plugin manager/store | Blender extensions system. | Native Blender |
| Third-party modeling/painting/animation extensions | Blender Python add-ons and extensions. | Native Blender |
| Format plugins | Blender import/export add-ons; CPM codec is native to this add-on. | Native Blender |
| Custom toolbars/actions | Blender UI API and keymaps. | Native Blender |
| Plugin API for custom panels/operators | Blender Python API. | Native Blender |
| User-created presets and templates | Blender assets and CPM template data; template generation/application remains incomplete. | Partial |

## 10. Highest-value features to bring into CPM Studio

This list deliberately prioritizes useful Blockbench conveniences that are not already covered by Blender's stronger native tools.

1. **CPM Free / Incremental transform mode** — quick toggle; independent editable position and dimension increments; per-axis/link controls; absolute CPM-space grid; correct behavior with working scale, pivots and symmetry.
2. **Dedicated CPM vertex snap tool** — pick a source vertex and target vertex, move or scale the selected part to align; show distance while hovering; preserve CPM cube topology and UVs.
3. **CPM Inflate/Deflate** — uniformly expand/shrink a box on all axes without damaging its UV mapping; validate against CPM size/position limits.
4. **CPM modeling toolbar** — curated move/resize/rotate/pivot/vertex-snap/flip/center/inflate actions and context-sensitive help, while invoking Blender tools underneath.
5. **Selection and transform improvements** — multi-select-safe CPM operations, UV-island-to-element selection, left/right name swap, center-on-axis and discrete 90-degree rotate with UV-safe behavior.
6. **Texture paint workflow** — one-click open correct CPM image in Texture Paint/Image Editor, clear active sheet, brush/fill/eraser/picker setup, mirror-paint preset, alpha lock and pixel-grid toggle.
7. **Palette manager** — project palette with add/sample, history, import/export, generate and sort.
8. **UV convenience tools** — pixel snap, relative Auto UV, reset/maximize/mirror/rotate actions, UV overlay preset, texture-with-UV toggle and full-size UV workspace.
9. **Animation convenience tools** — CPM-aware optimize, retarget, merge, channel filtering and one-click graph/Dope Sheet layout.
10. **Mode-aware workspace** — Model / Paint / Animate workspace presets that reorganize Blender editors and show the relevant CPM tools without replacing Blender's native editors.
11. **Reference and presentation tools** — reference image setup, CPM mannequin/reference preview, saved camera angles and model screenshot.
12. **Numeric expression controls** — safe per-selection arithmetic entry for position, dimensions, rotation and other CPM numeric properties; no arbitrary code execution.

## 11. Explicitly do not clone

- Blockbench's viewport, Outliner, Dope Sheet, Graph Editor, UV Editor, Image Editor, color picker, mesh Edit Mode, undo system or plugin framework. Blender already has stronger equivalents.
- Blockbench's CPM plugin panels and CPM-specific data editor as a separate second UI. Our existing CPM Studio data model/editor is the compatibility layer.
- Minecraft block/item display slots unless the CPM format has matching semantics.
- Bedrock animation controllers, Molang, particles, sounds, and format-specific export features unless a future CPM requirement explicitly calls for them.
- Arbitrary mesh deformation as if it were exportable CPM cube geometry. Blender can be used for advanced authoring, but CPM export must bake/convert supported results or clearly reject unsupported data.

## 12. Sources and method

Blockbench core feature documentation:
- Overview & Tips: https://blockbench.net/wiki/guides/blockbench-overview-tips/
- Official home/features: https://blockbench.net/
- Reference API modules: https://web.blockbench.net/docs/modules.html
- Official source and action labels: https://github.com/JannisX11/blockbench

Blender comparison sources:
- Current branch's `docs/CPM_FEATURE_MATRIX.md`
- Current branch's `docs/CPM_0.6.28_PARITY_AUDIT.md`
- `io_scene_cpmproject/studio_workspace.py`
- `io_scene_cpmproject/element_tools.py`
- `io_scene_cpmproject/symmetry_tools.py`
- `io_scene_cpmproject/rig_tools.py`
- `io_scene_cpmproject/project_lifecycle.py`
- `io_scene_cpmproject/texture_sheet_tools.py`, `texture_bake.py`, `texture_animation_tools.py`, `model_tree.py`, `diagnostics.py`, and the main add-on registration/UI module.

**Method limitations:** This audit covers Blockbench's core modeling, paint, animation, interface, selection, UV and workflow features documented by the official wiki and API. It does not inventory every third-party plugin or every format-specific feature. Blender-native classifications mean an equivalent host capability exists; they do not claim the CPM Studio workflow is already polished or Android-validated. Features marked missing/partial should be reviewed against the actual add-on before being scheduled.
