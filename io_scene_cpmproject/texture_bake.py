"""Non-destructive bake of Blender CPM element materials into skin.png."""
import json

import bpy
from bpy.types import Operator, Panel


_FACE_ORDER = ("west", "south", "east", "north", "down", "up")
_OBJECT_SNAPSHOT_KEYS = (
    "cpm_source_json", "cpm_face_uv", "cpm_uv_baseline",
    "cpm_face_visibility_baseline", "cpm_base_material",
    "cpm_texture", "cpm_texture_size", "cpm_single_tex",
    "cpm_recolor", "cpm_color",
)


def _snapshot_idprops(obj):
    return {key: (key in obj, obj.get(key)) for key in _OBJECT_SNAPSHOT_KEYS}


def _restore_idprops(obj, snapshot):
    for key, (existed, value) in snapshot.items():
        if existed:
            obj[key] = value
        elif key in obj:
            del obj[key]


def _fallback_color(obj, source):
    value = str(source.get("color", obj.get("cpm_color", "ffffff"))).strip().lstrip("#")
    try:
        rgb = int(value or "ffffff", 16) & 0xFFFFFF
    except ValueError:
        rgb = 0xFFFFFF
    return (((rgb >> 16) & 255) / 255.0,
            ((rgb >> 8) & 255) / 255.0,
            (rgb & 255) / 255.0, 1.0)


def _prepare_temp_material(material, fallback_color, target_image, temp_materials):
    if material is None:
        temp = bpy.data.materials.new("CPM_Bake_Temp")
        temp.use_nodes = True
        nodes = temp.node_tree.nodes
        nodes.clear()
        principled = nodes.new("ShaderNodeBsdfPrincipled")
        principled.inputs["Base Color"].default_value = fallback_color
        principled.inputs["Alpha"].default_value = fallback_color[3]
        output = nodes.new("ShaderNodeOutputMaterial")
        temp.node_tree.links.new(principled.outputs["BSDF"], output.inputs["Surface"])
    else:
        temp = material.copy()
        temp.name = material.name + "_CPM_Bake_Temp"
        temp.use_nodes = True
        if not material.use_nodes:
            diffuse = tuple(float(value) for value in material.diffuse_color)
            nodes = temp.node_tree.nodes
            nodes.clear()
            principled = nodes.new("ShaderNodeBsdfPrincipled")
            principled.inputs["Base Color"].default_value = diffuse
            principled.inputs["Alpha"].default_value = diffuse[3] if len(diffuse) > 3 else 1.0
            output = nodes.new("ShaderNodeOutputMaterial")
            temp.node_tree.links.new(principled.outputs["BSDF"], output.inputs["Surface"])
        else:
            nodes = temp.node_tree.nodes
            outputs = [node for node in nodes
                       if node.type == "OUTPUT_MATERIAL" and node.is_active_output]
            if not outputs:
                raise ValueError("Material {} has no active Material Output node".format(material.name))
            output = outputs[0]
            surface_links = list(output.inputs["Surface"].links)
            if len(surface_links) != 1 or surface_links[0].from_node.type != "BSDF_PRINCIPLED":
                raise ValueError("Material {} must connect one Principled BSDF directly to Material Output".format(material.name))
            principled = surface_links[0].from_node
    alpha_socket = principled.inputs.get("Alpha")
    if alpha_socket is None:
        raise ValueError("A material is missing the Principled Alpha input")
    image_node = temp.node_tree.nodes.new("ShaderNodeTexImage")
    image_node.image = target_image
    for node in temp.node_tree.nodes:
        node.select = False
    image_node.select = True
    temp.node_tree.nodes.active = image_node
    temp_materials.append(temp)
    return temp, principled, output, image_node


def _copy_alpha_to_temp_image(color_image, alpha_image):
    color_pixels = color_image.pixels
    alpha_pixels = alpha_image.pixels
    total = len(color_pixels)
    chunk_size = 65536
    for start in range(0, total, chunk_size):
        end = min(total, start + chunk_size)
        colors = color_pixels[start:end]
        result = [0.0] * len(colors)
        for index in range(0, len(colors), 4):
            alpha = float(colors[index + 3])
            result[index] = alpha
            result[index + 1] = alpha
            result[index + 2] = alpha
            result[index + 3] = 1.0
        alpha_pixels[start:end] = result
    alpha_image.update()


