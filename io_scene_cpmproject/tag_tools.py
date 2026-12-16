"""Native CPM tag editor for item, block, entity and biome tags."""
import bpy
import json
import re
from bpy.types import Operator, Panel
from bpy.props import EnumProperty, StringProperty


_CATEGORIES = (
    ("items", "Items", "CPM item tags"),
    ("blocks", "Blocks", "CPM block tags"),
    ("entities", "Entities", "CPM entity tags"),
    ("biomes", "Biomes", "CPM biome tags"),
)


def _tag_items(self, context):
    if context is None or context.scene is None:
        return [("", "No tags", "")]
    category = getattr(context.scene, "cpm_tag_category", "items")
    try:
        tags = json.loads(context.scene.get("cpm_tags_" + category, "[]"))
    except (TypeError, ValueError):
        tags = []
    items = [(str(t.get("id")), str(t.get("id")), "") for t in tags
             if isinstance(t, dict) and isinstance(t.get("id"), str)]
    return items or [("", "No tags", "Create a tag to begin")]


def _read_tags(scene):
    category = getattr(scene, "cpm_tag_category", "items")
    try:
        tags = json.loads(scene.get("cpm_tags_" + category, "[]"))
    except (TypeError, ValueError) as exc:
        raise ValueError("The selected tag document contains invalid JSON") from exc
    if not isinstance(tags, list) or any(not isinstance(t, dict) for t in tags):
        raise ValueError("The selected tag document must contain a list of tag objects")
    return category, tags


def _write_tags(scene, category, tags):
    scene["cpm_tags_" + category] = json.dumps(tags, ensure_ascii=False, separators=(",", ":"))
    selected = getattr(scene, "cpm_tag_selected", "")
    if selected and not any(t.get("id") == selected for t in tags):
        scene.cpm_tag_selected = ""


def _valid_identifier(value):
    value = str(value or "").strip()
    if not value or value != value.lower() or value.startswith("/") or value.endswith("/"):
        return False
    if value.count(":") > 1:
        return False
    if ":" in value:
        namespace, path = value.split(":", 1)
    else:
        namespace, path = "model", value
    if not re.fullmatch(r"[a-z0-9_.-]+", namespace):
        return False
    if not re.fullmatch(r"[a-z0-9/._-]+", path):
        return False
    if any(part in ("", ".", "..") for part in path.split("/")):
        return False
    return True


