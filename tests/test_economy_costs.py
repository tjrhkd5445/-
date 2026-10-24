"""경제단계 전환·공개조건 고정·실제 비용/성과 반영 검증."""
import copy
import unittest
from decimal import Decimal as D
from test_standard_runtime import e, event_payload, open_planned


class EconomyCostTests(unittest.TestCase):
    def test_threshold_and_no_downgrade(self):
        self.assertEqual([e.economy_stage(x) for x in [5,14.99,15,25,45,-10]], [0,0,1,2,4,0])
        s=e.fresh_state('threshold');s['quarter_index']=1
        e.update_economy(s,25)
        self.assertEqual(s['economy']['stage'],0)
        s['quarter_index']=2;s=e.begin_quarter(s)
        self.assertEqual(s['economy']['stage'],2)
        e.update_economy(s,0)
        self.assertEqual(s['economy']['pending_stage'],2)

    def test_published_cost_reward_and_budget_fixed(self):
        s=open_planned(e.fresh_state('fixed-price'))
        s['cash']=100
        s['economy']={'stage':1,'pending_stage':1,'effective_quarter':0}
        payload=event_payload(s,s['schedule'][0],cost=1)
        s=e.publish_event(s,payload);c=s['events'][payload['id']]['choices'][0]
        self.assertEqual(c['cash_cost'],D('1.25'))
        self.assertEqual(payload['choices'][0]['cash_cost'],1)
        s['economy']['stage']=4
        out=e.resolve_event(s,payload['id'],1,extra_budget=1)
        self.assertEqual(out['cash'],D('97.50'))
        record=out['results'][-1];self.assertEqual(record['extra_budget_cost'],D('1.25'))
        for effect in out['effects']:
            expected=e.num(e.GROWTH.RULE['fields'][effect['field']][record['grade']])
            if record['grade'] in e.SUCCESS:expected*=D('1.25')
            self.assertEqual(e.num(effect['annual_pp']),expected)

    def test_project_profile_discount_and_completion_reward(self):
        s=open_planned(e.fresh_state('project-pricing'))
        s['economy']={'stage':1,'pending_stage':1,'effective_quarter':0}
        payload=event_payload(s,s['schedule'][0],project=True,cost=3)
        c=payload['choices'][0];c['cost_profile']='소규모'
        c['project_spec']['completion_difficulty']='보통'
        s=e.publish_event(s,payload);c=s['events'][payload['id']]['choices'][0]
        self.assertEqual(c['project_spec']['completion_dc'],11)
        self.assertEqual(e.project_terms(c,'성공'),(D('3.75'),3))
        self.assertEqual(e.project_terms(c,'초성공'),(D('2.50'),2))
        before=copy.deepcopy(c)
        for grade in ['대성공','대실패']:
            changes=[];e.apply_growth(copy.deepcopy(s),c,grade,'completion-'+grade,changes,[])
            value=e.num(e.GROWTH.RULE['fields']['교육'][grade])
            if grade=='대성공':
                die=changes[0]['reward_die'];value*=e.GROWTH.reward_multiplier(grade,'장기1~3',die)*D('1.25')
            self.assertEqual(e.num(changes[0]['annual_pp']),value)
        self.assertEqual(c,before)

    def test_immediate_profile(self):
        s=open_planned(e.fresh_state('profile'))
        payload=event_payload(s,s['schedule'][0],cost=1)
        payload['choices'][0]['cost_profile']='성과집중형'
        s=e.publish_event(s,payload);c=s['events'][payload['id']]['choices'][0]
        self.assertEqual(c['cash_cost'],3)
        self.assertEqual(c['extra_burden'],'1.5')

if __name__=='__main__':unittest.main()
