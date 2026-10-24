import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from test_event_capacity_system import state,event,FixedDraws
from 턴공통 import evaluate_case
from 보고출력 import render_results
from 보고전달검수 import validate_body

class WinningDraws:
    def roll(self,key,sides):return sides if ':player' in key else 1

class RegistrationDisplay(unittest.TestCase):
    def fixture(self,win):
        s=state();s['national'].update(민심=100,교육=100,외교=100,기술=100)
        e=event(s)
        for c in e['choices']:c['bonus_basis'].pop('political_faction')
        from 사건역량 import freeze
        freeze(s,e);s,j=evaluate_case(s,e,{'choice':1},WinningDraws() if win else FixedDraws())
        turn=s['period']['turn'];s['ledger']['turn'+str(turn)]['judgments']=[j]
        return s,j,turn
    def test_positive_and_negative_names_and_cached_bonus(self):
        for win in (True,False):
            s,j,turn=self.fixture(win);body=render_results(s,turn)
            record=j['capacity_component_record']
            for text in ('**등록 보정치**',record['component'],record['capacity'],'긍정' if win else '부정','구성 1개 추가','역량 보정:'):
                self.assertIn(text,body)
            validate_body(s,body)
    def test_missing_or_wrong_component_is_rejected(self):
        s,j,turn=self.fixture(True);body=render_results(s,turn);r=j['capacity_component_record']
        for old in (r['component'],r['capacity'],'역량 보정:'):
            with self.subTest(old=old):
                with self.assertRaises(ValueError):validate_body(s,body.replace(old,'누락'))
        s['capacity_registry'][2]['components']=[]
        with self.assertRaises(ValueError):validate_body(s,body)
    def test_battle_only_reports_lessons_not_immediate_component(self):
        s,j,turn=self.fixture(True);j.pop('capacity_component_record');j['event_kind']='war'
        j['war_lessons_entry']={'capacity':'육군 지상작전 역량','delta':1}
        body=render_results(s,turn)
        self.assertIn('보정치 즉시 등록 없음',body);self.assertIn('전훈 점수 +1',body)
        self.assertNotIn('구성 1개 추가',body);validate_body(s,body)
        with self.assertRaises(ValueError):validate_body(s,body.replace('전훈 점수 +1','전훈 점수 +2'))

if __name__=='__main__':unittest.main()
