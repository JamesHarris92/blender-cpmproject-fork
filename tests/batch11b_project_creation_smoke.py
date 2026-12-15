"""Blender 5.3 integration test for new CPM classic/slim project creation.

Run from the repository root:
  blender -b --factory-startup --python tests/batch11b_project_creation_smoke.py -- /path/to/addon.zip /path/to/death_claw.cpmproject
"""
import json
import os
import sys
import zipfile
import bpy

if "--" not in sys.argv or len(sys.argv) <= sys.argv.index("--") + 2:
    raise SystemExit("Pass the installable CPM add-on ZIP and Death Claw fixture after --")
args = sys.argv[sys.argv.index("--") + 1:]
addon_zip = os.path.abspath(args[0])
fixture = os.path.abspath(args[1])

assert "FINISHED" in bpy.ops.preferences.addon_install(filepath=addon_zip, overwrite=True)
assert "FINISHED" in bpy.ops.preferences.addon_enable(module="blender_cpmproject_addon")

try:
    from blender_cpmproject_addon.io_scene_cpmproject import import_cpmproject, export_cpmproject, project_lifecycle
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_cube_add(size=1, location=(100, 0, 0))
    user_object = bpy.context.object
    user_object.name = "UserObject"

    result = bpy.ops.minecraft.import_cpmproject(
        "EXEC_DEFAULT", filepath=fixture, import_uvs=True, import_textures=True)
    assert "FINISHED" in result, result
    assert scene["cpmproject_last_filepath"] == fixture
    assert scene["cpmproject_name"] == os.path.basename(fixture)
    preferences = bpy.context.preferences.addons["blender_cpmproject_addon"].preferences
    assert len(preferences.recent_projects) == 1
    assert preferences.recent_projects[0].filepath == fixture
    assert not project_lifecycle.project_is_dirty(bpy.context)
    old_import_id = str(scene["cpm_import_id"])
    old_skin_image = str(scene.get("cpmproject_skin_image", ""))
    assert old_skin_image and bpy.data.images.get(old_skin_image) is not None
    assert sum(1 for obj in scene.objects if obj.get("cpm_import_id") == old_import_id) > 100

    scene.cpm_description_name_ui = "Unsaved Description Change"
    assert project_lifecycle.project_is_dirty(bpy.context)
    result = bpy.ops.minecraft.new_cpmproject("EXEC_DEFAULT", skin_type="default")
    assert "FINISHED" in result, result
    classic_id = str(scene["cpm_import_id"])
    classic_roots = [obj for obj in scene.objects if obj.get("cpm_import_id") == classic_id]
    assert len(classic_roots) == 6, len(classic_roots)
    assert {obj.get("cpm_root_id") for obj in classic_roots} == {
        "head", "body", "left_arm", "right_arm", "left_leg", "right_leg"}
    assert not any(obj.get("cpm_import_id") == old_import_id for obj in scene.objects)
    assert bpy.data.objects.get("UserObject") is user_object
    assert bpy.data.images.get(old_skin_image) is None
    classic_arm = next(obj for obj in classic_roots if obj.get("cpm_root_id") == "left_arm")
    assert round(float(classic_arm.dimensions.x), 4) == 4.0, classic_arm.dimensions[:]
    assert project_lifecycle.project_is_dirty(bpy.context)

    classic_path = os.path.join(os.path.dirname(fixture), "batch11b-new-classic.cpmproject")
    result = bpy.ops.minecraft.export_cpmproject(
        "EXEC_DEFAULT", filepath=classic_path)
    assert "FINISHED" in result, result
    assert scene["cpmproject_last_filepath"] == classic_path
    assert scene["cpmproject_name"] == os.path.basename(classic_path)
    assert not project_lifecycle.project_is_dirty(bpy.context)
    result = bpy.ops.minecraft.save_cpmproject("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    assert len(preferences.recent_projects) == 2
    assert preferences.recent_projects[0].filepath == classic_path
    assert not project_lifecycle.project_is_dirty(bpy.context)
    classic_arm = next(obj for obj in scene.objects if obj.get("cpm_root_id") == "left_arm" and obj.get("cpm_import_id") == scene["cpm_import_id"])
    classic_arm.location.x += 0.5
    assert project_lifecycle.project_is_dirty(bpy.context)
    result = bpy.ops.minecraft.save_cpmproject("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    assert not project_lifecycle.project_is_dirty(bpy.context)
    with zipfile.ZipFile(classic_path) as archive:
        config = json.loads(archive.read("config.json"))
        assert config["skinType"] == "default"
        assert len(config["elements"]) == 6
        assert config["skinSize"] == {"x": 64, "y": 64}
        assert "skin.png" in archive.namelist()

    result = bpy.ops.minecraft.new_cpmproject("EXEC_DEFAULT", skin_type="slim")
    assert "FINISHED" in result, result
    slim_id = str(scene["cpm_import_id"])
    slim_roots = [obj for obj in scene.objects if obj.get("cpm_import_id") == slim_id]
    assert len(slim_roots) == 6, len(slim_roots)
    assert not any(obj.get("cpm_import_id") == classic_id for obj in scene.objects)
    assert bpy.data.objects.get("UserObject") is user_object
    slim_arm = next(obj for obj in slim_roots if obj.get("cpm_root_id") == "left_arm")
    assert round(float(slim_arm.dimensions.x), 4) == 3.0, slim_arm.dimensions[:]
    assert project_lifecycle.project_is_dirty(bpy.context)

    slim_path = os.path.join(os.path.dirname(fixture), "batch11b-new-slim.cpmproject")
    result = bpy.ops.minecraft.export_cpmproject(
        "EXEC_DEFAULT", filepath=slim_path)
    assert "FINISHED" in result, result
    assert scene["cpmproject_last_filepath"] == slim_path
    assert not project_lifecycle.project_is_dirty(bpy.context)
    assert len(preferences.recent_projects) == 3
    assert preferences.recent_projects[0].filepath == slim_path
    with zipfile.ZipFile(slim_path) as archive:
        config = json.loads(archive.read("config.json"))
        assert config["skinType"] == "slim"
        assert len(config["elements"]) == 6
        assert config["elements"][2]["id"] == "left_arm"
    fixture_index = next(
        i for i, item in enumerate(preferences.recent_projects)
        if item.filepath == fixture)
    preferences.active_recent_index = fixture_index
    result = bpy.ops.minecraft.open_cpmproject_recent("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    recent_import_id = str(scene["cpm_import_id"])
    assert scene["cpmproject_last_filepath"] == fixture
    assert preferences.recent_projects[0].filepath == fixture
    assert not project_lifecycle.project_is_dirty(bpy.context)
    assert not any(obj.get("cpm_import_id") == slim_id for obj in scene.objects)
    assert sum(1 for obj in scene.objects if obj.get("cpm_import_id") == recent_import_id) > 100
    assert bpy.data.objects.get("UserObject") is user_object
    preferences.active_recent_index = 0
    result = bpy.ops.minecraft.remove_cpmproject_recent("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    assert len(preferences.recent_projects) == 2
    print("BATCH11B_NEW_PROJECT_RECENTS_PASS classic_roots=6 slim_roots=6")
finally:
    bpy.ops.preferences.addon_disable(module="blender_cpmproject_addon")
