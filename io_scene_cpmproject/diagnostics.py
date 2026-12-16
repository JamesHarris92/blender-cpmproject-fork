"""Actionable Blender-side CPM project diagnostics."""
import json

import bpy
from bpy.props import StringProperty
from bpy.types import Operator, Panel


REPORT_NAME = "CPM_Diagnostics_Report"


def _load_json(value, fallback):
    try:
        parsed = json.loads(value) if value else fallback
    except (TypeError, ValueError):
        parsed = fallback
    return parsed if isinstance(parsed, type(fallback)) else fallback


def _store_id(obj):
    raw = obj.get("cpm_root_store_id", obj.get("cpm_store_id"))
    if raw is None:
        return None
    try:
        if isinstance(raw, bool):
            return None
        return int(raw)
    except (TypeError, ValueError, OverflowError):
        return None


def build_report(context):
    scene = context.scene
    import_id = str(scene.get("cpm_import_id", ""))
    errors = []
    warnings = []
    info = []
    if not import_id:
        raise ValueError("No active CPM project is loaded in this scene")

    objects = [obj for obj in scene.objects if obj.get("cpm_import_id") == import_id]
    roots = [obj for obj in objects if "cpm_root_index" in obj]
    children = [obj for obj in objects if "cpm_source_json" in obj]
    info.append("Active CPM import ID: {}".format(import_id))
    info.append("CPM objects: {} ({} roots, {} child elements)".format(
        len(objects), len(roots), len(children)))

    root_indices = {}
    store_ids = {}
    copy_refs = []
    for obj in objects:
        if "cpm_root_index" in obj:
            try:
                index = int(obj["cpm_root_index"])
                root_indices.setdefault(index, []).append(obj)
            except (TypeError, ValueError, OverflowError):
                errors.append("{} has an invalid CPM root index".format(obj.name))
        store_id = _store_id(obj)
        if store_id is not None:
            store_ids.setdefault(store_id, []).append(obj)
        elif "cpm_source_json" in obj:
            warnings.append("{} has no valid storeID; copyTransform cannot target it".format(obj.name))

        if "cpm_source_json" in obj:
            try:
                source = json.loads(obj.get("cpm_source_json", "{}"))
            except (TypeError, ValueError):
                errors.append("{} has invalid source JSON".format(obj.name))
                source = {}
            if not isinstance(source, dict):
                errors.append("{} source JSON is not an object".format(obj.name))
                source = {}
            copy_data = _load_json(obj.get("cpm_copy_transform", ""), {})
            if not copy_data and isinstance(source.get("copyTransform"), dict):
                copy_data = source["copyTransform"]
            if isinstance(copy_data, dict) and "storeID" in copy_data:
                try:
                    if isinstance(copy_data["storeID"], bool):
                        raise ValueError
                    copy_refs.append((obj.name, int(copy_data["storeID"])))
                except (TypeError, ValueError, OverflowError):
                    errors.append("{} has an invalid copyTransform storeID".format(obj.name))

            if obj.type != "MESH":
                errors.append("{} is not a mesh cube and cannot be exported".format(obj.name))
                continue
            mesh = obj.data
            if (len(mesh.vertices) != 8 or len(mesh.polygons) != 6
                    or any(len(poly.vertices) != 4 for poly in mesh.polygons)):
                errors.append("{} no longer has CPM's supported six-quad cube topology".format(obj.name))
            if not mesh.uv_layers:
                warnings.append("{} has no UV map".format(obj.name))
            enabled_modifiers = [modifier.name for modifier in obj.modifiers if modifier.show_viewport]
            if enabled_modifiers:
                warnings.append("{} has active modifiers not supported by CPM export: {}".format(
                    obj.name, ", ".join(enabled_modifiers)))
            if len(obj.children):
                imported_scale = obj.get("cpm_import_scale")
                if imported_scale is None or len(imported_scale) != 3:
                    if any(abs(float(axis) - 1.0) > 1e-6 for axis in obj.scale):
                        errors.append("{} has an untracked parent scale with nested children".format(obj.name))
                else:
                    if any(abs(float(obj.scale[i]) - float(imported_scale[i])) > 1e-6 for i in range(3)):
                        errors.append("{} has a parent scale edit not applied through CPM mesh/render scale properties".format(obj.name))

        if "cpm_root_index" in obj and any(abs(float(axis) - 1.0) > 1e-6 for axis in obj.scale):
            errors.append("{} has unsupported root scale".format(obj.name))

    for index, entries in sorted(root_indices.items()):
        if len(entries) > 1:
            warnings.append("Root index {} appears {} times".format(index, len(entries)))
    for store_id, entries in sorted(store_ids.items()):
        if len(entries) > 1:
            warnings.append("storeID {} is duplicated by: {}".format(
                store_id, ", ".join(obj.name for obj in entries)))
    for source_name, target_id in copy_refs:
        matches = store_ids.get(target_id, [])
        if not matches:
            errors.append("{} copyTransform references missing storeID {}".format(source_name, target_id))
        elif len(matches) > 1:
            errors.append("{} copyTransform reference {} is ambiguous ({} matches)".format(
                source_name, target_id, len(matches)))

    source_name = str(scene.get("cpmproject_source_text", "CPMProject_Source_Config"))
    source_text = bpy.data.texts.get(source_name)
    config = {}
    if source_text is None:
        warnings.append("Source config Text datablock is missing")
    else:
        try:
            config = json.loads(source_text.as_string())
            if not isinstance(config, dict):
                raise ValueError("config.json root must be an object")
        except (TypeError, ValueError) as exc:
            errors.append("Source config is invalid: {}".format(exc))
            config = {}

    if config:
        root_count = len(config.get("elements", [])) if isinstance(config.get("elements"), list) else 0
        if len(roots) != root_count:
            warnings.append("Scene has {} root objects but source config has {} root entries".format(
                len(roots), root_count))
        try:
            from . import texture_sheet_tools
            texture_messages = texture_sheet_tools.validate_and_update_config(scene, config)
            info.extend(texture_messages)
        except (TypeError, ValueError) as exc:
            errors.append("Texture sheet validation: {}".format(exc))

    try:
        editable = _load_json(scene.get("cpm_editable_json_files", "{}"), {})
        for archive_path, text_name in editable.items():
            text_block = bpy.data.texts.get(text_name)
            if text_block is None:
                errors.append("{} is missing its editable Text datablock".format(archive_path))
                continue
            try:
                document = json.loads(text_block.as_string())
                from . import export_cpmproject
                export_cpmproject._validate_cpm_json_document(archive_path, document)
            except (TypeError, ValueError) as exc:
                errors.append("{}: {}".format(archive_path, exc))
    except (TypeError, AttributeError):
        warnings.append("Editable project document mapping is malformed")

    lines = [
        "CPM PROJECT DIAGNOSTICS",
        "=======================",
        "CPM 0.6.28 / Blender authoring checks",
        "",
        "SUMMARY: {} error(s), {} warning(s), {} info item(s)".format(
            len(errors), len(warnings), len(info)),
        "",
    ]
    for title, items in (("ERRORS", errors), ("WARNINGS", warnings), ("INFO", info)):
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(["[!] " + item for item in items] if title == "ERRORS" else
                     ["[?] " + item for item in items] if title == "WARNINGS" else
                     ["[i] " + item for item in items])
        if not items:
            lines.append("None")
        lines.append("")
    lines.append("These checks cover Blender-side authoring/export constraints, not Minecraft runtime behavior.")
    report_text = bpy.data.texts.get(REPORT_NAME) or bpy.data.texts.new(REPORT_NAME)
    report_text.clear()
    report_text.write("\n".join(lines))
    scene["cpm_diagnostics_report_text"] = REPORT_NAME
    return errors, warnings, info


