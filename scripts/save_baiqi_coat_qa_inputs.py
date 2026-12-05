"""Save one reproducible QA input per coat form from a shared fitted mesh."""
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
bpy.ops.wm.open_mainfile(filepath=str(candidate))
controller = bpy.data.objects['BaiQi_Source_State_Controller']
body = bpy.data.objects['BaiQi_FemaleFoundation']
assert set(controller.keys()) == {'wear_coat'}
scene = bpy.context.scene
positions = np.empty(len(body.data.vertices) * 3, dtype=np.float32)
body.data.vertices.foreach_get('co', positions)
records = {}
for form, wear_coat in [('coat_on', True), ('coat_off', False)]:
    controller['wear_coat'] = wear_coat
    controller.update_tag()
    scene.frame_set(1)
    bpy.context.view_layer.update()
    visible = sorted(obj.name for obj in scene.objects if obj.type == 'MESH' and not obj.hide_render)
    assert body.name in visible
    path = output / f'BaiQi_{form}.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    records[form] = {'file': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'visible': visible}
shell = set(records['coat_on']['visible']) - set(records['coat_off']['visible'])
assert len(shell) == 11 and set(records['coat_off']['visible']) <= set(records['coat_on']['visible'])
report = {
    'assembly_sha256': hashlib.sha256(candidate.read_bytes()).hexdigest(),
    'shared_body_vertex_sha256': hashlib.sha256(positions.tobytes()).hexdigest(),
    'forms': records,
    'coat_only_meshes': sorted(shell),
    'status': 'inputs_for_separate_offline_review',
}
(output / 'coat_qa_inputs.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
