import bpy,bmesh,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];bpy.ops.wm.open_mainfile(filepath=str(ROOT/'output/live2d_delta/baiqi_component_assembly_011/BaiQi_Assembly.blend'));records=[]
for o in [o for o in bpy.data.objects if o.type=='MESH' and not o.hide_render and min(v.co.z for v in o.data.vertices)<10]:
    bm=bmesh.new();bm.from_mesh(o.data);todo=set(bm.verts);components=[]
    while todo:
        stack=[todo.pop()];group=set(stack)
        while stack:
            v=stack.pop()
            for e in v.link_edges:
                q=e.other_vert(v)
                if q in todo:todo.remove(q);stack.append(q);group.add(q)
        components.append(len(group))
    records.append({'object':o.name,'vertices':len(bm.verts),'boundary_edges':sum(e.is_boundary for e in bm.edges),'nonmanifold_edges':sum(not e.is_manifold for e in bm.edges),'components':sorted(components,reverse=True),'custom_normals':o.data.has_custom_normals,'bounds':[[min(v.co[i] for v in bm.verts),max(v.co[i] for v in bm.verts)] for i in range(3)]});bm.free()
(ROOT/'artifacts/baiqi_boot_topology_011.json').write_text(json.dumps(records,indent=2));print('BOOT_TOPOLOGY',records)
