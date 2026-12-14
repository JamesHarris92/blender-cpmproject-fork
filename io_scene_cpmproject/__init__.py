# ExportHelper is a helper class, defines filename and
# invoke() function which calls the file selector.
import bpy
import json
import math
import re
from bpy_extras.io_utils import ImportHelper, ExportHelper
from bpy.props import StringProperty, BoolProperty, EnumProperty, IntProperty, FloatProperty
from bpy.types import Operator, Panel

from . import import_cpmproject
from . import export_cpmproject

import importlib
importlib.reload(import_cpmproject)
importlib.reload(export_cpmproject)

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

    def execute(self, context):
        args = self.as_keywords()
        try:
            return import_cpmproject.load(context, **args)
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
                        track.mute = not is_selected
                        if is_selected:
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
                    muted += 1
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
    bl_category = "CPM"
    bl_parent_id = "VIEW3D_PT_cpmproject_tools"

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
        box.operator(CPMRestoreElementUVs.bl_idname, icon='UV')
        box.operator(CPMCenterElementPivot.bl_idname, icon='PIVOT_CURSOR')
        box.operator(CPMApplyScaleProperties.bl_idname, icon='FULLSCREEN_ENTER')
        for key, label in (
            ('cpm_mesh_scale', 'Mesh Scale'),
            ('cpm_rscale', 'Render Scale'),
            ('cpm_texture', 'Use Texture'),
            ('cpm_texture_size', 'Texture Size'),
            ('cpm_color', 'Color'),
            ('cpm_glow', 'Glow'),
            ('cpm_recolor', 'Recolor'),
            ('cpm_hidden', 'Hidden'),
            ('cpm_single_tex', 'Single Texture'),
            ('cpm_extrude', 'Extrude'),
        ):
            _draw_cpm_idprop(box, obj, key, label)

        box = layout.box()
        box.label(text="Advanced CPM Data")
        _draw_cpm_idprop(box, obj, 'cpm_item_renderer', 'Item Renderer')
        _draw_cpm_idprop(box, obj, 'cpm_face_uv', 'Per-Face UV JSON')
        _draw_cpm_idprop(box, obj, 'cpm_copy_transform', 'Copy Transform JSON')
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
                    and 'cpm_rscale' in obj and not len(obj.children))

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
    'GESTURE': '', 'LAYER': '$layer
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
    frame_count: IntProperty(name="Initial Frames", default=1, min=1, max=1000)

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
            'additive': False,
            'interpolator': 'poly_loop',
            'layerDefault': 0,
            'order': 0,
            'isProperty': False,
            'group': '',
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
                    self.name = str(data.get('name', 'Animation')) + " Copy"
            except (TypeError, ValueError):
                pass
        return context.window_manager.invoke_props_dialog(self)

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
        family, _visible_name = _cpm_animation_family(source_data)
        new_data['name'] = (name if filename_prefix.startswith(('v_', 'c_'))
                            else _cpm_encode_animation_name(name, family))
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
                duplicate['cpm_meta_name'] = name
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
    layer_default: IntProperty(name="Layer Default", default=0, min=-1000, max=1000)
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
        if not path.startswith('g_'):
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
        self.layer_default = int(data.get('layerDefault', 0) or 0)
        self.order = int(data.get('order', 0) or 0)
        self.is_property = bool(data.get('isProperty', False))
        self.command = bool(data.get('command', False))
        self.layer_controlled = bool(data.get('layerControlled', True))
        self.max_value = int(data.get('maxValue', 100) or 0)
        self.interpolate_val = bool(data.get('interpolateVal', True))
        self.must_finish = bool(data.get('mustFinish', False))
        self.hidden = bool(data.get('hidden', False))
        return context.window_manager.invoke_props_dialog(self, width=420)

    def execute(self, context):
        try:
            path, text_block, data = self._read_document(context.scene)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if not self.name.strip() or self.duration <= 0:
            self.report({'ERROR'}, "Animation name, duration, and interpolator are required")
            return {'CANCELLED'}

        old_duration = max(1.0, float(data.get('duration', self.duration) or self.duration))
        duration_ratio = float(self.duration) / old_duration
        duration_changed = abs(duration_ratio - 1.0) > 1e-8
        values = {
            'name': (_cpm_encode_animation_name(self.name, self.family)
                     if path.startswith('g_') else self.name.strip()),
            'duration': int(self.duration),
            'priority': int(self.priority),
            'loop': bool(self.loop),
            'additive': bool(self.additive),
            'interpolator': self.interpolator.lower(),
            'group': self.group.strip(),
            'layerDefault': int(self.layer_default),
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
        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))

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

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            frames = data['frames']
            index = min(max(0, int(context.scene.cpm_animation_frame_index) + 1), len(frames))
            frame = json.loads(json.dumps(frames[index - 1])) if index and frames else {'components': []}
            frames.insert(index, frame)
            _cpm_write_animation_document(text_block, data)
            context.scene.cpm_animation_frame_index = index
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
            context.scene.cpm_animation_frame_index = min(index, len(frames) - 1)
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
            frames[index] = json.loads(json.dumps(clipboard))
            _cpm_write_animation_document(text_block, data)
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
            rot['y'] = (360.0 - float(rot.get('y', 0.0))) % 360.0
            rot['z'] = (360.0 - float(rot.get('z', 0.0))) % 360.0
            _cpm_write_animation_document(text_block, data)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class CPMAnimationPanel(Panel):
    bl_label = "Animation"
    bl_idname = "VIEW3D_PT_cpmproject_animation"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "CPM"
    bl_parent_id = "VIEW3D_PT_cpmproject_tools"

    def draw(self, context):
        layout = self.layout
        layout.prop(context.scene, "cpm_animation_selected", text="Animation")
        layout.operator(CPMCreateAnimation.bl_idname, icon='ADD')
        layout.operator(CPMDuplicateAnimation.bl_idname, icon='DUPLICATE')
        layout.operator(CPMEditAnimationMetadata.bl_idname, icon='PREFERENCES')
        try:
            _path, _text_block, animation_doc = _cpm_selected_animation_document(context.scene)
            frame_count = len(animation_doc['frames'])
        except (TypeError, ValueError):
            frame_count = 0
        if frame_count:
            layout.separator()
            layout.label(text="Selected Element / Current Frame")
            layout.operator(CPMEditAnimationComponent.bl_idname, icon='PREFERENCES')
            row = layout.row(align=True)
            row.operator(CPMCopyAnimationComponent.bl_idname, text="Copy Data", icon='COPYDOWN')
            row.operator(CPMPasteAnimationComponent.bl_idname, text="Paste", icon='PASTEDOWN')
            row = layout.row(align=True)
            paste_all = row.operator(CPMPasteAnimationComponent.bl_idname, text="Paste to All")
            paste_all.all_frames = True
            row.operator(CPMMirrorAnimationComponent.bl_idname, text="Mirror", icon='MOD_MIRROR')
            row = layout.row(align=True)
            row.prop(context.scene, "cpm_animation_frame_index", text="Frame")
            row.label(text="/ {}".format(frame_count))
            row = layout.row(align=True)
            row.operator(CPMAnimationFrameAdd.bl_idname, text="", icon='ADD')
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
        return export_cpmproject.load(context, **args)

