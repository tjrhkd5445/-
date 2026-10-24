import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 전쟁계획 import front_view
from 작전보정 import calculate,validate_project
from 장비전력 import ratio_modifier

class EquipmentRatio(unittest.TestCase):
    def setUp(self):
        self.s=load();self.s['rules'].pop('war_equipment_difference',None);root=copy.deepcopy(self.s['china_war_planning250']['detailed_campaign']['project_template'])
        self.p=front_view(root,'front1');self.p['id']='equipment-test';self.s['projects'].append(self.p)
        self.st=self.p['stages'][0]
        for force in self.st['forces'].values():force.pop('aircraft_models',None)
        self.e={'war_project_id':self.p['id'],'stage_number':1}
        self.s['aircraft_operations']['models']['fighter']['legacy']={'count':225,'radius_km':200}
        self.st['air_operations']['player']['model']='legacy'
        self.st['military_fields']=['육군'];self.st['terrain'].update(attacker_modifier=0,tank_factor=1)
        for side in ['player','enemy']:
            f=self.st['forces'][side];f['tanks']=10;f['equipment_readiness']={'tanks':1,'ships':1,'aircraft':1}
    def test_production_matters_without_national_score_change(self):
        before=calculate(self.s,self.e)
        self.st['forces']['player']['tanks']=20
        after=calculate(self.s,self.e)
        self.assertEqual(before['operational_quality'],after['operational_quality'])
        self.assertEqual(before['equipment_ratio'],0)
        self.assertEqual(after['equipment_ratio'],3)
        self.assertEqual(after['total']-before['total'],3)
    def test_ratio_boundaries_and_one_side_zero(self):
        for a,b,n in [(0,1,-3),(1,0,3),(0,0,0),(49,100,-3),(1,2,-2),(2,3,-1),(4,5,0),(5,4,1),(3,2,2),(2,1,3)]:
            self.assertEqual(ratio_modifier(a,b),n)
    def test_ship_weights_and_domain_mean(self):
        self.st['military_fields']=['육군','해군']
        self.st['forces']['player']['ships']={'전함':1}
        self.st['forces']['enemy']['ships']={'구축함':4}
        op=calculate(self.s,self.e)
        self.assertEqual(op['equipment_details']['powers']['player']['해군'],8)
        self.assertEqual(op['equipment_details']['modifiers'],{'전차':0,'해군':3})
        self.assertEqual(op['equipment_ratio'],1.5)
        self.st['forces']['player']['tanks']=self.st['forces']['enemy']['tanks']=0
        self.assertEqual(calculate(self.s,self.e)['equipment_ratio'],3)
    def test_readiness_floor_and_terrain(self):
        self.st['forces']['player']['equipment_readiness']['tanks']=0.85
        self.st['terrain']['tank_factor']=0.25
        op=calculate(self.s,self.e)
        self.assertEqual(op['equipment_details']['powers']['player']['전차'],2)
        self.assertEqual(op['equipment_details']['powers']['enemy']['전차'],2.5)
        self.st['terrain']['tank_factor']=0
        self.assertEqual(calculate(self.s,self.e)['equipment_details']['active_domains'],[])
    def test_airfield_range_excludes_unusable_aircraft(self):
        self.st['military_fields']=['공군']
        pb=self.p['airfields'][0];pb['distance_km_by_stage']['1']=200
        for side in ['player','enemy']:self.st['forces'][side]['aircraft']={'전투기':12,'폭격기':100}
        self.assertEqual(calculate(self.s,self.e)['equipment_ratio'],0)
        pb['distance_km_by_stage']['1']=201
        op=calculate(self.s,self.e)
        self.assertEqual(op['equipment_details']['powers']['player']['공군'],0)
        self.assertEqual(op['equipment_ratio'],-3)
        self.p['airfields'][1]['operational']=False
        op=calculate(self.s,self.e)
        self.assertEqual(op['equipment_ratio'],0);self.assertEqual(op['military_fields'],[])
    def test_attack_side_reversal(self):
        self.st['forces']['player']['tanks']=20
        self.p['attacker_side']='enemy'
        self.assertEqual(calculate(self.s,self.e)['equipment_ratio'],-2)
    def test_parallel_stock_allocation_and_invalid_profile(self):
        root=copy.deepcopy(self.s['china_war_planning250']['detailed_campaign']['project_template'])
        validate_project(root)
        root['equipment_pools']['player']['fronts']['front1']['tanks']=383
        with self.assertRaisesRegex(ValueError,'중복배분'):validate_project(root)
        root=copy.deepcopy(self.s['china_war_planning250']['detailed_campaign']['project_template'])
        root['fronts'][0]['stages'][0]['forces']['player']['equipment_readiness']['tanks']=1.1
        with self.assertRaises(ValueError):validate_project(root)
    def test_same_mission_required(self):
        self.st['military_fields']=['공군']
        self.st['air_operations']['enemy']['mission']='bomber'
        with self.assertRaisesRegex(ValueError,'동일 임무'):calculate(self.s,self.e)

if __name__=='__main__':unittest.main()
