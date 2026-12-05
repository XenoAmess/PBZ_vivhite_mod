"""Apply confirmed exclusions to a pre-mouth-edit candidate, retaining sources."""
import argparse,hashlib,json,sys
from pathlib import Path
import bpy,numpy as np
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);scope=json.loads((ROOT/'characters/baiqi/user_exclusions.json').read_text(encoding='utf-8'))
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));base=bpy.data.objects['BaiQi_FemaleFoundation'];before=np.array([v.co[:] for v in base.data.vertices],dtype=np.float32).tobytes();ctrl=bpy.data.objects['BaiQi_Source_State_Controller'];states=json.loads(bpy.data.texts['BaiQi_Source_States.json'].as_string());indices={s['index'] for s in states['states'] if s['id'] in scope['excluded_variants']}
folder=ROOT/'artifacts/baiqi_component_audit/variant_atlases_user_scope_001';folder.mkdir(parents=True,exist_ok=True)
for row in states['images']:
    name={'face':'BaiQi original face appearance','glasses':'BaiQi round gold glasses appearance','hair_front':'BaiQi bob front appearance','headdress':'BaiQi black gold headdress appearance'}[row['layer']];material=bpy.data.materials[name];node=next(n for n in material.node_tree.nodes if n.type=='TEX_IMAGE');old=node.image;pixels=np.empty(len(old.pixels),dtype=np.float32);old.pixels.foreach_get(pixels);pixels=pixels.reshape(old.size[1],old.size[0],4);w,h=880,800;default=pixels[old.size[1]-h:old.size[1],0:w].copy()
    for index in indices:
        x=index%6*w;y=old.size[1]-(index//6+1)*h;pixels[y:y+h,x:x+w]=default
    image=bpy.data.images.new('BaiQi user-selected '+row['layer'],width=old.size[0],height=old.size[1],alpha=True);image.pixels.foreach_set(pixels.ravel());image.filepath_raw=str(folder/(row['layer']+'.png'));image.file_format='PNG';image.save();image.pack();node.image=image
    row['path']=image.filepath_raw;row['sha256']=hashlib.sha256(Path(image.filepath_raw).read_bytes()).hexdigest()
removed=[]
for material in list(bpy.data.materials):
    if not material.use_nodes:continue
    nodes=material.node_tree.nodes;links=material.node_tree.links;node=nodes.get('BaiQi original ArtMesh53 global multiply')
    if node:
        bsdf=nodes.get('Principled BSDF');previous=node.inputs[1].links[0].from_socket if node.inputs[1].links else None
        if previous:links.new(previous,bsdf.inputs['Base Color'])
        else:
            for link in list(bsdf.inputs['Base Color'].links):links.remove(link)
            bsdf.inputs['Base Color'].default_value=node.inputs[1].default_value
        for i in range(3):node.inputs[2].driver_remove('default_value',i)
        nodes.remove(node);removed.append(material.name)
    if 'baiqi_source_global_drawable' in material:del material['baiqi_source_global_drawable']
if 'baiqi_source_global_effects' in ctrl:del ctrl['baiqi_source_global_effects']
states['states']=[s for s in states['states'] if s['id'] not in scope['excluded_variants']];states['excluded_by_user']=scope['excluded_variants'];states['excluded_tile_indices_defaulted']=sorted(indices);text=bpy.data.texts['BaiQi_Source_States.json'];text.clear();text.write(json.dumps(states,ensure_ascii=False,indent=2));ctrl['source_state']=0;ctrl.update_tag();bpy.context.scene.frame_set(1);bpy.context.view_layer.update()
assert before==np.array([v.co[:] for v in base.data.vertices],dtype=np.float32).tobytes(),'Original mouth/body geometry changed'
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path));(folder/'manifest.json').write_text(json.dumps(states,ensure_ascii=False,indent=2),encoding='utf-8')
(out/'user_exclusions_report.json').write_text(json.dumps({'status':'remaining_accessory_choices_pending','source_candidate':a.candidate,'model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'body_geometry_unchanged':True,'mouth_geometry_source':a.candidate,'excluded_by_user':scope,'removed_global_effect_materials':removed,'excluded_state_tiles_replaced_with_default':sorted(indices),'game_runtime_allowed':False},ensure_ascii=False,indent=2),encoding='utf-8');print('BAIQI_CONFIRMED_EXCLUSIONS_APPLIED; original mouth geometry retained',flush=True)
