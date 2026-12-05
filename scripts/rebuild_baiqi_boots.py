"""Rebuild closed ankle boots from the female foot, with a coherent sole.

The previous layered loafer and foot-cover intersection is rejected. This
union uses a solid anatomical volume, unlike the failed thin hair remesh.
"""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy,bmesh,numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree
from mathutils.bvhtree import BVHTree
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--candidate',default='output/live2d_delta/baiqi_component_assembly_009/BaiQi_Assembly.blend');p.add_argument('--output',default='output/live2d_delta/baiqi_component_assembly_014');a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));base=bpy.data.objects['BaiQi_FemaleFoundation'];arm=base.parent;scale=195/1607
weights=[{base.vertex_groups[g.group].name:g.weight for g in v.groups} for v in base.data.vertices];tree=KDTree(len(base.data.vertices))
for v in base.data.vertices:tree.insert(v.co,v.index)
tree.balance()
def skin(obj):
    obj.vertex_groups.clear();groups={n:obj.vertex_groups.new(name=n) for n in base.vertex_groups.keys()}
    for v in obj.data.vertices:
        near=tree.find_n(v.co,4);blend={};total=0
        for co,index,distance in near:
            influence=1/max(.03,distance)**2;total+=influence
            for name,w in weights[index].items():blend[name]=blend.get(name,0)+w*influence
        s=sum(blend.values())
        for n,w in blend.items():
            if w/s>1e-7:groups[n].add([v.index],w/s,'REPLACE')
    obj.parent=arm;mod=obj.modifiers.new('Native adult linear boot skin','ARMATURE');mod.object=arm
def plain(name,color):
    m=bpy.data.materials.new(name);m.use_nodes=True;b=m.node_tree.nodes['Principled BSDF'];b.inputs['Base Color'].default_value=(*color,1);b.inputs['Roughness'].default_value=.8;return m
blue=plain('BaiQi closed boot navy',(.017,.037,.14));white=plain('BaiQi actual white toe cap',(.90,.92,.94));source_mat=bpy.data.materials['BaiQi blue white boots'];tabmat=plain('BaiQi boot folded blue tabs',(.065,.10,.23));records=[]
def hull(points):
    points=sorted(set(points))
    def cross(o,a,b):return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
    lower=[];upper=[]
    for q in points:
        while len(lower)>1 and cross(lower[-2],lower[-1],q)<=0:lower.pop()
        lower.append(q)
    for q in reversed(points):
        while len(upper)>1 and cross(upper[-2],upper[-1],q)<=0:upper.pop()
        upper.append(q)
    return lower[:-1]+upper[:-1]
