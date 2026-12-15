"""Blender 5.3 regression for CPM model tree and diagnostics.

Run:
  blender -b --factory-startup --python tests/batch11b_workspace_diagnostics_smoke.py -- /path/to/addon.zip
"""
import json
import os
import sys
import bpy

if "--" not in sys.argv or len(sys.argv) <= sys.argv.index("--") + 1:
    raise SystemExit("Pass the installable CPM add-on ZIP after --")
addon_zip = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
assert "FINISHED" in bpy.ops.preferences.addon_install(filepath=addon_zip, overwrite=True)
assert "FINISHED" in bpy.ops.preferences.addon_enable(module="blender_cpmproject_addon")

try:
    from blender_cpmproject_addon.io_scene_cpmproject import diagnostics, model_tree

    scene = bpy.context.scene
    scene["cpm_import_id"] = "diagnostics-fixture"
    scene["cpmproject_source_text"] = "CPM_Diagnostics_Source"
    scene["cpm_editable_json_files"] = "{}"
    source = bpy.data.texts.new("CPM_Diagnostics_Source")
    source.write(json.dumps({
        "version": 1,
        "skinSize": {"x": 64, "y": 64},
        "elements": [{"id": "head"}],
    }))

    root = bpy.data.objects.new("CPM_Diagnostics_Head", None)
    scene.collection.objects.link(root)
    root["cpm_import_id"] = "diagnostics-fixture"
    root["cpm_root_index"] = 0
    root["cpm_root_store_id"] = 0
    root["cpm_name"] = "head"

    bpy.ops.mesh.primitive_cube_add()
    child = bpy.context.active_object
    child.name = "CPM_Diagnostics_Cube"
    child.parent = root
    child["cpm_import_id"] = "diagnostics-fixture"
    child["cpm_source_json"] = json.dumps({
        "name": "Diagnostic Cube",
        "storeID": 7,
        "pos": {"x": 0, "y": 0, "z": 0},
        "offset": {"x": 0, "y": 0, "z": 0},
        "rotation": {"x": 0, "y": 0, "z": 0},
        "size": {"x": 1, "y": 1, "z": 1},
    })
    child["cpm_name"] = "Diagnostic Cube"

    assert model_tree.CPMModelTreePanel.poll(bpy.context)
    result = bpy.ops.minecraft.select_cpm_tree_element(
        "EXEC_DEFAULT", object_name=child.name)
    assert "FINISHED" in result, result
    assert bpy.context.view_layer.objects.active == child

    # ItemRenderer enum exposes CPM's eight ItemSlot values and preserves unknowns.
    child_source = json.loads(child["cpm_source_json"])
    child_source["itemRenderer"] = "future_slot"
    child["cpm_source_json"] = json.dumps(child_source)
    child["cpm_item_renderer"] = "future_slot"
    result = bpy.ops.minecraft.set_cpm_item_renderer(
        "EXEC_DEFAULT", slot="KEEP")
    assert "FINISHED" in result, result
    assert json.loads(child["cpm_source_json"])["itemRenderer"] == "future_slot"
    result = bpy.ops.minecraft.set_cpm_item_renderer(
        "EXEC_DEFAULT", slot="left_hand")
    assert "FINISHED" in result, result
    assert json.loads(child["cpm_source_json"])["itemRenderer"] == "left_hand"
    result = bpy.ops.minecraft.set_cpm_item_renderer(
        "EXEC_DEFAULT", slot="NONE")
    assert "FINISHED" in result, result
    assert "itemRenderer" not in json.loads(child["cpm_source_json"])

    errors, warnings, info = diagnostics.build_report(bpy.context)
    assert not errors, errors
    report = bpy.data.texts.get(diagnostics.REPORT_NAME)
    assert report is not None
    assert "SUMMARY: 0 error(s)" in report.as_string()

    child["cpm_copy_transform"] = json.dumps({"storeID": 99})
    errors, warnings, info = diagnostics.build_report(bpy.context)
    assert any("missing storeID 99" in item for item in errors), errors
    assert "missing storeID 99" in report.as_string()

    print("BATCH11B_WORKSPACE_DIAGNOSTICS_PASS")
finally:
    bpy.ops.preferences.addon_disable(module="blender_cpmproject_addon")
