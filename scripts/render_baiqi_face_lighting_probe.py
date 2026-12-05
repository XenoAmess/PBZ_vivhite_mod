"""Separate mouth geometry shading from accessory shadow artifacts."""
import argparse,json,sys
from pathlib import Path
import bpy
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));scene=bpy.context.scene;ctrl=bpy.data.objects['BaiQi_Source_State_Controller'];ctrl['source_state']=24;ctrl.update_tag();scene.frame_set(25);bpy.context.view_layer.update();base=bpy.data.objects['BaiQi_FemaleFoundation'];meshes=[o for o in scene.objects if o.type=='MESH'];visible={o.name:o.hide_render for o in meshes}
for o in meshes:o.animation_data_clear()
scene.render.engine='BLENDER_EEVEE';scene.render.resolution_x=scene.render.resolution_y=900;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';scene.view_settings.view_transform='AgX';scene.world=bpy.data.worlds.new('Mouth lighting isolation');scene.world.color=(.1,.1,.1);lights=[]
for loc,energy in [((180,-330,340),2400000),((-260,-150,240),1300000),((0,260,340),1900000)]:
    data=bpy.data.lights.new('Mouth diagnostic softbox','AREA');data.energy=energy;data.size=250;lights.append(data);o=bpy.data.objects.new(data.name,data);scene.collection.objects.link(o);o.location=loc;o.rotation_euler=(Vector((0,0,148))-o.location).to_track_quat('-Z','Y').to_euler()
data=bpy.data.cameras.new('Mouth lighting diagnostic');cam=bpy.data.objects.new(data.name,data);scene.collection.objects.link(cam);scene.camera=cam;data.type='ORTHO';data.ortho_scale=38;data.clip_end=10000;cam.location=(0,-500,176);cam.rotation_euler=(Vector((0,0,176))-cam.location).to_track_quat('-Z','Y').to_euler()
for name,only_base,shadow in [('all',False,True),('base_only',True,True),('base_no_shadows',True,False)]:
    for o in meshes:o.hide_render=(o!=base) if only_base else visible[o.name]
    for light in lights:light.use_shadow=shadow
    bpy.context.view_layer.update();scene.render.filepath=str(out/(name+'.png'));bpy.ops.render.render(write_still=True)
(out/'probe_manifest.json').write_text(json.dumps({'kind':'diagnostic_only','candidate':a.candidate,'states':[24],'cases':['all','base_only','base_no_shadows']},indent=2));print('BAIQI_FACE_LIGHTING_ISOLATION_READY',flush=True)
