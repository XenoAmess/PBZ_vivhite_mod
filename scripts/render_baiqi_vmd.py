"""Retarget an MMD VMD body motion and render it on the editable BaiQi rig."""

import argparse
from bisect import bisect_right
from collections import defaultdict
import json
from math import cos, pi, radians, sin, sqrt
from os import getpid
from pathlib import Path
from struct import Struct, unpack_from
import sys

import bpy
from mathutils import Quaternion, Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from render_baiqi_cc0_fitting import setup_studio
from run_baiqi_cc0_motion_review import match_game_hair_shadows

RECORD = Struct('<15sI7f64s')
SIDES = {'左': 'L', '右': 'R'}
TORSO = {
    '下半身': 'C_Hips', '上半身': 'C_Spine', '上半身2': 'C_UpperChest',
    '上半身3': 'C_UpperChest', '首': 'C_Neck', '頭': 'C_Head',
}
LIMBS = {
    '肩': 'Shoulder', '腕': 'UpperArm', 'ひじ': 'LowerArm', '手首': 'Hand',
    '足': 'UpperLeg', 'ひざ': 'LowerLeg', '足首': 'Foot', 'つま先': 'ToeBase',
}
DIGITS = {'人指': 'Index', '中指': 'Middle', '薬指': 'Ring', '小指': 'Little', '親指': 'Thumb'}
ROOT_TRACKS = ('全ての親', 'センター', 'グルーブ')
NAME_TRANSLATION = str.maketrans('１２３０ＩＫ', '1230IK')
FLOOR_Z = -.008
HAIR_ARTWORK_MATERIALS = (
    'BaiQi bob front appearance', 'BaiQi side hair source color',
    'BaiQi crown source color', 'BaiQi black gold headdress appearance',
)


def motion_name(raw):
    # VMD stores names in 15 bytes, which can truncate the final CP932 character.
    return raw.split(b'\0', 1)[0].decode('cp932', errors='replace').translate(NAME_TRANSLATION)


def read_vmd(path):
    data = path.read_bytes()
    if not data.startswith(b'Vocaloid Motion Data 0002') or len(data) < 54:
        raise ValueError('Expected a VMD 0002 body motion file')
    count, = unpack_from('<I', data, 50)
    end = 54 + count * RECORD.size
    if not count or end > len(data):
        raise ValueError('VMD contains no body animation or has truncated body keys')
    tracks = defaultdict(dict)
    for name, frame, x, y, z, qx, qy, qz, qw, curve in RECORD.iter_unpack(data[54:end]):
        rotation = Quaternion((qw, qx, qz, -qy)).normalized() if any((qx, qy, qz, qw)) else Quaternion()
        tracks[motion_name(name)][frame] = (Vector((-x, -z, y)), rotation, curve)
    return {name: (sorted(keys), keys) for name, keys in tracks.items()}


def eased(amount, control, channel):
    x1, y1, x2, y2 = (min(control[channel + offset], 127) / 127 for offset in (0, 4, 8, 12))
    if x1 == y1 and x2 == y2:
        return amount

    def bezier(p1, p2, t):
        return 3 * (1-t) * (1-t) * t * p1 + 3 * (1-t) * t * t * p2 + t ** 3

    lo, hi = 0., 1.
    for _ in range(16):
        mid = (lo + hi) / 2
        if bezier(x1, x2, mid) < amount:
            lo = mid
        else:
            hi = mid
    return bezier(y1, y2, (lo+hi)/2)


def sample(tracks, name, frame):
    if name not in tracks:
        return Vector((0, 0, 0)), Quaternion()
    frames, keys = tracks[name]
    index = bisect_right(frames, frame)
    current = max(0, index - 1)
    loc, rot, _ = keys[frames[current]]
    if index == len(frames) or frame <= frames[current]:
        return loc.copy(), rot.copy()
    end, turn, control = keys[frames[index]]
    time = (frame - frames[current]) / (frames[index] - frames[current])
    weights = [eased(time, control, channel) for channel in (0, 2, 1, 3)]
    return Vector([a + (b - a) * w for a, b, w in zip(loc, end, weights)]), rot.slerp(turn, weights[3])


def target_rotation(bone, world_rotation):
    parent = bone.parent
    options = {'parent_matrix': parent.matrix, 'parent_matrix_local': parent.bone.matrix_local} if parent else {}
    goal = world_rotation.to_matrix().to_4x4()
    basis = bone.bone.convert_local_to_pose(goal, bone.bone.matrix_local, invert=True, **options)
    bone.rotation_quaternion = basis.to_quaternion()


