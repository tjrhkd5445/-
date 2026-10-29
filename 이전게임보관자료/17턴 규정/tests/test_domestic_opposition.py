from test_standard_runtime import e,event_payload,open_planned
import unittest
from unittest.mock import patch

class DomesticOpposition(unittest.TestCase):
 def make(self):
  s=open_planned(e.fresh_state('domestic-transfer'));v=event_payload(s,s['schedule'][0])
  ids=[k for k,p in s['people'].items() if p['active_at_start'] and p['role']=='국내 인물' and p['faction']=='왕권파'][:3]
  for c,k in zip(v['choices'],ids):c['proposer_id']=k
  v['reporter_id']=ids[0];v['faction_transfer']={'ours':'왕권파','other':'안동김씨파'};v['opponent']['faction']='안동김씨파'
  return s,v
 def test_success_and_failure_transfer_conserve_total(self):
  for outcome in ('성공','초실패'):
   s,v=self.make();s=e.publish_event(s,v);before={k:e.num(x) for k,x in s['factions'].items()};s['factions']={k:str(x) for k,x in s['factions'].items()}
   with patch.object(e,'grade',return_value=outcome):after=e.resolve_event(s,v['id'],1)
   self.assertEqual(sum(before.values()),sum(e.num(x) for x in after['factions'].values()))
   self.assertEqual(after['factions']['왕권파']>before['왕권파'],outcome=='성공')
   self.assertEqual(len([c for c in after['results'][-1]['changes'] if c.get('label')=='파벌 이전']),1)
 def test_foreign_transfer_rejected(self):
  s,v=self.make();v['opponent']['country']='일본';v['opponent']['basis']['country']='일본'
  for c,k in zip(v['choices'],['강경','협상','회피']):c['foreign_action']=k
  with self.assertRaises(ValueError):e.publish_event(s,v)
