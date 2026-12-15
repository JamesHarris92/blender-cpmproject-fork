# CPM 0.6.28 source audit and Blender parity plan

Audit date: 2026-12-13
Upstream: https://github.com/tom5454/CustomPlayerModels
Audited release: **0.6.28**
Tag commit: d7981b502b64916ca116b74d32d85d797f4e52c8
Previous matrix baseline: 129b76fc7561fb0947107fe45a954881ac774921
Blender add-on baseline: branch rebuild/six-batch, commit a6300d205b0001eb75f9da4224a0d72297279cd4.

## 1. Audit scope

The audit inspected the upstream project codec and its seven version-1 part loaders; model element and cube structures; root types and texture sheets; animation data and animation authoring/test panels; editor menus and element operations; UV and texture panels; templates and generators; project description/tags; settings and safety checks; and the current Blender add-on's import/export code, panels, operators and Batch 6 handoff/matrix.

The upstream editor package contains 116 Java source files. The main files inspected include:

- editor/project/ProjectIO.java, ProjectFile.java, ProjectReader.java, ProjectWriter.java
- editor/project/loaders/ElementsLoaderV1.java, PropertiesLoaderV1.java, AnimationsLoaderV1.java, TexturesLoaderV1.java, DescriptionLoaderV1.java, TagsLoaderV1.java, TemplateLoaderV1.java
- editor/elements/ModelElement.java, model/Cube.java, model/RootModelType.java, model/TextureSheetType.java, model/render/PerFaceUV.java, model/render/ItemRenderer.java
- editor/Editor.java, editor/Generators.java, editor/FormatLimits.java, editor/util/SafetyChecks.java
- editor/gui/EditorGui.java, DrawToolsPanel.java, TreePanel.java, PosPanel.java, UVPanel.java, PerfaceUVPanel.java, TextureEditorPanel.java, AnimPanel.java, AnimTestPanel.java
- editor/anim/EditorAnim.java, AnimFrame.java, AnimKey.java, AnimatedTex.java, AnimationProperties.java
- editor/template/EditorTemplate.java, TemplateArgHandler.java, TemplateArgType.java, TemplateExporter.java, TemplateSettings.java
- gui/panel/SettingsPanel.java

This is a source-level feature audit of the primary authoring and project paths, not a claim that every platform integration, runtime renderer, network protocol, or external plugin has been reverse-engineered.

## 2. Release delta since the previous audit baseline

The release page identifies 0.6.28 as the latest release on 2026-12-13. Its changelog is primarily a 26.4 port, compatibility and stability fixes, translation updates, and API/NilLoader support.

A direct source comparison between the old matrix baseline and 0.6.28 is one upstream commit ahead. Relevant editor changes in that commit:

- Template loading is asynchronous, and loaded template data is applied on the editor/UI executor.
- The project reader coordinates asynchronous project-part loading.
- Texture reset clears its source file reference and restitches textures.
- Generated/default texture handling was adjusted so defaults are refreshed and player textures are loaded consistently.
- Animation-test key identity was moved into a reusable AnimKey class.

**No project format version bump was found:** ProjectIO.projectFileVersion remains 1. The seven project part loaders remain the same loader families. This is not a new archive schema generation, but the changes matter for template-loading lifecycle, texture state and animation-test behavior.

## 3. CPM capability inventory

The audit separates five things that are often conflated:
- File-format support: reading and writing saved data.
- Native authoring support: editing through an actual Blender workflow.
- Preview/runtime parity: Blender viewport behavior matching CPM.
- Round-trip verification: edits survive export and re-import.
- Android validation: separate device testing, still outstanding.

### A. Project, files and model lifecycle

CPM supports new model creation (classic/slim), open, save, Save As, recent projects, project import, export, in-game testing, description editing, template creation/loading, tag editing, settings, model browsing, keybinds, error logs, paste management, wiki/changelog access and unsaved-change protection.

The version-1 project codec has seven loaders: elements, properties, animations, textures, description, tags and templates. It reads/writes config.json, animation JSON files, texture PNGs, description.json, desc_icon.png, tag JSON files, templates.json, template_settings.json and anim_enc.json.

