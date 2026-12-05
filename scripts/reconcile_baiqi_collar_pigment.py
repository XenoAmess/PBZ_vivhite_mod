"""Match the two exposed neck overlaps to the existing bridge color."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from apply_baiqi_neck_pigment import HIGH_Z, LOW_Z, NECK
from baiqi_neck_rear_pigment import smoothstep
from export_baiqi_game_forms import first_texture, isolate_skin
from fit_baiqi_cc0_wardrobe import rest_signature
from lock_baiqi_cc0_body import mesh_fingerprint
from refine_baiqi_face_lighting import fingerprint


def image_pixels(image):
    width, height = image.size
    values = np.empty(width * height * image.channels, dtype=np.float32)
    image.pixels.foreach_get(values)
    return values.reshape(height, width, image.channels)


def blend_linear(a, b, w):
    def linear(rgb):
        return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)

    value = linear(a) * (1. - w) + linear(b) * w
    return np.where(value <= .0031308, value * 12.92, 1.055 * value ** (1 / 2.4) - .055)


def sampled_triangles(mesh, width, height):
    mesh.calc_loop_triangles()
    coordinates = np.array([tuple(vertex.co) for vertex in mesh.vertices])
    uvs = np.array([tuple(uv.vector) for uv in mesh.uv_layers.active.uv])
    uvs = uvs * (width, height) - .5
    for triangle in mesh.loop_triangles:
        points = coordinates[list(triangle.vertices)]
        uv = uvs[list(triangle.loops)]
        low = np.maximum(0, np.ceil(uv.min(axis=0)).astype(int))
        high = np.minimum((width-1, height-1), np.floor(uv.max(axis=0)).astype(int))
        if np.any(low > high):
            continue
        a, b, c = uv
        e1, e2 = b - a, c - a
        determinant = e1[0] * e2[1] - e1[1] * e2[0]
        if abs(determinant) < 1e-6:
            continue
        y, x = np.mgrid[low[1]:high[1]+1, low[0]:high[0]+1]
        dx, dy = x - a[0], y - a[1]
        u = (dx * e2[1] - dy * e2[0]) / determinant
        v = (e1[0] * dy - e1[1] * dx) / determinant
        weights = np.stack((1. - u - v, u, v), axis=-1)
        covered = weights.min(axis=-1) >= -.000004
        barycentric = weights[covered]
        yield (y[covered], x[covered]), barycentric @ points, triangle, barycentric


def collar_mask(x, y, z):
    return (smoothstep((1. - np.abs(np.abs(x) - .046) / .016) / .58)
            * smoothstep((1. - np.abs(y + .023) / .017) / .65)
            * smoothstep((z - 1.311) / .011))


def edit_pixels(mesh, original, bridge):
    height, width = original.shape[:2]
    weights = np.zeros((height, width), dtype=np.float32)
    protected = np.zeros((height, width), dtype=bool)
    result = original.copy()
    for pixels, points, _, _ in sampled_triangles(mesh, width, height):
        x, y, z = points.T
        mask = collar_mask(x, y, z)
        protected[pixels] |= mask == 0.
        update = mask > weights[pixels]
        rows, cols = (component[update] for component in pixels)
        if not len(rows):
            continue
        weights[rows, cols] = mask[update]
        u = (np.arctan2(y[update] + .010, x[update] - .000255) / math.tau) % 1.
        v = np.clip((z[update] - LOW_Z) / (HIGH_Z - LOW_Z), 0., 1.)
        bridge_y = np.rint(v * (bridge.shape[0] - 1)).astype(int)
        bridge_x = np.rint(u * (bridge.shape[1] - 1)).astype(int)
        rgb = blend_linear(original[rows, cols, :3], bridge[bridge_y, bridge_x, :3], mask[update, None])
        result[rows, cols, :3] = np.rint(rgb * 255.) / 255.
    changes = np.any(np.rint(original * 255.) != np.rint(result * 255.), axis=2)
    assert changes.any() and not (changes & protected).any(), 'Collar mask overlaps other body texels'
    assert np.array_equal(original[..., 3], result[..., 3])
    return result, int(changes.sum())


def blend_overlap(body, bridge):
    material = next(item for item in body.data.materials if item.name.endswith('_SKIN'))
    texture = first_texture(material)
    original = texture.image
    duplicate = body.copy()
    duplicate.data = body.data.copy()
    bpy.context.scene.collection.objects.link(duplicate)
    isolate_skin(duplicate)
    pixels, count = edit_pixels(duplicate.data, image_pixels(original), bridge)
    mesh = duplicate.data
    bpy.data.objects.remove(duplicate, do_unlink=True)
    bpy.data.meshes.remove(mesh)
    width, height = original.size
    edited = bpy.data.images.new('BaiQi lower collar overlap albedo', width=width, height=height, alpha=True)
    edited.colorspace_settings.name = original.colorspace_settings.name
    edited.alpha_mode = original.alpha_mode
    edited.pixels.foreach_set(pixels.ravel())
    edited.pack()
    texture.image = edited
    return {'changed_body_albedo_texels': count, 'packed_color_sha256': hashlib.sha256(edited.packed_file.data).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--source-inputs', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    source, inputs, out = ((ROOT / path).resolve() for path in (args.source, args.source_inputs, args.out))
    assert out.is_relative_to(ROOT) and not out.exists()
    records = json.loads((inputs / 'form_inputs.json').read_text(encoding='utf-8'))
    neck_name = 'T_BaiQiNative_' + hashlib.sha256(NECK.encode()).hexdigest()[:14] + '.png'
    neck_image = bpy.data.images.load(str(inputs / 'native_textures' / neck_name))
    bridge = image_pixels(neck_image)
    bpy.data.images.remove(neck_image)
    out.mkdir(parents=True)
    report = {}
    for form in ('coat_on', 'coat_off'):
        original = source / f'BaiQi_CC0_{form}.blend'
        source_hash = fingerprint(original)
        assert source_hash == records[form]['source_sha256']
        bpy.ops.wm.open_mainfile(filepath=str(original))
        body, armature = (bpy.data.objects[name] for name in ('Body', 'Armature'))
        geometry = {obj: mesh_fingerprint(obj) for obj in bpy.context.scene.objects if obj.type == 'MESH'}
        assert geometry[body] == records[form]['body_sha256']
        skeleton = rest_signature(armature)
        changes = blend_overlap(body, bridge)
        assert all(mesh_fingerprint(obj) == value for obj, value in geometry.items())
        assert rest_signature(armature) == skeleton
        result = out / original.name
        bpy.ops.wm.save_as_mainfile(filepath=str(result))
        report[form] = {'source_sha256': source_hash, 'candidate_sha256': fingerprint(result), **changes}
    (out / 'collar_pigment.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(report, flush=True)


if __name__ == '__main__':
    main()
