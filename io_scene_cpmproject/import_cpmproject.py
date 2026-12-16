import os
import array
import zipfile
import json
import bpy
from bpy.app.handlers import persistent
import math
from mathutils import Euler, Vector
import tempfile
import base64
import hashlib
import zlib
import uuid
import stat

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

# CPM RootModelValues from the runtime's version-1 model schema.
# Values are in CPM model units and are converted by add_cube().
cpm_root_model = {
    'cape': {'pos': [0, 0, 0], 'offset': [-5, 0, -1], 'size': [10, 16, 1], 'uv': [0, 0], 'mcScale': 0, 'mirror': False},
    'elytra_left': {'pos': [0, 0, 0], 'offset': [-10, 0, 0], 'size': [10, 20, 2], 'uv': [22, 0], 'mcScale': 1, 'mirror': False},
    'elytra_right': {'pos': [0, 0, 0], 'offset': [0, 0, 0], 'size': [10, 20, 2], 'uv': [22, 0], 'mcScale': 1, 'mirror': True},
    'armor_helmet': {'pos': [0, 0, 0], 'offset': [-4, -8, -4], 'size': [8, 8, 8], 'uv': [0, 0], 'mcScale': 1, 'mirror': False},
    'armor_body': {'pos': [0, 0, 0], 'offset': [-4, 0, -2], 'size': [8, 12, 4], 'uv': [16, 16], 'mcScale': 1, 'mirror': False},
    'armor_left_arm': {'pos': [5, 2, 0], 'offset': [-1, -2, -2], 'size': [4, 12, 4], 'uv': [40, 16], 'mcScale': 1, 'mirror': True},
    'armor_right_arm': {'pos': [-5, 2, 0], 'offset': [-3, -2, -2], 'size': [4, 12, 4], 'uv': [40, 16], 'mcScale': 1, 'mirror': False},
    'armor_leggings_body': {'pos': [0, 0, 0], 'offset': [-4, 0, -2], 'size': [8, 12, 4], 'uv': [16, 16], 'mcScale': 0.5, 'mirror': False},
    'armor_left_leg': {'pos': [1.9, 12, 0], 'offset': [-2, 0, -2], 'size': [4, 12, 4], 'uv': [0, 16], 'mcScale': 0.5, 'mirror': True},
    'armor_right_leg': {'pos': [-1.9, 12, 0], 'offset': [-2, 0, -2], 'size': [4, 12, 4], 'uv': [0, 16], 'mcScale': 0.5, 'mirror': False},
    'armor_left_foot': {'pos': [1.9, 12, 0], 'offset': [-2, 0, -2], 'size': [4, 12, 4], 'uv': [0, 16], 'mcScale': 1, 'mirror': True},
    'armor_right_foot': {'pos': [-1.9, 12, 0], 'offset': [-2, 0, -2], 'size': [4, 12, 4], 'uv': [0, 16], 'mcScale': 1, 'mirror': False},
}


def _cpm_mesh_signature(mesh):
    """Stable signature of imported cube geometry, excluding UV/material edits."""
    payload = (
        tuple(tuple(round(float(component), 8) for component in vertex.co) for vertex in mesh.vertices),
        tuple(tuple(int(index) for index in polygon.vertices) for polygon in mesh.polygons),
    )
    return hashlib.sha256(json.dumps(payload, separators=(',', ':')).encode('utf-8')).hexdigest()




def _cpm_box_corner_signs(mesh):
    """Record each original CPM cube vertex's low/high side in local mesh axes."""
    if len(mesh.vertices) != 8:
        return ""
    bounds = [
        ((min(float(v.co[axis]) for v in mesh.vertices)
          + max(float(v.co[axis]) for v in mesh.vertices)) * 0.5)
        for axis in range(3)
    ]
    signs = [[1 if float(vertex.co[axis]) >= bounds[axis] else -1
              for axis in range(3)] for vertex in mesh.vertices]
    if len({tuple(item) for item in signs}) != 8:
        return ""
    return json.dumps(signs, separators=(",", ":"))


def vec3_div(vec3, num):
    return [vec3[0] / num, vec3[1] / num, vec3[2] / num]

def vec3_add(a, b):
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]

def vec3_sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]

def vec3_zy(a):
    return [a[0], a[2], -a[1]]

def add_cube(pos, offset, rot, size, scale, name, voxel=True):

    pos = vec3_zy(pos)
    offset = vec3_zy(offset)
    size = vec3_zy(size)
    size[2] = -size[2]
    size[0] = size[0] + scale
    size[1] = size[1] + scale
    size[2] = size[2] + scale
    rot = vec3_zy(rot)

    # e = Euler(rot, 'XYZ')
    # offset = e.to_matrix() @ Vector((offset[0], offset[1], offset[2]))

    if scale == 0:
        if size[0] == 0:
            size[0] = 0.001
        if size[1] == 0:
            size[1] = 0.001
        if size[2] == 0:
            size[2] = 0.001

    bpy.ops.mesh.primitive_cube_add(size=1.0)
    cube = bpy.context.active_object

    if voxel:
        cube.location = [0.5, 0.5, -0.5]
        bpy.ops.object.transform_apply(location=True)

    cube.location = vec3_sub(vec3_add(pos, offset), [scale / 2.0, scale / 2.0, -scale / 2.0])
    cube.scale = size
    bpy.ops.object.transform_apply(scale=True)

    cube.name = name

    bpy.context.scene.cursor.location = pos
    bpy.ops.object.origin_set(type='ORIGIN_CURSOR')

    rot = (math.radians(rot[0]), math.radians(rot[1]), math.radians(rot[2]))

    cube.rotation_euler = Euler(rot, 'XYZ')

    return cube

def auto_arrange_nodes(node_tree):
    nodes = node_tree.nodes

    x = -200
    y = 0

    for node in nodes:
        node.location.x = x
        node.location.y = y
        x += 400

def process_single_tex(cube, uv, size, skin_size, texture_size=1, mc_scale=0):
    """Match CPM's getTextureBox dimensions for the shared singleTex UV region."""
    mesh = cube.data
    uv_layer = mesh.uv_layers.active.data
    texture_size = max(1, int(texture_size))
    dx, dy, dz = (math.ceil(float(value)) for value in size)
    if float(mc_scale) == 0 and (dx == 0 or dy == 0 or dz == 0):
        if dx == 0:
            width, height = dz, dy
        elif dy == 0:
            width, height = dx, dz
        else:
            width, height = dx, dy
    else:
        width = height = max(dx, dy, dz)
    width *= texture_size
    height *= texture_size
    u0, v0 = float(uv[0]) * texture_size, float(uv[1]) * texture_size
    coords = (
        (u0, v0 + height),
        (u0 + width, v0 + height),
        (u0 + width, v0),
        (u0, v0),
    )
    normalized = [(x / skin_size[0], 1.0 - y / skin_size[1]) for x, y in coords]
    for face in mesh.polygons:
        for corner, coord in enumerate(normalized):
            uv_layer[face.loop_start + corner].uv = coord


def process_faceuv(cube, faceUV, skin_size):
    mesh = cube.data
    uv_layer = mesh.uv_layers.active.data

    order = [
        'west',
        'south',
        'east',
        'north',
        'down',
        'up',
    ]

    rotations = [
        0,0,0,0,
        1,3
    ]

    for i, face in enumerate(mesh.polygons):
        if i >= len(order):
            break

        if order[i] not in faceUV:
            # CPM per-face UV maps use omitted directions as hidden faces.
            face.hide = True
            continue
        face.hide = False

        k = face.loop_start

        uv_data = faceUV[order[i]]

        rot = int(int(uv_data['rot']) / 90) + rotations[i]

        uv_layer[k + (0 + rot) % 4].uv[0:2] = uv_data['ex'] / skin_size[0], 1 - uv_data['ey'] / skin_size[1]
        uv_layer[k + (1 + rot) % 4].uv[0:2] = uv_data['ex'] / skin_size[0], 1 - uv_data['sy'] / skin_size[1]
        uv_layer[k + (2 + rot) % 4].uv[0:2] = uv_data['sx'] / skin_size[0], 1 - uv_data['sy'] / skin_size[1]
        uv_layer[k + (3 + rot) % 4].uv[0:2] = uv_data['sx'] / skin_size[0], 1 - uv_data['ey'] / skin_size[1]

