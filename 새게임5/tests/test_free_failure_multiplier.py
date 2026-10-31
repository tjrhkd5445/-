import importlib.util
from pathlib import Path
from decimal import Decimal
import unittest

spec=importlib.util.spec_from_file_location('free_failure_growth',Path(__file__).resolve().parents[1]/'성장률계산.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)

class FreeFailureMultiplier(unittest.TestCase):
    def test_central_free_failure_and_success(self):
        self.assertEqual(Decimal(g.make_effect('x',None,'왕권','초실패',18,reward_kind='무료즉시')['annual_pp'])*Decimal('1.45'),Decimal('-2.175'))
        self.assertEqual(Decimal(g.make_effect('x',None,'왕권','초성공',18,reward_kind='무료즉시')['annual_pp']),Decimal('2.625'))
    def test_all_failure_grades(self):
        for grade in ('실패','대실패','초실패'):
            self.assertEqual(g.reward_multiplier(grade,'무료즉시'),Decimal('.75'))
            for kind in ('유료즉시','장기1~3','장기4~6','장기7이상'):
                self.assertEqual(g.reward_multiplier(grade,kind),Decimal(1))
    def test_zero_failure_stays_zero(self):
        self.assertEqual(Decimal(g.make_effect('x',None,'왕권','실패',18,reward_kind='무료즉시')['annual_pp']),0)
