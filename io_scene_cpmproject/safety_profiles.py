"""Blender-native global CPM safety profiles.

CPM's global/friend/player/server safety settings live in the user's client
configuration, not in a .cpmproject. This module maps the global profile into
Blender add-on preferences. Per-server and per-player overrides are deliberately
not fabricated in Blender, where there is no connected Minecraft identity.
"""
import bpy
from bpy.props import (
    BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty,
)
from bpy.types import AddonPreferences, Operator, Panel, PropertyGroup

_ADDON_ID = __package__.split(".")[0]

_BUILTIN_PROFILES = {
    "OFF": {
        "enable_model_loading": True,
        "enable_animated_textures": True,
        "max_texture_sheet_size": 8192,
        "max_link_size_kib": 262144,
        "max_cube_count": 2147483647,
    },
    "LOW": {
        "enable_model_loading": True,
        "enable_animated_textures": True,
        "max_texture_sheet_size": 512,
        "max_link_size_kib": 1024,
        "max_cube_count": 1024,
    },
    "MEDIUM": {
        "enable_model_loading": True,
        "enable_animated_textures": False,
        "max_texture_sheet_size": 256,
        "max_link_size_kib": 100,
        "max_cube_count": 256,
    },
    "HIGH": {
        "enable_model_loading": False,
        "enable_animated_textures": False,
        "max_texture_sheet_size": 0,
        "max_link_size_kib": 0,
        "max_cube_count": 0,
    },
}


class CPMRecentProject(PropertyGroup):
    name: StringProperty(name="Project Name", default="CPM Project")
    filepath: StringProperty(name="File Path", subtype="FILE_PATH")
    last_opened: StringProperty(name="Last Opened", default="")


class CPMSafetyProfile(PropertyGroup):
    name: StringProperty(name="Profile Name", default="Custom Profile")
    enable_model_loading: BoolProperty(name="Allow Model Loading", default=True)
    enable_animated_textures: BoolProperty(name="Allow Animated Textures", default=False)
    max_texture_sheet_size: IntProperty(
        name="Maximum Texture Dimension", default=256, min=0, max=8192,
        description="Maximum width or height in pixels; 0 blocks all textures")
    max_link_size_kib: IntProperty(
        name="Maximum Model Link Size (KiB)", default=100, min=0, max=262144,
        description="Maximum compressed model/link size in KiB")
    max_cube_count: IntProperty(
        name="Maximum Cube Count", default=256, min=0, max=2147483647,
        description="Maximum number of model elements; 0 blocks all elements")


class CPMSafetyPreferences(AddonPreferences):
    bl_idname = _ADDON_ID

    global_profile: EnumProperty(
        name="Global Safety Profile",
        items=[
            ("OFF", "Off", "No CPM safety restrictions"),
            ("LOW", "Low", "Permissive safety limits"),
            ("MEDIUM", "Medium", "CPM default safety limits"),
            ("HIGH", "High", "Strict profile; model loading disabled"),
            ("CUSTOM", "Custom", "Use an editable custom profile"),
        ],
        default="MEDIUM",
    )
    custom_profiles: CollectionProperty(type=CPMSafetyProfile)
    active_profile_index: IntProperty(default=0, min=0)
    recent_projects: CollectionProperty(type=CPMRecentProject)
    active_recent_index: IntProperty(default=0, min=0)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "global_profile")
        if self.global_profile == "CUSTOM":
            row = layout.row()
            row.template_list(
                "UI_UL_list", "cpm_safety_profiles",
                self, "custom_profiles", self, "active_profile_index", rows=3)
            col = row.column(align=True)
            col.operator(CPMAddSafetyProfile.bl_idname, text="", icon="ADD")
            col.operator(CPMRemoveSafetyProfile.bl_idname, text="", icon="REMOVE")
            profile = _active_profile(self)
            if profile is not None:
                _draw_profile_fields(layout, profile)
            else:
                layout.label(text="Add a custom profile to edit its limits", icon="INFO")
        else:
            values = _BUILTIN_PROFILES[self.global_profile]
            box = layout.box()
            box.label(text="CPM 0.6.28 Built-in Limits")
            box.label(text="Model loading: " + ("Allowed" if values["enable_model_loading"] else "Blocked"))
            box.label(text="Animated textures: " + ("Allowed" if values["enable_animated_textures"] else "Blocked"))
            box.label(text="Maximum texture dimension: {} px".format(values["max_texture_sheet_size"]))
            box.label(text="Maximum model link: {} KiB".format(values["max_link_size_kib"]))
            box.label(text="Maximum cube count: {}".format(values["max_cube_count"]))
            layout.operator(CPMAddSafetyProfile.bl_idname, text="Create Custom Profile", icon="ADD")
        from . import keymap_tools
        keymap_tools.draw_preferences(layout, context)


