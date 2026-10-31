"""규정 정합성 수정: 실제 실행 경로의 왕권·적자·비용 경계를 검증한다."""
import copy
from decimal import Decimal
import unittest
from unittest.mock import patch
import isolated_game_fixtures as isolated
from test_standard_runtime import e, event_payload


class RuntimeConsistencyTests(unittest.TestCase):
    def test_d10_royal_all_grades_actual_and_numbered_choices(self):
        for mode in ('actual',1,2,3):
            for grade in e.GRADES:
                with self.subTest(mode=mode,grade=grade):
                    state,record=isolated.published(e)
                    if mode!='actual':
                        # Publish raw independent policy input rather than converting a stored result.
                        state=e.begin_quarter(e.fresh_state('royal-policy'))
                        slot={'id':'royal-slot','node_id':next(iter(state['countries']['조선']['nodes'])),'field_ids':[1,2,3]}
                        state['schedule']=[slot]
                        raw=event_payload(state,slot);raw.update(type='policy_competition');raw.pop('opponent')
                        state=e.publish_event(state,raw);record=state['events'][raw['id']]
                    choice=1 if mode=='actual' else mode
                    with patch.object(e,'grade',return_value=grade):out=e.resolve_event(state,record['id'],choice)
                    amount={'성공':1,'대성공':2,'초성공':3,'실패':1,'대실패':2,'초실패':3}[grade]
                    delta=amount if grade in e.SUCCESS else -amount if mode in ('actual',2,3) else 0
                    self.assertEqual(out['countries']['조선']['central']['왕권'],Decimal(120)*(1+Decimal(delta)/100))
                    before=copy.deepcopy(out)
                    with self.assertRaises(ValueError):e.resolve_event(out,record['id'],choice)
                    self.assertEqual(out,before)

    def test_d20_start_royal_and_completion_excludes_second_payment(self):
        for grade in e.GRADES:
            with self.subTest(grade=grade):
                state=e.begin_quarter(e.fresh_state('royal-start'))
                slot={'id':'royal-start','node_id':next(iter(state['countries']['조선']['nodes'])),'field_ids':[22,17,21]}
                state['schedule']=[slot]
                raw=event_payload(state,slot,project=True,cost=2)
                raw.update(type='project_start',agreed_project=True,difficulty='보통',start_dc=11)
                raw.pop('opponent');raw['choices']=raw['choices'][:1]
                state=e.publish_event(state,raw)
                with patch.object(e,'grade',return_value=grade):out=e.resolve_event(state,raw['id'],1)
                expected=Decimal(120)*(1+Decimal({'성공':1,'대성공':2,'초성공':3}.get(grade,0))/100)
                self.assertEqual(out['countries']['조선']['central']['왕권'],expected)
                if grade in e.SUCCESS:
                    project=next(iter(out['projects'].values()));out['quarter_index']=project['due']
                    with patch.object(e,'grade',return_value='성공'):
                        completed=e.complete_project(out,project['id'],condition_met=True,reason='검증용 인수')
                    self.assertEqual(completed['countries']['조선']['central']['왕권'],expected)
                else:
                    project=next(iter(out['projects'].values()));out['quarter_index']=project['auto_start_quarter'];out['phase']='ready'
                    started=e.begin_quarter(out)
                    self.assertEqual(started['countries']['조선']['central']['왕권'],120)

    def test_royal_has_zero_floor_and_no_automatic_start_reward(self):
        state=e.fresh_state('royal-floor');state['countries']['조선']['central']['왕권']=0
        e.apply_royal_outcome(state,'실패',[],opposed=True)
        self.assertEqual(state['countries']['조선']['central']['왕권'],0)

    def test_royal_percentage_compounds_and_keeps_fractional_points(self):
        state=e.fresh_state('royal-percent');scores=state['countries']['조선']['central']
        scores['왕권']=Decimal('150.25')
        e.apply_royal_outcome(state,'대성공',[])
        self.assertEqual(scores['왕권'],Decimal('153.255'))
        e.apply_royal_outcome(state,'초실패',[],opposed=True)
        self.assertEqual(scores['왕권'],Decimal('148.65735'))

    def test_royal_percentage_uses_prejudgment_basis(self):
        state=e.fresh_state('royal-basis');scores=state['countries']['조선']['central']
        scores['왕권']=Decimal('200')
        e.apply_royal_outcome(state,'성공',[],basis=Decimal('100'))
        self.assertEqual(scores['왕권'],Decimal('201'))

    def test_independent_project_overdraft_authorization_and_cap(self):
        state=e.begin_quarter(e.fresh_state('original-project-debt'));state['cash']=0
        slot={'id':'debt','node_id':next(iter(state['countries']['조선']['nodes'])),'field_ids':[22,17,21]};state['schedule']=[slot]
        raw=event_payload(state,slot,project=True,cost=1);raw['choices'][0]['execution_by_grade']={g:'choice' if g in e.SUCCESS else 'none' for g in e.GRADES}
        state=e.publish_event(state,raw)
        with self.assertRaises(ValueError):e.resolve_event(state,raw['id'],1)
        state=e.authorize_project_overdraft(state,{'event_id':raw['id'],'choice':1,'cost_limit':1,'player_text':'사업비1 적자 허용'})
        with patch.object(e,'grade',return_value='성공'):out=e.resolve_event(state,raw['id'],1)
        self.assertEqual(out['cash'],-1);self.assertEqual(out['authorized_cash_floor'],-1);e.valid_state(out)
        with self.assertRaises(ValueError):e.resolve_event(state,raw['id'],1,extra_budget=1)
        with patch.object(e,'grade',return_value='실패'):failed=e.resolve_event(state,raw['id'],1)
        self.assertEqual(failed['cash'],0);self.assertFalse(failed['projects'])

    def test_cash_recovery_in_debt_does_not_authorize_more_spending(self):
        state=e.fresh_state('recovery');state.update(cash=-2,authorized_cash_floor=-2,policy_competition_overdrafts={'old':{'player_text':'승인'}})
        def transaction(delta):return e.atomic(state,'cash-test',lambda s:e.change_direct(s,{'kind':'cash','delta':delta,'reason':'별도 회수금'},[],[]))
        self.assertEqual(transaction(1)['cash'],-1)
        self.assertEqual(transaction(3)['cash'],1)
        with self.assertRaises(ValueError):transaction(-1)
        self.assertEqual(state['cash'],-2)

    def test_published_sacrifice_costs_are_not_positive_rewards(self):
        state=e.begin_quarter(e.fresh_state('sacrifice'));slot={'id':'cost','node_id':next(iter(state['countries']['조선']['nodes'])),'field_ids':[1,2,3]};state['schedule']=[slot]
        raw=event_payload(state,slot);choice=raw['choices'][0]
        cost={'kind':'score','country':'조선','scope':'node','node_id':slot['node_id'],'score':'상업','delta':-1,'reason':'독립적인 공개 희생'}
        choice['effects_by_grade']['성공']=[cost,{'kind':'attitude','country':'청나라','delta':-1,'reason':'별도 외교 비용'}]
        choice['extra_burden']='1.25';choice['burden_reason']='두 손실과 기존 비용의 비중복 공개'
        unpublished=copy.deepcopy(state);state=e.publish_event(state,raw)
        with patch.object(e,'grade',return_value='성공'):out=e.resolve_event(state,raw['id'],1)
        self.assertEqual(out['attitudes']['청나라'],64)
        self.assertEqual(out['countries']['조선']['nodes'][slot['node_id']]['scores']['상업'],64)
        bad=copy.deepcopy(raw);bad['choices'][0]['effects_by_grade']['성공'][0]['delta']=1
        with self.assertRaises(ValueError):e.publish_event(unpublished,bad)

    def test_only_declared_prior_fingerprint_is_compatible(self):
        self.assertTrue(e.compatible_rules_hash(e.rules_hash()))
        self.assertTrue(e.compatible_rules_hash(e.POLICY['compatible_published_hashes'][0]))
        self.assertFalse(e.compatible_rules_hash('unrelated-rule-change'))
        with patch.dict(e.COST_POLICY['completion_dc'],{'보통':99}):
            self.assertFalse(e.compatible_rules_hash(e.POLICY['compatible_published_hashes'][0]))
        state,event=isolated.published(e);event=state['events'][event['id']]
        event['rules_hash']=e.POLICY['compatible_published_hashes'][0]
        event['disclosure_hash']=e.digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')})
        out=e.resolve_event(state,event['id'],1);self.assertEqual(out['events'][event['id']]['status'],'resolved')
        project_state,project=isolated.active_project(e);project['rules_hash']=e.POLICY['compatible_published_hashes'][0]
        with patch.object(e,'grade',return_value='성공'):
            completed=e.complete_project(project_state,project['id'],condition_met=True,reason='고정 조건 인수')
        self.assertEqual(completed['projects'][project['id']]['status'],'completed')
        event['choices'][0]['cash_cost']=100
        with self.assertRaisesRegex(ValueError,'변경 감지'):e.resolve_event(state,event['id'],1)

    def test_tax_preview_explicitly_distinguishes_current_and_legacy(self):
        current=e.FINANCE.preview();legacy=e.FINANCE.preview(population_calculation=False)
        self.assertEqual(current['annual_gross_tax'],Decimal('14.384525'))
        self.assertEqual(legacy['annual_gross_tax'],Decimal('13.95'))
        self.assertIn('인구',current['tax_formula']);self.assertIn('구형',legacy['tax_formula'])
