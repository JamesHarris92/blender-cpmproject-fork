"""Native Blender authoring controls for CPM animated texture regions."""
import json

import bpy
from bpy.props import (
    BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty,
)
from bpy.types import Operator, Panel, PropertyGroup, UIList


_LOADING = False

_SHEETS = (
    ("skin", "Skin", "Player skin texture sheet"),
    ("list_icon", "List Icon", "Player-list icon texture sheet"),
    ("cape", "Cape", "Cape texture sheet"),
    ("elytra", "Elytra", "Elytra texture sheet"),
)


def _safe_int(value):
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError, OverflowError):
        return 0


def _vec2(value):
    if isinstance(value, dict):
        return int(value.get("x", 0)), int(value.get("y", 0))
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        return int(value[0]), int(value[1])
    return 0, 0


def _texture_settings(scene):
    try:
        data = json.loads(scene.get("cpm_texture_settings", "{}"))
    except (TypeError, ValueError):
        data = {}
    return data if isinstance(data, dict) else {}


def _sheet_image(scene, sheet):
    if sheet == "skin":
        name = str(scene.get("cpmproject_skin_image", "") or "")
    else:
        try:
            names = json.loads(scene.get("cpm_texture_images", "{}"))
        except (TypeError, ValueError):
            names = {}
        name = str(names.get(sheet, "") or "") if isinstance(names, dict) else ""
    return bpy.data.images.get(name) if name else None


def _refresh_previews(scene):
    try:
        from . import import_cpmproject
        texture_images = json.loads(scene.get("cpm_texture_images", "{}"))
        if not isinstance(texture_images, dict):
            texture_images = {}
        texture_materials = {}
        skin_material = bpy.data.materials.get("skin")
        if skin_material is not None:
            texture_materials["skin"] = skin_material
        for sheet in texture_images:
            material = bpy.data.materials.get("CPM_" + str(sheet))
            if material is not None:
                texture_materials[str(sheet)] = material
        was_enabled = bool(getattr(scene, "cpm_texture_animation_preview", False))
        import_cpmproject.set_cpm_texture_animation_preview(scene, False)
        import_cpmproject.setup_cpm_texture_animation_previews(
            scene, texture_materials, texture_images)
        if was_enabled:
            import_cpmproject.set_cpm_texture_animation_preview(scene, True)
    except (AttributeError, KeyError, TypeError, ValueError, RuntimeError):
        pass


def _region_updated(self, context):
    if _LOADING or context is None or context.scene is None:
        return
    sync_to_scene(context.scene)
    _refresh_previews(context.scene)


def load_from_scene(scene):
    """Populate the Blender collection from CPM config.json texture.anim arrays."""
    global _LOADING
    _LOADING = True
    try:
        collection = scene.cpm_texture_animations
        while len(collection):
            collection.remove(len(collection) - 1)
        settings = _texture_settings(scene)
        for sheet, label, _description in _SHEETS:
            sheet_data = settings.get(sheet, {})
            if not isinstance(sheet_data, dict):
                continue
            animations = sheet_data.get("anim", [])
            if not isinstance(animations, list):
                continue
            for index, raw in enumerate(animations):
                if not isinstance(raw, dict):
                    continue
                item = collection.add()
                item.sheet = sheet
                item.region_name = "{} Region {}".format(label, index + 1)
                item.frame_time = _safe_int(raw.get("frameTime", 0))
                item.frame_count = _safe_int(raw.get("frameCount", 0))
                item.start_x, item.start_y = _vec2(raw.get("start", {}))
                item.size_x, item.size_y = _vec2(raw.get("size", {}))
                item.from_x, item.from_y = _vec2(raw.get("from", {}))
                item.horizontal = bool(raw.get("anX", False))
                item.interpolate = bool(raw.get("interpolate", False))
                item.source_json = json.dumps(raw, separators=(",", ":"), ensure_ascii=False)
        scene.cpm_texture_anim_index = min(
            scene.cpm_texture_anim_index, max(0, len(collection) - 1))
    finally:
        _LOADING = False


def sync_to_scene(scene):
    """Write Blender region controls back into texture settings, preserving unknown keys."""
    settings = _texture_settings(scene)
    for sheet, _label, _description in _SHEETS:
        sheet_data = settings.get(sheet, {})
        if not isinstance(sheet_data, dict):
            sheet_data = {}
        regions = []
        for item in scene.cpm_texture_animations:
            if item.sheet != sheet:
                continue
            try:
                raw = json.loads(item.source_json or "{}")
            except (TypeError, ValueError):
                raw = {}
            if not isinstance(raw, dict):
                raw = {}
            raw.update({
                "frameTime": int(item.frame_time),
                "frameCount": int(item.frame_count),
                "anX": bool(item.horizontal),
                "interpolate": bool(item.interpolate),
            })
            for key, x, y in (
                ("start", item.start_x, item.start_y),
                ("size", item.size_x, item.size_y),
                ("from", item.from_x, item.from_y),
            ):
                vector = raw.get(key, {})
                if not isinstance(vector, dict):
                    vector = {}
                vector["x"] = int(x)
                vector["y"] = int(y)
                raw[key] = vector
            regions.append(raw)
        if regions or "anim" in sheet_data:
            sheet_data["anim"] = regions
        if sheet_data or sheet in settings:
            settings[sheet] = sheet_data
    scene["cpm_texture_settings"] = json.dumps(
        settings, separators=(",", ":"), ensure_ascii=False)


