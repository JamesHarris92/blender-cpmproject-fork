import bpy
import json
import copy
import math
from bpy.types import Operator
from . import import_cpmproject
from .generator_common import _root_map, _base_data, _next_store_id, _new_cube, _v3
from .generator_template_common import _TEMPLATE_ROOTS, _template_document, _template_argument_values, _apply_template_values

class CPMApplyTemplate(Operator):
    bl_idname = 'minecraft.apply_cpm_template'
    bl_label = 'Generate / Regenerate Template'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(context.scene.get('cpm_template_selected'))

    def execute(self, context):
        scene = context.scene
        created = []
        try:
            url, template = _template_document(scene)
            cubes = template['cubes']
            if len(cubes) > 512:
                raise ValueError('Template exceeds the 512-cube safety limit')
            key = __import__('hashlib').sha256(url.encode('utf-8')).hexdigest()[:20]
            import_id = str(scene.get('cpm_import_id', ''))
            roots = _root_map(scene, import_id)
            root_ids = dict(_TEMPLATE_ROOTS)
            for root_name, root_num in (template.get('roots') or {}).items():
                root_ids[str(root_name).lower()] = int(root_num)
            root_by_num = {number: name for name, number in root_ids.items()}
            args = _template_argument_values(scene, url, template)
            tex_value = args.get('__tex', {})
            cube_objects = {}
            pending = list(enumerate(cubes))
            depth_by_id = {}
            skin_size = tuple(scene.get('cpm_skin_size', (64, 64)))
            while pending:
                progressed = False
                for cube_index, cube in list(pending):
                    if not isinstance(cube, dict):
                        raise ValueError('Template cube entries must be objects')
                    cube_id = 10000 + cube_index
                    parent_id = int(cube.get('parent', 0))
                    if parent_id >= 10000 and parent_id not in cube_objects:
                        continue
                    if parent_id < 10000:
                        root_name = root_by_num.get(parent_id)
                        parent = roots.get(root_name) if root_name else None
                        if parent is None:
                            raise ValueError('Template requires missing CPM root: ' + str(root_name or parent_id))
                        depth = 1
                    else:
                        parent = cube_objects[parent_id]
                        depth = depth_by_id[parent_id] + 1
                    if depth > 32:
                        raise ValueError('Template hierarchy exceeds 32 levels')
                    data = _apply_template_values(cube, args, tex_value)
                    size = data.get('size', {})
                    pos = data.get('pos', {})
                    offset = data.get('offset', {})
                    rotation = data.get('rotation', {})
                    vals = [size.get(k, 0) for k in ('x', 'y', 'z')] + [pos.get(k, 0) for k in ('x', 'y', 'z')] + [offset.get(k, 0) for k in ('x', 'y', 'z')] + [rotation.get(k, 0) for k in ('x', 'y', 'z')]
                    if any(not math.isfinite(float(v)) for v in vals):
                        raise ValueError('Template contains non-finite geometry values')
                    store_id = _next_store_id(scene)
                    src = _base_data('Template ' + str(template.get('name', 'Cube')) + ' ' + str(cube_id), store_id,
                        [pos.get(k, 0) for k in ('x', 'y', 'z')],
                        [offset.get(k, 0) for k in ('x', 'y', 'z')],
                        [size.get(k, 0) for k in ('x', 'y', 'z')],
                        (int(data.get('u', 0)), int(data.get('v', 0))), float(data.get('mcScale', 0)), int(data.get('textureSize', 1)) != 0)
                    src['rotation'] = {k: float(rotation.get(k, 0)) for k in ('x', 'y', 'z')}
                    src['scale'] = copy.deepcopy(data.get('scale', _v3((1, 1, 1))))
                    src['textureSize'] = int(data.get('textureSize', 1))
                    src['color'] = str(data.get('color', 'ffffff')).lstrip('#')
                    meta = data.get('data') if isinstance(data.get('data'), dict) else {}
                    src['hidden'] = bool(meta.get('hidden', False))
                    src['recolor'] = bool(meta.get('recolor', False))
                    src['glow'] = bool(meta.get('glow', False))
                    src['cpmTemplateKey'] = key
                    src['cpmTemplateCubeId'] = cube_id
                    src['cpmTemplateSource'] = copy.deepcopy(cube)
                    src['cpmTemplateArguments'] = copy.deepcopy(args)
                    obj = _new_cube(parent, src, skin_size, 'template')
                    obj['cpm_template_key'] = key
                    obj['cpm_template_cube_id'] = cube_id
                    obj['cpm_template_arguments'] = json.dumps(args, separators=(',', ':'))
                    obj.scale = tuple(float(src['scale'][k]) for k in ('x', 'y', 'z'))
                    obj['cpm_import_scale'] = list(obj.scale)
                    created.append(obj)
                    cube_objects[cube_id] = obj
                    depth_by_id[cube_id] = depth
                    pending.remove((cube_index, cube))
                    progressed = True
                if not progressed:
                    raise ValueError('Template contains a missing parent or cyclic cube hierarchy')
            # Staging succeeded; only now remove the prior generation for this URL.
            for old in list(scene.objects):
                if old in created:
                    continue
                if old.get('cpm_import_id') != import_id or not old.get('cpm_source_json'):
                    continue
                try:
                    old_source = json.loads(old['cpm_source_json'])
                except (TypeError, ValueError):
                    continue
                if old_source.get('cpmTemplateKey') == key:
                    bpy.data.objects.remove(old, do_unlink=True)
            scene['cpm_template_generation_summary'] = json.dumps({'url': url, 'key': key, 'cubes': len(created)}, separators=(',', ':'))
            self.report({'INFO'}, 'Generated {} CPM template cube(s)'.format(len(created)))
            return {'FINISHED'}
        except Exception as exc:
            for obj in reversed(created):
                if obj.name in bpy.data.objects:
                    bpy.data.objects.remove(obj, do_unlink=True)
            self.report({'ERROR'}, str(exc)[:240])
            return {'CANCELLED'}


class CPMRemoveTemplate(Operator):
    bl_idname = 'minecraft.remove_cpm_template_generation'
    bl_label = 'Remove Generated Template'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        url = str(context.scene.get('cpm_template_selected', ''))
        key = __import__('hashlib').sha256(url.encode('utf-8')).hexdigest()[:20]
        removed = 0
        for obj in list(context.scene.objects):
            if obj.get('cpm_template_key') == key:
                bpy.data.objects.remove(obj, do_unlink=True)
                removed += 1
                continue
            try:
                src = json.loads(obj.get('cpm_source_json', '{}'))
            except (TypeError, ValueError):
                continue
            if src.get('cpmTemplateKey') == key:
                bpy.data.objects.remove(obj, do_unlink=True)
                removed += 1
        self.report({'INFO'}, 'Removed {} generated template cube(s)'.format(removed))
        return {'FINISHED'} if removed else {'CANCELLED'}
