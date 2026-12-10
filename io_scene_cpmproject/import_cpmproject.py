import os
import zipfile
import json
import bpy
import math
from mathutils import Euler, Vector
import tempfile
import struct
import base64
import hashlib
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

# CPM RootModelValues from the runtime's version-1 model schema.
# Values are in CPM model units and are converted by add_cube().
cpm_root_pose_defaults = {
    'cape': {'pos': [0.0, 0.15, 2.9], 'rotation': [0.0, 180.0, -6.0]},
    'elytra_left': {'pos': [5.0, 0.0, 0.0], 'rotation': [15.0, 0.0, -15.0]},
    'elytra_right': {'pos': [-5.0, 0.0, 0.0], 'rotation': [15.0, 0.0, 15.0]},
}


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


def stable_store_id(seed, used_ids):
    salt = 0
    while True:
        token = '{}:{}'.format(seed, salt)
        value = int(hashlib.sha256(token.encode('utf-8')).hexdigest()[:15], 16)
        if value > 5 and value not in used_ids:
            return value
        salt += 1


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

def drive_material_color_socket(material, node, socket_index, obj):
    node_tree = material.node_tree
    for channel, color_channel in enumerate(('r', 'g', 'b')):
        data_path = 'nodes["' + node.name + '"].inputs[' + str(socket_index) + '].default_value'
        try:
            node_tree.driver_remove(data_path, channel)
        except (TypeError, RuntimeError):
            pass
        try:
            curve = node_tree.driver_add(data_path, channel)
            driver = curve.driver
            driver.type = 'SCRIPTED'
            variable = driver.variables.new()
            variable.name = 'src'
            variable.type = 'SINGLE_PROP'
            variable.targets[0].id = obj
            variable.targets[0].data_path = '["cpm_anim_color_' + color_channel + '"]'
            driver.expression = 'src/255.0'
        except (AttributeError, RuntimeError, TypeError):
            continue


