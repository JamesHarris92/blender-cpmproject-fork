# Blender CPMProject tools

A modernization of Ximmer's Blender importer/exporter for Minecraft Customizable Player Models (CPM). The goal is a Blender-native authoring workflow that keeps Blender as the editable source of truth and exports validated CPM project files.

## Current development status

This is an early development branch. It is not yet a complete CPM editor or a guaranteed lossless round-trip tool.

Implemented in the current development branch:
- Import the six vanilla player parts and their nested cube children.
- Import the skin image into a Blender material (optional).
- Import box UVs and per-face UVs, using the project's declared UV grid dimensions.
- Retain imported config.json in a Blender Text datablock; preserve project-level settings and unsupported root entries where they are not replaced.
- Preserve non-config ZIP members (animations, description, tags, auxiliary textures, and unknown files) byte-for-byte in Blender Text datablocks and restore them on export.
- Export supported core-part geometry and skin image.
- Preserve custom UV-grid dimensions when CPM's customGridSize option is enabled, and check the required matching aspect ratio.
- Avoid crashing when the skin image is absent; leave unsupported CPM root parts from the original config untouched.

Known limitations:
- Cape, elytra, armor, and other non-core root groups are not yet represented as editable Blender objects.
- Additional CPM archive content is not yet round-tripped, including cape/elytra/armor textures, animations/*.json, anim_enc.json, description.json, desc_icon.png, and tags/*.json.
- Original child-element JSON is retained on imported Blender objects, so unedited CPM-specific child fields survive export; fields currently mapped to Blender geometry/UVs are updated.
- Animation, effects, and advanced CPM properties are not yet mapped to Blender.
- Export still assumes child objects can be represented as CPM cube elements; arbitrary Blender meshes, modifiers, and procedural materials are not yet baked or converted.
- Full Blender 5.3 runtime testing has not yet been completed.

## Install

1. Download the repository as a ZIP, or use the ZIP built from the development branch.
2. In Blender, open Preferences > Get Extensions/Add-ons and install the ZIP using the local install option (the exact menu label depends on Blender version).
3. Enable **Minecraft CPMProject**.
4. Use File > Import > Minecraft (.cpmproject) or File > Export > Minecraft (.cpmproject).

## Format research and roadmap

- [Format research](docs/FORMAT_RESEARCH.md)
- [Development roadmap](docs/ROADMAP.md)

## Compatibility

Development target: Blender 5.3, with compatibility retained for Blender 4.x where practical. CPM format behavior is being checked against the CPM runtime source and its Blockbench codec; unsupported fields should be preserved rather than silently rewritten.