"""Select graduated native neck pigment on the archived fitting copies."""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from baiqi_neck_rear_pigment import REAR_PIGMENT_ATTRIBUTE, REAR_PIGMENT_SRGB, REAR_PIGMENT_STRENGTH, rear_pigment_mask
from fit_baiqi_cc0_wardrobe import rest_signature
from lock_baiqi_cc0_body import mesh_fingerprint
from refine_baiqi_face_lighting import HEAD, fingerprint


NECK = 'BaiQi neck junction shading'
NECK_MARKER = 'baiqi_native_neck_pigment'
NECK_NORMAL_MAP_MARKER = 'baiqi_baked_neck_bridge_normals'
LOW_Z, HIGH_Z = 1.315, 1.365


def blend_rear_pigment(mesh, material, strength):
    positions = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get('co', positions)
    x, y, z = positions.reshape(-1, 3).T
    u = (np.arctan2(y + .010, x - .000255) / math.tau) % 1.
    v = (z - LOW_Z) / (HIGH_Z - LOW_Z)
    mask = mesh.attributes.new(REAR_PIGMENT_ATTRIBUTE, 'FLOAT', 'POINT')
    mask.data.foreach_set('value', strength * rear_pigment_mask(u, v))

    tree = material.node_tree
    attribute = tree.nodes.new('ShaderNodeAttribute')
    attribute.attribute_name = mask.name
    tint = tuple((((channel / 255.) + .055) / 1.055) ** 2.4 for channel in REAR_PIGMENT_SRGB)
    for source in [node for node in tree.nodes if node.type == 'TEX_IMAGE']:
        links = list(source.outputs['Color'].links)
        assert links and all(link.to_node.type in {'EMISSION', 'BSDF_DIFFUSE'} for link in links)
        destinations = [link.to_socket for link in links]
        mix = tree.nodes.new('ShaderNodeMixRGB')
        mix.label = 'Upper rear neck transition'
        mix.location = (source.location.x + 200, source.location.y)
        mix.inputs[2].default_value = (*tint, 1.)
        tree.links.new(attribute.outputs['Fac'], mix.inputs[0])
        tree.links.new(source.outputs['Color'], mix.inputs[1])
        for destination in destinations:
            tree.links.new(mix.outputs[0], destination)
    material[REAR_PIGMENT_STRENGTH] = strength


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--source-inputs', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--rear-strength', type=float, default=0.,
                        help='Blend the upper back of the neck into the existing rear head color.')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    if not 0. <= args.rear_strength <= 1.:
        parser.error('--rear-strength must be between 0 and 1')
    source, inputs, output = ((ROOT / path).resolve() for path in (args.source, args.source_inputs, args.out))
    assert output != source and output.is_relative_to(ROOT)
    expected = json.loads((inputs / 'form_inputs.json').read_text(encoding='utf-8'))
    output.mkdir(parents=True, exist_ok=True)
    report = {}
    for form in ('coat_on', 'coat_off'):
        name = f'BaiQi_CC0_{form}.blend'
        path = source / name
        source_hash = fingerprint(path)
        assert source_hash == expected[form]['source_sha256']
        bpy.ops.wm.open_mainfile(filepath=str(path))
        head, body, rig = (bpy.data.objects[key] for key in (HEAD, 'Body', 'Armature'))
        hashes = {obj: mesh_fingerprint(obj) for obj in bpy.context.scene.objects if obj.type == 'MESH'}
        assert hashes[body] == expected[form]['body_sha256']
        skeleton = rest_signature(rig)
        neck = head.data.materials[NECK]
        neck[NECK_MARKER] = True
        if args.rear_strength:
            assert REAR_PIGMENT_STRENGTH not in neck
            blend_rear_pigment(head.data, neck, args.rear_strength)
        assert all(mesh_fingerprint(obj) == value for obj, value in hashes.items())
        assert rest_signature(rig) == skeleton
        destination = output / name
        bpy.ops.wm.save_as_mainfile(filepath=str(destination))
        report[form] = {'source_sha256': source_hash, 'candidate_sha256': fingerprint(destination),
                        'cc0_body_sha256': hashes[body], 'original_head_sha256': hashes[head],
                        'native_neck_uv_range_m': [LOW_Z, HIGH_Z]}
        if args.rear_strength:
            report[form]['rear_pigment'] = {'strength': args.rear_strength, 'target_srgb': list(REAR_PIGMENT_SRGB)}
    (output / 'neck_pigment.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
