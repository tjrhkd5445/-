import copy,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 부담보상 import profile
from 선택지표시 import expected_effect
from 턴공통 import evaluate_case,effect_raw
class Fixed:
    def roll(self,key,faces):return 1
class CostDisplayTests(unittest.TestCase):
    def setUp(self):
        self.s=load();self.e=copy.deepcopy(next(e for e in self.s['current_events'] if e['field']=='외'))
    def test_combined_and_omission(self):
        c=self.e['choices'][0];c['effect_plan']['cash_cost']=1
        c['effect_plan']['targets']=[{'domain':'national','target':'육군'},{'domain':'national','target':'민심','success_sign':-1,'failure_sign':0}]
        c['burden_profile']=profile(self.s,self.e,c)
        self.assertEqual(c['burden_profile']['points'],3)
        text=expected_effect(self.s,self.e,c)
        self.assertIn('육군 증가 매우 큼 · 민심 감소 · 현금 1',text)
        self.assertNotIn('부담',text);self.assertNotIn('코스트',text)
        self.assertNotIn('민심 감소',expected_effect(self.s,self.e,self.e['choices'][2]))
    def test_attitude_all_grades_and_cash_once(self):
        for stance in ['hardline','negotiate','avoid']:
            for grade in ['성공','대성공','초성공','실패','대실패','초실패']:
                s=copy.deepcopy(self.s);e=copy.deepcopy(self.e);c=e['choices'][0];c['stance']=stance;c['effect_plan']['cash_cost']=1;c['burden_profile']=profile(s,e,c)
                old=next(f['attitude'] for f in s['foreign'] if f['country']=='독일');cash=s['national']['현금']
                with patch('턴공통.grade',return_value=grade):
                    result,j=evaluate_case(s,e,{'choice':1,'bonus_review':[]},Fixed())
                new=next(f['attitude'] for f in result['foreign'] if f['country']=='독일')
                delta=-1 if stance=='hardline' else 1 if stance=='negotiate' and grade in ['성공','대성공','초성공'] else 0
                self.assertEqual(new,max(0,min(100,old+delta)))
                self.assertEqual(result['national']['현금'],cash-1)
    def test_zero_attitude_no_reward_credit(self):
        next(f for f in self.s['foreign'] if f['country']=='독일')['attitude']=0
        c=self.e['choices'][0];self.assertNotIn('foreign_attitude',profile(self.s,self.e,c)['types'])
