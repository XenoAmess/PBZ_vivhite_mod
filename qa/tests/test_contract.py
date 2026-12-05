import json, unittest
from pathlib import Path
from qa.motion_suite import load,acceptance
ROOT=Path(__file__).resolve().parents[2]
class ContractTests(unittest.TestCase):
    def test_unique_37_neck_cases(self):
        spec=load(ROOT/'qa/suites/humanoid_v1.json')
        cases=next(c for c in spec['cases'] if c['id']=='neck_combinations_37')['samples']
        poses=[json.dumps(s['value'],sort_keys=True) for s in cases]
        self.assertEqual(len(poses),37);self.assertEqual(len(set(poses)),37)
    def test_whole_body_coverage(self):
        ops={c['operator'] for c in load(ROOT/'qa/suites/humanoid_v1.json')['cases']}
        self.assertTrue({'neck','abduction','forward','elbow','twist','shrug','wrist','fingers','reach','spine','hip','knee','ankle','toes','squat'}<=ops)
    def fixture(self):
        ids=[c['id'] for c in load(ROOT/'qa/suites/humanoid_v1.json')['cases']]
        m={'coverage_complete':True,'numerical_checks_passed':True,'rig_preflight':{'status':'passed'},'input_hashes':{'model':'a','suite':'b'},'case_ids':ids}
        r={'input_hashes':dict(m['input_hashes']),'neutral_shape':'pass','cases':[{'id':name,'status':'pass'} for name in ids],'open_defects':[]}
        r['shape_check']={'coverage_complete':True,'model_sha256':'a','sections':[{'id':s['id'],'status':'pass'} for s in json.loads((ROOT/'qa/shape_audit_v1.json').read_text(encoding='utf-8'))['sections']],'open_defects':[]}
        source=json.loads((ROOT/'characters/baiqi/source_contract_v2.json').read_text(encoding='utf-8'))
        r['identity_check']={'character':'白绮','model_sha256':'a','open_defects':[],**{field:[{'id':p['id'],'status':'pass','target_objects':['mock_object'],'verification_images':['mock.png']} for p in source.get(field,[])] for field in ['components','variants','unparented_drawables','drawables']}}
        return m,r
    def test_numeric_pass_does_not_allow_pending_visual_review(self):
        m,r=self.fixture();r['neutral_shape']='pending'
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_stale_review_is_rejected(self):
        m,r=self.fixture();r['input_hashes']['model']='old'
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_missing_case_is_rejected(self):
        m,r=self.fixture();m['case_ids'].append('shoulder')
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_open_defects_are_rejected(self):
        m,r=self.fixture();r['open_defects']=['neck rim']
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_complete_review_can_pass(self):
        m,r=self.fixture();self.assertTrue(acceptance(m,r)['game_runtime_allowed'])
    def test_self_declared_partial_suite_is_rejected(self):
        m,r=self.fixture();m['case_ids']=m['case_ids'][:1];r['cases']=r['cases'][:1]
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_duplicate_case_review_is_rejected(self):
        m,r=self.fixture();r['cases'].append(dict(r['cases'][0]))
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_missing_multiply_overlay_is_rejected(self):
        m,r=self.fixture();r['identity_check']['drawables']=[d for d in r['identity_check']['drawables'] if d['id']!='ArtMesh53']
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_missing_body_part_is_rejected(self):
        m,r=self.fixture();r['shape_check']['sections']=[s for s in r['shape_check']['sections'] if s['id']!='feet']
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_old_shape_model_is_rejected(self):
        m,r=self.fixture();r['shape_check']['model_sha256']='old'
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_partial_shape_render_is_rejected(self):
        m,r=self.fixture();r['shape_check']['coverage_complete']=False
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_generic_female_foundation_is_rejected(self):
        m,r=self.fixture();del r['identity_check']
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_missing_hidden_component_is_rejected(self):
        m,r=self.fixture();r['identity_check']['components']=[p for p in r['identity_check']['components'] if p['id']!='Part3']
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_missing_alternate_hair_is_rejected(self):
        m,r=self.fixture();r['identity_check']['variants']=[p for p in r['identity_check']['variants'] if p['id']!='E-Hair-Ponytail.exp3']
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_stale_identity_review_is_rejected(self):
        m,r=self.fixture();r['identity_check']['model_sha256']='old'
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
    def test_identity_without_visual_evidence_is_rejected(self):
        m,r=self.fixture();r['identity_check']['components'][0]['verification_images']=[]
        self.assertFalse(acceptance(m,r)['game_runtime_allowed'])
if __name__=='__main__':unittest.main()
