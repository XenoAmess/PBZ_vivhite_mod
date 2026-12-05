"""Close the inherited neutral mouth slit beneath the source's painted mouths."""
import argparse,hashlib,json,sys
from pathlib import Path
import bpy,bmesh,numpy as np
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));obj=bpy.data.objects['BaiQi_FemaleFoundation'];arm=obj.parent
bm=bmesh.new();bm.from_mesh(obj.data);src=bm.faces.layers.int['anatomy_source_object'];mat=bm.faces.layers.int['anatomy_source_material'];bm.verts.ensure_lookup_table()
inside=[f for f in bm.faces if f[src]==1 and f[mat]==0]
positions=np.array([v.co[:] for f in inside for v in f.verts]);assert len(positions)>0
centre=positions.mean(axis=0);bounds={'min':positions.min(axis=0).tolist(),'max':positions.max(axis=0).tolist()}
# Mouth-interior vertices include a deep cavity. Use the outside skin ring to
# locate the visible slit, not the cavity's misleading mean depth.
bmesh.ops.delete(bm,geom=inside,context='FACES');bmesh.ops.delete(bm,geom=[v for v in bm.verts if not v.link_faces],context='VERTS')
edges=[e for e in bm.edges if e.is_boundary and all(abs(v.co.x)<4.5 and 166<v.co.z<172 and v.co.y<2 for v in e.verts)]
assert edges,'The inherited mouth opening was not located'
rim={v for e in edges for v in e.verts};z0=sum(v.co.z for v in rim)/len(rim)
skin={v for f in bm.faces if f[src]==1 and f[mat]==7 for v in f.verts}
fit=[v.co.copy() for v in skin if abs(v.co.x)<4.8 and z0-3<v.co.z<z0+2.7 and v.co.y<2 and (abs(v.co.x)>2.7 or v.co.z<z0-1 or v.co.z>z0+1) and not(abs(v.co.x)<1.5 and v.co.z>z0+1)]
assert len(fit)>15
matrix=np.array([[1,v.x*v.x,v.z-z0,(v.z-z0)**2] for v in fit]);coef=np.linalg.lstsq(matrix,np.array([v.y for v in fit]),rcond=None)[0]
changed=0
for v in skin:
    if v.co.y>2:continue
    radius=((v.co.x/3.8)**2+((v.co.z-z0)/2.1)**2)**.5
    if radius>=1:continue
    t=max(0,min(1,(1-radius)/.4));t=t*t*(3-2*t);target=float(np.dot(coef,[1,v.co.x*v.co.x,v.co.z-z0,(v.co.z-z0)**2]));v.co.y=(1-t)*v.co.y+t*target;changed+=1
result=bmesh.ops.holes_fill(bm,edges=edges,sides=0);faces=result['faces'];assert faces
face_slot=next(i for i,m in enumerate(obj.data.materials) if m.name=='BaiQi original face appearance');uv=bm.loops.layers.uv['BaiQiCanvas'];scale=195/1607
for f in faces:
    f[src]=1;f[mat]=7;f.material_index=face_slot;f.smooth=True
    for loop in f.loops:
        co=loop.vert.co;loop[uv].uv=((co.x/scale+694.5)/1400,1-(600-(co.z-165.35)/scale)/2200)
bmesh.ops.triangulate(bm,faces=faces);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(obj.data);bm.free();obj.data.normals_split_custom_set([(0,0,0)]*len(obj.data.loops))
assert any(m.type=='ARMATURE' and m.object==arm for m in obj.modifiers)
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path))
(out/'mouth_surface_report.json').write_text(json.dumps({'status':'pending_expression_and_shape_review','source_candidate':a.candidate,'model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'old_mouth_interior_bounds_cm':bounds,'visible_mouth_z_cm':z0,'skin_vertices_relaxed':changed,'filled_skin_faces':len(faces),'method':'Close the inherited neutral mouth cavity with continuous skin; original painted mouth states remain on the three-dimensional female face. No game facial animation is claimed.'},indent=2))
print('BAIQI_MOUTH_SURFACE_REPAIRED',bounds,z0,changed,flush=True)
