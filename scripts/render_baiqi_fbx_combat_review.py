"""Render a planned batch of Soul combat poses against an exported BaiQi FBX."""
import argparse
import json
from math import floor
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np


scripts = Path(__file__).resolve().parent
root = scripts.parent
sys.path[:0] = [str(scripts), str(root / 'tools/blender_libs'), str(root / 'vendor/UEFormat/plugins/blender')]
from baiqi_cc0_motion import Cc0Motion
from baiqi_fbx_preview import configure_palette, load_form
from io_scene_ueformat.importer.import_context import UEFormatImport
from io_scene_ueformat.options import UEAnimOptions
from render_baiqi_vmd import setup_studio, stage_floor
from render_baiqi_vmd_review import VIEWS
from run_baiqi_cc0_motion_review import load_native_skeleton, load_source
from run_baiqi_dance_video import digest


full_scale = 1.98
frame_border = .025


def posed_points(model, vertex_ids):
    evaluated = model.evaluated_get(bpy.context.evaluated_depsgraph_get())
    coordinates = np.empty((len(evaluated.data.vertices), 3), dtype=np.float32)
    evaluated.data.vertices.foreach_get('co', coordinates.ravel())
    world = np.asarray(evaluated.matrix_world)
    return coordinates[vertex_ids] @ world[:3, :3].T + world[:3, 3]


def fit_full_view(camera, rotation, points):
    axes = np.asarray(rotation.to_matrix())[:, :2]
    projected = (points - np.asarray(camera.location)) @ axes
    low, high = projected.min(axis=0), projected.max(axis=0)
    scale = max(full_scale, float((high-low).max())/(1.-2.*frame_border))
    limit = scale * (.5-frame_border)
    # Keep the ordinary camera position unless a visible part would leave the frame.
    shift = np.maximum(high-limit, np.minimum(np.zeros(2), low+limit))
    camera.data.ortho_scale = scale
    camera.location += rotation @ Vector((shift[0], shift[1], 0.))
    return {'pan_camera_xy_m': shift.tolist(), 'ortho_scale_m': scale}


def render(args, clips):
    rig, model = load_form(args.fbx)
    visible_materials = configure_palette(model)
    visible_vertices = sorted({vertex for face in model.data.polygons if face.material_index in visible_materials
                               for vertex in face.vertices})
    source = load_native_skeleton(args.skeleton) if args.skeleton else load_source(args.donor, [])[0]
    motion = Cc0Motion(source, rig)
    scene = bpy.context.scene
    camera = setup_studio(scene)
    camera.data.ortho_scale = .40 if args.head_close else full_scale
    stage_floor(scene)
    ground = scene.objects['Performance cyclorama']
    lights = {obj.name:obj.location.copy() for obj in scene.objects if obj.type == 'LIGHT'}
    scene.render.resolution_x = scene.render.resolution_y = 576
    scene.eevee.taa_render_samples = args.samples
    scene.render.image_settings.color_mode = 'RGB'
    importer = UEFormatImport(UEAnimOptions(scale_factor=1., override_skeleton=source, import_curves=False))
    output = []
    for clip in clips:
        path = Path(clip['file'])
        if digest(path) != clip['sha256']:
            raise ValueError(f'The animation source changed after planning {path}.')
        action, animation = importer.import_file_with_dto(path)
        start, stop = action.frame_range
        start = min(0, start)
        stop = max(animation.metadata.num_frames - 1, stop)
        poses = []
        folder = args.out / clip['id']
        folder.mkdir(parents=True, exist_ok=True)
        for index, sample in enumerate(clip['samples']):
            frame = start + (stop-start) * sample['value']
            frame_index = floor(frame)
            scene.frame_set(frame_index, subframe=frame-frame_index)
            bpy.context.view_layer.update()
            motion.apply()
            bpy.context.view_layer.update()
            hip = rig.pose.bones['J_Bip_C_Hips'].head
            target = Vector((hip.x, hip.y, .82 + max(-.12, min(.40, hip.z-.88))))
            if args.head_close:
                head = rig.pose.bones['J_Bip_C_Head'].head
                neck = rig.pose.bones['J_Bip_C_Neck'].head
                target = head + (head - neck) * 1.05
            horizontal = Vector((hip.x, hip.y, 0.))
            for name, location in lights.items():
                scene.objects[name].location = location + horizontal
            ground.location = horizontal + Vector((0., 0., -.16))
            images = {}
            framing = {}
            points = None if args.head_close else posed_points(model, visible_vertices)
            for view in ('front', 'oblique', 'back'):
                camera.location = target + Vector(VIEWS[view])
                rotation = (target-camera.location).to_track_quat('-Z', 'Y')
                camera.rotation_euler = rotation.to_euler()
                if points is not None:
                    framing[view] = fit_full_view(camera, rotation, points)
                image = folder / f'{index:02}_{view}.png'
                scene.render.filepath = str(image)
                bpy.ops.render.render(write_still=True)
                images[image.relative_to(args.out).as_posix()] = digest(image)
            receipt = {'source_frame':frame, **sample, 'images':images}
            if framing:
                receipt['camera_fit'] = framing
            poses.append(receipt)
        output.append({'id':clip['id'], 'native_case':clip['native_case'], 'native_sequence':clip['native_sequence'],
                       'source_sha256':clip['sha256'], 'poses':poses})
        source.animation_data.action = None
        bpy.data.actions.remove(action)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fbx', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--samples', type=int, required=True)
    parser.add_argument('--donor', type=Path, required=True)
    parser.add_argument('--skeleton', type=Path)
    parser.add_argument('--head-close', action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    plan = json.loads(args.plan.read_bytes())
    args.out.mkdir(parents=True, exist_ok=True)
    receipt = {'form':plan['form'], 'rig':plan['rig'], 'fbx_sha256':digest(args.fbx), 'catalog_sha256':plan['catalog_sha256'],
               'native_cloth_solver':False, 'cases':render(args, plan['clips'])}
    if args.head_close:
        receipt['framing'] = 'head_close'
    (args.out / 'combat_fbx_review.json').write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
