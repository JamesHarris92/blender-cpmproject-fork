# Batch 10 handoff — templates, generators, tags and model utilities

Target reference: CPM 0.6.28, upstream commit d7981b502b64916ca116b74d32d85d797f4e52c8.
Target branch: rebuild/six-batch.
Latest source implementation commit: bf2196edc117a58ca8f2f054a594b98b86760641.
Latest handoff/roadmap commit before this update: e0afe95cac7c93f166bd016b068815f113a68ea6.

## Implemented

### 10A — external templates and tags
- HTTPS-only template URLs; reject credentials and non-HTTPS schemes.
- Worker-thread network fetch; Blender state/datablocks are changed on the main-thread timer.
- 12-second timeout, 4 MiB cap, HTTPS redirect validation, cancellation, 24-hour per-user cache.
- Typed COLOR, TEX, FLOAT1, FLOAT2, ANGLE and BOOL argument controls.
- Persisted implicit CPM __tex mapping (u, v, ts) for templates with embedded texture data.
- Native item/block/entity/biome tag editor with create/delete and add/remove entries.
- Validate lowercase namespace:path identifiers and preserve unknown tag/template fields.

### 10B — template generation and authoring
- Instantiate CPM template cube lists as nested Blender cube hierarchies, including vanilla roots and supported custom CPM roots.
- Validate finite geometry values; cap at 512 cubes and 32 hierarchy levels; reject missing parents and cycles.
- Assign unique storeIDs and persist generated kind, template key, cube ID, raw template cube data and argument metadata in source JSON.
- COLOR placeholders and TEX UV/texture-size mapping are applied. FLOAT1/FLOAT2/ANGLE/BOOL are preserved as per-element metadata; no unsupported visual behavior is guessed.
- Regeneration stages new geometry before removing the previous generation; the stable template key survives export/re-import.
- Convert selected CPM elements (including required ancestors) into a local Blender Text template.
- Add typed arguments, assign source storeIDs to argument parts, mark display elements, and export template_settings.json through the editable-document bridge.

### Built-in model utilities
- Generate vanilla head/body/arm/leg skin layers using CPM dimensions, UVs and mcScale=0.25.
- Generate second layers as children with CPM offsets, texture-box UV offsets, texture-size handling and mcScale=0.25.
- Generate armor-layer copy-transform chains for existing armor roots.
- Mirror selected cube elements with new storeIDs, reflected mesh geometry and recalculated box UVs.
- Reset box/per-face/single-texture UVs from source data and project skin dimensions.
- Add item-renderer slots for left/right hand, head, any/tool, left/right shoulder and API slots.
- Repair Blender NLA strip blend modes from CPM additive metadata (ADD / REPLACE).

## Blender 5.3.0 regression

Tests passed:
- Add-on registration/unregistration and operator registration.
- Tag create/add/remove/delete, retaining unknown fields.
- Nested template generation, COLOR binding, TEX UV/texture-size mapping, repeatable regeneration and fresh-process regeneration.
- Local template conversion, argument authoring, storeID part assignment and display-element marking; template_settings.json survived export and fresh import.
- Custom-root template conversion/application using a Death Claw-derived fixture with armor_body.
- Skin/second-layer/armor generation; nested armor copy-transform chain exported two valid source storeID references.
- Death Claw utilities: six skin layers, one second layer, one mirrored element, one left-shoulder item-renderer slot; 182 additive NLA strips repaired.
- Generated metadata and six-quad meshes restored on fresh-process import.
- Untouched Death Claw round trip: 173 objects, 223 Actions, 150 Text datablocks. The empty animations/ ZIP directory entry is omitted; all other non-config payloads are byte-identical and only config.json changes.
- Remote worker mock passed, including rejection of HTTPS-to-HTTP redirects.
- Extracted installable package registration/unregistration and 13 operator-presence checks passed.

## Remaining verification and boundaries

- LIVE HTTPS fetch remains unverified. The direct request from the Blender execution environment to the committed GitHub raw fixture failed at DNS resolution (Temporary failure in name resolution). Worker/cache/validation logic passed with a mocked response; that is not a real network test.
- Embedded template texture bytes are retained in the template document but are not yet decoded into a separate Blender image/material preview. TEX argument UV/scale mapping is implemented.
- FLOAT1/FLOAT2/ANGLE/BOOL values are stored as metadata rather than mapped to speculative visual behavior.
- Armor generation requires the selected CPM armor root to exist. Death Claw has no armor root, so armor tests used a derived fixture containing armor_body.
- Blender NLA ADD is a useful additive-strip repair, not exact CPM runtime scheduling/priority parity.
- Parrot/effect entities are not rendered as Minecraft runtime entities; existing Batch 9 test controls remain.
- No Android device test is claimed. Full UI redesign and Android validation remain separate release gates.

## Package checkpoint

- Official CI artifact: cpmproject-addon-batch10-ci.zip
- Artifact ID: 16860171489
- SHA-256: cd0092a45244ce6d1b44b7110a263a1320240609ebb0bac3a481f64eb8225f17
- GitHub Actions run 49501470140 completed successfully: Python syntax compilation and exact-branch package/upload steps passed.
- Extracted CI package registered/unregistered in Blender 5.3.0 with all 13 expected operators present.
- Local package checkpoint SHA-256: d8c055456bb5aa4dd2e65f43c3d458e0f5842532ff997b8e7e3680401e52bc77.
