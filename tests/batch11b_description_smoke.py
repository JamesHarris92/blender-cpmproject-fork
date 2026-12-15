"""Blender 5.3 regression test for CPM description and icon authoring.

Run from the repository root:
  blender -b --factory-startup --python tests/batch11b_description_smoke.py -- /path/to/addon.zip
"""
import json
import os
import struct
import sys
import zipfile
import zlib
import binascii
import bpy

if "--" not in sys.argv or len(sys.argv) <= sys.argv.index("--") + 1:
    raise SystemExit("Pass the installable CPM add-on ZIP after --")
addon_zip = os.path.abspath(sys.argv[sys.argv.index("--") + 1])


def png(width, height, color):
    row = b"\x00" + bytes(color) * width
    raw = row * height
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", binascii.crc32(kind + data) & 0xffffffff))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


fixture = "/tmp/cpm-batch11b-description-fixture.cpmproject"
icon_path = "/tmp/cpm-batch11b-replacement-icon.png"
invalid_icon_path = "/tmp/cpm-batch11b-invalid-icon.png"
output = "/tmp/cpm-batch11b-description-roundtrip.cpmproject"
output_no_icon = "/tmp/cpm-batch11b-description-no-icon.cpmproject"
config = {
    "version": 1,
    "skinSize": {"x": 64, "y": 64},
    "skinType": "default",
    "elements": [
        {"id": root, "show": True, "pos": {"x": 0, "y": 0, "z": 0},
         "rotation": {"x": 0, "y": 0, "z": 0}}
        for root in ("head", "body", "left_arm", "right_arm", "left_leg", "right_leg")
    ],
}
description = {
    "name": "Original Name",
    "desc": "Original description",
    "cam": {
        "zoom": 1.5,
        "look": {"x": 1, "y": 2, "z": 3},
        "pos": {"x": 4, "y": 5, "z": 6},
        "copyProt": "normal",
    },
    "unknownFutureField": {"keep": True},
}
with zipfile.ZipFile(fixture, "w", zipfile.ZIP_DEFLATED) as archive:
    archive.writestr("config.json", json.dumps(config))
    archive.writestr("skin.png", png(64, 64, (255, 255, 255, 255)))
    archive.writestr("description.json", json.dumps(description))
    archive.writestr("desc_icon.png", png(256, 256, (255, 0, 0, 255)))
with open(icon_path, "wb") as stream:
    stream.write(png(256, 256, (0, 0, 255, 255)))
with open(invalid_icon_path, "wb") as stream:
    stream.write(png(128, 128, (0, 0, 255, 255)))

assert "FINISHED" in bpy.ops.preferences.addon_install(filepath=addon_zip, overwrite=True)
assert "FINISHED" in bpy.ops.preferences.addon_enable(module="blender_cpmproject_addon")
try:
    scene = bpy.context.scene
    result = bpy.ops.minecraft.import_cpmproject(
        "EXEC_DEFAULT", filepath=fixture, import_uvs=True, import_textures=True)
    assert "FINISHED" in result, result
    assert scene.cpm_description_name_ui == "Original Name"
    assert scene.cpm_description_copy_protection_ui == "normal"
    assert tuple(scene.cpm_description_camera_look_ui) == (1.0, 2.0, 3.0)

    scene.cpm_description_name_ui = "Edited CPM Name"
    scene.cpm_description_text_ui = "A longer edited description"
    scene.cpm_description_copy_protection_ui = "uuid_lock"
    scene.cpm_description_camera_zoom_ui = 3.25
    scene.cpm_description_camera_look_ui = (7.0, 8.0, 9.0)
    scene.cpm_description_camera_pos_ui = (10.0, 11.0, 12.0)
    from blender_cpmproject_addon.io_scene_cpmproject import description_tools
    synced_text = description_tools._sync_description_document(scene)
    synced_doc = json.loads(synced_text.as_string())
    assert synced_doc["name"] == "Edited CPM Name"
    assert synced_doc["cam"]["copyProt"] == "uuid_lock"
    assert synced_doc["unknownFutureField"] == {"keep": True}

    old_icon_name = str(scene.get("cpm_desc_icon_image", "") or "")
    result = bpy.ops.minecraft.import_cpm_description_icon(
        "EXEC_DEFAULT", filepath=icon_path)
    assert "FINISHED" in result, result
    icon_name = scene["cpm_desc_icon_image"]
    assert old_icon_name != icon_name
    assert bpy.data.images.get(old_icon_name) is None
    icon_image = bpy.data.images[icon_name]
    assert tuple(icon_image.size) == (256, 256)
    icon_path_before = icon_image.filepath_raw
    icon_format_before = icon_image.file_format
    icon_image.pixels[0:4] = (0.0, 1.0, 0.0, 1.0)
    skin_image = bpy.data.images[str(scene["cpmproject_skin_image"])]
    skin_path_before = skin_image.filepath_raw
    skin_format_before = skin_image.file_format
    skin_image.pixels[0:4] = (0.75, 0.25, 0.5, 1.0)

    try:
        result = bpy.ops.minecraft.import_cpm_description_icon(
            "EXEC_DEFAULT", filepath=invalid_icon_path)
    except RuntimeError:
        result = {"CANCELLED"}
    assert "CANCELLED" in result, result
    assert scene["cpm_desc_icon_image"] == icon_name

    result = bpy.ops.minecraft.export_cpmproject("EXEC_DEFAULT", filepath=output)
    assert "FINISHED" in result, result
    with zipfile.ZipFile(output) as archive:
        exported_description = json.loads(archive.read("description.json"))
        assert exported_description["name"] == "Edited CPM Name"
        assert exported_description["desc"] == "A longer edited description"
        assert exported_description["cam"]["copyProt"] == "uuid_lock"
        assert exported_description["cam"]["zoom"] == 3.25
        assert exported_description["cam"]["look"] == {"x": 7.0, "y": 8.0, "z": 9.0}
        assert exported_description["cam"]["pos"] == {"x": 10.0, "y": 11.0, "z": 12.0}
        assert exported_description["unknownFutureField"] == {"keep": True}
        assert "desc_icon.png" in archive.namelist()
        assert icon_image.filepath_raw == icon_path_before
        assert icon_image.file_format == icon_format_before
        assert skin_image.filepath_raw == skin_path_before
        assert skin_image.file_format == skin_format_before
        icon_bytes = archive.read("desc_icon.png")
        assert struct.unpack(">II", icon_bytes[16:24]) == (256, 256)

    result = bpy.ops.minecraft.remove_cpm_description_icon("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    result = bpy.ops.minecraft.export_cpmproject(
        "EXEC_DEFAULT", filepath=output_no_icon)
    assert "FINISHED" in result, result
    with zipfile.ZipFile(output_no_icon) as archive:
        assert "desc_icon.png" not in archive.namelist()
        exported_description = json.loads(archive.read("description.json"))
        assert exported_description["name"] == "Edited CPM Name"
    print("BATCH11B_DESCRIPTION_ICON_PASS")
finally:
    bpy.ops.preferences.addon_disable(module="blender_cpmproject_addon")
