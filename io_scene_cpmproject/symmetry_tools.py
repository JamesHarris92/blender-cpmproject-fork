"""Editable CPM symmetry planes and linked mirrored-part pairs.

A plane is an Empty whose local Z axis is its normal; its visible circle lies in the plane. Mirrored pairs retain
their source/partner relationship in custom properties and are synchronized
by a guarded depsgraph handler while the scene symmetry switch is enabled.
"""
import bpy
import hashlib
import json
from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty
from bpy.types import Operator, Panel
from mathutils import Matrix, Vector


_SYNCING = False
PAIR_KEY = "cpm_symmetry_pair"
SOURCE_KEY = "cpm_symmetry_source"
PLANE_KEY = "cpm_symmetry_plane"
PLANE_MARKER = "cpm_symmetry_is_plane"



def _plane_lock_update(obj, context):
    obj.hide_select = bool(obj.cpm_symmetry_plane_locked)


def _plane_object(scene, obj):
    plane_name = obj.get(PLANE_KEY, "")
    plane = scene.objects.get(plane_name)
    if plane is None:
        plane = scene.cpm_symmetry_plane
    return plane


def _plane_matrix(scene, obj):
    plane = _plane_object(scene, obj)
    return plane.matrix_world.copy() if plane else Matrix.Identity(4)


def _plane_enabled(scene, obj):
    plane = _plane_object(scene, obj)
    return bool(plane and plane.get(PLANE_MARKER) and plane.cpm_symmetry_plane_enabled)


def _reflection(plane_matrix):
    mirror_local = Matrix.Diagonal((1.0, 1.0, -1.0, 1.0))
    return plane_matrix @ mirror_local @ plane_matrix.inverted_safe()


def _partner(scene, obj):
    name = obj.get(PAIR_KEY, "")
    return scene.objects.get(name) if name else None



def _cpm_mesh_signature(mesh):
    payload = (
        tuple(tuple(round(float(component), 8) for component in vertex.co) for vertex in mesh.vertices),
        tuple(tuple(int(index) for index in polygon.vertices) for polygon in mesh.polygons),
    )
    return hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode("utf-8")).hexdigest()


def _local_geometry_reflection(obj):
    mesh = obj.data
    if not mesh or not mesh.vertices:
        return Matrix.Identity(4)
    mins = [min(vertex.co[axis] for vertex in mesh.vertices) for axis in range(3)]
    maxs = [max(vertex.co[axis] for vertex in mesh.vertices) for axis in range(3)]
    center = Vector(tuple((mins[axis] + maxs[axis]) * 0.5 for axis in range(3)))
    to_center = Matrix.Translation(center)
    from_center = Matrix.Translation(-center)
    reflect_x = Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0))
    return to_center @ reflect_x @ from_center


def _mirror_uv_layers(source_obj, target_obj):
    source_mesh = source_obj.data
    target_mesh = target_obj.data
    if (len(source_mesh.vertices) != len(target_mesh.vertices)
        or len(source_mesh.loops) != len(target_mesh.loops)
        or len(source_mesh.polygons) != len(target_mesh.polygons)):
        return False
    local_reflection = _local_geometry_reflection(source_obj)
    vertex_map = {}
    for target_vertex in target_mesh.vertices:
        source_coordinate = local_reflection @ target_vertex.co
        nearest = min(source_mesh.vertices,
                      key=lambda vertex: (vertex.co - source_coordinate).length_squared)
        if (nearest.co - source_coordinate).length_squared > 1e-6:
            return False
        vertex_map[target_vertex.index] = nearest.index
    source_polygons = {
        frozenset(poly.vertices): poly for poly in source_mesh.polygons
    }
    polygon_map = {}
    for target_poly in target_mesh.polygons:
        mapped_vertices = frozenset(vertex_map[index] for index in target_poly.vertices)
        source_poly = source_polygons.get(mapped_vertices)
        if source_poly is None:
            return False
        polygon_map[target_poly.index] = source_poly
    for source_layer in source_mesh.uv_layers:
        target_layer = target_mesh.uv_layers.get(source_layer.name)
        if target_layer is None:
            target_layer = target_mesh.uv_layers.new(name=source_layer.name)
        for target_poly in target_mesh.polygons:
            source_poly = polygon_map[target_poly.index]
            source_loop_by_vertex = {
                source_mesh.loops[index].vertex_index: index
                for index in source_poly.loop_indices
            }
            for target_loop_index in target_poly.loop_indices:
                target_vertex_index = target_mesh.loops[target_loop_index].vertex_index
                source_vertex_index = vertex_map[target_vertex_index]
                source_loop_index = source_loop_by_vertex[source_vertex_index]
                target_layer.data[target_loop_index].uv = source_layer.data[source_loop_index].uv
            target_poly.hide = source_poly.hide
    if source_mesh.uv_layers.active:
        active = target_mesh.uv_layers.get(source_mesh.uv_layers.active.name)
        if active:
            target_mesh.uv_layers.active_index = list(target_mesh.uv_layers).index(active)
    target_mesh.update()
    return True


