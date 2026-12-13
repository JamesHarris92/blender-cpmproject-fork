# CPMProject Blender Add-on — Batch 4 Handoff

## Baseline
- Branch: `rebuild/six-batch`
- Batch 3 file-interchange validation is complete on Blender 5.3.0.
- Batch 4 is in progress; do not call it complete until texture/material and template acceptance tests are finished.

## Current implementation
- Imports the optional `list_icon.png`, `cape.png`, `elytra.png`, `armor1.png`, and `armor2.png` sheets into packed Blender images and creates image materials.
- Associates cape, elytra, and armor root groups with their corresponding sheet materials.
- Stores pixel baselines for auxiliary sheets and `desc_icon.png`.
- Restores original PNG bytes when an image is unchanged. Edited images are written with Blender `Image.save()`, not `save_render()`, avoiding scene color-management changes.
- Builds per-element material previews for CPM `recolor` and `glow`: recolor multiplies the image texture by the CPM hex RGB value; glow links the resulting color to Principled emission.
- Stores each element's base material and provides a compact 3D View `CPM` panel button to refresh selected material previews after editing `cpm_color`, `cpm_recolor`, or `cpm_glow` custom properties.
- `templates.json` and `template_settings.json` remain editable Blender Text datablocks and are written back to their original archive paths.

## Blender 5.3.0 tests completed
- Synthetic project included all five auxiliary texture sheets at CPM dimensions, a 256x256 `desc_icon.png`, and template JSON documents.
- Unedited round-trip preserved exact bytes for `skin.png`, `list_icon.png`, `cape.png`, `elytra.png`, `armor1.png`, `armor2.png`, `desc_icon.png`, `templates.json`, and `template_settings.json`.
- Editing one opaque pixel in `cape.png` and one in `desc_icon.png` changed only the corresponding pixel in each exported image.
- Root material mapping verified: cape → `CPM_cape`, elytra_left → `CPM_elytra`, armor_helmet → `CPM_armor1`, armor_leggings_body → `CPM_armor2`.
- Synthetic recolor/glow fixtures verified per-element material copies, multiply node, emission connection, and export of the original CPM flags/color values.
- Refresh control test changed `belly_lower` from `ff8800` to `00ff00`, removed glow emission, and exported the edited color/flags correctly.
- Python `compileall` and Blender 5.3 headless import/export tests passed.

## Known limitations / remaining Batch 4 work
- Material previews are approximations of CPM runtime effects. Glow uses Principled emission; CPM's exact runtime lighting behavior still needs in-game comparison.
- Material variants are created at import. Editing the custom properties does not live-update automatically; select the affected meshes and press the CPM sidebar's refresh button.
- Arbitrary Blender shader graphs are not yet baked non-destructively into CPM-supported PNG assets.
- CPM/Minecraft runtime visual comparison is still outstanding. Texture animation frame playback and generated template geometry are not implemented; their source metadata remains preserved.
- Templates are preserved and editable as JSON documents, but external template links are not resolved and CPM template-generated geometry/argument application is not implemented.
- A CPM/Minecraft runtime load test remains necessary for end-to-end acceptance.

## Next steps
1. Keep non-destructive Blender shader baking as a separate future feature; arbitrary node graphs cannot safely be represented by CPM's PNG-only material model without explicit bake controls.
2. Implement template link resolution and generated geometry as a separate feature group, rather than claiming JSON preservation is template application.
3. Add CPM/Minecraft runtime visual comparison when an in-game test environment is available.


## Additional implementation — CPM color mode preview
- Verified CPM's own `ElementsLoaderV1` and `RenderedCube` source: untextured elements use the element RGB color rather than sampling the skin texture; texture-size zero is also treated as no texture in the packed model representation.
- Updated the Blender preview builder so `texture=false` or `textureSize=0` disconnects the skin image from Base Color and Alpha and uses the element's CPM hex RGB value. If glow is enabled, the flat CPM color is also used for emission.
- The material refresh path now reads the editable `cpm_texture` and `cpm_texture_size` properties, so changing texture mode and refreshing updates the viewport.
- Blender 5.3.0 node-level test passed for untextured color and untextured glow. This is a preview/material test, not yet a complete CPM export + runtime fixture.