**Add-on baseline at this audit's Batch 6 cutoff:** strong ZIP/config import-export and preservation foundation; editable Blender scene objects, animation actions, texture materials, descriptions/tags/template properties and export validation exist. It does not yet provide CPM's full project/file browser, create-new workflows, model browser, in-game test path, paste manager, keybind UI, error-log UI or full import/export option dialogs. Unknown archive payload preservation is not equivalent to understanding every known file.

### B. Model tree, geometry and element properties

CPM's model tree supports root groups and nested child cubes; selection/multi-selection; hierarchy reparenting; duplication; rename; lock/unlock; visibility; editor visibility; template/generated markers; name color; and element context menus.

Cube data includes position, rotation, pivot/offset, size, render scale, mesh scale, MC scale, texture coordinates, texture size, RGB, mirror, hidden state, parent identity and child hierarchy. Additional element properties include texture enablement, glow, recolor, single texture, extrude, per-face UV, item renderer assignment, copy-transform effects, vanilla-animation disabling, store IDs and template membership.

Editing tools include position, rotation, size, offset and pivot transforms; mesh scaling; color; mirror; duplicate; reparent; and effect toggles. CPM format limits vary with experimental export settings. Standard size limit is 25, vector bounds use CPM's configured position limit, animation length is limited to a signed short, and animation order uses a signed byte; experimental export expands those limits.

**Add-on baseline at this audit's Batch 6 cutoff:** Batch 6 handles many root/child fields and guards unsupported transformations/topology changes. It supports nested position/rotation round-trip, child scale/rscale, face UV and many element flags, root metadata, and copy-transform preview. It still lacks reliable full root scaling and nested-parent scaling parity, arbitrary mesh/topology authoring, CPM's native tree/editing interactions, and a complete property inspector. Root scale and certain mesh changes are deliberately rejected rather than silently corrupted. The feature matrix contained stale contradictions; Batch 7–11B follow-up work has since reconciled the root/child and lifecycle rows, with remaining partials tracked in the live matrix.

### C. Texture, UV and paint workflow

CPM texture sheets are SKIN, LIST_ICON, CAPE, ELYTRA, ARMOR1 and ARMOR2. Defaults include 64x64 skin, 8x8 list icon, 64x32 cape/elytra, and 64x32 armor sheets. CPM supports editable texture sheets, skin loading/saving/reset, custom grid sizing, UV editing, box UV, per-face UV, per-face rotation and auto-UV, texture painting, brush size/alpha, pen, eraser and fill tools, and UV-map export.

Animated texture regions have UV start/size, animation start, frame time, frame count, horizontal/vertical direction and interpolation. Texture handling includes default/generated armor sheets, texture stitching, custom grids, skin layers and root-to-sheet associations.

**Add-on baseline at this audit's Batch 6 cutoff:** imports/exports the six sheet families where present, builds materials, preserves untouched image bytes, supports faceUV and UV editing/export, and previews configured animated textures. It does not yet provide CPM's full texture editor/paint tools, full animated-region authoring UI, complete skin/custom-grid workflow, robust generated/default armor behavior, exact CPM texture runtime equivalence, or non-destructive Blender material/node baking to CPM images. Resolution/aspect/format limits need a full per-sheet audit and tests.

### D. Animation authoring and testing

CPM supports vanilla poses, custom poses and general animations, plus staged setup/finish relationships. Animation properties include name/type, additive mode, duration, loop, interpolation type, priority, order, group, property/command flags, layer control, layer default, maximum value, value interpolation, must-finish and hidden-from-GUI state.

Frame data can animate per-element position, rotation, color, visibility and render scale. Authoring operations include add/delete frame, copy/paste frame, copy/paste component data, paste data to all frames, mirror frame data, reverse animation and clear frame data. Animation testing includes pose/gesture selectors, progress scrubbing, hand/item slots, effects, parrots, custom layers and layer sliders/toggles. anim_enc.json configures free skin layers and defaults. CPM interpolation includes distinct linear, constant, trigonometric and polynomial spline/loop implementations; mapping all of these to generic Blender interpolation is not exact.

