"""Load the tuned game FBX and its native material maps for Blender review."""
import json
from math import pi
from pathlib import Path

import bpy
from mathutils import Matrix


ROOT = Path(__file__).resolve().parents[1]
MATERIALS = ROOT / 'build/baiqi_146_running_hem_inputs'
BLOUSE_ALBEDO = ROOT / 'artifacts/baiqi_171_turn_contact_review/blouse_side_wide_native.png'
STOCKING = 'BaiQi charcoal stocking cloth'
BLOUSE = 'BaiQi blouse and collar artwork'


def load_form(fbx):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(fbx))
    rig, = (obj for obj in bpy.context.scene.objects if obj.type == 'ARMATURE')
    model, = (obj for obj in bpy.context.scene.objects if obj.type == 'MESH')
    facing = Matrix.Rotation(pi, 4, 'Z')
    model_world = facing @ model.matrix_world
    model.parent = None
    rig.data.transform(facing @ rig.matrix_world)
    rig.matrix_world = Matrix.Identity(4)
    model.matrix_world = model_world
    renamed = {}
    for bone in rig.data.bones:
        before = bone.name
        if before == 'root':
            bone.name = 'Root'
        elif before.startswith('BaiQi_J_Bip_'):
            bone.name = before.removeprefix('BaiQi_')
        if bone.name != before:
            renamed[before] = bone.name
    for before, after in renamed.items():
        group = model.vertex_groups.get(before)
        if group is not None:
            assert model.vertex_groups.get(after) is None
            group.name = after
    bpy.context.view_layer.update()
    assert .8 < rig.pose.bones['J_Bip_C_Hips'].head.z < 1.
    assert rig.pose.bones['J_Bip_L_Foot'].head.x < 0. < rig.pose.bones['J_Bip_R_Foot'].head.x
    return rig, model


def configure_palette(model):
    materials = json.loads((MATERIALS / 'engine_materials.json').read_bytes())
    finish = json.loads((MATERIALS / 'surface_finish.json').read_bytes())
    finish[STOCKING] = {'normal': 'T_BaiQiNative_ClothWeave', 'normal_strength': .17}
    textures = MATERIALS / 'native_textures'
    visible = set()
    for index, material in enumerate(model.data.materials):
        name = material.name
        if 'invisible driver' in name:
            material.use_nodes = True
            nodes, links = material.node_tree.nodes, material.node_tree.links
            nodes.clear()
            links.new(nodes.new('ShaderNodeBsdfTransparent').outputs[0],
                      nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])
            continue
        visible.add(index)
        if name not in materials:
            continue
        settings = materials[name]
        surface = finish.get(name, {})
        material.use_nodes = True
        nodes, links = material.node_tree.nodes, material.node_tree.links
        nodes.clear()
        shading = nodes.new('ShaderNodeBsdfPrincipled')
        output = nodes.new('ShaderNodeOutputMaterial')
        links.new(shading.outputs['BSDF'], output.inputs['Surface'])
        shading.inputs['Base Color'].default_value = settings['color']
        shading.inputs['Roughness'].default_value = surface.get('roughness', .71)
        shading.inputs['Metallic'].default_value = surface.get('metallic', 0.)
        shading.inputs['Specular IOR Level'].default_value = surface.get('specular', .16)
        if settings.get('texture'):
            baked = Path(settings['texture'])
            base = textures / (baked.stem.replace('T_BaiQi_', 'T_BaiQiNative_') + '.png')
            if not base.is_file():
                base = MATERIALS / baked
            if name == BLOUSE:
                base = BLOUSE_ALBEDO
            image = nodes.new('ShaderNodeTexImage')
            image.image = bpy.data.images.load(str(base), check_existing=True)
            links.new(image.outputs['Color'], shading.inputs['Base Color'])
        if normal := surface.get('normal'):
            image = nodes.new('ShaderNodeTexImage')
            image.image = bpy.data.images.load(str(textures / (normal + '.png')), check_existing=True)
            image.image.colorspace_settings.name = 'Non-Color'
            bump = nodes.new('ShaderNodeNormalMap')
            bump.inputs['Strength'].default_value = surface.get('normal_strength', 1.)
            links.new(image.outputs['Color'], bump.inputs['Color'])
            links.new(bump.outputs['Normal'], shading.inputs['Normal'])
    return visible