def _apply_baked_alpha(color_image, alpha_image):
    color_pixels = color_image.pixels
    alpha_pixels = alpha_image.pixels
    total = len(color_pixels)
    chunk_size = 65536
    for start in range(0, total, chunk_size):
        end = min(total, start + chunk_size)
        colors = list(color_pixels[start:end])
        alphas = alpha_pixels[start:end]
        for index in range(0, len(colors), 4):
            colors[index + 3] = float(alphas[index])
        color_pixels[start:end] = colors
    color_image.update()


def _merge_face_uv(source, obj, skin_size):
    from . import element_tools, export_cpmproject

    if not obj.data.uv_layers or obj.data.uv_layers.active is None:
        raise ValueError("{} has no active UV map; bake requires UVs".format(obj.name))
    existing = source.get("faceUV", {})
    # Imported CPM UVs are authoritative source data. If the Blender UV map
    # still matches its import baseline, retain it rather than rejecting a
    # valid imported layout using the stricter editable-UV heuristic.
    baseline = obj.get("cpm_uv_baseline", "")
    if baseline:
        try:
            original_uv = json.loads(baseline)
            current_uv = [[round(float(value), 8) for value in loop.uv]
                          for loop in obj.data.uv_layers.active.data]
            if current_uv == original_uv:
                if 'faceUV' in source and isinstance(existing, dict):
                    return dict(existing)
                return None
        except (TypeError, ValueError, ReferenceError):
            pass
    if not element_tools._has_cpm_rectangular_uvs(obj, skin_size):
        raise ValueError("{} has non-rectangular edited UVs that CPM cannot round-trip; make face UVs rectangular first".format(obj.name))
    extracted = export_cpmproject.extract_face_uv(obj, skin_size) or {}
    if existing is None:
        existing = {}
    if not isinstance(existing, dict):
        raise ValueError("{} has malformed faceUV source data".format(obj.name))
    merged = {}
    for direction in _FACE_ORDER:
        if direction not in extracted:
            continue
        previous = existing.get(direction, {})
        face = dict(previous) if isinstance(previous, dict) else {}
        face.update(extracted[direction])
        face["autoUV"] = False
        merged[direction] = face
    for direction, value in existing.items():
        if direction not in _FACE_ORDER:
            merged[direction] = value
    return merged


def _create_base_material(image):
    material = bpy.data.materials.new("CPM_Baked_Skin_Base")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    principled = nodes.new("ShaderNodeBsdfPrincipled")
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    texture.label = "CPM Baked Skin"
    material.node_tree.links.new(texture.outputs["Color"], principled.inputs["Base Color"])
    material.node_tree.links.new(texture.outputs["Alpha"], principled.inputs["Alpha"])
    material.node_tree.links.new(principled.outputs["BSDF"], output.inputs["Surface"])
    nodes.active = texture
    texture.select = True
    return material