## Additional implementation — alpha/transparency validation
- Inspected the current importer and CPM 1.21.11 renderer: CPM selects Minecraft's `entityTranslucent` render type. Skin and auxiliary sheet image materials connect PNG alpha to Principled BSDF Alpha; the importer now uses Blender 5.3 `BLENDED` surface rendering (legacy `BLEND` fallback) rather than DITHERED/CLIP, to better match smooth CPM alpha blending.
- The per-element material preview copies the base material, so textured, recolor, and glow variants retain the image-alpha connection and transparency mode. Texture-disabled elements intentionally disconnect texture alpha and force alpha to 1.0, consistent with the flat-color preview path.
- Blender 5.3.0 headless shader-node test passed: base/recolor/glow combinations retain alpha and BLENDED mode; untextured color mode is opaque.
- Blender 5.3.0 PNG API test passed with alpha values 0, 128/255, and 1.0. Import retained the three levels; changing the middle alpha and saving with Image.save() preserved the other alpha samples and RGB values.
- Scope limitation: these are targeted Blender material/PNG API tests, not yet a full latest-branch add-on project import/export fixture or CPM/Minecraft runtime comparison. The alpha/transparency item remains partially verified until those integration checks are run.

- Code change: commit `a467ab674c846d12d0d9271706f26491947eeb2a` updates both skin and auxiliary-sheet material setup paths. GitHub validation workflow completed successfully (run 195).


## Integration-test packaging
- Updated `.github/workflows/validate.yml` to attach a ZIP containing the exact branch add-on source to each CI run. This enables local Blender 5.3 integration testing against the same source revision, rather than relying on an older uploaded repository snapshot.
- The workflow edit itself does not trigger GitHub Actions when committed through the repository connector; a subsequent normal source/docs commit is used to trigger the workflow and produce the artifact.


## Batch 4 acceptance test — exact branch add-on package (Blender 5.3.0)
- Packaged the exact add-on source from commit `d5af0355b5eb889728651ae702b72bbf55ec45fd` using GitHub Actions artifact; this includes the `BLENDED` alpha fix (`a467ab6`). The test did not use the older e201 ZIP snapshot.
- Real `death_claw.cpmproject` import → export → re-import passed: 170 mesh objects imported and re-imported; 77 ZIP entries became 76 because an empty directory entry is omitted; no file payloads were missing; 74 preserved non-config/non-skin payloads were byte-identical; `skin.png` was byte-identical; skin material used `BLENDED`.
- Full synthetic Batch 4 fixture import → export → re-import passed: all nine untouched assets (`skin.png`, `list_icon.png`, `cape.png`, `elytra.png`, `armor1.png`, `armor2.png`, `desc_icon.png`, `templates.json`, `template_settings.json`) were byte-identical.
- The same fixture verified all six image sheet materials use `BLENDED`, all four cape/elytra/armor root assignments, editable template documents, and source alpha values 0 / 128 / 255. A deliberate cape alpha edit to 0.25 survived full add-on export and re-import.
- Texture-disabled preview/export was verified end-to-end: `texture=false`, `textureSize=0`, flat CPM RGB, recolor and glow were refreshed, exported, and re-imported with their values intact.
- Custom skin UV grid metadata survived full import/export/re-import. An image/grid aspect-ratio mismatch was rejected rather than silently resizing or rewriting the grid.
- Result: Batch 4's implemented texture/material/template-preservation scope passed the Blender 5.3.0 acceptance fixtures. Deferred items are arbitrary Blender shader baking, template-generated geometry/application, CPM texture-animation playback, and an in-game visual comparison; these are not represented as implemented.
