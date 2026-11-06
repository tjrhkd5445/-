import copy
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from test_standard_runtime import e,event_payload,open_planned

api=SimpleNamespace(**vars(e))
policy=e.dependency('현금운영')

class CashSpendingPolicyTests(unittest.TestCase):
    def enable(self,s):
        s['cash_spending_policy']={'version':1,'player_text':'부족하면 자동 음수, 음수 턴에는 유료안 금지','negative_quarters':[]}
        return s
    def published(self,project=False):
        s=self.enable(open_planned(e.fresh_state('cash-policy')))
        raw=event_payload(s,s['schedule'][0],project=project,cost=4)
        s=e.publish_event(s,raw);s['cash']=e.num(1)
        return s,raw
    def test_insufficient_immediate_and_project_execute_without_per_event_approval(self):
        for project in (False,True):
            with self.subTest(project=project):
                s,v=self.published(project)
                with patch.object(e,'grade',return_value='성공'):out=e.resolve_event(s,v['id'],1)
                self.assertEqual(out['cash'],e.num(-3))
                self.assertEqual(out['authorized_cash_floor'],out['cash'])
                self.assertEqual(out['cash_spending_policy']['negative_quarters'],[])
                self.assertTrue(out['automatic_cash_overdrafts']);e.valid_state(out)
    def test_midturn_negative_preserves_published_paid_choices(self):
        s,v=self.published();s.update(cash=e.num(-2),authorized_cash_floor=e.num(-2),automatic_cash_overdrafts=[{'test':True}])
        before=copy.deepcopy(s['events'][v['id']])
        with patch.object(e,'grade',return_value='성공'):out=e.resolve_event(s,v['id'],1)
        self.assertEqual(out['cash'],e.num(-6))
        self.assertEqual(out['events'][v['id']]['choices'],before['choices'])
        self.assertFalse(policy.blocked(out,api))
        out['quarter_index']+=1;policy.begin_turn(out,api)
        self.assertTrue(policy.blocked(out,api))

    def test_nonexecuted_project_failure_does_not_create_debt(self):
        s,v=self.published(True)
        ev=s['events'][v['id']];ev['choices'][0]['execution_by_grade'].update({g:'none' for g in e.GRADES[:3]})
        ev['disclosure_hash']=e.digest({k:x for k,x in ev.items() if k not in ('status','disclosure_hash')})
        with patch.object(e,'grade',return_value='실패'):out=e.resolve_event(s,v['id'],1)
        self.assertEqual(out['cash'],1);self.assertFalse(out.get('automatic_cash_overdrafts'))
    def test_previously_published_paid_choice_and_extra_budget_block_before_draw(self):
        for budget in (0,1):
            s,v=self.published();s.update(cash=e.num(-1),authorized_cash_floor=e.num(-1),automatic_cash_overdrafts=[{'test':True}]);policy.begin_turn(s,api);before=copy.deepcopy(s)
            with self.assertRaisesRegex(ValueError,'음수인 턴'):e.resolve_event(s,v['id'],1,extra_budget=budget)
            self.assertEqual(s,before)
    def test_recovery_in_same_turn_keeps_restriction_next_turn_can_reopen(self):
        s=self.enable({'cash':'-1','quarter_index':5,'phase':'open'});policy.begin_turn(s,api);s['cash']=4
        self.assertTrue(policy.blocked(s,api));s['quarter_index']=6;self.assertFalse(policy.blocked(s,api))
    def test_every_slot_kind_and_number_rejects_direct_and_deferred_spending(self):
        s=self.enable({'cash':'-1','quarter_index':0,'phase':'open'});policy.begin_turn(s,api)
        for kind in ('regional','central','special'):
            for n in (1,2,3):
                for c in ({'cash_cost':1},{'cash_cost':0,'project_spec':{'cash':{'min':0,'base':0,'max':1}}},{'cash_cost':0,'effects_by_grade':{'실패':[{'kind':'cash','delta':-1}]}},{'cash_cost':0,'project_spec':{'completion_effects_by_grade':{'성공':[{'kind':'cash','delta':-1}]}}}):
                    c=dict(c,number=n,mode='immediate')
                    with self.assertRaisesRegex(ValueError,'무료 조치'):e.dependency('사건생성절차').validate_deficit_choice(s,c,{'kind':kind},api)
    def test_zero_priced_construction_is_not_a_free_workaround(self):
        s=self.enable({'cash':'-1','quarter_index':0,'phase':'open'});policy.begin_turn(s,api)
        with self.assertRaisesRegex(ValueError,'시설 구축'):policy.validate(s,{'cash_cost':0,'project_spec':{'project_type':'construction'}},api)
    def test_free_action_and_cash_recovery_remain_possible(self):
        s=self.enable({'cash':'-1','quarter_index':0,'phase':'open'});policy.begin_turn(s,api)
        self.assertFalse(policy.preflight(s,[{'cash_cost':0,'effects_by_grade':{'성공':[{'kind':'cash','delta':1}]}}],api))
    def test_paid_losing_baseline_cannot_hide_behind_free_choice(self):
        s=self.enable({'cash':'-1','quarter_index':0,'phase':'open'});policy.begin_turn(s,api)
        with self.assertRaises(ValueError):policy.preflight(s,[{'cash_cost':0},{'cash_cost':1}],api)
    def test_zero_cash_can_cross_below_zero(self):
        s=self.enable({'cash':'0','quarter_index':0});self.assertTrue(policy.preflight(s,[{'cash_cost':1}],api))
    def test_cost_profile_cannot_hide_paid_choice_in_design(self):
        s=self.enable({'cash':'-1','quarter_index':0,'phase':'open'});policy.begin_turn(s,api)
        c={'mode':'immediate','cash_cost':0,'cost_profile':'표준유료'};before=copy.deepcopy(c)
        with self.assertRaisesRegex(ValueError,'무료 조치'):policy.validate(s,c,api)
        self.assertEqual(c,before)

    def test_agreed_start_can_reserve_and_honor_preapproved_delayed_debt(self):
        for grade in ('성공','실패'):
            with self.subTest(grade=grade):
                s=self.enable(e.begin_quarter(e.fresh_state('agreed-debt')))
                slot={'id':'agreed-debt','node_id':next(iter(s['countries']['조선']['nodes'])),'field_ids':[22,17,21]};s['schedule']=[slot]
                raw=event_payload(s,slot,project=True,cost=2)
                raw.update(type='project_start',agreed_project=True,difficulty='보통',start_dc=11);raw.pop('opponent');raw['choices']=raw['choices'][:1]
                s=e.publish_event(s,raw);s['cash']=e.num(1)
                with patch.object(e,'grade',return_value=grade):out=e.resolve_event(s,raw['id'],1)
                p=next(iter(out['projects'].values()))
                if grade=='성공':self.assertEqual(out['cash'],e.num(-1))
                else:
                    self.assertEqual(out['cash'],1);self.assertEqual(p['status'],'awaiting_start');e.valid_state(out)
                    out['quarter_index']=p['auto_start_quarter'];e.dependency('장기착수').start_waiting(out,api)
                    self.assertEqual(out['cash'],e.num(-1));self.assertEqual(p['status'],'active')
                e.refresh_views(out);e.valid_state(out)

    def test_real_begin_marks_negative_turn_and_publish_rejects_paid(self):
        s=self.enable(e.fresh_state('negative-start'));s.update(cash=e.num(-1),authorized_cash_floor=e.num(-1),automatic_cash_overdrafts=[{'test':True}])
        s=e.begin_quarter(s);self.assertTrue(policy.blocked(s,api))
        slot={'id':'negative-start','kind':'special','node_id':next(iter(s['countries']['조선']['nodes'])),'field_ids':[1,2,3]};s['schedule']=[slot]
        raw=event_payload(s,slot,cost=1);before=copy.deepcopy(s)
        with self.assertRaisesRegex(ValueError,'무료 조치'):e.publish_event(s,raw)
        self.assertEqual(s,before)

    def test_real_numbered_losing_baseline_is_checked_before_drawing(self):
        s=self.enable(open_planned(e.fresh_state('paid-baseline')))
        raw=event_payload(s,s['schedule'][0],cost=0);raw.update(type='policy_competition');raw.pop('opponent')
        raw['choices'][0].update(cash_cost=1,reward_kind='유료즉시')
        s=e.publish_event(s,raw);s.update(cash=e.num(-1),authorized_cash_floor=e.num(-1),automatic_cash_overdrafts=[{'test':True}]);policy.begin_turn(s,api)
        before=copy.deepcopy(s)
        with self.assertRaisesRegex(ValueError,'무료 조치'):e.resolve_event(s,raw['id'],2)
        self.assertEqual(s,before)

    def test_rule_does_not_change_legacy_inactive_execution(self):
        s,v=self.published();s.pop('cash_spending_policy')
        with self.assertRaises(ValueError):e.resolve_event(s,v['id'],1)

if __name__=='__main__':unittest.main()
