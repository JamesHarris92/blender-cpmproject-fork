# Development handoff

Updated: 2026-12-10 (root rotation/visibility implementation added)
Repository: https://github.com/JamesHarris92/blender-cpmproject-fork
Active branch: `development`
Protected baseline: `main` (do not develop directly on main)

## User goal and working constraints
Build a capable Blender-native authoring environment for Minecraft Customizable Player Models (CPM), not merely a patched importer/exporter. Blender's scene is the editable source of truth; export converts to CPM's project format. Preserve all unsupported CPM data rather than silently dropping it.

- Primary test target: Blender 5.3 Android. User is Android-only; avoid desktop-only dependencies and keep the add-on light enough for a 4 GB phone.
- User has tested the current development ZIP in Blender Android 5.3: project import and skin texture import work.
- CPM texture/UV resolution rules are strict. Read and preserve the project's `skinSize`, `textures.skin.customGridSize`, actual image dimensions and UV coordinates. Never invent a resolution or silently resize.
- Blender materials/nodes should remain editable; eventual CPM export should bake appearance into CPM-supported texture assets non-destructively.
- Keep updates concise and practical. User uses 👍 to mean continue.

## Repository state
- Fork: `JamesHarris92/blender-cpmproject-fork`
- Upstream: `Ximmer-VR/blender-cpmproject`
- Development branch contains the modernization work. `main` remains the untouched baseline.
- Relevant package files:
  - `io_scene_cpmproject/import_cpmproject.py`
  - `io_scene_cpmproject/export_cpmproject.py`
  - `io_scene_cpmproject/__init__.py`
- Research/plan:
  - `docs/FORMAT_RESEARCH.md`
  - `docs/ROADMAP.md`

## Implemented and user-tested
- Imports six vanilla player parts and nested cube children.
- Imports skin.png as a Blender material/texture.
- Imports box UVs and per-face UVs using project UV grid dimensions.
- Preserves config.json in a Blender Text datablock; preserves source child JSON and project fields.
- Exports supported core parts and skin image.
- Honors custom UV-grid dimensions and validates image/grid aspect ratio.
- Avoids crashing if skin image is absent.
- User explicitly tested import and textures on Android Blender 5.3 and reported success.

## New work after that test (not yet device-tested)
Latest commits on development:
- `12c04e18b8308bc24e0b58f82b4cca43e78ecdca`: preserve non-config archive members in Blender Text datablocks during import.
- `3df808ead7b9a2110cd9da1c98398216b85eef18`: restore those archive members byte-for-byte on export.
- Additional commits harden archive path checks and update README/roadmap. Latest commit at handoff creation: `19cbecf774a50f5cd74dbec7374c4baf9a08cf65` (handoff document). GitHub Actions Python syntax validation for this head was still running when this note was written; check the Actions tab before relying on it.

This is intended to preserve `animations/*.json`, `anim_enc.json`, `description.json`, `desc_icon.png`, `tags/*.json`, extra texture assets, and unknown files without yet exposing them as editable Blender objects/actions. The importer stores each member as base64 in a Blender Text datablock and records the archive path-to-text mapping in the scene custom property `cpmproject_archive_entries`. Export restores them, excluding config.json (rebuilt from retained source config) and skin.png (written from the current Blender image when present; original is restored if no image is available).

Important: large auxiliary images become base64 text and may use substantial memory / inflate .blend files. Test with small multi-asset projects first. This new preservation path is not yet confirmed on device. Check exact path-normalization and ZIP round-trip behavior before relying on it.

