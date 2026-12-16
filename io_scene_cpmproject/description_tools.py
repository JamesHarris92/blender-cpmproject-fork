"""CPM description and model-icon authoring controls."""
import array
import hashlib
import json
import os

import bpy
from bpy.props import FloatProperty, FloatVectorProperty, EnumProperty, StringProperty
from bpy.types import Operator, Panel
from bpy_extras.io_utils import ImportHelper


_COPY_PROTECTION = (
    ("normal", "Normal", "Normal CPM copy protection"),
    ("uuid_lock", "UUID Lock", "Lock the model to its owner UUID"),
    ("cloneable", "Cloneable", "Allow CPM model cloning"),
)
_COPY_INDEX = {value: index for index, (value, _label, _description) in enumerate(_COPY_PROTECTION)}


def _ensure_description_document(scene):
    try:
        mapping = json.loads(scene.get("cpm_editable_json_files", "{}"))
    except (TypeError, ValueError):
        mapping = {}
    if not isinstance(mapping, dict):
        mapping = {}
    if "description.json" in mapping and bpy.data.texts.get(mapping["description.json"]):
        return bpy.data.texts[mapping["description.json"]]
    document = {
        "name": str(scene.get("cpm_description_name", "")),
        "desc": str(scene.get("cpm_description_text", "")),
        "cam": {
            "zoom": float(scene.get("cpm_description_camera_zoom", 0.0) or 0.0),
            "look": dict(zip(("x", "y", "z"), list(scene.get("cpm_description_camera_look", (0, 0, 0))))),
            "pos": dict(zip(("x", "y", "z"), list(scene.get("cpm_description_camera_pos", (0, 0, 0))))),
            "copyProt": str(scene.get("cpm_description_copy_protection", "normal")),
        },
    }
    text = bpy.data.texts.new("CPM_Description")
    text.write(json.dumps(document, indent=2, ensure_ascii=False))
    mapping["description.json"] = text.name
    scene["cpm_editable_json_files"] = json.dumps(mapping, separators=(",", ":"))
    return text


def _sync_description_document(scene):
    text = _ensure_description_document(scene)
    try:
        document = json.loads(text.as_string())
    except (TypeError, ValueError) as exc:
        raise ValueError("description.json contains invalid JSON") from exc
    if not isinstance(document, dict):
        raise ValueError("description.json must contain a JSON object")
    document["name"] = str(scene.get("cpm_description_name", ""))
    document["desc"] = str(scene.get("cpm_description_text", ""))
    camera = document.setdefault("cam", {})
    if not isinstance(camera, dict):
        camera = {}
        document["cam"] = camera
    camera["zoom"] = float(scene.get("cpm_description_camera_zoom", 0.0) or 0.0)
    camera["copyProt"] = str(scene.get("cpm_description_copy_protection", "normal")).lower()
    for field in ("look", "pos"):
        values = list(scene.get("cpm_description_camera_" + field, (0.0, 0.0, 0.0)))
        if len(values) != 3:
            raise ValueError("Description camera vectors must contain three values")
        camera[field] = dict(zip(("x", "y", "z"), [float(v) for v in values]))
    text.clear()
    text.write(json.dumps(document, indent=2, ensure_ascii=False))
    return text


def _get_string(key):
    def getter(scene):
        return str(scene.get(key, ""))
    def setter(scene, value):
        _ensure_description_document(scene)
        scene[key] = str(value)
    return getter, setter


def _get_float(key):
    def getter(scene):
        try:
            return float(scene.get(key, 0.0))
        except (TypeError, ValueError):
            return 0.0
    def setter(scene, value):
        _ensure_description_document(scene)
        scene[key] = float(value)
    return getter, setter


def _get_vector(key):
    def getter(scene):
        try:
            value = list(scene.get(key, (0.0, 0.0, 0.0)))
            return tuple(float(value[i]) for i in range(3))
        except (TypeError, ValueError, IndexError):
            return (0.0, 0.0, 0.0)
    def setter(scene, value):
        _ensure_description_document(scene)
        scene[key] = [float(v) for v in value]
    return getter, setter


def _copy_protection_get(scene):
    value = str(scene.get("cpm_description_copy_protection", "normal")).lower()
    return _COPY_INDEX.get(value, 0)


def _copy_protection_set(scene, value):
    _ensure_description_document(scene)
    scene["cpm_description_copy_protection"] = _COPY_PROTECTION[int(value)][0]


class CPMOpenDescriptionJSON(Operator):
    bl_idname = "minecraft.open_cpm_description_json"
    bl_label = "Edit Full Description JSON"
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            text = _sync_description_document(context.scene)
        except ValueError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        area = context.area
        if area is None:
            self.report({"ERROR"}, "Open the CPM panel from a Blender editor area")
            return {"CANCELLED"}
        area.type = "TEXT_EDITOR"
        area.spaces.active.text = text
        return {"FINISHED"}