# add io to menu
def menu_func_import(self, context):
    self.layout.operator(ImportCPMProject.bl_idname, text="Minecraft (.cpmproject)")

def menu_func_export(self, context):
    self.layout.operator(ExportCPMProject.bl_idname, text="Minecraft (.cpmproject)")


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
    CPMToggleTextureAnimationPreview,
]

def register():
    import_cpmproject.ensure_cpm_texture_animation_handler()
    bpy.types.Scene.cpm_texture_animation_preview = BoolProperty(
        name="Preview CPM Animated Textures", default=False)
    bpy.types.Scene.cpm_animation_frame_index = IntProperty(name='Animation Frame', default=0, min=0, max=999)
    bpy.types.Scene.cpm_animation_selected = EnumProperty(
        name="CPM Animation", description="Animation imported from the CPM project",
        items=_cpm_animation_items)
    for cls in classes:
        bpy.utils.register_class(cls)

    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)

def unregister():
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
    if hasattr(bpy.types.Scene, "cpm_texture_animation_preview"):
        del bpy.types.Scene.cpm_texture_animation_preview
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)

    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register(), 'VALUE_LAYER': '$value
    """Create a new editable CPM animation document."""
    bl_idname = "minecraft.create_cpm_animation"
    bl_label = "Create CPM Animation"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name="Animation Name", default="New Animation", maxlen=128)
    duration: IntProperty(name="Duration (ms)", default=1000, min=1, max=600000)
    frame_count: IntProperty(name="Initial Frames", default=1, min=1, max=1000)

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

        slug = re.sub(r'[^a-z0-9_-]+', '_', name.lower()).strip('_') or 'animation'
        base_slug = slug
        suffix = 2
        while 'animations/' + slug + '.json' in mapping or bpy.data.texts.get('CPM_Animation_' + slug):
            slug = base_slug + '_' + str(suffix)
            suffix += 1
        path = 'animations/' + slug + '.json'
        text_name = ('CPM_Animation_' + slug)[:63]
        document = {
            'name': name,
            'duration': int(self.duration),
            'priority': 0,
            'loop': False,
            'additive': False,
            'interpolator': 'linear_single',
            'layerDefault': 0,
            'order': 0,
            'isProperty': False,
            'group': '',
            'command': False,
            'layerControlled': False,
            'maxValue': 100,
            'interpolateVal': False,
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
                    self.name = str(data.get('name', 'Animation')) + " Copy"
            except (TypeError, ValueError):
                pass
        return context.window_manager.invoke_props_dialog(self)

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

        slug = re.sub(r'[^a-z0-9_-]+', '_', name.lower()).strip('_') or 'animation'
        base_slug = slug
        suffix = 2
        while 'animations/' + slug + '.json' in mapping or bpy.data.texts.get('CPM_Animation_' + slug):
            slug = base_slug + '_' + str(suffix)
            suffix += 1
        new_path = 'animations/' + slug + '.json'
        new_text_name = ('CPM_Animation_' + slug)[:63]

        new_data = json.loads(json.dumps(source_data))
        new_data['name'] = name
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
                duplicate['cpm_meta_name'] = name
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
    interpolator: StringProperty(name="Interpolator", default="linear_single", maxlen=64)
    group: StringProperty(name="Group", default="", maxlen=128)
    layer_default: IntProperty(name="Layer Default", default=0, min=-1000, max=1000)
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
        self.name = str(data.get('name', 'Animation'))
        self.duration = max(1, int(data.get('duration', 1000) or 1000))
        self.priority = int(data.get('priority', 0) or 0)
        self.loop = bool(data.get('loop', False))
        self.additive = bool(data.get('additive', False))
        self.interpolator = str(data.get('interpolator', 'linear_single'))
        self.group = str(data.get('group', '') or '')
        self.layer_default = int(data.get('layerDefault', 0) or 0)
        self.order = int(data.get('order', 0) or 0)
        self.is_property = bool(data.get('isProperty', False))
        self.command = bool(data.get('command', False))
        self.layer_controlled = bool(data.get('layerControlled', False))
        self.max_value = int(data.get('maxValue', 100) or 0)
        self.interpolate_val = bool(data.get('interpolateVal', False))
        self.must_finish = bool(data.get('mustFinish', False))
        self.hidden = bool(data.get('hidden', False))
        return context.window_manager.invoke_props_dialog(self, width=420)

    def execute(self, context):
        try:
            path, text_block, data = self._read_document(context.scene)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if not self.name.strip() or self.duration <= 0 or not self.interpolator.strip():
            self.report({'ERROR'}, "Animation name, duration, and interpolator are required")
            return {'CANCELLED'}

        old_duration = max(1.0, float(data.get('duration', self.duration) or self.duration))
        duration_ratio = float(self.duration) / old_duration
        duration_changed = abs(duration_ratio - 1.0) > 1e-8
        values = {
            'name': self.name.strip(),
            'duration': int(self.duration),
            'priority': int(self.priority),
            'loop': bool(self.loop),
            'additive': bool(self.additive),
            'interpolator': self.interpolator.strip(),
            'group': self.group.strip(),
            'layerDefault': int(self.layer_default),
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
        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))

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

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            frames = data['frames']
            index = min(max(0, int(context.scene.cpm_animation_frame_index) + 1), len(frames))
            frame = json.loads(json.dumps(frames[index - 1])) if index and frames else {'components': []}
            frames.insert(index, frame)
            _cpm_write_animation_document(text_block, data)
            context.scene.cpm_animation_frame_index = index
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
            context.scene.cpm_animation_frame_index = min(index, len(frames) - 1)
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
            frames[index] = json.loads(json.dumps(clipboard))
            _cpm_write_animation_document(text_block, data)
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
        value = int(str(raw), 0)
    except (TypeError, ValueError):
        try:
            value = int(str(raw), 10)
        except (TypeError, ValueError):
            value = 0
    return "{:06X}".format(value & 0xFFFFFF)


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
            component['color'] = str(color_value)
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
            rot['y'] = (360.0 - float(rot.get('y', 0.0))) % 360.0
            rot['z'] = (360.0 - float(rot.get('z', 0.0))) % 360.0
            _cpm_write_animation_document(text_block, data)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class CPMAnimationPanel(Panel):
    bl_label = "Animation"
    bl_idname = "VIEW3D_PT_cpmproject_animation"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "CPM"
    bl_parent_id = "VIEW3D_PT_cpmproject_tools"

    def draw(self, context):
        layout = self.layout
        layout.prop(context.scene, "cpm_animation_selected", text="Animation")
        layout.operator(CPMCreateAnimation.bl_idname, icon='ADD')
        layout.operator(CPMDuplicateAnimation.bl_idname, icon='DUPLICATE')
        layout.operator(CPMEditAnimationMetadata.bl_idname, icon='PREFERENCES')
        try:
            _path, _text_block, animation_doc = _cpm_selected_animation_document(context.scene)
            frame_count = len(animation_doc['frames'])
        except (TypeError, ValueError):
            frame_count = 0
        if frame_count:
            layout.separator()
            layout.label(text="Selected Element / Current Frame")
            layout.operator(CPMEditAnimationComponent.bl_idname, icon='PREFERENCES')
            row = layout.row(align=True)
            row.operator(CPMCopyAnimationComponent.bl_idname, text="Copy Data", icon='COPYDOWN')
            row.operator(CPMPasteAnimationComponent.bl_idname, text="Paste", icon='PASTEDOWN')
            row = layout.row(align=True)
            paste_all = row.operator(CPMPasteAnimationComponent.bl_idname, text="Paste to All")
            paste_all.all_frames = True
            row.operator(CPMMirrorAnimationComponent.bl_idname, text="Mirror", icon='MOD_MIRROR')
            row = layout.row(align=True)
            row.prop(context.scene, "cpm_animation_frame_index", text="Frame")
            row.label(text="/ {}".format(frame_count))
            row = layout.row(align=True)
            row.operator(CPMAnimationFrameAdd.bl_idname, text="", icon='ADD')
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
        return export_cpmproject.load(context, **args)

