"""Build the direct texture shader shared by BaiQi previews and the front hair material."""

import unreal


EDIT = unreal.MaterialEditingLibrary


def add_surface(material, load_texture, *, masked=False, show_mix=False, specular_level=.19, normal_strength=0.):
    properties = unreal.MaterialProperty
    sampler = unreal.MaterialSamplerType
    types = {'color': sampler.SAMPLERTYPE_COLOR, 'normal': sampler.SAMPLERTYPE_NORMAL,
             'masks': sampler.SAMPLERTYPE_MASKS}

    def sample(name, kind, position):
        node = EDIT.create_material_expression(material, unreal.MaterialExpressionTextureSampleParameter2D, *position)
        node.set_editor_property('parameter_name', name)
        node.set_editor_property('texture', load_texture(name, kind))
        node.set_editor_property('sampler_type', types[kind])
        return node

    albedo = sample('Albedo', 'color', (-450, 0))
    mix = sample('Mix', 'masks', (-450, 150))
    normals = sample('Normals', 'normal', (-620, 340))
    assert EDIT.connect_material_property(mix if show_mix else albedo, 'RGB', properties.MP_BASE_COLOR)
    for channel, prop in [('R', properties.MP_AMBIENT_OCCLUSION), ('G', properties.MP_ROUGHNESS),
                          ('B', properties.MP_METALLIC)]:
        assert EDIT.connect_material_property(mix, channel, prop)
    specular = EDIT.create_material_expression(material, unreal.MaterialExpressionScalarParameter, -190, 180)
    specular.set_editor_property('parameter_name', 'Specular')
    specular.set_editor_property('default_value', specular_level)
    assert EDIT.connect_material_property(specular, '', properties.MP_SPECULAR)
    strength = EDIT.create_material_expression(material, unreal.MaterialExpressionScalarParameter, -620, 450)
    strength.set_editor_property('parameter_name', 'NormalStrength')
    strength.set_editor_property('default_value', normal_strength)
    forward = EDIT.create_material_expression(material, unreal.MaterialExpressionConstant3Vector, -620, 530)
    forward.set_editor_property('constant', unreal.LinearColor(0., 0., 1., 1.))
    blend = EDIT.create_material_expression(material, unreal.MaterialExpressionLinearInterpolate, -220, 390)
    for expression, pin in [(forward, 'A'), (normals, 'B'), (strength, 'Alpha')]:
        assert EDIT.connect_material_expressions(expression, '', blend, pin)
    assert EDIT.connect_material_property(blend, '', properties.MP_NORMAL)
    if masked:
        material.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)
        alpha = sample('Opacity', 'masks', (-460, 640))
        assert EDIT.connect_material_property(alpha, 'R', properties.MP_OPACITY_MASK)
    return albedo


def add_hair_underside(material, albedo, *, inside_tint=(.65, .71, .85)):
    side = EDIT.create_material_expression(material, unreal.MaterialExpressionTwoSidedSign, -650, 680)
    reverse = EDIT.create_material_expression(material, unreal.MaterialExpressionMultiply, -450, 680)
    reverse.set_editor_property('const_b', -.5)
    assert EDIT.connect_material_expressions(side, '', reverse, 'A')
    mask = EDIT.create_material_expression(material, unreal.MaterialExpressionAdd, -250, 680)
    mask.set_editor_property('const_b', .5)
    assert EDIT.connect_material_expressions(reverse, '', mask, 'A')
    power = EDIT.create_material_expression(material, unreal.MaterialExpressionScalarParameter, -650, 790)
    power.set_editor_property('parameter_name', 'HairInsideAmbient')
    power.set_editor_property('default_value', .07)
    level = EDIT.create_material_expression(material, unreal.MaterialExpressionMultiply, -60, 730)
    assert EDIT.connect_material_expressions(mask, '', level, 'A')
    assert EDIT.connect_material_expressions(power, '', level, 'B')
    tint = EDIT.create_material_expression(material, unreal.MaterialExpressionConstant3Vector, -650, 900)
    tint.set_editor_property('constant', unreal.LinearColor(*inside_tint, 1.))
    inside = EDIT.create_material_expression(material, unreal.MaterialExpressionMultiply, -250, 870)
    assert EDIT.connect_material_expressions(albedo, 'RGB', inside, 'A')
    assert EDIT.connect_material_expressions(tint, '', inside, 'B')
    light = EDIT.create_material_expression(material, unreal.MaterialExpressionMultiply, 150, 790)
    assert EDIT.connect_material_expressions(inside, '', light, 'A')
    assert EDIT.connect_material_expressions(level, '', light, 'B')
    assert EDIT.connect_material_property(light, '', unreal.MaterialProperty.MP_EMISSIVE_COLOR)
