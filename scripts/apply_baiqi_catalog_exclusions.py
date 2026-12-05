"""Remove the declined accessory previews from the scoped Blender assembly."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--candidate', required=True)
parser.add_argument('--output', required=True)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
candidate = ROOT / args.candidate
output = ROOT / args.output
output.mkdir(parents=True, exist_ok=True)

scope = json.loads((ROOT / 'characters/baiqi/user_exclusions.json').read_text(encoding='utf-8'))
assert set(scope['excluded_catalog_ids']) == set(range(17, 47)) - {44}
bpy.ops.wm.open_mainfile(filepath=str(candidate))

state_text = bpy.data.texts['BaiQi_Source_States.json']
manifest = json.loads(state_text.as_string())
controller = bpy.data.objects['BaiQi_Source_State_Controller']
kept_states = [state for state in manifest['states'] if state['id'] in {'default', 'E-Hair-Ponytail.exp3'}]
assert [(state['id'], state['index']) for state in kept_states] == [('default', 0), ('E-Hair-Ponytail.exp3', 20)]
excluded_states = [state['id'] for state in manifest['states'] if state not in kept_states]
material_names = {
    'face': 'BaiQi original face appearance',
    'glasses': 'BaiQi round gold glasses appearance',
    'hair_front': 'BaiQi bob front appearance',
    'headdress': 'BaiQi black gold headdress appearance',
}

atlas_dir = output / 'atlases'
atlas_dir.mkdir(exist_ok=True)
for entry in manifest['images']:
    layer = entry['layer']
    material = bpy.data.materials[material_names[layer]]
    texture = next(node for node in material.node_tree.nodes if node.type == 'TEX_IMAGE')
    old_image = texture.image
    width, height = old_image.size
    tile_width, tile_height = manifest['tile']
    columns, rows = manifest['columns'], manifest['rows']
    assert (width, height) == (tile_width * columns, tile_height * rows)
    original = np.empty(width * height * 4, dtype=np.float32)
    old_image.pixels.foreach_get(original)
    original = original.reshape(height, width, 4)
    # Compact the atlas to the two remaining appearances. Retain the source
    # coordinates within a tile and the original default appearance pixels.
    tiles = []
    for state in kept_states:
        index = state['index']
        x = index % columns * tile_width
        y = height - (index // columns + 1) * tile_height
        tiles.append(original[y:y + tile_height, x:x + tile_width])
    pixels = np.ascontiguousarray(np.concatenate(tiles, axis=1))
    image = bpy.data.images.new('BaiQi retained ' + layer, width=2 * tile_width, height=tile_height, alpha=True)
    image.pixels.foreach_set(pixels.reshape(-1))
    file = atlas_dir / (layer + '.png')
    image.filepath_raw = str(file)
    image.file_format = 'PNG'
    image.save()
    image.pack()
    texture.image = image
    add = texture.inputs['Vector'].links[0].from_node
    multiply = add.inputs[0].links[0].from_node
    assert add.operation == 'ADD' and multiply.operation == 'MULTIPLY'
    multiply.inputs[1].default_value = (1400 / 440 / 2, 2200 / 400, 1)
    for driver in material.node_tree.animation_data.drivers:
        if driver.data_path == add.inputs[1].path_from_id('default_value') and driver.array_index == 0:
            driver.driver.expression = '-480/440/2+(0.5 if state==20 else 0)'
    add.inputs[1].driver_remove('default_value', 1)
    add.inputs[1].default_value[1] = -1500 / 400
    entry['path'] = file.relative_to(ROOT).as_posix()
    entry['sha256'] = hashlib.sha256(file.read_bytes()).hexdigest()

discard_objects = {
    'BaiQi machine_core', 'BaiQi machine_wings', 'BaiQi machine_rings',
    'BaiQi machine_screen', 'BaiQi optional hand_ring',
    'BaiQi S1', 'BaiQi S2', 'BaiQi S3', 'BaiQi S4',
}
discard_actions = {'BaiQi_Source_Part33_open_palm', 'BaiQi_Source_Part37_closed_hand'}
removed_objects = []
for name in sorted(discard_objects):
    obj = bpy.data.objects.get(name)
    if obj is not None:
        bpy.data.objects.remove(obj, do_unlink=True)
        removed_objects.append(name)
removed_actions = []
for name in sorted(discard_actions):
    action = bpy.data.actions.get(name)
    if action is not None:
        bpy.data.actions.remove(action, do_unlink=True)
        removed_actions.append(name)
hand_text = bpy.data.texts.get('BaiQi_Source_Hands.json')
if hand_text is not None:
    bpy.data.texts.remove(hand_text)
for name in ('show_hand_ring', 'show_constellation', 'constellation_phase'):
    if name in controller:
        del controller[name]

for obj in bpy.context.scene.objects:
    if obj.animation_data is None:
        continue
    coat_drivers = [
        curve.data_path for curve in obj.animation_data.drivers
        if curve.data_path in {'hide_render', 'hide_viewport'} and curve.driver.expression == 'state==1'
    ]
    for path in coat_drivers:
        obj.driver_remove(path)
        setattr(obj, path, False)

manifest['states'] = kept_states
manifest['columns'], manifest['rows'] = 2, 1
manifest['atlas_tile_by_source_state'] = {'0': 0, '20': 1}
manifest['excluded_by_user'] = sorted(set(manifest.get('excluded_by_user', [])) | set(excluded_states))
manifest['excluded_catalog_ids'] = sorted(set(scope['excluded_catalog_ids']) | {44})
manifest.pop('excluded_tile_indices_defaulted', None)
state_text.clear()
state_text.write(json.dumps(manifest, ensure_ascii=False, indent=2))
controller['source_state'] = 0
controller.id_properties_ui('source_state').update(min=0, max=20, description='0 默认短发，20 双马尾')
controller.update_tag()
bpy.context.scene.frame_set(1)
bpy.context.view_layer.update()

model = output / 'BaiQi_Assembly.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(model))
report = {
    'source_candidate': args.candidate,
    'model_sha256': hashlib.sha256(model.read_bytes()).hexdigest(),
    'excluded_catalog_ids': manifest['excluded_catalog_ids'],
    'excluded_variants': manifest['excluded_by_user'],
    'remaining_states': kept_states,
    'removed_mesh_objects': removed_objects,
    'removed_display_actions': removed_actions,
    'status': 'awaiting_choices_for_items_1_to_16',
    'game_runtime_allowed': False,
}
(output / 'catalog_scope_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('BAIQI_CATALOG_EXCLUSIONS_APPLIED', len(removed_objects), 'meshes and', len(excluded_states), 'states removed')
