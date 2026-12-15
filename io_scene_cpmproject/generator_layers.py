import bpy
import copy
import math
from bpy.types import Operator
from bpy.props import EnumProperty
from . import import_cpmproject
from .generator_common import _ARMOR_ROOTS, _SKIN_PARTS, _source, _base_data, _next_store_id, _new_cube, _root_map, _set_source

class CPMGenerateSkinLayers(Operator):
    bl_idname = 'minecraft.generate_cpm_skin_layers'
    bl_label = 'Generate Vanilla Skin Layers'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return any('cpm_root_index' in o for o in context.scene.objects)

    def execute(self, context):
        scene = context.scene
        import_id = str(scene.get('cpm_import_id', ''))
        roots = _root_map(scene, import_id)
        skin_type = str(scene.get('cpm_skin_type', 'default')).lower()
        skin_size = tuple(scene.get('cpm_skin_size', (64, 64)))
        made = 0
        for part in ('head', 'body', 'left_arm', 'right_arm', 'left_leg', 'right_leg'):
            root = roots.get(part)
            if root is None:
                continue
            vals = copy.deepcopy(_SKIN_PARTS[part])
            if skin_type == 'slim' and part in ('left_arm', 'right_arm'):
                vals['size'][0] = 3
                vals['offset'][0] = -1 if part == 'left_arm' else -2
                vals['uv'] = [32, 48] if part == 'left_arm' else [40, 16]
            # The CPM source uses PlayerPartValues.u2/v2 and mcScale=0.25.
            data = _base_data('Generated skin layer ' + part, _next_store_id(scene),
                              (0, 0, 0), vals['offset'], vals['size'], vals['uv'], 0.25, True)
            data['textureSize'] = 1
            _new_cube(root, data, skin_size, 'skin_layer')
            made += 1
        self.report({'INFO'}, 'Generated {} vanilla skin layer(s)'.format(made))
        return {'FINISHED'} if made else {'CANCELLED'}


class CPMMakeSecondLayer(Operator):
    bl_idname = 'minecraft.make_cpm_second_layer'
    bl_label = 'Make 2nd Layer'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return any(o.get('cpm_source_json') and o.type == 'MESH' and 'cpm_root_index' not in o for o in context.selected_objects)

    def execute(self, context):
        scene = context.scene
        skin_size = tuple(scene.get('cpm_skin_size', (64, 64)))
        made = 0
        for src in list(context.selected_objects):
            if src.type != 'MESH' or 'cpm_root_index' in src or not src.get('cpm_source_json') or src.get('cpm_generated_kind') == 'second_layer':
                continue
            original = _source(src)
            if not original or 'size' not in original:
                continue
            size = [float(original['size'][k]) for k in ('x', 'y', 'z')]
            dx, dy, dz = (math.ceil(v) for v in size)
            texture_size = int(original.get('textureSize', 1))
            if original.get('singleTex'):
                if float(original.get('mcScale', 0)) == 0 and 0 in size:
                    width = dz if size[0] == 0 else dx if size[1] == 0 else dx
                else:
                    width = max(dx, dy, dz)
                width *= texture_size
            else:
                width = 2 * (dx + dz) * texture_size
            data = _base_data('Generated 2nd layer ' + str(original.get('name', src.name)),
                _next_store_id(scene), (0, 0, 0),
                [original['offset'][k] for k in ('x', 'y', 'z')], size,
                (int(original.get('u', 0)) + width, int(original.get('v', 0))),
                0.25, bool(original.get('texture', True)))
            data['textureSize'] = texture_size
            data['singleTex'] = bool(original.get('singleTex', False))
            if isinstance(original.get('faceUV'), dict):
                data['faceUV'] = copy.deepcopy(original['faceUV'])
                for face in data['faceUV'].values():
                    face_width = abs(float(face.get('sx', 0)) - float(face.get('ex', 0)))
                    face['sx'] = float(face.get('sx', 0)) + face_width
                    face['ex'] = float(face.get('ex', 0)) + face_width
            _new_cube(src, data, skin_size, 'second_layer')
            made += 1
        self.report({'INFO'}, 'Created {} CPM second-layer element(s)'.format(made))
        return {'FINISHED'} if made else {'CANCELLED'}



