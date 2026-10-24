import copy,sys,unittest
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,digest
from 상시생산 import evaluate_annual_production

class ProductionJudgment(unittest.TestCase):
    def setUp(self):
        self.s=load();self.due=copy.deepcopy(self.s);self.due['period'].update(turn=250,year=1932,quarter=2)
    def test_grades_and_probabilities(self):
        before=digest(self.due)
        results=[evaluate_annual_production(self.due,d) for d in range(1,21)]
        self.assertEqual(Counter(r['grade'] for r in results),{'실패':2,'성공':5,'대성공':5,'초성공':8})
        self.assertEqual(results[0]['player_bonus_sum'],14)
        self.assertEqual(results[0]['player_basic_bonuses'],{'산업·상업':5,'기술':5,'친미파':4})
        self.assertEqual(digest(self.due),before)
    def test_only_due_paid_cycle(self):
        with self.assertRaises(ValueError):evaluate_annual_production(self.s,10)
        self.due['production']['paid']=False
        with self.assertRaises(ValueError):evaluate_annual_production(self.due,10)
    def test_d20_and_no_explicit_or_sovereign_auto_bonus(self):
        for die in [0,21,True]:
            with self.assertRaises(ValueError):evaluate_annual_production(self.due,die)
        self.due['explicit_bonuses']=[]
        r=evaluate_annual_production(self.due,20)
        self.assertEqual(r['player_final'],34);self.assertFalse(r['explicit_bonuses_readded'])
        self.assertNotIn('황권',r['player_basic_bonuses'])

if __name__=='__main__':unittest.main()
