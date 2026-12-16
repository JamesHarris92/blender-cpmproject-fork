"""CPM rig generation and custom bone assignment.

CPM stores animation as per-element transform components, not arbitrary armature
deformation. This module creates Blender authoring rigs that drive the existing
CPM element objects through Child Of constraints; a later bake step converts
evaluated transforms back into the existing Action/component pipeline.
"""
import bpy
import json
import math
from bpy.props import EnumProperty, PointerProperty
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


def _bind_object_to_bone(obj, rig, bone_name, preserve_world=None):
    """Bind a CPM object without changing its evaluated rest-pose placement."""
    pose_bone = rig.pose.bones.get(bone_name)
    if pose_bone is None:
        raise ValueError("Rig bone does not exist: " + bone_name)

    context = bpy.context
    context.view_layer.update()
    depsgraph = context.evaluated_depsgraph_get()
    if preserve_world is None:
        preserve_world = obj.evaluated_get(depsgraph).matrix_world.copy()
    else:
        preserve_world = preserve_world.copy()

    for old in list(obj.constraints):
        if old.name.startswith(RIG_CONSTRAINT_PREFIX):
            obj.constraints.remove(old)

    context.view_layer.update()
    bone_world = rig.matrix_world @ pose_bone.matrix
    constraint = obj.constraints.new("CHILD_OF")
    constraint.name = RIG_CONSTRAINT_PREFIX + bone_name
    constraint.target = rig
    constraint.subtarget = bone_name
    constraint.inverse_matrix = bone_world.inverted_safe() @ preserve_world

    # Re-apply the exact pre-bind world matrix after the constraint enters the
    # dependency graph. This compensates for parented CPM parts and avoids
    # cumulative parent/child constraint evaluation changing the visible mesh.
    context.view_layer.update()
    obj.matrix_world = preserve_world
    context.view_layer.update()

    evaluated_world = obj.evaluated_get(context.evaluated_depsgraph_get()).matrix_world
    if any(abs(evaluated_world[row][col] - preserve_world[row][col]) > 1.0e-4
           for row in range(4) for col in range(4)):
        obj.constraints.remove(constraint)
        context.view_layer.update()
        obj.matrix_world = preserve_world
        raise RuntimeError("Binding changed the part's rest transform; link was rolled back")

    obj["cpm_rig_object"] = rig.name
    obj["cpm_rig_bone"] = bone_name
    obj.cpm_rig_target = rig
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
    bl_description = "Create the initial automatic rig; use Regenerate Rig later to add newly created CPM parts"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        import_id = _active_import_id(context)
        if not import_id:
            self.report({"ERROR"}, "Open or create a CPM project first")
            return {"CANCELLED"}
        if any(obj.get("cpm_rig_generated") and obj.get("cpm_rig_mode") == "AUTO"
               and obj.get("cpm_rig_import_id") == import_id
               for obj in context.scene.objects):
            self.report({"ERROR"}, "A generated rig already exists; select it and use Regenerate Rig to include new parts")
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

        for obj in elements:
            bone = rig.data.edit_bones[bone_by_object[obj.name]]
            if obj.parent and obj.parent.name in bone_by_object:
                bone.parent = rig.data.edit_bones[bone_by_object[obj.parent.name]]
                bone.use_connect = False
                bone.matrix = obj.matrix_world.copy()

        bpy.ops.object.mode_set(mode="OBJECT")
        context.view_layer.update()

        # Snapshot the evaluated model before adding any constraints. Binding is
        # transactional: if any part would move, remove the new rig and restore
        # the original object transforms rather than leave a damaged model.
        depsgraph = context.evaluated_depsgraph_get()
        rest_world = {
            obj.name: obj.evaluated_get(depsgraph).matrix_world.copy()
            for obj in elements
        }
        linked = []
        try:
            for obj in elements:
                _bind_object_to_bone(obj, rig, bone_by_object[obj.name],
                                     preserve_world=rest_world[obj.name])
                linked.append(obj)
        except (RuntimeError, TypeError, ValueError) as exc:
            for obj in linked:
                for constraint in list(obj.constraints):
                    if constraint.name.startswith(RIG_CONSTRAINT_PREFIX):
                        obj.constraints.remove(constraint)
                for key in ("cpm_rig_object", "cpm_rig_bone"):
                    if key in obj:
                        del obj[key]
                obj.cpm_rig_target = None
            context.view_layer.update()
            for obj in elements:
                obj.matrix_world = rest_world[obj.name]
            if rig.mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
            bpy.data.objects.remove(rig, do_unlink=True)
            self.report({"ERROR"}, "Rig creation rolled back to protect the model: " + str(exc))
            return {"CANCELLED"}

        self.report({"INFO"}, "Generated {} bones; linked {} CPM parts without moving the model".format(
            len(bone_by_object), len(linked)))
        return {"FINISHED"}


