"""Build the Hun action acceptance catalogue from the installed retail asset registry."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
KINDS = frozenset(('AnimSequence', 'AnimMontage', 'AnimComposite', 'BlendSpace', 'BlendSpace1D',
                   'AimOffsetBlendSpace', 'AimOffsetBlendSpace1D', 'PoseAsset'))
SKELETONS = {
    '/HuaShira/Characters/Hero/Hero_Hun/Hun_Skin_Skeleton.Hun_Skin_Skeleton': 'adult',
    '/HuaShira/Characters/Hero/Young_Hun/Hun_Young_Skeleton.Hun_Young_Skeleton': 'young',
}
PERFORMANCE_ROOTS = ('/Game/PBZContent/Sequencer/', '/HuaShira/Animation/MetaHumanLipsync/',
                     '/HuaShira/Animation/SoundLip/', '/HuaShira/Animation/Seqs/')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + '.tmp')
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    pending.replace(path)


def package_table(listing):
    paths = {}
    for file in listing.read_text(encoding='utf-8-sig').splitlines():
        if not file.endswith('.uasset'):
            continue
        prefix, separator, relative = file.rpartition('/Content/')
        if not separator:
            continue
        mount = 'Game' if prefix == 'ProjectPBZ' else prefix.rsplit('/', 1)[-1]
        key = f'/{mount}/{relative.removesuffix(".uasset")}'.casefold()
        previous = paths.setdefault(key, file)
        if previous != file:
            raise ValueError(f'More than one package for {key}: {previous}, {file}')
    return paths


def read_catalog(registry):
    doc = json.loads(registry.read_bytes())
    rows = {f'{asset["package"]}.{asset["name"]}': asset for asset in doc['assets'] if asset['type'] in KINDS}
    return doc, rows


def skeleton(asset):
    reference = asset['tags'].get('Skeleton', '').split("'")
    return SKELETONS.get(reference[1]) if len(reference) == 3 else None


def family(asset):
    path = asset['package'].casefold()
    if '/locomotion/' in path or path.startswith('/advancedspecialmove/'):
        return 'movement'
    name = asset['name'].casefold()
    for category, markers in (
        ('reaction', ('hit', 'getup', 'hurt', 'dead', 'knock', 'lieback', 'lieface', 'death')),
        ('evasion', ('dodge', 'evade', 'roll', 'sidestep', 'shadowstep')),
        ('defense', ('parry', 'deflect', 'guard', 'block', 'counter', 'pojun')),
        ('execution', ('execution', 'execute', 'finisher', 'assassin', 'kill')),
        ('attack', ('attack', '_att_', 'combo', 'skill', 'slash', 'strike', 'shoot', 'weapon')),
    ):
        if any(marker in name for marker in markers):
            return category
    return 'other_hun_animation'


def object_path(value, aliases, by_package):
    if not value or not (path := value.get('ObjectPath')):
        return None
    if path.casefold() in aliases:
        return aliases[path.casefold()]
    package = path.rsplit('.', 1)[0]
    name = value.get('ObjectName', '').split("'")
    if len(name) == 3:
        key = f'{package}.{name[1]}'
        if key.casefold() in aliases:
            return aliases[key.casefold()]
    candidates = by_package.get(package.casefold(), ())
    return candidates[0] if len(candidates) == 1 else path


def normalize_timing(props, aliases, by_package):
    def segments(track):
        return [{
            'source': object_path(segment.get('AnimReference'), aliases, by_package),
            'timeline_start': segment['StartPos'], 'source_start': segment['AnimStartTime'],
            'source_end': segment['AnimEndTime'], 'play_rate': segment['AnimPlayRate'], 'loops': segment['LoopingCount'],
        } for segment in track.get('AnimSegments', ())]

    data = {key: props[key] for key in ('SequenceLength', 'RateScale') if key in props}
    if 'SlotAnimTracks' in props:
        data['tracks'] = [{'slot': row['SlotName'], 'segments': segments(row['AnimTrack'])} for row in props['SlotAnimTracks']]
        data['sections'] = [{'name': row['SectionName'], 'next': row['NextSectionName'],
                             'link_method': row.get('LinkMethod'), 'link_value': row.get('LinkValue'),
                             'slot': row.get('SlotIndex'), 'segment': row.get('SegmentIndex')}
                            for row in props.get('CompositeSections', ())]
    if 'AnimationTrack' in props:
        data['tracks'] = [{'slot':'Composite', 'segments':segments(props['AnimationTrack'])}]
    if 'SampleData' in props:
        data['axes'] = props.get('BlendParameters', [])
        data['samples'] = [{'source':object_path(row.get('Animation'), aliases, by_package), 'coordinates':row['SampleValue'],
                            'rate':row['RateScale'], 'use_single_frame':row['bUseSingleFrameForBlending'],
                            'frame':row['FrameIndexToSample']} for row in props['SampleData']]
    if 'PoseContainer' in props:
        data['poses'] = props['PoseContainer'].get('PoseFNames', [])
    return data


def build(args):
    registry, assets = read_catalog(args.registry)
    packages = package_table(args.packages)
    excluded = {}
    selected = {}
    tags_to_copy = ('SequenceLength', 'NumberOfSampledKeys', 'Source Frame Rate', 'AdditiveAnimType',
                    'bEnableRootMotion', 'AnimSyncMarkerList', 'ParentAsset')
    for identity, asset in assets.items():
        rig = skeleton(asset)
        if not rig:
            continue
        path = asset['package']
        if path.startswith(PERFORMANCE_ROOTS):
            excluded[identity] = next(prefix for prefix in PERFORMANCE_ROOTS if path.startswith(prefix))
            continue
        selected[identity] = {'kind': asset['type'], 'rig': rig, 'family': family(asset),
                              'package': packages.get(path.casefold()),
                              'registry': {key: asset['tags'][key] for key in tags_to_copy if key in asset['tags']}}
    package_to_action = defaultdict(list)
    for key, row in selected.items():
        package_to_action[row['package']].append(key)
    inputs = sorted({row['package'] for row in selected.values() if row['package'] and row['kind'] != 'AnimSequence'})
    (args.work / 'timing_packages.txt').write_text('\n'.join(inputs)+'\n', encoding='utf-8')
    sequences = sorted({row['package'] for row in selected.values() if row['package'] and row['kind'] == 'AnimSequence'})
    (args.work / 'sequence_packages.txt').write_text('\n'.join(sequences)+'\n', encoding='utf-8')
    errors = []
    seen = set()
    if args.timing:
        aliases = {key.casefold(): key for key in assets}
        by_package = defaultdict(list)
        for key, asset in assets.items():
            by_package[asset['package'].casefold()].append(key)
        timings = (line for path in args.timing for line in path.read_text(encoding='utf-8-sig').splitlines())
        for line in timings:
            row = json.loads(line)
            if 'error' in row:
                errors.append(row)
                continue
            for key in package_to_action[row['package']]:
                if key.rsplit('.', 1)[-1] != row['name']:
                    continue
                if selected[key]['kind'] != row['type'] or key in seen:
                    raise ValueError(f'Unexpected timing record for {key}')
                seen.add(key)
                timing = normalize_timing(row['timing'], aliases, by_package)
                selected[key]['timing'] = timing
                references = sorted({item['source'] for item in timing.get('samples', []) if item['source']} |
                                    {item['source'] for track in timing.get('tracks', [])
                                     for item in track['segments'] if item['source']})
                selected[key]['animation_references'] = [aliases.get(ref.casefold(), ref) for ref in references]
        referenced = {reference for row in selected.values() for reference in row.get('animation_references', [])}
        for identity in sorted(referenced & excluded.keys()):
            asset = assets[identity]
            selected[identity] = {'kind':asset['type'], 'rig':skeleton(asset), 'family':'referenced_by_combat',
                                  'package':packages.get(asset['package'].casefold()), 'registry':{
                                      key:asset['tags'][key] for key in tags_to_copy if key in asset['tags']}}
            del excluded[identity]
    else:
        referenced = set()
    metadata_gaps = sorted(key for key, row in selected.items() if row['kind'] != 'AnimSequence' and key not in seen)
    unmounted = sorted(key for key, row in selected.items() if not row['package'])
    counts = Counter(row['kind'] for row in selected.values())
    payload = {'schema_version':1, 'suite_id':'baiqi_hun_combat', 'steam_build':args.build,
               'registry_sha256':sha(args.registry), 'package_inventory_sha256':sha(args.packages),
               'registry_asset_count':registry['total_assets'], 'registry_dependency_nodes':registry['dependency_nodes'],
               'forms':['coat_on', 'coat_off'], 'counts':dict(sorted(counts.items())), 'cases':dict(sorted(selected.items()))}
    audit = {'case_count':len(selected), 'by_kind':counts, 'by_rig':Counter(row['rig'] for row in selected.values()),
             'excluded_performance_by_root':Counter(excluded.values()), 'unmounted_cases':unmounted,
             'missing_timing':metadata_gaps, 'timing_errors':errors,
             'unmatched_animation_references':sorted(referenced - assets.keys()),
             'other_rigs_in_hun_gameplay_directory':{
                 key:asset['tags'].get('Skeleton') for key,asset in assets.items()
                 if asset['package'].startswith('/PBZCombatAsset/ActorData/Players/Hun/') and skeleton(asset) is None}}
    save(args.out, payload)
    save(args.work / 'catalog_audit.json', audit)
    counts_only = ('case_count', 'by_kind', 'by_rig', 'excluded_performance_by_root')
    print(json.dumps({key:audit[key] for key in counts_only}, indent=2))
    print(f'{len(unmounted)} unmounted cases, {len(metadata_gaps)} timing records pending, {len(errors)} extraction errors')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--registry', required=True, type=Path)
    parser.add_argument('--packages', required=True, type=Path)
    parser.add_argument('--timing', type=Path, action='append', default=[])
    parser.add_argument('--build', required=True)
    parser.add_argument('--work', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    build(args)