def _validate_region(scene, item):
    if item.size_x <= 0 or item.size_y <= 0:
        return "Region size must be greater than zero."
    if item.frame_count < 0 or item.frame_time < 0:
        return "Frame count and frame time cannot be negative."
    image = _sheet_image(scene, item.sheet)
    if image is None:
        return "No image is loaded for this sheet; coordinates are retained."
    width, height = int(image.size[0]), int(image.size[1])
    if item.start_x + item.size_x > width or item.start_y + item.size_y > height:
        return "Display region extends beyond the {}x{} sheet.".format(width, height)
    source_width = item.size_x * (item.frame_count if item.horizontal else 1)
    source_height = item.size_y * (1 if item.horizontal else item.frame_count)
    if item.frame_count > 0 and (
        item.from_x + source_width > width or item.from_y + source_height > height
    ):
        return "Animation source strip extends beyond the {}x{} sheet.".format(width, height)
    if item.frame_count > 0:
        overlap = (
            item.start_x < item.from_x + source_width
            and item.start_x + item.size_x > item.from_x
            and item.start_y < item.from_y + source_height
            and item.start_y + item.size_y > item.from_y
        )
        if overlap:
            return "Display region overlaps its animation source strip."
    if item.frame_count == 0 or item.frame_time == 0:
        return "Preview is disabled until both frame count and frame time are non-zero."
    return ""


class CPMAnimatedTextureRegion(PropertyGroup):
    sheet: EnumProperty(name="Sheet", items=_SHEETS, default="skin", update=_region_updated)
    region_name: StringProperty(name="Region Name", default="Animated Region", maxlen=128, update=_region_updated)
    start_x: IntProperty(name="X", default=0, min=0, update=_region_updated)
    start_y: IntProperty(name="Y", default=0, min=0, update=_region_updated)
    size_x: IntProperty(name="Width", default=0, min=0, update=_region_updated)
    size_y: IntProperty(name="Height", default=0, min=0, update=_region_updated)
    from_x: IntProperty(name="Source X", default=0, min=0, update=_region_updated)
    from_y: IntProperty(name="Source Y", default=0, min=0, update=_region_updated)
    frame_time: IntProperty(name="Frame Time (ms)", default=0, min=0, update=_region_updated)
    frame_count: IntProperty(name="Frame Count", default=0, min=0, update=_region_updated)
    horizontal: BoolProperty(name="Horizontal Strip", default=False, update=_region_updated)
    interpolate: BoolProperty(name="Interpolate Frames", default=False, update=_region_updated)
    source_json: StringProperty(options={"HIDDEN"}, default="")


class CPM_UL_AnimatedTextureRegions(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index=0, flt_flag=0):
        if self.layout_type in {"DEFAULT", "COMPACT"}:
            layout.label(text=item.region_name or "Animated Region", icon="TEXTURE")
            layout.label(text=item.sheet.replace("_", " ").title())
        else:
            layout.label(text="", icon="TEXTURE")


class CPMAddAnimatedTextureRegion(Operator):
    bl_idname = "minecraft.add_cpm_animated_texture_region"
    bl_label = "Add Animated Region"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        global _LOADING
        scene = context.scene
        _LOADING = True
        try:
            item = scene.cpm_texture_animations.add()
            item.sheet = scene.cpm_texture_anim_sheet
            count = sum(1 for region in scene.cpm_texture_animations if region.sheet == item.sheet)
            item.region_name = "{} Region {}".format(item.sheet.replace("_", " ").title(), count)
            item.source_json = "{}"
            scene.cpm_texture_anim_index = len(scene.cpm_texture_animations) - 1
        finally:
            _LOADING = False
        sync_to_scene(scene)
        _refresh_previews(scene)
        return {"FINISHED"}


class CPMRemoveAnimatedTextureRegion(Operator):
    bl_idname = "minecraft.remove_cpm_animated_texture_region"
    bl_label = "Remove Animated Region"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        scene = context.scene
        return bool(scene.cpm_texture_animations) and scene.cpm_texture_anim_index < len(scene.cpm_texture_animations)

    def execute(self, context):
        scene = context.scene
        scene.cpm_texture_animations.remove(scene.cpm_texture_anim_index)
        scene.cpm_texture_anim_index = min(
            scene.cpm_texture_anim_index, max(0, len(scene.cpm_texture_animations) - 1))
        sync_to_scene(scene)
        _refresh_previews(scene)
        return {"FINISHED"}


