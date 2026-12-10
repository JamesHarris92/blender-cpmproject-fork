import json
import math
import os
import hashlib

import bpy
from mathutils import Vector


ROOT_STORE_IDS = {
    'head': 0,
    'body': 1,
    'left_arm': 2,
    'right_arm': 3,
    'left_leg': 4,
    'right_leg': 5,
}


def _vec3(data, default=(0.0, 0.0, 0.0)):
    if not isinstance(data, dict):
        return list(default)
    return [float(data.get(k, default[i])) for i, k in enumerate(('x', 'y', 'z'))]


def _cpm_to_blender(values):
    return Vector((values[0], values[2], -values[1]))


def _hex_color(value):
    try:
        rgb = int(str(value).replace('#', ''), 16)
        return ((rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255)
    except (TypeError, ValueError):
        return (255, 255, 255)


def _object_store_map():
    candidates = {}
    ambiguous = set()
    for obj in bpy.data.objects:
        if 'cpm_root_index' in obj:
            root_id = str(obj.get('cpm_root_id', '')).lower()
            store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
        elif 'cpm_store_id' in obj:
            store_id = int(obj.get('cpm_store_id', -1))
        else:
            continue
        if store_id < 0:
            continue
        if store_id in candidates:
            ambiguous.add(store_id)
        else:
            candidates[store_id] = obj
    for store_id in ambiguous:
        candidates.pop(store_id, None)
    return candidates


def _set_interpolation(action, slot, interpolator, loop):
    try:
        strip = action.layers[0].strips[0]
        channelbag = strip.channelbag(slot)
        if channelbag is None:
            return
        if interpolator in ('NO_INTERPOLATE', 'no_interpolate'):
            mode = 'CONSTANT'
        elif str(interpolator).upper().startswith('LINEAR'):
            mode = 'LINEAR'
        else:
            mode = 'BEZIER'
        for curve in channelbag.fcurves:
            for point in curve.keyframe_points:
                point.interpolation = mode
            if loop:
                try:
                    curve.modifiers.new(type='CYCLES')
                except (RuntimeError, TypeError):
                    pass
            curve.update()
    except (AttributeError, IndexError, TypeError):
        pass


def build_animation_actions(scene, editable_json_files):
    """Build muted, editable Blender Actions from CPM V1 animation documents.

    The original CPM JSON Text datablocks remain the lossless export source. Actions
    provide native transform/visibility/color keyframes for Blender editing/preview.
    """
    if not isinstance(editable_json_files, dict):
        return
    objects_by_store = _object_store_map()
    if not objects_by_store:
        return

    fps = float(scene.render.fps) / max(float(scene.render.fps_base), 0.0001)
    for source_path, text_name in editable_json_files.items():
        if not source_path.startswith('animations/') or not source_path.endswith('.json'):
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        try:
            data = json.loads(text_block.as_string())
        except (TypeError, ValueError):
            continue
        if not isinstance(data, dict) or not isinstance(data.get('frames'), list):
            continue
        frames = data.get('frames', [])
        if not frames:
            continue

        # Collect only referenced, unambiguous CPM elements.
        frame_components = []
        referenced = set()
        for frame in frames:
            components = frame.get('components', []) if isinstance(frame, dict) else []
            current = {}
            for component in components:
                if not isinstance(component, dict):
                    continue
                try:
                    store_id = int(component.get('storeID', -1))
                except (TypeError, ValueError):
                    continue
                obj = objects_by_store.get(store_id)
                if obj is None:
                    continue
                current[obj.name] = component
                referenced.add(obj.name)
            frame_components.append(current)
        if not referenced:
            continue

        filename = os.path.basename(source_path)
        file_prefix = filename.split('_', 1)[0]
        if file_prefix not in ('v', 'c', 'g'):
            continue
        encoded_name = str(data.get('name', 'Unnamed'))
        animation_type = 'POSE' if file_prefix == 'v' else 'CUSTOM_POSE' if file_prefix == 'c' else 'GESTURE'
        display_name = encoded_name
        if file_prefix == 'g':
            for name_prefix, type_name in (
                (chr(36) + 'layer' + chr(36), 'LAYER'),
                (chr(36) + 'value' + chr(36), 'VALUE_LAYER'),
                (chr(36) + 'pre' + chr(36), 'SETUP'),
                (chr(36) + 'post' + chr(36), 'FINISH'),
            ):
                if encoded_name.startswith(name_prefix):
                    animation_type = type_name
                    display_name = encoded_name[len(name_prefix):]
                    break
        action_name = 'CPM - ' + display_name
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_type'] = animation_type
        action['cpm_encoded_name'] = encoded_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', False))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        display_name = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        animation_type = str(action.get('cpm_type', 'GESTURE'))
        type_prefixes = {
            'LAYER': chr(36) + 'layer' + chr(36),
            'VALUE_LAYER': chr(36) + 'value' + chr(36),
            'SETUP': chr(36) + 'pre' + chr(36),
            'FINISH': chr(36) + 'post' + chr(36),
        }
        data['name'] = type_prefixes.get(animation_type, '') + display_name
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_anim_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_anim_color_' + channel + '"]'
                driver.expression = 'src'
, 'LAYER'), ('$value
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'VALUE_LAYER'), ('$pre
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'SETUP'), ('$post
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'FINISH')):
                if encoded_name.startswith(name_prefix):
                    animation_type = type_name
                    display_name = encoded_name[len(name_prefix):]
                    break
        action_name = 'CPM - ' + display_name
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'VALUE_LAYER': '$value
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'LAYER'), ('$value
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'VALUE_LAYER'), ('$pre
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'SETUP'), ('$post
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'FINISH')):
                if encoded_name.startswith(name_prefix):
                    animation_type = type_name
                    display_name = encoded_name[len(name_prefix):]
                    break
        action_name = 'CPM - ' + display_name
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'SETUP': '$pre
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'LAYER'), ('$value
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'VALUE_LAYER'), ('$pre
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'SETUP'), ('$post
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'FINISH')):
                if encoded_name.startswith(name_prefix):
                    animation_type = type_name
                    display_name = encoded_name[len(name_prefix):]
                    break
        action_name = 'CPM - ' + display_name
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'FINISH': '$post
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'LAYER'), ('$value
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'VALUE_LAYER'), ('$pre
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'SETUP'), ('$post
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'FINISH')):
                if encoded_name.startswith(name_prefix):
                    animation_type = type_name
                    display_name = encoded_name[len(name_prefix):]
                    break
        action_name = 'CPM - ' + display_name
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
}
        data['name'] = type_prefixes.get(animation_type, '') + display_name
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'LAYER'), ('$value
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'VALUE_LAYER'), ('$pre
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'SETUP'), ('$post
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'
, 'FINISH')):
                if encoded_name.startswith(name_prefix):
                    animation_type = type_name
                    display_name = encoded_name[len(name_prefix):]
                    break
        action_name = 'CPM - ' + display_name
        if bpy.data.actions.get(action_name) is not None:
            action_name += ' [' + filename[:24] + ']'
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        action['cpm_source_path'] = source_path
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        action['cpm_display_name'] = display_name
        action['cpm_additive'] = bool(data.get('additive', False))
        action['cpm_duration_ms'] = int(data.get('duration', 1000) or 1000)
        action['cpm_loop'] = bool(data.get('loop', False))
        action['cpm_interpolator'] = str(data.get('interpolator', 'poly_loop'))
        action['cpm_priority'] = int(data.get('priority', 0) or 0)
        action['cpm_order'] = int(data.get('order', 0) or 0)
        action['cpm_group'] = str(data.get('group', '') or '')
        action['cpm_is_property'] = bool(data.get('isProperty', False))
        action['cpm_command'] = bool(data.get('command', False))
        action['cpm_layer_controlled'] = bool(data.get('layerControlled', True))
        action['cpm_layer_default'] = float(data.get('layerDefault', 0.0) or 0.0)
        action['cpm_max_value'] = int(data.get('maxValue', 100) or 100)
        action['cpm_interpolate_value'] = bool(data.get('interpolateVal', True))
        action['cpm_must_finish'] = bool(data.get('mustFinish', False))
        action['cpm_hidden'] = bool(data.get('hidden', False))
        duration_ms = max(int(data.get('duration', 1000) or 1000), 1)
        frame_numbers = [1.0 + i * duration_ms * fps / 1000.0 / max(len(frames), 1) for i in range(len(frames))]
        action['cpm_frame_numbers'] = json.dumps(frame_numbers, separators=(',', ':'))
        slot_store_ids = {}
        object_bases = {}

        layer = action.layers.new('CPM Animation')
        strip = layer.strips.new(type='KEYFRAME')
        frame_step = duration_ms * fps / 1000.0 / max(len(frames), 1)
        additive = bool(data.get('additive', False))
        filename_token = filename[:32]

        for object_name in sorted(referenced):
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                continue
            component_samples = [components.get(object_name) for components in frame_components]
            if not any(sample is not None for sample in component_samples):
                continue

            slot = action.slots.new(id_type='OBJECT', name=obj.name)
            strip.channelbag(slot, ensure=True)
            if 'cpm_root_index' in obj:
                root_id = str(obj.get('cpm_root_id', '')).lower()
                store_id = int(obj.get('cpm_root_store_id', ROOT_STORE_IDS.get(root_id, -1)))
            else:
                store_id = int(obj.get('cpm_store_id', -1))
            slot_store_ids[slot.identifier] = store_id
            object_bases[str(store_id)] = {
                'location': list(obj.location),
                'rotation': list(obj.rotation_euler),
                'scale': list(obj.scale),
                'mesh_scale': [float(obj.get('cpm_mesh_scale_x', 1.0)), float(obj.get('cpm_mesh_scale_y', 1.0)), float(obj.get('cpm_mesh_scale_z', 1.0))],
                'root': 'cpm_root_index' in obj,
                'default_pos': list(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0])),
                'default_rotation': list(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0])),
            }
            action['cpm_slot_store_ids'] = json.dumps(slot_store_ids, separators=(',', ':'))
            action['cpm_object_bases'] = json.dumps(object_bases, separators=(',', ':'))
            animation_data = obj.animation_data_create()
            previous_action = animation_data.action
            previous_slot = getattr(animation_data, 'action_slot', None)
            base_location = obj.location.copy()
            base_rotation = obj.rotation_euler.copy()
            base_scale = obj.scale.copy()
            mesh_scale_cpm = Vector((float(obj.get('cpm_mesh_scale_x', 1.0)),
                                     float(obj.get('cpm_mesh_scale_y', 1.0)),
                                     float(obj.get('cpm_mesh_scale_z', 1.0))))
            mesh_scale_blender = Vector((mesh_scale_cpm.x, mesh_scale_cpm.z, mesh_scale_cpm.y))
            base_hide_viewport = obj.hide_viewport
            base_hide_render = obj.hide_render
            base_colors = {key: obj.get(key) for key in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')}
            is_root = 'cpm_root_index' in obj

            animation_data.action = action
            animation_data.action_slot = slot
            obj.rotation_mode = 'XYZ'

            for frame_index, component in enumerate(component_samples):
                if component is None:
                    continue
                frame_number = 1.0 + frame_index * frame_step
                position = _cpm_to_blender(_vec3(component.get('pos')))
                rotation = _cpm_to_blender(_vec3(component.get('rotation')))
                if is_root and not additive:
                    position += _cpm_to_blender((0.0, -24.0, 0.0))
                    position += _cpm_to_blender(obj.get('cpm_root_default_pos', [0.0, 0.0, 0.0]))
                    rotation += _cpm_to_blender(obj.get('cpm_root_default_rotation', [0.0, 0.0, 0.0]))
                if additive:
                    position += base_location
                    rotation = base_rotation + Vector(tuple(math.radians(v) for v in rotation))
                else:
                    rotation = Vector(tuple(math.radians(v) for v in rotation))
                scale_data = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_factor = Vector((scale_data[0], scale_data[2], scale_data[1]))
                target_scale = Vector((mesh_scale_blender.x * scale_factor.x,
                                       mesh_scale_blender.y * scale_factor.y,
                                       mesh_scale_blender.z * scale_factor.z))
                visible = bool(component.get('show', True))
                color = _hex_color(component.get('color', 'ffffff'))

                obj.location = position
                obj.rotation_euler = rotation
                obj.scale = target_scale
                obj.hide_viewport = not visible
                obj.hide_render = not visible
                obj['cpm_anim_color_r'] = float(color[0])
                obj['cpm_anim_color_g'] = float(color[1])
                obj['cpm_anim_color_b'] = float(color[2])

                for path in ('location', 'rotation_euler', 'scale', 'hide_viewport', 'hide_render'):
                    obj.keyframe_insert(data_path=path, frame=frame_number, group='CPM Animation')
                for axis, value in zip(('x', 'y', 'z'), scale_data):
                    obj['cpm_rscale_' + axis] = float(value)
                    obj.keyframe_insert(data_path='["cpm_rscale_' + axis + '"]', frame=frame_number, group='CPM Animation')
                for prop in ('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b'):
                    obj.keyframe_insert(data_path='["' + prop + '"]', frame=frame_number, group='CPM Animation')

            _set_interpolation(action, slot, data.get('interpolator', 'poly_loop'), bool(data.get('loop', False)))

            # Restore the static scene state after writing keyframes.
            obj.location = base_location
            obj.rotation_euler = base_rotation
            obj.scale = base_scale
            obj.hide_viewport = base_hide_viewport
            obj.hide_render = base_hide_render
            for key, value in base_colors.items():
                if value is None:
                    try:
                        del obj[key]
                    except KeyError:
                        pass
                else:
                    obj[key] = value

            # Keep the original scene action intact; put this CPM animation on a
            # muted NLA track so it can be enabled deliberately in the NLA editor.
            animation_data.action = previous_action
            if previous_action is not None:
                try:
                    animation_data.action_slot = previous_slot
                except (AttributeError, TypeError):
                    pass
            else:
                try:
                    animation_data.action_slot = None
                except (AttributeError, TypeError):
                    pass
            try:
                track_name = 'CPM ' + filename_token
                old_track = animation_data.nla_tracks.get(track_name)
                if old_track is not None:
                    animation_data.nla_tracks.remove(old_track)
                track = animation_data.nla_tracks.new()
                track.name = track_name
                track.mute = True
                nla_strip = track.strips.new(action.name, 1.0, action)
                nla_strip.action_slot = slot
            except (AttributeError, RuntimeError, TypeError):
                # The Action remains in bpy.data.actions even if NLA is unavailable.
                pass



def export_animation_documents(editable_json_files):
    """Write edited Blender Action channels back into their CPM V1 frame JSON."""
    if not isinstance(editable_json_files, dict):
        return 0
    updated = 0
    for action in bpy.data.actions:
        source_path = action.get('cpm_source_path', '')
        text_name = editable_json_files.get(source_path)
        if not source_path or not text_name:
            continue
        text_block = bpy.data.texts.get(text_name)
        if text_block is None:
            continue
        original_text = text_block.as_string()
        current_hash = hashlib.sha256(original_text.encode('utf-8')).hexdigest()
        # A direct JSON edit takes precedence over the generated Action preview.
        if current_hash != action.get('cpm_source_sha256', ''):
            continue
        try:
            data = json.loads(original_text)
            frame_numbers = json.loads(action.get('cpm_frame_numbers', '[]'))
            slot_store_ids = json.loads(action.get('cpm_slot_store_ids', '{}'))
            object_bases = json.loads(action.get('cpm_object_bases', '{}'))
        except (TypeError, ValueError):
            continue
        frames = data.get('frames', []) if isinstance(data, dict) else []
        if not isinstance(frames, list) or not frames:
            continue
        additive = bool(action.get('cpm_additive', False))
        data['name'] = str(action.get('cpm_display_name', data.get('name', 'Unnamed')))
        data['additive'] = additive
        data['duration'] = int(action.get('cpm_duration_ms', data.get('duration', 1000)))
        data['loop'] = bool(action.get('cpm_loop', data.get('loop', False)))
        data['interpolator'] = str(action.get('cpm_interpolator', data.get('interpolator', 'poly_loop'))).lower()
        data['priority'] = int(action.get('cpm_priority', data.get('priority', 0)))
        data['order'] = int(action.get('cpm_order', data.get('order', 0)))
        data['group'] = str(action.get('cpm_group', data.get('group', '')))
        data['isProperty'] = bool(action.get('cpm_is_property', data.get('isProperty', False)))
        data['command'] = bool(action.get('cpm_command', data.get('command', False)))
        data['layerControlled'] = bool(action.get('cpm_layer_controlled', data.get('layerControlled', True)))
        data['layerDefault'] = float(action.get('cpm_layer_default', data.get('layerDefault', 0.0)))
        data['maxValue'] = int(action.get('cpm_max_value', data.get('maxValue', 100)))
        data['interpolateVal'] = bool(action.get('cpm_interpolate_value', data.get('interpolateVal', True)))
        data['mustFinish'] = bool(action.get('cpm_must_finish', data.get('mustFinish', False)))
        data['hidden'] = bool(action.get('cpm_hidden', data.get('hidden', False)))
        try:
            strip = action.layers[0].strips[0]
        except (AttributeError, IndexError):
            continue

        for slot in action.slots:
            store_id = slot_store_ids.get(slot.identifier)
            if store_id is None:
                continue
            try:
                store_id = int(store_id)
            except (TypeError, ValueError):
                continue
            base = object_bases.get(str(store_id), {})
            base_location = Vector(base.get('location', (0.0, 0.0, 0.0)))
            base_rotation = Vector(base.get('rotation', (0.0, 0.0, 0.0)))
            base_scale = Vector(base.get('scale', (1.0, 1.0, 1.0)))
            is_root = bool(base.get('root', False))
            default_pos = Vector(base.get('default_pos', (0.0, 0.0, 0.0)))
            default_rotation = Vector(base.get('default_rotation', (0.0, 0.0, 0.0)))
            channelbag = strip.channelbag(slot)
            if channelbag is None:
                continue
            curves = {(curve.data_path, curve.array_index): curve for curve in channelbag.fcurves}

            def sample(path, index, frame_number, fallback):
                curve = curves.get((path, index))
                return float(curve.evaluate(frame_number)) if curve is not None else fallback

            for frame_index, frame in enumerate(frames):
                if frame_index >= len(frame_numbers) or not isinstance(frame, dict):
                    continue
                frame_number = float(frame_numbers[frame_index])
                components = frame.get('components', [])
                if not isinstance(components, list):
                    continue
                component = next((c for c in components
                                  if isinstance(c, dict) and int(c.get('storeID', -1)) == store_id), None)
                if component is None:
                    continue

                old_pos = _vec3(component.get('pos'))
                loc = Vector((
                    sample('location', 0, frame_number, 0.0),
                    sample('location', 1, frame_number, 0.0),
                    sample('location', 2, frame_number, 0.0),
                ))
                if additive:
                    pos = loc - base_location
                    pos = (pos.x, pos.y, pos.z)
                    pos_cpm = (pos[0], pos[2], -pos[1])
                else:
                    pos_cpm = (loc.x, loc.z, -loc.y)
                    if is_root:
                        pos_cpm = (pos_cpm[0], pos_cpm[1] + 24.0, pos_cpm[2])
                        pos_cpm = (pos_cpm[0] - default_pos.x, pos_cpm[1] - default_pos.y, pos_cpm[2] - default_pos.z)
                component['pos'] = {'x': pos_cpm[0], 'y': pos_cpm[1], 'z': pos_cpm[2]}

                old_rot = _vec3(component.get('rotation'))
                rot = Vector((
                    sample('rotation_euler', 0, frame_number, 0.0),
                    sample('rotation_euler', 1, frame_number, 0.0),
                    sample('rotation_euler', 2, frame_number, 0.0),
                ))
                if additive:
                    rot -= base_rotation
                rot_degrees = tuple(math.degrees(v) for v in rot)
                rotation_cpm = [rot_degrees[0], -rot_degrees[2], rot_degrees[1]]
                if is_root and not additive:
                    rotation_cpm = [rotation_cpm[i] - float(default_rotation[i]) for i in range(3)]
                component['rotation'] = {
                    'x': rotation_cpm[0],
                    'y': rotation_cpm[1],
                    'z': rotation_cpm[2],
                }

                old_scale = _vec3(component.get('scale'), (1.0, 1.0, 1.0))
                scale_values_blender = []
                mesh_scale_cpm = base.get('mesh_scale', (1.0, 1.0, 1.0))
                mesh_scale_blender = (mesh_scale_cpm[0], mesh_scale_cpm[2], mesh_scale_cpm[1])
                for axis in range(3):
                    value = sample('scale', axis, frame_number, base_scale[axis])
                    scale_values_blender.append(value / mesh_scale_blender[axis] if abs(mesh_scale_blender[axis]) > 0.000001 else old_scale[axis])
                scale_values = [scale_values_blender[0], scale_values_blender[2], scale_values_blender[1]]
                component['scale'] = {'x': scale_values[0], 'y': scale_values[1], 'z': scale_values[2]}

                old_visible = bool(component.get('show', True))
                hidden = sample('hide_viewport', 0, frame_number, 0.0 if old_visible else 1.0)
                component['show'] = not bool(round(hidden))

                color_values = []
                for axis, prop in enumerate(('cpm_anim_color_r', 'cpm_anim_color_g', 'cpm_anim_color_b')):
                    path = '["' + prop + '"]'
                    color_values.append(int(round(sample(path, 0, frame_number, _hex_color(component.get('color', 'ffffff'))[axis]))))
                rgb = ((color_values[0] & 255) << 16) | ((color_values[1] & 255) << 8) | (color_values[2] & 255)
                component['color'] = format(rgb, 'x')

        text_block.clear()
        text_block.write(json.dumps(data, separators=(',', ':')))
        action['cpm_source_sha256'] = hashlib.sha256(text_block.as_string().encode('utf-8')).hexdigest()
        updated += 1
    return updated



def apply_copy_transform_drivers():
    """Map CPM Copy Transform effects to Blender drivers on local transforms."""
    objects_by_store = _object_store_map()
    axis_map = {
        'x': (0, 1.0, 'X'),
        'y': (2, -1.0, 'Z'),
        'z': (1, 1.0, 'Y'),
    }

    def add_transform_driver(target, source, data_path, target_axis, source_channel, sign, multiply, additive):
        try:
            target.driver_remove(data_path, target_axis)
        except (TypeError, RuntimeError):
            pass
        curve = target.driver_add(data_path, target_axis)
        driver = curve.driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'src'
        variable.type = 'TRANSFORMS'
        variable_target = variable.targets[0]
        variable_target.id = source
        variable_target.transform_space = 'LOCAL_SPACE'
        variable_target.transform_type = source_channel
        base_value = float(target.location[target_axis] if data_path == 'location'
                           else target.rotation_euler[target_axis] if data_path == 'rotation_euler'
                           else target.scale[target_axis])
        expression = 'src*{:.9g}*{:.1f}'.format(multiply, sign)
        if additive:
            expression = '{:.9g}+'.format(base_value) + expression
        driver.expression = expression

    for target in bpy.data.objects:
        raw = target.get('cpm_copy_transform', '')
        if not raw:
            continue
        try:
            settings = json.loads(raw)
            store_id = int(settings.get('storeID', -1))
        except (TypeError, ValueError):
            continue
        source = objects_by_store.get(store_id)
        if source is None or source == target:
            target['cpm_copy_transform_source_missing'] = True
            continue
        target['cpm_copy_transform_source_missing'] = False
        multiply = float(settings.get('multiply', 1.0) or 1.0)
        additive = bool(settings.get('additive', False))

        for cpm_axis, (target_axis, sign, blender_axis) in axis_map.items():
            if settings.get('p' + cpm_axis, False):
                add_transform_driver(target, source, 'location', target_axis,
                                     'LOC_' + blender_axis, sign, multiply, additive)
            if settings.get('r' + cpm_axis, False):
                add_transform_driver(target, source, 'rotation_euler', target_axis,
                                     'ROT_' + blender_axis, sign, multiply, additive)
            if settings.get('s' + cpm_axis, False):
                scale_prop = 'cpm_rscale_' + cpm_axis
                mesh_scale = float(target.get('cpm_mesh_scale_' + cpm_axis, 1.0))
                base_rscale = float(target.get(scale_prop, 1.0))
                try:
                    target.driver_remove('["' + scale_prop + '"]')
                except (TypeError, RuntimeError):
                    pass
                prop_curve = target.driver_add('["' + scale_prop + '"]')
                prop_driver = prop_curve.driver
                prop_driver.type = 'SCRIPTED'
                prop_var = prop_driver.variables.new()
                prop_var.name = 'src'
                prop_var.type = 'SINGLE_PROP'
                prop_var.targets[0].id = source
                prop_var.targets[0].data_path = '["' + scale_prop + '"]'
                prop_driver.expression = ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g}'.format(multiply)

                try:
                    target.driver_remove('scale', target_axis)
                except (TypeError, RuntimeError):
                    pass
                scale_curve = target.driver_add('scale', target_axis)
                scale_driver = scale_curve.driver
                scale_driver.type = 'SCRIPTED'
                scale_var = scale_driver.variables.new()
                scale_var.name = 'src'
                scale_var.type = 'SINGLE_PROP'
                scale_var.targets[0].id = source
                scale_var.targets[0].data_path = '["' + scale_prop + '"]'
                scale_driver.expression = '{:.9g}*('.format(mesh_scale) + ('{:.9g}+'.format(base_rscale) if additive else '') + 'src*{:.9g})'.format(multiply)

        if settings.get('cv', False):
            for path in ('hide_viewport', 'hide_render'):
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = '["cpm_hidden"]'
                driver.expression = 'src'

        if settings.get('color', False) or settings.get('r', False):
            for channel in ('r', 'g', 'b'):
                path = '["cpm_color_' + channel + '"]'
                try:
                    target.driver_remove(path)
                except (TypeError, RuntimeError):
                    pass
                curve = target.driver_add(path)
                driver = curve.driver
                driver.type = 'SCRIPTED'
                variable = driver.variables.new()
                variable.name = 'src'
                variable.type = 'SINGLE_PROP'
                variable.targets[0].id = source
                variable.targets[0].data_path = path
                driver.expression = 'src'



