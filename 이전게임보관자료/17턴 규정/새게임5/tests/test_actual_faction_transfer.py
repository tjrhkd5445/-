import sys
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'tests'))
import isolated_game_fixtures as isolated
import copy
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class ActualFactionTransferTests(unittest.TestCase):
    def test_all_choices_grades_and_limits(self):
        spec = importlib.util.spec_from_file_location('transfer_engine', ROOT/'표준운영.py')
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        current,_ = isolated.published(m)
        for event in current['events'].values():
            if event['type'] != 'actual_opposition':
                continue
            for choice in event['choices']:
                for grade in m.GRADES:
                    for balance in (0, 1, 20):
                        with self.subTest(event=event['id'], choice=choice['number'], grade=grade, balance=balance):
                            s = copy.deepcopy(current)
                            s['factions'] = {f: balance for f in s['factions']}
                            ours = m.person(s, choice['proposer_id'])['faction']
                            other = event['opponent']['faction']
                            old_draws = copy.deepcopy(s['draws'])
                            changes = []
                            m.actual_faction_transfer(s, event, choice, grade, changes)
                            self.assertEqual(sum(map(m.num, s['factions'].values())), balance * 3)
                            self.assertTrue(all(m.num(v) >= 0 for v in s['factions'].values()))
                            if ours == other:
                                self.assertEqual(changes, [])
                                self.assertEqual(s['draws'], old_draws)
                            else:
                                self.assertEqual(len(changes), 1)
                                self.assertEqual(changes[0]['from'], other if grade in m.SUCCESS else ours)
                                self.assertLessEqual(changes[0]['amount'], balance)
                                self.assertLessEqual(changes[0]['amount'], 3 if grade.startswith('초') else 2 if grade.startswith('대') else 1)
                foreign = copy.deepcopy(event)
                foreign['opponent']['country'] = '영국'
                s = copy.deepcopy(current)
                changes = []
                m.actual_faction_transfer(s, foreign, choice, '초성공', changes)
                self.assertEqual(changes, [])
                self.assertEqual(s['factions'], current['factions'])