class CPMMoveAnimatedTextureRegion(Operator):
    bl_idname = "minecraft.move_cpm_animated_texture_region"
    bl_label = "Move Animated Region"
    bl_options = {"REGISTER", "UNDO"}

    direction: EnumProperty(
        name="Direction",
        items=(("UP", "Up", ""), ("DOWN", "Down", "")),
        default="UP",
    )

    @classmethod
    def poll(cls, context):
        scene = context.scene
        return bool(scene.cpm_texture_animations) and scene.cpm_texture_anim_index < len(scene.cpm_texture_animations)

    def execute(self, context):
        scene = context.scene
        index = scene.cpm_texture_anim_index
        target = index - 1 if self.direction == "UP" else index + 1
        if target < 0 or target >= len(scene.cpm_texture_animations):
            return {"CANCELLED"}
        scene.cpm_texture_animations.move(index, target)
        scene.cpm_texture_anim_index = target
        sync_to_scene(scene)
        _refresh_previews(scene)
        return {"FINISHED"}


class CPMOpenTextureSheetEditor(Operator):
    bl_idname = "minecraft.open_cpm_animated_texture_sheet"
    bl_label = "Open Texture Sheet in Image Editor"
    bl_options = {"REGISTER"}

    def execute(self, context):
        image = _sheet_image(context.scene, context.scene.cpm_texture_anim_sheet)
        if image is None:
            self.report({"ERROR"}, "No image is loaded for the selected texture sheet")
            return {"CANCELLED"}
        if context.area is None:
            return {"CANCELLED"}
        context.area.type = "IMAGE_EDITOR"
        context.area.spaces.active.image = image
        return {"FINISHED"}


class CPMAnimatedTexturePanel(Panel):
    bl_label = "Animated Texture Regions"
    bl_idname = "VIEW3D_PT_cpmproject_animated_textures"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_appearance"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        layout.prop(scene, "cpm_texture_anim_sheet", text="Sheet")
        row = layout.row()
        row.template_list(
            "CPM_UL_AnimatedTextureRegions", "",
            scene, "cpm_texture_animations",
            scene, "cpm_texture_anim_index", rows=3)
        controls = row.column(align=True)
        controls.operator(CPMAddAnimatedTextureRegion.bl_idname, text="", icon="ADD")
        controls.operator(CPMRemoveAnimatedTextureRegion.bl_idname, text="", icon="REMOVE")
        controls.separator()
        up = controls.operator(CPMMoveAnimatedTextureRegion.bl_idname, text="", icon="TRIA_UP")
        up.direction = "UP"
        down = controls.operator(CPMMoveAnimatedTextureRegion.bl_idname, text="", icon="TRIA_DOWN")
        down.direction = "DOWN"

        if not scene.cpm_texture_animations or scene.cpm_texture_anim_index >= len(scene.cpm_texture_animations):
            return
        item = scene.cpm_texture_animations[scene.cpm_texture_anim_index]
        box = layout.box()
        box.prop(item, "region_name")
        box.prop(item, "sheet")
        image = _sheet_image(scene, item.sheet)
        if image is not None:
            box.label(text="Sheet size: {} x {}".format(int(image.size[0]), int(image.size[1])))
            box.template_preview(image, show_buttons=False)
            box.operator(CPMOpenTextureSheetEditor.bl_idname, icon="IMAGE")
        else:
            box.label(text="No image loaded for this sheet", icon="INFO")
        box.label(text="Display Region")
        row = box.row(align=True)
        row.prop(item, "start_x")
        row.prop(item, "start_y")
        row = box.row(align=True)
        row.prop(item, "size_x")
        row.prop(item, "size_y")
        box.label(text="Animation Source")
        row = box.row(align=True)
        row.prop(item, "from_x")
        row.prop(item, "from_y")
        box.prop(item, "horizontal")
        box.prop(item, "frame_count")
        box.prop(item, "frame_time")
        box.prop(item, "interpolate")
        warning = _validate_region(scene, item)
        if warning:
            box.label(text=warning, icon="ERROR")


CLASSES = (
    CPMAnimatedTextureRegion,
    CPM_UL_AnimatedTextureRegions,
    CPMAddAnimatedTextureRegion,
    CPMRemoveAnimatedTextureRegion,
    CPMMoveAnimatedTextureRegion,
    CPMOpenTextureSheetEditor,
    CPMAnimatedTexturePanel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.cpm_texture_animations = CollectionProperty(type=CPMAnimatedTextureRegion)
    bpy.types.Scene.cpm_texture_anim_index = IntProperty(name="Active Animated Region", default=0, min=0)
    bpy.types.Scene.cpm_texture_anim_sheet = EnumProperty(name="Texture Sheet", items=_SHEETS, default="skin")


def unregister():
    for name in ("cpm_texture_animations", "cpm_texture_anim_index", "cpm_texture_anim_sheet"):
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    for cls in reversed(CLASSES):
        if hasattr(cls, "bl_rna"):
            try:
                bpy.utils.unregister_class(cls)
            except RuntimeError:
                pass
