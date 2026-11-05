import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1] / '새게임5'
spec = importlib.util.spec_from_file_location('cash_test_op', ROOT / '표준운영.py')
op = importlib.util.module_from_spec(spec); spec.loader.exec_module(op)
cash = op.dependency('현금보상')


class CashRewardTests(unittest.TestCase):
    def fixture(self):
        state = op.fresh_state('cash-test')
        node_id = next(iter(state['countries']['조선']['nodes']))
        node = state['countries']['조선']['nodes'][node_id]
        node['population'] = 1000000
        node['scores'].update({f: 2000 for f in ('행정','재정','농림수산','산업','상업')})
        state['population_calculation'] = {'policies': []}
        state['schedule'] = [{'id': 'test', 'node_id': node_id, 'choice_opportunity_version': 2}]
        event = {'slot_id': 'test', 'choices': [{'basis': {'country': '조선'}, 'mode': 'immediate', 'cost_profile': '무료운영', 'effect_review': {'primary': 'cash', 'cash_source': '새 일회성 사용료'}, 'effects_by_grade': {g: [] for g in op.GRADES}}]}
        return state, event

    def test_scaled_tax_frozen_once_and_legacy_preserved(self):
        state, event = self.fixture()
        before = copy.deepcopy(event)
        result = cash.prepare(state, event, op)
        self.assertEqual(result['choices'][0]['cash_reward']['amounts'], {'성공':'57.00','대성공':'228.00','초성공':'399.00'})
        self.assertEqual(event, before)
        for node in state['countries']['조선']['nodes'].values(): node['population'] = 9000000
        self.assertEqual(cash.prepare(state, result, op), result)
        event['status'] = 'resolved'
        self.assertEqual(cash.prepare(state, event, op), event)

    def test_cost_profile_failure_and_truncation(self):
        state, event = self.fixture()
        node_id = state['schedule'][0]['node_id']
        state['countries']['조선']['nodes'][node_id]['population'] = 257344
        choice = event['choices'][0]
        choice['effects_by_grade']['대실패'] = [{'kind':'cash','delta':'-2'}]
        result = cash.prepare(state,event,op)['choices'][0]
        self.assertEqual(result['cash_reward']['amounts'], {'성공':'14.66','대성공':'58.67','초성공':'102.68'})
        self.assertEqual(result['effects_by_grade']['대실패'], [{'kind':'cash','delta':'-2'}])
        choice['cost_profile'] = '표준유료'
        self.assertEqual(cash.prepare(state,event,op)['choices'][0]['cash_reward']['amounts']['성공'], '19.55')


if __name__ == '__main__': unittest.main()
