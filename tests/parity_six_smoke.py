"""Blender 5.3 smoke test for the six remaining CPM parity items."""
import json, os, sys, tempfile, bpy
if "--" not in sys.argv or len(sys.argv)<=sys.argv.index("--")+1:
    raise SystemExit("Pass the installable add-on ZIP after --")
addon_zip=os.path.abspath(sys.argv[sys.argv.index("--")+1])
assert "FINISHED" in bpy.ops.preferences.addon_install(filepath=addon_zip,overwrite=True)
assert "FINISHED" in bpy.ops.preferences.addon_enable(module="blender_cpmproject_addon")
try:
    from blender_cpmproject_addon.io_scene_cpmproject import template_tools, texture_sheet_tools
    resolver_cases={
      "git:tom5454/abcdef123456":"https://gist.githubusercontent.com/tom5454/abcdef123456/raw",
      "gh:tom5454/CustomPlayerModels/main/templates/demo.json":"https://raw.githubusercontent.com/tom5454/CustomPlayerModels/main/templates/demo.json",
      "p:abcdef123456":"https://paste.tom5454.com/raw/abcdef123456",
      "pb:AbCd1234":"https://pastebin.com/raw/AbCd1234",
      "ms:templates/demo.json":"https://cdn-cpmmodels.tom5454.com/content/templates/demo.json"}
    for link,expected in resolver_cases.items():
        assert template_tools._resolve_template_link(link)==expected,(link,template_tools._resolve_template_link(link))
    assert template_tools._resolve_template_link("https://example.com/template.json")=="https://example.com/template.json"
    try: template_tools._resolve_template_link("gh:owner/repo/main/../private.json")
    except ValueError: pass
    else: raise AssertionError("Traversal-style CPM links must be rejected")
    scene=bpy.context.scene
    assert "FINISHED" in bpy.ops.minecraft.new_cpmproject(skin_type="default")
    root_ids=("cape","elytra_left","elytra_right","armor_helmet","armor_body","armor_left_arm","armor_right_arm",
              "armor_leggings_body","armor_left_leg","armor_right_leg","armor_left_foot","armor_right_foot")
    for group in ("cape","elytra","armor"):
        assert "FINISHED" in bpy.ops.minecraft.add_cpm_root_group(root_group=group),group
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
    assert len([r for r in roots if r.get("cpm_model_converted_custom_root")])==18
    assert all(r.hide_get() for r in roots)
    head.hide_set(False)
    for o in bpy.context.selected_objects: o.select_set(False)
    head.select_set(True); bpy.context.view_layer.objects.active=head
    assert "FINISHED" in bpy.ops.minecraft.add_cpm_cube_element(name="Parity Cube",size_x=2,size_y=3,size_z=1)
    cube=bpy.context.view_layer.objects.active
    assert cube and cube.get("cpm_source_json")
    cube_data=json.loads(cube["cpm_source_json"])
    cube_data.update({"glow":True,"recolor":True,"singleTex":True,"extrude":True,
      "faceUV":{"up":{"sx":1,"sy":2,"ex":5,"ey":6,"rot":"0"}}})
    cube["cpm_source_json"]=json.dumps(cube_data)
    cube["cpm_glow"]=True; cube["cpm_recolor"]=True; cube["cpm_single_tex"]=True; cube["cpm_extrude"]=True
    cube["cpm_face_uv"]=json.dumps(cube_data["faceUV"])
    target_cube=next(o for o in scene.objects if o.type=="MESH" and o.get("cpm_model_converted_custom") and o!=cube)
    copy_spec={"storeID":int(cube["cpm_store_id"]),"px":True,"py":True,"pz":True,
      "rx":True,"ry":True,"rz":True,"sx":True,"sy":True,"sz":True,"cv":True,"r":True,
      "additive":False,"multiply":1.5}
    target_data=json.loads(target_cube["cpm_source_json"])
    target_data["copyTransform"]=copy_spec
    target_cube["cpm_source_json"]=json.dumps(target_data)
    target_cube["cpm_copy_transform"]=json.dumps(copy_spec)
    chain=[]; ancestor=target_cube.parent
    while ancestor:
        chain.append((ancestor.name,ancestor.get("cpm_root_index"),ancestor.get("cpm_import_id")))
        ancestor=ancestor.parent
    assert any(item[1] is not None for item in chain)
    from blender_cpmproject_addon.io_scene_cpmproject import export_cpmproject
    target_export=export_cpmproject.add_child(target_cube,{"skinSize":{"x":64,"y":64}})
    assert target_export.get("copyTransform")==copy_spec
    assert texture_sheet_tools._sheet_images(scene).get("skin") is not None
    assert "FINISHED" in bpy.ops.minecraft.fill_cpm_uv_guide()
    uv=os.path.join(tempfile.gettempdir(),"cpm-parity-uv.png")
    assert "FINISHED" in bpy.ops.minecraft.export_cpm_uv_map(filepath=uv) and os.path.isfile(uv)
    assert "FINISHED" in bpy.ops.minecraft.new_cpm_template(name="Parity Template")
    assert "FINISHED" in bpy.ops.minecraft.convert_cpm_selection_to_template()
    assert scene["cpm_template_selected"].startswith("blender://template/")
    template_url=scene["cpm_template_selected"]
    template_map=json.loads(scene["cpm_template_loaded"])
    template_block=bpy.data.texts[template_map[template_url]]
    template_doc=json.loads(template_block.as_string())
    assert template_doc["cubes"]
    first=template_doc["cubes"][0]
    first.setdefault("data",{})
    original_template_uv=(int(first.get("u",0)),int(first.get("v",0)),int(first.get("textureSize",1)))
    template_doc["texture"]=True
    first["color"]="${arg_color}$"
    first["size"]["x"]="${arg_float1}$"
    first["offset"]["y"]="${arg_float2}$"
    first["rotation"]["z"]="${arg_angle}$"
    first["data"]["hidden"]="${arg_bool}$"
    template_doc["args"]=[
      {"name":"arg_color","type":"COLOR","data":{"default":"ffffff"}},
      {"name":"arg_float1","type":"FLOAT1","data":{"default":1.0}},
      {"name":"arg_float2","type":"FLOAT2","data":{"default":1.0}},
      {"name":"arg_angle","type":"ANGLE","data":{"default":0.0}},
      {"name":"arg_bool","type":"BOOL","data":{"default":False}}]
    template_block.clear(); template_block.write(json.dumps(template_doc))
    arg_values={template_url:{
      "arg_color":{"value":"12abef"},"arg_float1":{"value":2.5},
      "arg_float2":{"value":3.25},"arg_angle":{"value":45.0},
      "arg_bool":{"value":True},"__tex":{"u":1,"v":2,"ts":2}}}
    scene["cpm_template_argument_values"]=json.dumps(arg_values)
    assert "FINISHED" in bpy.ops.minecraft.apply_cpm_template()
    generated=[o for o in scene.objects if o.get("cpm_template_key")]
    assert generated
    generated_first=next(o for o in generated if int(o.get("cpm_template_cube_id",-1))==10000)
    generated_data=json.loads(generated_first["cpm_source_json"])
    assert generated_data["color"]=="12abef"
    assert abs(float(generated_data["size"]["x"])-2.5)<1e-5
    assert abs(float(generated_data["offset"]["y"])-3.25)<1e-5
    assert abs(float(generated_data["rotation"]["z"])-45.0)<1e-5
    assert generated_data["hidden"] is True
    assert int(generated_data["u"])==original_template_uv[0]+2
    assert int(generated_data["v"])==original_template_uv[1]+4
    assert int(generated_data["textureSize"])==original_template_uv[2]*2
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
    # Validate the native CPM wrapper and raw Base64 model payload.
    import base64
    scene["cpm_description_name"]="CPM Café 🐈"
    scene["cpm_description_text"]="Native export UTF test — 東京"
    model_path=os.path.join(tempfile.gettempdir(),"cpm-parity-native.cpmmodel")
    assert "FINISHED" in bpy.ops.minecraft.export_cpm_native_output(mode="CPMMODEL",filepath=model_path)
    with open(model_path,"rb") as f: wrapped=f.read()
    assert wrapped[0]==0x53 and len(wrapped)>16
    assert int.from_bytes(wrapped[-2:],"big")==sum(wrapped[1:-2])&0xffff
    sample_dir=os.path.abspath(os.path.join(os.path.dirname(__file__),"..","dist"))
    os.makedirs(sample_dir,exist_ok=True)
    with open(os.path.join(sample_dir,"cpm-parity-native.cpmmodel"),"wb") as f: f.write(wrapped)
    def read_varint(data,offset):
        value=shift=0
        while True:
            b=data[offset]; offset+=1; value|=(b&127)<<shift
            if not b&128: return value,offset
            shift+=7
    def read_utf(data,offset):
        size=int.from_bytes(data[offset:offset+2],"big"); offset+=2
        raw=data[offset:offset+size]; i=0; units=bytearray()
        while i<len(raw):
            b=raw[i]; i+=1
            if b<0x80: code=b
            elif b&0xe0==0xc0:
                code=((b&0x1f)<<6)|(raw[i]&0x3f); i+=1
            else:
                code=((b&0x0f)<<12)|((raw[i]&0x3f)<<6)|(raw[i+1]&0x3f); i+=2
            units.extend(code.to_bytes(2,"big"))
        return units.decode("utf-16-be"),offset+size
    exported_name,offset=read_utf(wrapped,1); exported_desc,offset=read_utf(wrapped,offset)
    assert exported_name=="CPM Café 🐈" and exported_desc=="Native export UTF test — 東京"
    model_len,offset=read_varint(wrapped,offset); model=wrapped[offset:offset+model_len]
    assert len(model)==model_len and model[0]==0x53
    assert int.from_bytes(model[-2:],"big")==sum(model[1:-2])&0xffff
    assert "FINISHED" in bpy.ops.minecraft.export_cpm_native_output(mode="BASE64",filepath=os.path.join(tempfile.gettempdir(),"cpm-parity-model.txt"))
    with open(os.path.join(tempfile.gettempdir(),"cpm-parity-model.txt"),encoding="ascii") as f: raw=base64.b64decode(f.read())
    assert raw==model
    pos=1; types=[]; effect_codes=[]
    while pos<len(model)-2:
        part_type=model[pos]; pos+=1; length,pos=read_varint(model,pos)
        assert pos+length<=len(model)-2
        types.append(part_type)
        if part_type==8 and length: effect_codes.append(model[pos])
        pos+=length
        if part_type==0: break
    assert pos==len(model)-2 and types[-1]==0 and 21 in types and 22 in types
    assert effect_codes.count(7)==5, "All five CPM item-renderer effects must be serialized"
    for effect_code in (0,3,4,5,10,14):
        assert effect_code in effect_codes, "Missing CPM render effect {}".format(effect_code)
    print("CPM_PARITY_SMOKE_PASS roots=12 slots=5 template_protocols=5x2 UV=fill+export")
finally:
    bpy.ops.preferences.addon_disable(module="blender_cpmproject_addon")
