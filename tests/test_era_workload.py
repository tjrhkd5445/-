"""시대 기준, 현재 성장의 이점, 기간·보상 분리와 과거 스냅샷 보존."""
import copy
import math
import unittest
from legacy_relative_fixture import preserve_v1
from decimal import Decimal
from unittest.mock import patch

import test_standard_runtime as fixture
import test_relative_judgment as relative_tests

e = fixture.e
rel = e.dependency('상대판정')
w = e.dependency('시대작업량')


class EraWorkloadTests(unittest.TestCase):
    def setUp(self):
        preserve_v1(self, e)

    def event(self, project=False):
        return relative_tests.RelativeJudgmentTests().setup_event(project=project)

    def test_first_quarter_reference_is_joseon_initial_basis(self):
        s,_=self.event();s['quarter_index']=0
        node=next(n for n in w.DOMESTIC['nodes'] if n['name']=='전라도')
        ref=w.reference(s,{'country':'조선','fields':['상업','농림수산']},node['id'])
        self.assertAlmostEqual(float(ref['base']),math.sqrt(35*60))
        self.assertEqual(Decimal(ref['fields']['상업']['value']),35)

    def test_century_reference_uses_median_not_player_current_score(self):
        s,_=self.event();s['quarter_index']=400
        basis={'country':'조선','fields':['산업','기술']}
        node=next(n for n in w.DOMESTIC['nodes'] if n['name']=='전라도')
        ref=w.reference(s,basis,node['id'])
        expected=math.sqrt(25*float(w.RULE['median_growth_multipliers']['산업'])*15*float(w.RULE['median_growth_multipliers']['기술']))
        self.assertAlmostEqual(float(ref['base']),expected)
        s['countries']['조선']['nodes'][node['id']]['scores']['산업']='99999'
        self.assertEqual(w.reference(s,basis,node['id']),ref)

    def test_royal_keeps_own_anchor_with_administration_trend(self):
        s,_=self.event();s['quarter_index']=400
        ref=w.reference(s,{'country':'조선','fields':['왕권','행정']},None)
        royal=ref['fields']['왕권']
        self.assertEqual(royal['trend_field'],'행정')
        self.assertEqual(float(royal['initial']),120)
        self.assertAlmostEqual(float(royal['value']),120*float(w.RULE['median_growth_multipliers']['행정']))

    def test_air_and_post_1936_are_explicitly_deferred(self):
        s,_=self.event()
        with self.assertRaisesRegex(ValueError,'공군'):w.reference(s,{'fields':['공군','행정']},None)
        s['quarter_index']=404
        with self.assertRaisesRegex(ValueError,'1936'):w.reference(s,{'fields':['산업','기술']},None)

    def test_standard_task_reference_and_growth_do_not_cancel(self):
        s,event=self.event();s=e.publish_event(s,event);ev=s['events'][event['id']];c=ev['choices'][0]
        self.assertAlmostEqual(c['requirement_value'],float(c['workload_reference']['base']))
        before=c['relative_forecast']['log_ratio']
        changed=copy.deepcopy(s)
        for field in c['basis']['fields']:
            changed['countries']['조선']['nodes'][ev['relative_node_id']]['scores'][field]*=2
        power=rel.power(changed,c['basis'],ev['bonuses']['1'],ev['relative_node_id'],e)
        self.assertAlmostEqual(rel.forecast(ev,c,power)['log_ratio']-before,1)

    def test_duration_scales_all_bounds_but_reward_uses_old_period(self):
        s,event=self.event(project=True)
        c=event['choices'][0];c['project_spec']['duration']={'min':4,'base':6,'max':8}
        c['workload_reference']={'version':w.RULE['version'],'base':'1'}
        w.freeze_duration(s,c,event.get('node_id') or s['schedule'][0]['node_id'],e)
        self.assertEqual(c['workload_duration']['converted'],{'min':1,'base':1,'max':1})
        self.assertEqual(e.project_terms(c,'초성공')[1],1)
        self.assertEqual(e.project_reward_duration(c,'성공'),6)
        self.assertEqual(e.project_reward_duration(c,'초성공'),4)

    def duration_at_ratio(self, ratio, rounding):
        s,event=self.event(project=True)
        c=event['choices'][0]
        node_id=s['schedule'][0]['node_id']
        for field in c['basis']['fields']:
            s['countries']['조선']['nodes'][node_id]['scores'][field]=100
        c['project_spec']['duration']={'min':3,'base':4,'max':6}
        c['workload_reference']={'version':w.RULE['version'],'base':str(Decimal(100)*Decimal(ratio))}
        if rounding is not None:c['workload_reference']['duration_rounding']=rounding
        w.freeze_duration(s,c,node_id,e)
        return c['workload_duration']['converted']

    def test_small_increase_does_not_add_a_quarter(self):
        self.assertEqual(self.duration_at_ratio('1.0071','half_up'),{'min':3,'base':4,'max':6})

    def test_half_quarter_rounds_up(self):
        self.assertEqual(self.duration_at_ratio('1.125','half_up')['base'],5)
        self.assertEqual(self.duration_at_ratio('1.1249','half_up')['base'],4)

    def test_shorter_periods_round_and_keep_minimum(self):
        self.assertEqual(self.duration_at_ratio('0.625','half_up'),{'min':2,'base':3,'max':4})
        self.assertEqual(self.duration_at_ratio('0.01','half_up'),{'min':1,'base':1,'max':1})

    def test_old_published_reference_keeps_ceiling(self):
        expected={'min':4,'base':5,'max':7}
        self.assertEqual(self.duration_at_ratio('1.0071',None),expected)
        self.assertEqual(self.duration_at_ratio('1.0071','ceiling'),expected)

    def test_reference_freezes_rounding_mode(self):
        s,event=self.event(project=True)
        ref=w.reference(s,event['choices'][0]['basis'],s['schedule'][0]['node_id'])
        self.assertEqual(ref['duration_rounding'],'half_up')

    def test_duration_refreezes_at_start_and_publication_is_not_rewritten(self):
        s,event=self.event(project=True);s=e.publish_event(s,event);ev=copy.deepcopy(s['events'][event['id']])
        for field in ev['choices'][0]['basis']['fields']:
            s['countries']['조선']['nodes'][ev['relative_node_id']]['scores'][field]*=100
        e.refresh_views(s)
        with patch.object(e,'roll',side_effect=relative_tests.RelativeJudgmentTests.high):out=e.resolve_event(s,event['id'],1)
        project=out['projects'][event['id']+':project']
        self.assertEqual(project['duration'],1)
        self.assertEqual(project['due'],out['quarter_index']+1)
        self.assertEqual(project['choice']['workload_duration']['phase'],'start')
        self.assertEqual(out['events'][event['id']]['choices'],ev['choices'])
        self.assertEqual(out['events'][event['id']]['status'],'resolved')

    def test_legacy_relative_publication_still_resolves_without_new_period(self):
        s,event=self.event(project=True);s=e.publish_event(s,event);ev=s['events'][event['id']]
        ev.pop('workload_rule')
        for c in ev['choices']:
            c.pop('workload_reference',None);c.pop('workload_duration',None)
            c['requirement_value']=rel.requirement(c['requirement'])
            c['relative_forecast']=rel.forecast(ev,c)
        ev['disclosure_hash']=e.digest({k:v for k,v in ev.items() if k not in ('status','disclosure_hash')})
        with patch.object(e,'roll',side_effect=relative_tests.RelativeJudgmentTests.high):out=e.resolve_event(s,event['id'],1)
        p=out['projects'][event['id']+':project']
        self.assertNotIn('workload_duration',p['choice'])
        self.assertEqual(p['duration'],e.legacy_project_terms(ev['choices'][0],p['start_grade'])[1])

    def test_delayed_agreed_start_does_not_recalculate_duration(self):
        s,event=self.event(project=True)
        event.update(type='project_start',agreed_project=True,start_dc=7)
        event['choices']=event['choices'][:1]
        event['choices'][0]['execution_by_grade']={g:'choice' for g in e.GRADES}
        s=e.publish_event(s,event)
        with patch.object(e,'roll',return_value=1):out=e.resolve_event(s,event['id'],1)
        p=out['projects'][event['id']+':project']
        self.assertEqual(p['status'],'awaiting_start')
        fixed=p['duration'];out['quarter_index']=p['auto_start_quarter']
        for field in p['choice']['basis']['fields']:
            out['countries']['조선']['nodes'][out['events'][event['id']]['relative_node_id']]['scores'][field]=99999
        e.dependency('장기착수').start_waiting(out,e.SimpleNamespace(**vars(e)))
        self.assertEqual(p['duration'],fixed)
        self.assertEqual(p['due'],out['quarter_index']+fixed)


if __name__=='__main__':unittest.main()
