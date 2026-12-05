"""Render imported BaiQi meshes with their archived maps in a local Unreal preview scene."""
import hashlib
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import sys

import unreal


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from baiqi_artwork_shadow import set_baiqi_artwork_shadows
from ue_baiqi_ornament_graph import add_ornament_ambient
from ue_baiqi_surface_graph import add_hair_underside, add_surface
CONTENT = '/Game/BaiQiBridgeProbe/OfflinePreview'
FORMS = ('coat_on', 'coat_off')
FACE = 'BaiQi original face appearance'
PROFILES = {'close': (1280, 101.), 'portrait': (640, 375.)}
SHOTS = {
    'front_left': ((0., 1., 0.), -54.),
    'front_right': ((0., 1., 0.), -126.),
    'oblique': ((-.43, .903, .06), -44.),
    'rear_high': ((-.24, -.93, .28), 56.),
}
MOUTH_SHOTS = {
    'front_left': ((0., 1., 0.), -54.),
    'shallow_under': ((0., 1., -.36), -54.),
    'front_under_left': ((0., 1., -.56), -54.),
    'front_under_right': ((0., 1., -.56), -124.),
    'oblique_under': ((-.43, .90, -.62), -54.),
    'higher_under': ((.30, .88, -.83), -124.),
    'front_other': ((.4, .9, .05), -108.),
    'profile': ((1., 0., 0.), -54.),
}
REGRESSION_SHOTS = {**SHOTS, 'other_oblique': ((.58, .79, .06), -126.)}
SHOT_SETS = {'standard': (SHOTS, -36.), 'regression': (REGRESSION_SHOTS, -36.), 'mouth': (MOUTH_SHOTS, 14.)}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def compact(name):
    return re.sub(r'[^a-z0-9]', '', name.lower())


def stem(name):
    return hashlib.sha256(name.encode()).hexdigest()[:14]


ASSETS = unreal.AssetToolsHelpers.get_asset_tools()
EDIT = unreal.MaterialEditingLibrary
RENDER = unreal.RenderingLibrary
V = unreal.Vector


@lru_cache(maxsize=None)
def texture(inputs, name, kind):
    source = inputs / 'native_textures' / f'{name}.png'
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()[:12]
    asset_name = f'{name}_{source_hash}'
    # Session textures resolve their pixel data immediately in commandlet captures.
    folder = CONTENT + '/Session/Textures'
    path = f'{folder}/{asset_name}'
    task = unreal.AssetImportTask()
    task.filename = str(source)
    task.destination_path = folder
    task.destination_name = asset_name
    task.automated = True
    task.save = False
    factory = unreal.TextureFactory()
    settings = unreal.TextureCompressionSettings
    compression = {'masks': settings.TC_MASKS, 'normal': settings.TC_NORMALMAP}.get(kind)
    if compression is not None:
        factory.set_editor_property('compression_settings', compression)
    factory.set_editor_property('defer_compression', False)
    task.factory = factory
    ASSETS.import_asset_tasks([task])
    result = unreal.load_asset(path)
    assert isinstance(result, unreal.Texture2D), path
    result.set_editor_property('srgb', kind == 'color')
    result.set_editor_property('virtual_texture_streaming', False)
    result.set_editor_property('never_stream', True)
    if compression is not None:
        result.set_editor_property('compression_settings', compression)
    return result


def preview_parent(inputs, masked, show_mix, hair_underside=False, *, two_sided=True, ornament_fill=False,
                   ornament_dark_texels_only=False, ornament_front_faces_only=False, ornament_separate_gold=False):
    name = 'M_BaiQiOfflineMasked' if masked else 'M_BaiQiOfflineOpaque'
    folder = CONTENT + '/Session'
    _, name = ASSETS.create_unique_asset_name(f'{folder}/{name}', '')
    material = ASSETS.create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
    material.set_editor_property('two_sided', two_sided)
    material.set_editor_property('used_with_skeletal_mesh', True)
    if os.environ.get('PBZ_BAIQI_READ_CALF_CLEARANCE') == '1':
        material.set_editor_property('used_with_morph_targets', True)
    defaults = {'Albedo': f'T_BaiQiNative_{stem(FACE)}', 'Mix': 'T_BaiQiNative_Mix',
                'Normals': 'T_BaiQiNative_FlatNormal', 'Opacity': 'T_BaiQiNative_NeutralWhite'}
    albedo = add_surface(material, lambda name, kind: texture(inputs, defaults[name], kind),
                         masked=masked, show_mix=show_mix)
    if hair_underside:
        assert not masked and not show_mix
        add_hair_underside(material, albedo)
    if ornament_fill:
        assert not masked and not show_mix and not hair_underside and two_sided
        add_ornament_ambient(material, albedo, dark_texels_only=ornament_dark_texels_only,
                             front_faces_only=ornament_front_faces_only, separate_gold=ornament_separate_gold)
    EDIT.recompile_material(material)
    return material


