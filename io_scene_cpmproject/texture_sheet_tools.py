"""CPM 0.6.28 editable texture-sheet validation and Blender image-editor access."""
import json
import math

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty
from bpy.types import Operator, Panel


SHEETS = (
    ("skin", "Skin", "skinSize", 64, 64),
    ("list_icon", "List Icon", "list_iconSize", 8, 8),
    ("cape", "Cape", "capeSize", 64, 32),
    ("elytra", "Elytra", "elytraSize", 64, 32),
)
MAX_TEXTURE_SIZE = 8192


def _read_json(value, fallback):
    try:
        parsed = json.loads(value) if value else fallback
    except (TypeError, ValueError):
        parsed = fallback
    return parsed if isinstance(parsed, type(fallback)) else fallback


def _skin_grid(scene):
    value = scene.get("cpm_skin_size", (64, 64))
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            value = (64, 64)
    try:
        if len(value) < 2:
            raise ValueError
        width, height = int(value[0]), int(value[1])
    except (TypeError, ValueError, IndexError, OverflowError):
        raise ValueError("CPM UV grid dimensions must contain positive width and height")
    if width <= 0 or height <= 0:
        raise ValueError("CPM UV grid dimensions must be positive")
    return width, height


def _sheet_images(scene):
    mapping = _read_json(scene.get("cpm_texture_images", "{}"), {})
    result = {}
    skin_name = str(scene.get("cpmproject_skin_image", "") or "")
    if skin_name:
        result["skin"] = bpy.data.images.get(skin_name)
    elif "skin.png" in bpy.data.images:
        result["skin"] = bpy.data.images.get("skin.png")
    for sheet, image_name in mapping.items():
        if sheet == "skin":
            continue
        result[str(sheet)] = bpy.data.images.get(str(image_name))
    return result


def _texture_settings(scene, config):
    scene_settings = _read_json(scene.get("cpm_texture_settings", ""), {})
    config_settings = config.get("textures", {})
    if not isinstance(config_settings, dict):
        config_settings = {}
    merged = dict(config_settings)
    merged.update(scene_settings)
    return merged


def validate_and_update_config(scene, config):
    """Validate editable sheets; update non-custom logical dimensions to image size."""
    if not isinstance(config, dict):
        raise ValueError("CPM config must be an object")
    settings = _texture_settings(scene, config)
    images = _sheet_images(scene)
    messages = []
    for sheet, label, size_key, default_w, default_h in SHEETS:
        image = images.get(sheet)
        if image is None:
            continue
        width, height = int(image.size[0]), int(image.size[1])
        if width <= 0 or height <= 0:
            raise ValueError("{} texture has invalid dimensions {}x{}".format(label, width, height))
        if width > MAX_TEXTURE_SIZE or height > MAX_TEXTURE_SIZE:
            raise ValueError(
                "{} texture is {}x{}; CPM's maximum is {} pixels per dimension. "
                "The image was not resized.".format(label, width, height, MAX_TEXTURE_SIZE))
        sheet_settings = settings.get(sheet, {})
        if not isinstance(sheet_settings, dict):
            sheet_settings = {}
        custom_grid = bool(sheet_settings.get("customGridSize", False))
        raw_grid = config.get(size_key, {"x": default_w, "y": default_h})
        if not isinstance(raw_grid, dict):
            raise ValueError("CPM {} must be an x/y size object".format(size_key))
        def positive_integer(value, axis):
            if isinstance(value, bool):
                raise ValueError("CPM {}.{} must be a positive integer".format(size_key, axis))
            try:
                number = float(value)
            except (TypeError, ValueError, OverflowError):
                raise ValueError("CPM {}.{} must be a positive integer".format(size_key, axis))
            if not number.is_integer() or number <= 0:
                raise ValueError("CPM {}.{} must be a positive integer".format(size_key, axis))
            return int(number)

        grid_w = positive_integer(raw_grid.get("x", default_w), "x")
        grid_h = positive_integer(raw_grid.get("y", default_h), "y")
        if custom_grid:
            if width * grid_h != height * grid_w:
                raise ValueError(
                    "{} custom UV grid {}x{} does not match image aspect ratio {}x{}. "
                    "Change the grid or image explicitly; no resize was performed.".format(
                        label, grid_w, grid_h, width, height))
            messages.append("{}: custom UV grid {}x{} on {}x{} image".format(
                label, grid_w, grid_h, width, height))
        else:
            if (grid_w, grid_h) != (width, height):
                updated_size = dict(raw_grid)
                updated_size["x"] = width
                updated_size["y"] = height
                config[size_key] = updated_size
                messages.append("{}: logical UV grid updated to image size {}x{}".format(
                    label, width, height))
    return messages


