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
- Adds a Guided Beginner Mode switch.
- Surfaces existing project creation/open/export, cube creation, pivot, diagnostics, and safety-check operators.
- Explains the CPM part hierarchy and current animation/export boundary.
- Existing legacy panels remain registered.

### Symmetry foundation
- Added `symmetry_tools.py`.
- Adds movable/rotatable Empty-based mirror planes. The plane's local X axis is its normal.
- Presets: vertical YZ, vertical XZ, horizontal XY, diagonal 45°, and custom orientation.
- Scene-level master symmetry toggle. Turning it off pauses synchronization without deleting geometry or pair links.
- Create Mirrored Part Pair duplicates selected mesh/empty parts across the active plane and records a persistent partner relationship.
- Transform edits on the designated driver side synchronize to the partner while symmetry is enabled.
- User can designate either side as the driver, detach the pair, or disable the master toggle for asymmetrical work.
- A dedicated child panel is included under the CPM Studio tab.

## Important current limitations (do not overstate)

- This is the first usable foundation, not the finished symmetry feature.
- Linked editing currently synchronizes object transforms and visibility. It does not yet mirror arbitrary mesh datablock edits, topology changes, per-face UV edits, or all CPM custom properties.
- Driver selection is explicit: choose which side drives the pair before editing that side.
- The mirrored duplicate operation is currently explicit; automatic interception of every new-part operation is a later integration step.
- Multiple simultaneous mirror planes and multi-plane symmetry combinations are not implemented yet.
- Preset and custom planes are editable Empty objects; moving/rotating the active plane changes the plane used by new mirrored pairs. Existing pairs use the plane named in their stored relationship.
- Rig generation and rig-to-CPM animation baking are not implemented by this branch yet.
- No Blender runtime/GUI test has been completed for these commits. Do not claim desktop or Android acceptance based on source commits alone.

## CPM UI inspiration

The CPM editor's major stages (Model, Texture, Animation), hierarchy tree, context-specific part properties, and viewport transform gizmos are a better fit than exposing all operators in one long sidebar. The Blender implementation should preserve Blender's viewport and native tools while making CPM workflow stages explicit.

## Next implementation steps

1. Run the repository's Blender 5.3 CI against this branch and repair registration/API issues.
2. Audit every existing panel/operator and map each to a CPM Studio stage; identify duplicates before moving controls.
3. Replace placeholder guidance with context-aware help on selected CPM element type, root type, hierarchy, UV state, and export restrictions.
4. Extend symmetry from transform-linked pairs to safe mirrored edits of supported CPM cuboids, including geometry dimensions, pivots, UVs, and custom properties; add automatic mirrored creation hooks.
5. Add mirror-plane list management, per-plane toggles, named presets, and multiple active planes.
6. Design automatic rig generation from CPM parented structures and a custom rig builder; bake supported motion into the existing CPM animation document pipeline.
7. Validate import → edit → symmetry → rig/animation → export → re-import regression cases.

## Commits

- `5a9057e` Add guided CPM Studio workspace hub
- `15a2a19` Correct guided workspace operator bindings
- `e90c5bb` Add movable CPM symmetry planes and mirrored part pairs
- `dc19631` Register guided CPM Studio and symmetry tools
- `465c16c` Allow either side to drive linked symmetry edits