def stage_floor(scene):
    material = bpy.data.materials.new('Midnight performance floor')
    material.use_nodes = True
    surface = material.node_tree.nodes.get('Principled BSDF')
    surface.inputs['Base Color'].default_value = (.027, .037, .069, 1)
    surface.inputs['Roughness'].default_value = .63
    profile = [(11, FLOOR_Z)]
    profile.extend((-2.8 - 2.8 * sin(angle), FLOOR_Z + 2.8 * (1 - cos(angle)))
                   for angle in (pi * step / 40 for step in range(21)))
    profile.append((-5.6, 10))
    vertices = [(x, y, z) for y, z in profile for x in (-15, 15)]
    faces = [(2*i, 2*i+2, 2*i+3, 2*i+1) for i in range(len(profile) - 1)]
    mesh = bpy.data.meshes.new('Cyclorama')
    mesh.from_pydata(vertices, [], faces)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    floor = bpy.data.objects.new('Performance cyclorama', mesh)
    scene.collection.objects.link(floor)
    floor.data.materials.append(material)
    for label, xy, color, energy in (
        ('Blue stage wash', (-2.2, -1.1), (.28, .47, 1.), 175.),
        ('Violet stage wash', (2.3, -.7), (.76, .35, 1.), 145.),
    ):
        lamp = bpy.data.lights.new(label, 'AREA')
        lamp.size, lamp.color, lamp.energy = 3.0, color, energy
        source = bpy.data.objects.new(label, lamp)
        scene.collection.objects.link(source)
        source.location = (*xy, 2.8)
        source.rotation_euler = (Vector((xy[0] / 2, .15, 0)) - source.location).to_track_quat('-Z', 'Y').to_euler()
    fill = bpy.data.lights.new('Backdrop fill', 'AREA')
    fill.size, fill.color, fill.energy = 4.5, (.36, .46, 1.), 250.
    source = bpy.data.objects.new(fill.name, fill)
    scene.collection.objects.link(source)
    source.location = (0., -2., 2.25)
    source.rotation_euler = (Vector((0., -5.3, 1.5)) - source.location).to_track_quat('-Z', 'Y').to_euler()


def adjust_skin_pigment(material, gain):
    tree = material.node_tree
    for shader in list(tree.nodes):
        if shader.type not in ('EMISSION', 'BSDF_DIFFUSE'):
            continue
        color = shader.inputs['Color']
        pigment = color.links[0].from_socket
        scale = tree.nodes.new('ShaderNodeVectorMath')
        scale.operation = 'SCALE'
        scale.label = 'Video skin pigment gain'
        scale.inputs['Scale'].default_value = gain
        tree.links.new(pigment, scale.inputs[0])
        tree.links.new(scale.outputs['Vector'], color)


def apply_reference_color(scene):
    scene.view_settings.exposure = -.12
    face = bpy.data.materials['BaiQi original face appearance']
    face_surface = face.node_tree.nodes['Principled BSDF']
    face_surface.inputs['Specular IOR Level'].default_value = .19
    # The existing face shader uses this branch only where its artwork mask is active.
    eye_socket = face_surface.inputs['Base Color']
    eye_art = eye_socket.links[0].from_socket
    detail = face.node_tree.nodes.new('ShaderNodeHueSaturation')
    detail.label = 'Video exposure for protected facial artwork'
    detail.inputs['Saturation'].default_value = 1.56
    detail.inputs['Value'].default_value = .77
    face.node_tree.links.new(eye_art, detail.inputs['Color'])
    face.node_tree.links.new(detail.outputs['Color'], eye_socket)

    for name in HAIR_ARTWORK_MATERIALS:
        tree = bpy.data.materials[name].node_tree
        surface = tree.nodes['Principled BSDF']
        surface.inputs['Specular IOR Level'].default_value = .19
        color = surface.inputs['Base Color']
        pigment = color.links[0].from_socket
        contrast = tree.nodes.new('ShaderNodeGamma')
        contrast.label = 'Video contrast for the original hair outlines'
        contrast.inputs['Gamma'].default_value = 1.38
        tree.links.new(pigment, contrast.inputs['Color'])
        tree.links.new(contrast.outputs['Color'], color)

    # The visibility modifier replaces the original body material on the rendered mesh.
    body_mask = next(node for modifier in bpy.data.objects['Body'].modifiers if modifier.type == 'NODES'
                     for node in modifier.node_group.nodes if node.type == 'SET_MATERIAL')
    adjust_skin_pigment(face, 1.55)
    adjust_skin_pigment(bpy.data.materials['BaiQi neck junction shading'], 1.40)
    adjust_skin_pigment(body_mask.inputs['Material'].default_value, 1.32)

    background = bpy.data.collections.new('Stage background light targets')
    background.objects.link(bpy.data.objects['Performance cyclorama'])
    for name in ('Blue stage wash', 'Violet stage wash', 'Backdrop fill'):
        bpy.data.objects[name].light_linking.receiver_collection = background