def make_element_material(base_material, child, object_name):
    """Create a per-element preview material matching CPM texture/color/glow modes."""
    if base_material is None:
        return None

    texture_enabled = bool(child.get('texture', True)) and int(child.get('textureSize', 1) or 0) != 0
    recolor = bool(child.get('recolor', False))
    glow = bool(child.get('glow', False))
    if texture_enabled and not recolor and not glow:
        return base_material

    material = base_material.copy()
    material.name = 'CPM_Element_' + str(object_name)
    if not material.use_nodes or material.node_tree is None:
        return material

    tree = material.node_tree
    nodes = tree.nodes
    shader = next((node for node in nodes if node.type == 'BSDF_PRINCIPLED'), None)
    if shader is None:
        return material

    image_node = next((node for node in nodes if node.type == 'TEX_IMAGE' and node.image is not None), None)
    base_input = shader.inputs.get('Base Color')
    alpha_input = shader.inputs.get('Alpha')
    preview_color = image_node.outputs['Color'] if texture_enabled and image_node is not None else None

    color_text = str(child.get('color', 'ffffff')).strip().lstrip('#')
    try:
        rgb = int(color_text or 'ffffff', 16) & 0xFFFFFF
    except ValueError:
        rgb = 0xFFFFFF
    flat_color = (((rgb >> 16) & 255) / 255.0,
                  ((rgb >> 8) & 255) / 255.0,
                  (rgb & 255) / 255.0, 1.0)

    if not texture_enabled:
        # CPM's color mode renders the element using its RGB value, not the skin sheet.
        if base_input is not None:
            for link in list(base_input.links):
                tree.links.remove(link)
            base_input.default_value = flat_color
        if alpha_input is not None:
            for link in list(alpha_input.links):
                tree.links.remove(link)
            alpha_input.default_value = 1.0
    elif recolor and preview_color is not None and base_input is not None:
        for link in list(base_input.links):
            tree.links.remove(link)
        multiply = nodes.new(type='ShaderNodeMixRGB')
        multiply.name = 'CPM_Recolor_Multiply'
        multiply.blend_type = 'MULTIPLY'
        multiply.inputs[0].default_value = 1.0
        multiply.inputs[2].default_value = flat_color
        tree.links.new(preview_color, multiply.inputs[1])
        tree.links.new(multiply.outputs['Color'], base_input)
        preview_color = multiply.outputs['Color']

    if glow:
        emission_input = shader.inputs.get('Emission Color') or shader.inputs.get('Emission')
        if emission_input is not None:
            for link in list(emission_input.links):
                tree.links.remove(link)
            if preview_color is not None:
                tree.links.new(preview_color, emission_input)
            else:
                emission_input.default_value = flat_color
        emission_strength = shader.inputs.get('Emission Strength')
        if emission_strength is not None:
            emission_strength.default_value = 1.0
    return material

def refresh_cpm_material_preview(obj):
    """Refresh one imported CPM mesh's material from its editable custom properties."""
    if obj is None or obj.type != 'MESH':
        return False
    base_name = obj.get('cpm_base_material', '')
    base_material = bpy.data.materials.get(base_name) if base_name else None
    if base_material is None:
        return False
    child = {
        'texture': bool(obj.get('cpm_texture', True)),
        'textureSize': int(obj.get('cpm_texture_size', 1)),
        'recolor': bool(obj.get('cpm_recolor', False)),
        'glow': bool(obj.get('cpm_glow', False)),
        'color': str(obj.get('cpm_color', 'ffffff')),
    }
    old_material = obj.data.materials[0] if obj.data.materials else None
    new_material = make_element_material(base_material, child, obj.name)
    if obj.data.materials:
        obj.data.materials[0] = new_material
    elif new_material is not None:
        obj.data.materials.append(new_material)
    if old_material is not None and old_material != new_material and old_material.name.startswith('CPM_Element_') and old_material.users == 0:
        bpy.data.materials.remove(old_material)
    return True


def process_uv(cube, uv, size, skinSize, mirror):
    mesh = cube.data
    uv_layer = mesh.uv_layers.active.data

    sx, sy, sz = size

    if mirror:
        index2offset = [
            [sz+sx+sz,    sz, -sz, sy, 0],  # left
            [sz+sx+sz+sx, sz, -sx, sy, 0],  # back
            [0+sz,        sz, -sz, sy, 0],  # right
            [sz+sx,       sz, -sx, sy, 0],  # front

            [sz+sx+sx, 0, -sx, sz, 3],      # bottom
            [sz+sx,    0, -sx, sz, 3],      # top
        ]
    else:
        index2offset = [
            [0,        sz, sz, sy, 0],  # right
            [sz+sx+sz, sz, sx, sy, 0],  # back
            [sz+sx,    sz, sz, sy, 0],  # left
            [sz,       sz, sx, sy, 0],  # front

            [sz+sx, 0, sx, sz, 3],      # bottom
            [sz,    0, sx, sz, 3],      # top
        ]

    for i, face in enumerate(mesh.polygons):
        x, y, w, h, rot = index2offset[i]

        k = face.loop_start

        uv_layer[k + (0 + rot) % 4].uv[0:2] = (uv[0] + w + x) / skinSize[0], 1 - (uv[1] + h + y) / skinSize[1]
        uv_layer[k + (1 + rot) % 4].uv[0:2] = (uv[0] + w + x) / skinSize[0], 1 - (uv[1] + 0 + y) / skinSize[1]
        uv_layer[k + (2 + rot) % 4].uv[0:2] = (uv[0] + 0 + x) / skinSize[0], 1 - (uv[1] + 0 + y) / skinSize[1]
        uv_layer[k + (3 + rot) % 4].uv[0:2] = (uv[0] + 0 + x) / skinSize[0], 1 - (uv[1] + h + y) / skinSize[1]



def ensure_cpm_texture_animation_handler():
    remove_cpm_texture_animation_handler()
    bpy.app.handlers.frame_change_post.append(apply_cpm_texture_animation_frame)


def remove_cpm_texture_animation_handler():
    for handler in list(bpy.app.handlers.frame_change_post):
        if getattr(handler, '__name__', '') == 'apply_cpm_texture_animation_frame':
            bpy.app.handlers.frame_change_post.remove(handler)


def setup_cpm_texture_animation_previews(scene, texture_materials, texture_images):
    """Create non-exported preview copies for CPM animated texture regions."""
    try:
        settings = json.loads(scene.get('cpm_texture_settings', '{}'))
    except (TypeError, ValueError):
        settings = {}
    sheets = []
    for sheet_name, sheet_settings in settings.items():
        if not isinstance(sheet_settings, dict):
            continue
        animations = sheet_settings.get('anim', [])
        if not isinstance(animations, list) or not animations:
            continue
        base_name = scene.get('cpmproject_skin_image', '') if sheet_name == 'skin' else texture_images.get(sheet_name, '')
        base = bpy.data.images.get(base_name) if base_name else None
        if base is None:
            continue
        valid = []
        for anim in animations:
            if not isinstance(anim, dict):
                continue
            try:
                frame_time = int(anim.get('frameTime', 0))
                frame_count = int(anim.get('frameCount', 0))
                start = anim.get('start', {})
                size = anim.get('size', {})
                source = anim.get('from', {})
                sx, sy = int(size.get('x', 0)), int(size.get('y', 0))
                dx, dy = int(start.get('x', 0)), int(start.get('y', 0))
                ax, ay = int(source.get('x', 0)), int(source.get('y', 0))
                horizontal = bool(anim.get('anX', False))
                if frame_time <= 0 or frame_count <= 0 or sx <= 0 or sy <= 0:
                    continue
                if dx < 0 or dy < 0 or dx + sx > base.size[0] or dy + sy > base.size[1]:
                    continue
                if ax < 0 or ay < 0 or ax + (sx * frame_count if horizontal else sx) > base.size[0] or ay + (sy if horizontal else sy * frame_count) > base.size[1]:
                    continue
                valid.append({
                    'frameTime': frame_time, 'frameCount': frame_count,
                    'start': [dx, dy], 'size': [sx, sy], 'from': [ax, ay],
                    'anX': horizontal, 'interpolate': bool(anim.get('interpolate', False))
                })
            except (TypeError, ValueError, AttributeError):
                continue
        if not valid:
            continue
        preview_name = 'CPM_ANIM_PREVIEW_' + sheet_name
        preview = bpy.data.images.get(preview_name)
        if preview is not None and tuple(preview.size) != tuple(base.size):
            bpy.data.images.remove(preview)
            preview = None
        if preview is None:
            preview = base.copy()
            preview.name = preview_name
            preview.pack()
        else:
            preview_pixels = array.array('f', base.pixels[:])
            preview.pixels.foreach_set(preview_pixels)
            preview.update()
        sheets.append({'sheet': sheet_name, 'base': base.name, 'preview': preview.name, 'animations': valid})

    if hasattr(scene, 'cpm_texture_animation_preview'):
        scene.cpm_texture_animation_preview = False
    scene['cpm_texture_animation_previews'] = json.dumps(sheets, separators=(',', ':'))
    for handler in list(bpy.app.handlers.frame_change_post):
        if getattr(handler, '__name__', '') == 'apply_cpm_texture_animation_frame':
            bpy.app.handlers.frame_change_post.remove(handler)
    bpy.app.handlers.frame_change_post.append(apply_cpm_texture_animation_frame)
    apply_cpm_texture_animation_frame(scene)


def set_cpm_texture_animation_preview(scene, enabled):
    try:
        sheets = json.loads(scene.get('cpm_texture_animation_previews', '[]'))
    except (TypeError, ValueError):
        sheets = []
    for entry in sheets:
        base = bpy.data.images.get(entry.get('base', ''))
        preview = bpy.data.images.get(entry.get('preview', ''))
        chosen = preview if enabled else base
        if chosen is None or base is None:
            continue
        for material in bpy.data.materials:
            if material.name != 'skin' and material.name != 'CPM_' + entry.get('sheet', ''):
                continue
            if not material.use_nodes or not material.node_tree:
                continue
            for node in material.node_tree.nodes:
                if node.type == 'TEX_IMAGE' and node.image in (base, preview):
                    node.image = chosen
    scene.cpm_texture_animation_preview = bool(enabled)
    if enabled:
        apply_cpm_texture_animation_frame(scene)


