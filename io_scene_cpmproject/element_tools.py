"""Native CPM child item-renderer slot authoring."""
import json
import math

import bpy
from bpy.props import EnumProperty
from bpy.types import Operator


_COPY_STORE_ITEM_CACHE = []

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


class CPMEditOffset(Operator):
    bl_idname = "minecraft.edit_cpm_offset"
    bl_label = "Edit CPM Offset"
    bl_options = {"REGISTER", "UNDO"}

    x: bpy.props.FloatProperty(name="X", default=0.0, min=-48.0, max=48.0, precision=3)
    y: bpy.props.FloatProperty(name="Y", default=0.0, min=-48.0, max=48.0, precision=3)
    z: bpy.props.FloatProperty(name="Z", default=0.0, min=-48.0, max=48.0, precision=3)

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.get("cpm_import_id") and "cpm_source_json" in obj)

    def invoke(self, context, event):
        try:
            source = json.loads(context.active_object.get("cpm_source_json", "{}"))
            offset = source.get("offset", {}) if isinstance(source, dict) else {}
            self.x = float(offset.get("x", 0.0))
            self.y = float(offset.get("y", 0.0))
            self.z = float(offset.get("z", 0.0))
        except (TypeError, ValueError, OverflowError):
            self.x = self.y = self.z = 0.0
        return context.window_manager.invoke_props_dialog(self, width=320)

    def draw(self, context):
        self.layout.label(text="Offset is independent of CPM position.")
        self.layout.prop(self, "x")
        self.layout.prop(self, "y")
        self.layout.prop(self, "z")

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
        values = (float(self.x), float(self.y), float(self.z))
        if any(abs(value) > 48.0 for value in values):
            self.report({"ERROR"}, "CPM offset components must be between -48 and 48")
            return {"CANCELLED"}
        original = source.get("offset", {})
        if not isinstance(original, dict):
            original = {}
        old = tuple(float(original.get(axis, 0.0)) for axis in ("x", "y", "z"))
        delta = (values[0] - old[0], values[1] - old[1], values[2] - old[2])
        blender_delta = (delta[0], delta[2], -delta[1])
        obj.location = tuple(float(obj.location[i]) + blender_delta[i] for i in range(3))
        baseline = obj.get("cpm_import_location")
        if baseline is not None and len(baseline) == 3:
            obj["cpm_import_location"] = [
                float(baseline[i]) + blender_delta[i] for i in range(3)]
        else:
            obj["cpm_import_location"] = list(obj.location)
        source["offset"] = {"x": values[0], "y": values[1], "z": values[2]}
        obj["cpm_offset"] = list(values)
        obj["cpm_source_json"] = json.dumps(
            source, separators=(",", ":"), ensure_ascii=False)
        return {"FINISHED"}


def _has_cpm_rectangular_uvs(obj, skin_size):
    uv_layer = obj.data.uv_layers.active
    if uv_layer is None:
        return False
    width, height = skin_size
    for face in obj.data.polygons:
        if bool(getattr(face, "hide", False)):
            continue
        if len(face.vertices) != 4:
            return False
        points = [
            (float(uv_layer.data[face.loop_start + corner].uv[0]) * width,
             (1.0 - float(uv_layer.data[face.loop_start + corner].uv[1])) * height)
            for corner in range(4)
        ]
        min_u = min(point[0] for point in points)
        max_u = max(point[0] for point in points)
        min_v = min(point[1] for point in points)
        max_v = max(point[1] for point in points)
        if max_u - min_u <= 1e-6 or max_v - min_v <= 1e-6:
            return False
        corners = ((min_u, min_v), (min_u, max_v),
                   (max_u, min_v), (max_u, max_v))
        unmatched = list(corners)
        for point in points:
            match = next((i for i, corner in enumerate(unmatched)
                          if abs(point[0] - corner[0]) <= 0.05
                          and abs(point[1] - corner[1]) <= 0.05), None)
            if match is None:
                return False
            unmatched.pop(match)
        if unmatched:
            return False
    return True


