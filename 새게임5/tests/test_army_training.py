import copy
import unittest
from decimal import Decimal as D
from types import SimpleNamespace
import test_project_types as fixture

class ArmyTrainingTests(unittest.TestCase):
    def setUp(self):
        f=fixture.ProjectTypesTests();f.setUp()
        self.e=f.m;self.s=f.state;self.m=fixture.module('육군훈련');self.ns=SimpleNamespace(**vars(self.e))
        self.p=self.s['projects'][f.pid];self.pid=f.pid
        self.s['facility_modifier_reservations']=[]
        self.c=self.p['choice']
        self.c.update(cash_cost='0.004',number=1,proposer_id=self.p['reporter_id'],title='기초 훈련',effect_review={'primary':'military_asset'},effects_by_grade={g:[] for g in self.e.GRADES},execution_by_grade={g:'none' if g in self.m.RULE['failure_delay'] else 'choice' for g in self.e.GRADES},army_action={'operation':'train','quantity':100,'cohort_id':'recruits'})
        army=self.s['army'];army['cohorts']['legacy']['quantity']-=100
        army['cohorts']['recruits']=dict(id='recruits',name='기초병',grade='징집병',quantity=100,origin_node_id=None,deployed=False)
        self.c['project_spec'].update(cash={k:'0.004' for k in ('min','base','max')},duration={k:2 for k in ('min','base','max')})
        self.m.reserve(self.s,self.p,self.ns)

    def complete(self,die):
        self.e.roll=lambda *args:die
        return self.e.complete_project(self.s,self.pid)

    def test_training_promotes_fixed_quantity_at_all_success_grades(self):
        for die in (11,16,20):
            s=self.complete(die)
            self.assertEqual(s['army']['personnel'],self.s['army']['personnel'])
            c=s['army']['cohorts'][self.p['army_cohort_id']]
            self.assertEqual((c['quantity'],c['grade']),(100,'예비군'))
            self.m.validate_state(s)

    def test_failure_auto_promotes_without_extra_roll_or_cost(self):
        s=self.complete(1);self.assertEqual(s['projects'][self.pid]['status'],'delayed')
        cash=s['cash'];s['quarter_index']=s['projects'][self.pid]['auto_complete_quarter']
        self.e.finish_delayed_projects(s)
        self.assertEqual(s['army']['cohorts'][self.p['army_cohort_id']]['grade'],'예비군')
        self.assertEqual(s['cash'],cash)
        with self.assertRaises(ValueError):self.m.receive(s,s['projects'][self.pid],'성공',[],self.ns)

    def test_deployment_pauses_training_and_retains_grade(self):
        ident=self.p['army_cohort_id'];self.p['due']=2
        self.m.deployment(self.s,dict(cohort_id=ident,deployed=True,basis='출전 지시'))
        self.s['quarter_index']+=1;self.m.begin(self.s,self.ns)
        self.assertEqual(self.p['due'],3)
        self.assertEqual(self.s['army']['cohorts'][ident]['grade'],'징집병')

    def test_priced_recruit_uses_frozen_economy_multiplier(self):
        s=copy.deepcopy(self.s);c=copy.deepcopy(self.c)
        c.update(mode='immediate',cash_cost='0.0025',economy_multiplier='1.25',
                 army_action={'operation':'recruit','quantity':100,'origin_node_id':next(iter(s['countries']['조선']['nodes']))},
                 execution_by_grade={g:'choice' for g in self.e.GRADES})
        c.pop('project_spec')
        before=s['army']['personnel']
        self.m.recruit(s,c,'priced-recruit','성공',[],self.ns)
        self.assertEqual(s['army']['personnel'],before+100)
        self.assertEqual(c['cash_cost'],'0.0025')
        wrong=copy.deepcopy(c);wrong['cash_cost']='0.002'
        with self.assertRaisesRegex(ValueError,'비용 불일치'):
            self.m.validate(s,wrong,self.ns)

    def test_recruit_all_grades_and_population_reservations(self):
        for grade in self.e.GRADES:
            s=copy.deepcopy(self.s);c=copy.deepcopy(self.c)
            c.update(mode='immediate',cash_cost='0.002',army_action={'operation':'recruit','quantity':100,'origin_node_id':next(iter(s['countries']['조선']['nodes']))},execution_by_grade={g:'choice' for g in self.e.GRADES})
            c.pop('project_spec');before=s['army']['personnel']
            self.m.recruit(s,c,'recruit',grade,[],self.ns)
            if grade in self.m.RULE['failure_delay']:
                self.assertEqual(s['army']['personnel'],before)
                self.assertIn('recruit:recruit',s['population_calculation']['reservations'])
                s['quarter_index']+=self.m.RULE['failure_delay'][grade];self.m.begin(s,self.ns)
                expected=100
            else:expected=100*self.m.RULE['quantity_multiplier'][grade]
            self.assertEqual(s['army']['personnel'],before+expected)
            self.assertNotIn('recruit:recruit',s['population_calculation']['reservations'])
            self.m.validate_state(s)

    def test_special_double_quantity_same_cost_and_no_capacity(self):
        s=copy.deepcopy(self.s);c=copy.deepcopy(self.c)
        c.update(cash_cost='0.05',army_action={'operation':'special','quantity':100,'origin_node_id':next(iter(s['countries']['조선']['nodes']))})
        c['project_spec'].update(cash={k:'0.05' for k in ('min','base','max')},duration={k:12 for k in ('min','base','max')})
        p=dict(id='special',title='특임군',choice=c,status='completed')
        self.m.reserve(s,p,self.ns);before=s['army']['personnel']
        self.m.receive(s,p,'초성공',[],self.ns)
        self.assertEqual(s['army']['personnel'],before+200)
        self.assertEqual(s['army']['cohorts']['special:cohort']['grade'],'특임군')
        self.assertEqual(self.e.project_terms(c,'초성공'),(D('0.05'),12))

    def test_publication_and_resolution_recruit_exception(self):
        import test_standard_runtime as runtime
        runtime.e=self.e
        s=runtime.open_planned(self.e.fresh_state('recruit-full'))
        event=runtime.event_payload(s,s['schedule'][0],cost='0.002')
        c=event['choices'][0]
        c.update(growth_targets=[],effect_review={'primary':'military_asset','direct_result':'징집병 확보','reason':'신규 모집','nonduplication':'인원만 확보'},army_action={'operation':'recruit','quantity':100,'origin_node_id':next(iter(s['countries']['조선']['nodes']))})
        s=self.e.publish_event(s,event)
        self.e.roll=lambda state,key,sides:1 if ':choice:1' in key else sides
        self.e.grade=lambda *args:'초실패'
        before=s['army']['personnel'];cash=D(str(s['cash']))
        s=self.e.resolve_event(s,event['id'],1)
        self.assertEqual(s['army']['personnel'],before)
        self.assertEqual(D(str(s['cash'])),cash-D('0.002'))
        self.assertEqual(len(s['army']['pending_recruits']),1)

    def test_publication_and_resolution_special_fixed_terms(self):
        import test_standard_runtime as runtime
        runtime.e=self.e
        self.e.dependency=self.e._production_dependency
        s=runtime.open_planned(self.e.fresh_state('special-full'))
        event=runtime.event_payload(s,s['schedule'][0],project=True,cost=D('0.05'))
        c=event['choices'][0]
        c.update(growth_targets=[],effect_review={'primary':'military_asset','direct_result':'특임군 확보','reason':'신규 양성','nonduplication':'인원만 확보'},army_action={'operation':'special','quantity':100,'origin_node_id':next(iter(s['countries']['조선']['nodes']))},execution_by_grade={g:'none' if g in self.m.RULE['failure_delay'] else 'choice' for g in self.e.GRADES})
        c['project_spec'].update(project_type='construction',cash={k:'0.05' for k in ('min','base','max')},duration={k:12 for k in ('min','base','max')})
        for choice in event['choices']:choice['requirement']={'difficulty':'보통','reason':'병력 양성'}
        c['project_spec'].update(completion_level='보통',completion_reason='장기 훈련 완료')
        event['opponent']['requirement']={'difficulty':'보통','reason':'기존 인계 권한'}
        event['opponent']['capacity_field_ids']=[]
        s=self.e.publish_event(s,event)
        self.assertEqual(s['events'][event['id']]['relative_rule']['version'],'integrated-v2')
        self.assertEqual(s['events'][event['id']]['choices'][0]['workload_duration']['converted']['base'],12)
        self.e.roll=lambda state,key,sides:sides if ':relative' in key else 1
        cash=D(str(s['cash']));s=self.e.resolve_event(s,event['id'],1)
        p=s['projects'][event['id']+':project']
        self.assertEqual((p['paid'],p['duration']),(D('0.05'),12))
        self.assertEqual(D(str(s['cash'])),cash-D('0.05'))
        self.assertEqual(s['population_calculation']['reservations'][p['id']]['quantity'],200)

    def test_grade_finance_and_effective_force(self):
        counts={g:10000 for g in self.m.RULE['grades']}
        self.assertEqual(self.m.effective(counts),50000)
        self.assertEqual(self.m.annual_cost(counts),D('0.74'))
        self.assertEqual(self.m.annual_cost(counts,True)/4,D('0.25'))
        self.assertEqual(self.e.FINANCE.military_annual_cost(50000,{},army_grades=counts),D('0.74'))
        r=self.e.FINANCE.war_quarter(cash=2,payment='0.25',personnel=50000,ships={},endurance=100,army_grades=counts)
        with self.assertRaises(ValueError):self.e.FINANCE.military_annual_cost(1,{},army_grades=counts)

if __name__=='__main__':unittest.main()
