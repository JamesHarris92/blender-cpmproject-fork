import bpy
import json
import copy
from bpy.types import Operator
from bpy.props import EnumProperty
from . import import_cpmproject
from .generator_template_common import _TEMPLATE_ROOTS
from .generator_template_common import _template_document
from .generator_common import _v3, _source

def _write_text_json(scene, archive_path, document):
    mapping = json.loads(scene.get('cpm_editable_json_files', '{}'))
    text_name = mapping.get(archive_path)
    block = bpy.data.texts.get(text_name) if text_name else None
    if block is None:
        block = bpy.data.texts.new('CPM_' + archive_path.replace('/', '_'))
    block.clear()
    block.write(json.dumps(document, ensure_ascii=False, indent=2))
    mapping[archive_path] = block.name
    scene['cpm_editable_json_files'] = json.dumps(mapping, separators=(',', ':'))
    return block


class CPMConvertSelectionToTemplate(Operator):
    bl_idname = 'minecraft.convert_cpm_selection_to_template'
    bl_label = 'Convert Selected Cubes to Local Template'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        selected = [o for o in context.selected_objects if o.type == 'MESH' and o.get('cpm_source_json') and 'cpm_root_index' not in o]
        if not selected:
            self.report({'ERROR'}, 'Select one or more imported CPM cubes')
            return {'CANCELLED'}
        included = set(selected)
        for obj in selected:
            parent = obj.parent
            while parent is not None and 'cpm_root_index' not in parent:
                if parent.get('cpm_source_json'):
                    included.add(parent)
                parent = parent.parent
        def _depth(obj):
            d, p = 0, obj.parent
            while p is not None and 'cpm_root_index' not in p:
                d += 1; p = p.parent
            return d
        ordered = sorted(included, key=lambda o: (_depth(o), o.name))
        id_map = {obj: 10000 + i for i, obj in enumerate(ordered)}
        root_num = dict(_TEMPLATE_ROOTS)
        template_roots = {}
        next_root_id = 10
        for root_obj in sorted((o for o in context.scene.objects if o.get('cpm_import_id') == str(context.scene.get('cpm_import_id', '')) and 'cpm_root_index' in o), key=lambda o: int(o.get('cpm_root_index', 0))):
            root_name = str(root_obj.get('cpm_root_id', '')).lower()
            if root_name and root_name not in root_num and root_name in import_cpmproject.cpm_root_model:
                if root_name not in template_roots:
                    template_roots[root_name] = next_root_id
                    root_num[root_name] = next_root_id
                    next_root_id += 1
        cubes = []
        for obj in ordered:
            src = _source(obj)
            if not src or 'size' not in src:
                continue
            parent = obj.parent
            if parent in id_map:
                parent_id = id_map[parent]
            else:
                root_name = str(parent.get('cpm_root_id', 'head')).lower() if parent else 'head'
                if root_name not in root_num:
                    raise ValueError('Cannot convert a cube under unsupported CPM root: ' + root_name)
                parent_id = root_num[root_name]
            data = {
                'id': id_map[obj], 'parent': parent_id,
                'pos': src.get('pos', _v3((0, 0, 0))), 'offset': src.get('offset', _v3((0, 0, 0))),
                'rotation': src.get('rotation', _v3((0, 0, 0))), 'size': src.get('size', _v3((1, 1, 1))),
                'scale': src.get('scale', _v3((1, 1, 1))), 'u': int(src.get('u', 0)), 'v': int(src.get('v', 0)),
                'color': str(src.get('color', 'ffffff')).lstrip('#'), 'mcScale': float(src.get('mcScale', 0)),
                'textureSize': int(src.get('textureSize', 1)),
                'data': {'hidden': bool(src.get('hidden', False)), 'recolor': bool(src.get('recolor', False)), 'glow': bool(src.get('glow', False))},
            }
            cubes.append(data)
        digest = __import__('hashlib').sha256((str(context.scene.get('cpm_import_id', '')) + '|'.join(o.name for o in ordered)).encode()).hexdigest()[:16]
        name = 'CPM_LOCAL_TEMPLATE_' + digest
        doc = {'name': 'Local CPM Template', 'desc': 'Converted from selected CPM elements', 'cubes': cubes, 'args': []}
        if template_roots:
            doc['roots'] = template_roots
        block = bpy.data.texts.get(name) or bpy.data.texts.new(name)
        block.clear(); block.write(json.dumps(doc, ensure_ascii=False, indent=2))
        url = 'blender://template/' + digest
        mapping = json.loads(context.scene.get('cpm_template_loaded', '{}'))
        mapping[url] = block.name
        context.scene['cpm_template_loaded'] = json.dumps(mapping, separators=(',', ':'))
        context.scene['cpm_template_selected'] = url
        context.scene['cpm_template_status'] = 'Created local template in Text datablock'
        for obj, cube_id in id_map.items():
            obj['cpm_template_cube_id'] = cube_id
        self.report({'INFO'}, 'Created local template with {} cube(s)'.format(len(cubes)))
        return {'FINISHED'}


