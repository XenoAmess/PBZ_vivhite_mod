"""Colour separate garment surfaces to locate overlaps; diagnostic only."""
import argparse, json, math, sys
from pathlib import Path
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument('--candidate', required=True)
p.add_argument('--output', required=True)
a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
out = ROOT / a.output
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT / a.candidate))
colours = {
    'BaiQi open coat front and lapels': (0.75, 0.06, 0.04, 1),
    'BaiQi coat side back': (0.04, 0.13, 0.75, 1),
    'BaiQi coat side seam': (0.04, 0.65, 0.12, 1),
    'BaiQi fitted shoulder coverage': (0.85, 0.30, 0.03, 1),
    'BaiQi anatomical sleeve': (0.80, 0.68, 0.04, 1),
}
records = []
for obj in [o for o in bpy.context.scene.objects if o.type == 'MESH']:
    colour = next((v for k, v in colours.items() if obj.name.startswith(k)), None)
    if colour is None:
        continue
    for i, mat in enumerate(list(obj.data.materials)):
        mat = mat.copy()
        obj.data.materials[i] = mat
        bsdf = mat.node_tree.nodes.get('Principled BSDF')
        if bsdf:
            for name in ['Base Color', 'Emission Color']:
                for link in list(bsdf.inputs[name].links):
                    mat.node_tree.links.remove(link)
            bsdf.inputs['Base Color'].default_value = colour
            bsdf.inputs['Emission Strength'].default_value = 0
    records.append({'object': obj.name, 'colour': colour, 'vertices': len(obj.data.vertices)})
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.view_settings.view_transform = 'AgX'
scene.world = bpy.data.worlds.new('Garment diagnostic studio')
scene.world.color = (.1, .1, .1)
for loc, energy in [((150, -300, 300), 2400000), ((-200, -100, 200), 1600000), ((0, 240, 250), 1900000)]:
    data = bpy.data.lights.new('Garment diagnostic softbox', 'AREA')
    data.energy, data.size = energy, 250
    obj = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (Vector((0, 0, 143)) - obj.location).to_track_quat('-Z', 'Y').to_euler()
data = bpy.data.cameras.new('Garment diagnostic camera')
camera = bpy.data.objects.new(data.name, data)
scene.collection.objects.link(camera)
scene.camera = camera
data.type, data.ortho_scale, data.clip_end = 'ORTHO', 80, 10000
for angle in [45, 90, 180]:
    r = math.radians(angle)
    target = Vector((0, 3, 145))
    camera.location = target + Vector((500 * math.sin(r), -500 * math.cos(r), 0))
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = str(out / f'{angle:03}.png')
    bpy.ops.render.render(write_still=True)
(out / 'diagnostic_manifest.json').write_text(json.dumps({'kind': 'diagnostic_only', 'candidate': a.candidate, 'colours': records}, indent=2))
