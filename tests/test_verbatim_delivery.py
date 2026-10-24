import copy,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 턴처리 import TurnProcessor
from 보고전달검수 import validate_body,certify,verify_delivery

class VerbatimDelivery(unittest.TestCase):
    def setUp(self):
        self.s=load();self.body=TurnProcessor().report(True)
        self.choice=self.s['current_events'][0]['choices'][0]
        self.person=next(p for p in self.s['portraits'] if p['name']==self.choice['proposer_name'])
    def test_original_passes_with_or_without_mode(self):
        validate_body(self.s,self.body)
        validate_body(self.s,self.body,True)
    def test_missing_office_or_speech_rejected_without_mode(self):
        for old in ('**1. '+self.person['name']+' '+self.person['office_display']+' — '+self.choice['title']+'**','“'+self.choice['speech']+'”'):
            bad=self.body.replace(old,'',1)
            with self.subTest(old=old):
                with self.assertRaises(ValueError):validate_body(self.s,bad)
    def test_users_shortened_example_rejected_without_mode(self):
        text='**1. 윤태희 — 강경: 외교적 승인 전 일괄 표기변경 거부**\n기본: 외교 +5 · 교육 +4 · 친소파 +3\n자동: +3 → 합계 +15'
        with self.assertRaises(ValueError):validate_body(self.s,text)
        with self.assertRaises(ValueError):validate_body(self.s,text.replace('**',''))
    def test_candidate_must_match_original_exactly(self):
        with tempfile.TemporaryDirectory() as folder:
            p=SimpleNamespace(root=Path(folder),load=lambda:self.s,_check=lambda s:None,report=lambda *args:self.body)
            certify(p,True)
            self.assertEqual(verify_delivery(p,self.body),self.body)
            self.assertEqual(verify_delivery(p),self.body)
            for bad in (self.body+'\n',self.body.replace('**예상효과:**','효과:'),'선택지는 이전과 같습니다.'):
                with self.subTest(bad=bad[:20]):
                    with self.assertRaises(ValueError):verify_delivery(p,bad)
    def test_public_delivery_uses_same_gate(self):
        with patch('보고전달검수.verify_delivery',return_value=self.body) as gate:
            with patch.object(TurnProcessor,'verify_backup',return_value={'status':'ok'}):
                self.assertEqual(TurnProcessor().deliver_report(self.body),self.body)
        gate.assert_called_once();self.assertEqual(gate.call_args.args[1],self.body)

if __name__=='__main__':unittest.main()
