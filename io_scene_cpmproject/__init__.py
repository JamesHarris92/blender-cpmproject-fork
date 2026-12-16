# ExportHelper is a helper class, defines filename and
# invoke() function which calls the file selector.
import bpy
import json
import math
import hashlib
import os
import re
from bpy_extras.io_utils import ImportHelper, ExportHelper
from bpy.props import StringProperty, BoolProperty, EnumProperty, IntProperty, FloatProperty
from bpy.types import Operator, Panel

from . import import_cpmproject
from . import export_cpmproject
from . import template_tools
from . import tag_tools
from . import project_settings
from . import safety_profiles
from . import keymap_tools
from . import project_lifecycle
from . import description_tools
from . import texture_animation_tools
from . import texture_sheet_tools
from . import model_tree
from . import diagnostics
from . import element_tools
from . import texture_bake
from . import studio_workspace
from . import symmetry_tools
from . import rig_tools

import importlib
importlib.reload(import_cpmproject)
importlib.reload(export_cpmproject)
importlib.reload(template_tools)
importlib.reload(tag_tools)
importlib.reload(project_settings)
importlib.reload(safety_profiles)
importlib.reload(keymap_tools)
importlib.reload(project_lifecycle)
importlib.reload(description_tools)
importlib.reload(texture_animation_tools)
importlib.reload(texture_sheet_tools)
importlib.reload(model_tree)
importlib.reload(diagnostics)
importlib.reload(element_tools)
importlib.reload(texture_bake)
importlib.reload(studio_workspace)
importlib.reload(symmetry_tools)
importlib.reload(rig_tools)

class ImportCPMProject(Operator, ImportHelper):
    """Import Minecraft .cpmproject file"""
    bl_idname = "minecraft.import_cpmproject"
    bl_label = "Import a Minecraft .cpmproject model"
    bl_options = {"REGISTER", "UNDO"}

    # ImportHelper mixin class uses this
    filename_ext = ".cpmproject"

    filter_glob: StringProperty(
        default="*.cpmproject",
        options={"HIDDEN"},
        maxlen=255,  # Max internal buffer length, longer would be clamped.
    )

    import_uvs: BoolProperty(
        name="Import UVs",
        description="Import UVs",
        default=True,
    )

    import_textures: BoolProperty(
        name="Import Textures",
        description="Import skin.png and create a Blender material",
        default=True,
    )

    working_scale: FloatProperty(
        name="Blender Working Scale",
        description="Display the complete CPM model at this scale; export retains standard CPM dimensions",
        default=0.1,
        min=0.001,
        max=10.0,
        precision=3,
    )

    confirmed: BoolProperty(default=False, options={"HIDDEN"})

    def invoke(self, context, event):
        has_project = any(obj.get("cpm_import_id") for obj in context.scene.objects)
        if has_project and project_lifecycle.project_is_dirty(context):
            self.confirmed = True
            return context.window_manager.invoke_props_dialog(self, width=420)
        return ImportHelper.invoke(self, context, event)

    def draw(self, context):
        layout = self.layout
        if self.confirmed:
            layout.label(text="Opening another CPM project replaces the loaded model.", icon="ERROR")
            layout.label(text="Export the current project first if you want to keep it.")
        layout.prop(self, "import_uvs")
        layout.prop(self, "import_textures")
        layout.prop(self, "working_scale")

    def execute(self, context):
        if self.confirmed and not self.filepath:
            context.window_manager.fileselect_add(self)
            return {"RUNNING_MODAL"}
        args = self.as_keywords()
        try:
            previous = project_lifecycle._capture_previous_project(context.scene)
            try:
                import_cpmproject.set_cpm_texture_animation_preview(context.scene, False)
            except (AttributeError, TypeError, ValueError):
                pass
            result = import_cpmproject.load(context, **args)
            if "FINISHED" in result:
                current_import_id = str(context.scene.get("cpm_import_id", ""))
                project_lifecycle._remove_previous_project(
                    context.scene, previous, current_import_id)
                context.scene["cpmproject_last_filepath"] = os.path.abspath(self.filepath)
                context.scene["cpmproject_name"] = os.path.basename(self.filepath)
                context.scene["cpmproject_is_new"] = False
                project_lifecycle.record_recent_project(context, self.filepath)
                texture_animation_tools.load_from_scene(context.scene)
                project_lifecycle.mark_project_clean(context)
            return result
        except Exception as exc:
            self.report({'ERROR'}, "CPM import failed: {}".format(exc))
            return {'CANCELLED'}

class RefreshCPMMaterialPreview(Operator):
    """Refresh selected CPM material previews after editing CPM custom properties"""
    bl_idname = "minecraft.refresh_cpm_material_preview"
    bl_label = "Refresh CPM Material Preview"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        refreshed = 0
        for obj in context.selected_objects:
            if import_cpmproject.refresh_cpm_material_preview(obj):
                refreshed += 1
        self.report({'INFO'}, "Refreshed {} CPM material preview(s)".format(refreshed))
        return {'FINISHED'}


class CPMProjectPanel(Panel):
    bl_label = "CPM Project"
    bl_idname = "VIEW3D_PT_cpmproject_tools"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "CPM"

    def draw(self, context):
        layout = self.layout
        layout.label(text="Material preview")
        layout.operator(RefreshCPMMaterialPreview.bl_idname, icon='MATERIAL')




# Animation browser state is derived from the Actions imported from CPM JSON.
_CPM_ANIMATION_ITEMS = []


def _cpm_animation_items(scene, context):
    global _CPM_ANIMATION_ITEMS
    files = {}
    for action in bpy.data.actions:
        path = action.get("cpm_animation_file")
        if path:
            files[path] = path
    try:
        editable = json.loads(scene.get('cpm_editable_json_files', '{}'))
        if isinstance(editable, dict):
            for path in editable:
                if isinstance(path, str) and path.startswith('animations/') and path.endswith('.json'):
                    files[path] = path
    except (TypeError, ValueError):
        pass
    _CPM_ANIMATION_ITEMS = [
        (path, path.rsplit("/", 1)[-1].removesuffix(".json"), path)
        for path in sorted(files)
    ]
    return _CPM_ANIMATION_ITEMS


_CPM_TEST_TRANSFORM_SNAPSHOT_KEY = 'cpm_animation_test_transform_snapshot'


def _cpm_capture_animation_test_transforms(scene):
    if scene.get(_CPM_TEST_TRANSFORM_SNAPSHOT_KEY):
        return
    snapshot = {}
    for obj in scene.objects:
        if not obj.get('cpm_import_id'):
            continue
        snapshot[obj.name] = {
            'location': list(obj.location),
            'rotation_euler': list(obj.rotation_euler),
            'scale': list(obj.scale),
        }
    scene[_CPM_TEST_TRANSFORM_SNAPSHOT_KEY] = json.dumps(snapshot, separators=(',', ':'))


def _cpm_restore_animation_test_transforms(scene, clear=False):
    raw = scene.get(_CPM_TEST_TRANSFORM_SNAPSHOT_KEY)
    if not raw:
        return False
    try:
        snapshot = json.loads(raw)
    except (TypeError, ValueError):
        snapshot = {}
    for name, transform in snapshot.items():
        obj = scene.objects.get(name)
        if obj is None:
            continue
        try:
            obj.location = transform.get('location', obj.location)
            obj.rotation_euler = transform.get('rotation_euler', obj.rotation_euler)
            obj.scale = transform.get('scale', obj.scale)
        except (TypeError, ValueError, ReferenceError):
            continue
    if clear and _CPM_TEST_TRANSFORM_SNAPSHOT_KEY in scene:
        del scene[_CPM_TEST_TRANSFORM_SNAPSHOT_KEY]
    return True


class CPMPreviewAnimation(Operator):
    """Preview the selected CPM animation using its imported NLA tracks"""
    bl_idname = "minecraft.preview_cpm_animation"
    bl_label = "Preview Animation"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        selected = scene.cpm_animation_selected
        if not selected:
            self.report({'WARNING'}, "No CPM animation is available")
            return {'CANCELLED'}

        _cpm_capture_animation_test_transforms(scene)
        matched = 0
        start = None
        end = None
        for obj in scene.objects:
            animation_data = obj.animation_data
            if not animation_data:
                continue
            for track in animation_data.nla_tracks:
                for strip in track.strips:
                    action = strip.action
                    if action and action.get("cpm_animation_file"):
                        is_selected = action.get("cpm_animation_file") == selected
                        if is_selected:
                            track.mute = False
                            matched += 1
                            frame_range = action.frame_range
                            start = frame_range[0] if start is None else min(start, frame_range[0])
                            end = frame_range[1] if end is None else max(end, frame_range[1])
        if not matched:
            self.report({'WARNING'}, "No imported tracks found for this animation")
            return {'CANCELLED'}

        scene.frame_start = max(1, int(start))
        scene.frame_end = max(scene.frame_start + 1, int(end + 1))
        scene.frame_set(scene.frame_start)

        # Selecting and unmuting NLA tracks only prepares the preview; it does
        # not advance the timeline. Start Blender's playback explicitly so the
        # button visibly plays the animation on desktop and Android builds.
        screen = context.screen
        if screen is None:
            self.report({'WARNING'}, "Animation tracks enabled, but no UI screen is available to start playback")
            return {'CANCELLED'}
        if not screen.is_animation_playing:
            try:
                bpy.ops.screen.animation_play()
            except RuntimeError as exc:
                self.report({'WARNING'}, "Tracks enabled, but playback could not start: {}".format(exc))
                return {'CANCELLED'}
        self.report({'INFO'}, "Playing {} CPM track(s)".format(matched))
        return {'FINISHED'}


class CPMStopAnimationPreview(Operator):
    """Mute CPM animation tracks and restore the base model pose"""
    bl_idname = "minecraft.stop_cpm_animation_preview"
    bl_label = "Stop Animation Preview"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        screen = context.screen
        if screen is not None and screen.is_animation_playing:
            bpy.ops.screen.animation_play()
        muted = 0
        for obj in context.scene.objects:
            animation_data = obj.animation_data
            if not animation_data:
                continue
            for track in animation_data.nla_tracks:
                if any(strip.action and strip.action.get("cpm_animation_file") for strip in track.strips):
                    track.mute = True
                    for strip in track.strips:
                        if strip.action and strip.action.get("cpm_animation_file"):
                            strip.use_animated_time = False
                    muted += 1
        _cpm_restore_animation_test_transforms(context.scene, clear=True)
        context.scene.frame_set(context.scene.frame_current)
        context.view_layer.update()
        self.report({'INFO'}, "Muted {} CPM animation track(s)".format(muted))
        return {'FINISHED'}


class CPMDuplicateElement(Operator):
    """Duplicate one CPM cube while assigning a fresh CPM storeID."""
    bl_idname = "minecraft.duplicate_cpm_element"
    bl_label = "Duplicate CPM Element"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.get('cpm_import_id') and
                    'cpm_source_json' in obj and 'cpm_root_index' not in obj and
                    obj.type == 'MESH')

    def execute(self, context):
        source = context.active_object
        try:
            source_data = json.loads(source.get('cpm_source_json', '{}'))
        except (TypeError, ValueError):
            self.report({'ERROR'}, "The selected CPM element has invalid source data")
            return {'CANCELLED'}
        if not isinstance(source_data, dict):
            self.report({'ERROR'}, "The selected CPM element has invalid source data")
            return {'CANCELLED'}

        used_ids = set()
        for obj in context.scene.objects:
            for key in ('cpm_store_id', 'cpm_root_store_id'):
                if key in obj:
                    try:
                        used_ids.add(int(obj[key]))
                    except (TypeError, ValueError):
                        pass
        next_id = 1
        while next_id in used_ids:
            next_id += 1

        created = []

        def duplicate_tree(original, new_parent, is_root=False):
            nonlocal next_id
            try:
                node_data = json.loads(original.get('cpm_source_json', '{}'))
            except (TypeError, ValueError):
                raise ValueError("Invalid source JSON on " + original.name)
            if not isinstance(node_data, dict):
                raise ValueError("Invalid source JSON on " + original.name)

            duplicate = original.copy()
            if original.data is not None:
                duplicate.data = original.data.copy()
            duplicate.name = original.name + ("_copy" if is_root else "_copy_child")
            if duplicate.data is not None:
                duplicate.data.name = duplicate.name + "_Mesh"
            for collection in original.users_collection:
                collection.objects.link(duplicate)
            duplicate.parent = new_parent
            duplicate.matrix_world = original.matrix_world.copy()

            while next_id in used_ids:
                next_id += 1
            new_id = next_id
            used_ids.add(new_id)
            next_id += 1
            duplicate['cpm_store_id'] = str(new_id)
            node_name = str(original.get('cpm_name', original.name))
            if is_root:
                node_name += " Copy"
            duplicate['cpm_name'] = node_name
            node_data['storeID'] = new_id
            node_data['name'] = node_name
            duplicate['cpm_source_json'] = json.dumps(node_data, separators=(',', ':'))
            siblings = (new_parent.children if new_parent else context.scene.objects)
            sibling_indices = [int(item.get('cpm_index', -1)) for item in siblings
                               if item is not original and item is not duplicate]
            duplicate['cpm_index'] = max(sibling_indices, default=-1) + 1
            if duplicate.type == 'MESH':
                duplicate['cpm_mesh_baseline'] = import_cpmproject._cpm_mesh_signature(duplicate.data)
            created.append(duplicate)

            for child in original.children:
                if 'cpm_source_json' in child:
                    duplicate_tree(child, duplicate, False)
            return duplicate

        try:
            duplicate = duplicate_tree(source, source.parent, True)
        except (TypeError, ValueError, RuntimeError) as exc:
            for obj in reversed(created):
                bpy.data.objects.remove(obj, do_unlink=True)
            self.report({'ERROR'}, "Could not duplicate CPM hierarchy: " + str(exc))
            return {'CANCELLED'}

        for obj in context.selected_objects:
            obj.select_set(False)
        duplicate.select_set(True)
        context.view_layer.objects.active = duplicate
        self.report({'INFO'}, "Duplicated {} CPM element(s)".format(len(created)))
        return {'FINISHED'}



def _draw_cpm_idprop(layout, obj, key, label):
    if key not in obj:
        return
    try:
        layout.prop(obj, '["' + key + '"]', text=label)
    except (TypeError, ValueError, AttributeError):
        layout.label(text=label + ': ' + str(obj.get(key)))


class CPMElementPropertiesPanel(Panel):
    """Editable Blender controls for CPM root and cube element metadata."""
    bl_label = "Element Properties"
    bl_idname = "VIEW3D_PT_cpmproject_element_properties"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_model"

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.get('cpm_import_id') and
                    ('cpm_root_index' in obj or 'cpm_source_json' in obj))

    def draw(self, context):
        layout = self.layout
        obj = context.active_object
        is_root = 'cpm_root_index' in obj
        layout.label(text=obj.name, icon='OUTLINER_OB_MESH' if obj.type == 'MESH' else 'EMPTY_DATA')
        transform = layout.box()
        transform.label(text="Transform")
        transform.prop(obj, "location", text="Position")
        transform.prop(obj, "rotation_euler", text="Rotation")
        if not is_root:
            transform.prop(obj, "scale", text="Preview Scale")

        if is_root:
            box = layout.box()
            box.label(text="CPM Root")
            for key, label in (
                ('cpm_root_name', 'CPM Name'),
                ('cpm_root_store_id', 'Store ID'),
                ('cpm_root_name_color', 'Name Color'),
                ('cpm_root_show_in_editor', 'Show in Editor'),
                ('cpm_root_locked', 'Locked'),
                ('cpm_root_disable_vanilla_anim', 'Disable Vanilla Animation'),
                ('cpm_root_custom_part', 'Custom Part'),
                ('cpm_root_dup', 'Duplicated Root'),
            ):
                _draw_cpm_idprop(box, obj, key, label)
            if any(abs(float(value) - 1.0) > 1e-6 for value in obj.scale):
                box.operator(element_tools.CPMApplyRootScale.bl_idname, icon='FULLSCREEN_ENTER')
                box.label(text="Applies uniform scale to all descendant CPM geometry.")
            row = layout.row(align=True)
            row.operator(CPMAddCubeElement.bl_idname, icon='MESH_CUBE', text='Add Cube')
            row.operator(CPMToggleElementVisibility.bl_idname, icon='HIDE_ON', text="Toggle Visibility")
            row.operator(CPMToggleElementLock.bl_idname, icon='DECORATE_LOCKED', text="Toggle Lock")
            return

        row = layout.row(align=True)
        row.operator(CPMAddCubeElement.bl_idname, icon='MESH_CUBE', text='Add Cube')
        row.operator(CPMDuplicateElement.bl_idname, icon='DUPLICATE', text='')
        row.operator(CPMDeleteElement.bl_idname, icon='TRASH', text='')
        row.operator(CPMToggleElementVisibility.bl_idname, icon='HIDE_ON', text='')
        row.operator(CPMToggleElementLock.bl_idname, icon='DECORATE_LOCKED', text='')
        layout.label(text='Select child, then parent last (active).')
        layout.operator(CPMReparentElement.bl_idname, icon='CONSTRAINT')
        layout.operator(CPMRenameElement.bl_idname, icon='OUTLINER_OB_FONT')

        box = layout.box()
        box.label(text="Identity")
        for key, label in (
            ('cpm_name', 'CPM Name'),
            ('cpm_store_id', 'Store ID'),
            ('cpm_show_in_editor', 'Show in Editor'),
            ('cpm_locked', 'Locked'),
            ('cpm_name_color', 'Name Color'),
        ):
            _draw_cpm_idprop(box, obj, key, label)

        box = layout.box()
        box.label(text="Geometry and Rendering")
        box.operator(CPMCommitBoxGeometry.bl_idname, icon='MESH_CUBE')
        box.operator(element_tools.CPMApplyPartScaleLocal.bl_idname, icon='FULLSCREEN_ENTER')
        box.operator(CPMRestoreElementUVs.bl_idname, icon='UV')
        box.operator(CPMCenterElementPivot.bl_idname, icon='PIVOT_CURSOR')
        box.operator(CPMApplyScaleProperties.bl_idname, icon='FULLSCREEN_ENTER')
        row = box.row(align=True)
        row.operator(element_tools.CPMEditOffset.bl_idname, icon='TRANSFORM_MOVE')
        row.operator(element_tools.CPMEditMCScale.bl_idname, icon='MOD_DISPLACE')
        _draw_cpm_idprop(box, obj, 'cpm_offset', 'CPM Offset')
        _draw_cpm_idprop(box, obj, 'cpm_mc_scale', 'CPM MC Scale')
        box.operator(element_tools.CPMEditTextureProperties.bl_idname, icon='MATERIAL')
        box.operator(element_tools.CPMEditScaleProperties.bl_idname, icon='FULLSCREEN_ENTER')
        for key, label in (
            ('cpm_hidden', 'Hidden'),
            ('cpm_extrude', 'Extrude'),
        ):
            _draw_cpm_idprop(box, obj, key, label)

        box = layout.box()
        box.label(text="Advanced CPM Data")
        box.label(text="Item Renderer")
        _draw_cpm_idprop(box, obj, 'cpm_item_renderer', 'Current Slot')
        box.operator(element_tools.CPMSetItemRenderer.bl_idname, icon='OUTLINER_OB_EMPTY')
        _draw_cpm_idprop(box, obj, 'cpm_face_uv', 'Per-Face UV JSON')
        _draw_cpm_idprop(box, obj, 'cpm_copy_transform', 'Copy Transform JSON')
        box.operator(element_tools.CPMEditCopyTransform.bl_idname, icon='CONSTRAINT_BONE')
        box.label(text="JSON fields are preserved and validated on export.")



