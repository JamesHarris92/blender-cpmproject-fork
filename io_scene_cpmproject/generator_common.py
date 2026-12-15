"""CPM 0.6.28 generator and model utility parity tools.

Implementations are based on the upstream Generators.java routines. Generated
CPM elements are ordinary source-backed child elements so they survive export
and fresh-process import.
"""
import bpy
import bmesh
import json
import math
import copy
from bpy.types import Operator, Panel
from bpy.props import EnumProperty
from mathutils import Vector
from . import import_cpmproject

_ORIGINAL_PROCESS_CHILDREN = None


def _rehydrate_generated_properties(objects):
    for obj in objects:
        if not obj.get('cpm_source_json'):
            continue
        try:
            source = json.loads(obj['cpm_source_json'])
        except (TypeError, ValueError):
            continue
        if isinstance(source.get('cpmGeneratedKind'), str):
            obj['cpm_generated_kind'] = source['cpmGeneratedKind']
        if 'cpmTemplateKey' in source:
            obj['cpm_template_key'] = str(source['cpmTemplateKey'])
        if 'cpmTemplateCubeId' in source:
            obj['cpm_template_cube_id'] = int(source['cpmTemplateCubeId'])
        if 'cpmTemplateArguments' in source:
            obj['cpm_template_arguments'] = json.dumps(source['cpmTemplateArguments'], separators=(',', ':'))
        if 'cpmTemplateSource' in source:
            obj['cpm_template_source'] = json.dumps(source['cpmTemplateSource'], separators=(',', ':'))


def _wrapped_process_children(*args, **kwargs):
    result = _ORIGINAL_PROCESS_CHILDREN(*args, **kwargs)
    _rehydrate_generated_properties(result)
    return result


_ARMOR_ROOTS = (
    ('armor_helmet', 'Armor Helmet', ''),
    ('armor_body', 'Armor Body', ''),
    ('armor_left_arm', 'Armor Left Arm', ''),
    ('armor_right_arm', 'Armor Right Arm', ''),
    ('armor_leggings_body', 'Armor Leggings Body', ''),
    ('armor_left_leg', 'Armor Left Leg', ''),
    ('armor_right_leg', 'Armor Right Leg', ''),
    ('armor_left_foot', 'Armor Left Foot', ''),
    ('armor_right_foot', 'Armor Right Foot', ''),
)

_SKIN_PARTS = {
    'head': {'offset': [-4, -8, -4], 'size': [8, 8, 8], 'uv': [32, 0]},
    'body': {'offset': [-4, 0, -2], 'size': [8, 12, 4], 'uv': [16, 32]},
    'left_arm': {'offset': [-1, -2, -2], 'size': [4, 12, 4], 'uv': [48, 48]},
    'right_arm': {'offset': [-3, -2, -2], 'size': [4, 12, 4], 'uv': [40, 32]},
    'left_leg': {'offset': [-2, 0, -2], 'size': [4, 12, 4], 'uv': [0, 48]},
    'right_leg': {'offset': [-2, 0, -2], 'size': [4, 12, 4], 'uv': [0, 32]},
}


def _source(obj):
    try:
        value = json.loads(obj.get('cpm_source_json', '{}'))
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


def _v3(value):
    return {'x': float(value[0]), 'y': float(value[1]), 'z': float(value[2])}


def _next_store_id(scene):
    used = set()
    for obj in scene.objects:
        for key in ('cpm_store_id', 'cpm_root_store_id'):
            raw = obj.get(key)
            if raw is not None:
                try:
                    used.add(int(raw))
                except (TypeError, ValueError):
                    pass
    candidate = max(used, default=0) + 1
    while candidate in used:
        candidate += 1
    return candidate


