import zipfile
import array
import hashlib
import json
import bpy
import tempfile
import math
import copy
from mathutils import Vector
import os
import base64
import zlib

def _cpm_transform_for_export(obj, data_path):
    """Read original CPM transforms on channels currently overridden by preview drivers."""
    values = [float(value) for value in getattr(obj, data_path)]
    try:
        mask = json.loads(obj.get('cpm_copy_transform_driver_axes', '{}'))
        base = obj.get('cpm_copy_transform_base_' + data_path, [])
    except (TypeError, ValueError):
        return values
    axes = mask.get(data_path, []) if isinstance(mask, dict) else []
    try:
        if base is not None and len(base) == 3:
            for axis in range(3):
                if axis < len(axes) and axes[axis]:
                    values[axis] = float(base[axis])
    except (TypeError, ValueError):
        pass
    return values


def _cpm_mesh_signature(mesh):
    """Stable signature of imported cube geometry, excluding UV/material edits."""
    payload = (
        tuple(tuple(round(float(component), 8) for component in vertex.co) for vertex in mesh.vertices),
        tuple(tuple(int(index) for index in polygon.vertices) for polygon in mesh.polygons),
    )
    return hashlib.sha256(json.dumps(payload, separators=(',', ':')).encode('utf-8')).hexdigest()


def _image_pixel_hash(image):
    return hashlib.sha256(array.array('f', image.pixels[:]).tobytes()).hexdigest()


def _validate_export_archive(filepath):
    """Re-open and validate the completed temporary ZIP before atomic replacement."""
    with zipfile.ZipFile(filepath, 'r') as archive:
        seen = set()
        has_config = False
        for member in archive.infolist():
            if member.is_dir():
                continue
            name = member.filename
            normalized = name.replace(chr(92), '/')
            if (not name or '\\' in name or normalized.startswith('/')
                    or '\x00' in normalized or '..' in normalized.split('/')):
                raise ValueError('Unsafe path in exported CPM archive: ' + repr(name))
            if normalized in seen:
                raise ValueError('Duplicate path in exported CPM archive: ' + normalized)
            seen.add(normalized)
            if normalized == 'config.json':
                has_config = True
        if not has_config:
            raise ValueError('Exported CPM archive is missing config.json')
        try:
            config = json.loads(archive.read('config.json').decode('utf-8'))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ValueError('Exported CPM config.json is not valid JSON') from exc
        if not isinstance(config, dict) or config.get('version') != 1:
            raise ValueError('Exported CPM config.json has an unsupported version')
        if not isinstance(config.get('elements'), list):
            raise ValueError('Exported CPM config.json has no valid elements list')
        skin_size = config.get('skinSize')
        if not isinstance(skin_size, dict):
            raise ValueError('Exported CPM config.json has no valid skinSize')
        for axis in ('x', 'y'):
            try:
                dimension = float(skin_size[axis])
            except (KeyError, TypeError, ValueError):
                raise ValueError('Exported CPM skinSize dimensions must be positive')
            if not math.isfinite(dimension) or dimension <= 0:
                raise ValueError('Exported CPM skinSize dimensions must be positive and finite')


def _validate_project_setting_changes(original_config, current_config):
    """Validate edited CPM scaling and first-person transform settings."""
    def finite_vector(value, label):
        if not isinstance(value, dict) or any(
            axis not in value or not _is_finite_number(value.get(axis))
            for axis in ('x', 'y', 'z')
        ):
            raise ValueError(label + ' must be a finite x/y/z vector')

    def _is_finite_number(value):
        try:
            return math.isfinite(float(value))
        except (TypeError, ValueError):
            return False

    original_scaling = original_config.get('scaling', 0.0)
    current_scaling = current_config.get('scaling', 0.0)
    if current_scaling != original_scaling and current_scaling:
        if not _is_finite_number(current_scaling) or not 0.01 <= float(current_scaling) <= 10.0:
            raise ValueError('CPM entity scaling must be 0 or between 0.01 and 10')

    original_ex = original_config.get('scalingEx', {})
    current_ex = current_config.get('scalingEx', {})
    if not isinstance(current_ex, dict):
        raise ValueError('CPM scalingEx must be an object')
    if isinstance(original_ex, dict):
        for key, value in current_ex.items():
            if key not in ('eye_height', 'hitbox_width', 'hitbox_height', 'third_person',
                           'view_bobbing', 'motion', 'step_height', 'flight_speed',
                           'fall_damage', 'reach', 'mining_speed', 'attack_speed',
                           'attack_knockback', 'attack_dmg', 'defense', 'health',
                           'mob_visibility', 'width', 'height', 'jump_height',
                           'projectile_dmg', 'explosion_dmg', 'knockback_resist',
                           'safe_fall_distance'):
                continue
            if value == original_ex.get(key, 0.0) or value == 0:
                continue
            minimum, maximum = (0.1, 4.0) if key == 'health' else (0.01, 10.0)
            if not _is_finite_number(value) or not minimum <= float(value) <= maximum:
                raise ValueError('CPM scalingEx.' + key + ' must be 0 or between {} and {}'.format(minimum, maximum))
    for key in ('render_position', 'render_rotation', 'render_scale'):
        if key in current_ex:
            finite_vector(current_ex[key], 'CPM scalingEx.' + key)

    current_hand = current_config.get('firstPersonHand', {})
    if not isinstance(current_hand, dict):
        raise ValueError('CPM firstPersonHand must be an object')
    for hand in ('left', 'right'):
        hand_data = current_hand.get(hand, {})
        if not isinstance(hand_data, dict):
            raise ValueError('CPM firstPersonHand.' + hand + ' must be an object')
        for key in ('position', 'rotation', 'scale'):
            if key in hand_data:
                finite_vector(hand_data[key], 'CPM firstPersonHand.' + hand + '.' + key)


def _validate_copy_transform(value, object_name):
    if not isinstance(value, dict):
        raise ValueError('CPM copyTransform must be a JSON object on ' + object_name)
    if 'storeID' in value:
        if isinstance(value['storeID'], bool):
            raise ValueError('CPM copyTransform storeID must be an integer on ' + object_name)
        try:
            int(value['storeID'])
        except (TypeError, ValueError, OverflowError):
            raise ValueError('CPM copyTransform storeID must be an integer on ' + object_name)
    for key in ('px', 'py', 'pz', 'rx', 'ry', 'rz', 'sx', 'sy', 'sz', 'cv', 'color', 'r', 'additive'):
        if key in value and not isinstance(value[key], bool):
            raise ValueError('CPM copyTransform.' + key + ' must be a boolean on ' + object_name)
    if 'multiply' in value:
        try:
            multiplier = float(value['multiply'])
        except (TypeError, ValueError):
            raise ValueError('CPM copyTransform.multiply must be numeric on ' + object_name)
        if not math.isfinite(multiplier):
            raise ValueError('CPM copyTransform.multiply must be finite on ' + object_name)


