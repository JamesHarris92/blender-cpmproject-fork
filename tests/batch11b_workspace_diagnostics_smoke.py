"""Blender 5.3 regression for CPM model tree and diagnostics.

Run:
  blender -b --factory-startup --python tests/batch11b_workspace_diagnostics_smoke.py -- /path/to/addon.zip
"""
import json
import os
import sys
import zipfile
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
        "elements": [{
            "id": "head", "show": True,
            "pos": {"x": 0, "y": 0, "z": 0},
            "rotation": {"x": 0, "y": 0, "z": 0},
            "children": [],
        }],
    }))
    scene["cpmproject_archive_entries"] = "[]"
    scene["cpm_texture_settings"] = "{}"
    scene["cpm_texture_images"] = "{}"
    scene["cpmproject_skin_image"] = ""

    root = bpy.data.objects.new("CPM_Diagnostics_Head", None)
    scene.collection.objects.link(root)
    root["cpm_import_id"] = "diagnostics-fixture"
    root["cpm_root_index"] = 0
    root["cpm_root_store_id"] = 0
    root["cpm_name"] = "head"

    bpy.ops.mesh.primitive_cube_add(size=1.0)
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
        "mcScale": 0.0,
    })
    child["cpm_name"] = "Diagnostic Cube"
    child["cpm_store_id"] = "7"
    child["cpm_import_location"] = list(child.location)
    child["cpm_offset"] = [0.0, 0.0, 0.0]
    child["cpm_mc_scale"] = 0.0
    for vertex in child.data.vertices:
        vertex.co.x += 2.5
        vertex.co.y += 4.5
        vertex.co.z -= 3.5

    assert model_tree.CPMModelTreePanel.poll(bpy.context)
    result = bpy.ops.minecraft.select_cpm_tree_element(
        "EXEC_DEFAULT", object_name=child.name)
    assert "FINISHED" in result, result
    assert bpy.context.view_layer.objects.active == child

    # CPM offset is authored independently from position and maps into Blender axes.
    result = bpy.ops.minecraft.edit_cpm_offset(
        "EXEC_DEFAULT", x=2.0, y=3.0, z=4.0)
    assert "FINISHED" in result, result
    child_source = json.loads(child["cpm_source_json"])
    assert child_source["offset"] == {"x": 2.0, "y": 3.0, "z": 4.0}
    assert tuple(round(float(value), 5) for value in child.location) == (2.0, 4.0, -3.0)
    assert list(child["cpm_import_location"]) == [2.0, 4.0, -3.0]
    child.location.x += 1.0  # Preserve a separate unsaved position edit.

    # MC Scale expands the mesh uniformly around its original CPM cube center.
    result = bpy.ops.minecraft.edit_cpm_mc_scale("EXEC_DEFAULT", value=0.5)
    assert "FINISHED" in result, result
    child_source = json.loads(child["cpm_source_json"])
    assert child_source["mcScale"] == 0.5
    bounds = [
        (min(float(vertex.co[axis]) for vertex in child.data.vertices),
         max(float(vertex.co[axis]) for vertex in child.data.vertices))
        for axis in range(3)
    ]
    dimensions = [maximum - minimum for minimum, maximum in bounds]
    centers = [(maximum + minimum) / 2.0 for minimum, maximum in bounds]
    assert all(abs(value - 1.5) < 1e-5 for value in dimensions), dimensions
    assert all(abs(a - b) < 1e-5 for a, b in zip(centers, (2.5, 4.5, -3.5))), centers
    assert child["cpm_mesh_baseline"]

    # Typed texture settings edit singleTex/recolor/glow/color and refresh material preview.
    scene["cpm_skin_size"] = [64, 64]
    texture_image = bpy.data.images.new("CPM_Diagnostics_Texture", width=64, height=64, alpha=True)
    base_material = bpy.data.materials.new("CPM_Diagnostics_Base")
    base_material.use_nodes = True
    shader = next(node for node in base_material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    image_node = base_material.node_tree.nodes.new("ShaderNodeTexImage")
    image_node.image = texture_image
    base_material.node_tree.links.new(image_node.outputs["Color"], shader.inputs["Base Color"])
    base_material.node_tree.links.new(image_node.outputs["Alpha"], shader.inputs["Alpha"])
    child.data.materials.clear()
    child.data.materials.append(base_material)
    child["cpm_base_material"] = base_material.name
    child_source = json.loads(child["cpm_source_json"])
    child_source.update({
        "texture": True, "textureSize": 1, "singleTex": False,
        "recolor": False, "glow": False, "color": "ffffff",
        "u": 0, "v": 0, "mirror": False,
    })
    child["cpm_source_json"] = json.dumps(child_source)
    child["cpm_texture"] = True
    child["cpm_texture_size"] = 1
    child["cpm_single_tex"] = False
    child["cpm_recolor"] = False
    child["cpm_glow"] = False
    child["cpm_color"] = "ffffff"
    result = bpy.ops.minecraft.edit_cpm_texture_properties(
        "EXEC_DEFAULT", texture_enabled=True, texture_size=2,
        single_texture=True, recolor=True, glow=True,
        color=(0.5, 0.25, 1.0))
    assert "FINISHED" in result, result
    child_source = json.loads(child["cpm_source_json"])
    assert child_source["textureSize"] == 2 and child_source["singleTex"]
    assert child_source["recolor"] and child_source["glow"]
    assert child_source["color"] == "8040ff"
    assert child.data.materials[0].node_tree.nodes.get("CPM_Recolor_Multiply") is not None

    result = bpy.ops.minecraft.edit_cpm_texture_properties(
        "EXEC_DEFAULT", texture_enabled=False, texture_size=0,
        single_texture=False, recolor=False, glow=False,
        color=(1.0, 0.0, 0.0))
    assert "FINISHED" in result, result
    child_source = json.loads(child["cpm_source_json"])
    assert child_source["texture"] is False and child_source["textureSize"] == 0
    assert child_source["singleTex"] is False and child_source["color"] == "ff0000"

    # Re-enable texture mapping so root-scale conversion must preserve UVs.
    result = bpy.ops.minecraft.edit_cpm_texture_properties(
        "EXEC_DEFAULT", texture_enabled=True, texture_size=2,
        single_texture=True, recolor=False, glow=False,
        color=(1.0, 0.0, 0.0))
    assert "FINISHED" in result, result

    # Export writes the separately edited CPM offset and MC Scale fields.
    from blender_cpmproject_addon.io_scene_cpmproject import export_cpmproject
    output = "/tmp/cpm-batch11b-offset-mcscale-roundtrip.cpmproject"
    result = export_cpmproject.load(bpy.context, filepath=output)
    assert "FINISHED" in result, result
    with zipfile.ZipFile(output) as archive:
        exported = json.loads(archive.read("config.json"))
    exported_child = exported["elements"][0]["children"][0]
    # This export occurs before root scale is applied below.
    assert exported_child["offset"] == {"x": 2.0, "y": 3.0, "z": 4.0}
    assert exported_child["pos"] == {"x": 1.0, "y": 0.0, "z": 0.0}
    assert exported_child["size"] == {"x": 1.0, "y": 1.0, "z": 1.0}
    assert exported_child["mcScale"] == 0.5
    # Per-face UVs are created by the subsequent Apply Root Scale operation.
    assert "faceUV" not in exported_child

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

    # CopyTransform uses the pinned storeID source list and native channel flags.
    child["cpm_copy_transform"] = json.dumps({"futureCopyFlag": "preserve"})
    result = bpy.ops.minecraft.edit_cpm_copy_transform(
        "EXEC_DEFAULT", source_store_id="0",
        rx=True, ry=True, rz=True,
        sx=True, sy=True, sz=True,
        copy_visibility=True, copy_color=False,
        additive=True, multiply=1.25)
    assert "FINISHED" in result, result
    copy_effect = json.loads(child["cpm_copy_transform"])
    assert copy_effect["storeID"] == 0
    assert copy_effect["rx"] and copy_effect["ry"] and copy_effect["rz"]
    assert copy_effect["sx"] and copy_effect["sy"] and copy_effect["sz"]
    assert copy_effect["cv"] and copy_effect["additive"]
    assert copy_effect["multiply"] == 1.25
    assert copy_effect["futureCopyFlag"] == "preserve"
    assert json.loads(child["cpm_source_json"])["copyTransform"] == copy_effect

    # Clearing CopyTransform removes preview drivers and restores base scale.
    result = bpy.ops.minecraft.edit_cpm_copy_transform(
        "EXEC_DEFAULT", source_store_id="CLEAR")
    assert "FINISHED" in result, result
    assert not child["cpm_copy_transform"]
    assert all(abs(float(value) - 1.0) < 1e-5 for value in child.scale)
    assert "copyTransform" not in json.loads(child["cpm_source_json"])

    # Uniform root scale is baked into descendant positions, dimensions and UV overrides.
    for selected in list(bpy.context.selected_objects):
        selected.select_set(False)
    root.select_set(True)
    bpy.context.view_layer.objects.active = root
    root.scale = (2.0, 2.0, 2.0)
    result = bpy.ops.minecraft.apply_cpm_root_scale("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    assert all(abs(float(value) - 1.0) < 1e-5 for value in root.scale)
    assert tuple(round(float(value), 5) for value in child.location) == (6.0, 8.0, -6.0)
    root_scaled_source = json.loads(child["cpm_source_json"])
    assert root_scaled_source["offset"] == {"x": 4.0, "y": 6.0, "z": 8.0}
    assert root_scaled_source["size"] == {"x": 2.0, "y": 2.0, "z": 2.0}
    assert root_scaled_source["mcScale"] == 1.0
    assert "faceUV" in root_scaled_source
    assert list(child["cpm_offset"]) == [4.0, 6.0, 8.0]
    assert abs(float(child["cpm_mc_scale"]) - 1.0) < 1e-5
    assert list(child["cpm_import_location"]) == [4.0, 8.0, -6.0]
    root.scale = (2.0, 1.0, 1.0)
    try:
        result = bpy.ops.minecraft.apply_cpm_root_scale("EXEC_DEFAULT")
        assert "CANCELLED" in result
    except RuntimeError as exc:
        # Blender 5.3 raises when an operator reports ERROR and returns CANCELLED.
        assert "Only uniform CPM root scaling" in str(exc), exc
    assert tuple(float(value) for value in root.scale) == (2.0, 1.0, 1.0)
    root.scale = (1.0, 1.0, 1.0)

    # Explicit CPM mesh/render scale remains valid on a parent with nested children.
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    grandchild = bpy.context.active_object
    grandchild.name = "CPM_Diagnostics_Nested_Cube"
    grandchild.parent = child
    grandchild.location = (0.5, 0.0, 0.0)
    grandchild["cpm_import_id"] = "diagnostics-fixture"
    grandchild["cpm_store_id"] = "8"
    grandchild["cpm_source_json"] = json.dumps({
        "name": "Nested Diagnostic Cube", "storeID": 8,
        "pos": {"x": 0.5, "y": 0, "z": 0},
        "offset": {"x": 0, "y": 0, "z": 0},
        "rotation": {"x": 0, "y": 0, "z": 0},
        "size": {"x": 1, "y": 1, "z": 1},
        "scale": {"x": 1, "y": 1, "z": 1},
        "rscale": {"x": 1, "y": 1, "z": 1},
        "texture": False, "textureSize": 0,
    })
    grandchild["cpm_mesh_scale"] = [1.0, 1.0, 1.0]
    grandchild["cpm_rscale"] = [1.0, 1.0, 1.0]
    grandchild["cpm_import_scale"] = list(grandchild.scale)
    grandchild["cpm_import_location"] = list(grandchild.location)
    grandchild["cpm_import_rotation"] = list(grandchild.rotation_euler)
    from blender_cpmproject_addon.io_scene_cpmproject import export_cpmproject
    grandchild["cpm_mesh_baseline"] = export_cpmproject._cpm_mesh_signature(grandchild.data)

    child["cpm_mesh_scale"] = [1.0, 1.0, 1.0]
    child["cpm_rscale"] = [1.0, 1.0, 1.0]
    child["cpm_import_scale"] = list(child.scale)
    for selected in list(bpy.context.selected_objects):
        selected.select_set(False)
    child.select_set(True)
    bpy.context.view_layer.objects.active = child
    result = bpy.ops.minecraft.edit_cpm_scale_properties(
        "EXEC_DEFAULT", mesh_scale=(2.0, 2.0, 2.0),
        render_scale=(1.0, 1.0, 1.0))
    assert "FINISHED" in result, result
    assert tuple(round(float(value), 5) for value in child.scale) == (2.0, 2.0, 2.0)
    assert list(child["cpm_import_scale"]) == [2.0, 2.0, 2.0]

    # Parent scale is serialized as CPM scale/rscale, not rejected as an arbitrary Blender scale.
    output = "/tmp/cpm-batch11b-nested-scale-roundtrip.cpmproject"
    result = export_cpmproject.load(bpy.context, filepath=output)
    assert "FINISHED" in result, result
    with zipfile.ZipFile(output) as archive:
        nested_export = json.loads(archive.read("config.json"))
    exported_parent = nested_export["elements"][0]["children"][0]
    assert exported_parent["scale"] == {"x": 2.0, "y": 2.0, "z": 2.0}
    assert exported_parent.get("rscale", {"x": 1.0, "y": 1.0, "z": 1.0}) == {"x": 1.0, "y": 1.0, "z": 1.0}
    assert exported_parent["children"][0]["pos"] == {"x": 0.5, "y": 0.0, "z": 0.0}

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
