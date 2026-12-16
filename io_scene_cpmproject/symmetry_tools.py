"""Editable CPM symmetry planes and linked mirrored-part pairs.

A plane is an Empty whose local X axis is its normal. Mirrored pairs retain
their source/partner relationship in custom properties and are synchronized
by a guarded depsgraph handler while the scene symmetry switch is enabled.
"""
import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty
from bpy.types import Operator, Panel
from mathutils import Matrix, Vector


_SYNCING = False
PAIR_KEY = "cpm_symmetry_pair"
SOURCE_KEY = "cpm_symmetry_source"
PLANE_KEY = "cpm_symmetry_plane"


def _plane_matrix(scene, obj):
    plane_name = obj.get(PLANE_KEY, "")
    plane = scene.objects.get(plane_name)
    if plane is None:
        plane = scene.cpm_symmetry_plane
    return plane.matrix_world.copy() if plane else Matrix.Identity(4)


def _reflection(plane_matrix):
    mirror_local = Matrix.Diagonal((1.0, 1.0, -1.0, 1.0))
    return plane_matrix @ mirror_local @ plane_matrix.inverted_safe()


def _partner(scene, obj):
    name = obj.get(PAIR_KEY, "")
    return scene.objects.get(name) if name else None


def _sync_handler(scene, depsgraph):
    global _SYNCING
    if _SYNCING or not scene.cpm_symmetry_enabled:
        return
    changed = []
    for update in depsgraph.updates:
        obj = update.id
        if isinstance(obj, bpy.types.Object) and obj.get(SOURCE_KEY) and obj.name not in changed:
            changed.append(obj.name)
    if not changed:
        return
    _SYNCING = True
    try:
        for name in changed:
            source = scene.objects.get(name)
            if source is None:
                continue
            target = _partner(scene, source)
            if target is None:
                continue
            reflection = _reflection(_plane_matrix(scene, source))
            target.matrix_world = reflection @ source.matrix_world
            target.hide_viewport = source.hide_viewport
            target.hide_render = source.hide_render
            if source.type == "MESH" and target.type == "MESH":
                # Keep dimensions in step; geometry edits to mesh data are not
                # destructively mirrored, but transform edits remain linked.
                target.dimensions = source.dimensions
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
        if plane is None:
            self.report({"ERROR"}, "Add or select a symmetry plane first")
            return {"CANCELLED"}
        sources = [obj for obj in context.selected_objects if obj.type in {"MESH", "EMPTY"}]
        if not sources:
            self.report({"ERROR"}, "Select at least one model part")
            return {"CANCELLED"}
        reflection = _reflection(plane.matrix_world.copy())
        created = []
        for source in sources:
            target = source.copy()
            target.name = source.name + "_Mirror"
            context.collection.objects.link(target)
            target.matrix_world = reflection @ source.matrix_world
            source[PAIR_KEY] = target.name
            source[SOURCE_KEY] = True
            source[PLANE_KEY] = plane.name
            target[PAIR_KEY] = source.name
            target[SOURCE_KEY] = False
            target[PLANE_KEY] = plane.name
            created.append(target)
        bpy.ops.object.select_all(action="DESELECT")
        for obj in created:
            obj.select_set(True)
        context.view_layer.objects.active = created[0]
        scene.cpm_symmetry_enabled = True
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
        selected = [obj for obj in context.selected_objects if _partner(context.scene, obj)]
        if not selected:
            self.report({"ERROR"}, "Select one side of a linked mirror pair")
            return {"CANCELLED"}
        for obj in selected:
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
    bl_parent_id = "VIEW3D_PT_cpm_studio_home"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        layout.prop(scene, "cpm_symmetry_enabled", text="Symmetry Enabled", toggle=True,
                    icon="MOD_MIRROR")
        layout.operator_menu_enum("minecraft.add_cpm_symmetry_plane", "preset",
                                  text="Add Preset / Custom Plane", icon="EMPTY_AXIS")
        if scene.cpm_symmetry_plane:
            box = layout.box()
            box.label(text="Active Plane")
            box.prop(scene, "cpm_symmetry_plane", text="")
            box.prop(scene.cpm_symmetry_plane, "location", text="Position")
            box.prop(scene.cpm_symmetry_plane, "rotation_euler", text="Rotation")
            box.label(text="Move or rotate this Empty to reposition the plane.")
        else:
            layout.label(text="Add a plane to begin.", icon="INFO")
        layout.operator("minecraft.create_cpm_mirrored_pair", icon="DUPLICATE")
        layout.operator("minecraft.set_cpm_symmetry_driver", icon="ARROW_LEFTRIGHT")
        layout.operator("minecraft.detach_cpm_symmetry_pair", icon="UNLINKED")
        layout.label(text="Disable symmetry for independent asymmetrical edits.")
        layout.label(text="Paired parts share mesh data: vertex and UV edits affect both.")
        layout.label(text="Transforms are reflected across the active plane.")


CLASSES = (CPMAddSymmetryPlane, CPMCreateMirroredPair, CPMSetSymmetryDriver, CPMDetachSymmetryPair, CPMSymmetryPanel)


def register():
    bpy.types.Scene.cpm_symmetry_enabled = BoolProperty(
        name="Symmetry Enabled", description="Master switch for linked mirrored-part editing",
        default=False)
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