for side,sign,part in [('l',1,'Part42'),('r',-1,'Part41')]:
    foot=arm.data.bones['foot_'+side].head_local;ball=arm.data.bones['ball_'+side].head_local;forward=ball-foot;forward.z=0;forward.normalize();lateral=Vector((-forward.y,forward.x,0));floor=-.0518340989947319
    # A shoe last specifies the garment exterior. The optimized naked foot
    # hidden inside the source loafer is not a finished leather boot surface.
    shape=np.array([(-7,.2,6),(-6,3.3,8),(-3,4.1,11),(0,4.3,13),(5,4.4,10),(10,4.8,6.8),(14,4.5,5.9),(16,2.9,4.8),(17,.2,3.0)])
    def smooth(s,k):
        i=max(0,min(len(shape)-2,int(np.searchsorted(shape[:,0],s)-1)));a0,b0=shape[i:i+2];t=float(np.clip((s-a0[0])/(b0[0]-a0[0]),0,1));h=b0[0]-a0[0]
        slope=lambda j:(shape[min(len(shape)-1,j+1),k]-shape[max(0,j-1),k])/(shape[min(len(shape)-1,j+1),0]-shape[max(0,j-1),0])
        return (2*t**3-3*t*t+1)*a0[k]+(t**3-2*t*t+t)*h*slope(i)+(-2*t**3+3*t*t)*b0[k]+(t**3-t*t)*h*slope(i+1)
    vertices=[];faces=[];nu=48;nz=90;footprint=[]
    for s in np.linspace(-7,17,nz):
        width=max(.2,smooth(s,1));height=max(2.3,smooth(s,2));centre=foot+forward*s;footprint.extend([(centre.x+lateral.x*width,centre.y+lateral.y*width),(centre.x-lateral.x*width,centre.y-lateral.y*width)])
        for j in range(nu):
            theta=2*math.pi*j/nu;co=centre+lateral*(width*math.cos(theta));co.z=1.8+(height-1.8)*math.sin(theta) if math.sin(theta)>=0 else 1.1;vertices.append(co)
    for i in range(nz-1):
        for j in range(nu):faces.append((i*nu+j,i*nu+(j+1)%nu,(i+1)*nu+(j+1)%nu,(i+1)*nu+j))
    faces.extend([tuple(reversed(range(nu))),tuple((nz-1)*nu+j for j in range(nu))]);mesh=bpy.data.meshes.new('BaiQi rounded boot last '+side);mesh.from_pydata(vertices,[],faces);obj=bpy.data.objects.new('BaiQi closed anatomical boot '+side,mesh);bpy.context.scene.collection.objects.link(obj)
    # Smooth shaft, joined to the last around the instep.
    vertices=[];faces=[];nshaft=55;calf=arm.data.bones['calf_'+side].head_local
    coords=[v.co.copy() for v in base.data.vertices];leg_faces=[list(f.vertices) for f in base.data.polygons if all(sign*coords[i].x>0 for i in f.vertices) and min(coords[i].z for i in f.vertices)<42];leg_tree=BVHTree.FromPolygons(coords,leg_faces)
    top_centre=foot.lerp(calf,(29.5-foot.z)/(calf.z-foot.z));top_centre.z=29.5;bounds=[]
    for axis in [lateral,forward]:
        hits=[leg_tree.ray_cast(top_centre+axis*sign0*60,-axis*sign0,120)[0] for sign0 in [-1,1]]
        bounds.append(sorted((hit-foot).dot(axis) for hit in hits if hit is not None))
    target=top_centre.copy();top_rx,top_ry=5.5,5.5
    if all(len(b)==2 for b in bounds):target=foot+lateral*sum(bounds[0])*.5+forward*sum(bounds[1])*.5;top_rx=(bounds[0][1]-bounds[0][0])/2+1;top_ry=(bounds[1][1]-bounds[1][0])/2+1
    for z in np.linspace(2.0,29.5,nshaft):
        centre=foot.lerp(calf,max(0,(z-foot.z)/(calf.z-foot.z)));centre-=forward*.6;rx=float(np.interp(z,[2,8,13,19,25,29.5],[3.5,3.8,4.1,4.0,4.5,4.8]));ry=float(np.interp(z,[2,8,13,19,25,29.5],[2.9,3.5,3.9,3.8,4.3,4.6]))
        t=float(np.clip((z-13)/16.5,0,1));t=t*t*(3-2*t);centre=centre.lerp(target,t);rx=rx*(1-t)+max(rx,top_rx)*t;ry=ry*(1-t)+max(ry,top_ry)*t
        for j in range(nu):
            theta=2*math.pi*j/nu;co=centre+lateral*rx*math.cos(theta)+forward*ry*math.sin(theta);co.z=z;vertices.append(co)
    for i in range(nshaft-1):
        for j in range(nu):faces.append((i*nu+j,i*nu+(j+1)%nu,(i+1)*nu+(j+1)%nu,(i+1)*nu+j))
    faces.extend([tuple(reversed(range(nu))),tuple((nshaft-1)*nu+j for j in range(nu))]);mesh=bpy.data.meshes.new('BaiQi smooth shaft '+side);mesh.from_pydata(vertices,[],faces);shaft=bpy.data.objects.new(mesh.name,mesh);bpy.context.scene.collection.objects.link(shaft)
    footprint=hull(footprint);sole_top=1.8;vs=[(x,y,z) for z in [floor,sole_top] for x,y in footprint];n=len(footprint);fs=[tuple(reversed(range(n))),tuple(range(n,2*n))]+[(j,(j+1)%n,(j+1)%n+n,j+n) for j in range(n)];mesh=bpy.data.meshes.new('BaiQi coherent sole '+side);mesh.from_pydata(vs,[],fs);sole=bpy.data.objects.new(mesh.name,mesh);bpy.context.scene.collection.objects.link(sole)
    bpy.ops.object.select_all(action='DESELECT');obj.select_set(True);sole.select_set(True);shaft.select_set(True);bpy.context.view_layer.objects.active=obj;bpy.ops.object.join();bm=bmesh.new();bm.from_mesh(obj.data);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(obj.data);bm.free();m=obj.modifiers.new('Closed anatomical boot union','REMESH');m.mode='VOXEL';m.voxel_size=.12;m.use_smooth_shade=True;bpy.ops.object.modifier_apply(modifier=m.name);m=obj.modifiers.new('Boot contour relaxation','SMOOTH');m.factor=.42;m.iterations=12;bpy.ops.object.modifier_apply(modifier=m.name);m=obj.modifiers.new('Game boot topology','DECIMATE');m.ratio=.55;bpy.ops.object.modifier_apply(modifier=m.name)
    current=min(v.co.z for v in obj.data.vertices)
    for v in obj.data.vertices:v.co.z+=floor-current
    foot=arm.data.bones['foot_'+side].head_local;ball=arm.data.bones['ball_'+side].head_local;forward=ball-foot;forward.z=0;forward.normalize();lateral=Vector((-forward.y,forward.x,0));along=[(v.co-foot).dot(forward) for v in obj.data.vertices if v.co.z<14];rear,tip=min(along),max(along)
    obj.data.materials.clear()
    for mat in [blue,white,source_mat]:obj.data.materials.append(mat)
    uv=obj.data.uv_layers.get('BaiQiCanvas') or obj.data.uv_layers.new(name='BaiQiCanvas')
    for poly in obj.data.polygons:
        co=poly.center;fraction=((co-foot).dot(forward)-rear)/(tip-rear);poly.material_index=1 if co.z<14 and fraction>.76 else 2 if co.z>=14 and poly.normal.dot(forward)>.35 else 0;poly.use_smooth=True
        for li in poly.loop_indices:
            co=obj.data.vertices[obj.data.loops[li].vertex_index].co;px=694.5+sign*11.7/scale+(co-foot).dot(lateral)/scale;py=600-(co.z-165.35)/scale;uv.data[li].uv=(px/1400,1-py/2200)
    obj.data.normals_split_custom_set([(0,0,0)]*len(obj.data.loops))
    skin(obj);obj['baiqi_source_parts']=json.dumps([part,'Part44' if side=='l' else 'Part43']);obj['migration_status']='closed_boot_pending_review';records.append({'object':obj.name,'vertices':len(obj.data.vertices),'source_parts':json.loads(obj['baiqi_source_parts'])})
    # The source's side/back panels become folded ribbons, separate from the
    # main boot shell, rather than disappearing into a texture projection.
    for direction in [-1,1]:
        centre=foot+Vector((0,0,0));x=centre.x+direction*4.7;y=centre.y-1.2;vs=[(x,y,29),(x+direction*.7,y+.5,28.5),(x+direction*1.1,y-1.5,20),(x+direction*.2,y-2,18.5),(x-direction*.35,y-2,20)];mesh=bpy.data.meshes.new('BaiQi folded boot tab '+side+' '+str(direction));mesh.from_pydata(vs,[],[(0,1,2,3,4)]);mesh.materials.append(tabmat);tab=bpy.data.objects.new(mesh.name,mesh);bpy.context.scene.collection.objects.link(tab);skin(tab);m=tab.modifiers.new('Folded strap thickness','SOLIDIFY');m.thickness=.3;tab['baiqi_source_parts']=json.dumps(['Part44' if side=='l' else 'Part43'])
