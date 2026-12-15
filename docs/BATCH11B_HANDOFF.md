# Batch 11B handoff — global safety profiles (first checkpoint)

Reference: CPM 0.6.28, upstream commit `d7981b502b64916ca116b74d32d85d797f4e52c8`.
Branch: `rebuild/six-batch`.
Starting point: Batch 11A handoff and current parity audit.

## Implemented

- Added a Blender add-on preferences model for CPM's global safety profile.
- Added built-in OFF, LOW, MEDIUM and HIGH presets using the exact CPM 0.6.28 values:
  - model loading enabled/disabled;
  - animated texture allowance;
  - maximum texture dimension;
  - maximum model-link size (KiB);
  - maximum cube count.
- Added custom profile create, edit and delete controls with persisted user preferences.
- Added a CPM workspace panel for the global profile and its editable custom values.
- Kept this configuration in Blender add-on preferences, not in the exported `.cpmproject`.
- Deliberately did not invent friend/player/server identities or overrides: those CPM controls depend on Minecraft runtime identity/network context and have no direct Blender authoring equivalent.

### CPM authoring keymaps

- Added nine configurable Blender keymap entries corresponding to CPM 0.6.28 defaults for supported operations: add cube (Ctrl+N), delete, visibility (V), lock (L), pivot center (I), copy/paste animation frame (Alt+C/Alt+V), and copy/paste animation component (Ctrl+C/Ctrl+V).
- Bindings are registered in Blender's add-on key configuration, displayed through the standard Keymap UI in add-on preferences, and removed cleanly when the add-on is disabled.
- CPM camera navigation, mouse gizmos and transform-mode shortcuts are not duplicated because Blender already owns those interactions or no equivalent CPM operator exists.

## Registration fix discovered during validation

Installing/enabling the exact add-on package exposed an existing registration error in `template_tools.register()`: it iterated `bpy.data.scenes` while Blender runs add-on registration with restricted data access. Removed eager scene iteration; template scene values are initialized lazily by the existing panel/operators. This restores package enablement in Blender 5.3.0.

## Verification

Blender 5.3.0:
- Exact CI package installed and enabled successfully after the registration fix.
- Add-on preferences entry appeared and global profile defaulted to MEDIUM.
- Custom profile creation copied MEDIUM's values exactly.
- All custom values were editable.
- A second custom profile could be created; deleting the selected profile left the other profile intact.
- Death Claw regression imported 170 CPM-tagged model objects, edited project settings, exported and re-opened `config.json`; unknown fields survived.
- Export size was 148 KiB and the CPM safety estimate ran successfully (LOW).
- ZIP integrity passed.
- GitHub Actions run 49508215128 passed source compilation and exact-branch packaging.

Exact package:
- Artifact ID: 16862093451.
- File: `cpmproject-addon-batch11b-safety-profiles-fixed.zip`.
- SHA-256: `f49703032f5f12e76864ba168d83e64342432da95fa1940068da6ad24ed97dfb`.

## Remaining Batch 11B

- Keybind configuration for supported Blender-native authoring operations.
- New classic/slim project creation and lifecycle (open/recent/save/save-as/export options).
- Description/icon authoring and unsaved-change protection.
- Complete discoverable workspace and actionable validation/diagnostics.
- Additional recovery and performance work.
- Global profile runtime enforcement is not claimed; CPM's original profile checks govern Minecraft model-loading contexts, not Blender project authoring.

Additional verification: nine keymap entries registered in Blender 5.3.0 and were all removed on add-on disable; ZIP package installation/enablement passed after the registration fix.

This is a Batch 11B checkpoint, not 1.0 parity.
