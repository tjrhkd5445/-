import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 전쟁계획 import front_view
from 장비재합류 import initialize,redistribute,current_stage

class EquipmentRegrouping(unittest.TestCase):
    def setUp(self):
        self.s=load();self.s['rules']['war_equipment_regrouping']={'effective_from_turn':255}
        self.s['period']['turn']=255
        self.p=copy.deepcopy(self.s['china_war_planning250']['detailed_campaign']['project_template'])
        self.p.update(id='test',name='test',attacker_side='player',status='진행 중',attacker_endurance=6)
        for f in self.p['fronts']:f['completed_stages']=[];f.pop('equipment_deployment',None)
        initialize(self.s,self.p);self.v=front_view(self.p,'front1')

    def test_repeated_stage_allocations_are_not_added(self):
        redistribute(self.s,self.v,0,3)
        change=self.v['equipment_deployment']['history'][-1]['changes']['tanks']
        self.assertEqual(change['engaged'],24)
        self.assertEqual(change['regrouped'],7)
        self.assertEqual(change['unavailable'],17)
        units=self.v['equipment_deployment']['units']['tanks']
        self.assertEqual(len({u['id'] for u in units}),48)

    def test_survivors_join_next_turn_only(self):
        redistribute(self.s,self.v,0,3)
        stage=self.v['stages'][3]
        self.assertEqual(current_stage(self.s,self.v,stage)['forces']['enemy']['tanks'],24)
        self.s['period']['turn']+=1
        self.assertEqual(current_stage(self.s,self.v,stage)['forces']['enemy']['tanks'],31)

    def test_no_destination_ships_become_reserve(self):
        for stage in self.v['stages'][1:]:stage['military_fields']=['육군']
        redistribute(self.s,self.v,0,1)
        units=self.v['equipment_deployment']['units']['ships:구축함']
        self.assertEqual(sum(u['status']=='reserve' for u in units),1)

    def test_duplicate_rejected_and_failed_attack_unchanged(self):
        original=copy.deepcopy(self.v['equipment_deployment'])
        redistribute(self.s,self.v,0,0)
        self.assertEqual(original,self.v['equipment_deployment'])
        redistribute(self.s,self.v,0,1)
        with self.assertRaises(ValueError):redistribute(self.s,self.v,0,1)
