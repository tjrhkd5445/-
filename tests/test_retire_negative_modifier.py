import copy,unittest
from test_standard_runtime import e
class RetireNegativeModifier(unittest.TestCase):
 def effect(self):return {'kind':'retire_negative_modifier','modifier_id':'joseon1836-modifier-09','delta':0,'reason':'공개된 인사 독립 조치의 성공 결과'}
 def test_only_target_negative_removed_history_preserved_and_idempotent(self):
  s=e.fresh_state();cash=s['cash'];old=copy.deepcopy(s['modifiers']);changes=[]
  e.change_direct(s,self.effect(),changes,[]);e.refresh_views(s)
  self.assertEqual(s['field_capacities']['조선']['1']['total'],1)
  self.assertEqual(s['cash'],cash);self.assertEqual(s['retired_modifiers'][0]['item'],next(m for m in old if m['id']=='joseon1836-modifier-09'))
  self.assertEqual(len(s['modifiers']),len(old)-1)
  again=[];e.change_direct(s,self.effect(),again,[]);self.assertFalse(again);self.assertEqual(len(s['retired_modifiers']),1)
 def test_positive_and_missing_modifier_rejected(self):
  s=e.fresh_state()
  for ident in ['joseon1836-modifier-01','absent']:
   effect=self.effect();effect['modifier_id']=ident
   with self.assertRaises(ValueError):e.validate_direct(s,effect)
