"""Blender 5.3 smoke test for the six remaining CPM parity items."""
import json, os, sys, tempfile, bpy
if "--" not in sys.argv or len(sys.argv)<=sys.argv.index("--")+1:
    raise SystemExit("Pass the installable add-on ZIP after --")
addon_zip=os.path.abspath(sys.argv[sys.argv.index("--")+1])
assert "FINISHED" in bpy.ops.preferences.addon_install(filepath=addon_zip,overwrite=True)
assert "FINISHED" in bpy.ops.preferences.addon_enable(module="blender_cpmproject_addon")
try:
    from blender_cpmproject_addon.io_scene_cpmproject import template_tools, texture_sheet_tools
    scene=bpy.context.scene
    assert "FINISHED" in bpy.ops.minecraft.new_cpmproject(skin_type="default")
    root_ids=("cape","elytra_left","elytra_right","armor_helmet","armor_body","armor_left_arm","armor_right_arm",
              "armor_leggings_body","armor_left_leg","armor_right_leg","armor_left_foot","armor_right_foot")
    for rid in root_ids:
        assert "FINISHED" in bpy.ops.minecraft.add_cpm_root_group(root_type=rid),rid
    iid=str(scene["cpm_import_id"])
    roots=[o for o in scene.objects if o.get("cpm_import_id")==iid and "cpm_root_index" in o]
    assert len(roots)==18 and len({int(o["cpm_root_index"]) for o in roots})==18
    cfg=json.loads(bpy.data.texts[scene["cpmproject_source_text"]].as_string())
    assert [e["id"] for e in cfg["elements"][-12:]]==list(root_ids)
    sheets={o.get("cpm_root_id"):o.get("cpm_root_texture_sheet") for o in roots if o.get("cpm_root_texture_sheet")}
    assert sheets["cape"]=="cape" and sheets["elytra_left"]=="elytra"
    assert sheets["armor_left_leg"]=="armor2" and sheets["armor_helmet"]=="armor1"
    assert "FINISHED" in bpy.ops.minecraft.add_cpm_item_hold_positions()
    assert "FINISHED" in bpy.ops.minecraft.add_cpm_parrots()
    slots=[o.get("cpm_item_renderer") for o in scene.objects if o.get("cpm_item_renderer")]
    assert set(slots)=={"left_hand","right_hand","head","left_shoulder","right_shoulder"}
    bpy.ops.minecraft.add_cpm_item_hold_positions(); bpy.ops.minecraft.add_cpm_parrots()
    assert len([o for o in scene.objects if o.get("cpm_item_renderer")])==5
    head=next(o for o in roots if o.get("cpm_root_id")=="head")
    for o in bpy.context.selected_objects: o.select_set(False)
    head.select_set(True); bpy.context.view_layer.objects.active=head
    assert "FINISHED" in bpy.ops.minecraft.convert_cpm_model_to_custom()
    assert head.hide_get() and any(c.get("cpm_model_converted_custom") for c in head.children)
    head.hide_set(False)
    assert "FINISHED" in bpy.ops.minecraft.add_cpm_cube_element(name="Parity Cube",size_x=2,size_y=3,size_z=1)
    cube=bpy.context.view_layer.objects.active
    assert cube and cube.get("cpm_source_json")
    assert texture_sheet_tools._sheet_images(scene).get("skin") is not None
    assert "FINISHED" in bpy.ops.minecraft.fill_cpm_uv_guide()
    uv=os.path.join(tempfile.gettempdir(),"cpm-parity-uv.png")
    assert "FINISHED" in bpy.ops.minecraft.export_cpm_uv_map(filepath=uv) and os.path.isfile(uv)
    assert "FINISHED" in bpy.ops.minecraft.new_cpm_template(name="Parity Template")
    assert "FINISHED" in bpy.ops.minecraft.convert_cpm_selection_to_template()
    assert scene["cpm_template_selected"].startswith("blender://template/")
    assert "FINISHED" in bpy.ops.minecraft.apply_cpm_template()
    generated=[o for o in scene.objects if o.get("cpm_template_key")]
    assert generated
    for o in bpy.context.selected_objects: o.select_set(False)
    for o in generated: o.select_set(True)
    assert "FINISHED" in bpy.ops.minecraft.convert_cpm_template_to_model()
    assert not any(o.get("cpm_template_key") for o in generated)
    template_path=os.path.join(tempfile.gettempdir(),"cpm-parity-template.json")
    assert "FINISHED" in bpy.ops.minecraft.export_cpm_native_output(mode="TEMPLATE_JSON",filepath=template_path)
    with open(template_path,encoding="utf-8") as f: assert json.load(f)["cubes"]
    skin_path=os.path.join(tempfile.gettempdir(),"cpm-parity-skin.png")
    assert "FINISHED" in bpy.ops.minecraft.export_cpm_native_output(mode="SKIN_PNG",filepath=skin_path)
    assert os.path.isfile(skin_path)
    expected={
      "git:user/gist123":"https://gist.githubusercontent.com/user/gist123/raw",
      "gh:owner/repo/main/path/template.json":"https://raw.githubusercontent.com/owner/repo/main/path/template.json",
      "p:paste123":"https://paste.tom5454.com/raw/paste123",
      "pb:pastebin123":"https://pastebin.com/raw/pastebin123",
      "ms:models/name/template.json":"https://cdn-cpmmodels.tom5454.com/content/models/name/template.json"}
    for _ in range(2):
        for link,url in expected.items(): assert template_tools._resolve_template_link(link)==url
        for bad in ("http://example.com/a.json","file:///etc/passwd","gh:owner/repo/main/../secret","git:onlyone"):
            try: template_tools._resolve_template_link(bad)
            except ValueError: pass
            else: raise AssertionError("Unsafe link accepted: "+bad)
    # CPM GUI acceptance and native .cpmmodel/Base64 serialization are explicitly
    # reported as separate blockers; never emit a counterfeit binary model.
    for mode,ext in (("CPMMODEL",".cpmmodel"),("BASE64",".txt")):
        path=os.path.join(tempfile.gettempdir(),"cpm-parity-unavailable"+ext)
        assert "CANCELLED" in bpy.ops.minecraft.export_cpm_native_output(mode=mode,filepath=path)
        assert not os.path.exists(path)
    print("CPM_PARITY_SMOKE_PASS roots=12 slots=5 template_protocols=5x2 UV=fill+export")
finally:
    bpy.ops.preferences.addon_disable(module="blender_cpmproject_addon")
