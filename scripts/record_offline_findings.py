"""Attach explicit observations to exact QA inputs; unreviewed cases stay pending."""
import argparse, json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--observations',required=True);p.add_argument('--rom',required=True);p.add_argument('--shape',required=True)
a=p.parse_args();obs=json.loads(Path(a.observations).read_text(encoding='utf-8'));rom=Path(a.rom);shape=Path(a.shape)
s=json.loads((shape/'shape_manifest.json').read_text(encoding='utf-8'));r=json.loads((rom/'sampling_report.json').read_text(encoding='utf-8'))
assert s['input_hashes']['model']==r['input_hashes']['model']==obs['model_sha256']
assert set(obs['shape_sections'])==set(s['sections'])
review={'input_hashes':s['input_hashes'],'status':'failed','game_runtime_allowed':False,'sections':[{'id':name,'status':'pass' if name in obs['shape_passes'] else 'failed','notes':[obs['shape_sections'][name]],'verification_images':[name+'.jpg']} for name in s['sections']],'open_defects':[v for k,v in obs['shape_sections'].items() if k not in obs['shape_passes']]}
(shape/'shape_review.json').write_text(json.dumps(review,ensure_ascii=False,indent=2),encoding='utf-8')
review={'input_hashes':r['input_hashes'],'neutral_shape':'failed','game_runtime_allowed':False,'cases':[{'id':name,'status':'failed' if name in obs['reviewed_rom_cases'] else 'pending','notes':[obs['reviewed_rom_cases'][name]] if name in obs['reviewed_rom_cases'] else [],'verification_images':[name+'_textured.jpg'] if name in obs['reviewed_rom_cases'] else []} for name in r['case_ids']],'open_defects':['Whole-body shape review failed.','Remaining ROM visual cases are pending.']}
(rom/'visual_review.json').write_text(json.dumps(review,ensure_ascii=False,indent=2),encoding='utf-8')
print('EXACT_INPUT_FINDINGS_SAVED; runtime blocked')
