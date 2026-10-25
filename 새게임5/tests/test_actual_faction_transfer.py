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
        current = m.fresh_state('automatic-transfer-test')
        choices = [{'number': i+1, 'proposer_id': next(p['id'] for p in current['people'].values() if p['faction'] == faction)} for i, faction in enumerate(current['factions'])]
        current['events'] = {f'test-{i}': {'id':f'test-{i}', 'type':'actual_opposition', 'opponent':{'faction':faction}, 'choices':choices} for i, faction in enumerate(current['factions'])}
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

    def test_new_game_publish_and_resolve_auto_transfer(self):
        import sys
        from unittest.mock import patch
        sys.path.insert(0, str(ROOT.parent/'tests'))
        import test_standard_runtime as fixture
        m = fixture.e
        for faction in ('왕권파', '안동김씨파'):
            for grade in ('성공', '대실패'):
                s = fixture.open_planned(m.fresh_state('new-game-auto-transfer'))
                event = fixture.event_payload(s, s['schedule'][0])
                event['choices'][0]['proposer_id'] = next(p['id'] for p in s['people'].values() if p['faction'] == faction and p['active_at_start'] and p['id'] not in [c['proposer_id'] for c in event['choices'][1:]])
                event['reporter_id'] = event['choices'][0]['proposer_id']
                self.assertNotIn('faction_transfer', event)
                invalid = copy.deepcopy(event)
                invalid['opponent'].pop('faction_basis_reason')
                with self.assertRaisesRegex(ValueError, '지지기반'):
                    m.publish_event(s, invalid)
                s = m.publish_event(s, event)
                self.assertTrue(s['events'][event['id']]['automatic_faction_transfer'])
                self.assertFalse(s['events'][event['id']]['opponent_bonus']['applied_capacity_field_ids'])
                before = copy.deepcopy(s['factions'])
                with patch.object(m, 'grade', return_value=grade):
                    after = m.resolve_event(s, event['id'], 1)
                transfers = [c for c in after['results'][-1]['changes'] if c.get('label') == '파벌 이전']
                self.assertEqual(len(transfers), 0 if faction == '안동김씨파' else 1)
                self.assertEqual(sum(map(m.num, before.values())), sum(map(m.num, after['factions'].values())))
