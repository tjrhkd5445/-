import sys as _legacy_sys
from pathlib import Path as _LegacyPath
_legacy_sys.path.insert(0,str(_LegacyPath(__file__).resolve().parents[2]/'tests'))
import legacy_relative_fixture as legacy_fixture
import copy
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
ROOT=Path(__file__).resolve().parents[1]

def engine():
    sp=importlib.util.spec_from_file_location('start_test_engine',ROOT/'표준운영.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return legacy_fixture.install_v1(m)

class ProjectStartTests(unittest.TestCase):
    def setUp(self):
        self.m=engine();sys.path.insert(0,str(ROOT.parent/'tests'))
        import test_standard_runtime as fixture
        self.s=self.m.begin_quarter(self.m.fresh_state('project-start-test'));self.s['cash']=50
        slot={'id':'start-slot','node_id':next(iter(self.s['countries']['조선']['nodes'])),'field_ids':[22,17,21]};self.s['schedule']=[slot]
        e=fixture.event_payload(self.s,slot,project=True,cost=2)
        e.update(type='project_start',agreed_project=True,start_dc=11,difficulty='보통',type_reason='합의한 사업의 자금·발주 준비와 착수 시기를 판정한다.',stakeholder_review=[{'actor':'사업 담당자','interest':'합의 사업 착수','demand':'준비 조건 확인','action':'발주 준비에 협조한다.'}])
        e.pop('opponent');e['choices']=e['choices'][:1]
        situation={'problem':'합의 사업의 자금·발주 준비를 확인해야 한다.','context_basis':'합의한 기존 사업','fact_status':'검증용 가상 상황','stakes':'착수 시점','stakeholders':copy.deepcopy(e['stakeholder_review'])}
        e.update(self.m.dependency('사건유형검수').prepare_situation(situation));self.event=e
        self.api=lambda:SimpleNamespace(**self.m.__dict__)

    def resolve(self,die,dc=11):
        event=copy.deepcopy(self.event)
        if dc==9:event.update(start_dc=9,difficulty='쉬움')
        s=self.m.publish_event(self.s,event);self.m.roll=lambda state,key,sides:die
        return self.m.resolve_event(s,event['id'],1)

    def test_six_grades_use_success_discounts_or_base_terms_and_delay(self):
        for die,dc,grade,delay in [(1,11,'초실패',3),(6,11,'대실패',2),(10,11,'실패',1),(11,11,'성공',0),(16,11,'대성공',0),(19,9,'초성공',0)]:
            with self.subTest(grade=grade):
                s=self.resolve(die,dc);p=next(iter(s['projects'].values()))
                self.assertEqual(p['start_grade'],grade);self.assertEqual(p['auto_start_quarter'],delay)
                cost,duration=self.m.project_terms(self.event['choices'][0],grade if not delay else '성공')
                self.assertEqual((p['total_project_cost'],p['duration']),(cost,duration))
                self.assertEqual(p['completion_bonus']['total'],0)
                self.assertFalse(s['effects']);self.assertEqual(s['factions'],self.s['factions'])
                if delay:
                    self.assertEqual(p['status'],'awaiting_start');self.assertIsNone(p['started']);self.assertIsNone(p['due'])
                    self.assertEqual(s['cash'],50);self.assertEqual(p['reserved_cash'],cost)
                else:
                    self.assertEqual(p['status'],'active');self.assertEqual(p['due'],duration);self.assertEqual(s['cash'],50-cost)

    def test_waiting_starts_once_with_original_bonus_no_roll_or_extra_experience(self):
        s=self.resolve(6);p=next(iter(s['projects'].values()));before=copy.deepcopy(s)
        self.m.roll=lambda *args:self.fail('자동 착수 재추첨 금지')
        self.m.register_component=lambda *args:self.fail('자동 착수 추가 경험 금지')
        self.m.apply_growth=lambda *args:self.fail('자동 착수 성장률 금지')
        helper=self.m.dependency('장기착수');s['quarter_index']=1;helper.start_waiting(s,self.api())
        self.assertEqual(p['status'],'awaiting_start')
        s['quarter_index']=2;helper.start_waiting(s,self.api())
        self.assertEqual((p['status'],p['started'],p['due']),('active',2,2+p['duration']))
        self.assertEqual(p['completion_bonus'],before['projects'][p['id']]['completion_bonus'])
        self.assertEqual(s['draws'],before['draws']);self.assertEqual(s['modifiers'],before['modifiers'])
        count=len(s['results']);helper.start_waiting(s,self.api());self.assertEqual(len(s['results']),count)

    def test_prepare_does_not_publish_roll_spend_or_start(self):
        self.m.roll=lambda *args:self.fail('사전공개 추첨 금지')
        s=self.m.dependency('장기착수').prepare(self.s,self.event,self.api())
        for k in ('cash','events','projects','draws','effects','factions','countries'):self.assertEqual(s[k],self.s[k])
        draft=s['event_drafts'][0];self.assertEqual(draft['status'],'awaiting_start_modifiers')
        self.assertEqual(draft['start_dc'],11);self.assertEqual(draft['bonuses']['1']['total'],0)
        renderer=self.m.dependency('표준출력');self.assertIn('착수',renderer.render_report(s))

    def test_private_capital_and_cash_reservation(self):
        self.event['choices'][0]['project_spec']['funding']={'state_cash_share':'0','private_cash_share':'1'}
        s=self.resolve(10);p=next(iter(s['projects'].values()))
        self.assertEqual(p['reserved_cash'],0);self.assertEqual(s['cash'],50)
        self.event['choices'][0]['project_spec'].pop('funding')
        s=self.resolve(10)
        with self.assertRaisesRegex(ValueError,'예약 재원'):self.m.atomic(s,'test-spend',lambda x:x.update(cash=0))
        s['quarter_index']=1;s['phase']='ready';s=self.m.begin_quarter(s)
        self.assertEqual(next(iter(s['projects'].values()))['status'],'active')

    def test_pending_project_survives_compaction_without_scope_gate(self):
        import tempfile
        s=self.resolve(6)
        with tempfile.TemporaryDirectory() as folder:s=self.m.dependency('기록보관').compact(s,folder)
        p=next(iter(s['projects'].values()));self.assertEqual(p['status'],'awaiting_start')
        p.update(status='active',started=0,due=0,reserved_cash=0)
        p['choice']['project_spec']['scope_confirmation_required']=True
        self.m.roll=lambda state,key,sides:1
        out=self.m.complete_project(s,p['id'])
        self.assertNotEqual(out['projects'][p['id']]['status'],'active')

    def test_only_explicit_capacity_requests_and_no_extra_budget(self):
        event=copy.deepcopy(self.event);c=event['choices'][0]
        c['basis']['capacity_reviews']=[{'field_id':16,'request_id':'extra','applies':True,'reason':'시설 발주와 자재 조달'}]
        with self.assertRaisesRegex(ValueError,'사용자 명시'):self.m.publish_event(self.s,event)
        self.s['capacity_requests']=[{'id':'extra','field_id':16,'country':'조선','policy_id':c['policy_id'],'player_text':'산업 역량 추가를 요청한다.'}]
        s=self.m.publish_event(self.s,event);b=s['events'][event['id']]['bonuses']['1']
        self.assertEqual(b['applied_capacity_field_ids'],[16,22]);self.assertEqual(len(b['parts']),2)
        for args in ({'extra_budget':1},):
            with self.assertRaises(ValueError):self.m.resolve_event(s,event['id'],1,**args)

    def test_requested_royal_applies_once_and_is_excluded_from_completion_snapshot(self):
        s=self.m.publish_event(self.s,self.event);self.m.roll=lambda *args:10
        expected=self.m.tier(s['countries']['조선']['central']['왕권'])
        result=self.m.resolve_event(s,self.event['id'],1,royal=True)
        record=result['results'][-1];project=next(iter(result['projects'].values()))
        self.assertEqual(record['bonus']['parts']['왕권보정'],expected)
        self.assertEqual(record['final'],10+expected)
        self.assertTrue(result['royal_used']);self.assertFalse(s['royal_used'])
        self.assertNotIn('왕권보정',project['completion_bonus']['parts'])
        self.assertEqual(project['completion_bonus']['total'],0)
        denied=copy.deepcopy(s);denied['royal_used']=True
        self.m.roll=lambda *args:self.fail('왕권 중복 사용은 추첨 전 차단')
        with self.assertRaisesRegex(ValueError,'왕권 턴당1회'):
            self.m.resolve_event(denied,self.event['id'],1,royal=True)

if __name__=='__main__':unittest.main()
