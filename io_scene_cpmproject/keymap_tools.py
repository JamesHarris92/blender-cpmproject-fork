"""Blender keymap bindings for CPM authoring operators.

Only CPM operations with a real Blender operator are bound. Minecraft-only
camera, mouse-gizmo and runtime shortcuts are intentionally not fabricated.
"""
import bpy

_KEYMAP_ITEMS = (
    ("minecraft.add_cpm_cube_element", "N", True, False, False, "Add CPM cube (Ctrl+N)"),
    ("minecraft.delete_cpm_element", "DEL", False, False, False, "Delete CPM element"),
    ("minecraft.toggle_cpm_element_visibility", "V", False, False, False, "Toggle CPM visibility"),
    ("minecraft.toggle_cpm_element_lock", "L", False, False, False, "Toggle CPM lock"),
    ("minecraft.center_cpm_element_pivot", "I", False, False, False, "Center CPM pivot"),
    ("minecraft.copy_cpm_animation_frame", "C", False, True, False, "Copy CPM animation frame (Alt+C)"),
    ("minecraft.paste_cpm_animation_frame", "V", False, True, False, "Paste CPM animation frame (Alt+V)"),
    ("minecraft.copy_cpm_animation_component", "C", True, False, False, "Copy CPM animation component (Ctrl+C)"),
    ("minecraft.paste_cpm_animation_component", "V", True, False, False, "Paste CPM animation component (Ctrl+V)"),
)

_addon_keymaps = []


def _register_keymaps():
    wm = bpy.context.window_manager
    if wm is None or wm.keyconfigs.addon is None:
        return False
    kc = wm.keyconfigs.addon
    km = kc.keymaps.get("3D View")
    if km is None:
        km = kc.keymaps.new(name="3D View", space_type="VIEW_3D")
    for operator_id, key, ctrl, alt, shift, _label in _KEYMAP_ITEMS:
        kmi = km.keymap_items.new(
            operator_id, key, "PRESS",
            ctrl=ctrl, alt=alt, shift=shift, head=True)
        _addon_keymaps.append((km, kmi))
    return True


def register():
    if _register_keymaps():
        return
    # Add-on enable may run with a restricted context or before a window exists.
    # A one-shot timer retries when Blender has a usable window manager.
    if not bpy.app.timers.is_registered(_register_keymaps):
        bpy.app.timers.register(_register_keymaps, first_interval=0.5)


def unregister():
    if bpy.app.timers.is_registered(_register_keymaps):
        bpy.app.timers.unregister(_register_keymaps)
    for km, kmi in reversed(_addon_keymaps):
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    _addon_keymaps.clear()


def draw_preferences(layout, context):
    layout.separator()
    layout.label(text="CPM Authoring Shortcuts")
    if not _addon_keymaps:
        layout.label(text="Keymaps activate when a Blender window is available", icon="INFO")
        return
    try:
        import rna_keymap_ui
        kc = context.window_manager.keyconfigs.user
        for km, kmi in _addon_keymaps:
            box = layout.box()
            box.label(text=kmi.idname)
            box.context_pointer_set("keymap", km)
            rna_keymap_ui.draw_kmi([], kc, km, kmi, box, 0)
    except (AttributeError, ImportError, RuntimeError):
        layout.label(text="Open Preferences > Keymap to edit CPM shortcuts", icon="INFO")
