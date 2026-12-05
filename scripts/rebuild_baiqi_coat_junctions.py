"""Rebuild continuous coat surfaces and broaden the elbow skin transition."""
import argparse, hashlib, json, math, sys
from pathlib import Path
import bpy, bmesh, numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from baiqi_mesh_clip import clip_mesh
p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));base=bpy.data.objects['BaiQi_FemaleFoundation'];arm=base.parent;scale=195/1607
profile=np.array([(99,27,18,5,18),(110,24,17,5,17),(125,19,15,5,15),
                  (135,21,21,3,16),(145,24,19,4,16),(152,25,14,5,13),
                  (158,17,11,5,11),(162,10,8,5,8),(164,8,7,5,7)])
def smooth(z,k):
    i=max(0,min(len(profile)-2,int(np.searchsorted(profile[:,0],z)-1)));x,y=profile[i:i+2];t=float(np.clip((z-x[0])/(y[0]-x[0]),0,1));h=y[0]-x[0]
    def slope(j):
        lo,hi=max(0,j-1),min(len(profile)-1,j+1)
        return (profile[hi,k]-profile[lo,k])/(profile[hi,0]-profile[lo,0])
    return float((2*t**3-3*t*t+1)*x[k]+(t**3-2*t*t+t)*h*slope(i)+(-2*t**3+3*t*t)*y[k]+(t**3-t*t)*h*slope(i+1))
def depth(x,z):
    rx,ry,cy=[smooth(z,k) for k in [1,2,3]]
    return 12 if z>159 and abs(x)<5 else cy-ry*math.sqrt(max(.02,1-(x/rx)**2))
def weights_tree(obj,selected=None):
    vertices=[v for v in obj.data.vertices if selected is None or v.index in selected];tree=KDTree(len(vertices));weights={}
    for v in vertices:
        tree.insert(v.co,v.index);weights[v.index]={obj.vertex_groups[g.group].name:g.weight for g in v.groups}
    tree.balance();return tree,weights
def interpolate(tree,weights,co):
    result={}
    for _,index,d in tree.find_n(co,4):
        score=1/(d*d+.01)**2
        for n,w in weights[index].items():result[n]=result.get(n,0)+score*w
    total=sum(result.values());return {n:w/total for n,w in result.items()}
src=base.data.attributes['anatomy_source_object'];surf=base.data.attributes['anatomy_source_material']
skin={i for p in base.data.polygons if src.data[p.index].value==0 and surf.data[p.index].value==0 for i in p.vertices}
body_tree,body_weights=weights_tree(base,skin)
objects=[bpy.data.objects[n] for n in ['BaiQi open coat front and lapels','BaiQi coat side back','BaiQi coat side seam -1','BaiQi coat side seam 1']]
old={o.name:weights_tree(o) for o in objects}
front=objects[0];materials=list(front.data.materials)
with bpy.data.libraries.load(str(ROOT/'output/live2d_delta/baiqi_component_assembly_016/BaiQi_Assembly.blend'),link=False) as (source,target):
    target.meshes=[next(n for n in source.meshes if n.startswith('BaiQi open coat front and lapels'))]
front.data=target.meshes[0].copy();front.data.materials.clear()
for m in materials:front.data.materials.append(m)
for v in front.data.vertices:v.co.y=depth(v.co.x,v.co.z)
back=objects[1];nz,nu=120,80;vs=[];fs=[]
for i,z in enumerate(np.linspace(104,162,nz)):
    for j,t in enumerate(np.linspace(0,math.pi,nu)):
        vs.append((smooth(z,1)*math.cos(t),5+smooth(z,4)*math.sin(t),float(z)))
for i in range(nz-1):
    for j in range(nu-1):
        k=i*nu+j;fs.append((k,k+1,k+1+nu,k+nu))
