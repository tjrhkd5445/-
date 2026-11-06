import copy
import importlib.util
import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('decennial_engine',ROOT/'표준운영.py')
e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
m=e.dependency('외국십년정산')

class ForeignDecennialTests(unittest.TestCase):
    def state(self):
        s=e.fresh_state('decennial-test')
        s['countries']={'프랑스':{'nodes':{'n':{'id':'n','name':'sample','scores':{f:100 for f in e.LOCAL}}},'central':{'육군':100,'해군':100,'외교':100,'공군':0}}}
        return s
    def load(self,name):
        if name=='외국성장률.json':fields=e.LOCAL
        else:fields=['육군','해군','외교']
        return {'countries':[{'country':'프랑스','fields':{f:{'annual_rate':'0.1'} for f in fields}}]}
    def record(self,s,qs):
        with patch.object(e,'load',side_effect=self.load):
            for q in qs:
                s['quarter_index']=q;m.record_quarter(s,q,e)
    def settle(self,s,year):
        s['quarter_index']=(year-1836)*4;changes=[]
        return m.settle(s,year,changes,e),changes
    def test_ten_year_compounding_and_no_intermediate_public_updates(self):
        s=self.state();before=copy.deepcopy(s['countries']);self.record(s,range(40))
        for y in range(1837,1846):
            self.assertFalse(self.settle(s,y)[0]);self.assertEqual(s['countries'],before)
        self.assertTrue(self.settle(s,1846)[0])
        self.assertAlmostEqual(float(s['countries']['프랑스']['nodes']['n']['scores']['행정']),float(Decimal(100)*Decimal('1.1')**10),places=10)
        self.assertEqual(s['countries']['프랑스']['central']['육군'],s['countries']['프랑스']['nodes']['n']['scores']['행정'])
        self.assertEqual(s['countries']['프랑스']['central']['공군'],0)
        with self.assertRaisesRegex(ValueError,'중복'):self.settle(s,1846)
    def test_expired_effect_is_preserved_and_only_its_quarters_apply(self):
        s=self.state();s['effects']=[{'country':'프랑스','node_id':'n','field':'행정','source_id':'test','annual_pp':'10','start':0,'end':2}]
        self.record(s,range(2));s['effects']=[];self.record(s,range(2,40));self.settle(s,1846)
        self.assertAlmostEqual(float(s['countries']['프랑스']['nodes']['n']['scores']['행정']),float(Decimal(100)*Decimal('1.15')*Decimal('1.1')**9),places=10)
    def test_midyear_registration_no_pre_registration_growth(self):
        s=self.state();s['countries']['프랑스']['growth_start_quarter']=30;self.record(s,range(30,40));self.settle(s,1846)
        self.assertAlmostEqual(float(s['countries']['프랑스']['central']['육군']),float(Decimal(100)*Decimal('1.05')*Decimal('1.1')**2),places=10)
    def test_migration_preserves_partial_legacy_and_scores(self):
        s=self.state();s.pop('foreign_growth_schedule');s['settled']=['growth:1842'];s['quarter_index']=30
        for f in e.LOCAL:s['growth_accrual'][e.canonical([1843,'프랑스','n',f])]={'quarters':[28,29],'delta':'5'}
        for f in ['육군','해군','외교','공군']:s['central_growth_accrual'][e.canonical([1843,'프랑스',f])]={'quarters':[28,29],'delta':0 if f=='공군' else 5}
        before=copy.deepcopy(s);m.activate(s,e);self.assertEqual(s['countries'],before['countries'])
        s['growth_accrual']={};s['central_growth_accrual']={} # Annual compaction must not lose migrated pending data.
        self.record(s,range(30,40));self.settle(s,1846)
        self.assertAlmostEqual(float(s['countries']['프랑스']['central']['육군']),float(Decimal(100)*Decimal('1.1')**3),places=10)
    def test_duplicate_and_missing_quarter_fail(self):
        s=self.state();self.record(s,[0])
        with self.assertRaisesRegex(ValueError,'중복'):self.record(s,[0])
        self.record(s,range(2,40))
        with self.assertRaisesRegex(ValueError,'누락'):self.settle(s,1846)
    def test_changed_rate_applies_prospectively(self):
        s=self.state();self.record(s,range(20))
        old=self.load
        def higher(name):
            d=old(name)
            for v in d['countries'][0]['fields'].values():v['annual_rate']='0.2'
            return d
        with patch.object(e,'load',side_effect=higher):
            for q in range(20,40):s['quarter_index']=q;m.record_quarter(s,q,e)
        self.settle(s,1846)
        self.assertAlmostEqual(float(s['countries']['프랑스']['central']['육군']),float(Decimal(100)*Decimal('1.1')**5*Decimal('1.2')**5),places=10)
    def test_fresh_state_default_and_domestic_central_unchanged(self):
        s=e.fresh_state('fresh-decennial');s['central_opening']=e.central_opening(s)
        with patch.object(e,'central_active_rate',wraps=e.central_active_rate) as rate:e.accrue_central(s,0,1836)
        self.assertTrue(m.active(s));self.assertEqual({call.args[1] for call in rate.call_args_list},{'조선'})
        self.assertTrue(all(json.loads(k)[1]=='조선' for k in s['central_growth_accrual']))
    def test_no_annual_foreign_node_or_central_calculation(self):
        import sys
        sys.path.insert(0,str(ROOT.parent/'tests'))
        import isolated_game_fixtures as fixture
        s=fixture.end_of_year(e);before=copy.deepcopy(s['countries'])
        with patch.object(e.GROWTH,'foreign_base_rate',side_effect=AssertionError('분기 외국 노드 계산 금지')):
            s=e.close_quarter(s)
        s=e.begin_quarter(s)
        for name in before:
            if name!='조선':self.assertEqual(s['countries'][name],before[name])
        self.assertTrue(s['foreign_growth_schedule']['pending'])
        self.assertTrue(s['settlements'][-1]['kind']=='growth')
        self.assertTrue(all(x['country']=='조선' for x in s['settlements'][-1]['changes']))

if __name__=='__main__':unittest.main()
