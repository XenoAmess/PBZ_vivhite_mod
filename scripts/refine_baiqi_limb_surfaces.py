"""Continuous sleeves, rest-space stocking edge and fitted scalp coverage."""
import argparse, hashlib, json, math, sys
from pathlib import Path
import bpy, bmesh, numpy as np
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate))
base=bpy.data.objects['BaiQi_FemaleFoundation'];arm=base.parent;ctrl=bpy.data.objects['BaiQi_Source_State_Controller'];scale=195/1607

def canvas(x,z):return ((x/scale+694.5)/1400,1-(600-(z-165.35)/scale)/2200)
def subdivide(obj):
    # A single explicit active object prevents the old accidental application
    # of the body's armature modifier during another object's conversion.
    bpy.ops.object.select_all(action='DESELECT');obj.select_set(True);bpy.context.view_layer.objects.active=obj
    mod=obj.modifiers.new('Authored surface refinement','SUBSURF');mod.levels=1
    bpy.ops.object.modifier_move_to_index(modifier=mod.name,index=0)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    obj.data.normals_split_custom_set([(0,0,0)]*len(obj.data.loops))
    for poly in obj.data.polygons:poly.use_smooth=True
    assert len([m for m in obj.modifiers if m.type=='ARMATURE' and m.object==arm and m.show_render])==1

for side in ['l','r']:
    sign=1 if side=='l' else -1
    old=bpy.data.objects['BaiQi anatomical sleeve '+side]
    material=old.data.materials[0];oldname=old.name
    obj=base.copy();obj.data=base.data.copy();obj.animation_data_clear();obj.name='New sleeve '+side
    bpy.context.scene.collection.objects.link(obj)
    shoulder,e,w=[arm.data.bones[n+'_'+side].head_local.copy() for n in ['upperarm','lowerarm','hand']]
    axis=(w-e).normalized();length=(w-e).length
    groups={base.vertex_groups[n+'_'+side].index for n in ['upperarm','lowerarm']}
    bm=bmesh.new();bm.from_mesh(obj.data);tag=bm.faces.layers.int['anatomy_source_object'];surf=bm.faces.layers.int['anatomy_source_material'];deform=bm.verts.layers.deform.active
    def keep(f):
        if f[tag]!=0 or f[surf]!=0:return False
        centre=f.calc_center_median()
        return sign*centre.x>11 and centre.z<160 and any(sum(v[deform].get(g,0) for g in groups)>.04 for v in f.verts) and (centre-e).dot(axis)<length*.59
    bmesh.ops.delete(bm,geom=[f for f in bm.faces if not keep(f)],context='FACES')
    # The sleeve terminates inside the separate white cuff, along a plane.
    geometry=list(bm.verts)+list(bm.edges)+list(bm.faces)
    bmesh.ops.bisect_plane(bm,geom=geometry,dist=.00001,plane_co=e+axis*length*.59,plane_no=axis,clear_outer=True)
    bmesh.ops.delete(bm,geom=[v for v in bm.verts if not v.link_faces],context='VERTS')
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(obj.data);bm.free()
    for v in obj.data.vertices:
        t=float(np.clip((v.co-shoulder).dot((e-shoulder).normalized())/(e-shoulder).length,0,1));centre=shoulder.lerp(e,t)
        if (v.co-e).dot(axis)>0:centre=e+axis*float(np.clip((v.co-e).dot(axis),0,length))
        v.co=centre+(v.co-centre)*1.17
    obj.data.materials.clear();obj.data.materials.append(material)
    for poly in obj.data.polygons:poly.material_index=0
    uv=obj.data.uv_layers.get('BaiQiCanvas')
    sa=np.array([(831 if sign>0 else 558)-694.5,600-686])*scale+np.array([0,165.35])
    se=np.array([(915 if sign>0 else 474)-694.5,600-880])*scale+np.array([0,165.35])
    sw=np.array([(970 if sign>0 else 419)-694.5,600-1030])*scale+np.array([0,165.35])
    for loop in obj.data.loops:
        co=obj.data.vertices[loop.vertex_index].co
        aa,bb,cc,dd=(shoulder,e,sa,se) if (co-e).dot(axis)<0 else (e,w,se,sw)
        va=np.array([aa.x,aa.z]);vb=np.array([bb.x,bb.z]);direction=(vb-va)/np.linalg.norm(vb-va);delta=np.array([co.x,co.z])-va;sd=(dd-cc)/np.linalg.norm(dd-cc)
        q=cc+sd*np.dot(delta,direction)*np.linalg.norm(dd-cc)/np.linalg.norm(vb-va)+np.array([-sd[1],sd[0]])*np.dot(delta,[-direction[1],direction[0]])*.85
        uv.data[loop.index].uv=canvas(*q)
    obj['baiqi_source_parts']=json.dumps(['Part39','Sleeve2'] if side=='l' else ['Part38','Sleeve'])
    obj['migration_status']='continuous_sleeve_pending_review'
    for field in ['hide_render','hide_viewport']:
        driver=obj.driver_add(field).driver;v=driver.variables.new();v.name='state';v.targets[0].id=ctrl;v.targets[0].data_path='["source_state"]';driver.expression='state==1'
    bpy.data.objects.remove(old,do_unlink=True);obj.name=oldname
    cap=bpy.data.objects.get('BaiQi fitted shoulder coverage '+side)
    if cap:bpy.data.objects.remove(cap,do_unlink=True)
    subdivide(obj)