class CPMAddCubeElement(Operator):
    """Create a new editable CPM cube under the active CPM element."""
    bl_idname = "minecraft.add_cpm_cube_element"
    bl_label = "Add CPM Cube"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name="Element Name", default="New CPM Cube", maxlen=128)
    size_x: FloatProperty(name="Width", default=1.0, min=0.001, max=256.0)
    size_y: FloatProperty(name="Height", default=1.0, min=0.001, max=256.0)
    size_z: FloatProperty(name="Depth", default=1.0, min=0.001, max=256.0)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    @classmethod
    def poll(cls, context):
        parent = context.view_layer.objects.active
        return bool(parent and parent.get('cpm_import_id') and
                    ('cpm_source_json' in parent or 'cpm_root_index' in parent))

    def execute(self, context):
        parent = context.view_layer.objects.active
        import_id = str(parent.get('cpm_import_id', ''))
        if not import_id:
            self.report({'ERROR'}, "Select an imported CPM root or element first")
            return {'CANCELLED'}
        used_ids = set()
        for obj in context.scene.objects:
            if obj.get('cpm_import_id') != import_id:
                continue
            raw = obj.get('cpm_store_id', obj.get('cpm_root_store_id'))
            try:
                if raw is not None:
                    used_ids.add(int(raw))
            except (TypeError, ValueError, OverflowError):
                pass
        store_id = 1
        while store_id in used_ids:
            store_id += 1
        name = self.name.strip()
        if not name:
            self.report({'ERROR'}, "Element name cannot be empty")
            return {'CANCELLED'}

        # Use the same cube builder as the importer so face order, origin and UV
        # layout match the geometry expected by CPM's exporter.
        cube = None
        try:
            cube = import_cpmproject.add_cube(
                [0.0, 0.0, 0.0], [0.0, 0.0, 0.0],
                [0.0, 0.0, 0.0], [self.size_x, self.size_y, self.size_z], 0.0, name, False)
            cube.parent = parent
            # CPM child transforms are local to their parent. A zero local
            # transform matches the zero pos/offset/rotation in source JSON.
            cube.location = (0.0, 0.0, 0.0)
            cube.rotation_euler = (0.0, 0.0, 0.0)
            cube.scale = (1.0, 1.0, 1.0)
            cube['cpm_import_id'] = import_id
            cube['cpm_name'] = name
            cube['cpm_store_id'] = str(store_id)
            cube['cpm_index'] = max(
                [int(child.get('cpm_index', -1)) for child in parent.children if child is not cube] or [-1]
            ) + 1
            source = {
                'name': name, 'storeID': store_id,
                'pos': {'x': 0.0, 'y': 0.0, 'z': 0.0},
                'offset': {'x': 0.0, 'y': 0.0, 'z': 0.0},
                'rotation': {'x': 0.0, 'y': 0.0, 'z': 0.0},
                'size': {'x': float(self.size_x), 'y': float(self.size_y), 'z': float(self.size_z)},
                'u': 0, 'v': 0, 'mirror': False, 'mcScale': 0.0,
                'show': True, 'texture': True, 'textureSize': 1,
                'color': '0', 'glow': False, 'recolor': False,
                'hidden': False, 'singleTex': False, 'extrude': False,
                'locked': False
            }
            cube['cpm_source_json'] = json.dumps(source, separators=(',', ':'))
            cube['cpm_show_in_editor'] = True
            cube['cpm_texture'] = True
            cube['cpm_texture_size'] = 1
            cube['cpm_rscale'] = [1.0, 1.0, 1.0]
            cube['cpm_mesh_scale'] = [1.0, 1.0, 1.0]
            cube['cpm_color'] = '0'
            cube['cpm_glow'] = False
            cube['cpm_recolor'] = False
            cube['cpm_hidden'] = False
            cube['cpm_single_tex'] = False
            cube['cpm_extrude'] = False
            cube['cpm_locked'] = False
            cube['cpm_mesh_baseline'] = import_cpmproject._cpm_mesh_signature(cube.data)
            cube['cpm_box_vertex_signs'] = import_cpmproject._cpm_box_corner_signs(cube.data)
            cube['cpm_face_topology_baseline'] = json.dumps(
                [list(poly.vertices) for poly in cube.data.polygons], separators=(',', ':'))
            cube['cpm_import_location'] = list(cube.location)
            cube['cpm_import_rotation'] = list(cube.rotation_euler)
            cube['cpm_import_scale'] = list(cube.scale)
            if cube.data.uv_layers.active:
                cube['cpm_uv_baseline'] = json.dumps(
                    [[round(float(v), 8) for v in loop.uv]
                     for loop in cube.data.uv_layers.active.data],
                    separators=(',', ':'))
            cube['cpm_face_visibility_baseline'] = json.dumps(
                [not bool(poly.hide) for poly in cube.data.polygons],
                separators=(',', ':'))
            # If the selected parent is already paired, create the matching
            # child under its mirrored parent in the same operation.
            symmetry_tools.create_mirrored_child(cube, context)
        except Exception as exc:
            if cube is not None:
                bpy.data.objects.remove(cube, do_unlink=True)
            self.report({'ERROR'}, "Could not create CPM cube: " + str(exc))
            return {'CANCELLED'}

        for obj in context.selected_objects:
            obj.select_set(False)
        cube.select_set(True)
        context.view_layer.objects.active = cube
        self.report({'INFO'}, "Created CPM cube with storeID {}".format(store_id))
        return {'FINISHED'}


class CPMRestoreElementUVs(Operator):
    """Restore the selected CPM cube's original CPM UV layout and face visibility."""
    bl_idname = "minecraft.restore_cpm_element_uvs"
    bl_label = "Restore CPM UVs"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == 'MESH' and obj.get('cpm_import_id')
                    and 'cpm_source_json' in obj and 'cpm_root_index' not in obj)

    def execute(self, context):
        obj = context.active_object
        try:
            source = json.loads(obj.get('cpm_source_json', '{}'))
        except (TypeError, ValueError):
            self.report({'ERROR'}, "CPM source JSON is invalid")
            return {'CANCELLED'}
        if not isinstance(source, dict):
            self.report({'ERROR'}, "CPM source JSON must be an object")
            return {'CANCELLED'}
        if len(obj.data.vertices) != 8 or len(obj.data.polygons) != 6 or any(len(poly.vertices) != 4 for poly in obj.data.polygons):
            self.report({'ERROR'}, "UV restore requires an original six-face CPM cube")
            return {'CANCELLED'}

        raw_skin_size = context.scene.get('cpm_skin_size', (64, 64))
        try:
            skin_size = [int(raw_skin_size[0]), int(raw_skin_size[1])]
            size = [float(source['size'][axis]) for axis in ('x', 'y', 'z')]
            uv = [float(source.get('u', 0.0)), float(source.get('v', 0.0))]
            texture_size = int(source.get('textureSize', 1) or 1)
            mc_scale = float(source.get('mcScale', 0.0) or 0.0)
            mirror = bool(source.get('mirror', False))
        except (KeyError, TypeError, ValueError, IndexError, OverflowError):
            self.report({'ERROR'}, "CPM UV source data is incomplete or invalid")
            return {'CANCELLED'}
        if min(skin_size) <= 0 or texture_size < 0:
            self.report({'ERROR'}, "CPM skin dimensions and texture size must be positive")
            return {'CANCELLED'}

        mesh = obj.data
        if mesh.uv_layers.active is None:
            mesh.uv_layers.new(name="CPM_UV")
        uv_layer = mesh.uv_layers.active.data
        old_uv = [tuple(loop.uv) for loop in uv_layer]
        old_hidden = [bool(face.hide) for face in mesh.polygons]
        try:
            if bool(source.get('singleTex', False)):
                import_cpmproject.process_single_tex(obj, uv, size, skin_size, texture_size, mc_scale)
            else:
                import_cpmproject.process_uv(obj, uv, size, skin_size, mirror)
            face_uv = source.get('faceUV')
            if isinstance(face_uv, dict):
                import_cpmproject.process_faceuv(obj, face_uv, skin_size)
            mesh.update()
        except Exception as exc:
            for index, value in enumerate(old_uv):
                uv_layer[index].uv = value
            for index, hidden in enumerate(old_hidden):
                mesh.polygons[index].hide = hidden
            self.report({'ERROR'}, "Could not restore CPM UVs: " + str(exc))
            return {'CANCELLED'}

        obj['cpm_uv_baseline'] = json.dumps(
            [[round(float(value), 8) for value in loop.uv] for loop in uv_layer],
            separators=(',', ':'))
        obj['cpm_face_visibility_baseline'] = json.dumps(
            [not bool(face.hide) for face in mesh.polygons], separators=(',', ':'))
        self.report({'INFO'}, "Restored CPM UVs and face visibility from source")
        return {'FINISHED'}


class CPMCenterElementPivot(Operator):
    """Move a leaf CPM cube's origin to its geometry center and preserve CPM placement."""
    bl_idname = "minecraft.center_cpm_element_pivot"
    bl_label = "Center CPM Pivot"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(context.mode == 'OBJECT' and obj and obj.type == 'MESH'
                    and obj.get('cpm_import_id') and 'cpm_source_json' in obj
                    and 'cpm_root_index' not in obj and not len(obj.children))

    def execute(self, context):
        obj = context.active_object
        obj.update_from_editmode()
        mesh = obj.data
        topology = json.dumps([list(poly.vertices) for poly in mesh.polygons], separators=(',', ':'))
        if topology != obj.get('cpm_face_topology_baseline', ''):
            self.report({'ERROR'}, "Pivot editing requires the original CPM cube face topology")
            return {'CANCELLED'}
        if len(mesh.vertices) != 8 or len(mesh.polygons) != 6 or any(len(poly.vertices) != 4 for poly in mesh.polygons):
            self.report({'ERROR'}, "Pivot editing requires an original six-face CPM cube")
            return {'CANCELLED'}
        basis = obj.matrix_basis.to_3x3()
        if any(abs(float(basis[row][column]) - (1.0 if row == column else 0.0)) > 1e-6
               for row in range(3) for column in range(3)):
            self.report({'ERROR'}, "Center Pivot currently requires zero local rotation and unit object scale")
            return {'CANCELLED'}

        coordinates = [[float(vertex.co[axis]) for axis in range(3)] for vertex in mesh.vertices]
        center = [
            (min(point[axis] for point in coordinates) + max(point[axis] for point in coordinates)) / 2.0
            for axis in range(3)
        ]
        if max(abs(value) for value in center) <= 1e-6:
            self.report({'INFO'}, "CPM element pivot is already centered")
            return {'FINISHED'}

        try:
            source = json.loads(obj.get('cpm_source_json', '{}'))
        except (TypeError, ValueError):
            self.report({'ERROR'}, "CPM source JSON is invalid")
            return {'CANCELLED'}
        if not isinstance(source, dict):
            self.report({'ERROR'}, "CPM source JSON must be an object")
            return {'CANCELLED'}

        if mesh.shape_keys is not None:
            self.report({'ERROR'}, "Pivot editing for shape-key meshes is not yet supported")
            return {'CANCELLED'}
        imported_location = list(obj.get('cpm_import_location', obj.location))
        # Let Blender perform the origin relocation while keeping the object
        # geometry in place. Use a scoped selection override for background mode.
        with bpy.context.temp_override(
                object=obj, active_object=obj,
                selected_objects=[obj], selected_editable_objects=[obj]):
            result = bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='BOUNDS')
        if 'FINISHED' not in result:
            self.report({'ERROR'}, "Blender could not move the element origin")
            return {'CANCELLED'}
        obj.update_tag(refresh={'OBJECT'})
        context.view_layer.update()
        new_location = list(obj.location)
        total_delta = [new_location[i] - float(imported_location[i]) for i in range(3)]

        pos = source.get('pos', {})
        if not isinstance(pos, dict):
            pos = {}
        pos_values = [float(pos.get(axis, 0.0)) for axis in ('x', 'y', 'z')]
        # Convert the actual parent-space location shift back to CPM coordinates.
        # This includes any object rotation/scale applied to the pivot movement.
        pos_delta = (total_delta[0], -total_delta[2], total_delta[1])
        pivot_delta = (center[0], center[2], -center[1])
        source['pos'] = {
            axis: round(pos_values[i] + pos_delta[i], 6)
            for i, axis in enumerate(('x', 'y', 'z'))
        }

        offset = source.get('offset', {})
        if not isinstance(offset, dict):
            offset = {}
        offset_values = [float(offset.get(axis, 0.0)) for axis in ('x', 'y', 'z')]
        source['offset'] = {
            axis: round(offset_values[i] + pivot_delta[i], 6)
            for i, axis in enumerate(('x', 'y', 'z'))
        }

        obj['cpm_source_json'] = json.dumps(source, separators=(',', ':'))
        obj['cpm_import_location'] = new_location
        obj['cpm_mesh_baseline'] = import_cpmproject._cpm_mesh_signature(mesh)
        self.report({'INFO'}, "Centered CPM pivot and preserved element placement")
        return {'FINISHED'}


class CPMApplyScaleProperties(Operator):
    """Apply the editable CPM mesh and render scale properties to the viewport."""
    bl_idname = "minecraft.apply_cpm_scale_properties"
    bl_label = "Apply CPM Scale Properties"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == 'MESH' and obj.get('cpm_import_id')
                    and 'cpm_source_json' in obj and 'cpm_mesh_scale' in obj
                    and 'cpm_rscale' in obj)

    def execute(self, context):
        obj = context.active_object
        try:
            mesh_scale = [float(value) for value in obj.get('cpm_mesh_scale', (1.0, 1.0, 1.0))]
            render_scale = [float(value) for value in obj.get('cpm_rscale', (1.0, 1.0, 1.0))]
        except (TypeError, ValueError, OverflowError):
            self.report({'ERROR'}, "CPM scale properties must be numeric three-component vectors")
            return {'CANCELLED'}
        if len(mesh_scale) != 3 or len(render_scale) != 3:
            self.report({'ERROR'}, "CPM scale properties must each contain three values")
            return {'CANCELLED'}
        combined = [mesh_scale[i] * render_scale[i] for i in range(3)]
        if any(not math.isfinite(value) or value <= 1e-6 or value > 1024.0 for value in combined):
            self.report({'ERROR'}, "Combined CPM scale must be finite and between 0.000001 and 1024")
            return {'CANCELLED'}

        obj.scale = combined
        # Mark the new product as the import baseline. The exporter will write
        # CPM scale/rscale fields, not accidentally bake the same change into size.
        obj['cpm_import_scale'] = list(obj.scale)
        self.report({'INFO'}, "Applied CPM mesh and render scale")
        return {'FINISHED'}


