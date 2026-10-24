import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 전선통합준비 import prepare
from 게임자료 import digest

class Consolidation(unittest.TestCase):
    def fixture(self):
        fronts=[]
        for ident,men,objectives,fleet in [('front3',100,['광저우'],2),('front4',200,['난창','광둥 해안 잔여거점'],1)]:
            fronts.append({'id':ident,'manpower':{'player':men,'player_reserve':10,'enemy':50},'allocation':{'fleets':[fleet]},'completed_stages':[],
                           'stages':[{'number':i,'objective':name,'terrain':{'tank_factor':.5}} for i,name in enumerate(objectives,1)],
                           'defender_deployment':{'remaining_by_stage':{str(i):10 for i in range(1,len(objectives)+1)}}})
        pools={f['id']:{'tanks':10,'ships':{'전함':1},'aircraft':{'전투기':12,'폭격기':6},'aircraft_models':{'fighter':{'new':12},'bomber':{'new':6}}} for f in fronts}
        return {'period':{'turn':266},'peace_state':{'status':'휴전 중'},'projects':[{'id':'old','status':'패배','fronts':fronts,'equipment_pools':{'player':{'fronts':pools}}}]}
    def test_all_current_forces_transferred_once_while_armistice_preserved(self):
        s=self.fixture();old=copy.deepcopy(s);p=prepare(s,'old',['front3','front4'])
        self.assertEqual(p['force']['personnel'],300);self.assertEqual(p['force']['tanks'],20)
        self.assertEqual(p['force']['ships']['전함'],2);self.assertEqual(p['force']['aircraft']['전투기'],24)
        self.assertEqual([st['objective'] for st in p['stages']],['난창','광저우','광둥 해안 잔여거점'])
        self.assertFalse(p['attack_authorized']);self.assertFalse(p['war_declared']);self.assertEqual(s['peace_state'],old['peace_state'])
        for before,after in zip(old['projects'][0]['fronts'],s['projects'][0]['fronts']):
            self.assertEqual(before['stages'],after['stages']);self.assertEqual(after['manpower']['player'],0)
            self.assertEqual(after['completed_stages'],before['completed_stages'])
        snap=digest(s);self.assertEqual(prepare(s,'old',['front3','front4']),p);self.assertEqual(digest(s),snap)
    def test_other_state_or_duplicate_fleet_blocked_before_transfer(self):
        s=self.fixture();s['peace_state']['status']='전쟁 중';before=digest(s)
        with self.assertRaises(ValueError):prepare(s,'old',['front3','front4'])
        self.assertEqual(digest(s),before)
        s=self.fixture();s['projects'][0]['fronts'][1]['allocation']['fleets']=[2];before=digest(s)
        with self.assertRaises(ValueError):prepare(s,'old',['front3','front4'])
        self.assertEqual(digest(s),before)

if __name__=='__main__':unittest.main()