@persistent
def apply_cpm_texture_animation_frame(scene):
    if not bool(getattr(scene, 'cpm_texture_animation_preview', False)):
        return
    try:
        sheets = json.loads(scene.get('cpm_texture_animation_previews', '[]'))
    except (TypeError, ValueError):
        return
    fps = float(scene.render.fps) / max(float(scene.render.fps_base), 1e-8)
    elapsed_ms = max(0.0, (float(scene.frame_current) - float(scene.frame_start)) * 1000.0 / max(fps, 1e-8))
    for entry in sheets:
        base = bpy.data.images.get(entry.get('base', ''))
        preview = bpy.data.images.get(entry.get('preview', ''))
        if base is None or preview is None:
            continue
        width, height = int(base.size[0]), int(base.size[1])
        for anim in entry.get('animations', []):
            frame_time = anim['frameTime']
            frame_count = anim['frameCount']
            phase = elapsed_ms / frame_time
            frame = int(phase) % frame_count
            blend = (phase - int(phase)) if anim['interpolate'] else 0.0
            next_frame = (frame + 1) % frame_count if anim['interpolate'] else frame
            dx, dy = anim['start']
            sx, sy = anim['size']
            ax, ay = anim['from']
            for row in range(sy):
                dest_row = height - 1 - (dy + row)
                first_y = height - 1 - (ay + row + (frame * sy if not anim['anX'] else 0))
                next_y = height - 1 - (ay + row + (next_frame * sy if not anim['anX'] else 0))
                first_x = ax + (frame * sx if anim['anX'] else 0)
                next_x = ax + (next_frame * sx if anim['anX'] else 0)
                src1 = (first_y * width + first_x) * 4
                src2 = (next_y * width + next_x) * 4
                first_row = base.pixels[src1:src1 + sx * 4]
                next_row = base.pixels[src2:src2 + sx * 4] if blend else first_row
                row_pixels = array.array('f')
                if blend:
                    for col in range(sx):
                        offset = col * 4
                        for channel in range(3):
                            row_pixels.append(first_row[offset + channel] * (1.0 - blend) + next_row[offset + channel] * blend)
                        row_pixels.append(first_row[offset + 3])
                else:
                    row_pixels.extend(first_row)
                dst = (dest_row * width + dx) * 4
                preview.pixels[dst:dst + len(row_pixels)] = row_pixels
        preview.update()



def _validate_cpm_archive(zip_file):
    """Reject ambiguous or unsafe ZIP paths before mutating the Blender scene."""
    infos = zip_file.infolist()
    if len(infos) > 10000:
        raise ValueError('CPM project contains too many archive entries (maximum 10000)')
    seen = set()
    has_config = False
    for member in infos:
        if member.is_dir():
            continue
        name = member.filename
        normalized = name.replace(chr(92), '/')
        parts = normalized.split('/')
        if (not name or '\\' in name or normalized.startswith('/')
                or '\x00' in normalized or '..' in parts
                or (parts and ':' in parts[0])):
            raise ValueError('Unsafe CPM archive path: ' + repr(name))
        if normalized in seen:
            raise ValueError('Duplicate CPM archive path: ' + normalized)
        seen.add(normalized)
        if member.flag_bits & 0x1:
            raise ValueError('Encrypted CPM archive entries are not supported: ' + normalized)
        unix_mode = member.external_attr >> 16
        if stat.S_ISLNK(unix_mode):
            raise ValueError('Symbolic links are not supported in CPM projects: ' + normalized)
        if normalized == 'config.json':
            has_config = True
    if not has_config:
        raise ValueError('config.json not found in cpmproject')


def _validate_copy_transform_references(scene, import_id):
    objects_by_store_id = {}
    for obj in bpy.data.objects:
        if obj.get('cpm_import_id', '') != import_id:
            continue
        raw_id = obj.get('cpm_store_id', obj.get('cpm_root_store_id'))
        if raw_id is None:
            continue
        try:
            store_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        objects_by_store_id.setdefault(store_id, []).append(obj)
    unresolved = []
    ambiguous = []
    for obj in bpy.data.objects:
        if obj.get('cpm_import_id', '') != import_id:
            continue
        raw = obj.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            effect = json.loads(raw)
            if not isinstance(effect, dict):
                raise ValueError('copyTransform must be an object')
            if 'storeID' not in effect:
                continue
            store_id = int(effect['storeID'])
        except (TypeError, ValueError, OverflowError):
            unresolved.append({'object': obj.name, 'reason': 'invalid copyTransform storeID'})
            continue
        matches = objects_by_store_id.get(store_id, [])
        if not matches:
            unresolved.append({'object': obj.name, 'storeID': store_id})
        elif len(matches) > 1:
            ambiguous.append({'object': obj.name, 'storeID': store_id, 'matches': [match.name for match in matches]})
    scene['cpm_copy_transform_validation_summary'] = json.dumps(
        {'unresolved': unresolved, 'ambiguous': ambiguous},
        separators=(',', ':')
    )


def _apply_copy_color_material_preview(target, color_source=None):
    """Drive a per-element material tint directly from the CPM color source."""
    color_source = color_source or target
    if target.type != 'MESH' or not target.data.materials:
        return False
    material = target.data.materials[0]
    if material is None:
        return False
    # Untinted texture materials are shared by default. Copy before adding a
    # source-specific driver so one element cannot recolor its siblings.
    if not material.name.startswith('CPM_Element_') or material.users > 1:
        material = material.copy()
        material.name = 'CPM_Element_CopyColor_' + target.name
        target.data.materials[0] = material
    if not material.use_nodes or material.node_tree is None:
        return False
    tree = material.node_tree
    shader = next((node for node in tree.nodes if node.type == 'BSDF_PRINCIPLED'), None)
    if shader is None:
        return False
    texture_enabled = bool(target.get('cpm_texture', True)) and int(target.get('cpm_texture_size', 1) or 0) != 0
    recolor = bool(target.get('cpm_recolor', False))
    color_socket = shader.inputs.get('Base Color')
    if color_socket is None:
        return False
    tint_socket = None
    tint_node = None
    if not texture_enabled:
        if color_socket.is_linked:
            return False
        data_path = 'nodes["' + shader.name + '"].inputs["Base Color"].default_value'
    elif recolor:
        tint_node = tree.nodes.get('CPM_Recolor_Multiply')
        if tint_node is None:
            return False
        tint_socket = tint_node.inputs[2]
        data_path = 'nodes["' + tint_node.name + '"].inputs[2].default_value'
    else:
        tint_node = tree.nodes.get('CPM_CopyColor_Multiply')
        if tint_node is None:
            tint_node = tree.nodes.new(type='ShaderNodeMixRGB')
            tint_node.name = 'CPM_CopyColor_Multiply'
            tint_node.blend_type = 'MULTIPLY'
            tint_node.inputs[0].default_value = 1.0
            links = list(color_socket.links)
            if links:
                source_socket = links[0].from_socket
                for link in links:
                    tree.links.remove(link)
                tree.links.new(source_socket, tint_node.inputs[1])
            else:
                tint_node.inputs[1].default_value = color_socket.default_value
            tree.links.new(tint_node.outputs['Color'], color_socket)
        tint_socket = tint_node.inputs[2]
        data_path = 'nodes["' + tint_node.name + '"].inputs[2].default_value'

    expressions = (
        'fmod(floor(color_value / 65536.0), 256.0) / 255.0',
        'fmod(floor(color_value / 256.0), 256.0) / 255.0',
        'fmod(color_value, 256.0) / 255.0',
    )
    for channel, expression in enumerate(expressions):
        try:
            tree.driver_remove(data_path, channel)
        except (TypeError, RuntimeError):
            pass
        curve = tree.driver_add(data_path, channel)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'color_value'
        variable.type = 'SINGLE_PROP'
        variable.targets[0].id = color_source
        variable.targets[0].data_path = '["cpm_anim_color_rgb"]'
        driver.expression = expression

    if bool(target.get('cpm_glow', False)):
        emission = shader.inputs.get('Emission Color') or shader.inputs.get('Emission')
        if emission is not None:
            for link in list(emission.links):
                tree.links.remove(link)
            if tint_node is not None:
                tree.links.new(tint_node.outputs['Color'], emission)
            else:
                emission_path = 'nodes["' + shader.name + '"].inputs["' + emission.name + '"].default_value'
                for channel, expression in enumerate(expressions):
                    try:
                        tree.driver_remove(emission_path, channel)
                    except (TypeError, RuntimeError):
                        pass
                    curve = tree.driver_add(emission_path, channel)
                    driver = curve.driver
                    driver.type = 'SCRIPTED'
                    variable = driver.variables.new()
                    variable.name = 'color_value'
                    variable.type = 'SINGLE_PROP'
                    variable.targets[0].id = color_source
                    variable.targets[0].data_path = '["cpm_anim_color_rgb"]'
                    driver.expression = expression
        strength = shader.inputs.get('Emission Strength')
        if strength is not None:
            strength.default_value = 1.0
    return True


def _cpm_action_visibility_value(action, slot, frame):
    """Sample the CPM visibility F-curve without depending on hidden-object evaluation."""
    if action is None or slot is None:
        return None
    for layer in action.layers:
        for action_strip in layer.strips:
            try:
                channelbag = action_strip.channelbag(slot)
            except (TypeError, RuntimeError):
                channelbag = None
            if channelbag is None:
                continue
            curve = channelbag.fcurves.find(data_path='["cpm_anim_visible"]', index=0)
            if curve is not None:
                return bool(curve.evaluate(frame) >= 0.5)
    return None