class CPMRegenerateRig(Operator):
    bl_idname = "minecraft.regenerate_cpm_rig"
    bl_label = "Regenerate Rig"
    bl_description = "Add newly created CPM parts to the existing generated rig without rebuilding existing bones or animation"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = context.active_object
        return bool(rig and rig.type == "ARMATURE" and rig.get("cpm_rig_generated"))

    def execute(self, context):
        rig = context.active_object
        import_id = _active_import_id(context)
        if (rig.get("cpm_rig_mode") != "AUTO"
                or str(rig.get("cpm_rig_import_id", "")) != import_id
                or not import_id):
            self.report({"ERROR"}, "Select this project's generated automatic rig")
            return {"CANCELLED"}

        elements = [obj for obj in context.scene.objects if _is_cpm_element(obj, import_id)]
        if not elements:
            self.report({"ERROR"}, "No CPM model elements were found")
            return {"CANCELLED"}

        if context.object and context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")

        # Keep every existing bone and Action intact. Only missing element bones
        # are created, so existing pose animation and assignments remain stable.
        bone_by_object = {}
        needs_binding = []
        conflicts = []
        for obj in elements:
            assigned_rig = obj.cpm_rig_target
            assigned_name = str(obj.get("cpm_rig_bone", ""))
            if assigned_rig == rig and assigned_name and rig.data.bones.get(assigned_name):
                bone_by_object[obj.name] = assigned_name
                continue
            if assigned_rig and assigned_rig != rig:
                conflicts.append(obj.name)
                continue
            if assigned_name and rig.data.bones.get(assigned_name):
                # A stale pointer/string can be repaired without making another bone.
                bone_by_object[obj.name] = assigned_name
                needs_binding.append(obj)
                continue
            needs_binding.append(obj)

        missing = [obj for obj in needs_binding if obj.name not in bone_by_object]
        if missing:
            bpy.ops.object.select_all(action="DESELECT")
            rig.select_set(True)
            context.view_layer.objects.active = rig
            bpy.ops.object.mode_set(mode="EDIT")
            for obj in missing:
                bone = _create_bone(rig.data, obj)
                bone_by_object[obj.name] = bone.name
            # Parent newly created bones to the corresponding CPM parent bone.
            for obj in missing:
                bone = rig.data.edit_bones.get(bone_by_object[obj.name])
                parent = obj.parent
                parent_name = bone_by_object.get(parent.name, "") if parent else ""
                if not parent_name and parent:
                    parent_name = str(parent.get("cpm_rig_bone", ""))
                parent_bone = rig.data.edit_bones.get(parent_name) if parent_name else None
                if bone and parent_bone and bone != parent_bone:
                    bone.parent = parent_bone
                    bone.use_connect = False
                    bone.matrix = obj.matrix_world.copy()
            bpy.ops.object.mode_set(mode="OBJECT")
            context.view_layer.update()

        linked = 0
        failures = []
        for obj in needs_binding:
            bone_name = bone_by_object.get(obj.name, "")
            if not bone_name:
                continue
            try:
                _bind_object_to_bone(obj, rig, bone_name)
                linked += 1
            except (RuntimeError, TypeError, ValueError) as exc:
                failures.append(obj.name + ": " + str(exc))

        added = len(missing)
        message = "Rig updated: {} new bone(s), {} part link(s) refreshed".format(added, linked)
        if conflicts:
            message += "; {} part(s) assigned to another rig were skipped".format(len(conflicts))
        self.report({"INFO"} if not failures else {"WARNING"}, message)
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



