"""CPM 0.6.28 project/player settings editor and safety diagnostics."""
import bpy
import json
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, StringProperty
from bpy.types import Operator, Panel

SCALING_FIELDS = (
    ("eye_height", "Eye Height"), ("hitbox_width", "Hitbox Width"),
    ("hitbox_height", "Hitbox Height"), ("third_person", "Third Person"),
    ("view_bobbing", "View Bobbing"), ("motion", "Motion"),
    ("step_height", "Step Height"), ("flight_speed", "Flight Speed"),
    ("fall_damage", "Fall Damage"), ("reach", "Reach"),
    ("mining_speed", "Mining Speed"), ("attack_speed", "Attack Speed"),
    ("attack_knockback", "Attack Knockback"), ("attack_dmg", "Attack Damage"),
    ("defense", "Defense"), ("health", "Health"),
    ("mob_visibility", "Mob Visibility"), ("width", "Width"),
    ("height", "Height"), ("jump_height", "Jump Height"),
    ("projectile_dmg", "Projectile Damage"), ("explosion_dmg", "Explosion Damage"),
    ("knockback_resist", "Knockback Resistance"),
    ("safe_fall_distance", "Safe Fall Distance"),
)
VECTOR_FIELDS = (
    ("render_position", "Render Position"), ("render_rotation", "Render Rotation"),
    ("render_scale", "Render Scale"),
)
HAND_VECTOR_FIELDS = (
    ("left_position", "Left Hand Position"), ("left_rotation", "Left Hand Rotation"),
    ("left_scale", "Left Hand Scale"), ("right_position", "Right Hand Position"),
    ("right_rotation", "Right Hand Rotation"), ("right_scale", "Right Hand Scale"),
)


def _read_json_property(scene, key):
    raw = str(scene.get(key, "") or "")
    if not raw.strip():
        return {}
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError(key + " must contain a JSON object")
    return value