class CPMValidateTextureSheets(Operator):
    bl_idname = "minecraft.validate_cpm_texture_sheets"
    bl_label = "Validate CPM Texture Sheets"
    bl_options = {"REGISTER"}

    def execute(self, context):
        scene = context.scene
        source_name = str(scene.get("cpmproject_source_text", "CPMProject_Source_Config"))
        source_text = bpy.data.texts.get(source_name)
        try:
            config = json.loads(source_text.as_string()) if source_text else {}
            messages = validate_and_update_config(scene, config)
        except (TypeError, ValueError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        if messages:
            self.report({"INFO"}, "; ".join(messages[:3]))
        else:
            self.report({"INFO"}, "All loaded CPM texture sheets passed dimension and grid checks")
        return {"FINISHED"}


class CPMEditTextureGrid(Operator):
    bl_idname = "minecraft.edit_cpm_texture_grid"
    bl_label = "Edit CPM Texture UV Grid"
    bl_options = {"REGISTER", "UNDO"}

    sheet: EnumProperty(
        name="Texture Sheet",
        items=tuple((key, label, "") for key, label, _size, _w, _h in SHEETS),
        default="skin",
    )
    grid_x: bpy.props.IntProperty(name="Grid Width", default=64, min=1, max=8192)
    grid_y: bpy.props.IntProperty(name="Grid Height", default=64, min=1, max=8192)
    custom_grid: bpy.props.BoolProperty(
        name="Use Custom UV Grid",
        default=False,
        description="Allow logical UV dimensions to differ from image pixels while preserving aspect ratio",
    )

    def invoke(self, context, event):
        scene = context.scene
        source_name = str(scene.get("cpmproject_source_text", "CPMProject_Source_Config"))
        source_text = bpy.data.texts.get(source_name)
        try:
            config = json.loads(source_text.as_string()) if source_text else {}
        except (TypeError, ValueError):
            config = {}
        definition = next(item for item in SHEETS if item[0] == self.sheet)
        size = config.get(definition[2], {"x": definition[3], "y": definition[4]})
        if isinstance(size, dict):
            self.grid_x = int(size.get("x", definition[3]))
            self.grid_y = int(size.get("y", definition[4]))
        settings = _read_json(scene.get("cpm_texture_settings", ""), {})
        sheet_settings = settings.get(self.sheet, {}) if isinstance(settings, dict) else {}
        self.custom_grid = bool(sheet_settings.get("customGridSize", False)) if isinstance(sheet_settings, dict) else False
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "grid_x")
        layout.prop(self, "grid_y")
        layout.prop(self, "custom_grid")
        layout.label(text="Custom grids must match the image aspect ratio.")

    def execute(self, context):
        scene = context.scene
        source_name = str(scene.get("cpmproject_source_text", "CPMProject_Source_Config"))
        source_text = bpy.data.texts.get(source_name)
        try:
            config = json.loads(source_text.as_string()) if source_text else {}
        except (TypeError, ValueError):
            self.report({"ERROR"}, "The CPM source config is not valid JSON")
            return {"CANCELLED"}
        if not isinstance(config, dict):
            self.report({"ERROR"}, "The CPM source config must be a JSON object")
            return {"CANCELLED"}
        definition = next(item for item in SHEETS if item[0] == self.sheet)
        size_key = definition[2]
        old_size = config.get(size_key, {})
        size = dict(old_size) if isinstance(old_size, dict) else {}
        size.update({"x": int(self.grid_x), "y": int(self.grid_y)})
        config[size_key] = size
        if source_text is None:
            source_text = bpy.data.texts.new(source_name)
            scene["cpmproject_source_text"] = source_name
        source_text.clear()
        source_text.write(json.dumps(config, separators=(",", ":"), ensure_ascii=False))
        settings = _read_json(scene.get("cpm_texture_settings", ""), {})
        sheet_settings = settings.get(self.sheet, {})
        if not isinstance(sheet_settings, dict):
            sheet_settings = {}
        sheet_settings["customGridSize"] = bool(self.custom_grid)
        settings[self.sheet] = sheet_settings
        scene["cpm_texture_settings"] = json.dumps(settings, separators=(",", ":"), ensure_ascii=False)
        return {"FINISHED"}


