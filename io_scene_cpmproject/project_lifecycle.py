"""New CPM model/project creation and lifecycle helpers."""
import binascii
import hashlib
import json
import os
import struct
import tempfile
import time
import zipfile
import zlib

import bpy
from bpy.props import EnumProperty
from bpy.types import Operator, Panel


_ROOT_IDS = ("head", "body", "left_arm", "right_arm", "left_leg", "right_leg")
_ADDON_ID = __package__.split(".")[0]


def _addon_preferences(context):
    addon = context.preferences.addons.get(_ADDON_ID)
    return addon.preferences if addon is not None else None


def _archive_manifest(filepath):
    records = []
    with zipfile.ZipFile(filepath, "r") as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue
            records.append((member.filename, hashlib.sha256(archive.read(member)).hexdigest()))
    records.sort()
    payload = json.dumps(records, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _current_project_manifest(context):
    from . import export_cpmproject
    handle, path = tempfile.mkstemp(suffix=".cpmproject")
    os.close(handle)
    try:
        os.unlink(path)
        result = export_cpmproject.load(context, filepath=path)
        if "FINISHED" not in result or not os.path.isfile(path):
            raise RuntimeError("CPM project could not be serialized for change detection")
        return _archive_manifest(path)
    finally:
        if os.path.exists(path):
            try:
                os.unlink(path)
            except OSError:
                pass


def mark_project_clean(context, filepath=None):
    """Store a canonical exported-content baseline after import or save."""
    scene = context.scene
    try:
        if filepath and os.path.isfile(filepath):
            manifest = _archive_manifest(filepath)
        else:
            manifest = _current_project_manifest(context)
        scene["cpmproject_saved_manifest"] = manifest
        return True
    except Exception:
        scene["cpmproject_saved_manifest"] = ""
        return False


def project_is_dirty(context):
    """Compare the current serialized CPM project with its last clean baseline."""
    scene = context.scene
    if not any(obj.get("cpm_import_id") for obj in scene.objects):
        return False
    if scene.get("cpmproject_is_new", False) or not scene.get("cpmproject_last_filepath", ""):
        return True
    baseline = str(scene.get("cpmproject_saved_manifest", "") or "")
    if not baseline:
        return True
    try:
        return _current_project_manifest(context) != baseline
    except Exception:
        # An invalid/unexportable project must never be silently discarded.
        return True


def record_recent_project(context, filepath):
    """Remember an opened/exported project in the user's add-on preferences."""
    if not filepath:
        return
    preferences = _addon_preferences(context)
    if preferences is None:
        return
    normalized = os.path.normcase(os.path.abspath(filepath))
    for index in range(len(preferences.recent_projects) - 1, -1, -1):
        existing = preferences.recent_projects[index]
        try:
            existing_path = os.path.normcase(os.path.abspath(existing.filepath))
        except (TypeError, ValueError):
            existing_path = ""
        if existing_path == normalized:
            preferences.recent_projects.remove(index)
    item = preferences.recent_projects.add()
    item.filepath = os.path.abspath(filepath)
    item.name = os.path.basename(filepath) or filepath
    item.last_opened = time.strftime("%Y-%m-%d %H:%M")
    preferences.recent_projects.move(len(preferences.recent_projects) - 1, 0)
    while len(preferences.recent_projects) > 10:
        preferences.recent_projects.remove(len(preferences.recent_projects) - 1)
    preferences.active_recent_index = 0


def _png_chunk(kind, payload):
    return (struct.pack(">I", len(payload)) + kind + payload
            + struct.pack(">I", binascii.crc32(kind + payload) & 0xffffffff))


def _blank_skin_png(width=64, height=64):
    # Opaque white is a neutral editable canvas and avoids depending on a
    # Minecraft client skin or bundling a copyrighted player texture.
    pixel = bytes((255, 255, 255, 255))
    scanline = b"\x00" + pixel * width
    raw = scanline * height
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", header)
            + _png_chunk(b"IDAT", zlib.compress(raw, 9))
            + _png_chunk(b"IEND", b""))