**Add-on baseline at this audit's Batch 6 cutoff:** imports animation files as Actions/NLA tracks, maps frame transform/visibility/color channels, edits and exports supported data, preserves curve baselines, exposes encoding data, has animation selection and Preview/Stop, and previews animated textures. Remaining gaps include complete metadata/type authoring, setup/finish staged behavior, exact interpolation/loop semantics, value/property/command/layer behavior, CPM's animation-test environment and selectors, dedicated frame browser/scrubbing/editing UI, and exact runtime-equivalent preview. Current Blender preview is an approximation, not a replacement for CPM's test panel.

### E. Templates, generators and model utilities

CPM can load external templates, instantiate generated template geometry, expose typed template arguments, assign parts to arguments, mark display elements, manage template textures, and export templates. Built-in generators/utilities include skin layers, model conversion, template setup/conversion, UV filling, item-hold positions, parrots, slots, mirroring, additive-animation fixes, UV-map export, second-layer generation, armor-layer generation, duplication and texture loading/stitching.

**Add-on baseline at this audit's Batch 6 cutoff:** imports/exports template definitions/settings, maps display/argument membership to store IDs, and preserves generated elements and template metadata. External template URL resolution and template argument execution/geometry generation are not implemented. Built-in generators and conversion utilities are not implemented as Blender operations.

### F. Description, tags, settings and safety

Descriptions include name, text, camera zoom/look/position, copy-protection mode and a 256x256 icon. Tags cover items, blocks, entities and biomes. Project properties include skin type, scaling, extended scaling options, render position/rotation/scale, first-person hand position/rotation/scale, model ID, hide-head-if-skull, remove-armor-offset, remove-bed-offset and invisible-glow behavior.

The broader CPM settings UI includes general, editor, display, keybind and safety configuration, global/friend/player/server safety profiles, and preview controls for armor, held items and player layers. Safety checks include texture size, animated textures, cube count and export size.

**Add-on baseline at this audit's Batch 6 cutoff:** Batch 6 maps description, tags, template data and many project settings to editable scene properties and validates several numeric/document fields. Missing work is a polished native settings/property UI, full field-by-field range/default parity, render transforms as editable values, safety-profile checking/reporting, display/test preview controls, keybind controls and CPM-like safety/export warnings.

### G. Platform/runtime and ecosystem capabilities

CPM source includes in-game rendering, player model integration, animation engine, networking/server animation state, commands, plugin/API registration, compatibility modules and external services. These are not all .cpmproject authoring features and should not be blindly counted as missing Blender project-editor features.

For this project, parity means a Blender-native authoring tool that can edit and preview the model/project features CPM's editor exposes, and produce valid CPM project files. It does not mean reproducing Minecraft networking, player rendering integration, server plugins, mod-loader compatibility or the CPM public API inside Blender.

## 4. Comparison against the six completed batches

| Area | Six-batch result | Audit classification |
|---|---|---|
| ZIP, config and payload preservation | Implemented and desktop-tested | Strong foundation; broader known-file coverage still required |
| Roots, child hierarchy and transforms | Core import/export and many transforms implemented; scaling/topology guards remain | Partial geometry parity |
| Texture sheets/materials/UV | Sheets, materials, alpha, glow/recolor, face UV and round-trip coverage | Partial texture-editor parity |
| Animation data | Actions/NLA, frame channels, selector, preview and export | Partial animation authoring/testing parity |
| Project metadata | Description, tags, template documents/settings mapped and tested | File-data editing largely covered; template execution missing |
| Copy-transform | Position/rotation/scale/visibility/color preview implemented | Preview approximation; item-renderer visual behavior missing |
| Validation/safety | Archive/config/document checks and guarded unsupported edits | Strong safety foundation; CPM safety profiles and full limits UI missing |
| Native CPM-style UI | Basic panels/operators only; full sidebar redesign deferred | Major outstanding feature group |
| Android | Not tested | Release gate outstanding |

