# Development handoff

Updated: 2026-12-10 — test build packaged
Repository: https://github.com/JamesHarris92/blender-cpmproject-fork
Active branch: `development`
Baseline: `main` remains untouched.

## User direction
The user authorized broad development work on the fork, but now requested a pause in feature expansion because repeated chat/tool cutoffs and slowdowns have made progress difficult to track. Current task: repair any truncated/duplicated source fragments, stabilize the branch, produce a test add-on ZIP, and let the user test before feature work resumes. Keep updates and tool output minimal.

## Target and constraints
- Blender 5.3 on Android, Galaxy A17 4 GB.
- Android-only workflow; no desktop dependency.
- Keep memory use modest. Archive-member base64 preservation may inflate .blend files.
- Do not ask for testing until a coherent test package is ready.
- Do not claim runtime success based on syntax CI.

## Current source state
- Root package: `__init__.py`; add-on implementation: `io_scene_cpmproject/`.
- Main source files: `import_cpmproject.py`, `export_cpmproject.py`, `animation_bridge.py`.
- The animation bridge previously contained a duplicated/truncated fragment following `export_animation_documents`. It was removed in commit `6eadd183702ce80e0bf9482836041e338bce93a1`.
- The animation bridge now has one definition each for its major functions; the two `execute` methods in `io_scene_cpmproject/__init__.py` are expected (one per operator class).
- Current branch head for the packaged test build: `b72f87901f6f23451b77842cde6d470786a51d1d`.
- Latest GitHub Actions workflow for the packaged build: run `48532674446`.
- Python `compileall` passed and the installable add-on ZIP was built and uploaded as artifact `blender-cpmproject-test-build` (100,364 bytes).
- Workflow does not import Blender modules or test CPM runtime behavior; Android runtime validation remains pending.

## Work present in branch
- Core player roots and nested cube import/export foundations.
- Additional cape, elytra and armor root representation and associated texture-slot selection.
- Root transform, visibility, duplicate/custom-root identity and many child metadata properties.
- Skin image/UV handling and texture-grid validation.
- Non-config ZIP archive member preservation/restoration.
- Editable Blender Text documents for description, tags, templates, animation JSON and animation encoding.
- Blender Action animation preview/export mapping for supported channels.
- Template display-element/argument metadata mapping.
- Scene properties for project settings, scaling and first-person hand transforms.
- Packaged fallback texture assets with attribution/license files.

## Known caveats before/after test
- The fallback materials are not proof of complete CPM texture-sheet support; root-sheet mapping and real project rendering need testing.
- Some editable features remain JSON/custom-property based rather than complete Blender UI.
- Animation conversion, special groups, texture animation, template generation and all advanced element properties need semantic fixtures.
- Archive preservation uses base64 Blender Text datablocks and needs a memory/storage check on Android.
- No actual Blender 5.3 runtime test has been performed on this latest accumulated branch.
- Feature completeness is explicitly tracked in `docs/CPM_FEATURE_MATRIX.md`; do not check items off without implementation and round-trip evidence.

## Next step
Previous test packages incorrectly targeted Blender's extension installer. The original project is a legacy add-on, so the current packaging has been reverted to that installation model:
- No `blender_manifest.toml` is shipped.
- CI builds a ZIP with a single top-level `blender_cpmproject/` package containing `__init__.py` and `io_scene_cpmproject/`.
- ZIP validation asserts the package entry points exist and that no extension manifest is present.
- README now directs users to the Add-ons / Install from Disk route, not the Extensions installer.
- Current fix commits: workflow `429e778400f3167a18a720c616ec07d06cd66212`, manifest removal `d7920838ce3445e3a6708b595e78bb1ccc18e592`.
- Await the new Actions artifact and the user's Android install test. Do not resume feature expansion until installation is confirmed.