def _new_project_config(skin_type):
    elements = []
    for root_id in _ROOT_IDS:
        elements.append({
            "id": root_id,
            "show": True,
            "showInEditor": True,
            "locked": False,
            "pos": {"x": 0, "y": 0, "z": 0},
            "rotation": {"x": 0, "y": 0, "z": 0},
            "dup": False,
            "disableVanillaAnim": False,
            "name": "",
            "nameColor": 0,
        })
    return {
        "version": 1,
        "skinSize": {"x": 64, "y": 64},
        "skinType": skin_type,
        "elements": elements,
        "scaling": 0,
        "hideHeadIfSkull": True,
        "removeArmorOffset": True,
        "removeBedOffset": False,
        "enableInvisGlow": False,
        "scalingEx": {},
        "firstPersonHand": {},
    }


def _write_temporary_project(skin_type):
    config = _new_project_config(skin_type)
    handle = tempfile.NamedTemporaryFile(suffix=".cpmproject", delete=False)
    path = handle.name
    handle.close()
    try:
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("config.json", json.dumps(config, separators=(",", ":")))
            archive.writestr("skin.png", _blank_skin_png())
    except Exception:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise
    return path


def _capture_previous_project(scene):
    old_ids = {
        str(obj.get("cpm_import_id"))
        for obj in scene.objects if obj.get("cpm_import_id")
    }
    old_texts = set()
    try:
        old_texts.update(
            str(item.get("text")) for item in json.loads(
                scene.get("cpmproject_archive_entries", "[]"))
            if isinstance(item, dict) and item.get("text"))
    except (TypeError, ValueError):
        pass
    try:
        old_texts.update(str(name) for name in json.loads(
            scene.get("cpm_editable_json_files", "{}")).values())
    except (TypeError, ValueError):
        pass
    source_name = scene.get("cpmproject_source_text")
    if source_name:
        old_texts.add(str(source_name))
    old_actions = [
        action for action in bpy.data.actions
        if str(action.get("cpm_import_id", "")) in old_ids
    ]
    old_images = set()
    skin_name = scene.get("cpmproject_skin_image")
    if skin_name:
        old_images.add(str(skin_name))
    icon_name = scene.get("cpm_desc_icon_image")
    if icon_name:
        old_images.add(str(icon_name))
    try:
        old_images.update(str(name) for name in json.loads(
            scene.get("cpm_texture_images", "{}")).values())
    except (TypeError, ValueError):
        pass
    old_materials = {
        material for obj in scene.objects
        if str(obj.get("cpm_import_id", "")) in old_ids and obj.type == "MESH"
        for material in obj.data.materials if material is not None
    }
    old_meshes = {
        obj.data for obj in scene.objects
        if str(obj.get("cpm_import_id", "")) in old_ids and obj.type == "MESH"
    }
    return old_ids, old_texts, old_actions, old_materials, old_meshes, old_images


def _remove_previous_project(scene, previous, current_import_id):
    old_ids, old_texts, old_actions, old_materials, old_meshes, old_images = previous
    if not old_ids:
        return
    for obj in list(scene.objects):
        if str(obj.get("cpm_import_id", "")) in old_ids and obj.get("cpm_import_id") != current_import_id:
            bpy.data.objects.remove(obj, do_unlink=True)
    try:
        current_texts = set(json.loads(scene.get("cpm_editable_json_files", "{}")).values())
    except (TypeError, ValueError):
        current_texts = set()
    try:
        current_archive = {
            str(item.get("text")) for item in json.loads(
                scene.get("cpmproject_archive_entries", "[]"))
            if isinstance(item, dict) and item.get("text")
        }
    except (TypeError, ValueError):
        current_archive = set()
    current_texts.update(current_archive)
    current_source = scene.get("cpmproject_source_text")
    if current_source:
        current_texts.add(str(current_source))
    for name in old_texts - current_texts:
        text = bpy.data.texts.get(name)
        if text is not None:
            bpy.data.texts.remove(text)
    for action in old_actions:
        if action.users == 0:
            bpy.data.actions.remove(action)
    # Remove orphaned meshes before their materials; mesh material slots
    # keep material/image user counts alive even after their objects are unlinked.
    for mesh in old_meshes:
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    for material in old_materials:
        if material.users == 0:
            bpy.data.materials.remove(material)
    current_images = set()
    skin_name = scene.get("cpmproject_skin_image")
    if skin_name:
        current_images.add(str(skin_name))
    icon_name = scene.get("cpm_desc_icon_image")
    if icon_name:
        current_images.add(str(icon_name))
    try:
        current_images.update(str(name) for name in json.loads(
            scene.get("cpm_texture_images", "{}")).values())
    except (TypeError, ValueError):
        pass
    for name in old_images - current_images:
        image = bpy.data.images.get(name)
        if image is not None and image.users == 0:
            bpy.data.images.remove(image)


