import sys as _legacy_sys
from pathlib import Path as _LegacyPath
_legacy_sys.path.insert(0,str(_LegacyPath(__file__).resolve().parents[2]/'tests'))
import legacy_relative_fixture as legacy_fixture
import copy
import importlib.util
from pathlib import Path
import unittest
from decimal import Decimal as D

ROOT=Path(__file__).resolve().parents[1]
def module(name):
    spec=importlib.util.spec_from_file_location('income_'+name,ROOT/(name+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return legacy_fixture.install_v1(m)

class PublicFacilityIncomeTests(unittest.TestCase):
    def setUp(self):self.f=module('공공시설수익');self.m=module('표준운영')
    def facility(self,ident='test',cost='4',start=7,share='1',rate='0.05'):
        return {'facility_id':ident,'name':'시험 공방','source_project_id':ident+':project',
            'base_construction_cost':cost,'net_yield_rate':rate,'completed_quarter':start,
            'operating_from':start,'state_share_schedule':[{'start':start,'end':None,'state_share':share}]}

    def test_cost_basis_proration_and_free_or_private_facilities(self):
        facilities={f['facility_id']:f for f in (self.facility('a','4'),self.facility('b','3'))}
        self.assertEqual(self.f.settle(facilities,9)['total'],D('0.175'))
        self.assertEqual(self.f.settle(facilities,13)['total'],D('0.35'))
        private=self.facility('private','6',0,'0.2');free=self.facility('free','6',0,'1','0')
        self.assertEqual(self.f.settle({'private':private,'free':free},5)['total'],D('0.06'))
        self.assertEqual(self.f.settle({'later':self.facility('later',start=10)},9)['total'],0)

    def test_concession_expiry_replaces_share_and_splits_period(self):
        f=self.facility('port','6',0,'0.2')
        f['state_share_schedule']=[{'start':0,'end':80,'state_share':'0.2'},{'start':80,'end':None,'state_share':'1'}]
        self.assertEqual(self.f.settle({'port':f},77)['total'],D('0.06'))
        self.assertEqual(self.f.settle({'port':f},81)['total'],D('0.12'))
        self.assertEqual(self.f.settle({'port':f},85)['total'],D('0.30'))

    def test_invalid_values_overlaps_and_duplicate_projects_fail(self):
        for key,value in [('base_construction_cost','NaN'),('net_yield_rate','-0.1'),('net_yield_rate',True),('operating_from',-1)]:
            f=self.facility();f[key]=value
            with self.assertRaises(ValueError):self.f.settle({'test':f},9)
        f=self.facility();f['state_share_schedule'][0]['state_share']='1.1'
        with self.assertRaises(ValueError):self.f.settle({'test':f},9)
        f=self.facility();f['state_share_schedule'].append({'start':8,'end':None,'state_share':'1'})
        with self.assertRaises(ValueError):self.f.settle({'test':f},9)
        a=self.facility('a');b=self.facility('b');b['source_project_id']=a['source_project_id']
        with self.assertRaises(ValueError):self.f.settle({'a':a,'b':b},9)
        with self.assertRaises(ValueError):self.f.settle({},8)

    def test_q2_cash_includes_facility_net_once_outside_tax_bottleneck(self):
        state=self.m.fresh_state('income-settlement');state['quarter_index']=1
        baseline=self.m.begin_quarter(state)
        state['public_facilities']={'test':self.facility(start=0)}
        actual=self.m.begin_quarter(state)
        self.assertEqual(actual['cash']-baseline['cash'],D('0.05'))
        self.assertEqual(actual['finance_reference']['gross'],baseline['finance_reference']['gross'])
        self.assertEqual(actual['finance_reference']['upkeep'],baseline['finance_reference']['upkeep'])
        self.assertEqual(actual['finance_reference']['net']-baseline['finance_reference']['net'],D('0.05'))
        self.assertEqual(actual['settlements'][-1]['public_facility_income'],D('0.05'))
        retry=copy.deepcopy(actual);retry['phase']='ready'
        with self.assertRaisesRegex(ValueError,'중복 정산'):self.m.begin_quarter(retry)
        self.assertEqual(actual['draws'],baseline['draws'])

    def test_project_registration_uses_base_not_paid_cost_and_is_idempotent(self):
        project={'id':'project','status':'active','choice':{'growth_targets':[],
            'project_spec':{'project_type':'construction','cash':{'base':'6'},
            'public_facility':{'facility_id':'port','name':'교역항','state_share':'0.2','concession_quarters':80,'state_share_after':'1'}}},'paid':'4'}
        state=self.m.fresh_state('register');state['quarter_index']=7
        self.m.register_public_facility(state,project);self.assertNotIn('public_facilities',state)
        project['status']='completed';self.m.register_public_facility(state,project)
        f=state['public_facilities']['port'];self.assertEqual(f['base_construction_cost'],'6')
        self.assertEqual(f['operating_from'],7);self.assertEqual(f['state_share_schedule'][0]['end'],87)
        snapshot=copy.deepcopy(state['public_facilities']);state['quarter_index']=8
        self.m.register_public_facility(state,project);self.assertEqual(state['public_facilities'],snapshot)
        project['choice']['project_spec']['project_type']='objective'
        with self.assertRaises(ValueError):self.m.register_public_facility(state,project)

    def test_private_capital_uses_total_base_without_treating_it_as_state_cost(self):
        project={'id':'private','status':'completed','choice':{'project_spec':{'project_type':'construction','cash':{'base':'0'},'public_facility':{'facility_id':'port','name':'항만','base_construction_cost':'6','state_share':'0.2'}}}}
        entry=self.f.from_project(project,0)
        self.assertEqual(entry['base_construction_cost'],'6')
        self.assertEqual(project['choice']['project_spec']['cash']['base'],'0')
        self.assertEqual(self.f.settle({'port':entry},5)['total'],D('0.06'))

    def test_delayed_project_starts_income_only_when_automatically_completed(self):
        # Reuse the independently tested project fixture; this exercises the real begin hook.
        from test_project_types import ProjectTypesTests
        fixture=ProjectTypesTests();fixture.setUp();m=fixture.m;s=fixture.state
        p=s['projects'][fixture.pid];p['choice']['project_spec']['cash']={'base':'3'}
        p['choice']['project_spec']['public_facility']={'facility_id':'workshop','name':'공방','state_share':'1'}
        s=fixture.complete(10);self.assertFalse(s.get('public_facilities'))
        s['quarter_index']=1;s['phase']='ready';s=m.begin_quarter(s)
        self.assertEqual(s['public_facilities']['workshop']['operating_from'],1)
        self.assertEqual(s['settlements'][-1]['public_facility_income'],0)
        self.assertEqual(self.f.settle(s['public_facilities'],5)['total'],D('0.15'))

if __name__=='__main__':unittest.main()