class CPMAddTemplateArgument(Operator):
    bl_idname = 'minecraft.add_cpm_template_argument'
    bl_label = 'Add Template Argument'
    bl_options = {'REGISTER', 'UNDO'}

    name: bpy.props.StringProperty(name='Argument Name', default='MainTint')
    desc: bpy.props.StringProperty(name='Description', default='')
    kind: EnumProperty(name='Type', items=(('COLOR','Color',''),('TEX','Texture',''),('FLOAT1','Float 1',''),('FLOAT2','Float 2',''),('ANGLE','Angle',''),('BOOL','Boolean','')), default='COLOR')

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        try:
            url, doc = _template_document(context.scene)
            if any(a.get('name') == self.name for a in doc.get('args', [])):
                raise ValueError('An argument with that name already exists')
            defaults = {'COLOR': {'default': 'ffffff', 'name': self.name}, 'TEX': {'u': 0, 'v': 0, 'ts': 0},
                        'FLOAT1': {'default': 0.0, 'name': self.name}, 'FLOAT2': {'default': 0.0, 'name': self.name}, 'ANGLE': {'default': 0.0, 'name': self.name}, 'BOOL': {'default': False, 'name': self.name}}
            template_arg = {'name': self.name, 'desc': self.desc, 'type': self.kind.lower(),
                'elem_type': self.kind.lower(), 'data': defaults[self.kind]}
            doc.setdefault('args', []).append(template_arg)
            mapping = json.loads(context.scene.get('cpm_template_loaded', '{}'))
            block = bpy.data.texts[mapping[url]]; block.clear(); block.write(json.dumps(doc, ensure_ascii=False, indent=2))
            editable = json.loads(context.scene.get('cpm_editable_json_files', '{}'))
            settings_block = bpy.data.texts.get(editable.get('template_settings.json', ''))
            settings = json.loads(settings_block.as_string()) if settings_block else {'args': [], 'displayElems': [], 'texture': False}
            project_data = {'color': 'ffffff', 'name': self.name} if self.kind == 'COLOR' else copy.deepcopy(defaults[self.kind])
            settings.setdefault('args', []).append({'name': self.name, 'desc': self.desc,
                'type': self.kind.lower(), 'data': project_data, 'parts': []})
            if self.kind == 'TEX':
                settings['texture'] = True
            _write_text_json(context.scene, 'template_settings.json', settings)
            self.report({'INFO'}, 'Added {} template argument'.format(self.name))
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc)[:240]); return {'CANCELLED'}


class CPMAssignTemplateArgument(Operator):
    bl_idname = 'minecraft.assign_cpm_template_argument'
    bl_label = 'Assign Selected Cubes to Argument'
    bl_options = {'REGISTER', 'UNDO'}

    argument: bpy.props.StringProperty(name='Argument Name', default='MainTint')

    def invoke(self, context, event):
        try:
            _url_value, doc = _template_document(context.scene)
            names = [a.get('name','') for a in doc.get('args', [])]
            if names: self.argument = names[0]
        except Exception:
            pass
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        try:
            url, doc = _template_document(context.scene)
            arg = next((a for a in doc.get('args', []) if a.get('name') == self.argument), None)
            if arg is None: raise ValueError('Template argument not found')
            ids = [int(obj.get('cpm_store_id')) for obj in context.selected_objects if obj.get('cpm_store_id') is not None]
            if not ids: raise ValueError('Select CPM elements with storeIDs')
            mapping = json.loads(context.scene.get('cpm_editable_json_files', '{}'))
            settings_block = bpy.data.texts.get(mapping.get('template_settings.json', ''))
            settings = json.loads(settings_block.as_string()) if settings_block else {'args': [], 'displayElems': [], 'texture': False}
            project_arg = next((a for a in settings.get('args', []) if a.get('name') == self.argument), None)
            if project_arg is None:
                project_arg = {'name': self.argument, 'desc': arg.get('desc', ''), 'type': str(arg.get('elem_type', arg.get('type', 'color'))).lower(), 'data': {'color': 'ffffff', 'name': self.argument}, 'parts': []}
                settings.setdefault('args', []).append(project_arg)
            project_arg['parts'] = sorted(set(int(v) for v in project_arg.get('parts', [])).union(ids))
            _write_text_json(context.scene, 'template_settings.json', settings)
            self.report({'INFO'}, 'Assigned {} element(s)'.format(len(ids))); return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc)[:240]); return {'CANCELLED'}


class CPMMarkTemplateDisplay(Operator):
    bl_idname = 'minecraft.mark_cpm_template_display'
    bl_label = 'Mark / Unmark Display Elements'
    bl_options = {'REGISTER', 'UNDO'}

    mark: bpy.props.BoolProperty(name='Mark Selected as Display Elements', default=True)

    def execute(self, context):
        ids = [int(o.get('cpm_store_id')) for o in context.selected_objects if o.get('cpm_store_id') is not None]
        if not ids:
            self.report({'ERROR'}, 'Select CPM elements with storeIDs first'); return {'CANCELLED'}
        mapping = json.loads(context.scene.get('cpm_editable_json_files', '{}'))
        text_name = mapping.get('template_settings.json')
        block = bpy.data.texts.get(text_name) if text_name else None
        settings = json.loads(block.as_string()) if block else {'args': [], 'displayElems': []}
        current = set(int(v) for v in settings.get('displayElems', []))
        if self.mark: current.update(ids)
        else: current.difference_update(ids)
        settings['displayElems'] = sorted(current)
        _write_text_json(context.scene, 'template_settings.json', settings)
        self.report({'INFO'}, 'Updated {} display element(s)'.format(len(ids))); return {'FINISHED'}
