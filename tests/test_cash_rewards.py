import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from game_fixture import baseline_state
from 게임자료 import load,digest
from 현금보상 import income,validate,validate_consideration
from 선택지표시 import expected_effect
from 턴공통 import evaluate_case
from 판정지원 import mechanical_basis
from 부담보상 import profile

class CashRewards(unittest.TestCase):
    def setUp(self):
        self.s=baseline_state()
        self.s['national']['현금']=1
    def test_income_table_no_burden_or_dice_multiplier(self):
        for g,n in [('초실패',0),('대실패',0),('실패',0),('성공',1),('대성공',2),('초성공',3)]:
            self.assertEqual(income(self.s,{'cash_reward':True,'burden_profile':{'points':3}},g),n)
    def test_all_grades_use_engine_and_cost_is_separate(self):
        before=digest(self.s);who=self.s['portraits'][0]
        for margin,g,n in [(-11,'초실패',0),(-6,'대실패',0),(-1,'실패',0),(0,'성공',1),(5,'대성공',2),(10,'초성공',3)]:
            basis={'national_fields':['산업·상업','민심'],'political_faction':who['faction']}
            dc=10+sum(mechanical_basis(self.s,basis).values())-margin
            c={'proposer_name':who['name'],'title':'국영사업 수익 확보','speech':'폐하, 현금 수입을 확보합니다.','reward_kind':'immediate_paid','bonus_basis':basis,'dc':dc,'effect_plan':{'stage':'immediate','targets':[],'cash_cost':1,'cash_reward':True}}
            e={'id':'현금시험','field':'경','interaction_type':'nonopposed','choices':[c],'title':'현금 보상'}
            c['burden_profile']=profile(self.s,e,c)
            class Fixed:
                def roll(self,key,sides):
                    if not key.endswith(':player'):raise AssertionError('현금 보상 추가 추첨 금지')
                    return 10
            result,j=evaluate_case(copy.deepcopy(self.s),e,{'event_id':e['id'],'choice':1,'named_bonuses':[],'bonus_review':[]},Fixed())
            self.assertEqual(j['grade'],g);self.assertEqual(result['national']['현금'],self.s['national']['현금']-1+n)
            self.assertEqual(j['cash_change']['after'],result['national']['현금'])
        self.assertEqual(digest(self.s),before)
    def test_unfunded_cost_is_blocked_without_changing_state(self):
        from 수치효과 import pay
        state=copy.deepcopy(self.s);state['national']['현금']=0
        before=digest(state)
        with self.assertRaisesRegex(ValueError,'승인된 재원이 부족'):
            pay(state,1)
        self.assertEqual(digest(state),before)
    def test_display_income_and_cost_separately(self):
        out=expected_effect(self.s,{'interaction_type':'nonopposed'},{'bonus_basis':{},'effect_plan':{'cash_cost':1,'cash_reward':True}})
        self.assertEqual(out,'현금 1 소모 / 현금 +1~3')
    def test_generation_requires_consideration_not_compulsory_income(self):
        p={'events':[{'choices':[{'effect_plan':{}}]}]}
        with self.assertRaises(ValueError):validate_consideration(p)
        validate_consideration({**p,'cash_reward_considered':True})
        validate_consideration({'events':[{'choices':[{'effect_plan':{'cash_reward':True}}]}]})
    def test_no_cash_national_dice_or_fixed_income_bypass(self):
        for bad in [{'targets':[{'target':'현금'}]},{'cash_income':99},{'cash_reward':'yes'}]:
            with self.assertRaises(ValueError):validate(bad)
        with self.assertRaises(ValueError):validate({'cash_reward':True},war=True)
        validate({'cash_reward':True,'cash_cost':1})