class CPMOpenTextureSheet(Operator):
    bl_idname = "minecraft.open_cpm_texture_sheet"
    bl_label = "Open CPM Texture Sheet in Image Editor"
    bl_options = {"REGISTER"}

    sheet: EnumProperty(
        name="Texture Sheet",
        items=tuple((key, label, "") for key, label, _size, _w, _h in SHEETS),
        default="skin",
    )
    uv_edit: BoolProperty(name="Open UV Editor", default=False, options={"HIDDEN"})

    def execute(self, context):
        image = _sheet_images(context.scene).get(self.sheet)
        if image is None:
            self.report({"ERROR"}, "No {} texture image is loaded".format(self.sheet))
            return {"CANCELLED"}
        if context.area is None:
            self.report({"ERROR"}, "Open this command from a Blender editor area")
            return {"CANCELLED"}
        if self.uv_edit:
            obj = context.active_object
            if obj is not None and obj.type == "MESH" and obj.mode != "EDIT":
                if context.view_layer.objects.active is not obj:
                    context.view_layer.objects.active = obj
                try:
                    bpy.ops.object.mode_set(mode="EDIT")
                except RuntimeError:
                    self.report({"ERROR"}, "Could not enter mesh Edit Mode for UV editing")
                    return {"CANCELLED"}
        context.area.type = "IMAGE_EDITOR"
        space = context.area.spaces.active
        space.image = image
        if self.uv_edit:
            context.area.ui_type = "UV"
            context.area.spaces.active.image = image
            context.area.spaces.active.mode = "UV"
        else:
            space.mode = "PAINT"
        return {"FINISHED"}


