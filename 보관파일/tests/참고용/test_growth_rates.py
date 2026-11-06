import importlib.util
from pathlib import Path
from decimal import Decimal as D
import unittest

spec = importlib.util.spec_from_file_location('growth2', Path(__file__).resolve().parents[2]/'새게임5/참고자료/구규칙/성장참고계산.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


class GrowthRateTests(unittest.TestCase):
    def test_four_quarters_equal_annual_compound(self):
        value = D(100)
        for q in range(4):
            value = g.grow_quarter(value, 'a', '산업', q)['after']
        self.assertAlmostEqual(value, D(101), places=24)

    def test_next_quarter_exactly_forty_and_no_score_reversal(self):
        effect = g.make_effect('rail', 'a', '산업', '대성공', 0)
        rates = [g.grow_quarter(100, 'a', '산업', q, [effect])['annual_rate'] for q in range(42)]
        self.assertEqual(rates[0], D('.01'))
        self.assertEqual(rates[1:41], [D('.0396')]*40)
        self.assertEqual(rates[41], D('.01'))
        grown = g.grow_quarter(100, 'a', '산업', 40, [effect])['after']
        self.assertGreater(g.grow_quarter(grown, 'a', '산업', 41, [effect])['after'], grown)

    def test_failure_mapping_and_negative_growth(self):
        for field, grades in g.RULE['fields'].items():
            self.assertEqual(grades['실패'], '0')
            self.assertEqual(D(grades['대실패']), -D(grades['성공']))
            self.assertEqual(D(grades['초실패']), -D(grades['대성공']))
        effect = g.make_effect('bad', 'a', '산업', '초실패', 0)
        self.assertLess(g.grow_quarter(100, 'a', '산업', 1, [effect])['after'],100)

    def test_scope_stacking_and_duplicate_rejection(self):
        a = g.make_effect('rail', 'a', '산업', '대성공', 0)
        b = g.make_effect('factory', 'a', '산업', '초성공', 0)
        self.assertEqual(g.grow_quarter(100,'a','산업',1,[a,b])['annual_rate'],D('.0914'))
        self.assertEqual(g.grow_quarter(100,'b','산업',1,[a,b])['annual_rate'],D('.01'))
        self.assertEqual(g.grow_quarter(100,'a','교육',1,[a,b])['annual_rate'],D('.01'))
        with self.assertRaises(ValueError):g.grow_quarter(100,'a','산업',1,[a,a])

    def test_small_score_precision_and_no_old_attenuation(self):
        small = g.grow_quarter(1,'a','산업',0)
        large = g.grow_quarter(10000,'a','산업',0)
        self.assertGreater(small['actual_change'],0)
        self.assertAlmostEqual(large['actual_change']/small['actual_change'],D(10000),places=20)
        self.assertEqual(g.grow_quarter(0,'a','산업',0)['after'],0)

    def test_invalid_values_and_undefined_extreme(self):
        for score in [-1, True, 'NaN', 'Infinity']:
            with self.assertRaises(ValueError):g.grow_quarter(score,'a','산업',0)
        with self.assertRaises(ValueError):g.grow_quarter(100,'a','산업',0,base_rate=-1)
