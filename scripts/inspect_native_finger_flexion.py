"""Measure finger flexion direction from selected original Soul animations."""
import hashlib,json,sys
from pathlib import Path
import bpy
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'tools/blender_libs'),str(ROOT/'vendor/UEFormat/plugins/blender')]
from io_scene_ueformat.importer.import_context import UEFormatImport
from io_scene_ueformat.options import UEAnimOptions
bpy.ops.wm.open_mainfile(filepath=str(ROOT/'output/live2d_delta/baiqi_component_assembly_013/BaiQi_Assembly.blend'));arm=bpy.data.objects['BaiQi_FemaleFoundation'].parent;rows=[];vectors={s:Vector((0,0,0)) for s in ['l','r']}
for name,frames in [('Hun_Unarmed_Idle_Loop',[77]),('Hun_Unarmed_Run_Fwd_Loop',[25]),('Hun_BaiShanDual_Attack_A',[33,66,99])]:
    path=ROOT/'repro/game_reference/animations'/(name+'.ueanim');UEFormatImport(UEAnimOptions(scale_factor=1.,override_skeleton=arm,import_curves=False)).import_file(path)
    for frame in frames:
        bpy.context.scene.frame_set(frame);bpy.context.view_layer.update()
        for side in ['l','r']:
            for digit in ['index','middle','ring','pinky']:
                bone=digit+'_02_'+side;data=arm.data.bones[bone];axis,angle=arm.pose.bones[bone].rotation_quaternion.to_axis_angle();world=data.matrix_local.to_3x3()@axis;direction=(arm.data.bones[digit+'_03_'+side].head_local-data.head_local).normalized();towards=world.cross(direction)
                if towards.length>.01:
                    towards.normalize();vectors[side]+=towards*angle;rows.append({'clip':name,'frame':frame,'bone':bone,'angle_rad':angle,'bend_towards':list(towards)})
result={'method':'weighted second-phalanx local rotations in original Soul clips, expressed in native rest world axes','vectors':{s:list(v.normalized()) for s,v in vectors.items()},'samples':rows}
for side in ['l','r']:
    wrist=arm.data.bones['hand_'+side].head_local;middle=arm.data.bones['middle_01_'+side].head_local;lateral=(arm.data.bones['index_01_'+side].head_local-arm.data.bones['pinky_01_'+side].head_local).normalized();old=lateral.cross((middle-wrist).normalized()).normalized()
    if old.y>0:old=-old
    result.setdefault('previous_operator',{})[side]={'normal':list(old),'dot_game_flexion':old.dot(vectors[side].normalized())}
(ROOT/'artifacts/native_finger_flexion.json').write_text(json.dumps(result,indent=2));print('NATIVE_FINGER_FLEXION',result['vectors'],result['previous_operator'],flush=True)