def _validate_cpm_json_document(path, document):
    """Validate the structural contracts CPM's v1 document loaders expect."""
    def is_finite_number(value):
        try:
            return math.isfinite(float(value))
        except (TypeError, ValueError):
            return False

    if not isinstance(document, dict):
        raise ValueError('CPM document must contain a JSON object: ' + path)
    if path == 'description.json':
        camera = document.get('cam')
        if not isinstance(camera, dict):
            raise ValueError('description.json requires a cam object')
        for key in ('name', 'desc'):
            if key in document and not isinstance(document[key], str):
                raise ValueError('description.json ' + key + ' must be a string')
        if 'zoom' in camera and not is_finite_number(camera['zoom']):
            raise ValueError('description.json cam.zoom must be finite')
        if 'copyProt' in camera and not isinstance(camera['copyProt'], str):
            raise ValueError('description.json cam.copyProt must be a string')
        for key in ('look', 'pos'):
            if key in camera:
                vector = camera[key]
                if not isinstance(vector, dict) or any(
                    axis not in vector or not is_finite_number(vector.get(axis))
                    for axis in ('x', 'y', 'z')
                ):
                    raise ValueError('description.json cam.' + key + ' must be a finite x/y/z vector')
    elif path.startswith('tags/') and path.endswith('.json'):
        tags = document.get('tags')
        if not isinstance(tags, list):
            raise ValueError(path + ' requires a tags list')
        for tag in tags:
            if not isinstance(tag, dict):
                raise ValueError(path + ' tag entries must be objects')
            if 'id' in tag and not isinstance(tag['id'], str):
                raise ValueError(path + ' tag id must be a string')
            if not isinstance(tag.get('elements'), list):
                raise ValueError(path + ' tag elements must be a list')
    elif path == 'templates.json':
        templates = document.get('templates')
        if not isinstance(templates, list):
            raise ValueError('templates.json requires a templates list')
        for template in templates:
            if not isinstance(template, dict) or not isinstance(template.get('link'), str) or not isinstance(template.get('data'), dict):
                raise ValueError('templates.json entries require string link and object data fields')
    elif path == 'template_settings.json':
        args = document.get('args')
        display_elements = document.get('displayElems')
        if not isinstance(args, list) or not isinstance(display_elements, list):
            raise ValueError('template_settings.json requires args and displayElems lists')
        if 'texture' in document and not isinstance(document['texture'], bool):
            raise ValueError('template_settings.json texture must be a boolean')
        for store_id in display_elements:
            if isinstance(store_id, bool) or not isinstance(store_id, (int, float)) or not is_finite_number(store_id):
                raise ValueError('template_settings.json displayElems entries must be numeric storeIDs')
        for arg in args:
            if (not isinstance(arg, dict) or not isinstance(arg.get('name'), str)
                    or not isinstance(arg.get('desc'), str) or not isinstance(arg.get('type'), str)
                    or not isinstance(arg.get('data'), dict)):
                raise ValueError('template_settings.json argument entries are malformed')
            if 'parts' in arg:
                if not isinstance(arg['parts'], list):
                    raise ValueError('template_settings.json argument parts must be a list')
                for store_id in arg['parts']:
                    if isinstance(store_id, bool) or not isinstance(store_id, (int, float)) or not is_finite_number(store_id):
                        raise ValueError('template_settings.json argument parts must contain numeric storeIDs')
    elif path == 'anim_enc.json':
        if 'freeLayers' in document and not isinstance(document['freeLayers'], list):
            raise ValueError('anim_enc.json freeLayers must be a list')
        if 'defaultValues' in document and not isinstance(document['defaultValues'], dict):
            raise ValueError('anim_enc.json defaultValues must be an object')
    elif path.startswith('animations/') and path.endswith('.json'):
        if 'frames' in document and not isinstance(document['frames'], list):
            raise ValueError(path + ' frames must be a list')
        if 'duration' in document:
            if not is_finite_number(document['duration']) or float(document['duration']) < 0:
                raise ValueError(path + ' duration must be finite and non-negative')


def _sync_cpm_project_document_properties(scene, editable_json_files):
    """Write Scene-native description/tag/template edits into their source JSON docs."""
    def read_list_property(key, default):
        raw = scene.get(key)
        if raw is None:
            return default
        try:
            value = json.loads(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError('Invalid JSON in Scene property ' + key) from exc
        if not isinstance(value, list):
            raise ValueError('Scene property ' + key + ' must contain a JSON list')
        return value

    for path, text_name in editable_json_files.items():
        if path.startswith('animations/'):
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        try:
            document = json.loads(text_block.as_string())
        except (TypeError, ValueError) as exc:
            raise ValueError('Invalid JSON in Blender text datablock for ' + path) from exc
        if not isinstance(document, dict):
            continue
        changed = False
        if path == 'description.json':
            if 'cpm_description_name' in scene:
                document['name'] = str(scene['cpm_description_name']); changed = True
            if 'cpm_description_text' in scene:
                document['desc'] = str(scene['cpm_description_text']); changed = True
            camera = document.setdefault('cam', {})
            if not isinstance(camera, dict):
                camera = {}; document['cam'] = camera
            if 'cpm_description_copy_protection' in scene:
                camera['copyProt'] = str(scene['cpm_description_copy_protection']).lower(); changed = True
            if 'cpm_description_camera_zoom' in scene:
                camera['zoom'] = float(scene['cpm_description_camera_zoom']); changed = True
            for field in ('look', 'pos'):
                key = 'cpm_description_camera_' + field
                if key in scene:
                    vector = list(scene[key])
                    if len(vector) != 3 or not all(math.isfinite(float(v)) for v in vector):
                        raise ValueError(key + ' must contain three finite values')
                    camera[field] = dict(zip(('x', 'y', 'z'), [float(v) for v in vector])); changed = True
        elif path.startswith('tags/') and path.endswith('.json'):
            category = path.split('/')[-1][:-5]
            key = 'cpm_tags_' + category
            if key in scene:
                document['tags'] = read_list_property(key, []); changed = True
        elif path == 'templates.json' and 'cpm_templates' in scene:
            document['templates'] = read_list_property('cpm_templates', []); changed = True
        elif path == 'template_settings.json':
            if 'cpm_template_texture' in scene:
                document['texture'] = bool(scene['cpm_template_texture']); changed = True
            if 'cpm_template_args' in scene:
                document['args'] = read_list_property('cpm_template_args', []); changed = True
            if 'cpm_template_display_elements' in scene:
                document['displayElems'] = read_list_property('cpm_template_display_elements', []); changed = True
            # Object-level template markers are the editable representation of
            # CPM's displayElems and per-argument parts storeID references.
            imported_objects = [obj for obj in bpy.data.objects if obj.get('cpm_import_id', '') == str(scene.get('cpm_import_id', ''))]
            if any('cpm_template_element' in obj for obj in imported_objects):
                display_ids = []
                for obj in imported_objects:
                    if not bool(obj.get('cpm_template_element', False)):
                        continue
                    raw_id = obj.get('cpm_store_id', obj.get('cpm_root_store_id'))
                    try:
                        display_ids.append(int(raw_id))
                    except (TypeError, ValueError, OverflowError):
                        continue
                document['displayElems'] = display_ids; changed = True
            if any('cpm_template_arg_parts' in obj for obj in imported_objects):
                args = document.get('args', [])
                if isinstance(args, list):
                    for index, arg in enumerate(args):
                        if not isinstance(arg, dict) or 'parts' not in arg:
                            continue
                        part_ids = []
                        for obj in imported_objects:
                            try:
                                sid = int(obj.get('cpm_store_id', obj.get('cpm_root_store_id')))
                            except (TypeError, ValueError, OverflowError):
                                continue
                            if index in obj.get('cpm_template_arg_parts', []):
                                part_ids.append(sid)
                        arg['parts'] = part_ids
                    document['args'] = args; changed = True
        if changed:
            text_block.clear()
            text_block.write(json.dumps(document, separators=(',', ':')))


def _decode_archive_payload(entry, text_block):
    """Decode preserved archive payloads, supporting legacy uncompressed datablocks."""
    encoded = base64.b64decode(text_block.as_string(), validate=True)
    if entry.get('encoding') == 'zlib-base64-v1':
        return zlib.decompress(encoded)
    return encoded


alex_model = {
    'head': {
        'pos': [0, 0, 0],
        'size': [8, 8, 8],
        'offset': [0, -4, 0],
        'uv': {'x': 0, 'y': 0},
    },
    'body': {
        'pos': [0, 0, 0],
        'size': [8, 12, 4],
        'offset': [0, 6, 0],
        'uv': {'x': 16, 'y': 16},
    },
    'right_arm': {
        'pos': [-5, 2, 0],
        'size': [3, 12, 4],
        'offset': [-0.5, 4, 0],
        'uv': {'x': 5*8, 'y': 2*8},
    },
    'left_arm': {
        'pos': [5, 2, 0],
        'size': [3, 12, 4],
        'offset': [0.5, 4, 0],
        'uv': {'x': 32, 'y': 48},
    },
    'right_leg': {
        'pos': [-2, 12, 0],
        'size': [4, 12, 4],
        'offset': [0, 6, 0],
        'uv': {'x': 0, 'y': 16},
    },
    'left_leg': {
        'pos': [2, 12, 0],
        'size': [4, 12, 4],
        'offset': [0, 6, 0],
        'uv': {'x': 16, 'y': 48},
    },
}

data_template = {
  "removeBedOffset": False,
  "scaling": 0.0,
  "skinType": "slim",
  "textures": {
    "skin": {
      "customGridSize": False,
      "anim": []
    }
  },
  "enableInvisGlow": False,
  "hideHeadIfSkull": True,
  "elements": [
    {
      "disableVanillaAnim": False,
      "pos": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "nameColor": 0,
      "rotation": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "show": True,
      "name": "",
      "id": "head",
      "locked": False,
      "showInEditor": True,
      "dup": False
    },
    {
      "disableVanillaAnim": False,
      "pos": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "nameColor": 0,
      "rotation": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "show": True,
      "name": "",
      "id": "body",
      "locked": False,
      "showInEditor": True,
      "dup": False
    },
    {
      "disableVanillaAnim": False,
      "pos": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "nameColor": 0,
      "rotation": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "show": True,
      "name": "",
      "id": "left_arm",
      "locked": False,
      "showInEditor": True,
      "dup": False
    },
    {
      "disableVanillaAnim": False,
      "pos": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "nameColor": 0,
      "rotation": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "show": True,
      "name": "",
      "id": "right_arm",
      "locked": False,
      "showInEditor": True,
      "dup": False
    },
    {
      "disableVanillaAnim": False,
      "pos": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "nameColor": 0,
      "rotation": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "show": True,
      "name": "",
      "id": "left_leg",
      "locked": False,
      "showInEditor": True,
      "dup": False
    },
    {
      "disableVanillaAnim": False,
      "pos": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "nameColor": 0,
      "rotation": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "show": True,
      "name": "",
      "id": "right_leg",
      "locked": False,
      "showInEditor": True,
      "dup": False
    }
  ],
  "skinSize": {
    "x": 64,
    "y": 64
  },
  "version": 1,
  "removeArmorOffset": True,
  "scalingEx": {
    "mining_speed": 1.0,
    "hitbox_width": 1.0,
    "reach": 1.0,
    "attack_speed": 1.0,
    "jump_height": 1.0,
    "render_rotation": {
      "x": 0.0,
      "y": 0.0,
      "z": 0.0
    },
    "step_height": 1.0,
    "attack_knockback": 1.0,
    "defense": 1.0,
    "hitbox_height": 1.0,
    "fall_damage": 1.0,
    "attack_dmg": 1.0,
    "height": 1.0,
    "projectile_dmg": 1.0,
    "eye_height": 1.0,
    "third_person": 1.0,
    "motion": 1.0,
    "flight_speed": 1.0,
    "mob_visibility": 1.0,
    "knockback_resist": 1.0,
    "health": 1.0,
    "view_bobbing": 1.0,
    "explosion_dmg": 1.0,
    "safe_fall_distance": 1.0,
    "width": 1.0,
    "render_scale": {
      "x": 0.0,
      "y": 0.0,
      "z": 0.0
    },
    "render_position": {
      "x": 0.0,
      "y": 0.0,
      "z": 0.0
    }
  },
  "firstPersonHand": {
    "left": {
      "rotation": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "scale": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "position": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      }
    },
    "right": {
      "rotation": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "scale": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      },
      "position": {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0
      }
    }
  }
}

