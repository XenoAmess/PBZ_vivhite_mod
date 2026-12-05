"""Run BaiQi's maintained body and external choreography cases for both outfits."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from run_baiqi_dance_video import (
    BLENDER_SCRIPT, MOTIONS, RESOURCES, ROOT, SOURCE_FPS, digest, load_motion,
    resolve_executable, run, write_atomic,
)
from baiqi_hun_combat_review import make_plan, resolve_cases, verify_body_report, verify_fbx_report


SUITE = ROOT / 'qa/suites/baiqi_motion_acceptance_v1.json'
BODY_SCRIPT = ROOT / 'scripts/run_baiqi_cc0_motion_review.py'
REVIEW_SCRIPT = ROOT / 'scripts/render_baiqi_vmd_review.py'
FBX_COMBAT_SCRIPT = ROOT / 'scripts/render_baiqi_fbx_combat_review.py'
DEFAULT_BLENDER = Path('C:/Program Files/Blender Foundation/Blender 5.3/blender.exe')
RESOLUTION = (576, 576)


def save_json(path, row):
    write_atomic(path, (json.dumps(row, ensure_ascii=False, indent=2) + '\n').encode())


def review_dance(blender, args, case, form, model):
    motion = MOTIONS[case['motion']]
    content, end = load_motion(motion, args.archive_directory)
    first, expected_end = case['frame_range']
    if first != 0 or expected_end != end or case['source_fps'] != SOURCE_FPS:
        raise ValueError(f"The VMD duration differs from case {case['id']}.")
    config = {
        'case_id': case['id'], 'suite_sha256': digest(SUITE), 'form': form, 'model_sha256': digest(model),
        'vmd_sha256': hashlib.sha256(content).hexdigest(), 'source_fps': SOURCE_FPS,
        'renderer_sha256': {path.name: digest(path) for path in (
            REVIEW_SCRIPT, BLENDER_SCRIPT, ROOT / 'scripts/render_baiqi_cc0_fitting.py', BODY_SCRIPT)},
        'resolution': list(RESOLUTION), 'samples': args.samples, 'frame_range': case['frame_range'],
        'sample_frames': case['sample_frames'], 'views': case['views'], 'color_profile': 'reference104',
        'retarget': {name: motion[name] for name in ('unit', 'arm_rest_angle', 'foot_width')},
    }
    key = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:16]
    output = args.out / case['id'] / form / key
    output.mkdir(parents=True, exist_ok=True)
    vmd = output / 'motion.vmd'
    write_atomic(vmd, content)
    plan = output / 'plan.json'
    save_json(plan, config)
    command = [blender, '--disable-autoexec', '-b', str(model), '-t', str(args.threads),
               '--python-exit-code', '1', '--python', str(REVIEW_SCRIPT), '--', '--vmd', str(vmd),
               '--out', str(output), '--plan', str(plan)]
    print(f"{case['id']} {form}: {len(case['sample_frames']) * len(case['views'])} review frames", flush=True)
    run(command, output / 'blender.log')
    diagnostics_path = output / 'diagnostics.json'
    diagnostics = json.loads(diagnostics_path.read_bytes())
    expected = [{'frame': frame, 'view': view, 'path': f'f{frame:05d}_{view}.png'}
                for frame in case['sample_frames'] for view in case['views']]
    if diagnostics['images'] != expected or diagnostics['frame_range'] != case['frame_range']:
        raise ValueError(f'Incomplete render receipt for {case["id"]} {form}.')
    for row in expected:
        image = output / row['path']
        data = image.read_bytes()
        if (len(data) < 33 or data[:8] != b'\x89PNG\r\n\x1a\n' or data[-8:-4] != b'IEND'
                or struct.unpack_from('>II', data, 16) != RESOLUTION):
            raise ValueError(f'Incomplete or invalid PNG {image}.')
        row['sha256'] = hashlib.sha256(data).hexdigest()
    report = {**config, 'status': 'pending_visual_review', 'coverage_complete': True,
              'motion_credit': motion['credits'], 'motion_source': motion['url'],
              'archive_sha256': motion['archive_sha256'], 'checks': case['checks'], 'images': expected,
              'diagnostics_sha256': digest(diagnostics_path)}
    path = output / 'dance_review.json'
    save_json(path, report)
    return {'case_id': case['id'], 'form': form, 'report': path.relative_to(args.out).as_posix(),
            'sha256': digest(path), 'images': len(expected)}


def review_combat(blender, args, catalog_path, catalog, selected, models):
    plans, unresolved = make_plan(catalog['cases'], selected, args.combat_library.resolve(), digest)
    receipts = []
    native_fbx = all(model.suffix.casefold() == '.fbx' for model in models.values())
    renderer = FBX_COMBAT_SCRIPT if native_fbx else BODY_SCRIPT
    provenance = {'catalog_sha256':digest(catalog_path), 'selected_cases':selected,
                  'model_sha256':{form:digest(model) for form, model in models.items()},
                  'renderer_sha256':digest(renderer), 'samples':args.samples}
    if native_fbx:
        provenance['fbx_palette_sha256'] = digest(ROOT / 'scripts/baiqi_fbx_preview.py')
    key = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()[:12]
    for rig, clips in plans.items():
        skeleton = args.combat_library / 'HuaShira/Characters/Hero/Young_Hun/SkinParts/Hun_Young_Body.uemodel'
        for form, model in models.items():
            output = args.out / 'combat' / key / rig / form
            output.mkdir(parents=True, exist_ok=True)
            plan_path = output / 'plan.json'
            save_json(plan_path, {'catalog_sha256':digest(catalog_path), 'form':form, 'rig':rig, 'clips':clips})
            command = [blender, '--disable-autoexec', '-b', '-t', str(args.threads), '--python-exit-code', '1',
                       '--python', str(renderer), '--', '--out', str(output), '--samples', str(args.samples),
                       '--donor', str(args.donor.resolve())]
            if native_fbx:
                command += ['--fbx', str(model), '--plan', str(plan_path)]
            else:
                command += ['--candidate', str(model), '--native-plan', str(plan_path)]
            if rig == 'young':
                if not skeleton.is_file():
                    raise ValueError(f'Missing Young Hun motion source skeleton {skeleton}')
                command += ['--skeleton' if native_fbx else '--native-skeleton', str(skeleton.resolve())]
            print(f'Hun {rig} {form}: {len(clips)} sequence steps', flush=True)
            run(command, output / 'blender.log')
            path = output / ('combat_fbx_review.json' if native_fbx else 'motion_report.json')
            frames = verify_fbx_report(path, clips, model, digest) if native_fbx else verify_body_report(path, clips, digest)
            receipts.append({'form':form, 'rig':rig, 'report':path.relative_to(args.out).as_posix(), 'sha256':digest(path),
                             'clips':frames})
    status = 'pending_visual_review' if receipts else 'reference_only'
    if any(item['status'] == 'source_unavailable' for item in unresolved.values()):
        status = 'incomplete'
    report = {**provenance, 'suite':catalog['suite_id'], 'game_build':catalog['steam_build'],
              'status':status, 'case_notes':unresolved, 'reports':receipts}
    save_json(args.out / f'combat_acceptance_{key}.json', report)
    if report['status'] == 'incomplete':
        raise ValueError(f'Combat review has unavailable sources. See combat_acceptance_{key}.json.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--models', type=Path, help='Directory with both BaiQi_CC0_*.blend files or both combat FBXs.')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--case', action='append', default=[], help='Repeat to select body, game or dance cases.')
    parser.add_argument('--donor', type=Path, default=ROOT / 'artifacts/baiqi_cc0_047_rom_donor/Delta_SelfTest.blend')
    parser.add_argument('--archive-directory', type=Path, default=RESOURCES)
    parser.add_argument('--blender')
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--samples', type=int, default=8, help='EEVEE samples per dance review image.')
    parser.add_argument('--combat', action='store_true', help='Replay Hun combat cases from the retail catalogue.')
    parser.add_argument('--list-combat', action='store_true', help='List the combat case IDs and native asset classes.')
    parser.add_argument('--combat-shard', help='Select a one-based N/M shard of the full combat review.')
    parser.add_argument('--combat-library', type=Path, default=ROOT / 'artifacts/extracted/baiqi_hun_combat_clips')
    args = parser.parse_args()
    if min(args.threads, args.samples) <= 0 or len(set(args.case)) != len(args.case):
        parser.error('Use positive render settings and list each case once.')
    suite = json.loads(SUITE.read_bytes())
    combat_mode = args.combat or args.list_combat or args.combat_shard is not None
    if combat_mode:
        combat_path = ROOT / suite['native_combat']['catalog']
        combat = json.loads(combat_path.read_bytes())
        try:
            selected = resolve_cases(combat['cases'], args.case) if args.case else sorted(combat['cases'])
            if args.combat_shard:
                shard, total = map(int, args.combat_shard.split('/'))
                if args.case or not 1 <= shard <= total <= len(selected):
                    raise ValueError('Use N/M with 1 <= N <= M, without --case.')
                selected = selected[shard-1::total]
        except ValueError as error:
            parser.error(str(error))
        if args.list_combat:
            for case in selected:
                row = combat['cases'][case]
                print(f'{row["rig"]}\t{row["kind"]}\t{case}')
            return
    if args.models is None or args.out is None:
        parser.error('--models and --out are required for rendering.')
    rom_path = ROOT / suite['rom_suite']
    body_ids = {row['id'] for row in json.loads(rom_path.read_bytes())['cases']} | set(suite['native_actions'])
    dance = {row['id']: row for row in suite['external_actions']}
    if not combat_mode and (unknown := set(args.case) - (body_ids | dance.keys())):
        parser.error(f"Unknown cases {', '.join(sorted(unknown))}.")
    body_cases = [name for name in args.case if name in body_ids]
    dance_cases = [dance[name] for name in args.case if name in dance] if args.case else [
        row for row in dance.values() if row['required']]
    args.out = args.out.resolve()
    args.archive_directory = args.archive_directory.resolve()
    models = {form: (args.models / f'BaiQi_CC0_{form}.blend').resolve() for form in suite['forms']}
    if combat_mode and not all(model.is_file() for model in models.values()):
        fbx_models = {form: (args.models / f'BaiQi_Adult_{form}.fbx').resolve() for form in suite['forms']}
        if all(model.is_file() for model in fbx_models.values()):
            models = fbx_models
    for model in models.values():
        if not model.is_file():
            parser.error(f'Missing model {model}.')
    try:
        blender = resolve_executable('blender', args.blender, DEFAULT_BLENDER)
        args.out.mkdir(parents=True, exist_ok=True)
        if combat_mode:
            review_combat(blender, args, combat_path, combat, selected, models)
            return
        results = []
        for form, model in models.items():
            if not args.case or body_cases:
                output = args.out / 'body' / form
                output.mkdir(parents=True, exist_ok=True)
                command = [blender, '--disable-autoexec', '-b', '-t', str(args.threads), '--python-exit-code', '1',
                           '--python', str(BODY_SCRIPT), '--', '--candidate', str(model), '--donor',
                           str(args.donor.resolve()), '--suite', str(rom_path), '--out', str(output)]
                for case_id in body_cases:
                    command += ['--case', case_id]
                run(command, output / 'blender.log')
                path = output / 'motion_report.json'
                results.append({'suite': suite['rom_suite'], 'form': form, 'report': path.relative_to(args.out).as_posix(),
                                'sha256': digest(path)})
            results.extend(review_dance(blender, args, case, form, model) for case in dance_cases)
        save_json(args.out / 'motion_acceptance.json', {
            'suite': suite['suite_id'], 'version': suite['version'], 'suite_sha256': digest(SUITE),
            'status': 'pending_visual_review', 'selected_cases': args.case, 'reports': results,
        })
    except (OSError, ValueError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