class CPMApplyRootScale(Operator):
    bl_idname = "minecraft.apply_cpm_root_scale"
    bl_label = "Apply CPM Root Scale"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.get("cpm_import_id") and "cpm_root_index" in obj
                    and any(abs(float(value) - 1.0) > 1e-6 for value in obj.scale))

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        root = context.active_object
        scale_values = tuple(float(value) for value in root.scale)
        if any(value <= 0.0 for value in scale_values):
            self.report({"ERROR"}, "CPM root scale must be positive")
            return {"CANCELLED"}
        if max(scale_values) - min(scale_values) > 1e-6:
            self.report({"ERROR"}, "Only uniform CPM root scaling can be applied safely")
            return {"CANCELLED"}
        factor = scale_values[0]
        if abs(factor - 1.0) <= 1e-6:
            return {"FINISHED"}

        import_id = str(root.get("cpm_import_id", ""))
        descendants = []

        def collect(parent):
            for child in parent.children:
                if child.get("cpm_import_id") != import_id:
                    continue
                descendants.append(child)
                collect(child)

        collect(root)
        plans = []
        try:
            from . import export_cpmproject, texture_sheet_tools
            skin_size = texture_sheet_tools._skin_grid(context.scene)
            for obj in descendants:
                if "cpm_source_json" not in obj:
                    if obj.type == "MESH" and any(mod.show_viewport for mod in obj.modifiers):
                        raise ValueError("{} has enabled modifiers; disable them before applying root scale".format(obj.name))
                    if obj.type == "MESH" and obj.data.shape_keys is not None:
                        raise ValueError("{} has shape keys; applying root scale would require key-block conversion".format(obj.name))
                    plans.append((obj, None, None))
                    continue
                if obj.type != "MESH":
                    raise ValueError("{} is a CPM element but not a mesh".format(obj.name))
                if any(mod.show_viewport for mod in obj.modifiers):
                    raise ValueError("{} has enabled modifiers; disable them before applying root scale".format(obj.name))
                if obj.data.shape_keys is not None:
                    raise ValueError("{} has shape keys; applying root scale would require key-block conversion".format(obj.name))
                if len(obj.data.vertices) != 8 or len(obj.data.polygons) != 6 or any(
                    len(poly.vertices) != 4 for poly in obj.data.polygons
                ):
                    raise ValueError("{} is not a supported six-quad CPM cube".format(obj.name))
                source = json.loads(obj.get("cpm_source_json", "{}"))
                if not isinstance(source, dict):
                    raise ValueError("{} has invalid CPM source JSON".format(obj.name))
                for key in ("pos", "size"):
                    vector = source.get(key)
                    if not isinstance(vector, dict):
                        raise ValueError("{} has no valid {} vector".format(obj.name, key))
                    updated = dict(vector)
                    for axis in ("x", "y", "z"):
                        updated[axis] = float(vector.get(axis, 0.0 if key == "pos" else 1.0)) * factor
                    source[key] = updated
                if isinstance(source.get("offset"), dict):
                    updated = dict(source["offset"])
                    for axis in ("x", "y", "z"):
                        updated[axis] = float(updated.get(axis, 0.0)) * factor
                    source["offset"] = updated
                if "mcScale" in source:
                    source["mcScale"] = float(source["mcScale"]) * factor
                if "faceUV" not in source:
                    texture_active = bool(source.get("texture", True)) and int(source.get("textureSize", 1) or 0) > 0
                    if texture_active:
                        if not obj.data.uv_layers or obj.data.uv_layers.active is None:
                            raise ValueError("{} has no UV map; cannot preserve its texture during root scaling".format(obj.name))
                        if not _has_cpm_rectangular_uvs(obj, skin_size):
                            raise ValueError("{} has non-rectangular UVs; create CPM faceUV overrides before applying root scale".format(obj.name))
                        face_uv = export_cpmproject.extract_face_uv(obj, skin_size)
                        source["faceUV"] = face_uv or {}
                plans.append((obj, source, export_cpmproject._cpm_mesh_signature))
        except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
            self.report({"ERROR"}, "Could not apply CPM root scale: " + str(exc))
            return {"CANCELLED"}

        for obj, source, mesh_signature in plans:
            old_location = tuple(float(value) for value in obj.location)
            baseline = obj.get("cpm_import_location")
            if baseline is None or len(baseline) != 3:
                baseline = old_location
            obj.location = tuple(value * factor for value in old_location)
            obj["cpm_import_location"] = [float(value) * factor for value in baseline]
            if source is None:
                if obj.type == "MESH":
                    if obj.data.users > 1:
                        obj.data = obj.data.copy()
                    for vertex in obj.data.vertices:
                        vertex.co *= factor
                    obj.data.update()
                    if "cpm_mesh_baseline" in obj:
                        obj["cpm_mesh_baseline"] = export_cpmproject._cpm_mesh_signature(obj.data)
                continue
            if obj.data.users > 1:
                obj.data = obj.data.copy()
            for vertex in obj.data.vertices:
                vertex.co *= factor
            obj.data.update()
            if "cpm_offset" in obj:
                obj["cpm_offset"] = [float(value) * factor for value in obj["cpm_offset"]]
            if "cpm_mc_scale" in obj:
                obj["cpm_mc_scale"] = float(obj["cpm_mc_scale"]) * factor
            obj["cpm_source_json"] = json.dumps(
                source, separators=(",", ":"), ensure_ascii=False)
            if "faceUV" in source:
                obj["cpm_face_uv"] = json.dumps(
                    source["faceUV"], separators=(",", ":"), ensure_ascii=False)
            if obj.data.uv_layers and obj.data.uv_layers.active is not None:
                obj["cpm_uv_baseline"] = json.dumps(
                    [[round(float(value), 8) for value in loop.uv]
                     for loop in obj.data.uv_layers.active.data],
                    separators=(",", ":"))
            obj["cpm_mesh_baseline"] = mesh_signature(obj.data)
        root.scale = (1.0, 1.0, 1.0)
        context.view_layer.update()
        self.report({"INFO"}, "Applied uniform CPM root scale {} to {} descendant objects".format(
            factor, len(descendants)))
        return {"FINISHED"}


