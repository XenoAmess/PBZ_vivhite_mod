"""Export the visible authored BaiQi mesh slots and their project textures."""

from hashlib import file_digest, sha256
import json
import os
from pathlib import Path

import unreal


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def main():
    stage_path = Path(os.environ['PBZ_BAIQI_RELEASE_STAGE'])
    out = Path(os.environ['PBZ_BAIQI_RELEASE_MESH_OUT'])
    out.mkdir(parents=True, exist_ok=True)
    texture_dir = out / 'textures'
    texture_dir.mkdir(exist_ok=True)
    stage = json.loads(stage_path.read_bytes())
    source = Path(unreal.Paths.project_dir()) / 'Plugins/HuaShira/Content/Mods/BaiQi054/Standalone/SK_BaiQi.uasset'
    assert digest(source) == stage['runtime_mesh_sha256']
    mesh = unreal.load_asset(stage['runtime_mesh'])
    native = unreal.BaiQiLodReviewLibrary
    inspection = json.loads(native.inspect_lod(mesh, 0))
    assert inspection == stage['inspection']
    sections = {row['slot']: row for row in inspection['sections'] if not row['disabled'] and 18 <= row['slot'] <= 43}
    assert set(sections) == set(range(18, 44))
    editor = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actor = editor.spawn_actor_from_class(unreal.SkeletalMeshActor, unreal.Vector(), unreal.Rotator(), transient=True)
    assert actor
    try:
        component = actor.get_component_by_class(unreal.SkeletalMeshComponent)
        component.set_skeletal_mesh_asset(mesh)
        component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        component.set_forced_lod(1)
        component.set_editor_property('cloth_blend_weight', 0.)
        native.advance_cloth_frame(component, 1. / 60, False)
        geometry = json.loads(native.sample_contact_geometry(component, 0, sorted(sections)))['sections']
        assert {item['slot'] for item in geometry} == set(sections)
    finally:
        editor.destroy_actor(actor)

    material_editor = unreal.MaterialEditingLibrary
    exported = {}
    for row in geometry:
        slot = row['slot']
        layout = json.loads(native.export_render_section_u_vs(mesh, slot))
        assert row['triangles'] == layout['triangles'] and len(row['triangles']) == 3 * sections[slot]['triangles']
        assert len(row['positions_cm']) * 2 == len(layout['uv0']) * 3
        row['uv0'] = layout['uv0']
        material = unreal.load_asset(stage['materials'][slot])
        row['material'] = material.get_name()
        overrides = material.get_editor_property('base_property_overrides')
        if overrides.get_editor_property('override_blend_mode'):
            blend_mode = overrides.get_editor_property('blend_mode')
        else:
            blend_mode = material.get_editor_property('parent').get_editor_property('blend_mode')
        row['masked'] = blend_mode == unreal.BlendMode.BLEND_MASKED
        row['maps'] = {}
        for parameter in material_editor.get_texture_parameter_names(material):
            texture = material_editor.get_material_instance_texture_parameter_value(material, parameter)
            if not isinstance(texture, unreal.Texture2D):
                continue
            path = texture.get_path_name()
            if not path.startswith(('/Game/BaiQi', '/HuaShira/Mods/BaiQi054/')):
                continue
            if path not in exported:
                name = f'{texture.get_name()}_{sha256(path.encode()).hexdigest()[:8]}.png'
                destination = texture_dir / name
                task = unreal.AssetExportTask()
                task.object = texture
                task.filename = str(destination)
                task.automated = True
                task.prompt = False
                task.replace_identical = True
                assert unreal.Exporter.run_asset_export_task(task) and destination.is_file(), path
                exported[path] = f'textures/{name}'
            row['maps'][str(parameter)] = exported[path]
        row['scalars'] = {str(parameter): material_editor.get_material_instance_scalar_parameter_value(material, parameter)
                          for parameter in material_editor.get_scalar_parameter_names(material)}
    assert digest(source) == stage['runtime_mesh_sha256']
    data = {'checkpoint': stage['model'], 'source_mesh_sha256': stage['runtime_mesh_sha256'],
            'source_stage_sha256': digest(stage_path), 'coat_slots': stage['runtime_wardrobe_slots'],
            'sections': geometry}
    destination = out / 'release_mesh.json'
    temporary = destination.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(data, separators=(',', ':')) + '\n', encoding='utf-8')
    temporary.replace(destination)
    print(f'BAIQI_RELEASE_MESH {len(geometry)} slots, {len(exported)} textures', flush=True)


if __name__ == '__main__':
    main()