class CPMBakeMaterialsToSkin(Operator):
    bl_idname = "minecraft.bake_cpm_materials_to_skin"
    bl_label = "Bake Materials to CPM Skin"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Bake all active CPM element base colors and alpha into a new skin texture; original materials remain as backups"

    @classmethod
    def poll(cls, context):
        import_id = str(context.scene.get("cpm_import_id", ""))
        return bool(import_id and any(
            obj.get("cpm_import_id") == import_id
            and "cpm_source_json" in obj and obj.type == "MESH"
            for obj in context.scene.objects
        ))

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        scene = context.scene
        import_id = str(scene.get("cpm_import_id", ""))
        objects = [obj for obj in scene.objects
                   if obj.get("cpm_import_id") == import_id
                   and "cpm_source_json" in obj and obj.type == "MESH"]
        if not objects:
            self.report({"ERROR"}, "No CPM mesh elements found")
            return {"CANCELLED"}

        original_skin_name = str(scene.get("cpmproject_skin_image", "") or "")
        original_skin = bpy.data.images.get(original_skin_name) if original_skin_name else None
        old_pixel_hash = scene.get("cpm_skin_pixel_hash", "")
        original_scene_props = {
            "cpmproject_skin_image": ("cpmproject_skin_image" in scene, original_skin_name),
            "cpm_skin_pixel_hash": ("cpm_skin_pixel_hash" in scene, old_pixel_hash),
        }

        temp_materials = []
        new_images = []
        materials_before = set(bpy.data.materials)
        object_data = {obj: obj.data for obj in objects}
        object_materials = {obj: list(obj.data.materials) for obj in objects}
        object_props = {obj: _snapshot_idprops(obj) for obj in objects}
        plans = []
        old_engine = scene.render.engine
        bake = scene.render.bake
        bake_props = {
            key: getattr(bake, key) for key in (
                "margin", "use_clear", "use_pass_color",
                "use_pass_direct", "use_pass_indirect", "target",
            )
        }
        selected_before = list(context.selected_objects)
        active_before = context.view_layer.objects.active
        mode_before = context.mode
        hide_before = {
            obj: (bool(obj.hide_viewport), bool(obj.hide_render), bool(obj.hide_get()))
            for obj in objects
        }
        color_image = None
        alpha_image = None
        alpha_image_name = None
        base_material = None
        committed = False

        try:
            from . import export_cpmproject, import_cpmproject, texture_sheet_tools

            settings = texture_sheet_tools._texture_settings(scene, {})
            skin_settings = settings.get("skin", {})
            if isinstance(skin_settings, dict) and skin_settings.get("anim"):
                raise ValueError("Animated skin sheets must be baked separately; this operation will not flatten animation frames")

            skin_grid = texture_sheet_tools._skin_grid(scene)
            if original_skin is not None:
                width, height = int(original_skin.size[0]), int(original_skin.size[1])
                color_image = original_skin.copy()
                color_image.name = "CPM_Baked_Skin"
            else:
                width, height = skin_grid
                color_image = bpy.data.images.new(
                    "CPM_Baked_Skin", width=width, height=height, alpha=True)
                pixels = color_image.pixels
                chunk_size = 65536
                for start in range(0, len(pixels), chunk_size):
                    end = min(len(pixels), start + chunk_size)
                    pixels[start:end] = [0.0] * (end - start)
            new_images.append(color_image)
            if width <= 0 or height <= 0 or width > 8192 or height > 8192:
                raise ValueError("Skin bake target must be between 1 and 8192 pixels per side")
            color_image.filepath_raw = ""
            color_image.alpha_mode = "STRAIGHT"

            alpha_image = bpy.data.images.new(
                "CPM_Bake_Alpha_Temp", width=width, height=height,
                alpha=True, float_buffer=True)
            alpha_image_name = alpha_image.name
            new_images.append(alpha_image)
            _copy_alpha_to_temp_image(color_image, alpha_image)

            for obj in objects:
                obj.update_from_editmode()
                if any(mod.show_viewport for mod in obj.modifiers):
                    raise ValueError("{} has enabled modifiers; disable them before baking".format(obj.name))
                if obj.data.shape_keys is not None:
                    raise ValueError("{} has shape keys; apply or remove them before baking".format(obj.name))
                if len(obj.data.vertices) != 8 or len(obj.data.polygons) != 6 or any(
                    len(poly.vertices) != 4 for poly in obj.data.polygons
                ):
                    raise ValueError("{} is not a supported CPM six-quad cube".format(obj.name))
                source = json.loads(obj.get("cpm_source_json", "{}"))
                if not isinstance(source, dict):
                    raise ValueError("{} has invalid CPM source JSON".format(obj.name))
                face_uv = _merge_face_uv(source, obj, skin_grid)
                if face_uv is not None:
                    source["faceUV"] = face_uv
                fallback = _fallback_color(obj, source)
                slots = list(obj.data.materials)
                if not slots:
                    slots = [None]
                if obj.data.users > 1:
                    obj.data = obj.data.copy()
                temp_slots = []
                for material in slots:
                    temp, principled, output, image_node = _prepare_temp_material(
                        material, fallback, color_image, temp_materials)
                    temp_slots.append((temp, principled, output, image_node))
                obj.data.materials.clear()
                for temp, _principled, _output, _image_node in temp_slots:
                    obj.data.materials.append(temp)
                for polygon in obj.data.polygons:
                    if polygon.material_index >= len(temp_slots):
                        polygon.material_index = 0
                plans.append((obj, source, temp_slots, face_uv))

            if mode_before != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
            for obj in list(context.selected_objects):
                obj.select_set(False)
            for obj in objects:
                obj.hide_set(False)
                obj.hide_viewport = False
                obj.hide_render = False
                obj.select_set(True)
            context.view_layer.objects.active = objects[0]

            scene.render.engine = "CYCLES"
            bake.margin = 2
            bake.target = "IMAGE_TEXTURES"
            bake.use_clear = False
            bake.use_pass_color = True
            bake.use_pass_direct = False
            bake.use_pass_indirect = False
            result = bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"})
            if "FINISHED" not in result:
                raise RuntimeError("Cycles diffuse-color bake did not finish")

            for _obj, _source, slots, _face_uv in plans:
                for _temp, principled, output, image_node in slots:
                    alpha_socket = principled.inputs.get("Alpha")
                    alpha_links = list(alpha_socket.links)
                    for link in list(output.inputs["Surface"].links):
                        _temp.node_tree.links.remove(link)
                    emission = _temp.node_tree.nodes.new("ShaderNodeEmission")
                    if alpha_links:
                        combine = _temp.node_tree.nodes.new("ShaderNodeCombineColor")
                        combine.mode = "RGB"
                        for channel in ("Red", "Green", "Blue"):
                            _temp.node_tree.links.new(
                                alpha_links[0].from_socket, combine.inputs[channel])
                        _temp.node_tree.links.new(
                            combine.outputs["Color"], emission.inputs["Color"])
                    else:
                        alpha = float(alpha_socket.default_value)
                        emission.inputs["Color"].default_value = (alpha, alpha, alpha, 1.0)
                    _temp.node_tree.links.new(
                        emission.outputs["Emission"], output.inputs["Surface"])
                    image_node.image = alpha_image
                    for node in _temp.node_tree.nodes:
                        node.select = False
                    image_node.select = True
                    _temp.node_tree.nodes.active = image_node

            result = bpy.ops.object.bake(type="EMIT")
            if "FINISHED" not in result:
                raise RuntimeError("Cycles alpha bake did not finish")
            _apply_baked_alpha(color_image, alpha_image)
            color_image.file_format = "PNG"
            color_image.update()

            base_material = _create_base_material(color_image)
            for obj, source, _slots, face_uv in plans:
                source.update({
                    "texture": True,
                    "textureSize": 1,
                    "singleTex": False,
                    "recolor": False,
                    "color": "ffffff",
                })
                obj["cpm_source_json"] = json.dumps(
                    source, separators=(",", ":"), ensure_ascii=False)
                obj["cpm_face_uv"] = (
                    json.dumps(face_uv, separators=(",", ":"), ensure_ascii=False)
                    if face_uv is not None else "")
                obj["cpm_uv_baseline"] = json.dumps(
                    [[round(float(value), 8) for value in loop.uv]
                     for loop in obj.data.uv_layers.active.data],
                    separators=(",", ":"))
                obj["cpm_face_visibility_baseline"] = json.dumps(
                    [not bool(getattr(face, "hide", False)) for face in obj.data.polygons],
                    separators=(",", ":"))
                obj["cpm_texture"] = True
                obj["cpm_texture_size"] = 1
                obj["cpm_single_tex"] = False
                obj["cpm_recolor"] = False
                obj["cpm_color"] = "ffffff"
                obj["cpm_base_material"] = base_material.name
                obj.data.materials.clear()
                obj.data.materials.append(base_material)
                for polygon in obj.data.polygons:
                    polygon.material_index = 0
                if not import_cpmproject.refresh_cpm_material_preview(obj):
                    raise RuntimeError("Could not refresh baked material for " + obj.name)

            scene["cpmproject_skin_image"] = color_image.name
            scene["cpm_skin_pixel_hash"] = ""
            try:
                color_image.pack()
            except (RuntimeError, TypeError, ValueError) as pack_error:
                self.report({"WARNING"}, "Baked image could not be packed automatically: " + str(pack_error))
            committed = True
            self.report({"INFO"}, "Baked {} CPM elements into {}x{} skin texture".format(
                len(objects), width, height))
            return {"FINISHED"}

        except (RuntimeError, TypeError, ValueError, KeyError, IndexError, OverflowError) as exc:
            if not committed:
                for obj, slots in object_materials.items():
                    if obj.data is not object_data[obj]:
                        obj.data = object_data[obj]
                    else:
                        obj.data.materials.clear()
                        for material in slots:
                            obj.data.materials.append(material)
                    _restore_idprops(obj, object_props[obj])
                for key, (existed, value) in original_scene_props.items():
                    if existed:
                        scene[key] = value
                    elif key in scene:
                        del scene[key]
                for material in list(bpy.data.materials):
                    if material not in materials_before and material not in temp_materials and material.users == 0:
                        bpy.data.materials.remove(material)
            self.report({"ERROR"}, "CPM material bake failed: " + str(exc))
            return {"CANCELLED"}

        finally:
            for material in list(temp_materials):
                if material.users == 0:
                    bpy.data.materials.remove(material)
            # Removed Blender datablocks invalidate their RNA wrappers. Resolve
            # temporary images by saved names rather than dereferencing wrappers.
            if alpha_image_name is None:
                try:
                    alpha_image_name = alpha_image.name if alpha_image is not None else None
                except ReferenceError:
                    pass
            if not committed:
                for image in new_images:
                    try:
                        image_name = image.name if image is not None else None
                    except ReferenceError:
                        image_name = None
                    candidate = bpy.data.images.get(image_name) if image_name else None
                    if candidate is not None and candidate.users == 0:
                        bpy.data.images.remove(candidate)
            alpha_candidate = bpy.data.images.get(alpha_image_name) if alpha_image_name else None
            if alpha_candidate is not None and alpha_candidate.users == 0:
                bpy.data.images.remove(alpha_candidate)
            scene.render.engine = old_engine
            for key, value in bake_props.items():
                setattr(bake, key, value)
            for obj, (hide_viewport, hide_render, hide_set) in hide_before.items():
                try:
                    obj.hide_viewport = hide_viewport
                    obj.hide_render = hide_render
                    obj.hide_set(hide_set)
                except (ReferenceError, RuntimeError):
                    pass
            for obj in list(context.selected_objects):
                try:
                    obj.select_set(False)
                except (ReferenceError, RuntimeError):
                    pass
            for obj in selected_before:
                if bpy.context.view_layer.objects.get(obj.name) is obj:
                    obj.select_set(True)
            if active_before is not None and bpy.context.view_layer.objects.get(active_before.name) is active_before:
                context.view_layer.objects.active = active_before
            if mode_before != "OBJECT" and active_before is not None:
                try:
                    mode_map = {
                        "EDIT_MESH": "EDIT",
                        "EDIT_CURVE": "EDIT",
                        "EDIT_SURFACE": "EDIT",
                        "EDIT_TEXT": "EDIT",
                        "PAINT_TEXTURE": "TEXTURE_PAINT",
                        "PAINT_VERTEX": "VERTEX_PAINT",
                        "PAINT_WEIGHT": "WEIGHT_PAINT",
                    }
                    bpy.ops.object.mode_set(mode=mode_map.get(mode_before, mode_before))
                except RuntimeError:
                    pass


class CPMMaterialBakePanel(Panel):
    bl_label = "Material Baking"
    bl_idname = "VIEW3D_PT_cpmproject_material_bake"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_appearance"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.label(text="Bake all CPM element materials into skin.png.")
        layout.label(text="Original materials remain as Blender backups.")
        layout.operator(CPMBakeMaterialsToSkin.bl_idname, icon="RENDER_STILL")


CLASSES = (
    CPMBakeMaterialsToSkin,
    CPMMaterialBakePanel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
