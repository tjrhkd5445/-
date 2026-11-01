import copy
import unittest
from decimal import Decimal as D
from types import SimpleNamespace
import test_project_types as fixture

class ServicePilotTests(unittest.TestCase):
    def setUp(self):
        f=fixture.ProjectTypesTests();f.setUp();self.e=f.m;self.s=f.state;self.pid=f.pid
        self.s['facility_modifier_reservations']=[]
        self.m=fixture.module('군역시범');self.ns=SimpleNamespace(**vars(self.e));self.p=self.s['projects'][self.pid]
        c=self.p['choice'];c['effect_review']={'primary':'military_service_reform'};c['effects_by_grade']={g:[] for g in self.e.GRADES};c['project_spec'].update(project_type='objective',service_reform={'version':1,'node_ids':['joseon-node-01'],'player_text':'한성 제도만 시범 개편하고 징집하지 않는다','rules':copy.deepcopy(self.m.RULE)})
        self.node='joseon-node-01'
    def complete(self,die):
        self.e.roll=lambda *args:die
        return self.e.complete_project(self.s,self.pid)
    def test_no_effect_until_success_and_no_recruitment_or_retroactive_settlement(self):
        before=copy.deepcopy(self.s)
        self.m.validate_choice(self.s,self.p['choice'])
        self.assertEqual(self.s,before)
        out=self.complete(11)
        self.assertEqual(out['army'],before['army'])
        self.assertEqual(out['cash'],before['cash'])
        self.assertEqual(out['settlements'],before['settlements'])
        self.assertEqual(out['population_calculation']['reservations'],before['population_calculation']['reservations'])
        pop=self.e.dependency('인구계산')
        self.assertEqual(pop.parameters(out,self.node)['service_ratio'],D('.025'))
        other=next(i for i in out['countries']['조선']['nodes'] if i!=self.node)
        self.assertEqual(pop.parameters(out,other)['service_ratio'],D('.01'))
        self.assertIn('한성',fixture.module('표준출력').render_service_pilots(out))
    def test_failure_does_not_activate_until_existing_remediation(self):
        out=self.complete(1)
        self.assertNotIn('military_service_pilots',out)
        out['quarter_index']=out['projects'][self.pid]['auto_complete_quarter']
        self.e.finish_delayed_projects(out)
        self.assertIn(self.pid,out['military_service_pilots'])
        with self.assertRaises(ValueError):self.m.complete(out,out['projects'][self.pid],'성공',[],self.ns)
    def test_local_levy_replaces_only_local_old_tax_and_preserves_upkeep(self):
        out=self.complete(11);pop=self.e.dependency('인구계산');plain=copy.deepcopy(out);plain.pop('military_service_pilots')
        actual=pop.annual_tax(out);base=pop.annual_tax(plain)
        n=out['countries']['조선']['nodes'][self.node];p=pop.parameters(out,self.node);v=n['scores']
        c=min(p['collection_cap'],p['collection_base']+p['collection_administration']*D(str(v['행정']))+p['collection_finance']*D(str(v['재정'])))
        row=self.m.node_tax(out,self.node,c)
        self.assertAlmostEqual(actual-base,row['annual_delta'],places=24)
        self.assertLess(row['legacy_deduction'],D('1.20'))
        self.assertEqual(row['eligible'],int(D(n['population'])*D('.25')))
        self.assertEqual(row['service_cap'],int(D(n['population'])*D('.025')))
        self.assertEqual(out['army']['personnel'],60000)
        other=next(i for i in out['countries']['조선']['nodes'] if i!=self.node)
        self.assertIsNone(self.m.node_tax(out,other,c))
    def setup_staged(self):
        ids=list(self.s['countries']['조선']['nodes'])
        spec=self.p['choice']['project_spec'];spec['duration']={'min':3,'base':4,'max':6}
        spec['service_reform']['node_ids']=ids
        spec['service_reform']['stages']=[{'name':'중부','node_ids':ids[:4]},{'name':'남부','node_ids':ids[4:6]},{'name':'북부','node_ids':ids[6:]}]
        self.p.update(started=0,duration=4,due=4)
        self.m.validate_choice(self.s,self.p['choice']);self.m.start(self.s,self.p)

    def test_stages_use_single_total_duration_and_apply_nothing_before_final_completion(self):
        self.setup_staged();before=copy.deepcopy(self.s);pop=self.e.dependency('인구계산')
        self.assertEqual([(r['start'],r['end']) for r in self.p['service_rollout']['stages']],[(0,2),(2,3),(3,4)])
        for q,name in ((0,'중부'),(1,'중부'),(2,'남부'),(3,'북부')):
            self.s['quarter_index']=q
            self.assertIn(name,self.m.rollout_status(self.s,self.p))
            self.assertNotIn('military_service_pilots',self.s)
            self.assertTrue(all(pop.parameters(self.s,i)['service_ratio']==D('.01') for i in self.s['countries']['조선']['nodes']))
        self.s['quarter_index']=4;out=self.complete(11)
        self.assertEqual(out['army'],before['army']);self.assertEqual(out['cash'],before['cash'])
        self.assertTrue(all(pop.parameters(out,i)['service_ratio']==D('.025') for i in out['countries']['조선']['nodes']))
        self.assertEqual(len(out['military_service_pilots'][self.pid]['node_ids']),9)

    def test_final_failure_keeps_old_rules_through_all_remediation_quarters(self):
        self.setup_staged();self.s['quarter_index']=4
        out=self.complete(1);self.assertEqual(out['projects'][self.pid]['status'],'delayed')
        self.assertNotIn('military_service_pilots',out)
        self.assertIn('미적용',self.m.rollout_status(out,out['projects'][self.pid]))
        out['quarter_index']=out['projects'][self.pid]['auto_complete_quarter']
        self.e.finish_delayed_projects(out)
        self.assertEqual(len(out['military_service_pilots'][self.pid]['node_ids']),9)

    def test_display_navy_estimate_is_not_a_service_exemption(self):
        out=self.complete(11);before=self.m.actual_service(out)
        out['ships']['슬루프']+=100
        self.assertEqual(self.m.actual_service(out),before)
    def test_rejects_mixed_recruitment_and_multi_region_effects(self):
        for mutation in ('recruit','multi','growth'):
            c=copy.deepcopy(self.p['choice'])
            if mutation=='recruit':c['army_action']={'operation':'recruit'}
            if mutation=='multi':c['project_spec']['service_reform']['node_ids'].append('joseon-node-02')
            if mutation=='growth':c['growth_targets']=[{'scope':'node'}]
            with self.assertRaises(ValueError):self.m.validate_choice(self.s,c)
    def test_typed_free_action_revision_requires_explicit_instruction(self):
        e=self.e;s=e.begin_quarter(e.fresh_state('typed-migration'));ident='special'
        s['schedule']=[{'id':ident,'kind':'special','node_id':self.node,'field_ids':[1,2,3]}]
        draft={'id':'free','slot_id':ident,'field_ids':[1,2,3],'reporter_id':next(iter(s['people'])),'title':'군역 논의','speech':'군역의 방도를 의논하옵니다.','type':'policy_competition','type_reason':'자유 논의','stakeholder_review':[],'choices':[]}
        s=e.prepare_free_action(s,draft)
        change=copy.deepcopy(draft);change.update(replace_typed_draft=True,migration_player_text='')
        with self.assertRaises(ValueError):e.prepare_free_action(s,change)
        change['migration_player_text']='사용자가 미등록 초안 유형 변경을 명시'
        out=e.prepare_free_action(s,change)
        self.assertEqual(out['free_action_migrations'][0]['previous']['type'],'policy_competition')
        self.assertEqual(len(out['event_drafts']),1)

if __name__=='__main__':unittest.main()
