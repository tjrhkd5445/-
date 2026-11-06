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

    def test_approved_calculations_enabled(self):
        rules=self.e.load('인구규칙.json')
        self.assertTrue(all(rules[k] for k in ('growth_enabled','tax_enabled','mobilization_enabled')))
        self.assertEqual(self.e.FINANCE.annual_tax(list(self.s['countries']['조선']['nodes'].values())),self.e.FINANCE.annual_tax(self.e.load('1836거점추정.json')['nodes']))

    def test_tax_and_growth_calibration(self):
        self.assertEqual(self.p.annual_tax(self.s),__import__('decimal').Decimal('14.384525'))
        self.assertTrue(all(self.p.growth_rate(self.s,n)<=__import__('decimal').Decimal('1.5') for n in self.s['countries']['조선']['nodes'].values()))
        ident=next(iter(self.s['countries']['조선']['nodes']));before=self.s['countries']['조선']['nodes'][ident]['population']
        self.p.accrue(self.s)
        with self.assertRaises(ValueError):self.p.accrue(self.s)
        self.p.settle(self.s,1836)
        self.assertGreater(self.s['countries']['조선']['nodes'][ident]['population'],before)
        with self.assertRaises(ValueError):self.p.settle(self.s,1836)

    def test_policy_expiry_conflict_and_no_retroactivity(self):
        ident=next(iter(self.s['countries']['조선']['nodes']))
        policy=dict(id='law',name='징병법',basis='사용자 확정',start_quarter=1,end_quarter=3,node_ids=[ident],parameters={'service_ratio':'0.02'})
        self.p.add_policy(self.s,policy)
        self.assertEqual(self.p.parameters(self.s,ident,0)['service_ratio'],__import__('decimal').Decimal('.01'))
        self.assertEqual(self.p.parameters(self.s,ident,1)['service_ratio'],__import__('decimal').Decimal('.02'))
        self.assertEqual(self.p.parameters(self.s,ident,3)['service_ratio'],__import__('decimal').Decimal('.01'))
        with self.assertRaises(ValueError):self.p.add_policy(self.s,dict(policy,id='conflict'))
        self.s['quarter_index']=2
        with self.assertRaises(ValueError):self.p.add_policy(self.s,dict(policy,id='past'))

    def test_population_reservation_and_reduced_cap(self):
        ident=next(iter(self.s['countries']['조선']['nodes']))
        available=self.p.available(self.s,ident)
        self.p.reserve(self.s,'p',ident,available)
        self.assertEqual(self.p.available(self.s,ident),0)
        with self.assertRaises(ValueError):self.p.reserve(self.s,'p2',ident,1)
        self.p.receive(self.s,'p',100)
        self.assertEqual(self.s['population_calculation']['service_by_node'][ident],100)
        self.assertEqual(self.s['countries']['조선']['nodes'][ident]['population'],250000)

    def test_finance_settlement_uses_population_formula(self):
        self.s['quarter_index']=1
        expected=self.p.annual_tax(self.s)
        after=self.e.begin_quarter(self.s)
        self.assertEqual(after['settlements'][-1]['gross'],expected)
        self.assertEqual(after['quarter_index'],1)

    def test_repeal_restores_default(self):
        ident=next(iter(self.s['countries']['조선']['nodes']))
        self.p.add_policy(self.s,dict(id='law',name='법',basis='승인',start_quarter=0,end_quarter=None,node_ids=[],parameters={'service_ratio':'.02'}))
        self.s['quarter_index']=1
        self.p.end_policy(self.s,'law')
        self.assertEqual(self.p.parameters(self.s,ident)['service_ratio'],__import__('decimal').Decimal('.01'))
        self.assertEqual(self.p.parameters(self.s,ident,0)['service_ratio'],__import__('decimal').Decimal('.02'))

if __name__=='__main__':unittest.main()
