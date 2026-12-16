"""Targeted regressions from the full CPM add-on audit report."""
import json, os, sys, tempfile, bpy

if "--" not in sys.argv or len(sys.argv) <= sys.argv.index("--") + 1:
    raise SystemExit("Pass the installable add-on ZIP after --")
addon_zip = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
assert "FINISHED" in bpy.ops.preferences.addon_install(filepath=addon_zip, overwrite=True)
assert "FINISHED" in bpy.ops.preferences.addon_enable(module="blender_cpmproject_addon")

try:
    from blender_cpmproject_addon.io_scene_cpmproject import import_cpmproject, texture_bake

    # CPM root show=false hides the vanilla root, not custom child geometry.
    scene = bpy.context.scene
    import_id = "visibility-regression"
    scene["cpm_import_id"] = import_id
    root_mesh = bpy.data.meshes.new("VisibilityRootMesh")
    root = bpy.data.objects.new("VisibilityRoot", root_mesh)
    scene.collection.objects.link(root)
    child_mesh = bpy.data.meshes.new("VisibilityChildMesh")
    child = bpy.data.objects.new("VisibilityChild", child_mesh)
    scene.collection.objects.link(child)
    child.parent = root
    for obj in (root, child):
        obj["cpm_import_id"] = import_id
    root["cpm_root_id"] = "head"
    root["cpm_anim_visible"] = False
    child["cpm_anim_visible"] = True
    import_cpmproject.apply_cpm_visibility_copy_frame(scene)
    assert root.hide_viewport and root.hide_render
    assert not child.hide_viewport and not child.hide_render

    # An untouched imported faceUV layout is retained even if its UV corners
    # do not satisfy the stricter heuristic used for edited Blender UV layouts.
    bpy.ops.mesh.primitive_cube_add()
    uv_obj = bpy.context.object
    uv_obj.data.uv_layers.new(name="CPMUV")
    uv_data = uv_obj.data.uv_layers.active.data
    coords = [(0.1, 0.1), (0.3, 0.12), (0.28, 0.35), (0.12, 0.3)]
    for face in uv_obj.data.polygons:
        for corner in range(4):
            uv_data[face.loop_start + corner].uv = coords[corner]
    baseline = [[round(float(v), 8) for v in loop.uv] for loop in uv_data]
    uv_obj["cpm_uv_baseline"] = json.dumps(baseline, separators=(",", ":"))
    face_uv = {"up": {"sx": 1, "sy": 2, "ex": 5, "ey": 6, "rot": "0"}}
    merged = texture_bake._merge_face_uv({"faceUV": face_uv}, uv_obj, (64, 64))
    assert merged == face_uv
    assert texture_bake._merge_face_uv({}, uv_obj, (64, 64)) is None

    # Force a failure after the bake images are allocated. Cleanup must not
    # dereference an Image RNA wrapper after removing that datablock.
    scene["cpm_import_id"] = "bake-cleanup-regression"
    uv_obj["cpm_import_id"] = "bake-cleanup-regression"
    uv_obj["cpm_source_json"] = json.dumps({"size": {"x": 1, "y": 1, "z": 1}})
    uv_obj.modifiers.new("Force bake preflight failure", "BEVEL")
    try:
        result = bpy.ops.minecraft.bake_cpm_materials_to_skin("EXEC_DEFAULT")
        assert "CANCELLED" in result, result
    except RuntimeError as exc:
        # Blender surfaces an operator's reported ERROR as RuntimeError in
        # background mode; it must be the intended preflight failure, not a
        # stale Image RNA wrapper raised by the cleanup path.
        assert "enabled modifiers" in str(exc), str(exc)
    assert bpy.data.images.get("CPM_Bake_Alpha_Temp") is None
    assert bpy.data.images.get("CPM_Baked_Skin") is None
    assert "StructRNA" not in str(result)

    # With the modifier removed, the same untouched non-rectangular imported
    # UVs are valid bake input and must not be rewritten as an empty faceUV map.
    uv_obj.modifiers.clear()
    assert "FINISHED" in bpy.ops.minecraft.bake_cpm_materials_to_skin("EXEC_DEFAULT")
    baked_source = json.loads(uv_obj["cpm_source_json"])
    assert "faceUV" not in baked_source

    # Root hide_viewport state must export as CPM root show=false.
    assert "FINISHED" in bpy.ops.minecraft.new_cpmproject(skin_type="default")
    from blender_cpmproject_addon.io_scene_cpmproject import import_cpmproject as importer
    importer.remove_cpm_visibility_copy_handler()
    root = next(o for o in bpy.context.scene.objects if "cpm_root_index" in o and o.get("cpm_root_index") == 0)
    root.hide_viewport = True
    export_path = os.path.join(tempfile.gettempdir(), "cpm-root-hide-viewport-regression.cpmproject")
    assert "FINISHED" in bpy.ops.minecraft.export_cpmproject(filepath=export_path)
    import zipfile
    with zipfile.ZipFile(export_path) as archive:
        config = json.loads(archive.read("config.json"))
    assert config["elements"][0]["show"] is False

    # Empty destinations are reported cleanly (background Blender raises
    # RuntimeError for an operator that calls report({'ERROR'}, ...)).
    try:
        result = bpy.ops.minecraft.export_cpmproject(filepath="")
        assert "CANCELLED" in result, result
    except RuntimeError as exc:
        assert "Choose a destination file" in str(exc), str(exc)
    print("CPM_FULL_BUILD_REGRESSIONS_PASS root_visibility=bake_cleanup=untouched_uv=root_export=empty_path")
finally:
    bpy.ops.preferences.addon_disable(module="blender_cpmproject_addon")