class CPMEditBoxUV(Operator):
    bl_idname = "minecraft.edit_cpm_box_uv"
    bl_label = "Edit CPM Box UV"
    bl_options = {"REGISTER", "UNDO"}

    u: IntProperty(name="U", default=0)
    v: IntProperty(name="V", default=0)
    mirror: BoolProperty(name="Mirror", default=False)
    replace_face_uv: BoolProperty(
        name="Replace Per-Face UV Overrides",
        default=False,
        description="Remove existing faceUV overrides and regenerate the standard box/singleTex UV layout",
    )

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == "MESH" and obj.get("cpm_import_id")
                    and "cpm_source_json" in obj and obj.data.uv_layers.active is not None)

    def invoke(self, context, event):
        obj = context.active_object
        try:
            source = json.loads(obj.get("cpm_source_json", "{}"))
        except (TypeError, ValueError):
            source = {}
        if isinstance(source, dict):
            try:
                self.u = int(source.get("u", 0))
                self.v = int(source.get("v", 0))
            except (TypeError, ValueError, OverflowError):
                self.u = self.v = 0
            self.mirror = bool(source.get("mirror", False))
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        row.prop(self, "u")
        row.prop(self, "v")
        obj = context.active_object
        try:
            source = json.loads(obj.get("cpm_source_json", "{}"))
        except (TypeError, ValueError):
            source = {}
        if not (isinstance(source, dict) and bool(source.get("singleTex", False))):
            layout.prop(self, "mirror")
        if isinstance(source, dict) and "faceUV" in source:
            layout.prop(self, "replace_face_uv")

    def execute(self, context):
        obj = context.active_object
        try:
            source = json.loads(obj.get("cpm_source_json", "{}"))
        except (TypeError, ValueError):
            self.report({"ERROR"}, "Selected CPM element has invalid source JSON")
            return {"CANCELLED"}
        if not isinstance(source, dict):
            self.report({"ERROR"}, "Selected CPM element source data is not an object")
            return {"CANCELLED"}
        if "faceUV" in source and not self.replace_face_uv:
            self.report({"ERROR"}, "This element has per-face UV overrides; enable Replace Per-Face UV Overrides to regenerate box UVs")
            return {"CANCELLED"}
        try:
            size_data = source.get("size", {})
            size = [float(size_data[key]) for key in ("x", "y", "z")]
            skin_size = list(_skin_grid(context.scene))
            uv = [int(self.u), int(self.v)]
            from . import import_cpmproject
            single_texture = bool(source.get("singleTex", False))
            if single_texture:
                import_cpmproject.process_single_tex(
                    obj, uv, size, skin_size,
                    int(source.get("textureSize", 1)),
                    float(source.get("mcScale", 0)))
            else:
                import_cpmproject.process_uv(
                    obj, uv, size, skin_size, bool(self.mirror))
            source["u"] = int(self.u)
            source["v"] = int(self.v)
            if not single_texture:
                source["mirror"] = bool(self.mirror)
            if self.replace_face_uv:
                source.pop("faceUV", None)
                obj["cpm_face_uv"] = ""
            obj["cpm_source_json"] = json.dumps(
                source, separators=(",", ":"), ensure_ascii=False)
            obj["cpm_mirror"] = bool(self.mirror)
            obj["cpm_uv_baseline"] = json.dumps(
                [[round(float(value), 8) for value in loop.uv]
                 for loop in obj.data.uv_layers.active.data],
                separators=(",", ":"))
            obj.data.update()
        except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
            self.report({"ERROR"}, "Could not regenerate CPM box UVs: " + str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class CPMEditFaceUV(Operator):
    bl_idname = "minecraft.edit_cpm_face_uv"
    bl_label = "Edit CPM Per-Face UV"
    bl_options = {"REGISTER", "UNDO"}

    action: EnumProperty(
        name="Action",
        items=(("EDIT", "Edit Face", ""), ("DELETE", "Delete Face", ""),
               ("COPY_ALL", "Copy to All Faces", "")),
        default="EDIT",
        options={"HIDDEN"},
    )
    start_u: IntProperty(name="Start U", default=0)
    start_v: IntProperty(name="Start V", default=0)
    end_u: IntProperty(name="End U", default=1)
    end_v: IntProperty(name="End V", default=1)
    rotation: EnumProperty(
        name="Rotation",
        items=(("0", "0°", ""), ("90", "90°", ""),
               ("180", "180°", ""), ("270", "270°", "")),
        default="0",
    )
    auto_uv: BoolProperty(name="Auto UV", default=False)

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == "MESH" and obj.get("cpm_import_id")
                    and "cpm_source_json" in obj and obj.data.uv_layers.active is not None)

    def _face_data(self, context):
        obj = context.active_object
        try:
            source = json.loads(obj.get("cpm_source_json", "{}"))
        except (TypeError, ValueError):
            source = {}
        if not isinstance(source, dict):
            return {}, {}
        current = source.get("faceUV", {})
        if isinstance(current, dict) and current:
            return source, dict(current)
        try:
            skin_size = _skin_grid(context.scene)
            from . import export_cpmproject
            extracted = export_cpmproject.extract_face_uv(obj, skin_size)
        except (TypeError, ValueError, IndexError, OverflowError):
            extracted = None
        return source, dict(extracted or {})

    def invoke(self, context, event):
        if self.action != "EDIT":
            return self.execute(context)
        direction = context.scene.cpm_face_uv_direction
        _source, face_uv = self._face_data(context)
        face = face_uv.get(direction, {})
        if isinstance(face, dict):
            try:
                self.start_u = int(face.get("sx", 0))
                self.start_v = int(face.get("sy", 0))
                self.end_u = int(face.get("ex", self.start_u + 1))
                self.end_v = int(face.get("ey", self.start_v + 1))
                self.rotation = str(int(face.get("rot", 0)))
            except (TypeError, ValueError, OverflowError):
                self.start_u = self.start_v = 0
                self.end_u = self.end_v = 1
                self.rotation = "0"
            self.auto_uv = bool(face.get("autoUV", False))
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        row.prop(self, "start_u")
        row.prop(self, "start_v")
        row = layout.row(align=True)
        row.prop(self, "end_u")
        row.prop(self, "end_v")
        layout.prop(self, "rotation")
        layout.prop(self, "auto_uv")
        layout.label(text="Auto UV sizes the face from the cube dimensions.")

    def execute(self, context):
        obj = context.active_object
        direction = context.scene.cpm_face_uv_direction
        source, face_uv = self._face_data(context)
        if not isinstance(source, dict):
            self.report({"ERROR"}, "Selected CPM element has invalid source JSON")
            return {"CANCELLED"}
        if self.action == "DELETE":
            if direction not in face_uv:
                self.report({"WARNING"}, "The selected face has no CPM UV override")
                return {"CANCELLED"}
            face_uv.pop(direction, None)
        elif self.action == "COPY_ALL":
            selected = face_uv.get(direction)
            if not isinstance(selected, dict):
                self.report({"ERROR"}, "Create or select a face UV before copying it")
                return {"CANCELLED"}
            for target in ("west", "south", "east", "north", "down", "up"):
                face_uv[target] = dict(selected)
        else:
            if not self.auto_uv and (self.end_u <= self.start_u or self.end_v <= self.start_v):
                self.report({"ERROR"}, "Per-face UV end coordinates must be greater than start coordinates")
                return {"CANCELLED"}
            face = dict(face_uv.get(direction, {}))
            end_u, end_v = int(self.end_u), int(self.end_v)
            if self.auto_uv:
                try:
                    size = source.get("size", {})
                    dx, dy, dz = (math.ceil(float(size[key])) for key in ("x", "y", "z"))
                except (KeyError, TypeError, ValueError, OverflowError):
                    self.report({"ERROR"}, "Cube dimensions are invalid for Auto UV")
                    return {"CANCELLED"}
                if direction in ("north", "south"):
                    end_u, end_v = self.start_u + dx, self.start_v + dy
                elif direction in ("up", "down"):
                    end_u, end_v = self.start_u + dx, self.start_v + dz
                else:
                    end_u, end_v = self.start_u + dz, self.start_v + dy
            if end_u <= self.start_u or end_v <= self.start_v:
                self.report({"ERROR"}, "Auto UV produced an empty face rectangle")
                return {"CANCELLED"}
            face.update({
                "sx": int(self.start_u), "sy": int(self.start_v),
                "ex": end_u, "ey": end_v,
                "rot": str(self.rotation), "autoUV": bool(self.auto_uv),
            })
            face_uv[direction] = face

        try:
            skin_size = _skin_grid(context.scene)
            from . import import_cpmproject
            source["faceUV"] = face_uv
            obj["cpm_source_json"] = json.dumps(
                source, separators=(",", ":"), ensure_ascii=False)
            obj["cpm_face_uv"] = json.dumps(
                face_uv, separators=(",", ":"), ensure_ascii=False)
            import_cpmproject.process_faceuv(obj, face_uv, skin_size)
            obj["cpm_uv_baseline"] = json.dumps(
                [[round(float(value), 8) for value in loop.uv]
                 for loop in obj.data.uv_layers.active.data],
                separators=(",", ":"))
            obj["cpm_face_visibility_baseline"] = json.dumps(
                [not bool(getattr(face, "hide", False)) for face in obj.data.polygons],
                separators=(",", ":"))
            obj.data.update()
        except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
            self.report({"ERROR"}, "Could not apply per-face UV data: " + str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class CPMOffsetElementUV(Operator):
    bl_idname = "minecraft.offset_cpm_element_uv"
    bl_label = "Offset CPM Element UV"
    bl_options = {"REGISTER", "UNDO"}

    delta_u: IntProperty(name="U Offset (pixels)", default=0)
    delta_v: IntProperty(name="V Offset (pixels)", default=0)

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == "MESH" and obj.get("cpm_import_id")
                    and obj.data.uv_layers.active is not None)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=320)

    def execute(self, context):
        obj = context.active_object
        try:
            width, height = _skin_grid(context.scene)
        except (TypeError, ValueError, IndexError, OverflowError):
            width, height = 64, 64
        if width <= 0 or height <= 0:
            self.report({"ERROR"}, "CPM UV grid dimensions must be positive")
            return {"CANCELLED"}
        uv_data = obj.data.uv_layers.active.data
        du = float(self.delta_u) / width
        dv = float(self.delta_v) / height
        for loop in uv_data:
            loop.uv.x += du
            loop.uv.y -= dv
        obj.data.update()
        return {"FINISHED"}