class CPMTagCreate(Operator):
    bl_idname = "minecraft.create_cpm_tag"
    bl_label = "Create CPM Tag"
    bl_options = {"REGISTER", "UNDO"}

    tag_id: StringProperty(name="Tag ID", default="model:custom_tag", maxlen=256)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        self.layout.prop(self, "tag_id")

    def execute(self, context):
        if not _valid_identifier(self.tag_id):
            self.report({"ERROR"}, "Use a lowercase namespace:path identifier")
            return {"CANCELLED"}
        try:
            category, tags = _read_tags(context.scene)
            tag_id = self.tag_id.strip()
            if ":" not in tag_id:
                tag_id = "model:" + tag_id
            if any(t.get("id") == tag_id for t in tags):
                self.report({"ERROR"}, "That tag already exists")
                return {"CANCELLED"}
            tags.append({"id": tag_id, "elements": []})
            _write_tags(context.scene, category, tags)
            context.scene.cpm_tag_selected = tag_id
        except ValueError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class CPMTagDelete(Operator):
    bl_idname = "minecraft.delete_cpm_tag"
    bl_label = "Delete CPM Tag"
    bl_options = {"REGISTER", "UNDO"}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        try:
            category, tags = _read_tags(context.scene)
            selected = getattr(context.scene, "cpm_tag_selected", "")
            if not selected:
                raise ValueError("Select a tag first")
            updated = [t for t in tags if t.get("id") != selected]
            if len(updated) == len(tags):
                raise ValueError("Selected tag no longer exists")
            _write_tags(context.scene, category, updated)
        except ValueError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class CPMTagAddEntry(Operator):
    bl_idname = "minecraft.add_cpm_tag_entry"
    bl_label = "Add Tag Entry"
    bl_options = {"REGISTER", "UNDO"}

    element: StringProperty(name="Element ID", default="minecraft:stone", maxlen=256)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        self.layout.prop(self, "element")

    def execute(self, context):
        value = self.element.strip()
        if not _valid_identifier(value):
            self.report({"ERROR"}, "Use a lowercase namespace:path identifier")
            return {"CANCELLED"}
        try:
            category, tags = _read_tags(context.scene)
            selected = getattr(context.scene, "cpm_tag_selected", "")
            tag = next((t for t in tags if t.get("id") == selected), None)
            if tag is None:
                raise ValueError("Select a tag first")
            entries = tag.setdefault("elements", [])
            if not isinstance(entries, list):
                raise ValueError("Selected tag has malformed elements")
            if value not in entries:
                entries.append(value)
            _write_tags(context.scene, category, tags)
        except ValueError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class CPMTagRemoveEntry(Operator):
    bl_idname = "minecraft.remove_cpm_tag_entry"
    bl_label = "Remove Tag Entry"
    bl_options = {"REGISTER", "UNDO"}

    element: StringProperty()

    def execute(self, context):
        try:
            category, tags = _read_tags(context.scene)
            selected = getattr(context.scene, "cpm_tag_selected", "")
            tag = next((t for t in tags if t.get("id") == selected), None)
            if tag is None or not isinstance(tag.get("elements"), list):
                raise ValueError("Select a valid tag first")
            tag["elements"] = [v for v in tag["elements"] if v != self.element]
            _write_tags(context.scene, category, tags)
        except ValueError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class CPMTagPanel(Panel):
    bl_label = "CPM Tags"
    bl_idname = "VIEW3D_PT_cpmproject_tags"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_start"

    def draw(self, context):
        layout, scene = self.layout, context.scene
        layout.prop(scene, "cpm_tag_category")
        row = layout.row(align=True)
        row.prop(scene, "cpm_tag_selected", text="Tag")
        row.operator(CPMTagCreate.bl_idname, text="", icon="ADD")
        row.operator(CPMTagDelete.bl_idname, text="", icon="TRASH")
        selected = getattr(scene, "cpm_tag_selected", "")
        if not selected:
            layout.label(text="Select or create a tag", icon="INFO")
            return
        try:
            _category, tags = _read_tags(scene)
            tag = next((t for t in tags if t.get("id") == selected), None)
            if tag is None:
                layout.label(text="Selected tag is unavailable", icon="ERROR")
                return
            entries = tag.get("elements", [])
            if not isinstance(entries, list):
                layout.label(text="Tag entries are malformed", icon="ERROR")
                return
            layout.label(text="Entries: " + str(len(entries)))
            for value in entries:
                row = layout.row(align=True)
                row.label(text=str(value))
                op = row.operator(CPMTagRemoveEntry.bl_idname, text="", icon="X")
                op.element = str(value)
            layout.operator(CPMTagAddEntry.bl_idname, icon="ADD")
        except ValueError as exc:
            layout.label(text=str(exc), icon="ERROR")


_CLASSES = (CPMTagCreate, CPMTagDelete, CPMTagAddEntry, CPMTagRemoveEntry, CPMTagPanel)


def register():
    bpy.types.Scene.cpm_tag_category = EnumProperty(name="Tag Category", items=_CATEGORIES, default="items")
    bpy.types.Scene.cpm_tag_selected = EnumProperty(name="Selected Tag", items=_tag_items)
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
    if hasattr(bpy.types.Scene, "cpm_tag_selected"):
        del bpy.types.Scene.cpm_tag_selected
    if hasattr(bpy.types.Scene, "cpm_tag_category"):
        del bpy.types.Scene.cpm_tag_category
