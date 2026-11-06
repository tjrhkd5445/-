"""신규 통합 판정의 실행 연결·분포·1턴 기준·후반 불변성과 구판 보존."""
import copy
import math
import unittest
from decimal import Decimal
from unittest.mock import patch

import test_standard_runtime as fixture
import test_relative_judgment as legacy


e = fixture.e
r = fixture.r
m = e.dependency('통합판정')
rel = e.dependency('상대판정')


class IntegratedJudgmentTests(unittest.TestCase):
    def setUp(self):
        patcher=patch.object(e,'dependency',e._production_dependency)
        patcher.start();self.addCleanup(patcher.stop)

    def event(self, project=False, kind='policy_competition'):
        s, event = legacy.RelativeJudgmentTests().setup_event(project=project, kind=kind)
        # Rendering now uses the slot kind; legacy fixtures predate that field.
        for slot in s['schedule']:
            slot.setdefault('kind', 'special')
        event['difficulty'] = '보통'
        for c in event['choices']:
            c['requirement'] = {'difficulty': '보통', 'reason': '관련 관서의 인계 책임과 담당자 교육을 함께 정비한다.'}
        if kind == 'actual_opposition':
            event['opponent']['requirement'] = {'difficulty': '보통', 'reason': '기존 권한의 범위에서 자료 인계를 거부한다.'}
        return s, event

    @staticmethod
    def high(s, key, sides):
        return sides if ':relative' in key else 1

    def publish(self, **kwargs):
        s, event = self.event(**kwargs)
        return e.publish_event(s, event), event['id']

    def test_new_publication_snapshots_version_anchor_and_reward(self):
        s, ident = self.publish()
        event = s['events'][ident]
        self.assertEqual(event['relative_rule']['version'], 'integrated-v2')
        for c in event['choices']:
            self.assertEqual(c['relative_power']['initial_anchor']['quarter'], 0)
            self.assertEqual(c['task_reward'], {'version': 3, 'difficulty': '보통', 'multiplier': '1'})
        html = r.event_block(s, event)
        self.assertIn('통합 난이도', html)
        self.assertIn('성공 이상', html)
        self.assertNotIn('과업 1.00 × 범위', html)
        self.assertNotIn('초실패 ', html)

    def test_new_publication_does_not_require_legacy_event_difficulty(self):
        s,event=self.event()
        event.pop('difficulty')
        out=e.publish_event(s,event)
        self.assertEqual(out['events'][event['id']]['relative_rule']['version'],'integrated-v2')
        self.assertNotIn('difficulty',out['events'][event['id']])

    def test_new_game_first_turn_also_uses_integrated_publication(self):
        s,event=self.event();s['quarter_index']=0
        out=e.publish_event(s,event)
        self.assertEqual(out['events'][event['id']]['relative_rule']['version'],'integrated-v2')

    def test_national_anchor_uses_initial_country_totals_not_present_tiers(self):
        s, ident = self.publish()
        event = s['events'][ident];c = event['choices'][0]
        a = c['relative_power']['initial_anchor']
        fresh = e.fresh_state('initial-anchor')
        expected = sum(e.tier(e.score(fresh, c['basis']['country'], f)) for f in c['basis']['fields'])
        self.assertEqual(a['national_bonus'], expected)
        s['countries']['조선']['nodes'][event['relative_node_id']]['scores'][c['basis']['fields'][0]] = 3000
        p = m.power(s, c['basis'], event['bonuses']['1'], event['relative_node_id'], e,
                    saved_anchor=a, reference=c['workload_reference'])
        self.assertEqual(p['initial_anchor'], a)
        self.assertGreater(p['advantage'], c['relative_power']['advantage'])

    def test_foreign_initial_strength_and_missing_new_country_are_explicit(self):
        state=e.fresh_state('foreign-initial')
        basis={'country':'영국','fields':['외교','행정']}
        ref=e.dependency('시대작업량').reference(state,basis,None)
        a=m.anchor(basis,None,ref,e)
        self.assertEqual(a['national_bonus'],sum(e.tier(e.score(state,'영국',f)) for f in basis['fields']))
        bonus={'parts':{'영국 외교':0,'영국 행정':0,'외교총괄 역량':0}}
        p=m.power(state,basis,bonus,None,e,reference=ref,saved_anchor=a)
        self.assertAlmostEqual(p['development_log2'],0)
        with self.assertRaisesRegex(ValueError,'초기 기준 정본'):m.initial_country('신규 국가')

    def test_publication_and_preview_never_roll_or_mutate_input(self):
        state,event=self.event();before=copy.deepcopy(state)
        with patch.object(e,'roll',side_effect=AssertionError('공개 시 추첨 금지')):
            out=e.publish_event(state,event)
            r.event_block(out,out['events'][event['id']])
        self.assertEqual(state,before)

    def test_initial_regional_advantage_can_reverse_after_relative_growth(self):
        state,ident=self.publish();ev=state['events'][ident];c=ev['choices'][0]
        original=c['relative_power'];weak=copy.deepcopy(original['initial_anchor'])
        weak['national_bonus']-=2
        p=m.power(state,c['basis'],ev['bonuses']['1'],ev['relative_node_id'],e,saved_anchor=weak,reference=c['workload_reference'])
        self.assertLess(p['advantage'],original['advantage'])
        for field in c['basis']['fields']:state['countries']['조선']['nodes'][ev['relative_node_id']]['scores'][field]*=4
        p=m.power(state,c['basis'],ev['bonuses']['1'],ev['relative_node_id'],e,saved_anchor=weak,reference=c['workload_reference'])
        self.assertGreater(p['advantage'],original['advantage'])

    def test_historical_calibration_examples_and_century_scores(self):
        # Reviewed treaty example: N1=6, E=0, S=2, development=-0.03426575091485672,
        # rather-hard initial level and roleplay delta=-2.
        development=-0.03426575091485672
        u=m.COEF['initial_national']*(-1)+development-m.COEF['support']
        z=u+m.COEF['nonopposed_intercept']-m.RULE['difficulty']['다소어려움']['nonopposed']+2*m.COEF['roleplay']
        self.assertAlmostEqual(m.sigmoid(z)*100,39.88009610699585)
        state=e.fresh_state('century');state['quarter_index']=400
        basis={'country':'조선','fields':['외교','행정']}
        ref=e.dependency('시대작업량').reference(state,basis,None)
        a=m.anchor(basis,None,ref,e)
        for score,expected in [(1000,35.19753360236935),(3000,72.60344005706258),(10000,93.77053626200033)]:
            changed=copy.deepcopy(state);changed['countries']['조선']['central']['외교']=score
            for node in changed['countries']['조선']['nodes'].values():node['scores']['행정']=Decimal(score)/len(changed['countries']['조선']['nodes'])
            e.refresh_views(changed)
            p=m.power(changed,basis,{'parts':{'조선 외교':0,'조선 행정':0,'풍양조씨파':2}},None,e,saved_anchor=a,reference=ref)
            z=p['advantage']+m.COEF['nonopposed_intercept']-m.RULE['difficulty']['다소어려움']['nonopposed']+2*m.COEF['roleplay']
            self.assertAlmostEqual(m.sigmoid(z)*100,expected)

    def test_equal_absolute_growth_cancels_and_relative_development_does_not(self):
        s, ident = self.publish()
        ev = s['events'][ident];c = ev['choices'][0];initial = c['relative_power']
        for factor in [3, 10, 30, 1000]:
            changed = copy.deepcopy(s);ref = copy.deepcopy(c['workload_reference'])
            for f in c['basis']['fields']:
                changed['countries']['조선']['nodes'][ev['relative_node_id']]['scores'][f] *= factor
                ref['fields'][f]['value'] = str(float(ref['fields'][f]['value'])*factor)
            p = m.power(changed, c['basis'], ev['bonuses']['1'], ev['relative_node_id'], e,
                        reference=ref, saved_anchor=initial['initial_anchor'])
            self.assertAlmostEqual(p['advantage'], initial['advantage'])
            p = m.power(changed, c['basis'], ev['bonuses']['1'], ev['relative_node_id'], e,
                        reference=c['workload_reference'], saved_anchor=initial['initial_anchor'])
            self.assertAlmostEqual(p['advantage']-initial['advantage'], math.log2(factor))

    def test_all_seven_levels_match_completion_baselines(self):
        for name, p in zip(m.RULE['difficulty'], [.7, .6, .5, .4, .3, .2, .1]):
            self.assertAlmostEqual(m.sigmoid(-m.RULE['difficulty'][name]['completion']), p)

    def test_distributions_match_success_and_are_finite_at_extremes(self):
        for kind in ['nonopposed', 'opposed', 'completion']:
            for z in [-1000, -20, -3, 0, .20067069546215124, 2, 20, 1000]:
                probabilities, _ = m.distribution(z, kind)
                self.assertAlmostEqual(sum(probabilities.values()), 1)
                self.assertAlmostEqual(sum(probabilities[g] for g in e.SUCCESS), m.sigmoid(z))
                preview = m.preview(z, kind, {})
                for die in [1, m.RULE['draw_sides']//2, m.RULE['draw_sides']]:
                    sample = m.sample(preview, die)
                    self.assertTrue(math.isfinite(sample['z']))
                    self.assertGreater(probabilities[sample['grade']], 0)
                    self.assertEqual(sample, m.sample(preview, die))

    def test_legacy_grade_shapes_are_exact_at_known_probabilities(self):
        # D10+10/DC17: -6..3 => 0/30/30/40/0/0.
        ps, _ = m.distribution(math.log(.4/.6), 'nonopposed')
        for a, b in zip(ps.values(), [0, .3, .3, .4, 0, 0]):self.assertAlmostEqual(a, b)
        # D10-D10, ties win: enumerate all 100 old possibilities.
        scores = [a-b for a in range(1, 11) for b in range(1, 11)]
        expected = {g: sum(e.grade(x) == g for x in scores)/100 for g in e.GRADES}
        ps, _ = m.distribution(math.log(11/9), 'opposed')
        for g in e.GRADES:self.assertAlmostEqual(ps[g], expected[g])
        # D20/DC11: -10..9.
        expected = {g: sum(e.grade(x-11, False) == g for x in range(1, 21))/20 for g in e.GRADES}
        ps, _ = m.distribution(0, 'completion')
        for g in e.GRADES:self.assertAlmostEqual(ps[g], expected[g])

    def test_old_three_multiplier_input_is_rejected_atomically(self):
        s, event = self.event();event['choices'][0]['requirement'] = legacy.RelativeJudgmentTests.req()
        before = copy.deepcopy(s)
        with self.assertRaisesRegex(ValueError, '난이도|7단계'):e.publish_event(s, event)
        self.assertEqual(s, before)
        for bad in ['중간', '보통과어려움사이', None]:
            with self.assertRaises(ValueError):m.level({'difficulty': bad, 'reason': '시험'})

    def test_single_draw_resolves_actual_and_policy_with_same_comparison(self):
        for kind in ['policy_competition', 'actual_opposition']:
            s, ident = self.publish(kind=kind);calls=[]
            def draw(state, key, sides):calls.append(key);return self.high(state, key, sides)
            with patch.object(e, 'roll', side_effect=draw):out = e.resolve_event(s, ident, 2)
            rr = out['results'][-1]['relative_result']
            self.assertEqual(sum(':relative' in key for key in calls), 1)
            self.assertEqual(rr['distribution_kind'], 'opposed')
            self.assertAlmostEqual(rr['advantage'], m.COEF['opposed_contrast']*(rr['ours']['advantage']-rr['opponent']['advantage'])+m.COEF['opposed_tie'])
            e.valid_state(out)
            self.assertIn('판정 우세도', r.result_block(out['results'][-1], out))

    def test_defeat_execution_differs_without_reroll(self):
        for kind, adopted in [('policy_competition', 1), ('actual_opposition', 2)]:
            s, ident = self.publish(kind=kind)
            with patch.object(e, 'roll', return_value=1):out = e.resolve_event(s, ident, 2)
            self.assertEqual(out['results'][-1]['adopted'], adopted)
            self.assertNotIn(out['results'][-1]['grade'], e.SUCCESS)

    def test_opponent_snapshot_survives_player_national_and_capacity_changes(self):
        s, ident = self.publish();event=s['events'][ident];fixed=copy.deepcopy(event['relative_baseline_power'])
        for node in s['countries']['조선']['nodes'].values():
            for field in e.LOCAL:node['scores'][field] *= 3
        with patch.object(e, 'roll', side_effect=self.high):out=e.resolve_event(s, ident, 2)
        self.assertEqual(out['results'][-1]['relative_result']['opponent'], fixed)

    def test_completion_ignores_later_national_and_royal_values(self):
        s, ident = self.publish(project=True)
        with patch.object(e, 'roll', side_effect=self.high):out=e.resolve_event(s, ident, 1)
        p=out['projects'][ident+':project'];out['quarter_index']=p['due']
        with patch.object(e, 'roll', side_effect=self.high):a=e.complete_project(out, p['id'])
        changed=copy.deepcopy(out)
        for node in changed['countries']['조선']['nodes'].values():
            for field in e.LOCAL:node['scores'][field]=10000
        changed['countries']['조선']['central']['왕권']=10000
        with patch.object(e, 'roll', side_effect=self.high):b=e.complete_project(changed, p['id'])
        self.assertEqual(a['results'][-1]['relative_result'], b['results'][-1]['relative_result'])
        self.assertIn('완료 난이도', r.event_block(s, s['events'][ident]))

    def test_completion_failure_delays_then_automatically_completes(self):
        s, ident = self.publish(project=True)
        with patch.object(e, 'roll', side_effect=self.high):s=e.resolve_event(s, ident, 1)
        pid=ident+':project';s['quarter_index']=s['projects'][pid]['due']
        with patch.object(e, 'roll', return_value=1):out=e.complete_project(s, pid)
        p=out['projects'][pid];grade=out['results'][-1]['grade']
        self.assertEqual(p['status'], 'delayed')
        self.assertEqual(p['auto_complete_quarter'], s['quarter_index']+e.COMPLETION_DELAYS[grade])
        out['quarter_index']=p['auto_complete_quarter']
        with patch.object(e, 'roll', side_effect=AssertionError('자동 완료 재추첨 금지')):e.finish_delayed_projects(out)
        self.assertEqual(out['projects'][pid]['status'], 'completed')

    def test_difficulty_does_not_scale_growth_for_any_grade(self):
        s, event = self.event()
        event['choices'][0]['requirement']['difficulty']='매우어려움'
        s=e.publish_event(s, event);c=s['events'][event['id']]['choices'][0]
        self.assertEqual(e.dependency('과업보상').multiplier(c), Decimal('1'))
        old=copy.deepcopy(c);old.pop('task_reward')
        for grade in e.GRADES:
            a,b=copy.deepcopy(s),copy.deepcopy(s);start=len(s['effects'])
            with patch.object(e, 'roll', return_value=1):
                e.apply_growth(a,c,grade,'new',[],[]);e.apply_growth(b,old,grade,'old',[],[])
            va=sum(float(x['annual_pp']) for x in a['effects'][start:]);vb=sum(float(x['annual_pp']) for x in b['effects'][start:])
            self.assertAlmostEqual(va,vb)

    def test_legacy_difficulty_reward_preserved_until_explicit_migration(self):
        rewards=e.dependency('과업보상')
        legacy_choice={'task_reward':{'version':2,'difficulty':'매우어려움','multiplier':'1.50'}}
        self.assertEqual(rewards.multiplier(legacy_choice),Decimal('1.50'))
        s,ident=self.publish(project=True)
        choice=s['events'][ident]['choices'][0]
        choice['task_reward']={'version':2,'difficulty':'매우어려움','multiplier':'1.50'}
        historical=copy.deepcopy(s['events'][ident]);historical.update(id='past',status='resolved')
        s['events']['past']=historical
        before=copy.deepcopy(s)
        out=rewards.remove_difficulty_rewards(s,{'player_text':'난이도 성장배율 제거'},e.SimpleNamespace(**vars(e)))
        self.assertEqual(rewards.multiplier(out['events'][ident]['choices'][0]),1)
        self.assertEqual(out['events']['past'],before['events']['past'])
        for key in ('effects','draws','cash'):self.assertEqual(out[key],before[key])
        self.assertTrue(out['reward_policy_migrations'][-1]['past_effects_unchanged'])
        bad={'task_reward':{'version':3,'difficulty':'보통','multiplier':'1.5'}}
        with self.assertRaises(ValueError):rewards.multiplier(bad)

    def test_rule_snapshot_change_blocks_before_draw(self):
        s, ident=self.publish();ev=s['events'][ident]
        ev['relative_rule']['coefficients']['expert']=100
        ev['disclosure_hash']=e.digest({k:v for k,v in ev.items() if k not in ('status','disclosure_hash')})
        with patch.object(e, 'roll', side_effect=AssertionError('추첨 전 차단')):
            with self.assertRaisesRegex(ValueError, '공개 규칙 변경'):e.resolve_event(s,ident,1)

    def test_roleplay_adjusts_advantage_and_matches_display(self):
        s, ident=self.publish();rp=e.dependency('역할극난이도');env=e.SimpleNamespace(**vars(e))
        s=rp.review(s,{'event_id':ident,'issues':[{'id':'a','actor':'관청','obstacle':'인계 책임 이견','major':True}]},env)
        s=rp.review(s,{'event_id':ident,'findings':[{'id':'a','status':'resolved','evidence':'책임 분담 합의','capacity_field_ids':[]}],'delta':-1,'reason':'독립적인 인수 책임 합의'},env,final=True)
        before=s['events'][ident]['choices'][0]['relative_forecast']['advantage']
        with patch.object(e,'roll',side_effect=self.high):out=e.resolve_event(s,ident,1)
        rr=out['results'][-1]['relative_result']
        self.assertAlmostEqual(rr['advantage']-before,.5077)
        self.assertIn('역할극 요구 수준',r.event_block(s,s['events'][ident]))

    def test_agreed_start_uses_only_expertise_and_optional_royal(self):
        s,event=self.event(project=True)
        event.update(type='project_start',agreed_project=True,start_dc=11)
        event['choices']=event['choices'][:1]
        event['choices'][0]['execution_by_grade']={g:'choice' for g in e.GRADES}
        s=e.publish_event(s,event)
        with patch.object(e,'roll',side_effect=self.high):out=e.resolve_event(s,event['id'],1,royal=True)
        rr=out['results'][-1]['relative_result'];p=out['projects'][event['id']+':project']
        self.assertEqual(rr['ours']['national_scores'],{})
        self.assertEqual(rr['ours']['political'],0)
        self.assertAlmostEqual(rr['advantage'],.2*(rr['ours']['expert']+rr['ours']['royal']))
        self.assertNotIn('왕권보정',p['completion_bonus']['parts'])


if __name__=='__main__':unittest.main()
