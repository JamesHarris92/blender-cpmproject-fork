"""CPM rig generation and custom bone assignment.

CPM stores animation as per-element transform components, not arbitrary armature
deformation. This module creates Blender authoring rigs that drive the existing
CPM element objects through Child Of constraints; a later bake step converts
evaluated transforms back into the existing Action/component pipeline.
"""
import bpy
from bpy.props import EnumProperty
from bpy.types import Operator, Panel
from mathutils import Matrix


RIG_CONSTRAINT_PREFIX = "CPM Rig: "


def _active_import_id(context):
    return str(context.scene.get("cpm_import_id", ""))


def _is_cpm_element(obj, import_id):
    if not import_id or str(obj.get("cpm_import_id", "")) != import_id:
        return False
    return "cpm_root_index" in obj or "cpm_store_id" in obj


def _bone_name_for_object(obj):
    name = str(obj.get("cpm_name", obj.name)).strip() or obj.name
    return name[:50]


def _create_bone(armature_data, obj):
    name = _bone_name_for_object(obj)
    bone = armature_data.edit_bones.new(name)
    bone.matrix = obj.matrix_world.copy()
    dimensions = getattr(obj, "dimensions", None)
    length = max(0.15, max(dimensions) * 0.35) if dimensions else 0.25
    bone.length = length
    bone.use_deform = False
    return bone


def _bind_object_to_bone(obj, rig, bone_name):
    pose_bone = rig.pose.bones.get(bone_name)
    if pose_bone is None:
        raise ValueError("Rig bone does not exist: " + bone_name)
    for old in list(obj.constraints):
        if old.name == RIG_CONSTRAINT_PREFIX + bone_name:
            obj.constraints.remove(old)
    bpy.context.view_layer.update()
    bone_world = rig.matrix_world @ pose_bone.matrix
    constraint = obj.constraints.new("CHILD_OF")
    constraint.name = RIG_CONSTRAINT_PREFIX + bone_name
    constraint.target = rig
    constraint.subtarget = bone_name
    constraint.inverse_matrix = bone_world.inverted_safe() @ obj.matrix_world.copy()
    obj["cpm_rig_object"] = rig.name
    obj["cpm_rig_bone"] = bone_name
    return constraint


def _new_rig(context, name, import_id, mode):
    data = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, data)
    context.scene.collection.objects.link(rig)
    rig.matrix_world = Matrix.Identity(4)
    rig["cpm_rig_generated"] = True
    rig["cpm_rig_import_id"] = import_id
    rig["cpm_rig_mode"] = mode
    return rig


class CPMGenerateRigFromHierarchy(Operator):
    bl_idname = "minecraft.generate_cpm_rig"
    bl_label = "Generate Rig from Model Hierarchy"
    bl_description = "Create one Blender bone per CPM root/part and preserve the existing parent hierarchy"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        import_id = _active_import_id(context)
        if not import_id:
            self.report({"ERROR"}, "Open or create a CPM project first")
            return {"CANCELLED"}
        if any(obj.get("cpm_rig_generated") and obj.get("cpm_rig_import_id") == import_id
               for obj in context.scene.objects):
            self.report({"ERROR"}, "A generated rig already exists for this project")
            return {"CANCELLED"}
        elements = [obj for obj in context.scene.objects if _is_cpm_element(obj, import_id)]
        if not elements:
            self.report({"ERROR"}, "No CPM root or child elements were found")
            return {"CANCELLED"}

        if context.object and context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        rig = _new_rig(context, "CPM Auto Rig", import_id, "AUTO")
        bpy.ops.object.select_all(action="DESELECT")
        rig.select_set(True)
        context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")

        bone_by_object = {}
        for obj in elements:
            bone = _create_bone(rig.data, obj)
            bone_by_object[obj.name] = bone.name
            if "cpm_store_id" in obj:
                bone["cpm_store_id"] = int(obj["cpm_store_id"])
            if "cpm_root_index" in obj:
                bone["cpm_root_index"] = int(obj["cpm_root_index"])
            bone["cpm_target_object"] = obj.name

        for obj in elements:
            bone = rig.data.edit_bones[bone_by_object[obj.name]]
            if obj.parent and obj.parent.name in bone_by_object:
                bone.parent = rig.data.edit_bones[bone_by_object[obj.parent.name]]
                bone.use_connect = False
                bone.matrix = obj.matrix_world.copy()

        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.context.view_layer.update()
        bound = 0
        failures = []
        for obj in elements:
            bone_name = bone_by_object[obj.name]
            try:
                _bind_object_to_bone(obj, rig, bone_name)
                bound += 1
            except (RuntimeError, TypeError, ValueError) as exc:
                failures.append(obj.name + ": " + str(exc))

        self.report({"INFO"}, "Generated {} bones; linked {} CPM parts".format(len(bone_by_object), bound))
        if failures:
            self.report({"WARNING"}, "{} part(s) could not be linked".format(len(failures)))
        return {"FINISHED"}


