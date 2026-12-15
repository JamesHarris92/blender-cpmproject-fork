"""Native CPM child item-renderer slot authoring."""
import json

import bpy
from bpy.props import EnumProperty
from bpy.types import Operator


SLOTS = (
    ("left_hand", "Left Hand", "Attach to the left hand"),
    ("right_hand", "Right Hand", "Attach to the right hand"),
    ("head", "Head", "Attach to the head"),
    ("any_slot", "Any Slot", "Allow any item slot"),
    ("tool_slot", "Tool Slot", "Use the tool slot"),
    ("left_shoulder", "Left Shoulder", "Attach a left-shoulder parrot"),
    ("right_shoulder", "Right Shoulder", "Attach a right-shoulder parrot"),
    ("api_slot", "API Slot", "Use the CPM API slot"),
)


class CPMSetItemRenderer(Operator):
    bl_idname = "minecraft.set_cpm_item_renderer"
    bl_label = "Set CPM Item Renderer"
    bl_options = {"REGISTER", "UNDO"}

    slot: EnumProperty(
        name="Item Renderer Slot",
        items=(
            ("NONE", "None", "Remove the itemRenderer property"),
            ("KEEP", "Keep Existing", "Preserve an unrecognized existing value"),
        ) + SLOTS,
        default="NONE",
    )

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.get("cpm_import_id") and "cpm_source_json" in obj)

    def invoke(self, context, event):
        obj = context.active_object
        current = str(obj.get("cpm_item_renderer", "") or "")
        known = {item[0] for item in SLOTS}
        if not current:
            self.slot = "NONE"
        elif current.lower() in known:
            self.slot = current.lower()
        else:
            self.slot = "KEEP"
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        self.layout.prop(self, "slot")
        if self.slot == "KEEP":
            self.layout.label(text="The existing unrecognized value will be preserved.", icon="INFO")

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
        if self.slot == "KEEP":
            return {"FINISHED"}
        if self.slot == "NONE":
            source.pop("itemRenderer", None)
            obj["cpm_item_renderer"] = ""
        else:
            if self.slot not in {item[0] for item in SLOTS}:
                self.report({"ERROR"}, "Unsupported CPM item renderer slot")
                return {"CANCELLED"}
            current = str(obj.get("cpm_item_renderer", "") or "")
            original = source.get("itemRenderer")
            value = original if current.lower() == self.slot and isinstance(original, str) else self.slot
            source["itemRenderer"] = value
            obj["cpm_item_renderer"] = value
        obj["cpm_source_json"] = json.dumps(
            source, separators=(",", ":"), ensure_ascii=False)
        return {"FINISHED"}


CLASSES = (CPMSetItemRenderer,)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
