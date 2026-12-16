"""New CPM model/project creation and lifecycle helpers."""
import array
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
from bpy.props import EnumProperty, FloatProperty
from bpy.types import Operator, Panel


_ROOT_IDS = ("head", "body", "left_arm", "right_arm", "left_leg", "right_leg")
_ADDON_ID = __package__.split(".")[0]


def _addon_preferences(context):
    addon = context.preferences.addons.get(_ADDON_ID)
    return addon.preferences if addon is not None else None


def _safe_state_value(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    if hasattr(value, "keys"):
        return {str(key): _safe_state_value(value[key]) for key in sorted(value.keys(), key=str)}
    try:
        return [_safe_state_value(item) for item in value]
    except TypeError:
        return str(value)


def _custom_properties(owner):
    return {
        str(key): _safe_state_value(owner[key])
        for key in sorted(owner.keys(), key=str)
        if str(key).startswith("cpm")
    }


def _text_digest(text_block):
    digest = hashlib.sha256()
    digest.update(str(len(text_block.lines)).encode("ascii"))
    for line in text_block.lines:
        digest.update(line.body.encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def _project_signature(context):
    scene = context.scene
    from . import texture_animation_tools
    texture_animation_tools.sync_to_scene(scene)
    import_id = str(scene.get("cpm_import_id", ""))
    if not import_id:
        return ""
    scene_skip = {
        "cpm_export_size_kib", "cpm_safety_report", "cpm_import_warnings",
        "cpm_desc_icon_warning", "cpmproject_last_filepath", "cpmproject_name",
        "cpmproject_is_new", "cpmproject_saved_manifest",
        "cpm_template_url", "cpm_template_loaded", "cpm_template_selected",
        "cpm_template_argument_values", "cpm_template_status",
    }
    scene_state = {}
    for key in sorted(scene.keys(), key=str):
        key = str(key)
        if not key.startswith("cpm") or key in scene_skip:
            continue
        if "preview" in key.lower() or "warning" in key.lower() or "status" in key.lower():
            continue
        scene_state[key] = _safe_state_value(scene[key])

    objects = []
    for obj in sorted(
        (item for item in scene.objects if str(item.get("cpm_import_id", "")) == import_id),
        key=lambda item: item.name,
    ):
        try:
            hidden = bool(obj.hide_get())
        except (ReferenceError, RuntimeError):
            hidden = False
        record = {
            "name": obj.name,
            "type": obj.type,
            "parent": obj.parent.name if obj.parent else "",
            "location": [float(v) for v in obj.location],
            "rotation": [float(v) for v in obj.rotation_euler],
            "scale": [float(v) for v in obj.scale],
            "hidden": hidden,
            "hide_viewport": bool(obj.hide_viewport),
            "hide_render": bool(obj.hide_render),
            "properties": _custom_properties(obj),
        }
        if obj.type == "MESH" and obj.data is not None:
            mesh = obj.data
            record["mesh"] = {
                "vertices": [[float(v) for v in vertex.co] for vertex in mesh.vertices],
                "polygons": [[int(i) for i in polygon.vertices] for polygon in mesh.polygons],
                "hidden_faces": [bool(polygon.hide) for polygon in mesh.polygons],
                "uv_layers": {
                    layer.name: [[float(uv) for uv in item.uv] for item in layer.data]
                    for layer in mesh.uv_layers
                },
            }
        objects.append(record)

    actions = []
    from . import export_cpmproject
    for action in sorted(bpy.data.actions, key=lambda item: item.name):
        if str(action.get("cpm_import_id", "")) != import_id:
            continue
        record = {
            "name": action.name,
            "properties": _custom_properties(action),
            "curve_signature": "",
        }
        try:
            if len(action.layers) and len(action.layers[0].strips):
                slot_id = str(action.get("cpm_animation_slot", ""))
                slot = action.slots.get(slot_id) if slot_id else (
                    action.slots[0] if len(action.slots) else None)
                if slot is not None:
                    channelbag = action.layers[0].strips[0].channelbag(slot)
                    if channelbag is not None:
                        record["curve_signature"] = export_cpmproject._cpm_action_signature(channelbag)
        except (AttributeError, ReferenceError, RuntimeError, TypeError):
            pass
        actions.append(record)

    try:
        editable = json.loads(scene.get("cpm_editable_json_files", "{}"))
    except (TypeError, ValueError):
        editable = {}
    # Only editable JSON documents participate in the fingerprint. Opaque
    # preserved archive payloads may be very large base64 Text blocks and are
    # immutable through the normal Blender authoring UI.
    text_names = set(str(name) for name in editable.values())
    texts = {}
    for name in sorted(text_names):
        text_block = bpy.data.texts.get(name)
        if text_block is not None:
            texts[name] = _text_digest(text_block)

    image_names = set()
    for key in ("cpmproject_skin_image", "cpm_desc_icon_image"):
        name = scene.get(key, "")
        if name:
            image_names.add(str(name))
    try:
        texture_images = json.loads(scene.get("cpm_texture_images", "{}"))
        if isinstance(texture_images, dict):
            image_names.update(str(name) for name in texture_images.values() if name)
    except (TypeError, ValueError):
        pass
    images = {}
    for name in sorted(image_names):
        image = bpy.data.images.get(name)
        if image is None:
            continue
        try:
            pixels = array.array("f", image.pixels[:]).tobytes()
            images[name] = hashlib.sha256(pixels).hexdigest()
        except (ReferenceError, RuntimeError, TypeError, ValueError):
            images[name] = (tuple(image.size), str(image.filepath))

    payload = {
        "import_id": import_id,
        "scene": scene_state,
        "objects": objects,
        "actions": actions,
        "texts": texts,
        "images": images,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def mark_project_clean(context, filepath=None):
    """Store a fast fingerprint of the serialized CPM authoring state after import/save."""
    try:
        signature = _project_signature(context)
        if not signature:
            return False
        context.scene["cpmproject_saved_manifest"] = signature
        return True
    except Exception:
        context.scene["cpmproject_saved_manifest"] = ""
        return False


def project_is_dirty(context):
    """Compare current CPM geometry, actions, JSON, textures and properties to the saved fingerprint."""
    scene = context.scene
    if not any(obj.get("cpm_import_id") for obj in scene.objects):
        return False
    if scene.get("cpmproject_is_new", False) or not scene.get("cpmproject_last_filepath", ""):
        return True
    baseline = str(scene.get("cpmproject_saved_manifest", "") or "")
    if not baseline:
        return True
    try:
        return _project_signature(context) != baseline
    except Exception:
        # An invalid or unreadable project must never be silently discarded.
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
    last_index = len(preferences.recent_projects) - 1
    if last_index > 0:
        preferences.recent_projects.move(last_index, 0)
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

    working_scale: FloatProperty(
        name="Blender Working Scale",
        description="Display the new CPM model at this scale; export retains standard CPM dimensions",
        default=0.1,
        min=0.001,
        max=10.0,
        precision=3,
    )

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        layout = self.layout
        has_project = any(obj.get("cpm_import_id") for obj in context.scene.objects)
        if has_project and project_is_dirty(context):
            layout.label(text="The current CPM project has unsaved changes.", icon="ERROR")
            layout.label(text="Creating a new model will discard those changes.")
        layout.prop(self, "skin_type")
        layout.prop(self, "working_scale")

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
                context, filepath=path, import_uvs=True, import_textures=True,
                working_scale=self.working_scale)
            if "FINISHED" not in result:
                raise RuntimeError("CPM project initializer did not finish")
            current_import_id = str(scene.get("cpm_import_id", ""))
            _remove_previous_project(scene, previous, current_import_id)
            from . import texture_animation_tools
            texture_animation_tools.load_from_scene(scene)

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
        filepath = str(context.scene.get("cpmproject_last_filepath", "") or "")
        if not filepath:
            return bpy.ops.minecraft.export_cpmproject("INVOKE_DEFAULT")
        directory = os.path.dirname(filepath) or os.getcwd()
        if not os.path.isdir(directory):
            self.report({"WARNING"}, "The previous project folder is unavailable; choose a new save location")
            return bpy.ops.minecraft.export_cpmproject("INVOKE_DEFAULT")
        # Reuse the exact Export operator path so preview restoration, recent
        # history and the saved-state fingerprint are handled in one place.
        return bpy.ops.minecraft.export_cpmproject("EXEC_DEFAULT", filepath=filepath)



class CPMProjectLifecyclePanel(Panel):
    bl_label = "Project"
    bl_idname = "VIEW3D_PT_cpmproject_lifecycle"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_start"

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
        scene = context.scene
        previous = _capture_previous_project(scene)
        try:
            from . import import_cpmproject, texture_animation_tools
            result = import_cpmproject.load(
                context, filepath=filepath, import_uvs=True, import_textures=True)
            if "FINISHED" not in result:
                return result
            current_import_id = str(scene.get("cpm_import_id", ""))
            _remove_previous_project(scene, previous, current_import_id)
            scene["cpmproject_last_filepath"] = os.path.abspath(filepath)
            scene["cpmproject_name"] = os.path.basename(filepath)
            scene["cpmproject_is_new"] = False
            record_recent_project(context, filepath)
            texture_animation_tools.load_from_scene(scene)
            mark_project_clean(context)
            self.report({"INFO"}, "Opened " + os.path.basename(filepath))
            return result
        except Exception as exc:
            self.report({"ERROR"}, "Could not open recent CPM project: " + str(exc))
            return {"CANCELLED"}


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