class CPMCreateCustomRig(Operator):
    bl_idname = "minecraft.create_cpm_custom_rig"
    bl_label = "Create Custom Rig"
    bl_description = "Create an empty armature for a hand-built CPM control rig"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        import_id = _active_import_id(context)
        if not import_id:
            self.report({"ERROR"}, "Open or create a CPM project first")
            return {"CANCELLED"}
        if context.object and context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        rig = _new_rig(context, "CPM Custom Rig", import_id, "CUSTOM")
        bpy.ops.object.select_all(action="DESELECT")
        rig.select_set(True)
        context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        self.report({"INFO"}, "Create bones, exit Edit Mode, then assign CPM parts to bones")
        return {"FINISHED"}


def _bone_items(self, context):
    rig = context.active_object if context else None
    if rig is None or rig.type != "ARMATURE":
        return [("", "No active armature", "Select a CPM armature first")]
    return [(bone.name, bone.name, "Assign selected CPM parts to " + bone.name)
            for bone in rig.data.bones]


class CPMAssignPartsToRigBone(Operator):
    bl_idname = "minecraft.assign_cpm_parts_to_bone"
    bl_label = "Assign Selected Parts to Bone"
    bl_description = "Drive selected CPM parts from a bone in the active custom rig"
    bl_options = {"REGISTER", "UNDO"}

    bone_name: EnumProperty(name="Rig Bone", items=_bone_items)

    @classmethod
    def poll(cls, context):
        return bool(context.active_object and context.active_object.type == "ARMATURE")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=360)

    def execute(self, context):
        rig = context.active_object
        import_id = _active_import_id(context)
        if rig.get("cpm_rig_import_id") != import_id:
            self.report({"ERROR"}, "The active armature does not belong to this CPM project")
            return {"CANCELLED"}
        if not rig.data.bones.get(self.bone_name):
            self.report({"ERROR"}, "Choose an existing rig bone")
            return {"CANCELLED"}
        parts = [obj for obj in context.selected_objects
                 if obj != rig and _is_cpm_element(obj, import_id)]
        if not parts:
            self.report({"ERROR"}, "Select one or more CPM parts as well as the active armature")
            return {"CANCELLED"}
        for obj in parts:
            try:
                _bind_object_to_bone(obj, rig, self.bone_name)
            except (RuntimeError, TypeError, ValueError) as exc:
                self.report({"WARNING"}, obj.name + ": " + str(exc))
        self.report({"INFO"}, "Assigned {} CPM part(s) to {}".format(len(parts), self.bone_name))
        return {"FINISHED"}


class CPMRemoveRigLinks(Operator):
    bl_idname = "minecraft.remove_cpm_rig_links"
    bl_label = "Remove Rig Links"
    bl_description = "Remove generated CPM bone constraints from selected model parts"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        removed = 0
        for obj in context.selected_objects:
            for constraint in list(obj.constraints):
                if constraint.name.startswith(RIG_CONSTRAINT_PREFIX):
                    obj.constraints.remove(constraint)
                    removed += 1
            for key in ("cpm_rig_object", "cpm_rig_bone"):
                if key in obj:
                    del obj[key]
        self.report({"INFO"}, "Removed {} rig link(s)".format(removed))
        return {"FINISHED"}


class CPMRiggingPanel(Panel):
    bl_label = "Rig Builder"
    bl_idname = "VIEW3D_PT_cpm_rig_builder"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_rigging"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.label(text="Automatic rig follows the CPM parent hierarchy.")
        layout.operator("minecraft.generate_cpm_rig", icon="ARMATURE_DATA")
        layout.separator()
        layout.label(text="Custom rig: create bones, then assign selected parts.")
        layout.operator("minecraft.create_cpm_custom_rig", icon="BONE_DATA")
        layout.operator("minecraft.assign_cpm_parts_to_bone", icon="CONSTRAINT_BONE")
        layout.separator()
        layout.operator("minecraft.remove_cpm_rig_links", icon="UNLINKED")
        layout.label(text="CPM export stores per-part transforms, not arbitrary skinning.")
        layout.label(text="Rig animation baking is the next integration step.")


CLASSES = (
    CPMGenerateRigFromHierarchy,
    CPMCreateCustomRig,
    CPMAssignPartsToRigBone,
    CPMRemoveRigLinks,
    CPMRiggingPanel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