def _cpm_object_visibility_value(obj, scene):
    """Read active action/NLA visibility curves, falling back to the base property."""
    animation_data = obj.animation_data
    if animation_data is not None:
        if animation_data.action is not None:
            slot_id = str(animation_data.action.get('cpm_animation_slot', ''))
            slot = animation_data.action.slots.get(slot_id) if slot_id else (animation_data.action.slots[0] if len(animation_data.action.slots) else None)
            value = _cpm_action_visibility_value(animation_data.action, slot, scene.frame_current)
            if value is not None:
                return value
        for track in animation_data.nla_tracks:
            if track.mute:
                continue
            for strip in track.strips:
                if scene.frame_current < strip.frame_start or scene.frame_current > strip.frame_end:
                    continue
                action = strip.action
                slot = getattr(strip, 'action_slot', None)
                if slot is None and action is not None and len(action.slots):
                    slot = action.slots[0]
                if action is None or slot is None:
                    continue
                scale = max(float(getattr(strip, 'scale', 1.0)), 1e-8)
                action_frame = float(strip.action_frame_start) + (float(scene.frame_current) - float(strip.frame_start)) / scale
                if bool(getattr(strip, 'use_reverse', False)):
                    action_frame = float(strip.action_frame_end) - (action_frame - float(strip.action_frame_start))
                value = _cpm_action_visibility_value(action, slot, action_frame)
                if value is not None:
                    return value
    return bool(obj.get('cpm_anim_visible', True))


def apply_cpm_visibility_copy_frame(scene):
    """Apply CPM animated visibility and copyVis state to imported objects."""
    import_id = str(scene.get('cpm_import_id', ''))
    if not import_id:
        return
    objects = [obj for obj in bpy.data.objects if obj.get('cpm_import_id', '') == import_id]
    by_store = {}
    for obj in objects:
        raw_id = obj.get('cpm_store_id', obj.get('cpm_root_store_id'))
        if raw_id is not None:
            try:
                by_store.setdefault(int(raw_id), []).append(obj)
            except (TypeError, ValueError, OverflowError):
                pass
    visibility_cache = {}
    def chain_visible(obj):
        current = obj
        while current is not None:
            # CPM root "show" controls the vanilla part only. Custom child
            # geometry remains renderable when that vanilla part is disabled.
            is_ancestor_root = current is not obj and 'cpm_root_id' in current
            if current not in visibility_cache:
                visibility_cache[current] = _cpm_object_visibility_value(current, scene)
            if ((not is_ancestor_root and not visibility_cache[current])
                    or bool(current.get('cpm_hidden', False))):
                return False
            current = current.parent
        return True
    for obj in objects:
        visible = chain_visible(obj)
        raw = obj.get('cpm_copy_transform', '')
        if raw:
            try:
                effect = json.loads(raw)
                if isinstance(effect, dict) and effect.get('cv', False):
                    matches = by_store.get(int(effect.get('storeID', -1)), [])
                    if len(matches) == 1 and matches[0] is not obj:
                        visible = visible and chain_visible(matches[0])
            except (TypeError, ValueError, OverflowError):
                pass
        try:
            obj.hide_viewport = not visible
            obj.hide_render = not visible
        except (AttributeError, RuntimeError):
            pass


def ensure_cpm_visibility_copy_handler():
    remove_cpm_visibility_copy_handler()
    bpy.app.handlers.frame_change_post.append(apply_cpm_visibility_copy_frame)


def remove_cpm_visibility_copy_handler():
    for handler in list(bpy.app.handlers.frame_change_post):
        if getattr(handler, '__name__', '') == 'apply_cpm_visibility_copy_frame':
            bpy.app.handlers.frame_change_post.remove(handler)


def _apply_copy_transform_preview(scene, import_id):
    """Preview CPM transform-copy channels with Blender drivers; leave source JSON untouched."""
    objects_by_store_id = {}
    active_objects = [obj for obj in bpy.data.objects if obj.get('cpm_import_id', '') == import_id]
    # Keep visibility animation on a custom property. A frame handler applies
    # CPM's combined visibility semantics through Blender's per-view-layer hide_set.
    for obj in active_objects:
        obj['cpm_anim_visible'] = bool(obj.get('cpm_anim_visible', not obj.hide_get()))
    for obj in active_objects:
        raw_id = obj.get('cpm_store_id', obj.get('cpm_root_store_id'))
        if raw_id is None:
            continue
        try:
            store_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        objects_by_store_id.setdefault(store_id, []).append(obj)

    applied = []
    unsupported = []
    for target in active_objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            effect = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(effect, dict) or 'storeID' not in effect:
            continue
        try:
            matches = objects_by_store_id.get(int(effect['storeID']), [])
        except (TypeError, ValueError, OverflowError):
            continue
        if len(matches) != 1 or matches[0] is target:
            continue
        source = matches[0]
        # A parent depending on one of its descendants would create a dependency cycle.
        ancestor = source.parent
        cyclic = False
        while ancestor is not None:
            if ancestor is target:
                cyclic = True
                break
            ancestor = ancestor.parent
        if cyclic:
            unsupported.append({'object': target.name, 'reason': 'copyTransform dependency cycle'})
            continue
        try:
            multiplier = float(effect.get('multiply', 1.0))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(multiplier):
            continue
        driver_axes = {}
        for data_path, axes in (
            ('location', ('px', 'py', 'pz')),
            ('rotation_euler', ('rx', 'ry', 'rz')),
            ('scale', ('sx', 'sy', 'sz')),
        ):
            for axis, flag in enumerate(axes):
                if not effect.get(flag, False):
                    continue
                try:
                    base_key = 'cpm_copy_transform_base_' + data_path
                    if base_key not in target:
                        target[base_key] = [float(value) for value in getattr(target, data_path)]
                    base_values = target[base_key]
                    curve = target.driver_add(data_path, axis)
                    driver = curve.driver
                    driver.type = 'SCRIPTED'
                    variable = driver.variables.new()
                    variable.name = 'source_value'
                    variable.type = 'SINGLE_PROP'
                    variable.targets[0].id = source
                    variable.targets[0].data_path = data_path + '[' + str(axis) + ']'
                    expression = 'source_value * ' + repr(multiplier)
                    if effect.get('additive', False):
                        expression = repr(float(base_values[axis])) + ' + ' + expression
                    driver.expression = expression
                    driver_axes.setdefault(data_path, [False, False, False])[axis] = True
                    applied.append({'object': target.name, 'source': source.name, 'channel': data_path, 'axis': axis})
                except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
                    unsupported.append({'object': target.name, 'channel': data_path, 'axis': axis, 'reason': str(exc)})
        if driver_axes:
            target['cpm_copy_transform_driver_axes'] = json.dumps(driver_axes, separators=(',', ':'))
        # CPM v1 has used both `r` (loader) and `color` (editor serializer).
        # Accept either flag while preserving the original JSON document.
        if effect.get('color', effect.get('r', False)):
            if 'cpm_anim_color_rgb' in source:
                target['cpm_copy_transform_base_color_rgb'] = int(target.get('cpm_anim_color_rgb', 0))
                try:
                    curve = target.driver_add('["cpm_anim_color_rgb"]')
                    driver = curve.driver
                    driver.type = 'SCRIPTED'
                    variable = driver.variables.new()
                    variable.name = 'source_color'
                    variable.type = 'SINGLE_PROP'
                    variable.targets[0].id = source
                    variable.targets[0].data_path = '["cpm_anim_color_rgb"]'
                    driver.expression = 'source_color'
                    target['cpm_copy_transform_color_driver'] = True
                    if _apply_copy_color_material_preview(target, source):
                        applied.append({'object': target.name, 'source': source.name, 'channel': 'color', 'axis': 0})
                    else:
                        unsupported.append({'object': target.name, 'reason': 'copyColor property follows its source, but this material mode has no supported tint preview'})
                except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
                    unsupported.append({'object': target.name, 'channel': 'color', 'reason': str(exc)})
            else:
                unsupported.append({'object': target.name, 'reason': 'copyColor source has no editable CPM RGB property'})
        if effect.get('cv', False):
            applied.append({'object': target.name, 'source': source.name, 'channel': 'visibility', 'axis': 0})
    try:
        bpy.context.view_layer.update()
    except (AttributeError, RuntimeError):
        pass
    scene['cpm_copy_transform_preview_summary'] = json.dumps(
        {'applied': applied, 'unsupported': unsupported},
        separators=(',', ':')
    )


def refresh_copy_transform_preview(scene):
    """Rebuild Blender preview drivers after native copyTransform authoring."""
    import_id = str(scene.get('cpm_import_id', ''))
    if not import_id:
        return
    active_objects = [obj for obj in bpy.data.objects if obj.get('cpm_import_id', '') == import_id]
    for obj in active_objects:
        axes = {}
        try:
            axes = json.loads(obj.get('cpm_copy_transform_driver_axes', '{}'))
        except (TypeError, ValueError):
            axes = {}
        if isinstance(axes, dict):
            for data_path, enabled_axes in axes.items():
                if not isinstance(enabled_axes, (list, tuple)):
                    continue
                base_key = 'cpm_copy_transform_base_' + data_path
                base_values = obj.get(base_key)
                for axis, enabled in enumerate(enabled_axes[:3]):
                    if not enabled:
                        continue
                    try:
                        obj.driver_remove(data_path, axis)
                    except (TypeError, ValueError, RuntimeError):
                        pass
                    if base_values is not None and axis < len(base_values):
                        try:
                            values = list(getattr(obj, data_path))
                            values[axis] = float(base_values[axis])
                            setattr(obj, data_path, values)
                        except (AttributeError, TypeError, ValueError, IndexError, RuntimeError):
                            pass
                raw_effect = obj.get('cpm_copy_transform', '')
                try:
                    effect = json.loads(raw_effect) if raw_effect else {}
                except (TypeError, ValueError):
                    effect = {}
                channel_flags = {
                    'location': ('px', 'py', 'pz'),
                    'rotation_euler': ('rx', 'ry', 'rz'),
                    'scale': ('sx', 'sy', 'sz'),
                }.get(data_path, ())
                if not isinstance(effect, dict) or not any(effect.get(flag, False) for flag in channel_flags):
                    if base_key in obj:
                        del obj[base_key]
        if bool(obj.get('cpm_copy_transform_color_driver', False)):
            try:
                obj.driver_remove('["cpm_anim_color_rgb"]')
            except (TypeError, ValueError, RuntimeError):
                pass
            base_color = obj.get('cpm_copy_transform_base_color_rgb')
            if base_color is not None:
                obj['cpm_anim_color_rgb'] = int(base_color)
                _apply_copy_color_material_preview(obj, obj)
            raw_effect = obj.get('cpm_copy_transform', '')
            try:
                effect = json.loads(raw_effect) if raw_effect else {}
            except (TypeError, ValueError):
                effect = {}
            if not isinstance(effect, dict) or not effect.get('color', effect.get('r', False)):
                if 'cpm_copy_transform_base_color_rgb' in obj:
                    del obj['cpm_copy_transform_base_color_rgb']
        if 'cpm_copy_transform_driver_axes' in obj:
            del obj['cpm_copy_transform_driver_axes']
        if 'cpm_copy_transform_color_driver' in obj:
            del obj['cpm_copy_transform_color_driver']
    _apply_copy_transform_preview(scene, import_id)
    _validate_copy_transform_references(scene, import_id)
    apply_cpm_visibility_copy_frame(scene)