def _addon_preferences(context):
    addon = context.preferences.addons.get(_ADDON_ID)
    return addon.preferences if addon is not None else None


def _active_profile(preferences):
    profiles = preferences.custom_profiles
    index = preferences.active_profile_index
    if not profiles:
        return None
    if index >= len(profiles):
        preferences.active_profile_index = len(profiles) - 1
        index = preferences.active_profile_index
    return profiles[index]


def _draw_profile_fields(layout, profile):
    box = layout.box()
    box.prop(profile, "name")
    box.prop(profile, "enable_model_loading")
    box.prop(profile, "enable_animated_textures")
    box.prop(profile, "max_texture_sheet_size")
    box.prop(profile, "max_link_size_kib")
    box.prop(profile, "max_cube_count")


class CPMAddSafetyProfile(Operator):
    bl_idname = "minecraft.add_cpm_safety_profile"
    bl_label = "Add CPM Safety Profile"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        preferences = _addon_preferences(context)
        if preferences is None:
            self.report({"ERROR"}, "CPM add-on preferences are unavailable")
            return {"CANCELLED"}
        profile = preferences.custom_profiles.add()
        profile.name = "Custom Profile {}".format(len(preferences.custom_profiles))
        source = _BUILTIN_PROFILES.get(preferences.global_profile, _BUILTIN_PROFILES["MEDIUM"])
        for key, value in source.items():
            setattr(profile, key, value)
        preferences.active_profile_index = len(preferences.custom_profiles) - 1
        preferences.global_profile = "CUSTOM"
        return {"FINISHED"}


class CPMRemoveSafetyProfile(Operator):
    bl_idname = "minecraft.remove_cpm_safety_profile"
    bl_label = "Remove CPM Safety Profile"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        preferences = _addon_preferences(context)
        return preferences is not None and bool(preferences.custom_profiles)

    def execute(self, context):
        preferences = _addon_preferences(context)
        index = preferences.active_profile_index
        if not preferences.custom_profiles or index >= len(preferences.custom_profiles):
            return {"CANCELLED"}
        preferences.custom_profiles.remove(index)
        preferences.active_profile_index = min(
            index, max(0, len(preferences.custom_profiles) - 1))
        if not preferences.custom_profiles:
            preferences.global_profile = "MEDIUM"
        return {"FINISHED"}


class CPMSafetyProfilesPanel(Panel):
    bl_label = "Global Safety Profile"
    bl_idname = "VIEW3D_PT_cpmproject_safety_profiles"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "CPM Studio"
    bl_parent_id = "VIEW3D_PT_cpm_studio_export"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        preferences = _addon_preferences(context)
        if preferences is None:
            layout.label(text="Open Preferences to configure CPM safety", icon="INFO")
            return
        layout.prop(preferences, "global_profile", text="Profile")
        if preferences.global_profile == "CUSTOM":
            row = layout.row()
            row.template_list(
                "UI_UL_list", "cpm_safety_profiles",
                preferences, "custom_profiles",
                preferences, "active_profile_index", rows=2)
            col = row.column(align=True)
            col.operator(CPMAddSafetyProfile.bl_idname, text="", icon="ADD")
            col.operator(CPMRemoveSafetyProfile.bl_idname, text="", icon="REMOVE")
            profile = _active_profile(preferences)
            if profile is not None:
                _draw_profile_fields(layout, profile)
        else:
            values = _BUILTIN_PROFILES[preferences.global_profile]
            layout.label(text="Model loading: " + ("Allowed" if values["enable_model_loading"] else "Blocked"))
            layout.label(text="Animated textures: " + ("Allowed" if values["enable_animated_textures"] else "Blocked"))
            layout.label(text="Texture dimension: {} px".format(values["max_texture_sheet_size"]))
            layout.label(text="Model link: {} KiB".format(values["max_link_size_kib"]))
            layout.label(text="Cube count: {}".format(values["max_cube_count"]))
            layout.operator(CPMAddSafetyProfile.bl_idname, text="Create Custom Profile", icon="ADD")
        layout.label(text="Global Blender-side profile only; Minecraft server/player overrides are not applicable here.", icon="INFO")


CLASSES = (
    CPMRecentProject,
    CPMSafetyProfile,
    CPMSafetyPreferences,
    CPMAddSafetyProfile,
    CPMRemoveSafetyProfile,
    CPMSafetyProfilesPanel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
