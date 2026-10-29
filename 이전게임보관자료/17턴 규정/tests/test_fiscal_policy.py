import unittest
from test_standard_runtime import e
class FiscalPolicy(unittest.TestCase):
 def test_bottleneck_and_civil_cost_only(self):
  s=e.fresh_state();nodes=list(s['countries']['조선']['nodes'].values());f=e.FINANCE
  base=f.annual_tax(nodes);new=f.annual_tax(nodes,capacity_multiplier='1.06')
  self.assertGreater(new,base);self.assertLessEqual(new,base*e.num('1.06'))
  army=s['army']['personnel'];ships=s['ships'];a=e.totals(s['countries']['조선'])['행정']
  self.assertEqual(f.annual_upkeep(army,ships,a)-f.annual_upkeep(army,ships,a,civil_multiplier='0.94'),a/200*e.num('0.06'))
 def test_rule_no_cash_and_no_duplicate_multiplication(self):
  s=e.fresh_state();before=s['cash'];effect={'kind':'finance_rule','parameter':'capacity_multiplier','value':'1.04','delta':0,'reason':'公開済徴収管理改善'}
  for _ in range(2):e.change_direct(s,effect,[],[])
  self.assertEqual(s['cash'],before);self.assertEqual(s['fiscal_policy']['capacity_multiplier'],e.num('1.04'))
  effect['parameter']='military_multiplier'
  with self.assertRaises(ValueError):e.change_direct(s,effect,[],[])