data=bpy.data.meshes.new('BaiQi continuous coat back');data.from_pydata(vs,[],fs)
for m in back.data.materials:data.materials.append(m)
back.data=data
image=bpy.data.images.load(str(ROOT/'artifacts/baiqi_component_audit/body_layers/coat_physical.png'),check_existing=True);pixels=np.empty(len(image.pixels),dtype=np.float32);image.pixels.foreach_get(pixels);mask=pixels.reshape(2200,1400,4)[::-1,:,3]>.5;valid=np.flatnonzero(mask.any(axis=1))
for side in [-1,1]:
    obj=bpy.data.objects['BaiQi coat side seam '+str(side)];vs=[];fs=[];nz,nu=160,20
    for z in np.linspace(104,162,nz):
        py=int(np.clip(600-(z-165.35)/scale,0,2199));xs=np.flatnonzero(mask[py])
        if not len(xs):xs=np.flatnonzero(mask[valid[np.argmin(abs(valid-py))]])
        edge=(float(xs[0] if side<0 else xs[-1])-694.5)*scale;rx,ry=[smooth(z,k) for k in [1,2]]
        start=Vector((abs(edge),depth(edge,z)+.06,float(z)));end=Vector((rx,5,float(z)))
        phi=math.atan2((start.y-5)/ry,start.x/rx);span=max(.05,-phi)
        m0=Vector((-rx*math.sin(phi),ry*math.cos(phi),0))*span;m1=Vector((0,smooth(z,4),0))*span
        for t in np.linspace(0,1,nu):
            t=float(t);co=(2*t**3-3*t*t+1)*start+(t**3-2*t*t+t)*m0+(-2*t**3+3*t*t)*end+(t**3-t*t)*m1;co.x*=side;vs.append(co)
    for i in range(nz-1):
        for j in range(nu-1):
            k=i*nu+j;fs.append((k,k+1,k+1+nu,k+nu))
    data=bpy.data.meshes.new(obj.name+' continuous join');data.from_pydata(vs,[],fs)
    for m in obj.data.materials:data.materials.append(m)
    obj.data=data
capsules=[]
for side in ['l','r']:
    start=arm.data.bones['upperarm_'+side].head_local;end=arm.data.bones['lowerarm_'+side].head_local;axis=(end-start).normalized();capsules.append((start-axis*1.5,start+(end-start)*.6,4.75))
def distance(co):
    values=[]
    for start,end,r in capsules:
        axis=end-start;t=max(0,min(1,(co-start).dot(axis)/axis.length_squared));values.append((co-start-axis*t).length-r)
    return min(values)
for obj in objects:
    ws=[]
    for v in obj.data.vertices:
        existing=interpolate(*old[obj.name],v.co);skin=interpolate(body_tree,body_weights,v.co);t=max(0,min(1,(v.co.z-136)/10));t=t*t*(3-2*t)
        ws.append({n:existing.get(n,0)*(1-t)+skin.get(n,0)*t for n in set(existing)|set(skin)})
    obj.vertex_groups.clear();names={n for w in ws for n in w};groups={n:obj.vertex_groups.new(name=n) for n in sorted(names)}
    for v,w in zip(obj.data.vertices,ws):
        for n,value in w.items():
            if value>1e-7:groups[n].add([v.index],value,'REPLACE')
    clip_mesh(obj,distance)
    bm=bmesh.new();bm.from_mesh(obj.data);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(obj.data);bm.free()
    obj.data.normals_split_custom_set([(0,0,0)]*len(obj.data.loops))
    for poly in obj.data.polygons:poly.use_smooth=True
    obj['migration_status']='continuous_armhole_pending_pose_review'

# Smoothing the geometry exposed a narrow old weight transition at the elbow.
# Broaden that transition on the body and sleeves without moving any bones.
changed={}
for obj in [base]+[bpy.data.objects['BaiQi anatomical sleeve '+s] for s in ['l','r']]:
    count=0
    for side in ['l','r']:
        e=arm.data.bones['lowerarm_'+side].head_local;shoulder=arm.data.bones['upperarm_'+side].head_local;w=arm.data.bones['hand_'+side].head_local;axis=(w-shoulder).normalized()
        u=obj.vertex_groups.get('upperarm_'+side);l=obj.vertex_groups.get('lowerarm_'+side)
        if not u or not l:continue
        for v in obj.data.vertices:
            if (v.co-e).length>11:continue
            relevant={g.group:g.weight for g in v.groups if g.group in [u.index,l.index]};total=sum(relevant.values())
            if total<.9:continue
            t=max(0,min(1,((v.co-e).dot(axis)+8.5)/17));t=t*t*(3-2*t)
            u.add([v.index],total*(1-t),'REPLACE');l.add([v.index],total*t,'REPLACE');count+=1
    changed[obj.name]=count
cap=bpy.data.objects['BaiQi crown under hair']
for v in cap.data.vertices:
    if v.co.z>191:v.co.z+=1.1*min(1,(v.co.z-191)/4.5)
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path))
(out/'coat_junction_report.json').write_text(json.dumps({'status':'pending_shape_and_pose_review','source_candidate':a.candidate,'model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'armhole_radius_cm':4.75,'elbow_vertices_reweighted':changed,'changes':['Independent smooth rear profile removes radius clamp ridges','Front, side and rear boundaries use consistent coordinates','Coat armholes overlap the real sleeve root','Upper coat weights follow female shoulder skin','Elbow weights span a broader transition']},indent=2))
print('BAIQI_COAT_JUNCTIONS_REBUILT',flush=True)