def _sync_element_properties(source, target):
    protected = {
        "cpm_import_id", "cpm_root_id", "cpm_root_index", "cpm_store_id", "cpm_name",
        "cpm_mesh_baseline", "cpm_face_topology_baseline", "cpm_uv_baseline",
        "cpm_symmetry_pair", "cpm_symmetry_source", "cpm_symmetry_plane",
        "cpm_rig_object", "cpm_rig_bone",
    }
    for key in source.keys():
        if key.startswith("cpm_") and key not in protected:
            try:
                value = source[key]
                if hasattr(value, "to_list"):
                    value = value.to_list()
                target[key] = value
            except (TypeError, ValueError, RuntimeError):
                continue



def _sync_existing_pairs(scene, plane_name=None):
    global _SYNCING
    if _SYNCING or not scene.cpm_symmetry_enabled:
        return
    _SYNCING = True
    try:
        for source in scene.objects:
            if not source.get(SOURCE_KEY):
                continue
            if plane_name and source.get(PLANE_KEY) != plane_name:
                continue
            if not _plane_enabled(scene, source):
                continue
            target = _partner(scene, source)
            if target is None:
                continue
            target.matrix_world = _reflection(_plane_matrix(scene, source)) @ source.matrix_world @ _local_geometry_reflection(source)
            target.hide_viewport = source.hide_viewport
            target.hide_render = source.hide_render
            _sync_element_properties(source, target)
            if source.type == "MESH" and target.type == "MESH":
                _mirror_uv_layers(source, target)
    finally:
        _SYNCING = False


def _master_symmetry_update(scene, context):
    if scene.cpm_symmetry_enabled:
        _sync_existing_pairs(scene)


def _plane_enabled_update(plane, context):
    if not plane.cpm_symmetry_plane_enabled or context.scene is None:
        return
    _sync_existing_pairs(context.scene, plane.name)


def _sync_handler(scene, depsgraph):
    global _SYNCING
    if _SYNCING or not scene.cpm_symmetry_enabled:
        return
    changed_objects = []
    changed_meshes = []
    for update in depsgraph.updates:
        datablock = update.id
        if isinstance(datablock, bpy.types.Object) and datablock.get(SOURCE_KEY):
            if datablock.name not in changed_objects:
                changed_objects.append(datablock.name)
        elif isinstance(datablock, bpy.types.Mesh):
            changed_meshes.append(datablock)
    if not changed_objects and not changed_meshes:
        return
    _SYNCING = True
    try:
        for mesh in changed_meshes:
            for source in scene.objects:
                if (source.type != "MESH" or source.data != mesh
                        or not source.get(SOURCE_KEY) or not _plane_enabled(scene, source)):
                    continue
                target = _partner(scene, source)
                if target and target.type == "MESH" and target.data is not mesh:
                    _mirror_uv_layers(source, target)
        for name in changed_objects:
            source = scene.objects.get(name)
            if source is None:
                continue
            target = _partner(scene, source)
            if target is None or not _plane_enabled(scene, source):
                continue
            target.matrix_world = _reflection(_plane_matrix(scene, source)) @ source.matrix_world @ _local_geometry_reflection(source)
            target.hide_viewport = source.hide_viewport
            target.hide_render = source.hide_render
            _sync_element_properties(source, target)
    finally:
        _SYNCING = False


