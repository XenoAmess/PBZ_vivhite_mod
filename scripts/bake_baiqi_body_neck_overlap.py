"""Bake a tangent-space normal transition only where the body and neck bridge overlap."""
import argparse
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from apply_baiqi_neck_pigment import NECK
from export_baiqi_game_forms import isolate_skin
from match_baiqi_neck_normals import save_bridge_map
from reconcile_baiqi_collar_pigment import collar_mask, sampled_triangles
from refine_baiqi_face_lighting import HEAD


def bridge_sampler(mesh):
    mesh.calc_loop_triangles()
    positions = [vertex.co.copy() for vertex in mesh.vertices]
    slot = mesh.materials.find(NECK)
    triangles = [triangle for triangle in mesh.loop_triangles if triangle.material_index == slot]
    corners = [triangle.vertices[:] for triangle in triangles]
    surface = BVHTree.FromPolygons(positions, corners, all_triangles=True)
    basis = (Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))

    def sample(point):
        center = Vector((.000255, -.010, point[2]))
        outward = (Vector(point) - center).normalized()
        hit, _, index, _ = surface.ray_cast(center + .12 * outward, -outward, .115)
        if hit is None:
            return None
        weights = barycentric_transform(hit, *(positions[i] for i in corners[index]), *basis)
        normals = [mesh.corner_normals[i].vector for i in triangles[index].loops]
        value = sum((weight * normal for weight, normal in zip(weights, normals, strict=True)), Vector())
        return np.asarray(value.normalized())

    return sample


def normalized(values):
    return values / np.maximum(1e-7, np.linalg.norm(values, axis=1, keepdims=True))


def bake(body, neck):
    size = 2048
    body.calc_tangents(uvmap=body.uv_layers.active.name)
    normal = np.array([tuple(item.vector) for item in body.corner_normals])
    tangent = np.array([tuple(loop.tangent) for loop in body.loops])
    signs = np.array([loop.bitangent_sign for loop in body.loops])
    sample = bridge_sampler(neck)
    flat = np.zeros((size, size, 3), dtype=np.float32)
    flat[..., 2] = 1.
    weight = np.zeros((size, size), dtype=np.float32)
    protected = np.zeros((size, size), dtype=bool)
    for pixels, points, triangle, coordinates in sampled_triangles(body, size, size):
        mask = collar_mask(*points.T)
        protected[pixels] |= mask == 0.
        inside = mask > weight[pixels]
        if not inside.any():
            continue
        y, x = (axis[inside] for axis in pixels)
        weight[y, x] = mask[inside]
        loops = list(triangle.loops)
        barycentric = coordinates[inside]
        n = normalized(barycentric @ normal[loops])
        t = barycentric @ tangent[loops]
        t = normalized(t - np.sum(n * t, axis=1, keepdims=True) * n)
        b = -np.cross(n, t) * np.sign(barycentric @ signs[loops])[:, None]
        for i, point in enumerate(points[inside]):
            desired = sample(point)
            if desired is None or float(desired @ n[i]) <= .62:
                continue
            delta = weight[y[i], x[i]] * np.array((desired @ t[i], desired @ b[i]))
            flat[y[i], x[i]] = (*delta, np.sqrt(max(0., 1. - np.dot(delta, delta))))
    rgb = np.rint((flat * .5 + .5) * 255.).astype(np.uint8)
    changed = np.any(rgb != (128, 128, 255), axis=2)
    assert changed.any() and not changed[protected].any()
    return rgb, int(changed.sum())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    source, output = ((ROOT / arg).resolve() for arg in (args.candidate, args.out))
    assert output.is_relative_to(ROOT) and not output.exists()
    bpy.ops.wm.open_mainfile(filepath=str(source))
    body = bpy.data.objects['Body']
    isolate_skin(body)
    rgb, changes = bake(body.data, bpy.data.objects[HEAD].data)
    output.parent.mkdir(parents=True, exist_ok=True)
    save_bridge_map(output, rgb)
    print('BAIQI_BODY_NECK_OVERLAP_NORMAL', changes, flush=True)


if __name__ == '__main__':
    main()