class CPMNewProject(Operator):
    """Create a new classic or slim CPM model in the current Blender scene."""
    bl_idname = "minecraft.new_cpmproject"
    bl_label = "New CPM Project"
    bl_options = {"REGISTER", "UNDO"}

    skin_type: EnumProperty(
        name="Player Model",
        items=[
            ("default", "Classic", "Create the classic 4-unit arm model"),
            ("slim", "Slim", "Create the slim 3-unit arm model"),
        ],
        default="default",
    )

    def invoke(self, context, event):
        has_project = any(obj.get("cpm_import_id") for obj in context.scene.objects)
        if has_project and project_is_dirty(context):
            return context.window_manager.invoke_props_dialog(self, width=420)
        return self.execute(context)

    def draw(self, context):
        layout = self.layout
        layout.label(text="The current CPM project has unsaved changes.", icon="ERROR")
        layout.label(text="Creating a new model will discard those changes.")
        layout.prop(self, "skin_type")

    def execute(self, context):
        scene = context.scene
        previous = _capture_previous_project(scene)
        path = None
        try:
            path = _write_temporary_project(self.skin_type)
            from . import import_cpmproject
            try:
                import_cpmproject.set_cpm_texture_animation_preview(scene, False)
            except (AttributeError, TypeError, ValueError):
                pass
            result = import_cpmproject.load(
                context, filepath=path, import_uvs=True, import_textures=True)
            if "FINISHED" not in result:
                raise RuntimeError("CPM project initializer did not finish")
            current_import_id = str(scene.get("cpm_import_id", ""))
            _remove_previous_project(scene, previous, current_import_id)

            # Set defaults for optional documents that are absent from a blank project.
            defaults = {
                "cpm_description_name": "Untitled CPM Project",
                "cpm_description_text": "",
                "cpm_description_copy_protection": "normal",
                "cpm_description_camera_zoom": 0.0,
                "cpm_description_camera_look": [0.0, 0.0, 0.0],
                "cpm_description_camera_pos": [0.0, 0.0, 0.0],
                "cpm_tags_items": "[]",
                "cpm_tags_blocks": "[]",
                "cpm_tags_entities": "[]",
                "cpm_tags_biomes": "[]",
                "cpm_templates": "[]",
                "cpm_template_texture": False,
                "cpm_template_args": "[]",
                "cpm_template_display_elements": "[]",
                "cpm_anim_free_layers": "[]",
                "cpm_anim_default_values": "{}",
                "cpm_desc_icon_removed": False,
            }
            for key, value in defaults.items():
                scene[key] = value
            scene["cpm_template_url"] = ""
            scene["cpm_template_loaded"] = "{}"
            scene["cpm_template_selected"] = ""
            scene["cpm_template_argument_values"] = "{}"
            scene["cpm_template_status"] = "No template loaded"
            scene["cpm_animation_bake_summary"] = "{}"
            scene["cpm_test_layer_map"] = "{}"
            scene["cpm_test_active_animations"] = "[]"
            scene["cpmproject_name"] = "Untitled CPM Project"
            scene["cpmproject_is_new"] = True
            scene["cpmproject_last_filepath"] = ""
            scene["cpmproject_saved_manifest"] = ""
            self.report({"INFO"}, "Created new {} CPM project".format(
                "slim" if self.skin_type == "slim" else "classic"))
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, "Could not create CPM project: " + str(exc)[:240])
            return {"CANCELLED"}
        finally:
            if path and os.path.exists(path):
                try:
                    os.unlink(path)
                except OSError:
                    pass