class CPMCommitBoxGeometry(Operator):
    """Convert an edited axis-aligned CPM cube mesh into CPM size and offset values."""
    bl_idname = "minecraft.commit_cpm_box_geometry"
    bl_label = "Commit Box Geometry"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.type == 'MESH' and obj.get('cpm_import_id')
                    and 'cpm_source_json' in obj and 'cpm_root_index' not in obj)

    def execute(self, context):
        obj = context.active_object
        obj.update_from_editmode()
        mesh = obj.data
        try:
            source = json.loads(obj.get('cpm_source_json', '{}'))
        except (TypeError, ValueError):
            self.report({'ERROR'}, "CPM source JSON is invalid")
            return {'CANCELLED'}
        if not isinstance(source, dict):
            self.report({'ERROR'}, "CPM source JSON must be an object")
            return {'CANCELLED'}

        topology = json.dumps([list(poly.vertices) for poly in mesh.polygons], separators=(',', ':'))
        baseline_topology = obj.get('cpm_face_topology_baseline', '')
        if not baseline_topology or topology != baseline_topology:
            self.report({'ERROR'}, "Face topology changed; only vertex reshaping of the original CPM cube is supported")
            return {'CANCELLED'}
        if len(mesh.vertices) != 8 or len(mesh.polygons) != 6 or any(len(poly.vertices) != 4 for poly in mesh.polygons):
            self.report({'ERROR'}, "CPM box geometry requires 8 vertices and 6 quad faces")
            return {'CANCELLED'}

        coordinates = [[float(vertex.co[axis]) for axis in range(3)] for vertex in mesh.vertices]
        levels = []
        for axis in range(3):
            values = sorted(set(round(point[axis], 6) for point in coordinates))
            if len(values) != 2 or values[1] - values[0] <= 1e-6:
                self.report({'ERROR'}, "The edited mesh must remain an axis-aligned rectangular box")
                return {'CANCELLED'}
            levels.append(values)

        expected_corners = {
            (x, y, z)
            for x in levels[0] for y in levels[1] for z in levels[2]
        }
        actual_corners = {
            tuple(round(point[axis], 6) for axis in range(3))
            for point in coordinates
        }
        if actual_corners != expected_corners:
            self.report({'ERROR'}, "All 8 vertices must occupy the corners of one rectangular box")
            return {'CANCELLED'}

        widths = [levels[axis][1] - levels[axis][0] for axis in range(3)]
        centers = [(levels[axis][1] + levels[axis][0]) / 2.0 for axis in range(3)]
        try:
            mc_scale = float(source.get('mcScale', 0.0) or 0.0)
        except (TypeError, ValueError, OverflowError):
            self.report({'ERROR'}, "Invalid CPM mcScale value")
            return {'CANCELLED'}

        # CPM coordinates map to Blender local axes as X, Z, -Y. CPM mcScale
        # expands all three box dimensions symmetrically.
        size_x = widths[0] - mc_scale
        size_z = widths[1] - mc_scale
        size_y = widths[2] - mc_scale
        if min(size_x, size_y, size_z) <= 1e-6:
            self.report({'ERROR'}, "The edited box is too small for its CPM mcScale")
            return {'CANCELLED'}

        # CPM offset is the lower corner in CPM coordinates, not the box center.
        offset_blender = (
            centers[0] - size_x / 2.0,
            centers[1] - size_z / 2.0,
            centers[2] + size_y / 2.0,
        )
        source['size'] = {
            'x': round(size_x, 6),
            'y': round(size_y, 6),
            'z': round(size_z, 6),
        }
        source['offset'] = {
            'x': round(offset_blender[0], 6),
            'y': round(-offset_blender[2], 6),
            'z': round(offset_blender[1], 6),
        }
        obj['cpm_source_json'] = json.dumps(source, separators=(',', ':'))
        obj['cpm_mesh_baseline'] = import_cpmproject._cpm_mesh_signature(mesh)
        obj['cpm_geometry_edit_summary'] = json.dumps({
            'size': source['size'], 'offset': source['offset']
        }, separators=(',', ':'))
        self.report({'INFO'}, "Committed CPM box size and offset")
        return {'FINISHED'}


class CPMToggleElementVisibility(Operator):
    bl_idname = "minecraft.toggle_cpm_element_visibility"
    bl_label = "Toggle CPM Visibility"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.get('cpm_import_id') and ('cpm_source_json' in obj or 'cpm_root_index' in obj))

    def execute(self, context):
        obj = context.active_object
        is_root = 'cpm_root_index' in obj
        if is_root:
            visible = not bool(obj.get('cpm_root_show_in_editor', True))
            obj['cpm_root_show_in_editor'] = visible
            obj.hide_set(not visible)
            json_key = 'showInEditor'
            value = visible
        else:
            hidden = not bool(obj.get('cpm_hidden', False))
            obj['cpm_hidden'] = hidden
            obj.hide_set(hidden)
            obj.hide_render = hidden
            json_key = 'hidden'
            value = hidden
        try:
            data = json.loads(obj.get('cpm_source_json', '{}'))
            if isinstance(data, dict):
                data[json_key] = value
                obj['cpm_source_json'] = json.dumps(data, separators=(',', ':'))
        except (TypeError, ValueError):
            pass
        return {'FINISHED'}


class CPMToggleElementLock(Operator):
    bl_idname = "minecraft.toggle_cpm_element_lock"
    bl_label = "Toggle CPM Lock"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.get('cpm_import_id') and ('cpm_source_json' in obj or 'cpm_root_index' in obj))

    def execute(self, context):
        obj = context.active_object
        key = 'cpm_root_locked' if 'cpm_root_index' in obj else 'cpm_locked'
        locked = not bool(obj.get(key, False))
        obj[key] = locked
        obj.hide_select = locked
        try:
            data = json.loads(obj.get('cpm_source_json', '{}'))
            if isinstance(data, dict):
                data['locked'] = locked
                obj['cpm_source_json'] = json.dumps(data, separators=(',', ':'))
        except (TypeError, ValueError):
            pass
        return {'FINISHED'}


class CPMReparentElement(Operator):
    bl_idname = "minecraft.reparent_cpm_element"
    bl_label = "Parent to Active CPM Element"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        active = context.view_layer.objects.active
        others = [o for o in context.selected_objects if o is not active]
        return bool(active and active.get('cpm_import_id') and 'cpm_source_json' in active and len(others) == 1 and others[0].get('cpm_import_id') == active.get('cpm_import_id'))

    def execute(self, context):
        parent = context.view_layer.objects.active
        child = next(o for o in context.selected_objects if o is not parent)
        ancestor = parent
        while ancestor is not None:
            if ancestor is child:
                self.report({'ERROR'}, "Hierarchy cycle rejected")
                return {'CANCELLED'}
            ancestor = ancestor.parent
        world = child.matrix_world.copy()
        child.parent = parent
        child.matrix_world = world
        child['cpm_index'] = len(parent.children) - 1
        return {'FINISHED'}


class CPMRenameElement(Operator):
    """Rename a CPM element and keep its source JSON synchronized."""
    bl_idname = "minecraft.rename_cpm_element"
    bl_label = "Apply CPM Name"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name="CPM Name", maxlen=128)

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.get('cpm_import_id') and 'cpm_source_json' in obj)

    def invoke(self, context, event):
        obj = context.active_object
        self.name = str(obj.get('cpm_name', obj.name))
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        obj = context.active_object
        value = self.name.strip()
        if not value:
            self.report({'ERROR'}, "CPM element name cannot be empty")
            return {'CANCELLED'}
        try:
            data = json.loads(obj.get('cpm_source_json', '{}'))
        except (TypeError, ValueError):
            self.report({'ERROR'}, "Element source JSON is invalid")
            return {'CANCELLED'}
        if not isinstance(data, dict):
            self.report({'ERROR'}, "Element source JSON is invalid")
            return {'CANCELLED'}
        obj['cpm_name'] = value
        data['name'] = value
        obj['cpm_source_json'] = json.dumps(data, separators=(',', ':'))
        obj.name = value
        return {'FINISHED'}


class CPMDeleteElement(Operator):
    """Delete the selected CPM element and its CPM-owned descendants."""
    bl_idname = "minecraft.delete_cpm_element"
    bl_label = "Delete CPM Element"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(obj and obj.get('cpm_import_id') and
                    'cpm_source_json' in obj and 'cpm_root_index' not in obj)

    def execute(self, context):
        target = context.active_object
        parent = target.parent
        doomed = []

        def collect(node):
            for child in list(node.children):
                if child.get('cpm_import_id') == target.get('cpm_import_id') and 'cpm_source_json' in child:
                    collect(child)
                    doomed.append(child)
        collect(target)
        doomed.append(target)

        # Detach non-CPM children before removing their parent so they survive.
        doomed_ids = {obj.as_pointer() for obj in doomed}
        for obj in doomed:
            for child in list(obj.children):
                if child.as_pointer() not in doomed_ids:
                    world = child.matrix_world.copy()
                    child.parent = parent if obj is target else obj.parent
                    child.matrix_world = world

        count = len(doomed)
        for obj in doomed:
            bpy.data.objects.remove(obj, do_unlink=True)

        siblings = list(parent.children) if parent else [
            obj for obj in context.scene.objects
            if obj.get('cpm_import_id') == target.get('cpm_import_id')
            and 'cpm_source_json' in obj and obj.parent is None
        ]
        for index, obj in enumerate(sorted(siblings, key=lambda item: (int(item.get('cpm_index', -1)), item.name))):
            obj['cpm_index'] = index
        self.report({'INFO'}, "Deleted {} CPM element(s)".format(count))
        return {'FINISHED'}


_CPM_ANIMATION_FAMILY_PREFIXES = {
    'GESTURE': '',
    'LAYER': '$layer$',
    'VALUE_LAYER': '$value$',
    'SETUP': '$pre$',
    'FINISH': '$post$',
}
_CPM_VANILLA_POSES = (
    'CUSTOM', 'STANDING', 'WALKING', 'RUNNING', 'SNEAKING', 'SWIMMING',
    'FALLING', 'SLEEPING', 'RIDING', 'FLYING', 'DYING', 'SKULL_RENDER',
    'GLOBAL', 'CREATIVE_FLYING', 'EATING_LEFT', 'EATING_RIGHT',
    'RETRO_SWIMMING', 'JUMPING', 'SNEAK_WALK', 'PUNCH_LEFT', 'PUNCH_RIGHT',
    'ARMOR_HEAD', 'ARMOR_BODY', 'ARMOR_LEGS', 'ARMOR_BOOTS', 'WEARING_ELYTRA',
    'BOW_LEFT', 'BOW_RIGHT', 'CROSSBOW_LEFT', 'CROSSBOW_RIGHT',
    'CROSSBOW_CH_LEFT', 'CROSSBOW_CH_RIGHT', 'TRIDENT_LEFT', 'TRIDENT_RIGHT',
    'TRIDENT_SPIN', 'SPYGLASS_LEFT', 'SPYGLASS_RIGHT', 'HOLDING_LEFT',
    'HOLDING_RIGHT', 'WEARING_SKULL', 'BLOCKING_LEFT', 'BLOCKING_RIGHT',
    'PARROT_LEFT', 'PARROT_RIGHT', 'HURT', 'ON_FIRE', 'FREEZING',
    'ON_LADDER', 'CLIMBING_ON_LADDER', 'SPEAKING', 'TOOT_HORN_LEFT',
    'TOOT_HORN_RIGHT', 'IN_GUI', 'FIRST_PERSON_MOD', 'VOICE_MUTED',
    'VR_FIRST_PERSON', 'VR_THIRD_PERSON_SITTING', 'VR_THIRD_PERSON_STANDING',
    'FIRST_PERSON_HAND', 'HEALTH', 'HUNGER', 'AIR', 'IN_MENU', 'INVISIBLE',
    'LIGHT', 'HEAD_ROTATION_YAW', 'HEAD_ROTATION_PITCH', 'BRUSH_LEFT',
    'BRUSH_RIGHT', 'CRAWLING', 'SPEAR_LEFT', 'SPEAR_RIGHT',
)


def _cpm_animation_family(data):
    name = str(data.get('name', ''))
    for family, prefix in _CPM_ANIMATION_FAMILY_PREFIXES.items():
        if prefix and name.startswith(prefix):
            return family, name[len(prefix):]
    return 'GESTURE', name


def _cpm_encode_animation_name(name, family):
    return _CPM_ANIMATION_FAMILY_PREFIXES.get(family, '') + name.strip()


class CPMCreateAnimation(Operator):
    """Create a new editable CPM animation document."""
    bl_idname = "minecraft.create_cpm_animation"
    bl_label = "Create CPM Animation"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name="Animation Name", default="New Animation", maxlen=128)
    family: EnumProperty(name="Animation Family", items=[
        ('GESTURE', "Gesture", "General animation or gesture"),
        ('LAYER', "Layer", "Custom toggle layer"),
        ('VALUE_LAYER', "Value Layer", "Custom numeric layer"),
        ('SETUP', "Setup", "Setup stage"),
        ('FINISH', "Finish", "Finish stage"),
        ('CUSTOM_POSE', "Custom Pose", "Custom pose animation"),
        ('VANILLA_POSE', "Vanilla Pose", "Built-in CPM pose animation"),
    ], default='GESTURE')
    vanilla_pose: EnumProperty(name="Vanilla Pose",
        items=[(v, v.replace('_', ' ').title(), "") for v in _CPM_VANILLA_POSES],
        default='STANDING')
    duration: IntProperty(name="Duration (ms)", default=1000, min=1, max=600000)
    frame_count: IntProperty(name="Initial Frames", default=1, min=1, max=10000)

    def draw(self, context):
        self.layout.prop(self, "family")
        if self.family == 'VANILLA_POSE':
            self.layout.prop(self, "vanilla_pose")
        self.layout.prop(self, "name")
        self.layout.prop(self, "duration")
        self.layout.prop(self, "frame_count")

    def execute(self, context):
        scene = context.scene
        name = self.name.strip()
        if not name or self.duration <= 0 or self.frame_count <= 0:
            self.report({'ERROR'}, "Animation name, duration, and frame count must be valid")
            return {'CANCELLED'}
        try:
            mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
            if not isinstance(mapping, dict):
                raise ValueError("Animation document map is invalid")
        except (TypeError, ValueError):
            self.report({'ERROR'}, "Animation document map is invalid")
            return {'CANCELLED'}

        slug = re.sub(r'[^a-z0-9.-]+', '', name.lower()) or 'animation'
        prefix = 'g_'
        encoded_name = _cpm_encode_animation_name(name, self.family)
        if self.family == 'VANILLA_POSE':
            prefix = 'v_' + self.vanilla_pose.lower() + '_'
        elif self.family == 'CUSTOM_POSE':
            prefix = 'c_'
        suffix = 1
        while True:
            path_slug = slug + '_' + str(suffix)
            path = 'animations/' + prefix + path_slug + '.json'
            text_name = ('CPM_Animation_' + path_slug)[:63]
            if path not in mapping and bpy.data.texts.get(text_name) is None:
                break
            suffix += 1
        document = {
            'name': name if self.family in {'VANILLA_POSE', 'CUSTOM_POSE'} else encoded_name,
            'duration': int(self.duration),
            'priority': 0,
            'loop': False,
            'additive': True,
            'interpolator': 'poly_loop',
            'layerDefault': 0,
            'order': 0,
            'isProperty': False,
            'group': None,
            'command': False,
            'layerControlled': True,
            'maxValue': 100,
            'interpolateVal': True,
            'mustFinish': False,
            'hidden': False,
            'frames': [{'components': []} for _ in range(int(self.frame_count))],
        }
        text_block = bpy.data.texts.new(text_name)
        try:
            text_block.write(json.dumps(document, separators=(',', ':')))
            mapping[path] = text_name
            scene['cpm_editable_json_files'] = json.dumps(mapping, separators=(',', ':'))
            scene.cpm_animation_selected = path
        except Exception as exc:
            if text_block.users == 0:
                bpy.data.texts.remove(text_block)
            self.report({'ERROR'}, "Could not create CPM animation: " + str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, "Created CPM animation document " + name)
        return {'FINISHED'}


class CPMDuplicateAnimation(Operator):
    """Create an independently editable copy of the selected CPM animation."""
    bl_idname = "minecraft.duplicate_cpm_animation"
    bl_label = "Duplicate CPM Animation"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name="New Animation Name", default="New Animation", maxlen=128)

    def invoke(self, context, event):
        source_path = getattr(context.scene, 'cpm_animation_selected', '')
        if source_path:
            try:
                mapping = json.loads(context.scene.get('cpm_editable_json_files', '{}'))
                text_name = mapping.get(source_path, '')
                text_block = bpy.data.texts.get(text_name) if text_name else None
                if text_block is not None:
                    data = json.loads(text_block.as_string())
                    family, visible_name = _cpm_animation_family(data)
                    self.name = (visible_name if family in {'SETUP', 'FINISH'}
                                 else visible_name + " Copy")
            except (TypeError, ValueError):
                pass
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        try:
            _path, _text, data = _cpm_selected_animation_document(context.scene)
            family, visible = _cpm_animation_family(data)
            if family in {'SETUP', 'FINISH'}:
                self.layout.label(text="Duplicate keeps linked target: " + visible)
            else:
                self.layout.prop(self, "name")
        except (TypeError, ValueError):
            self.layout.prop(self, "name")

    @classmethod
    def poll(cls, context):
        scene = context.scene
        path = getattr(scene, 'cpm_animation_selected', '')
        if not path:
            return False
        try:
            mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
        except (TypeError, ValueError):
            return False
        return path in mapping

    def execute(self, context):
        scene = context.scene
        source_path = str(getattr(scene, 'cpm_animation_selected', '') or '')
        name = self.name.strip()
        if not name:
            self.report({'ERROR'}, "Animation name cannot be empty")
            return {'CANCELLED'}
        try:
            mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
            source_text_name = mapping[source_path]
            source_text = bpy.data.texts.get(source_text_name)
            source_data = json.loads(source_text.as_string()) if source_text else None
        except (KeyError, TypeError, ValueError):
            self.report({'ERROR'}, "Selected CPM animation document is unavailable or invalid")
            return {'CANCELLED'}
        if not isinstance(source_data, dict) or not isinstance(source_data.get('frames'), list):
            self.report({'ERROR'}, "Selected CPM animation has an invalid frame document")
            return {'CANCELLED'}

        slug = re.sub(r'[^a-z0-9.-]+', '', name.lower()) or 'animation'
        source_filename = source_path.rsplit('/', 1)[-1]
        if source_filename.startswith('v_'):
            filename_parts = source_filename.split('_', 2)
            filename_prefix = 'v_' + (filename_parts[1] if len(filename_parts) > 1 else 'standing') + '_'
        elif source_filename.startswith('c_'):
            filename_prefix = 'c_'
        else:
            filename_prefix = 'g_'
        suffix = 1
        while True:
            path_slug = slug + '_' + str(suffix)
            new_path = 'animations/' + filename_prefix + path_slug + '.json'
            new_text_name = ('CPM_Animation_' + path_slug)[:63]
            if new_path not in mapping and bpy.data.texts.get(new_text_name) is None:
                break
            suffix += 1

        new_data = json.loads(json.dumps(source_data))
        family, visible_name = _cpm_animation_family(source_data)
        if family in {'SETUP', 'FINISH'}:
            new_data['name'] = _cpm_encode_animation_name(visible_name, family)
        elif filename_prefix.startswith(('v_', 'c_')):
            new_data['name'] = name
        else:
            new_data['name'] = _cpm_encode_animation_name(name, family)
        new_text = bpy.data.texts.new(new_text_name)
        new_text.write(json.dumps(new_data, separators=(',', ':')))

        import_id = str(scene.get('cpm_import_id', ''))
        source_actions = [
            action for action in bpy.data.actions
            if action.get('cpm_animation_file') == source_path
            and (not import_id or action.get('cpm_import_id', '') == import_id)
        ]
        action_map = {}
        created_actions = []
        created_tracks = []
        try:
            for source_action in source_actions:
                duplicate = source_action.copy()
                duplicate.name = (source_action.name + '_Copy')[:63]
                duplicate['cpm_animation_file'] = new_path
                duplicate['cpm_meta_name'] = new_data['name']
                action_map[source_action] = duplicate
                created_actions.append(duplicate)

            for obj in scene.objects:
                animation_data = obj.animation_data
                if animation_data is None:
                    continue
                for source_track in list(animation_data.nla_tracks):
                    matching = [strip for strip in source_track.strips if strip.action in action_map]
                    if not matching:
                        continue
                    new_track = animation_data.nla_tracks.new()
                    new_track.name = (source_track.name + ' Copy')[:63]
                    new_track.mute = True
                    new_track.is_solo = False
                    new_track.lock = source_track.lock
                    created_tracks.append((animation_data, new_track))
                    for source_strip in matching:
                        duplicate_action = action_map[source_strip.action]
                        new_strip = new_track.strips.new(
                            new_track.name, int(round(float(source_strip.frame_start))), duplicate_action)
                        source_slot = getattr(source_strip, 'action_slot', None)
                        if source_slot is not None and len(duplicate_action.slots):
                            new_slot = duplicate_action.slots.get(source_slot.identifier)
                            if new_slot is not None:
                                new_strip.action_slot = new_slot
                        for attr in (
                            'action_frame_start', 'action_frame_end', 'scale', 'repeat',
                            'blend_type', 'extrapolation', 'use_reverse', 'use_auto_blend',
                            'blend_in', 'blend_out', 'use_animated_influence', 'influence',
                            'use_animated_time', 'use_animated_time_cyclic', 'strip_time',
                        ):
                            if hasattr(source_strip, attr) and hasattr(new_strip, attr):
                                try:
                                    setattr(new_strip, attr, getattr(source_strip, attr))
                                except (AttributeError, TypeError, ValueError, RuntimeError):
                                    pass

            mapping[new_path] = new_text_name
            scene['cpm_editable_json_files'] = json.dumps(mapping, separators=(',', ':'))
            scene.cpm_animation_selected = new_path
        except Exception as exc:
            for animation_data, track in reversed(created_tracks):
                try:
                    animation_data.nla_tracks.remove(track)
                except (ReferenceError, RuntimeError):
                    pass
            for action in created_actions:
                if action.users == 0:
                    bpy.data.actions.remove(action)
            if new_text.users == 0:
                bpy.data.texts.remove(new_text)
            self.report({'ERROR'}, "Could not duplicate CPM animation: " + str(exc))
            return {'CANCELLED'}

        self.report({'INFO'}, "Created {} with {} editable action(s)".format(name, len(created_actions)))
        return {'FINISHED'}


