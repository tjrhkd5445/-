"""상대판정 전환, 확률 분포, 저장/효과 연결의 행동 검증."""
import copy
import math
import unittest
from legacy_relative_fixture import preserve_v1
from unittest.mock import patch
import test_standard_runtime as fixture

e = fixture.e
rel = e.dependency('상대판정')


class RelativeJudgmentTests(unittest.TestCase):
    def setUp(self):
        preserve_v1(self, e)

    def setup_event(self, project=False, kind='policy_competition'):
        s=e.begin_quarter(e.fresh_state('relative-regression'))
        s['quarter_index']=17
        slot={'id':'relative-slot','node_id':next(iter(s['countries']['조선']['nodes'])),'field_ids':[20,1,3]}
        s['schedule']=[slot]
        event=fixture.event_payload(s,slot,project=project)
        event['type']=kind
        if kind=='policy_competition':event.pop('opponent')
        else:
            event['opponent'].update(requirement=self.req(),capacity_field_ids=[])
        for c in event['choices']:
            c['requirement']=self.req()
            if c['number']!=1 and kind=='policy_competition':
                for g in e.GRADES[:3]:c['execution_by_grade'][g]='winner'
            if c['mode']=='project':c['project_spec'].update(completion_level='보통',completion_reason='검증된 공통 운영체계 완성')
        return s,event

    @staticmethod
    def req():return {'level':2,'scale':'single','complexity':'familiar','reason':'기존 관서 사이 인수 절차 정비'}

    @staticmethod
    def high(s,key,sides):return sides if ':relative' in key else 1

    def test_equal_distribution_and_success_formula(self):
        ps=rel.probabilities(0)
        for actual,expected in zip(ps.values(),[.05,.15,.30,.30,.15,.05]):self.assertAlmostEqual(actual,expected)
        for ratio in [.1,.5,1,1.2,2,10]:
            ps=rel.probabilities(math.log2(ratio))
            self.assertAlmostEqual(sum(ps.values()),1)
            self.assertAlmostEqual(sum(ps[g] for g in e.SUCCESS),1/(1+math.exp(-4*math.log2(ratio))))

    def test_growth_expertise_and_support_never_cancel(self):
        self.assertAlmostEqual(rel.log_power(200,2)-rel.log_power(100,2),1)
        self.assertAlmostEqual(rel.log_power(1000,1)-rel.log_power(1000),1/12)
        self.assertAlmostEqual(rel.log_power(100,political=10,royal=1)-rel.log_power(100,political=10),1/20)
        self.assertEqual(rel.support(7),6)
        self.assertEqual(rel.support(-7),-6)

    def test_extreme_draws_are_finite_and_reproducible(self):
        for die in [1,rel.RULE['draw_sides']//2,rel.RULE['draw_sides']]:
            result=rel.sample(0,die)
            self.assertTrue(math.isfinite(result['z']))
            self.assertEqual(result,rel.sample(0,die))
        self.assertEqual(rel.sample(0,1)['grade'],'초실패')
        self.assertEqual(rel.sample(0,rel.RULE['draw_sides'])['grade'],'초성공')

    def test_missing_requirement_is_atomic_and_no_draw(self):
        s,event=self.setup_event();event['choices'][0].pop('requirement');before=copy.deepcopy(s)
        with self.assertRaisesRegex(ValueError,'요구 수준'):e.publish_event(s,event)
        self.assertEqual(s,before)

    def test_requirement_is_immutable_and_snapshot_rule_guard(self):
        s,event=self.setup_event();s=e.publish_event(s,event)
        s['events'][event['id']]['choices'][0]['requirement_value']=1
        with self.assertRaisesRegex(ValueError,'변경 감지'):e.resolve_event(s,event['id'],1)

    def test_regional_scores_use_local_not_country_total(self):
        s,event=self.setup_event();s=e.publish_event(s,event);ev=s['events'][event['id']]
        values=ev['choices'][0]['relative_power']['national_scores']
        node=s['countries']['조선']['nodes'][ev['relative_node_id']]
        for f,v in values.items():self.assertEqual(v,float(node['scores'][f]))

    def test_single_joint_draw_and_legacy_effects(self):
        s,event=self.setup_event();s=e.publish_event(s,event);calls=[]
        def draw(s,key,sides):calls.append(key);return self.high(s,key,sides)
        with patch.object(e,'roll',side_effect=draw):out=e.resolve_event(s,event['id'],2)
        result=out['results'][-1]
        self.assertEqual(len([k for k in calls if ':relative' in k]),1)
        self.assertFalse(any(':choice:' in k for k in calls))
        self.assertIn(result['grade'],e.SUCCESS)
        self.assertEqual(result['adopted'],2)
        self.assertIn('relative_result',result)
        self.assertIn('수행 비율',fixture.r.result_block(result,out))
        e.valid_state(out)

    def test_defeat_adopts_baseline(self):
        s,event=self.setup_event();s=e.publish_event(s,event)
        with patch.object(e,'roll',return_value=1):out=e.resolve_event(s,event['id'],2)
        result=out['results'][-1]
        self.assertEqual(result['adopted'],1)
        self.assertEqual(result['grade'],'초실패')

    def test_actual_opponent_shared_national_and_duplicate_fields(self):
        s,event=self.setup_event(kind='actual_opposition');s=e.publish_event(s,event)
        ev=s['events'][event['id']]
        values=ev['opponent']['relative_power']['national_scores']
        for f,v in values.items():self.assertEqual(v,float(s['countries']['조선']['nodes'][ev['relative_node_id']]['scores'][f]))
        s,event=self.setup_event(kind='actual_opposition');event['opponent']['capacity_field_ids']=[1,1]
        with self.assertRaisesRegex(ValueError,'중복'):e.publish_event(s,event)

    def test_completion_uses_snapshot_and_ignores_condition_argument(self):
        s,event=self.setup_event(project=True);s=e.publish_event(s,event)
        with patch.object(e,'roll',side_effect=self.high):out=e.resolve_event(s,event['id'],1)
        pid=event['id']+':project';p=out['projects'][pid]
        self.assertEqual(p['completion_bonus'],e.freeze_start_capacities(s['events'][event['id']]['bonuses']['1'])) # 착수 결과 경험 미포함
        out['quarter_index']=p['due']
        before=copy.deepcopy(out)
        with patch.object(e,'roll',side_effect=self.high):done=e.complete_project(out,pid,condition_met=False)
        self.assertEqual(out,before)
        self.assertEqual(done['projects'][pid]['status'],'completed')
        self.assertIn('relative_result',done['results'][-1])
        self.assertIn('수행 비율',fixture.r.result_block(done['results'][-1],done))

    def test_old_publication_retains_d10(self):
        s,event=self.setup_event();s['quarter_index']=16
        s=e.publish_event(s,event)
        self.assertNotIn('relative_rule',s['events'][event['id']])
        with patch.object(e,'roll',return_value=10):out=e.resolve_event(s,event['id'],1)
        self.assertNotIn('relative_result',out['results'][-1])
        self.assertEqual(out['results'][-1]['dc'],13)

    def test_forecast_output_and_queries(self):
        s,event=self.setup_event(project=True);s=e.publish_event(s,event)
        html=fixture.r.event_block(s,s['events'][event['id']])
        self.assertIn('완료 요구 수준',html)
        self.assertIn('성공 이상',html)
        self.assertNotIn('D10 +',html)
        self.assertNotIn('완료 DC',html)

    def test_roleplay_adjustment_ratio_and_open_review_blocks_draw(self):
        s,event=self.setup_event();s=e.publish_event(s,event)
        rp=e.dependency('역할극난이도');env=fixture.e.SimpleNamespace(**vars(e))
        s=rp.review(s,{'event_id':event['id'],'issues':[{'id':'a','actor':'관청','obstacle':'인계 책임 이견','major':True}]},env)
        with patch.object(e,'roll',side_effect=AssertionError('추첨 금지')):
            with self.assertRaisesRegex(ValueError,'확정'):e.resolve_event(s,event['id'],1)
        s=rp.review(s,{'event_id':event['id'],'findings':[{'id':'a','status':'resolved','evidence':'책임 분담 합의','capacity_field_ids':[]}],'delta':-1,'reason':'실제 인수 책임 합의'},env,final=True)
        saved=s['roleplay_dc_reviews'][event['id']]
        self.assertAlmostEqual(saved['final_requirement'],s['events'][event['id']]['choices'][0]['requirement_value']*2**(-1/12))
        with patch.object(e,'roll',side_effect=self.high):out=e.resolve_event(s,event['id'],1)
        self.assertEqual(out['results'][-1]['relative_result']['roleplay_review']['delta'],-1)


    def test_agreed_project_start_and_complete_use_new_version(self):
        module=e.dependency('tests/test_project_start')
        setup=module.ProjectStartTests();setup.setUp()
        engine=setup.m;preserve_v1(self, engine);state=setup.s;state['quarter_index']=17
        event=setup.event;choice=event['choices'][0]
        choice['requirement']=self.req()
        choice['project_spec'].update(completion_level='보통',completion_reason='여러 요소의 통합 운영')
        state=engine.publish_event(state,event)
        with patch.object(engine,'roll',side_effect=self.high):state=engine.resolve_event(state,event['id'],1)
        project=next(iter(state['projects'].values()))
        self.assertIn('relative_rule',project)
        self.assertIn('relative_result',state['results'][-1])
        self.assertIn('수행 비율',fixture.r.result_block(state['results'][-1],state))
        state['quarter_index']=project['due']
        with patch.object(engine,'roll',side_effect=self.high):state=engine.complete_project(state,project['id'])
        self.assertEqual(state['projects'][project['id']]['status'],'completed')

    def test_construction_failure_keeps_original_delayed_completion(self):
        s,event=self.setup_event(project=True)
        event['choices'][0]['project_spec']['project_type']='construction'
        s=e.publish_event(s,event)
        with patch.object(e,'roll',side_effect=self.high):s=e.resolve_event(s,event['id'],1)
        pid=event['id']+':project';s['quarter_index']=s['projects'][pid]['due']
        with patch.object(e,'roll',return_value=1):done=e.complete_project(s,pid)
        self.assertEqual(done['projects'][pid]['status'],'delayed')
        self.assertEqual(done['projects'][pid]['auto_complete_quarter'],s['quarter_index']+3)
        self.assertFalse(any(x.get('annual_pp') for x in done['results'][-1]['changes']))

    def test_rule_snapshot_change_is_blocked_even_with_new_disclosure_hash(self):
        s,event=self.setup_event();s=e.publish_event(s,event)
        ev=s['events'][event['id']];ev['relative_rule']['expert_divisor']=1
        ev['disclosure_hash']=e.digest({k:v for k,v in ev.items() if k not in ('status','disclosure_hash')})
        with patch.object(e,'roll',side_effect=AssertionError('추첨 전 차단')):
            with self.assertRaisesRegex(ValueError,'버전 변경'):e.resolve_event(s,event['id'],1)


if __name__=='__main__':unittest.main()