# add io to menu
def menu_func_import(self, context):
    self.layout.operator(ImportCPMProject.bl_idname, text="Minecraft (.cpmproject)")

def menu_func_export(self, context):
    self.layout.operator(ExportCPMProject.bl_idname, text="Minecraft (.cpmproject)")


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
    CPMToggleTextureAnimationPreview,
]

def register():
    import_cpmproject.ensure_cpm_texture_animation_handler()
    bpy.types.Scene.cpm_texture_animation_preview = BoolProperty(
        name="Preview CPM Animated Textures", default=False)
    bpy.types.Scene.cpm_animation_frame_index = IntProperty(name='Animation Frame', default=0, min=0, max=999)
    bpy.types.Scene.cpm_animation_selected = EnumProperty(
        name="CPM Animation", description="Animation imported from the CPM project",
        items=_cpm_animation_items)
    for cls in classes:
        bpy.utils.register_class(cls)

    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)

def unregister():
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
    if hasattr(bpy.types.Scene, "cpm_texture_animation_preview"):
        del bpy.types.Scene.cpm_texture_animation_preview
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)

    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register(),
    'SETUP': '$pre
    """Create a new editable CPM animation document."""
    bl_idname = "minecraft.create_cpm_animation"
    bl_label = "Create CPM Animation"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name="Animation Name", default="New Animation", maxlen=128)
    duration: IntProperty(name="Duration (ms)", default=1000, min=1, max=600000)
    frame_count: IntProperty(name="Initial Frames", default=1, min=1, max=1000)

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

        slug = re.sub(r'[^a-z0-9_-]+', '_', name.lower()).strip('_') or 'animation'
        base_slug = slug
        suffix = 2
        while 'animations/' + slug + '.json' in mapping or bpy.data.texts.get('CPM_Animation_' + slug):
            slug = base_slug + '_' + str(suffix)
            suffix += 1
        path = 'animations/' + slug + '.json'
        text_name = ('CPM_Animation_' + slug)[:63]
        document = {
            'name': name,
            'duration': int(self.duration),
            'priority': 0,
            'loop': False,
            'additive': False,
            'interpolator': 'linear_single',
            'layerDefault': 0,
            'order': 0,
            'isProperty': False,
            'group': '',
            'command': False,
            'layerControlled': False,
            'maxValue': 100,
            'interpolateVal': False,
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
                    self.name = str(data.get('name', 'Animation')) + " Copy"
            except (TypeError, ValueError):
                pass
        return context.window_manager.invoke_props_dialog(self)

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

        slug = re.sub(r'[^a-z0-9_-]+', '_', name.lower()).strip('_') or 'animation'
        base_slug = slug
        suffix = 2
        while 'animations/' + slug + '.json' in mapping or bpy.data.texts.get('CPM_Animation_' + slug):
            slug = base_slug + '_' + str(suffix)
            suffix += 1
        new_path = 'animations/' + slug + '.json'
        new_text_name = ('CPM_Animation_' + slug)[:63]

        new_data = json.loads(json.dumps(source_data))
        new_data['name'] = name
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
                duplicate['cpm_meta_name'] = name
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
    interpolator: StringProperty(name="Interpolator", default="linear_single", maxlen=64)
    group: StringProperty(name="Group", default="", maxlen=128)
    layer_default: IntProperty(name="Layer Default", default=0, min=-1000, max=1000)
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
        self.name = str(data.get('name', 'Animation'))
        self.duration = max(1, int(data.get('duration', 1000) or 1000))
        self.priority = int(data.get('priority', 0) or 0)
        self.loop = bool(data.get('loop', False))
        self.additive = bool(data.get('additive', False))
        self.interpolator = str(data.get('interpolator', 'linear_single'))
        self.group = str(data.get('group', '') or '')
        self.layer_default = int(data.get('layerDefault', 0) or 0)
        self.order = int(data.get('order', 0) or 0)
        self.is_property = bool(data.get('isProperty', False))
        self.command = bool(data.get('command', False))
        self.layer_controlled = bool(data.get('layerControlled', False))
        self.max_value = int(data.get('maxValue', 100) or 0)
        self.interpolate_val = bool(data.get('interpolateVal', False))
        self.must_finish = bool(data.get('mustFinish', False))
        self.hidden = bool(data.get('hidden', False))
        return context.window_manager.invoke_props_dialog(self, width=420)

    def execute(self, context):
        try:
            path, text_block, data = self._read_document(context.scene)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if not self.name.strip() or self.duration <= 0 or not self.interpolator.strip():
            self.report({'ERROR'}, "Animation name, duration, and interpolator are required")
            return {'CANCELLED'}

        old_duration = max(1.0, float(data.get('duration', self.duration) or self.duration))
        duration_ratio = float(self.duration) / old_duration
        duration_changed = abs(duration_ratio - 1.0) > 1e-8
        values = {
            'name': self.name.strip(),
            'duration': int(self.duration),
            'priority': int(self.priority),
            'loop': bool(self.loop),
            'additive': bool(self.additive),
            'interpolator': self.interpolator.strip(),
            'group': self.group.strip(),
            'layerDefault': int(self.layer_default),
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
        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))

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

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            frames = data['frames']
            index = min(max(0, int(context.scene.cpm_animation_frame_index) + 1), len(frames))
            frame = json.loads(json.dumps(frames[index - 1])) if index and frames else {'components': []}
            frames.insert(index, frame)
            _cpm_write_animation_document(text_block, data)
            context.scene.cpm_animation_frame_index = index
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
            context.scene.cpm_animation_frame_index = min(index, len(frames) - 1)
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
            frames[index] = json.loads(json.dumps(clipboard))
            _cpm_write_animation_document(text_block, data)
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
        value = int(str(raw), 0)
    except (TypeError, ValueError):
        try:
            value = int(str(raw), 10)
        except (TypeError, ValueError):
            value = 0
    return "{:06X}".format(value & 0xFFFFFF)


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
            component['color'] = str(color_value)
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
            rot['y'] = (360.0 - float(rot.get('y', 0.0))) % 360.0
            rot['z'] = (360.0 - float(rot.get('z', 0.0))) % 360.0
            _cpm_write_animation_document(text_block, data)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class CPMAnimationPanel(Panel):
    bl_label = "Animation"
    bl_idname = "VIEW3D_PT_cpmproject_animation"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "CPM"
    bl_parent_id = "VIEW3D_PT_cpmproject_tools"

    def draw(self, context):
        layout = self.layout
        layout.prop(context.scene, "cpm_animation_selected", text="Animation")
        layout.operator(CPMCreateAnimation.bl_idname, icon='ADD')
        layout.operator(CPMDuplicateAnimation.bl_idname, icon='DUPLICATE')
        layout.operator(CPMEditAnimationMetadata.bl_idname, icon='PREFERENCES')
        try:
            _path, _text_block, animation_doc = _cpm_selected_animation_document(context.scene)
            frame_count = len(animation_doc['frames'])
        except (TypeError, ValueError):
            frame_count = 0
        if frame_count:
            layout.separator()
            layout.label(text="Selected Element / Current Frame")
            layout.operator(CPMEditAnimationComponent.bl_idname, icon='PREFERENCES')
            row = layout.row(align=True)
            row.operator(CPMCopyAnimationComponent.bl_idname, text="Copy Data", icon='COPYDOWN')
            row.operator(CPMPasteAnimationComponent.bl_idname, text="Paste", icon='PASTEDOWN')
            row = layout.row(align=True)
            paste_all = row.operator(CPMPasteAnimationComponent.bl_idname, text="Paste to All")
            paste_all.all_frames = True
            row.operator(CPMMirrorAnimationComponent.bl_idname, text="Mirror", icon='MOD_MIRROR')
            row = layout.row(align=True)
            row.prop(context.scene, "cpm_animation_frame_index", text="Frame")
            row.label(text="/ {}".format(frame_count))
            row = layout.row(align=True)
            row.operator(CPMAnimationFrameAdd.bl_idname, text="", icon='ADD')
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
        return export_cpmproject.load(context, **args)