class CPMAddSymmetryPlane(Operator):
    bl_idname = "minecraft.add_cpm_symmetry_plane"
    bl_label = "Add Symmetry Plane"
    bl_options = {"REGISTER", "UNDO"}

    preset: EnumProperty(
        name="Preset",
        items=(
            ("VERTICAL_X", "Vertical (YZ)", "Plane normal along X"),
            ("VERTICAL_Y", "Vertical (XZ)", "Plane normal along Y"),
            ("HORIZONTAL", "Horizontal (XY)", "Plane normal along Z"),
            ("DIAGONAL_XY", "Diagonal 45°", "Vertical plane rotated 45° around Z"),
            ("CUSTOM", "Custom Orientation", "Create a freely movable and rotatable plane"),
        ),
        default="VERTICAL_X",
    )

    def execute(self, context):
        scene = context.scene
        empty = bpy.data.objects.new("CPM Symmetry Plane", None)
        scene.collection.objects.link(empty)
        empty.empty_display_type = "CIRCLE"
        empty.empty_display_size = 2.0
        empty.show_in_front = True
        empty[PLANE_MARKER] = True
        empty.cpm_symmetry_plane_enabled = True
        normals = {
            "VERTICAL_X": Vector((1.0, 0.0, 0.0)),
            "VERTICAL_Y": Vector((0.0, 1.0, 0.0)),
            "HORIZONTAL": Vector((0.0, 0.0, 1.0)),
            "DIAGONAL_XY": Vector((1.0, 1.0, 0.0)).normalized(),
        }
        if self.preset in normals:
            empty.rotation_euler = normals[self.preset].to_track_quat("Z", "Y").to_euler()
        scene.cpm_symmetry_plane = empty
        scene.cpm_symmetry_enabled = True
        for obj in context.selected_objects:
            obj.select_set(False)
        empty.select_set(True)
        context.view_layer.objects.active = empty
        return {"FINISHED"}