child_template = {
          "mirror": False,
          "mcScale": 0.0,
          "offset": {
            "x": 0.0,
            "y": -0.0,
            "z": -0.0
          },
          "color": "0",
          "hidden": False,
          "texture": True,
          "nameColor": 0,
          "rotation": {
            "x": 0.0,
            "y": 0.0,
            "z": 0.0
          },
          "show": True,
          "scale": {
            "x": 1.0,
            "y": 1.0,
            "z": 1.0
          },
          "textureSize": 1,
          "size": {
            "x": 1.0,
            "y": 1.0,
            "z": 1.0
          },
          "pos": {
            "x": 0.0,
            "y": 0.0,
            "z": 0.0
          },
          "u": 0,
          "singleTex": False,
          "v": 0,
          "extrude": False,
          "recolor": False,
          "name": "Head Origin",
          "locked": False,
          "glow": False
        }

def to_vec3(v):
    return { 'x': v[0], 'y': v[1], 'z': v[2] }

def zy(v):
    return [v[0], -v[2], v[1]]

def inv_zy(v):
    return [v[0], v[2], -v[1]]

def vec3_add(a, b):
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]

def vec3_sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]

def extract_face_uv(child_obj, skin_size):
    """Convert edited Blender cube UVs into CPM per-face UV rectangles."""
    order = ('west', 'south', 'east', 'north', 'down', 'up')
    face_rotations = (0, 0, 0, 0, 1, 3)
    uv_layer = child_obj.data.uv_layers.active
    if uv_layer is None or len(child_obj.data.polygons) != 6:
        return None
    result = {}
    for index, face in enumerate(child_obj.data.polygons):
        # Missing CPM per-face UV entries represent hidden faces.
        if bool(getattr(face, 'hide', False)):
            continue
        values = [uv_layer.data[face.loop_start + corner].uv for corner in range(4)]
        us = [float(value[0]) * skin_size[0] for value in values]
        vs = [(1.0 - float(value[1])) * skin_size[1] for value in values]
        min_u, max_u = min(us), max(us)
        min_v, max_v = min(vs), max(vs)
        # CPM's face rotation is relative to its fixed top/bottom face orientation.
        target = min(range(4), key=lambda i: abs(us[i] - max_u) + abs(vs[i] - min_v))
        rotation = ((target - face_rotations[index]) % 4) * 90
        result[order[index]] = {
            'sx': int(round(min_u)), 'sy': int(round(min_v)),
            'ex': int(round(max_u)), 'ey': int(round(max_v)),
            'rot': str(rotation), 'autoUV': False
        }
    return result


