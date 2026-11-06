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
    def test_central_publication_distributes_all_choices_without_ninefold_cost_or_duration(self):
        from test_standard_runtime import open_planned,event_payload
        s=open_planned(e.fresh_state('central-pool'))
        slot=s['schedule'][0];slot.update(kind='central',node_id=None)
        event=event_payload(s,slot,project=True,cost=2)
        out=e.publish_event(s,event)
        for c in out['events'][event['id']]['choices']:
            self.assertEqual(c['growth_distribution']['version'],4)
            self.assertEqual(len(m.targets(out,c)),9)
            self.assertEqual(c['disclosure']['participant_count'],1)
            self.assertTrue(all(len(row['growth'])==9 for row in c['disclosure']['rows']))
            self.assertIn('9개 지역에 균등 배분',r.compact_effects(out,c))
        c=out['events'][event['id']]['choices'][0];single=copy.deepcopy(c);single.pop('growth_distribution')
        for grade in e.GRADES:self.assertEqual(e.project_terms(c,grade),e.project_terms(single,grade))
        self.assertNotIn('growth_distribution',event['choices'][0])

    def test_integrated_central_publication_discloses_one_participant_and_nine_recipients(self):
        from unittest.mock import patch
        from test_standard_runtime import open_planned,event_payload
        with patch.object(e,'dependency',e._production_dependency):
            s=open_planned(e.fresh_state('integrated-central-pool'))
            slot=s['schedule'][0];slot.update(kind='central',node_id=None)
            event=event_payload(s,slot,project=True,cost=2)
            for c in event['choices']:c['requirement']={'difficulty':'보통','reason':'중앙 업무 개선'}
            event['choices'][0]['project_spec'].update(completion_level='보통',completion_reason='업무 정착')
            event['opponent'].update(requirement={'difficulty':'보통','reason':'업무 인계 보류'},capacity_field_ids=[])
            out=e.publish_event(s,event);stored=out['events'][event['id']]
            self.assertEqual(stored['relative_rule']['version'],'integrated-v2')
            body=r.event_block(out,stored)
            self.assertIn('총사업비 **2.00**',body)
            self.assertNotIn('참여거점',body)
            self.assertIn('수혜거점 **9개**',body)
            self.assertIn('총기간 **',body)
            self.assertNotIn('× 9개 거점',body)

    def test_central_pool_preserves_signed_total_and_single_reward_draw(self):
        for grade in e.GRADES:
            s,c=self.fixture();c['project_spec'].pop('negative_removal_reward_version');c.pop('growth_distribution')
            m.prepare(c,s,{'kind':'central'})
            single=copy.deepcopy(c);single.pop('growth_distribution');single.pop('total_terms_version',None);base=copy.deepcopy(s)
            with localcontext() as ctx:
                ctx.prec=40
                e.apply_growth(s,c,grade,'central',[],[])
                e.apply_growth(base,single,grade,'central',[],[])
                self.assertEqual(sum(Decimal(x['annual_pp']) for x in s['effects']),sum(Decimal(x['annual_pp']) for x in base['effects']))
            self.assertEqual(s['draws'],base['draws'])
            self.assertEqual(len(s['effects']),9 if base['effects'] else 0)

    def test_central_scores_and_existing_regional_distribution_remain_unchanged(self):
        s,c=self.fixture();c.pop('growth_distribution');c['growth_targets'][0].update(scope='central',node_id=None,score='육군')
        before=copy.deepcopy(c);m.prepare(c,s,{'kind':'central'});before['total_terms_version']=1;self.assertEqual(c,before)
        s,c=self.fixture();m.prepare(c,s,{'kind':'regional'});self.assertEqual(c['growth_distribution']['version'],4)
        self.assertEqual(c['total_terms_version'],1)

    def test_special_multinode_total_terms_and_legacy_duration(self):
        s,c=self.fixture();c.pop('growth_distribution')
        second=copy.deepcopy(c['growth_targets'][0]);second['node_id']=list(s['countries']['조선']['nodes'])[1]
        c['growth_targets'].append(second)
        old=copy.deepcopy(c)
        self.assertEqual(e.project_terms(old,'성공')[1],8)
        m.prepare(c,s,{'kind':'special'})
        self.assertEqual(e.project_terms(c,'성공')[1],4)
        self.assertEqual(len(m.targets(s,c)),2)
        self.assertEqual(e.project_terms(old,'성공')[1],8)
        c.pop('growth_distribution')
        with self.assertRaises(ValueError):m.validate(s,c,publication=True)

    def test_new_pool_result_reports_total_once(self):
        s,c=self.fixture();m.prepare(c,s,{'kind':'special'})
        changes=[];e.apply_growth(s,c,'대성공','completion',changes,[])
        body=r.changes_text({'changes':changes,'deferred':[]})
        self.assertEqual(body.count('전국 재정 연성장 보정'),1)
        self.assertNotIn('수혜거점',body)
        self.assertNotIn('총량',body)

    def test_legacy_nationwide_rows_collapse_but_partial_and_unequal_stay(self):
        nodes=['한성','경기도','충청도','전라도','경상도','강원도','황해도','평안도','함경도']
        rows=[{'label':'조선 '+node+' 산업 연성장 보정','annual_pp':'0.06','start':24,'end':64} for node in nodes]
        record={'changes':rows,'deferred':[]}
        self.assertEqual(r.changes_text(record),'전국 산업 연성장 보정 +0.06%p · 1842년 1분기~1851년 4분기 · 10년')
        before=copy.deepcopy(rows)
        self.assertNotIn('전국 산업',r.changes_text({'changes':rows[:-1],'deferred':[]}))
        rows[-1]['annual_pp']='0.07'
        self.assertNotIn('전국 산업',r.changes_text(record))
        rows[-1]=before[-1];rows[-1]['start']=25
        self.assertNotIn('전국 산업',r.changes_text(record))

    def test_splits_keep_negative_total_and_remainder(self):
        for value in ('0.1','-0.1','1.23456789'):
            with localcontext() as ctx:
                ctx.prec=40
                self.assertEqual(sum(m.amounts(value,9)),Decimal(value))

if __name__=='__main__':unittest.main()
