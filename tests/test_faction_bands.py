import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 판정지원 import faction_tier,mechanical_basis
from game_fixture import baseline_state

class FactionBandsTests(unittest.TestCase):
    def test_boundaries(self):
        for score,expected in [(0,0),(9,0),(10,1),(19,1),(20,2),(29,2),(30,3),(40,3),(49,3),(50,4),(79,4),(80,5),(100,5)]:
            self.assertEqual(faction_tier(score),expected)

    def test_mechanical_basis_uses_saved_rule(self):
        s=baseline_state()
        bands=[{'min':n,'bonus':b} for n,b in [(0,0),(10,1),(20,2),(30,3),(50,4),(80,5)]]
        s['rules']['political_faction_bands']=bands
        party=s['factions'][0];party['score']=49
        basis={'national_fields':['외교','교육'],'political_faction':party['name']}
        self.assertEqual(mechanical_basis(s,basis)[party['name']],3)
        party['score']=80
        self.assertEqual(mechanical_basis(s,basis)[party['name']],5)
        s['rules'].pop('political_faction_bands')
        self.assertEqual(mechanical_basis(s,basis)[party['name']],4)
