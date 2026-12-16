# Guided workspace and symmetry overhaul — implementation handoff

Branch: `feature/guided-workspace-overhaul`
Base: `rebuild/six-batch`
Status: initial implementation committed; not merged; not yet Blender-runtime validated.

## Design direction

The new CPM Studio entry point borrows the strongest organizational ideas from the CPM editor:
- distinct Model, Texture/Appearance, and Animation stages;
- a persistent hierarchy-first modeling workflow;
- context-sensitive controls and concise explanations;
- viewport-centered editing rather than a long list of unrelated commands.

Blender's existing panels remain available during the transition. The new workspace is additive so existing workflows are not removed before parity is reached. The long-term target is a guided, stage-based workspace with Beginner and Advanced modes, a model tree, context-sensitive properties, and focused viewport tools.

## Initial implementation

### Guided workspace
- Added `studio_workspace.py`.
- Adds a `CPM Studio` sidebar tab with a stage selector: Start, Model, Appearance, Rigging, Animation, Validate / Export.
- Existing Project, Project Settings, Description/Icon, Model Tree, Element Properties, Texture/UV, Animated Texture, Animation, Animation Test, and Diagnostics panels have been moved beneath their matching stage panels. Legacy root panel remains available in the original CPM tab during transition.
- Workspace parent panels register before their children and unregister after them.
- Adds a Guided Beginner Mode switch.
- Surfaces existing project creation/open/export, cube creation, pivot, diagnostics, and safety-check operators.
- Explains the CPM part hierarchy and current animation/export boundary.
- Existing legacy panels remain registered.

### Rigging foundation
- Added `rig_tools.py`.
- Automatic rig generation creates a Blender bone for each CPM root/child object and mirrors the existing parent hierarchy.
- CPM parts are linked to their bones using Child Of constraints with inverse matrices intended to preserve their rest transforms.
- Custom rig creation provides an empty armature; selected CPM parts can be assigned to a chosen bone.
- Existing rigs can be extended with bones for newly created CPM parts, preserving available parent links.
- Added a dedicated `Regenerate Rig` operation for the generated automatic rig. It discovers new CPM elements, creates only missing bones, links the new elements, and preserves existing bones, bone names, animation Actions, and established assignments. Parts assigned to a different rig are skipped rather than silently reassigned.
- Added Apply Pose as Default: applies the current armature pose as the new rest pose and recalculates linked Child Of inverses to preserve the visible model position.
- Added CPM-to-rig conversion: samples the selected imported CPM animation with rig constraints temporarily muted, then creates one editable armature Action keyed on the linked bones. Original CPM per-part tracks are retained.
- Rig-to-CPM conversion samples the active rig Action, creates per-element Actions tagged for the existing CPM animation exporter, and ensures missing storeID components exist in the selected animation document. Intended round trip: CPM clip → rig Action → edit → bake back to CPM.
- The bake writes transforms through the existing action/export pipeline; it does not export arbitrary skin deformation, IK solver metadata, or Blender constraints.
- Rig generation, regeneration, Apply Pose, CPM-to-rig conversion, rig-to-CPM conversion, constraints, and custom assignment have not yet been Blender-runtime tested. Parent/child constraint behavior and coordinate conversion require Blender 5.3 regression validation before acceptance.

### Symmetry foundation
- Added `symmetry_tools.py`.
- Adds movable/rotatable Empty-based mirror planes. The plane's local X axis is its normal.
- Presets: vertical YZ, vertical XZ, horizontal XY, diagonal 45°, and custom orientation.
- Plane can be locked against accidental viewport selection or unlocked for free movement and rotation.
- Scene-level master symmetry toggle. Turning it off pauses synchronization without deleting geometry or pair links; turning it back on immediately reconciles linked partners from their current driver.
- Re-enabling an individual plane also immediately reconciles the pairs assigned to it.
- Multiple saved planes can coexist in one scene, each with its own enabled toggle; new pairs use the active plane and existing pairs remain assigned to their original plane.
- Create Mirrored Part Pair duplicates selected active-project CPM child cube parts across the active plane and records a persistent partner relationship.
- Transform edits on the designated driver side synchronize to the partner while symmetry is enabled.
- User can designate either side as the driver, detach the pair, or disable the master toggle for asymmetrical work.
- A dedicated child panel is included under the CPM Studio tab.

## Important current limitations (do not overstate)

