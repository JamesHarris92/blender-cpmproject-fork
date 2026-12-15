import bpy
import bmesh
import copy
import json
import math
from bpy.types import Operator
from bpy.props import EnumProperty
from . import import_cpmproject
from .generator_common import _source, _base_data, _next_store_id, _new_cube, _set_source

class CPMFillUV(Operator):
    bl_idname = 'minecraft.fill_cpm_uv'
    bl_label = 'Reset CPM Box UVs'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return any(o.type == 'MESH' and o.get('cpm_source_json') and 'cpm_root_index' not in o for o in context.selected_objects)

    def execute(self, context):
        skin_size = tuple(context.scene.get('cpm_skin_size', (64, 64)))
        count = 0
        for obj in context.selected_objects:
            if obj.type != 'MESH' or 'cpm_root_index' in obj or not obj.get('cpm_source_json'):
                continue
            data = _source(obj)
            if not data or 'size' not in data:
                continue
            size = [float(data['size'][k]) for k in ('x', 'y', 'z')]
            if isinstance(data.get('faceUV'), dict):
                import_cpmproject.process_faceuv(obj, data['faceUV'], skin_size)
            elif data.get('singleTex'):
                import_cpmproject.process_single_tex(obj, [data.get('u', 0), data.get('v', 0)], size,
                    skin_size, data.get('textureSize', 1), data.get('mcScale', 0))
            else:
                import_cpmproject.process_uv(obj, [data.get('u', 0), data.get('v', 0)], size,
                    skin_size, bool(data.get('mirror', False)))
            obj['cpm_uv_baseline'] = json.dumps([[round(float(v), 8) for v in loop.uv]
                for loop in obj.data.uv_layers.active.data], separators=(',', ':'))
            obj['cpm_face_visibility_baseline'] = json.dumps([not bool(p.hide) for p in obj.data.polygons], separators=(',', ':'))
            count += 1
        self.report({'INFO'}, 'Reset box UVs on {} CPM element(s)'.format(count))
        return {'FINISHED'} if count else {'CANCELLED'}


class CPMMirrorElements(Operator):
    bl_idname = 'minecraft.mirror_cpm_elements'
    bl_label = 'Mirror CPM Elements'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return any(o.type == 'MESH' and o.get('cpm_source_json') and 'cpm_root_index' not in o for o in context.selected_objects)

    def execute(self, context):
        scene = context.scene
        created = []
        for src in list(context.selected_objects):
            if src.type != 'MESH' or 'cpm_root_index' in src or not src.get('cpm_source_json'):
                continue
            data = _source(src)
            if not data or 'size' not in data:
                continue
            duplicate = src.copy()
            duplicate.data = src.data.copy()
            duplicate.name = 'Mirrored ' + str(data.get('name', src.name))
            context.collection.objects.link(duplicate)
            duplicate.parent = src.parent
            dup_data = copy.deepcopy(data)
            dup_data['storeID'] = _next_store_id(scene)
            dup_data['name'] = duplicate.name
            size = [float(data['size'][k]) for k in ('x', 'y', 'z')]
            dup_data['pos']['x'] = -float(data.get('pos', {}).get('x', 0.0))
            dup_data['offset']['x'] = -float(data.get('offset', {}).get('x', 0.0)) - size[0]
            rot = data.get('rotation', {})
            dup_data['rotation']['y'] = (360.0 - float(rot.get('y', 0.0))) % 360.0
            dup_data['rotation']['z'] = (360.0 - float(rot.get('z', 0.0))) % 360.0
            # CPM source Euler (x,y,z) maps to Blender (x,z,-y).
            duplicate.rotation_euler = (
                math.radians(float(rot.get('x', 0.0))),
                math.radians((360.0 - float(rot.get('z', 0.0))) % 360.0),
                math.radians(float(rot.get('y', 0.0)) % 360.0),
            )
            if not isinstance(dup_data.get('faceUV'), dict):
                dup_data['mirror'] = not bool(data.get('mirror', False))
                skin_size = tuple(scene.get('cpm_skin_size', (64, 64)))
                if dup_data.get('singleTex'):
                    import_cpmproject.process_single_tex(duplicate, [dup_data['u'], dup_data['v']], size,
                        skin_size, dup_data.get('textureSize', 1), dup_data.get('mcScale', 0))
                else:
                    import_cpmproject.process_uv(duplicate, [dup_data['u'], dup_data['v']], size,
                        skin_size, dup_data['mirror'])
            # Reflect local geometry and reverse winding so normals remain outward.
            for vertex in duplicate.data.vertices:
                vertex.co.x = -vertex.co.x
            bm = bmesh.new()
            bm.from_mesh(duplicate.data)
            bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
            bm.to_mesh(duplicate.data)
            bm.free()
            duplicate.data.update()
            if duplicate.parent is not None:
                duplicate.location.x = -float(src.location.x) - size[0]
            _set_source(duplicate, dup_data, 'mirrored')
            created.append(duplicate)
        self.report({'INFO'}, 'Created {} mirrored CPM element(s)'.format(len(created)))
        return {'FINISHED'} if created else {'CANCELLED'}


class CPMAddItemRenderer(Operator):
    bl_idname = 'minecraft.add_cpm_item_renderer'
    bl_label = 'Add Item Renderer Slot'
    bl_options = {'REGISTER', 'UNDO'}

    slot: EnumProperty(name='Item Renderer Slot', items=(
        ('left_hand', 'Left Hand', ''), ('right_hand', 'Right Hand', ''),
        ('head', 'Head', ''), ('any_slot', 'Any Slot', ''), ('tool_slot', 'Tool Slot', ''),
        ('left_shoulder', 'Left Shoulder', ''), ('right_shoulder', 'Right Shoulder', ''),
        ('api_slot', 'API Slot', ''),), default='right_hand')

    @classmethod
    def poll(cls, context):
        obj = context.view_layer.objects.active
        return bool(obj and obj.get('cpm_import_id') and ('cpm_root_index' in obj or obj.get('cpm_source_json')))

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        parent = context.view_layer.objects.active
        sid = _next_store_id(context.scene)
        data = _base_data('Item Renderer ' + self.slot, sid, (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0), 0, False)
        data['itemRenderer'] = self.slot
        obj = _new_cube(parent, data, tuple(context.scene.get('cpm_skin_size', (64, 64))), 'item_renderer')
        obj['cpm_item_renderer'] = self.slot
        self.report({'INFO'}, 'Added {} item renderer slot'.format(self.slot))
        return {'FINISHED'}


class CPMRepairAdditiveAnimations(Operator):
    bl_idname = 'minecraft.repair_cpm_additive_animations'
    bl_label = 'Repair Additive Animation Strips'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        changed = 0
        for obj in context.scene.objects:
            ad = obj.animation_data
            if not ad:
                continue
            for track in ad.nla_tracks:
                for strip in track.strips:
                    action = strip.action
                    if action is None or 'cpm_meta_additive' not in action:
                        continue
                    target = 'ADD' if bool(action.get('cpm_meta_additive')) else 'REPLACE'
                    if strip.blend_type != target:
                        strip.blend_type = target
                        changed += 1
        self.report({'INFO'}, 'Repaired {} CPM NLA strip(s)'.format(changed))
        return {'FINISHED'}
