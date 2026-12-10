# CPM project format research notes

Research snapshot: 2026-12-10. These notes separate directly inspected implementation details from open questions.

## Sources inspected
- CPM's Blockbench plugin, tom5454/CustomPlayerModels/Blockbench/old/cpm_plugin.js, at commit 129b76fc7561fb0947107fe45a954881ac774921.
- Original Blender add-on files in this fork: import_cpmproject.py, export_cpmproject.py, and package __init__.py.

The Blockbench plugin is an implementation reference. It is not a published formal schema, and runtime acceptance still needs validation against CPM.

## Confirmed from the Blockbench codec
- The codec registers the .cpmproject extension and writes project version = 1.
- It writes skinSize.x and skinSize.y from the project's UV dimensions.
- It recognizes texture identifiers skin, cape, elytra, armor1, armor2, and desc_icon; some are represented by PNG assets while armor textures have separate flags.
- The vanilla part definitions include head, body, both arms, both legs, cape, elytra wings, and armor-related parts.
- The codec constructs nested element data and handles both box UVs and face UVs. The plugin warns that loose root-level cubes are unsupported.
- CPM element data includes fields beyond position/size/UV. The runtime ElementsLoaderV1 reads customPart, dup, storeID, showInEditor, locked, disableVanillaAnim, name/nameColor on root parts; child elements additionally carry texture, textureSize, rscale, scale, color, glow, recolor, hidden, singleTex, extrude, itemRenderer, copyTransform, and other fields.
- CPM runtime source (TexturesLoaderV1 and SkinSettingsPopup) confirms that skinSize is the UV grid size, not necessarily the PNG pixel dimensions. With textures.skin.customGridSize enabled, UV-grid dimensions may differ from image dimensions, but CPM's UI tooltip says the aspect ratio should match. When customGridSize is disabled, the grid follows the image dimensions. The runtime also rejects editable texture images larger than ETextures.MAX_TEX_SIZE; the inspected runtime constant is 8192 pixels per dimension.

## Confirmed defects in the inherited Blender add-on
- Export accesses skin.size before checking whether skin exists; a missing image causes an exception.
- Export starts from a fixed data_template, so project-level settings and unknown CPM fields are discarded.
- The importer uses a hard-coded 64x64 UV canvas for default player parts instead of the parsed skinSize.
- The add-on only imports the six core parts and their children; its own README says UV export is unfinished.
- Import/export operators expose import-oriented options on the export operator.
- The exporter serializes every child object's bounds as a CPM cube without first verifying that the object is a compatible cube mesh.

## Additional project files confirmed in CPM runtime

ProjectIO V1 registers these project loaders:
- config.json: elements, properties, and texture metadata.
- animations/*.json: separate animation files. Animation frames reference model elements by storeID and store per-component position, rotation, color, visibility, and scale; animation metadata includes duration, priority, loop, interpolation, layer/property flags, and related fields.
- anim_enc.json: animation encoding layer settings.
- description.json and desc_icon.png: model description, camera framing, copy protection, and a 256x256 icon.
- tags/items.json, tags/blocks.json, tags/entities.json, and tags/biomes.json: tag definitions.

ProjectIO reports project file version 1. The current Blender fork stores config.json in the .blend, but does not yet preserve these additional archive paths on export.

## Open research items
- Current CPM runtime version compatibility and whether the project codec format has changed beyond version 1.
- Any additional constraints imposed by specific runtime targets or texture formats.
- Texture asset naming and serialization for all supported texture slots. Runtime TextureSheetType defines skin (64x64), cape (64x32), elytra (64x32), list_icon (8x8), and armor1/armor2 (64x32; non-editable default sheets).
- Face UV rotation/coordinate conventions and mirror behavior.
- All element types, root groups, and CPM-specific element properties.
- Animation, effects, and behavior data structures. ProjectIO registers AnimationsLoaderV1, DescriptionLoaderV1, PropertiesLoaderV1, TemplateLoaderV1, and TagsLoaderV1 in addition to elements and textures.
- Alpha, glow/emission, recolor, and other rendering semantics.

## Engineering rule
Until an open item is verified in CPM source/runtime or with a CPM-generated fixture, the add-on must preserve the field and avoid claiming full support. Unknown data should round-trip unchanged whenever possible.