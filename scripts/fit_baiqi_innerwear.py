"""Wrap the 44 inner outfit around the fitted female body in both forms."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from baiqi_mesh_clip import clip_mesh

parser = argparse.ArgumentParser()
parser.add_argument('--candidate', required=True)
parser.add_argument('--before-fit', required=True)
parser.add_argument('--output', required=True)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
candidate = ROOT / args.candidate
output = ROOT / args.output
output.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(candidate))

body = bpy.data.objects['BaiQi_FemaleFoundation']
rig = body.parent

# Keep the wrap's ray targets on the torso, away from the moving arms.
mesh = body.data
mesh.calc_loop_triangles()
coordinates = [vertex.co.copy() for vertex in mesh.vertices]
triangles = [tuple(tri.vertices) for tri in mesh.loop_triangles
             if all(abs(coordinates[index].x) < 19 and 121 < coordinates[index].z < 148 for index in tri.vertices)]
tree = BVHTree.FromPolygons(coordinates, triangles, all_triangles=True)
blouse = bpy.data.objects['BaiQi fitted white blouse']


def corset_top(front_direction):
    return 136.75 - 3.4 * max(0.0, front_direction) ** 2


def above_corset(point):
    forward = 5 - point.y
    distance = math.hypot(point.x, forward)
    return point.z - corset_top(forward / distance if distance > .001 else 0) + .75


# Retain a short underlap. The original white shirt extended several rows
# below the fitted wrap and left overlapping surfaces at the waist.
clip_mesh(blouse, above_corset)
blouse_tree = BVHTree.FromPolygons([vertex.co for vertex in blouse.data.vertices], [face.vertices[:] for face in blouse.data.polygons])
blouse_back = bpy.data.materials.new('BaiQi white blouse rear cloth')
blouse_back.use_nodes = True
white = blouse_back.node_tree.nodes['Principled BSDF']
white.inputs['Base Color'].default_value = (.78, .80, .84, 1)
white.inputs['Roughness'].default_value = .85
blouse.data.materials.append(blouse_back)
for face in blouse.data.polygons:
    if face.center.y > 4.5 and face.normal.y > .1:
        face.material_index = len(blouse.data.materials) - 1
weights_by_vertex = [
    {body.vertex_groups[group.group].name: group.weight for group in vertex.groups}
    for vertex in mesh.vertices
]
girdle = bpy.data.objects['BaiQi navy gold laced girdle']
original_material = girdle.data.materials[0]
front = original_material.copy()
front.name = 'BaiQi fitted corset source lacing'
nodes = front.node_tree.nodes
links = front.node_tree.links
shader = nodes['Principled BSDF']
texture = next(node for node in nodes if node.type == 'TEX_IMAGE')
for connection in list(shader.inputs['Alpha'].links):
    links.remove(connection)
shader.inputs['Alpha'].default_value = 1
mix = nodes.new('ShaderNodeMixRGB')
navy = (.023, .042, .13, 1)
mix.inputs[1].default_value = navy
links.new(texture.outputs['Alpha'], mix.inputs[0])
links.new(texture.outputs['Color'], mix.inputs[2])
links.new(mix.outputs[0], shader.inputs['Base Color'])
back = bpy.data.materials.new('BaiQi fitted corset rear cloth')
back.use_nodes = True
back.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = navy
back.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .82

scale = 195 / 1607
rows, columns = 30, 96
positions, weights, texcoords, faces = [], [], [], []
for row, fraction in enumerate(np.linspace(0, 1, rows)):
    for column in range(columns):
        theta = column * math.tau / columns
        radial = Vector((math.sin(theta), -math.cos(theta), 0))
        # Dip below the bust in front, while following the side and back waist.
        # The source texture spans a different vertical range from the 3D body.
        top = 136.75 - 3.4 * max(0.0, math.cos(theta)) ** 2
        height = 125.75 + float(fraction) * (top - 125.75)
        source_height = 125.75 + float(fraction) * (141.25 - 125.75)
        centre = Vector((0, 5, height))
        hit, _, face, _ = tree.ray_cast(centre, radial, 24)
        assert hit is not None, (float(height), column)
        outer_points = [hit]
        origin = centre + radial * 24
        blouse_hit, _, _, _ = blouse_tree.ray_cast(origin, -radial, 24)
        if blouse_hit is not None:
            outer_points.append(blouse_hit)
        shell = max(outer_points, key=lambda point: (point - centre).dot(radial))
        clearance = .55 + .16 * (1 - math.cos(theta))
        positions.append(shell + clearance * radial)
        a, b, c = triangles[face]
        barycentric = barycentric_transform(hit, coordinates[a], coordinates[b], coordinates[c], Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
        skin = {}
        for index, fraction in zip((a, b, c), barycentric):
            for bone, weight in weights_by_vertex[index].items():
                skin[bone] = skin.get(bone, 0) + max(0, fraction) * weight
        total = sum(skin.values())
        weights.append({bone: weight / total for bone, weight in skin.items() if weight / total > 1e-8})
        source_half_width = np.interp(source_height, [125.75, 128, 134, 141.25], [101, 93, 78, 73])
        texcoords.append(((694.5 + math.sin(theta) * source_half_width) / 1400, 1 - (600 - (source_height - 165.35) / scale) / 2200))
        if row < rows - 1:
            first = row * columns + column
            following = row * columns + (column + 1) % columns
            faces.append((first, following, following + columns, first + columns))

wrap = bpy.data.meshes.new('BaiQi fitted inner corset wrap')
wrap.from_pydata(positions, [], faces)
wrap.materials.append(front)
wrap.materials.append(back)
uv = wrap.uv_layers.new(name='BaiQiCanvas')
for face in wrap.polygons:
    face.use_smooth = True
    theta = (face.index % columns + .5) * math.tau / columns
    face.material_index = 0 if math.cos(theta) > .12 else 1
    for index in face.loop_indices:
        uv.data[index].uv = texcoords[wrap.loops[index].vertex_index]

wrap_obj = bpy.data.objects.new(wrap.name, wrap)
bpy.context.scene.collection.objects.link(wrap_obj)
wrap_obj.parent = rig
for name in sorted({name for skin in weights for name in skin}):
    wrap_obj.vertex_groups.new(name=name)
for index, skin in enumerate(weights):
    for name, value in skin.items():
        wrap_obj.vertex_groups[name].add([index], value, 'REPLACE')
bind = wrap_obj.modifiers.new('Native adult linear skin', 'ARMATURE')
bind.object = rig
thickness = wrap_obj.modifiers.new('Textile thickness', 'SOLIDIFY')
thickness.thickness = .10
wrap_obj['baiqi_source_parts'] = json.dumps(['Part29', 'Part30'])

blouse_uv = blouse.data.uv_layers['BaiQiCanvas']
for loop in blouse.data.loops:
    z = blouse.data.vertices[loop.vertex_index].co.z
    source_z = 158 + (min(158, z) - 158) * .70 if z < 158 else z
    blouse_uv.data[loop.index].uv.y = 1 - (600 - (source_z - 165.35) / scale) / 2200

# Preserve the two small original ribbon ends below the new waist wrap.
clip_mesh(girdle, lambda point: 126.0 - point.z)
girdle.name = 'BaiQi lacing ends and waist stones'

# Fit the collar on the front of the upper body. Restrict the search to the
# front half so vertices near the arm hole do not jump to the back surface.
collar = bpy.data.objects['BaiQi shirt_collar']
with bpy.data.libraries.load(str(ROOT / args.before_fit), link=False) as (source, dest):
    dest.meshes = [collar.data.name]
old_collar = dest.meshes[0]
assert len(old_collar.vertices) == len(collar.data.vertices)
body_tree = BVHTree.FromPolygons(coordinates, [face.vertices[:] for face in mesh.polygons])


def front_y(x, height):
    origin = Vector((x, -35, height))
    hits = [bvh.ray_cast(origin, Vector((0, 1, 0)), 40)[0] for bvh in (body_tree, blouse_tree)]
    return min((hit.y for hit in hits if hit is not None), default=None)


for vertex, old in zip(collar.data.vertices, old_collar.vertices):
    point = old.co.copy()
    point.x *= .92
    fitted = front_y(point.x, point.z)
    if fitted is None:
        centre = front_y(0, point.z)
        if centre is None:
            centre = 1.0
        fitted = centre + 1.5
    point.y = fitted - .75
    vertex.co = point
bm = bmesh.new()
bm.from_mesh(collar.data)
for _ in range(7):
    relaxed = {
        vertex: .45 * vertex.co.y + .55 * sum(edge.other_vert(vertex).co.y for edge in vertex.link_edges) / len(vertex.link_edges)
        for vertex in bm.verts if vertex.link_edges
    }
    for vertex, value in relaxed.items():
        vertex.co.y = value
bm.to_mesh(collar.data)
bm.free()
collar.data.update()
bpy.data.meshes.remove(old_collar)

path = output / 'BaiQi_Assembly.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(path))
report = {
    'model_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
    'parent_model': args.candidate,
    'fitting_reference': 'Original Live2D E-Body-Coat.exp3 (catalog item 44)',
    'corset_vertex_count': len(positions),
    'corset_clearance_cm_above_body_or_blouse': [.55, .87],
    'collar': 'continuous original contour fit to front torso depth and smoothed',
    'status': 'review_both_coat_forms',
}
(output / 'innerwear_fit_report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print('BAIQI_INNERWEAR_FITTED', len(positions), 'body-supported waist vertices')