- This is the first usable foundation, not the finished symmetry feature.
- Vertex/topology editing is intentionally not mirrored: CPM export requires unchanged cube topology, and arbitrary mesh edits are not exportable in the current format.
- UV-layer coordinate edits are synchronized when compatible loop layouts exist; per-face UV custom-property editing is not yet mirrored.
- CPM custom-property synchronization covers supported `cpm_*` fields but excludes identity, root indexing, names, and baseline metadata.
- Driver selection is explicit: choose which side drives the pair before editing that side.
- Initial pair creation remains explicit, but adding a new CPM cube beneath an already-paired parent now automatically creates and links its counterpart beneath the mirrored parent.
- A single pair is assigned to one plane at a time; compound multi-plane mirroring of the same source part is not implemented yet.
- Preset and custom planes are editable Empty objects; moving/rotating the active plane changes the plane used by new mirrored pairs. Existing pairs use the plane named in their stored relationship.
- Root-group hierarchy mirroring is still incomplete; selecting a CPM root group is currently rejected by the symmetry operator. Full root/descendant duplication and valid CPM export identities remain required.
- No Blender runtime/GUI test has been completed for these commits. Do not claim desktop or Android acceptance based on source commits alone.

## CPM UI inspiration

The CPM editor's major stages (Model, Texture, Animation), hierarchy tree, context-specific part properties, and viewport transform gizmos are a better fit than exposing all operators in one long sidebar. The Blender implementation should preserve Blender's viewport and native tools while making CPM workflow stages explicit.

## Next implementation steps

1. Run the repository's Blender 5.3 CI against this branch and repair registration/API issues.
2. Audit every existing panel/operator and map each to a CPM Studio stage; identify duplicates before moving controls.
3. Replace placeholder guidance with context-aware help on selected CPM element type, root type, hierarchy, UV state, and export restrictions.
4. Extend symmetry from transform-linked pairs to safe mirrored edits of supported CPM cuboids, including geometry dimensions, pivots, UVs, and custom properties; add automatic mirrored creation hooks.
5. Add mirror-plane list management, per-plane toggles, named presets, and multiple active planes.
6. Validate automatic rig generation and non-destructive regeneration after adding new CPM elements; bake supported motion into the existing CPM animation document pipeline.
7. Validate import → edit → symmetry → rig/animation → export → re-import regression cases.

## Commits

- `5a9057e` Add guided CPM Studio workspace hub
- `15a2a19` Correct guided workspace operator bindings
- `e90c5bb` Add movable CPM symmetry planes and mirrored part pairs
- `dc19631` Register guided CPM Studio and symmetry tools
- `465c16c` Allow either side to drive linked symmetry edits

## Follow-up implementation commits

- `e643988` Add staged parent panels for CPM Studio workflow
- `d36ddd1` Move Model Tree into Model stage
- `3ce480f` Move Project lifecycle into Start stage
- `6ab2bed` Move Project Settings into Start stage
- `6c73883` Move Description/Icon into Start stage
- `8b27cda` Move Texture/UV into Appearance stage
- `4f89dd3` Move Animated Texture into Appearance stage
- `e0295e6` Move Diagnostics into Validate/Export stage
- `087b80f` Reorganize main panels and fix parent registration lifecycle
- `b9efbe7` Align visible plane and reflection normal; keep mirrored meshes independent
- `c815918` Correct panel registration and unregistration ordering
- `32fb81f` Clarify plane normal and remove redundant dimension writes
- `8dbd562` Place symmetry controls under Model Structure
- `ce5068e` Synchronize supported CPM properties and compatible UV edits
- `d0a12e5` Preserve mirrored child hierarchy and unique part names
- `5adfb0e` Guard root groups and existing pairs; make driver selection unambiguous
- `abc5b0a` Link mirrored parts into the source collection
- `ba0e686` Move material baking into Appearance stage
- `93d530f` Move model templates into Model stage
- `d7abf0c` Move tags into Project Setup stage
- `d26cf86` Move safety profiles into Validate/Export stage
- `478ee3e` Restrict mirror-pair creation to active-project CPM child cubes
- `487ba6a` Add lock and unlock control for movable symmetry planes
- `938f75d` Add saved plane list and independent per-plane toggles
- `b30f5fd` Respect per-plane switches for UV synchronization and scope plane list to scene
- `9e8dfe7` Resynchronize linked parts when master or individual plane symmetry is re-enabled
- `94948e1` Add automatic and custom CPM rig builders
- `ec425b7` Fix rig bone references across Blender mode changes and initialize armature transform
- `2f4e9d6` Register automatic and custom CPM rig tools
- `6ff18ac` Expose automatic and custom rig creation in guided workflow
- `19344c2` Add rig-to-CPM animation bake operator
- `862c0fb` Correct evaluated parent sampling and rig bake rest-transform baselines
- `bd0dac3` Keep generated bone metadata on CPM objects instead of transient edit bones
- `b026dd5` Use a persistent object pointer for CPM rig assignments
- `3c74184` Replace stale rig links on reassignment and distinguish auto rigs from custom rigs
- `d714b32` Prevent mirrored duplicates inheriting stale armature constraints
- `5e21d4e` Add workflow to extend an existing rig with newly created CPM parts
- `94b7e56` Keep rig assignments independent when mirrored pair properties synchronize
- `2f09433` Validate CPM cube topology and positive scale before mirrored duplication
- `c68a5a2` Resolve evaluated parent through original object reference during rig bake
- `657fcef` Mirror cuboid transforms without negative scale and map UVs to reflected faces
- `546f256` Initialize mirrored UV face mapping when creating paired parts
- `88098d6` Fix UV update handler and apply scale-safe mirror transform consistently

