# Blender CPMProject tools

A Blender-native importer/exporter for Minecraft Customizable Player Models (CPM) project files.

## Current status

This is an experimental development build, not yet a complete CPM editor or a guaranteed lossless semantic round-trip tool. The current branch contains substantially more work than the original importer, but it still needs Blender runtime and real-project validation.

### Implemented in the current development branch

- Import/export of the six vanilla player roots, supported additional CPM root groups (cape, elytra and armor), and nested cube children.
- Root transforms, visibility, duplicate/custom-root identity metadata, and a broad set of child-element properties.
- Skin image materials, box UVs, per-face UVs, custom UV-grid dimensions, and packaged fallback texture sheets for cape, elytra and armor materials.
- Preservation of non-config archive members, including auxiliary images and unsupported/unknown files, through Blender Text datablocks.
- Editable Blender Text documents for project descriptions, tags, templates, animation JSON and animation encoding metadata.
- Blender Action previews and export mapping for supported animation channels and metadata.
- Editable scene properties for player scaling, first-person hand transforms, skin type and several project-level settings.
- Template display/argument metadata mapping.
- Python syntax validation through GitHub Actions.

### Important limitations

- Syntax CI is not a Blender runtime test. The current build has not yet been verified on Blender 5.3 Android after the latest changes.
- Some CPM semantics are still represented as editable custom properties or JSON documents rather than full Blender-native controls.
- Animation channels and special cases need fixture-based verification; do not assume every CPM animation feature round-trips correctly yet.
- Texture-sheet fallback materials and all root-to-sheet mappings need real project validation. Texture baking and full animated-texture authoring are not complete.
- Templates, descriptions, tags and several advanced CPM properties need deeper editable UI and semantic round-trip coverage.
- Archive preservation stores non-config assets as base64 text and may increase .blend memory/storage use, especially for large images.

## Install

Download the **legacy add-on ZIP** from the GitHub Actions artifact. It contains one top-level `blender_cpmproject/` package with `__init__.py` and `io_scene_cpmproject/`, matching the original CPMProject add-on structure. It intentionally has no `blender_manifest.toml`; install it through Blender Preferences > Add-ons > Install from Disk (or the equivalent add-on ZIP installer in your Blender build), then enable **Minecraft CPMProject**. Use File > Import/Export > Minecraft (.cpmproject). Do not install this artifact through the Extensions installer.

## Development references

- [CPM feature matrix](docs/CPM_FEATURE_MATRIX.md)
- [Development handoff](docs/HANDOFF.md)
- [Roadmap](docs/ROADMAP.md)
- [Format research](docs/FORMAT_RESEARCH.md)

Target: Blender 5.3 on Android where practical, with Blender 4.x+ compatibility as a secondary goal.