"""Fit the real sleeve opening and rebuild a single pleated skirt surface."""
import argparse, hashlib, json, math, sys
from pathlib import Path
import bpy, bmesh, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform
from mathutils.kdtree import KDTree
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));base=bpy.data.objects['BaiQi_FemaleFoundation'];arm=base.parent;scale=195/1607
sleeves={};capsules=[]
for side in ['l','r']:
    obj=bpy.data.objects['BaiQi anatomical sleeve '+side];mesh=obj.data;mesh.calc_loop_triangles();triangles=[tuple(t.vertices) for t in mesh.loop_triangles];coords=[v.co.copy() for v in mesh.vertices]
    tree=BVHTree.FromPolygons(coords,triangles,all_triangles=True)
    weights=[{obj.vertex_groups[g.group].name:g.weight for g in v.groups} for v in mesh.vertices]
    sleeves[side]=(tree,triangles,coords,weights)
    start=arm.data.bones['upperarm_'+side].head_local;end=arm.data.bones['lowerarm_'+side].head_local;axis=(end-start).normalized();capsules.append((start-axis*1.5,start+(end-start)*.6,4.75))
def distance(co):
    values=[]
    for start,end,r in capsules:
        axis=end-start;t=max(0,min(1,(co-start).dot(axis)/axis.length_squared));values.append((co-start-axis*t).length-r)
    return min(values)
changes=[]
for obj in [o for o in bpy.data.objects if o.type=='MESH' and (o.name in ['BaiQi coat side back','BaiQi open coat front and lapels'] or o.name.startswith('BaiQi coat side seam'))]:
    changed=0
    for v in obj.data.vertices:
        d=abs(distance(v.co))
        if d>2.6 or v.co.z<136:continue
        side='l' if v.co.x>0 else 'r';tree,triangles,coords,weights=sleeves[side];point,normal,index,nearest=tree.find_nearest(v.co)
        if point is None or nearest>4:continue
        t=math.exp(-(d/.85)**2);old={obj.vertex_groups[g.group].name:g.weight for g in v.groups}
        va,vb,vc=triangles[index];bc=barycentric_transform(point,coords[va],coords[vb],coords[vc],Vector((1,0,0)),Vector((0,1,0)),Vector((0,0,1)))
        skin={}
        for vi,weight in zip([va,vb,vc],bc):
            for n,w in weights[vi].items():skin[n]=skin.get(n,0)+weight*w
        v.co=v.co.lerp(point+normal*.08,t)
        result={n:old.get(n,0)*(1-t)+skin.get(n,0)*t for n in set(old)|set(skin)};total=sum(result.values())
        for group in [g.group for g in v.groups]:obj.vertex_groups[group].remove([v.index])
        for n,w in result.items():
            if w/total>1e-7:(obj.vertex_groups.get(n) or obj.vertex_groups.new(name=n)).add([v.index],w/total,'REPLACE')
        changed+=1
    bm=bmesh.new();bm.from_mesh(obj.data);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(obj.data);bm.free();obj.data.normals_split_custom_set([(0,0,0)]*len(obj.data.loops))
    changes.append({'object':obj.name,'vertices_fit_to_actual_sleeve':changed})

obj=bpy.data.objects['BaiQi pleated skirt'];old=obj.data;materials=list(old.materials);names=list(obj.vertex_groups.keys());old_weights=[{g.group:g.weight for g in v.groups} for v in old.vertices];tree=KDTree(len(old.vertices))
for v in old.vertices:tree.insert(v.co,v.index)
tree.balance();im=bpy.data.images.load(str(ROOT/'artifacts/baiqi_component_audit/body_layers/skirt.png'),check_existing=True);pixels=np.empty(len(im.pixels),dtype=np.float32);im.pixels.foreach_get(pixels);mask=pixels.reshape(2200,1400,4)[::-1,:,3]>.5;valid=np.flatnonzero(mask.any(axis=1))
vs=[];fs=[];uvs=[];nz,nu=34,240;pleats=20
for i,t in enumerate(np.linspace(0,1,nz)):
    t=float(t);z=126-31.2*t;rx=17.5+9.5*t;ry=13+5.8*t;crease=t*t*(3-2*t)
    for j in range(nu):
        theta=2*math.pi*j/nu;fold=.75*math.cos(pleats*theta)*crease;hem=.5*(math.cos(pleats*theta)-1)*t**10
        vs.append(((rx+fold)*math.sin(theta),4.5-(ry+fold)*math.cos(theta),z+hem))
        py=int(np.clip(600-(z+hem-165.35)/scale,0,2199));xs=np.flatnonzero(mask[py])
        if not len(xs):xs=np.flatnonzero(mask[valid[np.argmin(abs(valid-py))]])
        mid=(float(xs[0])+float(xs[-1]))/2;half=(float(xs[-1])-float(xs[0]))*.475
        px=mid+half*math.sin(theta);uvs.append((px/1400,1-py/2200))
for i in range(nz-1):
    for j in range(nu):
        k=i*nu+j;next=i*nu+(j+1)%nu;fs.append((k,next,next+nu,k+nu))
data=bpy.data.meshes.new('BaiQi single pleated skirt surface');data.from_pydata(vs,[],fs)
for material in materials:data.materials.append(material)
uv=data.uv_layers.new(name='BaiQiCanvas')
for poly in data.polygons:
    poly.use_smooth=True
    for li in poly.loop_indices:uv.data[li].uv=uvs[data.loops[li].vertex_index]
obj.data=data;obj.vertex_groups.clear()
for name in names:obj.vertex_groups.new(name=name)
for v in data.vertices:
    weights={}
    for _,index,d in tree.find_n(v.co,4):
        score=1/(d*d+.1)**2
        for group,w in old_weights[index].items():weights[group]=weights.get(group,0)+score*w
    total=sum(weights.values())
    for group,w in weights.items():
        if w/total>1e-7:obj.vertex_groups[group].add([v.index],w/total,'REPLACE')
bm=bmesh.new();bm.from_mesh(data);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(data);bm.free()
if not any(m.type=='SOLIDIFY' for m in obj.modifiers):m=obj.modifiers.new('Skirt cloth thickness','SOLIDIFY');m.thickness=.12
obj['migration_status']='single_surface_skirt_pending_review';obj['inferred_geometry']='Authored circumferential pleats and scalloped hem; original front pigment and native cloth weights retained'

# Skin-coloured source pixels belong above the stocking edge, not in its dark
# cloth branch. Preserve the dark source folds while preventing skin bleed.
mat=bpy.data.materials['BaiQi stockings with continuous top edge'];n=mat.node_tree.nodes;l=mat.node_tree.links;bsdf=n['Principled BSDF'];mix=bsdf.inputs['Base Color'].links[0].from_node;previous=mix.inputs[1].links[0].from_socket
clamp=n.new('ShaderNodeVectorMath');clamp.operation='MINIMUM';clamp.inputs[1].default_value=(.07,.07,.07);l.new(previous,clamp.inputs[0]);l.new(clamp.outputs['Vector'],mix.inputs[1])
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path))
(out/'garment_junction_report.json').write_text(json.dumps({'status':'pending_shape_and_motion_review','source_candidate':a.candidate,'model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'coat_fit':changes,'skirt_pleats':pleats,'notes':['Armhole boundaries follow actual sleeve triangles and interpolate their native skin weights','A single continuous pleated skirt replaces overlapping inherited hem topology','Unseen rear garment geometry is authored, not claimed as original front artwork']},indent=2))
print('BAIQI_GARMENT_JUNCTIONS_FITTED',flush=True)
