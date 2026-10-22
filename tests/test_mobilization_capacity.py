import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 동원기반 import estimate
from 전시인력 import quarter

class CapacityTests(unittest.TestCase):
    def setUp(self):self.s=load()
    def test_weight_totals(self):
        r=self.s['rules']['mobilization_capacity']
        for key in ('training','equipment'):
            self.assertEqual(sum(x[key] for rows in r['china_stage_weights'].values() for x in rows)+r['unassigned_china'][key],100)
    def test_occupation_and_no_capture_credit(self):
        p=next(p for p in self.s['projects'] if p.get('fronts'))
        for f in p['fronts']:f['completed_stages']=[]
        for f in self.s['japan_fronts']['fronts']:f['completed_stages']=0
        self.assertEqual(estimate(self.s,'중화민국')['training_rate'],100)
        original=estimate(self.s,'대한제국')
        for f in p['fronts']:f['completed_stages']=list(range(1,len(f['stages'])+1))
        for f in self.s['japan_fronts']['fronts']:f['completed_stages']=len(f['route'])
        self.assertEqual(estimate(self.s,'중화민국')['training_rate'],5)
        self.assertEqual(estimate(self.s,'대한제국'),original)
    def test_quarter_allocation_and_idempotence(self):
        self.s['period']['turn']=max(261,self.s['period']['turn']+1)
        p=next(p for p in self.s['projects'] if p.get('fronts'))
        before={side:[f['manpower'][side] for f in p['fronts']] for side in ('player','enemy')}
        for c in p['manpower']['countries'].values():c['recoveries']=[];c['transit']=[]
        quarter(self.s)
        for side,country in [('player','대한제국'),('enemy','중화민국')]:
            n=estimate(self.s,country)['trained']
            self.assertEqual([f['manpower'][side]-b for f,b in zip(p['fronts'],before[side])],[n//sum(len(x['completed_stages'])<len(x['stages']) for x in p['fronts']) if len(f['completed_stages'])<len(f['stages']) else 0 for f in p['fronts']])
        after=copy.deepcopy(self.s);quarter(self.s);self.assertEqual(after,self.s)
