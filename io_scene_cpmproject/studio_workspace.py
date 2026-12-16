"""Guided CPM Studio workspace: a discoverable front door to existing authoring tools."""
import bpy
from bpy.props import BoolProperty, EnumProperty
from bpy.types import Panel


SECTIONS = (
    ("START", "Start", "Project setup and guided workflow"),
    ("MODEL", "Model", "Build and organize CPM elements"),
    ("LOOK", "Appearance", "Textures, UVs and visual properties"),
    ("RIG", "Rigging", "Prepare model structure for animation"),
    ("ANIM", "Animation", "Create and edit CPM animations"),
    ("EXPORT", "Validate / Export", "Check compatibility and export"),
)



class CPMStudioStagePanel(Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_home"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.label(text=self.stage_help, icon=self.stage_icon)


class CPMStudioStartStage(CPMStudioStagePanel):
    bl_label = "1 · Project Setup"
    bl_idname = "VIEW3D_PT_cpm_studio_start"
    stage_help = "Create, open, save and configure a CPM project."
    stage_icon = "FILE_FOLDER"


class CPMStudioModelStage(CPMStudioStagePanel):
    bl_label = "2 · Model Structure"
    bl_idname = "VIEW3D_PT_cpm_studio_model"
    stage_help = "Build parts, edit pivots and organize the model tree."
    stage_icon = "OUTLINER"


class CPMStudioAppearanceStage(CPMStudioStagePanel):
    bl_label = "3 · Appearance"
    bl_idname = "VIEW3D_PT_cpm_studio_appearance"
    stage_help = "Paint skins, edit UVs and configure animated textures."
    stage_icon = "IMAGE_DATA"


class CPMStudioRigStage(CPMStudioStagePanel):
    bl_label = "4 · Rigging"
    bl_idname = "VIEW3D_PT_cpm_studio_rigging"
    stage_help = "Prepare a rig for authoring CPM-compatible movement."
    stage_icon = "ARMATURE_DATA"


class CPMStudioAnimationStage(CPMStudioStagePanel):
    bl_label = "5 · Animation"
    bl_idname = "VIEW3D_PT_cpm_studio_animation"
    stage_help = "Author, preview and bake CPM animation clips."
    stage_icon = "ACTION"


class CPMStudioExportStage(CPMStudioStagePanel):
    bl_label = "6 · Validate and Export"
    bl_idname = "VIEW3D_PT_cpm_studio_export"
    stage_help = "Run compatibility checks before exporting."
    stage_icon = "EXPORT"


class CPMStudioHomePanel(Panel):
    bl_label = "CPM Studio"
    bl_idname = "VIEW3D_PT_cpm_studio_home"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_order = 0

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        layout.prop(scene, "cpm_studio_beginner", text="Guided Beginner Mode",
                    toggle=True, icon="INFO")
        layout.prop(scene, "cpm_studio_section", text="Workspace")
        section = scene.cpm_studio_section

        if section == "START":
            box = layout.box()
            box.label(text="Start a CPM model", icon="FILE_NEW")
            box.label(text="Create a project or open an existing .cpmproject.")
            box.operator("minecraft.new_cpmproject", text="New CPM Project", icon="ADD")
            box.operator("minecraft.import_cpmproject", text="Open CPM Project", icon="FILE_FOLDER")
            box.label(text="Save and export when your model is ready.")
            box.operator("minecraft.export_cpmproject", text="Export CPM Project", icon="EXPORT")
            if scene.cpm_studio_beginner:
                helpbox = layout.box()
                helpbox.label(text="A CPM model is built from parented cuboid parts.")
                helpbox.label(text="Start with the body, then add child parts.")
                helpbox.label(text="Use the Model Tree to inspect their hierarchy.")

        elif section == "MODEL":
            box = layout.box()
            box.label(text="Build and organize", icon="CUBE")
            box.label(text="Add parts, set pivots, and arrange parent-child relationships.")
            box.operator("minecraft.add_cpm_cube_element", text="Add CPM Cube", icon="MESH_CUBE")
            box.operator("minecraft.center_cpm_element_pivot", text="Center Pivot", icon="PIVOT_CURSOR")
            box.label(text="Select a part to edit its CPM properties.")
            box.label(text="Use the Model Tree to select and organize parts.")

        elif section == "LOOK":
            box = layout.box()
            box.label(text="Appearance and textures", icon="IMAGE_DATA")
            box.label(text="Edit the skin sheet, UVs and animated texture regions.")
            box.label(text="Texture Sheets and UV panel: edit and validate UV layout.")
            box.label(text="Description and Icon panel: set the model icon.")

        elif section == "RIG":
            box = layout.box()
            box.label(text="Rigging workflow", icon="ARMATURE_DATA")
            box.label(text="CPM animation ultimately stores per-part transforms.")
            box.label(text="A Blender rig will be an authoring control layer,")
            box.label(text="with supported motion baked into CPM part transforms.")
            box.operator("minecraft.generate_cpm_rig", text="Generate Rig from Model", icon="ARMATURE_DATA")
            box.operator("minecraft.create_cpm_custom_rig", text="Create Custom Rig", icon="BONE_DATA")
            box.label(text="Use the Rig Builder panel for bone assignment and rig links.")

        elif section == "ANIM":
            box = layout.box()
            box.label(text="Animation authoring", icon="ACTION")
            box.label(text="Use the Animation panel to manage clips and frames.")
            box.label(text="The Animation Test panel previews supported pose context.")
            box.label(text="Bake supported interpolation before export.")

        elif section == "EXPORT":
            box = layout.box()
            box.label(text="Validate before export", icon="CHECKMARK")
            box.label(text="Run diagnostics to find unsupported model data.")
            box.operator("minecraft.run_cpm_diagnostics", text="Run Diagnostics", icon="VIEWZOOM")
            box.operator("minecraft.run_cpm_safety_checks", text="Run Safety Checks", icon="SHIELD")
            box.operator("minecraft.export_cpmproject", text="Export CPM Project", icon="EXPORT")


CLASSES = (CPMStudioHomePanel, CPMStudioStartStage, CPMStudioModelStage, CPMStudioAppearanceStage, CPMStudioRigStage, CPMStudioAnimationStage, CPMStudioExportStage)


def register():
    bpy.types.Scene.cpm_studio_beginner = BoolProperty(
        name="Guided Beginner Mode",
        description="Show concise explanations and guided workflow hints",
        default=True,
    )
    bpy.types.Scene.cpm_studio_section = EnumProperty(
        name="Workspace",
        description="Choose a stage of the CPM authoring workflow",
        items=SECTIONS,
        default="START",
    )
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    for name in ("cpm_studio_section", "cpm_studio_beginner"):
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
