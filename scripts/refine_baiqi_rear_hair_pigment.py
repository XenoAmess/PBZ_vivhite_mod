"""Carry the original cool hair shading over the lower rear locks."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from export_baiqi_game_forms import first_texture, projected_uv
from baiqi_artwork_shadow import CROWN_RELIEF_MATERIAL
from fit_baiqi_cc0_wardrobe import rest_signature
from group_baiqi_rear_hair import GROUPS, smooth
from lock_baiqi_cc0_body import mesh_fingerprint
from refine_baiqi_face_lighting import HEAD, fingerprint
from refine_baiqi_hair_finish import CLUMP_PREFIX, ROW_COUNT, ROW_WIDTH


MATERIAL = 'BaiQi side hair source color'
UV_NAME = 'BaiQi rear hair pigment'
FORMS = ('coat_on', 'coat_off')
# Retain the source art at its original UVs. The lower canvas is spare.
X_START, Y_START = 90, 200
LANE_WIDTH, LANE_HEIGHT, GUTTER = 64, 720, 8


def rgba(image):
    width, height = image.size
    assert image.channels == 4
    pixels = np.empty(height * width * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    return pixels.reshape(height, width, 4)


def original_palette(path):
    source = bpy.data.images.load(str(path))
    pixels = rgba(source)
    opaque = np.rint(pixels[pixels[..., 3] > .98, :3] * 255).astype(np.uint8)
    colors, counts = np.unique(opaque, axis=0, return_counts=True)
    light, shade = colors[np.argsort(counts)[-2:][::-1]].astype(int)
    assert np.all(light > shade)
    bpy.data.images.remove(source)
    return light, shade


def resample_grid(uv, column, row):
    vertex_columns = np.arange(ROW_WIDTH)
    vertex_rows = np.arange(ROW_COUNT)
    along = np.array([np.interp(column, vertex_columns, vector) for vector in uv])
    return np.array([np.interp(row, vertex_rows, vector) for vector in along.T]).T


def sample_pixels(pixels, u, v):
    h, w = pixels.shape[:2]
    x, y = np.clip(u * w - .5, 0, w - 1), np.clip(v * h - .5, 0, h - 1)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    xx, yy = (x - x0)[..., None], (y - y0)[..., None]
    low = pixels[y0, x0] * (1 - xx) + pixels[y0, x1] * xx
    high = pixels[y1, x0] * (1 - xx) + pixels[y1, x1] * xx
    return low * (1 - yy) + high * yy


def paint_lane(mesh, original_uv, base, atlas, index, group, delta, strength):
    h, w = atlas.shape[:2]
    polygons = mesh.loops
    layer = mesh.uv_layers[original_uv].uv
    grid = np.empty((ROW_COUNT * ROW_WIDTH, 2))
    for loop in polygons:
        grid[loop.vertex_index] = layer[loop.index].vector
    grid = grid.reshape(ROW_COUNT, ROW_WIDTH, 2)
    u = np.clip((np.arange(LANE_WIDTH) - GUTTER) / (LANE_WIDTH - 1 - 2 * GUTTER), 0., 1.)
    v = np.clip((np.arange(LANE_HEIGHT) - GUTTER) / (LANE_HEIGHT - 1 - 2 * GUTTER), 0., 1.)
    projected = [resample_grid(grid[..., channel], u * (ROW_WIDTH - 1), v * (ROW_COUNT - 1)) for channel in range(2)]
    sampled = sample_pixels(base, *projected)
    # The tips inherit the original shadow swatch. Adjacent locks in a group
    # share a broad value change with a softer highlight across the lock.
    rear = smooth((index - 2.) / 4.) * smooth((20. - index) / 4.)
    group_edge = abs(index - float(np.mean(group)))
    width_profile = .65 + .23 * smooth(abs(u - .45) / .55) + .12 * group_edge
    progress = smooth((v - .45) / .55)
    mask = strength * rear * progress[:, None] * width_profile
    sampled[..., :3] = np.clip(sampled[..., :3] + mask[..., None] * delta, 0., 1.)
    x = X_START + (index - 2) * LANE_WIDTH
    atlas[Y_START:Y_START + LANE_HEIGHT, x:x + LANE_WIDTH] = sampled
    layer = mesh.uv_layers[UV_NAME].uv
    for loop in polygons:
        row, column = divmod(loop.vertex_index, ROW_WIDTH)
        tx = x + GUTTER + .5 + column * (LANE_WIDTH - 1 - 2 * GUTTER) / (ROW_WIDTH - 1)
        ty = Y_START + GUTTER + .5 + row * (LANE_HEIGHT - 1 - 2 * GUTTER) / (ROW_COUNT - 1)
        layer[loop.index].vector = (tx / w, ty / h)


def apply_pigment(locks, users, material, light, shade, strength):
    texture = first_texture(material)
    uv_name, scale, offset = projected_uv(texture)
    assert tuple(scale) == (1., 1., 1.) and tuple(offset) == (0., 0., 0.)
    original = texture.image
    base = rgba(original)
    h, w = base.shape[:2]
    assert (w, h) == (1400, 2200)
    # The game exporter uses this dedicated material for the crown. Keep its
    # original texture and coordinates when the shared Blender art is revised.
    if bpy.data.materials.get(CROWN_RELIEF_MATERIAL) is None:
        crown = material.copy()
        crown.name = CROWN_RELIEF_MATERIAL
        crown.use_fake_user = True
    atlas = base.copy()
    for obj in users:
        mesh = obj.data
        former = mesh.uv_layers.active_index
        layer = mesh.uv_layers.new(name=UV_NAME, do_init=False)
        saved = mesh.uv_layers[uv_name].uv
        coordinates = np.empty(len(saved) * 2, dtype=np.float32)
        saved.foreach_get('vector', coordinates)
        layer.uv.foreach_set('vector', coordinates)
        mesh.uv_layers.active_index = former
    delta = (shade - light) / 255.
    for group in GROUPS:
        for index in group:
            if index in (2, 20):
                continue
            lock = locks[index].data
            assert len(lock.vertices) == ROW_WIDTH * ROW_COUNT
            paint_lane(lock, uv_name, base, atlas, index, group, delta, strength)
    assert np.array_equal(base[:Y_START], atlas[:Y_START])
    assert np.array_equal(base[Y_START + LANE_HEIGHT:], atlas[Y_START + LANE_HEIGHT:])
    assert np.array_equal(base[..., 3], atlas[..., 3])
    result = bpy.data.images.new('BaiQi rear locks source palette', width=w, height=h, alpha=True)
    result.colorspace_settings.name = original.colorspace_settings.name
    result.alpha_mode = original.alpha_mode
    result.pixels.foreach_set(atlas.ravel())
    result.pack()
    assert result.packed_file
    texture.image = result
    node = material.node_tree.nodes.new('ShaderNodeUVMap')
    node.uv_map = UV_NAME
    material.node_tree.links.new(node.outputs['UV'], texture.inputs['Vector'])
    return hashlib.sha256(result.packed_file.data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--source-inputs', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--strength', type=float, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    if not 0. < args.strength <= 1.:
        parser.error('--strength must be above 0 and at most 1')
    source, inputs, output = ((ROOT / arg).resolve() for arg in (args.source, args.source_inputs, args.out))
    if not output.is_relative_to(ROOT) or output.exists():
        parser.error('--out must name a new directory within this worktree')
    records = json.loads((inputs / 'form_inputs.json').read_text(encoding='utf-8'))
    light, shade = original_palette(ROOT / 'repro/baiqi_source/head_layers/hair_back.png')
    output.mkdir(parents=True)
    report = {}
    for form in FORMS:
        path = source / f'BaiQi_CC0_{form}.blend'
        digest = fingerprint(path)
        assert digest == records[form]['source_sha256']
        bpy.ops.wm.open_mainfile(filepath=str(path))
        scene = bpy.context.scene
        material = bpy.data.materials[MATERIAL]
        locks = [bpy.data.objects[f'{CLUMP_PREFIX}{index}'] for index in range(23)]
        users = [obj for obj in scene.objects if obj.type == 'MESH' and material in list(obj.data.materials)]
        assert set(locks) <= set(users)
        protected = {obj: mesh_fingerprint(obj) for obj in scene.objects if obj.type == 'MESH' and obj not in users}
        assert protected[bpy.data.objects['Body']] == records[form]['body_sha256']
        armature = bpy.data.objects['Armature']
        skeleton = rest_signature(armature)
        image_hash = apply_pigment(locks, users, material, light, shade, args.strength)
        assert all(mesh_fingerprint(obj) == value for obj, value in protected.items())
        assert skeleton == rest_signature(armature)
        target = output / path.name
        bpy.ops.wm.save_as_mainfile(filepath=str(target))
        report[form] = {
            'source_sha256': digest, 'candidate_sha256': fingerprint(target),
            'head_sha256': protected[bpy.data.objects[HEAD]],
            'body_sha256': protected[bpy.data.objects['Body']],
            'strength': args.strength, 'source_light_srgb': light.tolist(), 'source_shade_srgb': shade.tolist(),
            'rear_hair_albedo_sha256': image_hash,
        }
    (output / 'rear_hair_pigment.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
