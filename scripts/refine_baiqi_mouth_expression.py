"""Lift one corner of the closed BaiQi mouth without shifting the art off its crease."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from export_baiqi_game_forms import game_uv
from fit_baiqi_cc0_wardrobe import rest_signature
from lock_baiqi_cc0_body import mesh_fingerprint
from refine_baiqi_face_lighting import HEAD, fingerprint


FACE = 'BaiQi original face appearance'
FORMS = ('coat_on', 'coat_off')


def smoothstep(value):
    t = np.clip(value, 0., 1.)
    return t * t * (3. - 2. * t)


def connected_vertices(mesh, seed):
    neighbors = defaultdict(list)
    for edge in mesh.edges:
        a, b = edge.vertices
        neighbors[a].append(b)
        neighbors[b].append(a)
    seen = {seed}
    pending = [seed]
    while pending:
        for neighbor in neighbors[pending.pop()]:
            if neighbor not in seen:
                seen.add(neighbor)
                pending.append(neighbor)
    return seen


def source_coordinates(mesh):
    projected = mesh.copy()
    game_uv(projected)
    slot = projected.materials.find(FACE)
    assert slot >= 0
    uv = projected.uv_layers.active.uv
    coordinates = {}
    for face in projected.polygons:
        if face.material_index == slot:
            for vertex, loop in zip(face.vertices, face.loop_indices, strict=True):
                u, v = uv[loop].vector
                coordinates[vertex] = (u * 880., (1. - v) * 800.)
    bpy.data.meshes.remove(projected)
    return coordinates


def face_depth_basis(xy):
    x = (xy[:, 0] - 439.) / 50.
    y = (xy[:, 1] - 534.) / 25.
    return np.column_stack((np.ones(len(x)), x, y, x*x, x*y, y*y, x**3, x*x*y, x*y*y, y**3))


def apply_expression(head, lift, width_growth, line_thickening):
    mesh = head.data
    assert not mesh.shape_keys, 'This expression is authored on the neutral head mesh.'
    coordinates = source_coordinates(mesh)
    vertices = mesh.vertices
    seed = max((vertex for vertex, (x, y) in coordinates.items()
                if 433. < x < 445. and 529. < y < 538.), key=lambda index: vertices[index].co.y)
    front = connected_vertices(mesh, seed)
    indices = [index for index, (x, y) in coordinates.items()
               if index in front and 398. < x < 475. and 522. < y < 554.]
    xy = np.array([coordinates[index] for index in indices])
    x, y = xy.T
    points = np.array([tuple(vertices[index].co) for index in indices])
    fit = np.column_stack((x, y, np.ones(len(x))))
    plane = np.linalg.lstsq(fit, points[:, [0, 2]], rcond=None)[0]
    assert np.max(np.abs(fit @ plane - points[:, [0, 2]])) < 1e-6

    # Follow the rising end of Mouth2 and taper back into the stationary skin
    # above and below the lips. The UVs and the sculpted crease travel together.
    corner = smoothstep((x - 437.) / 24.) * smoothstep((482. - x) / 20.)
    other = smoothstep((435. - x) / 18.) * smoothstep((x - 400.) / 16.)
    vertical = smoothstep((y - 522.) / 11.) * smoothstep((554. - y) / 18.)
    across = smoothstep((x - 398.) / 14.) * smoothstep((475. - x) / 9.)
    # Stretch the original line around the same curve used to sculpt its crease.
    # The stretch fades by the outer lips, so it runs out before the cheeks.
    crease = 534.1 - .56 * ((x - 439.) / 27.)**2
    distance = y - crease
    band = smoothstep((7. - np.abs(distance)) / 5.5)
    spread = width_growth * (x - 439.)
    thickening = line_thickening * distance * band
    horizontal = lift * (.24 * corner - .10 * other) + spread
    upwards = -lift * (corner + .10 * other) + thickening
    shift = (vertical * across)[:, None] * np.column_stack((horizontal, upwards))
    # Move along the cheek slope so the taper does not leave a ridge beyond
    # the mouth corner. Fit that slope from skin samples away from the lips.
    samples = {index: (u, v) for index, (u, v) in coordinates.items()
               if index in front and 388. < u < 492. and 511. < v < 561.
               and (u < 406. or u > 470. or v < 524. or v > 546.)}
    depths = np.array([vertices[index].co.y for index in samples])
    depth_fit = np.linalg.lstsq(face_depth_basis(np.array(list(samples.values()))), depths, rcond=None)[0]
    depth_shift = (face_depth_basis(xy + shift) - face_depth_basis(xy)) @ depth_fit
    plane_shift = shift @ plane[:2]
    moves = np.column_stack((plane_shift[:, 0], depth_shift, plane_shift[:, 1]))
    changed = {index: shift for index, shift in zip(indices, moves, strict=True) if np.linalg.norm(shift) > 1e-8}
    assert changed
    deform = head.vertex_groups['J_Bip_C_Head'].index
    for index in changed:
        assert [(g.group, g.weight) for g in vertices[index].groups if g.weight > 0.] == [(deform, 1.)]

    affected = [p for p in mesh.polygons if any(index in changed for index in p.vertices)]
    old_normals = [face.normal.copy() for face in affected]
    for index, (dx, dy, dz) in changed.items():
        vertices[index].co.x += dx
        vertices[index].co.y += dy
        vertices[index].co.z += dz
    mesh.update()
    normal_agreement = min(face.normal.dot(before) for face, before in zip(affected, old_normals, strict=True))
    assert normal_agreement > .6, f'Mouth face normal agreement fell to {normal_agreement:.3f}'

    slot = mesh.materials.find(FACE)
    inner = [tuple(face.vertices) for face in mesh.polygons
             if face.material_index == slot and face.vertices[0] not in front]
    assert inner
    geometry = [vertex.co for vertex in vertices]
    mouth = BVHTree.FromPolygons(geometry, [tuple(face.vertices) for face in affected])
    inside = BVHTree.FromPolygons(geometry, inner)
    contacts = len(mouth.overlap(inside))
    assert contacts == 0, f'{contacts} intersections with disconnected mouth geometry'
    return {'corner_lift_atlas_px': lift, 'width_growth': width_growth, 'line_thickening': line_thickening,
            'moved_vertices': len(changed), 'affected_faces': len(affected),
            'max_displacement_mm': float(np.linalg.norm(moves, axis=1).max() * 1000.),
            'min_face_normal_cosine': normal_agreement, 'inner_surface_contacts': contacts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True, help='Extracted BaiQi 103 model archive.')
    parser.add_argument('--out', type=Path, required=True, help='New candidate directory.')
    parser.add_argument('--lift', type=float, required=True, help='Corner lift in original atlas pixels.')
    parser.add_argument('--width-growth', type=float, default=0., help='Fractional increase in the width of the lips.')
    parser.add_argument('--line-thickening', type=float, default=0., help='Fractional increase around the lip crease.')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    if not math.isfinite(args.lift) or not 0. < args.lift <= 5.:
        parser.error('--lift must be above 0 and at most 5')
    if not 0. <= args.width_growth <= .2 or not 0. <= args.line_thickening <= .4:
        parser.error('--width-growth ranges from 0 to .2 and --line-thickening from 0 to .4')
    source, output = ((ROOT / arg).resolve() for arg in (args.archive, args.out))
    if output == source or not output.is_relative_to(ROOT) or output.exists():
        parser.error('--out must name a new directory within this worktree')
    archive = json.loads((source / 'manifest.json').read_text(encoding='utf-8'))
    assert archive['version'] == '103'
    output.mkdir(parents=True)
    report = {}
    for form in FORMS:
        name = f'BaiQi_CC0_{form}.blend'
        relative = f'blender/{name}'
        path = source / relative
        source_hash = fingerprint(path)
        assert source_hash == archive['files'][relative]['sha256']
        bpy.ops.wm.open_mainfile(filepath=str(path))
        head, body, rig = (bpy.data.objects[name] for name in (HEAD, 'Body', 'Armature'))
        protected = {obj: mesh_fingerprint(obj) for obj in bpy.context.scene.objects
                     if obj.type == 'MESH' and obj != head}
        assert protected[body] == body['baiqi_cc0_geometry_sha256']
        head_before = mesh_fingerprint(head)
        rest = rest_signature(rig)
        outcome = apply_expression(head, args.lift, args.width_growth, args.line_thickening)
        assert all(mesh_fingerprint(obj) == expected for obj, expected in protected.items())
        assert rest_signature(rig) == rest
        target = output / name
        bpy.ops.wm.save_as_mainfile(filepath=str(target))
        report[form] = {'source_sha256': source_hash, 'candidate_sha256': fingerprint(target),
                        'head_before_sha256': head_before, 'head_after_sha256': mesh_fingerprint(head),
                        'cc0_body_sha256': protected[body], **outcome}
    (output / 'mouth_expression.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
