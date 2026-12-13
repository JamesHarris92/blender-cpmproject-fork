# Blender CPMProject tools

A Blender-native import/export and authoring bridge for Minecraft Customizable Player Models (CPM). The active development branch is `rebuild/six-batch`.

## Development status

Batch 5 is accepted for Blender 5.3.0 after installation, real Death Claw project regression, edited-animation round-trip, synthetic edge coverage, and performance testing. This remains a compatibility foundation, not a one-to-one replacement for CPM's Blockbench editor. Batch 6 and broader CPM feature parity remain future work.

Implemented and tested on Blender 5.3.0:
- CPM project ZIP import/export with preservation of unknown archive members and source configuration fields.
- Vanilla player-part geometry, nested cube children, transforms, UVs, per-face UVs, hidden faces, and supported geometry properties.
- Skin and auxiliary texture sheets, editable images, material previews, alpha blending, recolor/glow preview, and texture-disabled elements.
- Editable description, tag, template, and animation JSON documents.
- Animation Actions and muted NLA tracks with position, rotation, scale, visibility, and color channels.
- Animation metadata and `anim_enc.json` skin-layer settings.
- Animation selector with Preview/Stop controls, supported interpolation approximations, and non-destructive animated-texture preview.
- Per-F-curve change detection so editing one animation channel does not rewrite unrelated CPM channels.
- Real Death Claw import/export regression: 223 Actions, 76 archive payloads retained, no animation validation errors, and unchanged skin PNG.
- Synthetic stress coverage with 223 Actions and 12,856 animation component records.

## Current limitations

- This is not yet full CPM feature parity. Several root/child properties, player settings, tags, template application/generated geometry, material baking, and runtime-specific effects still need implementation or verification.
- Blender's animation preview approximates selected CPM interpolation modes; CPM runtime behavior for layers, commands, property animations, and other advanced animation semantics is not fully simulated.
- Android device usability/performance validation remains outstanding.
- Arbitrary Blender meshes, modifiers, and procedural materials are not all converted into CPM-supported cube/texture data.

## Install

1. Download the latest successful `cpmproject-addon-<commit>` artifact from the **Validate add-on source** workflow on the `rebuild/six-batch` branch.
2. Install the downloaded artifact ZIP directly in Blender through Preferences > Get Extensions/Add-ons > Install from Disk (wording varies by Blender version).
3. Enable **Minecraft CPMProject**.
4. Use File > Import > Minecraft (.cpmproject) or File > Export > Minecraft (.cpmproject).

The CI artifact is built from the exact branch source and retains the add-on's required package folder.

## Format research and roadmap

- [Format research](docs/FORMAT_RESEARCH.md)
- [Development roadmap](docs/ROADMAP.md)

## Compatibility

Primary development target: Blender 5.3. Blender 4.x compatibility is retained where practical but is not the current validation target. CPM behavior is checked against the CPM runtime source and its Blockbench codec; unsupported fields should be preserved rather than silently rewritten.
