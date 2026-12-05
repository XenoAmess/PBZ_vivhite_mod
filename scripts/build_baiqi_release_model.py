"""Convert exported BaiQi sections into editable Blender and portable glTF files."""

import argparse
import json
from pathlib import Path
import sys

import bpy


MATERIALS = (
    'Body skin', 'Collar', 'Blouse', 'Blouse lace', 'Blouse trim', 'Skirt', 'Stockings', 'Shoes',
    'Shoe trim', 'Waist detail', 'Coat detail', 'Neck bridge', 'Face', 'Glasses', 'Back hair',
    'Hair layers', 'Hair tips', 'Crown', 'Fringe', 'Hair ribbon', 'Pendant', 'Inner layers',
    'Coat lining', 'Coat shell', 'Cuffs', 'Cuff trim',
)


def material_for(row, source):
    slot = row['slot']
    material = bpy.data.materials.new(f'{slot:02d} {MATERIALS[slot - 18]}')
    material['BaiQi source material'] = row['material']
    material.use_nodes = True
    nodes = material.node_tree.nodes
    shader = nodes.get('Principled BSDF')
    maps = {key.lower(): value for key, value in row['maps'].items()}
    path = next((maps[name] for name in ('albedo', 'basecolor', 'base_color', 'diffuse', 'color') if name in maps), None)
    if path is None:
        path = next((value for key, value in maps.items() if 'albedo' in key or 'basecolor' in key), None)
    if path:
        texture = nodes.new('ShaderNodeTexImage')
        texture.name = 'BaiQi base color'
        texture.image = bpy.data.images.load(str(source / path), check_existing=True)
        texture.location = (-340, 220)
        material.node_tree.links.new(texture.outputs['Color'], shader.inputs['Base Color'])
        if row.get('masked') and texture.image.channels == 4:
            clip = nodes.new('ShaderNodeMath')
            clip.operation = 'GREATER_THAN'
            clip.inputs[1].default_value = row.get('opacity_clip', .333)
            material.node_tree.links.new(texture.outputs['Alpha'], clip.inputs[0])
            material.node_tree.links.new(clip.outputs[0], shader.inputs['Alpha'])
    else:
        shader.inputs['Base Color'].default_value = (.74, .74, .74, 1.)
    values = {key.lower(): value for key, value in row['scalars'].items()}
    shader.inputs['Roughness'].default_value = min(1., max(0., values.get('roughness', values.get('roughnesslevel', .52))))
    shader.inputs['Metallic'].default_value = min(1., max(0., values.get('metallic', 0.)))
    return material, path


def create_section(row, source):
    slot = row['slot']
    title = f'{slot:02d} {MATERIALS[slot - 18]}'
    mesh = bpy.data.meshes.new(title)
    vertices = [(x * .01, -y * .01, z * .01) for x, y, z in zip(*[iter(row['positions_cm'])] * 3)]
    faces = list(zip(*[iter(row['triangles'])] * 3))
    coordinates = list(zip(row['uv0'][::2], row['uv0'][1::2], strict=True))
    assert len(vertices) == len(coordinates) and faces
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name='BaiQi UV0')
    for loop in mesh.loops:
        u, v = coordinates[loop.vertex_index]
        uv.uv[loop.index].vector = (u, 1. - v)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    obj = bpy.data.objects.new(title, mesh)
    bpy.context.collection.objects.link(obj)
    material, path = material_for(row, source)
    mesh.materials.append(material)
    obj['BaiQi material slot'] = slot
    return {'slot': slot, 'triangles': len(mesh.polygons), 'vertices': len(mesh.vertices), 'base_color_packed': bool(path)}


def build_form(data, source, out, form):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'
    rows = [row for row in data['sections'] if form == 'coat_on' or row['slot'] not in data['coat_slots']]
    assert len(rows) == (26 if form == 'coat_on' else 22)
    readback = [create_section(row, source) for row in rows]
    assert sum(row['base_color_packed'] for row in readback) >= len(rows) - 2
    bpy.ops.file.pack_all()
    for image in bpy.data.images:
        if image.source == 'FILE':
            assert image.packed_file is not None
            image.filepath = '//' + Path(image.filepath).name
    name = f"BaiQi_{data['checkpoint']}_{form}"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(out / f'{name}.blend'))
    bpy.ops.export_scene.gltf(filepath=str(out / f'{name}.glb'), export_format='GLB', export_yup=True)
    assert (out / f'{name}.glb').stat().st_size > 0
    return {'form': form, 'sections': readback, 'triangles': sum(row['triangles'] for row in readback),
            'packed_images': sum(image.packed_file is not None for image in bpy.data.images)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    data = json.loads((args.source / 'release_mesh.json').read_bytes())
    args.out.mkdir(parents=True, exist_ok=True)
    forms = [build_form(data, args.source, args.out, name) for name in ('coat_on', 'coat_off')]
    evidence = {key: data[key] for key in ('checkpoint', 'source_mesh_sha256', 'source_stage_sha256')}
    evidence.update(forms=forms, units='metres', geometry='visible authored neutral-pose sections',
                    materials='portable base color and scalar PBR with packed textures')
    (args.out / 'model_readback.json').write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
