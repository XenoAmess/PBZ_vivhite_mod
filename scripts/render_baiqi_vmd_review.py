"""Render the maintained VMD sample frames using the video retarget and 104 lighting."""
import argparse
import json
import os
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_baiqi_vmd import (
    BaiQiBodyMotion, apply_reference_color, clear_floor, match_game_hair_shadows,
    read_vmd, setup_studio, stage_floor,
)


VIEWS = {'front': (0., 3.6, .29), 'oblique': (-2.05, 2.95, .29), 'back': (0., -3.6, .29)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vmd', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    spec = json.loads(args.plan.read_bytes())
    tracks = read_vmd(args.vmd)
    last = max(frames[-1] for frames, _ in tracks.values())
    frames, views = spec['sample_frames'], spec['views']
    if (not frames or frames != sorted(set(frames)) or frames[0] != 0 or frames[-1] != last
            or not views or len(set(views)) != len(views) or not set(views) <= VIEWS.keys()
            or spec['frame_range'] != [0, last] or spec['color_profile'] != 'reference104'):
        parser.error('The review plan does not match the VMD, view set, or color profile.')

    scene = bpy.context.scene
    camera = setup_studio(scene)
    width, height = spec['resolution']
    camera.data.ortho_scale = 1.98 * max(1., width / height)
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.fps = spec['source_fps']
    scene.eevee.taa_render_samples = spec['samples']
    scene.render.film_transparent = False
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.compression = 12
    scene.world = bpy.data.worlds.new('Motion review studio')
    scene.world.use_nodes = True
    backdrop = scene.world.node_tree.nodes.get('Background')
    backdrop.inputs['Color'].default_value = (.047, .062, .095, 1)
    backdrop.inputs['Strength'].default_value = .62
    match_game_hair_shadows(scene, [obj for obj in scene.objects if obj.type == 'MESH' and not obj.hide_render])
    stage_floor(scene)
    apply_reference_color(scene)

    rig = bpy.data.objects['Armature']
    shoes = bpy.data.objects['BaiQi midnight blue shoes']
    settings = spec['retarget']
    motion = BaiQiBodyMotion(rig, tracks, settings['unit'], settings['arm_rest_angle'], settings['foot_width'])
    report = {'frame_range': [0, last], 'sample_frames': frames, 'views': views, 'images': [], 'poses': []}
    for frame in frames:
        scene.frame_set(frame + 1)
        errors = motion.apply(frame)
        floor = clear_floor(rig, shoes)
        report['poses'].append({'frame': frame, 'foot_ik_target_error_mm': {side: round(1000 * value, 4)
                               for side, value in errors.items()}, 'floor_correction_mm': round(1000 * floor, 4)})
        hip = rig.pose.bones['J_Bip_C_Hips'].head
        focus = Vector((hip.x, hip.y, .83))
        for view in views:
            path = args.out / f'f{frame:05d}_{view}.png'
            if not (path.is_file() and path.stat().st_size):
                camera.location = focus + Vector(VIEWS[view])
                camera.rotation_euler = (focus - camera.location).to_track_quat('-Z', 'Y').to_euler()
                temporary = path.with_suffix(f'.{os.getpid()}.partial.png')
                scene.render.filepath = str(temporary.resolve())
                bpy.ops.render.render(write_still=True)
                temporary.replace(path)
            report['images'].append({'frame': frame, 'view': view, 'path': path.name})
    (args.out / 'diagnostics.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
