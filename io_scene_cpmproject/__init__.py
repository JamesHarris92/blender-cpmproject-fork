# ExportHelper is a helper class, defines filename and
# invoke() function which calls the file selector.
import bpy
import json
from bpy_extras.io_utils import ImportHelper, ExportHelper
from bpy.props import StringProperty, BoolProperty, EnumProperty, IntProperty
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
    CPMAnimationPanel,
    CPMToggleTextureAnimationPreview,
]

def register():
    import_cpmproject.ensure_cpm_texture_animation_handler()
    bpy.types.Scene.cpm_texture_animation_preview = BoolProperty(
        name="Preview CPM Animated Textures", default=False)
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