class CPMCreateMirroredPair(Operator):
    bl_idname = "minecraft.create_cpm_mirrored_pair"
    bl_label = "Create Mirrored Part Pair"
    bl_description = "Duplicate selected CPM parts across the active symmetry plane and link their transforms"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        plane = scene.cpm_symmetry_plane
        if plane is None or not plane.get(PLANE_MARKER):
            self.report({"ERROR"}, "Add or select a symmetry plane first")
            return {"CANCELLED"}
        if not plane.cpm_symmetry_plane_enabled:
            self.report({"ERROR"}, "Enable the active symmetry plane first")
            return {"CANCELLED"}
        selected = list(context.selected_objects)
        active_import_id = str(scene.get("cpm_import_id", ""))
        if not selected or any(
            obj.type != "MESH" or not active_import_id
            or str(obj.get("cpm_import_id", "")) != active_import_id
            for obj in selected
        ):
            self.report({"ERROR"}, "Select CPM child cube parts from the active project.")
            return {"CANCELLED"}
        if any("cpm_root_index" in obj for obj in selected):
            self.report({"ERROR"}, "Select child parts, not CPM root groups. Root-pair mapping is not implemented yet.")
            return {"CANCELLED"}
        for obj in selected:
            if (len(obj.data.vertices) != 8 or len(obj.data.polygons) != 6
                or any(len(poly.vertices) != 4 for poly in obj.data.polygons)):
                self.report({"ERROR"}, obj.name + " is not an exportable CPM cube")
                return {"CANCELLED"}
            baseline = obj.get("cpm_mesh_baseline", "")
            if baseline and baseline != _cpm_mesh_signature(obj.data):
                self.report({"ERROR"}, obj.name + " has unsupported mesh edits; restore its CPM cube first")
                return {"CANCELLED"}
            if any(float(value) < 0.0 for value in obj.scale):
                self.report({"ERROR"}, obj.name + " has negative scale, which cannot be mirrored safely")
                return {"CANCELLED"}
        if any(_partner(scene, obj) for obj in selected):
            self.report({"ERROR"}, "One or more selected parts already belong to a mirror pair. Break the old link first.")
            return {"CANCELLED"}
        sources = selected
        if not sources:
            self.report({"ERROR"}, "Select at least one CPM child part")
            return {"CANCELLED"}
        reflection = _reflection(plane.matrix_world.copy())
        used_store_ids = set()
        for obj in scene.objects:
            if str(obj.get("cpm_import_id", "")) != active_import_id:
                continue
            raw_store_id = obj.get("cpm_store_id", obj.get("cpm_root_store_id"))
            try:
                used_store_ids.add(int(raw_store_id))
            except (TypeError, ValueError):
                continue
        next_store_id = max(used_store_ids or {5}) + 1
        created = []
        for source in sources:
            target = source.copy()
            for constraint in list(target.constraints):
                if constraint.name.startswith("CPM Rig: "):
                    target.constraints.remove(constraint)
            if hasattr(target, "cpm_rig_target"):
                target.cpm_rig_target = None
            for rig_key in ("cpm_rig_object", "cpm_rig_bone"):
                if rig_key in target:
                    del target[rig_key]
            if source.data is not None:
                target.data = source.data.copy()
                _mirror_uv_layers(source, target)
            target.name = source.name + "_Mirror"
            if source.users_collection:
                source.users_collection[0].objects.link(target)
            else:
                scene.collection.objects.link(target)
            source[PAIR_KEY] = target.name
            source[SOURCE_KEY] = True
            source[PLANE_KEY] = plane.name
            target[PAIR_KEY] = source.name
            target[SOURCE_KEY] = False
            target[PLANE_KEY] = plane.name
            if "cpm_name" in source:
                target["cpm_name"] = str(source["cpm_name"]) + " Mirror"
            target["cpm_store_id"] = str(next_store_id)
            used_store_ids.add(next_store_id)
            next_store_id += 1
            created.append(target)
        # Keep mirrored children under their mirrored parent when that parent
        # was included in the same pair-creation operation.
        for source, target in zip(sources, created):
            if source.parent and _partner(scene, source.parent):
                target.parent = _partner(scene, source.parent)
            target.matrix_world = reflection @ source.matrix_world @ _local_geometry_reflection(source)
        bpy.ops.object.select_all(action="DESELECT")
        for obj in created:
            obj.select_set(True)
        context.view_layer.objects.active = created[0]
        scene.cpm_symmetry_enabled = True
        return {"FINISHED"}


class CPMSetActiveSymmetryPlane(Operator):
    bl_idname = "minecraft.set_cpm_symmetry_active_plane"
    bl_label = "Use Symmetry Plane"
    bl_description = "Make this saved symmetry plane active for new mirrored parts"
    bl_options = {"REGISTER", "UNDO"}

    plane_name: StringProperty(name="Plane Name", options={"HIDDEN"})

    def execute(self, context):
        plane = context.scene.objects.get(self.plane_name)
        if plane is None or not plane.get(PLANE_MARKER):
            self.report({"ERROR"}, "Symmetry plane no longer exists")
            return {"CANCELLED"}
        context.scene.cpm_symmetry_plane = plane
        return {"FINISHED"}


class CPMDetachSymmetryPair(Operator):
    bl_idname = "minecraft.detach_cpm_symmetry_pair"
    bl_label = "Break Mirror Link"
    bl_description = "Keep the mirrored parts but stop synchronizing their transforms"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        detached = 0
        for obj in context.selected_objects:
            other = _partner(context.scene, obj)
            if other:
                other.pop(PAIR_KEY, None)
                other.pop(SOURCE_KEY, None)
                other.pop(PLANE_KEY, None)
                detached += 1
            obj.pop(PAIR_KEY, None)
            obj.pop(SOURCE_KEY, None)
            obj.pop(PLANE_KEY, None)
        self.report({"INFO"}, "Detached {} mirror pair(s)".format(detached))
        return {"FINISHED"}