## Validation status

No Blender runtime test has been performed yet. CI workflow discovery for the latest commits returned no run associated with the push event; check pull-request event runs or manually run the repository's established Blender 5.3 test workflow before claiming acceptance.

Latest source commit after this handoff update: `abc5b0a5f6aa095edfd2e7d72bd587c5effb2266`.

Current branch tip before this documentation update: `d26cf86e6d2e1b04f21e1c965a799aa90cee01f5`.

Current source commits after this documentation update: `478ee3ebfcf49e8d8041a94d9d08d2d0d493696d`, `487ba6a2a86c68cadf8d3d5221af513adf631fa9`.

Latest source commit: `b30f5fd88c10eba35fd8cf2550c82fd50b792658`.

Latest symmetry implementation commit: `9e8dfe76b739265dc29c302839ef38ee4ffdff43`.

Latest rigging/symmetry commits are recorded above; this branch remains an unvalidated draft pending Blender 5.3 runtime testing.

Latest rig bake commit: `c68a5a24a97720a563581645ce7724823309f47f`; latest symmetry validation commit: `2f09433a1a0e4bcc24c16b429b98c1f35dbbb1ff`.

Latest rig extension commit: `5e21d4e510bf6f1075a108ecf73d4a583ec98f0d`.

Latest symmetry/rig-link integration commit: `94b7e56d8a8bec78c5587c20d25f012489d9c488`.

154. Automatic rig regeneration added in commit `b0d72a95051e4c46c2621cfbe4a3e8d9746e7d81`; follow-up UI guidance commits: `11d5bf2605af1fea7e5331ff35d46c47aa184663`, `31688e838176afb12ae005b2a8a571210b3af575`.


### Rig pose and animation round-trip additions
- Commits: `6c22095f1f8bb218fe028ab929117443fe8731b7` (Apply Pose and CPM-to-rig conversion), `df7f096807b94b7f504778f49aeefa9bae07086c` (sample source animation without rig feedback), `30f1ffcc440ff994e641fcf1473f7a00bfafc3f6` (bidirectional UI labels).
- Apply Pose uses Blender's Apply Pose as Rest Pose operation, then recalculates generated Child Of inverse matrices from saved evaluated object transforms.
- CPM-to-rig conversion creates a single rig Action and retains original per-part CPM Actions. The source NLA tracks are muted for rig playback; previous mute states are restored if conversion fails.
- Rig-to-CPM conversion reuses the existing CPM animation export path by creating tagged per-element Actions; validate slot handling, transform-space conversion, frame sampling, and re-import fidelity in Blender 5.3.

- Follow-up commit `04f42d4bade04f1dd6b7828bd004a4451af1d362` isolates rig-to-CPM baking from imported per-part NLA tracks and restores their prior mute states after sampling.


### Configurable Blender working scale
- Import and New CPM Project now expose a **Blender Working Scale** setting, defaulting to `0.1` (10%).
- The importer creates a project-level scale anchor and parents every CPM root beneath it. Mesh data, UVs, CPM source JSON, nested child transforms, and animation channels remain in CPM-native local coordinates.
- Export reads the native local transforms and source data, so the scale anchor is not serialized and the resulting `.cpmproject` remains at standard CPM dimensions. This also prevents repeated import/export cycles from compounding scale.
- New duplicated/created child elements inherit the root hierarchy and therefore the same displayed working scale.
- Scale range is `0.001` to `10.0`; validate import, object editing, animation playback, rig generation, and export/re-import in Blender 5.3. No runtime test has been performed.
- Commits: `1c34dc8` (project scale anchor/import conversion), `1c696b4` (import dialog adjustment), `9c714b1` (new-project adjustment).

- Follow-up `55a7c8d` moves scale-anchor creation into the import finalization path before CPM animation tracks are built, keeping animation base transforms in unchanged CPM-local coordinates.


