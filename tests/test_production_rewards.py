import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,digest,RecoveryRequired
from 상시생산 import production_reward_sides,production_national_effects,settle_production_scores,unified_annual_output

class ProductionRewards(unittest.TestCase):
    def setUp(self):self.s=load()
    def test_grade_table(self):
        for grade,sides in [('초실패',0),('대실패',0),('실패',0),('성공',2),('대성공',3),('초성공',4)]:self.assertEqual(production_reward_sides(self.s,grade),sides)
    def test_one_roll_only_for_delivered_fields(self):
        self.assertEqual(production_national_effects(self.s,'초성공',{'tank':34,'fighter':21,'destroyer':5},4),{'육군':4,'공군':4,'해군':4})
        self.assertEqual(production_national_effects(self.s,'대성공',{'bomber':1},3),{'육군':0,'공군':3,'해군':0})
        self.assertEqual(production_national_effects(self.s,'성공',{}),{'육군':0,'공군':0,'해군':0})
        with self.assertRaises(ValueError):production_national_effects(self.s,'성공',{'tank':1},3)
    def test_failures_have_no_loss_or_roll(self):
        for grade in ['실패','대실패','초실패']:
            before=digest(self.s);s,changes=settle_production_scores(self.s,grade,{'tank':10})
            self.assertEqual(changes,[]);self.assertEqual(digest(s),before)
            with self.assertRaises(ValueError):production_national_effects(self.s,grade,{'tank':10},1)
    def test_attenuation_and_no_inventory_or_history_changes(self):
        s=copy.deepcopy(self.s);s['score_change_carry']['national']['육군']=0;s['score_change_carry']['national']['해군']=0
        before=digest(s);quantities=unified_annual_output(s,'초성공')['quantities']
        result,changes=settle_production_scores(s,'초성공',quantities,4)
        self.assertEqual([(c['target'],c['change']) for c in changes],[('육군',2),('공군',4),('해군',3)])
        self.assertEqual(result['production'],s['production']);self.assertEqual(result['ledger'],s['ledger'])
        self.assertEqual(result['military_inventory_report'],s['military_inventory_report']);self.assertEqual(digest(s),before)
        missing=copy.deepcopy(self.s);missing['score_change_carry']['national']['육군']=None
        with self.assertRaises(RecoveryRequired):settle_production_scores(missing,'초성공',quantities,4)

if __name__=='__main__':unittest.main()
