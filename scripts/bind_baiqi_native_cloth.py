"""Blend lower garments onto existing Soul cloth chains, preserving all bones."""
import argparse,hashlib,json,sys
from pathlib import Path
import bpy
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--candidate',default='output/live2d_delta/baiqi_component_assembly_017/BaiQi_Assembly.blend');p.add_argument('--output',default='output/live2d_delta/baiqi_component_assembly_018');a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));arm=bpy.data.objects['BaiQi_FemaleFoundation'].parent;segments=[]
for side in ['l','r']:
    for chain in range(3):
        n=f'bns_skirt_{chain}_01_{side}';m=f'bns_skirt_{chain}_02_{side}';segments.append((n,m,arm.data.bones[n].head_local.copy(),arm.data.bones[m].head_local.copy()))
objects=[o for o in bpy.data.objects if o.type=='MESH' and (o.name in ['BaiQi pleated skirt','BaiQi coat side back','BaiQi open coat front and lapels'] or o.name.startswith('BaiQi coat side seam'))];rows=[]
for obj in objects:
    original=[{obj.vertex_groups[g.group].name:g.weight for g in v.groups} for v in obj.data.vertices];names=set(n for w in original for n in w)|{n for row in segments for n in row[:2]};obj.vertex_groups.clear();groups={n:obj.vertex_groups.new(name=n) for n in sorted(names)};changed=0
    for v,base in zip(obj.data.vertices,original):
        t=max(0,min(1,(122-v.co.z)/27));factor=t*t*(3-2*t)*(.76 if obj.name=='BaiQi pleated skirt' else .64);weights={n:w*(1-factor) for n,w in base.items()}
        if factor>0:
            near=[]
            for n,m,start,end in segments:
                axis=end-start;u=max(0,min(1,(v.co-start).dot(axis)/axis.length_squared));distance=(v.co-start-axis*u).length;near.append((distance,n,m,u))
            chosen=sorted(near)[:2];scores=[1/(d*d+.5)**2 for d,*_ in chosen];total=sum(scores)
            for (_,n,m,u),score in zip(chosen,scores):weights[n]=weights.get(n,0)+factor*score/total*(1-u);weights[m]=weights.get(m,0)+factor*score/total*u
            changed+=1
        total=sum(weights.values())
        for name,w in weights.items():
            if w/total>1e-7:groups[name].add([v.index],w/total,'REPLACE')
    rows.append({'object':obj.name,'vertices_with_native_cloth_weights':changed})
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path));(out/'native_cloth_binding.json').write_text(json.dumps({'status':'pending_pose_review','model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'source_candidate':a.candidate,'native_bone_count':len(arm.data.bones),'objects':rows,'note':'Existing native cloth bones are reused; no new skeleton or physics asset is substituted. Offline ROM does not simulate live game cloth physics.'},indent=2));print('BAIQI_NATIVE_CLOTH_BOUND',len(objects),flush=True)
