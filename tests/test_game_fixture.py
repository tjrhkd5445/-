import sys,unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from game_fixture import BASELINE_FILE,baseline_state


class GameFixture(unittest.TestCase):
    def test_baseline_reads_only_fixed_fixture(self):
        read=Path.read_text
        def only_fixture(path,*args,**kwargs):
            self.assertEqual(path,BASELINE_FILE)
            return read(path,*args,**kwargs)
        with patch('게임자료.load',side_effect=AssertionError('실제 원장 접근 금지')):
            with patch.object(Path,'read_text',only_fixture):
                state=baseline_state()
        self.assertEqual(state['period']['turn'],246)
        self.assertEqual(state['last_completed_turn'],246)

    def test_baseline_copies_are_independent(self):
        first=baseline_state();expected=baseline_state()
        first['national']['현금']=-999
        first['aircraft_operations']['models']['fighter']['legacy']['count']=0
        first['rules']['reporter_first_choice']['effective_from_turn']=999
        self.assertEqual(baseline_state(),expected)

    def test_aircraft_and_schedules_share_246_baseline(self):
        state=baseline_state()
        for key,name,count in [('fighter','전투기',211),('bomber','폭격기',72)]:
            models=state['aircraft_operations']['models'][key]
            self.assertEqual(state['military_inventory_report']['aircraft'][name],count)
            self.assertEqual(sum(row['count'] for row in models.values()),count)
            self.assertEqual(models['new']['count'],0)
        self.assertEqual(state['production']['aircraft_model'],'legacy')
        self.assertNotIn('verified_new_model_capabilities',state['aircraft_operations'])
        self.assertEqual(state['production']['next_settlement'],'1932년2분기')
        training=next(p for p in state['projects'] if p['project_type']=='recurring_training')
        self.assertEqual(training['due'],'1932년2분기')
        self.assertEqual(training['last_evaluation']['turn'],246)
        self.assertEqual(state['current_events'],[])
        self.assertTrue(all(int(key[4:])<=246 for key in state['ledger']))


if __name__=='__main__':unittest.main()
