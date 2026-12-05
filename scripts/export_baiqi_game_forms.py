"""Prepare adult-only skeletal-mesh inputs for the two fitted BaiQi forms."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'tools/blender_libs'),
                str(ROOT / 'vendor/UEFormat/plugins/blender')]

from baiqi_artwork_shadow import CROWN_RELIEF_MATERIAL, CROWN_RELIEF_PROPERTY
from baiqi_mesh_clip import clip_mesh
from apply_baiqi_neck_pigment import HIGH_Z, LOW_Z, NECK, NECK_MARKER, NECK_NORMAL_MAP_MARKER
from baiqi_neck_rear_pigment import REAR_PIGMENT_STRENGTH
from finish_baiqi_surfaces import EXPORT_THICKNESS
from fit_baiqi_cc0_wardrobe import rest_signature, smoothstep
from io_scene_ueformat.importer.import_context import UEFormatImport
from io_scene_ueformat.options import UEModelOptions
from lock_baiqi_cc0_body import mesh_fingerprint
from probe_baiqi_native_bridge import add_branch, NECK_CARRIER


def isolate_skin(obj):
    if obj.data.shape_keys:
        obj.shape_key_clear()
    skin = next(index for index, material in enumerate(obj.data.materials) if material.name.endswith('_SKIN'))
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    bmesh.ops.delete(mesh, geom=[face for face in mesh.faces if face.material_index != skin], context='FACES')
    mesh.to_mesh(obj.data)
    mesh.free()
    clip_mesh(obj, lambda p: 1.330 - p.z)
    material = obj.data.materials[skin]
    obj.data.materials.clear()
    obj.data.materials.append(material)


def fit_lower_wardrobe(mesh, name, *, shoe_seam_clearance=False):
    if name in ('Body', 'BaiQi charcoal thigh-high stockings'):
        # This outfit keeps its shoes in both forms. Remove fully covered forefoot faces.
        work = bmesh.new()
        work.from_mesh(mesh)
        covered = [face for face in work.faces
                   if all(v.co.y > .074 and v.co.z < .070 for v in face.verts)
                   or (shoe_seam_clearance and all(abs(v.co.x) < .036 and .026 < v.co.y < .092
                                                  and v.co.z < .057 for v in face.verts))]
        assert covered, name
        bmesh.ops.delete(work, geom=covered, context='FACES')
        work.to_mesh(mesh)
        work.free()
    elif name == 'BaiQi midnight blue shoes':
        normals = [vertex.normal.copy() for vertex in mesh.vertices]
        for vertex, normal in zip(mesh.vertices, normals):
            x, y, z = vertex.co
            medial_toe = math.sqrt(((abs(x) - .025) / .037) ** 2 + ((y - .092) / .050) ** 2 + ((z - .047) / .036) ** 2)
            lateral_upper = math.sqrt(((abs(x) - .085) / .030) ** 2 + ((y - .050) / .036) ** 2 + ((z - .050) / .032) ** 2)
            medial_heel = math.sqrt(((abs(x) - .012) / .024) ** 2 + ((y + .037) / .024) ** 2 + ((z - .038) / .028) ** 2)
            upper = smoothstep((z - .022) / .021) * (1. - smoothstep((z - .064) / .017))
            fit = max(.005 * smoothstep((1. - medial_toe) / .72),
                      .0042 * smoothstep((1. - lateral_upper) / .70),
                      .00165 * smoothstep((1. - medial_heel) / .75))
            normal.z = max(0., normal.z)
            vertex.co += max(.00050 * upper, smoothstep((z - .022) / .019) * fit) * normal
    elif name == 'BaiQi fitted navy waist wrap':
        normals = [vertex.normal.copy() for vertex in mesh.vertices]
        for vertex, normal in zip(mesh.vertices, normals):
            z = vertex.co.z
            weight = smoothstep((z - .972) / .018) * (1. - smoothstep((z - 1.006) / .021))
            normal.z = 0.
            vertex.co += .0038 * weight * normal
    else:
        return
    mesh.update()


def fit_lower_lapels(mesh):
    # Fit the lower lapels along the surface, including the corner that crosses the lifting skirt.
    for vertex in mesh.vertices:
        x, y, z = vertex.co
        distance = math.sqrt(((abs(x) - .129) / .030) ** 2 + ((y - .0655) / .037) ** 2
                             + ((z - .9725) / .039) ** 2)
        weight = smoothstep((1. - distance) / .65)
        corner_distance = math.sqrt(((abs(x) - .1195) / .026) ** 2 + ((y - .086) / .027) ** 2
                                    + ((z - .981) / .033) ** 2)
        corner_weight = smoothstep((1. - corner_distance) / .66)
        hem_normal = Vector((math.copysign(.84, x), .22, .49))
        corner_normal = Vector((math.copysign(.68, x), .59, .435))
        direction = hem_normal.lerp(corner_normal, corner_weight).normalized()
        fold_distance = math.sqrt(((abs(x) - .135) / .032) ** 2 + ((y - .0595) / .041) ** 2
                                  + ((z - .970) / .037) ** 2)
        fold_weight = smoothstep((1. - fold_distance) / .63)
        vertex.co += max(.0046 * weight, .0064 * corner_weight, .0126 * fold_weight) * direction
    mesh.update()


def export_mesh(obj, native, names, mask_materials, support_skirt, separate_coat, *, conforming_masks=(),
                refine_fringe_tip=False, lower_wardrobe_clearance=False, shoe_seam_clearance=False,
                upper_coat_clearance=False):
    duplicate = obj.copy()
    duplicate.data = obj.data.copy()
    duplicate.name = obj.name + ' export'
    bpy.context.scene.collection.objects.link(duplicate)
    duplicate.hide_select = False
    duplicate.hide_set(False)
    world = duplicate.matrix_world.copy()
    duplicate.parent = None
    duplicate.matrix_world.identity()
    duplicate.data.transform(world, shape_keys=True)
    for modifier in list(duplicate.modifiers):
        if modifier.name != EXPORT_THICKNESS:
            duplicate.modifiers.remove(modifier)
    if obj.name == 'Body':
        isolate_skin(duplicate)
    if CROWN_RELIEF_PROPERTY in obj:
        assert len(duplicate.data.materials) == 1 and obj.name == 'BaiQi crown under hair', obj.name
        material = bpy.data.materials.get(CROWN_RELIEF_MATERIAL)
        if material is None:
            material = duplicate.data.materials[0].copy()
            material.name = CROWN_RELIEF_MATERIAL
        duplicate.data.materials[0] = material
    if separate_coat and obj.name == 'BaiQi open coat body':
        slot = duplicate.data.materials.find('BaiQi charcoal coat back')
        assert slot >= 0
        material = bpy.data.materials.get('BaiQi removable coat back')
        if material is None:
            material = duplicate.data.materials[slot].copy()
            material.name = 'BaiQi removable coat back'
        duplicate.data.materials[slot] = material
    if lower_wardrobe_clearance:
        fit_lower_wardrobe(duplicate.data, obj.name, shoe_seam_clearance=shoe_seam_clearance)
    if upper_coat_clearance and obj.name == 'BaiQi open coat body':
        fit_lower_lapels(duplicate.data)
    game_uv(duplicate.data)
    if len(duplicate.data.materials) == 1:
        material = duplicate.data.materials[0]
        if material.name in mask_materials:
            if refine_fringe_tip and material.name == 'BaiQi bob front appearance':
                subdivide_fringe_tip(duplicate.data)
            trim_texture_mask(duplicate, first_texture(material).image,
                              conform_edges=material.name in conforming_masks)
    if EXPORT_THICKNESS in duplicate.modifiers:
        bpy.context.view_layer.objects.active = duplicate
        assert bpy.ops.object.modifier_apply(modifier=EXPORT_THICKNESS) == {'FINISHED'}, duplicate.name
    if obj.name == 'BaiQi pleated skirt':
        merge_skirt_material(duplicate.data)
        if support_skirt:
            source_rig = next(mod.object for mod in obj.modifiers if mod.type == 'ARMATURE')
            add_skirt_leg_support(duplicate, source_rig)
    if obj.name == 'BaiQi restored authored head and face':
        if duplicate.data.materials[NECK].get(NECK_MARKER):
            neck_pigment_uv(duplicate.data)
        if duplicate.data.get(NECK_NORMAL_MAP_MARKER):
            # The editor uses the baked tangent map and the original mesh normals.
            bpy.context.view_layer.objects.active = duplicate
            assert bpy.ops.mesh.customdata_custom_splitnormals_clear() == {'FINISHED'}, duplicate.name
        junction_color(duplicate.data)
    duplicate.data.transform(Matrix.Rotation(math.pi, 4, 'Z') @ Matrix.Scale(100., 4), shape_keys=True)
    for group in list(duplicate.vertex_groups):
        if group.name not in names:
            raise ValueError(f'Unmapped bone group {group.name} on {obj.name}')
        group.name = names[group.name]
    duplicate.parent = native
    skinning = duplicate.modifiers.new('Original CC0 skin weights on deform branch', 'ARMATURE')
    skinning.object = native
    return duplicate


def add_skirt_leg_support(obj, rig):
    hips = obj.vertex_groups['J_Bip_C_Hips']
    thighs = [rig.data.bones[f'J_Bip_{side}_UpperLeg'] for side in ('L', 'R')]
    thigh_positions = sorted([(rig.matrix_world @ bone.head_local).x, bone.name] for bone in thighs)
    (low, low_name), (high, high_name) = thigh_positions
    groups = (obj.vertex_groups.new(name=low_name), obj.vertex_groups.new(name=high_name))
    hem = obj.data.attributes['BaiQi skirt hem lift weight'].data
    for vertex in obj.data.vertices:
        strength = .30 * hem[vertex.index].value
        if strength <= 1e-6:
            continue
        high_weight = smoothstep((vertex.co.x - low) / (high - low))
        hips.add([vertex.index], 1. - strength, 'REPLACE')
        for group, ratio in zip(groups, (1. - high_weight, high_weight)):
            if ratio * strength > 1e-6:
                group.add([vertex.index], ratio * strength, 'REPLACE')


def skirt_simulation_shell(skirt, *, refine_upper=False):
    """Derive a smooth Chaos surface from the pleated skirt and its export weights."""
    source_rows, source_columns = 25, 120
    shell_columns = 48
    rows = [*range(11), *range(12, source_rows, 2)] if refine_upper else [0, 1, 2, *range(4, source_rows, 2)]
    source = np.array([list(vertex.co) for vertex in skirt.data.vertices]).reshape(source_rows, source_columns, 3)
    smoothed = (source * 7 + sum((4 - abs(n)) * np.roll(source, n, axis=1)
                                  for n in (-3, -2, -1, 1, 2, 3))) / 19.
    vertices, faces = [], []
    for row in rows:
        for column in range(shell_columns):
            coordinate = column * source_columns / shell_columns
            first = int(coordinate)
            last = (first + 1) % source_columns
            blend = coordinate - first
            vertices.append(tuple(smoothed[row, first] * (1. - blend) + smoothed[row, last] * blend))
    for row in range(len(rows) - 1):
        for column in range(shell_columns):
            neighbor = (column + 1) % shell_columns
            a, b = (row * shell_columns + j for j in (column, neighbor))
            c, d = ((row + 1) * shell_columns + j for j in (neighbor, column))
            faces.extend(((a, b, c), (a, c, d)) if (row + column) % 2 else ((a, b, d), (b, c, d)))

    data = bpy.data.meshes.new('BaiQi smooth skirt shell')
    data.from_pydata(vertices, [], faces)
    data.update()
    material = bpy.data.materials.new('BaiQi invisible driver section cloth shell')
    material.diffuse_color = (0., 0., 0., 0.)
    data.materials.append(material)
    shell = bpy.data.objects.new('BaiQi cloth guide export', data)
    bpy.context.scene.collection.objects.link(shell)
    shell.parent = skirt.parent
    uv = data.uv_layers.new(name=skirt.data.uv_layers[0].name)
    for polygon in data.polygons:
        polygon.use_smooth = True
        for loop in polygon.loop_indices:
            row, column = divmod(data.loops[loop].vertex_index, shell_columns)
            uv.data[loop].uv = (column / shell_columns, row / (len(rows) - 1))

    groups = [shell.vertex_groups.new(name=group.name) for group in skirt.vertex_groups]
    for index in range(len(vertices)):
        row, column = divmod(index, shell_columns)
        coordinate = column * source_columns / shell_columns
        first = int(coordinate)
        blend = coordinate - first
        for endpoint, fraction in ((first, 1. - blend), ((first + 1) % source_columns, blend)):
            if not fraction:
                continue
            for group in skirt.data.vertices[rows[row] * source_columns + endpoint].groups:
                if group.weight > 0.:
                    groups[group.group].add([index], group.weight * fraction, 'ADD')
    modifier = shell.modifiers.new('Original CC0 skin weights on deform branch', 'ARMATURE')
    modifier.object = skirt.parent
    return shell


def refine_front_skirt_shell(shell):
    """Shorten simulation edges in the two front thigh contact bands."""
    graph = bmesh.new()
    graph.from_mesh(shell.data)
    edges = []
    for edge in graph.edges:
        x, y, z = (edge.verts[0].co + edge.verts[1].co) * .5
        if 5. < abs(x) < 12.5 and -y > 9. and 82.6 < z < 90.7:
            edges.append(edge)
    assert edges
    bmesh.ops.subdivide_edges(graph, edges=edges, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(graph, faces=[face for face in graph.faces if len(face.verts) > 3])
    graph.to_mesh(shell.data)
    graph.free()
    shell.data.update()


def front_skirt_backstop(shell):
    """Limit inward travel of the upper front skirt in component-space centimeters."""
    # The Unreal FBX importer reflects the Blender export mesh's Y axis.
    points = [(vertex.co.x, -vertex.co.y, vertex.co.z) for vertex in shell.data.vertices]
    pinned = [(x, y) for x, y, z in points if z > 97.75]
    center_x, center_y = (sum(values) / len(pinned) for values in zip(*pinned, strict=True))
    distances = []
    for x, y, z in points:
        front = (y - center_y) / max(.01, math.hypot(x - center_x, y - center_y))
        # Negative values turn off the backstop for this particle.
        depth = .20 + .60 * (1. - min(1., front / .68)) if front > .12 and 81.5 < z < 97.5 else -1.
        distances.append([x, y, z, depth])
    return {'distance': -1., 'radius': 6.2, 'axis': [center_x, center_y, 0.],
            'min_dot': .25, 'per_vertex': distances}


def weight_front_skirt_to_pelvis(shell):
    """Keep the two upper front panels from following the thigh into deep flexion."""
    hips = shell.vertex_groups['BaiQi_J_Bip_C_Hips']
    for vertex in shell.data.vertices:
        x, y, z = vertex.co
        # The shell is in centimeters. These falloffs cover the two measured contact patches.
        distance = math.sqrt(((abs(x) - 8.3) / 7.9) ** 2 + ((-y - 12.1) / 6.4) ** 2
                             + ((z - 88.55) / 6.7) ** 2)
        if distance >= 1.:
            continue
        amount = .68 * smoothstep((1. - distance) / .63)
        weights = {group.group: group.weight for group in vertex.groups}
        for index, weight in weights.items():
            if index != hips.index:
                shell.vertex_groups[index].add([vertex.index], weight * (1. - amount), 'REPLACE')
        hips.add([vertex.index], weights.get(hips.index, 0.) * (1. - amount) + amount, 'REPLACE')


def weight_lower_skirt_to_thighs(shell):
    """Let the lower front panels follow the thigh as the skirt lifts past the stocking."""
    hips = shell.vertex_groups['BaiQi_J_Bip_C_Hips']
    for vertex in shell.data.vertices:
        x, y, z = vertex.co
        distance = math.sqrt(((abs(x) - 8.2) / 6.5) ** 2 + ((-y - 15.7) / 6.4) ** 2
                             + ((z - 80.5) / 3.5) ** 2)
        if distance >= 1.:
            continue
        weights = {group.group: group.weight for group in vertex.groups}
        pelvis = weights.get(hips.index, 0.)
        thigh = sum(weight for index, weight in weights.items() if index != hips.index)
        if thigh <= 1.e-6 or pelvis <= 1.e-6:
            continue
        transfer = -.24 * smoothstep((1. - distance) / .65) * pelvis
        for index, weight in weights.items():
            if index != hips.index:
                shell.vertex_groups[index].add([vertex.index], weight * (1. - transfer / thigh), 'REPLACE')
        hips.add([vertex.index], pelvis + transfer, 'REPLACE')


def weight_skirt_stocking_band(shell):
    """Let the lower edge rise just ahead of the stockings during hip flexion."""
    thighs = {side: shell.vertex_groups[f'BaiQi_J_Bip_{side}_UpperLeg'] for side in ('L', 'R')}
    center = (8.3, 16.05, 79.85)
    width = (4.3, 3.2, 3.1)
    for vertex in shell.data.vertices:
        x, y, z = vertex.co
        # The two contact patches are in centimeters, with Y reflected at FBX import.
        distance = math.sqrt(sum(((value - origin) / radius) ** 2 for value, origin, radius in
                                 zip((abs(x), -y, z), center, width, strict=True)))
        if distance >= 1.:
            continue
        factor = .22 * smoothstep((1. - distance) / .66)
        thigh = thighs['L' if x > 0. else 'R']
        weights = {group.group: group.weight for group in vertex.groups}
        for index, weight in weights.items():
            if index != thigh.index:
                shell.vertex_groups[index].add([vertex.index], weight * (1. - factor), 'REPLACE')
        thigh.add([vertex.index], weights.get(thigh.index, 0.) * (1. - factor) + factor, 'REPLACE')


def subdivide_fringe_tip(mesh):
    """Sample the lower side locks more densely before cutting their alpha contours."""
    editable = bmesh.new()
    editable.from_mesh(mesh)
    uv = editable.loops.layers.uv.active

    def in_tip(loop):
        u, v = loop[uv].uv
        return 545. <= u * 880. <= 666. and 525. <= (1. - v) * 800. <= 625.

    edges = [edge for edge in editable.edges if any(in_tip(loop) for loop in edge.link_loops)]
    assert edges
    bmesh.ops.subdivide_edges(editable, edges=edges, cuts=1, use_grid_fill=True)
    editable.to_mesh(mesh)
    editable.free()


def trim_texture_mask(obj, image, *, conform_edges=False):
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    alpha = pixels.reshape(height, width, 4)[:, :, 3]

    def opacity(uv):
        x = min(width - 1, max(0., uv.x * width - .5))
        y = min(height - 1, max(0., uv.y * height - .5))
        col, row = int(x), int(y)
        right, upper = min(col + 1, width - 1), min(row + 1, height - 1)
        dx, dy = x - col, y - row
        return ((1 - dy) * ((1 - dx) * alpha[row, col] + dx * alpha[row, right]) +
                dy * ((1 - dx) * alpha[upper, col] + dx * alpha[upper, right])) - .25

    before = len(obj.data.polygons)
    clip_mesh(obj, opacity, texture_space=True, refine_edges=True, conform_edges=conform_edges)
    assert obj.data.polygons, f'Mask removed every polygon from {obj.name}'
    print('BAIQI_GEOMETRY_CUTOUT', obj.name, before, len(obj.data.polygons))


def merge_skirt_material(mesh):
    # A single closed section lets Chaos solve across the rear/front joins.
    # Earlier fittings sample the white fallback in the bottom-left texels.
    has_rear_atlas = mesh.materials[0].get('baiqi_skirt_rear_atlas', False)
    layer = mesh.uv_layers[0]
    for face in mesh.polygons:
        if face.material_index > 0:
            if not has_rear_atlas:
                for index in face.loop_indices:
                    layer.uv[index].vector = (.012, .012)
            face.material_index = 0
    for index in range(len(mesh.materials) - 1, 0, -1):
        mesh.materials.pop(index=index)


def first_texture(material):
    if material.use_nodes:
        return next((node for node in material.node_tree.nodes if node.type == 'TEX_IMAGE' and node.image), None)
    return None


def projected_uv(texture):
    scale = Vector((1., 1., 1.))
    offset = Vector((0., 0., 0.))
    node = texture.inputs['Vector'].links[0].from_node if texture.inputs['Vector'].is_linked else None
    while node is not None and node.type == 'VECT_MATH' and node.operation in {'ADD', 'MULTIPLY'}:
        adjustment = Vector(node.inputs[1].default_value)
        if node.operation == 'ADD':
            offset += scale * adjustment
        else:
            scale *= adjustment
        node = node.inputs[0].links[0].from_node if node.inputs[0].is_linked else None
    return (node.uv_map if node is not None and node.type == 'UVMAP' else None), scale, offset


def game_uv(mesh):
    if not mesh.uv_layers:
        return
    mapping = []
    for material in mesh.materials:
        node = first_texture(material)
        name, scale, offset = projected_uv(node) if node else (None, Vector((1, 1, 1)), Vector((0, 0, 0)))
        coordinates = mesh.uv_layers.get(name) if name else mesh.uv_layers[0]
        mapping.append((coordinates, scale, offset))
    values = [None] * len(mesh.loops)
    for face in mesh.polygons:
        coordinates, scale, offset = mapping[face.material_index]
        if coordinates is None:
            coordinates = mesh.uv_layers[0]
        for index in face.loop_indices:
            u, v = coordinates.uv[index].vector
            values[index] = (u * scale.x + offset.x, v * scale.y + offset.y)
    for layer in list(mesh.uv_layers):
        mesh.uv_layers.remove(layer)
    layer = mesh.uv_layers.new(name='BaiQi game UV')
    for index, value in enumerate(values):
        layer.uv[index].vector = value


def srgb_to_linear(channel):
    return channel / 12.92 if channel <= .04045 else ((channel + .055) / 1.055) ** 2.4


def neck_pigment_uv(mesh):
    slot = mesh.materials.find(NECK)
    layer = mesh.uv_layers['BaiQi game UV'].uv
    for face in mesh.polygons:
        if face.material_index != slot:
            continue
        points = [mesh.vertices[index].co for index in face.vertices]
        u = [(math.atan2(point.y + .010, point.x - .000255) / math.tau) % 1. for point in points]
        if max(u) - min(u) > .5:
            u = [value + 1. if value < .5 else value for value in u]
        for index, point, azimuth in zip(face.loop_indices, points, u, strict=True):
            v = min(1., max(0., (point.z - LOW_Z) / (HIGH_Z - LOW_Z)))
            layer[index].vector = (azimuth, v)


def sample_rgb(texture):
    assert texture.inputs['Vector'].is_linked
    point = texture.inputs['Vector'].links[0].from_node
    assert point.type == 'COMBXYZ'
    image = texture.image
    x = int(point.inputs['X'].default_value * image.size[0])
    y = int(point.inputs['Y'].default_value * image.size[1])
    index = 4 * (y * image.size[0] + x)
    return list(image.pixels[index:index + 3])


def junction_color(mesh):
    material = mesh.materials['BaiQi neck junction shading']
    textures = [node for node in material.node_tree.nodes if node.type == 'TEX_IMAGE']
    assert len(textures) == 2
    neck, arms = [Vector(tuple(srgb_to_linear(channel) for channel in sample_rgb(texture))) for texture in textures]
    blend = mesh.attributes['CC0 neck blend'].data
    coverage = mesh.attributes['CC0 neck coverage'].data
    layer = mesh.color_attributes.new(name='BaiQi junction pigment and coverage', type='FLOAT_COLOR', domain='POINT')
    for i, vertex in enumerate(layer.data):
        vertex.color = (*arms.lerp(neck, blend[i].value), coverage[i].value)
    mesh.color_attributes.active_color = layer


def retain_drivers(native, names, reserved=1):
    """Keep control joints present in the runtime pose despite no visible weights."""
    vertices, faces = [], []
    for index in range(len(names)):
        offset = (index % 29) * .055
        row = (index // 29) * .055
        start = len(vertices)
        vertices.extend([(offset, row, .04), (offset + .025, row, .04), (offset, row + .025, .04)])
        faces.append((start, start + 1, start + 2))
    mesh = bpy.data.meshes.new('BaiQi native driver retention triangles')
    mesh.from_pydata(vertices, [], faces)
    marker = bpy.data.objects.new(mesh.name, mesh)
    bpy.context.scene.collection.objects.link(marker)
    marker.parent = native
    for index in range(reserved):
        material = bpy.data.materials.new(f'BaiQi invisible driver section {index:02}')
        material.diffuse_color = (0, 0, 0, 0)
        mesh.materials.append(material)
    for index, face in enumerate(mesh.polygons):
        face.material_index = index % reserved
    for index, name in enumerate(names):
        marker.vertex_groups.new(name=name).add(list(range(3 * index, 3 * index + 3)), 1., 'REPLACE')
    modifier = marker.modifiers.new('Native driver skinning', 'ARMATURE')
    modifier.object = native
    return marker


def packed_materials(meshes, output, mask_materials):
    directory = output / 'textures'
    directory.mkdir(exist_ok=True)
    records = {}
    for material in sorted({material for mesh in meshes for material in mesh.data.materials}, key=lambda m: m.name):
        images = []
        if material.use_nodes:
            for node in material.node_tree.nodes:
                if node.type != 'TEX_IMAGE' or node.image is None or not node.image.packed_file:
                    continue
                payload = node.image.packed_file.data
                digest = hashlib.sha256(payload).hexdigest()
                suffix = '.png' if payload.startswith(b'\x89PNG\r\n\x1a\n') else '.jpg'
                path = directory / (digest[:20] + suffix)
                if not path.exists():
                    path.write_bytes(payload)
                images.append({'node': node.name, 'label': node.label, 'image': node.image.name,
                               'path': path.relative_to(output).as_posix(), 'sha256': digest})
        shader = material.node_tree.nodes.get('Principled BSDF') if material.use_nodes else None
        color = shader.inputs['Base Color'].default_value if shader else material.diffuse_color
        fallback = list(color)
        is_face = material.name == 'BaiQi original face appearance'
        record = {'images': images, 'fallback_rgba': fallback,
                  'type': 'masked' if shader and shader.inputs['Alpha'].is_linked else 'opaque'}
        if is_face:
            texture_nodes = [node for node in material.node_tree.nodes if node.type == 'TEX_IMAGE']
            record.update(type='skin_face', arm_sample=sample_rgb(texture_nodes[2]), face_sample=sample_rgb(texture_nodes[3]))
        elif material.name == 'BaiQi neck junction shading':
            record['type'] = 'skin_junction'
            if material.get(NECK_MARKER):
                neck, arm = [sample_rgb(node) for node in material.node_tree.nodes if node.type == 'TEX_IMAGE']
                record['neck_pigment'] = {'z_range': [LOW_Z, HIGH_Z], 'neck_srgb': neck, 'arm_srgb': arm}
                if REAR_PIGMENT_STRENGTH in material:
                    record['neck_pigment']['rear_strength'] = float(material[REAR_PIGMENT_STRENGTH])
        elif material.name.endswith('_SKIN'):
            record['type'] = 'skin_body'
        elif material.name.startswith('BaiQi invisible driver section'):
            record['type'] = 'hidden'
        elif material.name in mask_materials:
            record['type'] = 'opaque_cutout'
        records[material.name] = record
    return records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidate', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--reserve-native-slots', action='store_true')
    parser.add_argument('--bake-alpha-geometry', action='store_true')
    parser.add_argument('--conform-fringe-edges', action='store_true',
                        help='Match shared triangle edges in the cut front hair mesh.')
    parser.add_argument('--conform-frame-edges', action='store_true',
                        help='Match shared triangle edges in the cut round glasses frame.')
    parser.add_argument('--refine-fringe-tip', action='store_true',
                        help='Sample the front hair lower side locks more densely before cutting.')
    parser.add_argument('--support-skirt', action='store_true')
    parser.add_argument('--skirt-sim-shell', action='store_true',
                        help='Export a hidden smooth shell to simulate the supported skirt in Chaos.')
    parser.add_argument('--skirt-pelvis-collision', action='store_true',
                        help='Support the rear of the simulated skirt during thigh lift.')
    parser.add_argument('--skirt-front-stability', action='store_true',
                        help='Refine the upper skirt simulation mesh and limit inward travel at the front.')
    parser.add_argument('--skirt-front-pelvis-support', action='store_true',
                        help='Support the upper front panels over the pelvis during deep hip flexion.')
    parser.add_argument('--skirt-refine-front-shell', action='store_true',
                        help='Subdivide the simulation edges that span the two front thigh contact bands.')
    parser.add_argument('--skirt-step-tuning', action='store_true',
                        help='Use the refined front skirt solver profile with smaller collision time steps.')
    parser.add_argument('--skirt-front-pelvis-weights', action='store_true',
                        help='Give the two upper front simulation panels more pelvis influence.')
    parser.add_argument('--skirt-lower-thigh-weights', action='store_true',
                        help='Give the lower front simulation panels a small amount of additional thigh influence.')
    parser.add_argument('--skirt-stocking-contact-weights', action='store_true',
                        help='Guide the simulated front hem through the stocking contact band.')
    parser.add_argument('--skirt-deep-flexion-guard', action='store_true',
                        help='Support the skirt during deep hip flexion and guide it inside the coat.')
    parser.add_argument('--skirt-upper-coat-clearance', action='store_true',
                        help='Guide deep-flexion folds inside the upper coat and around the side waist.')
    parser.add_argument('--lower-wardrobe-clearance', action='store_true',
                        help='Fit the waist wrap and shoes over the underlying layers in both forms.')
    parser.add_argument('--shoe-seam-clearance', action='store_true',
                        help='Clear the hidden medial foot layers inside the fitted shoes.')
    parser.add_argument('--separate-coat-material', action='store_true',
                        help='Give the removable coat its own slot, independent of the wrist bands.')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    if args.skirt_sim_shell and not (args.support_skirt and args.reserve_native_slots):
        parser.error('--skirt-sim-shell requires --support-skirt and --reserve-native-slots')
    if args.skirt_pelvis_collision and not args.skirt_sim_shell:
        parser.error('--skirt-pelvis-collision requires --skirt-sim-shell')
    if args.skirt_front_stability and not args.skirt_pelvis_collision:
        parser.error('--skirt-front-stability requires --skirt-pelvis-collision')
    if args.skirt_front_pelvis_support and not args.skirt_front_stability:
        parser.error('--skirt-front-pelvis-support requires --skirt-front-stability')
    if args.skirt_refine_front_shell and not args.skirt_front_stability:
        parser.error('--skirt-refine-front-shell requires --skirt-front-stability')
    if args.skirt_front_pelvis_weights and not args.skirt_front_stability:
        parser.error('--skirt-front-pelvis-weights requires --skirt-front-stability')
    if args.skirt_lower_thigh_weights and not args.skirt_front_pelvis_weights:
        parser.error('--skirt-lower-thigh-weights requires --skirt-front-pelvis-weights')
    if args.skirt_step_tuning and not (args.skirt_refine_front_shell and args.skirt_front_pelvis_support
                                       and args.skirt_lower_thigh_weights):
        parser.error('--skirt-step-tuning requires the refined shell, front pelvis support, and lower thigh weighting')
    if args.skirt_stocking_contact_weights and not args.skirt_step_tuning:
        parser.error('--skirt-stocking-contact-weights requires --skirt-step-tuning')
    if args.skirt_deep_flexion_guard and not args.skirt_stocking_contact_weights:
        parser.error('--skirt-deep-flexion-guard requires --skirt-stocking-contact-weights')
    if args.skirt_upper_coat_clearance and not args.skirt_deep_flexion_guard:
        parser.error('--skirt-upper-coat-clearance requires --skirt-deep-flexion-guard')
    if args.shoe_seam_clearance and not args.lower_wardrobe_clearance:
        parser.error('--shoe-seam-clearance requires --lower-wardrobe-clearance')
    candidate = ROOT / args.candidate
    output = ROOT / args.out
    output.mkdir(parents=True, exist_ok=True)
    conforming_masks = {name for name, enabled in (
        ('BaiQi bob front appearance', args.conform_fringe_edges),
        ('BaiQi round gold glasses appearance', args.conform_frame_edges),
    ) if enabled}
    rows = {}
    for form in ('coat_on', 'coat_off'):
        source = candidate / f'BaiQi_CC0_{form}.blend'
        bpy.ops.wm.open_mainfile(filepath=str(source))
        body = bpy.data.objects['Body']
        original = mesh_fingerprint(body)
        assert original == body['baiqi_cc0_geometry_sha256']
        cc0 = bpy.data.objects['Armature']
        meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH' and not obj.hide_render]
        cc0.name = 'Original CC0 pose reference'
        before = set(bpy.data.objects)
        UEFormatImport(UEModelOptions(scale_factor=1., reorient_bones=False, import_sockets=False,
                                      import_morph_targets=False)).import_file(ROOT / 'repro/game_reference/Hun_Body_Simple.uemodel')
        imported = set(bpy.data.objects) - before
        native = next(obj for obj in imported if obj.type == 'ARMATURE')
        native.name = 'Armature'
        for obj in imported:
            if obj.type == 'MESH':
                bpy.data.objects.remove(obj, do_unlink=True)
        native_rest = rest_signature(native)
        aliases = add_branch(native, cc0)
        native_plus_cc0 = rest_signature(native)
        assert {name: native_plus_cc0[name][0] for name in native_rest} == {n: v[0] for n, v in native_rest.items()}
        masks = {'BaiQi bob front appearance', 'BaiQi round gold glasses appearance',
                 'BaiQi black gold headdress appearance', 'BaiQi black and gold bow artwork'}
        if not args.bake_alpha_geometry:
            masks.clear()
        assembled = [export_mesh(obj, native, aliases, masks, args.support_skirt, args.separate_coat_material,
                                 conforming_masks=conforming_masks, refine_fringe_tip=args.refine_fringe_tip,
                                 lower_wardrobe_clearance=args.lower_wardrobe_clearance,
                                 shoe_seam_clearance=args.shoe_seam_clearance,
                                 upper_coat_clearance=args.skirt_upper_coat_clearance)
                     for obj in meshes]
        reserved = 18 if args.reserve_native_slots else 1
        driver = retain_drivers(native, [*native_rest, NECK_CARRIER], reserved)
        assembled.append(driver)
        if args.skirt_sim_shell:
            skirt = next(item for obj, item in zip(meshes, assembled) if obj.name == 'BaiQi pleated skirt')
            shell = skirt_simulation_shell(skirt, refine_upper=args.skirt_front_stability)
            if args.skirt_refine_front_shell:
                refine_front_skirt_shell(shell)
            if args.skirt_front_pelvis_weights:
                weight_front_skirt_to_pelvis(shell)
            if args.skirt_lower_thigh_weights:
                weight_lower_skirt_to_thighs(shell)
            if args.skirt_stocking_contact_weights:
                weight_skirt_stocking_band(shell)
            if args.skirt_front_stability:
                backstop = front_skirt_backstop(shell)
            assembled.append(shell)
        if args.reserve_native_slots:
            bpy.ops.object.select_all(action='DESELECT')
            for obj in assembled:
                obj.select_set(True)
            bpy.context.view_layer.objects.active = driver
            bpy.ops.object.join()
            assembled = [driver]
            assert all(material.name.startswith('BaiQi invisible driver section') for material in driver.data.materials[:reserved])
        bpy.ops.object.select_all(action='DESELECT')
        for obj in [native, *assembled]:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = native
        scene = bpy.context.scene
        scene.unit_settings.system = 'METRIC'
        scene.unit_settings.scale_length = .01
        path = output / f'BaiQi_Adult_{form}.fbx'
        bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, add_leaf_bones=False, bake_anim=False,
                                 use_mesh_modifiers=False, mesh_smooth_type='FACE', object_types={'ARMATURE', 'MESH'},
                                 armature_nodetype='NULL', use_armature_deform_only=False)
        assert mesh_fingerprint(body) == original
        rows[form] = {'fbx': str(path), 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                      'body_sha256': original, 'native_bones': len(native_rest), 'cc0_bones': len(aliases),
                      'reserved_native_slots': reserved,
                      'skirt_leg_support': args.support_skirt,
                      'visible_meshes': [obj.name for obj in meshes], 'materials': packed_materials(assembled, output, masks)}
        if args.skirt_sim_shell:
            rows[form]['skirt_cloth_profile'] = 'smooth_shell_pelvis' if args.skirt_pelvis_collision else 'smooth_shell'
        if args.skirt_front_stability:
            rows[form]['skirt_cloth_profile'] = ('smooth_shell_pelvis_front_support' if args.skirt_front_pelvis_support
                                                else 'smooth_shell_pelvis_front')
            rows[form]['skirt_cloth_backstop'] = backstop
        if args.skirt_front_pelvis_weights:
            rows[form]['skirt_front_pelvis_weighting'] = True
        if args.skirt_lower_thigh_weights:
            rows[form]['skirt_lower_thigh_weighting'] = True
        if args.skirt_refine_front_shell:
            rows[form]['skirt_refined_front_shell'] = True
        if args.skirt_step_tuning:
            rows[form]['skirt_cloth_profile'] = 'smooth_shell_pelvis_front_support_tuned'
        if args.skirt_stocking_contact_weights:
            rows[form]['skirt_stocking_contact_weighting'] = True
        if args.skirt_deep_flexion_guard:
            rows[form]['skirt_cloth_profile'] = 'smooth_shell_pelvis_front_support_guided'
        if args.skirt_upper_coat_clearance:
            rows[form]['skirt_cloth_profile'] = 'smooth_shell_pelvis_front_support_coat_recovery'
        if args.lower_wardrobe_clearance:
            rows[form]['lower_wardrobe_clearance'] = True
        if args.shoe_seam_clearance:
            rows[form]['shoe_seam_clearance'] = True
    (output / 'form_inputs.json').write_text(json.dumps(rows, indent=2) + '\n', encoding='utf-8')
    print('BAIQI_ADULT_FORM_MESH_INPUTS_READY')


if __name__ == '__main__':
    main()