# add io to menu
def menu_func_import(self, context):
    self.layout.operator(ImportCPMProject.bl_idname, text="Minecraft (.cpmproject)")

def menu_func_export(self, context):
    self.layout.operator(ExportCPMProject.bl_idname, text="Minecraft (.cpmproject)")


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
    CPMToggleTextureAnimationPreview,
]

def register():
    import_cpmproject.ensure_cpm_texture_animation_handler()
    bpy.types.Scene.cpm_texture_animation_preview = BoolProperty(
        name="Preview CPM Animated Textures", default=False)
    bpy.types.Scene.cpm_animation_frame_index = IntProperty(name='Animation Frame', default=0, min=0, max=999)
    bpy.types.Scene.cpm_animation_selected = EnumProperty(
        name="CPM Animation", description="Animation imported from the CPM project",
        items=_cpm_animation_items)
    for cls in classes:
        bpy.utils.register_class(cls)

    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)

def unregister():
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
    if hasattr(bpy.types.Scene, "cpm_texture_animation_preview"):
        del bpy.types.Scene.cpm_texture_animation_preview
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)

    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register(), 'FINISH': '$post
    """Create a new editable CPM animation document."""
    bl_idname = "minecraft.create_cpm_animation"
    bl_label = "Create CPM Animation"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name="Animation Name", default="New Animation", maxlen=128)
    duration: IntProperty(name="Duration (ms)", default=1000, min=1, max=600000)
    frame_count: IntProperty(name="Initial Frames", default=1, min=1, max=1000)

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

        slug = re.sub(r'[^a-z0-9_-]+', '_', name.lower()).strip('_') or 'animation'
        base_slug = slug
        suffix = 2
        while 'animations/' + slug + '.json' in mapping or bpy.data.texts.get('CPM_Animation_' + slug):
            slug = base_slug + '_' + str(suffix)
            suffix += 1
        path = 'animations/' + slug + '.json'
        text_name = ('CPM_Animation_' + slug)[:63]
        document = {
            'name': name,
            'duration': int(self.duration),
            'priority': 0,
            'loop': False,
            'additive': False,
            'interpolator': 'linear_single',
            'layerDefault': 0,
            'order': 0,
            'isProperty': False,
            'group': '',
            'command': False,
            'layerControlled': False,
            'maxValue': 100,
            'interpolateVal': False,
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
                    self.name = str(data.get('name', 'Animation')) + " Copy"
            except (TypeError, ValueError):
                pass
        return context.window_manager.invoke_props_dialog(self)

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

        slug = re.sub(r'[^a-z0-9_-]+', '_', name.lower()).strip('_') or 'animation'
        base_slug = slug
        suffix = 2
        while 'animations/' + slug + '.json' in mapping or bpy.data.texts.get('CPM_Animation_' + slug):
            slug = base_slug + '_' + str(suffix)
            suffix += 1
        new_path = 'animations/' + slug + '.json'
        new_text_name = ('CPM_Animation_' + slug)[:63]

        new_data = json.loads(json.dumps(source_data))
        new_data['name'] = name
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
                duplicate['cpm_meta_name'] = name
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
    interpolator: StringProperty(name="Interpolator", default="linear_single", maxlen=64)
    group: StringProperty(name="Group", default="", maxlen=128)
    layer_default: IntProperty(name="Layer Default", default=0, min=-1000, max=1000)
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
        self.name = str(data.get('name', 'Animation'))
        self.duration = max(1, int(data.get('duration', 1000) or 1000))
        self.priority = int(data.get('priority', 0) or 0)
        self.loop = bool(data.get('loop', False))
        self.additive = bool(data.get('additive', False))
        self.interpolator = str(data.get('interpolator', 'linear_single'))
        self.group = str(data.get('group', '') or '')
        self.layer_default = int(data.get('layerDefault', 0) or 0)
        self.order = int(data.get('order', 0) or 0)
        self.is_property = bool(data.get('isProperty', False))
        self.command = bool(data.get('command', False))
        self.layer_controlled = bool(data.get('layerControlled', False))
        self.max_value = int(data.get('maxValue', 100) or 0)
        self.interpolate_val = bool(data.get('interpolateVal', False))
        self.must_finish = bool(data.get('mustFinish', False))
        self.hidden = bool(data.get('hidden', False))
        return context.window_manager.invoke_props_dialog(self, width=420)

    def execute(self, context):
        try:
            path, text_block, data = self._read_document(context.scene)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if not self.name.strip() or self.duration <= 0 or not self.interpolator.strip():
            self.report({'ERROR'}, "Animation name, duration, and interpolator are required")
            return {'CANCELLED'}

        old_duration = max(1.0, float(data.get('duration', self.duration) or self.duration))
        duration_ratio = float(self.duration) / old_duration
        duration_changed = abs(duration_ratio - 1.0) > 1e-8
        values = {
            'name': self.name.strip(),
            'duration': int(self.duration),
            'priority': int(self.priority),
            'loop': bool(self.loop),
            'additive': bool(self.additive),
            'interpolator': self.interpolator.strip(),
            'group': self.group.strip(),
            'layerDefault': int(self.layer_default),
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
        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))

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

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            frames = data['frames']
            index = min(max(0, int(context.scene.cpm_animation_frame_index) + 1), len(frames))
            frame = json.loads(json.dumps(frames[index - 1])) if index and frames else {'components': []}
            frames.insert(index, frame)
            _cpm_write_animation_document(text_block, data)
            context.scene.cpm_animation_frame_index = index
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
            context.scene.cpm_animation_frame_index = min(index, len(frames) - 1)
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
            frames[index] = json.loads(json.dumps(clipboard))
            _cpm_write_animation_document(text_block, data)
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
        value = int(str(raw), 0)
    except (TypeError, ValueError):
        try:
            value = int(str(raw), 10)
        except (TypeError, ValueError):
            value = 0
    return "{:06X}".format(value & 0xFFFFFF)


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
            component['color'] = str(color_value)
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
            rot['y'] = (360.0 - float(rot.get('y', 0.0))) % 360.0
            rot['z'] = (360.0 - float(rot.get('z', 0.0))) % 360.0
            _cpm_write_animation_document(text_block, data)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class CPMAnimationPanel(Panel):
    bl_label = "Animation"
    bl_idname = "VIEW3D_PT_cpmproject_animation"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "CPM"
    bl_parent_id = "VIEW3D_PT_cpmproject_tools"

    def draw(self, context):
        layout = self.layout
        layout.prop(context.scene, "cpm_animation_selected", text="Animation")
        layout.operator(CPMCreateAnimation.bl_idname, icon='ADD')
        layout.operator(CPMDuplicateAnimation.bl_idname, icon='DUPLICATE')
        layout.operator(CPMEditAnimationMetadata.bl_idname, icon='PREFERENCES')
        try:
            _path, _text_block, animation_doc = _cpm_selected_animation_document(context.scene)
            frame_count = len(animation_doc['frames'])
        except (TypeError, ValueError):
            frame_count = 0
        if frame_count:
            layout.separator()
            layout.label(text="Selected Element / Current Frame")
            layout.operator(CPMEditAnimationComponent.bl_idname, icon='PREFERENCES')
            row = layout.row(align=True)
            row.operator(CPMCopyAnimationComponent.bl_idname, text="Copy Data", icon='COPYDOWN')
            row.operator(CPMPasteAnimationComponent.bl_idname, text="Paste", icon='PASTEDOWN')
            row = layout.row(align=True)
            paste_all = row.operator(CPMPasteAnimationComponent.bl_idname, text="Paste to All")
            paste_all.all_frames = True
            row.operator(CPMMirrorAnimationComponent.bl_idname, text="Mirror", icon='MOD_MIRROR')
            row = layout.row(align=True)
            row.prop(context.scene, "cpm_animation_frame_index", text="Frame")
            row.label(text="/ {}".format(frame_count))
            row = layout.row(align=True)
            row.operator(CPMAnimationFrameAdd.bl_idname, text="", icon='ADD')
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
        return export_cpmproject.load(context, **args)