def png_dimensions(payload):
    if len(payload) < 24 or payload[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    try:
        return struct.unpack('>II', payload[16:24])
    except struct.error:
        return None


def create_texture_material(image, name):
    material = bpy.data.materials.new(name=name)
    material.use_nodes = True
    try:
        material.surface_render_method = 'DITHERED'
    except (AttributeError, TypeError):
        material.blend_method = 'CLIP'
    nodes = material.node_tree.nodes
    nodes.clear()
    image_node = nodes.new(type='ShaderNodeTexImage')
    image_node.image = image
    image_node.interpolation = 'Closest'
    shader = nodes.new(type='ShaderNodeBsdfPrincipled')
    shader.inputs['Roughness'].default_value = 1.0
    output = nodes.new(type='ShaderNodeOutputMaterial')
    material.node_tree.links.new(image_node.outputs['Color'], shader.inputs['Base Color'])
    material.node_tree.links.new(image_node.outputs['Alpha'], shader.inputs['Alpha'])
    material.node_tree.links.new(shader.outputs['BSDF'], output.inputs['Surface'])
    auto_arrange_nodes(material.node_tree)
    return material


def load_template_image(sheet_name):
    asset_path = os.path.join(os.path.dirname(__file__), 'assets', sheet_name + '.png.b64')
    if not os.path.exists(asset_path):
        return None
    with open(asset_path, 'r', encoding='ascii') as asset_file:
        image_bytes = base64.b64decode(asset_file.read())
    temp_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
    try:
        temp_file.write(image_bytes)
        temp_file.flush()
        temp_file.close()
        image = bpy.data.images.load(temp_file.name)
        image.pack()
        image.name = 'CPM_Template_' + sheet_name
        return image
    finally:
        if os.path.exists(temp_file.name):
            os.unlink(temp_file.name)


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

def process_effect_uv(cube, uv, size, texture_size, sheet_size, single_tex=False, extrude=False, mc_scale=0.0, mirror=False):
    """Map CPM single-texture and extruded-plane UV modes."""
    if texture_size == 0:
        return
    texture_scale = abs(texture_size)
    dx, dy, dz = [abs(float(v)) for v in size]
    if extrude:
        width = dx * texture_scale
        height = dy * texture_scale
    elif single_tex and mc_scale == 0 and (dx == 0 or dy == 0 or dz == 0):
        if dx == 0:
            width, height = dz * texture_scale, dy * texture_scale
        elif dy == 0:
            width, height = dx * texture_scale, dz * texture_scale
        else:
            width, height = dx * texture_scale, dy * texture_scale
    else:
        side = max(math.ceil(dx), math.ceil(dy), math.ceil(dz)) * texture_scale
        width, height = side, side

    x0 = float(uv[0]) * texture_scale
    y0 = float(uv[1]) * texture_scale
    x1 = x0 + width
    y1 = y0 + height
    if bool(mirror) != (texture_size < 0):
        x0, x1 = x1, x0
    coords = (
        (x1 / sheet_size[0], 1.0 - y1 / sheet_size[1]),
        (x1 / sheet_size[0], 1.0 - y0 / sheet_size[1]),
        (x0 / sheet_size[0], 1.0 - y0 / sheet_size[1]),
        (x0 / sheet_size[0], 1.0 - y1 / sheet_size[1]),
    )
    uv_layer = cube.data.uv_layers.active.data
    for face in cube.data.polygons:
        for loop_index, coord in enumerate(coords):
            uv_layer[face.loop_start + loop_index].uv = coord


def load(context,
         filepath,
         import_uvs = True,               # import face uvs
         import_textures = True,          # import textures into materials
         recenter_to_origin = True,       # recenter model to origin, overrides translate origin
         **kwargs):
    """Main import function"""

    with zipfile.ZipFile(filepath) as zip_file:
        if 'config.json' not in zip_file.namelist():
            print('config.json not found in cpmproject')
            return {"CANCELLED"}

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
            if member.is_dir() or name == 'config.json' or name.startswith('/') or '..' in normalized.split('/'):
                continue
            payload = zip_file.read(member)
            text_name = 'CPM_ARCHIVE_' + hashlib.sha256(name.encode('utf-8')).hexdigest()[:16]
            archive_text = bpy.data.texts.get(text_name) or bpy.data.texts.new(text_name)
            archive_text.clear()
            archive_text.write(base64.b64encode(payload).decode('ascii'))
            archive_entries.append({'path': name, 'text': text_name})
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

        # Import the optional 256x256 model icon as an editable image.
        context.scene['cpm_desc_icon_image'] = ''
        if 'desc_icon.png' in zip_file.namelist():
            icon_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
            try:
                icon_file.write(zip_file.read('desc_icon.png'))
                icon_file.flush()
                icon_file.close()
                icon_image = bpy.data.images.load(icon_file.name)
                icon_image.pack()
                if tuple(icon_image.size) == (256, 256):
                    icon_image.name = 'desc_icon.png'
                    context.scene['cpm_desc_icon_image'] = icon_image.name
                else:
                    bpy.data.images.remove(icon_image)
            finally:
                if os.path.exists(icon_file.name):
                    os.unlink(icon_file.name)

        # Load project textures and CPM's bundled fallback sheets.
        if import_textures:
            if 'skin.png' in zip_file.namelist():
                payload = zip_file.read('skin.png')
                dimensions = png_dimensions(payload)
                if dimensions is not None and dimensions[0] <= 8192 and dimensions[1] <= 8192:
                    temp_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
                    try:
                        temp_file.write(payload)
                        temp_file.flush()
                        temp_file.close()
                        image = bpy.data.images.load(temp_file.name)
                        image.pack()
                        image.name = 'skin.png'
                        context.scene['cpmproject_skin_image'] = image.name
                    finally:
                        if os.path.exists(temp_file.name):
                            os.unlink(temp_file.name)
                else:
                    image = load_template_image('default')
            else:
                image = load_template_image('default')
            if image is not None:
                material = create_texture_material(image, 'skin')

        texture_materials = {'skin': material}
        texture_images = {}
        if import_textures:
            for sheet_name in ('list_icon', 'cape', 'elytra'):
                image_path = sheet_name + '.png'
                if image_path in zip_file.namelist():
                    payload = zip_file.read(image_path)
                    dimensions = png_dimensions(payload)
                    if dimensions is not None and dimensions[0] <= 8192 and dimensions[1] <= 8192:
                        temp_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
                        try:
                            temp_file.write(payload)
                            temp_file.flush()
                            temp_file.close()
                            image = bpy.data.images.load(temp_file.name)
                            image.pack()
                            image.name = image_path
                            texture_images[sheet_name] = image.name
                        finally:
                            if os.path.exists(temp_file.name):
                                os.unlink(temp_file.name)
                    elif sheet_name in ('cape', 'elytra'):
                        image = load_template_image(sheet_name)
                    else:
                        image = bpy.data.images.new('CPM_Template_list_icon', width=8, height=8, alpha=True)
                        image.pixels = [0.0] * (8 * 8 * 4)
                        image.pack()
                elif sheet_name in ('cape', 'elytra'):
                    image = load_template_image(sheet_name)
                else:
                    image = bpy.data.images.new('CPM_Template_list_icon', width=8, height=8, alpha=True)
                    image.pixels = [0.0] * (8 * 8 * 4)
                    image.pack()
                if image is not None and sheet_name in ('cape', 'elytra'):
                    texture_materials[sheet_name] = create_texture_material(image, 'CPM_' + sheet_name)

            for sheet_name in ('armor1', 'armor2'):
                image = load_template_image(sheet_name)
                if image is not None:
                    texture_materials[sheet_name] = create_texture_material(image, 'CPM_' + sheet_name)

        context.scene['cpm_texture_images'] = json.dumps(texture_images, separators=(',', ':'))


        # geometry
        with zip_file.open('config.json') as json_file:
            data = json.load(json_file)

        if not isinstance(data, dict) or not isinstance(data.get('elements'), list):
            print('Invalid CPM config: elements must be a list')
            return {"CANCELLED"}
        try:
            project_version = int(data.get('version', 1))
        except (TypeError, ValueError):
            print('Invalid CPM project version')
            return {"CANCELLED"}
        if project_version != 1:
            print('Unsupported CPM project version: {}'.format(project_version))
            return {"CANCELLED"}
        if not isinstance(data.get('skinSize'), dict) or 'x' not in data['skinSize'] or 'y' not in data['skinSize']:
            print('Invalid CPM config: skinSize must contain x and y')
            return {"CANCELLED"}
        try:
            grid_width = int(data['skinSize']['x'])
            grid_height = int(data['skinSize']['y'])
        except (TypeError, ValueError):
            print('Invalid CPM config: skinSize dimensions must be integers')
            return {"CANCELLED"}
        if grid_width <= 0 or grid_height <= 0:
            print('Invalid CPM config: skinSize dimensions must be positive')
            return {"CANCELLED"}
        for index, element in enumerate(data['elements']):
            if not isinstance(element, dict) or not isinstance(element.get('id'), str):
                print('Invalid CPM config: element {} has no valid id'.format(index))
                return {"CANCELLED"}

        context.scene['cpm_texture_settings'] = json.dumps(data.get('textures', {}), separators=(',', ':'))
        texture_settings_text = bpy.data.texts.get('CPM_Texture_Settings') or bpy.data.texts.new('CPM_Texture_Settings')
        texture_settings_text.clear()
        texture_settings_text.write(json.dumps(data.get('textures', {}), indent=2))
        context.scene['cpm_texture_settings_text'] = texture_settings_text.name
        objects = []
        used_store_ids = set(range(6))

        skin_size = [int(data['skinSize']['x']), int(data['skinSize']['y'])]
        texture_sizes = {'skin': skin_size}
        for sheet_name, default_size in (('cape', (64, 32)), ('elytra', (64, 32)), ('armor1', (64, 32)), ('armor2', (64, 32)), ('list_icon', (8, 8))):
            size_data = data.get(sheet_name + 'Size', {})
            if not isinstance(size_data, dict):
                size_data = {}
            texture_sizes[sheet_name] = [
                int(size_data.get('x', default_size[0])),
                int(size_data.get('y', default_size[1])),
            ]

        # Match CPM's default custom-grid inference: if no flag is present,
        # differing image and grid dimensions mean the project uses a custom grid.
        texture_settings = data.get('textures', {})
        if not isinstance(texture_settings, dict):
            texture_settings = {}
        image_map = {'skin': context.scene.get('cpmproject_skin_image', '')}
        try:
            image_map.update(json.loads(context.scene.get('cpm_texture_images', '{}')))
        except (TypeError, ValueError):
            pass
        for sheet_name, image_name in image_map.items():
            image = bpy.data.images.get(image_name) if image_name else None
            if image is None or sheet_name not in texture_sizes:
                continue
            sheet_settings = texture_settings.get(sheet_name, {})
            if not isinstance(sheet_settings, dict):
                sheet_settings = {}
            if 'customGridSize' not in sheet_settings:
                grid = texture_sizes[sheet_name]
                sheet_settings['customGridSize'] = (int(image.size[0]), int(image.size[1])) != tuple(grid)
            texture_settings[sheet_name] = sheet_settings
        for sheet_name in ('skin', 'cape', 'elytra', 'armor1', 'armor2', 'list_icon'):
            sheet_settings = texture_settings.get(sheet_name, {})
            if not isinstance(sheet_settings, dict):
                sheet_settings = {}
            animation_regions = sheet_settings.get('anim', [])
            if not isinstance(animation_regions, list):
                animation_regions = []
            context.scene['cpm_texture_animation_' + sheet_name] = json.dumps(animation_regions, separators=(',', ':'))
        for sheet_name, size in texture_sizes.items():
            if sheet_name not in ('skin', 'cape', 'elytra', 'armor1', 'armor2'):
                continue
            context.scene['cpm_texture_size_' + sheet_name + '_x'] = int(size[0])
            context.scene['cpm_texture_size_' + sheet_name + '_y'] = int(size[1])
            sheet_settings = texture_settings.get(sheet_name, {})
            if isinstance(sheet_settings, dict):
                context.scene['cpm_texture_custom_grid_' + sheet_name] = bool(sheet_settings.get('customGridSize', False))
        context.scene['cpm_texture_settings'] = json.dumps(texture_settings, separators=(',', ':'))
        texture_settings_text = bpy.data.texts.get('CPM_Texture_Settings') or bpy.data.texts.new('CPM_Texture_Settings')
        texture_settings_text.clear()
        texture_settings_text.write(json.dumps(texture_settings, indent=2))
        context.scene['cpm_texture_settings_text'] = texture_settings_text.name

        # CPM project-wide settings are editable on the Blender Scene custom properties.
        scene = context.scene
        scene['cpm_skin_type'] = str(data.get('skinType', 'default'))
        scene['cpm_scaling'] = float(data.get('scaling', 0.0) or 0.0)
        scene['cpm_remove_bed_offset'] = bool(data.get('removeBedOffset', False))
        scene['cpm_remove_armor_offset'] = bool(data.get('removeArmorOffset', not any(bool(root.get('dup', False)) for root in data.get('elements', []) if isinstance(root, dict))))
        scene['cpm_enable_invis_glow'] = bool(data.get('enableInvisGlow', False))
        scene['cpm_hide_head_if_skull'] = bool(data.get('hideHeadIfSkull', True))
        scene['cpm_model_id'] = str(data.get('modelId', ''))
        scaling_ex = data.get('scalingEx', {})
        if not isinstance(scaling_ex, dict):
            scaling_ex = {}
        scene['cpm_scaling_ex'] = json.dumps(scaling_ex, separators=(',', ':'))
        scaling_keys = (
            'eye_height', 'hitbox_width', 'hitbox_height', 'third_person', 'view_bobbing',
            'motion', 'step_height', 'flight_speed', 'fall_damage', 'reach', 'mining_speed',
            'attack_speed', 'attack_knockback', 'attack_dmg', 'defense', 'health',
            'mob_visibility', 'width', 'height', 'jump_height', 'projectile_dmg',
            'explosion_dmg', 'knockback_resist', 'safe_fall_distance',
        )
        for key in scaling_keys:
            scene['cpm_scaling_ex_' + key] = float(scaling_ex.get(key, 0.0) or 0.0)
        for vector_name in ('render_position', 'render_rotation', 'render_scale'):
            vector = scaling_ex.get(vector_name, {})
            if not isinstance(vector, dict):
                vector = {}
            for axis in ('x', 'y', 'z'):
                scene['cpm_scaling_ex_' + vector_name + '_' + axis] = float(vector.get(axis, 0.0) or 0.0)

        first_person_hand = data.get('firstPersonHand', {})
        if not isinstance(first_person_hand, dict):
            first_person_hand = {}
        scene['cpm_first_person_hand'] = json.dumps(first_person_hand, separators=(',', ':'))
        for hand in ('left', 'right'):
            hand_data = first_person_hand.get(hand, {})
            if not isinstance(hand_data, dict):
                hand_data = {}
            for vector_name in ('position', 'rotation', 'scale'):
                vector = hand_data.get(vector_name, {})
                if not isinstance(vector, dict):
                    vector = {}
                for axis in ('x', 'y', 'z'):
                    scene['cpm_first_person_hand_' + hand + '_' + vector_name + '_' + axis] = float(vector.get(axis, 0.0) or 0.0)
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
            if custom_default is not None and not element.get('customPart', False):
                custom_default = None
            if default is None and custom_default is None:
                continue

            if default is None:
                default = custom_default
            pose_defaults = cpm_root_pose_defaults.get(element_id, {'pos': [0.0, 0.0, 0.0], 'rotation': [0.0, 0.0, 0.0]})
            root_default_pos = [float(v) for v in pose_defaults['pos']]
            root_default_rotation = [float(v) for v in pose_defaults['rotation']]
            pos = vec3_add(default['pos'], [0, -24, 0])
            pos = vec3_add(pos, root_default_pos)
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
                float(root_rotation.get('x', 0.0)) + root_default_rotation[0],
                float(root_rotation.get('y', 0.0)) + root_default_rotation[1],
                float(root_rotation.get('z', 0.0)) + root_default_rotation[2],
            ]

            # Include duplicate vanilla parts and custom CPM root groups. A stable
            # source index distinguishes roots even when their CPM IDs are equal.
            object_name = element_id
            if bpy.data.objects.get(object_name) is not None:
                object_name = '{}_{}'.format(element_id, root_index)
            cube = add_cube(pos, offset, rotation, size, float(default.get('mcScale', 0.0)), object_name, False)
            cube['cpm_source_json'] = json.dumps(element, separators=(',', ':'))
            cube['cpm_root_index'] = root_index
            cube['cpm_root_base_location'] = list(cube.location)
            cube['cpm_root_id'] = element_id
            cube['cpm_root_default_pos'] = root_default_pos
            cube['cpm_root_default_rotation'] = root_default_rotation
            cube['cpm_root_custom_part'] = bool(element.get('customPart', False))
            cube['cpm_root_dup'] = bool(element.get('dup', False))
            default_root_ids = {'head': 0, 'body': 1, 'left_arm': 2, 'right_arm': 3, 'left_leg': 4, 'right_leg': 5}
            is_duplicate_root = bool(element.get('dup', False))
            is_custom_root = element_id not in alex_model
            root_store_id = int(element.get('storeID', 0) or 0)
            if is_custom_root or is_duplicate_root:
                if root_store_id <= 0 or root_store_id in used_store_ids:
                    root_store_id = stable_store_id('root:{}:{}'.format(root_index, element_id), used_store_ids)
            else:
                root_store_id = default_root_ids.get(element_id, root_store_id)
            used_store_ids.add(root_store_id)
            cube['cpm_root_store_id'] = root_store_id
            cube['cpm_root_show'] = bool(element.get('show', False))
            cube['cpm_root_show_in_editor'] = bool(element.get('showInEditor', True))
            cube.hide_render = not cube['cpm_root_show']
            cube.hide_set(not cube['cpm_root_show_in_editor'])
            cube['cpm_root_locked'] = bool(element.get('locked', False))
            if cube['cpm_root_locked']:
                cube.lock_location = (True, True, True)
                cube.lock_rotation = (True, True, True)
                cube.lock_scale = (True, True, True)
            cube['cpm_root_disable_vanilla_anim'] = bool(element.get('disableVanillaAnim', False))
            cube['cpm_root_name'] = str(element.get('name', ''))
            cube['cpm_root_name_color'] = int(element.get('nameColor', 0) or 0)

            sheet_name = 'skin'
            if element_id == 'cape':
                sheet_name = 'cape'
            elif element_id.startswith('elytra_'):
                sheet_name = 'elytra'
            elif element_id in ('armor_helmet', 'armor_body', 'armor_left_arm', 'armor_right_arm', 'armor_left_foot', 'armor_right_foot'):
                sheet_name = 'armor1'
            elif element_id in ('armor_leggings_body', 'armor_left_leg', 'armor_right_leg'):
                sheet_name = 'armor2'
            uv = default.get('uv')
            if uv is None and custom_default is not None:
                uv = custom_default['uv']
            if uv is not None and import_uvs:
                process_uv(cube, uv, size, texture_sizes.get(sheet_name, skin_size), bool(default.get('mirror', False)))

            root_material = texture_materials.get(sheet_name) if sheet_name in ('cape', 'elytra', 'armor1', 'armor2') else material
            if root_material is not None:
                cube.data.materials.append(root_material)

            if 'children' in element:
                child_objects = process_children(element['children'], cube, pos, [0, 0, 0], root_material, texture_sizes.get(sheet_name, skin_size), import_uvs, used_store_ids, element_id)
                objects.extend(child_objects)

        try:
            animation_bridge.apply_animation_encoding(editable_json_files, context.scene)
        except Exception as exc:
            print('CPM animation encoding import skipped: {}'.format(exc))

        # Mark template display elements using their stable CPM store IDs.
        try:
            animation_bridge.apply_template_metadata(editable_json_files)
        except Exception as exc:
            print('CPM template metadata import skipped: {}'.format(exc))

        # Convert CPM animation files into native, muted Blender Actions. The
        # editable JSON documents remain the exact source for CPM export.
        try:
            animation_bridge.build_animation_actions(context.scene, editable_json_files)
        except Exception as exc:
            print('CPM animation preview could not be generated: {}'.format(exc))
        try:
            animation_bridge.apply_copy_transform_drivers()
        except Exception as exc:
            print('CPM copy-transform preview could not be generated: {}'.format(exc))

    return {"FINISHED"}