class CPMRunDiagnostics(Operator):
    bl_idname = "minecraft.run_cpm_diagnostics"
    bl_label = "Run CPM Diagnostics"
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            errors, warnings, _info = build_report(context)
        except (TypeError, ValueError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, "CPM diagnostics: {} error(s), {} warning(s). Open the report below.".format(
            len(errors), len(warnings)))
        return {"FINISHED"}


class CPMOpenDiagnosticsReport(Operator):
    bl_idname = "minecraft.open_cpm_diagnostics_report"
    bl_label = "Open CPM Diagnostics Report"
    bl_options = {"REGISTER"}

    def execute(self, context):
        name = str(context.scene.get("cpm_diagnostics_report_text", REPORT_NAME))
        report = bpy.data.texts.get(name)
        if report is None:
            self.report({"WARNING"}, "Run CPM Diagnostics first")
            return {"CANCELLED"}
        if context.area is None:
            return {"CANCELLED"}
        context.area.type = "TEXT_EDITOR"
        context.area.spaces.active.text = report
        return {"FINISHED"}


class CPMDiagnosticsPanel(Panel):
    bl_label = "Validation and Diagnostics"
    bl_idname = "VIEW3D_PT_cpmproject_diagnostics"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_export"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.operator(CPMRunDiagnostics.bl_idname, icon="CHECKMARK")
        report_name = str(context.scene.get("cpm_diagnostics_report_text", REPORT_NAME))
        if bpy.data.texts.get(report_name) is not None:
            layout.operator(CPMOpenDiagnosticsReport.bl_idname, icon="TEXT")


CLASSES = (
    CPMRunDiagnostics,
    CPMOpenDiagnosticsReport,
    CPMDiagnosticsPanel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
