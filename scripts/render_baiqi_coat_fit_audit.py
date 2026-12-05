"""Review BaiQi's proportions with the coat hidden in a diagnostic scene."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--candidate', required=True)
parser.add_argument('--output', required=True)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
candidate = ROOT / args.candidate
output = ROOT / args.output
output.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(candidate))

scene = bpy.context.scene
body = bpy.data.objects['BaiQi_FemaleFoundation']
rig = body.parent
controller = bpy.data.objects['BaiQi_Source_State_Controller']
meshes = [obj for obj in scene.objects if obj.type == 'MESH']
default_hidden = {obj.name: obj.hide_render for obj in meshes}
coat_prefixes = (
    'BaiQi open coat front and lapels', 'BaiQi coat side', 'BaiQi anatomical sleeve',
    'BaiQi white sleeve cuff', 'BaiQi gold cuff edge', 'BaiQi navy arm ribbon',
)
coat = [obj.name for obj in meshes if obj.name.startswith(coat_prefixes)]
assert len(coat) >= 9

scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = scene.render.resolution_y = 1000
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.film_transparent = True
scene.view_settings.view_transform = 'AgX'
scene.world = bpy.data.worlds.new('Coat fit studio')
scene.world.color = (0.10, 0.10, 0.10)
for location, energy in [((180, -330, 340), 2400000), ((-260, -150, 240), 1300000), ((0, 260, 340), 1900000)]:
    light = bpy.data.lights.new('Coat fit softbox', 'AREA')
    light.energy = energy
    light.size = 250
    obj = bpy.data.objects.new(light.name, light)
    scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector((0, 0, 148)) - obj.location).to_track_quat('-Z', 'Y').to_euler()
camera_data = bpy.data.cameras.new('Coat fit camera')
camera_data.type = 'ORTHO'
camera_data.clip_end = 10000
camera_data.ortho_scale = 216
camera = bpy.data.objects.new(camera_data.name, camera_data)
scene.collection.objects.link(camera)
scene.camera = camera
target = Vector((0, 0, 101))
views = {'front': (0, -500, 0), 'side': (500, 0, 0), 'back': (0, 500, 0), 'oblique': (260, -430, 0)}

for mode in ('coat_on', 'coat_off', 'body_surface'):
    if mode != 'coat_on':
        # Local diagnostic edits only. The source assembly is kept untouched.
        if mode == 'coat_off':
            if 'wear_coat' in controller:
                controller['wear_coat'] = False
                controller.update_tag()
                scene.frame_set(1)
                bpy.context.view_layer.update()
            else:
                for obj in meshes:
                    if obj.name in coat:
                        obj.driver_remove('hide_render')
                        obj.hide_render = True
            assert all(bpy.data.objects[name].hide_render for name in coat)
            assert not body.hide_render
        else:
            for obj in meshes:
                obj.driver_remove('hide_render')
                obj.hide_render = obj != body
            matte = bpy.data.materials.new('Body surface diagnostic gray')
            matte.diffuse_color = (.39, .42, .46, 1)
            for index in range(len(body.data.materials)):
                body.data.materials[index] = matte
    for name, direction in views.items():
        if mode == 'body_surface' and name not in {'front', 'side'}:
            continue
        camera.location = target + Vector(direction)
        camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = str(output / f'{mode}_{name}.png')
        bpy.ops.render.render(write_still=True)

bones = [name for name in rig.data.bones.keys() if name.startswith(('neck_', 'upperarm_', 'lowerarm_', 'thigh_', 'clavicle_')) or name in {'head', 'pelvis'}]
report = {
    'model_sha256': hashlib.sha256(candidate.read_bytes()).hexdigest(),
    'source_pose': 'E-Body-Coat.exp3, source image and audit only',
    'scale_cm': camera.data.ortho_scale,
    'centre_z_cm': target.z,
    'coat_hidden_for_comparison': coat,
    'default_hidden_objects': sorted(name for name, hidden in default_hidden.items() if hidden),
    'native_bone_centres_cm': {name: list(rig.matrix_world @ rig.data.bones[name].head_local) for name in bones},
}
(output / 'coat_fit_manifest.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
