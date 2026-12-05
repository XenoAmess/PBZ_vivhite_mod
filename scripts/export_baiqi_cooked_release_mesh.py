"""Read the authored release geometry from a verified local Windows container."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
from shutil import copyfile
from struct import unpack_from

import numpy as np

from readback_baiqi_adult_form import GAME, cooked_path, export


OWNED_SLOTS = tuple(range(18, 44))
MAP_PREFIXES = ('/Game/BaiQi', '/HuaShira/Mods/BaiQi054/')


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def geometry_data(path):
    blob = path.read_bytes()
    magic, revision, length, json_size, kind = unpack_from('<4sIII4s', blob)
    assert (magic, revision, length, kind) == (b'glTF', 2, len(blob), b'JSON')
    gltf = json.loads(blob[20:20 + json_size])
    binary = blob[28 + json_size:]
    assert len(gltf['meshes']) == 1
    primitives = {gltf['materials'][row['material']]['name']: row for row in gltf['meshes'][0]['primitives']}

    def accessor(number):
        row = gltf['accessors'][number]
        view = gltf['bufferViews'][row['bufferView']]
        dtype = np.dtype({5123: '<u2', 5125: '<u4', 5126: '<f4'}[row['componentType']])
        width = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}[row['type']]
        offset = view.get('byteOffset', 0) + row.get('byteOffset', 0)
        return np.ndarray((row['count'], width), dtype=dtype, buffer=binary, offset=offset,
                          strides=(view.get('byteStride', dtype.itemsize * width), dtype.itemsize))

    return primitives, accessor


def export_maps(game, inspection, runtime, materials, out):
    export(game, inspection, 'json', list(materials.values()), runtime)
    states, assets = {}, set()
    for slot, name in materials.items():
        properties, = [row['Properties'] for row in read(inspection / (name + '.json'))
                       if row['Type'] == 'MaterialInstanceConstant']
        paths = {}
        for row in properties.get('TextureParameterValues', ()):
            path = (row.get('ParameterValue') or {}).get('ObjectPath', '')
            if path.startswith(MAP_PREFIXES):
                paths[row['ParameterInfo']['Name']] = path.split('.')[0]
        if slot == 24 and 'Albedo' not in paths:
            # This instance inherits the stocking atlas directly from its parent.
            assert properties['Parent']['ObjectPath'] == '/Game/BaiQiBridgeProbe/StockingDirect923/Materials/M_BaiQiStockingDirect923.0'
            paths['Albedo'] = '/Game/BaiQiBridgeProbe/StockingDirect923/Textures/T_Albedo'
        assert 'Albedo' in paths, name
        states[slot] = properties, paths
        assets.update(paths.values())
    export(game, inspection, 'export', ['uemodel', *(cooked_path(asset) + '.uasset' for asset in sorted(assets))], runtime)
    images = {}
    for path in inspection.rglob('*.png'):
        assert path.stem not in images, path.name
        images[path.stem] = path
    atlas = out / 'textures'
    atlas.mkdir(exist_ok=True)
    copied = {}
    for slot, (properties, paths) in states.items():
        maps = {}
        for parameter, path in paths.items():
            image = images[path.rsplit('/', 1)[-1]]
            target = atlas / image.name
            copyfile(image, target)
            maps[parameter] = target.relative_to(out).as_posix()
        copied[slot] = {'maps': maps, 'masked': properties.get('BasePropertyOverrides', {}).get('BlendMode') == 'BLEND_Masked',
                        'scalars': {row['ParameterInfo']['Name']: row['ParameterValue']
                                    for row in properties.get('ScalarParameterValues', ())}}
    return copied


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--game-paks', type=Path, default=GAME)
    args = parser.parse_args()
    stage = read(args.stage)
    manifest = read(args.runtime / 'manifest.json')
    for member in manifest['files']:
        assert Path(member['name']).name == member['name']
        assert digest(args.runtime / member['name']) == member['sha256'], member['name']

    inspection = args.out / 'private-readback'
    inspection.mkdir(parents=True, exist_ok=True)
    mesh_path = cooked_path(stage['runtime_mesh'].split('.')[0]) + '.uasset'
    export(args.game_paks, inspection, 'export', ['gltf', mesh_path], args.runtime)
    geometry, = inspection.rglob('SK_BaiQi.glb')
    primitives, accessor = geometry_data(geometry)
    selected = {row['slot']: row for row in stage['inspection']['sections'] if row['slot'] in OWNED_SLOTS}
    materials = {slot: cooked_path(stage['materials'][slot].split('.')[0]) for slot in OWNED_SLOTS}
    descriptions = export_maps(args.game_paks, inspection, args.runtime, materials, args.out)
    rows = []
    for slot in OWNED_SLOTS:
        name = stage['materials'][slot].split('.')[-1]
        primitive = primitives[name]
        indices = accessor(primitive['indices']).reshape(-1)
        assert len(indices) == 3 * selected[slot]['triangles'] and not selected[slot]['disabled']
        vertices, local_indices = np.unique(indices, return_inverse=True)
        attrs = primitive['attributes']
        positions = accessor(attrs['POSITION'])[vertices][:, [0, 2, 1]] * 100.
        normals = accessor(attrs['NORMAL'])[vertices][:, [0, 2, 1]]
        uv = accessor(attrs['TEXCOORD_0'])[vertices]
        assert np.isfinite(positions).all()
        rows.append({'slot': slot, 'material': name, 'positions_cm': positions.reshape(-1).tolist(),
                     'triangles': local_indices.tolist(), 'uv0': uv.reshape(-1).tolist(),
                     'normals': normals.reshape(-1).tolist(), **descriptions[slot]})
    result = {'checkpoint': stage['model'], 'source_mesh_sha256': stage['runtime_mesh_sha256'],
              'source_stage_sha256': digest(args.stage), 'verified_cooked_mesh_glb_sha256': digest(geometry),
              'coat_slots': stage['runtime_wardrobe_slots'], 'sections': rows}
    destination = args.out / 'release_mesh.json'
    temporary = destination.with_suffix('.tmp')
    temporary.write_text(json.dumps(result, separators=(',', ':')) + '\n', encoding='utf-8')
    temporary.replace(destination)
    print(f'BAIQI_COOKED_RELEASE_MESH {len(rows)} sections', flush=True)


if __name__ == '__main__':
    main()
