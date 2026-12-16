import bpy
import json
import copy

_TEMPLATE_ROOTS = {'head': 0, 'body': 1, 'left_arm': 2, 'right_arm': 3, 'left_leg': 4, 'right_leg': 5}


def _template_document(scene):
    url = str(scene.get('cpm_template_selected', ''))
    mapping = json.loads(scene.get('cpm_template_loaded', '{}'))
    text_name = mapping.get(url)
    block = bpy.data.texts.get(text_name) if text_name else None
    if block is None:
        raise ValueError('Load or select a CPM template first')
    data = json.loads(block.as_string())
    if not isinstance(data, dict) or not isinstance(data.get('cubes'), list):
        raise ValueError('Selected template has no valid cube list')
    return url, data


def _template_argument_values(scene, url, template):
    values = json.loads(scene.get('cpm_template_argument_values', '{}')).get(url, {})
    result = {}
    for arg in template.get('args', []):
        name = str(arg.get('name', ''))
        kind = str(arg.get('type', '')).upper()
        stored = values.get(name, {})
        arg_data = arg.get('data', {}) if isinstance(arg.get('data', {}), dict) else {}
        if kind == 'TEX':
            result[name] = stored if isinstance(stored, dict) else {k: int(arg_data.get(k, 0) or 0) for k in ('u', 'v', 'ts')}
        else:
            value = stored.get('value') if isinstance(stored, dict) else stored
            if value is None:
                value = arg_data.get('default', arg_data.get('value'))
            result[name] = value
    if template.get('texture'):
        tex = values.get('__tex', {})
        result['__tex'] = tex if isinstance(tex, dict) else {'u': 0, 'v': 0, 'ts': 0}
    return result


def _apply_template_values(cube, args, tex_value):
    data = copy.deepcopy(cube)
    # CPM stores argument references as \${name}$ tokens anywhere in cube JSON.
    # Resolve all six CPM argument types recursively before generating Blender objects.
    replacements = {name: value for name, value in args.items() if name != "__tex"}
    def resolve(value):
        if isinstance(value, str) and value.startswith("\${") and value.endswith("}$"):
            return copy.deepcopy(replacements.get(value[2:-2], value))
        if isinstance(value, dict):
            return {key: resolve(item) for key, item in value.items()}
        if isinstance(value, list):
            return [resolve(item) for item in value]
        return value
    data = resolve(data)
    # CPM's special __tex argument offsets UVs and scales the cube's texture size.
    if isinstance(tex_value, dict):
        ts = int(tex_value.get("ts", 0) or 0)
        if ts:
            data["u"] = int(data.get("u", 0)) + int(tex_value.get("u", 0)) * ts
            data["v"] = int(data.get("v", 0)) + int(tex_value.get("v", 0)) * ts
            data["textureSize"] = int(data.get("textureSize", 1)) * ts
    return data
