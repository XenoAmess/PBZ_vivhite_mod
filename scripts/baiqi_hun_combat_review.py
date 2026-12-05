"""Prepare native Hun clips and verify the resulting dual-outfit review receipts."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = (0., .25, .50, .75, 1.)


def resolve_cases(catalog, selectors):
    names = defaultdict(list)
    for case in catalog:
        names[case.rsplit('.', 1)[-1].casefold()].append(case)
    result = []
    for key in selectors:
        if key in catalog:
            result.append(key)
            continue
        matches = names[key.casefold()]
        if len(matches) != 1:
            message = ', '.join(matches) if matches else 'No matching action'
            raise ValueError(f'{key}: {message}. Use the full identifier shown by --list-combat.')
        result.append(matches[0])
    if len(set(result)) != len(result):
        raise ValueError('The selection refers to a combat case more than once.')
    return result


def clip_path(case, root):
    path = case['package']
    if path.startswith('ProjectPBZ/Plugins/'):
        folder, relative = path.removeprefix('ProjectPBZ/Plugins/').split('/Content/', 1)
        path = f'{folder.rsplit("/", 1)[-1]}/{relative}'
    return root / Path(path).with_suffix('.ueanim')


def tracks(identity, row, catalog, unused):
    kind = row['kind']
    if kind == 'AnimSequence':
        clock = row.get('timing', {})
        rate = clock.get('RateScale') or 1.
        duration = float(clock.get('SequenceLength', row['registry'].get('SequenceLength', 0.)))
        yield identity, [{'value':ratio if rate > 0. else 1. -ratio, 'timeline_seconds':ratio*duration/abs(rate)}
                         for ratio in (SAMPLES if duration > 0. else (0.,))]
        return
    timing = row['timing']
    if 'tracks' in timing:
        montage_rate = timing.get('RateScale', 1.)
        if not montage_rate:
            raise ValueError(f'Zero montage playback rate for {identity}')
        for track in timing['tracks']:
            for index, segment in enumerate(track['segments']):
                source = segment['source']
                if source is None:
                    raise ValueError(f'Unresolved segment {index} in {identity}')
                sequence = catalog[source]
                sequence_clock = sequence.get('timing', {})
                length = float(sequence_clock.get('SequenceLength', sequence['registry']['SequenceLength']))
                start, end = segment['source_start'], segment['source_end']
                # In the engine a negative source interval produces no playable time.
                # Preserve the original row in the catalogue and account for cooked rows at the end.
                if end < start and abs(segment['timeline_start'] - timing.get('SequenceLength', -1.)) <= .001:
                    unused.append({'slot':track['slot'], 'segment':index, 'reason':'negative_duration_after_playable_range'})
                    continue
                if length <= 0 or start < -.001 or end < start or end > length + .051 or segment['loops'] < 1:
                    raise ValueError(f'Invalid segment timing in {identity}: {segment}')
                rate = segment['play_rate'] * sequence_clock.get('RateScale', 1.)
                rate = rate if abs(rate) >= .0001 else 1.
                ordered = SAMPLES if rate > 0 else tuple(reversed(SAMPLES))
                ordered = ordered if end > start else (.0,)
                samples = []
                for ratio, shot in zip(SAMPLES, ordered):
                    source_time = start + (end-start)*shot
                    samples.append({'value':min(1., max(0., source_time/length)), 'source_seconds':source_time,
                                    'track':track['slot'], 'track_segment':index, 'loop_count':segment['loops'],
                                    'timeline_seconds':(segment['timeline_start']+(end-start)*ratio/abs(rate))/abs(montage_rate)})
                yield source, samples
        return
    for point in timing.get('samples', ()):
        if point['source'] is None:
            raise ValueError(f'Unresolved blend sample in {identity}')
        if point['use_single_frame']:
            keys = int(catalog[point['source']]['registry']['NumberOfSampledKeys'])
            ratios = (point['frame'] / max(1, keys-1),)
        else:
            ratios = SAMPLES
        yield point['source'], [{'value':ratio, 'blend_sample':point['coordinates']} for ratio in ratios]


def make_plan(catalog, selected, library, digest):
    result = defaultdict(list)
    dispositions = {}
    hashed = {}
    for case in selected:
        row = catalog[case]
        if row['kind'] == 'PoseAsset':
            dispositions[case] = {'status':'corrective_pose_reference', 'pose_names':row['timing']['poses']}
            continue
        segments = [segment for track in row.get('timing', {}).get('tracks', ()) for segment in track['segments']]
        if case.rsplit('.',1)[-1].startswith('Museum_') and segments and all(s['source'] is None for s in segments):
            dispositions[case] = {'status':'prototype_without_source', 'empty_segment_count':len(segments)}
            continue
        try:
            unused = []
            entries = list(tracks(case, row, catalog, unused))
            if not entries:
                raise ValueError('No renderable native segments')
            for source, _ in entries:
                sequence = catalog[source]
                path = clip_path(sequence, library)
                if not path.is_file():
                    raise ValueError(f'Missing local source clip {path}')
            for i, (source, samples) in enumerate(entries):
                sequence = catalog[source]
                path = clip_path(sequence, library)
                if path not in hashed:
                    hashed[path] = digest(path)
                key = sha256(f'{case}@{i}'.encode()).hexdigest()[:18]
                result[sequence['rig']].append({'id':key, 'native_case':case, 'native_sequence':source,
                                               'file':str(path), 'sha256':hashed[path], 'samples':samples})
            if unused:
                dispositions[case] = {'status':'playable_range_planned', 'non_playing_segments':unused}
        except (ValueError, KeyError) as error:
            dispositions[case] = {'status':'source_unavailable', 'reason':str(error)}
    return result, dispositions


def verify_body_report(path, clips, digest):
    body = json.loads(path.read_bytes())
    expected = {entry['id']:entry for entry in clips}
    rows = {row['id']:row for row in body['clips']}
    if rows.keys() != expected.keys():
        raise ValueError(f'Native rendered clips differ from plan in {path}')
    receipts = []
    for key, plan in expected.items():
        row = rows[key]
        if row['source_sha256'] != plan['sha256'] or len(row['samples']) != len(plan['samples']):
            raise ValueError(f'Incomplete source or sample receipt for {plan["native_case"]}')
        images = []
        for name in row['images']:
            if isinstance(name, dict):
                name = name['path']
            frame = path.parent / name
            if frame.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
                raise ValueError(f'Invalid render {frame}')
            images.append({'path':name, 'sha256':digest(frame)})
        if len(images) != 6 * len(plan['samples']):
            raise ValueError(f'Incomplete camera coverage for {plan["native_case"]}')
        receipts.append({'id':key, 'case':plan['native_case'], 'images':images})
    return receipts


def verify_fbx_report(path, clips, model, digest):
    proof = json.loads(path.read_bytes())
    expected = {entry['id']:entry for entry in clips}
    rows = {row['id']:row for row in proof['cases']}
    if proof['fbx_sha256'] != digest(model) or rows.keys() != expected.keys():
        raise ValueError(f'Native FBX or action coverage differs from plan in {path}')
    receipts = []
    for key, entry in expected.items():
        row = rows[key]
        if row['source_sha256'] != entry['sha256'] or len(row['poses']) != len(entry['samples']):
            raise ValueError(f'Incomplete FBX source or sample receipt for {entry["native_case"]}')
        images = []
        for pose in row['poses']:
            if len(pose['images']) != 3:
                raise ValueError(f'Incomplete FBX camera coverage for {entry["native_case"]}')
            for name, recorded_hash in pose['images'].items():
                if digest(path.parent / name) != recorded_hash:
                    raise ValueError(f'Damaged FBX render {name}')
                images.append({'path':name,'sha256':recorded_hash})
        receipts.append({'id':key,'case':entry['native_case'],'images':images})
    return receipts
