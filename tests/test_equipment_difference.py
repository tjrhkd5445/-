import copy,unittest
import test_equipment_ratio
from 작전보정 import calculate,air_available

class EquipmentDifference(unittest.TestCase):
    def setUp(self):
        test_equipment_ratio.EquipmentRatio.setUp(self)
        self.s['rules']['war_equipment_difference']={'effective_from_turn':255,'point_thresholds':{'전차':36,'해군':8,'전투기':24,'폭격기':24},'component_cap':3,'total_cap':3}

    def test_small_force_and_signed_residuals(self):
        self.st['forces']['player']['tanks']=0
        self.st['forces']['enemy']['tanks']=1
        self.assertEqual(calculate(self.s,self.e)['equipment_ratio'],0)
        self.st['military_fields']=['육군','해군']
        self.st['forces']['player'].update(tanks=28,ships={'전함':1})
        self.st['forces']['enemy'].update(tanks=10,ships={'구축함':4})
        self.assertEqual(calculate(self.s,self.e)['equipment_ratio'],1)
        self.p['attacker_side']='enemy'
        self.assertEqual(calculate(self.s,self.e)['equipment_ratio'],-1)

    def test_component_and_total_caps(self):
        self.st['forces']['player']['tanks']=1000
        self.assertEqual(calculate(self.s,self.e)['equipment_ratio'],3)

    def test_bomber_only_support_and_fixed_average(self):
        self.st['military_fields']=['공군']
        for b in self.p['airfields']:
            b['supported_types']=['bomber']
            b['distance_km_by_stage']['1']=1
        self.s['aircraft_operations']['models']['bomber']['new']['count']=100
        for side in ('player','enemy'):
            self.st['forces'][side]['aircraft']={'전투기':0,'폭격기':0}
        self.st['forces']['player']['aircraft']['폭격기']=72
        op=calculate(self.s,self.e)
        self.assertTrue(op['air_available']['player'])
        self.assertEqual(op['equipment_details']['component_modifiers']['전투기'],0)
        self.assertEqual(op['equipment_details']['modifiers']['공군'],1.5)
        self.assertEqual(op['equipment_ratio'],1)
        for b in self.p['airfields']:b['operational']=False
        self.assertEqual(calculate(self.s,self.e)['equipment_ratio'],0)