def add_child(child_obj, data, depth=0):
    if child_obj.type != 'MESH':
        raise ValueError('CPM export currently supports mesh cube children only: ' + child_obj.name)
    child_obj.update_from_editmode()
    mesh_baseline = child_obj.get('cpm_mesh_baseline', '')
    mesh_changed = bool(mesh_baseline and mesh_baseline != _cpm_mesh_signature(child_obj.data))
    if len(child_obj.data.vertices) != 8 or len(child_obj.data.polygons) != 6 or any(len(poly.vertices) != 4 for poly in child_obj.data.polygons):
        raise ValueError('Experimental vertex export requires the original eight-vertex, six-quad topology: ' + child_obj.name)
    if mesh_changed:
        # CPM stores cuboids, so fit the edited eight vertices to their local
        # axis-aligned bounds. This exports resized/offset cuboids, not arbitrary
        # warped geometry. Preserve the imported baseline center to calculate
        # the CPM position shift when vertices move asymmetrically.
        coords = [vertex.co.copy() for vertex in child_obj.data.vertices]
        mins = [min(v[axis] for v in coords) for axis in range(3)]
        maxs = [max(v[axis] for v in coords) for axis in range(3)]
        extents = [maxs[axis] - mins[axis] for axis in range(3)]
        center = [(mins[axis] + maxs[axis]) * 0.5 for axis in range(3)]
        baseline_center = list(child_obj.get('cpm_mesh_baseline_center', (0.0, 0.0, 0.0)))
        if len(baseline_center) != 3:
            baseline_center = [0.0, 0.0, 0.0]
        center_delta = Vector([center[i] - float(baseline_center[i]) for i in range(3)])
        rotated_delta = child_obj.rotation_euler.to_matrix() @ center_delta
        # Blender mesh axes are CPM X, -CPM Z, CPM Y.
        cpm_delta = [float(rotated_delta.x), float(rotated_delta.z), -float(rotated_delta.y)]
        original_size = child_data_size = None
        # Source JSON is loaded immediately below; size is applied after it.

    if any(mod.show_viewport for mod in child_obj.modifiers):
        raise ValueError('Apply or disable modifiers before CPM export: ' + child_obj.name)
    source_json = child_obj.get('cpm_source_json', '')
    try:
        child_data = json.loads(source_json) if source_json else copy.deepcopy(child_template)
    except (TypeError, ValueError):
        child_data = copy.deepcopy(child_template)
    if not isinstance(child_data, dict):
        child_data = copy.deepcopy(child_template)
    if mesh_changed:
        mc_scale = float(child_data.get('mcScale', 0.0) or 0.0)
        child_data['size'] = to_vec3([
            max(0.0, extents[0] - mc_scale),
            max(0.0, extents[2] - mc_scale),
            max(0.0, extents[1] - mc_scale),
        ])
        original_pos = child_data.get('pos', {})
        pos_values = [float(original_pos.get(k, 0.0)) for k in ('x', 'y', 'z')]
        child_data['pos'] = to_vec3([pos_values[i] + cpm_delta[i] for i in range(3)])
    # Children are rebuilt from the current Blender hierarchy below.
    had_children = 'children' in child_data
    child_data.pop('children', None)

    # Blender may suffix duplicate object names (for example, head.001).
    # Keep the original CPM name; Blender object names are not CPM identity.
    if 'cpm_name' in child_obj:
        child_data['name'] = str(child_obj['cpm_name'])
    if 'cpm_store_id' in child_obj:
        child_data['storeID'] = int(child_obj['cpm_store_id'])
    # Only rewrite fields that existed in the source node. This avoids inventing
    # default-valued CPM keys during a no-edit round trip.
    child_fields = (
        ('show', 'cpm_show_in_editor', bool),
        ('texture', 'cpm_texture', bool),
        ('textureSize', 'cpm_texture_size', int),
        ('color', 'cpm_color', str),
        ('glow', 'cpm_glow', bool),
        ('recolor', 'cpm_recolor', bool),
        ('hidden', 'cpm_hidden', bool),
        ('singleTex', 'cpm_single_tex', bool),
        ('extrude', 'cpm_extrude', bool),
        ('locked', 'cpm_locked', bool),
        ('nameColor', 'cpm_name_color', int),
    )
    child_defaults = {
        'show': True, 'texture': True, 'textureSize': 1, 'color': '0',
        'glow': False, 'recolor': False, 'hidden': False, 'singleTex': False,
        'extrude': False, 'locked': False, 'nameColor': 0,
    }
    for json_key, prop_key, convert in child_fields:
        if prop_key in child_obj:
            value = convert(child_obj[prop_key])
            # Preserve explicitly-present defaults, but also allow a user to add
            # a previously absent CPM property by changing it from its default.
            if json_key in child_data:
                # Keep the original JSON scalar type when its converted value
                # is unchanged (for example, numeric color values).
                try:
                    if value == convert(child_data[json_key]):
                        continue
                except (TypeError, ValueError):
                    pass
                child_data[json_key] = value
            elif value != child_defaults[json_key]:
                child_data[json_key] = value
    for json_key, prop_key in (('rscale', 'cpm_rscale'), ('scale', 'cpm_mesh_scale')):
        original = child_data.get(json_key, {})
        original_values = [float(original.get(k, 1.0)) for k in ('x', 'y', 'z')] if isinstance(original, dict) else [1.0, 1.0, 1.0]
        current_values = list(child_obj.get(prop_key, original_values))
        if len(current_values) != 3:
            raise ValueError('CPM {} must contain exactly three values on {}'.format(prop_key, child_obj.name))
        if any(abs(float(current_values[i]) - original_values[i]) > 1e-7 for i in range(3)):
            child_data[json_key] = to_vec3([float(value) for value in current_values])
    face_uv_json = child_obj.get('cpm_face_uv', '')
    if face_uv_json:
        try:
            child_data['faceUV'] = json.loads(face_uv_json)
        except (TypeError, ValueError):
            pass
    # Export UV edits only when the Blender UV map differs from the imported baseline.
    uv_layer = child_obj.data.uv_layers.active if child_obj.data.uv_layers else None
    uv_baseline = child_obj.get('cpm_uv_baseline', '')
    visibility_baseline = child_obj.get('cpm_face_visibility_baseline', '')
    uv_changed = False
    visibility_changed = False
    if uv_layer is not None and uv_baseline:
        current_uv = [[round(float(value), 8) for value in loop.uv] for loop in uv_layer.data]
        try:
            original_uv = json.loads(uv_baseline)
            uv_changed = current_uv != original_uv
        except (TypeError, ValueError):
            uv_changed = False
    if visibility_baseline:
        try:
            original_visibility = json.loads(visibility_baseline)
            current_visibility = [not bool(getattr(face, 'hide', False)) for face in child_obj.data.polygons]
            visibility_changed = current_visibility != original_visibility
        except (TypeError, ValueError):
            visibility_changed = False
    if uv_changed or visibility_changed:
        skin_size = data.get('skinSize', {})
        width = int(skin_size.get('x', 64)) if isinstance(skin_size, dict) else 64
        height = int(skin_size.get('y', 64)) if isinstance(skin_size, dict) else 64
        if width <= 0 or height <= 0:
            raise ValueError('CPM skinSize must be positive when exporting edited UVs')
        edited_face_uv = extract_face_uv(child_obj, (width, height))
        if edited_face_uv is not None:
            child_data['faceUV'] = edited_face_uv
    item_renderer = str(child_obj.get('cpm_item_renderer', '')).strip()
    if 'itemRenderer' in child_data or item_renderer:
        if item_renderer:
            allowed_item_renderers = {'left_hand', 'right_hand', 'head', 'any_slot', 'tool_slot',
                                      'left_shoulder', 'right_shoulder', 'api_slot'}
            original_item_renderer = str(child_data.get('itemRenderer', '')).strip()
            if original_item_renderer and item_renderer.lower() == original_item_renderer.lower():
                child_data['itemRenderer'] = original_item_renderer
            elif item_renderer.lower() in allowed_item_renderers:
                child_data['itemRenderer'] = item_renderer.lower()
            else:
                raise ValueError('Unsupported CPM itemRenderer slot on ' + child_obj.name + ': ' + item_renderer)
        else:
            child_data.pop('itemRenderer', None)
    copy_transform_json = child_obj.get('cpm_copy_transform', '')
    if 'copyTransform' in child_data or copy_transform_json:
        if copy_transform_json:
            try:
                parsed_copy_transform = json.loads(copy_transform_json)
                _validate_copy_transform(parsed_copy_transform, child_obj.name)
                child_data['copyTransform'] = parsed_copy_transform
            except (TypeError, ValueError):
                raise ValueError('Invalid CPM copyTransform JSON on ' + child_obj.name)
        else:
            child_data.pop('copyTransform', None)
    # Export object-level transform edits while retaining untouched CPM values.
    export_location = _cpm_transform_for_export(child_obj, 'location')
    imported_location = child_obj.get('cpm_import_location')
    if imported_location is not None and len(imported_location) == 3:
        delta = [export_location[i] - float(imported_location[i]) for i in range(3)]
        if any(abs(v) > 1e-6 for v in delta):
            original_pos = child_data.get('pos', {})
            original = [float(original_pos.get(k, 0.0)) for k in ('x', 'y', 'z')]
            child_data['pos'] = to_vec3([original[i] + v for i, v in enumerate(inv_zy(delta))])

    export_rotation = _cpm_transform_for_export(child_obj, 'rotation_euler')
    imported_rotation = child_obj.get('cpm_import_rotation')
    if imported_rotation is not None and len(imported_rotation) == 3:
        delta = [math.degrees(export_rotation[i] - float(imported_rotation[i])) for i in range(3)]
        if any(abs(v) > 1e-5 for v in delta):
            original = child_data.get('rotation', {})
            values = [float(original.get(k, 0.0)) for k in ('x', 'y', 'z')]
            child_data['rotation'] = to_vec3([values[i] + v for i, v in enumerate(inv_zy(delta))])

    imported_scale = child_obj.get('cpm_import_scale')
    if imported_scale is not None and len(imported_scale) == 3:
        export_scale = _cpm_transform_for_export(child_obj, 'scale')
        ratios = [export_scale[i] / float(imported_scale[i]) if abs(float(imported_scale[i])) > 1e-8 else 1.0 for i in range(3)]
        if any(abs(v - 1.0) > 1e-6 for v in ratios) and len(child_obj.children):
            raise ValueError('Scaling a CPM parent element with nested children is not yet supported; edit its explicit CPM scale properties instead: ' + child_obj.name)
        if any(abs(v - 1.0) > 1e-6 for v in ratios):
            original = child_data.get('size', {})
            values = [float(original.get(k, 0.0)) for k in ('x', 'y', 'z')]
            child_data['size'] = to_vec3([values[i] * ratios[j] for i, j in enumerate((0, 2, 1))])

    hidden_value = bool(child_obj.hide_get())
    if 'hidden' in child_data or hidden_value:
        child_data['hidden'] = hidden_value

    # These are not yet safely editable through the Blender mesh representation;
    # regenerating them on every export caused lossy round-trips.

    # children
    ordered_children = sorted(
        child_obj.children,
        key=lambda obj: (0, int(obj.get('cpm_index', 0))) if 'cpm_index' in obj else (1, obj.name)
    )
    if ordered_children or had_children:
        child_data['children'] = []
    for child in ordered_children:
        child_child_data = add_child(child, data, depth+1)
        if child_child_data is not None:
            child_data['children'].append(child_child_data)

    return child_data



