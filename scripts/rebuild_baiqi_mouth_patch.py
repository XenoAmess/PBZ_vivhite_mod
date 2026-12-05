"""Replace lip folds with a thin-plate surface fitted to surrounding female skin."""
import argparse,hashlib,json,sys
from pathlib import Path
import bpy,bmesh,numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));obj=bpy.data.objects['BaiQi_FemaleFoundation'];bm=bmesh.new();bm.from_mesh(obj.data);src=bm.faces.layers.int['anatomy_source_object'];mat=bm.faces.layers.int['anatomy_source_material'];z0=168.96
tree=BVHTree.FromPolygons([v.co for v in obj.data.vertices],[p.vertices[:] for p in obj.data.polygons])
def front_visible(co):
    hit=tree.ray_cast(Vector((co.x+.00001,-50,co.z+.00001)),Vector((0,1,0)),100)[0]
    return hit is not None and abs(hit.y-co.y)<.03
def radius(co):return ((co.x/4.2)**2+((co.z-z0)/1.1)**2)**.5
skin={v for f in bm.faces if f[src]==1 and f[mat]==7 for v in f.verts}
remove=[f for f in bm.faces if f[src]==1 and (f[mat]==0 or f[mat]==7 and f.calc_center_median().y<-3 and radius(f.calc_center_median())<.95)]
removed=len(remove);bmesh.ops.delete(bm,geom=remove,context='FACES');bmesh.ops.delete(bm,geom=[v for v in bm.verts if not v.link_faces],context='VERTS')
edges=[e for e in bm.edges if e.is_boundary and all(v.co.y<-3 and radius(v.co)<1.5 for v in e.verts)];assert len(edges)>8
vertices={v for e in edges for v in e.verts};adj={v:[] for v in vertices}
for e in edges:adj[e.verts[0]].append(e.verts[1]);adj[e.verts[1]].append(e.verts[0])
assert all(len(n)==2 for n in adj.values()),'Mouth patch boundary must be a single ring'
start=next(iter(vertices));ring=[start];previous=None;current=start
while True:
    nxt=next(v for v in adj[current] if v!=previous)
    if nxt==start:break
    assert nxt not in ring
    ring.append(nxt);previous,current=current,nxt
assert len(ring)==len(vertices)
skin={v for f in bm.faces if f[src]==1 and f[mat]==7 for v in f.verts}
controls={}
for v in list(ring)+[v for v in skin if v.co.y<-3 and 1<radius(v.co)<1.65 and abs(v.co.x)<6 and front_visible(v.co)]:
    key=(round(v.co.x,5),round(v.co.z-z0,5));controls[key]=min(controls.get(key,1e9),float(v.co.y))
coords=np.array(list(controls));values=np.array(list(controls.values()));coords/=np.array([4.2,1.1]);n=len(coords)
def kernel(r):return r*r*np.log(np.maximum(r,1e-12))
k=kernel(np.linalg.norm(coords[:,None,:]-coords[None,:,:],axis=2));poly=np.column_stack([np.ones(n),coords]);system=np.block([[k+np.eye(n)*.0001,poly],[poly.T,np.zeros((3,3))]])
coef=np.linalg.solve(system,np.concatenate([values,np.zeros(3)]))
def depth(x,z):
    q=np.array([x/4.2,(z-z0)/1.1]);return float(kernel(np.linalg.norm(coords-q,axis=1))@coef[:n]+np.array([1,*q])@coef[n:])
deform=bm.verts.layers.deform.verify();head=obj.vertex_groups['head'].index;uv=bm.loops.layers.uv['BaiQiCanvas'];slot=next(i for i,m in enumerate(obj.data.materials) if m.name=='BaiQi original face appearance');scale=195/1607
centre=bm.verts.new((0,depth(0,z0),z0));centre[deform][head]=1;new_faces=[];last=None
for fraction in [.25,.5,.75,1.]:
    if fraction==1:new=ring
    else:
        new=[]
        for v in ring:
            x,z=v.co.x*fraction,z0+(v.co.z-z0)*fraction;vert=bm.verts.new((x,depth(x,z),z));vert[deform][head]=1;new.append(vert)
    for i in range(len(ring)):
        j=(i+1)%len(ring)
        new_faces.append(bm.faces.new((centre,new[i],new[j])) if last is None else bm.faces.new((last[i],new[i],new[j],last[j])))
    last=new
for face in new_faces:face[src]=1;face[mat]=7;face.material_index=slot;face.smooth=True
bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
for face in bm.faces:
    if face[src]!=1 or face.material_index!=slot:continue
    for loop in face.loops:
        co=loop.vert.co;loop[uv].uv=((co.x/scale+694.5)/1400,1-(600-(co.z-165.35)/scale)/2200)
bm.to_mesh(obj.data);bm.free();obj.data.normals_split_custom_set([(0,0,0)]*len(obj.data.loops))
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path))
(out/'mouth_patch_report.json').write_text(json.dumps({'status':'pending_lit_and_clay_review','source_candidate':a.candidate,'model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'removed_lip_faces':removed,'boundary_vertices':len(ring),'new_patch_faces':len(new_faces),'thin_plate_control_points':n,'boundary_fit_max_error_cm':float(np.max(abs(k@coef[:n]+poly@coef[n:]-values))),'method':'Replace inherited lip folds with a thin-plate skin surface fitted to surrounding unmodified female skin; preserve painted expressions and native head binding.'},indent=2));print('BAIQI_MOUTH_PATCH_REBUILT',removed,len(ring),flush=True)
