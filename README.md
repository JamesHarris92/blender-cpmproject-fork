# Blender CPMProject

A Blender-native authoring add-on for Minecraft Customizable Player Models (CPM) project files. The compatibility target is CPM 0.6.28, project format version 1. The active development/release branch is `rebuild/six-batch`.

## 1.0 candidate scope

The add-on provides a native Blender workflow for creating, importing, editing, validating, and exporting CPM projects:

- Project lifecycle: New Classic/Slim, Open, Recent, Save, Save As, export, dirty-state protection, and atomic validated export.
- Model authoring: all 12 known CPM root types, nested cube hierarchy, create/duplicate/delete/reparent/rename, element inspector, transforms, supported scale/offset/MC Scale, copyTransform, item-renderer slots, and model tree.
- Texture/UV: skin, cape, elytra, list-icon and armor sheet handling; logical UV grids; box and per-face UV editing; face rotation/Auto UV/hidden faces; CPM-pixel UV offsets; material previews; animated texture regions and preview; non-destructive material-to-skin baking.
- Animation: animation document lifecycle, metadata, frame/component editing, Action/NLA representation, seven interpolation bake modes, animation encoding, and a Blender-side test context.
- Templates and tags: asynchronous HTTPS template loading, typed arguments, nested generated geometry, regeneration, local conversion, tag editing, and model utilities.
- Project settings: skin/player settings, scaling options, render/hand transforms, description/camera/icon, global safety profiles, configurable authoring keymaps, validation and diagnostics.

Unknown CPM fields and archive members are preserved where the add-on does not provide a native editor. Unsupported geometry and unsafe conversions are rejected rather than silently rewritten.

## Compatibility and verification

- Primary target: Blender 5.3.0 desktop/headless.
- CPM schema/runtime reference: Customizable Player Models 0.6.28.
- Real-project regression fixture: Death Claw (`death_claw.cpmproject`).
- Automated validation: Python syntax/package checks plus Blender 5.3 integration fixtures for animated textures, descriptions/icons, safety profiles/keymaps, texture sheets/UV, model tree/diagnostics, and material baking.
- Android usability, memory, rendering and export testing is a separate device-side release gate. Desktop results do not imply Android readiness.

## Known boundaries

- CPM elements serialize as cube geometry. Arbitrary Blender topology, modifiers, shape keys, nonuniform root scale and unsupported rotated/scaled pivot edits are rejected or guarded.
- Blender Image Editor provides the paint workflow; this is not a pixel-for-pixel recreation of CPM's bespoke brush UI.
- Blender animation preview is an authoring approximation. Minecraft runtime arbitration and side effects (priority/mustFinish sequencing, property/command behavior, actual held-item/effect/parrot rendering) are not simulated.
- Template texture payloads are preserved, but are not all decoded into Blender preview materials. Live external HTTPS fetching depends on network availability.
- Friend/player/server safety overrides, networking, in-game player rendering and mod-loader integrations are Minecraft runtime features, outside the Blender project-authoring target.

## Install

1. Download the latest successful `cpmproject-addon-<commit>` artifact from the **Validate add-on source** workflow on `rebuild/six-batch`.
2. Install the ZIP through Blender Preferences > Get Extensions/Add-ons > Install from Disk (wording varies by Blender version).
3. Enable **Minecraft CPMProject**.
4. Use File > Import > Minecraft (.cpmproject) or File > Export > Minecraft (.cpmproject), or use the CPM sidebar for native authoring.

The CI artifact includes the required add-on package folder and is directly installable.

## Project records

- [Feature matrix](docs/CPM_FEATURE_MATRIX.md)
- [Development roadmap](docs/ROADMAP.md)
- [Format research](docs/FORMAT_RESEARCH.md)
- [Batch 11B / final-batch handoff](docs/BATCH11B_HANDOFF.md)