def _apply_cpm_template_membership(scene, import_id, editable_json_files):
    """Map CPM template display/part storeIDs onto editable Blender objects."""
    text_name = editable_json_files.get('template_settings.json')
    text_block = bpy.data.texts.get(text_name) if text_name else None
    if text_block is None:
        return
    try:
        settings = json.loads(text_block.as_string())
    except (TypeError, ValueError):
        return
    if not isinstance(settings, dict):
        return
    try:
        display_ids = {int(value) for value in settings.get('displayElems', [])}
    except (TypeError, ValueError, OverflowError):
        display_ids = set()
    args = settings.get('args', [])
    if not isinstance(args, list):
        args = []
    part_ids = []
    for index, arg in enumerate(args):
        try:
            values = {int(value) for value in arg.get('parts', [])} if isinstance(arg, dict) else set()
        except (TypeError, ValueError, OverflowError):
            values = set()
        part_ids.append((index, values))
    for obj in bpy.data.objects:
        if obj.get('cpm_import_id', '') != import_id:
            continue
        raw_id = obj.get('cpm_store_id', obj.get('cpm_root_store_id'))
        try:
            store_id = int(raw_id)
        except (TypeError, ValueError, OverflowError):
            continue
        obj['cpm_template_element'] = store_id in display_ids
        obj['cpm_template_arg_parts'] = [index for index, values in part_ids if store_id in values]


def _validate_cpm_config(data):
    """Validate the version and hierarchy shape before changing the Blender scene."""
    if not isinstance(data, dict):
        raise ValueError('CPM config.json must contain a JSON object')
    if isinstance(data.get('version'), bool) or data.get('version') != 1:
        raise ValueError('Unsupported CPM project version: {}; this add-on supports version 1'.format(data.get('version')))
    elements = data.get('elements')
    if not isinstance(elements, list):
        raise ValueError('Invalid CPM config: elements must be a list')
    skin_size = data.get('skinSize')
    if not isinstance(skin_size, dict):
        raise ValueError('Invalid CPM config: skinSize must contain positive x and y dimensions')
    for axis in ('x', 'y'):
        try:
            dimension = float(skin_size[axis])
        except (KeyError, TypeError, ValueError):
            raise ValueError('Invalid CPM config: skinSize must contain positive x and y dimensions')
        if not math.isfinite(dimension) or dimension <= 0:
            raise ValueError('Invalid CPM config: skinSize must contain positive finite dimensions')
    pending = [(elements, 0)]
    total = 0
    while pending:
        nodes, depth = pending.pop()
        if depth > 128:
            raise ValueError('CPM element hierarchy exceeds the supported depth of 128')
        for node in nodes:
            total += 1
            if total > 100000:
                raise ValueError('CPM project contains too many elements (maximum 100000)')
            if not isinstance(node, dict):
                raise ValueError('CPM elements and children must be JSON objects')
            if depth == 0:
                root_id = str(node.get('id', '')).lower()
                if node.get('customPart', False) and root_id not in cpm_root_model:
                    raise ValueError('Unsupported CPM custom root type: ' + root_id)
                if node.get('dup', False) and not node.get('customPart', False) and root_id not in alex_model:
                    raise ValueError('Unsupported duplicated CPM root type: ' + root_id)
            children = node.get('children', [])
            if not isinstance(children, list):
                raise ValueError('CPM element children must be a list')
            if children:
                pending.append((children, depth + 1))


