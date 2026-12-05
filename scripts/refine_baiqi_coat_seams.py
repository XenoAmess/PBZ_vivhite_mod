"""Replace the old arm-contaminated coat seams with smooth torso surfaces."""
import argparse, hashlib, json, math, sys
from pathlib import Path
import bpy, bmesh, numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument('--candidate', required=True)
p.add_argument('--output', required=True)
a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
out = ROOT / a.output
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT / a.candidate))
arm = bpy.data.objects['BaiQi_FemaleFoundation'].parent
profile = np.array([(99,27,18,5), (110,24,17,5), (125,19,15,5),
                    (135,21,21,3), (145,24,19,4), (152,25,14,5),
                    (158,17,11,5), (162,10,8,5), (164,8,7,5)])

def smooth(z, k):
    i = max(0, min(len(profile)-2, int(np.searchsorted(profile[:,0], z)-1)))
    x, y = profile[i:i+2]
    t = float(np.clip((z-x[0])/(y[0]-x[0]), 0, 1))
    h = y[0]-x[0]
    def slope(j):
        lo, hi = max(0,j-1), min(len(profile)-1,j+1)
        return (profile[hi,k]-profile[lo,k])/(profile[hi,0]-profile[lo,0])
    return (2*t**3-3*t*t+1)*x[k] + (t**3-2*t*t+t)*h*slope(i) + (-2*t**3+3*t*t)*y[k] + (t**3-t*t)*h*slope(i+1)

def front_depth(x, z):
    rx, ry, cy = [smooth(z,k) for k in [1,2,3]]
    return 12 if z>159 and abs(x)<5 else cy-ry*math.sqrt(max(.02,1-(x/rx)**2))

def recalc(obj):
    bm=bmesh.new();bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    bm.to_mesh(obj.data);bm.free()
    obj.data.normals_split_custom_set([(0,0,0)]*len(obj.data.loops))
    for f in obj.data.polygons:f.use_smooth=True

# Keep the existing armhole boundary and weights, replacing only its old
# discontinuous ray-cast radius. The rear depth is independent of breast depth.
back = bpy.data.objects['BaiQi coat side back']
for v in back.data.vertices:
    theta=math.atan2(max(0,v.co.y-5),v.co.x)
    if v.co.z<125:v.co.z=104+(v.co.z-99)*(125-104)/(125-99)
    rx=smooth(v.co.z,1);ry=min(smooth(v.co.z,2),17.5);cy=smooth(v.co.z,3)
    v.co.x=rx*math.cos(theta);v.co.y=cy+ry*math.sin(theta)
recalc(back)
front=bpy.data.objects['BaiQi open coat front and lapels']
for v in front.data.vertices:v.co.y=front_depth(v.co.x,v.co.z)
recalc(front)

image=bpy.data.images.load(str(ROOT/'artifacts/baiqi_component_audit/body_layers/coat_physical.png'),check_existing=True)
pixels=np.empty(len(image.pixels),dtype=np.float32);image.pixels.foreach_get(pixels)
mask=pixels.reshape(2200,1400,4)[::-1,:,3]>.5
valid_rows=np.flatnonzero(mask.any(axis=1))
scale=195/1607
capsules=[]
for side in ['l','r']:
    start=arm.data.bones['upperarm_'+side].head_local
    end=arm.data.bones['lowerarm_'+side].head_local
    axis=(end-start).normalized()
    capsules.append((start-axis*1.5,start+(end-start)*.6,6.35))
def outside(co):
    distances=[]
    for start,end,radius in capsules:
        axis=end-start;t=max(0,min(1,(co-start).dot(axis)/axis.length_squared))
        distances.append((co-start-axis*t).length-radius)
    return min(distances)>=0

for side in [-1,1]:
    obj=bpy.data.objects['BaiQi coat side seam '+str(side)]
    old=obj.data;names=list(obj.vertex_groups.keys());tree=KDTree(len(old.vertices))
    old_weights=[{g.group:g.weight for g in v.groups} for v in old.vertices]
    for v in old.vertices:tree.insert(v.co,v.index)
    tree.balance();vs=[];fs=[];nz,nu=160,16
    for i,z in enumerate(np.linspace(104,162,nz)):
        py=int(np.clip(600-(z-165.35)/scale,0,2199))
        xs=np.flatnonzero(mask[py])
        if not len(xs):xs=np.flatnonzero(mask[valid_rows[np.argmin(abs(valid_rows-py))]])
        px=xs[0] if side<0 else xs[-1]
        edge=(float(px)-694.5)*scale;rx,ry,cy=[smooth(z,k) for k in [1,2,3]]
        p0=Vector((abs(edge),front_depth(edge,z)+.08,z));p1=Vector((rx,cy,z))
        phi=math.atan2((p0.y-cy)/ry,p0.x/rx)
        span=max(.05,-phi)
        m0=Vector((-rx*math.sin(phi),ry*math.cos(phi),0))*span
        m1=Vector((0,min(ry,17.5),0))*span
        for t in np.linspace(0,1,nu):
            t=float(t)
            co=(2*t**3-3*t*t+1)*p0+(t**3-2*t*t+t)*m0+(-2*t**3+3*t*t)*p1+(t**3-t*t)*m1
            co.x*=side;vs.append(co)
    # Clip each small triangle at the real armhole instead of restoring the
    # solid side wall which earlier crossed the upper arm.
    final=[];faces=[];lookup={}
    def add(co):
        key=tuple(round(v,6) for v in co)
        if key not in lookup:lookup[key]=len(final);final.append(co)
        return lookup[key]
    for i in range(nz-1):
        for j in range(nu-1):
            k=i*nu+j
            for tri in [(k,k+1,k+nu+1),(k,k+nu+1,k+nu)]:
                poly=[vs[v] for v in tri];clipped=[]
                for c,current in enumerate(poly):
                    previous=poly[c-1];inside,was=outside(current),outside(previous)
                    if inside!=was:
                        lo,hi=0.,1.
                        for _ in range(20):
                            mid=(lo+hi)/2
                            if outside(previous.lerp(current,mid))==was:lo=mid
                            else:hi=mid
                        clipped.append(previous.lerp(current,(lo+hi)/2))
                    if inside:clipped.append(current)
                if len(clipped)>=3:faces.append([add(co) for co in clipped])
    data=bpy.data.meshes.new(obj.name+' continuous surface')
    data.from_pydata(final,[],faces)
    for material in old.materials:data.materials.append(material)
    obj.data=data;obj.vertex_groups.clear()
    for name in names:obj.vertex_groups.new(name=name)
    for v in data.vertices:
        nearest=tree.find_n(v.co,4);scores=[1/(d*d+.01)**2 for _,_,d in nearest];weights={}
        for (_,index,_),score in zip(nearest,scores):
            for group,w in old_weights[index].items():weights[group]=weights.get(group,0)+score*w
        total=sum(weights.values())
        for group,w in weights.items():
            if w/total>1e-7:obj.vertex_groups[group].add([v.index],w/total,'REPLACE')
    recalc(obj)
path=out/'BaiQi_Assembly.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(path))
(out/'coat_seam_report.json').write_text(json.dumps({'status':'pending_visual_review','source_candidate':a.candidate,'model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'changes':['Rear coat radius uses a smooth torso profile','Side panels use curved joins, not old ray-cast end points','Armhole cuts and interpolated native weights retained']},indent=2))
print('BAIQI_COAT_SEAMS_REBUILT',flush=True)
