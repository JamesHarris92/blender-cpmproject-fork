"""Blender 5.3 smoke test for Batch 11A.

Run from the repository root:
  blender -b --factory-startup --python tests/batch11a_settings_safety_smoke.py -- /path/to/death_claw.cpmproject
"""
import bpy
import json
import os
import sys
import zipfile

if "--" not in sys.argv or len(sys.argv) <= sys.argv.index("--") + 1:
    raise SystemExit("Pass the Death Claw fixture path after --")
fixture = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import io_scene_cpmproject as cpm

cpm.register()
scene = bpy.context.scene
try:
    from io_scene_cpmproject import import_cpmproject, export_cpmproject

    result = import_cpmproject.load(
        bpy.context, filepath=fixture, import_uvs=True, import_textures=True)
    assert "FINISHED" in result, result

    scene["cpm_scaling_ex"] = json.dumps({
        "unknown_future_field": 7, "health": 1.0})
    scene["cpm_first_person_hand"] = json.dumps({
        "left": {"position": {"x": 1, "y": 2, "z": 3}},
        "unknown_hand_field": True})
    result = bpy.ops.minecraft.edit_cpm_project_settings(
        "EXEC_DEFAULT", scaling=1.25, skin_type="slim",
        remove_armor_offset=False, remove_bed_offset=True,
        enable_invis_glow=True, hide_head_if_skull=False,
        model_id="batch11a-smoke", scale_health=2.0,
        vector_render_position=(1.0, 2.0, 3.0),
        hand_left_position=(4.0, 5.0, 6.0))
    assert "FINISHED" in result, result

    scaling = json.loads(scene["cpm_scaling_ex"])
    hands = json.loads(scene["cpm_first_person_hand"])
    assert scaling["unknown_future_field"] == 7
    assert scaling["health"] == 2.0
    assert scaling["render_position"] == {"x": 1.0, "y": 2.0, "z": 3.0}
    assert hands["unknown_hand_field"] is True
    assert hands["left"]["position"] == {"x": 4.0, "y": 5.0, "z": 6.0}

    output = os.path.join(os.path.dirname(fixture), "batch11a-roundtrip.cpmproject")
    result = export_cpmproject.load(bpy.context, filepath=output)
    assert "FINISHED" in result, result
    assert int(scene.get("cpm_export_size_kib", 0)) > 0
    with zipfile.ZipFile(output) as archive:
        config = json.loads(archive.read("config.json"))
    assert config["skinType"] == "slim"
    assert config["modelId"] == "batch11a-smoke"
    assert config["scalingEx"]["unknown_future_field"] == 7
    assert config["scalingEx"]["health"] == 2.0
    assert config["firstPersonHand"]["left"]["position"] == {
        "x": 4.0, "y": 5.0, "z": 6.0}

    result = bpy.ops.minecraft.run_cpm_safety_checks("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    report = bpy.data.texts["CPM_Safety_Report"].as_string()
    assert "Compressed project size:" in report
    assert "CPM 0.6.28 SAFETY REPORT" in report

    source_name = scene["cpmproject_source_text"]
    source = json.loads(bpy.data.texts[source_name].as_string())
    source.setdefault("textures", {}).setdefault("skin", {})["anim"] = [
        {"frameTime": 2, "frameCount": 2}]
    bpy.data.texts[source_name].clear()
    bpy.data.texts[source_name].write(json.dumps(source))
    bpy.ops.minecraft.run_cpm_safety_checks("EXEC_DEFAULT")
    assert "Animated textures: present" in bpy.data.texts[
        "CPM_Safety_Report"].as_string()
    print("BATCH11A_SETTINGS_SAFETY_PASS")
finally:
    cpm.unregister()