class CPMEditAnimationMetadata(Operator):
    """Edit CPM animation document metadata and synchronize its imported Actions."""
    bl_idname = "minecraft.edit_cpm_animation_metadata"
    bl_label = "Edit CPM Animation Metadata"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name="Name", default="Animation", maxlen=128)
    duration: IntProperty(name="Duration (ms)", default=1000, min=1, max=600000)
    priority: IntProperty(name="Priority", default=0, min=-1000, max=1000)
    loop: BoolProperty(name="Loop", default=False)
    additive: BoolProperty(name="Additive", default=False)
    interpolator: EnumProperty(name="Interpolator", items=[
        ('POLY_LOOP', "Polynomial Spline Loop", ""),
        ('POLY_SINGLE', "Polynomial Spline", ""),
        ('LINEAR_LOOP', "Linear Loop", ""),
        ('LINEAR_SINGLE', "Linear", ""),
        ('NO_INTERPOLATE', "Constant", ""),
        ('TRIG_LOOP', "Trigonometric Loop", ""),
        ('TRIG_SINGLE', "Trigonometric", ""),
    ], default='POLY_LOOP')
    family: EnumProperty(name="Animation Family", items=[
        ('GESTURE', "Gesture", ""),
        ('LAYER', "Layer", ""),
        ('VALUE_LAYER', "Value Layer", ""),
        ('SETUP', "Setup", ""),
        ('FINISH', "Finish", ""),
    ], default='GESTURE')
    group: StringProperty(name="Group", default="", maxlen=128)
    layer_default: FloatProperty(name="Layer Default", default=0.0, min=0.0, max=1.0, precision=3)
    order: IntProperty(name="Order", default=0, min=-10000, max=10000)
    is_property: BoolProperty(name="Property Animation", default=False)
    command: BoolProperty(name="Command", default=False)
    layer_controlled: BoolProperty(name="Layer Controlled", default=False)
    max_value: IntProperty(name="Maximum Value", default=100, min=-1000000, max=1000000)
    interpolate_val: BoolProperty(name="Interpolate Value", default=False)
    must_finish: BoolProperty(name="Must Finish", default=False)
    hidden: BoolProperty(name="Hidden", default=False)

    def _read_document(self, scene):
        path = getattr(scene, 'cpm_animation_selected', '')
        mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
        text_name = mapping.get(path, '')
        text_block = bpy.data.texts.get(text_name) if text_name else None
        if not path or text_block is None:
            raise ValueError("Selected CPM animation document is unavailable")
        data = json.loads(text_block.as_string())
        if not isinstance(data, dict):
            raise ValueError("Selected CPM animation document must be an object")
        return path, text_block, data

    @classmethod
    def poll(cls, context):
        try:
            path = getattr(context.scene, 'cpm_animation_selected', '')
            mapping = json.loads(context.scene.get('cpm_editable_json_files', '{}'))
            text_name = mapping.get(path, '')
            return bool(path and text_name and bpy.data.texts.get(text_name))
        except (TypeError, ValueError, KeyError, AttributeError):
            return False

    def invoke(self, context, event):
        try:
            path, text_block, data = self._read_document(context.scene)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.family, visible_name = _cpm_animation_family(data)
        self.name = visible_name
        if not path.rsplit('/', 1)[-1].startswith('g_'):
            self.family = 'GESTURE'
            self.name = str(data.get('name', 'Animation'))
        self.duration = max(1, int(data.get('duration', 1000) or 1000))
        self.priority = int(data.get('priority', 0) or 0)
        self.loop = bool(data.get('loop', False))
        self.additive = bool(data.get('additive', False))
        self.interpolator = str(data.get('interpolator', 'poly_loop')).upper()
        if self.interpolator not in {'POLY_LOOP', 'POLY_SINGLE', 'LINEAR_LOOP', 'LINEAR_SINGLE', 'NO_INTERPOLATE', 'TRIG_LOOP', 'TRIG_SINGLE'}:
            self.interpolator = 'POLY_LOOP'
        self.group = str(data.get('group', '') or '')
        self.layer_default = max(0.0, min(1.0, float(data.get('layerDefault', 0.0) or 0.0)))
        self.order = int(data.get('order', 0) or 0)
        self.is_property = bool(data.get('isProperty', False))
        self.command = bool(data.get('command', False))
        self.layer_controlled = bool(data.get('layerControlled', True))
        self.max_value = int(data.get('maxValue', 100) or 0)
        self.interpolate_val = bool(data.get('interpolateVal', True))
        self.must_finish = bool(data.get('mustFinish', False))
        self.hidden = bool(data.get('hidden', False))
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        layout = self.layout
        path = getattr(context.scene, 'cpm_animation_selected', '')
        try:
            _path, _text, current_doc = _cpm_selected_animation_document(context.scene)
            current_family, _current_visible = _cpm_animation_family(current_doc)
        except (TypeError, ValueError):
            current_family = 'GESTURE'
        if current_family not in {'SETUP', 'FINISH'}:
            layout.prop(self, "name")
            if path.rsplit('/', 1)[-1].startswith('g_'):
                layout.prop(self, "family")
        else:
            layout.label(text="Use Link Setup / Finish Stage to change its target")
        layout.prop(self, "duration")
        layout.prop(self, "priority")
        layout.prop(self, "loop")
        layout.prop(self, "additive")
        layout.prop(self, "interpolator")
        layout.prop(self, "group")
        layout.prop(self, "layer_default")
        layout.prop(self, "order")
        layout.prop(self, "is_property")
        layout.prop(self, "command")
        layout.prop(self, "layer_controlled")
        layout.prop(self, "max_value")
        layout.prop(self, "interpolate_val")
        layout.prop(self, "must_finish")
        layout.prop(self, "hidden")

    def execute(self, context):
        try:
            path, text_block, data = self._read_document(context.scene)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if not self.name.strip() or self.duration <= 0:
            self.report({'ERROR'}, "Animation name, duration, and interpolator are required")
            return {'CANCELLED'}

        old_family, _old_visible_name = _cpm_animation_family(data)
        if path.rsplit('/', 1)[-1].startswith('g_'):
            if old_family in {'SETUP', 'FINISH'} and self.family != old_family:
                self.report({'ERROR'}, "Use the stage-link tool to preserve setup/finish relationships")
                return {'CANCELLED'}
            if old_family not in {'SETUP', 'FINISH'} and self.family in {'SETUP', 'FINISH'}:
                self.report({'ERROR'}, "Create a setup/finish animation and link it to this animation")
                return {'CANCELLED'}
        old_link_key = _cpm_animation_link_key(path, data)
        old_duration = max(1.0, float(data.get('duration', self.duration) or self.duration))
        duration_ratio = float(self.duration) / old_duration
        duration_changed = abs(duration_ratio - 1.0) > 1e-8
        values = {
            'name': (data.get('name', '') if old_family in {'SETUP', 'FINISH'} else
                     (_cpm_encode_animation_name(self.name, self.family)
                      if path.rsplit('/', 1)[-1].startswith('g_') else self.name.strip())),
            'duration': int(self.duration),
            'priority': int(self.priority),
            'loop': bool(self.loop),
            'additive': bool(self.additive),
            'interpolator': self.interpolator.lower(),
            'group': self.group.strip() or None,
            'layerDefault': float(self.layer_default),
            'order': int(self.order),
            'isProperty': bool(self.is_property),
            'command': bool(self.command),
            'layerControlled': bool(self.layer_controlled),
            'maxValue': int(self.max_value),
            'interpolateVal': bool(self.interpolate_val),
            'mustFinish': bool(self.must_finish),
            'hidden': bool(self.hidden),
        }
        data.update(values)
        if values['group'] is None:
            data.pop('group', None)
        new_link_key = _cpm_animation_link_key(path, data)
        if old_link_key and not new_link_key:
            self.report({'ERROR'}, "This animation has linked stages; preserve its base animation family")
            return {'CANCELLED'}
        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        if old_link_key and new_link_key and old_link_key != new_link_key:
            _cpm_update_stage_links(context.scene, old_link_key, new_link_key)

        import_id = str(context.scene.get('cpm_import_id', ''))
        for action in bpy.data.actions:
            if action.get('cpm_animation_file') != path:
                continue
            if import_id and action.get('cpm_import_id', '') != import_id:
                continue
            if duration_changed:
                for layer in action.layers:
                    for action_strip in layer.strips:
                        for slot in action.slots:
                            channelbag = action_strip.channelbag(slot)
                            if channelbag is None:
                                continue
                            for curve in channelbag.fcurves:
                                for point in curve.keyframe_points:
                                    point.co = (
                                        1.0 + (float(point.co.x) - 1.0) * duration_ratio,
                                        float(point.co.y))
                                    point.handle_left = (
                                        1.0 + (float(point.handle_left.x) - 1.0) * duration_ratio,
                                        float(point.handle_left.y))
                                    point.handle_right = (
                                        1.0 + (float(point.handle_right.x) - 1.0) * duration_ratio,
                                        float(point.handle_right.y))
                                curve.update()
                action_fps = float(action.get('cpm_animation_fps', context.scene.render.fps) or context.scene.render.fps)
                new_action_end = 1.0 + (float(self.duration) / 1000.0) * action_fps
                for obj in context.scene.objects:
                    if obj.animation_data is None:
                        continue
                    for track in obj.animation_data.nla_tracks:
                        for strip in track.strips:
                            if strip.action == action:
                                try:
                                    strip.action_frame_end = new_action_end
                                except (AttributeError, TypeError, ValueError, RuntimeError):
                                    pass
            action['cpm_animation_duration_ms'] = int(self.duration)
            for key, value in values.items():
                if value is None:
                    if 'cpm_meta_' + key in action:
                        del action['cpm_meta_' + key]
                else:
                    action['cpm_meta_' + key] = value
        self.report({'INFO'}, "Updated metadata for " + self.name.strip())
        return {'FINISHED'}


def _cpm_selected_animation_document(scene):
    path = getattr(scene, 'cpm_animation_selected', '')
    try:
        mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
        text_name = mapping.get(path, '')
        text_block = bpy.data.texts.get(text_name) if text_name else None
        if not path or text_block is None:
            raise ValueError("Select an editable CPM animation document")
        data = json.loads(text_block.as_string())
    except (TypeError, ValueError, KeyError) as exc:
        raise ValueError("Selected CPM animation document is invalid: " + str(exc))
    if not isinstance(data, dict) or not isinstance(data.get('frames'), list):
        raise ValueError("Selected CPM animation has no valid frame list")
    return path, text_block, data


def _cpm_write_animation_document(text_block, data):
    text_block.clear()
    text_block.write(json.dumps(data, separators=(',', ':')))