class CPMAddSelectedPartsToRig(Operator):
    bl_idname = "minecraft.add_cpm_parts_to_rig"
    bl_label = "Add Selected Parts to Rig"
    bl_description = "Create bones for selected CPM parts and link them to the active armature"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(context.active_object and context.active_object.type == "ARMATURE")

    def execute(self, context):
        rig = context.active_object
        import_id = _active_import_id(context)
        if rig.get("cpm_rig_import_id") != import_id:
            self.report({"ERROR"}, "The active armature does not belong to this CPM project")
            return {"CANCELLED"}
        parts = [obj for obj in context.selected_objects
                 if obj != rig and _is_cpm_element(obj, import_id)
                 and obj.cpm_rig_target != rig]
        if not parts:
            self.report({"ERROR"}, "Select unassigned CPM parts as well as the active rig")
            return {"CANCELLED"}
        if context.object and context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        bone_by_object = {}
        bpy.ops.object.mode_set(mode="EDIT")
        for obj in parts:
            bone = _create_bone(rig.data, obj)
            bone_by_object[obj.name] = bone.name
        for obj in parts:
            bone = rig.data.edit_bones[bone_by_object[obj.name]]
            parent_name = obj.parent.get("cpm_rig_bone", "") if obj.parent else ""
            if obj.parent and obj.parent.cpm_rig_target == rig and parent_name:
                parent_bone = rig.data.edit_bones.get(parent_name)
                if parent_bone:
                    bone.parent = parent_bone
                    bone.use_connect = False
                    bone.matrix = obj.matrix_world.copy()
            elif obj.parent and obj.parent.name in bone_by_object:
                bone.parent = rig.data.edit_bones[bone_by_object[obj.parent.name]]
                bone.use_connect = False
                bone.matrix = obj.matrix_world.copy()
        bpy.ops.object.mode_set(mode="OBJECT")
        context.view_layer.update()
        linked = 0
        for obj in parts:
            try:
                _bind_object_to_bone(obj, rig, bone_by_object[obj.name])
                linked += 1
            except (RuntimeError, TypeError, ValueError) as exc:
                self.report({"WARNING"}, obj.name + ": " + str(exc))
        self.report({"INFO"}, "Added {} part bone(s) to the rig".format(linked))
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
            obj.cpm_rig_target = None
        self.report({"INFO"}, "Removed {} rig link(s)".format(removed))
        return {"FINISHED"}




