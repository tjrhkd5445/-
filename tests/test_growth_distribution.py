import copy
import unittest
from decimal import Decimal,localcontext
from test_standard_runtime import e,r

m=e.dependency('성장보상배분')

class GrowthDistributionTests(unittest.TestCase):
    def fixture(self):
        s=e.fresh_state('growth-allocation');ids=list(s['countries']['조선']['nodes'])
        c={'policy_id':'pooled-finance','mode':'project','reward_duration':4,'reward_kind':'무료즉시','cash_cost':0,'extra_burden':'1','economy_multiplier':'1','growth_targets':[{'country':'조선','scope':'node','node_id':ids[0],'score':'재정','reason':'전국 회계 구조 개선'}],'project_spec':{'project_type':'objective','negative_removal_reward_version':1,'duration':{'min':2,'base':4,'max':6},'cash':{'min':0,'base':0,'max':0},'completion_effects_by_grade':{g:[] for g in e.GRADES}},'effects_by_grade':{g:[] for g in e.GRADES},'execution_by_grade':{g:'choice' for g in e.GRADES},'burden_reason':'기존 관청 업무','growth_distribution':{'version':1,'method':'equal','coverage':'nationwide','node_ids':ids,'basis':'전국 관서 재정 개선'}}
        return s,c
    def test_standard_negative_profile_publishes_with_distributed_disclosure(self):
        from test_standard_runtime import open_planned,event_payload
        s=open_planned(e.fresh_state('publish-allocation'));p=event_payload(s,s['schedule'][0],project=True)
        c=p['choices'][0];c['effect_review']['primary']='negative_removal'
        c['outcome_profile']={'type':'negative_removal','version':1,'target':'joseon1836-modifier-09'}
        c['growth_distribution']={'version':1,'method':'equal','coverage':'nationwide','node_ids':list(s['countries']['조선']['nodes']),'basis':'전국 교육 구조의 단일 보상 총량'}
        out=e.publish_event(s,p);stored=out['events'][p['id']]['choices'][0]
        self.assertEqual(len(stored['growth_targets']),1)
        self.assertEqual(len(stored['disclosure']['rows'][3]['growth']),9)
        self.assertEqual(stored['disclosure']['participant_count'],1)

    def test_equal_distribution_preserves_total_for_all_six_grades(self):
        for grade in e.GRADES:
            s,c=self.fixture();base=copy.deepcopy(s);single=copy.deepcopy(c);single.pop('growth_distribution')
            with localcontext() as ctx:
                ctx.prec=40
                e.apply_growth(s,c,grade,'completion',[],[])
                e.apply_growth(base,single,grade,'completion',[],[])
                self.assertEqual(sum(Decimal(x['annual_pp']) for x in s['effects']),sum(Decimal(x['annual_pp']) for x in base['effects']))
            if grade in ('성공','실패'):self.assertFalse(s['effects'])
            else:
                self.assertEqual(len(s['effects']),9)
                self.assertEqual({x['node_id'] for x in s['effects']},set(c['growth_distribution']['node_ids']))
                self.assertEqual(s['draws'],base['draws'])
    def test_recipient_count_does_not_multiply_cost_or_duration(self):
        s,c=self.fixture();m.validate(s,c,publication=True)
        base=copy.deepcopy(c);base.pop('growth_distribution')
        self.assertEqual(e.participants(c),1)
        for grade in e.GRADES:self.assertEqual(e.project_terms(c,grade),e.project_terms(base,grade))
    def test_disclosure_and_summary_show_all_recipients_and_pool(self):
        s,c=self.fixture();rows=e.disclose_choice(s,c)
        self.assertEqual(rows['participant_count'],1)
        for row in rows['rows']:self.assertEqual(len(row['growth']),9)
        self.assertIn('총량 A',r.compact_effects(s,c))
    def test_bad_scopes_and_duplicate_or_missing_nodes_rejected(self):
        for kind in ('duplicate','missing','central','nonobjective','allnodes','method'):
            s,c=self.fixture();spec=c['growth_distribution']
            if kind=='duplicate':spec['node_ids'].append(spec['node_ids'][0])
            if kind=='missing':spec['node_ids'].append('unknown')
            if kind=='central':c['growth_targets'][0].update(scope='central',node_id=None,score='외교')
            if kind=='nonobjective':c['project_spec']['project_type']='construction'
            if kind=='allnodes':spec['node_ids'].pop()
            if kind=='method':spec['method']='population'
            with self.assertRaises(ValueError):m.validate(s,c,publication=True)
    def test_frozen_recipients_do_not_expand_after_publication(self):
        s,c=self.fixture();m.validate(s,c,publication=True);ids=c['growth_distribution']['node_ids'][:]
        s['countries']['조선']['nodes']['future']=copy.deepcopy(next(iter(s['countries']['조선']['nodes'].values())))
        self.assertEqual([x['node_id'] for x in m.targets(s,c)],ids)
    def test_splits_keep_negative_total_and_remainder(self):
        for value in ('0.1','-0.1','1.23456789'):
            with localcontext() as ctx:
                ctx.prec=40
                self.assertEqual(sum(m.amounts(value,9)),Decimal(value))

if __name__=='__main__':unittest.main()
