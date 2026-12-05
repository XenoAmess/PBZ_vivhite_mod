"""Cut actual arm openings in the torso garment while preserving skin and UVs."""
import argparse,hashlib,json,sys
from pathlib import Path
import bpy,bmesh
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--candidate',default='output/live2d_delta/baiqi_component_assembly_014/BaiQi_Assembly.blend');p.add_argument('--output',default='output/live2d_delta/baiqi_component_assembly_015');a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));arm=bpy.data.objects['BaiQi_FemaleFoundation'].parent;capsules=[]
for side in ['l','r']:
    start=arm.data.bones['upperarm_'+side].head_local;end=arm.data.bones['lowerarm_'+side].head_local;axis=(end-start).normalized();capsules.append((start-axis*1.5,start+(end-start)*.6,6.35))
def distance(point):
    values=[]
    for start,end,radius in capsules:
        axis=end-start;t=max(0,min(1,(point-start).dot(axis)/axis.length_squared));values.append((point-start-axis*t).length-radius)
    return min(values)
records=[]
for obj in [o for o in bpy.data.objects if o.type=='MESH' and (o.name in ['BaiQi coat side back','BaiQi open coat front and lapels'] or o.name.startswith('BaiQi coat side seam'))]:
    # Dense edge strips make the curved cut explicit instead of deleting whole
    # large quads and leaving the old stair-step boundary.
    bm=bmesh.new();bm.from_mesh(obj.data);bmesh.ops.subdivide_edges(bm,edges=list(bm.edges),cuts=2,use_grid_fill=True);bm.to_mesh(obj.data);bm.free();mesh=obj.data;mesh.calc_loop_triangles();layers=list(mesh.uv_layers);vertices=[];faces=[];face_uvs=[];face_mats=[];weights=[];lookup={}
    def corner(vi,li):return {'co':mesh.vertices[vi].co.copy(),'uv':[Vector(layer.data[li].uv) for layer in layers],'weights':{g.group:g.weight for g in mesh.vertices[vi].groups}}
    def mix(a,b,t):
        ids=set(a['weights'])|set(b['weights']);return {'co':a['co'].lerp(b['co'],t),'uv':[u.lerp(v,t) for u,v in zip(a['uv'],b['uv'])],'weights':{i:a['weights'].get(i,0)*(1-t)+b['weights'].get(i,0)*t for i in ids}}
    def intersection(a,b):
        lo,hi=0.,1.;positive=distance(a['co'])>=0
        for _ in range(18):
            mid=(lo+hi)/2
            if (distance(a['co'].lerp(b['co'],mid))>=0)==positive:lo=mid
            else:hi=mid
        return mix(a,b,(lo+hi)/2)
    for tri in mesh.loop_triangles:
        polygon=[corner(vi,li) for vi,li in zip(tri.vertices,tri.loops)];clipped=[]
        for i,current in enumerate(polygon):
            previous=polygon[i-1];inside=distance(current['co'])>=0;old=distance(previous['co'])>=0
            if inside!=old:clipped.append(intersection(previous,current))
            if inside:clipped.append(current)
        if len(clipped)<3:continue
        ids=[]
        for c in clipped:
            key=tuple(round(v,6) for v in c['co'])+tuple(round(v,6) for uv in c['uv'] for v in uv)
            if key not in lookup:lookup[key]=len(vertices);vertices.append(c['co']);weights.append(c['weights'])
            ids.append(lookup[key])
        if len(set(ids))<3:continue
        faces.append(ids);face_uvs.append([c['uv'] for c in clipped]);face_mats.append(tri.material_index)
    data=bpy.data.meshes.new(obj.name+' fitted arm openings');data.from_pydata(vertices,[],faces)
    for mat in mesh.materials:data.materials.append(mat)
    newlayers=[data.uv_layers.new(name=layer.name) for layer in layers]
    for poly,uvs,mat in zip(data.polygons,face_uvs,face_mats):
        poly.use_smooth=True;poly.material_index=mat
        for li,corner_uv in zip(poly.loop_indices,uvs):
            for layer,uv in zip(newlayers,corner_uv):layer.data[li].uv=uv
    group_names=list(obj.vertex_groups.keys());obj.data=data;obj.vertex_groups.clear()
    for name in group_names:obj.vertex_groups.new(name=name)
    for index,ws in enumerate(weights):
        total=sum(ws.values());assert total>0
        for group,w in ws.items():
            if w/total>1e-7:obj.vertex_groups[group].add([index],w/total,'REPLACE')
    records.append({'object':obj.name,'before_vertices':len(mesh.vertices),'after_vertices':len(vertices)})
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path));(out/'armhole_report.json').write_text(json.dumps({'status':'pending_visual_review','model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'source_candidate':a.candidate,'objects':records,'method':'remove torso panels inside the sleeve-root capsules, keeping UVs and interpolated native weights','native_cloth_bones':{b.name:{'head':list(b.head_local),'parent':b.parent.name if b.parent else None} for b in arm.data.bones if b.name.startswith('bns_skirt') or b.name.startswith('bns_frontSkirt')}},indent=2));print('BAIQI_ARM_OPENINGS_CUT',len(records),flush=True)
