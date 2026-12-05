"""Build the public runtime-only Mod and a separate editable model archive."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


PAKS = 'ProjectPBZ/Content/Paks/~mods/'
SKIN = 'ProjectPBZ/PBZModLoader/mods/baiqi-native-skin/main.js'


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def encoded(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode('utf-8')


def write_zip(destination, payload, metadata):
    files = {name: {'bytes': len(data), 'sha256': sha256(data).hexdigest()} for name, data in payload.items()}
    with ZipFile(destination, 'w', compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for name, data in sorted(payload.items()):
            archive.writestr(name, data)
        archive.writestr('manifest.json', encoded({**metadata, 'files': files}))
    with ZipFile(destination) as archive:
        assert archive.testzip() is None
        for name, expected in files.items():
            assert sha256(archive.read(name)).hexdigest() == expected['sha256']
    return digest(destination)


def release_mod(args):
    proof = json.loads(args.proof.read_bytes())
    assert proof['checkpoint'] == args.model and proof['crc_passed']
    assert digest(args.candidate) == proof['sha256']
    names = {f'{PAKS}{stem}_P.{extension}' for stem in (f'PBZOutfit_BaiQi_{args.model}', 'PBZOutfit_BaiQiSkinNative_147')
             for extension in ('pak', 'utoc', 'ucas')} | {SKIN}
    with ZipFile(args.candidate) as source:
        manifest = json.loads(source.read('manifest.json'))
        assert manifest['checkpoint'] == args.model and manifest['framework_slot'] == 7351
        assert {name for name in source.namelist() if name.startswith('ProjectPBZ/')} == names
        payload = {name: source.read(name) for name in names}
        assert all(sha256(data).hexdigest() == manifest['sha256'][name] for name, data in payload.items())
    payload['README.md'] = args.readme.read_bytes()
    result = args.out / f'BaiQi_{args.model}_Windows_Mod.zip'
    checksum = write_zip(result, payload, {'checkpoint': args.model, 'kind': 'windows_mod',
        'framework_slot': 7351, 'reference_steam_build': manifest['steam_build'], 'candidate_archive_sha256': proof['sha256'],
        'offline_motion_samples': proof['existing_action_samples'], 'cooked_packages_verified': proof['windows_packages_verified']})
    print(result.name, checksum)


def release_model(args):
    evidence = json.loads((args.model_dir / 'model_readback.json').read_bytes())
    assert evidence['checkpoint'] == args.model
    assert {row['form'] for row in evidence['forms']} == {'coat_on', 'coat_off'}
    asset_names = {f'BaiQi_{args.model}_{form}.{suffix}' for form in ('coat_on', 'coat_off') for suffix in ('blend', 'glb')}
    names = asset_names | {'model_readback.json'}
    payload = {name: (args.model_dir / name).read_bytes() for name in names}
    assert all(payload[name] for name in names)
    payload['README.md'] = args.readme.read_bytes()
    result = args.out / f'BaiQi_{args.model}_Model_Archive.zip'
    checksum = write_zip(result, payload, {'checkpoint': args.model, 'kind': 'editable_model',
        'source_mesh_sha256': evidence['source_mesh_sha256'], 'source_stage_sha256': evidence['source_stage_sha256'],
        'formats': ['blend', 'glb'], 'model_scope': 'visible authored geometry, UVs and packed portable materials'})
    print(result.name, checksum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind', choices=('mod', 'model'))
    parser.add_argument('--model', type=int, required=True)
    parser.add_argument('--readme', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--proof', type=Path)
    parser.add_argument('--model-dir', type=Path)
    args = parser.parse_args()
    if args.kind == 'mod' and not (args.candidate and args.proof):
        parser.error('mod requires --candidate and --proof')
    if args.kind == 'model' and not args.model_dir:
        parser.error('model requires --model-dir')
    args.out.mkdir(parents=True, exist_ok=True)
    (release_mod if args.kind == 'mod' else release_model)(args)


if __name__ == '__main__':
    main()