The six batches created a reliable import/export base, not a full editor clone. The largest remaining parity gap is not just a few JSON fields: it is CPM's interactive authoring workflows and test environment.

## 5. Next five implementation batches

These batches are grouped by dependency and user-facing workflow. Batch 7 establishes the Blender-native property/tree model that later batches build upon. The scope excludes Minecraft-only integrations.

### Batch 7 — Geometry, hierarchy and element inspector parity

1. Reconcile all root/child fields against ElementsLoaderV1 and ModelElement; add a source-versioned field inventory and fixtures.
2. Implement stable pivot/offset behavior, root transform mapping and supported root scaling; remove guards only after verified CPM transform math and round-trip tests.
3. Implement safe nested parent scaling and full parent/child matrix behavior, including animated transforms.
4. Add CPM-style hierarchy operations: create cube, duplicate, rename, reparent, multi-select, lock/unlock, visibility, editor visibility, template/generated markers, name color and vanilla-animation toggle.
5. Add a complete element property inspector for size, position, rotation, pivot, mesh scale, render scale, MC scale, texture, color, mirror and all effect flags.
6. Implement storeID creation/uniqueness diagnostics and robust duplicate/root identity mapping.
7. Preserve/reject unsupported mesh topology explicitly; add geometry regression fixtures for all roots, nesting depths, pivots and transforms.

**Acceptance:** edit every supported element field in Blender, export and re-import it, and compare values and visible geometry against CPM-generated fixtures. No previously guarded transform is marked supported without a verified conversion.

### Batch 8 — Texture, UV and paint editor parity

1. Build a texture-sheet browser/editor for all six sheet types, with correct default/generated sheet handling and root-group associations.
2. Add skin open/save/reset, custom grid dimensions, CPM resolution/aspect constraints and per-sheet validation.
3. Complete box UV and per-face UV authoring: face selection, per-face rotation, auto-UV, hidden faces, UV transforms and UV-map export.
4. Add viewport/image paint tools: pen, eraser, fill, brush size and alpha, with efficient updates suitable for Android memory limits.
5. Add animated texture region authoring/editing: region position/size, animation start, frame time/count, direction and interpolation.
6. Add non-destructive material/node-to-CPM texture baking with explicit supported-node mapping, alpha handling and no silent color-space changes.
7. Compare Blender preview with CPM sheet/render behavior and validate untouched and edited texture round trips.

**Acceptance:** each sheet and UV mode has fixtures; paint/bake edits export to valid CPM PNGs; animation regions preview and round-trip; invalid resolutions are rejected with actionable errors.

### Batch 9 — Animation authoring, metadata and test environment parity

1. Add a complete animation browser and creation/edit dialogs for every supported animation family.
2. Expose all metadata: additive, duration, loop, interpolator, priority, order, group, property, command, layer control/default, max value, value interpolation, must-finish and hidden state.
3. Implement setup/finish staged-animation relationships and correct linking/renaming/deletion behavior.
4. Build a frame editor with add/delete, copy/paste frame, copy/paste component data, paste-to-all, mirror, reverse, clear and frame navigation/scrubbing.
5. Add exact CPM interpolation implementations where feasible: constant, linear, trigonometric, polynomial spline and loop variants.
6. Implement value/property/command animation and custom layer defaults/controls, including anim_enc.json.
7. Build a CPM-like animation test panel: pose/gesture selection, progress, held-item slots, effects, parrots and custom layer sliders/toggles.
8. Verify scale/color/visibility and animated texture interaction, plus lifecycle cleanup and large-animation performance.

**Acceptance:** imported CPM animations are editable with all supported metadata; synthetic and real projects round-trip; preview matches CPM's evaluator for supported interpolation and staged/layer cases, with unsupported cases reported.

### Batch 10 — Templates, generators, tags and model utilities

