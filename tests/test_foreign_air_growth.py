import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from game_fixture import baseline_state
from 게임자료 import load,digest
from 수치효과 import apply_foreign_annual_growth

class ForeignAirGrowth(unittest.TestCase):
    def setUp(self):self.s=baseline_state()
    def test_totals_preserved_and_air_allocated(self):
        p=self.s['rules']['foreign_annual_growth']
        old=self.s['annual_context']['growth_allocations']
        for name,allocation in p['allocations'].items():
            self.assertEqual(sum(allocation.values()),sum(old[name].values()))
            self.assertGreater(allocation['공군'],0)
        self.assertEqual(p['effective_year'],1932)
    def test_only_next_q1_and_only_foreign_scores(self):
        with self.assertRaises(ValueError):apply_foreign_annual_growth(self.s)
        s=copy.deepcopy(self.s);s['period'].update(year=1932,quarter=1,turn=249)
        s['annual_context']['last_q1_year']=1931
        before=digest(s);result,changes=apply_foreign_annual_growth(s)
        self.assertEqual(len(changes),8);self.assertEqual(digest(s),before)
        self.assertEqual(result['national'],s['national']);self.assertEqual(result['reserve'],s['reserve'])
        self.assertEqual(result['factions'],s['factions']);self.assertEqual(result['ledger'],s['ledger'])
        for new,old in zip(result['foreign'],s['foreign']):
            self.assertEqual(new['attitude'],old['attitude'])
            self.assertGreaterEqual(new['scores']['공군'],old['scores']['공군'])
            for field in ['황권','외교','민심']:self.assertEqual(new['scores'][field],old['scores'][field])
        with self.assertRaises(ValueError):apply_foreign_annual_growth(result)
    def test_production_dc_now_approved(self):
        policy=self.s['production']['annual_judgment']
        self.assertEqual(policy['dc'],17)
        self.assertEqual(policy['die'],'D20')

if __name__=='__main__':unittest.main()
