import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 작전보정 import validate_project,available_aircraft,calculate
from 전쟁계획 import front_view

class ChinaAssembly(unittest.TestCase):
    def setUp(self):
        self.s=load();self.p=copy.deepcopy(self.s['china_war_planning250']['detailed_campaign']['project_template'])
    def test_all_divisions_and_fleet_equipment_are_not_duplicated(self):
        allocations=[f['allocation'] for f in self.p['fronts']]
        self.assertEqual(sum(a['standing_divisions'] for a in allocations),16)
        self.assertEqual(sum(a['reserve_divisions'] for a in allocations),34)
        self.assertEqual([a['combat_personnel'] for a in allocations],[276000,268000])
        self.assertEqual(sum(a['tanks'] for a in allocations),360)
        self.assertEqual(sum(a['fighters'] for a in allocations),216)
        self.assertEqual(sum(a['bombers'] for a in allocations),72)
        ships=self.s['china_assembly_order252']['fleet_composition']
        for key,n in [('전함',4),('장갑순양함',4),('순양함',15),('구축함',51),('경비정',24)]:self.assertEqual(sum(f[key] for f in ships.values()),n)
        validate_project(self.p)
    def test_stage_frontline_and_rear_conserve_assembly_personnel(self):
        for f in self.p['fronts']:
            for stage in f['stages']:
                v=stage['forces']['player']
                self.assertEqual(v['personnel']+v['rear_personnel'],f['allocation']['combat_personnel'])
                self.assertEqual(v['personnel'],v['standing_divisions']*12000+v['reserve_divisions']*10000+v['marine_divisions']*6000)
        first=self.p['fronts'][1]['stages'][0]['forces']['player']
        self.assertEqual(first['personnel'],36000);self.assertEqual(first['rear_personnel'],232000)
    def test_only_in_range_models_contribute(self):
        f=front_view(self.p,'front1');stage=f['stages'][0];base=f['airfields'][0]
        base['distance_km_by_stage']['1']=203
        self.assertEqual(available_aircraft(self.s,f,stage,'player'),72)
        trial=copy.deepcopy(self.s);f['id']='mixed-test';trial['projects'].append(f)
        op=calculate(trial,{'war_project_id':f['id'],'stage_number':1})
        self.assertEqual(op['equipment_details']['powers']['player']['공군'],54)
        base['distance_km_by_stage']['1']=301
        self.assertEqual(available_aircraft(self.s,f,stage,'player'),0)
    def test_current_aircraft_are_all_new_and_next_turn_discussion_is_scheduled(self):
        air=self.s['aircraft_operations']
        self.assertEqual(set(air['models']['fighter']),{'new'})
        self.assertEqual(set(air['models']['bomber']),{'new'})
        self.assertEqual(air['models']['fighter']['new'],{'count':225,'radius_km':300})
        self.assertEqual(air['models']['bomber']['new'],{'count':76,'radius_km':500})
        self.assertEqual(sum(f['allocation']['fighters'] for f in self.p['fronts'])+9,225)
        self.assertTrue(any(e.get('id')=='landing-reinforcement253' and e['turn']==253 for e in self.s['scheduled_events']))
    def test_beyond_model_pool_is_rejected(self):
        f=self.p['fronts'][0]['stages'][0]['forces']['player']
        f['aircraft_models']['fighter']['new']=109;f['aircraft']['전투기']=109
        with self.assertRaisesRegex(ValueError,'기종별 배분'):validate_project(self.p)

if __name__=='__main__':unittest.main()