class CPMBakeRigToAnimation(Operator):
    bl_idname = "minecraft.bake_cpm_rig_animation"
    bl_label = "Bake Rig Action to CPM Animation"
    bl_description = "Convert the active rig Action into standard per-part CPM animation data for the selected clip"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(context.active_object and context.active_object.type == "ARMATURE")

    def execute(self, context):
        scene = context.scene
        rig = context.active_object
        import_id = _active_import_id(context)
        if rig.get("cpm_rig_import_id") != import_id:
            self.report({"ERROR"}, "The active armature does not belong to this CPM project")
            return {"CANCELLED"}
        animation_path = str(scene.get("cpm_animation_selected", ""))
        if not animation_path.startswith("animations/") or not animation_path.endswith(".json"):
            self.report({"ERROR"}, "Select a CPM animation document first")
            return {"CANCELLED"}
        try:
            mapping = json.loads(scene.get("cpm_editable_json_files", "{}"))
            text_name = mapping.get(animation_path, "")
            text_block = bpy.data.texts.get(text_name)
            animation = json.loads(text_block.as_string()) if text_block else None
        except (TypeError, ValueError, AttributeError):
            animation = None
        if not isinstance(animation, dict) or not isinstance(animation.get("frames"), list):
            self.report({"ERROR"}, "The selected animation document is unavailable or malformed")
            return {"CANCELLED"}
        frames = animation["frames"]
        if not frames:
            self.report({"ERROR"}, "The selected CPM animation has no frames")
            return {"CANCELLED"}
        if rig.animation_data is None or rig.animation_data.action is None:
            self.report({"ERROR"}, "Assign an active Blender Action to the rig before baking")
            return {"CANCELLED"}

        targets = []
        seen_store_ids = set()
        for obj in scene.objects:
            if (obj.cpm_rig_target != rig and obj.get("cpm_rig_object") != rig.name) or str(obj.get("cpm_import_id", "")) != import_id:
                continue
            raw_id = obj.get("cpm_store_id", obj.get("cpm_root_store_id"))
            try:
                store_id = int(raw_id)
            except (TypeError, ValueError):
                continue
            if store_id in seen_store_ids:
                self.report({"ERROR"}, "Duplicate CPM storeID {} prevents safe baking".format(store_id))
                return {"CANCELLED"}
            seen_store_ids.add(store_id)
            targets.append((obj, store_id))
        if not targets:
            self.report({"ERROR"}, "No CPM parts are linked to the active rig")
            return {"CANCELLED"}

        rig_start, rig_end = [float(value) for value in rig.animation_data.action.frame_range]
        duration_ms = max(0.0, float(animation.get("duration", 0) or 0))
        fps = float(scene.render.fps) / max(float(scene.render.fps_base), 1e-8)
        cpm_end = 1.0 + (duration_ms / 1000.0) * fps
        if len(frames) > 1 and cpm_end <= 1.0:
            cpm_end = float(len(frames))
        original_frame = scene.frame_current
        original_subframe = scene.frame_subframe
        samples = {obj.name: [] for obj, _store_id in targets}
        source_track_states = []
        for obj, _store_id in targets:
            if obj.animation_data is None:
                continue
            for track in obj.animation_data.nla_tracks:
                if any(strip.action and strip.action.get("cpm_animation_file") == animation_path
                       for strip in track.strips):
                    source_track_states.append((track, bool(track.mute)))
                    track.mute = True

        try:
            for index in range(len(frames)):
                ratio = 0.0 if len(frames) <= 1 else index / float(len(frames) - 1)
                rig_frame = rig_start + (rig_end - rig_start) * ratio
                whole = int(math.floor(rig_frame))
                scene.frame_set(whole, subframe=rig_frame - whole)
                depsgraph = context.evaluated_depsgraph_get()
                for obj, _store_id in targets:
                    evaluated = obj.evaluated_get(depsgraph)
                    local_matrix = evaluated.matrix_world.copy()
                    if evaluated.parent:
                        parent_evaluated = obj.parent.evaluated_get(depsgraph)
                        parent_matrix = parent_evaluated.matrix_world.copy()
                        local_matrix = evaluated.matrix_parent_inverse.inverted_safe() @ parent_matrix.inverted_safe() @ local_matrix
                    location, rotation, scale = local_matrix.decompose()
                    euler = rotation.to_euler("XYZ")
                    samples[obj.name].append((
                        1.0 if len(frames) <= 1 else 1.0 + (cpm_end - 1.0) * ratio,
                        tuple(location), tuple(euler), tuple(scale),
                    ))
        finally:
            scene.frame_set(original_frame, subframe=original_subframe)
            for track, muted in source_track_states:
                track.mute = muted
        baked_count = 0
        for obj, store_id in targets:
            # Bake relative to the model's current rest transform, including
            # newly-created mirrored parts whose import baseline is inherited.
            base_location = list(obj.location)
            base_rotation = list(obj.rotation_euler)
            base_scale = list(obj.scale)
            for old_action in list(bpy.data.actions):
                if (old_action.get("cpm_rig_bake")
                    and old_action.get("cpm_animation_file") == animation_path
                    and str(old_action.get("cpm_animation_store_id", "")) == str(store_id)
                    and old_action.get("cpm_import_id") == import_id):
                    for owner in scene.objects:
                        if owner.animation_data is None:
                            continue
                        for track in list(owner.animation_data.nla_tracks):
                            for strip in list(track.strips):
                                if strip.action == old_action:
                                    track.strips.remove(strip)
                            if not track.strips:
                                owner.animation_data.nla_tracks.remove(track)
                    if old_action.users == 0:
                        bpy.data.actions.remove(old_action)

            action_name = ("CPM_RigBake_" + animation_path.replace("/", "_").replace(".json", "") + "_" + obj.name)[:63]
            action = bpy.data.actions.new(action_name)
            slot = action.slots.new("OBJECT", obj.name[:60])
            layer = action.layers.new("CPM Rig Bake")
            strip_data = layer.strips.new(type="KEYFRAME")
            channelbag = strip_data.channelbag(slot, ensure=True)
            action["cpm_animation_file"] = animation_path
            action["cpm_import_id"] = import_id
            action["cpm_animation_store_id"] = str(store_id)
            action["cpm_animation_frame_count"] = len(frames)
            action["cpm_animation_duration_ms"] = duration_ms
            action["cpm_animation_fps"] = fps
            action["cpm_animation_base_location"] = base_location
            action["cpm_animation_base_rotation"] = base_rotation
            action["cpm_animation_base_scale"] = base_scale
            action["cpm_animation_slot"] = slot.identifier
            action["cpm_rig_bake"] = True

            for data_path, axis in (
                ("location", 0), ("location", 1), ("location", 2),
                ("rotation_euler", 0), ("rotation_euler", 1), ("rotation_euler", 2),
                ("scale", 0), ("scale", 1), ("scale", 2),
            ):
                curve = channelbag.fcurves.new(data_path=data_path, index=axis)
                for frame, location, rotation, scale in samples[obj.name]:
                    value = (location[axis] if data_path == "location"
                             else rotation[axis] if data_path == "rotation_euler"
                             else scale[axis])
                    point = curve.keyframe_points.insert(frame, float(value), options={"FAST"})
                    point.interpolation = "LINEAR"
                curve.update()

            obj.animation_data_create()
            track = obj.animation_data.nla_tracks.new()
            track.name = ("CPM Rig Bake " + animation_path.rsplit("/", 1)[-1])[:63]
            strip = track.strips.new(track.name, 1, action)
            strip.action_slot = slot
            track.mute = True
            baked_count += 1

            for frame_data in frames:
                if not isinstance(frame_data, dict):
                    continue
                components = frame_data.setdefault("components", [])
                if not isinstance(components, list):
                    continue
                if not any(isinstance(component, dict) and str(component.get("storeID")) == str(store_id)
                           for component in components):
                    components.append({
                        "storeID": store_id,
                        "pos": {"x": 0.0, "y": 0.0, "z": 0.0},
                        "rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                        "scale": {"x": 1.0, "y": 1.0, "z": 1.0},
                    })

        text_block.clear()
        text_block.write(json.dumps(animation, separators=(",", ":")))
        scene["cpm_animation_bake_summary"] = json.dumps({
            "file": animation_path, "rig": rig.name, "actions": baked_count,
            "frames": len(frames), "source_action": rig.animation_data.action.name,
        }, separators=(",", ":"))
        self.report({"INFO"}, "Baked {} CPM part(s) across {} frames".format(baked_count, len(frames)))
        return {"FINISHED"}


