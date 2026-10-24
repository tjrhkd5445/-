import copy,sys,unittest
from pathlib import Path
from fractions import Fraction
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,digest
from 상시생산 import unified_annual_output
from 수치효과 import reward_sides
from 사업보정재사용 import reuse
from 사람용문서출력 import render_scoreboard,export

class ApprovedEstimates(unittest.TestCase):
    def setUp(self):
        from game_fixture import baseline_state
        self.s=baseline_state()
    def test_values_and_preserved_resources(self):
        m=self.s['military_inventory_report']
        self.assertEqual(self.s['national']['현금'],2);self.assertEqual(self.s['reserve']['score'],2)
        self.assertEqual(self.s['last_completed_turn'],246)
        self.assertEqual(self.s['score_change_carry']['national']['육군'],0)
        self.assertEqual(m['aircraft'],{'훈련기':12,'전투기':211,'폭격기':72})
        self.assertEqual(m['army']['standing_personnel'],16*12000)
        self.assertEqual(m['army']['reserve_mobilization_personnel'],34*10000)
        self.assertEqual(m['marines']['personnel'],3*6000)
        for key,name in [('tank','표준전차'),('fighter','전투기'),('bomber','폭격기')]:
            count=m['ground_equipment'][name] if key=='tank' else m['aircraft'][name]
            f=m['formations'][key];self.assertEqual(f['units']*m['formation_units'][key]+f['unassigned_equipment'],count)
        self.assertEqual(m['last_deliveries']['순양함'],2)
        for f in self.s['foreign']:
            self.assertEqual(len(f['scores']),10)
            self.assertTrue(all(v==0 for v in self.s['score_change_carry']['foreign_national'][f['country']].values()))
            self.assertIn('승인 추정',f['score_status'])
    def test_production_examples_and_read_only(self):
        before=digest(self.s)
        self.assertEqual(unified_annual_output(self.s,'성공')['quantities'],dict(tank=23,fighter=14,bomber=4,destroyer=3,cruiser=1,battleship=0))
        self.assertEqual(unified_annual_output(self.s,'초성공')['quantities'],dict(tank=34,fighter=21,bomber=7,destroyer=5,cruiser=1,battleship=0))
        self.assertEqual(digest(self.s),before)
    def test_carry_and_failure(self):
        s=copy.deepcopy(self.s);first=unified_annual_output(s,'초성공')
        s['production']['fractional_progress']=first['fractional_progress'];second=unified_annual_output(s,'초성공')
        self.assertEqual(second['quantities']['cruiser'],2)
        for v in second['fractional_progress'].values():self.assertTrue(0<=Fraction(v)<1)
        self.assertFalse(unified_annual_output(s,'초실패')['national_growth_eligible'])
        s['production']['paid']=False
        with self.assertRaises(ValueError):unified_annual_output(s,'성공')
    def test_reward_tables(self):
        self.assertEqual(reward_sides(self.s,'초성공','immediate_paid'),8)
        for n,expected in [(1,8),(3,8),(4,10),(6,10),(7,12)]:
            self.assertEqual(reward_sides(self.s,'초성공','project_completion',n),expected)
            self.assertEqual(reward_sides(self.s,'초실패','project_completion',n),6)
        with self.assertRaises(ValueError):reward_sides(self.s,'성공','project_completion',0)
    def test_training_and_parties(self):
        p=next(p for p in self.s['projects'] if p['project_type']=='recurring_training')
        self.assertEqual(p['assessment']['dc'],11);self.assertEqual(p['annual_cost'],0)
        self.assertEqual(reuse(self.s,p)[0]['keyword'],'항공작전·운항 역량')
        for n,want in [('정기은','보수당'),('권세린','친소파'),('오해린','보수당')]:
            self.assertEqual(next(p for p in self.s['portraits'] if p['name']==n)['faction'],want)
        self.assertEqual(sum(f['score'] for f in self.s['factions']),100)
    def test_scoreboard_estimate_labels_and_royal_block(self):
        text=render_scoreboard(self.s)
        self.assertIn('승인 추정',text);self.assertIn('340,000명',text);self.assertIn('48척',text)
        with self.assertRaises(PermissionError):export(self.s,['왕실.md'])

if __name__=='__main__':unittest.main()
