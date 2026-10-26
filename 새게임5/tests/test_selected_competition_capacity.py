import copy
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('selected_capacity',ROOT/'표준운영.py')
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class SelectedCapacityTests(unittest.TestCase):
    def test_competitor_removes_all_capacity_signs_without_changing_disclosure(self):
        for source,extra in [(3,2),(-2,3),(0,-3)]:
            with self.subTest(source=source,extra=extra):
                shown={'parts':{'조선 행정':4,'조선 교육':2,'왕권파':3,'교육·인력양성 역량':source,'공공협의·의견수렴 역량':extra},'total':9+source+extra,'source_field_id':7,'applied_capacity_field_ids':[7,14],'automatic_modifier_ids':['a'],'applied_modifier_ids':['a'],'excluded':[]}
                original=copy.deepcopy(shown)
                actual=m.unselected_competition_bonus(shown)
                self.assertEqual(actual['total'],9)
                self.assertEqual(actual['parts'],{'조선 행정':4,'조선 교육':2,'왕권파':3})
                self.assertEqual(actual['applied_capacity_field_ids'],[])
                self.assertEqual(shown,original)

if __name__=='__main__':unittest.main()
