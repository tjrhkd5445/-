import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,digest
from 부담보상 import profile,sides
from 턴공통 import effect_raw

class CostBurdenRewards(unittest.TestCase):
    def setUp(self):
        self.s=load();self.e={'interaction_type':'actual_opposition','actual_opponent':{'country':'영국'}}
        self.c={'reward_kind':'immediate_free','effect_plan':{'targets':[{'target':'민심'}]}}
    def test_exact_four_tables(self):
        for n,expected in enumerate([(2,4,6),(3,5,7),(4,6,8),(5,7,9)]):
            self.assertEqual(tuple(sides(self.s,g,{'points':n}) for g in ['성공','대성공','초성공']),expected)
    def test_only_three_automatic_costs_count_once(self):
        before=digest(self.s)
        self.c.update(stance='hardline');self.c['effect_plan'].update(cash_cost=5)
        self.c['effect_plan']['targets'] +=[{'target':'육군','success_sign':-1},{'target':'해군','success_sign':-1}]
        p=profile(self.s,self.e,self.c);self.assertEqual(p['points'],3)
        self.assertEqual(p['types'],['cash','foreign_attitude','other_national'])
        self.assertEqual(digest(self.s),before)
    def test_unmentioned_faction_duration_and_extra_budget_not_counted(self):
        self.c.update(extra_cash=2,political_sacrifice=5,duration=10)
        self.assertEqual(profile(self.s,self.e,self.c)['points'],0)
        self.c['manual_burdens']=[{'type':'faction','user_instruction':'내가 직접 지정한 파벌 희생을 부담으로 반영'}]
        self.assertEqual(profile(self.s,self.e,self.c)['points'],1)
        self.c['manual_burdens'][0].pop('user_instruction')
        with self.assertRaises(ValueError):profile(self.s,self.e,self.c)
    def test_impossible_reduction_and_failure_losses_not_costs(self):
        self.c['stance']='hardline'
        next(f for f in self.s['foreign'] if f['country']=='영국')['attitude']=0
        self.c['effect_plan']['targets'] +=[{'target':'육군','failure_sign':-1}]
        self.assertEqual(profile(self.s,self.e,self.c)['points'],0)
    def test_only_main_positive_reward_boosted_and_no_paid_double_count(self):
        self.c.update(stance='hardline',reward_kind='immediate_paid')
        self.c['effect_plan'].update(cash_cost=1)
        self.c['effect_plan']['targets'] +=[{'target':'육군','success_sign':-1},{'target':'교육'}]
        p=profile(self.s,self.e,self.c)
        class Fixed:
            def roll(self,key,faces):return faces
        results=effect_raw(self.s,self.c['effect_plan'],'초성공','immediate_paid',Fixed(),'검증',burden=p)
        self.assertEqual([v[3] for v in results],[9,-6,6])
        results=effect_raw(self.s,self.c['effect_plan'],'초실패','immediate_paid',Fixed(),'검증',burden=p)
        self.assertEqual([v[3] for v in results],[-6,-6,-6])
    def test_profile_locked_before_discount(self):
        self.c['effect_plan']['cash_cost']=1;p=profile(self.s,self.e,self.c)
        self.c['effect_plan']['cash_cost']=0
        self.assertEqual(p['points'],1)
        self.assertEqual(sides(self.s,'성공',p),3)
