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
- Alpha/transparency, texture-disabled behavior, and all per-sheet custom-grid/animation settings need dedicated fixtures and validation.
- Templates are preserved and editable as JSON documents, but external template links are not resolved and CPM template-generated geometry/argument application is not implemented.
- A CPM/Minecraft runtime load test remains necessary for end-to-end acceptance.

## Next steps
1. Verify texture-disabled and alpha/transparency semantics against CPM source.
2. Add a safe, non-destructive material bake/export path with exact resolution validation.
3. Improve editable template settings/argument representation without pretending external templates are applied.
4. Add targeted fixtures for color, alpha, glow, recolor, texture slots, and template documents.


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