class CPMApplyPartScaleLocal(Operator):
    """Bake this part's object scale into its own local box geometry."""
    bl_idname = "minecraft.apply_cpm_part_scale_local"
    bl_label = "Apply Part Scale Locally"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == "MESH" and obj.get("cpm_import_id")
                    and "cpm_source_json" in obj and "cpm_root_index" not in obj
                    and any(abs(float(value) - 1.0) > 1e-6 for value in obj.scale))

    def execute(self, context):
        obj = context.active_object
        obj.update_from_editmode()
        if len(obj.data.vertices) != 8 or len(obj.data.polygons) != 6 or any(
            len(poly.vertices) != 4 for poly in obj.data.polygons
        ):
            self.report({"ERROR"}, "Local scale requires an original six-quad CPM box")
            return {"CANCELLED"}
        if obj.data.shape_keys is not None or any(mod.show_viewport for mod in obj.modifiers):
            self.report({"ERROR"}, "Disable modifiers and remove shape keys before applying local scale")
            return {"CANCELLED"}
        scale = tuple(float(value) for value in obj.scale)
        if any(not math.isfinite(value) or value <= 1e-6 for value in scale):
            self.report({"ERROR"}, "CPM local scale must be positive and finite")
            return {"CANCELLED"}
        try:
            source = json.loads(obj.get("cpm_source_json", "{}"))
            if not isinstance(source, dict):
                raise ValueError("Invalid CPM source data")
            if obj.data.users > 1:
                obj.data = obj.data.copy()
            # Apply along the mesh's own axes. Object rotation and parent/world
            # orientation are deliberately left untouched.
            for vertex in obj.data.vertices:
                vertex.co.x *= scale[0]
                vertex.co.y *= scale[1]
                vertex.co.z *= scale[2]
            obj.data.update()
            obj.scale = (1.0, 1.0, 1.0)

            coordinates = [tuple(round(float(vertex.co[i]), 6) for i in range(3))
                           for vertex in obj.data.vertices]
            levels = [sorted(set(point[axis] for point in coordinates)) for axis in range(3)]
            if any(len(axis_levels) != 2 or axis_levels[1] - axis_levels[0] <= 1e-6
                   for axis_levels in levels):
                raise ValueError("Scaled vertices no longer form a rectangular box")
            expected = {(x, y, z) for x in levels[0] for y in levels[1] for z in levels[2]}
            if set(coordinates) != expected:
                raise ValueError("Scaled vertices must remain the eight corners of a box")
            mc = float(source.get("mcScale", 0.0) or 0.0)
            sx = levels[0][1] - levels[0][0] - mc
            sz = levels[1][1] - levels[1][0] - mc
            sy = levels[2][1] - levels[2][0] - mc
            if min(sx, sy, sz) <= 1e-6:
                raise ValueError("Local scale would create an invalid CPM box dimension")
            source["size"] = {"x": round(sx, 6), "y": round(sy, 6), "z": round(sz, 6)}
            source["offset"] = {
                "x": round(levels[0][0] + mc / 2.0, 6),
                "y": round(-(levels[2][1] - mc / 2.0), 6),
                "z": round(levels[1][0] + mc / 2.0, 6),
            }
            obj["cpm_source_json"] = json.dumps(source, separators=(",", ":"), ensure_ascii=False)
            obj["cpm_import_scale"] = [1.0, 1.0, 1.0]
            from . import export_cpmproject
            obj["cpm_mesh_baseline"] = export_cpmproject._cpm_mesh_signature(obj.data)
            obj["cpm_geometry_edit_summary"] = json.dumps(
                {"size": source["size"], "offset": source["offset"]},
                separators=(",", ":"))
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            self.report({"ERROR"}, "Could not apply local CPM part scale: " + str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, "Applied scale in the part's local geometry; rotation and pivot were preserved")
        return {"FINISHED"}


