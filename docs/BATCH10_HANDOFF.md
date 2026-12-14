# Batch 10 handoff — templates, generators, tags and model utilities

Target reference: CPM 0.6.28, upstream commit `d7981b502b64916ca116b74d32d85d797f4e52c8`.
Branch: `rebuild/six-batch`.

## Batch split

- **10A — external template loading, typed arguments and native tag authoring.** Implemented as the first pass.
- **10B — template application/generation and built-in model utilities.** In progress. Geometry generation is grouped with model utilities because both depend on shared element-creation and regeneration workflows.

## 10A implementation

### Native tag authoring
- Added an editable CPM Tags panel for item, block, entity and biome categories.
- Create/delete tag definitions and add/remove tag entries.
- Validate CPM lowercase namespace:path identifiers and preserve unknown fields in existing tag records.
- Scene-backed changes feed the existing import/export document bridge for `tags/<category>.json`.


- HTTPS-only external template URL validation; URLs containing credentials and non-HTTPS schemes are rejected.
- Network fetch runs on a worker thread; Blender datablocks and scene state are only changed by a Blender timer callback.
- 12-second request timeout, 4 MiB response cap, HTTPS redirect check, and cancellation token handling.
- Persistent per-user template cache with a 24-hour freshness window; malformed cache entries are ignored and fetched again.
- Template JSON validation covers root object, cube list, argument list, unique argument names, supported CPM types, argument data objects, and optional root map.
- CPM typed argument UI supports COLOR, TEX, FLOAT1, FLOAT2, ANGLE and BOOL.
- Values are persisted in `templates.json` project data using CPM's actual argument map representation: scalar argument values are stored under `value`; TEX stores `u`, `v`, and `ts`.
- Unknown project template entries and argument fields are retained when the editor updates the selected entry.
- Added a nested Templates panel under the CPM workspace.

## 10A exact source/build

- Final source commit for this checkpoint: `030adc44381fe125265155ba2ee8d69f8b14bbfb`.
- CI run: `49262444238` — passed Python compile and exact-branch package.
- Installable artifact: `cpmproject-addon-batch10a.zip`.
- SHA-256: `b04bf625b5d1f2833e6e0cc4695055589340c8d735131d85d0bfc44b270e00ca`.
- ZIP integrity check passed.
- Synthetic checks passed for template structure, typed argument defaults/serialization, invalid argument types, duplicate names, HTTPS-only URL validation, and tag identifier validation.

## 10A boundaries

- No Blender executable is available in this execution environment; Blender runtime registration, live network fetching, UI behavior and real-project round-trip remain unverified.
- Template geometry has not yet been instantiated into Blender elements. That is part of 10B.
- Cache is per-user and 24 hours; no remote ETag/conditional request handling yet.
- The current loader only accepts direct JSON template documents over HTTPS; CPM-specific resolver aliases and alternate resource schemes are not implemented.

## 10B remaining

- Apply external template geometry with typed arguments, generated-element/storeID membership and repeatable regeneration.
- Template setup/conversion and editable display-element/argument part assignments.
- Built-in CPM model utilities: skin/second/armor layers, item-hold positions, parrots/slots, mirror, UV fill, and additive-animation repair where the Blender model has a safe equivalent.
- Undo-safe operations, Death Claw and synthetic regression, fresh-process export/re-import, and final installable artifact.
- Android testing remains a separate user-device release gate.

## Implementation constraints

Use CPM 0.6.28 source as the reference. Preserve unknown template/tag fields. Do not execute arbitrary remote code: template inputs are JSON data only. Generated objects must have stable identity and repeatable delete/regenerate behavior. Unsupported operations must be rejected rather than silently approximated.
