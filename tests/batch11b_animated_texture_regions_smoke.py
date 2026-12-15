"""Blender 5.3 tests for native CPM animated-texture region authoring.

Run:
  blender -b --factory-startup --python tests/batch11b_animated_texture_regions_smoke.py -- /path/to/addon.zip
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


fixture = "/tmp/cpm-batch11b-animated-texture-fixture.cpmproject"
output = "/tmp/cpm-batch11b-animated-texture-roundtrip.cpmproject"
config = {
    "version": 1,
    "skinSize": {"x": 64, "y": 64},
    "capeSize": {"x": 64, "y": 32},
    "skinType": "default",
    "elements": [
        {"id": root, "show": True, "pos": {"x": 0, "y": 0, "z": 0},
         "rotation": {"x": 0, "y": 0, "z": 0}}
        for root in ("head", "body", "left_arm", "right_arm", "left_leg", "right_leg")
    ],
    "textures": {
        "skin": {
            "customGridSize": False,
            "futureSheetFlag": "keep-skin",
            "anim": [{
                "frameTime": 100, "frameCount": 2,
                "start": {"x": 0, "y": 0, "futureCoordFlag": "keep"},
                "size": {"x": 2, "y": 2},
                "from": {"x": 4, "y": 0},
                "anX": True, "interpolate": False,
                "futureRegionFlag": {"keep": True},
            }],
        },
        "cape": {
            "customGridSize": False,
            "anim": [{
                "frameTime": 125, "frameCount": 2,
                "start": {"x": 0, "y": 0},
                "size": {"x": 2, "y": 2},
                "from": {"x": 4, "y": 0},
                "anX": True, "interpolate": True,
            }],
        },
    },
}
with zipfile.ZipFile(fixture, "w", zipfile.ZIP_DEFLATED) as archive:
    archive.writestr("config.json", json.dumps(config))
    archive.writestr("skin.png", png(64, 64, (255, 255, 255, 255)))
    archive.writestr("cape.png", png(64, 32, (200, 200, 200, 255)))

assert "FINISHED" in bpy.ops.preferences.addon_install(filepath=addon_zip, overwrite=True)
assert "FINISHED" in bpy.ops.preferences.addon_enable(module="blender_cpmproject_addon")
try:
    from blender_cpmproject_addon.io_scene_cpmproject import (
        project_lifecycle, texture_animation_tools,
    )
    scene = bpy.context.scene
    result = bpy.ops.minecraft.import_cpmproject(
        "EXEC_DEFAULT", filepath=fixture, import_uvs=True, import_textures=True)
    assert "FINISHED" in result, result
    regions = scene.cpm_texture_animations
    assert len(regions) == 2, len(regions)
    skin_region = next(item for item in regions if item.sheet == "skin")
    cape_region = next(item for item in regions if item.sheet == "cape")
    assert skin_region.frame_time == 100 and skin_region.frame_count == 2
    assert cape_region.frame_time == 125 and cape_region.interpolate
    assert texture_animation_tools._validate_region(scene, skin_region) == ""
    assert texture_animation_tools._validate_region(scene, cape_region) == ""

    scene.cpm_texture_anim_sheet = "skin"
    result = bpy.ops.minecraft.add_cpm_animated_texture_region("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    new_index = scene.cpm_texture_anim_index
    new_region = regions[new_index]
    new_region.start_x = 10
    new_region.start_y = 10
    new_region.size_x = 2
    new_region.size_y = 2
    new_region.from_x = 20
    new_region.from_y = 20
    new_region.frame_time = 50
    new_region.frame_count = 3
    new_region.horizontal = True
    new_region.interpolate = True
    assert texture_animation_tools._validate_region(scene, new_region) == ""
    new_region.start_x = 63
    assert "extends beyond" in texture_animation_tools._validate_region(scene, new_region)
    new_region.start_x = 10
    new_region.from_x = 10
    new_region.from_y = 10
    assert "overlaps" in texture_animation_tools._validate_region(scene, new_region)
    new_region.from_x = 20
    new_region.from_y = 20

    result = bpy.ops.minecraft.move_cpm_animated_texture_region(
        "EXEC_DEFAULT", direction="UP")
    assert "FINISHED" in result, result
    assert project_lifecycle.project_is_dirty(bpy.context)

    texture_animation_tools.sync_to_scene(scene)
    settings = json.loads(scene["cpm_texture_settings"])
    assert settings["skin"]["futureSheetFlag"] == "keep-skin"
    assert settings["skin"]["anim"][0]["futureRegionFlag"] == {"keep": True}
    assert settings["skin"]["anim"][0]["start"]["futureCoordFlag"] == "keep"
    assert len(settings["skin"]["anim"]) == 2
    assert settings["cape"]["anim"][0]["frameTime"] == 125

    previews = json.loads(scene.get("cpm_texture_animation_previews", "[]"))
    assert {item["sheet"] for item in previews} == {"skin", "cape"}
    result = bpy.ops.minecraft.toggle_cpm_texture_animation_preview("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    assert scene.cpm_texture_animation_preview
    result = bpy.ops.minecraft.toggle_cpm_texture_animation_preview("EXEC_DEFAULT")
    assert "FINISHED" in result, result
    assert not scene.cpm_texture_animation_preview

    result = bpy.ops.minecraft.export_cpmproject("EXEC_DEFAULT", filepath=output)
    assert "FINISHED" in result, result
    assert not project_lifecycle.project_is_dirty(bpy.context)
    with zipfile.ZipFile(output) as archive:
        exported = json.loads(archive.read("config.json"))
    assert len(exported["textures"]["skin"]["anim"]) == 2
    assert exported["textures"]["skin"]["futureSheetFlag"] == "keep-skin"
    assert exported["textures"]["skin"]["anim"][0]["futureRegionFlag"] == {"keep": True}
    assert exported["textures"]["skin"]["anim"][0]["start"]["futureCoordFlag"] == "keep"
    assert exported["textures"]["cape"]["anim"][0]["frameTime"] == 125

    result = bpy.ops.minecraft.import_cpmproject(
        "EXEC_DEFAULT", filepath=output, import_uvs=True, import_textures=True)
    assert "FINISHED" in result, result
    assert len(scene.cpm_texture_animations) == 3
    print("BATCH11B_ANIMATED_TEXTURE_AUTHORING_PASS")
finally:
    bpy.ops.preferences.addon_disable(module="blender_cpmproject_addon")
