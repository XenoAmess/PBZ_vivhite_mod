"""Build the directional ambient fill for the black-and-gold ornament."""

import unreal


EDIT = unreal.MaterialEditingLibrary


def add_ornament_ambient(material, albedo, *, dark_texels_only=False, front_faces_only=True, separate_gold=False):
    assert not (dark_texels_only and separate_gold)
    level = EDIT.create_material_expression(material, unreal.MaterialExpressionScalarParameter, -460, 640)
    level.set_editor_property('parameter_name', 'OrnamentAmbient')
    level.set_editor_property('default_value', 0.)
    strength = level
    if separate_gold:
        base = EDIT.create_material_expression(material, unreal.MaterialExpressionScalarParameter, -890, 780)
        base.set_editor_property('parameter_name', 'OrnamentBaseAmbient')
        base.set_editor_property('default_value', 0.)
        warmth = EDIT.create_material_expression(material, unreal.MaterialExpressionSubtract, -890, 920)
        fade = EDIT.create_material_expression(material, unreal.MaterialExpressionSmoothStep, -700, 920)
        fade.set_editor_property('const_min', .025)
        fade.set_editor_property('const_max', .13)
        strength = EDIT.create_material_expression(material, unreal.MaterialExpressionLinearInterpolate, -475, 875)
        assert EDIT.connect_material_expressions(albedo, 'R', warmth, 'A')
        assert EDIT.connect_material_expressions(albedo, 'B', warmth, 'B')
        assert EDIT.connect_material_expressions(warmth, '', fade, 'Value')
        assert EDIT.connect_material_expressions(base, '', strength, 'A')
        assert EDIT.connect_material_expressions(level, '', strength, 'B')
        assert EDIT.connect_material_expressions(fade, '', strength, 'Alpha')
    if dark_texels_only:
        weights = EDIT.create_material_expression(material, unreal.MaterialExpressionConstant3Vector, -900, 835)
        weights.set_editor_property('constant', unreal.LinearColor(.2126, .7152, .0722, 1.))
        luma = EDIT.create_material_expression(material, unreal.MaterialExpressionDotProduct, -700, 835)
        step = EDIT.create_material_expression(material, unreal.MaterialExpressionSmoothStep, -530, 835)
        step.set_editor_property('const_min', .10)
        step.set_editor_property('const_max', .26)
        reverse = EDIT.create_material_expression(material, unreal.MaterialExpressionMultiply, -370, 835)
        reverse.set_editor_property('const_b', -1.)
        inverse = EDIT.create_material_expression(material, unreal.MaterialExpressionAdd, -220, 835)
        inverse.set_editor_property('const_b', 1.)
        strength = EDIT.create_material_expression(material, unreal.MaterialExpressionMultiply, -110, 835)
        assert EDIT.connect_material_expressions(albedo, 'RGB', luma, 'A')
        assert EDIT.connect_material_expressions(weights, '', luma, 'B')
        assert EDIT.connect_material_expressions(luma, '', step, 'Value')
        assert EDIT.connect_material_expressions(step, '', reverse, 'A')
        assert EDIT.connect_material_expressions(reverse, '', inverse, 'A')
        assert EDIT.connect_material_expressions(inverse, '', strength, 'A')
        assert EDIT.connect_material_expressions(level, '', strength, 'B')
    if front_faces_only:
        side = EDIT.create_material_expression(material, unreal.MaterialExpressionTwoSidedSign, -660, 1010)
        half = EDIT.create_material_expression(material, unreal.MaterialExpressionMultiply, -510, 1010)
        half.set_editor_property('const_b', .5)
        front = EDIT.create_material_expression(material, unreal.MaterialExpressionAdd, -350, 1010)
        front.set_editor_property('const_b', .5)
        front_strength = EDIT.create_material_expression(material, unreal.MaterialExpressionMultiply, -190, 1010)
        assert EDIT.connect_material_expressions(side, '', half, 'A')
        assert EDIT.connect_material_expressions(half, '', front, 'A')
        assert EDIT.connect_material_expressions(front, '', front_strength, 'A')
        assert EDIT.connect_material_expressions(strength, '', front_strength, 'B')
        strength = front_strength
    output = EDIT.create_material_expression(material, unreal.MaterialExpressionMultiply, -200, 640)
    assert EDIT.connect_material_expressions(albedo, 'RGB', output, 'A')
    assert EDIT.connect_material_expressions(strength, '', output, 'B')
    assert EDIT.connect_material_property(output, '', unreal.MaterialProperty.MP_EMISSIVE_COLOR)