for name in ['BaiQi boot foundation','BaiQi fitted boot upper']:bpy.data.objects.remove(bpy.data.objects[name],do_unlink=True)
# Skin hidden permanently by the closed boots must not poke through the shell.
bm=bmesh.new();bm.from_mesh(base.data);src=bm.faces.layers.int['anatomy_source_object'];surf=bm.faces.layers.int['anatomy_source_material'];bmesh.ops.delete(bm,geom=[f for f in bm.faces if f[src]==0 and f[surf]==0 and max(v.co.z for v in f.verts)<28],context='FACES');bmesh.ops.delete(bm,geom=[v for v in bm.verts if not v.link_faces],context='VERTS');bm.to_mesh(base.data);bm.free()
# Cuffs have their own geometry; their source pixels must not be duplicated as
# disconnected white rectangles higher up the reconstructed sleeve.
for name in ['BaiQi sleeve screen right','BaiQi sleeve screen left']:
    mat=bpy.data.materials[name];nodes=mat.node_tree.nodes;links=mat.node_tree.links;tex=next(n for n in nodes if n.type=='TEX_IMAGE');mix=next(n for n in nodes if n.type=='MIX_RGB');bw=nodes.new('ShaderNodeRGBToBW');less=nodes.new('ShaderNodeMath');less.operation='LESS_THAN';less.inputs[1].default_value=.35;product=nodes.new('ShaderNodeMath');product.operation='MULTIPLY';links.new(tex.outputs['Color'],bw.inputs[0]);links.new(bw.outputs[0],less.inputs[0]);links.new(less.outputs[0],product.inputs[0]);links.new(tex.outputs['Alpha'],product.inputs[1]);links.new(product.outputs[0],mix.inputs[0])
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path));(out/'boot_rebuild_report.json').write_text(json.dumps({'status':'pending_visual_review','source_candidate':a.candidate,'model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'boots':records,'native_bones':len(arm.data.bones),'floor_cm':floor,'notes':['Closed anatomical boot and sole replace intersecting loafer and foot cover','Weights interpolated from the actual female foot and ankle','Original folded side panels and white toe caps represented separately','Source cuff colour is carried by physical cuff geometry']},indent=2));print('BAIQI_CLOSED_BOOTS_REBUILT',flush=True)