class CPMImportDescriptionIcon(Operator, ImportHelper):
    bl_idname = "minecraft.import_cpm_description_icon"
    bl_label = "Load CPM Model Icon"
    filename_ext = ".png"
    filter_glob: StringProperty(default="*.png", options={"HIDDEN"}, maxlen=255)

    def execute(self, context):
        image = None
        old_name = str(context.scene.get("cpm_desc_icon_image", "") or "")
        old_image = bpy.data.images.get(old_name) if old_name else None
        try:
            image = bpy.data.images.load(self.filepath, check_existing=False)
            if tuple(image.size) != (256, 256):
                bpy.data.images.remove(image)
                self.report({"ERROR"}, "CPM model icons must be exactly 256x256 pixels")
                return {"CANCELLED"}
            image.name = "desc_icon.png"
            image.pack()
            scene = context.scene
            scene["cpm_desc_icon_image"] = image.name
            scene["cpm_desc_icon_pixel_hash"] = ""
            scene["cpm_desc_icon_warning"] = ""
            scene["cpm_desc_icon_removed"] = False
            if old_image is not None and old_image != image and old_image.users == 0:
                bpy.data.images.remove(old_image)
            return {"FINISHED"}
        except Exception as exc:
            if image is not None and image.users == 0:
                bpy.data.images.remove(image)
            self.report({"ERROR"}, "Could not load CPM model icon: " + str(exc)[:200])
            return {"CANCELLED"}


class CPMRemoveDescriptionIcon(Operator):
    bl_idname = "minecraft.remove_cpm_description_icon"
    bl_label = "Remove CPM Model Icon"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        image_name = str(scene.get("cpm_desc_icon_image", "") or "")
        scene["cpm_desc_icon_image"] = ""
        scene["cpm_desc_icon_pixel_hash"] = ""
        scene["cpm_desc_icon_removed"] = True
        image = bpy.data.images.get(image_name) if image_name else None
        if image is not None and image.users == 0:
            bpy.data.images.remove(image)
        return {"FINISHED"}


class CPMOpenDescriptionIconEditor(Operator):
    bl_idname = "minecraft.open_cpm_description_icon"
    bl_label = "Edit CPM Model Icon"
    bl_options = {"REGISTER"}

    def execute(self, context):
        image_name = str(context.scene.get("cpm_desc_icon_image", "") or "")
        image = bpy.data.images.get(image_name) if image_name else None
        if image is None:
            self.report({"ERROR"}, "No CPM model icon is loaded")
            return {"CANCELLED"}
        if context.area is None:
            return {"CANCELLED"}
        context.area.type = "IMAGE_EDITOR"
        context.area.spaces.active.image = image
        return {"FINISHED"}


class CPMDescriptionPanel(Panel):
    bl_label = "Description and Icon"
    bl_idname = "VIEW3D_PT_cpmproject_description"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_start"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        box = layout.box()
        box.label(text="Model Description")
        box.prop(scene, "cpm_description_name_ui", text="Name")
        box.prop(scene, "cpm_description_text_ui", text="Description")
        box.prop(scene, "cpm_description_copy_protection_ui", text="Copy Protection")
        camera = box.box()
        camera.label(text="Preview Camera")
        camera.prop(scene, "cpm_description_camera_zoom_ui", text="Zoom")
        camera.prop(scene, "cpm_description_camera_look_ui", text="Look")
        camera.prop(scene, "cpm_description_camera_pos_ui", text="Position")
        box.operator(CPMOpenDescriptionJSON.bl_idname, icon="TEXT")

        icon_box = layout.box()
        icon_box.label(text="Model Icon (256x256)")
        image_name = str(scene.get("cpm_desc_icon_image", "") or "")
        image = bpy.data.images.get(image_name) if image_name else None
        if image is not None:
            icon_box.template_preview(image, show_buttons=False)
            icon_box.operator(CPMOpenDescriptionIconEditor.bl_idname, icon="IMAGE")
            icon_box.operator(CPMRemoveDescriptionIcon.bl_idname, icon="TRASH")
        else:
            icon_box.label(text="No model icon loaded", icon="INFO")
        icon_box.operator(CPMImportDescriptionIcon.bl_idname, icon="FILE_IMAGE")
        warning = str(scene.get("cpm_desc_icon_warning", "") or "")
        if warning:
            icon_box.label(text=warning, icon="ERROR")


CLASSES = (
    CPMOpenDescriptionJSON,
    CPMImportDescriptionIcon,
    CPMRemoveDescriptionIcon,
    CPMOpenDescriptionIconEditor,
    CPMDescriptionPanel,
)


def register():
    name_get, name_set = _get_string("cpm_description_name")
    text_get, text_set = _get_string("cpm_description_text")
    zoom_get, zoom_set = _get_float("cpm_description_camera_zoom")
    look_get, look_set = _get_vector("cpm_description_camera_look")
    pos_get, pos_set = _get_vector("cpm_description_camera_pos")
    bpy.types.Scene.cpm_description_name_ui = StringProperty(
        name="Model Name", get=name_get, set=name_set, maxlen=256)
    bpy.types.Scene.cpm_description_text_ui = StringProperty(
        name="Description", get=text_get, set=text_set, maxlen=65535)
    bpy.types.Scene.cpm_description_copy_protection_ui = EnumProperty(
        name="Copy Protection", items=_COPY_PROTECTION,
        get=_copy_protection_get, set=_copy_protection_set)
    bpy.types.Scene.cpm_description_camera_zoom_ui = FloatProperty(
        name="Camera Zoom", get=zoom_get, set=zoom_set, precision=3)
    bpy.types.Scene.cpm_description_camera_look_ui = FloatVectorProperty(
        name="Camera Look", size=3, subtype="XYZ", get=look_get, set=look_set)
    bpy.types.Scene.cpm_description_camera_pos_ui = FloatVectorProperty(
        name="Camera Position", size=3, subtype="XYZ", get=pos_get, set=pos_set)
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    for name in (
        "cpm_description_name_ui", "cpm_description_text_ui",
        "cpm_description_copy_protection_ui", "cpm_description_camera_zoom_ui",
        "cpm_description_camera_look_ui", "cpm_description_camera_pos_ui",
    ):
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
