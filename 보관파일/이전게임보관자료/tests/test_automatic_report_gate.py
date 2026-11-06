import copy,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,save,digest
from 턴처리 import TurnProcessor
from 보고전달검수 import verify,validate_body
from 보고출력 import person
class GateTests(unittest.TestCase):
    def fixture(self,folder):
        s=load();s['runtime'].pop('prepared_events_signature',None)
        root=Path(folder);(root/'현재 사용 폴더').mkdir();save(s,root/'현재 사용 폴더/판정기준.json')
        return TurnProcessor(root),dict(turn=s['period']['turn'],events=copy.deepcopy(s['current_events']),cash_reward_considered=True,history_assessment='등록 역사후보 검토 완료')
    def test_prepare_automatically_certifies(self):
        with tempfile.TemporaryDirectory() as folder:
            p,payload=self.fixture(folder);result=p.prepare(payload)
            self.assertIn('보고 본문 검수 완료',result['status']);self.assertIn('26-royal-consort',verify(p))
    def test_bad_body_blocks_prepare_without_state_change(self):
        for bad in ['wrong_portrait','missing_table']:
            with self.subTest(bad=bad),tempfile.TemporaryDirectory() as folder:
                p,payload=self.fixture(folder);old=digest(p.load());original=p.report
                def report(*args,**kwargs):
                    body=original(*args,**kwargs)
                    return body.replace('26-royal-consort-hong-yejin.png','28-empress-hong-yejin.png') if bad=='wrong_portrait' else body.replace('전선별 합류·투입 현황','누락')
                with patch.object(p,'report',side_effect=report):
                    with self.assertRaises(ValueError):p.prepare(payload)
                self.assertEqual(digest(p.load()),old)
    def test_princess_paths(self):
        s=load()
        for name in ['이명희','이명서']:
            body=person(s,name);self.assertIn('![',body);validate_body(s,body)