class CPMAnimationFrameAdd(Operator):
    bl_idname = "minecraft.add_cpm_animation_frame"
    bl_label = "Add Frame"
    bl_options = {'REGISTER', 'UNDO'}

    empty: BoolProperty(name="Empty Frame", default=False)

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            frames = data['frames']
            current = min(max(0, int(context.scene.cpm_animation_frame_index)), len(frames) - 1) if frames else -1
            frame = ({'components': []} if self.empty or current < 0
                     else json.loads(json.dumps(frames[current])))
            frames.append(frame)
            _cpm_write_animation_document(text_block, data)
            context.scene.cpm_animation_frame_index = len(frames) - 1
        except (TypeError, ValueError, IndexError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class CPMAnimationFrameDelete(Operator):
    bl_idname = "minecraft.delete_cpm_animation_frame"
    bl_label = "Delete Frame"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            frames = data['frames']
            if len(frames) <= 1:
                raise ValueError("An animation must retain at least one frame")
            index = min(max(0, int(context.scene.cpm_animation_frame_index)), len(frames) - 1)
            frames.pop(index)
            _cpm_write_animation_document(text_block, data)
            context.scene.cpm_animation_frame_index = (index - 1) % len(frames)
        except (TypeError, ValueError, IndexError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class CPMAnimationFrameCopy(Operator):
    bl_idname = "minecraft.copy_cpm_animation_frame"
    bl_label = "Copy Frame"

    def execute(self, context):
        try:
            _path, _text_block, data = _cpm_selected_animation_document(context.scene)
            frames = data['frames']
            if not frames:
                raise ValueError("There are no frames to copy")
            index = min(max(0, int(context.scene.cpm_animation_frame_index)), len(frames) - 1)
            context.scene['cpm_animation_frame_clipboard'] = json.dumps(frames[index], separators=(',', ':'))
        except (TypeError, ValueError, IndexError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, "Copied animation frame")
        return {'FINISHED'}


class CPMAnimationFramePaste(Operator):
    bl_idname = "minecraft.paste_cpm_animation_frame"
    bl_label = "Paste Frame"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            clipboard = json.loads(context.scene.get('cpm_animation_frame_clipboard', 'null'))
            if not isinstance(clipboard, dict) or not isinstance(clipboard.get('components'), list):
                raise ValueError("Frame clipboard is empty or invalid")
            frames = data['frames']
            if not frames:
                raise ValueError("There are no frames to replace")
            index = min(max(0, int(context.scene.cpm_animation_frame_index)), len(frames) - 1)
            frames.append(json.loads(json.dumps(clipboard)))
            _cpm_write_animation_document(text_block, data)
            context.scene.cpm_animation_frame_index = len(frames) - 1
        except (TypeError, ValueError, IndexError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class CPMAnimationFrameReverse(Operator):
    bl_idname = "minecraft.reverse_cpm_animation_frames"
    bl_label = "Reverse Frames"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            frames = data['frames']
            frames.reverse()
            _cpm_write_animation_document(text_block, data)
            if frames:
                context.scene.cpm_animation_frame_index = len(frames) - 1 - min(
                    max(0, int(context.scene.cpm_animation_frame_index)), len(frames) - 1)
        except (TypeError, ValueError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class CPMAnimationFrameClear(Operator):
    bl_idname = "minecraft.clear_cpm_animation_frame"
    bl_label = "Clear Frame Components"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            frames = data['frames']
            if not frames:
                raise ValueError("There are no frames to clear")
            index = min(max(0, int(context.scene.cpm_animation_frame_index)), len(frames) - 1)
            frames[index]['components'] = []
            _cpm_write_animation_document(text_block, data)
        except (TypeError, ValueError, IndexError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


def _cpm_selected_component(scene, data):
    obj = bpy.context.view_layer.objects.active
    if obj is None or not obj.get('cpm_import_id'):
        raise ValueError("Select an imported CPM element")
    raw_id = obj.get('cpm_store_id', obj.get('cpm_root_store_id'))
    if raw_id is None:
        raise ValueError("Selected object has no CPM store ID")
    store_id = int(raw_id)
    frames = data.get('frames', [])
    if not frames:
        raise ValueError("Selected animation has no frames")
    index = min(max(0, int(scene.cpm_animation_frame_index)), len(frames) - 1)
    components = frames[index].setdefault('components', [])
    for component in components:
        try:
            if int(component.get('storeID')) == store_id:
                return obj, store_id, index, component
        except (TypeError, ValueError):
            continue
    raise ValueError("Selected element has no component data in this frame")


def _cpm_component_color_hex(component):
    raw = component.get('color', '0')
    try:
        value = int(str(raw), 16)
    except (TypeError, ValueError):
        value = 0
    return "{:06X}".format(value & 0xFFFFFF)


class CPMAddAnimationComponent(Operator):
    """Add the active CPM element to the current animation frame."""
    bl_idname = "minecraft.add_cpm_animation_component"
    bl_label = "Add Selected Element to Frame"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            obj = context.view_layer.objects.active
            if obj is None or not obj.get('cpm_import_id'):
                raise ValueError("Select an imported CPM element")
            raw_id = obj.get('cpm_store_id', obj.get('cpm_root_store_id'))
            if raw_id is None:
                raise ValueError("Selected object has no CPM store ID")
            store_id = int(raw_id)
            frames = data['frames']
            if not frames:
                raise ValueError("Selected animation has no frames")
            index = min(max(0, int(context.scene.cpm_animation_frame_index)), len(frames) - 1)
            components = frames[index].setdefault('components', [])
            if any(str(item.get('storeID')) == str(store_id) for item in components if isinstance(item, dict)):
                raise ValueError("Selected element already has animation data in this frame")
            additive = bool(data.get('additive', False))
            if additive:
                pos = (0.0, 0.0, 0.0)
                rot = (0.0, 0.0, 0.0)
            else:
                pos = (float(obj.location.x), -float(obj.location.z), float(obj.location.y))
                rot = (math.degrees(float(obj.rotation_euler.x)),
                       -math.degrees(float(obj.rotation_euler.z)),
                       math.degrees(float(obj.rotation_euler.y)))
            try:
                source = json.loads(obj.get('cpm_source_json', '{}'))
            except (TypeError, ValueError):
                source = {}
            color = str(source.get('color', '0')).strip().lstrip('#').lower() or '0'
            component = {
                'storeID': store_id,
                'pos': {'x': pos[0], 'y': pos[1], 'z': pos[2]},
                'rotation': {'x': rot[0], 'y': rot[1], 'z': rot[2]},
                'scale': {'x': 1.0, 'y': 1.0, 'z': 1.0},
                'color': color,
                'show': not bool(source.get('hidden', False)),
            }
            components.append(component)
            _cpm_write_animation_document(text_block, data)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, "Added selected CPM element to animation frame")
        return {'FINISHED'}


class CPMDeleteAnimationComponent(Operator):
    """Remove selected element animation data from one or all frames."""
    bl_idname = "minecraft.delete_cpm_animation_component"
    bl_label = "Delete Selected Element Animation Data"
    bl_options = {'REGISTER', 'UNDO'}

    all_frames: BoolProperty(name="Delete from All Frames", default=False)

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            obj = context.view_layer.objects.active
            if obj is None or not obj.get('cpm_import_id'):
                raise ValueError("Select an imported CPM element")
            raw_id = obj.get('cpm_store_id', obj.get('cpm_root_store_id'))
            if raw_id is None:
                raise ValueError("Selected object has no CPM store ID")
            store_id = int(raw_id)
            frames = data['frames']
            if not frames:
                raise ValueError("Selected animation has no frames")
            indices = range(len(frames)) if self.all_frames else [
                min(max(0, int(context.scene.cpm_animation_frame_index)), len(frames) - 1)]
            removed = 0
            for index in indices:
                components = frames[index].get('components', [])
                before = len(components)
                frames[index]['components'] = [
                    item for item in components
                    if not isinstance(item, dict) or str(item.get('storeID')) != str(store_id)
                ]
                removed += before - len(frames[index]['components'])
            if not removed:
                raise ValueError("Selected element has no animation data to delete")
            _cpm_write_animation_document(text_block, data)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, "Removed {} component record(s)".format(removed))
        return {'FINISHED'}


class CPMEditAnimationComponent(Operator):
    """Edit the selected element's transform, visibility and color in the current frame."""
    bl_idname = "minecraft.edit_cpm_animation_component"
    bl_label = "Edit Selected Animation Component"
    bl_options = {'REGISTER', 'UNDO'}

    px: FloatProperty(name="Position X", precision=4)
    py: FloatProperty(name="Position Y", precision=4)
    pz: FloatProperty(name="Position Z", precision=4)
    rx: FloatProperty(name="Rotation X", precision=3)
    ry: FloatProperty(name="Rotation Y", precision=3)
    rz: FloatProperty(name="Rotation Z", precision=3)
    sx: FloatProperty(name="Scale X", default=1.0, precision=4)
    sy: FloatProperty(name="Scale Y", default=1.0, precision=4)
    sz: FloatProperty(name="Scale Z", default=1.0, precision=4)
    color_hex: StringProperty(name="RGB Hex", default="000000", maxlen=6)
    show: BoolProperty(name="Visible", default=True)

    def invoke(self, context, event):
        try:
            _path, _text, data = _cpm_selected_animation_document(context.scene)
            _obj, _store_id, _index, component = _cpm_selected_component(context.scene, data)
            pos = component.get('pos', {})
            rot = component.get('rotation', {})
            scale = component.get('scale', {})
            self.px, self.py, self.pz = (float(pos.get(k, 0.0)) for k in ('x', 'y', 'z'))
            self.rx, self.ry, self.rz = (float(rot.get(k, 0.0)) for k in ('x', 'y', 'z'))
            self.sx, self.sy, self.sz = (float(scale.get(k, 1.0)) for k in ('x', 'y', 'z'))
            self.color_hex = _cpm_component_color_hex(component)
            self.show = bool(component.get('show', True))
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=340)

    def draw(self, context):
        layout = self.layout
        for label, values in (("Position", ("px", "py", "pz")),
                              ("Rotation", ("rx", "ry", "rz")),
                              ("Render Scale", ("sx", "sy", "sz"))):
            box = layout.box()
            box.label(text=label)
            row = box.row(align=True)
            for prop in values:
                row.prop(self, prop)
        layout.prop(self, "color_hex")
        layout.prop(self, "show")

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            _obj, _store_id, _index, component = _cpm_selected_component(context.scene, data)
            color = self.color_hex.strip().lstrip('#')
            if len(color) != 6:
                raise ValueError("RGB Hex must contain exactly six hexadecimal digits")
            color_value = int(color, 16)
            component['pos'] = {'x': self.px, 'y': self.py, 'z': self.pz}
            component['rotation'] = {'x': self.rx, 'y': self.ry, 'z': self.rz}
            component['scale'] = {'x': self.sx, 'y': self.sy, 'z': self.sz}
            component['color'] = format(color_value, 'x')
            component['show'] = bool(self.show)
            _cpm_write_animation_document(text_block, data)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class CPMCopyAnimationComponent(Operator):
    bl_idname = "minecraft.copy_cpm_animation_component"
    bl_label = "Copy Selected Component"

    def execute(self, context):
        try:
            _path, _text, data = _cpm_selected_animation_document(context.scene)
            _obj, _store_id, _index, component = _cpm_selected_component(context.scene, data)
            context.scene['cpm_animation_component_clipboard'] = json.dumps(
                component, separators=(',', ':'))
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, "Copied selected element animation data")
        return {'FINISHED'}


class CPMPasteAnimationComponent(Operator):
    bl_idname = "minecraft.paste_cpm_animation_component"
    bl_label = "Paste Component Data"
    bl_options = {'REGISTER', 'UNDO'}

    all_frames: BoolProperty(name="Paste to All Frames", default=False)

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            obj = context.view_layer.objects.active
            if obj is None or not obj.get('cpm_import_id'):
                raise ValueError("Select an imported CPM element")
            raw_id = obj.get('cpm_store_id', obj.get('cpm_root_store_id'))
            if raw_id is None:
                raise ValueError("Selected object has no CPM store ID")
            store_id = int(raw_id)
            clipboard = json.loads(context.scene.get('cpm_animation_component_clipboard', 'null'))
            if not isinstance(clipboard, dict):
                raise ValueError("Component clipboard is empty or invalid")
            frames = data['frames']
            if not frames:
                raise ValueError("Selected animation has no frames")
            indices = range(len(frames)) if self.all_frames else [
                min(max(0, int(context.scene.cpm_animation_frame_index)), len(frames) - 1)]
            for index in indices:
                components = frames[index].setdefault('components', [])
                target = next((item for item in components
                               if str(item.get('storeID')) == str(store_id)), None)
                replacement = json.loads(json.dumps(clipboard))
                replacement['storeID'] = store_id
                if target is None:
                    components.append(replacement)
                else:
                    target.clear()
                    target.update(replacement)
            _cpm_write_animation_document(text_block, data)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class CPMMirrorAnimationComponent(Operator):
    bl_idname = "minecraft.mirror_cpm_animation_component"
    bl_label = "Mirror Selected Component"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            _obj, _store_id, _index, component = _cpm_selected_component(context.scene, data)
            pos = component.setdefault('pos', {'x': 0.0, 'y': 0.0, 'z': 0.0})
            rot = component.setdefault('rotation', {'x': 0.0, 'y': 0.0, 'z': 0.0})
            pos['x'] = -float(pos.get('x', 0.0))
            rot['y'] = 360.0 - float(rot.get('y', 0.0))
            rot['z'] = 360.0 - float(rot.get('z', 0.0))
            _cpm_write_animation_document(text_block, data)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


_CPM_SKIN_LAYERS = (
    'hat', 'jacket', 'left_pants_leg', 'right_pants_leg',
    'left_sleeve', 'right_sleeve',
)


class CPMEditAnimationEncoding(Operator):
    """Edit CPM free skin layers and their default enabled states."""
    bl_idname = "minecraft.edit_cpm_animation_encoding"
    bl_label = "Edit Animation Layer Encoding"
    bl_options = {'REGISTER', 'UNDO'}

    free_hat: BoolProperty(name="Hat", default=False)
    free_jacket: BoolProperty(name="Jacket", default=False)
    free_left_pants_leg: BoolProperty(name="Left Pants Leg", default=False)
    free_right_pants_leg: BoolProperty(name="Right Pants Leg", default=False)
    free_left_sleeve: BoolProperty(name="Left Sleeve", default=False)
    free_right_sleeve: BoolProperty(name="Right Sleeve", default=False)
    has_default_hat: BoolProperty(name="Configure Hat Default", default=False)
    has_default_jacket: BoolProperty(name="Configure Jacket Default", default=False)
    has_default_left_pants_leg: BoolProperty(name="Configure Left Pants Default", default=False)
    has_default_right_pants_leg: BoolProperty(name="Configure Right Pants Default", default=False)
    has_default_left_sleeve: BoolProperty(name="Configure Left Sleeve Default", default=False)
    has_default_right_sleeve: BoolProperty(name="Configure Right Sleeve Default", default=False)
    default_hat: BoolProperty(name="Hat Enabled", default=False)
    default_jacket: BoolProperty(name="Jacket Enabled", default=False)
    default_left_pants_leg: BoolProperty(name="Left Pants Enabled", default=False)
    default_right_pants_leg: BoolProperty(name="Right Pants Enabled", default=False)
    default_left_sleeve: BoolProperty(name="Left Sleeve Enabled", default=False)
    default_right_sleeve: BoolProperty(name="Right Sleeve Enabled", default=False)
    unknown_free_layers: StringProperty(name="Other Free Layers (JSON)", default="[]")
    unknown_default_values: StringProperty(name="Other Defaults (JSON)", default="{}")

    def invoke(self, context, event):
        scene = context.scene
        try:
            mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
            text_name = mapping.get('anim_enc.json', '')
            text_block = bpy.data.texts.get(text_name) if text_name else None
            data = json.loads(text_block.as_string()) if text_block else {}
            if not isinstance(data, dict):
                raise ValueError("anim_enc.json must contain a JSON object")
            free_layers = data.get('freeLayers', json.loads(scene.get('cpm_anim_free_layers', '[]')))
            default_values = data.get('defaultValues', json.loads(scene.get('cpm_anim_default_values', '{}')))
            if not isinstance(free_layers, list) or not isinstance(default_values, dict):
                raise ValueError("Animation layer encoding has invalid data types")
            self.unknown_free_layers = json.dumps([v for v in free_layers if v not in _CPM_SKIN_LAYERS])
            self.unknown_default_values = json.dumps({k: v for k, v in default_values.items() if k not in _CPM_SKIN_LAYERS})
            for layer in _CPM_SKIN_LAYERS:
                setattr(self, 'free_' + layer, layer in free_layers)
                setattr(self, 'has_default_' + layer, layer in default_values)
                setattr(self, 'default_' + layer, bool(default_values.get(layer, False)))
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, "Could not read anim_enc.json: " + str(exc))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        layout = self.layout
        box = layout.box()
        box.label(text="Free Skin Layers")
        for layer in _CPM_SKIN_LAYERS:
            box.prop(self, 'free_' + layer)
        box = layout.box()
        box.label(text="Default Layer Values")
        for layer in _CPM_SKIN_LAYERS:
            row = box.row(align=True)
            row.prop(self, 'has_default_' + layer)
            value = row.row()
            value.enabled = getattr(self, 'has_default_' + layer)
            value.prop(self, 'default_' + layer)

    def execute(self, context):
        scene = context.scene
        try:
            unknown_free = json.loads(self.unknown_free_layers or '[]')
            unknown_defaults = json.loads(self.unknown_default_values or '{}')
            if not isinstance(unknown_free, list) or not all(isinstance(v, str) for v in unknown_free):
                raise ValueError("Other free layers must be a JSON string array")
            if not isinstance(unknown_defaults, dict) or not all(isinstance(k, str) and isinstance(v, bool) for k, v in unknown_defaults.items()):
                raise ValueError("Other defaults must be an object of boolean values")
            free_layers = list(dict.fromkeys(unknown_free + [layer for layer in _CPM_SKIN_LAYERS if getattr(self, 'free_' + layer)]))
            defaults = dict(unknown_defaults)
            for layer in _CPM_SKIN_LAYERS:
                if getattr(self, 'has_default_' + layer):
                    defaults[layer] = bool(getattr(self, 'default_' + layer))
                else:
                    defaults.pop(layer, None)
            mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
            if not isinstance(mapping, dict):
                raise ValueError("Editable CPM document map is invalid")
            text_name = mapping.get('anim_enc.json', 'CPM_Animation_Encoding')
            text_block = bpy.data.texts.get(text_name)
            if text_block is None:
                text_block = bpy.data.texts.new(text_name)
            encoding = json.loads(text_block.as_string()) if text_block.as_string().strip() else {}
            if not isinstance(encoding, dict):
                raise ValueError("anim_enc.json must contain a JSON object")
            encoding['freeLayers'] = free_layers
            encoding['defaultValues'] = defaults
            text_block.clear()
            text_block.write(json.dumps(encoding, separators=(',', ':')))
            mapping['anim_enc.json'] = text_name
            scene['cpm_editable_json_files'] = json.dumps(mapping, separators=(',', ':'))
            scene['cpm_anim_free_layers'] = json.dumps(free_layers, separators=(',', ':'))
            scene['cpm_anim_default_values'] = json.dumps(defaults, separators=(',', ':'))
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, "Could not update anim_enc.json: " + str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, "Updated CPM animation layer encoding")
        return {'FINISHED'}


def _cpm_vanilla_pose_from_filename(filename):
    stem = filename.rsplit('.', 1)[0].lower()
    if not stem.startswith('v_'):
        return None
    tail = stem[2:]
    for pose in sorted(_CPM_VANILLA_POSES, key=len, reverse=True):
        if tail == pose.lower() or tail.startswith(pose.lower() + '_'):
            return pose
    return None


def _cpm_animation_link_targets(self, context):
    scene = context.scene if context is not None else bpy.context.scene
    try:
        mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
    except (TypeError, ValueError):
        return [('NONE', "No target animations", "No valid animation documents are available")]
    items = []
    for path, text_name in sorted(mapping.items()):
        if not path.startswith('animations/'):
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        try:
            data = json.loads(text_block.as_string())
            if not isinstance(data, dict):
                continue
            filename = path.rsplit('/', 1)[-1]
            if filename.startswith('v_'):
                pose = _cpm_vanilla_pose_from_filename(filename)
                if pose is None:
                    continue
                link = 'p:' + pose.lower()
                label = "Pose: " + pose.replace('_', ' ').title()
            elif filename.startswith('c_'):
                link = 'c:' + str(data.get('name', ''))
                label = "Custom Pose: " + str(data.get('name', 'Unnamed'))
            elif filename.startswith('g_'):
                family, visible = _cpm_animation_family(data)
                if family in {'SETUP', 'FINISH'}:
                    continue
                link_id = visible.split('#', 1)[0]
                if not link_id:
                    continue
                link = 'g:' + link_id
                label = visible
            else:
                continue
            items.append((path, label[:60], link))
        except (TypeError, ValueError, IndexError):
            continue
    return items or [('NONE', "No target animations", "No eligible base animation is available")]


class CPMLinkAnimationStage(Operator):
    """Link a setup/finish animation to a base gesture, pose or custom pose."""
    bl_idname = "minecraft.link_cpm_animation_stage"
    bl_label = "Link Setup / Finish Stage"
    bl_options = {'REGISTER', 'UNDO'}

    target_path: EnumProperty(name="Target Animation", items=_cpm_animation_link_targets)

    @classmethod
    def poll(cls, context):
        try:
            path, _text, data = _cpm_selected_animation_document(context.scene)
            family, _visible = _cpm_animation_family(data)
            return path.rsplit('/', 1)[-1].startswith('g_') and family in {'SETUP', 'FINISH'}
        except (TypeError, ValueError, KeyError, AttributeError):
            return False

    def execute(self, context):
        try:
            path, text_block, data = _cpm_selected_animation_document(context.scene)
            family, _visible = _cpm_animation_family(data)
            if family not in {'SETUP', 'FINISH'}:
                raise ValueError("Selected animation is not a setup or finish stage")
            mapping = json.loads(context.scene.get('cpm_editable_json_files', '{}'))
            target_text = bpy.data.texts.get(mapping.get(self.target_path, ''))
            if self.target_path == 'NONE' or target_text is None:
                raise ValueError("Choose a valid target animation")
            target = json.loads(target_text.as_string())
            filename = self.target_path.rsplit('/', 1)[-1]
            if filename.startswith('v_'):
                pose = _cpm_vanilla_pose_from_filename(filename)
                if pose is None:
                    raise ValueError("Could not determine the target vanilla pose")
                link = 'p:' + pose.lower()
            elif filename.startswith('c_'):
                link = 'c:' + str(target.get('name', ''))
            elif filename.startswith('g_'):
                target_family, visible = _cpm_animation_family(target)
                if target_family in {'SETUP', 'FINISH'}:
                    raise ValueError("A setup/finish stage cannot target another stage")
                link_id = visible.split('#', 1)[0]
                if not link_id:
                    raise ValueError("Target animation has no linkable name")
                link = 'g:' + link_id
            else:
                raise ValueError("Target animation filename is not a CPM animation family")
            data['name'] = _cpm_encode_animation_name(link, family)
            _cpm_write_animation_document(text_block, data)
            import_id = str(context.scene.get('cpm_import_id', ''))
            for action in bpy.data.actions:
                if action.get('cpm_animation_file') == path and (
                    not import_id or action.get('cpm_import_id', '') == import_id
                ):
                    action['cpm_meta_name'] = data['name']
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, "Linked {} stage to {}".format(family.lower(), link))
        return {'FINISHED'}


