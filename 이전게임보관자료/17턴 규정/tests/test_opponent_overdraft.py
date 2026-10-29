import unittest
from unittest.mock import patch
from test_standard_runtime import e,event_payload,open_planned
class OpponentOverdraft(unittest.TestCase):
 def prepared(self):
  s=open_planned(e.fresh_state('overdraft'));v=event_payload(s,s['schedule'][0],project=True,cost=4)
  v['type']='policy_competition'
  for c in v['choices']:c['execution_by_grade']={g:'winner' if g in e.GRADES[:3] else 'choice' for g in e.GRADES}
  s=e.publish_event(s,v);s['cash']=e.num(0)
  # 구형 최대상대 정책경쟁 공개본의 명시 적자 승인 회귀검증.
  event=s['events'][v['id']];event.pop('numbered_policy');event.pop('baseline_bonus')
  for c in event['choices']:c['execution_by_grade']={g:'winner' if g in e.GRADES[:3] else 'choice' for g in e.GRADES}
  event['disclosure_hash']=e.digest({k:x for k,x in event.items() if k not in ('status','disclosure_hash')})
  return s,v
 def test_unapproved_blocks_without_drawing(self):
  s,v=self.prepared();before=dict(s['draws'])
  with self.assertRaises(ValueError):e.resolve_event(s,v['id'],2)
  self.assertEqual(s['draws'],before)
 def test_approved_free_choice_can_fund_losing_opponent_project_below_zero(self):
  s,v=self.prepared();s['policy_competition_overdrafts']={v['id']:{'choice':2,'player_text':'상대안 비용은 현금 음수 허용'}}
  def die(state,key,sides):return 10 if key.endswith(':choice:1') else 1
  with patch.object(e,'roll',side_effect=die),patch.object(e,'grade',return_value='대실패'):
   result=e.resolve_event(s,v['id'],2)
  self.assertLess(e.num(result['cash']),0);self.assertEqual(result['results'][-1]['adopted'],1)
  self.assertEqual(result['authorized_cash_floor'],result['cash']);self.assertEqual(result['projects'][v['id']+':project']['paid'],4)
  e.valid_state(result)
 def test_approval_does_not_fund_original_paid_choice(self):
  s,v=self.prepared();s['policy_competition_overdrafts']={v['id']:{'choice':1,'player_text':'상대안 비용 음수 허용'}}
  with self.assertRaises(ValueError):e.resolve_event(s,v['id'],1)

 def test_free_action_remains_available_with_prior_authorized_deficit(self):
  s,v=self.prepared();s['cash']=e.num(-1);s['authorized_cash_floor']=e.num(-1)
  s['policy_competition_overdrafts']={v['id']:{'choice':2,'player_text':'상대안 비용 음수 허용'}}
  with patch.object(e,'grade',return_value='성공'):
   result=e.resolve_event(s,v['id'],2)
  self.assertEqual(result['cash'],e.num(-1));self.assertEqual(result['results'][-1]['adopted'],2)

 def test_original_immediate_cost_requires_explicit_capped_authorization(self):
  s,v=self.prepared();event=s['events'][v['id']];event['choices'][1]['cash_cost']=e.num(1)
  event['disclosure_hash']=e.digest({k:x for k,x in event.items() if k not in ('status','disclosure_hash')})
  s['policy_competition_overdrafts']={v['id']:{'choice':2,'player_text':'선택2 비용1 적자 허용','allow_original_cost':True,'original_cost_limit':1}}
  with patch.object(e,'grade',return_value='성공'):
   result=e.resolve_event(s,v['id'],2)
  self.assertEqual(result['cash'],e.num(-1));self.assertEqual(result['results'][-1]['adopted'],2)
  s['policy_competition_overdrafts'][v['id']]['original_cost_limit']=0
  with self.assertRaises(ValueError):e.resolve_event(s,v['id'],2)