### Full CPM root hierarchy symmetry
- Root selection is now supported in the mirrored-pair operator. Selecting a CPM root duplicates its complete descendant hierarchy, including the root object and child meshes, while retaining parent relationships and separate mesh data.
- Every duplicated child receives a new CPM store ID; every duplicated root receives a new root index and root store ID. A cloned root definition is appended to the active source `config.json` Text datablock so the existing exporter serializes it as an additional CPM element.
- Duplicated root definitions are marked `dup=true`; mirrored roots and descendants receive persistent pair mappings so their transforms synchronize. Root identity, root store IDs, duplicate flags, and source JSON are protected from generic property synchronization.
- The operation rejects unsupported non-mesh descendants and already-paired hierarchy members, and rolls back created objects and source-side pair metadata if creation fails.
- Select the root object alone to mirror its entire system; select child meshes to continue using the original individual-part workflow. Mixed root/child selections are intentionally rejected to avoid duplicate overlapping hierarchies.
- Commits: `8c6437a` (hierarchy duplication/export mapping), `25ebb73` (mesh-backed root handling), `7e36925` (rollback safety), `fa9c622` (empty-root selection and identity protection), `505f487` (UI description and root proxy UV handling).
- No Blender runtime test has been performed. Validate a mirrored vanilla root, an unknown/custom root, nested child hierarchies, unique store IDs, live pair synchronization, and export/re-import before treating this as verified.


### Local part scaling, constrained box vertices, and automatic mirrored child creation
- Added CPMApplyPartScaleLocal to bake a selected child part's positive object-scale values into its mesh coordinates along the mesh's own local X/Y/Z axes. It leaves the object's rotation, pivot, parent transform, and world orientation untouched, resets object scale to unit, and updates CPM size/offset plus the mesh baseline for export.
- The local-scale operation rejects unsupported topology, modifiers, shape keys, non-finite values, and collapsed/inverted dimensions. It does not scale sibling parts or the project hierarchy.
- Imported and newly-created CPM cubes now retain the original low/high corner identity for each of their eight vertices. The symmetry depsgraph handler projects changed vertices back onto the corresponding low/high local bounds, maintaining a rectangular cuboid with parallel opposite edges while preserving the original six-quad topology.
- Mirrored pair synchronization now copies supported mesh vertex coordinates into the independent partner mesh and synchronizes geometry source fields (size, offset, mcScale, UV overrides, and scale fields) while retaining the partner's unique storeID and name.
- CPMAddCubeElement now calls symmetry_tools.create_mirrored_child. When its parent belongs to a live pair on an enabled plane, a matching child is created automatically beneath the opposite parent, assigned a unique store ID, and linked as the corresponding pair. This works regardless of which side of the parent pair is active.
- The local scale control is exposed in the selected element's Geometry and Rendering panel.
- Validation remains source-level only. No Blender 5.3 runtime/GUI test has been run. Specifically validate Edit Mode vertex updates and snapping, local scaling on rotated rectangular parts, nested child creation from both sides of a pair, UV alignment, and export/re-import dimensions before acceptance.
- Commits: 2fa4183 (local per-part scale operation), e704d43 (UI control), a38e7d8 (mirrored mesh/source geometry synchronization), 84f65bc (automatic mirrored child creation), eababe1 and aa556cf (imported box-corner identity metadata), 30da1a3 (local box vertex constraints), 02b235c (new cube corner metadata).


Latest branch head after local geometry and mirrored-child implementation: 4cc99ee4f03c4dbd989577f368a44ec003f1289d.


### Rig generation safety correction (2026-12-16)
- Rig binding now snapshots each CPM element's evaluated world transform before creating its Child Of link.
- After creating the constraint, the operator reapplies the saved world matrix and verifies the evaluated result within a small tolerance. If a link changes the rest transform, that link is removed and the operation fails.
- Initial automatic rig generation is transactional: if any element cannot be linked without moving, newly-added rig links are removed, original world transforms are restored, and the newly-created armature is deleted.
- This is a source-level safeguard; Blender 5.3 runtime verification is still outstanding.
- Commit: `5b789f16cd71afff81c7f424001e19d83e8d47e1`.

### Rigify direction
- Keep the current lightweight CPM hierarchy rig as a dependable fallback.
- Add an optional Rigify generation path when the Rigify add-on is installed and enabled. Build its metarig from the CPM hierarchy, using Rigify's single-bone control rig types, then bind CPM elements to the generated controls by stable bone mapping.
- Preserve the CPM export boundary: the generated controls drive rigid CPM part transforms; this does not turn the model into a skinned/deforming mesh, and baking still targets the existing per-part CPM animation pipeline.
- If Rigify is unavailable (particularly on Android builds that omit optional Blender add-ons), report that clearly and leave the existing model and rig untouched.
- Do not replace the current rig generator until the Rigify path has been runtime-tested and verified for hierarchy, rest transforms, regeneration, animation conversion, and export/re-import.

Latest branch head: `5b789f16cd71afff81c7f424001e19d83e8d47e1`.