class CPMTextureSheetsPanel(Panel):
    bl_label = "Texture Sheets and UV"
    bl_idname = "VIEW3D_PT_cpmproject_texture_sheets"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_appearance"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        images = _sheet_images(scene)
        settings = _read_json(scene.get("cpm_texture_settings", "{}"), {})
        for sheet, label, size_key, default_w, default_h in SHEETS:
            image = images.get(sheet)
            box = layout.box()
            box.label(text=label, icon="IMAGE_DATA")
            if image is None:
                box.label(text="No image loaded")
                continue
            width, height = int(image.size[0]), int(image.size[1])
            sheet_settings = settings.get(sheet, {})
            custom_grid = bool(sheet_settings.get("customGridSize", False)) if isinstance(sheet_settings, dict) else False
            source_name = str(scene.get("cpmproject_source_text", "CPMProject_Source_Config"))
            source_text = bpy.data.texts.get(source_name)
            try:
                config = json.loads(source_text.as_string()) if source_text else {}
            except (TypeError, ValueError):
                config = {}
            grid = config.get(size_key, {"x": default_w, "y": default_h})
            if not isinstance(grid, dict):
                grid = {"x": default_w, "y": default_h}
            box.label(text="Image: {} x {}".format(width, height))
            box.label(text="UV grid: {} x {}".format(grid.get("x", default_w), grid.get("y", default_h)))
            box.label(text="Custom grid: {}".format("Enabled" if custom_grid else "Disabled"))
            if width > MAX_TEXTURE_SIZE or height > MAX_TEXTURE_SIZE:
                box.label(text="Exceeds CPM 8192px limit", icon="ERROR")
            row = box.row(align=True)
            grid_op = row.operator(CPMEditTextureGrid.bl_idname, text="Edit UV Grid", icon="UV")
            grid_op.sheet = sheet
            image_op = row.operator(CPMOpenTextureSheet.bl_idname, text="Paint", icon="BRUSH_DATA")
            image_op.sheet = sheet
            uv_op = row.operator(CPMOpenTextureSheet.bl_idname, text="Edit UVs", icon="UV")
            uv_op.sheet = sheet
            uv_op.uv_edit = True
        selected = context.active_object
        if selected is not None and selected.type == "MESH" and selected.get("cpm_import_id"):
            layout.operator(CPMEditBoxUV.bl_idname, icon="UV")
            layout.operator(CPMOffsetElementUV.bl_idname, icon="TRANSFORM_MOVE")
            layout.separator()
            layout.prop(scene, "cpm_face_uv_direction", text="Face")
            row = layout.row(align=True)
            edit_op = row.operator(CPMEditFaceUV.bl_idname, text="Edit Face")
            edit_op.action = "EDIT"
            delete_op = row.operator(CPMEditFaceUV.bl_idname, text="", icon="TRASH")
            delete_op.action = "DELETE"
            copy_op = row.operator(CPMEditFaceUV.bl_idname, text="Copy to All")
            copy_op.action = "COPY_ALL"
            layout.label(text="Missing face entries are hidden in CPM.", icon="INFO")
        layout.operator(CPMValidateTextureSheets.bl_idname, icon="CHECKMARK")


CLASSES = (
    CPMValidateTextureSheets,
    CPMEditTextureGrid,
    CPMOpenTextureSheet,
    CPMEditBoxUV,
    CPMEditFaceUV,
    CPMOffsetElementUV,
    CPMTextureSheetsPanel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.cpm_face_uv_direction = EnumProperty(
        name="CPM UV Face",
        items=(
            ("west", "West", ""), ("south", "South", ""),
            ("east", "East", ""), ("north", "North", ""),
            ("down", "Down", ""), ("up", "Up", ""),
        ),
        default="north",
    )


def unregister():
    if hasattr(bpy.types.Scene, "cpm_face_uv_direction"):
        del bpy.types.Scene.cpm_face_uv_direction
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
