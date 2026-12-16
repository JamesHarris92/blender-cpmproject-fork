"""Blender-native CPM model hierarchy browser."""
import bpy
from bpy.props import StringProperty
from bpy.types import Operator, Panel


class CPMSelectTreeElement(Operator):
    bl_idname = "minecraft.select_cpm_tree_element"
    bl_label = "Select CPM Element"
    bl_options = {"REGISTER", "UNDO"}

    object_name: StringProperty(name="Object", options={"HIDDEN"})

    def execute(self, context):
        obj = context.scene.objects.get(self.object_name)
        if obj is None or not obj.get("cpm_import_id"):
            self.report({"ERROR"}, "The CPM element no longer exists")
            return {"CANCELLED"}
        for selected in list(context.selected_objects):
            selected.select_set(False)
        try:
            obj.hide_set(False)
        except (AttributeError, RuntimeError):
            pass
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {"FINISHED"}


def _order_key(obj, key):
    if key not in obj:
        return (1, obj.name)
    try:
        return (0, int(obj.get(key, 0)))
    except (TypeError, ValueError, OverflowError):
        return (2, obj.name)


def _children(obj, import_id):
    return sorted(
        (child for child in obj.children
         if child.get("cpm_import_id") == import_id
         and "cpm_source_json" in child),
        key=lambda child: _order_key(child, "cpm_index"),
    )


def _draw_element(layout, obj, import_id, depth=0, visited=None):
    if visited is None:
        visited = set()
    pointer = obj.as_pointer()
    if pointer in visited:
        return
    visited.add(pointer)
    row = layout.row(align=True)
    if depth:
        row.separator(factor=min(depth, 8))
    icon = "EMPTY_DATA" if "cpm_root_index" in obj else "OUTLINER_OB_MESH"
    label = str(obj.get("cpm_name", obj.name))
    op = row.operator(CPMSelectTreeElement.bl_idname, text=label, icon=icon, emboss=True)
    op.object_name = obj.name
    if obj.hide_get():
        row.label(text="", icon="HIDE_ON")
    if bool(obj.get("cpm_locked", obj.get("cpm_root_locked", False))):
        row.label(text="", icon="DECORATE_LOCKED")
    for child in _children(obj, import_id):
        _draw_element(layout, child, import_id, depth + 1, visited)


class CPMModelTreePanel(Panel):
    bl_label = "Model Tree"
    bl_idname = "VIEW3D_PT_cpmproject_model_tree"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_model"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        import_id = str(context.scene.get("cpm_import_id", ""))
        return bool(import_id and any(
            obj.get("cpm_import_id") == import_id and "cpm_root_index" in obj
            for obj in context.scene.objects
        ))

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        import_id = str(scene.get("cpm_import_id", ""))
        roots = sorted(
            (obj for obj in scene.objects
             if obj.get("cpm_import_id") == import_id and "cpm_root_index" in obj),
            key=lambda obj: _order_key(obj, "cpm_root_index"),
        )
        if not roots:
            layout.label(text="No CPM roots found", icon="INFO")
            return
        visited = set()
        for root in roots:
            _draw_element(layout, root, import_id, visited=visited)
        layout.separator()
        active = context.active_object
        if active is not None and active.get("cpm_import_id") == import_id:
            layout.label(text="Active: " + str(active.get("cpm_name", active.name)))


CLASSES = (
    CPMSelectTreeElement,
    CPMModelTreePanel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
