"""Registration and UI aggregation for CPM model/template tools."""
import bpy
import importlib
from bpy.types import Panel
from . import import_cpmproject
from . import generator_common, generator_layers, generator_utilities, generator_template_common, generator_template_generation, generator_template_authoring, parity_tools

# Reload helper modules when Blender re-enables the add-on in the same process.
for _module in (generator_common, generator_layers, generator_utilities, generator_template_common, generator_template_generation, generator_template_authoring, parity_tools):
    importlib.reload(_module)

from .generator_layers import CPMGenerateSkinLayers, CPMMakeSecondLayer, CPMMakeArmorLayer
from .generator_utilities import CPMFillUV, CPMMirrorElements, CPMAddItemRenderer, CPMRepairAdditiveAnimations
from .generator_template_generation import CPMApplyTemplate, CPMRemoveTemplate
from .generator_template_authoring import CPMConvertSelectionToTemplate, CPMAddTemplateArgument, CPMAssignTemplateArgument, CPMMarkTemplateDisplay
from .parity_tools import CPMAddRootGroup, CPMConvertModelToCustom, CPMAddItemHoldPositions, CPMAddParrots, CPMNewTemplate, CPMConvertTemplateToModel, CPMFillUVGuide, CPMExportUVMap, CPMExportCPMOutput

class CPMGeneratorPanel(Panel):
    bl_label = 'CPM Generators'
    bl_idname = 'VIEW3D_PT_cpmproject_generators'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'CPM'
    bl_parent_id = 'VIEW3D_PT_cpmproject_tools'

    def draw(self, context):
        layout = self.layout
        layout.operator(CPMGenerateSkinLayers.bl_idname, icon='MOD_SOLIDIFY')
        layout.operator(CPMMakeSecondLayer.bl_idname, icon='DUPLICATE')
        layout.operator(CPMMakeArmorLayer.bl_idname, icon='ARMATURE_DATA')
        layout.operator(CPMFillUV.bl_idname, text='Reset Box UVs', icon='UV')
        layout.operator(CPMFillUVGuide.bl_idname, icon='IMAGE_DATA')
        layout.operator(CPMExportUVMap.bl_idname, icon='EXPORT')
        layout.operator(CPMExportCPMOutput.bl_idname, icon='EXPORT')
        layout.operator(CPMAddRootGroup.bl_idname, icon='EMPTY_AXIS')
        layout.operator(CPMConvertModelToCustom.bl_idname, icon='MODIFIER')
        layout.operator(CPMAddItemHoldPositions.bl_idname, icon='EMPTY_AXIS')
        layout.operator(CPMAddParrots.bl_idname, icon='EMPTY_AXIS')
        layout.operator(CPMMirrorElements.bl_idname, icon='MOD_MIRROR')
        layout.operator(CPMAddItemRenderer.bl_idname, icon='EMPTY_AXIS')
        layout.operator(CPMRepairAdditiveAnimations.bl_idname, icon='ACTION')
        layout.operator(CPMApplyTemplate.bl_idname, icon='OUTLINER_OB_MESH')
        layout.operator(CPMRemoveTemplate.bl_idname, icon='TRASH')
        layout.operator(CPMNewTemplate.bl_idname, icon='ADD')
        layout.operator(CPMConvertSelectionToTemplate.bl_idname, icon='FILE_NEW')
        layout.operator(CPMConvertTemplateToModel.bl_idname, icon='OUTLINER_OB_MESH')
        layout.operator(CPMAddTemplateArgument.bl_idname, icon='ADD')
        layout.operator(CPMAssignTemplateArgument.bl_idname, icon='LINKED')
        layout.operator(CPMMarkTemplateDisplay.bl_idname, icon='HIDE_OFF')


_CLASSES = (CPMGeneratorPanel,)
_ALL_CLASSES = (
    CPMGenerateSkinLayers, CPMMakeSecondLayer, CPMMakeArmorLayer,
    CPMFillUV, CPMMirrorElements, CPMAddItemRenderer, CPMRepairAdditiveAnimations,
    CPMApplyTemplate, CPMRemoveTemplate, CPMConvertSelectionToTemplate,
    CPMAddTemplateArgument, CPMAssignTemplateArgument, CPMMarkTemplateDisplay,
    CPMAddRootGroup, CPMConvertModelToCustom, CPMAddItemHoldPositions, CPMAddParrots,
    CPMNewTemplate, CPMConvertTemplateToModel, CPMFillUVGuide, CPMExportUVMap, CPMExportCPMOutput,
    CPMGeneratorPanel,
)


def register():
    if generator_common._ORIGINAL_PROCESS_CHILDREN is None:
        generator_common._ORIGINAL_PROCESS_CHILDREN = import_cpmproject.process_children
        import_cpmproject.process_children = generator_common._wrapped_process_children
    for cls in _ALL_CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_ALL_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
    if generator_common._ORIGINAL_PROCESS_CHILDREN is not None:
        import_cpmproject.process_children = generator_common._ORIGINAL_PROCESS_CHILDREN
        generator_common._ORIGINAL_PROCESS_CHILDREN = None