class CPMEditProjectSettings(Operator):
    """Edit the project properties loaded by CPM's PropertiesLoaderV1."""
    bl_idname = "minecraft.edit_cpm_project_settings"
    bl_label = "Edit CPM Project / Player Settings"
    bl_options = {"REGISTER", "UNDO"}

    __annotations__ = {
        "skin_type": EnumProperty(name="Skin Type", items=[
            ("default", "Classic", "Classic player arms"),
            ("slim", "Slim", "Slim player arms"),
        ], default="default"),
        "scaling": FloatProperty(name="Entity Scaling (0 = disabled)", default=0.0, min=0.0, max=10.0, precision=3),
        "remove_armor_offset": BoolProperty(name="Remove Armor Offset", default=True),
        "remove_bed_offset": BoolProperty(name="Remove Bed Offset", default=False),
        "enable_invis_glow": BoolProperty(name="Enable Invisible Glow", default=False),
        "hide_head_if_skull": BoolProperty(name="Hide Head If Skull", default=True),
        "model_id": StringProperty(name="Model ID", maxlen=256),
    }
    for _key, _label in SCALING_FIELDS:
        __annotations__["scale_" + _key] = FloatProperty(
            name=_label + " (0 = disabled)", default=0.0, min=0.0,
            max=4.0 if _key == "health" else 10.0, precision=3)
    for _key, _label in VECTOR_FIELDS:
        __annotations__["vector_" + _key] = FloatVectorProperty(name=_label, size=3, default=(0.0, 0.0, 0.0), precision=3)
    for _key, _label in HAND_VECTOR_FIELDS:
        __annotations__["hand_" + _key] = FloatVectorProperty(name=_label, size=3, default=(0.0, 0.0, 0.0), precision=3)

    def invoke(self, context, event):
        scene = context.scene
        self.skin_type = str(scene.get("cpm_skin_type", "default"))
        if self.skin_type not in {"default", "slim"}:
            self.skin_type = "default"
        self.scaling = float(scene.get("cpm_scaling", 0.0) or 0.0)
        self.remove_armor_offset = bool(scene.get("cpm_remove_armor_offset", True))
        self.remove_bed_offset = bool(scene.get("cpm_remove_bed_offset", False))
        self.enable_invis_glow = bool(scene.get("cpm_enable_invis_glow", False))
        self.hide_head_if_skull = bool(scene.get("cpm_hide_head_if_skull", True))
        self.model_id = str(scene.get("cpm_model_id", ""))
        try:
            scaling = _read_json_property(scene, "cpm_scaling_ex")
            hands = _read_json_property(scene, "cpm_first_person_hand")
        except (TypeError, ValueError) as exc:
            self.report({"ERROR"}, "Cannot open settings: " + str(exc))
            return {"CANCELLED"}
        for key, _label in SCALING_FIELDS:
            try:
                setattr(self, "scale_" + key, float(scaling.get(key, 0.0) or 0.0))
            except (TypeError, ValueError, OverflowError):
                setattr(self, "scale_" + key, 0.0)
        for key, _label in VECTOR_FIELDS:
            value = scaling.get(key, {})
            setattr(self, "vector_" + key, tuple(float(value.get(axis, 0.0)) for axis in ("x", "y", "z")) if isinstance(value, dict) else (0.0, 0.0, 0.0))
        for key, _label in HAND_VECTOR_FIELDS:
            hand, field = key.split("_", 1)
            value = hands.get(hand, {}).get(field, {}) if isinstance(hands.get(hand, {}), dict) else {}
            setattr(self, "hand_" + key, tuple(float(value.get(axis, 0.0)) for axis in ("x", "y", "z")) if isinstance(value, dict) else (0.0, 0.0, 0.0))
        return context.window_manager.invoke_props_dialog(self, width=520)

    def draw(self, context):
        layout = self.layout
        box = layout.box()
        box.label(text="Player Model")
        box.prop(self, "skin_type")
        box.prop(self, "model_id")
        box.prop(self, "scaling")
        box.prop(self, "hide_head_if_skull")
        box.prop(self, "remove_armor_offset")
        box.prop(self, "remove_bed_offset")
        box.prop(self, "enable_invis_glow")
        box = layout.box()
        box.label(text="Extended Scaling — 0 disables an option")
        for key, label in SCALING_FIELDS:
            box.prop(self, "scale_" + key, text=label)
        box = layout.box()
        box.label(text="Render Transform")
        for key, label in VECTOR_FIELDS:
            box.prop(self, "vector_" + key, text=label)
        box = layout.box()
        box.label(text="First-Person Hand Transforms")
        for key, label in HAND_VECTOR_FIELDS:
            box.prop(self, "hand_" + key, text=label)

    def execute(self, context):
        scene = context.scene
        try:
            scaling = _read_json_property(scene, "cpm_scaling_ex")
            hands = _read_json_property(scene, "cpm_first_person_hand")
            for key, _label in SCALING_FIELDS:
                value = float(getattr(self, "scale_" + key))
                if key == "health" and value != 0.0 and value < 0.1:
                    raise ValueError("Health scaling must be 0 or at least 0.1")
                if value != 0.0 and value < 0.01:
                    raise ValueError(key + " must be 0 or at least 0.01")
                scaling[key] = value
            for key, _label in VECTOR_FIELDS:
                scaling[key] = dict(zip(("x", "y", "z"), [float(v) for v in getattr(self, "vector_" + key)]))
            for key, _label in HAND_VECTOR_FIELDS:
                hand, field = key.split("_", 1)
                hands.setdefault(hand, {})[field] = dict(zip(("x", "y", "z"), [float(v) for v in getattr(self, "hand_" + key)]))
            scene["cpm_skin_type"] = self.skin_type
            scene["cpm_scaling"] = float(self.scaling)
            scene["cpm_remove_armor_offset"] = bool(self.remove_armor_offset)
            scene["cpm_remove_bed_offset"] = bool(self.remove_bed_offset)
            scene["cpm_enable_invis_glow"] = bool(self.enable_invis_glow)
            scene["cpm_hide_head_if_skull"] = bool(self.hide_head_if_skull)
            scene["cpm_model_id"] = self.model_id.strip()
            scene["cpm_scaling_ex"] = json.dumps(scaling, separators=(",", ":"))
            scene["cpm_first_person_hand"] = json.dumps(hands, separators=(",", ":"))
        except (TypeError, ValueError, OverflowError) as exc:
            self.report({"ERROR"}, "Settings were not saved: " + str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, "CPM project/player settings updated")
        return {"FINISHED"}


