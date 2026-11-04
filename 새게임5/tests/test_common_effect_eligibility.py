import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('common_effect_eligibility', ROOT / '공통사건생성.py')
common = importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)


class CommonEffectEligibilityTests(unittest.TestCase):
    def draw(self, kind='regional', event_type='actual_opposition', excluded=None, blocked=False):
        weights = dict(growth=50, cash=10, population_inflow=10,
                       political_influence=10, facility=10, diplomatic_attitude=10)
        reviews = {k: dict(eligible=k != excluded, reason='신규 상황 구성',
                           target='청나라', contact_basis='공식 연락') for k in weights}
        state = dict(seed='eligibility', quarter_index=0, attitudes={'청나라': 50},
                     factions={'A': {}, 'B': {}, 'C': {}}, growth_target_allocations={})
        slot = dict(id='test', kind=kind, drawn_type=event_type)

        def require(ok, message):
            if not ok:
                raise ValueError(message)

        dependencies = {
            '사건생성절차': SimpleNamespace(OPPORTUNITY={'event_weights': weights},
                                         growth_scores=lambda *args: ['행정']),
            '인물분야': SimpleNamespace(pool=lambda *args: []),
            '현금운영': SimpleNamespace(blocked=lambda *args: blocked),
        }
        common.draw(state, slot, {'reviews': reviews},
                    SimpleNamespace(require=require, dependency=dependencies.__getitem__))
        return slot['opportunity_weights']

    def test_regional_excludes_diplomacy_but_keeps_cash_and_politics(self):
        self.assertEqual(set(self.draw()), {'growth', 'cash', 'population_inflow',
                                           'political_influence', 'facility'})

    def test_central_keeps_diplomacy(self):
        self.assertIn('diplomatic_attitude', self.draw(kind='central'))

    def test_policy_and_negative_cash_keep_existing_restrictions(self):
        weights = self.draw(event_type='policy_competition', blocked=True)
        self.assertNotIn('political_influence', weights)
        self.assertNotIn('facility', weights)
        self.assertIn('cash', weights)

    def test_missing_existing_material_cannot_remove_required_candidates(self):
        for effect in ('cash', 'political_influence', 'diplomatic_attitude'):
            with self.subTest(effect=effect), self.assertRaises(ValueError):
                self.draw(kind='central', excluded=effect)


if __name__ == '__main__':
    unittest.main()