def parent_without_movement(child_obj, parent_obj):
    child_obj.parent = parent_obj

def process_children(children, parent, core_pos, rot, material, skin_size, import_uvs=True, used_store_ids=None, path_prefix='root'):
    objects = []
    if used_store_ids is None:
        used_store_ids = set(range(6))
    for child_index, child in enumerate(children):
        child_path = '{}:{}/{}'.format(path_prefix, child_index, child.get('name', 'element'))
        store_id = int(child.get('storeID', 0) or 0)
        if store_id <= 0 or store_id in used_store_ids:
            store_id = stable_store_id(child_path, used_store_ids)
        used_store_ids.add(store_id)

        pos_data = child.get('pos', {})
        offset_data = child.get('offset', {})
        rotation_data = child.get('rotation', {})
        size_data = child.get('size', {})
        pos = [float(pos_data.get(k, 0.0)) for k in ('x', 'y', 'z')]
        offset = [float(offset_data.get(k, 0.0)) for k in ('x', 'y', 'z')]
        rot_euler = tuple(float(rotation_data.get(k, 0.0)) for k in ('x', 'y', 'z'))
        size = [float(size_data.get(k, 1.0)) for k in ('x', 'y', 'z')]
        uv = [int(child.get('u', 0)), int(child.get('v', 0))]
        mirror = bool(child.get('mirror', False))
        mcScale = float(child.get('mcScale', 0.0))

        if child.get('itemRenderer'):
            bpy.ops.object.empty_add(type='PLAIN_AXES', location=vec3_zy(pos))
            cube = bpy.context.active_object
            cube.name = child.get('name', 'CPM Item Renderer')
            cube.rotation_mode = 'XYZ'
            cube.rotation_euler = Euler(tuple(math.radians(v) for v in vec3_zy(rot_euler)), 'XYZ')
            cube.empty_display_size = 0.25
        else:
            cube = add_cube(pos, offset, rot_euler, size, mcScale, child.get('name', 'CPM Element'))
        cube['cpm_source_json'] = json.dumps(child, separators=(',', ':'))
        cube['cpm_source_size'] = [float(v) for v in size]
        cube['cpm_offset'] = [float(v) for v in offset]
        # Expose CPM element settings as editable Blender custom properties.
        cube['cpm_show_in_editor'] = bool(child.get('show', False))
        cube.hide_set(not cube['cpm_show_in_editor'])
        cube['cpm_store_id'] = store_id
        cube['cpm_texture'] = bool(child.get('texture', False))
        cube['cpm_texture_size'] = int(child.get('textureSize', 0))
        cube['cpm_mirror'] = bool(child.get('mirror', False))
        cube['cpm_mc_scale'] = float(child.get('mcScale', 0.0))
        cube['cpm_rscale'] = [float(child.get('rscale', {}).get(k, 1.0)) for k in ('x', 'y', 'z')]
        cube['cpm_mesh_scale'] = [float(child.get('scale', {}).get(k, 1.0)) for k in ('x', 'y', 'z')]
        for axis, value in zip(('x', 'y', 'z'), cube['cpm_rscale']):
            cube['cpm_rscale_' + axis] = value
        for axis, value in zip(('x', 'y', 'z'), cube['cpm_mesh_scale']):
            cube['cpm_mesh_scale_' + axis] = value
        cube['cpm_color'] = str(child.get('color', '0'))
        try:
            color_rgb = int(str(child.get('color', '0')).replace('#', ''), 16)
        except (TypeError, ValueError):
            color_rgb = 0xffffff
        cube['cpm_color_r'] = float((color_rgb >> 16) & 255)
        cube['cpm_color_g'] = float((color_rgb >> 8) & 255)
        cube['cpm_color_b'] = float(color_rgb & 255)
        cube['cpm_anim_color_r'] = cube['cpm_color_r']
        cube['cpm_anim_color_g'] = cube['cpm_color_g']
        cube['cpm_anim_color_b'] = cube['cpm_color_b']
        cube['cpm_glow'] = bool(child.get('glow', False))
        cube['cpm_recolor'] = bool(child.get('recolor', False))
        cube['cpm_hidden'] = bool(child.get('hidden', False))
        cube.hide_render = cube['cpm_hidden']
        cube['cpm_single_tex'] = bool(child.get('singleTex', False))
        cube['cpm_extrude'] = bool(child.get('extrude', False))
        cube['cpm_locked'] = bool(child.get('locked', False))
        if cube['cpm_locked']:
            cube.lock_location = (True, True, True)
            cube.lock_rotation = (True, True, True)
            cube.lock_scale = (True, True, True)
        cube['cpm_name_color'] = int(child.get('nameColor', 0) or 0)
        cube['cpm_face_uv'] = json.dumps(child.get('faceUV')) if 'faceUV' in child else ''
        cube['cpm_item_renderer'] = str(child.get('itemRenderer', ''))
        cube['cpm_copy_transform'] = json.dumps(child.get('copyTransform')) if 'copyTransform' in child else ''
        mesh_scale = child.get('scale', {})
        render_scale = child.get('rscale', {})
        cube.scale = [
            float(mesh_scale.get('x', 1.0)) * float(render_scale.get('x', 1.0)),
            float(mesh_scale.get('z', 1.0)) * float(render_scale.get('z', 1.0)),
            float(mesh_scale.get('y', 1.0)) * float(render_scale.get('y', 1.0)),
        ]

        if cube.type == 'MESH' and import_uvs:
            if child.get('extrude', False) or child.get('singleTex', False):
                process_effect_uv(cube, uv, size, int(child.get('textureSize', 0)), skin_size,
                                  bool(child.get('singleTex', False)), bool(child.get('extrude', False)), mcScale, mirror)
            else:
                process_uv(cube, uv, size, skin_size, mirror)
                if 'faceUV' in child:
                    process_faceuv(cube, child['faceUV'], skin_size)
        if cube.type == 'MESH':
            cube['cpm_face_visibility_snapshot'] = [not face.hide for face in cube.data.polygons]
            if cube.data.uv_layers.active is not None:
                cube['cpm_uv_snapshot'] = [float(component) for loop in cube.data.uv_layers.active.data for component in loop.uv]

        if cube.type == 'MESH' and material is not None:
            child_material = material
            color_value = str(child.get('color', '0'))
            try:
                rgb = int(color_value.replace('#', ''), 16)
                tint = (((rgb >> 16) & 255) / 255.0, ((rgb >> 8) & 255) / 255.0, (rgb & 255) / 255.0, 1.0)
            except (TypeError, ValueError):
                tint = (1.0, 1.0, 1.0, 1.0)
            if (not child.get('texture', False) or child.get('recolor', False) or child.get('glow', False)):
                child_material = material.copy()
                child_material.name = 'CPM_' + cube.name
                nodes = child_material.node_tree.nodes
                links = child_material.node_tree.links
                image_node = next((n for n in nodes if n.type == 'TEX_IMAGE'), None)
                shader = next((n for n in nodes if n.type == 'BSDF_PRINCIPLED'), None)
                color_output = image_node.outputs['Color'] if image_node is not None else None
                if shader is not None:
                    base_input = shader.inputs.get('Base Color')
                    alpha_input = shader.inputs.get('Alpha')
                    if not child.get('texture', False):
                        if base_input:
                            base_input.default_value = tint
                            drive_material_color_socket(child_material, shader, shader.inputs.find('Base Color'), cube)
                        if alpha_input:
                            alpha_input.default_value = 1.0
                        if image_node is not None:
                            for link in list(links):
                                if link.from_node == image_node:
                                    links.remove(link)
                    elif child.get('recolor', False) and image_node is not None and base_input is not None:
                        mix = nodes.new(type='ShaderNodeMixRGB')
                        mix.blend_type = 'MULTIPLY'
                        mix.inputs['Fac'].default_value = 1.0
                        mix.inputs[2].default_value = tint
                        drive_material_color_socket(child_material, mix, 2, cube)
                        links.new(image_node.outputs['Color'], mix.inputs[1])
                        links.new(mix.outputs['Color'], base_input)
                        color_output = mix.outputs['Color']
                    if child.get('glow', False):
                        emission_input = shader.inputs.get('Emission Color') or shader.inputs.get('Emission')
                        emission_strength = shader.inputs.get('Emission Strength')
                        if emission_input is not None:
                            if image_node is not None and child.get('texture', False):
                                links.new(color_output, emission_input)
                            else:
                                emission_input.default_value = tint
                                drive_material_color_socket(child_material, shader, shader.inputs.find(emission_input.name), cube)
                        if emission_strength is not None:
                            emission_strength.default_value = 1.0
            cube.data.materials.append(child_material)

        parent_without_movement(cube, parent)

        if 'children' in child:
            child_objects = process_children(child['children'], cube, pos, vec3_add(rot, rot_euler), material, skin_size, import_uvs, used_store_ids, child_path)

            objects.extend(child_objects)

        objects.append(cube)

    return objects