def load(context,
         filepath,
         import_uvs = True,               # import face uvs
         import_textures = True,          # import textures into materials
         recenter_to_origin = True,       # recenter model to origin, overrides translate origin
         working_scale = 0.1,
         **kwargs):
    """Main import function"""

    with zipfile.ZipFile(filepath) as zip_file:
        _validate_cpm_archive(zip_file)
        try:
            with zip_file.open('config.json') as json_file:
                data = json.load(json_file)
        except (UnicodeDecodeError, ValueError) as exc:
            raise ValueError('CPM config.json is not valid JSON') from exc
        _validate_cpm_config(data)

        material = None
        # Keep non-config archive members byte-for-byte in Blender Text datablocks.
        # This preserves animations, descriptions, tags, and auxiliary textures.
        try:
            previous = json.loads(context.scene.get('cpmproject_archive_entries', '[]'))
        except (TypeError, ValueError):
            previous = []
        for entry in previous:
            old_text = bpy.data.texts.get(entry.get('text', '')) if isinstance(entry, dict) else None
            if old_text:
                bpy.data.texts.remove(old_text)
        archive_entries = []
        for member in zip_file.infolist():
            name = member.filename
            normalized = name.replace(chr(92), '/')
            if member.is_dir() or name == 'config.json':
                continue
            payload = zip_file.read(member)
            text_name = 'CPM_ARCHIVE_' + hashlib.sha256(name.encode('utf-8')).hexdigest()[:16]
            archive_text = bpy.data.texts.get(text_name) or bpy.data.texts.new(text_name)
            archive_text.clear()
            compressed_payload = zlib.compress(payload, 9)
            archive_text.write(base64.b64encode(compressed_payload).decode('ascii'))
            archive_entries.append({'path': name, 'text': text_name, 'encoding': 'zlib-base64-v1'})
        context.scene['cpmproject_archive_entries'] = json.dumps(archive_entries, separators=(',', ':'))
        context.scene['cpmproject_skin_image'] = ''

        # Project documents are exposed as editable Blender Text datablocks rather
        # than being locked inside the preservation archive.
        editable_json_files = {}
        for member_name in zip_file.namelist():
            if (member_name == 'description.json' or member_name in ('templates.json', 'template_settings.json', 'anim_enc.json')
                    or (member_name.startswith('tags/') and member_name.endswith('.json'))
                    or (member_name.startswith('animations/') and member_name.endswith('.json'))):
                try:
                    payload_text = zip_file.read(member_name).decode('utf-8')
                    json.loads(payload_text)  # Reject malformed JSON from the editable document map.
                except (UnicodeDecodeError, ValueError):
                    continue
                text_name = 'CPM_' + hashlib.sha256(member_name.encode('utf-8')).hexdigest()[:16]
                text_block = bpy.data.texts.get(text_name) or bpy.data.texts.new(text_name)
                text_block.clear()
                text_block.write(payload_text)
                editable_json_files[member_name] = text_name
        context.scene['cpm_editable_json_files'] = json.dumps(editable_json_files, separators=(',', ':'))

        # Mirror CPM description, tag and template documents into Scene custom
        # properties so they can be edited without opening raw Text datablocks.
        for document_path, text_name in editable_json_files.items():
            if document_path.startswith('animations/'):
                continue
            text_block = bpy.data.texts.get(text_name)
            if text_block is None:
                continue
            try:
                document = json.loads(text_block.as_string())
            except (TypeError, ValueError):
                continue
            if document_path == 'description.json':
                camera = document.get('cam', {}) if isinstance(document, dict) else {}
                if not isinstance(camera, dict):
                    camera = {}
                context.scene['cpm_description_name'] = str(document.get('name', ''))
                context.scene['cpm_description_text'] = str(document.get('desc', ''))
                context.scene['cpm_description_copy_protection'] = str(camera.get('copyProt', 'normal'))
                context.scene['cpm_description_camera_zoom'] = float(camera.get('zoom', 0.0) or 0.0)
                for field in ('look', 'pos'):
                    vector = camera.get(field, {})
                    if isinstance(vector, dict):
                        context.scene['cpm_description_camera_' + field] = [float(vector.get(axis, 0.0)) for axis in ('x', 'y', 'z')]
            elif document_path.startswith('tags/') and document_path.endswith('.json'):
                category = document_path.split('/')[-1][:-5]
                tags = document.get('tags', []) if isinstance(document, dict) else []
                context.scene['cpm_tags_' + category] = json.dumps(tags, separators=(',', ':'))
            elif document_path == 'templates.json':
                context.scene['cpm_templates'] = json.dumps(document.get('templates', []), separators=(',', ':'))
            elif document_path == 'template_settings.json':
                context.scene['cpm_template_texture'] = bool(document.get('texture', False))
                context.scene['cpm_template_args'] = json.dumps(document.get('args', []), separators=(',', ':'))
                context.scene['cpm_template_display_elements'] = json.dumps(document.get('displayElems', []), separators=(',', ':'))

        # Import the optional 256x256 model icon as an editable image.
        context.scene['cpm_desc_icon_image'] = ''
        context.scene['cpm_desc_icon_pixel_hash'] = ''
        context.scene['cpm_desc_icon_warning'] = ''
        context.scene['cpm_desc_icon_removed'] = False
        if 'desc_icon.png' in zip_file.namelist():
            icon_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
            try:
                icon_file.write(zip_file.read('desc_icon.png'))
                icon_file.flush()
                icon_file.close()
                icon_image = bpy.data.images.load(icon_file.name)
                if tuple(icon_image.size) != (256, 256):
                    context.scene['cpm_desc_icon_warning'] = 'CPM desc_icon.png must be 256x256; the original file will be preserved unchanged.'
                    bpy.data.images.remove(icon_image)
                else:
                    context.scene['cpm_desc_icon_pixel_hash'] = hashlib.sha256(array.array('f', icon_image.pixels[:]).tobytes()).hexdigest()
                    icon_image.pack()
                    icon_image.name = 'desc_icon.png'
                    context.scene['cpm_desc_icon_image'] = icon_image.name
            finally:
                if os.path.exists(icon_file.name):
                    os.unlink(icon_file.name)

        # textures
        if import_textures and 'skin.png' in zip_file.namelist():
            texture_data = zip_file.read("skin.png")

            temp_file = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
            temp_file.write(texture_data)
            temp_file.flush()
            temp_file.close()

            image = bpy.data.images.load(temp_file.name)
            # Keep a pixel baseline so an untouched skin can be restored byte-for-byte.
            context.scene['cpm_skin_pixel_hash'] = hashlib.sha256(array.array('f', image.pixels[:]).tobytes()).hexdigest()
            image.pack()
            os.unlink(temp_file.name)
            bpy.context.view_layer.update()
            image.name = 'skin.png'
            context.scene['cpmproject_skin_image'] = image.name

            material = bpy.data.materials.new(name="skin")
            try:
                material.surface_render_method = 'BLENDED'
            except (AttributeError, TypeError):
                material.blend_method = 'BLEND'
            material.use_nodes = True
            tree = material.node_tree
            nodes = tree.nodes

            for node in nodes:
                nodes.remove(node)

            image_texture_node = nodes.new(type='ShaderNodeTexImage')
            image_texture_node.image = image
            image_texture_node.interpolation = 'Closest'

            diffuse_node = nodes.new(type='ShaderNodeBsdfPrincipled')
            diffuse_node.inputs['Roughness'].default_value = 1.0

            material_output_node = nodes.new(type='ShaderNodeOutputMaterial')

            links = tree.links

            links.new(image_texture_node.outputs['Color'], diffuse_node.inputs['Base Color'])
            links.new(image_texture_node.outputs['Alpha'], diffuse_node.inputs['Alpha'])
            links.new(diffuse_node.outputs['BSDF'], material_output_node.inputs['Surface'])

            auto_arrange_nodes(tree)

        # Load every editable CPM texture sheet (skin, list icon, cape, elytra).
        # Armor sheets are generated by CPM but are also accepted if explicitly present.
        texture_materials = {'skin': material}
        texture_images = {}
        texture_pixel_hashes = {}
        for sheet_name in ('list_icon', 'cape', 'elytra', 'armor1', 'armor2'):
            image_path = sheet_name + '.png'
            if image_path not in zip_file.namelist():
                continue
            payload = zip_file.read(image_path)
            temp_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
            try:
                temp_file.write(payload)
                temp_file.flush()
                temp_file.close()
                image = bpy.data.images.load(temp_file.name)
                texture_pixel_hashes[sheet_name] = hashlib.sha256(array.array('f', image.pixels[:]).tobytes()).hexdigest()
                image.pack()
                image.name = image_path
                texture_images[sheet_name] = image.name
                tex_material = bpy.data.materials.new(name='CPM_' + sheet_name)
                tex_material.use_nodes = True
                try:
                    tex_material.surface_render_method = 'BLENDED'
                except (AttributeError, TypeError):
                    tex_material.blend_method = 'BLEND'
                nodes = tex_material.node_tree.nodes
                nodes.clear()
                image_node = nodes.new(type='ShaderNodeTexImage')
                image_node.image = image
                image_node.interpolation = 'Closest'
                shader = nodes.new(type='ShaderNodeBsdfPrincipled')
                shader.inputs['Roughness'].default_value = 1.0
                output = nodes.new(type='ShaderNodeOutputMaterial')
                tex_material.node_tree.links.new(image_node.outputs['Color'], shader.inputs['Base Color'])
                tex_material.node_tree.links.new(image_node.outputs['Alpha'], shader.inputs['Alpha'])
                tex_material.node_tree.links.new(shader.outputs['BSDF'], output.inputs['Surface'])
                texture_materials[sheet_name] = tex_material
            finally:
                if os.path.exists(temp_file.name):
                    os.unlink(temp_file.name)
        context.scene['cpm_texture_images'] = json.dumps(texture_images, separators=(',', ':'))
        context.scene['cpm_texture_pixel_hashes'] = json.dumps(texture_pixel_hashes, separators=(',', ':'))


        # Geometry and texture-sheet settings.
        context.scene['cpm_texture_settings'] = json.dumps(data.get('textures', {}), separators=(',', ':'))
        setup_cpm_texture_animation_previews(context.scene, texture_materials, texture_images)
        objects = []
        # Distinguish successive imports in the same scene. Export must never
        # accidentally pick stale roots from an earlier imported project.
        import_id = uuid.uuid4().hex
        context.scene['cpm_import_id'] = import_id
        unsupported_roots = [
            str(element.get('id', ''))
            for element in data['elements']
            if str(element.get('id', '')).lower() not in alex_model
            and str(element.get('id', '')).lower() not in cpm_root_model
        ]
        context.scene['cpm_import_warnings'] = json.dumps(
            ['Unknown CPM root ID preserved as a non-runtime placeholder: ' + root_id for root_id in unsupported_roots],
            separators=(',', ':')
        )

        skin_size = [data['skinSize']['x'], data['skinSize']['y']]
        context.scene['cpm_skin_size'] = [int(skin_size[0]), int(skin_size[1])]
        # CPM's default/classic player arms are 4 units wide; slim arms are 3.
        # The original Blender proxy geometry was hard-coded to the slim layout.
        skin_type = str(data.get('skinType', 'default')).lower()
        # CPM treats unknown skin types as the classic/default layout.
        use_classic_arms = skin_type != 'slim'
        # CPM project-wide settings are editable on the Blender Scene custom properties.
        scene = context.scene
        scene['cpm_skin_type'] = str(data.get('skinType', 'default'))
        scene['cpm_scaling'] = float(data.get('scaling', 0.0) or 0.0)
        scene['cpm_remove_bed_offset'] = bool(data.get('removeBedOffset', False))
        default_remove_armor_offset = not any(bool(element.get('dup', False)) for element in data['elements'])
        scene['cpm_remove_armor_offset'] = bool(data.get('removeArmorOffset', default_remove_armor_offset))
        scene['cpm_enable_invis_glow'] = bool(data.get('enableInvisGlow', False))
        scene['cpm_hide_head_if_skull'] = bool(data.get('hideHeadIfSkull', True))
        scene['cpm_model_id'] = str(data.get('modelId', ''))
        scene['cpm_scaling_ex'] = json.dumps(data.get('scalingEx', {}), separators=(',', ':'))
        scene['cpm_first_person_hand'] = json.dumps(data.get('firstPersonHand', {}), separators=(',', ':'))
        # Retain source config for loss-minimizing export of fields not yet supported.
        source_text_name = context.scene.get('cpmproject_source_text', 'CPMProject_Source_Config')
        source_text = bpy.data.texts.get(source_text_name) or bpy.data.texts.new(source_text_name)
        source_text.clear()
        source_text.write(json.dumps(data, separators=(',', ':')))
        context.scene['cpmproject_source_text'] = source_text.name

        for root_index, element in enumerate(data['elements']):
            element_id = str(element.get('id', '')).lower()
            default = alex_model.get(element_id)
            custom_default = cpm_root_model.get(element_id)
            # Unknown CPM root IDs are still meaningful hierarchy nodes. Represent
            # them as empties instead of silently dropping their metadata/children.
            is_group_empty = default is None and custom_default is None
            if default is None:
                default = custom_default or {
                    'pos': [0, 0, 0], 'offset': [0, 0, 0],
                    'size': [0, 0, 0], 'uv': None,
                }
            if use_classic_arms and element_id in ('left_arm', 'right_arm'):
                default = dict(default)
                default['size'] = list(default['size'])
                default['offset'] = list(default['offset'])
                default['size'][0] = 4
                default['offset'][0] = 1 if element_id == 'left_arm' else -1
            pos = vec3_add(default['pos'], [0, -24, 0])
            element_pos = element.get('pos', {})
            pos = vec3_add(pos, [
                float(element_pos.get('x', 0.0)),
                float(element_pos.get('y', 0.0)),
                float(element_pos.get('z', 0.0)),
            ])
            offset = default['offset']
            size = default['size']
            root_rotation = element.get('rotation', {})
            rotation = [
                float(root_rotation.get('x', 0.0)),
                float(root_rotation.get('y', 0.0)),
                float(root_rotation.get('z', 0.0)),
            ]

            # Include duplicate vanilla parts and custom CPM root groups. A stable
            # source index distinguishes roots even when their CPM IDs are equal.
            object_name = element_id
            if bpy.data.objects.get(object_name) is not None:
                object_name = '{}_{}'.format(element_id, root_index)
            if is_group_empty:
                cube = bpy.data.objects.new(object_name, None)
                cube.empty_display_type = 'PLAIN_AXES'
                cube.empty_display_size = 0.5
                cube.location = vec3_zy(vec3_add(pos, offset))
                cube.rotation_euler = Euler(tuple(math.radians(v) for v in vec3_zy(rotation)), 'XYZ')
                context.scene.collection.objects.link(cube)
            else:
                cube = add_cube(pos, offset, rotation, size, 0, object_name, False)
            cube['cpm_source_json'] = json.dumps(element, separators=(',', ':'))
            cube['cpm_root_is_group'] = bool(is_group_empty)
            cube['cpm_unsupported_root'] = bool(is_group_empty)
            cube['cpm_import_id'] = import_id
            if cube.type == 'MESH':
                cube['cpm_mesh_baseline'] = _cpm_mesh_signature(cube.data)
                cube['cpm_box_vertex_signs'] = _cpm_box_corner_signs(cube.data)
            cube['cpm_root_index'] = root_index
            cube['cpm_root_base_location'] = list(cube.location)
            cube['cpm_root_base_rotation'] = list(cube.rotation_euler)
            cube['cpm_root_id'] = element_id
            cube['cpm_root_custom_part'] = bool(element.get('customPart', False))
            cube['cpm_root_dup'] = bool(element.get('dup', False))
            # CPM assigns fixed storeIDs to the six standard vanilla roots even
            # when those IDs are omitted from config.json.
            vanilla_root_store_ids = {'head': 0, 'body': 1, 'left_arm': 2, 'right_arm': 3, 'left_leg': 4, 'right_leg': 5}
            root_store_id = element.get('storeID', vanilla_root_store_ids.get(element_id, 0))
            cube['cpm_root_store_id'] = str(int(root_store_id or 0))
            cube['cpm_root_show_in_editor'] = bool(element.get('showInEditor', True))
            cube['cpm_root_locked'] = bool(element.get('locked', False))
            cube['cpm_root_disable_vanilla_anim'] = bool(element.get('disableVanillaAnim', False))
            cube['cpm_root_name'] = str(element.get('name', ''))
            cube['cpm_root_name_color'] = int(element.get('nameColor', 0) or 0)

            uv = default.get('uv')
            if isinstance(uv, dict):
                uv = [uv['x'], uv['y']]
            if uv is None and custom_default is not None:
                uv = custom_default['uv']
            if uv is not None and import_uvs and cube.type == 'MESH':
                process_uv(cube, uv, size, skin_size, bool(default.get('mirror', False)))

            sheet_name = 'skin'
            if element_id == 'cape':
                sheet_name = 'cape'
            elif element_id.startswith('elytra_'):
                sheet_name = 'elytra'
            elif element_id in ('armor_helmet', 'armor_body', 'armor_left_arm', 'armor_right_arm', 'armor_left_foot', 'armor_right_foot'):
                sheet_name = 'armor1'
            elif element_id in ('armor_leggings_body', 'armor_left_leg', 'armor_right_leg'):
                sheet_name = 'armor2'
            root_material = texture_materials.get(sheet_name, material)
            if root_material is not None and cube.type == 'MESH':
                cube.data.materials.append(root_material)

            if element.get('show', True) is False:
                cube.hide_set(True)

            if 'children' in element:
                child_objects = process_children(element['children'], cube, pos, [0, 0, 0], root_material, skin_size, import_uvs, import_id)
                objects.extend(child_objects)


    # Keep CPM-native coordinates in each object's local space while displaying
    # the complete project at a configurable Blender working scale. Parenting
    # roots (rather than scaling their meshes) preserves UVs, animation channels,
    # child offsets, and the source JSON used by the exporter.
    try:
        working_scale = float(working_scale)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Blender working scale must be a finite number")
    if not math.isfinite(working_scale) or not 0.001 <= working_scale <= 10.0:
        raise ValueError("Blender working scale must be between 0.001 and 10")
    scale_anchor = bpy.data.objects.new(
        "CPM_Workspace_Scale_" + import_id[:8], None)
    scale_anchor.empty_display_type = 'CUBE'
    scale_anchor.empty_display_size = 0.25
    scale_anchor.location = (0.0, 0.0, 0.0)
    scale_anchor.rotation_euler = (0.0, 0.0, 0.0)
    scale_anchor.scale = (working_scale,) * 3
    scale_anchor["cpm_workspace_scale_anchor"] = True
    scale_anchor["cpm_import_id"] = import_id
    context.scene.collection.objects.link(scale_anchor)
    for root in context.scene.objects:
        if (root.get("cpm_import_id") == import_id
                and "cpm_root_index" in root):
            root.parent = scale_anchor
            root.matrix_parent_inverse.identity()
    context.scene["cpm_workspace_scale"] = working_scale
    context.scene["cpm_workspace_scale_anchor"] = scale_anchor.name

    _apply_cpm_template_membership(context.scene, import_id, editable_json_files)
    _import_cpm_animations(context.scene, editable_json_files, import_id)
    _validate_copy_transform_references(context.scene, import_id)
    _apply_copy_transform_preview(context.scene, import_id)
    ensure_cpm_visibility_copy_handler()
    apply_cpm_visibility_copy_frame(context.scene)
    return {"FINISHED"}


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