def _cpm_rotation_unwrap(values, loop=False):
    full = 2.0 * math.pi
    previous = None
    offset = 0.0
    def apply(value):
        nonlocal previous, offset
        if previous is None:
            previous = value
            return value
        d1 = abs(value - previous)
        d2 = abs(full - previous + value)
        d3 = abs(full + previous - value)
        previous = value
        if d1 < d2 and d1 < d3:
            return value + offset
        if d1 > d2 and d2 < d3:
            offset += full
            return value + offset
        if d1 > d3 and d2 > d3:
            offset -= full
            return value + offset
        return value
    if loop and values:
        apply(values[0])
        apply(values[-1])
    return [apply(v) for v in values]


def _cpm_prepare_spline(x_values, y_values):
    n = len(x_values)
    if n <= 1:
        return (list(x_values), list(y_values), [], [], [])
    h = [x_values[i + 1] - x_values[i] for i in range(n - 1)]
    alpha = [0.0] * n
    for i in range(1, n - 1):
        alpha[i] = (3.0 / h[i] * (y_values[i + 1] - y_values[i])
                    - 3.0 / h[i - 1] * (y_values[i] - y_values[i - 1]))
    lower = [1.0] + [0.0] * (n - 1)
    upper = [0.0] * n
    z = [0.0] * n
    for i in range(1, n - 1):
        lower[i] = 2.0 * (x_values[i + 1] - x_values[i - 1]) - h[i - 1] * upper[i - 1]
        upper[i] = h[i] / lower[i]
        z[i] = (alpha[i] - h[i - 1] * z[i - 1]) / lower[i]
    second = [0.0] * n
    b = [0.0] * (n - 1)
    d = [0.0] * (n - 1)
    for j in range(n - 2, -1, -1):
        second[j] = z[j] - upper[j] * second[j + 1]
        b[j] = ((y_values[j + 1] - y_values[j]) / h[j]
                - h[j] * (second[j + 1] + 2.0 * second[j]) / 3.0)
        d[j] = (second[j + 1] - second[j]) / (3.0 * h[j])
    return (list(x_values), list(y_values), b, second, d)


def _cpm_evaluate_spline(prepared, x):
    x_values, y_values, b, second, d = prepared
    n = len(x_values)
    if n <= 1:
        return float(y_values[0]) if y_values else 0.0
    if x <= x_values[0]:
        index = 0
    elif x >= x_values[-1]:
        index = n - 2
    else:
        index = min(n - 2, max(0, int(math.floor(x - x_values[0]))))
    dx = x - x_values[index]
    return (y_values[index] + b[index] * dx + second[index] * dx * dx
            + d[index] * dx * dx * dx)


def _cpm_unwrap_rotation(values, warmup=()):
    full = 2.0 * math.pi
    previous = None
    offset = 0.0
    def setup(value):
        nonlocal previous, offset
        if previous is None:
            previous = value
            return value
        d1 = abs(value - previous)
        d2 = abs(full - previous + value)
        d3 = abs(full + previous - value)
        previous = value
        if d1 < d2 and d1 < d3:
            return value + offset
        if d1 > d2 and d2 < d3:
            offset += full
            return value + offset
        if d1 > d3 and d2 > d3:
            offset -= full
            return value + offset
        return value
    for value in warmup:
        setup(value)
    return [setup(value) for value in values], setup


def _cpm_prepare_channel(values, interpolator, rotation=False):
    kind = str(interpolator).lower()
    supported = {'no_interpolate', 'linear_single', 'linear_loop',
                 'trig_single', 'trig_loop', 'poly_single', 'poly_loop'}
    if kind not in supported:
        raise ValueError("Unsupported CPM interpolator: " + kind)
    values = list(values)
    n = len(values)
    if not n:
        return ('constant', 0.0)
    if rotation and kind == 'poly_loop':
        _unused, setup = _cpm_unwrap_rotation([], (values[0], values[-1]))
        extended = [setup(values[(j + n - 2) % n]) for j in range(n + 5)]
        x_values = [j - 2 for j in range(n + 5)]
        return ('spline', _cpm_prepare_spline(x_values, extended))
    if rotation and kind in {'linear_loop', 'trig_loop'}:
        values, _setup = _cpm_unwrap_rotation(
            values, (values[(n - 2) % n], values[-1]))
    elif rotation and kind != 'no_interpolate':
        values, _setup = _cpm_unwrap_rotation(values)
    if n == 1:
        return ('constant', float(values[0]))
    if kind == 'poly_single':
        x_values = [j - 1 for j in range(n + 2)]
        y_values = [values[min(max(j - 1, 0), n - 1)] for j in range(n + 2)]
        return ('spline', _cpm_prepare_spline(x_values, y_values))
    if kind == 'poly_loop':
        x_values = [j - 2 for j in range(n + 5)]
        y_values = [values[(j + n - 2) % n] for j in range(n + 5)]
        return ('spline', _cpm_prepare_spline(x_values, y_values))
    return ('values', kind, values, n)


def _cpm_evaluate_prepared(prepared, step):
    kind = prepared[0]
    if kind == 'constant':
        return float(prepared[1])
    if kind == 'spline':
        return _cpm_evaluate_spline(prepared[1], step)
    _kind, mode, values, n = prepared
    if mode == 'no_interpolate':
        return float(values[int(math.floor(step)) % n])
    if mode in {'linear_loop', 'trig_loop'}:
        position = math.floor(step)
        fraction = step - position
        a = float(values[int(position) % n])
        b = float(values[(int(position) + 1) % n])
        if mode == 'trig_loop':
            fraction = math.sin(fraction * math.pi / 2.0)
        return a + fraction * (b - a)
    position = max(0.0, step) / n * (n - 1)
    index = min(int(math.floor(position)), n - 1)
    fraction = position - math.floor(position)
    a = float(values[index])
    b = float(values[min(index + 1, n - 1)])
    if mode == 'trig_single':
        fraction = math.sin(fraction * math.pi / 2.0)
    return a + fraction * (b - a)


def _cpm_natural_spline(x_values, y_values, x):
    return _cpm_evaluate_spline(_cpm_prepare_spline(x_values, y_values), x)


def _cpm_interpolate_channel(values, step, interpolator, rotation=False):
    return _cpm_evaluate_prepared(
        _cpm_prepare_channel(values, interpolator, rotation=rotation), step)


class CPMBakeExactInterpolation(Operator):
    """Bake CPM's own interpolation evaluator into Blender's preview curves."""
    bl_idname = "minecraft.bake_cpm_interpolation"
    bl_label = "Bake CPM Interpolation"
    bl_options = {'REGISTER', 'UNDO'}

    samples_per_frame: IntProperty(name="Samples per Blender Frame", default=1, min=1, max=4)

    def execute(self, context):
        try:
            path, text_block, animation = _cpm_selected_animation_document(context.scene)
            frames = animation['frames']
            if not frames:
                raise ValueError("Selected animation has no frames")
            duration = max(1.0, float(animation.get('duration', 0) or 1))
            interpolator = str(animation.get('interpolator', 'poly_loop')).lower()
            fps = float(context.scene.render.fps) / max(float(context.scene.render.fps_base), 1e-8)
            if fps <= 0:
                raise ValueError("Scene frame rate must be positive")
            end_frame = 1.0 + duration / 1000.0 * fps
            sample_step = 1.0 / max(1, int(self.samples_per_frame))
            sample_frames = []
            frame = 1.0
            while frame < end_frame:
                sample_frames.append(frame)
                frame += sample_step
            if not sample_frames or abs(sample_frames[-1] - end_frame) > 1e-6:
                sample_frames.append(end_frame)
            if len(sample_frames) > 50000:
                raise ValueError("Exact preview bake would exceed 50,000 samples; reduce scene FPS or duration")
            additive = bool(animation.get('additive', False))
            import_id = str(context.scene.get('cpm_import_id', ''))
            actions = [a for a in bpy.data.actions
                       if a.get('cpm_animation_file') == path
                       and (not import_id or a.get('cpm_import_id', '') == import_id)]
            if not actions:
                raise ValueError("No imported Blender Actions exist for this animation")

            baked = 0
            for action in actions:
                raw_sid = action.get('cpm_animation_store_id')
                if raw_sid is None or not len(action.layers) or not len(action.layers[0].strips):
                    continue
                sid = int(raw_sid)
                obj = next((o for o in context.scene.objects
                            if o.get('cpm_import_id', '') == action.get('cpm_import_id', '')
                            and int(o.get('cpm_store_id', o.get('cpm_root_store_id', -1))) == sid), None)
                if obj is None:
                    continue
                slot_id = str(action.get('cpm_animation_slot', ''))
                slot = action.slots.get(slot_id) if slot_id else (action.slots[0] if len(action.slots) else None)
                if slot is None:
                    continue
                channelbag = action.layers[0].strips[0].channelbag(slot)
                if channelbag is None:
                    continue
                base_loc = list(action.get('cpm_animation_base_location', (0.0, 0.0, 0.0)))
                base_rot = list(action.get('cpm_animation_base_rotation', (0.0, 0.0, 0.0)))
                base_scale = list(action.get('cpm_animation_base_scale', (1.0, 1.0, 1.0)))
                try:
                    source = json.loads(obj.get('cpm_source_json', '{}'))
                except (TypeError, ValueError):
                    source = {}
                base_pos_cpm = (base_loc[0], -base_loc[2], base_loc[1])
                base_rot_cpm = (math.degrees(base_rot[0]), -math.degrees(base_rot[2]), math.degrees(base_rot[1]))
                base_color = str(source.get('color', '0')).strip().lstrip('#') or '0'
                try:
                    base_rgb = int(base_color, 16) & 0xFFFFFF
                except ValueError:
                    base_rgb = 0
                base_show = not bool(source.get('hidden', False))
                component_frames = []
                for frame_data in frames:
                    records = frame_data.get('components', []) if isinstance(frame_data, dict) else []
                    record = next((item for item in records if isinstance(item, dict)
                                   and str(item.get('storeID')) == str(sid)), None)
                    if record is None:
                        component_frames.append({
                            'pos': (0.0, 0.0, 0.0) if additive else base_pos_cpm,
                            'rot': (0.0, 0.0, 0.0) if additive else base_rot_cpm,
                            'scale': (1.0, 1.0, 1.0), 'rgb': base_rgb, 'show': base_show,
                        })
                        continue
                    pos = record.get('pos', {}) if isinstance(record.get('pos'), dict) else {}
                    rot = record.get('rotation', {}) if isinstance(record.get('rotation'), dict) else {}
                    scale = record.get('scale', {}) if isinstance(record.get('scale'), dict) else {}
                    color_text = str(record.get('color', '0')).strip().lstrip('#') or '0'
                    try:
                        rgb = int(color_text, 16) & 0xFFFFFF
                    except ValueError:
                        rgb = base_rgb
                    component_frames.append({
                        'pos': tuple(float(pos.get(k, 0.0)) for k in ('x', 'y', 'z')),
                        'rot': tuple(math.radians(float(rot.get(k, 0.0))) for k in ('x', 'y', 'z')),
                        'scale': tuple(float(scale.get(k, 1.0)) for k in ('x', 'y', 'z')),
                        'rgb': rgb, 'show': bool(record.get('show', base_show)),
                    })
                pos_channels = [
                    [v['pos'][0] for v in component_frames],
                    [v['pos'][2] for v in component_frames],
                    [-v['pos'][1] for v in component_frames],
                ]
                rot_cpm = [[v['rot'][i] for v in component_frames] for i in range(3)]
                rot_channels = [rot_cpm[0], rot_cpm[2], rot_cpm[1]]
                scale_channels = [[v['scale'][i] for v in component_frames] for i in range(3)]
                color_channels = [[float((v['rgb'] >> shift) & 255) for v in component_frames]
                                  for shift in (16, 8, 0)]
                pos_prepared = [_cpm_prepare_channel(values, interpolator) for values in pos_channels]
                rot_prepared = [_cpm_prepare_channel(values, interpolator, rotation=True) for values in rot_channels]
                scale_prepared = [_cpm_prepare_channel(values, interpolator) for values in scale_channels]
                color_prepared = [_cpm_prepare_channel(values, interpolator) for values in color_channels]
                curves = {}
                for data_path in ('location', 'rotation_euler', 'scale'):
                    for axis in range(3):
                        curve = channelbag.fcurves.find(data_path=data_path, index=axis)
                        if curve is None:
                            curve = channelbag.fcurves.new(data_path=data_path, index=axis)
                        curve.keyframe_points.clear()
                        curves[(data_path, axis)] = curve
                for data_path in ('["cpm_anim_visible"]', '["cpm_anim_color_rgb"]'):
                    curve = channelbag.fcurves.find(data_path=data_path, index=0)
                    if curve is None:
                        curve = channelbag.fcurves.new(data_path=data_path, index=0)
                    curve.keyframe_points.clear()
                    curves[(data_path, 0)] = curve
                curve_values = {key: [] for key in curves}

                for sample_frame in sample_frames:
                    elapsed_ms = max(0.0, (sample_frame - 1.0) / fps * 1000.0)
                    step = elapsed_ms / duration * len(frames)
                    if bool(animation.get('loop', False)):
                        step = (elapsed_ms % duration) / duration * len(frames)
                    else:
                        step = min(step, max(0.0, len(frames) - 1e-8))
                    values = []
                    for axis in range(3):
                        p = _cpm_evaluate_prepared(pos_prepared[axis], step)
                        r = _cpm_evaluate_prepared(rot_prepared[axis], step)
                        if axis == 2:
                            r = -r
                        sc = _cpm_evaluate_prepared(scale_prepared[axis], step)
                        values.append((p, r, sc))
                    loc_values = (base_loc[0] + values[0][0],
                                  base_loc[1] + values[1][0],
                                  base_loc[2] + values[2][0])
                    rot_values = (base_rot[0] + values[0][1],
                                  base_rot[1] + values[1][1],
                                  base_rot[2] + values[2][1])
                    scale_values = (base_scale[0] * values[0][2],
                                    base_scale[1] * values[1][2],
                                    base_scale[2] * values[2][2])
                    for axis in range(3):
                        for data_path, value in (
                            ('location', loc_values[axis]),
                            ('rotation_euler', rot_values[axis]),
                            ('scale', scale_values[axis]),
                        ):
                            curve_values[(data_path, axis)].append((sample_frame, float(value)))
                    rgb = 0
                    for channel_index, shift in enumerate((16, 8, 0)):
                        channel_value = _cpm_evaluate_prepared(color_prepared[channel_index], step)
                        rgb |= (int(round(max(0.0, min(255.0, channel_value)))) << shift)
                    show_index = min(int(math.floor(step)), len(component_frames) - 1)
                    show_value = 1.0 if component_frames[show_index]['show'] else 0.0
                    curve_values[('["cpm_anim_visible"]', 0)].append((sample_frame, show_value))
                    curve_values[('["cpm_anim_color_rgb"]', 0)].append((sample_frame, float(rgb)))

                for key, curve in curves.items():
                    points = curve.keyframe_points
                    values = curve_values[key]
                    points.add(len(values))
                    coordinates = []
                    for frame_value, channel_value in values:
                        coordinates.extend((frame_value, channel_value))
                    points.foreach_set('co', coordinates)
                    interpolation_value = 0 if key[0] in {
                        '["cpm_anim_visible"]', '["cpm_anim_color_rgb"]'
                    } else 1
                    points.foreach_set('interpolation', [interpolation_value] * len(values))
                    curve.update()
                action['cpm_animation_curve_signature'] = import_cpmproject._cpm_action_signature(channelbag)
                action['cpm_animation_curve_signatures'] = json.dumps(
                    import_cpmproject._cpm_curve_signatures(channelbag), separators=(',', ':'))
                baked += 1
            if not baked:
                raise ValueError("No matching component Actions could be baked")
            context.scene['cpm_animation_bake_summary'] = json.dumps({
                'file': path, 'actions': baked, 'samples': len(sample_frames),
                'interpolator': interpolator,
            }, separators=(',', ':'))
        except (TypeError, ValueError, KeyError, AttributeError, RuntimeError) as exc:
            self.report({'ERROR'}, "Could not bake CPM interpolation: " + str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, "Baked CPM interpolation for {} Action(s)".format(baked))
        return {'FINISHED'}


def _cpm_animation_link_key(path, data):
    filename = path.rsplit('/', 1)[-1]
    if filename.startswith('v_'):
        pose = _cpm_vanilla_pose_from_filename(filename)
        return 'p:' + pose.lower() if pose else None
    if filename.startswith('c_'):
        return 'c:' + str(data.get('name', ''))
    if filename.startswith('g_'):
        family, visible = _cpm_animation_family(data)
        if family in {'SETUP', 'FINISH'}:
            return None
        link_id = visible.split('#', 1)[0]
        return 'g:' + link_id if link_id else None
    return None