class CPMApplyRigPose(Operator):
    bl_idname = "minecraft.apply_cpm_rig_pose"
    bl_label = "Apply Pose as Default"
    bl_description = "Make the current rig pose the model's new default pose while preserving the visible model position"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = context.active_object
        return bool(rig and rig.type == "ARMATURE" and rig.get("cpm_rig_import_id"))

    def execute(self, context):
        rig = context.active_object
        import_id = _active_import_id(context)
        if str(rig.get("cpm_rig_import_id", "")) != import_id or not import_id:
            self.report({"ERROR"}, "Select a rig belonging to the active CPM project")
            return {"CANCELLED"}

        linked = []
        for obj in context.scene.objects:
            if str(obj.get("cpm_import_id", "")) != import_id:
                continue
            if obj.cpm_rig_target == rig or obj.get("cpm_rig_object") == rig.name:
                linked.append(obj)
        if not linked:
            self.report({"ERROR"}, "No CPM model parts are linked to this rig")
            return {"CANCELLED"}

        # Snapshot evaluated world transforms before changing the armature rest pose.
        context.view_layer.update()
        depsgraph = context.evaluated_depsgraph_get()
        world_matrices = {}
        for obj in linked:
            try:
                world_matrices[obj.name] = obj.evaluated_get(depsgraph).matrix_world.copy()
            except (ReferenceError, RuntimeError):
                continue

        try:
            if rig.mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
            bpy.ops.object.select_all(action="DESELECT")
            rig.select_set(True)
            context.view_layer.objects.active = rig
            bpy.ops.object.mode_set(mode="POSE")
            bpy.ops.pose.armature_apply(selected=False)
            bpy.ops.object.mode_set(mode="OBJECT")
            context.view_layer.update()

            # Applying the pose changes each bone's rest matrix. Recalculate each
            # Child Of inverse so the CPM geometry stays exactly where it was.
            for obj in linked:
                saved_world = world_matrices.get(obj.name)
                bone_name = str(obj.get("cpm_rig_bone", ""))
                pose_bone = rig.pose.bones.get(bone_name) if bone_name else None
                if saved_world is None or pose_bone is None:
                    continue
                bone_world = rig.matrix_world @ pose_bone.matrix
                constraints = [item for item in obj.constraints
                               if item.type == "CHILD_OF"
                               and item.target == rig
                               and item.subtarget == bone_name]
                if constraints:
                    constraints[0].inverse_matrix = bone_world.inverted_safe() @ saved_world
            context.view_layer.update()
        except (RuntimeError, TypeError, ValueError) as exc:
            if rig.mode != "OBJECT":
                try:
                    bpy.ops.object.mode_set(mode="OBJECT")
                except RuntimeError:
                    pass
            self.report({"ERROR"}, "Could not apply rig pose: " + str(exc))
            return {"CANCELLED"}

        self.report({"INFO"}, "Applied current rig pose as the new default model pose")
        return {"FINISHED"}


