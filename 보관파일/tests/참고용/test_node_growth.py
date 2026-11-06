import importlib.util
from decimal import Decimal as D
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('growth', Path(__file__).resolve().parents[2]/'새게임5/참고자료/구규칙/성장감쇠.py')
g=importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


class NodeGrowthTests(unittest.TestCase):
    def test_band_boundaries_for_growth_and_loss(self):
        for score, factor in [(199,1),(200,D('.75')),(299,D('.75')),(300,D('.5')),(399,D('.5')),(400,D('.25')),(10000,D('.25'))]:
            for change in [4,-4]:
                r=g.apply_node_change(score,change)
                self.assertEqual(r['factor'],factor)
                self.assertEqual(r['actual_change'],change*factor)

    def test_local_scores_produce_distinct_changes_in_one_country(self):
        small=g.apply_node_change(100,4)
        large=g.apply_node_change(500,4)
        self.assertEqual((small['actual_change'],large['actual_change']),(4,1))
        self.assertEqual(small['actual_change']+large['actual_change'],5)

    def test_signed_fractional_carry_is_preserved(self):
        for raw in [1,-1]:
            r=g.apply_node_change(200,raw)
            self.assertEqual(r['carry'],D('.75')*raw)
            r2=g.apply_node_change(r['after'],raw,r['carry'])
            self.assertEqual(r2['actual_change'],raw)
            self.assertEqual(r2['carry'],D('.5')*raw)

    def test_floor_and_invalid_values(self):
        self.assertEqual(g.apply_node_change(1,-10)['after'],0)
        self.assertEqual(g.apply_node_change(1,-10)['carry'],0)
        for args in [(-1,1),(1,'NaN'),(True,1),(1,1,1)]:
            with self.assertRaises(ValueError):g.apply_node_change(*args)
