"""Record actual Soul thumb opposition, instead of treating it as a finger hinge."""
import hashlib,json,sys
from pathlib import Path
import bpy
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools/blender_libs'),str(ROOT/'vendor/UEFormat/plugins/blender')]
from io_scene_ueformat.importer.import_context import UEFormatImport
from io_scene_ueformat.options import UEAnimOptions
bpy.ops.wm.open_mainfile(filepath=str(ROOT/'repro/native_inputs/repair_015/Delta_adult.blend'))
arm=next(o for o in bpy.context.scene.objects if o.type=='ARMATURE')
path=ROOT/'repro/game_reference/animations/Hun_Unarmed_Run_Fwd_Loop.ueanim'
UEFormatImport(UEAnimOptions(scale_factor=1.,override_skeleton=arm,import_curves=False)).import_file(path)
bpy.context.scene.frame_set(25);bpy.context.view_layer.update()
pose={f'thumb_{i:02}_{side}':list(arm.pose.bones[f'thumb_{i:02}_{side}'].rotation_quaternion) for side in ['l','r'] for i in [1,2,3]}
result={'schema_version':1,'purpose':'Thumb opposition reference for the project ROM closure sweep, not a complete clinical hand ROM','source_clip':path.relative_to(ROOT).as_posix(),'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'frame':25,'quaternion_order':'wxyz','local_rotation_quaternions':pose}
(ROOT/'qa/native_thumb_grip.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n');print('NATIVE_THUMB_OPPOSITION_EXTRACTED',flush=True)