def _cpm_action_signature(channelbag):
    payload = []
    for curve in sorted(channelbag.fcurves, key=lambda item: (item.data_path, item.array_index)):
        points = []
        for point in curve.keyframe_points:
            points.append([
                float(point.co.x), float(point.co.y), str(point.interpolation),
                float(point.handle_left.x), float(point.handle_left.y),
                float(point.handle_right.x), float(point.handle_right.y),
                str(point.handle_left_type), str(point.handle_right_type)
            ])
        payload.append([curve.data_path, curve.array_index, points])
    return hashlib.sha256(json.dumps(payload, separators=(',', ':')).encode('utf-8')).hexdigest()


def _cpm_curve_signature(curve):
    points = [
        [float(point.co.x), float(point.co.y), str(point.interpolation),
         float(point.handle_left.x), float(point.handle_left.y),
         float(point.handle_right.x), float(point.handle_right.y),
         str(point.handle_left_type), str(point.handle_right_type)]
        for point in curve.keyframe_points
    ]
    return hashlib.sha256(
        json.dumps(points, separators=(',', ':')).encode('utf-8')
    ).hexdigest()


def _export_cpm_animations(scene, editable_json_files):
    """Write edited Blender Action samples back into their CPM animation JSON documents."""
    action_map = {}
    channelbag_map = {}
    curve_maps = {}
    changed_actions = set()
    changed_curves_by_key = {}
    metadata_actions = {}
    active_import_id = str(scene.get('cpm_import_id', ''))
    for action in bpy.data.actions:
        if active_import_id and action.get('cpm_import_id', '') != active_import_id:
            continue
        archive_path = action.get('cpm_animation_file')
        store_id = action.get('cpm_animation_store_id')
        if not archive_path or store_id is None:
            continue
        key = (str(archive_path), str(store_id))
        action_map[key] = action
        metadata_actions.setdefault(str(archive_path), action)
        if not len(action.layers) or not len(action.layers[0].strips):
            continue
        slot_id = str(action.get('cpm_animation_slot', ''))
        slot = action.slots.get(slot_id) if slot_id else (action.slots[0] if len(action.slots) else None)
        if slot is None:
            continue
        channelbag = action.layers[0].strips[0].channelbag(slot)
        if channelbag is None:
            continue
        channelbag_map[key] = channelbag
        # Index each F-curve once. The frame/component loop below samples the
        # same small set of channels many times; repeated collection.find()
        # calls are avoidable overhead on large CPM projects.
        curve_maps[key] = {
            (curve.data_path, curve.array_index): curve
            for curve in channelbag.fcurves
        }
        try:
            baseline_curve_signatures = json.loads(action.get('cpm_animation_curve_signatures', '{}'))
        except (TypeError, ValueError):
            baseline_curve_signatures = {}
        if baseline_curve_signatures:
            changed_curves = {
                (curve.data_path, curve.array_index)
                for curve in channelbag.fcurves
                if baseline_curve_signatures.get(
                    '{}:{}'.format(curve.data_path, curve.array_index)
                ) != _cpm_curve_signature(curve)
            }
        elif action.get('cpm_animation_curve_signature') != _cpm_action_signature(channelbag):
            # Backward compatibility for Actions imported before per-curve baselines.
            changed_curves = {
                (curve.data_path, curve.array_index) for curve in channelbag.fcurves
            }
        else:
            changed_curves = set()
        if changed_curves:
            changed_actions.add(key)
            changed_curves_by_key[key] = changed_curves

    changed_store_ids_by_file = {}
    for archive_path, store_id in changed_actions:
        changed_store_ids_by_file.setdefault(archive_path, set()).add(store_id)

    fps = float(scene.render.fps) / max(float(scene.render.fps_base), 1e-8)
    exported = []
    for archive_path, text_name in editable_json_files.items():
        if not (archive_path.startswith('animations/') and archive_path.endswith('.json')):
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        try:
            animation = json.loads(text_block.as_string())
        except (TypeError, ValueError):
            continue
        frames = animation.get('frames') if isinstance(animation, dict) else None
        if not isinstance(frames, list) or not frames:
            continue
        duration_ms = max(0.0, float(animation.get('duration', 0) or 0))
        frame_count = len(frames)
        end_frame = 1.0 + (duration_ms / 1000.0) * fps
        if frame_count > 1 and end_frame <= 1.0:
            end_frame = float(frame_count)
        changed = 0
        metadata_changed = False
        metadata_action = metadata_actions.get(archive_path)
        if metadata_action is not None:
            for meta_key in ('name', 'additive', 'duration', 'priority', 'loop', 'interpolator', 'layerDefault', 'order', 'isProperty', 'group', 'command', 'layerControlled', 'maxValue', 'interpolateVal', 'mustFinish', 'hidden'):
                meta_prop = 'cpm_meta_' + meta_key
                if meta_prop in metadata_action:
                    meta_value = metadata_action[meta_prop]
                    if animation.get(meta_key, object()) != meta_value:
                        animation[meta_key] = meta_value
                        metadata_changed = True

        if not changed_store_ids_by_file.get(archive_path):
            if metadata_changed:
                text_block.clear()
                text_block.write(json.dumps(animation, separators=(',', ':')))
            exported.append({'file': archive_path, 'frames': frame_count, 'components': 0})
            continue

        for frame_index, frame_data in enumerate(frames):
            if not isinstance(frame_data, dict) or not isinstance(frame_data.get('components'), list):
                continue
            sample_frame = 1.0 if frame_count <= 1 else 1.0 + (end_frame - 1.0) * frame_index / (frame_count - 1)
            for component in frame_data['components']:
                if not isinstance(component, dict) or 'storeID' not in component:
                    continue
                try:
                    store_id = str(int(component['storeID']))
                except (TypeError, ValueError):
                    continue
                key = (archive_path, store_id)
                if key not in changed_actions:
                    continue
                action = action_map.get(key)
                channelbag = channelbag_map.get(key)
                if action is None or channelbag is None:
                    continue
                base_location = list(action.get('cpm_animation_base_location', (0.0, 0.0, 0.0)))
                base_rotation = list(action.get('cpm_animation_base_rotation', (0.0, 0.0, 0.0)))
                base_scale = list(action.get('cpm_animation_base_scale', (1.0, 1.0, 1.0)))

                action_curves = curve_maps.get(key, {})
                def sample(path, axis, fallback):
                    curve = action_curves.get((path, axis))
                    return float(curve.evaluate(sample_frame)) if curve is not None else float(fallback)

                changed_curves = changed_curves_by_key.get(key, set())
                old_pos = component.get('pos', {}) if isinstance(component.get('pos'), dict) else {}
                old_rot = component.get('rotation', {}) if isinstance(component.get('rotation'), dict) else {}
                old_scale = component.get('scale', {}) if isinstance(component.get('scale'), dict) else {}

                # Update only channels whose F-curves actually changed. This keeps
                # untouched CPM values byte/number stable when another channel in
                # the same Action is edited.
                pos_out = dict(old_pos)
                if ('location', 0) in changed_curves:
                    pos_out['x'] = sample('location', 0, base_location[0]) - base_location[0]
                if ('location', 1) in changed_curves:
                    pos_out['z'] = sample('location', 1, base_location[1]) - base_location[1]
                if ('location', 2) in changed_curves:
                    pos_out['y'] = -(sample('location', 2, base_location[2]) - base_location[2])
                if any(path == 'location' for path, _axis in changed_curves):
                    component['pos'] = pos_out

                rot_out = dict(old_rot)
                if ('rotation_euler', 0) in changed_curves:
                    rot_out['x'] = math.degrees(sample('rotation_euler', 0, base_rotation[0]) - base_rotation[0])
                if ('rotation_euler', 1) in changed_curves:
                    rot_out['z'] = math.degrees(sample('rotation_euler', 1, base_rotation[1]) - base_rotation[1])
                if ('rotation_euler', 2) in changed_curves:
                    rot_out['y'] = -math.degrees(sample('rotation_euler', 2, base_rotation[2]) - base_rotation[2])
                if any(path == 'rotation_euler' for path, _axis in changed_curves):
                    component['rotation'] = rot_out

                scale_out = dict(old_scale)
                for axis, axis_name in enumerate(('x', 'y', 'z')):
                    if ('scale', axis) in changed_curves:
                        value = sample('scale', axis, base_scale[axis])
                        scale_out[axis_name] = (
                            value / base_scale[axis]
                            if abs(base_scale[axis]) > 1e-8
                            else float(old_scale.get(axis_name, 1.0))
                        )
                if any(path == 'scale' for path, _axis in changed_curves):
                    component['scale'] = scale_out

                visibility_key = ('["cpm_anim_visible"]', 0)
                legacy_visibility_key = ('hide_viewport', 0)
                if visibility_key in changed_curves:
                    show_curve = action_curves.get(visibility_key)
                    if show_curve is not None:
                        component['show'] = bool(show_curve.evaluate(sample_frame) >= 0.5)
                elif legacy_visibility_key in changed_curves:
                    show_curve = action_curves.get(legacy_visibility_key)
                    if show_curve is not None:
                        component['show'] = bool(show_curve.evaluate(sample_frame) < 0.5)
                if ('["cpm_anim_color_rgb"]', 0) in changed_curves:
                    color_curve = action_curves.get(('["cpm_anim_color_rgb"]', 0))
                    if color_curve is not None:
                        rgb = int(round(color_curve.evaluate(sample_frame))) & 0xFFFFFF
                        component['color'] = format(rgb, 'x')
                changed += 1

        if changed or metadata_changed:
            text_block.clear()
            text_block.write(json.dumps(animation, separators=(',', ':')))
        exported.append({'file': archive_path, 'frames': frame_count, 'components': changed})

    encoding_name = editable_json_files.get('anim_enc.json')
    if encoding_name:
        text_block = bpy.data.texts.get(encoding_name)
        if text_block is not None:
            try:
                encoding = json.loads(text_block.as_string())
                if 'cpm_anim_free_layers' in scene:
                    encoding['freeLayers'] = json.loads(scene['cpm_anim_free_layers'])
                if 'cpm_anim_default_values' in scene:
                    encoding['defaultValues'] = json.loads(scene['cpm_anim_default_values'])
                text_block.clear()
                text_block.write(json.dumps(encoding, separators=(',', ':')))
            except (TypeError, ValueError):
                raise ValueError('Invalid CPM animation encoding settings')
    scene['cpm_animation_export_summary'] = json.dumps(exported, separators=(',', ':'))