class CPMSaveProject(Operator):
    """Save to the last opened/exported path, or open Save As for a new project."""
    bl_idname = "minecraft.save_cpmproject"
    bl_label = "Save CPM Project"
    bl_options = {"REGISTER"}

    def execute(self, context):
        scene = context.scene
        filepath = str(scene.get("cpmproject_last_filepath", "") or "")
        if not filepath:
            return bpy.ops.minecraft.export_cpmproject("INVOKE_DEFAULT")
        directory = os.path.dirname(filepath) or os.getcwd()
        if not os.path.isdir(directory):
            self.report({"WARNING"}, "The previous project folder is unavailable; choose a new save location")
            return bpy.ops.minecraft.export_cpmproject("INVOKE_DEFAULT")
        try:
            from . import export_cpmproject
            result = export_cpmproject.load(context, filepath=filepath)
            if "FINISHED" in result:
                scene["cpmproject_name"] = os.path.basename(filepath)
                scene["cpmproject_is_new"] = False
                self.report({"INFO"}, "Saved " + os.path.basename(filepath))
                record_recent_project(context, filepath)
                mark_project_clean(context, filepath)
            return result
        except Exception as exc:
            self.report({"ERROR"}, "CPM save failed: " + str(exc)[:240])
            return {"CANCELLED"}


class CPMProjectLifecyclePanel(Panel):
    bl_label = "Project"
    bl_idname = "VIEW3D_PT_cpmproject_lifecycle"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM"
    bl_parent_id = "VIEW3D_PT_cpmproject_tools"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        has_project = any(obj.get("cpm_import_id") for obj in scene.objects)
        layout.label(text="Project: " + (
            str(scene.get("cpmproject_name", "Loaded CPM model"))
            if has_project else "No CPM project loaded"))
        layout.operator("minecraft.import_cpmproject", text="Open CPM Project", icon="FILE_FOLDER")
        row = layout.row(align=True)
        row.enabled = has_project
        row.operator(CPMSaveProject.bl_idname, text="Save", icon="FILE_TICK")
        row.operator("minecraft.export_cpmproject", text="Save As", icon="FILE")
        preferences = _addon_preferences(context)
        if preferences is not None and preferences.recent_projects:
            recent = layout.box()
            recent.label(text="Recent Projects")
            row = recent.row()
            row.template_list(
                "UI_UL_list", "cpm_recent_projects",
                preferences, "recent_projects",
                preferences, "active_recent_index", rows=3)
            col = row.column(align=True)
            col.operator(CPMOpenRecentProject.bl_idname, text="", icon="FILE_FOLDER")
            col.operator(CPMRemoveRecentProject.bl_idname, text="", icon="REMOVE")
        row = layout.row(align=True)
        op = row.operator(CPMNewProject.bl_idname, text="Classic", icon="OUTLINER_OB_ARMATURE")
        op.skin_type = "default"
        op = row.operator(CPMNewProject.bl_idname, text="Slim", icon="OUTLINER_OB_ARMATURE")
        op.skin_type = "slim"


class CPMOpenRecentProject(Operator):
    bl_idname = "minecraft.open_cpmproject_recent"
    bl_label = "Open Recent CPM Project"
    bl_options = {"REGISTER"}

    def invoke(self, context, event):
        if any(obj.get("cpm_import_id") for obj in context.scene.objects) and project_is_dirty(context):
            return context.window_manager.invoke_confirm(self, event)
        return self.execute(context)

    def execute(self, context):
        preferences = _addon_preferences(context)
        if preferences is None or not preferences.recent_projects:
            self.report({"WARNING"}, "No recent CPM projects")
            return {"CANCELLED"}
        index = preferences.active_recent_index
        if index >= len(preferences.recent_projects):
            return {"CANCELLED"}
        filepath = preferences.recent_projects[index].filepath
        if not os.path.isfile(filepath):
            self.report({"ERROR"}, "Recent CPM project no longer exists: " + filepath)
            return {"CANCELLED"}
        return bpy.ops.minecraft.import_cpmproject("EXEC_DEFAULT", filepath=filepath)


class CPMRemoveRecentProject(Operator):
    bl_idname = "minecraft.remove_cpmproject_recent"
    bl_label = "Remove Recent CPM Project"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        preferences = _addon_preferences(context)
        return preferences is not None and bool(preferences.recent_projects)

    def execute(self, context):
        preferences = _addon_preferences(context)
        index = preferences.active_recent_index
        if not preferences.recent_projects or index >= len(preferences.recent_projects):
            return {"CANCELLED"}
        preferences.recent_projects.remove(index)
        preferences.active_recent_index = min(
            index, max(0, len(preferences.recent_projects) - 1))
        return {"FINISHED"}


CLASSES = (
    CPMNewProject,
    CPMSaveProject,
    CPMOpenRecentProject,
    CPMRemoveRecentProject,
    CPMProjectLifecyclePanel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