def _walk_contains_animated(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in {"anim", "animatedtexs", "animatedtextures", "animated_texs"}:
                if child:
                    return True
            if _walk_contains_animated(child):
                return True
    elif isinstance(value, list):
        return any(_walk_contains_animated(item) for item in value)
    return False


class CPMRunSafetyChecks(Operator):
    """Run the CPM 0.6.28 MEDIUM/LOW/NONE safety-level checks where measurable."""
    bl_idname = "minecraft.run_cpm_safety_checks"
    bl_label = "Run CPM Safety Checks"
    bl_options = {"REGISTER"}

    def execute(self, context):
        scene = context.scene
        elements = [obj for obj in scene.objects if obj.get("cpm_import_id") and
                    ("cpm_root_index" in obj or "cpm_source_json" in obj)]
        image_names = set()
        skin_name = scene.get("cpmproject_skin_image")
        if skin_name:
            image_names.add(str(skin_name))
        try:
            sheet_names = json.loads(scene.get("cpm_texture_images", "{}"))
            if isinstance(sheet_names, dict):
                image_names.update(str(name) for name in sheet_names.values())
        except (TypeError, ValueError):
            pass
        images = [bpy.data.images.get(name) for name in image_names]
        images = [img for img in images if img is not None and img.size[0] > 0 and img.size[1] > 0]
        max_texture = max((max(int(img.size[0]), int(img.size[1])) for img in images), default=64)
        animated = False
        try:
            mapping = json.loads(scene.get("cpm_editable_json_files", "{}"))
        except (TypeError, ValueError):
            mapping = {}
        if isinstance(mapping, dict):
            for text_name in mapping.values():
                text = bpy.data.texts.get(text_name)
                if text is None:
                    continue
                try:
                    animated = animated or _walk_contains_animated(json.loads(text.as_string()))
                except (TypeError, ValueError):
                    continue
        source_name = scene.get("cpmproject_source_text")
        source_text = bpy.data.texts.get(str(source_name)) if source_name else None
        if source_text is not None:
            try:
                animated = animated or _walk_contains_animated(json.loads(source_text.as_string()))
            except (TypeError, ValueError):
                pass
        cube_count = len(elements)
        export_size = int(scene.get("cpm_export_size_kib", 0) or 0)
        checks = [
            ("Animated textures", "none" if not animated else "present",
             "MEDIUM requires none"),
            ("Largest texture dimension", str(max_texture) + " px",
             "MEDIUM ≤256 px; LOW ≤512 px"),
            ("Model element count", str(cube_count),
             "MEDIUM ≤256; LOW ≤1024"),
            ("Compressed project size", str(export_size) + " KiB" if export_size else "not exported yet",
             "MEDIUM ≤100 KiB; LOW ≤1024 KiB"),
        ]
        size_medium = export_size == 0 or export_size <= 100
        size_low = export_size == 0 or export_size <= 1024
        medium = (not animated and max_texture <= 256 and cube_count <= 256 and size_medium)
        low = (max_texture <= 512 and cube_count <= 1024 and size_low)
        level = "MEDIUM" if medium else "LOW" if low else "NONE"
        lines = [
            "CPM 0.6.28 SAFETY REPORT",
            "Profile: " + level,
            "Evaluated using CPM 0.6.28 SafetyLevel thresholds.",
            "Profile is provisional until the project has been exported at least once." if not export_size else "",
            "",
        ]
        for label, value, rule in checks:
            lines.append("{}: {} ({})".format(label, value, rule))
        lines += [
            "",
            "This report follows CPM's editor safety thresholds. Export size is measured from the add-on's last completed export.",
            "This is a project-editor safety estimate, not Minecraft runtime validation.",
        ]
        report = bpy.data.texts.get("CPM_Safety_Report") or bpy.data.texts.new("CPM_Safety_Report")
        report.clear()
        report.write("\n".join(lines))
        scene["cpm_safety_report_level"] = level
        self.report({"INFO"}, "CPM safety estimate: " + level + (" (export size pending)" if not export_size else ""))
        return {"FINISHED"}


class CPMProjectSettingsPanel(Panel):
    bl_label = "Project / Player Settings"
    bl_idname = "VIEW3D_PT_cpmproject_project_settings"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM"
    bl_parent_id = "VIEW3D_PT_cpmproject_tools"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        has_project = any(obj.get("cpm_import_id") for obj in scene.objects)
        layout.label(text="Project: " + ("Loaded" if has_project else "No CPM project"))
        layout.operator(CPMEditProjectSettings.bl_idname, icon="PREFERENCES")
        layout.operator(CPMRunSafetyChecks.bl_idname, icon="SHIELD")
        level = scene.get("cpm_safety_report_level")
        if level:
            layout.label(text="Last safety estimate: " + str(level) + " (size pending)")
        report = bpy.data.texts.get("CPM_Safety_Report")
        if report is not None:
            layout.label(text="Open Text Editor: CPM_Safety_Report", icon="TEXT")


CLASSES = (CPMEditProjectSettings, CPMRunSafetyChecks, CPMProjectSettingsPanel)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
