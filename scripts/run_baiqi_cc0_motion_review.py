"""Replay maintained ROM cases and selected Adult Soul clips on a CC0 fitting."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'tools/blender_libs'),
                str(ROOT / 'vendor/UEFormat/plugins/blender')]

from baiqi_cc0_motion import Cc0Motion
from lock_baiqi_cc0_body import mesh_fingerprint
from qa_materials import MaterialReview
from render_baiqi_cc0_fitting import setup_studio


NATIVE_CLIPS = ('Hun_Unarmed_Idle_Loop', 'Hun_Unarmed_Run_Fwd_Loop', 'Hun_BaiShanDual_Attack_A')
NECK_ZONES = {'neck': (.0, .052, 1.320, 1.369)}
NECK_MATERIAL = 'BaiQi neck junction shading'
NECKLINE_PARTS = ('BaiQi fitted sleeveless blouse', 'BaiQi fitted sleeveless binding')
WAIST_PARTS = ('BaiQi fitted navy waist wrap', 'BaiQi pleated skirt')
FRINGE_PART = 'BaiQi bob front'
FRAME_PART = 'BaiQi round gold glasses'
ARM_ZONES = {'shoulder': (.125, .238, 1.190, 1.325), 'elbow': (.292, .363, 1.196, 1.319)}
VIEWS = {'front': (0, 1, 0), 'back': (0, -1, 0), 'side': (-1, 0, 0), 'oblique': (-.57, .82, 0)}
GAME_NON_SHADOW_SECTIONS = {'BaiQi bob front appearance', 'BaiQi side hair source color',
                            'BaiQi black gold headdress appearance', 'BaiQi round gold glasses appearance'}


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def set_action(armature, action):
    data = armature.animation_data_create()
    data.action = action
    if action.slots:
        data.action_slot = action.slots[0]


def load_source(path, names):
    with bpy.data.libraries.load(str(path), link=False) as (available, assets):
        assert set(names).issubset(available.actions), [name for name in names if name not in available.actions]
        assets.actions = list(names)
        assets.objects = ['Armature']
    soul = assets.objects[0]
    bpy.context.scene.collection.objects.link(soul)
    soul.name = 'Adult Soul motion source'
    return soul, dict(zip(names, assets.actions))


def load_native_skeleton(path):
    from io_scene_ueformat.importer.import_context import UEFormatImport
    from io_scene_ueformat.options import UEModelOptions

    before = set(bpy.data.objects)
    UEFormatImport(UEModelOptions(scale_factor=1., reorient_bones=False, import_sockets=False,
                                  import_morph_targets=False)).import_file(path)
    imported = set(bpy.data.objects) - before
    soul, = (obj for obj in imported if obj.type == 'ARMATURE')
    soul.hide_render = True
    for obj in imported - {soul}:
        bpy.data.objects.remove(obj, do_unlink=True)
    return soul


def load_cc0_control(path, body, cc0):
    with bpy.data.libraries.load(str(path), link=False) as (available, assets):
        assert 'Body' in available.objects
        assets.objects = ['Body']
    control = assets.objects[0]
    names = [material.name for material in body.data.materials]
    actual = [material.name for material in control.data.materials]
    assert len(names) == len(actual) and all(loaded == original or loaded.rsplit('.', 1)[0] == original
                                             for loaded, original in zip(actual, names))
    assert mesh_fingerprint(control, material_names=names) == mesh_fingerprint(body)
    bpy.context.scene.collection.objects.link(control)
    control.name = 'Original CC0 deformation control'
    control.hide_render = True
    control.parent = None
    control.matrix_world = body.matrix_world.copy()
    armature = next(modifier for modifier in control.modifiers if modifier.type == 'ARMATURE')
    old = armature.object
    assert [(bone.name, bone.matrix_local) for bone in old.data.bones] == [
        (bone.name, bone.matrix_local) for bone in cc0.data.bones
    ]
    assert not armature.use_deform_preserve_volume
    armature.object = cc0
    return control


def evaluated_points(obj, graph):
    return np.array([tuple(vertex.co) for vertex in obj.evaluated_get(graph).data.vertices])


class Stretch:
    def __init__(self, obj, zones, skin_only=False):
        self.obj = obj
        graph = bpy.context.evaluated_depsgraph_get()
        mesh = obj.evaluated_get(graph).data
        positions = evaluated_points(obj, graph)
        edges = np.array([tuple(edge.vertices) for edge in mesh.edges])
        lengths = np.linalg.norm(positions[edges[:, 0]] - positions[edges[:, 1]], axis=1)
        valid_skin = np.ones(len(edges), dtype=bool)
        if skin_only:
            skin = next(i for i, material in enumerate(mesh.materials) if material.name.split('.')[0].endswith('_SKIN'))
            ids = {mesh.loops[loop].edge_index for face in mesh.polygons if face.material_index == skin
                   for loop in face.loop_indices}
            valid_skin = np.array([edge.index in ids for edge in mesh.edges])
        self.regions = {}
        x, _, z = positions.T
        for name, (xmin, xmax, zmin, zmax) in zones.items():
            allowed = (abs(x) >= xmin) & (abs(x) < xmax) & (z > zmin) & (z < zmax)
            valid = valid_skin & allowed[edges[:, 0]] & allowed[edges[:, 1]] & (lengths > .00045)
            assert valid.any(), (obj.name, name)
            self.regions[name] = edges[valid], lengths[valid]

    def sample(self, graph):
        vertices = evaluated_points(self.obj, graph)
        assert np.isfinite(vertices).all(), self.obj.name
        result = {}
        for region, (edges, rest) in self.regions.items():
            ratios = np.linalg.norm(vertices[edges[:, 0]] - vertices[edges[:, 1]], axis=1) / rest
            result[region] = {'stretch_p95': float(np.percentile(ratios, 95)), 'stretch_max': float(ratios.max()),
                              'compression_p05': float(np.percentile(ratios, 5))}
        return result


def surface_tree(obj, graph, skin=False, *, material=None):
    mesh = obj.evaluated_get(graph).data
    coords = [v.co for v in mesh.vertices]
    mesh.calc_loop_triangles()
    slot = mesh.materials.find(material) if material is not None else None
    assert slot != -1, (obj.name, material)
    triangles = [tuple(triangle.vertices) for triangle in mesh.loop_triangles
                 if (slot is None or triangle.material_index == slot)
                 and (not skin or max(coords[i].z for i in triangle.vertices) < 1.305)]
    return BVHTree.FromPolygons(coords, triangles, all_triangles=True)


def render_kind(studio, camera, scene, row, target, out, kind, views, label, size):
    studio(kind)
    camera.data.ortho_scale = size
    for view in views:
        camera.location = target + Vector(VIEWS[view]) * 3
        camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
        relative = Path('samples') / row['id'] / kind / f'{label}_{view}.png'
        path = out / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        row['images'].append(relative.as_posix())


def prepare_studio(meshes, body, *, face_closeup=False):
    review = MaterialReview(meshes)
    body_mask = next(node for modifier in body.modifiers if modifier.type == 'NODES'
                     for node in modifier.node_group.nodes if node.type == 'SET_MATERIAL')
    mask_slot = body_mask.inputs['Material']
    actual = mask_slot.default_value
    gray = actual.copy()
    lit_skin = [review.clay[name] for name in ('BaiQi original face appearance',
                                               'BaiQi neck junction shading')] if face_closeup else []
    for material in [gray, *review.clay.values()]:
        for node in list(material.node_tree.nodes):
            if material in lit_skin and node.type == 'BSDF_DIFFUSE':
                for link in list(node.inputs['Color'].links):
                    material.node_tree.links.remove(link)
                node.inputs['Color'].default_value = (.38, .42, .45, 1)
                node.inputs['Roughness'].default_value = .55
            if node.type == 'EMISSION':
                for link in list(node.inputs['Color'].links):
                    material.node_tree.links.remove(link)
                node.inputs['Color'].default_value = (.38, .42, .45, 1)
                if material in lit_skin:
                    matte = material.node_tree.nodes.new('ShaderNodeBsdfDiffuse')
                    matte.inputs['Color'].default_value = (.38, .42, .45, 1)
                    matte.inputs['Roughness'].default_value = .55
                    for link in list(node.outputs[0].links):
                        material.node_tree.links.new(matte.outputs[0], link.to_socket)

    def apply(kind):
        review.apply(kind)
        mask_slot.default_value = gray if kind == 'clay' else actual

    return apply


def match_game_hair_shadows(scene, meshes):
    blockers = bpy.data.collections.new('BaiQi game character shadow casters')
    for obj in meshes:
        materials = {mat.name for mat in obj.data.materials if mat}
        if not materials or not materials.issubset(GAME_NON_SHADOW_SECTIONS):
            blockers.objects.link(obj)
    for obj in scene.objects:
        if obj.type == 'LIGHT':
            obj.light_linking.blocker_collection = blockers


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidate', required=True, type=Path)
    parser.add_argument('--donor', required=True, type=Path)
    parser.add_argument('--suite', default=Path('qa/suites/humanoid_v1_1.json'), type=Path)
    parser.add_argument('--cc0-control', default=Path('artifacts/anatomy_base/Base_Female.blend'), type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--render', choices=('full', 'triage', 'none'), default='full')
    parser.add_argument('--case', action='append', default=[], help='Limit the run to named cases or native clips.')
    parser.add_argument('--native-plan', type=Path, help='Replay the native sequence steps given in this plan.')
    parser.add_argument('--native-skeleton', type=Path, help='Use this UEFormat source mesh skeleton for a native plan.')
    parser.add_argument('--resolution', type=int, nargs=2, metavar=('WIDTH', 'HEIGHT'), default=(512, 512))
    parser.add_argument('--samples', type=int, default=24, help='Number of EEVEE samples per rendered image.')
    parser.add_argument('--view', choices=VIEWS, action='append', default=[], help='Render these views for each case.')
    parser.add_argument('--sample-index', type=int, action='append', default=[],
                        help='Render this zero-based pose index in each case.')
    parser.add_argument('--forearm-roll-share', type=float, default=1.)
    parser.add_argument('--neck-head-share', type=float, default=0.)
    parser.add_argument('--native-neck-closeup', action='store_true')
    parser.add_argument('--face-closeup', action='store_true', help='Frame the face and throat for head finish review.')
    parser.add_argument('--game-hair-shadows', action='store_true',
                        help='Match the game mesh shadow settings for hair, headdress and glasses.')
    parser.add_argument('--wardrobe-layer-contacts', action='store_true',
                        help='Record coat contact with the skirt and blouse during motion.')
    parser.add_argument('--neckline-contacts', action='store_true',
                        help='Record neck bridge contact with the blouse and its binding during motion.')
    parser.add_argument('--waist-seam-contacts', action='store_true',
                        help='Record intersections between the fitted waistband and the skirt.')
    parser.add_argument('--fringe-contacts', action='store_true',
                        help='Record fringe intersections with the head, glasses and rear locks.')
    parser.add_argument('--rear-lock-contacts', action='store_true',
                        help='Record intersections between the rear locks and the head.')
    parser.add_argument('--crown-contacts', action='store_true',
                        help='Record crown overlap with the head, fringe and glasses during motion.')
    parser.add_argument('--temple-contacts', action='store_true',
                        help='Record contact between each glasses temple and the head surface.')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    if min(args.resolution) <= 0 or args.samples <= 0 or any(index < 0 for index in args.sample_index):
        parser.error('Resolution and EEVEE samples must be positive. Pose indices start at zero.')
    if len(set(args.view)) != len(args.view) or len(set(args.sample_index)) != len(args.sample_index):
        parser.error('Each view and pose index may be selected once.')
    output = ROOT / args.out
    output.mkdir(parents=True, exist_ok=True)
    photo = ROOT / args.candidate
    donor = ROOT / args.donor
    suite_path = ROOT / args.suite
    spec = json.loads(suite_path.read_text(encoding='utf-8'))
    native_plan = json.loads(args.native_plan.read_bytes()) if args.native_plan else None
    if native_plan is not None and (args.case or not native_plan['clips']):
        parser.error('A native plan must contain clips and supplies its own case selection.')
    if args.native_skeleton and native_plan is None:
        parser.error('A native skeleton applies to a native plan.')
    donor_report = json.loads((donor.parent / 'sampling_report.json').read_text(encoding='utf-8'))
    assert donor_report['input_hashes']['suite'] == file_hash(suite_path)
    declared = [(case['id'], [sample['value'] for sample in case['samples']]) for case in spec['cases']]
    donor_cases = [(clip['id'], [sample['value'] for sample in clip['samples']]) for clip in donor_report['clips']]
    assert donor_cases == declared, 'Motion donor does not match the maintained sample grid.'
    assert set(args.case).issubset({case['id'] for case in spec['cases']} | set(NATIVE_CLIPS)), args.case
    bpy.ops.wm.open_mainfile(filepath=str(photo))
    scene = bpy.context.scene
    body = bpy.data.objects['Body']
    cc0 = bpy.data.objects['Armature']
    assert mesh_fingerprint(body) == body['baiqi_cc0_geometry_sha256']
    head = bpy.data.objects['BaiQi restored authored head and face']
    meshes = [obj for obj in scene.objects if obj.type == 'MESH' and not obj.hide_render]
    for obj in meshes:
        binding = [modifier for modifier in obj.modifiers if modifier.type == 'ARMATURE']
        assert len(binding) == 1 and binding[0].object == cc0 and not binding[0].use_deform_preserve_volume, obj.name
    wardrobe = [obj for obj in meshes if obj.name.startswith(('BaiQi fitted sleeveless',
                                                               'BaiQi fitted navy', 'BaiQi pleated',
                                                               'BaiQi open coat'))]
    layered = {obj.name: obj for obj in wardrobe}
    outer = layered.get('BaiQi open coat body') if args.wardrobe_layer_contacts else None
    under = [layered[name] for name in ('BaiQi pleated skirt', 'BaiQi fitted sleeveless blouse')] if outer else []
    if args.neckline_contacts:
        assert all(layered[name].matrix_world == head.matrix_world for name in NECKLINE_PARTS)
    if args.waist_seam_contacts:
        assert layered[WAIST_PARTS[0]].matrix_world == layered[WAIST_PARTS[1]].matrix_world
    if args.fringe_contacts or args.crown_contacts:
        fringe = bpy.data.objects[FRINGE_PART]
        frames = bpy.data.objects[FRAME_PART]
        assert head.matrix_world == fringe.matrix_world == frames.matrix_world
    if args.crown_contacts:
        crown = bpy.data.objects['BaiQi crown under hair']
        assert crown.matrix_world == head.matrix_world
    if args.fringe_contacts or args.rear_lock_contacts:
        rear_locks = [obj for obj in meshes if obj.name.startswith('BaiQi rear hair clump ')]
        assert len(rear_locks) == 23
        assert all(obj.matrix_world == head.matrix_world for obj in rear_locks)
    if args.temple_contacts:
        temples = [obj for obj in meshes if obj.name.startswith('BaiQi glasses temple ')]
        assert len(temples) == 2 and all(obj.matrix_world == head.matrix_world for obj in temples)
    checks = [Stretch(body, ARM_ZONES), Stretch(head, NECK_ZONES)]
    control_path = ROOT / args.cc0_control
    control = load_cc0_control(control_path, body, cc0)
    bpy.context.view_layer.update()
    control_check = Stretch(control, ARM_ZONES, skin_only=True)
    from io_scene_ueformat.importer.import_context import UEFormatImport
    from io_scene_ueformat.options import UEAnimOptions

    if args.native_skeleton:
        soul = load_native_skeleton(args.native_skeleton)
        actions = {}
    else:
        action_names = [] if native_plan else [row['action'] for row in donor_report['clips']]
        soul, actions = load_source(donor, action_names)
    assert 0 <= args.forearm_roll_share <= 1 and 0 <= args.neck_head_share <= 1
    transfer = Cc0Motion(soul, cc0, args.forearm_roll_share, args.neck_head_share)
    camera = setup_studio(scene)
    if args.game_hair_shadows:
        match_game_hair_shadows(scene, meshes)
    lights = {obj.name: obj.location.copy() for obj in scene.objects if obj.type == 'LIGHT'}
    scene.render.resolution_x, scene.render.resolution_y = args.resolution
    scene.eevee.taa_render_samples = args.samples
    studio = prepare_studio(meshes, body, face_closeup=args.face_closeup)
    rows = []

    def assess(case_id, group, action, samples, source_hash=None):
        if any(index >= len(samples) for index in args.sample_index):
            raise ValueError(f'{case_id} has {len(samples)} poses. The requested index is out of range.')
        if args.render == 'none':
            render_indices = set()
        elif args.sample_index:
            render_indices = set(args.sample_index)
        elif args.render == 'triage':
            render_indices = {0, len(samples) // 2, len(samples) - 1}
        else:
            render_indices = range(len(samples))
        views = args.view or spec['views'][group]
        set_action(soul, action)
        row = {'id': case_id, 'group': group, 'samples': [], 'images': [], 'source_sha256': source_hash}
        rows.append(row)
        for index, sample in enumerate(samples):
            scene.frame_set(sample['frame'])
            bpy.context.view_layer.update()
            transfer.apply()
            bpy.context.view_layer.update()
            graph = bpy.context.evaluated_depsgraph_get()
            metrics = {}
            for check in checks:
                metrics.update(check.sample(graph))
            baseline_metrics = control_check.sample(graph)
            skin = surface_tree(body, graph, skin=True)
            surfaces = {obj.name: surface_tree(obj, graph) for obj in wardrobe}
            intersections = {name: len(skin.overlap(surface)) for name, surface in surfaces.items()}
            alignment = max(math.degrees(error) for error in transfer.angle_errors().values())
            row['samples'].append({**sample, 'metrics': metrics, 'original_cc0_metrics': baseline_metrics,
                                   'max_mapped_segment_error_degrees': alignment,
                                   'intersecting_skin_apparel_triangle_pairs': intersections})
            if outer:
                coat = surfaces[outer.name]
                row['samples'][-1]['intersecting_coat_underlayer_triangle_pairs'] = {
                    obj.name: len(coat.overlap(surfaces[obj.name])) for obj in under}
            if args.neckline_contacts:
                neck = surface_tree(head, graph, material=NECK_MATERIAL)
                row['samples'][-1]['intersecting_neckline_triangle_pairs'] = {
                    name: len(neck.overlap(surfaces[name])) for name in NECKLINE_PARTS}
            if args.waist_seam_contacts:
                band, skirt = (surfaces[name] for name in WAIST_PARTS)
                row['samples'][-1]['intersecting_waist_seam_triangle_pairs'] = len(band.overlap(skirt))
            if args.fringe_contacts or args.rear_lock_contacts or args.temple_contacts or args.crown_contacts:
                head_surface = surface_tree(head, graph)
            if args.fringe_contacts or args.rear_lock_contacts:
                lock_surfaces = {lock.name: surface_tree(lock, graph) for lock in rear_locks}
            if args.fringe_contacts or args.crown_contacts:
                front = surface_tree(fringe, graph)
                glasses = surface_tree(frames, graph)
            if args.fringe_contacts:
                row['samples'][-1]['intersecting_fringe_triangle_pairs'] = {
                    'head': len(front.overlap(head_surface)),
                    'glasses': len(front.overlap(glasses)),
                    'rear_locks': sum(len(front.overlap(lock)) for lock in lock_surfaces.values()),
                }
            if args.crown_contacts:
                crown_surface = surface_tree(crown, graph)
                row['samples'][-1]['intersecting_crown_triangle_pairs'] = {
                    'head': len(crown_surface.overlap(head_surface)),
                    'fringe': len(crown_surface.overlap(front)),
                    'glasses': len(crown_surface.overlap(glasses)),
                }
            if args.rear_lock_contacts:
                row['samples'][-1]['intersecting_rear_lock_head_triangle_pairs'] = {
                    name: len(head_surface.overlap(lock)) for name, lock in lock_surfaces.items()}
            if args.temple_contacts:
                row['samples'][-1]['intersecting_glasses_temple_head_triangle_pairs'] = {
                    temple.name: len(head_surface.overlap(surface_tree(temple, graph))) for temple in temples}
            if index not in render_indices:
                continue
            camera_height, size = {'neck': (1.39, .57), 'arms': (1.13, 1.60), 'body': (.82, 1.95)}[group]
            root = cc0.pose.bones['Root'].head
            target = root + Vector((0, 0, camera_height))
            if source_hash and args.native_neck_closeup:
                target = cc0.pose.bones['J_Bip_C_Head'].head + Vector((0, 0, .040))
            if args.face_closeup:
                head_pose = cc0.pose.bones['J_Bip_C_Head']
                target = head_pose.head + (head_pose.matrix.to_quaternion() @
                                           head_pose.bone.matrix_local.to_quaternion().inverted()) @ Vector((0, 0, .075))
                size = .30
            for name, studio_location in lights.items():
                scene.objects[name].location = studio_location + root
            for kind in spec['passes']:
                render_kind(studio, camera, scene, row, target, output, kind, views, f'{index:02}', size)
            studio('textured')
        print('BAIQI_CC0_CASE', case_id, len(row['samples']), len(row['images']), flush=True)

    for clip in (() if native_plan else donor_report['clips']):
        if args.case and clip['id'] not in args.case:
            continue
        samples = [{key: sample[key] for key in ('frame', 'value', 'label')} for sample in clip['samples']]
        assess(clip['id'], clip['group'], actions[clip['action']], samples)

    for name in (() if native_plan else NATIVE_CLIPS):
        if args.case and name not in args.case:
            continue
        path = ROOT / 'repro/game_reference/animations' / (name + '.ueanim')
        UEFormatImport(UEAnimOptions(scale_factor=1., override_skeleton=soul, import_curves=False)).import_file(path)
        action = soul.animation_data.action
        assert action is not None, name
        start, stop = (float(frame) for frame in action.frame_range)
        samples = [{'frame': round(start + (stop - start) * fraction), 'value': fraction}
                   for fraction in (0., .25, .5, .75, 1.)]
        assess(name, 'neck' if args.native_neck_closeup else 'body', action, samples, file_hash(path))

    if native_plan:
        importer = UEFormatImport(UEAnimOptions(scale_factor=1., override_skeleton=soul, import_curves=False))
        for clip in native_plan['clips']:
            path = Path(clip['file'])
            source_hash = file_hash(path)
            if source_hash != clip['sha256']:
                raise ValueError(f'Native motion changed after the plan was prepared: {path}')
            importer.import_file(path)
            action = soul.animation_data.action
            if action is None:
                raise ValueError(f'No animation imported for {path}')
            start, stop = (float(frame) for frame in action.frame_range)
            samples = [{**sample, 'frame': round(start + (stop - start)*sample['value'])} for sample in clip['samples']]
            assess(clip['id'], 'body', action, samples, source_hash)
            rows[-1]['native_case'] = clip['native_case']
            rows[-1]['native_sequence'] = clip['native_sequence']
            soul.animation_data.action = None
            bpy.data.actions.remove(action)

    flags = []
    inherited_flags = []
    for row in rows:
        for sample in row['samples']:
            for region, metrics in sample['metrics'].items():
                for key, limit in spec['thresholds'][region].items():
                    if metrics[key] > limit:
                        flag = {'case': row['id'], 'frame': sample['frame'], 'region': region,
                                'metric': key, 'value': metrics[key], 'limit': limit}
                        original = sample['original_cc0_metrics'].get(region, {}).get(key)
                        if original is not None and original > limit and abs(original - metrics[key]) < 1e-4:
                            inherited_flags.append({**flag, 'original_cc0_value': original})
                        else:
                            flags.append(flag)
    coverage = (not args.case and not args.view and not args.sample_index and not native_plan and args.render == 'full'
                and all(len(row['images']) == len(row['samples']) * 6 for row in rows))
    studio('textured')
    assert mesh_fingerprint(body) == body['baiqi_cc0_geometry_sha256']
    report = {'status': 'failed' if flags else 'pending_review', 'game_runtime_allowed': False,
              'model_sha256': file_hash(photo), 'suite_sha256': file_hash(suite_path), 'suite_version': spec['version'],
              'donor_sha256': file_hash(donor), 'runner_sha256': file_hash(Path(__file__)),
              'retarget_sha256': file_hash(Path(__file__).with_name('baiqi_cc0_motion.py')),
              'mapped_bones': len(transfer.links), 'render_profile': args.render,
              'render_options': {'resolution': list(args.resolution), 'samples': args.samples,
                                 'views': args.view, 'sample_indices': args.sample_index},
              'forearm_roll_share': args.forearm_roll_share, 'neck_head_share': args.neck_head_share,
              'native_neck_closeup': args.native_neck_closeup,
              'native_plan_sha256': file_hash(args.native_plan) if native_plan else None,
              'native_source_skeleton_sha256': file_hash(args.native_skeleton) if args.native_skeleton else None,
              'face_closeup': args.face_closeup,
              'game_hair_shadows': args.game_hair_shadows,
              'full_render_coverage': coverage, 'flags': flags, 'inherited_cc0_flags': inherited_flags,
              'original_cc0_sha256': file_hash(control_path), 'clips': rows,
              'limits': ['Adult Soul motion samples exclude runtime AnimBP, IK and physics.',
                         'Apparel intersection counts require visual review and include intentional overlap.']}
    (output / 'motion_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