def load(context,
         filepath,
         import_uvs = True,               # import face uvs
         import_textures = True,          # import textures into materials
         recenter_to_origin = True,       # recenter model to origin, overrides translate origin
         **kwargs):
    """Main export function"""

    if not filepath or not str(filepath).strip():
        raise ValueError('Choose a destination file before exporting the CPM project')
    filepath = os.path.abspath(os.path.expanduser(str(filepath)))
    destination_directory = os.path.dirname(filepath)
    if not os.path.isdir(destination_directory):
        raise OSError('The selected export folder does not exist: ' + destination_directory)
    cpmproject_file = tempfile.NamedTemporaryFile(dir=destination_directory, suffix='.cpmproject', delete=False)
    cpmproject_file.close()

    skin_temp_path = None
    extra_temp_paths = []
    try:

        with zipfile.ZipFile(cpmproject_file.name, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zip_file:

            # Restore untouched project assets byte-for-byte before writing edited data.
            scene = bpy.context.scene
            try:
                archive_entries = json.loads(scene.get('cpmproject_archive_entries', '[]'))
            except (TypeError, ValueError):
                archive_entries = []
            for entry in archive_entries:
                if not isinstance(entry, dict):
                    continue
                archive_path = entry.get('path', '')
                normalized = archive_path.replace(chr(92), '/')
                text_block = bpy.data.texts.get(entry.get('text', ''))
                known_texture_paths = ('skin.png', 'list_icon.png', 'cape.png', 'elytra.png', 'armor1.png', 'armor2.png')
                try:
                    imported_texture_map = json.loads(scene.get('cpm_texture_images', '{}'))
                except (TypeError, ValueError):
                    imported_texture_map = {}
                try:
                    editable_json_files = json.loads(scene.get('cpm_editable_json_files', '{}'))
                except (TypeError, ValueError):
                    editable_json_files = {}
                icon_image_name = scene.get('cpm_desc_icon_image', '')
                icon_is_editable = archive_path == 'desc_icon.png' and bool(icon_image_name) and bpy.data.images.get(icon_image_name) is not None
                icon_removed = archive_path == 'desc_icon.png' and bool(scene.get('cpm_desc_icon_removed', False))
                if (not archive_path or archive_path in ('config.json', 'skin.png') or archive_path in editable_json_files
                        or icon_removed
                        or icon_is_editable
                        or (archive_path in known_texture_paths and archive_path[:-4].replace('_', '') in [k.replace('_', '') for k in imported_texture_map])
                        or archive_path.startswith('/') or '..' in normalized.split('/') or text_block is None):
                    continue
                try:
                    zip_file.writestr(archive_path, _decode_archive_payload(entry, text_block))
                except (ValueError, TypeError):
                    raise ValueError('Could not restore preserved CPM archive entry: ' + archive_path)

            # texture
            skin_name = bpy.context.scene.get('cpmproject_skin_image', None)
            skin = bpy.data.images.get(skin_name) if skin_name else (None if skin_name == '' else bpy.data.images.get('skin.png'))

            # Reuse the imported config so unknown CPM fields survive round trips.
            source_text_name = bpy.context.scene.get('cpmproject_source_text', 'CPMProject_Source_Config')
            source_text = bpy.data.texts.get(source_text_name)
            source_config = source_text.as_string() if source_text else ''
            try:
                data = json.loads(source_config) if source_config else copy.deepcopy(data_template)
            except (TypeError, ValueError):
                data = copy.deepcopy(data_template)
            if not isinstance(data, dict) or not isinstance(data.get('elements'), list):
                data = copy.deepcopy(data_template)
            if not isinstance(data.get('skinSize'), dict):
                data['skinSize'] = {'x': 64, 'y': 64}

            # CPM 0.6.28 limits editable texture sheets to 8192 pixels per
            # dimension. Validate every loaded sheet and never silently resize.
            from . import texture_sheet_tools
            texture_sheet_tools.validate_and_update_config(scene, data)

            # Export editable project-wide settings from Scene custom properties.
            scene = bpy.context.scene
            skin_type = str(scene.get('cpm_skin_type', data.get('skinType', 'default')))
            if 'skinType' in data or skin_type != 'default':
                data['skinType'] = skin_type
            original_scaling = data.get('scaling', 0.0)
            current_scaling = float(scene.get('cpm_scaling', original_scaling) or 0.0)
            if 'scaling' in data or abs(current_scaling - float(original_scaling or 0.0)) > 1e-7:
                data['scaling'] = current_scaling
            remove_bed_offset = bool(scene.get('cpm_remove_bed_offset', data.get('removeBedOffset', False)))
            if 'removeBedOffset' in data or remove_bed_offset:
                data['removeBedOffset'] = remove_bed_offset
            default_remove_armor_offset = not any(bool(element.get('dup', False)) for element in data['elements'])
            remove_armor_offset = bool(scene.get('cpm_remove_armor_offset', data.get('removeArmorOffset', default_remove_armor_offset)))
            if 'removeArmorOffset' in data or remove_armor_offset != default_remove_armor_offset:
                data['removeArmorOffset'] = remove_armor_offset
            enable_invis_glow = bool(scene.get('cpm_enable_invis_glow', data.get('enableInvisGlow', False)))
            if 'enableInvisGlow' in data or enable_invis_glow:
                data['enableInvisGlow'] = enable_invis_glow
            hide_head_if_skull = bool(scene.get('cpm_hide_head_if_skull', data.get('hideHeadIfSkull', True)))
            if 'hideHeadIfSkull' in data or not hide_head_if_skull:
                data['hideHeadIfSkull'] = hide_head_if_skull
            original_model_id = data.get('modelId')
            model_id = str(scene.get('cpm_model_id', original_model_id or ''))
            if model_id:
                data['modelId'] = model_id
            elif 'modelId' in data and str(original_model_id or ''):
                # An empty editable Scene value means the user intentionally cleared it.
                data.pop('modelId', None)
            for scene_key, config_key in (('cpm_scaling_ex', 'scalingEx'), ('cpm_first_person_hand', 'firstPersonHand')):
                raw = str(scene.get(scene_key, '') or '')
                if raw.strip():
                    try:
                        parsed = json.loads(raw)
                    except (TypeError, ValueError) as exc:
                        raise ValueError('Invalid JSON in Blender Scene property ' + scene_key) from exc
                    if not isinstance(parsed, dict):
                        raise ValueError('Blender Scene property ' + scene_key + ' must contain a JSON object')
                    if config_key in data or parsed:
                        data[config_key] = parsed
                    else:
                        data.pop(config_key, None)
                elif config_key in data:
                    data.pop(config_key, None)

            _validate_project_setting_changes(
                source_config and json.loads(source_config) or {},
                data
            )

            textures = data.get('textures', {})
            texture_settings = textures.get('skin', {}) if isinstance(textures, dict) else {}
            custom_grid = bool(texture_settings.get('customGridSize', False)) if isinstance(texture_settings, dict) else False
            if skin is not None and (skin.size[0] > 8192 or skin.size[1] > 8192):
                raise ValueError('CPM texture images cannot exceed 8192 pixels per dimension')
            if skin is not None and not custom_grid:
                # CPM uses the image dimensions as its UV grid unless customGridSize is enabled.
                data['skinSize'] = {'x': int(skin.size[0]), 'y': int(skin.size[1])}
            elif skin is not None and custom_grid:
                grid = data['skinSize']
                if grid.get('x', 0) <= 0 or grid.get('y', 0) <= 0:
                    raise ValueError('CPM custom UV grid dimensions must be positive')
                image_ratio = float(skin.size[0]) / float(skin.size[1])
                grid_ratio = float(grid['x']) / float(grid['y'])
                if abs(image_ratio - grid_ratio) > 0.0001:
                    raise ValueError('CPM custom UV grid and texture image must have matching aspect ratios')

            if skin is None:
                for entry in archive_entries:
                    if isinstance(entry, dict) and entry.get('path') == 'skin.png':
                        text_block = bpy.data.texts.get(entry.get('text', ''))
                        if text_block is not None:
                            zip_file.writestr('skin.png', _decode_archive_payload(entry, text_block))
                        break

            if skin is not None:
                # If the image is untouched, restore the original PNG bytes exactly.
                # For edits, use Image.save() rather than save_render(): save_render
                # applies scene color management and changes texture pixel values.
                original_skin = None
                baseline_hash = scene.get('cpm_skin_pixel_hash', '')
                if baseline_hash and _image_pixel_hash(skin) == baseline_hash:
                    for entry in archive_entries:
                        if isinstance(entry, dict) and entry.get('path') == 'skin.png':
                            text_block = bpy.data.texts.get(entry.get('text', ''))
                            if text_block is not None:
                                original_skin = _decode_archive_payload(entry, text_block)
                            break
                if original_skin is not None:
                    zip_file.writestr('skin.png', original_skin)
                else:
                    skin_file = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
                    skin_temp_path = skin_file.name
                    skin_file.close()
                    original_skin_path = skin.filepath_raw
                    original_skin_format = skin.file_format
                    try:
                        skin.filepath_raw = skin_file.name
                        skin.file_format = 'PNG'
                        skin.save()
                        zip_file.write(skin_file.name, 'skin.png')
                    finally:
                        skin.filepath_raw = original_skin_path
                        skin.file_format = original_skin_format

            try:
                imported_texture_map = json.loads(scene.get('cpm_texture_images', '{}'))
            except (TypeError, ValueError):
                imported_texture_map = {}
            try:
                texture_pixel_hashes = json.loads(scene.get('cpm_texture_pixel_hashes', '{}'))
            except (TypeError, ValueError):
                texture_pixel_hashes = {}
            for sheet_name, image_name in imported_texture_map.items():
                if sheet_name == 'skin':
                    continue
                image = bpy.data.images.get(image_name)
                if image is None:
                    continue
                original_payload = None
                if texture_pixel_hashes.get(sheet_name) and _image_pixel_hash(image) == texture_pixel_hashes[sheet_name]:
                    for entry in archive_entries:
                        if isinstance(entry, dict) and entry.get('path') == sheet_name + '.png':
                            text_block = bpy.data.texts.get(entry.get('text', ''))
                            if text_block is not None:
                                original_payload = _decode_archive_payload(entry, text_block)
                            break
                if original_payload is not None:
                    zip_file.writestr(sheet_name + '.png', original_payload)
                else:
                    temp = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
                    temp_path = temp.name
                    temp.close()
                    extra_temp_paths.append(temp_path)
                    original_image_path = image.filepath_raw
                    original_image_format = image.file_format
                    try:
                        image.filepath_raw = temp_path
                        image.file_format = 'PNG'
                        image.save()
                        zip_file.write(temp_path, sheet_name + '.png')
                    finally:
                        image.filepath_raw = original_image_path
                        image.file_format = original_image_format

            # Write editable CPM JSON documents back to their original archive paths.
            try:
                editable_json_files = json.loads(scene.get('cpm_editable_json_files', '{}'))
            except (TypeError, ValueError):
                editable_json_files = {}
            # Convert edited Blender Actions back into CPM animation frames.
            _export_cpm_animations(scene, editable_json_files)
            _sync_cpm_project_document_properties(scene, editable_json_files)
            for archive_path, text_name in editable_json_files.items():
                text_block = bpy.data.texts.get(text_name)
                if text_block is None:
                    continue
                payload_text = text_block.as_string()
                try:
                    parsed_document = json.loads(payload_text)
                except ValueError as exc:
                    raise ValueError('Invalid JSON in Blender text datablock for ' + archive_path) from exc
                _validate_cpm_json_document(archive_path, parsed_document)
                zip_file.writestr(archive_path, payload_text.encode('utf-8'))

            icon_image_name = scene.get('cpm_desc_icon_image', '')
            icon_image = bpy.data.images.get(icon_image_name) if icon_image_name else None
            if icon_image is not None:
                if tuple(icon_image.size) != (256, 256):
                    raise ValueError('CPM desc_icon.png must remain exactly 256x256 pixels')
                original_icon = None
                icon_baseline = scene.get('cpm_desc_icon_pixel_hash', '')
                if icon_baseline and _image_pixel_hash(icon_image) == icon_baseline:
                    for entry in archive_entries:
                        if isinstance(entry, dict) and entry.get('path') == 'desc_icon.png':
                            text_block = bpy.data.texts.get(entry.get('text', ''))
                            if text_block is not None:
                                original_icon = _decode_archive_payload(entry, text_block)
                            break
                if original_icon is not None:
                    zip_file.writestr('desc_icon.png', original_icon)
                else:
                    icon_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
                    icon_path = icon_file.name
                    icon_file.close()
                    extra_temp_paths.append(icon_path)
                    original_icon_path = icon_image.filepath_raw
                    original_icon_format = icon_image.file_format
                    try:
                        icon_image.filepath_raw = icon_path
                        icon_image.file_format = 'PNG'
                        icon_image.save()
                        zip_file.write(icon_path, 'desc_icon.png')
                    finally:
                        icon_image.filepath_raw = original_icon_path
                        icon_image.file_format = original_icon_format

            # Preserve texture-sheet settings, including animation definitions and custom grids.
            raw_texture_settings = scene.get('cpm_texture_settings', '')
            if raw_texture_settings:
                try:
                    texture_settings = json.loads(raw_texture_settings)
                    if isinstance(texture_settings, dict):
                        if 'textures' in data or texture_settings:
                            data['textures'] = texture_settings
                        else:
                            data.pop('textures', None)
                except (TypeError, ValueError):
                    pass

            active_import_id = str(scene.get('cpm_import_id', ''))
            for root_index, element in enumerate(data['elements']):
                # Match by import instance and original element index, not ID:
                # CPM permits duplicate IDs and Blender scenes may contain older imports.
                root_object = next((obj for obj in bpy.data.objects
                                    if obj.get('cpm_root_index', -1) == root_index
                                    and (not active_import_id or obj.get('cpm_import_id', '') == active_import_id)), None)
                if root_object is None and not active_import_id:
                    root_object = bpy.data.objects.get(element.get('id', ''))
                if root_object is None:
                    continue

                if any(abs(float(root_object.scale[i]) - 1.0) > 1e-6 for i in range(3)):
                    raise ValueError('CPM root groups do not have a root-scale field; scale their child elements instead: ' + root_object.name)
                if root_object.type == 'MESH':
                    root_object.update_from_editmode()
                    root_mesh_baseline = root_object.get('cpm_mesh_baseline', '')
                    if root_mesh_baseline and root_mesh_baseline != _cpm_mesh_signature(root_object.data):
                        raise ValueError('Root proxy mesh edits are not yet exportable for CPM element: ' + root_object.name)
                root_visible = not root_object.hide_get() and not bool(root_object.hide_viewport)
                if 'show' in element or not root_visible:
                    element['show'] = root_visible
                base_rotation = root_object.get('cpm_root_base_rotation')
                if base_rotation is not None and len(base_rotation) == 3:
                    delta = [math.degrees(root_object.rotation_euler[i] - float(base_rotation[i])) for i in range(3)]
                    if any(abs(v) > 1e-5 for v in delta):
                        original = element.get('rotation', {})
                        values = [float(original.get(k, 0.0)) for k in ('x', 'y', 'z')]
                        element['rotation'] = to_vec3([values[i] + v for i, v in enumerate(inv_zy(delta))])

                base_location = root_object.get('cpm_root_base_location')
                if base_location is not None and len(base_location) == 3:
                    delta = [root_object.location[i] - float(base_location[i]) for i in range(3)]
                    if any(abs(v) > 1e-6 for v in delta):
                        original = element.get('pos', {})
                        values = [float(original.get(k, 0.0)) for k in ('x', 'y', 'z')]
                        element['pos'] = to_vec3([values[i] + v for i, v in enumerate(inv_zy(delta))])
                elif element.get('id') in alex_model:
                    model_pos = vec3_add(inv_zy(alex_model[element['id']]['pos']), [0, 0, 24])
                    pos = vec3_sub(root_object.location, model_pos)
                    element['pos'] = to_vec3(zy(pos))

                # Root metadata remains editable through Blender custom properties.
                root_fields = (
                    ('customPart', 'cpm_root_custom_part', bool),
                    ('dup', 'cpm_root_dup', bool),
                    ('storeID', 'cpm_root_store_id', int),
                    ('showInEditor', 'cpm_root_show_in_editor', bool),
                    ('locked', 'cpm_root_locked', bool),
                    ('disableVanillaAnim', 'cpm_root_disable_vanilla_anim', bool),
                    ('name', 'cpm_root_name', str),
                    ('nameColor', 'cpm_root_name_color', int),
                )
                root_defaults = {
                    'customPart': False, 'dup': False,
                    'storeID': {'head': 0, 'body': 1, 'left_arm': 2, 'right_arm': 3, 'left_leg': 4, 'right_leg': 5}.get(str(element.get('id', '')).lower(), 0),
                    'showInEditor': True, 'locked': False, 'disableVanillaAnim': False,
                    'name': '', 'nameColor': 0,
                }
                for json_key, prop_key, convert in root_fields:
                    if prop_key in root_object:
                        value = convert(root_object[prop_key])
                        if json_key in element:
                            try:
                                if value == convert(element[json_key]):
                                    continue
                            except (TypeError, ValueError):
                                pass
                            element[json_key] = value
                        elif value != root_defaults[json_key]:
                            element[json_key] = value

                # Rebuild the root's child tree without inventing an empty key.
                had_children = 'children' in element
                ordered_children = sorted(
                    root_object.children,
                    key=lambda obj: (0, int(obj.get('cpm_index', 0))) if 'cpm_index' in obj else (1, obj.name)
                )
                if ordered_children or had_children:
                    element['children'] = []
                for child in ordered_children:
                    child_data = add_child(child, data)
                    if child_data is not None:
                        element['children'].append(child_data)

            # write data
            with zip_file.open('config.json', 'w') as config_json:
                config_json.write(json.dumps(data).encode('utf-8'))

        # Validate the completed archive before replacing the destination. The
        # temporary file is in the destination directory, so os.replace is atomic.
        _validate_export_archive(cpmproject_file.name)
        os.replace(cpmproject_file.name, filepath)
        # CPM's SafetyChecks.sizeCheck consumes the compressed project size in KiB.
        context.scene['cpm_export_size_kib'] = max(1, int(math.ceil(os.path.getsize(filepath) / 1024.0)))

    finally:
        for temp_path in ([skin_temp_path, cpmproject_file.name] + extra_temp_paths):
            if temp_path and os.path.exists(temp_path):
                os.unlink(temp_path)

    return {'FINISHED'}