1. Implement asynchronous external template loading with safe cancellation/error handling and cache policy, matching CPM 0.6.28's loading lifecycle.
2. Implement template definitions and typed arguments, including texture/color and part-targeted argument behavior.
3. Execute template geometry generation and maintain stable generated-element/storeID membership.
4. Add template create/export workflow and editable display/argument part assignment.
5. Implement built-in generators: skin layer, second layer, armor layer, item-hold positions, parrots and slots.
6. Add model conversion, template setup/conversion, UV fill, mirror and additive-animation repair utilities.
7. Complete tag editing for items, blocks, entities and biomes with format validation and unknown-field preservation.
8. Add undoable operations and tests for generator repeatability, deletion, regeneration and export.

**Acceptance:** local/remote templates load asynchronously; arguments visibly modify generated geometry; built-in generators create valid CPM structures; tags and template data survive edit/export/re-import.

### Batch 11 — Project settings, safety, full workflow UI and release readiness

1. Replace the minimal current sidebar with a complete, organized CPM workspace: project, model tree, properties, textures, UV, animation, templates, tags, settings, validation and export.
2. Add project lifecycle tools: new classic/slim model, open/recent, import, save/save-as, export options, test/preview, description/icon editor and unsaved-change protection.
3. Add project/player properties UI: skin type, all scaling/scalingEx values, render transforms, first-person hands, model ID and CPM toggles.
4. Add CPM-like settings, display/test controls, keybind configuration and global/friend/player/server safety profiles where meaningful in Blender.
5. Implement safety reports for texture dimensions, animated textures, cube counts, export size and format limits, including CPM standard/experimental limit modes where applicable.
6. Add complete validation/diagnostics, export reports, unsupported-feature warnings and recovery from malformed projects.
7. Optimize UI redraw, image memory, animation evaluation and import/export for Blender Android on the A17-class device; avoid blocking operations and excessive memory duplication.
8. Run full desktop regression, real CPM-generated fixtures, install/package checks and Android install/open/edit/export tests.

**Acceptance:** every supported authoring feature is discoverable in the UI; a user can create/edit/export a model without manually editing Text datablocks or custom properties; release tests include desktop and the target Android device. Android readiness is not claimed until device testing succeeds.

## 5A. Follow-up implementation status — 2026-12-15

The original sections above are a source audit dated 2026-12-13 and describe the add-on at the Batch 6 cutoff. Batches 7–11B have since implemented substantial parts of the listed workflows. The live status is the updated `CPM_FEATURE_MATRIX.md`, not the historical baseline paragraphs above.

### Geometry, hierarchy and element inspector (Batch 7)

- Root and child inspector controls now expose the audited root metadata fields, child identity/lock/name-color fields, visibility/editor visibility, and supported transform/scale properties.
- Hierarchy reparent, subtree duplication/deletion, unique storeID assignment, cube creation, rectangular box-size commit, child scale/render-scale and safe leaf pivot centering are implemented and regression-tested.
- Remaining geometry limits are explicit: arbitrary mesh topology is rejected; positive uniform root scale has a bake/apply path; explicit CPM meshScale/rscale authoring is supported on nested parents; arbitrary untracked parent scale deltas, nonuniform root scale and rotated/scaled pivot editing remain unsupported. Separate offset and MC Scale editors are implemented but their new regression fixtures still require Blender runtime execution.

### UV and animation authoring (Batches 8–9)

- UV restore for box/per-face/single-texture modes, hidden-face state and texture-dimension handling were added and tested.
- Animation document lifecycle, metadata editing, frame/component authoring, seven interpolation bake modes, anim_enc.json editing and a Blender-native animation test context are implemented.
- Remaining runtime gaps include exact staged/priority arbitration, property/command side effects, must-finish sequencing, continuous runtime interpolation and real held-item/effect/parrot rendering.

### Templates, generators and model utilities (Batch 10)

- Asynchronous HTTPS template retrieval with schema validation/cache/cancellation, typed arguments, nested template geometry, template conversion/settings, tag editing, skin/second/armor layer generators, mirroring, UV reset and item-renderer slot authoring are implemented.
- Live external HTTPS fetch could not be validated in the prior network-restricted test environment; mocked worker and redirect behavior passed. Template texture bytes are preserved but are not decoded into Blender preview materials.

