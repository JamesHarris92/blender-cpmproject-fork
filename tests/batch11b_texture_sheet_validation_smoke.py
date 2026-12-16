"""Blender 5.3 regression for CPM texture-sheet dimensions and custom grids.

Run:
  blender -b --factory-startup --python tests/batch11b_texture_sheet_validation_smoke.py -- /path/to/addon.zip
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
    from blender_cpmproject_addon.io_scene_cpmproject import texture_sheet_tools
    scene = bpy.context.scene

    skin = bpy.data.images.new("CPM_Test_Skin", width=128, height=128, alpha=True)
    cape = bpy.data.images.new("CPM_Test_Cape", width=128, height=64, alpha=True)
    icon = bpy.data.images.new("CPM_Test_ListIcon", width=16, height=16, alpha=True)
    elytra = bpy.data.images.new("CPM_Test_Elytra", width=64, height=32, alpha=True)
    scene["cpmproject_skin_image"] = skin.name
    scene["cpm_texture_images"] = json.dumps({
        "cape": cape.name,
        "list_icon": icon.name,
        "elytra": elytra.name,
    })
    scene["cpm_texture_settings"] = json.dumps({
        "skin": {"customGridSize": True},
        "cape": {"customGridSize": False},
        "list_icon": {"customGridSize": False},
        "elytra": {"customGridSize": False},
    })
    config = {
        "skinSize": {"x": 64, "y": 64},
        "capeSize": {"x": 64, "y": 32},
        "list_iconSize": {"x": 8, "y": 8},
        "elytraSize": {"x": 64, "y": 32},
        "textures": {},
    }
    messages = texture_sheet_tools.validate_and_update_config(scene, config)
    assert config["skinSize"] == {"x": 64, "y": 64}
    assert config["capeSize"] == {"x": 128, "y": 64}
    assert config["list_iconSize"] == {"x": 16, "y": 16}
    assert config["elytraSize"] == {"x": 64, "y": 32}
    assert any("custom UV grid" in message for message in messages)

    # Native UV-grid dialog/operator edits logical dimensions and custom-grid state.
    source_name = "CPM_Texture_Grid_Test"
    source_text = bpy.data.texts.new(source_name)
    source_text.write(json.dumps(config))
    scene["cpmproject_source_text"] = source_name
    result = bpy.ops.minecraft.edit_cpm_texture_grid(
        "EXEC_DEFAULT", sheet="cape", grid_x=64, grid_y=32, custom_grid=True)
    assert "FINISHED" in result, result
    edited_config = json.loads(source_text.as_string())
    assert edited_config["capeSize"] == {"x": 64, "y": 32}
    edited_settings = json.loads(scene["cpm_texture_settings"])
    assert edited_settings["cape"]["customGridSize"] is True

    # Aspect mismatch is rejected without changing the image or grid.
    scene["cpm_texture_settings"] = json.dumps({
        "skin": {"customGridSize": True},
        "cape": {"customGridSize": True},
    })
    config["capeSize"] = {"x": 64, "y": 64}
    try:
        texture_sheet_tools.validate_and_update_config(scene, config)
        raise AssertionError("Mismatched custom-grid aspect ratio was accepted")
    except ValueError as exc:
        assert "aspect ratio" in str(exc)
    assert tuple(cape.size) == (128, 64)
    assert config["capeSize"] == {"x": 64, "y": 64}

    # The 8192-pixel per-dimension CPM limit is enforced without resizing.
    oversized = bpy.data.images.new("CPM_Test_Oversized", width=8193, height=1, alpha=True)
    scene["cpm_texture_images"] = json.dumps({"cape": oversized.name})
    scene["cpm_texture_settings"] = json.dumps({"cape": {"customGridSize": False}})
    try:
        texture_sheet_tools.validate_and_update_config(scene, config)
        raise AssertionError("Texture larger than 8192px was accepted")
    except ValueError as exc:
        assert "8192" in str(exc)
    assert tuple(oversized.size) == (8193, 1)

    # Pixel-space UV offset maps U right and CPM V down in Blender's UV space.
    mesh = bpy.data.meshes.new("CPM_UV_Offset_Test_Mesh")
    mesh.from_pydata(
        [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)],
        [], [(0, 1, 2, 3)])
    mesh.update()
    uv_layer = mesh.uv_layers.new(name="CPM UV")
    for loop in uv_layer.data:
        loop.uv = (0.25, 0.5)
    obj = bpy.data.objects.new("CPM_UV_Offset_Test", mesh)
    scene.collection.objects.link(obj)
    obj["cpm_import_id"] = "uv-offset-test"
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    scene["cpm_skin_size"] = [64, 64]
    result = bpy.ops.minecraft.offset_cpm_element_uv(
        "EXEC_DEFAULT", delta_u=2, delta_v=3)
    assert "FINISHED" in result, result
    assert abs(uv_layer.data[0].uv.x - (0.25 + 2 / 64)) < 1e-6
    assert abs(uv_layer.data[0].uv.y - (0.5 - 3 / 64)) < 1e-6
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(mesh)

    # Box UV editor writes native CPM U/V/mirror fields and refreshes the baseline.
    bpy.ops.mesh.primitive_cube_add()
    box_obj = bpy.context.active_object
    box_obj.name = "CPM_Box_UV_Test"
    box_obj["cpm_import_id"] = "box-uv-test"
    box_obj["cpm_source_json"] = json.dumps({
        "u": 0, "v": 0, "mirror": False, "singleTex": False,
        "size": {"x": 1, "y": 2, "z": 3},
        "mcScale": 0,
    })
    box_before = [tuple(loop.uv) for loop in box_obj.data.uv_layers.active.data]
    result = bpy.ops.minecraft.edit_cpm_box_uv(
        "EXEC_DEFAULT", u=12, v=8, mirror=True)
    assert "FINISHED" in result, result
    box_source = json.loads(box_obj["cpm_source_json"])
    assert box_source["u"] == 12 and box_source["v"] == 8 and box_source["mirror"]
    assert box_obj["cpm_mirror"] is True
    assert box_obj["cpm_uv_baseline"]
    box_after = [tuple(loop.uv) for loop in box_obj.data.uv_layers.active.data]
    assert box_before != box_after

    # Per-face UV data is protected unless the user explicitly replaces it.
    box_source["faceUV"] = {"north": {"sx": 0, "sy": 0, "ex": 1, "ey": 1, "rot": 0}}
    box_obj["cpm_source_json"] = json.dumps(box_source)
    try:
        result = bpy.ops.minecraft.edit_cpm_box_uv(
            "EXEC_DEFAULT", u=4, v=5, mirror=False)
        assert "CANCELLED" in result
    except RuntimeError as exc:
        # Blender 5.3 raises when an operator reports ERROR and returns CANCELLED.
        assert "per-face UV overrides" in str(exc), exc
    result = bpy.ops.minecraft.edit_cpm_box_uv(
        "EXEC_DEFAULT", u=4, v=5, mirror=False, replace_face_uv=True)
    assert "FINISHED" in result, result
    assert "faceUV" not in json.loads(box_obj["cpm_source_json"])

    # Per-face UV editor preserves all other face rectangles, rotation and Auto UV.
    scene.cpm_face_uv_direction = "north"
    result = bpy.ops.minecraft.edit_cpm_face_uv(
        "EXEC_DEFAULT", action="EDIT",
        start_u=8, start_v=9, end_u=12, end_v=14,
        rotation="90", auto_uv=False)
    assert "FINISHED" in result, result
    face_source = json.loads(box_obj["cpm_source_json"])
    assert len(face_source["faceUV"]) == 6
    assert face_source["faceUV"]["north"]["sx"] == 8
    assert face_source["faceUV"]["north"]["rot"] == "90"
    assert face_source["faceUV"]["north"]["autoUV"] is False

    result = bpy.ops.minecraft.edit_cpm_face_uv("EXEC_DEFAULT", action="DELETE")
    assert "FINISHED" in result, result
    face_source = json.loads(box_obj["cpm_source_json"])
    assert "north" not in face_source["faceUV"]
    assert box_obj.data.polygons[3].hide

    scene.cpm_face_uv_direction = "south"
    result = bpy.ops.minecraft.edit_cpm_face_uv("EXEC_DEFAULT", action="COPY_ALL")
    assert "FINISHED" in result, result
    face_source = json.loads(box_obj["cpm_source_json"])
    assert set(face_source["faceUV"]) == {"west", "south", "east", "north", "down", "up"}
    assert all(face_source["faceUV"][direction] == face_source["faceUV"]["south"]
               for direction in ("west", "east", "north", "down", "up"))

    scene.cpm_face_uv_direction = "north"
    result = bpy.ops.minecraft.edit_cpm_face_uv(
        "EXEC_DEFAULT", action="EDIT",
        start_u=4, start_v=6, end_u=0, end_v=0,
        rotation="0", auto_uv=True)
    assert "FINISHED" in result, result
    face_source = json.loads(box_obj["cpm_source_json"])
    assert face_source["faceUV"]["north"]["ex"] == 5
    assert face_source["faceUV"]["north"]["ey"] == 8
    assert face_source["faceUV"]["north"]["autoUV"] is True

    box_mesh = box_obj.data
    bpy.data.objects.remove(box_obj, do_unlink=True)
    bpy.data.meshes.remove(box_mesh)

    # Export validation rejects bad sheets before a destination is replaced.
    scene["cpm_texture_images"] = json.dumps({"cape": cape.name})
    scene["cpm_texture_settings"] = json.dumps({"cape": {"customGridSize": True}})
    config["capeSize"] = {"x": 64, "y": 64}
    try:
        texture_sheet_tools.validate_and_update_config(scene, config)
        raise AssertionError("Invalid custom grid was accepted")
    except ValueError:
        pass

    print("BATCH11B_TEXTURE_SHEET_VALIDATION_PASS")
finally:
    bpy.ops.preferences.addon_disable(module="blender_cpmproject_addon")