class CPMEditMCScale(Operator):
    bl_idname = "minecraft.edit_cpm_mc_scale"
    bl_label = "Edit CPM MC Scale"
    bl_options = {"REGISTER", "UNDO"}

    value: bpy.props.FloatProperty(
        name="MC Scale", default=0.0, min=-48.0, max=48.0, precision=3,
        description="Expands or contracts the CPM cube uniformly around its center",
    )

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == "MESH" and obj.get("cpm_import_id")
                    and "cpm_source_json" in obj)

    def invoke(self, context, event):
        try:
            source = json.loads(context.active_object.get("cpm_source_json", "{}"))
            self.value = float(source.get("mcScale", 0.0)) if isinstance(source, dict) else 0.0
        except (TypeError, ValueError, OverflowError):
            self.value = 0.0
        return context.window_manager.invoke_props_dialog(self, width=320)

    def execute(self, context):
        obj = context.active_object
        obj.update_from_editmode()
        if len(obj.data.vertices) != 8 or len(obj.data.polygons) != 6 or any(
            len(poly.vertices) != 4 for poly in obj.data.polygons
        ):
            self.report({"ERROR"}, "MC Scale requires an unchanged six-quad CPM cube")
            return {"CANCELLED"}
        if any(mod.show_viewport for mod in obj.modifiers):
            self.report({"ERROR"}, "Disable modifiers before editing CPM MC Scale")
            return {"CANCELLED"}
        if obj.data.shape_keys is not None:
            self.report({"ERROR"}, "MC Scale is not supported on shape-key meshes")
            return {"CANCELLED"}
        try:
            source = json.loads(obj.get("cpm_source_json", "{}"))
        except (TypeError, ValueError):
            self.report({"ERROR"}, "Selected CPM element has invalid source JSON")
            return {"CANCELLED"}
        if not isinstance(source, dict):
            self.report({"ERROR"}, "Selected CPM element source data is not an object")
            return {"CANCELLED"}
        if bool(source.get("singleTex", False)) and "faceUV" not in source:
            if not obj.data.uv_layers or obj.data.uv_layers.active is None:
                self.report({"ERROR"}, "Single-texture MC Scale editing requires an active UV map")
                return {"CANCELLED"}
        try:
            size_data = source.get("size", {})
            offset_data = source.get("offset", {})
            size = [float(size_data[key]) for key in ("x", "y", "z")]
            offset = [float(offset_data.get(key, 0.0)) for key in ("x", "y", "z")]
            old_value = float(source.get("mcScale", 0.0))
            new_value = float(self.value)
            if not -48.0 <= new_value <= 48.0:
                raise ValueError("CPM MC Scale must be between -48 and 48")
            # add_cube() in the pinned CPM importer builds its local bounds
            # from size + mcScale and keeps the original cube center fixed.
            dimensions = (size[0], size[2], size[1])
            centers = (
                offset[0] + size[0] / 2.0,
                offset[2] + size[2] / 2.0,
                -offset[1] - size[1] / 2.0,
            )
            old_dimensions = tuple(component + old_value for component in dimensions)
            new_dimensions = tuple(component + new_value for component in dimensions)
            if any(old <= 0.0 or new <= 0.0
                   for old, new in zip(old_dimensions, new_dimensions)):
                raise ValueError("MC Scale would create a zero or inverted CPM cube dimension")
            if obj.data.users > 1:
                obj.data = obj.data.copy()
            for vertex in obj.data.vertices:
                for axis in range(3):
                    ratio = new_dimensions[axis] / old_dimensions[axis]
                    vertex.co[axis] = centers[axis] + (
                        float(vertex.co[axis]) - centers[axis]) * ratio
            obj.data.update()
            source["mcScale"] = new_value
            obj["cpm_mc_scale"] = new_value
            obj["cpm_source_json"] = json.dumps(
                source, separators=(",", ":"), ensure_ascii=False)
            from . import export_cpmproject
            obj["cpm_mesh_baseline"] = export_cpmproject._cpm_mesh_signature(obj.data)
            if bool(source.get("singleTex", False)) and "faceUV" not in source:
                from . import import_cpmproject
                skin_size = context.scene.get("cpm_skin_size", (64, 64))
                import_cpmproject.process_single_tex(
                    obj, [int(source.get("u", 0)), int(source.get("v", 0))],
                    size, [int(skin_size[0]), int(skin_size[1])],
                    int(source.get("textureSize", 1)), new_value)
                obj["cpm_uv_baseline"] = json.dumps(
                    [[round(float(value), 8) for value in loop.uv]
                     for loop in obj.data.uv_layers.active.data],
                    separators=(",", ":"))
        except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
            self.report({"ERROR"}, "Could not apply CPM MC Scale: " + str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


def _copy_transform_store_items(self, context):
    items = [
        ("KEEP", "Keep Existing", "Preserve an unresolved or unrecognized source storeID"),
        ("CLEAR", "Remove Copy Transform", "Remove the copyTransform effect"),
    ]
    if context is None or context.scene is None:
        _COPY_STORE_ITEM_CACHE[:] = items
        return _COPY_STORE_ITEM_CACHE
    import_id = str(context.scene.get("cpm_import_id", ""))
    grouped = {}
    for obj in context.scene.objects:
        if obj.get("cpm_import_id") != import_id:
            continue
        raw_id = obj.get("cpm_store_id", obj.get("cpm_root_store_id"))
        if raw_id is None:
            continue
        try:
            store_id = int(raw_id)
        except (TypeError, ValueError, OverflowError):
            continue
        if context.active_object is obj:
            continue
        grouped.setdefault(store_id, []).append(obj.name)
    for store_id, names in sorted(grouped.items()):
        label = "{} — {}".format(store_id, names[0])
        if len(names) > 1:
            label += " ({} matches)".format(len(names))
        items.append((str(store_id), label, "Copy transforms from " + ", ".join(names)))
    _COPY_STORE_ITEM_CACHE[:] = items
    return _COPY_STORE_ITEM_CACHE


class CPMEditCopyTransform(Operator):
    bl_idname = "minecraft.edit_cpm_copy_transform"
    bl_label = "Edit CPM Copy Transform"
    bl_options = {"REGISTER", "UNDO"}

    source_store_id: EnumProperty(
        name="Copy From",
        items=_copy_transform_store_items,
        default=0,
    )
    px: bpy.props.BoolProperty(name="Position X", default=False)
    py: bpy.props.BoolProperty(name="Position Y", default=False)
    pz: bpy.props.BoolProperty(name="Position Z", default=False)
    rx: bpy.props.BoolProperty(name="Rotation X", default=False)
    ry: bpy.props.BoolProperty(name="Rotation Y", default=False)
    rz: bpy.props.BoolProperty(name="Rotation Z", default=False)
    sx: bpy.props.BoolProperty(name="Scale X", default=False)
    sy: bpy.props.BoolProperty(name="Scale Y", default=False)
    sz: bpy.props.BoolProperty(name="Scale Z", default=False)
    copy_visibility: bpy.props.BoolProperty(name="Copy Visibility", default=False)
    copy_color: bpy.props.BoolProperty(name="Copy Color", default=False)
    additive: bpy.props.BoolProperty(name="Additive", default=False)
    multiply: bpy.props.FloatProperty(name="Multiplier", default=1.0, min=-1000.0, max=1000.0, precision=3)

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.get("cpm_import_id") and "cpm_source_json" in obj)

    def invoke(self, context, event):
        obj = context.active_object
        try:
            source = json.loads(obj.get("cpm_source_json", "{}"))
        except (TypeError, ValueError):
            source = {}
        effect = obj.get("cpm_copy_transform", "")
        try:
            effect = json.loads(effect) if effect else source.get("copyTransform", {})
        except (TypeError, ValueError):
            effect = {}
        if not isinstance(effect, dict):
            effect = {}
        current_id = effect.get("storeID")
        available = {item[0] for item in _copy_transform_store_items(self, context)}
        self.source_store_id = str(current_id) if current_id is not None and str(current_id) in available else "KEEP"
        for name in ("px", "py", "pz", "rx", "ry", "rz", "sx", "sy", "sz"):
            setattr(self, name, bool(effect.get(name, False)))
        self.copy_visibility = bool(effect.get("cv", False))
        self.copy_color = bool(effect.get("r", effect.get("color", False)))
        self.additive = bool(effect.get("additive", False))
        try:
            self.multiply = float(effect.get("multiply", 1.0))
        except (TypeError, ValueError, OverflowError):
            self.multiply = 1.0
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "source_store_id")
        for label, props in (
            ("Position", ("px", "py", "pz")),
            ("Rotation", ("rx", "ry", "rz")),
            ("Render Scale", ("sx", "sy", "sz")),
        ):
            box = layout.box()
            box.label(text=label)
            row = box.row(align=True)
            for prop, axis in zip(props, "XYZ"):
                row.prop(self, prop, text=axis)
        row = layout.row(align=True)
        row.prop(self, "copy_visibility")
        row.prop(self, "copy_color")
        row = layout.row(align=True)
        row.prop(self, "additive")
        row.prop(self, "multiply")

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
        if self.source_store_id == "KEEP":
            return {"FINISHED"}
        if self.source_store_id == "CLEAR":
            source.pop("copyTransform", None)
            obj["cpm_copy_transform"] = ""
        else:
            try:
                store_id = int(self.source_store_id)
            except (TypeError, ValueError, OverflowError):
                self.report({"ERROR"}, "Select a valid CPM source storeID")
                return {"CANCELLED"}
            current = obj.get("cpm_copy_transform", "")
            try:
                effect = json.loads(current) if current else source.get("copyTransform", {})
            except (TypeError, ValueError):
                effect = {}
            if not isinstance(effect, dict):
                effect = {}
            effect.update({
                "storeID": store_id,
                "px": bool(self.px), "py": bool(self.py), "pz": bool(self.pz),
                "rx": bool(self.rx), "ry": bool(self.ry), "rz": bool(self.rz),
                "sx": bool(self.sx), "sy": bool(self.sy), "sz": bool(self.sz),
                "cv": bool(self.copy_visibility),
                "r": bool(self.copy_color),
                "color": bool(self.copy_color),
                "additive": bool(self.additive),
                "multiply": float(self.multiply),
            })
            source["copyTransform"] = effect
            obj["cpm_copy_transform"] = json.dumps(
                effect, separators=(",", ":"), ensure_ascii=False)
        obj["cpm_source_json"] = json.dumps(
            source, separators=(",", ":"), ensure_ascii=False)
        try:
            from . import import_cpmproject
            import_cpmproject.refresh_copy_transform_preview(context.scene)
        except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
            self.report({"WARNING"}, "Copy Transform saved, but preview refresh failed: " + str(exc))
        return {"FINISHED"}


