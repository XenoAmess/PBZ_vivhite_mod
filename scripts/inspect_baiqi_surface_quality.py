"""Inspect actual mesh smoothing and residual pose without changing the file."""
import argparse, json, sys
from pathlib import Path
import bpy, numpy as np
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));arm=bpy.data.objects['BaiQi_FemaleFoundation'].parent
if arm.animation_data:arm.animation_data_clear()
for b in arm.pose.bones:b.matrix_basis.identity()
bpy.context.view_layer.update();report={}
for name in ['BaiQi coat side back','BaiQi coat side seam 1','BaiQi anatomical sleeve l','BaiQi_FemaleFoundation']:
    o=bpy.data.objects[name];m=o.data
    evaluated=o.evaluated_get(bpy.context.evaluated_depsgraph_get());e=evaluated.to_mesh()
    sharp=m.attributes.get('sharp_edge')
    report[name]={'vertices':len(m.vertices),'polygons':len(m.polygons),'smooth_faces':sum(p.use_smooth for p in m.polygons),'sharp_edges':sum(x.value for x in sharp.data) if sharp else 0,'attributes':[x.name for x in m.attributes],'custom_normals':m.has_custom_normals,'modifiers':[(x.name,x.type,x.show_render) for x in o.modifiers],'evaluated_vertices':len(e.vertices),'vertex_weight_sum_range':[min(sum(g.weight for g in v.groups) for v in m.vertices),max(sum(g.weight for g in v.groups) for v in m.vertices)]}
    if len(m.vertices)==len(e.vertices):report[name]['rest_eval_max_delta']=float(np.linalg.norm(np.array([v.co[:] for v in m.vertices])-np.array([v.co[:] for v in e.vertices]),axis=1).max())
    if name=='BaiQi coat side back':
        report[name]['centreline']=[tuple(round(c,4) for c in v.co) for v in m.vertices if abs(v.co.x)<.6 and 120<v.co.z<155]
    evaluated.to_mesh_clear()
path=ROOT/a.output;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(report,indent=2));print(json.dumps({k:{n:v for n,v in d.items() if n!='centreline'} for k,d in report.items()}),flush=True)
