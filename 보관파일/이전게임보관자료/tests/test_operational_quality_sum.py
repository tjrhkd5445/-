import unittest
from unittest.mock import patch
import test_equipment_ratio
from 작전보정 import calculate

class OperationalQualitySum(unittest.TestCase):
    def setUp(self):
        test_equipment_ratio.EquipmentRatio.setUp(self)
        self.s['rules']['war_operational_quality_sum']={'effective_from_turn':264,'total_cap':3}
        self.s['period']['turn']=264
        self.st['military_fields']=['육군','해군']
        self.st['forces']['player']['ships']={'전함':1}
        self.st['forces']['enemy']['ships']={}

    def quality(self,values):
        with patch('작전보정.tier',side_effect=values):
            return calculate(self.s,self.e)['operational_quality']

    def test_neutral_support_preserves_army_advantage(self):
        self.assertEqual(self.quality([4,3,3,3]),1)

    def test_signed_sum_and_caps(self):
        self.assertEqual(self.quality([4,3,2,4]),-1)
        self.assertEqual(self.quality([5,1,5,1]),3)
        self.assertEqual(self.quality([1,5,1,5]),-3)

    def test_no_ship_support_excludes_navy(self):
        self.st['forces']['player']['ships']={}
        self.assertEqual(self.quality([4,3]),1)

    def test_before_effective_turn_keeps_mean(self):
        self.s['period']['turn']=263
        self.assertEqual(self.quality([4,3,3,3]),0.5)
