"""Close hand diagnostics on both the female model and original Soul mesh."""
import argparse,json,sys
from pathlib import Path
import bpy,bmesh
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'tools/blender_libs'),str(ROOT/'vendor/UEFormat/plugins/blender')]
from qa_materials import MaterialReview
from io_scene_ueformat.importer.import_context import UEFormatImport
from io_scene_ueformat.options import UEModelOptions
p=argparse.ArgumentParser();p.add_argument('--run',default='output/live2d_delta/qa_runs/baiqi_components_014_metrics');p.add_argument('--output',default='output/live2d_delta/baiqi_component_assembly_014/hand_probe');args=p.parse_args(sys.argv[sys.argv.index('--')+1:]);run=ROOT/args.run;out=ROOT/args.output;out.mkdir(parents=True,exist_ok=True);report=json.loads((run/'sampling_report.json').read_text(encoding='utf-8'))
bpy.ops.wm.open_mainfile(filepath=str(run/'Delta_SelfTest.blend'));base=bpy.data.objects['BaiQi_FemaleFoundation'];arm=base.parent;case=next(c for c in report['clips'] if c['id']=='fingers');action=bpy.data.actions[case['action']];female=[o for o in bpy.context.scene.objects if o.type=='MESH' and not o.hide_render];before=set(bpy.data.objects)
UEFormatImport(UEModelOptions(scale_factor=1.,reorient_bones=False,import_sockets=False,import_morph_targets=False)).import_file(ROOT/'repro/game_reference/Hun_Body_Simple.uemodel');loaded=list(set(bpy.data.objects)-before);reference_arm=next(o for o in loaded if o.type=='ARMATURE');reference_mesh=next(o for o in loaded if o.type=='MESH');reference_arm.animation_data_create();reference_arm.animation_data.action=action;reference_arm.animation_data.action_slot=action.slots[0]
def hand_only(mesh):
    obj=mesh.copy();obj.data=mesh.data.copy();obj.name=mesh.name+' hand diagnostic';bpy.context.scene.collection.objects.link(obj);groups={g.index for g in obj.vertex_groups if g.name.endswith('_l') and any(g.name.startswith(n) for n in ['hand','wrist','thumb','index','middle','ring','pinky'])};bm=bmesh.new();bm.from_mesh(obj.data);deform=bm.verts.layers.deform.active
    bmesh.ops.delete(bm,geom=[f for f in bm.faces if not any(sum(v[deform].get(i,0) for i in groups)>.2 for v in f.verts)],context='FACES');bmesh.ops.delete(bm,geom=[v for v in bm.verts if not v.link_faces],context='VERTS');bm.to_mesh(obj.data);bm.free();return obj
female_hand=hand_only(base);native_hand=hand_only(reference_mesh);materials=MaterialReview([female_hand,native_hand]);materials.apply('clay');scene=bpy.context.scene;scene.render.resolution_x=768;scene.render.resolution_y=768;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';cam=scene.camera;cam.data.ortho_scale=32;images=[]
for obj in [o for o in bpy.context.scene.objects if o.type=='MESH']:obj.hide_render=True
for obj in list(bpy.data.objects):
    if obj.type=='MESH' and obj not in [female_hand,native_hand]:bpy.data.objects.remove(obj,do_unlink=True)
for source,target_arm,objects in [('female',arm,[female_hand]),('native',reference_arm,[native_hand])]:
    for obj in [female_hand,native_hand]:obj.hide_render=obj not in objects
    target_arm.animation_data.action=action;target_arm.animation_data.action_slot=action.slots[0]
    for sample in case['samples']:
        scene.frame_set(sample['frame']);bpy.context.view_layer.update();centre=target_arm.pose.bones['hand_l'].head+Vector((0,0,-6));palm=Vector((-.972,.036,-.231));assert abs(target_arm.pose.bones['middle_02_l'].rotation_quaternion.angle-arm.pose.bones['middle_02_l'].rotation_quaternion.angle)<1e-4,'Native reference action did not bind'
        for name,delta in [('front',Vector((0,-500,0))),('palm',palm*500),('oblique',Vector((330,-420,30)))]:
            cam.location=centre+delta;cam.rotation_euler=(centre-cam.location).to_track_quat('-Z','Y').to_euler();folder=out/source;folder.mkdir(exist_ok=True);path=folder/(f"{sample['frame']:03}_"+name+'.png');scene.render.filepath=str(path);bpy.ops.render.render(write_still=True);images.append({'source':source,'frame':sample['frame'],'view':name,'path':path.relative_to(out).as_posix()})
(out/'probe_manifest.json').write_text(json.dumps({'role':'diagnostic_hand_probe_not_full_acceptance','input_hashes':report['input_hashes'],'images':images,'status':'pending_visual_review'},indent=2));print('HAND_COMPARISON_PROBE_READY',len(images),flush=True)
