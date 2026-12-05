"""Give the lower coat room over the animated skirt."""
import argparse
import json
import math
from pathlib import Path
from shutil import copyfile
import sys

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from finish_baiqi_surfaces import COAT
from fit_baiqi_cc0_wardrobe import rest_signature, smoothstep
from lock_baiqi_cc0_body import mesh_fingerprint
from refine_baiqi_face_lighting import HEAD, fingerprint


def fit_panels(coat, rear=False):
    """Feather the two side panels above the hem, where the skirt crosses the coat."""
    if rear:
        center, radii, taper, movement = (.107, -.083, .915), (.058, .053, .052), .62, .0125
    else:
        center, radii, taper, movement = (.153, .002, .908), (.047, .083, .068), .59, .016
    offsets = []
    for vertex in coat.vertices:
        x, y, z = vertex.co
        radius = math.sqrt(((abs(x) - center[0]) / radii[0]) ** 2
                           + ((y - center[1]) / radii[1]) ** 2 + ((z - center[2]) / radii[2]) ** 2)
        if radius >= 1.:
            continue
        weight = smoothstep(min(1., (1. - radius) / taper))
        direction = (Vector((math.copysign(.45, x), -1., 0.)) if rear else
                     Vector((math.copysign(1., x), .35 * (y - .004) / .083, 0.)))
        displacement = direction.normalized() * movement * weight
        vertex.co += displacement
        offsets.append(displacement.length)
    coat.update()
    assert offsets
    return {'changed_vertices': len(offsets), 'max_move_mm': 1000 * max(offsets)}


def fit_layer_clearance(coat):
    """Fit the lower lapels and the coat hem over the lifted front skirt."""
    def falloff(x, y, z, center, radii):
        dx, dy, dz = (abs(x) - center[0]) / radii[0], (y - center[1]) / radii[1], (z - center[2]) / radii[2]
        return smoothstep((1. - math.sqrt(dx * dx + dy * dy + dz * dz)) / .61)

    offsets = []
    for vertex in coat.vertices:
        x, y, z = vertex.co
        side = math.copysign(1., x)
        lapel = .009 * falloff(x, y, z, (.074, .112, .984), (.054, .052, .051))
        hem = .011 * falloff(x, y, z, (.162, -.025, .895), (.061, .125, .044))
        rear = .006 * falloff(x, y, z, (.111, -.095, .891), (.057, .050, .041))
        offset = (Vector((.29 * side, 1., 0.)).normalized() * lapel
                  + Vector((side, .45 * (y - .014) / .12, 0.)).normalized() * hem
                  + Vector((.36 * side, -1., 0.)).normalized() * rear)
        if offset.length > 1.e-6:
            vertex.co += offset
            offsets.append(offset.length)
    coat.update()
    assert offsets
    return {'changed_vertices': len(offsets), 'max_move_mm': 1000 * max(offsets)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--source-inputs', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--rear-panels', action='store_true',
                      help='Fit the rear coat over the skirt supported by pelvis collision.')
    mode.add_argument('--layer-clearance', action='store_true',
                      help='Fit the lower lapels and coat hem over the lifted front skirt.')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    source, inputs, out = ((ROOT / path).resolve() for path in (args.source, args.source_inputs, args.out))
    assert source != out and out.is_relative_to(ROOT)
    baseline = json.loads((inputs / 'form_inputs.json').read_text(encoding='utf-8'))
    out.mkdir(parents=True, exist_ok=True)
    result = {}
    for form in ('coat_on', 'coat_off'):
        name = f'BaiQi_CC0_{form}.blend'
        original, target = source / name, out / name
        assert fingerprint(original) == baseline[form]['source_sha256']
        if form == 'coat_off':
            copyfile(original, target)
            result[form] = {'candidate_sha256': fingerprint(target), 'changed_vertices': 0}
            assert result[form]['candidate_sha256'] == baseline[form]['source_sha256']
            continue
        bpy.ops.wm.open_mainfile(filepath=str(original))
        body, head, rig, coat = (bpy.data.objects[name] for name in ('Body', HEAD, 'Armature', COAT))
        preserved = {obj: mesh_fingerprint(obj) for obj in bpy.context.scene.objects if obj.type == 'MESH' and obj != coat}
        skeleton = rest_signature(rig)
        assert preserved[body] == baseline[form]['body_sha256']
        fit = fit_layer_clearance(coat.data) if args.layer_clearance else fit_panels(coat.data, args.rear_panels)
        assert preserved == {obj: mesh_fingerprint(obj) for obj in preserved}
        assert skeleton == rest_signature(rig)
        bpy.ops.wm.save_as_mainfile(filepath=str(target))
        result[form] = {'candidate_sha256': fingerprint(target), 'body_sha256': preserved[body],
                        'head_sha256': preserved[head], **fit}
    (out / 'coat_skirt_clearance.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