shirt=bpy.data.objects['BaiQi fitted white blouse']
for v in shirt.data.vertices:
    if v.co.z<132:v.co.z=124+(v.co.z-127)*8/5
for loop in shirt.data.loops:
    co=shirt.data.vertices[loop.vertex_index].co;shirt.data.uv_layers['BaiQiCanvas'].data[loop.index].uv=canvas(co.x,co.z)
subdivide(shirt)

# One rest-space colour boundary crosses all triangles at the same height;
# assigning material by polygon centre had left visibly stepped skin patches.
mat=bpy.data.materials['BaiQi charcoal stockings'].copy();mat.name='BaiQi stockings with continuous top edge'
n=mat.node_tree.nodes;l=mat.node_tree.links;bsdf=n['Principled BSDF'];previous=bsdf.inputs['Base Color'].links[0].from_socket
uv=n.new('ShaderNodeUVMap');uv.uv_map='BaiQiCanvas';separate=n.new('ShaderNodeSeparateXYZ');threshold=n.new('ShaderNodeMath');threshold.operation='GREATER_THAN';threshold.inputs[1].default_value=canvas(0,90.6)[1]
mix=n.new('ShaderNodeMixRGB');mix.inputs[2].default_value=(.965,.823,.758,1)
l.new(uv.outputs['UV'],separate.inputs[0]);l.new(separate.outputs['Y'],threshold.inputs[0]);l.new(threshold.outputs[0],mix.inputs[0]);l.new(previous,mix.inputs[1]);l.new(mix.outputs[0],bsdf.inputs['Base Color'])
slot=len(base.data.materials);base.data.materials.append(mat)
source=base.data.attributes['anatomy_source_object'];surface=base.data.attributes['anatomy_source_material']
for poly in base.data.polygons:
    if source.data[poly.index].value==0 and surface.data[poly.index].value==0 and poly.center.z<112:poly.material_index=slot
subdivide(base)

# This cap supports the authored front/rear hair pieces at the crown seam.
# It is opaque and follows the same original hair pigment as the rear clumps.
vertices=[];faces=[];rows,columns=18,64
for i in range(rows):
    phi=(math.pi/2)*i/(rows-1)*.72
    for j in range(columns):
        theta=2*math.pi*j/columns
        vertices.append((12.5*math.sin(phi)*math.cos(theta),7.0+12.0*math.sin(phi)*math.sin(theta),181.0+14.5*math.cos(phi)))
for i in range(rows-1):
    for j in range(columns):faces.append((i*columns+j,i*columns+(j+1)%columns,(i+1)*columns+(j+1)%columns,(i+1)*columns+j))
data=bpy.data.meshes.new('BaiQi crown under hair');data.from_pydata(vertices,[],faces);data.materials.append(bpy.data.materials['BaiQi side hair source color']);uv=data.uv_layers.new(name='BaiQiCanvas')
for poly in data.polygons:poly.use_smooth=True
for loop in data.loops:
    co=data.vertices[loop.vertex_index].co;uv.data[loop.index].uv=canvas(co.x*.6,co.z)
obj=bpy.data.objects.new(data.name,data);bpy.context.scene.collection.objects.link(obj);obj.parent=arm;obj.vertex_groups.new(name='head').add(list(range(len(data.vertices))),1,'REPLACE');mod=obj.modifiers.new('Native adult head','ARMATURE');mod.object=arm
bm=bmesh.new();bm.from_mesh(data);bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=.0001)
bmesh.ops.reverse_faces(bm,faces=list(bm.faces));bm.to_mesh(data);bm.free()
obj['baiqi_source_parts']=json.dumps(['Bhair','Fhair']);obj['migration_status']='crown_continuity_pending_review'
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path))
(out/'limb_surface_report.json').write_text(json.dumps({'status':'pending_visual_review','model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'source_candidate':a.candidate,'changes':['Single skin-derived sleeve replaces overlapping shoulder caps','Sleeve termination is cut inside the actual cuff','Blouse reaches below the girdle','Stocking top edge uses rest-space UV coordinates','Female body and sleeves refined before native linear skin','Opaque hair undercap fills the crown junction']},indent=2))
print('BAIQI_CONTINUOUS_LIMB_SURFACES_READY',flush=True)
