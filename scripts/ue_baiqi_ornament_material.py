"""Build the production material for the black-and-gold headdress."""

from hashlib import sha256

import unreal

from ue_baiqi_native_materials import PREFIX, asset_library, cached_asset, texture, tool
from ue_baiqi_ornament_graph import add_ornament_ambient
from ue_baiqi_surface_graph import add_surface


ORNAMENT = 'BaiQi black gold headdress appearance'
ORNAMENT_STEM = sha256(ORNAMENT.encode()).hexdigest()[:14]
ORNAMENT_PARENT = 'M_BaiQiOrnamentFrontAmbient'
ORNAMENT_MI = 'MI_BaiQi_' + ORNAMENT_STEM
MEL = unreal.MaterialEditingLibrary


def build_ornament_instance(instance_name, finish):
    maps = {'Albedo': texture('T_BaiQiNative_' + ORNAMENT_STEM, virtual=False),
            'Normals': texture(finish.get('normal', 'T_BaiQiNative_FlatNormal'), normal=True, virtual=False),
            'Mix': texture(finish['mix'], linear=True, virtual=False)}
    parent = cached_asset(PREFIX + '/Materials', ORNAMENT_PARENT, unreal.Material, unreal.MaterialFactoryNew())
    MEL.delete_all_material_expressions(parent)
    parent.set_editor_property('two_sided', True)
    parent.set_editor_property('used_with_skeletal_mesh', True)
    parent.set_editor_property('used_with_morph_targets', True)
    albedo = add_surface(parent, lambda name, _kind: maps[name])
    base_ambient = finish.get('ornament_base_ambient')
    add_ornament_ambient(parent, albedo, separate_gold=base_ambient is not None)
    MEL.recompile_material(parent)
    assert asset_library.save_loaded_asset(parent)

    material = cached_asset(PREFIX + '/Materials', instance_name, unreal.MaterialInstanceConstant,
                            unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(material, parent)
    tool.clear_material_instance_parameters(material)
    for name, image in maps.items():
        tool.set_material_texture_parameter(material, name, 0, -1, image)
    scalars = {'Specular': finish['specular'], 'NormalStrength': finish.get('normal_strength', 0.),
               'OrnamentAmbient': finish['ornament_ambient']}
    if base_ambient is not None:
        scalars['OrnamentBaseAmbient'] = base_ambient
    for name, value in scalars.items():
        tool.set_material_scalar_parameter(material, name, 0, -1, value)
    MEL.update_material_instance(material)
    assert asset_library.save_loaded_asset(material)
    return material
