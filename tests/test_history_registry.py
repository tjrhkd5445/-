import json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load,RecoveryRequired
from 역사후보조회 import candidates,REGISTRY


class HistoryRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.data=json.loads(REGISTRY.read_text())
    def test_future_quarters_covered(self):
        quarters=[q for q in self.data['quarters'] if (1931,3)<=(q['year'],q['quarter'])<=(1945,4)]
        self.assertEqual(len(quarters),58)
        for q in quarters:
            found=candidates(q['year'],q['quarter'])
            self.assertTrue(found)
            self.assertEqual(set(q['event_ids']),{e['id'] for e in found})
    def test_registered_evidence_and_dates(self):
        sources={s['id']:s for s in self.data['research']['sources']}
        events=[e for e in self.data['events'] if (e['year'],e['quarter'])>=(1931,3)]
        self.assertEqual(len(events),116)
        self.assertEqual(len({e['id'] for e in events}),len(events))
        for e in events:
            self.assertEqual((int(e['date'][5:7])-1)//3+1,e['quarter'])
            self.assertTrue(e['summary']);self.assertTrue(e['evidence'])
            for ref in e['evidence']:
                self.assertIn(ref['source_id'],sources);self.assertTrue(ref['excerpt'])
                self.assertEqual(sources[ref['source_id']]['access'],'본문 확인')
    def test_no_network_and_only_requested_quarter(self):
        with patch('urllib.request.urlopen',side_effect=AssertionError('게임 중 웹조회 금지')):
            rows=candidates(1931,3)
            self.assertEqual(len(rows),2)
            self.assertTrue(all(r['date'].startswith('1931-09') for r in rows))
            self.assertTrue(all('evidence' not in r for r in rows))
        with self.assertRaises(RecoveryRequired):candidates(1912,2)
        with self.assertRaises(RecoveryRequired):candidates(1946,1)
    def test_policy_and_old_state_preserved(self):
        from game_fixture import baseline_state
        state=baseline_state();policy=state['rules']['history_candidate_registry']
        self.assertFalse(policy['runtime_network']);self.assertTrue(policy['registered_candidates_only'])
        self.assertEqual(state['last_completed_turn'],246);self.assertEqual(state['national']['현금'],2)
        self.assertEqual(len([e for e in self.data['events'] if (e['year'],e['quarter'])<(1931,3)]),3)

if __name__=='__main__':unittest.main()