class CPMConvertAnimationToRig(Operator):
    bl_idname = "minecraft.convert_cpm_animation_to_rig"
    bl_label = "Convert CPM Animation to Rig Action"
    bl_description = "Convert the selected imported CPM animation into a single editable Blender Action on this rig"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = context.active_object
        return bool(rig and rig.type == "ARMATURE" and rig.get("cpm_rig_import_id"))

    def execute(self, context):
        scene = context.scene
        rig = context.active_object
        import_id = _active_import_id(context)
        if str(rig.get("cpm_rig_import_id", "")) != import_id or not import_id:
            self.report({"ERROR"}, "Select a rig belonging to the active CPM project")
            return {"CANCELLED"}
        animation_path = str(scene.get("cpm_animation_selected", ""))
        if not animation_path.startswith("animations/") or not animation_path.endswith(".json"):
            self.report({"ERROR"}, "Select an imported CPM animation first")
            return {"CANCELLED"}

        targets = []
        relevant_tracks = []
        disabled_constraints = []
        for obj in scene.objects:
            if str(obj.get("cpm_import_id", "")) != import_id:
                continue
            bone_name = str(obj.get("cpm_rig_bone", ""))
            if obj.cpm_rig_target != rig or not bone_name or rig.pose.bones.get(bone_name) is None:
                continue
            animation_data = obj.animation_data
            if animation_data is None:
                continue
            has_clip = False
            for track in animation_data.nla_tracks:
                if any(strip.action and strip.action.get("cpm_animation_file") == animation_path
                       for strip in track.strips):
                    relevant_tracks.append((track, bool(track.mute)))
                    track.mute = False
                    has_clip = True
            if has_clip:
                targets.append((obj, bone_name))
            for constraint in obj.constraints:
                if constraint.type == "CHILD_OF" and constraint.target == rig:
                    disabled_constraints.append((constraint, bool(constraint.mute)))
                    constraint.mute = True

        if not targets:
            for track, muted in relevant_tracks:
                track.mute = muted
            for constraint, muted in disabled_constraints:
                constraint.mute = muted
            self.report({"ERROR"}, "No imported CPM animation tracks match rigged parts")
            return {"CANCELLED"}

        ranges = []
        for obj, _bone in targets:
            for track in obj.animation_data.nla_tracks:
                if track.mute:
                    continue
                for strip in track.strips:
                    if strip.action and strip.action.get("cpm_animation_file") == animation_path:
                        ranges.append((float(strip.frame_start), float(strip.frame_end)))
        if not ranges:
            for track, muted in relevant_tracks:
                track.mute = muted
            for constraint, muted in disabled_constraints:
                constraint.mute = muted
            self.report({"ERROR"}, "The selected CPM animation has no active frame range")
            return {"CANCELLED"}

        start = max(1, int(math.floor(min(item[0] for item in ranges))))
        end = max(start + 1, int(math.ceil(max(item[1] for item in ranges))))
        original_frame = scene.frame_current
        original_subframe = scene.frame_subframe
        old_action = rig.animation_data.action if rig.animation_data else None
        old_slot = getattr(rig.animation_data, "action_slot", None) if rig.animation_data else None
        samples = {obj.name: {} for obj, _bone in targets}
        action = None

        try:
            # First sample the source CPM object Actions with rig constraints muted.
            # This prevents the current rig pose from feeding back into the source.
            for frame in range(start, end + 1):
                scene.frame_set(frame)
                context.view_layer.update()
                depsgraph = context.evaluated_depsgraph_get()
                for obj, bone_name in targets:
                    evaluated = obj.evaluated_get(depsgraph)
                    samples[obj.name][frame] = rig.matrix_world.inverted_safe() @ evaluated.matrix_world

            for track, muted in relevant_tracks:
                track.mute = muted
            for constraint, muted in disabled_constraints:
                constraint.mute = muted

            if rig.animation_data is None:
                rig.animation_data_create()
            action = bpy.data.actions.new(("CPM_Rig_" + animation_path.replace("/", "_").replace(".json", ""))[:63])
            action["cpm_rig_import_id"] = import_id
            action["cpm_rig_source_animation"] = animation_path
            action["cpm_rig_generated_action"] = True
            slot = action.slots.new("OBJECT", rig.name[:60])
            rig.animation_data.action = action
            rig.animation_data.action_slot = slot
            rig.rotation_mode = "QUATERNION"

            for frame in range(start, end + 1):
                scene.frame_set(frame)
                for obj, bone_name in targets:
                    pose_bone = rig.pose.bones.get(bone_name)
                    if pose_bone is None:
                        continue
                    pose_bone.matrix = samples[obj.name][frame]
                    pose_bone.rotation_mode = "QUATERNION"
                    pose_bone.keyframe_insert(data_path="location", frame=frame, group=bone_name)
                    pose_bone.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=bone_name)
                    pose_bone.keyframe_insert(data_path="scale", frame=frame, group=bone_name)

            action["cpm_rig_action_frame_start"] = start
            action["cpm_rig_action_frame_end"] = end
            scene.frame_set(original_frame, subframe=original_subframe)
            context.view_layer.update()
        except (RuntimeError, TypeError, ValueError, AttributeError) as exc:
            for track, muted in relevant_tracks:
                track.mute = muted
            for constraint, muted in disabled_constraints:
                constraint.mute = muted
            if rig.animation_data:
                rig.animation_data.action = old_action
                if old_slot is not None:
                    rig.animation_data.action_slot = old_slot
            if action is not None and action.users == 0:
                bpy.data.actions.remove(action)
            scene.frame_set(original_frame, subframe=original_subframe)
            self.report({"ERROR"}, "Could not convert CPM animation to rig Action: " + str(exc))
            return {"CANCELLED"}

        self.report({"INFO"}, "Converted {} rigged part(s) into rig Action '{}'".format(len(targets), action.name))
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
        layout.label(text="Regenerate after adding new model parts; existing bones and Actions are preserved.")
        layout.operator("minecraft.generate_cpm_rig", icon="ARMATURE_DATA")
        layout.operator("minecraft.regenerate_cpm_rig", icon="FILE_REFRESH")
        layout.separator()
        layout.label(text="Custom rig: create bones, then assign selected parts.")
        layout.operator("minecraft.create_cpm_custom_rig", icon="BONE_DATA")
        layout.operator("minecraft.assign_cpm_parts_to_bone", icon="CONSTRAINT_BONE")
        layout.operator("minecraft.add_cpm_parts_to_rig", icon="ADD")
        layout.operator("minecraft.apply_cpm_rig_pose", icon="POSE_HLT")
        layout.operator("minecraft.convert_cpm_animation_to_rig", icon="ACTION")
        layout.operator("minecraft.bake_cpm_rig_animation", text="Bake Rig Action to CPM", icon="EXPORT")
        layout.separator()
        layout.operator("minecraft.remove_cpm_rig_links", icon="UNLINKED")
        layout.label(text="CPM export stores per-part transforms, not arbitrary skinning.")
        layout.label(text="CPM clips can be converted to rig Actions, edited, then baked back to CPM.")


CLASSES = (
    CPMGenerateRigFromHierarchy,
    CPMRegenerateRig,
    CPMCreateCustomRig,
    CPMAssignPartsToRigBone,
    CPMAddSelectedPartsToRig,
    CPMBakeRigToAnimation,
    CPMApplyRigPose,
    CPMConvertAnimationToRig,
    CPMRemoveRigLinks,
    CPMRiggingPanel,
)


def register():
    bpy.types.Object.cpm_rig_target = PointerProperty(
        name="CPM Rig Target",
        type=bpy.types.Object,
        description="Armature that drives this CPM part",
    )
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    if hasattr(bpy.types.Object, "cpm_rig_target"):
        del bpy.types.Object.cpm_rig_target
