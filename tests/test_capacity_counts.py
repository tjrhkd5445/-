import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 보정공통 import capacity_score,refresh_capacities
from 판정지원 import named_bonuses

class CapacityCounts(unittest.TestCase):
    def test_bands(self):
        for n,want in [(0,0),(1,1),(2,2),(3,2),(4,3),(6,3),(7,4),(10,4),(11,5),(100,5)]:
            self.assertEqual(capacity_score(n),want)
        for n in [-1,True,1.5]:
            with self.assertRaises(ValueError):capacity_score(n)
    def test_registry_unique_and_cached(self):
        s=load();members=[c for b in s['explicit_bonuses'] for c in b['components']]
        self.assertEqual(len(s['explicit_bonuses']),23)
        self.assertEqual(len(members),len(set(members)))
        for b in s['explicit_bonuses']:
            self.assertEqual(b['component_count'],len(b['components']))
            self.assertEqual(b['bonus'],capacity_score(len(b['components'])))
        self.assertFalse(set(members)&set(s['rules']['capacity_bonus_system']['component_aliases']))
    def test_changes_refresh_only_and_duplicate_rejected(self):
        s=load();before=copy.deepcopy(s['ledger'])
        item=s['explicit_bonuses'][9];self.assertEqual(item['bonus'],1)
        item['components'].append('새 프랑스 협정')
        refresh_capacities(s);self.assertEqual(item['bonus'],2)
        self.assertEqual(s['ledger'],before)
        s['explicit_bonuses'][0]['components'].append('새 프랑스 협정')
        with self.assertRaises(ValueError):refresh_capacities(s)
    def test_judgment_reads_cached_scores_without_components(self):
        s=load()
        for b in s['explicit_bonuses']:b.pop('components')
        reviews=[{'keyword':n,'apply':True,'reason':'실제 활동'} for n in ['영국 협력 역량','금융·통화 운영 역량','군수생산·국산화 역량']]
        mods,excluded=named_bonuses(s,reviews)
        self.assertEqual(sum(mods.values()),5);self.assertEqual(excluded,[])

if __name__=='__main__':unittest.main()