class CPMMakeArmorLayer(Operator):
    bl_idname = 'minecraft.make_cpm_armor_layer'
    bl_label = 'Make Armor Layer'
    bl_options = {'REGISTER', 'UNDO'}

    armor_root: EnumProperty(name='Armor Root', items=_ARMOR_ROOTS, default='armor_helmet')

    @classmethod
    def poll(cls, context):
        return any(o.get('cpm_source_json') and o.type == 'MESH' and 'cpm_root_index' not in o for o in context.selected_objects)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        scene = context.scene
        import_id = str(scene.get('cpm_import_id', ''))
        roots = _root_map(scene, import_id)
        armor_root = roots.get(self.armor_root)
        if armor_root is None:
            self.report({'ERROR'}, 'The selected CPM armor root is not present in this project')
            return {'CANCELLED'}
        skin_size = tuple(scene.get('cpm_skin_size', (64, 64)))
        root_defaults = import_cpmproject.cpm_root_model.get(self.armor_root)
        if root_defaults is None:
            self.report({'ERROR'}, 'No CPM root defaults are available for ' + self.armor_root)
            return {'CANCELLED'}
        made = 0
        for src in list(context.selected_objects):
            if src.type != 'MESH' or 'cpm_root_index' in src or not src.get('cpm_source_json'):
                continue
            # Build the selected element's normal-element ancestry from root to leaf.
            chain = []
            node = src
            while node is not None and 'cpm_root_index' not in node:
                if node.get('cpm_source_json'):
                    chain.append(node)
                node = node.parent
            if not chain:
                continue
            chain.reverse()
            parent = armor_root
            for index, original in enumerate(chain):
                original_data = _source(original)
                if not original_data:
                    break
                original_id = original_data.get('storeID')
                if original_id is None:
                    original_id = _next_store_id(scene)
                    original_data['storeID'] = int(original_id)
                    _set_source(original, original_data, original.get('cpm_generated_kind', 'source'))
                sid = _next_store_id(scene)
                is_leaf = index == len(chain) - 1
                size = [float(original_data['size'][k]) for k in ('x', 'y', 'z')] if is_leaf else [0, 0, 0]
                offset = [float(original_data['offset'][k]) for k in ('x', 'y', 'z')] if is_leaf else [0, 0, 0]
                uv = [int(original_data.get('u', 0)), int(original_data.get('v', 0))]
                data = _base_data(('Generated armor layer ' if is_leaf else 'Armor copy transform ') + str(original_data.get('name', original.name)),
                                  sid, (0, 0, 0), offset, size, uv,
                                  float(root_defaults.get('mcScale', 1.0)), is_leaf)
                data['copyTransform'] = {
                    'storeID': int(original_id), 'px': True, 'py': True, 'pz': True,
                    'rx': True, 'ry': True, 'rz': True, 'sx': True, 'sy': True,
                    'sz': True, 'cv': True, 'color': True, 'additive': False, 'multiply': 1.0,
                }
                if is_leaf:
                    data['textureSize'] = int(original_data.get('textureSize', 1))
                    data['mirror'] = bool(original_data.get('mirror', False))
                    data['singleTex'] = bool(original_data.get('singleTex', False))
                    data['faceUV'] = copy.deepcopy(original_data.get('faceUV')) if original_data.get('faceUV') else None
                    if data['faceUV'] is None:
                        data.pop('faceUV', None)
                    data['u'], data['v'] = uv
                    data['mcScale'] = float(root_defaults.get('mcScale', 1.0))
                new_obj = _new_cube(parent, data, skin_size, 'armor_layer' if is_leaf else 'armor_copy_transform')
                parent = new_obj
            made += 1
        self.report({'INFO'}, 'Created {} CPM armor-layer chain(s)'.format(made))
        return {'FINISHED'} if made else {'CANCELLED'}
