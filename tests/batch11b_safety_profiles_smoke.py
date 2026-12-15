"""Blender 5.3 integration test for Batch 11B safety profiles and keymaps.

Run from the repository root:
  blender -b --factory-startup --python tests/batch11b_safety_profiles_smoke.py -- /path/to/addon.zip
"""
import os
import sys
import bpy

if "--" not in sys.argv or len(sys.argv) <= sys.argv.index("--") + 1:
    raise SystemExit("Pass the installable CPM add-on ZIP after --")
addon_zip = os.path.abspath(sys.argv[sys.argv.index("--") + 1])

result = bpy.ops.preferences.addon_install(filepath=addon_zip, overwrite=True)
assert "FINISHED" in result, result
result = bpy.ops.preferences.addon_enable(module="blender_cpmproject_addon")
assert "FINISHED" in result, result

try:
    entry = bpy.context.preferences.addons.get("blender_cpmproject_addon")
    assert entry is not None, "Addon preferences entry was not registered"
    prefs = entry.preferences
    assert prefs.global_profile == "MEDIUM"
    assert len(prefs.custom_profiles) == 0

    from blender_cpmproject_addon.io_scene_cpmproject import keymap_tools
    assert len(keymap_tools._addon_keymaps) == 9, len(keymap_tools._addon_keymaps)

    result = bpy.ops.minecraft.add_cpm_safety_profile("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    assert prefs.global_profile == "CUSTOM"
    assert len(prefs.custom_profiles) == 1
    profile = prefs.custom_profiles[0]
    assert profile.enable_model_loading is True
    assert profile.enable_animated_textures is False
    assert profile.max_texture_sheet_size == 256
    assert profile.max_link_size_kib == 100
    assert profile.max_cube_count == 256

    profile.name = "Regression Profile"
    profile.enable_animated_textures = True
    profile.max_texture_sheet_size = 384
    profile.max_link_size_kib = 768
    profile.max_cube_count = 900
    assert profile.name == "Regression Profile"
    assert profile.enable_animated_textures is True
    assert profile.max_texture_sheet_size == 384
    assert profile.max_link_size_kib == 768
    assert profile.max_cube_count == 900

    result = bpy.ops.minecraft.add_cpm_safety_profile("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    assert len(prefs.custom_profiles) == 2
    prefs.active_profile_index = 0
    result = bpy.ops.minecraft.remove_cpm_safety_profile("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    assert len(prefs.custom_profiles) == 1
    assert prefs.custom_profiles[0].name == "Custom Profile 2"

    prefs.global_profile = "HIGH"
    assert prefs.global_profile == "HIGH"
    print("BATCH11B_SAFETY_PROFILES_AND_KEYMAPS_PASS")
finally:
    bpy.ops.preferences.addon_disable(module="blender_cpmproject_addon")
    assert not keymap_tools._addon_keymaps
