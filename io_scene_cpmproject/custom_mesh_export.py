"""Experimental Wavefront OBJ exporter for arbitrary Blender mesh geometry.

Unlike CPM's native cuboid format, OBJ supports arbitrary vertex counts,
triangles, quads and n-gons, with per-corner UV coordinates.
"""
import os
import re

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ExportHelper


def _obj_name(value):
    value = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("_")
    return value or "Mesh"


class ExportCustomMeshOBJ(Operator, ExportHelper):
    """Export selected mesh objects as Wavefront OBJ with UVs and n-gons."""
    bl_idname = "export_scene.cpm_custom_mesh_obj"
    bl_label = "Custom Mesh (OBJ)"
    bl_options = {'REGISTER'}

    filename_ext = ".obj"
    filter_glob: StringProperty(default="*.obj", options={'HIDDEN'})
    selected_only: BoolProperty(
        name="Selected Objects Only",
        description="Export selected mesh objects; otherwise export all visible meshes",
        default=True,
    )
    apply_modifiers: BoolProperty(
        name="Apply Modifiers",
        description="Export evaluated geometry, including enabled modifiers",
        default=True,
    )
    apply_transforms: BoolProperty(
        name="Apply World Transforms",
        description="Write vertices in world space so object transforms are preserved",
        default=True,
    )

    def execute(self, context):
        objects = list(context.selected_objects if self.selected_only
                       else context.visible_objects)
        objects = [obj for obj in objects if obj.type == 'MESH']
        if not objects:
            self.report({'ERROR'}, "No mesh objects to export")
            return {'CANCELLED'}

        depsgraph = context.evaluated_depsgraph_get()
        vertex_offset = 0
        uv_offset = 0
        exported_objects = 0
        try:
            with open(self.filepath, 'w', encoding='utf-8', newline='\n') as output:
                output.write("# Custom mesh export from Blender CPMProject add-on\n")
                output.write("# Wavefront OBJ: arbitrary polygons and per-corner UVs\n")
                for obj in objects:
                    evaluated = obj.evaluated_get(depsgraph) if self.apply_modifiers else obj
                    mesh = evaluated.to_mesh() if self.apply_modifiers else obj.data
                    if mesh is None or not mesh.vertices or not mesh.polygons:
                        if self.apply_modifiers and mesh is not None:
                            evaluated.to_mesh_clear()
                        continue
                    try:
                        matrix = evaluated.matrix_world if self.apply_transforms else obj.matrix_local
                        reverse_winding = matrix.to_3x3().determinant() < 0.0
                        uv_layer = mesh.uv_layers.active
                        output.write("\no {}\n".format(_obj_name(obj.name)))
                        output.write("g {}\n".format(_obj_name(obj.name)))
                        for vertex in mesh.vertices:
                            co = matrix @ vertex.co
                            output.write("v {:.9g} {:.9g} {:.9g}\n".format(co.x, co.y, co.z))
                        if uv_layer is not None:
                            for loop in mesh.loops:
                                uv = uv_layer.data[loop.index].uv
                                output.write("vt {:.9g} {:.9g}\n".format(uv.x, uv.y))
                        for polygon in mesh.polygons:
                            loop_indices = list(polygon.loop_indices)
                            if reverse_winding:
                                loop_indices.reverse()
                            refs = []
                            for loop_index in loop_indices:
                                vertex_index = mesh.loops[loop_index].vertex_index + vertex_offset + 1
                                if uv_layer is not None:
                                    uv_index = loop_index + uv_offset + 1
                                    refs.append("{}/{}".format(vertex_index, uv_index))
                                else:
                                    refs.append(str(vertex_index))
                            output.write("f " + " ".join(refs) + "\n")
                        vertex_offset += len(mesh.vertices)
                        if uv_layer is not None:
                            uv_offset += len(mesh.loops)
                        exported_objects += 1
                    finally:
                        if self.apply_modifiers:
                            evaluated.to_mesh_clear()
        except (OSError, RuntimeError, ValueError) as exc:
            self.report({'ERROR'}, "OBJ export failed: {}".format(exc))
            return {'CANCELLED'}

        if not exported_objects:
            self.report({'ERROR'}, "No non-empty mesh geometry was exported")
            return {'CANCELLED'}
        self.report({'INFO'}, "Exported {} mesh object(s) with polygon and UV data".format(exported_objects))
        return {'FINISHED'}


def menu_func_export(self, context):
    self.layout.operator(ExportCustomMeshOBJ.bl_idname, text="Custom Mesh (OBJ)")


def register():
    bpy.utils.register_class(ExportCustomMeshOBJ)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)


def unregister():
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)
    bpy.utils.unregister_class(ExportCustomMeshOBJ)
