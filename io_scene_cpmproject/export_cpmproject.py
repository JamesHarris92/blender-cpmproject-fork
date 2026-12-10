import zipfile
import json
import bpy
import tempfile
import shutil
import math
import copy
import os
import base64
from . import animation_bridge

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

def add_child(child_obj, data, depth=0, texture_size=None):
    is_item_renderer = child_obj.type == 'EMPTY' and bool(child_obj.get('cpm_item_renderer', ''))
    if child_obj.type != 'MESH' and not is_item_renderer:
        raise ValueError('CPM export supports cube meshes and item-renderer empties only: ' + child_obj.name)
    if child_obj.type == 'MESH':
        if len(child_obj.data.vertices) != 8 or len(child_obj.data.polygons) != 6 or any(len(poly.vertices) != 4 for poly in child_obj.data.polygons):
            raise ValueError('CPM export requires an unmodified six-face cube mesh: ' + child_obj.name)
        if any(mod.show_viewport for mod in child_obj.modifiers):
            raise ValueError('Apply or disable modifiers before CPM export: ' + child_obj.name)
    source_json = child_obj.get('cpm_source_json', '')
    try:
        child_data = json.loads(source_json) if source_json else copy.deepcopy(child_template)
    except (TypeError, ValueError):
        child_data = copy.deepcopy(child_template)
    if not isinstance(child_data, dict):
        child_data = copy.deepcopy(child_template)
    # Children are rebuilt from the current Blender hierarchy below.
    child_data.pop('children', None)
    if texture_size is None:
        texture_size = [int(data.get('skinSize', {}).get('x', 64)), int(data.get('skinSize', {}).get('y', 64))]

    print('{} {}'.format(' '*depth, child_obj.name))

    child_data['name'] = child_obj.name
    child_data['storeID'] = int(child_obj.get('cpm_store_id', child_data.get('storeID', 0)) or 0)
    child_data['show'] = not child_obj.hide_get()
    child_data['hidden'] = bool(child_obj.hide_render)
    child_data['texture'] = bool(child_obj.get('cpm_texture', child_data.get('texture', True)))
    child_data['textureSize'] = int(child_obj.get('cpm_texture_size', child_data.get('textureSize', 1)))
    child_data['mirror'] = bool(child_obj.get('cpm_mirror', child_data.get('mirror', False)))
    child_data['mcScale'] = float(child_obj.get('cpm_mc_scale', child_data.get('mcScale', 0.0)))
    child_data['rscale'] = to_vec3([float(child_obj.get('cpm_rscale_' + axis, default)) for axis, default in zip(('x', 'y', 'z'), (1.0, 1.0, 1.0))])
    render_scale = [float(child_obj.get('cpm_rscale_' + axis, 1.0)) for axis in ('x', 'y', 'z')]
    mesh_scale = [
        float(child_obj.scale.x) / render_scale[0] if abs(render_scale[0]) > 0.000001 else float(child_obj.get('cpm_mesh_scale_x', 1.0)),
        float(child_obj.scale.z) / render_scale[2] if abs(render_scale[2]) > 0.000001 else float(child_obj.get('cpm_mesh_scale_z', 1.0)),
        float(child_obj.scale.y) / render_scale[1] if abs(render_scale[1]) > 0.000001 else float(child_obj.get('cpm_mesh_scale_y', 1.0)),
    ]
    child_data['scale'] = to_vec3(mesh_scale)
    color_rgb = [int(round(float(child_obj.get('cpm_color_' + axis, default)))) for axis, default in zip(('r', 'g', 'b'), (255, 255, 255))]
    child_data['color'] = format(((color_rgb[0] & 255) << 16) | ((color_rgb[1] & 255) << 8) | (color_rgb[2] & 255), 'x')
    child_data['glow'] = bool(child_obj.get('cpm_glow', child_data.get('glow', False)))
    child_data['recolor'] = bool(child_obj.get('cpm_recolor', child_data.get('recolor', False)))
    child_data['hidden'] = bool(child_obj.get('cpm_hidden', child_data.get('hidden', False)))
    child_data['singleTex'] = bool(child_obj.get('cpm_single_tex', child_data.get('singleTex', False)))
    child_data['extrude'] = bool(child_obj.get('cpm_extrude', child_data.get('extrude', False)))
    child_data['locked'] = bool(child_obj.get('cpm_locked', child_data.get('locked', False)))
    child_data['nameColor'] = int(child_obj.get('cpm_name_color', child_data.get('nameColor', 0)) or 0)
    face_uv_json = child_obj.get('cpm_face_uv', '')
    if face_uv_json:
        try:
            child_data['faceUV'] = json.loads(face_uv_json)
        except (TypeError, ValueError):
            pass
    item_renderer = child_obj.get('cpm_item_renderer', '')
    if item_renderer:
        child_data['itemRenderer'] = str(item_renderer)
    copy_transform_json = child_obj.get('cpm_copy_transform', '')
    if copy_transform_json:
        try:
            child_data['copyTransform'] = json.loads(copy_transform_json)
        except (TypeError, ValueError):
            pass
    child_data['pos'] = to_vec3(zy(child_obj.matrix_local.to_translation()))
    rotation = child_obj.matrix_local.to_euler()
    rotation = [math.degrees(i) for i in rotation]
    child_data['rotation'] = to_vec3(zy(rotation))

    if is_item_renderer:
        offset = list(child_obj.get('cpm_offset', [0.0, 0.0, 0.0]))
        source_size = list(child_obj.get('cpm_source_size', [1.0, 1.0, 1.0]))
        child_data['offset'] = to_vec3(offset)
        child_data['size'] = to_vec3(source_size)
        child_data['itemRenderer'] = str(child_obj.get('cpm_item_renderer', child_data.get('itemRenderer', '')))
        if child_obj.children:
            child_data['children'] = []
            for child in child_obj.children:
                child_data['children'].append(add_child(child, data, depth + 1, texture_size))
        return child_data

    bounds = [max(corner[i] for corner in child_obj.bound_box) - min(corner[i] for corner in child_obj.bound_box) for i in range(3)]
    size = [bounds[0], bounds[1], -bounds[2]]
    size_cpm = zy(size)
    mc_scale = float(child_obj.get('cpm_mc_scale', child_data.get('mcScale', 0.0)) or 0.0)
    size_cpm = [max(0.0, float(value) - mc_scale) for value in size_cpm]
    source_size = list(child_obj.get('cpm_source_size', []))
    if len(source_size) == 3:
        if abs(float(source_size[0])) < 0.000001 and bounds[0] <= 0.0011:
            size_cpm[0] = 0.0
        if abs(float(source_size[1])) < 0.000001 and bounds[2] <= 0.0011:
            size_cpm[1] = 0.0
        if abs(float(source_size[2])) < 0.000001 and bounds[1] <= 0.0011:
            size_cpm[2] = 0.0
    child_data['size'] = to_vec3(size_cpm)

    offset = child_obj.data.vertices[1].co
    child_data['offset'] = to_vec3(zy(offset))


    # Preserve CPM's original faceUV rotation/autoUV metadata when the UV map
    # has not changed. Rebuild a plain faceUV map only after an actual UV edit.
    mesh = child_obj.data
    if mesh.uv_layers.active is None:
        mesh.uv_layers.new(name='UVMap')
    uv_layer = mesh.uv_layers.active.data
    current_uv = [float(component) for loop in uv_layer for component in loop.uv]
    original_uv = list(child_obj.get('cpm_uv_snapshot', []))
    current_visibility = [not face.hide for face in mesh.polygons]
    original_visibility = list(child_obj.get('cpm_face_visibility_snapshot', current_visibility))
    uv_unchanged = (len(current_uv) == len(original_uv) and
                    all(abs(a - b) < 0.000001 for a, b in zip(current_uv, original_uv)) and
                    current_visibility == original_visibility)
    if not uv_unchanged:
        has_hidden_faces = not all(current_visibility)
        if (child_data.get('singleTex', False) or child_data.get('extrude', False)) and not has_hidden_faces:
            texel_scale = abs(int(child_data.get('textureSize', 0)))
            if texel_scale == 0:
                raise ValueError('CPM singleTex/extrude UV edits require textureSize greater than zero: ' + child_obj.name)
            first_face = mesh.polygons[0]
            face_uvs = [uv_layer[first_face.loop_start + i].uv for i in range(4)]
            origin_x = min(float(value[0]) for value in face_uvs)
            origin_y = min(1.0 - float(value[1]) for value in face_uvs)
            child_data['u'] = int(round(origin_x * texture_size[0] / texel_scale))
            child_data['v'] = int(round(origin_y * texture_size[1] / texel_scale))
        else:
            child_data['singleTex'] = False
            child_data['extrude'] = False
            order = ['west', 'south', 'east', 'north', 'down', 'up']
            child_data['faceUV'] = {}
            for i, face in enumerate(mesh.polygons):
                if i >= len(order) or face.hide:
                    continue
                k = face.loop_start
                uvs = uv_layer[k + 2].uv
                uve = uv_layer[k].uv
                child_data['faceUV'][order[i]] = {
                    'sx': int(uvs[0] * texture_size[0]),
                    'sy': int((1 - uvs[1]) * texture_size[1]),
                    'ex': int(uve[0] * texture_size[0]),
                    'ey': int((1 - uve[1]) * texture_size[1]),
                    'rot': '0',
                    'autoUV': False,
                }

    # children
    for child in child_obj.children:
        if 'children' not in child_data:
            child_data['children'] = []

        child_child_data = add_child(child, data, depth+1, texture_size)
        if child_child_data is not None:
            child_data['children'].append(child_child_data)

    return child_data


