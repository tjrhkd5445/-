import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 전쟁결과출력 import render_sections,records
from 전쟁문서 import render_documents

class ConfirmedWarReports(unittest.TestCase):
    def setUp(self):
        self.s=load();self.p=next(p for p in self.s['projects'] if p.get('fronts'))

    def test_confirmed_battles_and_no_pending_peace(self):
        before=copy.deepcopy(self.s);sections=render_sections(self.s,self.p)
        battles,_=records(self.s,self.p)
        for _,_,j in battles:self.assertIn(j['speech'],sections['battle_report'])
        self.assertEqual(sections['peace_report'].strip(),'## 종전·강화협상 보고')
        self.assertNotIn('미확인',sections['battle_report'])
        self.assertEqual(self.s,before)

    def test_scheduled_peace_is_not_a_confirmed_result(self):
        self.s['scheduled_events'].append({'id':'pending-peace','war_project_id':self.p['id'],'peace_winner':'player','title':'아직 협의하지 않은 배상금'})
        self.assertNotIn('배상금',render_sections(self.s,self.p)['peace_report'])

    def test_confirmed_end_and_negotiation_are_rendered(self):
        self.p.update(war_end_turn=300,winner='player',war_end_reason='시험 확정 사유',status='승리')
        self.s['ledger']['test-end']={'turn':301,'events':[{'id':'confirmed-peace','war_project_id':self.p['id'],'peace_winner':'player','title':'시험 강화'}],'judgments':[{'id':'confirmed-peace','grade':'성공','speech':'확정된 시험 강화 내용'}]}
        output=render_sections(self.s,self.p)['peace_report']
        self.assertIn('시험 확정 사유',output);self.assertIn('확정된 시험 강화 내용',output)

    def test_both_document_templates_include_sections_once(self):
        for output in render_documents(self.s,self.p).values():
            self.assertEqual(output.count('## 전투 종료·재합류 보고'),1)
            self.assertEqual(output.count('## 종전·강화협상 보고'),1)