def apply_template_metadata(editable_json_files):
    text_name = editable_json_files.get('template_settings.json') if isinstance(editable_json_files, dict) else None
    text_block = bpy.data.texts.get(text_name) if text_name else None
    if text_block is None:
        return
    try:
        data = json.loads(text_block.as_string())
        display_ids = {int(value) for value in data.get('displayElems', [])}
    except (TypeError, ValueError):
        return
    objects = _object_store_map()
    for store_id, obj in objects.items():
        obj['cpm_template_element'] = store_id in display_ids
        obj['cpm_template_args'] = '[]'
    for argument in data.get('args', []):
        if not isinstance(argument, dict) or 'parts' not in argument:
            continue
        argument_name = str(argument.get('name', ''))
        for value in argument.get('parts', []):
            try:
                obj = objects.get(int(value))
            except (TypeError, ValueError):
                obj = None
            if obj is not None:
                try:
                    names = json.loads(obj.get('cpm_template_args', '[]'))
                except (TypeError, ValueError):
                    names = []
                if argument_name and argument_name not in names:
                    names.append(argument_name)
                obj['cpm_template_args'] = json.dumps(names, separators=(',', ':'))


def export_template_metadata(editable_json_files):
    text_name = editable_json_files.get('template_settings.json') if isinstance(editable_json_files, dict) else None
    text_block = bpy.data.texts.get(text_name) if text_name else None
    if text_block is None:
        return
    try:
        data = json.loads(text_block.as_string())
    except (TypeError, ValueError):
        return
    objects = _object_store_map()
    data['displayElems'] = [
        int(store_id) for store_id, obj in objects.items()
        if bool(obj.get('cpm_template_element', False))
    ]
    for argument in data.get('args', []):
        if not isinstance(argument, dict) or 'parts' not in argument:
            continue
        argument_name = str(argument.get('name', ''))
        parts = []
        for store_id, obj in objects.items():
            try:
                names = json.loads(obj.get('cpm_template_args', '[]'))
            except (TypeError, ValueError):
                names = []
            if argument_name in names:
                parts.append(int(store_id))
        argument['parts'] = parts
    text_block.clear()
    text_block.write(json.dumps(data, separators=(',', ':')))