def load(context,
         filepath,
         import_uvs = True,               # import face uvs
         import_textures = True,          # import textures into materials
         recenter_to_origin = True,       # recenter model to origin, overrides translate origin
         **kwargs):
    """Main export function"""

    cpmproject_file = tempfile.NamedTemporaryFile(suffix='.cpmproject', delete=False)
    cpmproject_file.close()

    skin_temp_path = None
    extra_temp_paths = []
    try:

        with zipfile.ZipFile(cpmproject_file.name, "w") as zip_file:
            written_paths = set()

            def reserve_path(archive_path):
                if archive_path in written_paths:
                    raise ValueError('Duplicate CPM archive path: ' + archive_path)
                written_paths.add(archive_path)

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
                skin_image_name = scene.get('cpmproject_skin_image', '')
                skin_is_editable = archive_path == 'skin.png' and bool(skin_image_name) and bpy.data.images.get(skin_image_name) is not None
                if (not archive_path or archive_path == 'config.json' or archive_path in editable_json_files
                        or icon_is_editable or skin_is_editable
                        or (archive_path in known_texture_paths and archive_path[:-4].replace('_', '') in [k.replace('_', '') for k in imported_texture_map])
                        or archive_path.startswith('/') or '..' in normalized.split('/') or text_block is None):
                    continue
                try:
                    reserve_path(archive_path)
                    zip_file.writestr(archive_path, base64.b64decode(text_block.as_string(), validate=True))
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

            # Export editable project-wide settings from Scene custom properties.
            scene = bpy.context.scene
            data['skinType'] = str(scene.get('cpm_skin_type', data.get('skinType', 'default')))
            data['scaling'] = float(scene.get('cpm_scaling', data.get('scaling', 0.0)) or 0.0)
            data['removeBedOffset'] = bool(scene.get('cpm_remove_bed_offset', data.get('removeBedOffset', False)))
            data['removeArmorOffset'] = bool(scene.get('cpm_remove_armor_offset', data.get('removeArmorOffset', True)))
            data['enableInvisGlow'] = bool(scene.get('cpm_enable_invis_glow', data.get('enableInvisGlow', False)))
            data['hideHeadIfSkull'] = bool(scene.get('cpm_hide_head_if_skull', data.get('hideHeadIfSkull', True)))
            model_id = str(scene.get('cpm_model_id', data.get('modelId', '')))
            if model_id:
                data['modelId'] = model_id
            try:
                scaling_ex = json.loads(scene.get('cpm_scaling_ex', '{}'))
            except (TypeError, ValueError):
                scaling_ex = {}
            if not isinstance(scaling_ex, dict):
                scaling_ex = {}
            scaling_keys = (
                'eye_height', 'hitbox_width', 'hitbox_height', 'third_person', 'view_bobbing',
                'motion', 'step_height', 'flight_speed', 'fall_damage', 'reach', 'mining_speed',
                'attack_speed', 'attack_knockback', 'attack_dmg', 'defense', 'health',
                'mob_visibility', 'width', 'height', 'jump_height', 'projectile_dmg',
                'explosion_dmg', 'knockback_resist', 'safe_fall_distance',
            )
            for key in scaling_keys:
                scaling_ex[key] = float(scene.get('cpm_scaling_ex_' + key, scaling_ex.get(key, 0.0)))
            for vector_name in ('render_position', 'render_rotation', 'render_scale'):
                vector = scaling_ex.get(vector_name, {})
                if not isinstance(vector, dict):
                    vector = {}
                for axis in ('x', 'y', 'z'):
                    vector[axis] = float(scene.get('cpm_scaling_ex_' + vector_name + '_' + axis, vector.get(axis, 0.0)))
                scaling_ex[vector_name] = vector
            data['scalingEx'] = scaling_ex

            try:
                first_person_hand = json.loads(scene.get('cpm_first_person_hand', '{}'))
            except (TypeError, ValueError):
                first_person_hand = {}
            if not isinstance(first_person_hand, dict):
                first_person_hand = {}
            for hand in ('left', 'right'):
                hand_data = first_person_hand.get(hand, {})
                if not isinstance(hand_data, dict):
                    hand_data = {}
                for vector_name in ('position', 'rotation', 'scale'):
                    vector = hand_data.get(vector_name, {})
                    if not isinstance(vector, dict):
                        vector = {}
                    for axis in ('x', 'y', 'z'):
                        vector[axis] = float(scene.get('cpm_first_person_hand_' + hand + '_' + vector_name + '_' + axis, vector.get(axis, 0.0)))
                    hand_data[vector_name] = vector
                first_person_hand[hand] = hand_data
            data['firstPersonHand'] = first_person_hand

            # Apply editable texture metadata before validating each image/grid pair.
            texture_settings_text_name = scene.get('cpm_texture_settings_text', 'CPM_Texture_Settings')
            texture_settings_text = bpy.data.texts.get(texture_settings_text_name)
            raw_texture_settings = texture_settings_text.as_string() if texture_settings_text else scene.get('cpm_texture_settings', '')
            if raw_texture_settings:
                try:
                    texture_settings = json.loads(raw_texture_settings)
                    if isinstance(texture_settings, dict):
                        for sheet_name in ('skin', 'cape', 'elytra', 'armor1', 'armor2', 'list_icon'):
                            raw_animation = scene.get('cpm_texture_animation_' + sheet_name, '')
                            if raw_animation:
                                try:
                                    animation_regions = json.loads(raw_animation)
                                except (TypeError, ValueError):
                                    animation_regions = None
                                if isinstance(animation_regions, list):
                                    sheet_settings = texture_settings.setdefault(sheet_name, {})
                                    if isinstance(sheet_settings, dict):
                                        sheet_settings['anim'] = animation_regions
                        data['textures'] = texture_settings
                    else:
                        raise ValueError('CPM texture settings must be a JSON object')
                except (TypeError, ValueError) as exc:
                    raise ValueError('Invalid CPM texture settings: {}'.format(exc))

            textures = data.get('textures', {})
            if not isinstance(textures, dict):
                textures = {}
            for sheet_name in ('skin', 'cape', 'elytra', 'armor1', 'armor2'):
                size_key = 'skinSize' if sheet_name == 'skin' else sheet_name + 'Size'
                current_size = data.get(size_key, {})
                if not isinstance(current_size, dict):
                    current_size = {}
                current_size['x'] = int(scene.get('cpm_texture_size_' + sheet_name + '_x', current_size.get('x', 64)))
                current_size['y'] = int(scene.get('cpm_texture_size_' + sheet_name + '_y', current_size.get('y', 64 if sheet_name == 'skin' else 32)))
                data[size_key] = current_size
                sheet_settings = textures.get(sheet_name, {})
                if not isinstance(sheet_settings, dict):
                    sheet_settings = {}
                sheet_settings['customGridSize'] = bool(scene.get('cpm_texture_custom_grid_' + sheet_name, sheet_settings.get('customGridSize', False)))
                textures[sheet_name] = sheet_settings
            data['textures'] = textures
            texture_settings = textures.get('skin', {})
            custom_grid = bool(texture_settings.get('customGridSize', False)) if isinstance(texture_settings, dict) else False
            if skin is not None and (skin.size[0] > 8192 or skin.size[1] > 8192):
                raise ValueError('CPM texture images cannot exceed 8192 pixels per dimension')
            if skin is not None and (int(skin.size[0]) > 8192 or int(skin.size[1]) > 8192):
                raise ValueError('CPM skin texture dimensions cannot exceed 8192 pixels')
            if skin is not None and custom_grid:
                grid = data['skinSize']
                if grid.get('x', 0) <= 0 or grid.get('y', 0) <= 0:
                    raise ValueError('CPM custom UV grid dimensions must be positive')
                image_ratio = float(skin.size[0]) / float(skin.size[1])
                grid_ratio = float(grid['x']) / float(grid['y'])
                if abs(image_ratio - grid_ratio) > 0.0001:
                    raise ValueError('CPM custom UV grid and texture image must have matching aspect ratios')

            try:
                imported_texture_map = json.loads(scene.get('cpm_texture_images', '{}'))
            except (TypeError, ValueError):
                imported_texture_map = {}
            default_sheet_sizes = {'list_icon': (8, 8), 'cape': (64, 32), 'elytra': (64, 32)}
            for sheet_name, image_name in imported_texture_map.items():
                if sheet_name == 'skin':
                    continue
                image = bpy.data.images.get(image_name)
                if image is None:
                    continue
                if image.size[0] > 8192 or image.size[1] > 8192:
                    raise ValueError('CPM texture images cannot exceed 8192 pixels per dimension')
                sheet_settings = data.get('textures', {}).get(sheet_name, {})
                custom_sheet_grid = bool(sheet_settings.get('customGridSize', False)) if isinstance(sheet_settings, dict) else False
                size_key = sheet_name + 'Size'
                if custom_sheet_grid:
                    grid = data.get(size_key, {})
                    if not isinstance(grid, dict):
                        grid = {}
                    gx = int(grid.get('x', default_sheet_sizes.get(sheet_name, (0, 0))[0]))
                    gy = int(grid.get('y', default_sheet_sizes.get(sheet_name, (0, 0))[1]))
                    if gx <= 0 or gy <= 0:
                        raise ValueError('CPM custom UV grid dimensions must be positive for ' + sheet_name)
                    image_ratio = float(image.size[0]) / float(image.size[1])
                    grid_ratio = float(gx) / float(gy)
                    if abs(image_ratio - grid_ratio) > 0.0001:
                        raise ValueError('CPM custom UV grid and texture image must have matching aspect ratios for ' + sheet_name)
                    data[size_key] = {'x': gx, 'y': gy}

            if skin is None:
                for entry in archive_entries:
                    if isinstance(entry, dict) and entry.get('path') == 'skin.png':
                        text_block = bpy.data.texts.get(entry.get('text', ''))
                        if text_block is not None:
                            reserve_path('skin.png')
                            zip_file.writestr('skin.png', base64.b64decode(text_block.as_string(), validate=True))
                        break

            if skin is not None:
                skin_file = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
                skin_temp_path = skin_file.name
                skin_file.close()
                skin.save_render(skin_file.name, scene=None)
                reserve_path('skin.png')
                zip_file.write(skin_file.name, 'skin.png')

            try:
                imported_texture_map = json.loads(scene.get('cpm_texture_images', '{}'))
            except (TypeError, ValueError):
                imported_texture_map = {}
            for sheet_name, image_name in imported_texture_map.items():
                if sheet_name == 'skin':
                    continue
                image = bpy.data.images.get(image_name)
                if image is None:
                    continue
                temp = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
                temp_path = temp.name
                temp.close()
                extra_temp_paths.append(temp_path)
                image.save_render(temp_path, scene=None)
                reserve_path(sheet_name + '.png')
                zip_file.write(temp_path, sheet_name + '.png')

            # Write editable CPM JSON documents back to their original archive paths.
            try:
                editable_json_files = json.loads(scene.get('cpm_editable_json_files', '{}'))
            except (TypeError, ValueError):
                editable_json_files = {}
            animation_bridge.export_template_metadata(editable_json_files)
            animation_bridge.export_animation_encoding(editable_json_files, scene)
            animation_bridge.export_animation_documents(editable_json_files)
            for archive_path, text_name in editable_json_files.items():
                text_block = bpy.data.texts.get(text_name)
                if text_block is None:
                    continue
                payload_text = text_block.as_string()
                try:
                    json.loads(payload_text)
                except ValueError as exc:
                    raise ValueError('Invalid JSON in Blender text datablock for ' + archive_path) from exc
                reserve_path(archive_path)
                zip_file.writestr(archive_path, payload_text.encode('utf-8'))

            icon_image_name = scene.get('cpm_desc_icon_image', '')
            icon_image = bpy.data.images.get(icon_image_name) if icon_image_name else None
            if icon_image is not None:
                if tuple(icon_image.size) != (256, 256):
                    raise ValueError('CPM desc_icon.png must remain exactly 256x256 pixels')
                icon_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
                icon_path = icon_file.name
                icon_file.close()
                extra_temp_paths.append(icon_path)
                icon_image.save_render(icon_path, scene=None)
                reserve_path('desc_icon.png')
                zip_file.write(icon_path, 'desc_icon.png')

            # Preserve texture-sheet animation definitions and other sheet settings.
            for root_index, element in enumerate(data['elements']):
                # Match by original element index, not ID: CPM allows duplicated roots.
                has_indexed_roots = any('cpm_root_index' in obj for obj in bpy.data.objects)
                root_object = next((obj for obj in bpy.data.objects
                                    if obj.get('cpm_root_index', -1) == root_index), None)
                if root_object is None and not has_indexed_roots:
                    root_object = bpy.data.objects.get(element.get('id', ''))
                if root_object is None:
                    continue

                element['show'] = not bool(root_object.hide_render)
                element['showInEditor'] = not bool(root_object.hide_get())
                root_rotation = [math.degrees(v) for v in root_object.rotation_euler]
                root_rotation_cpm = zy(root_rotation)
                root_default_rotation = list(root_object.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                root_rotation_cpm = [root_rotation_cpm[i] - float(root_default_rotation[i]) for i in range(3)]
                element['rotation'] = to_vec3(root_rotation_cpm)

                base_location = root_object.get('cpm_root_base_location')
                if base_location is not None and len(base_location) == 3:
                    delta = [root_object.location[i] - float(base_location[i]) for i in range(3)]
                    element['pos'] = to_vec3(zy(delta))
                elif element.get('id') in alex_model:
                    model_pos = vec3_add(inv_zy(alex_model[element['id']]['pos']), [0, 0, 24])
                    pos = vec3_sub(root_object.location, model_pos)
                    element['pos'] = to_vec3(zy(pos))

                # Root metadata remains editable through Blender custom properties.
                is_custom_root = bool(root_object.get('cpm_root_custom_part', element.get('customPart', False)))
                is_duplicate_root = bool(root_object.get('cpm_root_dup', element.get('dup', False)))
                if is_custom_root:
                    element['customPart'] = True
                else:
                    element.pop('customPart', None)
                element['dup'] = is_duplicate_root
                if is_custom_root or is_duplicate_root:
                    element['storeID'] = int(root_object.get('cpm_root_store_id', element.get('storeID', 0)) or 0)
                else:
                    element.pop('storeID', None)
                element['showInEditor'] = bool(root_object.get('cpm_root_show_in_editor', element.get('showInEditor', True)))
                element['locked'] = bool(root_object.get('cpm_root_locked', element.get('locked', False)))
                element['disableVanillaAnim'] = bool(root_object.get('cpm_root_disable_vanilla_anim', element.get('disableVanillaAnim', False)))
                element['name'] = str(root_object.get('cpm_root_name', element.get('name', '')))
                element['nameColor'] = int(root_object.get('cpm_root_name_color', element.get('nameColor', 0)) or 0)

                # Select the CPM texture sheet used by this root group.
                root_id = str(element.get('id', '')).lower()
                if root_id == 'cape':
                    texture_sheet = 'cape'
                elif root_id.startswith('elytra_'):
                    texture_sheet = 'elytra'
                elif root_id in ('armor_helmet', 'armor_body', 'armor_left_arm', 'armor_right_arm', 'armor_left_foot', 'armor_right_foot'):
                    texture_sheet = 'armor1'
                elif root_id in ('armor_leggings_body', 'armor_left_leg', 'armor_right_leg'):
                    texture_sheet = 'armor2'
                else:
                    texture_sheet = 'skin'
                default_texture_size = {'skin': (64, 64), 'cape': (64, 32), 'elytra': (64, 32), 'armor1': (64, 32), 'armor2': (64, 32)}
                size_data = data.get(texture_sheet + 'Size', {}) if texture_sheet != 'skin' else data.get('skinSize', {})
                if not isinstance(size_data, dict):
                    size_data = {}
                texture_size = [
                    int(size_data.get('x', default_texture_size[texture_sheet][0])),
                    int(size_data.get('y', default_texture_size[texture_sheet][1])),
                ]

                # Rebuild only the matched root's child tree.
                element['children'] = []
                for child in root_object.children:
                    child_data = add_child(child, data, texture_size=texture_size)
                    if child_data is not None:
                        element['children'].append(child_data)

            # write data
            reserve_path('config.json')
            with zip_file.open('config.json', 'w') as config_json:
                config_json.write(json.dumps(data).encode('utf-8'))

        # success, copy temp file to actual file
        shutil.move(cpmproject_file.name, filepath)

    finally:
        for temp_path in ([skin_temp_path, cpmproject_file.name] + extra_temp_paths):
            if temp_path and os.path.exists(temp_path):
                os.unlink(temp_path)

    return {'FINISHED'}