class CPMSetSymmetryDriver(Operator):
    bl_idname = "minecraft.set_cpm_symmetry_driver"
    bl_label = "Make Selected Side the Driver"
    bl_description = "Choose which side of a mirror pair drives synchronized edits"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        obj = context.active_object
        if obj is None or _partner(context.scene, obj) is None:
            self.report({"ERROR"}, "Make one side of a mirror pair active")
            return {"CANCELLED"}
        other = _partner(context.scene, obj)
        obj[SOURCE_KEY] = True
        other[SOURCE_KEY] = False
        return {"FINISHED"}


class CPMSymmetryPanel(Panel):
    bl_label = "Model Symmetry"
    bl_idname = "VIEW3D_PT_cpm_model_symmetry"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_model"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        layout.prop(scene, "cpm_symmetry_enabled", text="Symmetry Enabled", toggle=True,
                    icon="MOD_MIRROR")
        layout.operator_menu_enum("minecraft.add_cpm_symmetry_plane", "preset",
                                  text="Add Preset / Custom Plane", icon="EMPTY_AXIS")
        planes = [obj for obj in scene.objects if obj.get(PLANE_MARKER)]
        if planes:
            layout.label(text="Saved Planes (toggle each independently)")
            for plane in sorted(planes, key=lambda item: item.name):
                row = layout.row(align=True)
                row.prop(plane, "cpm_symmetry_plane_enabled", text=plane.name, toggle=True)
                activate = row.operator("minecraft.set_cpm_symmetry_active_plane",
                                         text="Active" if plane == scene.cpm_symmetry_plane else "Use")
                activate.plane_name = plane.name
        if scene.cpm_symmetry_plane:
            box = layout.box()
            box.label(text="Active Plane")
            box.prop(scene, "cpm_symmetry_plane", text="")
            box.prop(scene.cpm_symmetry_plane, "location", text="Position")
            box.prop(scene.cpm_symmetry_plane, "rotation_euler", text="Rotation")
            box.prop(scene.cpm_symmetry_plane, "cpm_symmetry_plane_locked",
                     text="Lock Plane", toggle=True)
            box.label(text="Unlock to move or rotate the plane in the viewport.")
        else:
            layout.label(text="Add a plane to begin.", icon="INFO")
        layout.operator("minecraft.create_cpm_mirrored_pair", icon="DUPLICATE")
        layout.operator("minecraft.set_cpm_symmetry_driver", icon="ARROW_LEFTRIGHT")
        layout.operator("minecraft.detach_cpm_symmetry_pair", icon="UNLINKED")
        layout.label(text="Disable symmetry for independent asymmetrical edits.")
        layout.label(text="Transforms and CPM properties synchronize.")
        layout.label(text="Compatible cube UV edits mirror to corresponding faces.")
        layout.label(text="CPM export still requires supported cube geometry.")


CLASSES = (CPMAddSymmetryPlane, CPMCreateMirroredPair, CPMSetSymmetryDriver, CPMSetActiveSymmetryPlane, CPMDetachSymmetryPair, CPMSymmetryPanel)


def register():
    bpy.types.Object.cpm_symmetry_plane_enabled = BoolProperty(
        name="Symmetry Plane Enabled",
        description="Enable or suspend mirrored editing for pairs assigned to this plane",
        default=True,
        update=_plane_enabled_update,
    )
    bpy.types.Object.cpm_symmetry_plane_locked = BoolProperty(
        name="Lock Symmetry Plane",
        description="Prevent accidental viewport selection or movement of this plane",
        default=False,
        update=_plane_lock_update,
    )
    bpy.types.Scene.cpm_symmetry_enabled = BoolProperty(
        name="Symmetry Enabled", description="Master switch for linked mirrored-part editing",
        default=False, update=_master_symmetry_update)
    bpy.types.Scene.cpm_symmetry_plane = PointerProperty(
        name="Active Symmetry Plane", type=bpy.types.Object,
        description="The movable and rotatable plane used for mirrored modeling")
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    if _sync_handler not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_sync_handler)


def unregister():
    if _sync_handler in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_sync_handler)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    for name in ("cpm_symmetry_plane", "cpm_symmetry_enabled"):
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    for name in ("cpm_symmetry_plane_locked", "cpm_symmetry_plane_enabled"):
        if hasattr(bpy.types.Object, name):
            delattr(bpy.types.Object, name)
