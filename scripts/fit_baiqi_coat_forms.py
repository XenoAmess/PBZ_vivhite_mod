"""Fit the body and inner outfit against source 44, then add the coat switch."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--candidate', required=True)
parser.add_argument('--output', required=True)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
candidate = ROOT / args.candidate
output = ROOT / args.output
output.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(candidate))

body = bpy.data.objects['BaiQi_FemaleFoundation']
rig = body.parent
controller = bpy.data.objects['BaiQi_Source_State_Controller']
scene = bpy.context.scene
meshes = [obj for obj in scene.objects if obj.type == 'MESH']
rest = {bone.name: (bone.matrix_local.copy(), bone.parent.name if bone.parent else None) for bone in rig.data.bones}


def smoothstep(edge0, edge1, value):
    t = max(0.0, min(1.0, (value - edge0) / (edge1 - edge0)))
    return t * t * (3 - 2 * t)


def profile(value, knots):
    if value <= knots[0][0]:
        return knots[0][1]
    for (start, a), (end, b) in zip(knots, knots[1:]):
        if value <= end:
            return a + (b - a) * smoothstep(start, end, value)
    return knots[-1][1]


torso_width = [(126, 1), (132, .985), (138, .955), (145, .96), (151, .985), (156, 1)]
arm_axes = {}
for side in ('l', 'r'):
    shoulder = rig.data.bones[f'upperarm_{side}'].head_local
    elbow = rig.data.bones[f'lowerarm_{side}'].head_local
    forearm = rig.data.bones[f'hand_{side}'].head_local
    arm_axes[side] = (shoulder, elbow, forearm)


def torso_position(point):
    x, y, z = point
    blend = smoothstep(125, 136, z) * (1 - smoothstep(150, 161, z))
    depth_scale = 1 - (.055 if y < 5 else .035) * blend
    return Vector((x * profile(z, torso_width), 5 + (y - 5) * depth_scale, z))


def arm_position(point, side):
    shoulder, elbow, wrist = arm_axes[side]
    upper = (elbow - shoulder).normalized()
    lower = (wrist - elbow).normalized()
    from_shoulder = (point - shoulder).dot(upper)
    from_elbow = (point - elbow).dot(lower)
    switch = smoothstep(-4, 4, from_elbow)
    centre = (shoulder + upper * from_shoulder).lerp(elbow + lower * from_elbow, switch)
    travel = (1 - switch) * from_shoulder + switch * ((elbow - shoulder).length + from_elbow)
    radial = profile(travel, [(-4, .99), (0, .97), (20, .97), (33, .99), (51, 1)])
    tuck = .40 * (1 - smoothstep(2, 22, travel))
    sign = 1 if side == 'l' else -1
    return centre + (point - centre) * radial - Vector((sign * tuck, 0, 0))


def body_position(point):
    if point.z > 162 or point.z < 107:
        return point
    side = 'l' if point.x >= 0 else 'r'
    arm_blend = smoothstep(12, 24, abs(point.x)) * smoothstep(108, 115, point.z)
    return torso_position(point).lerp(arm_position(point, side), arm_blend)


def update_mesh(obj, transform):
    for vertex in obj.data.vertices:
        vertex.co = transform(vertex.co.copy())
    obj.data.update()


update_mesh(body, body_position)
blouse = bpy.data.objects['BaiQi fitted white blouse']
update_mesh(blouse, torso_position)
girdle = bpy.data.objects['BaiQi navy gold laced girdle']
update_mesh(girdle, torso_position)


def skirt_position(point):
    x, y, z = point
    width = profile(z, [(94, .91), (101, .89), (112, .85), (126, .73)])
    depth = profile(z, [(94, .93), (108, .90), (126, .74)])
    return Vector((x * width, 4.5 + (y - 4.5) * depth, z))


update_mesh(bpy.data.objects['BaiQi pleated skirt'], skirt_position)

# Use the fitted body and blouse as a front depth reference for the collar
# and bow. The old source projection left them hanging in front in side view.
trees = [BVHTree.FromPolygons([v.co for v in o.data.vertices], [p.vertices[:] for p in o.data.polygons]) for o in (body, blouse)]
for name, gap in [('BaiQi shirt_collar', .55), ('BaiQi black gold bow tie', 1.05)]:
    obj = bpy.data.objects[name]
    for vertex in obj.data.vertices:
        point = torso_position(vertex.co.copy())
        hits = [tree.ray_cast(Vector((point.x, -65, point.z)), Vector((0, 1, 0)), 125)[0] for tree in trees]
        depths = [hit.y for hit in hits if hit is not None]
        if depths:
            point.y = min(depths) - gap
        vertex.co = point
    obj.data.update()

coat_shells = ('BaiQi open coat front and lapels', 'BaiQi coat side')
coat_parts = coat_shells + ('BaiQi anatomical sleeve', 'BaiQi white sleeve cuff', 'BaiQi gold cuff edge', 'BaiQi navy arm ribbon')


def coat_position(point):
    x, y, z = point
    width = profile(z, [(99, .95), (120, .89), (140, .86), (151, .93), (158, 1)])
    depth = profile(z, [(99, .97), (122, .92), (142, .89), (159, 1)])
    return Vector((x * width, 5 + (y - 5) * depth, z))


coat_names = []
for obj in meshes:
    if not obj.name.startswith(coat_parts):
        continue
    coat_names.append(obj.name)
    if obj.name.startswith(coat_shells):
        update_mesh(obj, coat_position)
    elif obj.name.startswith(('BaiQi anatomical sleeve', 'BaiQi navy arm ribbon')):
        update_mesh(obj, lambda co: co.lerp(body_position(co), .76))
    for path in ('hide_render', 'hide_viewport'):
        obj.driver_remove(path)
        driver = obj.driver_add(path).driver
        variable = driver.variables.new()
        variable.name = 'wear_coat'
        variable.targets[0].id = controller
        variable.targets[0].data_path = '["wear_coat"]'
        driver.expression = 'not wear_coat'
assert len(coat_names) == 11

# The two delivery forms both use the same short-haired base. The rejected
# accessories and earlier ponytail preview remain in historical sources.
for obj in meshes:
    if obj.name.startswith(('BaiQi optional ponytail', 'BaiQi optional short rear hair')):
        bpy.data.objects.remove(obj, do_unlink=True)
    elif obj.name.startswith('BaiQi rear hair clump'):
        for path in ('hide_render', 'hide_viewport'):
            obj.driver_remove(path)
            setattr(obj, path, False)

state_text = bpy.data.texts['BaiQi_Source_States.json']
manifest = json.loads(state_text.as_string())
manifest['states'] = [state for state in manifest['states'] if state['id'] == 'default']
manifest['production_forms'] = {'wear_coat': 'coat_on', 'without_coat': 'coat_off'}
default_tile = manifest['atlas_tile_by_source_state']['0']
assert default_tile == 0
atlas_dir = output / 'atlases'
atlas_dir.mkdir(exist_ok=True)
for material in bpy.data.materials:
    layer = material.get('baiqi_state_layer')
    if not layer:
        continue
    texture = next(node for node in material.node_tree.nodes if node.type == 'TEX_IMAGE')
    old = texture.image
    width, height = old.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    old.pixels.foreach_get(pixels)
    pixels = np.ascontiguousarray(pixels.reshape(height, width, 4)[:, :width // 2, :])
    image = bpy.data.images.new('BaiQi default ' + layer, width=width // 2, height=height, alpha=True)
    image.pixels.foreach_set(pixels.reshape(-1))
    image.filepath_raw = str(atlas_dir / (layer + '.png'))
    image.file_format = 'PNG'
    image.save()
    image.pack()
    texture.image = image
    add = texture.inputs['Vector'].links[0].from_node
    multiply = add.inputs[0].links[0].from_node
    add.inputs[1].driver_remove('default_value', 0)
    add.inputs[1].default_value[0] = -480 / 440
    multiply.inputs[1].default_value[0] = 1400 / 440
    record = next(entry for entry in manifest['images'] if entry['layer'] == layer)
    record['path'] = Path(image.filepath_raw).relative_to(ROOT).as_posix()
    record['sha256'] = hashlib.sha256(Path(image.filepath_raw).read_bytes()).hexdigest()
manifest['columns'] = 1
state_text.clear()
state_text.write(json.dumps(manifest, ensure_ascii=False, indent=2))
del controller['source_state']
controller['wear_coat'] = True
controller.id_properties_ui('wear_coat').update(description='勾选穿外套，取消勾选脱外套。两种形态共用身体。')
controller.update_tag()
bpy.context.view_layer.update()

for bone in rig.data.bones:
    assert rest[bone.name] == (bone.matrix_local, bone.parent.name if bone.parent else None)
for wear_coat in (False, True):
    controller['wear_coat'] = wear_coat
    controller.update_tag()
    scene.frame_set(1)
    bpy.context.view_layer.update()
    assert all(bpy.data.objects[name].hide_render != wear_coat for name in coat_names)
    assert not body.hide_render

# Remove data blocks left behind by the excluded previews after unlinking.
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=False, do_recursive=True)
model = output / 'BaiQi_Assembly.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(model))
report = {
    'model_sha256': hashlib.sha256(model.read_bytes()).hexdigest(),
    'source_candidate': args.candidate,
    'forms': ['coat_on', 'coat_off'],
    'shared_body': body.name,
    'coat_objects': sorted(coat_names),
    'native_bones_unchanged': len(rest),
    'status': 'requires_shape_and_motion_review_for_both_forms',
}
(output / 'coat_forms_report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print('BAIQI_COAT_FORMS_FITTED', len(coat_names), 'coat objects', len(rest), 'unchanged bones')
