"""Extend, rather than overwrite, the frozen original hierarchy contract."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
legacy=ROOT/'characters/baiqi/source_contract.json';old=json.loads(legacy.read_text(encoding='utf-8'));source=json.loads((ROOT/'repro/baiqi_source/core_geometry.json').read_text(encoding='utf-8'))
assert source['source_moc_sha256']==old['source_moc_sha256']
assert {p['id'] for p in source['parts']}=={p['id'] for p in old['components']}
contract=dict(old,schema_version=2,legacy_contract_sha256=hashlib.sha256(legacy.read_bytes()).hexdigest(),drawables=[{'id':d['id'],'part':d['part'],'renderable':len(d['indices'])>=3,'masks':d['masks'],'blend_mode':d['blend_mode']} for d in source['drawables']])
path=ROOT/'characters/baiqi/source_contract_v2.json'
if path.exists():assert json.loads(path.read_text(encoding='utf-8'))==contract,'Original drawable scope changed'
else:path.write_text(json.dumps(contract,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print('BAIQI_SOURCE_SCOPE',len(contract['components']),'parts',len(contract['drawables']),'drawables',sum(d['renderable'] for d in contract['drawables']),'renderable')
