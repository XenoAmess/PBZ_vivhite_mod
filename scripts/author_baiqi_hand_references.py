"""Save the two source alternate hands as editable diagnostic actions."""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy
from mathutils import Quaternion,Vector
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from qa.anatomy_axes import finger_flexion,thumb_grip
p=argparse.ArgumentParser();p.add_argument('--candidate',required=True);p.add_argument('--output',required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);out=ROOT/a.output;out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(ROOT/a.candidate));arm=bpy.data.objects['BaiQi_FemaleFoundation'].parent;arm.animation_data_create();scene=bpy.context.scene;records=[]
for part,side,closure in [('Part33','r',0.),('Part37','l',1.)]:
    name='BaiQi_Source_'+part+('_open_palm' if closure==0 else '_closed_hand');action=bpy.data.actions.new(name);action.use_fake_user=True;arm.animation_data.action=action
    controlled=[f'{digit}_{joint:02}_{side}' for digit in ['thumb','index','middle','ring','pinky'] for joint in [1,2,3]]
    for frame,amount in [(1,0),(25,closure),(49,0)]:
        scene.frame_set(frame)
        for bone in arm.pose.bones:bone.matrix_basis.identity()
        normal=Vector(finger_flexion(side))
        for digit in ['index','middle','ring','pinky']:
            for joint,angle in [(1,55),(2,80),(3,55)]:
                n=f'{digit}_{joint:02}_{side}';data=arm.data.bones[n];position=data.head_local
                direction=(arm.data.bones[f'{digit}_{joint+1:02}_{side}'].head_local-position) if joint<3 else (position-arm.data.bones[f'{digit}_02_{side}'].head_local)
                rotation=data.matrix_local.to_quaternion();arm.pose.bones[n].rotation_mode='QUATERNION';arm.pose.bones[n].rotation_quaternion=rotation.inverted()@Quaternion(direction.normalized().cross(normal),math.radians(angle*amount))@rotation
        for joint in [1,2,3]:
            n=f'thumb_{joint:02}_{side}';arm.pose.bones[n].rotation_mode='QUATERNION';arm.pose.bones[n].rotation_quaternion=Quaternion((1,0,0,0)).slerp(Quaternion(thumb_grip(n)),amount)
        for n in controlled:arm.pose.bones[n].keyframe_insert(data_path='rotation_quaternion',frame=frame,group=n)
    records.append({'source_part':part,'native_side':side,'action':name,'target_frame':25,'role':'offline source gesture comparison; does not override game hand animation'})
arm.animation_data.action=None
for bone in arm.pose.bones:bone.matrix_basis.identity()
scene.frame_set(1);bpy.context.view_layer.update()
text=bpy.data.texts.new('BaiQi_Source_Hands.json');text.write(json.dumps(records,indent=2))
path=out/'BaiQi_Assembly.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path))
(out/'hand_reference_report.json').write_text(json.dumps({'status':'pending_source_gesture_review','source_candidate':a.candidate,'model_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'actions':records,'native_bones':len(arm.data.bones)},indent=2));print('BAIQI_SOURCE_HAND_ACTIONS_AUTHORED',flush=True)