class CPMEditScaleProperties(Operator):
    bl_idname = "minecraft.edit_cpm_scale_properties"
    bl_label = "Edit CPM Scale Properties"
    bl_options = {"REGISTER", "UNDO"}

    mesh_scale: bpy.props.FloatVectorProperty(
        name="Mesh Scale", size=3, min=0.000001, max=1024.0,
        default=(1.0, 1.0, 1.0), precision=4,
    )
    render_scale: bpy.props.FloatVectorProperty(
        name="Render Scale", size=3, min=0.000001, max=1024.0,
        default=(1.0, 1.0, 1.0), precision=4,
    )

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == "MESH" and obj.get("cpm_import_id")
                    and "cpm_source_json" in obj
                    and "cpm_mesh_scale" in obj and "cpm_rscale" in obj)

    def invoke(self, context, event):
        obj = context.active_object
        try:
            self.mesh_scale = tuple(float(value) for value in obj.get("cpm_mesh_scale", (1, 1, 1)))
            self.render_scale = tuple(float(value) for value in obj.get("cpm_rscale", (1, 1, 1)))
        except (TypeError, ValueError, OverflowError):
            self.mesh_scale = self.render_scale = (1.0, 1.0, 1.0)
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        self.layout.label(text="CPM scale is inherited by nested child elements.")
        self.layout.prop(self, "mesh_scale")
        self.layout.prop(self, "render_scale")

    def execute(self, context):
        obj = context.active_object
        mesh = tuple(float(value) for value in self.mesh_scale)
        render = tuple(float(value) for value in self.render_scale)
        combined = tuple(mesh[i] * render[i] for i in range(3))
        if any(not math.isfinite(value) or value <= 1e-6 or value > 1024.0 for value in combined):
            self.report({"ERROR"}, "Combined CPM scale must be finite and between 0.000001 and 1024")
            return {"CANCELLED"}
        old_mesh = list(obj.get("cpm_mesh_scale", (1, 1, 1)))
        old_render = list(obj.get("cpm_rscale", (1, 1, 1)))
        obj["cpm_mesh_scale"] = list(mesh)
        obj["cpm_rscale"] = list(render)
        try:
            result = bpy.ops.minecraft.apply_cpm_scale_properties("EXEC_DEFAULT")
        except (RuntimeError, TypeError) as exc:
            obj["cpm_mesh_scale"] = old_mesh
            obj["cpm_rscale"] = old_render
            self.report({"ERROR"}, "Could not apply CPM scale: " + str(exc))
            return {"CANCELLED"}
        if "FINISHED" not in result:
            obj["cpm_mesh_scale"] = old_mesh
            obj["cpm_rscale"] = old_render
            self.report({"ERROR"}, "CPM scale application was cancelled")
            return {"CANCELLED"}
        return {"FINISHED"}


