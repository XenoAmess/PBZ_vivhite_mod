"""Give optional ponytails front/back volume and restore the short rear scalp."""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy,bmesh,numpy as np
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--candidate',default='output/live2d_delta/baiqi_component_assembly_018/BaiQi_Assembly.blend');p.add_argument('--output',default='output/live2d_delta/baiqi_component_assembly_019');a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));base=bpy.data.objects['BaiQi_FemaleFoundation'];arm=base.parent;ctrl=bpy.data.objects['BaiQi_Source_State_Controller'];obj=bpy.data.objects['BaiQi optional ponytails'];scale=195/1607
im=bpy.data.images.load(str(ROOT/'artifacts/baiqi_component_audit/body_layers/ponytails_enabled.png'),check_existing=True);arr=np.empty(len(im.pixels),dtype=np.float32);im.pixels.foreach_get(arr);mask=arr.reshape(2200,1400,4)[::-1,:,3]>.25
original=[v.co.copy() for v in obj.data.vertices]
def depth(x,z):
    py=int(np.clip(600-(z-165.35)/scale,0,2199));xs=np.flatnonzero(mask[max(0,py-1):min(2200,py+2)].any(axis=0));xs=xs[xs<694.5] if x<0 else xs[xs>694.5]
    if len(xs)<2:return 0
    centre=((float(xs[0])+float(xs[-1]))/2-694.5)*scale;radius=max(.25,(float(xs[-1])-float(xs[0]))/2*scale);return 2.1*math.sqrt(max(0,1-((x-centre)/radius)**2))
for v in obj.data.vertices:v.co.y=8-depth(v.co.x,v.co.z)
back=obj.copy();back.data=obj.data.copy();back.name='BaiQi optional ponytail back volume';bpy.context.scene.collection.objects.link(back)
for v in back.data.vertices:v.co.y=8+depth(v.co.x,v.co.z)
bm=bmesh.new();bm.from_mesh(back.data);bmesh.ops.reverse_faces(bm,faces=list(bm.faces));bm.to_mesh(back.data);bm.free();back['inferred_geometry']='Rear side follows source ponytail contour with authored depth'
# The original ponytail preset changes the rear hair silhouette. Removing the
# bob clumps alone would expose a bald skull, so add a fitted short hair cap.
cap=base.copy();cap.data=base.data.copy();cap.name='BaiQi optional short rear hair cap';bpy.context.scene.collection.objects.link(cap);bm=bmesh.new();bm.from_mesh(cap.data);src=bm.faces.layers.int['anatomy_source_object'];material=bm.faces.layers.int['anatomy_source_material']
keep=lambda f:(f[src]==0 and f[material]==5 or f[src]==1 and f[material]==7) and all(v.co.z>169 and v.co.y>2 for v in f.verts)
bmesh.ops.delete(bm,geom=[f for f in bm.faces if not keep(f)],context='FACES');bmesh.ops.delete(bm,geom=[v for v in bm.verts if not v.link_faces],context='VERTS');bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.normal_update()
for v in bm.verts:v.co+=v.normal*.65
bm.to_mesh(cap.data);bm.free();cap.data.materials.clear();cap.data.materials.append(bpy.data.materials['BaiQi side hair source color']);uv=cap.data.uv_layers.get('BaiQiCanvas') or cap.data.uv_layers.new(name='BaiQiCanvas')
for poly in cap.data.polygons:poly.material_index=0;poly.use_smooth=True
for loop in cap.data.loops:
    co=cap.data.vertices[loop.vertex_index].co;uv.data[loop.index].uv=((co.x*.65/scale+694.5)/1400,1-(600-(co.z-165.35)/scale)/2200)
cap.vertex_groups.clear();cap.vertex_groups.new(name='head').add(list(range(len(cap.data.vertices))),1,'REPLACE');cap['baiqi_source_parts']=json.dumps(['Bhair']);cap['migration_status']='alternate_scalp_pending_review'
for field in ['hide_render','hide_viewport']:
    driver=cap.driver_add(field).driver;v=driver.variables.new();v.name='state';v.targets[0].id=ctrl;v.targets[0].data_path='["source_state"]';driver.expression='state!=20'
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path));(out/'ponytail_volume_report.json').write_text(json.dumps({'status':'pending_multiview_review','model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'source_candidate':a.candidate,'objects':[obj.name,back.name,cap.name],'note':'Original ponytail texture and silhouette preserved; unseen depth is authored. Source controls remain Blender previews.'},indent=2));print('BAIQI_PONYTAIL_VOLUMES_READY',flush=True)
