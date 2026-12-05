"""Preserve the source's global multiply overlay without a blank fake card."""
import argparse,hashlib,json,sys
from pathlib import Path
import bpy
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));ctrl=bpy.data.objects['BaiQi_Source_State_Controller'];folder=ROOT/'artifacts/baiqi_component_audit/variant_atlases_v2'
manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
for row in manifest['images']:
    name={'face':'BaiQi original face appearance','glasses':'BaiQi round gold glasses appearance','hair_front':'BaiQi bob front appearance','headdress':'BaiQi black gold headdress appearance'}[row['layer']]
    material=bpy.data.materials[name];node=next(n for n in material.node_tree.nodes if n.type=='TEX_IMAGE');image=bpy.data.images.load(str(ROOT/row['path']),check_existing=True);image.pack();node.image=image
changed=[]
materials={m for o in bpy.context.scene.objects if o.type=='MESH' for m in o.data.materials if m}
for material in materials:
    if material.name=='BaiQi original face appearance':continue # already composited with the original inverted iris mask
    if not material.use_nodes:continue
    nodes=material.node_tree.nodes;links=material.node_tree.links;bsdf=nodes.get('Principled BSDF')
    if bsdf is None:continue
    socket=bsdf.inputs['Base Color'];previous=socket.links[0].from_socket if socket.links else None
    mix=nodes.new('ShaderNodeMixRGB');mix.name='BaiQi original ArtMesh53 global multiply';mix.blend_type='MULTIPLY';mix.inputs[0].default_value=1
    if previous:links.new(previous,mix.inputs[1])
    else:mix.inputs[1].default_value=socket.default_value
    for index in range(3):
        driver=mix.inputs[2].driver_add('default_value',index).driver;v=driver.variables.new();v.name='state';v.targets[0].id=ctrl;v.targets[0].data_path='["source_state"]';driver.expression='0.073238956 if state==10 else 1.0'
    mix.inputs[2].default_value[3]=1;links.new(mix.outputs['Color'],socket);material['baiqi_source_global_drawable']='ArtMesh53';changed.append(material.name)
ctrl.id_properties_ui('constellation_phase').update(min=0,max=4)
ctrl['baiqi_source_global_effects']=json.dumps({'ArtMesh53':{'state':10,'role':'global multiply overlay with inverted iris mask; not a fifth star layer'}})
text=bpy.data.texts['BaiQi_Source_States.json'];text.clear();text.write(json.dumps(manifest,ensure_ascii=False,indent=2))
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path))
(out/'global_effect_report.json').write_text(json.dumps({'status':'pending_variant_review','source_candidate':a.candidate,'model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'source_drawable':'ArtMesh53','source_preset':'E-Face-AllBlack.exp3','face_method':'original inverted iris mask and multiply composite in the face atlas','other_materials':'sRGB 0.3 factor represented as linear 0.073238956','materials':changed,'constellation_layers':['S1','S2','S3','S4']},indent=2))
print('BAIQI_GLOBAL_MULTIPLY_CONNECTED',len(changed),flush=True)
