import copy
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
def module(name):
    spec=importlib.util.spec_from_file_location('population_test_'+name,ROOT/(name+'.py'))
    obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj

class PopulationTests(unittest.TestCase):
    def setUp(self):
        self.e=module('표준운영');self.p=module('인구계산')
        self.s=self.e.fresh_state('population-test')

    def test_initial_population_separate_from_scores_and_national_total(self):
        self.assertEqual(sum(n['population'] for n in self.s['countries']['조선']['nodes'].values()),16500000)
        for n in self.s['countries']['조선']['nodes'].values():self.assertNotIn('population',n['scores'])
        self.e.valid_state(self.s)
        output=module('표준출력').render_scoreboard(self.s)
        self.assertIn('| 거점 | 인구(명) | 행정 |',output)
        self.assertIn('16,500,000명',output)
        self.assertIn('250,000',output)

    def test_migration_preserves_existing_game_and_does_not_backfill_growth(self):
        legacy=copy.deepcopy(self.s);legacy.pop('population_tracking')
        for n in legacy['countries']['조선']['nodes'].values():n.pop('population')
        legacy['quarter_index']=12
        before=copy.deepcopy(legacy)
        updated=self.e.atomic(legacy,'activate-population',lambda s:self.p.initialize(s,self.e.load('1836거점추정.json')))
        self.assertEqual(updated['population_tracking']['introduced_quarter'],12)
        self.assertEqual(updated['revision'],before['revision']+1)
        for key in ('cash','army','ships','draws','projects','results','national_totals','settled'):
            self.assertEqual(updated[key],before[key])
        for ident,node in before['countries']['조선']['nodes'].items():
            self.assertEqual(updated['countries']['조선']['nodes'][ident]['scores'],node['scores'])
        with self.assertRaises(ValueError):self.p.initialize(updated,self.e.load('1836거점추정.json'))

    def test_invalid_or_missing_population_rejected(self):
        for value in (-1,True,'250000',2.5):
            state=copy.deepcopy(self.s);next(iter(state['countries']['조선']['nodes'].values()))['population']=value
            with self.assertRaises(ValueError):self.e.valid_state(state)
        state=copy.deepcopy(self.s);next(iter(state['countries']['조선']['nodes'].values())).pop('population')
        with self.assertRaises(ValueError):self.e.valid_state(state)

    def test_unconfirmed_calculations_stay_disabled(self):
        rules=self.e.load('인구규칙.json')
        self.assertFalse(any(rules[k] for k in ('growth_enabled','tax_enabled','mobilization_enabled')))
        self.assertEqual(self.e.FINANCE.annual_tax(list(self.s['countries']['조선']['nodes'].values())),self.e.FINANCE.annual_tax(self.e.load('1836거점추정.json')['nodes']))

if __name__=='__main__':unittest.main()
