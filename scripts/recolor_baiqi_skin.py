"""Bring the shared BaiQi skin palette toward the original Live2D complexion."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from apply_baiqi_neck_pigment import NECK
from export_baiqi_game_forms import sample_rgb
from fit_baiqi_cc0_wardrobe import rest_signature
from lock_baiqi_cc0_body import mesh_fingerprint
from refine_baiqi_face_lighting import HEAD, fingerprint


FACE = 'BaiQi original face appearance'
ARM = 'Pigment sampled from CC0 upper arm'
FORMS = ('coat_on', 'coat_off')


def source_swatch(path):
    reference = bpy.data.images.load(str(path))
    width, height = reference.size
    assert (width, height) == (1400, 2200) and reference.channels == 4
    pixels = np.empty(width * height * 4, dtype=np.float32)
    reference.pixels.foreach_get(pixels)
    # A lower-face crop of the original 1400x2200 Live2D raster.
    patch = pixels.reshape(height, width, 4)[height - 588:height - 548, 662:739]
    colors, counts = np.unique(np.rint(patch[patch[:, :, 3] > .98, :3] * 255).astype(np.uint8),
                               axis=0, return_counts=True)
    assert counts.max() > 1000
    swatch = colors[counts.argmax()]
    bpy.data.images.remove(reference)
    return swatch


def retinted_image(source, arm, target):
    width, height = source.size
    assert source.packed_file and source.channels == 4 and source.colorspace_settings.name == 'sRGB'
    pixels = np.empty(width * height * 4, dtype=np.float32)
    source.pixels.foreach_get(pixels)
    pixels = np.rint(pixels.reshape(-1, 4) * 255).astype(np.uint8)
    levels = np.arange(256)[:, None] / 255
    exponent = np.log1p(-target / 255) / np.log1p(-arm / 255)
    curve = np.rint((1 - (1 - levels)**exponent) * 255).astype(np.uint8)
    assert np.array_equal(curve[arm, np.arange(3)], target)
    pixels[:, :3] = curve[pixels[:, :3], np.arange(3)]
    image = bpy.data.images.new('BaiQi skin from Live2D palette', width=width, height=height, alpha=True)
    image.colorspace_settings.name = source.colorspace_settings.name
    image.alpha_mode = source.alpha_mode
    image.pixels.foreach_set((pixels.ravel() / np.float32(255)))
    image.pack()
    assert image.packed_file and image.packed_file.data.startswith(b'\x89PNG\r\n\x1a\n')
    return image


def apply_palette(head, body, reference, amount):
    face = head.data.materials[FACE]
    neck = head.data.materials[NECK]
    skin = next(material for material in body.data.materials if material.name.endswith('_SKIN'))
    swatch = next(node for node in face.node_tree.nodes if node.type == 'TEX_IMAGE' and node.label == ARM)
    original = swatch.image
    body_node = next(node for node in skin.node_tree.nodes if node.type == 'TEX_IMAGE')
    assert body_node.image == original
    arm_before = np.rint(np.array(sample_rgb(swatch)) * 255).astype(int)
    arm_after = np.rint(arm_before + amount * (reference.astype(int) - arm_before)).astype(int)
    assert np.all(arm_after >= arm_before) and np.all(arm_before > 0) and np.all(arm_after < 255)
    image = retinted_image(original, arm_before, arm_after)
    bound = {}
    for material in bpy.data.materials:
        if material.node_tree is None:
            continue
        nodes = [node for node in material.node_tree.nodes if node.type == 'TEX_IMAGE' and node.image == original]
        if nodes:
            bound[material.name] = len(nodes)
            for node in nodes:
                node.image = image
    assert set(bound) == {face.name, neck.name, skin.name, 'Original CC0 skin with junction visibility mask'}
    assert np.array_equal(np.rint(np.array(sample_rgb(swatch)) * 255), arm_after)
    neck_samples = [np.rint(np.array(sample_rgb(node)) * 255).astype(int).tolist()
                    for node in neck.node_tree.nodes if node.type == 'TEX_IMAGE']
    assert neck_samples[1] == arm_after.tolist()
    return {
        'live2d_flat_face_srgb': reference.tolist(), 'amount': amount,
        'arm_before_srgb': arm_before.tolist(), 'arm_after_srgb': arm_after.tolist(),
        'arm_reference_texel': (arm_after / 255).tolist(),
        'neck_root_after_srgb': neck_samples[0], 'bound_materials': bound,
        'body_albedo_sha256': hashlib.sha256(image.packed_file.data).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--source-inputs', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--amount', type=float, required=True, help='Fraction of the distance to the Live2D swatch.')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    if not 0. < args.amount <= 1.:
        parser.error('--amount must be above 0 and at most 1')
    source, inputs, output = ((ROOT / value).resolve() for value in (args.source, args.source_inputs, args.out))
    if not output.is_relative_to(ROOT) or output.exists():
        parser.error('--out must name a new directory within this worktree')
    reference = ROOT / 'repro/baiqi_source/default.png'
    swatch = source_swatch(reference)
    records = json.loads((inputs / 'form_inputs.json').read_text(encoding='utf-8'))
    output.mkdir(parents=True)
    report = {}
    for form in FORMS:
        path = source / f'BaiQi_CC0_{form}.blend'
        source_hash = fingerprint(path)
        assert source_hash == records[form]['source_sha256']
        bpy.ops.wm.open_mainfile(filepath=str(path))
        body, head, rig = (bpy.data.objects[name] for name in ('Body', HEAD, 'Armature'))
        protected = {obj: mesh_fingerprint(obj) for obj in bpy.context.scene.objects if obj.type == 'MESH'}
        assert protected[body] == records[form]['body_sha256']
        skeleton = rest_signature(rig)
        result = apply_palette(head, body, swatch, args.amount)
        assert all(mesh_fingerprint(obj) == value for obj, value in protected.items())
        assert rest_signature(rig) == skeleton
        target = output / path.name
        bpy.ops.wm.save_as_mainfile(filepath=str(target))
        report[form] = {'source_sha256': source_hash, 'candidate_sha256': fingerprint(target),
                        'head_mesh_sha256': protected[head], 'body_mesh_sha256': protected[body], **result}
    report['reference_sha256'] = fingerprint(reference)
    (output / 'skin_palette.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
