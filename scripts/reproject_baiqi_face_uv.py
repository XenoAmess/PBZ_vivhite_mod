"""Keep the repaired face and mouth cap in the same source projection."""
import argparse,hashlib,json,sys
from pathlib import Path
import bpy
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));obj=bpy.data.objects['BaiQi_FemaleFoundation'];uv=obj.data.uv_layers['BaiQiCanvas'];source=obj.data.attributes['anatomy_source_object'];scale=195/1607;count=0
for poly in obj.data.polygons:
    if source.data[poly.index].value!=1 or obj.data.materials[poly.material_index].name!='BaiQi original face appearance':continue
    for li in poly.loop_indices:
        co=obj.data.vertices[obj.data.loops[li].vertex_index].co;uv.data[li].uv=((co.x/scale+694.5)/1400,1-(600-(co.z-165.35)/scale)/2200);count+=1
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path))
(out/'face_uv_report.json').write_text(json.dumps({'status':'pending_expression_review','source_candidate':a.candidate,'model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'reprojected_face_corners':count,'reason':'UV interpolation at the old open mouth boundary did not match the newly filled cap, duplicating painted mouth edges.'},indent=2));print('BAIQI_FACE_UV_REPROJECTED',count,flush=True)