def _cpm_curve_signatures(channelbag):
    signatures = {}
    for curve in channelbag.fcurves:
        points = [
            [float(point.co.x), float(point.co.y), str(point.interpolation),
             float(point.handle_left.x), float(point.handle_left.y),
             float(point.handle_right.x), float(point.handle_right.y),
             str(point.handle_left_type), str(point.handle_right_type)]
            for point in curve.keyframe_points
        ]
        key = '{}:{}'.format(curve.data_path, curve.array_index)
        signatures[key] = hashlib.sha256(
            json.dumps(points, separators=(',', ':')).encode('utf-8')
        ).hexdigest()
    return signatures


def _import_cpm_animations(scene, editable_json_files, import_id=None):
    """Create one editable Blender Action per CPM animation component."""
    objects_by_store_id = {}
    for obj in bpy.data.objects:
        if import_id and obj.get('cpm_import_id', '') != import_id:
            continue
        raw_id = obj.get('cpm_store_id', obj.get('cpm_root_store_id'))
        if raw_id is None:
            continue
        try:
            store_id = str(int(raw_id))
        except (TypeError, ValueError):
            continue
        objects_by_store_id.setdefault(store_id, []).append(obj)
    duplicate_store_ids = sorted(sid for sid, targets in objects_by_store_id.items() if len(targets) > 1)
    unresolved_store_ids = set()
    unresolved_component_records = 0
    malformed_component_records = 0

    fps = float(scene.render.fps) / max(float(scene.render.fps_base), 1e-8)
    imported = []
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
        cpm_interpolator = str(animation.get('interpolator', 'poly_loop')).lower()
        blender_interpolation = ('CONSTANT' if cpm_interpolator == 'no_interpolate' else
                                 'LINEAR' if cpm_interpolator.startswith('linear_') else
                                 'SINE' if cpm_interpolator.startswith('trig_') else 'BEZIER')
        end_frame = 1.0 + (duration_ms / 1000.0) * fps
        if frame_count > 1 and end_frame <= 1.0:
            end_frame = float(frame_count)

        components_by_id = {}
        for frame_index, frame_data in enumerate(frames):
            if not isinstance(frame_data, dict) or not isinstance(frame_data.get('components'), list):
                continue
            for component in frame_data['components']:
                if not isinstance(component, dict) or 'storeID' not in component:
                    malformed_component_records += 1
                    continue
                try:
                    sid = str(int(component['storeID']))
                except (TypeError, ValueError):
                    malformed_component_records += 1
                    continue
                if sid in objects_by_store_id:
                    components_by_id.setdefault(sid, []).append((frame_index, component))
                else:
                    unresolved_component_records += 1
                    unresolved_store_ids.add(sid)

        imported_components = 0
        for store_id, keyed_frames in components_by_id.items():
            for obj in objects_by_store_id.get(store_id, []):
                action_name = ('CPM_' + archive_path.replace('/', '_').replace('.json', '') + '_' + obj.name)[:63]
                action = bpy.data.actions.new(action_name)
                slot = action.slots.new('OBJECT', obj.name[:60])
                layer = action.layers.new('CPM Animation')
                strip_data = layer.strips.new(type='KEYFRAME')
                channelbag = strip_data.channelbag(slot, ensure=True)
                base_location = list(obj.location)
                base_rotation = list(obj.rotation_euler)
                base_scale = list(obj.scale)
                action['cpm_animation_file'] = archive_path
                if import_id:
                    action['cpm_import_id'] = import_id
                action['cpm_animation_store_id'] = store_id
                action['cpm_animation_frame_count'] = frame_count
                action['cpm_animation_duration_ms'] = duration_ms
                action['cpm_animation_fps'] = fps
                action['cpm_animation_base_location'] = base_location
                action['cpm_animation_base_rotation'] = base_rotation
                action['cpm_animation_base_scale'] = base_scale
                action['cpm_animation_slot'] = slot.identifier
                for meta_key in ('name', 'additive', 'duration', 'priority', 'loop', 'interpolator', 'layerDefault', 'order', 'isProperty', 'group', 'command', 'layerControlled', 'maxValue', 'interpolateVal', 'mustFinish', 'hidden'):
                    if meta_key in animation and animation[meta_key] is not None:
                        action['cpm_meta_' + meta_key] = animation[meta_key]

                for frame_index, component in keyed_frames:
                    frame = 1.0 if frame_count <= 1 else 1.0 + (end_frame - 1.0) * frame_index / (frame_count - 1)
                    pos = component.get('pos', {}) if isinstance(component.get('pos'), dict) else {}
                    rot = component.get('rotation', {}) if isinstance(component.get('rotation'), dict) else {}
                    scale = component.get('scale', {}) if isinstance(component.get('scale'), dict) else {}
                    p = [float(pos.get(k, 0.0)) for k in ('x', 'y', 'z')]
                    r = [float(rot.get(k, 0.0)) for k in ('x', 'y', 'z')]
                    s = [float(scale.get(k, 1.0)) for k in ('x', 'y', 'z')]
                    blender_pos = (p[0], p[2], -p[1])
                    blender_rot = (math.radians(r[0]), math.radians(r[2]), math.radians(-r[1]))
                    for axis in range(3):
                        for path, value in (
                            ('location', base_location[axis] + blender_pos[axis]),
                            ('rotation_euler', base_rotation[axis] + blender_rot[axis]),
                            ('scale', base_scale[axis] * s[axis]),
                        ):
                            curve = channelbag.fcurves.find(data_path=path, index=axis)
                            if curve is None:
                                curve = channelbag.fcurves.new(data_path=path, index=axis)
                            point = curve.keyframe_points.insert(frame, value, options={'FAST'})
                            point.interpolation = blender_interpolation
                    obj['cpm_anim_visible'] = bool(component.get('show', True))
                    show_curve = channelbag.fcurves.find(data_path='["cpm_anim_visible"]', index=0)
                    if show_curve is None:
                        show_curve = channelbag.fcurves.new(data_path='["cpm_anim_visible"]', index=0)
                    point = show_curve.keyframe_points.insert(frame, 1.0 if bool(component.get('show', True)) else 0.0, options={'FAST'})
                    point.interpolation = 'CONSTANT'
                    color_text = str(component.get('color', '0')).strip().lstrip('#') or '0'
                    try:
                        rgb = int(color_text, 16) & 0xFFFFFF
                    except ValueError:
                        rgb = 0
                    obj['cpm_anim_color_rgb'] = rgb
                    color_curve = channelbag.fcurves.find(data_path='["cpm_anim_color_rgb"]', index=0)
                    if color_curve is None:
                        color_curve = channelbag.fcurves.new(data_path='["cpm_anim_color_rgb"]', index=0)
                    point = color_curve.keyframe_points.insert(frame, float(rgb), options={'FAST'})
                    point.interpolation = 'CONSTANT'

                for curve in channelbag.fcurves:
                    curve.update()
                action['cpm_animation_curve_signature'] = _cpm_action_signature(channelbag)
                action['cpm_animation_curve_signatures'] = json.dumps(
                    _cpm_curve_signatures(channelbag), separators=(',', ':')
                )
                obj.animation_data_create()
                track = obj.animation_data.nla_tracks.new()
                track.name = ('CPM ' + archive_path.rsplit('/', 1)[-1])[:63]
                nla_strip = track.strips.new(track.name, 1, action)
                nla_strip.action_slot = slot
                nla_strip.blend_type = 'REPLACE'
                track.mute = True
                imported_components += 1

        imported.append({'file': archive_path, 'frames': frame_count, 'components': imported_components,
                         'duration': duration_ms, 'name': str(animation.get('name', archive_path))})

    scene['cpm_animation_import_summary'] = json.dumps(imported, separators=(',', ':'))
    scene['cpm_animation_validation_summary'] = json.dumps({
        'unresolved_component_records': unresolved_component_records,
        'unresolved_store_ids': sorted(unresolved_store_ids),
        'duplicate_store_ids': duplicate_store_ids,
        'malformed_component_records': malformed_component_records,
    }, separators=(',', ':'))
    encoding_name = editable_json_files.get('anim_enc.json')
    if encoding_name:
        try:
            encoding = json.loads(bpy.data.texts[encoding_name].as_string())
            scene['cpm_anim_free_layers'] = json.dumps(encoding.get('freeLayers', []), separators=(',', ':'))
            scene['cpm_anim_default_values'] = json.dumps(encoding.get('defaultValues', {}), separators=(',', ':'))
        except (KeyError, TypeError, ValueError):
            pass



