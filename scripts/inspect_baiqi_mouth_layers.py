"""Ray-hit evidence for the mouth and an unlit isolation render."""
import argparse,json,sys
from pathlib import Path
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True);bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));base=bpy.data.objects['BaiQi_FemaleFoundation'];m=base.data;tree=BVHTree.FromPolygons([v.co for v in m.vertices],[p.vertices[:] for p in m.polygons]);report=[]
for x,z in [(0,168.96),(0,169.3),(1,168.96),(0,169.7),(0,168.3)]:
    point=Vector((x,-30,z));hits=[]
    for _ in range(12):
        co,n,index,d=tree.ray_cast(point,Vector((0,1,0)),70)
        if co is None:break
        hits.append({'co':list(co),'normal':list(n),'source_object':m.attributes['anatomy_source_object'].data[index].value,'source_material':m.attributes['anatomy_source_material'].data[index].value,'material':m.materials[m.polygons[index].material_index].name});point=co+Vector((0,.00005,0))
    report.append({'x':x,'z':z,'hits':hits})
(out/'ray_hits.json').write_text(json.dumps(report,indent=2))
near=[p for p in m.polygons if abs(p.center.x)<4 and 166.5<p.center.z<171.5 and p.center.y<0]
normals=[m.corner_normals[li].vector.y for p in near for li in p.loop_indices]
evaluated=base.evaluated_get(bpy.context.evaluated_depsgraph_get());evaluated_mesh=evaluated.to_mesh()
delta=max((v.co-evaluated_mesh.vertices[v.index].co).length for v in m.vertices);evaluated.to_mesh_clear()
(out/'normal_diagnostic.json').write_text(json.dumps({'mouth_faces':len(near),'backward_face_normals':sum(p.normal.y>0 for p in near),'backward_corner_normals':sum(y>0 for y in normals),'corner_normal_y_range':[min(normals),max(normals)],'rest_evaluated_max_delta_cm':delta,'backward_faces':[{'centre':list(p.center),'normal':list(p.normal),'vertices':[list(m.vertices[i].co) for i in p.vertices]} for p in near if p.normal.y>0]},indent=2))
for material in {m for o in bpy.context.scene.objects if o.type=='MESH' for m in o.data.materials if m}:
    if not material.use_nodes:continue
    n=material.node_tree.nodes;l=material.node_tree.links;bsdf=n.get('Principled BSDF')
    if not bsdf:continue
    emission=n.new('ShaderNodeEmission');emission.inputs['Strength'].default_value=1
    if bsdf.inputs['Base Color'].links:l.new(bsdf.inputs['Base Color'].links[0].from_socket,emission.inputs['Color'])
    else:emission.inputs['Color'].default_value=bsdf.inputs['Base Color'].default_value
    l.new(emission.outputs[0],n.get('Material Output').inputs['Surface'])
scene=bpy.context.scene;scene.render.engine='BLENDER_EEVEE';scene.render.resolution_x=scene.render.resolution_y=900;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';scene.view_settings.view_transform='Standard';scene.world=bpy.data.worlds.new('Face isolation');scene.world.color=(.1,.1,.1)
data=bpy.data.cameras.new('Mouth diagnostic');camera=bpy.data.objects.new(data.name,data);scene.collection.objects.link(camera);scene.camera=camera;data.type='ORTHO';data.ortho_scale=32;data.clip_end=10000;camera.location=(0,-500,176);camera.rotation_euler=(Vector((0,0,176))-camera.location).to_track_quat('-Z','Y').to_euler();ctrl=bpy.data.objects['BaiQi_Source_State_Controller']
for state in [0,24]:
    ctrl['source_state']=state;ctrl.update_tag();scene.frame_set(state+1);bpy.context.view_layer.update();scene.render.filepath=str(out/f'{state:02}_unlit.png');bpy.ops.render.render(write_still=True)
print('BAIQI_MOUTH_LAYER_DIAGNOSTIC_READY',flush=True)
