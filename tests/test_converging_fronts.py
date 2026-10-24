import copy,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 턴공통 import current_work_items
from 전쟁계획 import finalize_front_wars
from 작전보정 import validate_project
from 동원기반 import estimate
class ConvergingTests(unittest.TestCase):
    def setUp(self):
        self.s=load();self.p=next(p for p in self.s['projects'] if p.get('fronts'))
    def test_deployment_and_no_duplicate_nodes(self):
        self.assertEqual([w['field'] for w in current_work_items(self.s)['war_events']],['전쟁3','전쟁4'])
        a,b=self.p['fronts'][2:];self.assertEqual(self.p['fronts'][0]['manpower']['player'],0)
        self.assertEqual(b['manpower']['player'],281602)
        links=[(v['front_id'],v['stage']) for f in [a,b] for values in f['basis_stage_links'].values() for v in values]
        self.assertEqual(len(links),len(set(links)));self.assertEqual(len(links),11)
        self.assertEqual(b['manpower']['enemy'],15000);validate_project(self.p)
    def test_both_segments_required_and_zero_endurance_priority(self):
        a,b=self.p['fronts'][2:];a['completed_stages']=list(range(1,len(a['stages'])+1))
        with patch('전쟁계획.finish_war') as finish:
            finalize_front_wars(self.s);finish.assert_not_called()
            b['completed_stages']=list(range(1,len(b['stages'])+1));finalize_front_wars(self.s)
            self.assertEqual(finish.call_args.args[2],'attacker');self.assertIn('합류',finish.call_args.args[3])
            self.p['attacker_endurance']=0;finalize_front_wars(self.s);self.assertEqual(finish.call_args.args[2],'defender')
    def test_basis_credit_from_both_sides(self):
        before=estimate(self.s,'중화민국')
        f=self.p['fronts'][3];f['completed_stages']=[1]
        after=estimate(self.s,'중화민국');self.assertAlmostEqual(before['training_rate']-after['training_rate'],1)