def _cpm_update_stage_links(scene, old_link, new_link):
    if not old_link or not new_link or old_link == new_link:
        return
    mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
    for stage_path, text_name in mapping.items():
        if not stage_path.startswith('animations/g_'):
            continue
        stage_text = bpy.data.texts.get(text_name)
        if stage_text is None:
            continue
        try:
            stage_data = json.loads(stage_text.as_string())
            family, visible = _cpm_animation_family(stage_data)
            if family not in {'SETUP', 'FINISH'} or visible != old_link:
                continue
            stage_data['name'] = _cpm_encode_animation_name(new_link, family)
            _cpm_write_animation_document(stage_text, stage_data)
            _cpm_sync_animation_action_name(scene, stage_path, stage_data['name'])
        except (TypeError, ValueError):
            continue


def _cpm_sync_animation_action_name(scene, path, encoded_name):
    import_id = str(scene.get('cpm_import_id', ''))
    for action in bpy.data.actions:
        if action.get('cpm_animation_file') != path:
            continue
        if import_id and action.get('cpm_import_id', '') != import_id:
            continue
        action['cpm_meta_name'] = encoded_name


class CPMRenameAnimation(Operator):
    """Rename an animation while preserving its CPM family and staged links."""
    bl_idname = "minecraft.rename_cpm_animation"
    bl_label = "Rename CPM Animation"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name="New Animation Name", default="Animation", maxlen=128)

    def invoke(self, context, event):
        try:
            path, _text, data = _cpm_selected_animation_document(context.scene)
            family, visible = _cpm_animation_family(data)
            if family in {'SETUP', 'FINISH'}:
                self.report({'ERROR'}, "Rename the linked base animation instead of a setup/finish stage")
                return {'CANCELLED'}
            self.name = visible
        except (TypeError, ValueError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        name = self.name.strip()
        if not name:
            self.report({'ERROR'}, "Animation name cannot be empty")
            return {'CANCELLED'}
        try:
            path, text_block, data = _cpm_selected_animation_document(context.scene)
            family, old_visible = _cpm_animation_family(data)
            if family in {'SETUP', 'FINISH'}:
                raise ValueError("Setup/finish names are their linked animation identifiers")
            old_link = _cpm_animation_link_key(path, data)
            filename = path.rsplit('/', 1)[-1]
            new_encoded = (_cpm_encode_animation_name(name, family)
                           if filename.startswith('g_') else name)
            data['name'] = new_encoded
            _cpm_write_animation_document(text_block, data)
            _cpm_sync_animation_action_name(context.scene, path, new_encoded)

            if old_link and filename.startswith(('g_', 'c_')):
                if filename.startswith('g_'):
                    new_link = 'g:' + name.split('#', 1)[0]
                else:
                    new_link = 'c:' + name
                mapping = json.loads(context.scene.get('cpm_editable_json_files', '{}'))
                for stage_path, text_name in mapping.items():
                    if not stage_path.startswith('animations/g_'):
                        continue
                    stage_text = bpy.data.texts.get(text_name)
                    if stage_text is None:
                        continue
                    try:
                        stage_data = json.loads(stage_text.as_string())
                        stage_family, stage_visible = _cpm_animation_family(stage_data)
                        if stage_family not in {'SETUP', 'FINISH'} or stage_visible != old_link:
                            continue
                        stage_data['name'] = _cpm_encode_animation_name(new_link, stage_family)
                        _cpm_write_animation_document(stage_text, stage_data)
                        _cpm_sync_animation_action_name(context.scene, stage_path, stage_data['name'])
                    except (TypeError, ValueError):
                        continue
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, "Could not rename CPM animation: " + str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, "Renamed CPM animation to " + name)
        return {'FINISHED'}


class CPMDeleteAnimation(Operator):
    """Safely delete an animation and its Blender Actions/NLA tracks."""
    bl_idname = "minecraft.delete_cpm_animation"
    bl_label = "Delete CPM Animation"
    bl_options = {'REGISTER', 'UNDO'}

    def invoke(self, context, event):
        try:
            path, _text, data = _cpm_selected_animation_document(context.scene)
            self.report({'INFO'}, "Delete " + str(data.get('name', path)) + " and its imported Actions?")
        except (TypeError, ValueError):
            pass
        return context.window_manager.invoke_confirm(self, event)

    @classmethod
    def poll(cls, context):
        try:
            path, _text, _data = _cpm_selected_animation_document(context.scene)
            return bool(path)
        except (TypeError, ValueError, KeyError, AttributeError):
            return False

    def execute(self, context):
        scene = context.scene
        try:
            path, text_block, data = _cpm_selected_animation_document(scene)
            link_key = _cpm_animation_link_key(path, data)
            mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
            if link_key:
                for stage_path, text_name in mapping.items():
                    if not stage_path.startswith('animations/g_') or stage_path == path:
                        continue
                    stage_text = bpy.data.texts.get(text_name)
                    if stage_text is None:
                        continue
                    try:
                        stage_data = json.loads(stage_text.as_string())
                        stage_family, stage_visible = _cpm_animation_family(stage_data)
                        if stage_family in {'SETUP', 'FINISH'} and stage_visible == link_key:
                            raise ValueError("Delete or relink the setup/finish stages before deleting their base animation")
                    except (TypeError, ValueError) as exc:
                        if isinstance(exc, ValueError) and str(exc).startswith("Delete or relink"):
                            raise

            import_id = str(scene.get('cpm_import_id', ''))
            doomed = [a for a in bpy.data.actions
                      if a.get('cpm_animation_file') == path
                      and (not import_id or a.get('cpm_import_id', '') == import_id)]
            for obj in scene.objects:
                animation_data = obj.animation_data
                if animation_data is None:
                    continue
                for track in list(animation_data.nla_tracks):
                    for strip in list(track.strips):
                        if strip.action in doomed:
                            track.strips.remove(strip)
                    if len(track.strips) == 0:
                        animation_data.nla_tracks.remove(track)
            for action in doomed:
                if action.users == 0:
                    bpy.data.actions.remove(action)
                else:
                    for key in ('cpm_animation_file', 'cpm_animation_store_id',
                                'cpm_animation_frame_count', 'cpm_animation_duration_ms'):
                        if key in action:
                            del action[key]

            text_name = mapping.pop(path, '')
            scene['cpm_editable_json_files'] = json.dumps(mapping, separators=(',', ':'))
            if text_name and not any(v == text_name for v in mapping.values()):
                candidate = bpy.data.texts.get(text_name)
                if candidate is not None and candidate.users == 0:
                    bpy.data.texts.remove(candidate)

            layer_map = json.loads(scene.get('cpm_test_layer_map', '{}'))
            layer_key = layer_map.pop(path, None)
            scene['cpm_test_layer_map'] = json.dumps(layer_map, separators=(',', ':'))
            if layer_key and layer_key in scene:
                del scene[layer_key]
            if scene.get('cpm_animation_bake_summary'):
                try:
                    summary = json.loads(scene['cpm_animation_bake_summary'])
                    if summary.get('file') == path:
                        del scene['cpm_animation_bake_summary']
                except (TypeError, ValueError):
                    pass
            if getattr(scene, 'cpm_animation_selected', '') == path:
                remaining = sorted(k for k in mapping if k.startswith('animations/') and k.endswith('.json'))
                if remaining:
                    scene.cpm_animation_selected = remaining[0]
                else:
                    try:
                        scene.cpm_animation_selected = ''
                    except (TypeError, ValueError):
                        pass
            scene.cpm_animation_frame_index = 0
        except (TypeError, ValueError, KeyError, RuntimeError) as exc:
            self.report({'ERROR'}, "Could not delete CPM animation: " + str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, "Deleted CPM animation " + path)
        return {'FINISHED'}


class CPMAnimationPanel(Panel):
    bl_label = "Animation"
    bl_idname = "VIEW3D_PT_cpmproject_animation"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_animation"

    def draw(self, context):
        layout = self.layout
        layout.prop(context.scene, "cpm_animation_selected", text="Animation")
        layout.operator(CPMCreateAnimation.bl_idname, icon='ADD')
        layout.operator(CPMDuplicateAnimation.bl_idname, icon='DUPLICATE')
        row = layout.row(align=True)
        row.operator(CPMRenameAnimation.bl_idname, text="Rename", icon='GREASEPENCIL')
        row.operator(CPMDeleteAnimation.bl_idname, text="Delete", icon='TRASH')
        layout.operator(CPMEditAnimationMetadata.bl_idname, icon='PREFERENCES')
        layout.operator(CPMEditAnimationEncoding.bl_idname, icon='MOD_DATA_TRANSFER')
        layout.operator(CPMBakeExactInterpolation.bl_idname, icon='ACTION')
        try:
            _path, _text_block, animation_doc = _cpm_selected_animation_document(context.scene)
            frame_count = len(animation_doc['frames'])
        except (TypeError, ValueError):
            frame_count = 0
        if frame_count:
            try:
                _family, _visible = _cpm_animation_family(animation_doc)
                if _family in {'SETUP', 'FINISH'}:
                    layout.operator(CPMLinkAnimationStage.bl_idname, icon='LINKED')
            except (TypeError, ValueError):
                pass
        if frame_count:
            layout.separator()
            layout.label(text="Selected Element / Current Frame")
            row = layout.row(align=True)
            row.operator(CPMAddAnimationComponent.bl_idname, text="Add", icon='ADD')
            row.operator(CPMEditAnimationComponent.bl_idname, text="Edit", icon='PREFERENCES')
            row = layout.row(align=True)
            row.operator(CPMDeleteAnimationComponent.bl_idname, text="Delete Current", icon='TRASH')
            delete_all = row.operator(CPMDeleteAnimationComponent.bl_idname, text="Delete All")
            delete_all.all_frames = True
            row = layout.row(align=True)
            row.operator(CPMCopyAnimationComponent.bl_idname, text="Copy Data", icon='COPYDOWN')
            row.operator(CPMPasteAnimationComponent.bl_idname, text="Paste", icon='PASTEDOWN')
            row = layout.row(align=True)
            paste_all = row.operator(CPMPasteAnimationComponent.bl_idname, text="Paste to All")
            paste_all.all_frames = True
            row.operator(CPMMirrorAnimationComponent.bl_idname, text="Mirror", icon='MOD_MIRROR')
            row = layout.row(align=True)
            row.prop(context.scene, "cpm_animation_frame_index", text="Frame", slider=True)
            row.label(text="/ {}".format(frame_count))
            row = layout.row(align=True)
            row.operator(CPMAnimationFrameAdd.bl_idname, text="", icon='ADD')
            empty_frame = row.operator(CPMAnimationFrameAdd.bl_idname, text="Empty")
            empty_frame.empty = True
            row.operator(CPMAnimationFrameDelete.bl_idname, text="", icon='REMOVE')
            row.operator(CPMAnimationFrameCopy.bl_idname, text="", icon='COPYDOWN')
            row.operator(CPMAnimationFramePaste.bl_idname, text="", icon='PASTEDOWN')
            row.operator(CPMAnimationFrameReverse.bl_idname, text="Reverse", icon='SORT_DESC')
            layout.operator(CPMAnimationFrameClear.bl_idname, icon='X')
        try:
            validation = json.loads(context.scene.get("cpm_animation_validation_summary", "{}"))
        except (TypeError, ValueError):
            validation = {}
        unresolved = int(validation.get("unresolved_component_records", 0))
        duplicates = len(validation.get("duplicate_store_ids", []))
        malformed = int(validation.get("malformed_component_records", 0))
        if unresolved or duplicates or malformed:
            warning = layout.row()
            warning.alert = True
            warning.label(text="Animation ID issues: {} unresolved, {} duplicate, {} malformed".format(
                unresolved, duplicates, malformed), icon='ERROR')
        elif validation:
            layout.label(text="Animation IDs: all resolved", icon='CHECKMARK')
        row = layout.row(align=True)
        row.operator(CPMPreviewAnimation.bl_idname, icon='PLAY')
        row.operator(CPMStopAnimationPreview.bl_idname, text="", icon='PAUSE')
        try:
            texture_sheets = json.loads(context.scene.get("cpm_texture_animation_previews", "[]"))
        except (TypeError, ValueError):
            texture_sheets = []
        if texture_sheets:
            layout.separator()
            layout.label(text="Animated texture sheets: {}".format(len(texture_sheets)))
            layout.operator(CPMToggleTextureAnimationPreview.bl_idname,
                            text=("Disable Texture Preview" if context.scene.cpm_texture_animation_preview else "Preview Animated Textures"),
                            icon='IMAGE_DATA')



class CPMToggleTextureAnimationPreview(Operator):
    """Enable or disable non-destructive CPM animated texture preview"""
    bl_idname = "minecraft.toggle_cpm_texture_animation_preview"
    bl_label = "Toggle Texture Animation Preview"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        enabled = not bool(context.scene.cpm_texture_animation_preview)
        import_cpmproject.set_cpm_texture_animation_preview(context.scene, enabled)
        self.report({'INFO'}, "Animated texture preview " + ("enabled" if enabled else "disabled"))
        return {'FINISHED'}

class ExportCPMProject(Operator, ExportHelper):
    """Export Minecraft .cpmproject file"""
    bl_idname = "minecraft.export_cpmproject"
    bl_label = "Export a Minecraft .cpmproject model"
    bl_options = {"REGISTER", "UNDO"}

    # ImportHelper mixin class uses this
    filename_ext = ".cpmproject"

    filter_glob: StringProperty(
        default="*.cpmproject",
        options={"HIDDEN"},
        maxlen=255,  # Max internal buffer length, longer would be clamped.
    )

    def execute(self, context):
        args = self.as_keywords()
        track_states = []
        transform_states = {
            obj.name: {
                'location': list(obj.location),
                'rotation_euler': list(obj.rotation_euler),
                'scale': list(obj.scale),
            }
            for obj in context.scene.objects if obj.get('cpm_import_id')
        }
        try:
            if not self.filepath or not str(self.filepath).strip():
                self.report({'ERROR'}, "Choose a destination file before exporting the CPM project")
                return {'CANCELLED'}
            for obj in context.scene.objects:
                if obj.animation_data is None:
                    continue
                for track in obj.animation_data.nla_tracks:
                    if any(strip.action and strip.action.get('cpm_animation_file')
                           for strip in track.strips):
                        track_states.append((track, bool(track.mute)))
                        track.mute = True
            _cpm_restore_animation_test_transforms(context.scene, clear=False)
            context.scene.frame_set(context.scene.frame_current)
            context.view_layer.update()
            texture_animation_tools.sync_to_scene(context.scene)
            try:
                result = export_cpmproject.load(context, **args)
            except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
                message = str(exc).strip().splitlines()[-1] if str(exc).strip() else exc.__class__.__name__
                self.report({'ERROR'}, "CPM export failed: " + message[:240])
                return {'CANCELLED'}
            if "FINISHED" in result:
                context.scene["cpmproject_last_filepath"] = os.path.abspath(self.filepath)
                context.scene["cpmproject_name"] = os.path.basename(self.filepath)
                context.scene["cpmproject_is_new"] = False
                project_lifecycle.record_recent_project(context, self.filepath)
            return result
        finally:
            for name, transform in transform_states.items():
                obj = context.scene.objects.get(name)
                if obj is None:
                    continue
                try:
                    obj.location = transform['location']
                    obj.rotation_euler = transform['rotation_euler']
                    obj.scale = transform['scale']
                except (ReferenceError, RuntimeError):
                    pass
            for track, muted in track_states:
                try:
                    track.mute = muted
                except (ReferenceError, RuntimeError):
                    pass
            try:
                context.scene.frame_set(context.scene.frame_current)
                context.view_layer.update()
            except (ReferenceError, RuntimeError):
                pass
            if "result" in locals() and "FINISHED" in result:
                project_lifecycle.mark_project_clean(context)

# add io to menu
def menu_func_import(self, context):
    self.layout.operator(ImportCPMProject.bl_idname, text="Minecraft (.cpmproject)")

def menu_func_export(self, context):
    self.layout.operator(ExportCPMProject.bl_idname, text="Minecraft (.cpmproject)")


_CPM_TEST_POSE_ITEMS = [('NONE', "None", "")]
_CPM_TEST_POSE_ITEMS += [(v, v.replace('_', ' ').title(), "") for v in _CPM_VANILLA_POSES]
_CPM_TEST_HAND_ITEMS = [('NONE', "None", "")] + [
    (v, v.replace('_', ' ').title(), "")
    for v in _CPM_VANILLA_POSES
    if (v.endswith('_LEFT') or v.endswith('_CH_LEFT')) and v not in {'PARROT_LEFT'}
]
_CPM_TEST_RIGHT_HAND_ITEMS = [('NONE', "None", "")] + [
    (v, v.replace('_', ' ').title(), "")
    for v in _CPM_VANILLA_POSES
    if (v.endswith('_RIGHT') or v.endswith('_CH_RIGHT')) and v not in {'PARROT_RIGHT'}
]
_CPM_TEST_EFFECT_ITEMS = [
    ('NONE', "None", ""), ('HURT', "Hurt", ""), ('ON_FIRE', "On Fire", ""),
    ('FREEZING', "Freezing", ""), ('INVISIBLE', "Invisible", ""),
    ('LIGHT', "Light", ""), ('ON_LADDER', "On Ladder", ""),
    ('CLIMBING_ON_LADDER', "Climbing", ""), ('SPEAKING', "Speaking", ""),
    ('HEALTH', "Health", ""), ('HUNGER', "Hunger", ""), ('AIR', "Air", ""),
    ('IN_MENU', "In Menu", ""), ('IN_GUI', "In GUI", ""),
    ('VOICE_MUTED', "Voice Muted", ""),
]


def _cpm_test_layer_key(path):
    stem = path.rsplit('/', 1)[-1].rsplit('.', 1)[0]
    slug = re.sub(r'[^a-zA-Z0-9_]+', '_', stem).strip('_')[:35]
    digest = hashlib.sha1(path.encode('utf-8')).hexdigest()[:8]
    return 'cpm_test_layer_' + slug + '_' + digest


