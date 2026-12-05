"""Assemble the two editor preview assets with baked materials and skirt collision."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys

import unreal


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from ue_probe_baiqi_native_bridge import (COAT_RECOVERY_SKIRT_PROFILE, COAT_SKIRT_PROFILES, GUIDED_SKIRT_PROFILES,
                                          assets, asset_library, attach_bridge, bridge_steps, data, import_mesh,
                                          quaternion_product, reconcile_reference, tool)


INPUT = ROOT / os.environ.get('PBZ_BAIQI_EDITOR_INPUTS', 'build/baiqi_054_game_inputs')
PREVIEW = os.environ.get('PBZ_BAIQI_CONTENT_ROOT', '/Game/BaiQiBridgeProbe/' + INPUT.name)
MEL = unreal.MaterialEditingLibrary


def slug(name):
    return re.sub(r'[^a-z0-9]', '', name.lower())


def cached_asset(folder, name, kind, factory):
    path = folder + '/' + name
    return unreal.load_asset(path) if asset_library.does_asset_exist(path) else assets.create_asset(name, folder, kind, factory)


def texture(path):
    folder = PREVIEW + '/Textures'
    name = path.stem
    location = folder + '/' + name
    if asset_library.does_asset_exist(location):
        return unreal.load_asset(location)
    task = unreal.AssetImportTask()
    task.filename = str(path)
    task.destination_path = folder
    task.destination_name = name
    task.automated = True
    task.save = False
    task.factory = unreal.TextureFactory()
    assets.import_asset_tasks([task])
    result = unreal.load_asset(location)
    assert isinstance(result, unreal.Texture2D), location
    result.set_editor_property('srgb', True)
    asset_library.save_loaded_asset(result)
    return result


def build_material(name, spec):
    identifier = 'M_BaiQi_' + hashlib.sha256(name.encode('utf-8')).hexdigest()[:14]
    material = cached_asset(PREVIEW + '/Materials', identifier, unreal.Material, unreal.MaterialFactoryNew())
    MEL.delete_all_material_expressions(material)
    kind = spec['type']
    unlit = kind.startswith('skin_') or kind == 'hidden'
    masked = kind in {'masked', 'hidden', 'skin_junction'}
    material.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_UNLIT if unlit
                                 else unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    material.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED if masked else unreal.BlendMode.BLEND_OPAQUE)
    material.set_editor_property('two_sided', masked or 'skirt' in name.lower())
    material.set_editor_property('opacity_mask_clip_value', .12 if kind == 'skin_junction' else .25)
    emissive = unreal.MaterialProperty.MP_EMISSIVE_COLOR if unlit else unreal.MaterialProperty.MP_BASE_COLOR
    if spec['texture']:
        node = MEL.create_material_expression(material, unreal.MaterialExpressionTextureSample, -450, 0)
        node.set_editor_property('texture', texture(INPUT / spec['texture']))
        MEL.connect_material_property(node, 'RGB', emissive)
        if masked:
            MEL.connect_material_property(node, 'A', unreal.MaterialProperty.MP_OPACITY_MASK)
    elif kind == 'skin_junction':
        node = MEL.create_material_expression(material, unreal.MaterialExpressionVertexColor, -450, 0)
        MEL.connect_material_property(node, 'RGB', emissive)
        MEL.connect_material_property(node, 'A', unreal.MaterialProperty.MP_OPACITY_MASK)
    else:
        node = MEL.create_material_expression(material, unreal.MaterialExpressionConstant3Vector, -450, 0)
        node.set_editor_property('constant', unreal.LinearColor(*spec['color']))
        MEL.connect_material_property(node, '', emissive)
        if kind == 'hidden':
            opacity = MEL.create_material_expression(material, unreal.MaterialExpressionConstant, -450, 180)
            opacity.set_editor_property('r', 0.)
            MEL.connect_material_property(opacity, '', unreal.MaterialProperty.MP_OPACITY_MASK)
    if not unlit:
        roughness = MEL.create_material_expression(material, unreal.MaterialExpressionConstant, -450, 360)
        roughness.set_editor_property('r', .81)
        MEL.connect_material_property(roughness, '', unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.recompile_material(material)
    asset_library.save_loaded_asset(material)
    return material


def assign_materials(mesh, materials):
    slots = []
    names = []
    for slot in mesh.get_editor_property('materials'):
        name = slug(str(slot.get_editor_property('material_slot_name')))
        slot.set_editor_property('material_interface', materials[name])
        slots.append(slot)
        names.append(name)
    mesh.set_editor_property('materials', slots)
    saved = mesh.get_editor_property('materials')
    assert [slot.get_editor_property('material_interface') for slot in saved] == [materials[name] for name in names]
    return names


def rotate_vector(quaternion, vector):
    x, y, z, w = quaternion
    axis = unreal.Vector(x, y, z)
    cross = axis.cross(vector)
    return vector + cross * (2. * w) + axis.cross(cross) * 2.


def pelvis_skirt_collider(skeleton, rest_center=(0., -4.65, 90.5), radius=4.35, length=13., *,
                          axis=(1., 0., 0.), facing=None):
    """Attach a capsule to the pelvis from component-space measurements."""
    bone = 'BaiQi_J_Bip_C_Hips'
    index = next(i for i, row in enumerate(skeleton) if row['name'] == bone)
    chain = []
    while index >= 0:
        row = skeleton[index]
        chain.append(row)
        index = row['parent']
    rotation = (0., 0., 0., 1.)
    origin = unreal.Vector()
    for row in reversed(chain):
        origin = origin + rotate_vector(rotation, unreal.Vector(*row['t']))
        rotation = quaternion_product(rotation, row['q'])
    inverse = (-rotation[0], -rotation[1], -rotation[2], rotation[3])
    center = rotate_vector(inverse, unreal.Vector(*rest_center) - origin)
    local_axis = rotate_vector(inverse, unreal.Vector(*axis))
    shape = {'bone': bone, 'length': length, 'center': [center.x, center.y, center.z], 'kinematic': True}
    if facing is not None:
        direction = rotate_vector(inverse, unreal.Vector(*facing))
        orientation = unreal.MathLibrary.make_rot_from_zx(local_axis, direction).quaternion()
        return dict(shape, type='one_sided_tapered_capsule', distal_radius=radius, proximal_radius=radius + .10,
                    quat=(orientation.x, orientation.y, orientation.z, orientation.w))
    orientation = unreal.MathLibrary.make_rot_from_z(local_axis)
    return dict(shape, type='capsule', radius=radius, rotation=[orientation.pitch, orientation.yaw, orientation.roll])


def skirt_collision(mesh, skeleton, folder, supported=False, profile='', backstop=None):
    guided = profile in GUIDED_SKIRT_PROFILES
    tuned = guided or profile == 'smooth_shell_pelvis_front_support_tuned'
    front_profiles = ('smooth_shell_pelvis_front', 'smooth_shell_pelvis_front_support',
                      'smooth_shell_pelvis_front_support_tuned', *GUIDED_SKIRT_PROFILES)
    assert profile in ('', 'smooth_shell', 'smooth_shell_pelvis', *front_profiles), profile
    assert (backstop is not None) == (profile in front_profiles), profile
    smooth_shell = bool(profile)
    assert not smooth_shell or supported, profile
    if smooth_shell:
        capsules = [(.18, 7.23, .38), (.55, 6.25, .36)]
    elif supported:
        capsules = [(.26, 6.1, .27), (.60, 5.1, .25)]
    else:
        capsules = [(.21, 6.7, .29), (.60, 5.6, .27)]
    bones = {row['name']: row for row in skeleton}
    bodies = []
    for side in ('L', 'R'):
        thigh = f'BaiQi_J_Bip_{side}_UpperLeg'
        direction = bones[f'BaiQi_J_Bip_{side}_LowerLeg']['t']
        length = math.sqrt(sum(value * value for value in direction))
        orientation = unreal.MathLibrary.make_rot_from_z(unreal.Vector(*direction))
        for position, radius, proportion in capsules:
            bodies.append({'bone': thigh, 'type': 'capsule', 'radius': radius, 'length': length * proportion,
                           'center': [value * position for value in direction],
                           'rotation': [orientation.pitch, orientation.yaw, orientation.roll], 'kinematic': True})
    if profile in ('smooth_shell_pelvis', *front_profiles):
        bodies.append(pelvis_skirt_collider(skeleton))
    if tuned or profile == 'smooth_shell_pelvis_front_support':
        bodies.append(pelvis_skirt_collider(skeleton, (0., 8.7, 90.2), 4.4, 10.4))
    if guided:
        bodies.append(pelvis_skirt_collider(skeleton, (0., 10.5, 101.2), 2.25, 6.5))
        for side, outward in (('L', -.10), ('R', .10)):
            helper = bones[f'BaiQi_J_Sec_{side}_SkirtFront']
            assert skeleton[helper['parent']]['name'] == f'BaiQi_J_Bip_{side}_UpperLeg'
            direction = bones[f'BaiQi_J_Bip_{side}_LowerLeg']['t']
            axis = unreal.Vector(*direction)
            rotation = unreal.MathLibrary.make_rot_from_zx(axis, unreal.Vector(outward, 0., -1.)).quaternion()
            inverse = tuple(-value if index < 3 else value for index, value in enumerate(helper['q']))
            center = rotate_vector(inverse, axis * .315 - unreal.Vector(*helper['t']))
            orientation = quaternion_product(inverse, (rotation.x, rotation.y, rotation.z, rotation.w))
            bodies.append({'bone': helper['name'], 'type': 'one_sided_tapered_capsule',
                           'distal_radius': 7.01, 'proximal_radius': 7.13,
                           'length': .11 * math.sqrt(sum(value * value for value in direction)),
                           'center': [center.x, center.y, center.z], 'quat': orientation, 'kinematic': True})
        incline = .85
        side_axis = (0., math.sqrt(1. - incline * incline), incline)
        for side in (-1., 1.):
            bodies.append(pelvis_skirt_collider(skeleton, (side * 18.75, 1.6, 94.4), 3.05, 9.,
                                                axis=side_axis, facing=(-side, .06, 0.)))
        bodies.append(pelvis_skirt_collider(skeleton, (0., -13.4, 94.), 3.8, 17., facing=(0., 1., 0.)))
    if profile in COAT_SKIRT_PROFILES:
        # The upper coat guide directs the fold inward. The waist guard supports that same fold over the body.
        for x, y, z, radius, length, incline, inward, forward in (
            (16.75, 8.1, 100.1, 2.3, 8.6, .93, 1., .18),
            (10.45, 6.12, 98.15, 1.35, 5.1, .98, -1., .42),
        ):
            axis = (0., math.sqrt(1. - incline * incline), incline)
            for side in (-1., 1.):
                bodies.append(pelvis_skirt_collider(skeleton, (side * x, y, z), radius, length,
                                                    axis=axis, facing=(-side * inward, forward, 0.)))
    collider = tool.create_physics_asset(folder, 'PH_BaiQiClothThighs', mesh)
    result = tool.build_physics_asset(collider, mesh, json.dumps({'bodies': bodies}))
    assert result.startswith('ok'), result
    asset_library.save_loaded_asset(collider)

    slots = [str(slot.get_editor_property('material_slot_name')) for slot in mesh.get_editor_property('materials')]
    skirt = next(slot for slot in slots if 'pleatedskirtartwork' in slug(slot))
    mask = {'type': 'plane', 'anchors': [[0, 0, 100]], 'dir': [0, 0, -1], 'd0': 1.9, 'd1': 19.0}
    travel = 9.5 if supported else 32.
    config, iterations = {}, 10
    if smooth_shell:
        shell = next(slot for slot in slots if 'invisibledriversectionclothshell' in slug(slot))
        mask.update(sim_slot=shell, d0=2.15, d1=11.5)
        travel, iterations = 16., 14
        config = {
            'bUseContinuousCollisionDetection': True, 'bUseBendingElements': True,
            'FrictionCoefficient': .19, 'DampingCoefficient': .065, 'LocalDampingCoefficient': .052,
            'BendingStiffnessWeighted': {'Low': .82, 'High': .82},
            'BucklingStiffnessWeighted': {'Low': .68, 'High': .68},
        }
    if backstop is not None:
        mask['backstop'] = backstop
    if tuned:
        config['TetherScale'] = {'Low': 1.10, 'High': 1.10}
    if profile == COAT_RECOVERY_SKIRT_PROFILE:
        # Pull displaced pleats back toward their animated rest shape after rapid stance changes.
        config['AnimDriveStiffness'] = {'Low': .60, 'High': .60}
        config['AnimDriveDamping'] = {'Low': .12, 'High': .12}
    result = tool.create_cloth_from_slot(mesh, skirt, 'BaiQiSkirt', collider, travel, json.dumps(mask), json.dumps(config))
    assert result.startswith('ok'), result
    if tuned:
        assert tool.set_cloth_solver(mesh, 8, 4) == 1
        cloth, = mesh.get_editor_property('mesh_clothing_assets')
        configs = cloth.get_editor_property('cloth_configs')
        shared = next(value for value in configs.values() if value.get_class().get_name() == 'ChaosClothSharedSimConfig')
        shared.set_editor_property('MaxIterationCount', 8)
    else:
        assert tool.set_cloth_solver(mesh, iterations, 3) >= 1
    return result


def main():
    sources = json.loads((INPUT / 'form_inputs.json').read_text(encoding='utf-8'))
    specs = json.loads((INPUT / 'engine_materials.json').read_text(encoding='utf-8'))
    materials = {slug(name): build_material(name, value) for name, value in specs.items()}
    calibrated = import_mesh(data['calibration_fbx'], 'SK_BaiQiBridgeCalibration')
    asset_library.save_loaded_asset(calibrated.get_editor_property('skeleton'))
    asset_library.save_loaded_asset(calibrated)
    calibration = json.loads(tool.dump_ref_skeleton(calibrated))
    results = {}
    for form, source in sources.items():
        name = 'WithCoat' if form == 'coat_on' else 'WithoutCoat'
        folder = PREVIEW + '/' + name
        mesh = import_mesh(source['fbx'], 'SK_BaiQi_' + name, folder)
        skeleton = reconcile_reference(mesh)
        names = assign_materials(mesh, materials)
        profile = source.get('skirt_cloth_profile', '')
        graph = attach_bridge(mesh, bridge_steps(skeleton, calibration), 'ABP_BaiQi_' + name, folder, skirt_profile=profile)
        cloth = skirt_collision(mesh, skeleton, folder, bool(profile) and source.get('skirt_leg_support', False),
                                profile, source.get('skirt_cloth_backstop'))
        asset_library.save_loaded_asset(mesh)
        results[form] = {'skeletal_mesh': mesh.get_path_name(), 'post_process': graph, 'material_slots': len(names),
                         'reference_bones': len(skeleton), 'cloth_binding': cloth, 'source_sha256': source['source_sha256']}
        unreal.log('BAIQI_EDITOR_FORM_READY ' + form)
    (INPUT / 'editor_form_readback.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