class CPMEditTextureProperties(Operator):
    bl_idname = "minecraft.edit_cpm_texture_properties"
    bl_label = "Edit CPM Texture Properties"
    bl_options = {"REGISTER", "UNDO"}

    texture_enabled: bpy.props.BoolProperty(name="Use Texture", default=True)
    texture_size: bpy.props.IntProperty(name="Texture Size", default=1, min=0, max=64)
    single_texture: bpy.props.BoolProperty(name="Single Texture", default=False)
    recolor: bpy.props.BoolProperty(name="Recolor", default=False)
    glow: bpy.props.BoolProperty(name="Glow", default=False)
    color: bpy.props.FloatVectorProperty(
        name="Element Color", subtype="COLOR", size=3,
        min=0.0, max=1.0, default=(1.0, 1.0, 1.0),
    )

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == "MESH" and obj.get("cpm_import_id")
                    and "cpm_source_json" in obj)

    def invoke(self, context, event):
        obj = context.active_object
        try:
            source = json.loads(obj.get("cpm_source_json", "{}"))
        except (TypeError, ValueError):
            source = {}
        if not isinstance(source, dict):
            source = {}
        self.texture_enabled = bool(source.get("texture", obj.get("cpm_texture", True)))
        try:
            self.texture_size = max(0, min(64, int(source.get("textureSize", obj.get("cpm_texture_size", 1)))))
        except (TypeError, ValueError, OverflowError):
            self.texture_size = 1
        self.single_texture = bool(source.get("singleTex", obj.get("cpm_single_tex", False)))
        self.recolor = bool(source.get("recolor", obj.get("cpm_recolor", False)))
        self.glow = bool(source.get("glow", obj.get("cpm_glow", False)))
        color = str(source.get("color", obj.get("cpm_color", "ffffff"))).strip().lstrip("#")
        try:
            rgb = int(color or "ffffff", 16) & 0xFFFFFF
        except ValueError:
            rgb = 0xFFFFFF
        self.color = (
            ((rgb >> 16) & 255) / 255.0,
            ((rgb >> 8) & 255) / 255.0,
            (rgb & 255) / 255.0,
        )
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "texture_enabled")
        row = layout.row()
        row.enabled = self.texture_enabled
        row.prop(self, "texture_size")
        row = layout.row()
        row.enabled = self.texture_enabled and self.texture_size > 0
        row.prop(self, "single_texture")
        row = layout.row()
        row.enabled = self.texture_enabled and self.texture_size > 0
        row.prop(self, "recolor")
        layout.prop(self, "glow")
        layout.prop(self, "color")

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
        old_single = bool(source.get("singleTex", False))
        new_single = bool(self.single_texture)
        try:
            old_texture_size = int(source.get("textureSize", 1))
            new_texture_size = int(self.texture_size)
        except (TypeError, ValueError, OverflowError):
            self.report({"ERROR"}, "CPM texture size must be an integer")
            return {"CANCELLED"}
        if new_texture_size > 0 and "faceUV" not in source and (
            old_single != new_single or old_texture_size != new_texture_size
        ):
            if not obj.data.uv_layers or obj.data.uv_layers.active is None:
                self.report({"ERROR"}, "Texture mapping changes require an active UV map")
                return {"CANCELLED"}
            try:
                size_data = source.get("size", {})
                size = [float(size_data[key]) for key in ("x", "y", "z")]
                uv = [int(source.get("u", 0)), int(source.get("v", 0))]
                from . import import_cpmproject, texture_sheet_tools
                skin_size = list(texture_sheet_tools._skin_grid(context.scene))
                if new_single:
                    import_cpmproject.process_single_tex(
                        obj, uv, size, skin_size, int(self.texture_size),
                        float(source.get("mcScale", 0)))
                else:
                    import_cpmproject.process_uv(
                        obj, uv, size, skin_size, bool(source.get("mirror", False)))
                obj["cpm_uv_baseline"] = json.dumps(
                    [[round(float(value), 8) for value in loop.uv]
                     for loop in obj.data.uv_layers.active.data],
                    separators=(",", ":"))
            except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
                self.report({"ERROR"}, "Could not update CPM texture mapping: " + str(exc))
                return {"CANCELLED"}

        rgb = tuple(max(0, min(255, int(round(float(channel) * 255.0)))) for channel in self.color)
        color_hex = "{:02x}{:02x}{:02x}".format(*rgb)
        source.update({
            "texture": bool(self.texture_enabled),
            "textureSize": int(self.texture_size),
            "singleTex": new_single,
            "recolor": bool(self.recolor),
            "glow": bool(self.glow),
            "color": color_hex,
        })
        obj["cpm_texture"] = bool(self.texture_enabled)
        obj["cpm_texture_size"] = int(self.texture_size)
        obj["cpm_single_tex"] = new_single
        obj["cpm_recolor"] = bool(self.recolor)
        obj["cpm_glow"] = bool(self.glow)
        obj["cpm_color"] = color_hex
        obj["cpm_source_json"] = json.dumps(
            source, separators=(",", ":"), ensure_ascii=False)
        try:
            from . import import_cpmproject
            import_cpmproject.refresh_cpm_material_preview(obj)
        except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
            self.report({"WARNING"}, "Texture properties saved, but material preview refresh failed: " + str(exc))
        return {"FINISHED"}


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


CLASSES = (CPMEditOffset, CPMApplyRootScale, CPMApplyPartScaleLocal, CPMEditMCScale, CPMEditCopyTransform, CPMEditScaleProperties, CPMEditTextureProperties, CPMSetItemRenderer)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