class CPMRefreshAnimationTestControls(Operator):
    """Create Blender scene controls for all CPM custom animation layers."""
    bl_idname = "minecraft.refresh_cpm_animation_test_controls"
    bl_label = "Refresh CPM Layer Controls"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        try:
            mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
            layer_map = {}
            for path, text_name in mapping.items():
                if not path.startswith('animations/g_'):
                    continue
                text_block = bpy.data.texts.get(text_name)
                if text_block is None:
                    continue
                data = json.loads(text_block.as_string())
                family, visible = _cpm_animation_family(data)
                if family not in {'LAYER', 'VALUE_LAYER'}:
                    continue
                key = _cpm_test_layer_key(path)
                layer_map[path] = key
                if key not in scene:
                    default = float(data.get('layerDefault', 0.0) or 0.0)
                    scene[key] = (bool(default) if family == 'LAYER'
                                  else max(0.0, min(1.0, default)))
                try:
                    ui = scene.id_properties_ui(key)
                    if family == 'VALUE_LAYER':
                        max_value = max(1, int(data.get('maxValue', 100) or 100))
                        ui.update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0,
                                  step=1.0 / max_value, precision=3,
                                  description="CPM value layer: " + visible)
                    else:
                        ui.update(description="CPM toggle layer: " + visible)
                except (AttributeError, TypeError, ValueError):
                    pass
            scene['cpm_test_layer_map'] = json.dumps(layer_map, separators=(',', ':'))
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, "Could not refresh animation test controls: " + str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, "Refreshed {} custom animation layer control(s)".format(len(layer_map)))
        return {'FINISHED'}


class CPMApplyAnimationTestState(Operator):
    """Apply pose, gesture, held-item, effect, parrot and custom-layer test state."""
    bl_idname = "minecraft.apply_cpm_animation_test_state"
    bl_label = "Apply Test State"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        _cpm_capture_animation_test_transforms(scene)
        try:
            mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
            layer_map = json.loads(scene.get('cpm_test_layer_map', '{}'))
        except (TypeError, ValueError):
            self.report({'ERROR'}, "Animation test mappings are invalid")
            return {'CANCELLED'}
        active_paths = set()
        selected = str(getattr(scene, 'cpm_animation_selected', '') or '')
        selected_doc = None
        if selected in mapping:
            tb = bpy.data.texts.get(mapping[selected])
            if tb is not None:
                try:
                    selected_doc = json.loads(tb.as_string())
                    family, _visible = _cpm_animation_family(selected_doc)
                    if family not in {'LAYER', 'VALUE_LAYER'}:
                        active_paths.add(selected)
                except (TypeError, ValueError):
                    selected_doc = None

        pose = str(scene.cpm_test_pose)
        left_hand = str(scene.cpm_test_left_hand)
        right_hand = str(scene.cpm_test_right_hand)
        effect = str(scene.cpm_test_effect)
        for path, text_name in mapping.items():
            if not path.startswith('animations/'):
                continue
            filename = path.rsplit('/', 1)[-1]
            if filename.startswith('v_'):
                pose_name = _cpm_vanilla_pose_from_filename(filename) or ''
                if pose != 'NONE' and pose_name == pose:
                    active_paths.add(path)
                if left_hand != 'NONE' and pose_name == left_hand:
                    active_paths.add(path)
                if right_hand != 'NONE' and pose_name == right_hand:
                    active_paths.add(path)
                if effect != 'NONE' and pose_name == effect:
                    active_paths.add(path)
                if scene.cpm_test_parrot_left and pose_name == 'PARROT_LEFT':
                    active_paths.add(path)
                if scene.cpm_test_parrot_right and pose_name == 'PARROT_RIGHT':
                    active_paths.add(path)
            if path.startswith('animations/g_'):
                tb = bpy.data.texts.get(text_name)
                if tb is None:
                    continue
                try:
                    data = json.loads(tb.as_string())
                    family, visible = _cpm_animation_family(data)
                except (TypeError, ValueError):
                    continue
                if family in {'LAYER', 'VALUE_LAYER'}:
                    key = layer_map.get(path)
                    enabled = scene.get(key, bool(data.get('layerDefault', 0))) if key else bool(data.get('layerDefault', 0))
                    if family == 'LAYER' and bool(enabled):
                        active_paths.add(path)
                    elif family == 'VALUE_LAYER':
                        active_paths.add(path)

        for obj in scene.objects:
            if obj.animation_data is None:
                continue
            for track in obj.animation_data.nla_tracks:
                files = {strip.action.get('cpm_animation_file')
                         for strip in track.strips
                         if strip.action and strip.action.get('cpm_animation_file')}
                if files:
                    track.mute = not bool(files.intersection(active_paths))

        value_layer_progress = {}
        for path, key in layer_map.items():
            text_name = mapping.get(path, '')
            text_block = bpy.data.texts.get(text_name) if text_name else None
            if text_block is None:
                continue
            try:
                data = json.loads(text_block.as_string())
                family, _visible = _cpm_animation_family(data)
                if family == 'VALUE_LAYER':
                    value_layer_progress[path] = max(0.0, min(1.0, float(scene.get(
                        key, data.get('layerDefault', 0.0)))))
            except (TypeError, ValueError):
                continue
        for obj in scene.objects:
            if obj.animation_data is None:
                continue
            for track in obj.animation_data.nla_tracks:
                for strip in track.strips:
                    action = strip.action
                    path = action.get('cpm_animation_file') if action else None
                    if path not in value_layer_progress:
                        continue
                    text_name = mapping.get(path, '')
                    text_block = bpy.data.texts.get(text_name) if text_name else None
                    if text_block is None:
                        continue
                    data = json.loads(text_block.as_string())
                    frames = data.get('frames', [])
                    if not frames:
                        continue
                    fps = float(action.get('cpm_animation_fps', scene.render.fps))
                    duration = max(1.0, float(data.get('duration', 0) or 1))
                    end_frame = 1.0 + duration / 1000.0 * fps
                    dd = int(value_layer_progress[path] * 1000.0)
                    step = (dd % 1001) / 1001.0 * len(frames)
                    target = 1.0 + (end_frame - 1.0) * step / len(frames)
                    strip.use_animated_time = True
                    strip.use_animated_time_cyclic = False
                    strip.strip_time = target
        active_link_ids = set()
        for active_path in active_paths:
            filename = active_path.rsplit('/', 1)[-1]
            text_name = mapping.get(active_path, '')
            text_block = bpy.data.texts.get(text_name) if text_name else None
            if filename.startswith('v_'):
                pose_name = _cpm_vanilla_pose_from_filename(filename)
                if pose_name:
                    active_link_ids.add('p:' + pose_name.lower())
            elif filename.startswith('c_') and text_block is not None:
                try:
                    active_link_ids.add('c:' + str(json.loads(text_block.as_string()).get('name', '')))
                except (TypeError, ValueError):
                    pass
            elif filename.startswith('g_') and text_block is not None:
                try:
                    family, visible = _cpm_animation_family(json.loads(text_block.as_string()))
                    if family not in {'SETUP', 'FINISH'}:
                        active_link_ids.add('g:' + visible.split('#', 1)[0])
                except (TypeError, ValueError):
                    pass
        if selected_doc is not None:
            selected_family, selected_visible = _cpm_animation_family(selected_doc)
            if selected_family in {'SETUP', 'FINISH'}:
                target = selected_visible.split(':', 1)
                if len(target) == 2:
                    target_kind, target_id = target[0], target[1]
                    for candidate_path, candidate_name in mapping.items():
                        filename = candidate_path.rsplit('/', 1)[-1]
                        candidate_text = bpy.data.texts.get(candidate_name)
                        if candidate_text is None:
                            continue
                        try:
                            candidate_data = json.loads(candidate_text.as_string())
                            if target_kind == 'g' and filename.startswith('g_'):
                                candidate_family, candidate_visible = _cpm_animation_family(candidate_data)
                                if candidate_family not in {'SETUP', 'FINISH'} and candidate_visible.split('#', 1)[0] == target_id:
                                    active_paths.add(candidate_path)
                            elif target_kind == 'p' and filename.startswith('v_'):
                                if _cpm_vanilla_pose_from_filename(filename) == target_id.upper():
                                    active_paths.add(candidate_path)
                            elif target_kind == 'c' and filename.startswith('c_'):
                                if str(candidate_data.get('name', '')) == target_id:
                                    active_paths.add(candidate_path)
                        except (TypeError, ValueError):
                            continue
        for path, text_name in mapping.items():
            if not path.startswith('animations/g_'):
                continue
            text_block = bpy.data.texts.get(text_name)
            if text_block is None:
                continue
            try:
                family, visible = _cpm_animation_family(json.loads(text_block.as_string()))
                if family in {'SETUP', 'FINISH'} and visible in active_link_ids:
                    active_paths.add(path)
            except (TypeError, ValueError):
                continue
        scene['cpm_test_active_animations'] = json.dumps(sorted(active_paths), separators=(',', ':'))
        self.report({'INFO'}, "Applied CPM test state to {} animation file(s)".format(len(active_paths)))
        return {'FINISHED'}


classes = [
    ImportCPMProject,
    ExportCPMProject,
    RefreshCPMMaterialPreview,
    CPMProjectPanel,
    CPMPreviewAnimation,
    CPMStopAnimationPreview,
    CPMDuplicateElement,
    CPMAddCubeElement,
    CPMCommitBoxGeometry,
    CPMApplyScaleProperties,
    CPMCenterElementPivot,
    CPMRestoreElementUVs,
    CPMToggleElementVisibility,
    CPMToggleElementLock,
    CPMReparentElement,
    CPMRenameElement,
    CPMDeleteElement,
    CPMElementPropertiesPanel,
    CPMCreateAnimation,
    CPMLinkAnimationStage,
    CPMBakeExactInterpolation,
    CPMRefreshAnimationTestControls,
    CPMApplyAnimationTestState,
    CPMEditAnimationEncoding,
    CPMAddAnimationComponent,
    CPMDeleteAnimationComponent,
    CPMEditAnimationComponent,
    CPMCopyAnimationComponent,
    CPMPasteAnimationComponent,
    CPMMirrorAnimationComponent,
    CPMAnimationFrameAdd,
    CPMAnimationFrameDelete,
    CPMAnimationFrameCopy,
    CPMAnimationFramePaste,
    CPMAnimationFrameReverse,
    CPMAnimationFrameClear,
    CPMDuplicateAnimation,
    CPMEditAnimationMetadata,
    CPMAnimationPanel,
    CPMRenameAnimation,
    CPMDeleteAnimation,
    CPMToggleTextureAnimationPreview,
]

def _cpm_animation_frame_index_update(scene, context):
    try:
        path = getattr(scene, 'cpm_animation_selected', '')
        mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
        text_name = mapping.get(path, '')
        text_block = bpy.data.texts.get(text_name) if text_name else None
        if text_block is None:
            return
        animation = json.loads(text_block.as_string())
        frames = animation.get('frames', [])
        if not frames:
            return
        actions = [a for a in bpy.data.actions if a.get('cpm_animation_file') == path]
        if not actions:
            return
        fps = float(actions[0].get('cpm_animation_fps', scene.render.fps))
        duration = max(1.0, float(animation.get('duration', 0) or 1))
        end_frame = 1.0 + duration / 1000.0 * fps
        index = min(max(0, int(scene.cpm_animation_frame_index)), len(frames) - 1)
        target = 1.0 if len(frames) <= 1 else 1.0 + (end_frame - 1.0) * index / (len(frames) - 1)
        frame = int(math.floor(target))
        scene.frame_set(frame, subframe=target - frame)
    except (TypeError, ValueError, KeyError, AttributeError, RuntimeError):
        return


class CPMAnimationTestPanel(Panel):
    bl_label = "Animation Test"
    bl_idname = "VIEW3D_PT_cpmproject_animation_test"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_animation"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        layout.prop(scene, "cpm_animation_selected", text="Animation")
        box = layout.box()
        box.label(text="Pose and Gesture Context")
        box.prop(scene, "cpm_test_pose")
        row = box.row(align=True)
        row.prop(scene, "cpm_test_left_hand")
        row.prop(scene, "cpm_test_right_hand")
        box.prop(scene, "cpm_test_effect")
        row = box.row(align=True)
        row.prop(scene, "cpm_test_parrot_left")
        row.prop(scene, "cpm_test_parrot_right")

        layer_box = layout.box()
        layer_box.label(text="Custom Layers")
        try:
            layer_map = json.loads(scene.get('cpm_test_layer_map', '{}'))
        except (TypeError, ValueError):
            layer_map = {}
        if not layer_map:
            layer_box.operator(CPMRefreshAnimationTestControls.bl_idname, icon='FILE_REFRESH')
        else:
            mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
            for path, key in sorted(layer_map.items()):
                text_name = mapping.get(path, '')
                text_block = bpy.data.texts.get(text_name) if text_name else None
                if text_block is None:
                    continue
                try:
                    data = json.loads(text_block.as_string())
                    family, visible = _cpm_animation_family(data)
                except (TypeError, ValueError):
                    continue
                if family in {'LAYER', 'VALUE_LAYER'}:
                    layer_box.prop(scene, '["' + key + '"]', text=visible,
                                   slider=(family == 'VALUE_LAYER'))
            layer_box.operator(CPMRefreshAnimationTestControls.bl_idname, text="Refresh Layer List",
                               icon='FILE_REFRESH')
        layout.operator(CPMApplyAnimationTestState.bl_idname, icon='CHECKMARK')

        try:
            _path, _text, animation = _cpm_selected_animation_document(scene)
            count = len(animation.get('frames', []))
            if count:
                layout.separator()
                layout.label(text="Frame {} of {}".format(
                    min(max(0, int(scene.cpm_animation_frame_index)), count - 1) + 1, count))
                layout.prop(scene, "cpm_animation_frame_index", text="Progress", slider=True)
                row = layout.row(align=True)
                row.operator(CPMPreviewAnimation.bl_idname, text="Play", icon='PLAY')
                row.operator(CPMStopAnimationPreview.bl_idname, text="Stop", icon='PAUSE')
                layout.operator(CPMBakeExactInterpolation.bl_idname, icon='ACTION')
                try:
                    summary = json.loads(scene.get('cpm_animation_bake_summary', '{}'))
                except (TypeError, ValueError):
                    summary = {}
                if summary.get('file') == _path:
                    layout.label(text="CPM interpolation baked: {} Actions".format(
                        int(summary.get('actions', 0))), icon='CHECKMARK')
            else:
                layout.label(text="Selected animation has no frames", icon='INFO')
        except (TypeError, ValueError):
            layout.label(text="Select an editable CPM animation", icon='INFO')


classes.append(CPMAnimationTestPanel)

def register():
    import_cpmproject.ensure_cpm_texture_animation_handler()
    bpy.types.Scene.cpm_texture_animation_preview = BoolProperty(
        name="Preview CPM Animated Textures", default=False)
    bpy.types.Scene.cpm_animation_frame_index = IntProperty(name='Animation Frame', default=0, min=0, max=1000000, update=_cpm_animation_frame_index_update)
    bpy.types.Scene.cpm_animation_selected = EnumProperty(
        name="CPM Animation", description="Animation imported from the CPM project",
        items=_cpm_animation_items)
    bpy.types.Scene.cpm_test_pose = EnumProperty(name="Pose", items=_CPM_TEST_POSE_ITEMS, default='NONE')
    bpy.types.Scene.cpm_test_left_hand = EnumProperty(name="Left Hand", items=_CPM_TEST_HAND_ITEMS, default='NONE')
    bpy.types.Scene.cpm_test_right_hand = EnumProperty(name="Right Hand", items=_CPM_TEST_RIGHT_HAND_ITEMS, default='NONE')
    bpy.types.Scene.cpm_test_effect = EnumProperty(name="Effect", items=_CPM_TEST_EFFECT_ITEMS, default='NONE')
    bpy.types.Scene.cpm_test_parrot_left = BoolProperty(name="Left Parrot", default=False)
    bpy.types.Scene.cpm_test_parrot_right = BoolProperty(name="Right Parrot", default=False)
    # Register workspace parents before any child panels that target them.
    studio_workspace.register()
    rig_tools.register()
    for cls in classes:
        bpy.utils.register_class(cls)
    template_tools.register()
    tag_tools.register()
    project_settings.register()
    safety_profiles.register()
    keymap_tools.register()
    project_lifecycle.register()
    description_tools.register()
    texture_animation_tools.register()
    texture_sheet_tools.register()
    model_tree.register()
    diagnostics.register()
    element_tools.register()
    texture_bake.register()
    symmetry_tools.register()

    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)

def unregister():
    rig_tools.unregister()
    symmetry_tools.unregister()
    texture_bake.unregister()
    element_tools.unregister()
    diagnostics.unregister()
    model_tree.unregister()
    texture_sheet_tools.unregister()
    texture_animation_tools.unregister()
    description_tools.unregister()
    project_lifecycle.unregister()
    keymap_tools.unregister()
    safety_profiles.unregister()
    project_settings.unregister()
    tag_tools.unregister()
    template_tools.unregister()
    try:
        import_cpmproject.set_cpm_texture_animation_preview(bpy.context.scene, False)
    except (AttributeError, TypeError, ValueError):
        pass
    import_cpmproject.remove_cpm_texture_animation_handler()
    import_cpmproject.remove_cpm_visibility_copy_handler()
    if hasattr(bpy.types.Scene, "cpm_animation_frame_index"):
        del bpy.types.Scene.cpm_animation_frame_index
    if hasattr(bpy.types.Scene, "cpm_animation_selected"):
        del bpy.types.Scene.cpm_animation_selected
    for prop_name in (
        "cpm_test_pose", "cpm_test_left_hand", "cpm_test_right_hand",
        "cpm_test_effect", "cpm_test_parrot_left", "cpm_test_parrot_right",
    ):
        if hasattr(bpy.types.Scene, prop_name):
            delattr(bpy.types.Scene, prop_name)
    if hasattr(bpy.types.Scene, "cpm_texture_animation_preview"):
        del bpy.types.Scene.cpm_texture_animation_preview
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)

    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    # Remove workspace parents only after all child panels have been unregistered.
    studio_workspace.unregister()

if __name__ == "__main__":
    register()