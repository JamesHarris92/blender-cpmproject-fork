"""Blender 5.3 smoke test for CPM non-destructive material baking.

Run:
  blender -b --factory-startup --python tests/batch11b_material_bake_smoke.py -- /path/to/addon.zip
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

scene = bpy.context.scene
scene["cpm_import_id"] = "material-bake-fixture"
scene["cpm_skin_size"] = [64, 64]
scene["cpm_texture_settings"] = "{}"
scene["cpmproject_skin_image"] = ""
scene["cpm_skin_pixel_hash"] = ""

bpy.ops.mesh.primitive_cube_add(size=1.0)
obj = bpy.context.active_object
obj.name = "CPM_Bake_Test_Cube"
obj["cpm_import_id"] = "material-bake-fixture"
obj["cpm_store_id"] = "1"
obj["cpm_source_json"] = json.dumps({
    "name": "Bake Test Cube",
    "storeID": 1,
    "pos": {"x": 0, "y": 0, "z": 0},
    "offset": {"x": 0, "y": 0, "z": 0},
    "rotation": {"x": 0, "y": 0, "z": 0},
    "size": {"x": 1, "y": 1, "z": 1},
    "texture": True,
    "textureSize": 1,
    "singleTex": False,
    "recolor": False,
    "glow": False,
    "color": "ffffff",
    "u": 0,
    "v": 0,
})
obj["cpm_texture"] = True
obj["cpm_texture_size"] = 1
obj["cpm_single_tex"] = False
obj["cpm_recolor"] = False
obj["cpm_glow"] = False
obj["cpm_color"] = "ffffff"

source_image = bpy.data.images.new("CPM_Bake_Source", width=4, height=4, alpha=True)
source_pixels = []
alpha_values = (0.25, 0.5, 0.75, 1.0)
for y in range(4):
    for x in range(4):
        alpha = alpha_values[(x + y) % len(alpha_values)]
        source_pixels.extend((x / 3.0, y / 3.0, 0.4, alpha))
source_image.pixels[:] = source_pixels

source_material = bpy.data.materials.new("CPM_Bake_Source_Material")
source_material.use_nodes = True
nodes = source_material.node_tree.nodes
principled = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
image_node = nodes.new("ShaderNodeTexImage")
image_node.image = source_image
source_material.node_tree.links.new(image_node.outputs["Color"], principled.inputs["Base Color"])
source_material.node_tree.links.new(image_node.outputs["Alpha"], principled.inputs["Alpha"])
obj.data.materials.append(source_material)
obj["cpm_base_material"] = source_material.name

# Animated skin sheets must be rejected without modifying the project.
scene["cpm_texture_settings"] = json.dumps({
    "skin": {"anim": [{"frameTime": 100, "frameCount": 2}]}
})
try:
    result = bpy.ops.minecraft.bake_cpm_materials_to_skin("EXEC_DEFAULT")
    assert "CANCELLED" in result, result
except RuntimeError as exc:
    # Blender raises RuntimeError when an operator reports an ERROR and returns CANCELLED.
    assert "Animated skin sheets must be baked separately" in str(exc), exc
assert obj.data.materials[0] == source_material
assert not scene.get("cpmproject_skin_image", "")

# Bake color and alpha into a new skin image.
scene["cpm_texture_settings"] = "{}"
original_engine = scene.render.engine
result = bpy.ops.minecraft.bake_cpm_materials_to_skin("EXEC_DEFAULT")
assert "FINISHED" in result, result
assert scene.render.engine == original_engine

baked_name = scene.get("cpmproject_skin_image", "")
assert baked_name and baked_name != source_image.name
baked_image = bpy.data.images.get(baked_name)
assert baked_image is not None
assert tuple(int(value) for value in baked_image.size) == (64, 64)

baked_source = json.loads(obj["cpm_source_json"])
assert baked_source["texture"] is True
assert baked_source["textureSize"] == 1
assert baked_source["singleTex"] is False
assert baked_source["recolor"] is False
assert baked_source["color"] == "ffffff"
assert "faceUV" in baked_source
assert obj["cpm_base_material"] in bpy.data.materials
assert source_material.name in bpy.data.materials  # Original remains as a backup.

base_material = bpy.data.materials[obj["cpm_base_material"]]
assert any(node.type == "TEX_IMAGE" and node.image == baked_image
           for node in base_material.node_tree.nodes)
alpha = list(baked_image.pixels[3::4])
assert max(alpha) > 0.9
assert any(0.05 < value < 0.95 for value in alpha), "Baked alpha channel did not retain partial transparency"

print("BATCH11B_MATERIAL_BAKE_PASS")
bpy.ops.preferences.addon_disable(module="blender_cpmproject_addon")
