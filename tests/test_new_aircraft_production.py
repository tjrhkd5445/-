import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,digest
from 턴공통 import receive_equipment
from 작전보정 import air_available
from war_fixture import stage

class NewAircraftProduction(unittest.TestCase):
    def test_new_delivery_keeps_legacy_stock_and_total_consistent(self):
        original=load();before=digest(original);s=copy.deepcopy(original)
        legacy=copy.deepcopy(s['aircraft_operations']['models'])
        receive_equipment(s,{'tank':0,'fighter':2,'bomber':1,'destroyer':0,'cruiser':0,'battleship':0})
        for kind,label,delta in [('fighter','전투기',2),('bomber','폭격기',1)]:
            models=s['aircraft_operations']['models'][kind]
            self.assertEqual(models['legacy'],legacy[kind]['legacy'])
            self.assertEqual(models['new']['count'],legacy[kind]['new']['count']+delta)
            self.assertEqual(sum(m['count'] for m in models.values()),s['military_inventory_report']['aircraft'][label])
        self.assertEqual(digest(original),before)
    def test_air_support_uses_deployed_model_not_production_order(self):
        s=load();row=stage();row['forces']['player']['aircraft']={'전투기':1}
        row['air_operations']={'player':{'mission':'fighter','model':'new','base_ids':['기지']}}
        project={'stages':[row],'airfields':[{'id':'기지','name':'기지','side':'player','available_from_stage':1,'supported_types':['fighter'],'distance_km_by_stage':{'1':250}}]}
        self.assertFalse(air_available(s,project,row,'player'))
        s['aircraft_operations']['models']['fighter']['new']['count']=1
        self.assertTrue(air_available(s,project,row,'player'))
        row['air_operations']['player']['model']='legacy'
        self.assertFalse(air_available(s,project,row,'player'))
