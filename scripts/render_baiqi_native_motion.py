"""Compare actual BaiQi and original Soul geometry under identical raw clips."""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy,numpy as np
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts'),str(ROOT/'tools/blender_libs'),str(ROOT/'vendor/UEFormat/plugins/blender')]
from io_scene_ueformat.importer.import_context import UEFormatImport
from io_scene_ueformat.options import UEAnimOptions,UEModelOptions
from qa_materials import MaterialReview
from qa_rig_preflight import preflight
p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);candidate=ROOT/a.candidate
bpy.ops.wm.open_mainfile(filepath=str(candidate));base=bpy.data.objects['BaiQi_FemaleFoundation'];arm=base.parent;scene=bpy.context.scene
ctrl=bpy.data.objects['BaiQi_Source_State_Controller'];ctrl['source_state']=0;ctrl.update_tag();bpy.context.view_layer.update()
candidate_meshes=[o for o in scene.objects if o.type=='MESH'];candidate_group=bpy.data.collections.new('Diagnostic BaiQi geometry');scene.collection.children.link(candidate_group)
for obj in candidate_meshes:
    for collection in list(obj.users_collection):collection.objects.unlink(obj)
    candidate_group.objects.link(obj)
before=set(bpy.data.objects);native_path=ROOT/'repro/game_reference/Hun_Body_Simple.uemodel'
UEFormatImport(UEModelOptions(scale_factor=1.,reorient_bones=False,import_sockets=False,import_morph_targets=False)).import_file(native_path)
loaded=list(set(bpy.data.objects)-before);reference_arm=next(o for o in loaded if o.type=='ARMATURE');reference=next(o for o in loaded if o.type=='MESH')
error=max(float(np.max(np.abs(np.array(b.matrix_local)-np.array(arm.data.bones[b.name].matrix_local)))) for b in reference_arm.data.bones);assert error<1e-5
world=reference.matrix_world.copy();reference.parent=arm;reference.matrix_world=world
for mod in reference.modifiers:
    if mod.type=='ARMATURE':mod.object=arm;mod.use_deform_preserve_volume=False
bpy.data.objects.remove(reference_arm,do_unlink=True)
reference_group=bpy.data.collections.new('Diagnostic original Soul geometry');scene.collection.children.link(reference_group)
for collection in list(reference.users_collection):collection.objects.unlink(reference)
reference_group.objects.link(reference)
material=bpy.data.materials.new('Original Soul reference clay');material.use_nodes=True;material.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value=(.36,.4,.44,1)
reference.data.materials.clear();reference.data.materials.append(material)
for poly in reference.data.polygons:poly.material_index=0
rig=preflight(arm,base,out);review=MaterialReview(candidate_meshes+[reference])
scene.render.engine='BLENDER_EEVEE';scene.render.resolution_x=scene.render.resolution_y=768;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';scene.view_settings.view_transform='AgX';scene.world=bpy.data.worlds.new('Native motion studio');scene.world.color=(.1,.1,.1)
for loc,energy in [((180,-330,340),2400000),((-260,-150,240),1300000),((0,260,340),1900000)]:
    data=bpy.data.lights.new('Native motion softbox','AREA');data.energy=energy;data.size=250;obj=bpy.data.objects.new(data.name,data);scene.collection.objects.link(obj);obj.location=loc;obj.rotation_euler=(Vector((0,0,145))-obj.location).to_track_quat('-Z','Y').to_euler()
data=bpy.data.cameras.new('Native motion camera');camera=bpy.data.objects.new(data.name,data);scene.collection.objects.link(camera);scene.camera=camera;data.type='ORTHO';data.ortho_scale=240;data.clip_end=10000
records=[];clips=[];actions=[]
for name in ['Hun_Unarmed_Idle_Loop','Hun_Unarmed_Run_Fwd_Loop','Hun_BaiShanDual_Attack_A']:
    path=ROOT/'repro/game_reference/animations'/(name+'.ueanim')
    UEFormatImport(UEAnimOptions(scale_factor=1.,override_skeleton=arm,import_curves=False)).import_file(path);action=arm.animation_data.action;assert action is not None;action.use_fake_user=True;actions.append(action)
    if action.slots:arm.animation_data.action_slot=action.slots[0]
    frames=sorted({round(float(action.frame_range[0])+(float(action.frame_range[1])-float(action.frame_range[0]))*t) for t in [0,.25,.5,.75,1]})
    clips.append({'id':name,'action':action.name,'frames':frames,'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    for frame in frames:
        scene.frame_set(frame);bpy.context.view_layer.update();root=arm.pose.bones['root'].head-arm.data.bones['root'].head_local;target=Vector((0,0,103))+root
        for kind in ['clay','textured']:
            review.apply(kind)
            for source in ['baiqi','original_soul']:
                candidate_group.hide_render=source!='baiqi';reference_group.hide_render=source!='original_soul'
                for view,angle in [('front',0),('side',90),('oblique',35)]:
                    radians=math.radians(angle);camera.location=target+Vector((500*math.sin(radians),-500*math.cos(radians),0));camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler();folder=out/name/source/kind;folder.mkdir(parents=True,exist_ok=True);file=folder/f'{frame:04}_{view}.png';scene.render.filepath=str(file);bpy.ops.render.render(write_still=True)
                    records.append({'clip':name,'frame':frame,'source':source,'pass':kind,'view':view,'path':file.relative_to(out).as_posix()})
    print('NATIVE_MOTION_RENDERED',name,frames,flush=True)
review.apply('textured');candidate_group.hide_render=False;reference_group.hide_render=True;arm.animation_data.action=actions[0]
if actions[0].slots:arm.animation_data.action_slot=actions[0].slots[0]
scene.frame_set(1);bpy.context.view_layer.update()
report={'kind':'actual_native_animation_geometry_comparison','model_sha256':hashlib.sha256(candidate.read_bytes()).hexdigest(),'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'native_mesh_sha256':hashlib.sha256(native_path.read_bytes()).hexdigest(),'native_rest_matrix_max_error':error,'rig_preflight':rig,'clips':clips,'images':records,'expected_images':180,'coverage_complete':len(records)==180,'status':'pending_visual_review','game_runtime_allowed':False,'limits':['Raw original clips; live AnimBP IK, postprocess and cloth physics are not simulated','Both geometries use the identical native armature, action slot and frame','The camera follows native root translation equally for both geometries']}
(out/'native_motion_manifest.json').write_text(json.dumps(report,indent=2));bpy.ops.wm.save_as_mainfile(filepath=str(out/'BaiQi_NativeMotionReview.blend'));print('BAIQI_NATIVE_MOTION_REVIEW_READY',len(records),flush=True)
