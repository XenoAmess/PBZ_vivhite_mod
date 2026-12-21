"""Build the public runtime-only Mod and a separate editable model archive."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


PAKS = 'ProjectPBZ/Content/Paks/~mods/'
SKIN = 'ProjectPBZ/PBZModLoader/mods/baiqi-native-skin/main.js'
VOICE = 'ProjectPBZ/PBZModLoader/mods/baiqi-voice/'


def runtime_names(model):
    return {f'{PAKS}{stem}_P.{extension}'
            for stem in (f'PBZOutfit_BaiQi_{model}', 'PBZOutfit_BaiQiSkinNative_147')
            for extension in ('pak', 'utoc', 'ucas')} | {SKIN}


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
    names = runtime_names(args.model)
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


def release_with_eve(args):
    """Bundle the verified public outfit and its outfit-specific Chinese combat voice bank."""
    source_path = args.base_mod
    if digest(source_path) != args.base_sha256.lower():
        raise ValueError('The public outfit ZIP does not match the release checksum.')
    with ZipFile(source_path) as source:
        meta = json.loads(source.read('manifest.json'))
        if (meta['kind'], meta['checkpoint'], meta['framework_slot']) != ('windows_mod', args.model, 7351):
            raise ValueError('Unexpected base outfit or slot.')
        expected = runtime_names(args.model)
        if set(meta['files']) != expected | {'README.md'}:
            raise ValueError('Unexpected files in the base outfit.')
        payload = {name: source.read(name) for name in expected}
        for name, data in payload.items():
            if sha256(data).hexdigest() != meta['files'][name]['sha256']:
                raise ValueError(f'Base outfit checksum mismatch for {name}')

    bank = args.eve_bank
    receipt = json.loads((bank / 'manifest.json').read_bytes())
    if (receipt['status'] != 'runtime_verified' or receipt['events'] != 39 or receipt['replacement_packages']
            or receipt['donor_sha256'] != '4f28e147eae8022dbc27e769b0247de06f7233980c1716056e035369ebd48c03'):
        raise ValueError('Expected a verified, outfit-specific 39-event bank.')
    names = {f'PBZOutfit_BaiQiEve_P.{ext}' for ext in ('pak', 'ucas', 'utoc')}
    if len(receipt['files']) != 3 or {row['name'] for row in receipt['files']} != names:
        raise ValueError('Unexpected voice container list.')
    for row in receipt['files']:
        data = (bank / row['name']).read_bytes()
        if len(data) != row['bytes'] or sha256(data).hexdigest() != row['sha256']:
            raise ValueError(f"Voice bank checksum mismatch for {row['name']}")
        payload[PAKS + row['name']] = data
    routes = (bank / 'eve-combat-data.js').read_bytes()
    if sha256(routes).hexdigest() != receipt['routing_sha256']:
        raise ValueError('Voice route checksum mismatch.')
    payload[VOICE + 'eve-combat-data.js'] = routes
    runtime = Path(__file__).resolve().parents[1] / 'mods/baiqi-voice'
    for name in ('main.js', 'preview.js'):
        payload[VOICE + name] = (runtime / name).read_bytes()
    payload['README.md'] = args.readme.read_bytes()
    container = json.loads((args.native_outfit / 'manifest.json').read_bytes())
    outfit_files = {f'PBZOutfit_BaiQi_{args.model}_P.{ext}' for ext in ('pak', 'ucas', 'utoc')}
    if (container['framework_slot'] != meta['framework_slot'] or container['replacement_packages']
            or container['outfit_id'] != 'PBZ_OutFit_BaiQi' or len(container['files']) != 3
            or {row['name'] for row in container['files']} != outfit_files):
        raise ValueError('Unexpected native material outfit.')
    for row in container['files']:
        data = (args.native_outfit / row['name']).read_bytes()
        if len(data) != row['bytes'] or sha256(data).hexdigest() != row['sha256']:
            raise ValueError(f"Native outfit checksum mismatch for {row['name']}")
        payload[PAKS + row['name']] = data
    payload[SKIN] = (runtime.parent / 'baiqi-native-skin/main.js').read_bytes()
    meta = {'kind': 'windows_mod', 'checkpoint': args.model, 'framework_slot': 7351,
            'base_mod_sha256': args.base_sha256.lower(), 'materials': 'native game parents',
            'source_candidate_archive_sha256': meta['candidate_archive_sha256']}
    meta['voice'] = {'language': 'Chinese', 'events': 39, 'author': 'limbic7',
                     'source': 'https://www.nexusmods.com/phantombladezero/mods/599?tab=files&file_id=3368',
                     'source_sha256': receipt['donor_sha256'], 'scope': 'local BaiQi combat'}
    destination = args.out / f'BaiQi_{args.model}_Windows_Mod_Eve.zip'
    if destination.resolve() == source_path.resolve():
        raise ValueError('Choose an output path separate from the base outfit.')
    print(destination.name, write_zip(destination, payload, meta))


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
    releases = {'mod': release_mod, 'model': release_model, 'mod-eve': release_with_eve}
    parser.add_argument('kind', choices=releases)
    parser.add_argument('--model', type=int, required=True)
    parser.add_argument('--readme', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--proof', type=Path)
    parser.add_argument('--model-dir', type=Path)
    parser.add_argument('--base-mod', type=Path)
    parser.add_argument('--base-sha256')
    parser.add_argument('--eve-bank', type=Path)
    parser.add_argument('--native-outfit', type=Path)
    args = parser.parse_args()
    if args.kind == 'mod' and not (args.candidate and args.proof):
        parser.error('mod requires --candidate and --proof')
    if args.kind == 'model' and not args.model_dir:
        parser.error('model requires --model-dir')
    if args.kind == 'mod-eve' and not (args.base_mod and args.base_sha256 and args.eve_bank and args.native_outfit):
        parser.error('mod-eve requires --base-mod, --base-sha256, --eve-bank and --native-outfit')
    args.out.mkdir(parents=True, exist_ok=True)
    releases[args.kind](args)


if __name__ == '__main__':
    main()