def parent_without_movement(child_obj, parent_obj):
    child_obj.parent = parent_obj

def process_children(children, parent, core_pos, rot, material, skin_size, import_uvs=True, import_id=None):
    objects = []
    for child in children:

        pos = child['pos']['x'], child['pos']['y'], child['pos']['z']
        #pos = vec3_add(pos, core_pos)
        offset = [child['offset']['x'], child['offset']['y'], child['offset']['z']]
        rot_euler = (child['rotation']['x'], child['rotation']['y'], child['rotation']['z'])
        size = [child['size']['x'], child['size']['y'], child['size']['z']]
        uv = [child['u'], child['v']]
        mirror = child['mirror']
        mcScale = child['mcScale']

        cube = add_cube(pos, offset, rot_euler, size, mcScale, child.get('name', 'CPM Element'))
        cube['cpm_mesh_baseline'] = _cpm_mesh_signature(cube.data)
        cube['cpm_box_vertex_signs'] = _cpm_box_corner_signs(cube.data)
        cube['cpm_face_topology_baseline'] = json.dumps(
            [list(poly.vertices) for poly in cube.data.polygons], separators=(',', ':'))
        cube['cpm_source_json'] = json.dumps(child, separators=(',', ':'))
        if import_id:
            cube['cpm_import_id'] = import_id
        if 'name' in child:
            cube['cpm_name'] = str(child['name'])
        if 'storeID' in child:
            cube['cpm_store_id'] = str(int(child['storeID'] or 0))
        # Expose CPM element settings as editable Blender custom properties.
        cube['cpm_show_in_editor'] = bool(child.get('show', True))
        cube['cpm_texture'] = bool(child.get('texture', True))
        cube['cpm_texture_size'] = int(child.get('textureSize', 1))
        cube['cpm_offset'] = [float(offset[0]), float(offset[1]), float(offset[2])]
        cube['cpm_mc_scale'] = float(mcScale)
        cube['cpm_rscale'] = [float(child.get('rscale', {}).get(k, 1.0)) for k in ('x', 'y', 'z')]
        cube['cpm_mesh_scale'] = [float(child.get('scale', {}).get(k, 1.0)) for k in ('x', 'y', 'z')]
        # CPM mesh scale and render scale both affect the visible result.
        # Keep their source values separately; object scale is the preview product.
        cube.scale = tuple(
            cube['cpm_mesh_scale'][i] * cube['cpm_rscale'][i]
            for i in range(3)
        )
        cube['cpm_color'] = str(child.get('color', '0'))
        color_text = str(child.get('color', '0')).strip().lstrip('#') or '0'
        try:
            cube['cpm_anim_color_rgb'] = int(color_text, 16) & 0xFFFFFF
        except ValueError:
            cube['cpm_anim_color_rgb'] = 0
        cube['cpm_glow'] = bool(child.get('glow', False))
        cube['cpm_recolor'] = bool(child.get('recolor', False))
        cube['cpm_hidden'] = bool(child.get('hidden', False))
        cube['cpm_single_tex'] = bool(child.get('singleTex', False))
        cube['cpm_extrude'] = bool(child.get('extrude', False))
        cube['cpm_locked'] = bool(child.get('locked', False))
        cube['cpm_name_color'] = int(child.get('nameColor', 0) or 0)
        cube['cpm_face_uv'] = json.dumps(child.get('faceUV')) if 'faceUV' in child else ''
        cube['cpm_item_renderer'] = str(child.get('itemRenderer', ''))
        cube['cpm_copy_transform'] = json.dumps(child.get('copyTransform')) if 'copyTransform' in child else ''

        if import_uvs:
            if bool(child.get('singleTex', False)):
                process_single_tex(cube, uv, size, skin_size, cube['cpm_texture_size'], mcScale)
            else:
                process_uv(cube, uv, size, skin_size, mirror)
            if 'faceUV' in child:
                process_faceuv(cube, child['faceUV'], skin_size)
            # Baseline lets export distinguish an untouched UV layout from an edit.
            cube['cpm_uv_baseline'] = json.dumps(
                [[round(float(value), 8) for value in loop.uv]
                 for loop in cube.data.uv_layers.active.data],
                separators=(',', ':')
            )
            cube['cpm_face_visibility_baseline'] = json.dumps(
                [not bool(face.hide) for face in cube.data.polygons],
                separators=(',', ':')
            )

        if material is not None:
            cube['cpm_base_material'] = material.name
        element_material = make_element_material(material, child, cube.name)
        if element_material is not None:
            cube.data.materials.append(element_material)

        parent_without_movement(cube, parent)
        cube['cpm_index'] = len(parent.children) - 1
        cube['cpm_import_location'] = list(cube.location)
        cube['cpm_import_rotation'] = list(cube.rotation_euler)
        cube['cpm_import_scale'] = list(cube.scale)

        if child.get('hidden', False):
            cube.hide_set(True)

        if 'children' in child:
            child_objects = process_children(child['children'], cube, pos, vec3_add(rot, rot_euler), material, skin_size, import_uvs, import_id)

            objects.extend(child_objects)

        objects.append(cube)

    return objects