## Latest implementation after archive preservation (not yet Android-tested)\n- `b0974aa4d05456795916e8148c82702c31c62732`: importer now applies CPM root element rotation to the Blender root object instead of forcing zero rotation.\n- `409087ad9c8f6703a3a313dba187e60681ea8079`: exporter writes root object rotation back into CPM element rotation and synchronizes `show` both ways (previously un-hiding could remain false in config).\n- Coordinate conversion uses the existing inverse `vec3_zy`/`zy` mappings. Needs an Android round-trip test with non-zero root rotations and hidden/unhidden root parts.\n\n## Known limitations / next priorities
1. **Verify new archive preservation**: import a project containing animation JSON, description, tags, cape/elytra/armor assets and unknown files; export; compare archive member names and bytes. Confirm no duplicate ZIP entries and no memory problems on Android.
2. **Fix importer coverage**: only six vanilla roots are currently turned into editable Blender objects. CPM cape, elytra, armor, custom root groups and other part types need schema-driven representation.
3. **Geometry/hierarchy correctness**: inspect transforms, pivots, root rotation, child local transforms, mirror, MC scale, visibility, element metadata, and stable object identity. Do not assume Blender object transforms map losslessly without fixtures.
4. **Animation system**: inspect current CPM runtime animation loaders and exact JSON schema. Then design Blender Action/armature representation and loss-aware export. Do not invent a format.
5. **Texture pipeline**: support CPM texture slots and semantics after source verification; preserve resolution rules; implement non-destructive material baking only when supported texture semantics are understood.
6. **Advanced properties**: map customPart, dup, storeID, showInEditor, locked, disableVanillaAnim, glow, recolor, hidden, singleTex, extrude, itemRenderer, copyTransform, scale/rscale, color, textureSize, etc. Preserve unmapped fields.
7. **UI/validation**: compact Android-friendly panel, project validation/reporting, explicit warnings for unsupported constructs.
8. Add regression fixtures and automated ZIP/JSON tests. Static syntax CI is not Blender runtime validation.

## Important code observations
- `import_cpmproject.py` currently imports only root elements whose IDs exist in `alex_model` (six vanilla roots); recursive children use `process_children`.
- `export_cpmproject.py` currently expects child elements to be unmodified six-face cube meshes and rejects active modifiers. It writes per-face UV data.
- Export operator currently has no dedicated bake/animation options.
- Do not replace unknown archive files with generated defaults.
- Review the entire file before making changes; do not assume the earlier assistant's descriptions are fully accurate.

## Continuation protocol
At the start of every follow-up thread:
1. Read this file first.
2. Check the latest `development` branch commit and diff; do not redo work already present.
3. Preserve `main`.
4. Make incremental commits with clear messages.
5. Update this handoff after meaningful changes, including exact commits, what is tested, and what remains untested.
6. Do not claim Android runtime validation unless the user tested it or a real Blender runtime test was run.


## Full base-CPM feature pass (active)
- User direction (2026-12-10): do not send micro-updates or request intermediate testing. Complete the base CPM feature compatibility pass first; user will test only after the full pass is ready. Keep tool output silent in chat to protect mobile heap.
- New authoritative checklist: `docs/CPM_FEATURE_MATRIX.md`. It was created from CPM source inspected at `tom5454/CustomPlayerModels` master commit `129b76fc7561fb0947107fe45a954881ac774921`.
- The checklist covers all ProjectIO V1 loaders: elements, properties, templates, animations/animation encoding, textures/animated textures, descriptions/icons, and tags; plus geometry/root groups and all serialized element properties.
- Important distinction: opaque JSON/archive preservation is not feature support. A feature is complete only when it is editable in Blender, exports correctly, and passes a semantic round-trip fixture. The existing archive preservation remains useful as a safety net for unsupported/unknown data.
- Current status: foundation only; base CPM feature-complete status is NOT achieved. No intermediate user test is requested.
- Work order: CPM project schema/loader coverage; all root types and duplicate/storeID identity; complete child geometry/properties; every texture sheet and animated texture; player scaling/first-person/player settings; description/icon/tags/templates; complete animation authoring/encoding; validation and regression fixtures. Follow dependencies where source requires.
- Release gates are documented in `docs/CPM_FEATURE_MATRIX.md`. Update its checkboxes only after implementation and fixture evidence. Do not mark features complete based only on source JSON pass-through or static syntax checks.
- User's Android target remains Blender 5.3 on Galaxy A17 (4 GB). Avoid desktop-only dependencies and avoid memory-heavy designs; archive base64 storage still needs real device validation.
