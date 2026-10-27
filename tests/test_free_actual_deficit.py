"""기공개 실제대항: 기존 승인 적자가 무료 업무를 차단하지 않아야 한다."""
import unittest
from unittest.mock import patch
from test_standard_runtime import e,event_payload,open_planned

class FreeActualDeficit(unittest.TestCase):
 def prepared(self):
  s=open_planned(e.fresh_state('free-actual-deficit'))
  event=event_payload(s,s['schedule'][0]);event.update(quarter=s['quarter_index'],status='published',rules_hash=e.rules_hash())
  event['opponent']['faction']=s['people'][event['choices'][1]['proposer_id']]['faction']
  event['bonuses']={str(c['number']):e.basis(s,c['basis'],event['field_ids'],person_id=c['proposer_id']) for c in event['choices']}
  event['opponent_bonus']=e.basis(s,event['opponent']['basis'],event['field_ids'],faction_id=event['opponent']['faction'],include_capacity=False)
  event['disclosure_hash']=e.digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')})
  s['policy_competition_overdrafts']={'previous-policy':{'choice':1,'player_text':'상대안 비용 음수 허용'}}
  s['events'][event['id']]=event;s['cash']=e.num(-1);s['authorized_cash_floor']=e.num(-1)
  return s,event
 def test_free_work_preserves_authorized_debt(self):
  s,event=self.prepared()
  with patch.object(e,'grade',return_value='성공'):result=e.resolve_event(s,event['id'],2)
  self.assertEqual(result['cash'],e.num(-1));e.valid_state(result)
 def test_extra_budget_still_requires_available_cash_before_roll(self):
  s,event=self.prepared();before=dict(s['draws'])
  with self.assertRaises(ValueError):e.resolve_event(s,event['id'],2,extra_budget=1)
  self.assertEqual(s['draws'],before)
