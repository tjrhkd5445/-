import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,digest
from 상대입장채택 import adoption
from 수치효과 import choice_reward_sides
from 판정지원 import mechanical_basis,attitude_countries

class SettlementClarifications(unittest.TestCase):
    def setUp(self):self.s=load()
    def test_defeat_keeps_both_loss_and_adoption(self):
        before=digest(self.s)
        for final,own,other in [(19,'실패','성공'),(16,'대실패','대성공'),(12,'초실패','초성공')]:
            d=adoption(1,final,[{'option_number':2,'final':21},{'option_number':3,'final':20}],'policy_competition')
            self.assertTrue(d['apply_player_loss']);self.assertEqual(d['player_loss_grade'],own)
            self.assertEqual(d['opponent_effect_grade'],other);self.assertEqual(d['adopted_choice'],2)
            self.assertEqual(d['faction_settlement_count'],1)
        self.assertEqual(digest(self.s),before)
    def test_paid_discount_and_extra_budget_do_not_switch_kind(self):
        self.assertEqual(choice_reward_sides(self.s,'초성공',{'reward_kind':'immediate_paid','actual_base_cash':0}),8)
        self.assertEqual(choice_reward_sides(self.s,'초성공',{'reward_kind':'immediate_free','extra_cash':2}),6)
        self.assertEqual(choice_reward_sides(self.s,'성공',{'reward_kind':'immediate_paid','extra_cash':2}),4)
    def test_country_list_and_count_fixed(self):
        b={'national_fields':['외교','교육'],'cooperating_countries':['영국','프랑스'],'cooperating_country_count':2}
        self.assertEqual(attitude_countries(self.s,b,b),['영국','프랑스'])
        mods=mechanical_basis(self.s,b);self.assertEqual(mods['영국 태도'],2);self.assertEqual(mods['프랑스 태도'],2)
        for bad in [{**b,'cooperating_country_count':1},{**b,'cooperating_countries':['영국','영국']}]:
            with self.assertRaises(ValueError):attitude_countries(self.s,bad)
        with self.assertRaises(ValueError):attitude_countries(self.s,{**b,'cooperating_countries':['영국','미국']},b)
        mods=mechanical_basis(self.s,b,{'event_kind':'war'})
        self.assertFalse(any('태도' in k for k in mods))

if __name__=='__main__':unittest.main()
