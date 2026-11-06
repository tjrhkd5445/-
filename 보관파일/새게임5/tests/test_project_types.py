import sys as _legacy_sys
from pathlib import Path as _LegacyPath
_legacy_sys.path.insert(0,str(_LegacyPath(__file__).resolve().parents[2]/'tests'))
import legacy_relative_fixture as legacy_fixture
import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
def module(name):
    spec=importlib.util.spec_from_file_location('types_'+name,ROOT/(name+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return legacy_fixture.install_v1(m)

class ProjectTypesTests(unittest.TestCase):
    def setUp(self):
        self.m=module('표준운영')
        self.state=self.m.begin_quarter(self.m.fresh_state('project-types'))
        self.pid='test:project'
        choice={'mode':'project','policy_id':'test','growth_targets':[],'extra_burden':1,
            'component_spec':{'field_id':16,'success_name':'구축 성과','failure_name':'공정 관리 실패'},
            'project_spec':{'project_type':'construction','duration':{'base':2},
                'completion_effects_by_grade':{g:[] for g in self.m.GRADES},
                'result_speech':{g:'공정과 설비를 살펴보고 아뢰옵니다.' for g in self.m.GRADES}}}
        self.state['projects'][self.pid]={'id':self.pid,'source_event':'test','title':'시험 공방',
            'choice':choice,'reporter_id':next(iter(self.state['people'])),'status':'active',
            'due':0,'paid':3,'duration':2,'completion_dc':11,'rules_hash':self.m.rules_hash(),
            'completion_bonus':{'rule':'start-capacities','parts':{'산업·자원·에너지 역량':0},'total':0}}
        self.state['facility_modifier_reservations']=[{'project_id':self.pid,'status':'pending',
            'modifier':{'id':'test-facility','name':'시험 공방','country':'조선','field_id':16,
                'field_name':'산업·자원·에너지','modifier':1,'kind':'facility'}}]

    def complete(self,die):
        original=self.m.roll
        self.m.roll=lambda s,k,sides: die if k.endswith(':completion') else original(s,k,sides)
        return self.m.complete_project(self.state,self.pid,condition_met=True,reason='인수검수')

    def test_construction_failures_delay_without_growth_or_cost(self):
        for die,grade,delay in ((10,'실패',1),(6,'대실패',2),(1,'초실패',3)):
            with self.subTest(grade=grade):
                self.state['projects'][self.pid]['choice']['project_spec']['completion_effects_by_grade'][grade]=[{'kind':'cash','delta':-5,'reason':'기존 실패 비용표'}]
                self.m.apply_growth=lambda *a: self.fail('실패 구축형 성장률 지급 금지')
                s=self.complete(die);p=s['projects'][self.pid]
                self.assertEqual((p['status'],p['completion_grade'],p['auto_complete_quarter']),('delayed',grade,delay))
                self.assertEqual(s['cash'],self.state['cash'])
                self.assertEqual(s['facility_modifier_reservations'][0]['status'],'pending')
                self.assertEqual(s['effects'],self.state['effects'])
                self.assertEqual(len(s['modifiers'])-len(self.state['modifiers']),int(grade=='초실패'))
                with self.assertRaises(ValueError):self.m.complete_project(s,self.pid,condition_met=True,reason='재시도 금지')

    def test_begin_auto_completes_once_without_roll_growth_or_extra_experience(self):
        self.state['quarter_index']=2
        s=self.complete(10);s['phase']='ready';s['quarter_index']=3
        self.m.roll=lambda *a: self.fail('자동 준공 주사위 금지')
        self.m.apply_growth=lambda *a: self.fail('자동 준공 성장률 금지')
        self.m.register_component=lambda *a: self.fail('자동 준공 경험 금지')
        a=self.m.begin_quarter(s)
        self.assertEqual(a['projects'][self.pid]['status'],'completed')
        self.assertEqual(a['cash'],s['cash']);self.assertEqual(a['draws'],s['draws'])
        self.assertEqual(a['facility_modifier_reservations'][0]['status'],'activated')
        self.assertEqual(a['results'][-1]['grade'],'실패');self.assertTrue(a['results'][-1]['automatic'])
        count=len(a['results']);self.m.finish_delayed_projects(a);self.assertEqual(len(a['results']),count)
        output=module('표준출력').result_block(a['results'][-1],a)
        self.assertIn('자동 완공',output);self.assertIn('성장률 보상 없음',output)

    def test_delay_is_not_archived_and_does_not_finish_early(self):
        s=self.complete(1);s['quarter_index']=1
        # Avoid reading any archive for ordinary delayed processing.
        with tempfile.TemporaryDirectory() as folder:
            a=module('기록보관').compact(s,folder)
        self.assertIn(self.pid,a['projects'])
        self.assertEqual(a['followups'][-1]['due'],3)
        self.m.finish_delayed_projects(a)
        self.assertEqual(a['projects'][self.pid]['status'],'delayed')

    def test_objective_failure_delays_and_uses_existing_growth_rules(self):
        self.state['projects'][self.pid]['choice']['project_spec']['project_type']='objective'
        seen=[];self.m.apply_growth=lambda *args:seen.append(args[2])
        s=self.complete(6)
        self.assertEqual(s['projects'][self.pid]['status'],'delayed');self.assertEqual(seen,['대실패'])
        s['quarter_index']=3;self.m.finish_delayed_projects(s)
        self.assertEqual(s['projects'][self.pid]['status'],'completed')
        self.assertEqual(seen,['대실패'])

    def test_success_is_immediate_and_uses_existing_rewards(self):
        seen=[];self.m.apply_growth=lambda *args:seen.append(args[2])
        s=self.complete(11)
        self.assertEqual(s['projects'][self.pid]['status'],'completed');self.assertEqual(seen,['성공'])
        self.assertEqual(s['facility_modifier_reservations'][0]['status'],'activated')

    def test_missing_or_invalid_project_type_is_rejected_before_publication(self):
        import sys
        sys.path.insert(0,str(ROOT.parent/'tests'))
        import test_standard_runtime as fixture
        s=fixture.open_planned(self.m.fresh_state('type-required'))
        event=fixture.event_payload(s,s['schedule'][0],project=True,cost=2)
        for c in event['choices']:c['effect_review']={'primary':'growth','direct_result':'시험 성과','reason':'직접 개선','nonduplication':'중복 없음'}
        for value in (None,'unknown'):
            candidate=copy.deepcopy(event)
            candidate['choices'][0]['project_spec']['project_type']=value
            with self.assertRaisesRegex(ValueError,'construction'):
                self.m.publish_event(s,candidate)

    def test_explicit_migration_preserves_grade_dice_and_current_quarter(self):
        s=self.complete(10);p=copy.deepcopy(s['projects'].pop(self.pid));p['status']='failed'
        record=s['results'][0];record['status']='failed';record['changes']=[]
        s['completion_reports']=[{'record':copy.deepcopy(record),'report_through_quarter':1}]
        s['results']=[];s['completed_assets']={self.pid:{'status':'failed'}}
        s['quarter_index']=1
        a=self.m.activate_project_types(s,project_types={self.pid:'construction'},restore_projects={self.pid:p})
        self.assertEqual(a['projects'][self.pid]['status'],'completed')
        self.assertEqual(a['quarter_index'],s['quarter_index']);self.assertEqual(a['cash'],s['cash'])
        self.assertEqual(a['draws'],s['draws']);self.assertEqual(a['effects'],s['effects'])
        self.assertEqual(a['completion_reports'][0]['record']['die'],10)
        self.assertEqual(a['completion_reports'][0]['record']['grade'],'실패')
        with self.assertRaises(ValueError):self.m.activate_project_types(a)

if __name__=='__main__':unittest.main()