def surface_parameters(name, spec, finish):
    maps = [('Albedo', f'T_BaiQiNative_{stem(name)}', 'color'),
            ('Mix', finish.get('mix', 'T_BaiQiNative_Mix'), 'masks'),
            ('Normals', finish.get('normal', 'T_BaiQiNative_FlatNormal'), 'normal')]
    if spec['type'] in ('masked', 'hidden'):
        maps.append(('Opacity', f'T_BaiQiAlpha_{stem(name)}', 'masks'))
    scalars = {'Specular': finish.get('specular', .15), 'NormalStrength': finish.get('normal_strength', 0.)}
    return maps, scalars


def apply_maps(inputs, instance, name, spec, finish):
    maps, scalars = surface_parameters(name, spec, finish)
    for parameter, image, kind in maps:
        expected = texture(inputs, image, kind)
        instance.set_texture_parameter_value(parameter, expected)
        assert instance.get_texture_parameter_value(parameter) == expected, (name, parameter)
    for parameter, value in scalars.items():
        instance.set_scalar_parameter_value(parameter, value)
        assert abs(instance.get_scalar_parameter_value(parameter) - value) < 1e-6, (name, parameter)


def confirm_color(world, target, form):
    regions = {'face': ((220, 350), (250, 380), (390, 370), (422, 345), (320, 500), (260, 480)),
               'head ornament': ((94, 255), (94, 275), (94, 315), (94, 375), (112, 295), (148, 355))}
    for name, points in regions.items():
        readings = [RENDER.read_render_target_raw_pixel(world, target, x * 2, y * 2) for x, y in points]
        assert any(max(pixel.r, pixel.g, pixel.b) - min(pixel.r, pixel.g, pixel.b) > 10.
                   for pixel in readings), (form, name)


