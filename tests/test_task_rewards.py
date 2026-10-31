"""과업·범위 보상 확대와 공개/실제 결과·기존 스냅샷 보존."""
import copy
import unittest
from legacy_relative_fixture import preserve_v1
from decimal import Decimal, localcontext
from unittest.mock import patch
from test_standard_runtime import e, r
import test_relative_judgment as relative_tests
import test_growth_distribution as distribution_tests

m = e.dependency('과업보상')
rel = e.dependency('상대판정')


class TaskRewardTests(unittest.TestCase):
    def setUp(self):
        preserve_v1(self, e)

    def choice(self, project=False):
        s, event = relative_tests.RelativeJudgmentTests().setup_event(project=project)
        c = event['choices'][0]
        c['requirement'].update(level=3, scale='regional', complexity='complex')
        out = e.publish_event(s, event)
        return out, out['events'][event['id']]['choices'][0]

    def test_publication_freezes_task_and_scope_without_complexity(self):
        s, c = self.choice()
        self.assertEqual(m.multiplier(c), Decimal('1.8'))
        self.assertEqual(c['task_reward']['task_factor'], '1.5')
        self.assertEqual(c['task_reward']['scale_factor'], '1.2')
        self.assertIn('성장 보상 **1.80배**', r.event_block(s, next(iter(s['events'].values()))))
        altered = copy.deepcopy(rel.RULE)
        altered['task_levels']['3'] = 90
        # 이후 규칙이 달라져도 기존 공개 선택지의 배율은 저장값을 사용한다.
        with patch.dict(rel.RULE, altered):
            self.assertEqual(m.multiplier(c), Decimal('1.8'))

    def test_all_grades_scale_once_and_match_disclosure(self):
        s, c = self.choice()
        old = copy.deepcopy(c)
        old.pop('task_reward')
        for grade in e.GRADES:
            new_state, old_state = copy.deepcopy(s), copy.deepcopy(s)
            before = len(s['effects'])
            e.apply_growth(new_state, c, grade, 'new', [], [])
            e.apply_growth(old_state, old, grade, 'old', [], [])
            a = sum(Decimal(x['annual_pp']) for x in new_state['effects'][before:])
            b = sum(Decimal(x['annual_pp']) for x in old_state['effects'][before:])
            self.assertAlmostEqual(float(a), float(b * Decimal('1.8')))
            row = next(x for x in c['disclosure']['rows'] if x['grade'] == grade)
            self.assertIn(e.GROWTH.format_score(a, change=True) + '%p', row['growth'][0])

    def test_long_completion_scales_with_original_reward_period(self):
        s, c = self.choice(project=True)
        c['reward_duration'] = 4
        old = copy.deepcopy(c)
        old.pop('task_reward')
        for grade in ('대실패', '대성공', '초성공'):
            a, b = copy.deepcopy(s), copy.deepcopy(s)
            before = len(s['effects'])
            with patch.object(e, 'roll', return_value=1):
                e.apply_growth(a, c, grade, 'new-project', [], [])
                e.apply_growth(b, old, grade, 'old-project', [], [])
            new_total = sum(Decimal(x['annual_pp']) for x in a['effects'][before:])
            old_total = sum(Decimal(x['annual_pp']) for x in b['effects'][before:])
            self.assertAlmostEqual(float(new_total), float(old_total * Decimal('1.8')))

    def test_distribution_splits_scaled_pool_instead_of_repeating_it(self):
        for grade in ('대실패', '대성공'):
            s, c = distribution_tests.GrowthDistributionTests().fixture()
            old = copy.deepcopy(c)
            c['requirement'] = {'level':3, 'scale':'regional'}
            m.attach(c, rel.RULE)
            a, b = copy.deepcopy(s), copy.deepcopy(s)
            with localcontext() as ctx, patch.object(e, 'roll', return_value=1):
                ctx.prec = 40
                e.apply_growth(a, c, grade, 'new-pool', [], [])
                e.apply_growth(b, old, grade, 'old-pool', [], [])
                new_total = sum(Decimal(x['annual_pp']) for x in a['effects'])
                old_total = sum(Decimal(x['annual_pp']) for x in b['effects'])
                self.assertAlmostEqual(float(new_total), float(old_total * Decimal('1.8')))
                self.assertEqual(len(a['effects']), len(c['growth_distribution']['node_ids']))

    def test_legacy_and_fixed_direct_effects_are_unchanged(self):
        self.assertEqual(m.multiplier({}), 1)
        s, c = self.choice()
        old = copy.deepcopy(c)
        old.pop('task_reward')
        old_rows = e.disclose_choice(s, old)['rows']
        for new, prior in zip(c['disclosure']['rows'], old_rows):
            for key in ('direct', 'cost', 'duration'):
                if key in new:
                    self.assertEqual(new[key], prior[key])

    def test_fractional_task_factor_is_stable_across_decimal_contexts(self):
        for level in (1, 4):
            c = {'requirement': {'level': level, 'scale': 'regional'}}
            with localcontext() as ctx:
                ctx.prec = 40
                m.attach(c, rel.RULE)
                expected = m.multiplier(c)
            with localcontext() as ctx:
                ctx.prec = 28
                self.assertEqual(m.multiplier(c), expected)

    def test_invalid_snapshot_is_rejected(self):
        _, c = self.choice()
        for value in ('0', '-1', 'NaN', '2'):
            bad = copy.deepcopy(c)
            bad['task_reward']['multiplier'] = value
            with self.assertRaises(ValueError):
                m.multiplier(bad)


if __name__ == '__main__':
    unittest.main()
