import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 턴공통 import current_work_items
from 동원기반 import estimate
from 작전보정 import validate_project
from 전쟁계획 import settle_front_battle
class ThirdFrontTests(unittest.TestCase):
    def setUp(self):
        self.s=load();self.p=next(p for p in self.s['projects'] if p.get('fronts'))
    def test_registration_and_next_events(self):
        self.assertEqual([x['field'] for x in current_work_items(self.s)['war_events']],['전쟁1','전쟁3'])
        f=self.p['fronts'][2];self.assertEqual(f['route'][0],'구이양');self.assertEqual(len(f['stages']),2)
        self.assertEqual(self.p['fronts'][1]['manpower']['player'],30000)
        self.assertEqual(f['manpower']['player'],218941);validate_project(self.p)
    def test_no_double_basis_credit(self):
        before=estimate(self.s,'중화민국');j=copy.deepcopy(self.s['japan_fronts'])
        self.p['fronts'][2]['completed_stages']=[1]
        after=estimate(self.s,'중화민국')
        self.assertAlmostEqual(before['training_rate']-after['training_rate'],2.5)
        self.assertEqual(j,self.s['japan_fronts'])
    def test_standard_tactics_and_manpower(self):
        self.s['period']['turn']=262
        f=self.p['fronts'][2]
        settle_front_battle(self.s,self.p,'front3','대성공',dict(self.s['rules']['war_tactics']['profiles']['balanced'],key='balanced'))
        self.assertEqual(f['completed_stages'],[1,2]);self.assertEqual(self.p['attacker_endurance'],1)
        self.assertEqual(f['manpower']['history'][-1]['loss_basis'],30000)