### Project settings, safety and workflow (Batches 11A–11B)

- Project/player settings now expose skin type, model ID, CPM toggles, all 24 non-entity scalingEx values, render transforms and first-person hand transforms. The safety estimate uses CPM MEDIUM/LOW/NONE thresholds.
- Global OFF/LOW/MEDIUM/HIGH and custom safety profiles, nine configurable Blender-native CPM keymaps, New Classic/Slim, Open, Save, Save As, persistent recent projects and export-based replacement protection are implemented.
- The description panel edits name/text/camera/copy protection, opens the full JSON document, and supports 256x256 icon replacement, Image Editor editing and removal.
- Dirty-state detection fingerprints CPM scene properties, geometry, transforms, UVs, Actions, editable JSON and image pixels. Opaque preserved archive payload Text blocks are excluded to avoid scanning large base64 data; those payloads remain byte-preserved.
- Remaining workflow gaps include broader keybind parity, complete workspace/diagnostics discoverability and full raw-archive-payload edit detection. Friend/player/server safety profiles and Minecraft-only model browsing, in-game testing, runtime rendering, networking and mod-loader integrations remain outside the Blender project-authoring target.
- The current desktop package and Death Claw regression are tested on Blender 5.3.0. Android device validation remains separate and has not been claimed.

## 6. Implementation rules

- Keep work on rebuild/six-batch; do not touch main or development.
- Keep CPM 0.6.28 and its source paths as the pinned reference; re-audit upstream before adopting a later CPM version.
- Keep Blender's scene as the editable source of truth; source JSON/Text datablocks are preservation metadata, not the primary user interface.
- Every field/operation needs an explicit status: editable, preserved-only, preview approximation, unsupported/rejected, or runtime-equivalent.
- Do not remove safety guards until tests demonstrate exact behavior.
- Test with synthetic edge fixtures and real CPM-generated projects; verify semantic round trips and archive payload preservation.
- Keep desktop/headless and Android results separate. Never infer Android compatibility from desktop CI.
- Keep logs/tool output concise. Update handoff after meaningful milestones and provide a downloadable handoff after every five meaningful updates.

## 7. Reference sources

- Latest release: https://github.com/tom5454/CustomPlayerModels/releases/tag/0.6.28
- Audited source tree: https://github.com/tom5454/CustomPlayerModels/tree/d7981b502b64916ca116b74d32d85d797f4e52c8/CustomPlayerModels/src/shared/java/com/tom/cpm/shared/editor
- Project codec: editor/project/ProjectIO.java and editor/project/loaders/
- Model/element schema: editor/elements/ModelElement.java, model/Cube.java, model/render/PerFaceUV.java
- Animation: editor/anim/, editor/gui/AnimPanel.java, editor/gui/AnimTestPanel.java
- Templates/generators: editor/template/, editor/Generators.java
- Settings/safety: gui/panel/SettingsPanel.java, editor/util/SafetyChecks.java

## Batch 9 implementation outcome — 2026-12-14

Batch 9's Blender authoring scope is implemented and regression-tested on Blender 5.3.0:
- Animation document creation, browser lifecycle, duplication, rename/delete and stage relationships.
- Metadata and animation encoding editors.
- Frame/component authoring and editing.
- CPM interpolation baking for all seven audited interpolation modes.
- Pose/gesture/layer test context and safe preview/export transform handling.
- Death Claw import/export/fresh-process round trip and 1,000-frame performance stress.

This does **not** claim full Minecraft runtime equivalence. Property/command side effects, priority arbitration, `mustFinish` sequencing, actual held-item/effect/parrot rendering, and continuous subframe runtime evaluation remain preserved-only or preview approximations. Animated texture preview remains a separate timeline-driven feature and was not present in the Death Claw fixture. Android validation remains untested.

See `BATCH9_HANDOFF.md` and the final acceptance section in `CPM_FEATURE_MATRIX.md` for the exact test counts, artifact digest and limitations.