# add io to menu
def menu_func_import(self, context):
    self.layout.operator(ImportCPMProject.bl_idname, text="Minecraft (.cpmproject)")

def menu_func_export(self, context):
    self.layout.operator(ExportCPMProject.bl_idname, text="Minecraft (.cpmproject)")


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
    CPMToggleTextureAnimationPreview,
]

def register():
    import_cpmproject.ensure_cpm_texture_animation_handler()
    bpy.types.Scene.cpm_texture_animation_preview = BoolProperty(
        name="Preview CPM Animated Textures", default=False)
    bpy.types.Scene.cpm_animation_frame_index = IntProperty(name='Animation Frame', default=0, min=0, max=999)
    bpy.types.Scene.cpm_animation_selected = EnumProperty(
        name="CPM Animation", description="Animation imported from the CPM project",
        items=_cpm_animation_items)
    for cls in classes:
        bpy.utils.register_class(cls)

    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)

def unregister():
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
    if hasattr(bpy.types.Scene, "cpm_texture_animation_preview"):
        del bpy.types.Scene.cpm_texture_animation_preview
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)

    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register(),
}
_CPM_VANILLA_POSES = (
    'STANDING', 'WALKING', 'RUNNING', 'SNEAKING', 'SWIMMING', 'FALLING',
    'SLEEPING', 'RIDING', 'FLYING', 'DYING', 'CREATIVE_FLYING', 'JUMPING',
    'SNEAK_WALK', 'PUNCH_LEFT', 'PUNCH_RIGHT', 'BOW_LEFT', 'BOW_RIGHT',
    'CROSSBOW_LEFT', 'CROSSBOW_RIGHT', 'TRIDENT_LEFT', 'TRIDENT_RIGHT',
    'HOLDING_LEFT', 'HOLDING_RIGHT', 'BLOCKING_LEFT', 'BLOCKING_RIGHT',
    'PARROT_LEFT', 'PARROT_RIGHT', 'HURT', 'ON_FIRE', 'FREEZING',
    'ON_LADDER', 'CLIMBING_ON_LADDER', 'SPEAKING', 'IN_GUI', 'HEALTH',
    'HUNGER', 'AIR', 'LIGHT', 'HEAD_ROTATION_YAW', 'HEAD_ROTATION_PITCH',
    'CRAWLING', 'SPEAR_LEFT', 'SPEAR_RIGHT',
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
    duration: IntProperty(name="Duration (ms)", default=1000, min=1, max=600000)
    frame_count: IntProperty(name="Initial Frames", default=1, min=1, max=1000)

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

        slug = re.sub(r'[^a-z0-9_-]+', '_', name.lower()).strip('_') or 'animation'
        base_slug = slug
        suffix = 2
        while 'animations/' + slug + '.json' in mapping or bpy.data.texts.get('CPM_Animation_' + slug):
            slug = base_slug + '_' + str(suffix)
            suffix += 1
        path = 'animations/' + slug + '.json'
        text_name = ('CPM_Animation_' + slug)[:63]
        document = {
            'name': name,
            'duration': int(self.duration),
            'priority': 0,
            'loop': False,
            'additive': False,
            'interpolator': 'linear_single',
            'layerDefault': 0,
            'order': 0,
            'isProperty': False,
            'group': '',
            'command': False,
            'layerControlled': False,
            'maxValue': 100,
            'interpolateVal': False,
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
                    self.name = str(data.get('name', 'Animation')) + " Copy"
            except (TypeError, ValueError):
                pass
        return context.window_manager.invoke_props_dialog(self)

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

        slug = re.sub(r'[^a-z0-9_-]+', '_', name.lower()).strip('_') or 'animation'
        base_slug = slug
        suffix = 2
        while 'animations/' + slug + '.json' in mapping or bpy.data.texts.get('CPM_Animation_' + slug):
            slug = base_slug + '_' + str(suffix)
            suffix += 1
        new_path = 'animations/' + slug + '.json'
        new_text_name = ('CPM_Animation_' + slug)[:63]

        new_data = json.loads(json.dumps(source_data))
        new_data['name'] = name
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
                duplicate['cpm_meta_name'] = name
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
    interpolator: StringProperty(name="Interpolator", default="linear_single", maxlen=64)
    group: StringProperty(name="Group", default="", maxlen=128)
    layer_default: IntProperty(name="Layer Default", default=0, min=-1000, max=1000)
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
        self.name = str(data.get('name', 'Animation'))
        self.duration = max(1, int(data.get('duration', 1000) or 1000))
        self.priority = int(data.get('priority', 0) or 0)
        self.loop = bool(data.get('loop', False))
        self.additive = bool(data.get('additive', False))
        self.interpolator = str(data.get('interpolator', 'linear_single'))
        self.group = str(data.get('group', '') or '')
        self.layer_default = int(data.get('layerDefault', 0) or 0)
        self.order = int(data.get('order', 0) or 0)
        self.is_property = bool(data.get('isProperty', False))
        self.command = bool(data.get('command', False))
        self.layer_controlled = bool(data.get('layerControlled', False))
        self.max_value = int(data.get('maxValue', 100) or 0)
        self.interpolate_val = bool(data.get('interpolateVal', False))
        self.must_finish = bool(data.get('mustFinish', False))
        self.hidden = bool(data.get('hidden', False))
        return context.window_manager.invoke_props_dialog(self, width=420)

    def execute(self, context):
        try:
            path, text_block, data = self._read_document(context.scene)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if not self.name.strip() or self.duration <= 0 or not self.interpolator.strip():
            self.report({'ERROR'}, "Animation name, duration, and interpolator are required")
            return {'CANCELLED'}

        old_duration = max(1.0, float(data.get('duration', self.duration) or self.duration))
        duration_ratio = float(self.duration) / old_duration
        duration_changed = abs(duration_ratio - 1.0) > 1e-8
        values = {
            'name': self.name.strip(),
            'duration': int(self.duration),
            'priority': int(self.priority),
            'loop': bool(self.loop),
            'additive': bool(self.additive),
            'interpolator': self.interpolator.strip(),
            'group': self.group.strip(),
            'layerDefault': int(self.layer_default),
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
        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))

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

    def execute(self, context):
        try:
            _path, text_block, data = _cpm_selected_animation_document(context.scene)
            frames = data['frames']
            index = min(max(0, int(context.scene.cpm_animation_frame_index) + 1), len(frames))
            frame = json.loads(json.dumps(frames[index - 1])) if index and frames else {'components': []}
            frames.insert(index, frame)
            _cpm_write_animation_document(text_block, data)
            context.scene.cpm_animation_frame_index = index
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
            context.scene.cpm_animation_frame_index = min(index, len(frames) - 1)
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
            frames[index] = json.loads(json.dumps(clipboard))
            _cpm_write_animation_document(text_block, data)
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
        value = int(str(raw), 0)
    except (TypeError, ValueError):
        try:
            value = int(str(raw), 10)
        except (TypeError, ValueError):
            value = 0
    return "{:06X}".format(value & 0xFFFFFF)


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
            component['color'] = str(color_value)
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
            rot['y'] = (360.0 - float(rot.get('y', 0.0))) % 360.0
            rot['z'] = (360.0 - float(rot.get('z', 0.0))) % 360.0
            _cpm_write_animation_document(text_block, data)
        except (TypeError, ValueError, KeyError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class CPMAnimationPanel(Panel):
    bl_label = "Animation"
    bl_idname = "VIEW3D_PT_cpmproject_animation"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "CPM"
    bl_parent_id = "VIEW3D_PT_cpmproject_tools"

    def draw(self, context):
        layout = self.layout
        layout.prop(context.scene, "cpm_animation_selected", text="Animation")
        layout.operator(CPMCreateAnimation.bl_idname, icon='ADD')
        layout.operator(CPMDuplicateAnimation.bl_idname, icon='DUPLICATE')
        layout.operator(CPMEditAnimationMetadata.bl_idname, icon='PREFERENCES')
        try:
            _path, _text_block, animation_doc = _cpm_selected_animation_document(context.scene)
            frame_count = len(animation_doc['frames'])
        except (TypeError, ValueError):
            frame_count = 0
        if frame_count:
            layout.separator()
            layout.label(text="Selected Element / Current Frame")
            layout.operator(CPMEditAnimationComponent.bl_idname, icon='PREFERENCES')
            row = layout.row(align=True)
            row.operator(CPMCopyAnimationComponent.bl_idname, text="Copy Data", icon='COPYDOWN')
            row.operator(CPMPasteAnimationComponent.bl_idname, text="Paste", icon='PASTEDOWN')
            row = layout.row(align=True)
            paste_all = row.operator(CPMPasteAnimationComponent.bl_idname, text="Paste to All")
            paste_all.all_frames = True
            row.operator(CPMMirrorAnimationComponent.bl_idname, text="Mirror", icon='MOD_MIRROR')
            row = layout.row(align=True)
            row.prop(context.scene, "cpm_animation_frame_index", text="Frame")
            row.label(text="/ {}".format(frame_count))
            row = layout.row(align=True)
            row.operator(CPMAnimationFrameAdd.bl_idname, text="", icon='ADD')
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
        return export_cpmproject.load(context, **args)

# add io to menu
def menu_func_import(self, context):
    self.layout.operator(ImportCPMProject.bl_idname, text="Minecraft (.cpmproject)")

def menu_func_export(self, context):
    self.layout.operator(ExportCPMProject.bl_idname, text="Minecraft (.cpmproject)")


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
    CPMToggleTextureAnimationPreview,
]

def register():
    import_cpmproject.ensure_cpm_texture_animation_handler()
    bpy.types.Scene.cpm_texture_animation_preview = BoolProperty(
        name="Preview CPM Animated Textures", default=False)
    bpy.types.Scene.cpm_animation_frame_index = IntProperty(name='Animation Frame', default=0, min=0, max=999)
    bpy.types.Scene.cpm_animation_selected = EnumProperty(
        name="CPM Animation", description="Animation imported from the CPM project",
        items=_cpm_animation_items)
    for cls in classes:
        bpy.utils.register_class(cls)

    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)

def unregister():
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
    if hasattr(bpy.types.Scene, "cpm_texture_animation_preview"):
        del bpy.types.Scene.cpm_texture_animation_preview
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)

    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register()