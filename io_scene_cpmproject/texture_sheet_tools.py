"""CPM 0.6.28 editable texture-sheet validation and Blender image-editor access."""
import json

import bpy
from bpy.props import EnumProperty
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
        from . import export_cpmproject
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


class CPMOpenTextureSheet(Operator):
    bl_idname = "minecraft.open_cpm_texture_sheet"
    bl_label = "Open CPM Texture Sheet in Image Editor"
    bl_options = {"REGISTER"}

    sheet: EnumProperty(
        name="Texture Sheet",
        items=tuple((key, label, "") for key, label, _size, _w, _h in SHEETS),
        default="skin",
    )

    def execute(self, context):
        image = _sheet_images(context.scene).get(self.sheet)
        if image is None:
            self.report({"ERROR"}, "No {} texture image is loaded".format(self.sheet))
            return {"CANCELLED"}
        if context.area is None:
            self.report({"ERROR"}, "Open this command from a Blender editor area")
            return {"CANCELLED"}
        context.area.type = "IMAGE_EDITOR"
        context.area.spaces.active.image = image
        return {"FINISHED"}


class CPMTextureSheetsPanel(Panel):
    bl_label = "Texture Sheets and UV"
    bl_idname = "VIEW3D_PT_cpmproject_texture_sheets"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM"
    bl_parent_id = "VIEW3D_PT_cpmproject_tools"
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
            row = box.row()
            op = row.operator(CPMOpenTextureSheet.bl_idname, text="Edit Image", icon="IMAGE")
            op.sheet = sheet
        layout.operator(CPMValidateTextureSheets.bl_idname, icon="CHECKMARK")


CLASSES = (
    CPMValidateTextureSheets,
    CPMOpenTextureSheet,
    CPMTextureSheetsPanel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