def clear_floor(rig, shoes):
    evaluated = shoes.evaluated_get(bpy.context.evaluated_depsgraph_get())
    world = evaluated.matrix_world
    sole = min((world @ vertex.co).z for vertex in evaluated.data.vertices)
    correction = max(0., FLOOR_Z + .001 - sole)
    if correction:
        root = rig.pose.bones['Root']
        root.location += root.bone.matrix_local.to_quaternion().inverted() @ Vector((0, 0, correction))
        bpy.context.view_layer.update()
    return correction


class BaiQiBodyMotion:
    def __init__(self, rig, tracks, scale, arm_rest_angle, foot_width):
        self.rig = rig
        self.tracks = tracks
        self.scale = scale
        self.foot_width = foot_width
        self.mapped = defaultdict(list)
        for source, suffix in TORSO.items():
            self.mapped['J_Bip_' + suffix].append(source)
        for jp, side in SIDES.items():
            prefix = f'J_Bip_{side}_'
            for source, part in LIMBS.items():
                self.mapped[prefix + part].append(jp + source)
            for source, digit in DIGITS.items():
                for joint in range(1, 4):
                    source_index = joint - 1 if digit == 'Thumb' else joint
                    self.mapped[f'{prefix}{digit}{joint}'].append(f'{jp}{source}{source_index}')
            self.mapped[prefix + 'LowerArm'].insert(0, jp + '腕捩')
            self.mapped[prefix + 'Hand'].insert(0, jp + '手捩')
        self.rest = {b.name: b.bone.matrix_local.to_quaternion() for b in rig.pose.bones}
        self.arm_rest = {f'J_Bip_{side}_UpperArm': Quaternion((0, 1, 0), radians(arm_rest_angle * sign))
                         for side, sign in [('L', -1), ('R', 1)]}
        for b in rig.pose.bones:
            b.rotation_mode = 'QUATERNION'

    def foot_ik(self, side, foot_location, foot_rotation):
        prefix = f'J_Bip_{side}_'
        hip, knee, ankle = (self.rig.pose.bones[prefix + part] for part in ('UpperLeg', 'LowerLeg', 'Foot'))
        origin = hip.head.copy()
        rest_ankle = ankle.bone.head_local
        root = self.rig.pose.bones['Root']
        root_delta = root.matrix.to_quaternion() @ self.rest[root.name].inverted()
        spread = Vector((self.foot_width * (-1 if side == 'L' else 1), 0, 0))
        goal = root.head + root_delta @ (rest_ankle - root.bone.head_local + spread + foot_location * self.scale)
        thigh = (knee.bone.head_local - hip.bone.head_local).length
        calf = (rest_ankle - knee.bone.head_local).length
        distance = (goal - origin).length
        reachable = min(max(distance, abs(thigh - calf) + 1e-5), thigh + calf - 1e-5)
        if distance < 1e-7:
            return distance
        direction = (goal - origin).normalized()
        forward = (hip.matrix.to_quaternion() @ self.rest[hip.name].inverted()) @ Vector((0, 1, 0))
        pole = forward - direction * direction.dot(forward)
        if pole.length < 1e-5:
            pole = direction.orthogonal()
        axial = (thigh * thigh - calf * calf + reachable * reachable) / (2 * reachable)
        knee_goal = origin + direction * axial + pole.normalized() * sqrt(max(0, thigh * thigh - axial * axial))
        hip_turn = (knee.head - origin).rotation_difference(knee_goal - origin)
        target_rotation(hip, hip_turn @ hip.matrix.to_quaternion())
        bpy.context.view_layer.update()
        calf_turn = (ankle.head - knee.head).rotation_difference(origin + direction * reachable - knee.head)
        target_rotation(knee, calf_turn @ knee.matrix.to_quaternion())
        bpy.context.view_layer.update()
        target_rotation(ankle, root_delta @ foot_rotation @ self.rest[ankle.name])
        bpy.context.view_layer.update()
        return (ankle.head - goal).length

    def apply(self, frame):
        root = self.rig.pose.bones['Root']
        root_location, root_rotation = sample(self.tracks, '全ての親', frame)
        root.location = self.rest[root.name].inverted() @ (root_location * self.scale)
        root.rotation_quaternion = self.rest[root.name].inverted() @ root_rotation @ self.rest[root.name]
        for bone in self.rig.pose.bones:
            if bone.name not in self.mapped:
                continue
            location = Vector((0, 0, 0))
            rotation = Quaternion()
            if bone.name == 'J_Bip_C_Hips':
                for source in ROOT_TRACKS[1:]:
                    step, turn = sample(self.tracks, source, frame)
                    location += rotation @ step
                    rotation @= turn
            for name in self.mapped[bone.name]:
                step, turn = sample(self.tracks, name, frame)
                location += rotation @ step
                rotation @= turn
            if bone.name == 'J_Bip_C_Spine':
                _, lower_body = sample(self.tracks, '下半身', frame)
                rotation = lower_body.inverted() @ rotation
            rest = self.rest[bone.name]
            bone.location = rest.inverted() @ (location * self.scale)
            bone.rotation_quaternion = rest.inverted() @ rotation @ self.arm_rest.get(bone.name, Quaternion()) @ rest
        bpy.context.view_layer.update()
        errors = {}
        for jp, side in SIDES.items():
            source = jp + '足IK'
            if source in self.tracks:
                errors[side] = self.foot_ik(side, *sample(self.tracks, source, frame))
        return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--vmd', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--start', type=int, default=0)
    parser.add_argument('--end', type=int)
    parser.add_argument('--step', type=int, default=1)
    parser.add_argument('--width', type=int, default=1280)
    parser.add_argument('--height', type=int, default=720)
    parser.add_argument('--samples', type=int, default=8)
    parser.add_argument('--color-profile', choices=('reference104', 'original'), default='reference104')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--unit', type=float, default=.08)
    parser.add_argument('--arm-rest-angle', type=float, default=32.)
    parser.add_argument('--foot-width', type=float, default=.018)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    args.out.mkdir(parents=True, exist_ok=True)
    tracks = read_vmd(args.vmd)
    last_key = max(frames[-1] for frames, _ in tracks.values())
    end = min(args.end, last_key) if args.end is not None else last_key
    if args.start < 0 or end < args.start or min(args.unit, args.width, args.height, args.step, args.samples) <= 0:
        parser.error('Select a nonempty source frame range and a positive unit scale')

    scene = bpy.context.scene
    camera = setup_studio(scene)
    target = Vector((0, 0, .83))
    camera.location = (.38, 3.6, 1.1)
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.ortho_scale = 1.98 * max(1, args.width / args.height)
    scene.render.resolution_x, scene.render.resolution_y = args.width, args.height
    scene.render.fps = 30
    scene.eevee.taa_render_samples = args.samples
    scene.render.film_transparent = False
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.compression = 12
    scene.world = bpy.data.worlds.new('Motion review studio')
    scene.world.use_nodes = True
    backdrop = scene.world.node_tree.nodes.get('Background')
    backdrop.inputs['Color'].default_value = (.047, .062, .095, 1)
    backdrop.inputs['Strength'].default_value = .62
    match_game_hair_shadows(scene, [obj for obj in scene.objects if obj.type == 'MESH' and not obj.hide_render])
    stage_floor(scene)
    if args.color_profile == 'reference104':
        apply_reference_color(scene)
    rig = bpy.data.objects['Armature']
    shoes = bpy.data.objects['BaiQi midnight blue shoes']
    retarget = BaiQiBodyMotion(rig, tracks, args.unit, args.arm_rest_angle, args.foot_width)
    used = set(ROOT_TRACKS) | {name for names in retarget.mapped.values() for name in names} | {jp + '足IK' for jp in SIDES}
    diagnostics = {
        'input': args.vmd.name,
        'last_key': last_key,
        'frame_range': [args.start, end],
        'frame_step': args.step,
        'color_profile': args.color_profile,
        'bone_tracks': sorted(tracks),
        'unmapped_tracks': sorted(set(tracks) - used),
        'foot_ik_target_error_mm': [],
        'floor_correction_mm': [],
    }
    for number, frame in enumerate(range(args.start, end + 1, args.step)):
        scene.frame_set(frame + 1)
        errors = retarget.apply(frame)
        diagnostics['foot_ik_target_error_mm'].append({side: round(1000 * value, 4) for side, value in errors.items()})
        diagnostics['floor_correction_mm'].append(round(1000 * clear_floor(rig, shoes), 4))
        hip = rig.pose.bones['J_Bip_C_Hips'].head
        focus = Vector((hip.x, hip.y, .83))
        camera.location = focus + Vector((.25, 3.6, .29))
        camera.rotation_euler = (focus - camera.location).to_track_quat('-Z', 'Y').to_euler()
        frame_path = args.out / f'frame_{number:06d}.png'
        if not (args.resume and frame_path.exists() and frame_path.stat().st_size > 0):
            temporary = frame_path.with_suffix(f'.{getpid()}.partial.png')
            scene.render.filepath = str(temporary.resolve())
            bpy.ops.render.render(write_still=True)
            temporary.replace(frame_path)
    (args.out / 'diagnostics.json').write_text(json.dumps(diagnostics, indent=2, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
