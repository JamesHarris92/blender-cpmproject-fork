"""Smoke test for arbitrary OBJ polygon and UV export in Blender 5.3."""
import os
import sys
import bpy

if "--" not in sys.argv or len(sys.argv) <= sys.argv.index("--") + 1:
    raise SystemExit("Pass the installable add-on ZIP after --")
addon_zip = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
assert "FINISHED" in bpy.ops.preferences.addon_install(filepath=addon_zip, overwrite=True)
assert "FINISHED" in bpy.ops.preferences.addon_enable(module="blender_cpmproject_addon")

# A subdivided-cube-like test mesh with a five-sided face and UVs on every loop.
verts = [
    (-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
    (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1),
    (0, 0, 1.8),
]
faces = [
    (0, 3, 2, 1), (0, 1, 5, 4), (1, 2, 6, 5),
    (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 8, 7, 6),
]
mesh = bpy.data.meshes.new("CustomSphereTestMesh")
mesh.from_pydata(verts, [], faces)
mesh.update()
uv = mesh.uv_layers.new(name="TestUV")
for loop in mesh.loops:
    uv.data[loop.index].uv = ((loop.vertex_index % 3) / 2.0,
                              (loop.vertex_index // 3) / 2.0)
obj = bpy.data.objects.new("Custom Sphere Test", mesh)
bpy.context.scene.collection.objects.link(obj)
bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True)
bpy.context.view_layer.objects.active = obj

out_path = "/tmp/cpm-custom-mesh-export-test.obj"
result = bpy.ops.export_scene.cpm_custom_mesh_obj(
    "EXEC_DEFAULT", filepath=out_path, selected_only=True,
    apply_modifiers=True, apply_transforms=True)
assert "FINISHED" in result, result
with open(out_path, "r", encoding="utf-8") as stream:
    lines = stream.read().splitlines()
vertex_lines = [line for line in lines if line.startswith("v ")]
uv_lines = [line for line in lines if line.startswith("vt ")]
face_lines = [line for line in lines if line.startswith("f ")]
assert len(vertex_lines) == 9, len(vertex_lines)
assert len(uv_lines) == len(mesh.loops), (len(uv_lines), len(mesh.loops))
assert len(face_lines) == 6, len(face_lines)
assert max(len(line.split()) - 1 for line in face_lines) == 5
assert all("/" in ref for line in face_lines for ref in line.split()[1:])
print("CUSTOM_MESH_OBJ_EXPORT_PASS vertices={} uv={} faces={} max_face_vertices={}".format(
    len(vertex_lines), len(uv_lines), len(face_lines),
    max(len(line.split()) - 1 for line in face_lines)))
