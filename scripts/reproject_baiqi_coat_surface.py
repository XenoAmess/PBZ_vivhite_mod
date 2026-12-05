"""Project the coat onto a smooth torso envelope, excluding arm and skin art."""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy,numpy as np
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--candidate',default='output/live2d_delta/baiqi_component_assembly_014/BaiQi_Assembly.blend');p.add_argument('--output',default='output/live2d_delta/baiqi_component_assembly_016');a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));shape=np.array([(99,27,18,5),(110,24,17,5),(125,19,15,5),(135,21,21,3),(145,24,19,4),(152,25,14,5),(158,17,11,5),(164,8,7,5)])
def smooth(z,k):
    i=max(0,min(len(shape)-2,int(np.searchsorted(shape[:,0],z)-1)));x,y=shape[i:i+2];t=float(np.clip((z-x[0])/(y[0]-x[0]),0,1));h=y[0]-x[0]
    slope=lambda j:(shape[min(len(shape)-1,j+1),k]-shape[max(0,j-1),k])/(shape[min(len(shape)-1,j+1),0]-shape[max(0,j-1),0])
    return (2*t**3-3*t*t+1)*x[k]+(t**3-2*t*t+t)*h*slope(i)+(-2*t**3+3*t*t)*y[k]+(t**3-t*t)*h*slope(i+1)
def depth(x,z):
    rx,ry,cy=[smooth(z,i) for i in [1,2,3]]
    return 12 if z>159 and abs(x)<5 else cy-ry*math.sqrt(max(.02,1-(x/rx)**2))
obj=bpy.data.objects['BaiQi open coat front and lapels']
for v in obj.data.vertices:v.co.y=depth(v.co.x,v.co.z)
for obj in [o for o in bpy.data.objects if o.name.startswith('BaiQi coat side seam')]:
    assert len(obj.data.vertices)==160
    for i,v in enumerate(obj.data.vertices):
        if i%2==0:v.co.y=depth(v.co.x,v.co.z)+.12
material=bpy.data.materials['BaiQi open coat front and lapels original appearance'];tex=next(n for n in material.node_tree.nodes if n.type=='TEX_IMAGE');image=bpy.data.images.load(str(ROOT/'artifacts/baiqi_component_audit/body_layers/coat_physical.png'),check_existing=True);image.pack();tex.image=image
bpy.data.objects['BaiQi_FemaleFoundation']['baiqi_source_drawables_skin_reference']=json.dumps(['ArtMesh143'])
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path));(out/'coat_surface_report.json').write_text(json.dumps({'status':'pending_visual_review','model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'source_candidate':a.candidate,'changes':['Torso projection no longer jumps onto the arm surface','ArtMesh143 is skin-exposure art, not a separate white garment strap','Arm openings still require capsule clipping']},indent=2));print('BAIQI_TORSO_ENVELOPE_READY',flush=True)