def _set_source(obj, data, kind):
    data['cpmGeneratedKind'] = kind
    obj['cpm_source_json'] = json.dumps(data, separators=(',', ':'))
    obj['cpm_store_id'] = str(int(data['storeID']))
    obj['cpm_name'] = str(data.get('name', obj.name))
    obj['cpm_generated_kind'] = kind
    obj['cpm_show_in_editor'] = bool(data.get('show', True))
    obj['cpm_texture'] = bool(data.get('texture', True))
    obj['cpm_texture_size'] = int(data.get('textureSize', 1))
    obj['cpm_mesh_scale'] = [float(data.get('scale', {}).get(k, 1.0)) for k in ('x', 'y', 'z')]
    obj['cpm_rscale'] = [float(data.get('rscale', {}).get(k, 1.0)) for k in ('x', 'y', 'z')]
    obj['cpm_color'] = str(data.get('color', 'ffffff'))
    obj['cpm_glow'] = bool(data.get('glow', False))
    obj['cpm_recolor'] = bool(data.get('recolor', False))
    obj['cpm_hidden'] = bool(data.get('hidden', False))
    obj['cpm_single_tex'] = bool(data.get('singleTex', False))
    obj['cpm_extrude'] = bool(data.get('extrude', False))
    obj['cpm_locked'] = bool(data.get('locked', False))
    obj['cpm_name_color'] = int(data.get('nameColor', 0) or 0)
    obj['cpm_face_uv'] = json.dumps(data['faceUV']) if 'faceUV' in data else ''
    obj['cpm_item_renderer'] = str(data.get('itemRenderer', ''))
    obj['cpm_copy_transform'] = json.dumps(data['copyTransform']) if 'copyTransform' in data else ''
    obj['cpm_import_location'] = list(obj.location)
    obj['cpm_import_rotation'] = list(obj.rotation_euler)
    obj['cpm_import_scale'] = list(obj.scale)
    obj['cpm_mesh_baseline'] = import_cpmproject._cpm_mesh_signature(obj.data)
    obj['cpm_face_topology_baseline'] = json.dumps([list(p.vertices) for p in obj.data.polygons], separators=(',', ':'))
    obj['cpm_uv_baseline'] = json.dumps([[round(float(v), 8) for v in loop.uv] for loop in obj.data.uv_layers.active.data], separators=(',', ':')) if obj.data.uv_layers else ''
    obj['cpm_face_visibility_baseline'] = json.dumps([not bool(p.hide) for p in obj.data.polygons], separators=(',', ':'))


def _base_data(name, store_id, pos, offset, size, uv, mc_scale=0.0, texture=True):
    return {
        'name': name, 'storeID': int(store_id), 'pos': _v3(pos), 'offset': _v3(offset),
        'rotation': _v3((0, 0, 0)), 'size': _v3(size), 'u': int(uv[0]), 'v': int(uv[1]),
        'mirror': False, 'mcScale': float(mc_scale), 'texture': bool(texture),
        'textureSize': 1, 'show': True, 'scale': _v3((1, 1, 1)), 'rscale': _v3((1, 1, 1)),
        'color': 'ffffff', 'glow': False, 'recolor': False, 'hidden': False,
        'singleTex': False, 'extrude': False, 'locked': False, 'nameColor': 0,
    }


def _new_cube(parent, data, skin_size, kind):
    pos = [data['pos'][k] for k in ('x', 'y', 'z')]
    offset = [data['offset'][k] for k in ('x', 'y', 'z')]
    size = [data['size'][k] for k in ('x', 'y', 'z')]
    rot = [data['rotation'][k] for k in ('x', 'y', 'z')]
    cube = import_cpmproject.add_cube(pos, offset, rot, size, float(data.get('mcScale', 0)), data['name'])
    if data.get('faceUV'):
        import_cpmproject.process_faceuv(cube, data['faceUV'], skin_size)
    elif data.get('singleTex'):
        import_cpmproject.process_single_tex(cube, [data['u'], data['v']], size, skin_size, data.get('textureSize', 1), data.get('mcScale', 0))
    else:
        import_cpmproject.process_uv(cube, [data['u'], data['v']], size, skin_size, bool(data.get('mirror', False)))
    cube.parent = parent
    cube['cpm_import_id'] = str(parent.get('cpm_import_id', ''))
    _set_source(cube, data, kind)
    if parent.get('cpm_base_material'):
        base = bpy.data.materials.get(parent['cpm_base_material'])
        if base:
            mat = import_cpmproject.make_element_material(base, data, cube.name)
            if mat:
                cube.data.materials.append(mat)
    return cube


def _root_map(scene, import_id):
    roots = {}
    for obj in scene.objects:
        if obj.get('cpm_import_id') != import_id or 'cpm_root_index' not in obj:
            continue
        roots.setdefault(str(obj.get('cpm_root_id', '')).lower(), obj)
    return roots