def main():
    # Offscreen commandlet captures must wait for linear texture data after PNG import.
    for command in ('Editor.AsyncAssetCompilation 0', 'Editor.AsyncTextureCompilation 0', 'r.VT.EnableAutoImport 0'):
        unreal.SystemLibrary.execute_console_command(None, command)
    preview_pass = os.environ.get('PBZ_BAIQI_PREVIEW_PASS', 'lit')
    profile = os.environ.get('PBZ_BAIQI_PREVIEW_PROFILE', 'close')
    size, distance_cm = PROFILES[profile]
    shots, key_pitch = SHOT_SETS[os.environ.get('PBZ_BAIQI_PREVIEW_SHOT_SET', 'standard')]
    shadow_mode = os.environ.get('PBZ_BAIQI_PREVIEW_SHADOWS', 'off')
    assert shadow_mode in {'off', 'package'}, shadow_mode
    use_shadows = shadow_mode == 'package'
    source = unreal.SceneCaptureSource
    capture_sources = {'lit': source.SCS_FINAL_COLOR_LDR, 'albedo': source.SCS_BASE_COLOR,
                       'mix': source.SCS_BASE_COLOR, 'normal': source.SCS_NORMAL}
    assert preview_pass in capture_sources, preview_pass
    inputs = ROOT / os.environ['PBZ_BAIQI_EDITOR_INPUTS']
    output = ROOT / os.environ['PBZ_BAIQI_PREVIEW_OUT']
    output.mkdir(parents=True, exist_ok=True)
    readback = read(inputs / 'surface_finish_readback.json')
    materials = read(inputs / 'engine_materials.json')
    finishes = read(inputs / 'surface_finish.json')
    palette = read(inputs / 'eye_palette.json')
    states = ['neutral', *palette['states']]
    selected = os.environ.get('PBZ_BAIQI_PREVIEW_STATES', 'neutral').split(',')
    assert selected and set(selected) <= set(states)
    names = {compact(name): name for name in materials}
    parents = {masked: preview_parent(inputs, masked, preview_pass == 'mix') for masked in (False, True)}
    levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    assert levels.load_level('/Game/BaiQiBridgeProbe/BridgeAuditMap')
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for command in ('r.Nanite 0', 'r.EyeAdaptationQuality 0', 'r.Tonemapper.GrainQuantization 0',
                    'r.Tonemapper.Sharpen 0', 'r.AntiAliasingMethod 1', 'r.ScreenPercentage 100'):
        unreal.SystemLibrary.execute_console_command(world, command)
    origin, zero = V(0., 0., 0.), unreal.Rotator()
    camera = actors.spawn_actor_from_class(unreal.SceneCapture2D, origin, zero, transient=True)
    capture = camera.get_component_by_class(unreal.SceneCaptureComponent2D)
    capture.set_editor_property('capture_every_frame', False)
    capture.set_editor_property('capture_on_movement', False)
    capture.set_editor_property('capture_source', capture_sources[preview_pass])
    capture.set_editor_property('post_process_blend_weight', 0.)
    capture.set_editor_property('fov_angle', 24.)
    target = RENDER.create_render_target2d(world, size, size, unreal.TextureRenderTargetFormat.RTF_RGBA8_SRGB)
    capture.set_editor_property('texture_target', target)
    key = actors.spawn_actor_from_class(unreal.DirectionalLight, origin, unreal.Rotator(pitch=-36., yaw=-54.), transient=True)
    key_light = key.get_component_by_class(unreal.DirectionalLightComponent)
    key_light.set_editor_property('mobility', unreal.ComponentMobility.MOVABLE)
    key_light.set_editor_property('intensity', 3.5)
    fill = actors.spawn_actor_from_class(unreal.DirectionalLight, origin, unreal.Rotator(pitch=-24., yaw=-94.), transient=True)
    fill_light = fill.get_component_by_class(unreal.DirectionalLightComponent)
    fill_light.set_editor_property('intensity', 1.75)
    if use_shadows:
        key_light.set_editor_property('cast_shadows', True)
        key_light.set_editor_property('cast_dynamic_shadows', True)
        key_light.set_editor_property('light_source_angle', .5357)
        fill_light.set_editor_property('cast_shadows', False)
    manifest = []
    for form in FORMS:
        model = unreal.load_asset(readback['forms'][form]['mesh'])
        assert isinstance(model, unreal.SkeletalMesh), form
        if use_shadows:
            folder = CONTENT + '/Session'
            _, name = ASSETS.create_unique_asset_name(f'{folder}/SK_BaiQiShadowProbe_{form}', '')
            model = ASSETS.duplicate_asset(name, folder, model)
            assert isinstance(model, unreal.SkeletalMesh), form
            set_baiqi_artwork_shadows(model, unreal.PBZModToolsLibrary)
        actor = actors.spawn_actor_from_class(unreal.SkeletalMeshActor, origin, zero, transient=True)
        component = actor.get_component_by_class(unreal.SkeletalMeshComponent)
        component.set_skeletal_mesh_asset(model)
        component.set_cast_shadow(use_shadows)
        face = None
        for index, slot in enumerate(model.get_editor_property('materials')):
            name = names[compact(str(slot.get_editor_property('material_slot_name')))]
            spec = materials[name]
            masked = spec['type'] in ('masked', 'hidden')
            instance = component.create_dynamic_material_instance(index, parents[masked])
            assert instance, (form, name)
            apply_maps(inputs, instance, name, spec, finishes.get(name, {}))
            component.set_material(index, instance)
            assert component.get_material(index) == instance
            if name == FACE:
                face = instance
        assert face is not None, form
        head = component.get_socket_location('BaiQi_J_Bip_C_Head') + V(0., 0., 9.)
        for state in selected:
            name = FACE if state == 'neutral' else palette['states'][state]['material']
            apply_maps(inputs, face, name, materials[name], finishes[name])
            for shot, (direction, yaw) in shots.items():
                key.set_actor_rotation(unreal.Rotator(pitch=key_pitch, yaw=yaw), False)
                eye = head + V(*direction) * distance_cm
                camera.set_actor_location(eye, False, False)
                camera.set_actor_rotation(unreal.MathLibrary.find_look_at_rotation(eye, head), False)
                capture.capture_scene()
                if profile == 'close' and preview_pass == 'lit' and state == selected[0] and shot == 'front_left':
                    confirm_color(world, target, form)
                file = f'{form}_{state}_{shot}.png'
                RENDER.export_render_target(world, target, str(output), file)
                path = output / file
                assert path.is_file() and path.stat().st_size > 5000, path
                manifest.append({'form': form, 'state': state, 'shot': shot, 'image': file})
        actors.destroy_actor(actor)
    (output / 'preview_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    unreal.log(f'BAIQI_OFFLINE_COLOR_PREVIEW {len(manifest)}')


if __name__ == '__main__':
    main()
